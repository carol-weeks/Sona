# checks/vm-test.py: starts Sona in a virtual machine nobody sees, as a
# person logging in for the first time, and checks the things a blind
# person depends on:
#
#   - Sona reaches the desktop by itself, with nobody typing anything.
#   - The person's own settings were put in place (Home Manager), and the
#     step that does it never gets stuck. It once did, on one start in
#     four, and held logging in back for five minutes.
#   - A file of the person's own that is in the way of one of Sona's
#     does not stop those settings being put in place.
#   - Sound works.
#   - The keyring is made without a password question at login, and
#     only once.
#   - Every Speech Dispatcher voice (OpenEVV, RHVoice, eSpeak NG) really
#     produces sound. The sound is recorded and measured: a voice that
#     "runs" but is silent fails.
#   - The screen reader is running, and it really speaks when a window
#     opens. Again the sound is recorded and measured.
#   - The Sona desktop's own parts are up: the window manager, the
#     Desktop, the settings, the keys, notifications (which must be
#     spoken), and the window that asks about shutting down.
#   - Settings a person chose while Sona ran inside MATE are carried over.
#   - A USB stick is made ready when plugged in, said aloud, and removed
#     safely from the Desktop.
#   - The Claude Code Window opens, and the screen reader reads it.
#   - Log out logs straight back in. A log out that doesn't come back
#     ends at Sona's login screen, which talks, and logging in there
#     works; the next start of the computer logs in by itself again.
#     (checks/login-test.py tries the login screen with automatic login
#     off.)
#   - Fenrir talks on the text consoles.
#   - Fenrir, the screen reader for the text consoles, is running.
#   - Sona Manager's commands work, and its window opens.
#
# Run it with:   nix build -L .#sona-vm-test
# The daily version refresh on GitHub runs it before it lets a new NixOS
# or Linda into main (.github/workflows/refresh-versions.yml), because a
# system that builds can still be a system that says nothing.
#
# This file is the script of a NixOS test: "machine" is the virtual
# machine, and flake.nix says what it is made of. The sona-test-* commands
# used here are small helpers that flake.nix puts in the machine.

# A recording with speech in it measures far above this, and silence
# measures zero.
HEARD = 0.002


def person(command):
    """Run a command as the logged-in person, inside their desktop."""
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def record(name):
    """Start recording everything that is played, in the background. (It
    stops by itself after five minutes if heard() never comes.)"""
    machine.succeed(f"rm -f /tmp/{name}.wav")
    machine.execute(person(
        "timeout -s INT 300 parecord --device=@DEFAULT_MONITOR@ "
        f"--file-format=wav /tmp/{name}.wav") + " >/dev/null 2>&1 &")
    machine.wait_for_file(f"/tmp/{name}.wav", timeout=60)
    machine.sleep(1)


def heard(name):
    """Stop the recording and say how loud it was: 0 is silence."""
    machine.sleep(1)
    machine.succeed("pkill -INT -x parecord")
    machine.wait_until_fails("pgrep -x parecord", timeout=60)
    loud = float(machine.succeed(f"sona-test-loudness /tmp/{name}.wav").strip() or 0)
    print(f"{name}: {loud}")
    return loud


start_all()

with subtest("Sona reaches the desktop by itself"):
    machine.wait_for_unit("multi-user.target")
    machine.wait_for_x()
    machine.wait_for_file("/home/sona/.Xauthority")
    machine.succeed("xauth merge /home/sona/.Xauthority")
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=180)
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?metacity' || pgrep -u sona -f metacity", timeout=180)
    # Nothing of MATE is left to start.
    machine.fail("pgrep -u sona -f 'mate-session|mate-panel|mate-settings-daemon|marco|caja'")

with subtest("The person's own settings were put in place"):
    machine.wait_for_unit("home-manager-sona.service")
    machine.succeed("test -e '/home/sona/Desktop/Sona README.txt'")
    machine.succeed("test -e \"/home/sona/Desktop/What's new in Sona.txt\"")
    machine.succeed("test -e /home/sona/.config/linda/nvda.ini")
    machine.succeed("test -d /home/sona/.config/linda/addons/agentSpeech")
    found = machine.succeed(person("sona-sounds find desktop-login")).strip()
    assert "/oxygen/" in found.lower(), \
        f"A new account should start with the Oxygen sound pack, not {found}."

