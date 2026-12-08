# sona_fromwindows.py: installing Sona with the answers the Sona Linux
# Installer for Windows left behind (github.com/chasecichorz/sona-linux-installer).
#
# That Windows program makes a small FAT32 partition labelled SONAWIN,
# puts this installer on it, writes the answers to its questions there
# (sona-answers.json, with its SHA-256 in sona-answers.sha256), and
# restarts into it, with no USB stick. The installer starts from that
# partition with "copytoram" and "sona.wininst" on the kernel's command
# line (see netinst.nix): everything it needs is copied into memory, so
# the partition it came from is free to be changed, or erased.
#
# Then, still talking through Fenrir like the rest of the installer, and
# asking nothing it already has an answer for:
#   1. It reads and checks the answers, and says what it is going to do.
#   2. Network: the Wi-Fi network Windows was on (when the person allowed
#      its password to be carried over), or a cable; otherwise it asks.
#   3. One last chance to stop: Escape within 30 seconds. Nothing has
#      been changed until then.
#   4. The disk:
#      "alongside" (next to Windows): two new partitions in the free space
#        Windows made: Sona's boot partition (XBOOTLDR, 1 GB, for the
#        kernels) and Sona itself. The boot menu goes on Windows' own EFI
#        partition, beside Windows Boot Manager, and offers both.
#      "replace": every partition on the disk goes except SONAWIN, then a
#        new EFI partition and Sona. SONAWIN is kept until Sona is
#        installed, with a startup entry, so that if the install fails
#        (no internet, say) the computer starts the installer again
#        rather than nothing at all.
#   5. nixos-install, as for any install.
#   6. Tidying up: SONAWIN and the temporary startup entry go, and in both
#      modes Sona's partition grows into SONAWIN's space.
#
# If anything fails before Sona is installed next to Windows, the disk is
# put back as Windows left it: the new partitions are removed, so Windows
# starts as before and the Windows program can try again or undo.

import hashlib
import json
import os
import re
import subprocess
import sys
import time

LABEL = "SONAWIN"
# Where the partition's files are once they are in memory (netinst.nix
# mounts it at /iso, and copytoram puts a copy in memory there).
ISO = "/iso"
ANSWERS = "sona-answers.json"
ANSWERS_SUM = "sona-answers.sha256"
FORMAT = 1
# The boot loader the Windows program put on the EFI partition, and the
# name of its startup entry.
LOADER_DIR = "EFI/sona-installer"
ENTRY_LABEL = "Sona installer"

ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
XBOOTLDR_TYPE = "bc13c2ff-59e6-4262-a352-b275fd6f7172"
BASIC_DATA_TYPE = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
# Names written into the partition table, so a second try finds what the
# first one made.
BOOT_NAME = "sona-boot"
ROOT_NAME = "sona-root"
ESP_NAME = "sona-efi"

BOOT_BYTES = 1024 ** 3          # Sona's boot partition next to Windows
ESP_BYTES = 1024 ** 3           # a new EFI partition when Windows goes
MIN_ROOT_BYTES = 30 * 1000 ** 3  # below this, the install can't fit
CANCEL_SECONDS = 30

ni = None       # the main installer (sona-netinstall.py), handed in by run()


class Bad(Exception):
    """Something is wrong with the answers or the disk, said in a sentence."""


# ---------- is this a start from Windows? ----------

def from_windows(cmdline=None):
    """True when the kernel was started by the Windows program's entry."""
    if cmdline is None:
        try:
            cmdline = open("/proc/cmdline").read()
        except OSError:
            return False
    return "sona.wininst=1" in cmdline.split()


# ---------- the answers ----------

USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
GUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
KEYMAP_RE = re.compile(r"^[a-z0-9_-]{2,20}$")
HASH_RE = re.compile(r"^\$6\$[^$\s:]{1,16}\$[./0-9A-Za-z]{86}$")
TZ_RE = re.compile(r"^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$")


def guid(text):
    """A GUID in one spelling: lower case, no braces."""
    return (text or "").strip().strip("{}").lower()


