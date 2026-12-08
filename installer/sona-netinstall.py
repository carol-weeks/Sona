#!/usr/bin/env python3
# sona-netinstall.py: Sona's network installer, for the small netinst ISO.
#
# A talking, text-only installer, laid out like the Debian installer but
# read aloud by Fenrir on a plain console, with no desktop. It asks its
# questions one screen at a time:
#
#   1. Sound card    only when there is more than one: each is tried in
#                    turn, by itself, until you press Enter on the one
#                    you can hear.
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
# How it talks. One voice only: Fenrir, which reads what is written on the
# console. So this program only writes plain sentences, and never speaks by
# itself. (It used to do both. Its own speech went through another speech
# server than Fenrir's, the two talked at the same time, and neither could
# be understood.) For the same reason nothing but those sentences reaches
# the screen: what parted, mkfs and nixos-install print goes to a file,
# LOG below. Read aloud, it was block numbers and hash codes for ten
# minutes, with Fenrir falling further and further behind.
#
# It talks to the sound cards through PipeWire (pactl), the network through
# NetworkManager (nmcli), and does the install with the ordinary NixOS
# tools (parted, the mkfs commands, nixos-generate-config, nixos-install).
# Privileged steps go through sudo, which the live user may run without a
# password.
#
# Run on a dev machine to try the questions without touching anything:
#     python3 sona-netinstall.py --dry-run     # real menus, no disk writes
#     python3 sona-netinstall.py --check        # self-test, then exit

import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import termios
import time
import tty
import urllib.request

# The flake it installs from and the hardware finder sit next to this
# script (netinst.nix puts all three in the same folder).
SHARE = os.path.dirname(os.path.abspath(__file__))
# Fenrir reads this file for the voice to talk in when it starts
# (netinst.nix); the voice step writes the chosen one here and starts
# Fenrir again.
VOICE_FILE = "/run/sona-voice"
# Everything the tools say while they work. Not shown: see "How it talks".
LOG = "/tmp/sona-netinstall.log"
# The disk layout the installer writes.
STATE_VERSION = "26.11"
# The three voices Sona offers, in Speech Dispatcher's module names.
VOICES = [
    ("openevv", "OpenEVV, the Eloquence voice, the same voice as Linda"),
    ("rhvoice", "RHVoice"),
    ("espeak-ng", "eSpeak NG"),
]
# A list longer than this is not read out whole: you are asked to type
# part of a name first. (The cities of America are 169 lines.)
LONG_LIST = 12

DRY_RUN = False


# ---------- running commands ----------