with subtest("Settings chosen in MATE are carried over, once"):
    # Someone who had Sona while it ran inside MATE has their choices in
    # MATE's settings. Made up here: another sound pack, event sounds off,
    # a slower key repeat, the lid doing nothing, a key of their own.
    old = {
        "/org/mate/desktop/sound/theme-name": "'freedesktop'",
        "/org/mate/desktop/sound/event-sounds": "false",
        "/org/mate/desktop/peripherals/keyboard/delay": "700",
        "/org/mate/power-manager/button-lid-ac": "'nothing'",
        "/org/mate/desktop/interface/gtk-theme": "'HighContrast'",
        "/org/mate/desktop/keybindings/custom0/binding": "'<Primary><Alt>j'",
        "/org/mate/desktop/keybindings/custom0/action": "'xed'",
        "/org/mate/desktop/keybindings/custom0/name": "'Text editor'",
    }
    for key, value in old.items():
        machine.succeed(person(f"dconf write {key} \"{value}\""))
    machine.succeed("rm -f /home/sona/.local/state/sona/carried-over-from-mate "
                    "/home/sona/.config/sona/keys")
    machine.succeed("systemctl reset-failed home-manager-sona.service; "
                    "timeout 120 systemctl restart home-manager-sona.service", timeout=180)
    machine.succeed("test -e /home/sona/.local/state/sona/carried-over-from-mate")
    new = {
        "/org/sona/desktop/sound/theme-name": "'freedesktop'",
        "/org/sona/desktop/sound/event-sounds": "false",
        "/org/sona/desktop/keyboard/delay": "700",
        "/org/sona/desktop/power/button-lid-ac": "'nothing'",
        "/org/sona/desktop/interface/gtk-theme": "'HighContrast'",
    }
    for key, value in new.items():
        got = machine.succeed(person(f"dconf read {key}")).strip()
        assert got == value, f"{key} should have been carried over as {value}, not {got}."
    keys = machine.succeed("cat /home/sona/.config/sona/keys")
    assert "ctrl + alt + j" in keys and "xed" in keys, keys
    # A second time changes nothing: what the person chooses in Sona from
    # now on is not overwritten by what they once had in MATE.
    machine.succeed(person("dconf write /org/sona/desktop/sound/theme-name \"'oxygen'\""))
    machine.succeed("systemctl reset-failed home-manager-sona.service; "
                    "timeout 120 systemctl restart home-manager-sona.service", timeout=180)
    got = machine.succeed(person("dconf read /org/sona/desktop/sound/theme-name")).strip()
    assert got == "'oxygen'", got
    # Back to where a new account starts, for the rest of the test.
    for key in new:
        machine.succeed(person(f"dconf reset {key}"))
    machine.succeed("rm -f /home/sona/.config/sona/keys")

with subtest("The step that puts them in place never gets stuck"):
    # It runs at every start and at every update, with no desktop around
    # it. Logging in waits for it, so if it sticks the computer is silent.
    # Run it ten more times, the way a start runs it. Each must be done in
    # well under a minute (it takes about a second).
    for turn in range(10):
        # (reset-failed: the system itself refuses to start a service more
        # than five times in ten seconds, and this is quicker than that.)
        machine.succeed("systemctl reset-failed home-manager-sona.service; "
                        "timeout 60 systemctl restart home-manager-sona.service",
                        timeout=120)
        state = machine.succeed("systemctl is-active home-manager-sona.service || true").strip()
        assert state == "active", f"The settings step ended as {state} on turn {turn + 1}."
    # It used to start the desktop's file helpers, which then crashed.
    crashes = machine.succeed("coredumpctl list --no-legend 2>/dev/null || true")
    print("programs that crashed so far:", crashes or "none")
    assert "gvfsd" not in crashes, "The settings step made a file helper crash:\n" + crashes

with subtest("A file in the way does not stop the settings being put in place"):
    # Restore My Files once put an ordinary copy of this document where
    # Sona keeps a link. Home Manager then stopped at it, at every start
    # and every update. Now the file is moved aside and the link goes in.
    readme = "/home/sona/Desktop/Sona README.txt"
    machine.succeed(person(f"rm '{readme}' && echo An old copy. > '{readme}'"))
    machine.succeed("systemctl reset-failed home-manager-sona.service; "
                    "timeout 60 systemctl restart home-manager-sona.service", timeout=120)
    machine.succeed(f"test -L '{readme}'")
    kept = machine.succeed(f"cat '{readme}.kept-by-sona'").strip()
    assert kept == "An old copy.", kept
    machine.succeed(f"rm '{readme}.kept-by-sona'")

