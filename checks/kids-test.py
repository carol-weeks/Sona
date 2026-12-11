# checks/kids-test.py: boots a computer set up for Sona Kids (kids.nix,
# flake.nix kidsTestPerson) in a virtual machine nobody sees, as the child
# "kid" logging in, and checks what a parent depends on:
#
#   - The computer boots straight into the locked kids launcher, with
#     nobody typing anything. The normal desktop (the Desktop list, the
#     menu, the file manager) is NOT started.
#   - The tiles the parent chose are shown.
#   - There is no way out to a terminal, a web browser or the Sona menu:
#     the keys that open them in the normal desktop do nothing here.
#   - Opening a tile runs that one program, and closing it comes back to
#     the grid.
#   - The screen reader is off by default, and when a parent turns it on
#     (Control+Alt+N, which runs sona-reader) it starts and really speaks.
#   - Leaving needs the parent's password: the parent account and the
#     password check are in place, and Control+Alt+Shift+Q leaves from
#     inside a game (and can close it).
#
# Run it with:   nix build -L .#sona-kids-vm-test
#
# Like checks/vm-test.py, "machine" and "subtest" are handed to this file
# by the NixOS test driver; the sona-test-* commands are small helpers
# flake.nix puts in the machine.

HEARD = 0.002


def kid(command):
    """Run a command as the child, inside their kids session."""
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def record(name):
    machine.succeed(f"rm -f /tmp/{name}.wav")
    machine.execute(kid(
        "timeout -s INT 120 parecord --device=@DEFAULT_MONITOR@ "
        f"--file-format=wav /tmp/{name}.wav") + " >/dev/null 2>&1 &")
    machine.wait_for_file(f"/tmp/{name}.wav", timeout=60)
    machine.sleep(1)


def heard(name):
    machine.sleep(1)
    machine.succeed("pkill -INT -x parecord")
    machine.wait_until_fails("pgrep -x parecord", timeout=60)
    loud = float(machine.succeed(f"sona-test-loudness /tmp/{name}.wav").strip() or 0)
    print(f"{name}: {loud}")
    return loud


start_all()

with subtest("The computer boots straight into the locked kids launcher"):
    machine.wait_for_unit("multi-user.target")
    machine.wait_for_x()
    machine.wait_for_file("/home/kid/.Xauthority")
    machine.succeed("xauth merge /home/kid/.Xauthority")
    machine.wait_until_succeeds("pgrep -u kid -f 'bin/[.]?sona-session'", timeout=180)
    machine.wait_until_succeeds("pgrep -u kid -f metacity", timeout=180)
    machine.wait_until_succeeds("pgrep -u kid -f 'bin/[.]?sona-kids'", timeout=180)
    machine.wait_for_window("Sona Kids", timeout=120)

with subtest("The normal desktop is not started for a kids account"):
    # No Desktop list, no menu in the background, no file manager. If any
    # of these ran, a child could reach files or programs they shouldn't.
    machine.fail("pgrep -u kid -f 'bin/[.]?sona-desktop'")
    machine.fail("pgrep -u kid -f 'sona-menu'")
    machine.fail("pgrep -u kid -f 'bin/[.]?Thunar'")
    # The keys loaded are the short, safe kids set, not the full desktop's.
    machine.succeed("pgrep -u kid -f 'sxhkd.*-c /etc/sona/kids-keys'")
    keys = machine.succeed("cat /etc/sona/kids-keys")
    assert "terminator" not in keys, keys
    assert "sona-menu" not in keys, keys
    assert "sona-desktop run" not in keys, keys

with subtest("The tiles the parent chose are shown"):
    machine.succeed("test -e /etc/sona/kids.json")
    conf = machine.succeed("cat /etc/sona/kids.json")
    assert "Memory Match" in conf and "Calculator" in conf, conf
    machine.succeed("pgrep -u kid -f 'bin/[.]?sona-kids'")

def open_first_tile():
    # The launcher is the window on screen; give it the focus, then Enter
    # opens the first tile (which has the keyboard focus inside it).
    machine.succeed(kid("xdotool search --name '^Sona Kids$' windowactivate --sync"))
    machine.sleep(1)
    machine.succeed(kid("xdotool key Return"))


with subtest("Opening a tile runs that program and closing it comes back"):
    open_first_tile()
    machine.wait_until_succeeds(kid("xdotool search --class gnome-calculator"), timeout=90)
    # The grid steps aside (its window is no longer on screen) while a
    # program is open.
    machine.wait_until_fails(kid("xdotool search --onlyvisible --name '^Sona Kids$'"),
                             timeout=30)
    machine.sleep(2)
    # Closing the program comes back to the grid.
    machine.succeed(kid("xdotool key alt+F4"))
    machine.wait_until_fails(kid("xdotool search --class gnome-calculator"), timeout=60)
    machine.wait_until_succeeds(kid("xdotool search --onlyvisible --name '^Sona Kids$'"),
                                timeout=60)
    machine.succeed("pgrep -u kid -f 'bin/[.]?sona-kids'")

with subtest("There is no way out to a terminal, browser or the menu"):
    # The keys that open these in the normal desktop must do nothing here.
    for keys in ("ctrl+alt+t", "super+space", "alt+F1", "alt+F2"):
        machine.succeed(kid(f"xdotool key {keys}"))
    machine.sleep(3)
    machine.fail(kid("xdotool search --class terminator"))
    machine.fail("pgrep -u kid -f 'sona-menu'")
    machine.fail("pgrep -u kid -f 'bin/[.]?sona-desktop'")
    # The leave window of the normal desktop never opens here either.
    machine.succeed(kid("xdotool key ctrl+alt+Delete"))
    machine.sleep(2)
    machine.fail(kid("xdotool search --name '^Leave Sona$'"))
    # The launcher is still up and still the window on screen.
    machine.succeed("pgrep -u kid -f 'bin/[.]?sona-kids'")
    machine.wait_for_window("Sona Kids", timeout=30)

