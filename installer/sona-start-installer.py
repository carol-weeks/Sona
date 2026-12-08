#!/usr/bin/env python3
# sona-start-installer: what "Install Sona" runs on the live disc, from the
# menu and when the disc starts.
#
# Installing Sona needs the internet: the new computer's system has parts
# the disc doesn't carry, and the installer (Calamares) refuses to go on
# without it. Calamares has no Wi-Fi page of its own. So this comes first.
# When the internet already works (a network cable, or Wi-Fi joined
# before), it starts the installer at once and shows nothing. When it
# doesn't, it opens a small window, "Connect to the internet", with the
# Wi-Fi networks in range: choose one, type its password, and the
# installer starts as soon as the internet works. Plugging in a network
# cable while the window is open does the same.
#
#   sona-start-installer [COMMAND...]   COMMAND is what starts the
#                                       installer: pkexec calamares if left out
#
# It uses the live desktop's own NetworkManager, through nmcli, and nothing
# else. The Wi-Fi part follows what the network installer learned on real
# laptops: a card that was just switched on, or has three bands, needs up
# to twenty seconds before its networks show; Wi-Fi left off (flight mode)
# is switched on; a card that can't be used is said in words someone can
# act on; a wrong password is told apart from a network that has no
# internet and from one that took too long; and network names with a colon
# in them are read whole. NetworkManager that doesn't answer for a moment
# is waited for, and said, instead of being taken for "no Wi-Fi card".
#
# The window is the person's only way on, so it has to work with Linda:
# the focus starts on the list of networks, every control has a name and a
# key (Alt+W, Alt+N, Alt+P, Alt+C, Alt+L), every wait says what it waits
# for and for how long (and every fifteen seconds that it still is), what
# happened while the person was in another window is said again when they
# come back, and the password is never shown or spoken. It works by mouse
# and touch too: a double click or the Connect button connects.

import os
import re
import socket
import subprocess
import sys
import threading
import time

INSTALLER = ["pkexec", "calamares"]

# Where the internet is looked for: where installing gets Sona's parts and
# Sona itself.
HOSTS = (("cache.nixos.org", 443), ("github.com", 443))

# How long the steps may take. Tests make the pauses short.
NM_WAIT = 10            # NetworkManager not answering: seconds to wait for it
CARD_WAIT = 10          # a card that isn't ready yet: seconds to wait for it
SCAN_TURNS = 7          # reading the list of networks: about 20 seconds
ONLINE_TURNS = 10       # waiting for the internet after joining: about 20 seconds
CONNECT_WAIT = 45       # nmcli's own time limit for joining
sleep = time.sleep

# The line in the list for a network that doesn't show its name.
HIDDEN = ("", 0, "hidden")


def quiet(_text):
    pass


# ---------- the network, through NetworkManager (nmcli) ----------