with subtest("Sound works"):
    machine.wait_until_succeeds(person("pactl info"), timeout=120)
    print(machine.succeed(person("pactl get-default-sink")))

with subtest("The screen reader is running"):
    machine.wait_until_succeeds(person("linda -k"), timeout=240)
    said = machine.succeed(person("sona-reader"))
    assert "Linda" in said and "It is running" in said, said

with subtest("The keyring was made without asking for a password, and only once"):
    # With automatic login no password is typed, so a new account's keyring
    # is made with none (sona-keyring). A password question here would take
    # the keyboard away at every login.
    ask = ("gdbus call --session --dest org.freedesktop.secrets "
           "--object-path /org/freedesktop/secrets{} "
           "--method org.freedesktop.{}")
    get = "DBus.Properties.Get org.freedesktop.Secret."
    machine.wait_until_succeeds(
        person(ask.format("", "Secret.Service.ReadAlias default") + " | grep -q collection/"),
        timeout=120)
    default = machine.succeed(person(ask.format("", "Secret.Service.ReadAlias default")))
    path = default.split("'")[1][len("/org/freedesktop/secrets"):]
    locked = machine.succeed(person(ask.format(path, get + "Collection Locked")))
    assert "false" in locked, "The keyring programs save into is locked: " + locked
    machine.fail("pgrep -u sona -f gcr-prompter")
    # What every later login does must not make a second keyring. (It did:
    # one more at each login.)
    before = machine.succeed(person(ask.format("", get + "Service Collections")))
    machine.succeed(person("sona-keyring login"))
    machine.succeed(person("sona-keyring login"))
    after = machine.succeed(person(ask.format("", get + "Service Collections")))
    assert before == after, f"Logging in again made another keyring:\n{before}\n{after}"
    assert default == machine.succeed(person(ask.format("", "Secret.Service.ReadAlias default")))

with subtest("The welcome tour opens for a new person"):
    machine.wait_for_window("Sona tour", timeout=180)
    # Give the screen reader time to read it, then close it.
    machine.sleep(20)
    machine.succeed(person("xdotool key Escape"))
    machine.sleep(5)

# From here on only speech should make sound: no desktop event sounds.
machine.succeed(person("dconf write /org/sona/desktop/sound/event-sounds false"))
machine.sleep(3)

with subtest("Silence measures as silence"):
    record("silence")
    machine.sleep(4)
    quiet = heard("silence")
    assert quiet < HEARD, f"Something is making sound when nothing should: {quiet}"

for voice in ["openevv", "rhvoice", "espeak-ng"]:
    with subtest(f"Speech Dispatcher speaks with {voice}"):
        record(voice)
        machine.succeed(person(
            f"spd-say -w -o {voice} 'This is Sona, checking that speech works. "
            "One, two, three, four, five.'"), timeout=120)
        loud = heard(voice)
        assert loud > HEARD, f"The {voice} voice ran but no sound came out ({loud})."

with subtest("The voice everything uses by default is OpenEVV"):
    machine.succeed(person("spd-say -O | grep -q -x openevv"))
    record("default-voice")
    machine.succeed(person("spd-say -w 'This is the voice Sona uses by default.'"), timeout=120)
    loud = heard("default-voice")
    assert loud > HEARD, f"spd-say with the default voice was silent ({loud})."

with subtest("The screen reader speaks when a window opens"):
    machine.sleep(3)
    record("screen-reader")
    machine.execute(person("xed '/home/sona/Desktop/Sona README.txt'") + " >/dev/null 2>&1 &")
    machine.wait_for_window("Sona README", timeout=120)
    machine.sleep(10)
    loud = heard("screen-reader")
    streams = machine.succeed(person("pactl list sink-inputs"))
    assert 'application.name = "Linda"' in streams, \
        "The screen reader has no sound stream at all:\n" + streams
    assert loud > HEARD, f"A window opened and the screen reader said nothing ({loud})."