def read_answers(folder=ISO):
    """The answers, checked. Raises Bad, with a sentence to say, when
    they are missing, damaged or don't make sense."""
    path = os.path.join(folder, ANSWERS)
    try:
        raw = open(path, "rb").read()
    except OSError:
        raise Bad("The answers from Windows were not found.")
    try:
        want = open(os.path.join(folder, ANSWERS_SUM)).read().split()[0].lower()
    except (OSError, IndexError):
        raise Bad("The answers from Windows have no checksum with them.")
    if hashlib.sha256(raw).hexdigest() != want:
        raise Bad("The answers from Windows are damaged: their checksum does not match.")
    try:
        a = json.loads(raw.decode("utf-8-sig"))
    except ValueError:
        raise Bad("The answers from Windows can't be read.")
    return check_answers(a)


def check_answers(a):
    if not isinstance(a, dict) or a.get("format") != FORMAT:
        raise Bad("The answers come from a version of the Windows program this installer "
                  "does not know.")
    if a.get("mode") not in ("alongside", "replace"):
        raise Bad("The answers do not say whether Sona goes next to Windows or replaces it.")
    disk = a.get("disk") or {}
    if not GUID_RE.match(guid(disk.get("gpt_guid"))):
        raise Bad("The answers do not name the disk.")
    if a["mode"] == "alongside":
        region = a.get("free_region") or {}
        try:
            start, end = int(region["start_bytes"]), int(region["end_bytes"])
        except (KeyError, TypeError, ValueError):
            raise Bad("The answers do not say where the free space is.")
        if not 0 < start < end:
            raise Bad("The free space in the answers makes no sense.")
    user = a.get("username") or ""
    if user and (not USER_RE.match(user) or user in ("root", "nixos")):
        raise Bad(f"The user name {user} can't be used.")
    host = a.get("hostname") or ""
    if host and not HOST_RE.match(host):
        raise Bad(f"The computer name {host} can't be used.")
    pw = a.get("password_hash") or ""
    if pw and not HASH_RE.match(pw):
        raise Bad("The password in the answers is not in a form Sona can use.")
    keymap = a.get("keymap") or ""
    if keymap and not KEYMAP_RE.match(keymap):
        a["keymap"] = ""
    tz = a.get("timezone") or ""
    if tz and (not TZ_RE.match(tz) or ".." in tz):
        a["timezone"] = ""
    wifi = a.get("wifi")
    if wifi is not None and not (isinstance(wifi, dict) and wifi.get("ssid")):
        a["wifi"] = None
    try:
        a["cancel_seconds"] = max(5, min(300, int(a.get("cancel_seconds") or CANCEL_SECONDS)))
    except (TypeError, ValueError):
        a["cancel_seconds"] = CANCEL_SECONDS
    return a


def describe(a, size_text=""):
    """What is about to happen, in sentences."""
    lines = []
    disk = a.get("disk") or {}
    name = disk.get("description") or "the disk Windows is on"
    if a["mode"] == "alongside":
        lines.append(f"Sona will be installed next to Windows, on {name}, in the "
                     f"{size_text or 'free'} space Windows made for it. Windows and "
                     "its files stay as they are.")
        lines.append("Afterwards, each time the computer starts, a boot menu beeps and "
                     "starts Sona after a few seconds. Windows is in that menu too.")
    else:
        lines.append(f"Sona will replace Windows. Everything on {name} will be erased.")
    who = a.get("username")
    if who:
        lines.append(f"Your account will be called {who}, with the password you chose in "
                     "Windows.")
    if a.get("timezone"):
        lines.append(f"Time zone: {a['timezone'].replace('_', ' ')}.")
    return lines


# ---------- disks ----------

def table(dev):
    """The partition table of a disk, as sfdisk reads it, with sizes in
    sectors: {"id", "sectorsize", "firstlba", "lastlba", "partitions": [...]}."""
    r = ni.run(["sfdisk", "--json", dev], root=True, check=False, capture=True)
    try:
        t = json.loads(r.stdout or "")["partitiontable"]
    except (ValueError, KeyError):
        raise Bad(f"The partition table of {dev} can't be read.")
    if t.get("label") != "gpt":
        raise Bad(f"{dev} does not have a GPT partition table.")
    t.setdefault("sectorsize", 512)
    for p in t.get("partitions", []):
        p["type"] = guid(p.get("type"))
        p["uuid"] = guid(p.get("uuid"))
        m = re.search(r"(\d+)$", p.get("node", ""))
        p["number"] = int(m.group(1)) if m else 0
    return t


