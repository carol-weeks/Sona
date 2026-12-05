#!/usr/bin/env python3
# sona-netinstall.py: Sona's network installer, for the small netinst ISO.
#
# A talking, text-only installer, laid out like the Debian installer but
# read aloud by Fenrir on a plain console, with no desktop. It asks its
# questions one screen at a time:
#
#   1. Sound card    cycle through the sound cards; the one you can hear,
#                    at the volume you like, is the one it uses.
#   2. Voice         OpenEVV, RHVoice or eSpeak NG, heard before you pick.
#   3. Network       uses the wired network if it is there; otherwise it
#                    lists the Wi-Fi networks and connects to the one you
#                    choose. A network is needed: this installer pulls Sona
#                    from the internet (github:chasecichorz/Sona).
#   4. Time zone     the region, then the city.
#   5. Keyboard, hostname and your account.
#   6. Disk          the whole disk is erased, after you confirm.
#   7. Install       partitions, mounts, and runs nixos-install from the
#                    net flake, saying how it is going, then offers to restart.
#
# It talks to the sound cards and voices through PipeWire and Speech
# Dispatcher (pactl, spd-say), the network through NetworkManager (nmcli),
# and does the install with the ordinary NixOS tools (parted, the mkfs
# commands, nixos-generate-config, nixos-install). Privileged steps go
# through sudo, which the live user may run without a password.
#
# Run on a dev machine to try the questions without touching anything:
#     python3 sona-netinstall.py --dry-run     # real menus, no disk writes
#     python3 sona-netinstall.py --check        # self-test, then exit

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import termios
import time
import tty

# The flake it installs from and the hardware finder sit next to this
# script (netinst.nix puts all three in the same folder).
SHARE = os.path.dirname(os.path.abspath(__file__))
# Fenrir reads this file for the speech module to talk in; the voice step
# writes the chosen one here and restarts Fenrir (netinst.nix).
VOICE_FILE = "/run/sona-voice"
# The disk layout the installer writes.
STATE_VERSION = "26.11"
# The three voices Sona offers, in Speech Dispatcher's module names.
VOICES = [
    ("openevv", "OpenEVV, the Eloquence voice, the same voice as Linda"),
    ("rhvoice", "RHVoice"),
    ("espeak-ng", "eSpeak NG"),
]

DRY_RUN = False
VOICE = "openevv"   # the module the installer speaks its own prompts in


# ---------- running commands ----------