with subtest("Orca can be chosen instead, and Linda chosen back"):
    said = machine.succeed(person("sona-reader use orca"), timeout=300)
    assert "Orca is now your screen reader" in said, said
    machine.succeed("pgrep -u sona -x orca")
    machine.fail(person("linda -k"))
    machine.sleep(5)
    # Another program this time: the text editor is still open, and would
    # only add the file to the window it already has.
    record("orca")
    machine.execute(person("gnome-calculator") + " >/dev/null 2>&1 &")
    machine.wait_for_window("[Cc]alculator", timeout=120)
    machine.sleep(10)
    loud = heard("orca")
    assert loud > HEARD, f"A window opened and Orca said nothing ({loud})."
    said = machine.succeed(person("sona-reader use linda"), timeout=300)
    assert "Linda is now your screen reader" in said, said
    machine.wait_until_succeeds(person("linda -k"), timeout=120)
    machine.fail("pgrep -u sona -x orca")

with subtest("Control+Alt+Shift+S switches to Orca at once, and back to Linda"):
    machine.sleep(5)
    record("switch-to-orca")
    machine.succeed(person("xdotool key ctrl+alt+shift+s"))
    machine.wait_until_succeeds("pgrep -u sona -x orca", timeout=120)
    machine.wait_until_fails(person("linda -k"), timeout=60)
    machine.wait_until_succeeds(person("grep -qx orca ~/.config/sona/reader"), timeout=60)
    machine.sleep(5)
    loud = heard("switch-to-orca")
    assert loud > HEARD, f"The switch to Orca said nothing ({loud})."
    # Orca, now running, reads: the Run window (Alt+F2) is opened and shut.
    machine.sleep(3)
    record("orca-reads")
    machine.succeed(person("xdotool key alt+F2"))
    machine.sleep(7)
    machine.succeed(person("xdotool key Escape"))
    machine.sleep(2)
    loud = heard("orca-reads")
    assert loud > HEARD, f"After the switch, Orca read nothing ({loud})."
    machine.sleep(3)
    record("switch-to-linda")
    machine.succeed(person("xdotool key ctrl+alt+shift+s"))
    machine.wait_until_succeeds(person("linda -k"), timeout=120)
    machine.wait_until_fails("pgrep -u sona -x orca", timeout=60)
    machine.wait_until_succeeds(person("grep -qx linda ~/.config/sona/reader"), timeout=60)
    machine.sleep(8)
    loud = heard("switch-to-linda")
    assert loud > HEARD, f"The switch back to Linda said nothing ({loud})."
    # And Linda, back again, reads the same window.
    machine.sleep(3)
    record("linda-reads")
    machine.succeed(person("xdotool key alt+F2"))
    machine.sleep(7)
    machine.succeed(person("xdotool key Escape"))
    machine.sleep(2)
    loud = heard("linda-reads")
    assert loud > HEARD, f"After switching back, Linda read nothing ({loud})."
    # Kept with the result, so what was said can be turned into text.
    for name in ("switch-to-orca", "orca-reads", "switch-to-linda", "linda-reads"):
        machine.copy_from_machine(f"/tmp/{name}.wav")

with subtest("The guard brings the accessibility bus back, and the screen reader with it"):
    machine.succeed("pgrep -u sona -f 'sona-reader guard'")
    ask = ("dbus-send --session --print-reply=literal --dest=org.a11y.Bus "
           "/org/a11y/bus org.a11y.Bus.GetAddress | tr -d '[:space:]'")
    before = machine.succeed(person(ask)).strip()
    print(f"accessibility bus before: {before}")
    sock = before.split("path=", 1)[1].split(",", 1)[0]
    # What went wrong once for real: the bus's socket file was deleted, so
    # nothing could reach the bus any more.
    machine.sleep(2)
    record("guard")
    machine.succeed(f"rm -f '{sock}'")
    # The guard writes to the journal when it has started the bus again
    # (which may come back at the same path), and the socket is there.
    machine.wait_until_succeeds(
        "journalctl -t sona-reader --no-pager | grep -q 'accessibility bus is back'",
        timeout=120)
    machine.wait_until_succeeds(person(
        f"a=$({ask}); p=${{a#*path=}}; p=${{p%%,*}}; [ -S \"$p\" ]"), timeout=60)
    machine.wait_until_succeeds(person("linda -k"), timeout=120)
    machine.sleep(10)
    # The guard said aloud what happened (spd-say, no screen reader needed).
    loud = heard("guard")
    assert loud > HEARD, f"The guard brought the bus back and nothing was said ({loud})."
    machine.copy_from_machine("/tmp/guard.wav")
    print(machine.succeed("journalctl -t sona-reader --no-pager | tail -n 20"))
    # Linda hears the programs again: a new window is read. (The calculator
    # from before is closed first, so that a new one really opens.)
    machine.execute("pkill -u sona -x gnome-calculator")
    machine.wait_until_fails("pgrep -u sona -x gnome-calculator", timeout=30)
    machine.sleep(3)
    record("after-guard")
    machine.execute(person("gnome-calculator") + " >/dev/null 2>&1 &")
    machine.wait_for_window("[Cc]alculator", timeout=120)
    machine.sleep(10)
    loud = heard("after-guard")
    assert loud > HEARD, f"After the bus came back, a window opened and nothing was said ({loud})."