def find_disk(disk_guid):
    """The disk (/dev/...) whose GPT has this GUID, or Bad."""
    want = guid(disk_guid)
    listed = json.loads(ni.out(["lsblk", "-dJ", "-o", "NAME,PTUUID,TYPE"]) or "{}")
    for d in listed.get("blockdevices") or []:
        if d.get("type") == "disk" and guid(d.get("ptuuid")) == want:
            return "/dev/" + d["name"]
    raise Bad("The disk Windows is on was not found.")


def by_label(dev, label):
    """The partition of dev whose file system has this label: its node, or ""."""
    listed = json.loads(ni.out(["lsblk", "-J", "-o", "PATH,LABEL,TYPE", dev]) or "{}")
    found = []

    def walk(items):
        for d in items or []:
            if d.get("type") == "part" and (d.get("label") or "") == label:
                found.append(d["path"])
            walk(d.get("children"))
    walk(listed.get("blockdevices"))
    return found[0] if len(found) == 1 else ""


def part_by_node(t, node):
    for p in t["partitions"]:
        if p["node"] == node:
            return p
    return None


def free_number(t):
    used = {p["number"] for p in t["partitions"]}
    for n in range(1, 129):
        if n not in used:
            return n
    raise Bad("The partition table is full.")


def mib(t):
    """One mebibyte, in sectors: what partitions are lined up to."""
    return (1024 * 1024) // t["sectorsize"]


def gap_ok(t, start, end):
    """True when sectors start..end (inclusive) are inside the disk and in
    no partition."""
    if start < t["firstlba"] or end > t["lastlba"] or start > end:
        return False
    for p in t["partitions"]:
        p_end = p["start"] + p["size"] - 1
        if not (end < p["start"] or start > p_end):
            return False
    return True