def run(cmd, root=False, check=True, capture=False, **kw):
    """Run a command. root=True puts sudo in front. In a dry run, the
    commands that change the computer are printed, not run."""
    if root:
        cmd = ["sudo"] + cmd
    if DRY_RUN and root:
        print("    would run:", " ".join(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    if capture:
        return subprocess.run(cmd, check=check, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    return subprocess.run(cmd, check=check, **kw)


def out(cmd, default=""):
    """The output of a command, or a default if it can't be run."""
    try:
        return subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return default


# ---------- speech ----------

def have(cmd):
    return shutil.which(cmd) is not None


def say(text, module=None, wait=True):
    """Say something through Speech Dispatcher, in the installer's voice (or
    another module, for the voice previews). Fenrir also reads the screen;
    this is for the steps where the words must come out of a particular
    sound card or a particular voice."""
    if not have("spd-say"):
        return
    cmd = ["spd-say"]
    if wait:
        cmd.append("-w")
    cmd += ["-o", module or VOICE, "--", text]
    try:
        subprocess.run(cmd, timeout=30, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


# ---------- reading the keyboard ----------

def get_key():
    """One keypress. Returns 'enter', 'up', 'down', or the character."""
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1).decode("utf-8", "replace")
        if ch == "\x1b":  # an arrow key or other escape sequence
            seq = os.read(fd, 2).decode("utf-8", "replace")
            return {"[A": "up", "[B": "down", "[C": "right", "[D": "left"}.get(seq, "esc")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch in ("\r", "\n"):
        return "enter"
    if ch == "\x03":   # Control+C
        raise KeyboardInterrupt
    return ch


def ask_line(prompt, default=None, allow_empty=False):
    """A typed answer on its own line."""
    while True:
        hint = f" [{default}]" if default else ""
        try:
            got = input(f"{prompt}{hint}: ").strip()
        except EOFError:
            got = ""
        if got:
            return got
        if default is not None:
            return default
        if allow_empty:
            return ""
        print("Please type an answer.")


def ask_secret(prompt):
    """A password, not shown on the screen or read out."""
    import getpass
    return getpass.getpass(f"{prompt}: ")


def ask_yes(prompt, default=False):
    d = "Y/n" if default else "y/N"
    got = ask_line(f"{prompt} ({d})", default="").lower()
    if not got:
        return default
    return got.startswith("y")


def menu(title, options, filterable=False):
    """A numbered list. options is a list of (value, label). Returns the
    chosen value. When filterable, typing letters instead of a number
    narrows the list by label."""
    items = list(options)
    shown = items
    while True:
        print()
        print(title)
        for i, (_, label) in enumerate(shown, 1):
            print(f"  {i}. {label}")
        extra = ", or type part of a name to narrow the list" if filterable else ""
        got = ask_line(f"Type a number{extra}, then press Enter")
        if got.isdigit():
            n = int(got)
            if 1 <= n <= len(shown):
                return shown[n - 1][0]
            print("That number isn't in the list.")
            continue
        if filterable and got:
            needle = got.lower()
            shown = [it for it in items if needle in it[1].lower()] or items
            if shown is items:
                print("Nothing matched; here is the whole list again.")
        else:
            print("Please type a number from the list.")


def banner(title):
    line = "=" * len(title)
    print(f"\n{line}\n{title}\n{line}")


# ---------- 1. sound card ----------

def sinks():
    """The sound cards PipeWire can play to: [(name, description)]."""
    found = []
    name = None
    for line in out(["pactl", "list", "sinks"]).splitlines():
        line = line.strip()
        m = re.match(r"Name:\s*(.+)", line)
        if m:
            name = m.group(1)
        m = re.match(r"Description:\s*(.+)", line)
        if m and name:
            found.append((name, m.group(1)))
            name = None
    return found


def pick_sound():
    banner("Sound card")
    cards = sinks()
    if not cards:
        print("No sound cards were found. The installer will use whatever is set.")
        say("No sound cards were found.")
        return
    print("You will hear each sound card in turn. Press Enter on the one you")
    print("can hear clearly. Press N for the next card. Press the plus key for")
    print("louder, or the minus key for softer.")
    i = 0
    while True:
        name, desc = cards[i]
        run(["pactl", "set-default-sink", name], check=False)
        vol = out(["pactl", "get-sink-volume", name]).strip()
        m = re.search(r"(\d+)%", vol)
        level = f" The volume is {m.group(1)} percent." if m else ""
        print(f"\nSound card {i + 1} of {len(cards)}: {desc}.")
        say(f"Sound card {i + 1} of {len(cards)}: {desc}.{level} "
            "Press Enter if this is loud and clear. Press N for the next card. "
            "Plus for louder, minus for softer.")
        key = get_key()
        if key == "enter":
            run(["pactl", "set-default-sink", name], check=False)
            print(f"Using {desc}.")
            say(f"Using {desc}.")
            return name
        if key in ("n", "right", "down"):
            i = (i + 1) % len(cards)
        elif key in ("p", "left", "up"):
            i = (i - 1) % len(cards)
        elif key == "+":
            run(["pactl", "set-sink-volume", name, "+5%"], check=False)
        elif key == "-":
            run(["pactl", "set-sink-volume", name, "-5%"], check=False)


# ---------- 2. voice ----------

def pick_voice():
    global VOICE
    banner("Voice")
    print("You will hear each voice in turn. Press Enter to choose the one")
    print("speaking. Press N for the next voice.")
    i = 0
    while True:
        module, name = VOICES[i]
        sample = f"This is {name}. Press Enter to choose this voice, or N for the next voice."
        print(f"\nVoice {i + 1} of {len(VOICES)}: {name}.")
        say(sample, module=module)
        key = get_key()
        if key == "enter":
            VOICE = module
            print(f"Using {name}.")
            # Fenrir reads this file for its voice; netinst.nix restarts it.
            try:
                with open(VOICE_FILE, "w") as f:
                    f.write(module + "\n")
                run(["systemctl", "restart", "fenrir"], root=True, check=False)
            except OSError:
                pass
            say(f"Using {name}.", module=module)
            return module
        if key in ("n", "right", "down"):
            i = (i + 1) % len(VOICES)
        elif key in ("p", "left", "up"):
            i = (i - 1) % len(VOICES)


# ---------- 3. network ----------

def online():
    """True if the internet can be reached (needed to pull Sona)."""
    for host in ("cache.nixos.org", "github.com"):
        try:
            with socket.create_connection((host, 443), timeout=6):
                return True
        except OSError:
            continue
    return False


def wifi_list():
    """Wi-Fi networks in range: [(ssid, signal, secured)]."""
    run(["nmcli", "device", "wifi", "rescan"], root=True, check=False)
    time.sleep(3)
    nets = []
    seen = set()
    for line in out(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY",
                     "device", "wifi", "list"]).splitlines():
        parts = line.split(":")
        if len(parts) < 3 or not parts[0] or parts[0] in seen:
            continue
        seen.add(parts[0])
        nets.append((parts[0], parts[1], bool(parts[2].strip())))
    nets.sort(key=lambda n: int(n[1] or 0), reverse=True)
    return nets


def connect_network():
    banner("Network")
    if online():
        print("The internet is reachable. Good.")
        say("The internet is reachable.")
        return
    print("No internet yet. Looking for Wi-Fi networks.")
    say("No internet was found yet. Looking for Wi-Fi networks.")
    while True:
        nets = wifi_list()
        if not nets:
            print("No Wi-Fi networks found.")
            if ask_yes("Scan again?", default=True):
                continue
            if ask_yes("Carry on anyway? The install needs the internet, so this "
                       "will probably fail", default=False):
                return
            continue
        options = [(n, f"{n[0]}  (signal {n[1]}, {'locked' if n[2] else 'open'})")
                   for n in nets]
        options.append((None, "Scan again"))
        choice = menu("Wi-Fi networks:", options)
        if choice is None:
            continue
        ssid, _, secured = choice
        cmd = ["nmcli", "device", "wifi", "connect", ssid]
        if secured:
            cmd += ["password", ask_secret(f"Password for {ssid}")]
        print(f"Connecting to {ssid}...")
        say(f"Connecting to {ssid}.")
        r = run(cmd, root=True, check=False, capture=True)
        time.sleep(2)
        if online():
            print("Connected.")
            say("Connected.")
            return
        print("That didn't connect.")
        if r.stdout:
            print(r.stdout.strip())
        say("That did not connect. Try again.")


# ---------- 4. time zone ----------

def timezones():
    data = out(["timedatectl", "list-timezones"]).split()
    if data:
        return data
    base = "/etc/zoneinfo"
    found = []
    for root, _, files in os.walk(base):
        for f in files:
            found.append(os.path.relpath(os.path.join(root, f), base))
    return sorted(found)


def pick_timezone():
    banner("Time zone")
    zones = timezones()
    # Only the parts of the world. The list also holds some fifty old
    # names (MET, PRC, ROK, Zulu and so on), and each one was read out.
    world = ("Africa", "America", "Antarctica", "Arctic", "Asia", "Atlantic",
             "Australia", "Europe", "Indian", "Pacific", "UTC")
    regions = [r for r in world if any(z.split("/", 1)[0] == r for z in zones)]
    region = menu("Which part of the world are you in?",
                  [(r, r.replace("_", " ")) for r in regions])
    cities = [z for z in zones if z.split("/", 1)[0] == region]
    if len(cities) == 1:
        return cities[0]
    city = menu(f"Which city in {region.replace('_', ' ')} is in your time zone?",
                [(z, z.split("/", 1)[1].replace("_", " ")) for z in sorted(cities)],
                filterable=True)
    print(f"Time zone: {city}.")
    return city


# ---------- 5. keyboard, hostname, account ----------

def pick_keymap():
    banner("Keyboard")
    common = [("us", "US English"), ("uk", "British English"), ("de", "German"),
              ("fr", "French"), ("es", "Spanish"), ("it", "Italian"),
              ("dvorak", "US Dvorak"), ("other", "Something else (type its name)")]
    choice = menu("Which keyboard layout do you use?", common)
    if choice == "other":
        return ask_line("Console keymap name (for example us, uk, de)", default="us")
    return choice


USER_RE = re.compile(r"^[a-z_][a-z0-9_-]*$")
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

# Console keymap -> the desktop's layout and variant. Without this the
# console had the chosen layout and the desktop was always US.
XKB = {"us": ("us", ""), "uk": ("gb", ""), "de": ("de", ""), "fr": ("fr", ""),
       "es": ("es", ""), "it": ("it", ""), "dvorak": ("us", "dvorak")}


def nix_str(text):
    """Text made safe to stand between double quotes in configuration.nix.
    A name with a quote in it (Jim "Bo" Smith) or with ${ broke the file,
    and the install failed after the disk was already erased."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("${", "\\${")


def pick_hostname():
    while True:
        host = ask_line("A name for this computer", default="sona").lower()
        if HOST_RE.match(host):
            return host
        print("Use letters, digits and dashes only, starting with a letter or digit.")


def pick_account():
    banner("Your account")
    full = ask_line("Your full name (optional)", default="", allow_empty=True)
    while True:
        user = ask_line("A username (lowercase, no spaces)").lower()
        if USER_RE.match(user) and user not in ("root", "nixos"):
            break
        print("Use lowercase letters, digits, dash or underscore; not 'root'.")
    while True:
        p1 = ask_secret("A password for this account")
        if not p1:
            print("The password can't be empty.")
            continue
        if p1 == ask_secret("Type the password again"):
            break
        print("The two passwords didn't match.")
    return full, user, p1


def hashed(password):
    # Handed over on its input, not as a word on the command line, where
    # anything else running could read it.
    try:
        r = subprocess.run(["mkpasswd", "-m", "sha-512", "--stdin"], input=password,
                           text=True, capture_output=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except OSError:
        pass
    # Fallback: hash it with Python's crypt if mkpasswd isn't there.
    import crypt
    return crypt.crypt(password, crypt.mksalt(crypt.METHOD_SHA512))


# ---------- 6. disk ----------

def installer_disk():
    """The disk this installer was started from (the USB stick), as "sdb",
    or "". Erasing it would pull the installer out from under itself."""
    for mount in ("/iso", "/run/rootfsbase", "/nix/.ro-store"):
        source = out(["findmnt", "-n", "-o", "SOURCE", mount]).strip()
        if source.startswith("/dev/"):
            parent = out(["lsblk", "-no", "PKNAME", source]).split()
            return parent[0] if parent else os.path.basename(source)
    return ""


# Measured on a test install: 35 gigabytes in use at the end of the install,
# 22 once what was only needed to build Sona is cleared away. Updates need
# room on top of that.
MIN_BYTES = 50 * 1000 ** 3


def disk_bytes(dev):
    try:
        return int(out(["lsblk", "-dnb", "-o", "SIZE", dev]).split()[0])
    except (IndexError, ValueError):
        return 0


# How a disk is connected, in words. Two disks of the same make and size
# are easy to mix up by name alone (/dev/sda, /dev/sdb), and one of them
# may be a USB drive with someone's files on it.
KINDS = {"nvme": "NVMe drive", "sata": "SATA drive", "ata": "SATA drive",
         "usb": "USB drive", "mmc": "built-in storage or memory card",
         "virtio": "virtual disk"}


def disks():
    """Whole disks: [(path, label)]. The disk the installer runs from is
    left out, so it can't be picked by mistake. Each is named by its size,
    how it is connected and its model, and by the end of its serial number
    when two would otherwise read the same."""
    own = installer_disk()
    try:
        listed = json.loads(out(["lsblk", "-dJ", "-o", "NAME,SIZE,TYPE,TRAN,MODEL,SERIAL"])
                            or "{}").get("blockdevices") or []
    except ValueError:
        listed = []
    rows = []
    for d in listed:
        name = d.get("name") or ""
        # Not real install targets: RAM swap, loop files, optical drives.
        if (d.get("type") != "disk" or name == own
                or name.startswith(("zram", "loop", "sr", "fd"))):
            continue
        kind = KINDS.get((d.get("tran") or "").lower(), "disk")
        model = " ".join((d.get("model") or "").split())
        words = f"{d.get('size') or ''} {kind}".strip() + (f", {model}" if model else "")
        rows.append((name, words, (d.get("serial") or "").strip()))
    found = []
    for name, words, serial in rows:
        if serial and len([r for r in rows if r[1] == words]) > 1:
            words += f", serial number ending in {serial[-4:]}"
        found.append((f"/dev/{name}", f"{words} (/dev/{name})"))
    return found


def part(dev, n):
    """Partition n of a disk: /dev/sda -> /dev/sda1, /dev/nvme0n1 -> ...p1."""
    return f"{dev}p{n}" if dev[-1].isdigit() else f"{dev}{n}"


def uefi():
    return os.path.isdir("/sys/firmware/efi")


def partition_disk(dev):
    """Erase the disk and make an EFI (or BIOS) boot partition and a root
    partition. Returns (esp_or_None, root_partition)."""
    print(f"\nErasing {dev} and partitioning it.")
    say("Partitioning the disk.")
    run(["wipefs", "-a", dev], root=True, check=False)
    run(["parted", "-s", dev, "mklabel", "gpt"], root=True)
    if uefi():
        run(["parted", "-s", dev, "mkpart", "ESP", "fat32", "1MiB", "513MiB"], root=True)
        run(["parted", "-s", dev, "set", "1", "esp", "on"], root=True)
        run(["parted", "-s", dev, "mkpart", "root", "ext4", "513MiB", "100%"], root=True)
        esp, rootp = part(dev, 1), part(dev, 2)
        time.sleep(2)
        run(["mkfs.fat", "-F", "32", "-n", "BOOT", esp], root=True)
        run(["mkfs.ext4", "-F", "-L", "nixos", rootp], root=True)
        return esp, rootp
    # Old BIOS computers: a tiny BIOS-boot partition for GRUB, then root.
    run(["parted", "-s", dev, "mkpart", "bios", "1MiB", "2MiB"], root=True)
    run(["parted", "-s", dev, "set", "1", "bios_grub", "on"], root=True)
    run(["parted", "-s", dev, "mkpart", "root", "ext4", "2MiB", "100%"], root=True)
    rootp = part(dev, 2)
    time.sleep(2)
    run(["mkfs.ext4", "-F", "-L", "nixos", rootp], root=True)
    return None, rootp


def pick_disk():
    banner("Disk")
    found = disks()
    if not found:
        print("No disks were found to install on.")
        say("No disks were found.")
        sys.exit(1)
    print("WARNING: the disk you choose will be completely erased.")
    say("Warning. The disk you choose will be completely erased.")
    dev = menu("Which disk should Sona be installed on?", found)
    what = dict(found)[dev]
    size = disk_bytes(dev)
    if 0 < size < MIN_BYTES:
        print("\nThis disk is smaller than 50 gigabytes. Sona needs about 35 while it "
              "installs and 22 afterwards, and updates need room on top of that, so "
              "the install will probably run out of space.")
        say("This disk is smaller than 50 gigabytes. The install will probably run "
            "out of space.")
        if not ask_yes("Use it anyway?", default=False):
            return pick_disk()
    print(f"\nEverything on this disk will be erased: {what}.")
    say(f"Everything on this disk will be erased: {what}.")
    if not ask_yes(f"Erase {dev} and install Sona on it?", default=False):
        print("Nothing was changed.")
        sys.exit(0)
    return dev


# ---------- 7. install ----------

def hardware_extras():
    """NVIDIA, virtual-machine and firmware lines for configuration.nix,
    from the hardware finder this ISO carries (installer/sona-hardware.py)."""
    finder = os.path.join(SHARE, "sona-hardware.py")
    if not os.path.exists(finder):
        return ""
    return out(["python3", "-I", finder]).strip("\n") if not DRY_RUN else ""


def write_config(mnt, host, tz, keymap, full, user, pwhash):
    nixdir = os.path.join(mnt, "etc/nixos")
    extras = hardware_extras()
    extras = ("\n" + extras + "\n") if extras and "(nothing" not in extras else ""
    if uefi():
        boot = ('  boot.loader.systemd-boot.enable = true;\n'
                '  boot.loader.efi.canTouchEfiVariables = true;\n')
    else:
        # GRUB on the whole disk for old BIOS computers.
        boot = ('  boot.loader.grub.enable = true;\n'
                f'  boot.loader.grub.device = "{os.environ.get("SONA_DISK", "nodev")}";\n')
    layout, variant = XKB.get(keymap, (None, None))
    xkb = ""
    if layout:
        xkb = f'  services.xserver.xkb.layout = "{layout}";\n'
        if variant:
            xkb += f'  services.xserver.xkb.variant = "{variant}";\n'
    config = f'''# configuration.nix: this computer's own settings, written by the Sona
# network installer. Sona itself comes from flake.nix.
{{ config, lib, pkgs, ... }}:
{{
  imports = [ ./hardware-configuration.nix ];

  # ===== Sona =====
  # Sona itself comes from github:chasecichorz/Sona (see flake.nix), so
  # Update everything in Sona Manager brings new Sona features too.
{extras}
{boot}
  networking.hostName = "{nix_str(host)}";
  time.timeZone = "{nix_str(tz)}";
  console.keyMap = "{nix_str(keymap)}";
{xkb}
  i18n.defaultLocale = "en_US.UTF-8";

  # Your account.
  users.users."{user}" = {{
    isNormalUser = true;
    description = "{nix_str(full)}";
    extraGroups = [ "wheel" "networkmanager" "audio" "video" "brlapi" ];
    hashedPassword = "{nix_str(pwhash)}";
  }};

  # Log in automatically, so Linda starts talking without a silent,
  # unreadable login screen.
  services.displayManager.autoLogin = {{
    enable = true;
    user = "{user}";
  }};

  system.stateVersion = "{STATE_VERSION}";
}}
'''
    flake = open(os.path.join(SHARE, "flake.nix")).read().replace("@@username@@", user)
    if DRY_RUN:
        print(f"\n--- would write {nixdir}/configuration.nix ---")
        print(config)
        print(f"--- would write {nixdir}/flake.nix (user {user}) ---")
        return
    _write_root(os.path.join(nixdir, "configuration.nix"), config)
    _write_root(os.path.join(nixdir, "flake.nix"), flake)


def _write_root(path, text):
    """Write a file as root (the new /etc/nixos is owned by root)."""
    run(["tee", path], root=True, check=True, input=text.encode(),
        stdout=subprocess.DEVNULL)


def install(mnt):
    banner("Installing Sona")
    print("Downloading and installing Sona from the internet. This takes a")
    print("while. Progress is said as it goes.")
    say("Installing Sona from the internet. This takes a while.")
    nixdir = os.path.join(mnt, "etc/nixos")
    # Lock the flake once, now, so nixos-install doesn't write flake.lock
    # while it builds: that would change this folder underneath Nix, which
    # then refuses it with a "NAR hash mismatch".
    run(["nix", "flake", "lock", nixdir], root=True, check=False)
    flake = nixdir + "#sona"
    cmd = ["sudo", "nixos-install", "--no-root-passwd", "--flake", flake]
    if DRY_RUN:
        print("    would run:", " ".join(cmd))
        return True
    # Say "still going" now and then while it runs, so it isn't silent.
    proc = subprocess.Popen(cmd)
    start = time.time()
    while proc.poll() is None:
        time.sleep(60)
        if proc.poll() is None:
            mins = int((time.time() - start) / 60)
            say(f"Still installing. {mins} minutes so far.")
    if proc.returncode == 0:
        # What was only needed to build Sona (compilers and the like) is
        # cleared away: 12 gigabytes on a test install. If this fails
        # nothing is lost; Sona's own weekly cleaning does it later.
        print("\nTidying up: removing what was only needed while installing.")
        say("Tidying up.")
        try:
            run(["nixos-enter", "--root", mnt, "-c", "nix-collect-garbage"], root=True,
                check=False, timeout=1800, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            pass
        say("Sona is installed.")
        return True
    say("The install did not finish. The last messages are on the screen.")
    print("\nThe install failed. See the messages above.")
    return False


# ---------- putting it together ----------

def main():
    global DRY_RUN
    args = sys.argv[1:]
    if "--check" in args:
        return self_check()
    DRY_RUN = "--dry-run" in args

    banner("Welcome to the Sona network installer")
    print("This installs Sona onto this computer over the internet. It will")
    print("ask a few questions. You can leave at any time with Control+C; until")
    print("the disk step, nothing is changed.")
    say("Welcome to the Sona network installer.")

    pick_sound()
    pick_voice()
    connect_network()
    tz = pick_timezone()
    keymap = pick_keymap()
    host = pick_hostname()
    full, user, password = pick_account()
    dev = pick_disk()
    os.environ["SONA_DISK"] = dev

    esp, rootp = (None, None)
    if not DRY_RUN:
        esp, rootp = partition_disk(dev)
        run(["mount", rootp, "/mnt"], root=True)
        if esp:
            run(["mkdir", "-p", "/mnt/boot"], root=True)
            run(["mount", esp, "/mnt/boot"], root=True)
        print("Scanning this computer's hardware.")
        say("Scanning this computer's hardware.")
        run(["nixos-generate-config", "--root", "/mnt"], root=True)
    else:
        partition_disk(dev)

    pwhash = hashed(password) if not DRY_RUN else "DRY-RUN-HASH"
    write_config("/mnt" if not DRY_RUN else "/mnt", host, tz, keymap, full, user, pwhash)

    if not install("/mnt"):
        sys.exit(1)

    banner("Sona is installed")
    print("Sona is installed on this computer.")
    say("Sona is installed. You can take out the installer and restart.")
    if ask_yes("Restart now?", default=True):
        run(["reboot"], root=True, check=False)


def self_check():
    """A quick self-test for a dev machine: no changes, no sudo."""
    print("Time zones found:", len(timezones()))
    print("Sound cards found:", [d for _, d in sinks()] or "(none / no PipeWire)")
    print("Disks found:", [l for _, l in disks()] or "(none)")
    print("Online:", online())
    print("UEFI:", uefi())
    print("part('/dev/sda', 1):", part("/dev/sda", 1))
    print("part('/dev/nvme0n1', 2):", part("/dev/nvme0n1", 2))
    assert part("/dev/sda", 1) == "/dev/sda1"
    assert part("/dev/nvme0n1", 2) == "/dev/nvme0n1p2"
    assert USER_RE.match("josh") and not USER_RE.match("Bad Name")
    assert HOST_RE.match("sona-1") and not HOST_RE.match("my computer")
    assert nix_str('Jim "Bo" ${x}') == 'Jim \\"Bo\\" \\${x}'
    print("Installer's own disk:", installer_disk() or "(not on an installer image)")
    print("Self-check passed.")


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Nothing more was changed.")
        sys.exit(130)