with subtest("The Sona desktop's own parts are up"):
    # The Desktop: where the focus lands when no window is open.
    machine.succeed(person("xdotool search --name '^Desktop$'"))
    for part in ("sona-settings", "sona-desktop", "sona-notify", "sxhkd", "xsettingsd",
                 "polkit-gnome-au"):
        machine.succeed(f"pgrep -u sona -f '{part}'")
    # The look reached the programs: the XP theme a new account starts with.
    look = machine.succeed(person("cat $XDG_RUNTIME_DIR/sona/xsettingsd.conf"))
    assert 'Net/ThemeName "Windows XP Luna"' in look, look
    # A key: Control+Alt+T opens a terminal.
    machine.succeed(person("xdotool key ctrl+alt+t"))
    machine.wait_until_succeeds(person("xdotool search --class terminator"), timeout=60)
    # The window that asks about shutting down opens, and Escape closes it.
    machine.succeed(person("xdotool key ctrl+alt+Delete"))
    machine.wait_for_window("Leave Sona", timeout=60)
    machine.sleep(2)
    machine.succeed(person("xdotool key Escape"))
    machine.wait_until_fails(person("xdotool search --name '^Leave Sona$'"), timeout=30)

with subtest("A notification is said aloud and kept in the list"):
    machine.sleep(3)
    record("notification")
    machine.succeed(person("notify-send 'Checking notifications' "
                           "'This is Sona, checking that a notification is spoken.'"))
    machine.sleep(10)
    loud = heard("notification")
    assert loud > HEARD, f"A notification came and nothing was said ({loud})."

with subtest("The screen reader reads the Sona desktop's own windows"):
    # Each is recorded, and the recordings are kept with the result of
    # this test (the .wav files), so that what was really said can be
    # listened to or turned into text afterwards.
    def said(name, keys, seconds, what):
        machine.sleep(2)
        record(name)
        machine.succeed(person(f"xdotool key {keys}"))
        machine.sleep(seconds)
        loud = heard(name)
        assert loud > HEARD, f"{what}, and the screen reader said nothing ({loud})."

    # Super+D: the Desktop, a list with the home folder at the top.
    said("desktop", "super+d", 8, "Super+D went to the Desktop")
    said("desktop-down", "Down", 4, "Down Arrow moved in the Desktop's list")
    # Alt+F2: the Run window.
    said("run-window", "alt+F2", 7, "The Run window opened")
    machine.succeed(person("xdotool key Escape"))
    # Control+Alt+Delete: shut down, restart, log out or sleep?
    said("leave-window", "ctrl+alt+Delete", 9, "The window that asks about shutting down opened")
    said("leave-window-tab", "Tab", 4, "Tab moved to the next button of that window")
    machine.succeed(person("xdotool key Escape"))
    # The file manager, on the home folder.
    machine.sleep(2)
    record("files")
    machine.execute(person("thunar /home/sona") + " >/dev/null 2>&1 &")
    machine.wait_until_succeeds(person("xdotool search --class thunar"), timeout=60)
    machine.sleep(8)
    loud = heard("files")
    assert loud > HEARD, f"The file manager opened and the screen reader said nothing ({loud})."
    said("files-down", "Down", 4, "Down Arrow moved in the file manager's list")
    # Alt+Tab, held: Tab twice, then let go. Two windows are open (the
    # text editor and the file manager), so this lands on another window.
    machine.sleep(2)
    record("alt-tab")
    machine.succeed(person("xdotool keydown alt key Tab sleep 3 key Tab sleep 3 keyup alt"))
    machine.sleep(6)
    loud = heard("alt-tab")
    assert loud > HEARD, f"Alt+Tab switched windows and the screen reader said nothing ({loud})."
    # Closing a window with Alt+F4 lands on another window or the Desktop.
    said("alt-f4", "alt+F4", 7, "Alt+F4 closed a window")
    for name in ("desktop", "desktop-down", "run-window", "leave-window", "leave-window-tab",
                 "files", "files-down", "alt-tab", "alt-f4", "notification", "screen-reader"):
        machine.copy_from_machine(f"/tmp/{name}.wav")