def plan_alongside(t, region, sonawin):
    """Where Sona's two partitions go, in sectors, inside the free space
    the Windows program made: [(name, type, start, end)].

    Partitions of Sona's from an earlier try that did not finish are
    counted as free (they are removed first, see prepare_alongside)."""
    ss = t["sectorsize"]
    align = mib(t)
    start = -(-int(region["start_bytes"]) // ss)            # rounded up
    end = int(region["end_bytes"]) // ss - 1                 # inclusive
    start = -(-start // align) * align
    # The Windows program puts SONAWIN straight after the free space, so
    # that Sona's partition can grow into it at the end.
    if sonawin and sonawin["start"] - 1 < end:
        end = sonawin["start"] - 1
    others = dict(t, partitions=[p for p in t["partitions"]
                                 if p.get("name") not in (BOOT_NAME, ROOT_NAME)])
    if not gap_ok(others, start, end):
        raise Bad("The free space Windows made is no longer free.")
    boot_end = start + BOOT_BYTES // ss - 1
    root_start = boot_end + 1
    if (end - root_start + 1) * ss < MIN_ROOT_BYTES:
        raise Bad("The free space Windows made is too small for Sona.")
    return [(BOOT_NAME, XBOOTLDR_TYPE, start, boot_end),
            (ROOT_NAME, LINUX_TYPE, root_start, end)]


def plan_replace(t, sonawin):
    """Where the new EFI partition and Sona go when Windows is replaced:
    everything before SONAWIN, which is kept until the end."""
    align = mib(t)
    start = -(-t["firstlba"] // align) * align
    if start < align:
        start = align
    end = sonawin["start"] - 1
    esp_end = start + ESP_BYTES // t["sectorsize"] - 1
    if (end - esp_end) * t["sectorsize"] < MIN_ROOT_BYTES:
        raise Bad("There is too little room before the installer's own partition.")
    return [(ESP_NAME, ESP_TYPE, start, esp_end),
            (ROOT_NAME, LINUX_TYPE, esp_end + 1, end)]


def sgdisk_type(type_guid):
    return type_guid.upper()


def settle(dev):
    ni.run(["partprobe", dev], root=True, check=False, quiet=True)
    ni.run(["udevadm", "settle"], root=True, check=False, quiet=True)
    time.sleep(1)


def make_partitions(dev, plan):
    """Make the planned partitions; returns {name: node}."""
    made = {}
    for name, type_guid, start, end in plan:
        t = table(dev)
        n = free_number(t)
        ni.run(["sgdisk", f"-n{n}:{start}:{end}", f"-t{n}:{sgdisk_type(type_guid)}",
                f"-c{n}:{name}", dev], root=True, quiet=True)
        made[name] = ni.part(dev, n)
    settle(dev)
    return made


def delete_partitions(dev, numbers):
    for n in numbers:
        ni.run(["sgdisk", f"-d{n}", dev], root=True, quiet=True)
    settle(dev)


def set_type(dev, number, type_guid):
    ni.run(["sgdisk", f"-t{number}:{sgdisk_type(type_guid)}", dev], root=True, quiet=True)


def grow_last(dev, number, node):
    """Grow partition number (not mounted) over the free space after it,
    and its file system with it."""
    ni.run(["sh", "-c", f"echo ', +' | sfdisk --no-reread -N {number} {dev}"], root=True,
           quiet=True)
    settle(dev)
    ni.run(["e2fsck", "-f", "-y", node], root=True, check=False, quiet=True)
    ni.run(["resize2fs", node], root=True, quiet=True)


# ---------- startup entries ----------

def efi_entries():
    """{number (hex, 4 digits): label} from efibootmgr."""
    found = {}
    for line in ni.out(["efibootmgr"]).splitlines():
        m = re.match(r"Boot([0-9A-Fa-f]{4})\*?\s+(.*?)(\t|\s{2,}|$)", line)
        if m:
            found[m.group(1).upper()] = m.group(2).strip()
    return found


def remove_entry(number):
    if number and re.match(r"^[0-9A-Fa-f]{4}$", number):
        ni.run(["efibootmgr", "-q", "-b", number.upper(), "-B"], root=True, check=False,
               quiet=True)


def our_entries(a):
    """The startup entries the Windows program (or an earlier try) made."""
    entries = efi_entries()
    mine = {n for n, label in entries.items() if label == ENTRY_LABEL}
    told = (a.get("boot_entry") or "").upper()
    if told in entries and entries[told] == ENTRY_LABEL:
        mine.add(told)
    return sorted(mine)


# ---------- the steps ----------

def say(text=""):
    print(text, flush=True)


def countdown(seconds):
    """The last chance to stop. True to carry on, False if Escape was
    pressed."""
    ni.banner("Last chance to stop")
    say(f"Nothing on this computer has been changed yet. To stop, press Escape "
        f"within {seconds} seconds. To start now, press Enter.")
    end = time.monotonic() + seconds
    told = {20, 10, 5}
    while True:
        left = end - time.monotonic()
        if left <= 0:
            say("Starting.")
            return True
        try:
            key = ni.get_key(min(1.0, left))
        except KeyboardInterrupt:
            return False
        except Exception:
            # No keyboard to read from (a serial line in a test): just wait.
            time.sleep(min(1.0, left))
            key = None
        if key == "esc":
            return False
        if key == "enter":
            say("Starting.")
            return True
        left = int(end - time.monotonic() + 0.5)
        if left in told:
            told.discard(left)
            say(f"{left} seconds.")


def connect(a):
    """Onto the internet: the Wi-Fi network carried over from Windows if
    there is one, otherwise as the normal installer does it."""
    # Started straight from Windows, this comes a few seconds after the
    # computer has started: a network cable's address may still be on its
    # way. (Seen in a test: "No internet yet" with a cable plugged in.)
    wired = "ethernet" in ni.out(["nmcli", "-t", "-f", "TYPE", "device"]).split()
    for turn in range(15 if wired else 2):
        if ni.online():
            say("The internet is reachable. Good.")
            return
        if turn == 0:
            say("Waiting for the network.")
        time.sleep(2)
    wifi = a.get("wifi")
    if wifi and ni.has_wifi():
        ssid = wifi["ssid"]
        say(f"Connecting to the Wi-Fi network {ssid}, which Windows was using.")
        for attempt in range(3):
            ni.wifi_list()          # switches the card on and lets it look
            cmd = ["nmcli", "device", "wifi", "connect", ssid]
            if wifi.get("password"):
                cmd += ["password", wifi["password"]]
            r = ni.run(cmd, root=True, check=False, capture=True)
            if r.returncode == 0:
                for _ in range(10):
                    if ni.online():
                        say("Connected.")
                        return
                    time.sleep(2)
            ni.quietly(["nmcli", "connection", "delete", "id", ssid])
            time.sleep(3)
        say(f"Sona could not connect to {ssid} by itself.")
    ni.connect_network()


def run(module):
    """The whole install from Windows' answers."""
    global ni
    ni = module
    ni.pick_sound()
    ni.banner("Sona is being installed from Windows")
    say("This is the Sona installer, started by the Sona Linux Installer for Windows.")
    try:
        a = read_answers()
    except Bad as e:
        say(str(e))
        say("So this installer will ask its questions itself instead.")
        return False
    if a.get("voice") in [v for v, _ in ni.VOICES] and a["voice"] != ni.VOICES[0][0]:
        ni.set_voice(a["voice"])
    try:
        dev = find_disk(a["disk"]["gpt_guid"])
    except Bad as e:
        stop_unchanged(str(e))
    size_text = ""
    if a["mode"] == "alongside":
        r = a["free_region"]
        size_text = f"{(int(r['end_bytes']) - int(r['start_bytes'])) // 1000 ** 3} gigabyte"
    for line in describe(a, size_text):
        say(line)
    if a["mode"] == "replace" and ni.out(["findmnt", "-n", "-o", "FSTYPE", ISO]).strip() != "tmpfs":
        stop_unchanged("The installer is not running from memory, so it can't erase the "
                       "disk it started from.")

    connect(a)
    ni.check_github()

    # The rest of the answers, or the questions for what is missing.
    tz = a.get("timezone") or ""
    if not tz or not os.path.exists(os.path.join("/etc/zoneinfo", tz)):
        tz = ni.pick_timezone()
    keymap = a.get("keymap") or ni.pick_keymap()
    host = a.get("hostname") or ni.pick_hostname()
    user, full, pwhash = a.get("username"), a.get("full_name") or "", a.get("password_hash")
    if not (user and pwhash):
        full, user, password = ni.pick_account()
        pwhash = ni.hashed(password)

    if not countdown(a["cancel_seconds"]):
        stop_unchanged("Stopped, as you asked.")

    if a["mode"] == "alongside":
        rootp = prepare_alongside(a, dev)
    else:
        rootp = prepare_replace(a, dev)
    try:
        say("Looking at this computer's hardware.")
        ni.run(["nixos-generate-config", "--root", "/mnt"], root=True, quiet=True)
        boot = ni.BOOT_NEXT_TO_WINDOWS if a["mode"] == "alongside" else None
        ni.write_config("/mnt", host, tz, keymap, full, user, pwhash, boot=boot,
                        locale=a.get("locale") or "en_US.UTF-8")
    except (OSError, subprocess.CalledProcessError):
        failed(a, dev, "The settings for the new system could not be written.")
    if not ni.install("/mnt"):
        why = "Sona could not be installed."
        if any("HTTP error 403" in line for line in ni.last_lines(40)):
            why += (" GitHub refused: it answers only so many requests an hour from one "
                    "internet address. Wait an hour, then try again.")
        failed(a, dev, why)
    finish(a, dev, rootp)
    ni.banner("Sona is installed")
    if a["mode"] == "alongside":
        say("Sona is installed next to Windows. When the computer starts, the boot menu "
            "beeps and starts Sona after a few seconds. To start Windows, press W or the "
            "Down arrow when you hear the beep, then Enter. In Sona, Control+Alt+Delete "
            "has Restart into Windows too.")
    else:
        say("Sona is installed, and Windows is gone.")
    say("The computer restarts in 15 seconds. To stay here, press Escape.")
    try:
        key = ni.get_key(15)
    except Exception:
        time.sleep(15)
        key = None
    if key != "esc":
        ni.run(["reboot"], root=True, check=False)
    return True


def stop_unchanged(why):
    """Stop before anything was changed: back to Windows."""
    say(why)
    say("Nothing on this computer was changed. When the computer restarts, Windows starts "
        "as before, and the Sona Linux Installer can try again or take its partition "
        "away. It restarts in 30 seconds, or press Enter now. To stay here, press Escape.")
    try:
        key = ni.get_key(30)
    except Exception:
        key = None
    if key != "esc":
        ni.run(["reboot"], root=True, check=False)
    sys.exit(1)


# What was done to the disk, so that failed() can undo it.
DONE = {"made": [], "sonawin_type": None}


def prepare_alongside(a, dev):
    """Sona's partitions in the free space, mounted at /mnt, /mnt/boot and
    /mnt/efi (Windows' EFI partition). Returns the root partition."""
    ni.banner("Preparing the disk")
    say("Making Sona's partitions in the space Windows made. Windows' own partitions are "
        "not touched.")
    try:
        t = table(dev)
        sonawin_node = by_label(dev, LABEL)
        sonawin = part_by_node(t, sonawin_node) if sonawin_node else None
        esps = [p for p in t["partitions"] if p["type"] == ESP_TYPE]
        if len(esps) != 1:
            raise Bad("Windows' EFI partition was not found on this disk." if not esps else
                      "This disk has more than one EFI partition, so Sona can't tell which "
                      "one Windows uses.")
        told = guid((a.get("esp") or {}).get("guid"))
        if told and esps[0]["uuid"] != told:
            raise Bad("Windows' EFI partition is not the one the Windows program saw.")
        # Partitions an earlier try made and left behind.
        old = [p["number"] for p in t["partitions"] if p.get("name") in (BOOT_NAME, ROOT_NAME)]
        plan = plan_alongside(t, a["free_region"], sonawin)
    except Bad as e:
        stop_unchanged(str(e))
    try:
        if old:
            delete_partitions(dev, old)
        # SONAWIN stops being a boot partition while Sona is installed, so
        # that the boot menu finds only Sona's own. (It is put back if the
        # install fails.)
        if sonawin:
            set_type(dev, sonawin["number"], BASIC_DATA_TYPE)
            DONE["sonawin_type"] = sonawin["number"]
        made = make_partitions(dev, plan)
        DONE["made"] = [BOOT_NAME, ROOT_NAME]
        bootp, rootp = made[BOOT_NAME], made[ROOT_NAME]
        ni.run(["wipefs", "-a", bootp], root=True, check=False, quiet=True)
        ni.run(["wipefs", "-a", rootp], root=True, check=False, quiet=True)
        ni.run(["mkfs.fat", "-F", "32", "-n", "SONABOOT", bootp], root=True, quiet=True)
        ni.run(["mkfs.ext4", "-F", "-L", "sona", rootp], root=True, quiet=True)
        ni.run(["mount", rootp, "/mnt"], root=True, quiet=True)
        ni.run(["mkdir", "-p", "/mnt/boot", "/mnt/efi"], root=True, quiet=True)
        ni.run(["mount", "-o", "umask=0077", bootp, "/mnt/boot"], root=True, quiet=True)
        ni.run(["mount", "-o", "umask=0077", esps[0]["node"], "/mnt/efi"], root=True,
               quiet=True)
    except (subprocess.CalledProcessError, Bad):
        failed(a, dev, "The disk could not be prepared.")
    return rootp


def prepare_replace(a, dev):
    """Everything but SONAWIN erased; a new EFI partition and Sona's,
    mounted at /mnt/boot and /mnt. Returns the root partition."""
    ni.banner("Erasing the disk")
    try:
        t = table(dev)
        sonawin_node = by_label(dev, LABEL)
        sonawin = part_by_node(t, sonawin_node) if sonawin_node else None
        if not sonawin:
            raise Bad("The installer's own partition was not found.")
        plan = plan_replace(t, sonawin)
    except Bad as e:
        stop_unchanged(str(e))
    say("Erasing Windows and everything else on this disk.")
    try:
        ni.run(["umount", "-R", "/mnt"], root=True, check=False, quiet=True)
        doomed = [p for p in t["partitions"] if p["number"] != sonawin["number"]]
        for p in doomed:
            ni.run(["wipefs", "-a", p["node"]], root=True, check=False, quiet=True)
        delete_partitions(dev, [p["number"] for p in doomed])
        made = make_partitions(dev, plan)
        espp, rootp = made[ESP_NAME], made[ROOT_NAME]
        ni.run(["wipefs", "-a", rootp], root=True, check=False, quiet=True)
        ni.run(["mkfs.fat", "-F", "32", "-n", "BOOT", espp], root=True, quiet=True)
        ni.run(["mkfs.ext4", "-F", "-L", "sona", rootp], root=True, quiet=True)
        ni.run(["mount", rootp, "/mnt"], root=True, quiet=True)
        ni.run(["mkdir", "-p", "/mnt/boot"], root=True, quiet=True)
        ni.run(["mount", "-o", "umask=0077", espp, "/mnt/boot"], root=True, quiet=True)
        keep_a_way_back(a, dev, espp)
    except (subprocess.CalledProcessError, Bad):
        failed(a, dev, "The disk could not be prepared.")
    return rootp


def keep_a_way_back(a, dev, espp):
    """Windows' EFI partition, and the installer's boot loader on it, are
    gone. Until Sona is installed, the new EFI partition gets the same
    boot loader and a startup entry, first in the order, so that a
    restart before the end starts this installer again."""
    loader = os.path.join(ni.SHARE, "systemd-bootx64.efi")
    if not os.path.exists(loader):
        return
    ni.run(["mkdir", "-p", "/mnt/boot/" + LOADER_DIR], root=True, quiet=True)
    ni.run(["cp", loader, f"/mnt/boot/{LOADER_DIR}/BOOTX64.EFI"], root=True, quiet=True)
    for number in our_entries(a):
        remove_entry(number)
    m = re.search(r"(\d+)$", espp)
    ni.run(["efibootmgr", "-q", "-c", "-d", dev, "-p", m.group(1), "-L", ENTRY_LABEL,
            "-l", "\\" + LOADER_DIR.replace("/", "\\") + "\\BOOTX64.EFI"], root=True,
           check=False, quiet=True)


def failed(a, dev, why):
    """Something went wrong after the disk was changed."""
    ni.run(["umount", "-R", "/mnt"], root=True, check=False, quiet=True)
    if a["mode"] == "alongside":
        try:
            t = table(dev)
            ours = [p["number"] for p in t["partitions"]
                    if p.get("name") in (BOOT_NAME, ROOT_NAME)]
            if ours:
                delete_partitions(dev, ours)
            if DONE["sonawin_type"]:
                set_type(dev, DONE["sonawin_type"], XBOOTLDR_TYPE)
                settle(dev)
            why += (" The disk was put back as Windows left it, so Windows starts as "
                    "before when the computer restarts. The Sona Linux Installer in "
                    "Windows can try again, or take its partition away.")
        except (Bad, subprocess.CalledProcessError, OSError):
            why += " The new partitions could not all be removed again."
    else:
        why += (" Windows has already been erased. When the computer restarts, this "
                "installer starts again and tries once more.")
    ni.give_up(why)


def finish(a, dev, rootp):
    """After a good install: the Wi-Fi connection is kept, the installer's
    partition, boot loader and startup entry go, and Sona's partition
    grows into the installer's space."""
    say("Tidying up: removing the installer's own partition, and giving its space to Sona.")
    # Wi-Fi networks connected to here, so Sona is online when it starts.
    # (The folder can only be read by root, so the shell does the looking.)
    src = "/etc/NetworkManager/system-connections"
    dst = "/mnt" + src
    ni.run(["sh", "-c", f'if [ -n "$(ls -A {src} 2>/dev/null)" ]; then mkdir -p {dst} && '
            f'cp -a {src}/. {dst}/ && chmod 600 {dst}/*; fi'], root=True, check=False, quiet=True)
    esp_mount = "/mnt/efi" if a["mode"] == "alongside" else "/mnt/boot"
    ni.run(["rm", "-rf", f"{esp_mount}/{LOADER_DIR}"], root=True, check=False, quiet=True)
    for number in our_entries(a):
        remove_entry(number)
    if a["mode"] == "replace":
        # Windows' own startup entry now points at an EFI partition that is
        # gone; the firmware would skip it, but it would stay in its menu.
        old_esp = guid((a.get("esp") or {}).get("guid"))
        for line in ni.out(["efibootmgr"]).splitlines():
            m = re.match(r"Boot([0-9A-Fa-f]{4})\*?\s+Windows Boot Manager\b", line)
            if m and old_esp and old_esp in line.lower():
                remove_entry(m.group(1))
    ni.run(["sync"], root=True, check=False, quiet=True)
    ni.run(["umount", "-R", "/mnt"], root=True, check=False, quiet=True)
    try:
        t = table(dev)
        sonawin_node = by_label(dev, LABEL)
        sonawin = part_by_node(t, sonawin_node) if sonawin_node else None
        root = part_by_node(t, rootp)
        if sonawin:
            # The answers may hold the Wi-Fi password: overwritten first, so
            # that it is not left behind in what becomes Sona's free space.
            ni.run(["sh", "-c", f"mkdir -p /tmp/sonawin && mount {sonawin_node} /tmp/sonawin && "
                    f"shred -z -u /tmp/sonawin/{ANSWERS}; umount /tmp/sonawin"],
                   root=True, check=False, quiet=True)
            ni.run(["wipefs", "-a", sonawin_node], root=True, check=False, quiet=True)
            delete_partitions(dev, [sonawin["number"]])
        if root:
            grow_last(dev, root["number"], rootp)
    except (Bad, subprocess.CalledProcessError, OSError):
        # Sona is installed and starts; only some space is left unused.
        say("The installer's partition could not all be tidied away. Sona is installed "
            "and starts all the same.")