with subtest("Control+Alt+Shift+Q leaves from inside a game, with the parent's password"):
    # A game fills the screen and the tiles have stepped aside. The key
    # (kids.nix: sona-kids leave) brings Sona Kids back with its question.
    open_first_tile()
    machine.wait_until_succeeds(kid("xdotool search --class gnome-calculator"), timeout=90)
    machine.wait_until_fails(kid("xdotool search --onlyvisible --name '^Sona Kids$'"),
                             timeout=30)
    machine.sleep(2)
    machine.succeed(kid("xdotool key ctrl+alt+shift+q"))
    machine.wait_until_succeeds(
        kid("xdotool search --onlyvisible --name '^Leave Sona Kids$'"), timeout=30)
    # The game is still open behind it.
    machine.succeed(kid("xdotool search --class gnome-calculator"))
    machine.succeed(kid("xdotool search --name '^Leave Sona Kids$' windowactivate --sync"))
    machine.sleep(1)
    machine.succeed(kid("xdotool type --delay 80 parentpw"))
    machine.succeed(kid("xdotool key Return"))
    machine.wait_until_succeeds(
        kid("xdotool search --onlyvisible --name '^Sona Kids: grown-up$'"), timeout=60)
    # Its first choice is to close the game that is open (Alt+C).
    machine.succeed(kid("xdotool search --name '^Sona Kids: grown-up$' windowactivate --sync"))
    machine.sleep(1)
    machine.succeed(kid("xdotool key alt+c"))
    machine.wait_until_fails(kid("xdotool search --class gnome-calculator"), timeout=60)
    machine.wait_until_succeeds(kid("xdotool search --onlyvisible --name '^Sona Kids$'"),
                                timeout=60)
    machine.fail(kid("xdotool search --onlyvisible --name '^Sona Kids: grown-up$'"))
    machine.succeed("pgrep -u kid -f 'bin/[.]?sona-kids'")

with subtest("The screen reader is off by default"):
    machine.fail(kid("linda -k"))

with subtest("A parent can turn the screen reader on, and it speaks"):
    # Control+Alt+N in a kids session runs "sona-reader restart" (kids.nix);
    # the grown-up window has a button for it too. Here we run it the way
    # that key does, then open a tile and listen: the reader must speak.
    # Run it the way Control+Alt+N does (sxhkd runs it in the background;
    # the grown-up window's button uses Popen): it execs Linda, which
    # stays in the foreground, so it must not be waited on.
    machine.execute(kid("sona-reader restart") + " >/dev/null 2>&1 &")
    machine.wait_until_succeeds(kid("linda -k"), timeout=180)
    machine.sleep(3)
    record("reader-on")
    # Open the Calculator tile (the grid steps aside, the program gets the
    # focus, and the reader reads it).
    open_first_tile()
    machine.wait_until_succeeds(kid("xdotool search --class gnome-calculator"), timeout=90)
    machine.sleep(8)
    loud = heard("reader-on")
    machine.copy_from_machine("/tmp/reader-on.wav")
    streams = machine.succeed(kid("pactl list sink-inputs"))
    assert 'application.name = "Linda"' in streams, \
        "The screen reader has no sound stream at all:\n" + streams
    assert loud > HEARD, f"The screen reader was turned on but said nothing ({loud})."
    machine.succeed(kid("xdotool key alt+F4"))
    machine.wait_until_fails(kid("xdotool search --class gnome-calculator"), timeout=60)
    machine.wait_for_window("Sona Kids", timeout=60)

with subtest("Leaving needs the parent's password"):
    # The grown-up account and the parent name are in place.
    conf = machine.succeed("cat /etc/sona/kids.json")
    assert '"parent": "parent"' in conf or '"parent":"parent"' in conf, conf
    kids_users = machine.succeed("cat /etc/sona/kids-users").split()
    assert "kid" in kids_users, kids_users
    # The kids launcher checks the password through su, in its own
    # terminal (sona-tools/sona-kids). The same check here, as the child:
    # the parent's real password gets in, a wrong one does not.
    check = r'''
import os, sys, time
def ok(pw):
    pid, fd = os.forkpty()
    if pid == 0:
        os.execv("/run/wrappers/bin/su", ["su", "parent", "-c", "true"])
        os._exit(127)
    time.sleep(0.4); os.write(fd, (pw + "\n").encode())
    try:
        while os.read(fd, 4096): pass
    except OSError:
        pass
    _, st = os.waitpid(pid, 0)
    return os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0
sys.exit(0 if (ok("parentpw") and not ok("wrongpw")) else 1)
'''
    machine.succeed(kid("python3 -c " + "'" + check.replace("'", "'\\''") + "'"), timeout=60)

with subtest("Nothing that matters failed to start"):
    failed = machine.succeed("systemctl --failed --no-legend --plain | awk '{print $1}'").split()
    print("failed system units:", failed)
    for unit in failed:
        assert not any(word in unit for word in (
            "pipewire", "wireplumber", "display-manager", "home-manager",
            "sona")), f"{unit} failed to start."