with subtest("The Claude Code Window opens and the screen reader reads it"):
    # Nobody is signed in to Claude here, so the window says so, in the
    # conversation and aloud. The recording is kept with the others.
    machine.sleep(2)
    record("claude-window")
    machine.execute(person("sona-claude") + " >/dev/null 2>&1 &")
    machine.wait_for_window("Claude Code Window", timeout=120)
    machine.sleep(14)
    loud = heard("claude-window")
    assert loud > HEARD, f"The Claude Code Window opened and nothing was said ({loud})."
    machine.copy_from_machine("/tmp/claude-window.wav")
    # F1 is its help; Escape closes that, and Alt+F4 the window.
    machine.sleep(1)
    record("claude-window-help")
    machine.succeed(person("xdotool key F1"))
    machine.sleep(8)
    loud = heard("claude-window-help")
    assert loud > HEARD, f"F1 in the Claude Code Window said nothing ({loud})."
    machine.copy_from_machine("/tmp/claude-window-help.wav")
    machine.succeed(person("xdotool key Escape"))
    machine.sleep(1)
    machine.succeed(person("xdotool key alt+F4"))
    machine.sleep(2)

with subtest("A USB stick is made ready when plugged in, said aloud, and removed safely"):
    import tempfile
    stick = tempfile.mkdtemp() + "/stick.img"
    with open(stick, "wb") as f:
        f.truncate(64 * 1024 * 1024)

    def plug(number):
        machine.send_monitor_command(
            f"drive_add 0 if=none,id=stick{number},file={stick},format=raw")
        machine.send_monitor_command(
            f"device_add usb-storage,bus=usb.0,drive=stick{number},id=plugged{number},removable=on")
        machine.wait_until_succeeds("lsblk -S -n -o NAME,TRAN | grep -q usb", timeout=60)

    # First the stick is given files and a name, STICK. (A stick that is
    # empty when it is plugged in is rightly left alone.)
    plug(1)
    device = "/dev/" + machine.succeed(
        "lsblk -S -n -o NAME,TRAN | awk '$2 == \"usb\" { print $1; exit }'").strip()
    machine.succeed(f"mkfs.ext4 -q -F -L STICK {device} && sync")
    machine.send_monitor_command("device_del plugged1")
    machine.wait_until_fails("lsblk -S -n -o NAME,TRAN | grep -q usb", timeout=60)
    machine.sleep(3)
    # Now it is plugged in, the way a person does it.
    record("usb-stick")
    plug(2)
    machine.wait_until_succeeds("findmnt -n /run/media/sona/STICK", timeout=60)
    machine.sleep(10)
    loud = heard("usb-stick")
    assert loud > HEARD, f"A USB stick was plugged in and nothing was said ({loud})."
    # It is on the Desktop, after the home folder and the trash. The Menu
    # key there offers Safely remove.
    machine.succeed(person("xdotool key super+d"))
    machine.sleep(3)
    machine.succeed(person("xdotool key Home"))
    machine.succeed(person("xdotool key Down"))
    machine.succeed(person("xdotool key Down"))
    machine.sleep(2)
    record("usb-remove")
    machine.succeed(person("xdotool key Menu"))
    machine.sleep(2)
    # (The menu opens on its first line, Open; Safely remove is next.)
    machine.succeed(person("xdotool key Down"))
    machine.succeed(person("xdotool key Return"))
    machine.wait_until_fails("findmnt -n /run/media/sona/STICK", timeout=60)
    machine.sleep(8)
    loud = heard("usb-remove")
    assert loud > HEARD, f"A USB stick was removed safely and nothing was said ({loud})."
    machine.copy_from_machine("/tmp/usb-stick.wav")
    machine.copy_from_machine("/tmp/usb-remove.wav")

with subtest("Fenrir is ready on the text consoles"):
    machine.wait_for_unit("fenrir.service", timeout=120)