def run(cmd, timeout=30, stdin=None):
    """(exit code, what it printed, its errors) of a command, in plain
    English whatever the language. (124, "", why) when it took too long,
    (127, "", why) when it can't be run."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           timeout=timeout, input=stdin,
                           stdin=None if stdin is not None else subprocess.DEVNULL,
                           env=dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="C"))
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "it took too long"
    except OSError as e:
        return 127, "", str(e)


def out(cmd, timeout=30):
    return run(cmd, timeout)[1]


def nmcli_fields(line):
    """The fields of one line of "nmcli -t". They are parted by colons; a
    colon inside a field (a network's name can have one) has a backslash in
    front of it, and so has a backslash."""
    fields, cur, i = [], "", 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i + 1]
            i += 2
            continue
        if c == ":":
            fields.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    fields.append(cur)
    return fields


def online():
    """Whether the internet can be reached: what installing needs."""
    for host, port in HOSTS:
        try:
            with socket.create_connection((host, port), timeout=4):
                return True
        except OSError:
            continue
    return False


def nm_answering():
    """Whether NetworkManager answers. Just after the desktop starts, or
    while it restarts, it can be silent for some seconds."""
    code, said, _err = run(["nmcli", "-t", "-f", "RUNNING", "general"], timeout=10)
    return code == 0 and said.strip() == "running"


def wifi_state():
    """What NetworkManager says of the first Wi-Fi card: "disconnected" when
    it is ready to look for networks, "unavailable" when it is there but
    can't be used, "unmanaged", "connected" and so on; "" when there is no
    Wi-Fi card at all; None when NetworkManager didn't answer."""
    code, said, _err = run(["nmcli", "-t", "-f", "TYPE,STATE", "device"], timeout=10)
    if code != 0:
        return None
    for line in said.splitlines():
        f = nmcli_fields(line)
        if len(f) >= 2 and f[0] == "wifi":
            return f[1]
    return ""


def wifi_radio_on():
    return out(["nmcli", "radio", "wifi"], timeout=10).strip() == "enabled"


def switch_wifi_on(progress=quiet):
    """Some laptops remember Wi-Fi off (flight mode) from the system that
    ran before, and a card that is off finds nothing. NetworkManager lifts
    a soft block (rfkill) itself when it switches Wi-Fi on; rfkill is asked
    too, in case another program made the block. A switch or key on the
    computer itself (a hard block) can't be undone here: trouble() says so."""
    if wifi_radio_on():
        return
    progress("Wi-Fi was switched off. Switching it on.")
    run(["nmcli", "radio", "wifi", "on"], timeout=15)
    if not wifi_radio_on():
        run(["rfkill", "unblock", "wifi"], timeout=10)
        run(["nmcli", "radio", "wifi", "on"], timeout=15)


def read_networks():
    """[(name, signal 0-100, security)] in range, each name once (a network
    with several access points or bands is listed once for each; the
    strongest counts). Hidden networks, which have no name, are left out:
    the list's last line, Other network, is for them."""
    found = {}
    for line in out(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi",
                     "list", "--rescan", "no"], timeout=15).splitlines():
        f = nmcli_fields(line)
        if len(f) < 3 or not f[0]:
            continue
        signal = int(f[1]) if f[1].isdigit() else 0
        security = "" if f[2].strip() in ("", "--") else f[2].strip()
        if f[0] not in found or signal > found[f[0]][1]:
            found[f[0]] = (f[0], signal, security)
    return sorted(found.values(), key=lambda n: (-n[1], n[0].lower()))


def wait_for_nm(progress=quiet):
    if nm_answering():
        return True
    progress(f"The network program isn't answering yet. Waiting for it, up to {NM_WAIT} "
             "seconds.")
    for _ in range(NM_WAIT):
        sleep(1)
        if nm_answering():
            return True
    return False


def scan(progress=quiet):
    """The Wi-Fi networks in range, strongest first, looked for for up to
    about twenty seconds. Three seconds was too short for many real cards.
    progress is told each wait, in words to say."""
    if not wait_for_nm(progress):
        return []
    state = wifi_state()
    if state is None or state == "":
        # A USB card plugged in just now, or a driver still loading.
        progress(f"Waiting for a Wi-Fi card, up to {CARD_WAIT} seconds.")
        for _ in range(CARD_WAIT):
            sleep(1)
            state = wifi_state()
            if state:
                break
        if not state:
            return []
    switch_wifi_on(progress)
    # A card that has just been switched on, or whose driver has only now
    # finished loading, needs a moment before it can look.
    state = wifi_state()
    if state == "unavailable":
        progress(f"Waiting for the Wi-Fi card to be ready, up to {CARD_WAIT} seconds.")
        for _ in range(CARD_WAIT):
            sleep(1)
            state = wifi_state()
            if state != "unavailable":
                break
        if state == "unavailable":
            return []
    if state == "unmanaged":
        return []
    nets = []
    for turn in range(SCAN_TURNS):
        if turn in (0, 3):
            if turn == 3:
                progress("No networks yet. Looking again, up to ten seconds more.")
            run(["nmcli", "device", "wifi", "rescan"], timeout=15)
        sleep(3 if turn else 2)
        nets = read_networks()
        if nets:
            break
    if nets:
        # The first networks to show are the nearest band's. A moment more,
        # and the rest are there too.
        sleep(2)
        nets = read_networks() or nets
    return nets


def firmware_missing():
    """Wi-Fi firmware files the kernel asked for and didn't find."""
    text = out(["journalctl", "-k", "-b", "--no-pager", "-q"])
    missing = sorted(set(re.findall(r"Direct firmware load for (\S+) failed", text)))
    words = ("wifi", "wl", "ath", "rtw", "rtl", "brcm", "mt7", "mwifiex", "iwl")
    return [m for m in missing if any(w in m.lower() for w in words)]


