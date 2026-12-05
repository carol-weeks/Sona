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
    machine.wait_until_succeeds("pgrep -u sona -f mate-session", timeout=180)
    machine.wait_until_succeeds("pgrep -u sona -x marco || pgrep -u sona -f marco", timeout=180)

with subtest("The person's own settings were put in place"):
    machine.wait_for_unit("home-manager-sona.service")
    machine.succeed("test -e '/home/sona/Desktop/Sona README.txt'")
    machine.succeed("test -e \"/home/sona/Desktop/What's new in Sona.txt\"")
    machine.succeed("test -e /home/sona/.config/linda/nvda.ini")
    machine.succeed("test -d /home/sona/.config/linda/addons/agentSpeech")
    pack = machine.succeed(person("dconf read /org/mate/desktop/sound/theme-name")).strip()
    assert pack == "'oxygen'", f"A new account should start with the Oxygen sound pack, not {pack}."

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
machine.succeed(person("dconf write /org/mate/desktop/sound/event-sounds false"))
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
    machine.execute(person("pluma '/home/sona/Desktop/Sona README.txt'") + " >/dev/null 2>&1 &")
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
    machine.execute(person("mate-calc") + " >/dev/null 2>&1 &")
    machine.wait_for_window("[Cc]alculator", timeout=120)
    machine.sleep(10)
    loud = heard("orca")
    assert loud > HEARD, f"A window opened and Orca said nothing ({loud})."
    said = machine.succeed(person("sona-reader use linda"), timeout=300)
    assert "Linda is now your screen reader" in said, said
    machine.wait_until_succeeds(person("linda -k"), timeout=120)
    machine.fail("pgrep -u sona -x orca")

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