def run(cmd, root=False, check=True, capture=False, quiet=False, **kw):
    """Run a command. root=True puts sudo in front. quiet=True sends what
    it prints to LOG and not to the screen. In a dry run, the commands
    that change the computer are printed, not run."""
    if root:
        cmd = ["sudo"] + cmd
    if DRY_RUN and root:
        print("    would run:", " ".join(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    if capture:
        return subprocess.run(cmd, check=check, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if quiet:
        with open(LOG, "ab") as log:
            log.write(("\n$ " + " ".join(cmd) + "\n").encode())
            log.flush()
            return subprocess.run(cmd, check=check, stdout=log, stderr=subprocess.STDOUT,
                                  **kw)
    return subprocess.run(cmd, check=check, **kw)


def out(cmd, default=""):
    """The output of a command, or a default if it can't be run."""
    try:
        return subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return default


def last_lines(count=6):
    """The last things the tools said, for when one of them fails."""
    try:
        with open(LOG, errors="replace") as log:
            lines = [line.strip() for line in log if line.strip()]
    except OSError:
        return []
    return [line[:200] for line in lines[-count:]]


def give_up(what):
    """Stop, saying in a sentence what could not be done, then the tools'
    own last words, which someone helping will want to hear."""
    print(f"\n{what} The installer has stopped.")
    lines = last_lines()
    if lines:
        print("The last messages were:")
        for line in lines:
            print("  " + line)
    print(f"Everything the tools said is in the file {LOG}.")
    sys.exit(1)


# ---------- reading the keyboard ----------

def get_key(timeout=None):
    """One keypress: 'enter', 'up', 'down', 'left', 'right', 'esc', or the
    character. With a timeout in seconds, None if no key comes in time."""
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        if timeout is not None and not select.select([fd], [], [], timeout)[0]:
            return None
        ch = os.read(fd, 1).decode("utf-8", "replace")
        if ch == "\x1b":
            # An arrow key sends two more bytes at once. Escape by itself
            # sends none, and must not wait for two more keys.
            if select.select([fd], [], [], 0.05)[0]:
                seq = os.read(fd, 2).decode("utf-8", "replace")
                return {"[A": "up", "[B": "down", "[C": "right", "[D": "left"}.get(seq, "esc")
            return "esc"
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
            # No keyboard any more (it used to ask again, for ever).
            print("\nThere is nothing to read answers from, so the installer has stopped.")
            sys.exit(1)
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
    narrows the list by label, and a long list is not read out at all
    until it has been narrowed, or asked for."""
    items = list(options)
    shown = items
    whole = False       # a long list was asked for in full
    while True:
        print()
        print(title)
        if filterable and len(shown) > LONG_LIST and not whole:
            got = ask_line(f"There are {len(shown)} to choose from. Type part of the name "
                           "and press Enter, or press Enter alone to hear them all",
                           allow_empty=True)
            if not got:
                whole = True
                continue
            match = [it for it in items if got.lower() in it[1].lower()]
            if match:
                shown = match
            else:
                print(f"Nothing has {got} in its name.")
            continue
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
            match = [it for it in items if got.lower() in it[1].lower()]
            if match:
                shown, whole = match, False
            else:
                print(f"Nothing has {got} in its name.")
        else:
            print("Please type a number from the list.")


def banner(title):
    line = "=" * len(title)
    print(f"\n{line}\n{title}\n{line}")


# ---------- 1. sound card ----------

# How long each sound card is tried for before the next one, and how many
# times they are all gone through. The same idea as the sound card chooser
# of an installed Sona: nobody can be asked to press a key for "next" on a
# card they can't hear.
CARD_SECONDS = 9
CARD_ROUNDS = 3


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


def use_card(name):
    """Everything plays through this sound card from now on, Fenrir's
    speech too: what is playing already is moved over to it."""
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    run(["pactl", "set-default-sink", name], check=False, **quiet)
    for line in out(["pactl", "list", "short", "sink-inputs"]).splitlines():
        stream = line.split()[0] if line.split() else ""
        if stream.isdigit():
            run(["pactl", "move-sink-input", stream, name], check=False, **quiet)


def volume(change):
    """Louder ("+5%") or softer ("-5%") on the card in use, and say where
    it is now."""
    run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", change], check=False,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    m = re.search(r"(\d+)%", out(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]))
    print(f"Volume {m.group(1)} percent." if m else "Volume changed.")


def pick_sound():
    """With more than one sound card: each is tried in turn, by itself,
    until Enter is pressed on one. Returns its name, or None when there
    was nothing to choose or nobody chose."""
    cards = sinks()
    if len(cards) < 2:
        return None
    first = out(["pactl", "get-default-sink"]).strip()
    banner("Sound card")
    print(f"This computer has {len(cards)} sound cards. Each one is tried in turn.")
    print("When you hear one clearly, press Enter.")
    time.sleep(7)       # time for that to be read, perhaps on a card nobody hears
    for _ in range(CARD_ROUNDS):
        for i, (name, desc) in enumerate(cards):
            use_card(name)
            time.sleep(0.5)
            print(f"\nSound card {i + 1} of {len(cards)}: {desc}. Press Enter to use this card.")
            end = time.monotonic() + CARD_SECONDS
            while time.monotonic() < end:
                key = get_key(end - time.monotonic())
                if key is None:         # nobody pressed anything: the next card
                    break
                if key == "enter":
                    print(f"Using {desc}.")
                    return name
                if key in ("+", "="):
                    volume("+5%")
                    end = time.monotonic() + CARD_SECONDS
                elif key in ("-", "_"):
                    volume("-5%")
                    end = time.monotonic() + CARD_SECONDS
                elif key in ("n", "N", "right", "down", " "):
                    break
    if first:
        use_card(first)
    print("\nNo sound card was chosen, so the sound stays as it was.")
    return None


# ---------- 2. voice ----------

# How long Fenrir is given to be ready again after it is started in
# another voice, before the next line is written for it to read.
FENRIR_SECONDS = 4


def set_voice(module):
    """Fenrir speaks in this voice from now on. It takes the voice from
    VOICE_FILE when it starts, so the voice is written there and Fenrir is
    started again. (The file belongs to root. Written without sudo, it was
    never written, the error was passed over, and Fenrir kept its voice.)
    The screen is cleared first, so that Fenrir has nothing old to read
    out again in the new voice."""
    if DRY_RUN:
        return
    print("\033[2J\033[H", end="", flush=True)
    try:
        run(["tee", VOICE_FILE], root=True, input=(module + "\n").encode(),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run(["systemctl", "restart", "fenrir"], root=True, check=False,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        return
    time.sleep(FENRIR_SECONDS)


def pick_voice():
    banner("Voice")
    print("Sona has three voices. Press Enter to keep the voice you are hearing,")
    print("or N to hear the next one. Plus and minus change the volume.")
    i = 0
    speaking = VOICES[0][0]         # the voice Fenrir starts with (netinst.nix)
    while True:
        module, name = VOICES[i]
        if module != speaking:
            set_voice(module)
            speaking = module
        print(f"\nVoice {i + 1} of {len(VOICES)}: {name}. "
              "Enter keeps this voice. N is the next voice.")
        while True:
            key = get_key()
            if key == "enter":
                print(f"Using {name}.")
                return module
            if key in ("n", "N", "right", "down"):
                i = (i + 1) % len(VOICES)
                break
            if key in ("p", "P", "left", "up"):
                i = (i - 1) % len(VOICES)
                break
            if key in ("+", "="):
                volume("+5%")
            elif key in ("-", "_"):
                volume("-5%")


# ---------- 3. network ----------

def online():
    """True if the internet can be reached (needed to pull Sona)."""
    for host in ("cache.nixos.org", "github.com"):
        try:
            with socket.create_connection((host, 443), timeout=4):
                return True
        except OSError:
            continue
    return False


def has_wifi():
    """Whether this computer has Wi-Fi that NetworkManager can use."""
    return "wifi" in out(["nmcli", "-t", "-f", "TYPE", "device"]).split()


def wifi_state():
    """What NetworkManager says of the Wi-Fi card: "disconnected" when it
    is ready to look for networks, "unavailable" when it is there but
    can't be used, "" when there is none."""
    for line in out(["nmcli", "-t", "-f", "TYPE,STATE", "device"]).splitlines():
        kind, _, state = line.partition(":")
        if kind == "wifi":
            return state
    return ""


def nmcli_fields(line):
    """The fields of one line of "nmcli -t". They are parted by colons, and
    a colon inside a field (a network's name can have one) has a backslash
    in front of it."""
    return [re.sub(r"\\(.)", r"\1", field) for field in re.split(r"(?<!\\):", line)]


def quietly(cmd):
    """A harmless command as root, with nothing shown."""
    run(cmd, root=True, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wifi_list():
    """Wi-Fi networks in range: [(ssid, signal, secured)]."""
    # Switched on first. Some laptops remember "Wi-Fi off" (flight mode)
    # from the system that ran before, and a card that is off finds nothing.
    quietly(["rfkill", "unblock", "wifi"])
    quietly(["nmcli", "radio", "wifi", "on"])
    # A card that has just been switched on, or whose driver has only now
    # finished loading, needs a moment before it can look.
    for _ in range(8):
        if DRY_RUN or wifi_state() not in ("unavailable", ""):
            break
        time.sleep(1)
    # Looking takes a few seconds, more on cards with three bands. The
    # list is read until it has something in it, for up to twenty seconds:
    # three seconds, as it was, was too short for many real cards.
    def read():
        # One line a network. A network with several access points, or on
        # several bands, is listed once for each: the strongest is kept.
        found = {}
        for line in out(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY",
                         "device", "wifi", "list", "--rescan", "no"]).splitlines():
            parts = nmcli_fields(line)
            if len(parts) < 3 or not parts[0]:
                continue
            signal = int(parts[1]) if parts[1].isdigit() else 0
            if parts[0] not in found or signal > int(found[parts[0]][1] or 0):
                found[parts[0]] = (parts[0], str(signal), bool(parts[2].strip()))
        return list(found.values())

    nets = []
    for turn in range(7):
        if turn in (0, 3):
            quietly(["nmcli", "device", "wifi", "rescan"])
        time.sleep(3 if turn else 2)
        nets = read()
        if nets or DRY_RUN:
            break
    if nets and not DRY_RUN:
        # The first networks to show are the nearest band's. A moment
        # more, and the rest are there too.
        time.sleep(2)
        nets = read() or nets
    nets.sort(key=lambda n: int(n[1] or 0), reverse=True)
    return nets


def wifi_trouble():
    """Why a Wi-Fi card that is there can't find any network, in a sentence
    someone can act on, or "" when nothing is known to be wrong with it."""
    if "Hard blocked: yes" in out(["rfkill", "list", "wifi"]):
        return ("Wi-Fi is switched off on this computer itself, by a switch on its side "
                "or a key on the keyboard, often a function key with an aeroplane or an "
                "aerial on it. Switch it on, then look again.")
    r = run(["journalctl", "-k", "-b", "--no-pager", "-q"], root=True, check=False,
            capture=True)
    missing = sorted(set(re.findall(r"Direct firmware load for (\S+) failed",
                                    r.stdout or "")))
    wifi_words = ("wifi", "wl", "ath", "rtw", "rtl", "brcm", "mt7", "mwifiex", "iwl")
    missing = [name for name in missing if any(w in name.lower() for w in wifi_words)]
    if missing and wifi_state() == "unavailable":
        return ("This Wi-Fi card needs a file the installer does not have: "
                + ", ".join(missing[:3]) + ". Use a network cable, or a phone that "
                "shares its internet over a USB cable.")
    if wifi_state() == "unavailable":
        return ("The Wi-Fi card was found, but it can't be used. Use a network cable, or "
                "a phone that shares its internet over a USB cable.")
    return ""


ANYWAY = "Carry on anyway? The install needs the internet, so this will probably fail"


def connect_network():
    banner("Network")
    # Said first: finding out can take some seconds, with nothing to hear.
    print("Checking for the internet.")
    told = False
    while True:
        # Looked at afresh each time round, so that a network cable plugged
        # in meanwhile is found. (It only ever looked for Wi-Fi again.)
        if online():
            print("The internet is reachable. Good.")
            return
        if not told:
            print("No internet yet.")
            told = True
        if not has_wifi():
            print("This computer has no Wi-Fi the installer can use. Plug in a network cable.")
            if ask_yes("Look for the internet again?", default=True):
                continue
            if ask_yes(ANYWAY, default=False):
                return
            continue
        print("Looking for Wi-Fi networks.")
        nets = wifi_list()
        if not nets:
            print(wifi_trouble() or
                  "No Wi-Fi networks found. If you have a network cable, plug it in.")
            if ask_yes("Look again?", default=True):
                continue
            if ask_yes(ANYWAY, default=False):
                return
            continue
        # The strongest ones only: in a block of flats there can be fifty.
        options = [(n, f"{n[0]}, signal {n[1]}, {'locked' if n[2] else 'open'}")
                   for n in nets[:LONG_LIST - 1]]
        options.append((None, "Look again"))
        choice = menu("Wi-Fi networks, strongest first:", options)
        if choice is None:
            continue
        ssid, _, secured = choice
        cmd = ["nmcli", "device", "wifi", "connect", ssid]
        if secured:
            print("Nothing is shown or spoken while you type the password.")
            cmd += ["password", ask_secret(f"Password for {ssid}")]
        print(f"Connecting to {ssid}.")
        r = run(cmd, root=True, check=False, capture=True)
        if r.returncode != 0:
            said = (r.stdout or "").strip()
            if secured and re.search(r"secrets were required|password|802-1x|psk", said, re.I):
                print("That didn't connect: the password was not accepted. Try again.")
            else:
                # (A mistyped password does not always come back as one:
                # some networks just stop answering.)
                print("That didn't connect. " + ("If the password may have been mistyped, "
                      "try it again. " if secured else "Try again. ")
                      + "What the network program said:")
                if said:
                    print(said[:300])
            # What NetworkManager noted down for this try is forgotten, so
            # that the next try starts afresh with the new password.
            quietly(["nmcli", "connection", "delete", "id", ssid])
            continue
        # On the network now. Getting an address, and with it the
        # internet, can take some seconds more.
        for _ in range(8):
            if DRY_RUN or online():
                print("Connected.")
                return
            time.sleep(2)
        print(f"Connected to {ssid}, but the internet can't be reached through it. "
              "It may want a sign-in page, which the installer can't show. "
              "Choose another network, or use a network cable.")


# Sona is fetched from GitHub, and GitHub answers only 60 requests an hour
# from one internet address that has not signed in. One install makes
# about twenty. An address shared with other people (many home connections
# are), or a second try soon after a first, can have none left: then the
# install fails, and it failed after the disk had been erased. So it is
# looked at before the disk step. (Asking how many are left is free.)
GITHUB_NEEDS = 25


def github_wait():
    """How many seconds until GitHub will answer enough requests from this
    address; 0 if it will now, or if that can't be found out."""
    try:
        with urllib.request.urlopen("https://api.github.com/rate_limit", timeout=8) as reply:
            core = json.load(reply)["resources"]["core"]
        if int(core["remaining"]) >= GITHUB_NEEDS:
            return 0
        return max(60, int(core["reset"] - time.time()))
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def check_github():
    while not DRY_RUN:
        wait = github_wait()
        if not wait:
            return
        minutes = wait // 60 + 1
        print(f"\nSona is fetched from GitHub, and GitHub answers only so many requests an "
              "hour from one internet address. This address has used nearly all of them. "
              f"In about {minutes} minute{'' if minutes == 1 else 's'} it starts afresh.")
        print("Nothing on this computer has been changed. Wait, then press Enter to look")
        print("again. Or type go and press Enter to carry on now, which will probably fail.")
        if ask_line("Enter to look again, or go", allow_empty=True).lower() == "go":
            return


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
    city = menu(f"Which city in {region.replace('_', ' ')} is in your time zone? "
                "For example a big city near you.",
                [(z, z.split("/", 1)[1].replace("_", " ")) for z in sorted(cities)],
                filterable=True)
    print(f"Time zone: {city.split('/', 1)[1].replace('_', ' ')}.")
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
    print("Nothing is shown or spoken while you type a password.")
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
    print("\nErasing the disk and preparing it.")
    run(["wipefs", "-a", dev], root=True, check=False, quiet=True)
    run(["parted", "-s", dev, "mklabel", "gpt"], root=True, quiet=True)
    if uefi():
        run(["parted", "-s", dev, "mkpart", "ESP", "fat32", "1MiB", "513MiB"], root=True,
            quiet=True)
        run(["parted", "-s", dev, "set", "1", "esp", "on"], root=True, quiet=True)
        run(["parted", "-s", dev, "mkpart", "root", "ext4", "513MiB", "100%"], root=True,
            quiet=True)
        esp, rootp = part(dev, 1), part(dev, 2)
        time.sleep(2)
        run(["mkfs.fat", "-F", "32", "-n", "BOOT", esp], root=True, quiet=True)
        run(["mkfs.ext4", "-F", "-L", "nixos", rootp], root=True, quiet=True)
        return esp, rootp
    # Old BIOS computers: a tiny BIOS-boot partition for GRUB, then root.
    run(["parted", "-s", dev, "mkpart", "bios", "1MiB", "2MiB"], root=True, quiet=True)
    run(["parted", "-s", dev, "set", "1", "bios_grub", "on"], root=True, quiet=True)
    run(["parted", "-s", dev, "mkpart", "root", "ext4", "2MiB", "100%"], root=True,
        quiet=True)
    rootp = part(dev, 2)
    time.sleep(2)
    run(["mkfs.ext4", "-F", "-L", "nixos", rootp], root=True, quiet=True)
    return None, rootp


def pick_disk():
    banner("Disk")
    found = disks()
    if not found:
        print("No disks were found to install on.")
        sys.exit(1)
    print("WARNING: the disk you choose will be completely erased.")
    dev = menu("Which disk should Sona be installed on?", found)
    what = dict(found)[dev]
    size = disk_bytes(dev)
    if 0 < size < MIN_BYTES:
        print("\nThis disk is smaller than 50 gigabytes. Sona needs about 35 while it "
              "installs and 22 afterwards, and updates need room on top of that, so "
              "the install will probably run out of space.")
        if not ask_yes("Use it anyway?", default=False):
            return pick_disk()
    print(f"\nEverything on this disk will be erased: {what}.")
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


def hardware_json():
    """What goes into the new computer's sona-hardware.json, as text, or
    "" for nothing: so far, Broadcom's Wi-Fi driver, when it is what this
    computer's Wi-Fi is running on now (many Intel Macs). Sona Manager's
    Hardware category keeps the same file afterwards."""
    finder = os.path.join(SHARE, "sona-hardware.py")
    if DRY_RUN or not os.path.exists(finder):
        return ""
    found = out(["python3", "-I", finder, "--json"]).strip()
    try:
        return found if json.loads(found) else ""
    except ValueError:
        return ""


# Next to Windows (the Sona Linux Installer for Windows, see
# sona_fromwindows.py): Windows' own EFI partition is often only 100 MB,
# too small for Sona's kernels, so only the boot menu goes there (/efi)
# and the kernels go on a partition of Sona's own (/boot, an "XBOOTLDR"
# partition, which the boot menu finds by itself). The boot menu offers
# Windows too: it finds Windows Boot Manager on the same EFI partition.
BOOT_NEXT_TO_WINDOWS = (
    '  boot.loader.systemd-boot.enable = true;\n'
    '  boot.loader.efi.canTouchEfiVariables = true;\n'
    '  # Next to Windows: the boot menu is on Windows\' EFI partition (/efi),\n'
    '  # Sona\'s kernels on a partition of their own (/boot).\n'
    '  boot.loader.efi.efiSysMountPoint = "/efi";\n'
    '  boot.loader.systemd-boot.xbootldrMountPoint = "/boot";\n'
    '  boot.loader.systemd-boot.configurationLimit = 10;\n')

LOCALE_RE = re.compile(r"^[a-z]{2,3}_[A-Z]{2}\.UTF-8$")


def write_config(mnt, host, tz, keymap, full, user, pwhash, boot=None,
                 locale="en_US.UTF-8"):
    nixdir = os.path.join(mnt, "etc/nixos")
    extras = hardware_extras()
    extras = ("\n" + extras + "\n") if extras and "(nothing" not in extras else ""
    if not LOCALE_RE.match(locale or ""):
        locale = "en_US.UTF-8"
    if boot:
        pass
    elif uefi():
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
  i18n.defaultLocale = "{locale}";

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
    extra = hardware_json()
    if extra:
        _write_root(os.path.join(nixdir, "sona-hardware.json"), extra + "\n")


def _write_root(path, text):
    """Write a file as root (the new /etc/nixos is owned by root)."""
    run(["tee", path], root=True, check=True, input=text.encode(),
        stdout=subprocess.DEVNULL)


def progress():
    """How far the install is: how many parts of Sona have been fetched
    and how many built so far, counted from what the tools wrote to LOG."""
    fetched = built = 0
    try:
        with open(LOG, "rb") as log:
            for line in log:
                if line.startswith(b"copying path "):
                    fetched += 1
                elif line.startswith(b"building '"):
                    built += 1
    except OSError:
        pass
    return fetched, built


def install(mnt):
    banner("Installing Sona")
    print("Downloading and installing Sona from the internet. This takes a while:")
    print("from ten minutes on a fast computer to an hour or more on a slow one.")
    print("Once a minute you are told how far it is.")
    nixdir = os.path.join(mnt, "etc/nixos")
    # Lock the flake once, now, so nixos-install doesn't write flake.lock
    # while it builds: that would change this folder underneath Nix, which
    # then refuses it with a "NAR hash mismatch".
    run(["nix", "flake", "lock", nixdir], root=True, check=False, quiet=True)
    flake = nixdir + "#sona"
    cmd = ["sudo", "nixos-install", "--no-root-passwd", "--flake", flake]
    if DRY_RUN:
        print("    would run:", " ".join(cmd))
        return True
    with open(LOG, "ab") as log:
        log.write(("\n$ " + " ".join(cmd) + "\n").encode())
        log.flush()
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT)
        start = time.time()
        while proc.poll() is None:
            # One short line a minute, so that it is never silent for long
            # and never more than Fenrir can read before the next one.
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                mins = int((time.time() - start) / 60)
                fetched, built = progress()
                print(f"Still installing. {mins} minute{'' if mins == 1 else 's'} so far. "
                      f"{fetched} parts fetched, {built} built.")
    if proc.returncode != 0:
        return False
    # What was only needed to build Sona (compilers and the like) is
    # cleared away: 12 gigabytes on a test install. If this fails
    # nothing is lost; Sona's own weekly cleaning does it later.
    print("Tidying up: removing what was only needed while installing.")
    try:
        run(["nixos-enter", "--root", mnt, "-c", "nix-collect-garbage"], root=True,
            check=False, quiet=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return True


# ---------- putting it together ----------

def main():
    global DRY_RUN
    args = sys.argv[1:]
    if "--check" in args:
        return self_check()
    DRY_RUN = "--dry-run" in args

    # Started by the Sona Linux Installer for Windows: its answers are
    # used, and nothing it already asked is asked again
    # (sona_fromwindows.py). If they can't be used, the questions below
    # are asked as usual.
    sys.path.insert(0, SHARE)
    import sona_fromwindows
    if sona_fromwindows.from_windows() and not DRY_RUN:
        if sona_fromwindows.run(sys.modules[__name__]):
            return

    # The sound card comes before the welcome: whoever could not hear the
    # first card hears the welcome once they have found one they can.
    pick_sound()

    banner("Welcome to the Sona network installer")
    print("This installs Sona onto this computer over the internet. It will")
    print("ask a few questions. You can leave at any time with Control+C. Until")
    print("the disk step, nothing is changed.")

    pick_voice()
    connect_network()
    tz = pick_timezone()
    keymap = pick_keymap()
    host = pick_hostname()
    full, user, password = pick_account()
    check_github()
    dev = pick_disk()
    os.environ["SONA_DISK"] = dev

    if not DRY_RUN:
        try:
            esp, rootp = partition_disk(dev)
            run(["mount", rootp, "/mnt"], root=True, quiet=True)
            if esp:
                run(["mkdir", "-p", "/mnt/boot"], root=True, quiet=True)
                run(["mount", esp, "/mnt/boot"], root=True, quiet=True)
            print("Looking at this computer's hardware.")
            run(["nixos-generate-config", "--root", "/mnt"], root=True, quiet=True)
        except subprocess.CalledProcessError:
            give_up("The disk could not be prepared.")
    else:
        partition_disk(dev)

    pwhash = hashed(password) if not DRY_RUN else "DRY-RUN-HASH"
    try:
        write_config("/mnt", host, tz, keymap, full, user, pwhash)
    except (OSError, subprocess.CalledProcessError):
        give_up("The settings for the new system could not be written.")

    if not install("/mnt"):
        why = "Sona could not be installed. Nothing on this computer starts Sona yet."
        if any("HTTP error 403" in line for line in last_lines(40)):
            why += (" GitHub refused: it answers only so many requests an hour from one "
                    "internet address. Wait an hour, then start the installer again.")
        give_up(why)

    banner("Sona is installed")
    print("Sona is installed on this computer. When the computer restarts, take")
    print("out the installer, and Sona starts and talks.")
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