def hard_blocked():
    """Whether Wi-Fi is switched off by a switch or key on the computer
    itself, which no program can switch back on."""
    base = "/sys/class/rfkill"
    try:
        names = os.listdir(base)
    except OSError:
        return False
    for name in names:
        try:
            with open(os.path.join(base, name, "type")) as f:
                kind = f.read().strip()
            with open(os.path.join(base, name, "hard")) as f:
                hard = f.read().strip()
        except OSError:
            continue
        if kind == "wlan" and hard == "1":
            return True
    return False


CABLE = "Use a network cable, or a phone that shares its internet over a USB cable."
LATER = " The installer starts by itself as soon as the internet works."


def trouble():
    """Why no Wi-Fi network can be found, in a sentence someone can act on."""
    if not nm_answering():
        return ("The network program isn't answering. Wait a moment, then press Look for "
                "networks again. " + CABLE + LATER)
    state = wifi_state()
    if not state:
        return "This computer has no Wi-Fi card that Sona can use. " + CABLE + LATER
    if hard_blocked():
        return ("Wi-Fi is switched off on this computer itself, by a switch on its side or "
                "a key on the keyboard, often a function key with an aeroplane or an aerial "
                "on it. Switch it on, then press Look for networks again.")
    if not wifi_radio_on():
        return ("Wi-Fi is switched off and couldn't be switched on. Press Look for networks "
                "again. If that doesn't help: " + CABLE)
    if state == "unavailable":
        missing = firmware_missing()
        if missing:
            return ("This Wi-Fi card needs a file the install disc doesn't have: "
                    + ", ".join(missing[:3]) + ". " + CABLE + LATER)
        return "The Wi-Fi card was found, but it can't be used. " + CABLE + LATER
    if state == "unmanaged":
        return "The Wi-Fi card is not looked after by the network program. " + CABLE + LATER
    return ("No Wi-Fi networks found. Move nearer to your router and press Look for "
            "networks again, or plug in a network cable. A network that doesn't show its "
            "name: choose Other network, at the end of the list.")


def signal_words(signal):
    if signal >= 67:
        return "strong signal"
    if signal >= 34:
        return "fair signal"
    return "weak signal"


def describe(net):
    """How a network is shown and read in the list."""
    if net == HIDDEN:
        return "Other network, one that doesn't show its name"
    name, signal, security = net
    if not security:
        lock = "open, no password"
    elif "802.1X" in security:
        lock = "needs a user name and password"
    else:
        lock = "secured"
    return f"{name}, {signal_words(signal)}, {lock}"


def needs_password(security):
    return bool(security) and security != "hidden" and "802.1X" not in security


def takes_password(security):
    """Whether the Password field is used for it: secured networks, and a
    hidden one (which may or may not have one)."""
    return needs_password(security) or security == "hidden"


def saved_names():
    names = set()
    for line in out(["nmcli", "-t", "-f", "NAME", "connection", "show"]).splitlines():
        f = nmcli_fields(line)
        if f and f[0]:
            names.add(f[0])
    return names


WRONG_PASSWORD = re.compile(r"secrets were required|password|802-1x|psk|"
                            r"no secrets|wrong key|authentication", re.I)
NOT_ANSWERING = re.compile(r"networkmanager is not running|could not create nmclient|"
                           r"not authorized|no such interface", re.I)
TOO_LONG = re.compile(r"timeout.{0,20}expired|timed out|took too long", re.I)


ASKED = "Passwords or encryption keys are required"


def join(cmd, password):
    """Run nmcli's connect. (exit code, its output, its errors, whether it
    asked for the password more than once). With --ask, nmcli prints its
    question each time NetworkManager wants the password; a second time
    means the first was turned down, and nmcli is stopped there."""
    env = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="C")
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, errors="replace", env=env)
    except OSError as e:
        return 127, "", str(e), False
    try:
        if password:
            p.stdin.write(password + "\n")
        p.stdin.close()
    except OSError:
        pass
    lines, errors, asked = [], [], [0]

    def read_out():
        for line in p.stdout:
            lines.append(line)
            if ASKED in line:
                asked[0] += 1
                if asked[0] >= 2:
                    p.terminate()

    def read_err():
        errors.append(p.stderr.read())
    readers = [threading.Thread(target=read_out, daemon=True),
               threading.Thread(target=read_err, daemon=True)]
    for t in readers:
        t.start()
    try:
        code = p.wait(timeout=CONNECT_WAIT + 15)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        code = 124
    for t in readers:
        t.join(5)
    return code, "".join(lines), "".join(errors), asked[0] >= 2