with subtest("Sona Manager's commands work"):
    machine.succeed(person("sona list"))
    services = machine.succeed(person("sona service"))
    assert "Bluetooth" in services or "bluetooth" in services, services
    machine.succeed(person("sona-clock now"), timeout=60)
    machine.succeed(person("sona-menu --tree | grep -q Programs"))

with subtest("Sona Manager's window opens"):
    machine.execute(person("sona gui") + " >/dev/null 2>&1 &")
    machine.wait_for_window("Sona Manager", timeout=120)
    machine.sleep(5)
    machine.succeed("pgrep -u sona -f 'bin/.sona-wrapped gui|bin/sona gui'")

with subtest("Nothing that matters failed to start"):
    failed = machine.succeed("systemctl --failed --no-legend --plain | awk '{print $1}'").split()
    print("failed system units:", failed)
    # Speech, sound, login, the network and the person's settings must
    # never be among them.
    for unit in failed:
        assert not any(word in unit for word in (
            "fenrir", "speech", "pipewire", "wireplumber", "display-manager",
            "home-manager", "NetworkManager", "sona")), f"{unit} failed to start."

with subtest("Logging out to finish an update logs straight back in"):
    # With automatic login, Sona Manager's "Log out now" (after an
    # update) logs straight back in, without a password.
    old = machine.succeed("pgrep -u sona -f 'bin/[.]?sona-session'").split()
    machine.succeed(person("sona-session relogin"))
    for pid in old:
        machine.wait_until_fails(f"kill -0 {pid}", timeout=60)
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=120)
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?metacity'", timeout=120)
    machine.succeed("systemctl is-active display-manager.service")

SESSION = "pgrep -u sona -f 'bin/[.]?sona-session'"
METACITY = "pgrep -u sona -f 'bin/[.]?metacity'"

with subtest("A log out that doesn't come back ends at the login screen, which talks"):
    # Here, one a program asks for. The login screen (login-screen.nix)
    # speaks through the person's sound server, which must still be there
    # once logging out is long over.
    greeted = "journalctl -b -u sona-login-voice --no-pager -o cat | grep -c 'Said: Sona login'"
    before = int(machine.succeed(greeted + " || true").strip())
    record("login-screen")
    machine.succeed(person("sona-session logout"))
    machine.wait_until_fails(SESSION, timeout=60)
    machine.wait_until_fails(METACITY, timeout=30)
    machine.succeed("systemctl is-active display-manager.service")
    machine.wait_until_succeeds("pgrep -u lightdm -f 'sona-login(-wrapped)? greeter'", timeout=120)
    machine.wait_until_succeeds(f"[ $({greeted}) -gt {before} ]", timeout=120)
    machine.sleep(8)
    assert heard("login-screen") > HEARD, "The login screen said nothing after logging out."
    machine.succeed("systemctl is-active user@1000.service")

with subtest("Fenrir talks on the text consoles"):
    vt = machine.succeed("fgconsole").strip()
    machine.wait_for_unit("fenrir.service", timeout=60)
    record("console")
    machine.send_key("ctrl-alt-f2")
    machine.sleep(6)
    assert heard("console") > HEARD, "Fenrir said nothing at the text console."
    machine.send_key(f"ctrl-alt-f{vt}")
    machine.sleep(3)

with subtest("Logging in at the login screen works"):
    machine.succeed("echo sona:sona | chpasswd")
    machine.send_chars("sona\n")
    machine.wait_until_succeeds(SESSION, timeout=120)
    machine.wait_until_succeeds(METACITY, timeout=120)
    machine.succeed("systemctl is-active display-manager.service")

with subtest("After a log out, the next start logs in by itself"):
    machine.sleep(10)
    machine.succeed(person("sona-session logout"))
    machine.wait_until_fails(SESSION, timeout=60)
    machine.wait_until_succeeds("pgrep -u lightdm -f 'sona-login(-wrapped)? greeter'", timeout=120)
    # (Shut down and start again: the test's own restart presses
    # Control+Alt+Delete, which does nothing while Fenrir holds the keyboard.)
    machine.shutdown()
    machine.start()
    machine.wait_for_unit("display-manager.service", timeout=180)
    machine.wait_until_succeeds(SESSION, timeout=180)
    machine.wait_until_succeeds(METACITY, timeout=120)