def connectivity():
    """NetworkManager's own word for the internet: full, limited, portal
    (a sign-in page wants you first), none or unknown."""
    return out(["nmcli", "-t", "networking", "connectivity", "check"], timeout=20).strip()


def connect(name, security, password=None, progress=quiet):
    """Join a Wi-Fi network, then wait for the internet through it.
    (True, what to say) when the internet works, (False, why not).
    progress is told each wait, in words to say."""
    hidden = security == "hidden"
    if "802.1X" in security:
        return False, (f"{name} needs a user name as well as a password, as work and school "
                       "networks do. The installer can't join those. Choose another network, "
                       "or use a network cable.")
    if not wait_for_nm(progress):
        return False, ("The network program isn't answering, so the network couldn't be "
                       "joined. Wait a moment and try again, or use a network cable.")
    if hidden:
        # NetworkManager only joins a hidden network it has seen answer to
        # its name: without this, nmcli says "No network with SSID" even
        # when it is right there.
        progress(f"Looking for {name}, up to ten seconds.")
        for turn in range(10):
            if turn in (0, 5):
                run(["nmcli", "device", "wifi", "rescan", "ssid", name], timeout=15)
            sleep(1)
            if any(n[0] == name for n in read_networks()):
                break
    progress(f"Joining {name}. This can take up to {CONNECT_WAIT} seconds.")
    before = saved_names()
    cmd = ["nmcli", "--wait", str(CONNECT_WAIT)]
    if password:
        # The password goes in through nmcli's question, not on its command
        # line, where every program could read it.
        cmd += ["--ask"]
    cmd += ["device", "wifi", "connect", name]
    if hidden:
        cmd += ["hidden", "yes"]
    code, said, err, asked_again = join(cmd, password)
    if asked_again:
        # NetworkManager asked for the password a second time: the network
        # turned the first one down. (Left alone, nmcli goes on asking
        # until its time is up, and then only says "Timeout".)
        if name not in before and name in saved_names():
            run(["nmcli", "connection", "delete", "id", name], timeout=15)
        return False, (f"Couldn't join {name}: the password was not accepted. "
                       "Check it and try again.")
    if code != 0:
        # Only nmcli's errors are looked at. With --ask it also prints its
        # question ("Passwords or encryption keys are required ...
        # Password (802-11-wireless-security.psk):"), every time, which
        # would read as a wrong password whatever really happened.
        text = "\n".join([err] + [ln for ln in said.splitlines()
                                  if ln.lstrip().startswith("Error")]).strip()
        # What NetworkManager noted down for this try is forgotten, so that
        # the next try starts afresh with the new password. (Only if this
        # try made it: one that was there before is left alone.)
        if name not in before and name in saved_names():
            run(["nmcli", "connection", "delete", "id", name], timeout=15)
        # nmcli says "Error: Timeout 45 sec expired." (exit code 3).
        if code in (3, 124) or (TOO_LONG.search(text) and not WRONG_PASSWORD.search(text)):
            # (A mistyped password does not always come back as one: some
            # networks just stop answering.)
            return False, (f"Joining {name} took too long, more than {CONNECT_WAIT} seconds. "
                           + ("If the password may have been mistyped, type it again. "
                              if password else "")
                           + "Or move nearer to the router and try again, or choose another "
                           "network.")
        if code == 8 or NOT_ANSWERING.search(text):
            return False, ("The network program isn't answering, so the network couldn't be "
                           "joined. Wait a moment and try again, or use a network cable.")
        if hidden and re.search(r"no network with ssid|not found|no suitable", text, re.I):
            return False, (f"No network called {name} answered. Check the name, which must "
                           "be typed exactly, with capitals as they are, and try again.")
        if re.search(r"no network with ssid", text, re.I):
            return False, (f"{name} can't be found any more. Press Look for networks "
                           "again.")
        if (needs_password(security) or hidden) and WRONG_PASSWORD.search(text):
            if not password:
                return False, f"{name} needs a password. Type it, then press Connect."
            return False, (f"Couldn't join {name}: the password was not accepted. "
                           "Check it and try again.")
        last = [ln.strip() for ln in text.splitlines() if ln.strip()]
        why = last[-1].removeprefix("Error: ").rstrip(".") if last else "no reason was given"
        hint = (" If the password may have been mistyped, try it again."
                if password else "")
        return False, f"Couldn't join {name}: {why}.{hint}"
    # On the network now. Getting an address, and with it the internet, can
    # take some seconds more.
    progress(f"Joined {name}. Waiting for the internet, up to {ONLINE_TURNS * 2} seconds.")
    for _ in range(ONLINE_TURNS):
        if online():
            return True, f"Connected to {name}. The internet works."
        sleep(2)
    if connectivity() == "portal":
        return False, (f"Joined {name}, but it wants you to sign in on a web page first, "
                       "which the installer can't show. Choose another network, or use a "
                       "network cable.")
    return False, (f"Joined {name}, but the internet can't be reached through it. "
                   "Choose another network, or use a network cable.")


# ---------- the window ----------

INTRO = ("Installing Sona needs the internet. Choose your Wi-Fi network in the list "
         "and press Enter, then type its password. Or plug in a network cable. The "
         "installer starts as soon as the internet works. Escape cancels.")


def window_main(installer):
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    class Window(Gtk.Window):
        def __init__(self):
            super().__init__(title="Connect to the internet to install Sona")
            self.go = False
            self.busy = False
            self.doing = ""          # what is being waited for, for "Still ..."
            self.heard = True        # whether the last thing said was heard
            self.last = ""
            self.away = False        # whether the window lost the focus since
            self.watching = False
            self.set_default_size(600, 500)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.connect("delete-event", lambda *_: self.cancel() or True)
            self.connect("key-press-event", self.on_key)
            self.connect("notify::is-active", self.on_active)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.set_border_width(12)
            self.add(box)

            self.intro = Gtk.Label(xalign=0)
            self.intro.set_line_wrap(True)
            self.intro.set_text(INTRO)
            box.pack_start(self.intro, False, False, 0)

            label = Gtk.Label(label="_Wi-Fi networks, strongest first:", xalign=0,
                              use_underline=True)
            box.pack_start(label, False, False, 0)
            self.list = Gtk.ListBox()
            self.list.set_selection_mode(Gtk.SelectionMode.BROWSE)
            # A double click, a double tap or Enter joins; one click or tap
            # only chooses, so that touching a network doesn't join it.
            self.list.set_activate_on_single_click(False)
            self.list.connect("row-activated", lambda *_: self.on_connect())
            self.list.connect("row-selected", lambda *_: self.on_choose())
            self.list.get_accessible().set_name("Wi-Fi networks")
            label.set_mnemonic_widget(self.list)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.add(self.list)
            box.pack_start(scroll, True, True, 0)

            grid = Gtk.Grid(column_spacing=8, row_spacing=8)
            nlabel = Gtk.Label(label="Network _name:", use_underline=True, xalign=0)
            self.name = Gtk.Entry()
            self.name.set_hexpand(True)
            self.name.get_accessible().set_name("Network name")
            self.name.connect("activate", lambda *_: self.on_connect())
            nlabel.set_mnemonic_widget(self.name)
            plabel = Gtk.Label(label="_Password:", use_underline=True, xalign=0)
            self.password = Gtk.Entry()
            self.password.set_hexpand(True)
            # Never shown and never spoken: a screen reader reads a hidden
            # entry's letters as stars, or not at all.
            self.password.set_visibility(False)
            self.password.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            self.password.connect("activate", lambda *_: self.on_connect())
            self.password.get_accessible().set_name("Password")
            plabel.set_mnemonic_widget(self.password)
            grid.attach(nlabel, 0, 0, 1, 1)
            grid.attach(self.name, 1, 0, 1, 1)
            grid.attach(plabel, 0, 1, 1, 1)
            grid.attach(self.password, 1, 1, 1, 1)
            box.pack_start(grid, False, False, 0)

            buttons = Gtk.Box(spacing=8)
            self.connect_button = Gtk.Button.new_with_mnemonic("_Connect")
            self.connect_button.connect("clicked", lambda *_: self.on_connect())
            self.look_button = Gtk.Button.new_with_mnemonic("_Look for networks again")
            self.look_button.connect("clicked", lambda *_: self.look())
            self.cancel_button = Gtk.Button.new_with_mnemonic("Cancel installing")
            self.cancel_button.connect("clicked", lambda *_: self.cancel())
            for b in (self.connect_button, self.look_button, self.cancel_button):
                b.set_size_request(-1, 44)       # big enough for a finger
                buttons.pack_start(b, False, False, 0)
            box.pack_start(buttons, False, False, 0)

            self.status = Gtk.Label(xalign=0)
            self.status.set_line_wrap(True)
            box.pack_start(self.status, False, False, 0)

            self.placeholder("Looking for Wi-Fi networks.")
            self.show_all()
            self.on_choose()
            self.focus_list()
            # Said after the window's name and the focused line.
            GLib.timeout_add(1500, lambda: self.say(INTRO) and False)
            GLib.timeout_add(1600, lambda: self.look() and False)
            # A network cable plugged in meanwhile counts too.
            GLib.timeout_add_seconds(5, self.watch)
            # Every wait says, every fifteen seconds, that it still waits.
            GLib.timeout_add_seconds(15, self.still)

        # ----- speech -----
        def say(self, text):
            self.status.set_text(text)
            self.last = text
            self.heard = self.is_active()
            try:
                self.get_accessible().emit("announcement", text)
            except TypeError:
                # This computer's ATK can't announce: Speech Dispatcher says it.
                try:
                    subprocess.Popen(["spd-say", "-P", "message", "--", text],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError:
                    pass

        def progress(self, text):
            """From the working thread: a wait has begun."""
            def show():
                self.doing = text
                self.say(text)
                return False
            GLib.idle_add(show)

        def still(self):
            if self.go:
                return False
            if self.busy and self.doing:
                self.say("Still waiting" + self.waiting_for() + ".")
            return True

        def waiting_for(self):
            """What is being waited for, without "This can take up to ..."
            each time: " for the internet", or ". Joining Home". (". " and
            not ".": a network's name can have a full stop in it.)"""
            found = re.search(r"[Ww]aiting for ([^,.]+)", self.doing)
            if found:
                return " for " + found.group(1)
            return ". " + self.doing.split(". ")[0].rstrip(".")

        def please_wait(self):
            self.say("Please wait" + self.waiting_for() + ".")

        def on_active(self, *_):
            # Back from another window (the live disc's welcome tour opens
            # at the same time, and often on top): where things stand is
            # said again, after the window's name and the focused line. What
            # was said while away would be lost, and so would what was said
            # before the screen reader had started.
            if not self.is_active():
                self.away = True
                return
            if (self.away or not self.heard) and self.last:
                self.away = False
                # Not when the focused line says it already (a line that
                # says why no network was found).
                f = self.get_focus()
                if isinstance(f, Gtk.ListBoxRow) and f.get_accessible().get_name() == self.last:
                    return
                GLib.timeout_add(700, lambda: self.say(self.last) and False)

        # ----- the list -----
        def focus_list(self):
            r = self.list.get_selected_row() or self.list.get_row_at_index(0)
            if r:
                r.grab_focus()

        def list_has_focus(self):
            f = self.get_focus()
            return f is None or f is self.list or (isinstance(f, Gtk.ListBoxRow)
                                                   and f.get_parent() is self.list)

        def add_row(self, text, net):
            r = Gtk.ListBoxRow()
            lab = Gtk.Label(label=text, xalign=0)
            lab.set_margin_top(6)
            lab.set_margin_bottom(6)
            r.add(lab)
            r.get_accessible().set_name(text)
            r.net = net
            self.list.add(r)
            r.show_all()
            return r

        def placeholder(self, text):
            focus = self.list_has_focus()
            for child in self.list.get_children():
                self.list.remove(child)
            self.list.select_row(self.add_row(text, None))
            if focus:
                self.focus_list()

        def fill(self, nets):
            focus = self.list_has_focus()
            for child in self.list.get_children():
                self.list.remove(child)
            for net in nets:
                self.add_row(describe(net), net)
            first = self.list.get_row_at_index(0)
            if first:
                self.list.select_row(first)
                if focus:
                    first.grab_focus()

        def chosen(self):
            r = self.list.get_selected_row()
            return getattr(r, "net", None) if r else None

        def on_choose(self):
            # Nothing is greyed out while something is going on: a control
            # that goes grey under the focus is read as "unavailable" and
            # the focus jumps. Pressing it then says what is being waited for.
            net = self.chosen()
            self.name.set_sensitive(net == HIDDEN)
            self.password.set_sensitive(bool(net) and takes_password(net[2]))
            self.connect_button.set_sensitive(bool(net))

        def set_busy(self, busy):
            self.busy = busy
            if not busy:
                self.doing = ""

        def look(self):
            if self.go:
                return
            if self.busy:
                self.please_wait()
                return
            self.set_busy(True)
            self.placeholder("Looking for Wi-Fi networks.")
            self.doing = "Looking for Wi-Fi networks."
            self.say("Looking for Wi-Fi networks. This can take up to twenty seconds.")

            def work():
                nets = scan(self.progress)
                why = "" if nets else trouble()
                # Other network is offered whenever there is a card to use.
                card = wifi_state() not in (None, "", "unavailable", "unmanaged")
                GLib.idle_add(done, nets, why, card)

            def done(nets, why, card):
                self.set_busy(False)
                if self.go:
                    return False
                if nets or card:
                    self.fill(list(nets) + [HIDDEN])
                    self.on_choose()
                if nets:
                    self.say(f"Found {len(nets)} Wi-Fi network{'s' if len(nets) != 1 else ''}. "
                             f"The first is {describe(nets[0])}.")
                else:
                    if not card:
                        self.placeholder(why)
                        self.on_choose()
                    self.say(why)
                return False
            threading.Thread(target=work, daemon=True).start()

        def on_connect(self):
            if self.go:
                return
            if self.busy:
                self.please_wait()
                return
            net = self.chosen()
            if not net:
                self.say("There is no network to join. Press Look for networks again, "
                         "or plug in a network cable.")
                return
            name, _signal, security = net
            if net == HIDDEN:
                name = self.name.get_text().strip()
                if not name:
                    self.name.grab_focus()
                    self.say("Type the network's name, exactly as it is written, then its "
                             "password if it has one, then press Enter.")
                    return
            password = self.password.get_text() if takes_password(security) else None
            if needs_password(security) and not password:
                self.password.grab_focus()
                self.say(f"Type the password for {name}, then press Enter.")
                return
            self.set_busy(True)
            self.doing = f"Joining {name}."

            def work():
                ok, said = connect(name, security, password or None, self.progress)
                GLib.idle_add(done, ok, said)

            def done(ok, said):
                self.set_busy(False)
                if ok:
                    self.ready(said)
                    return False
                self.say(said)
                if takes_password(security) and "password" in said:
                    self.password.set_text("")
                    self.password.grab_focus()
                elif net == HIDDEN and "called" in said:
                    self.name.grab_focus()
                else:
                    self.focus_list()
                return False
            threading.Thread(target=work, daemon=True).start()

        def watch(self):
            """Every five seconds, when nothing else is going on: does the
            internet work now (a cable plugged in)?"""
            if self.go:
                return False
            if self.busy or self.watching:
                return True
            self.watching = True

            def work():
                is_online = online()
                GLib.idle_add(done, is_online)

            def done(is_online):
                self.watching = False
                if is_online and not self.busy and not self.go:
                    self.ready("The internet works now.")
                return False
            threading.Thread(target=work, daemon=True).start()
            return True

        def ready(self, said):
            self.go = True
            self.set_busy(True)
            self.say(said + " Starting the installer.")
            # A moment for that to be heard before the installer's window
            # takes the focus.
            GLib.timeout_add(2500, lambda: (Gtk.main_quit(), False)[1])

        def cancel(self):
            Gtk.main_quit()

        def on_key(self, _w, event):
            if event.keyval == Gdk.KEY_Escape:
                self.cancel()
                return True
            return False

    win = Window()
    Gtk.main()
    if win.go:
        win.destroy()
        while Gtk.events_pending():
            Gtk.main_iteration()
        return start(installer)
    return 0


def start(installer):
    """Start the installer and wait for it. It is run as this program's
    child, not in its place: pkexec refuses to start ("Refusing to render
    service to dead parents") when whatever started it has ended, which a
    menu has by the time someone has joined a network."""
    try:
        code = subprocess.call(installer)
    except OSError:
        code = 127
    if code in (126, 127):
        try:
            subprocess.call(["spd-say", "-w", "The installer could not be started. "
                             "Open Install Sona from the menu to try again."])
        except OSError:
            pass
    return code


def main(argv):
    installer = argv or INSTALLER
    if online():
        return start(installer)
    return window_main(installer)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
