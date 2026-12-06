# checks/touch-test.py: Sona's windows with a finger. Starts Sona in a
# virtual machine nobody sees, with a made-up touchscreen (checks/touch.py)
# that the X server takes for a real one, and checks that a tap, a double
# tap, a finger held still and a finger drawn across do what a mouse does
# in the windows people use most.
#
# Run it with:   nix build -L .#sona-touch-test
# (Unset DISPLAY and WAYLAND_DISPLAY first, or a window opens.) Pictures
# of the screen at each step are kept in the result's folder.
#
# Where a part of a window is on the screen is asked of the accessibility
# layer the screen reader uses (touch.py where), so the test taps the
# same lines and buttons Linda reads, wherever they are drawn.


def person(command):
    """Run a command as the logged-in person, inside their desktop."""
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def where(program, name, timeout=30):
    """The middle of a part of a window: (x, y)."""
    found = machine.wait_until_succeeds(
        person(f"sona-test-touch where {program} '{name}'"), timeout=timeout).split()
    x, y, w, h = (int(n) for n in found)
    return x + w // 2, y + h // 2, w, h


def finger(order):
    machine.succeed(f"echo '{order}' > /tmp/touch")
    machine.sleep(2)


def popup_menu():
    """Whether a menu is open (a window of the kind "popup menu")."""
    return machine.execute(person(
        "for w in $(xwininfo -root -children | awk '/^ +0x/ {print $1}'); do "
        "xwininfo -id $w | grep -q IsViewable && "
        "xprop -id $w _NET_WM_WINDOW_TYPE | grep -q POPUP_MENU && exit 0; done; exit 1"))[0] == 0


def visible(name):
    return machine.execute(person(f"xdotool search --onlyvisible --name '{name}'"))[0] == 0


def no_tour():
    """The welcome tour opens by itself at a first login, in the middle of
    the screen, where it would take the taps meant for other windows."""
    machine.execute(person("xdotool search --name '^Sona tour' windowclose"))
    machine.sleep(1)


def escape():
    machine.succeed(person("xdotool key Escape"))
    machine.sleep(1)


start_all()

with subtest("Sona reaches the desktop, with a touchscreen"):
    machine.wait_for_unit("multi-user.target")
    machine.wait_for_x()
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=180)
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Desktop$'"),
                                timeout=180)
    machine.wait_until_succeeds(person("linda -k"), timeout=240)
    size = machine.succeed(person("xdpyinfo | awk '/dimensions:/ {print $2}'")).strip()
    print("screen:", size)
    machine.succeed("modprobe uinput")
    machine.succeed("mkfifo /tmp/touch && chmod 666 /tmp/touch")
    machine.succeed(f"sona-test-touch serve /tmp/touch --size {size} > /tmp/touch.log 2>&1 &")
    machine.wait_until_succeeds("grep -q 'touchscreen ready' /tmp/touch.log", timeout=30)
    machine.wait_until_succeeds(person("xinput list | grep -q 'Sona test touchscreen'"),
                                timeout=30)
    print(machine.succeed(person("xinput list")))
    # Files enough on the Desktop that its list must be scrolled.
    machine.succeed(person("for n in $(seq -w 1 60); do echo $n > ~/Desktop/note-$n.txt; done"))
    machine.sleep(3)
    machine.screenshot("desktop")

no_tour()

with subtest("Desktop: a finger held on a line opens its menu, with the Main Menu in it"):
    x, y, _w, _h = where("sona-desktop", "Home folder")
    finger(f"hold {x} {y}")
    machine.screenshot("desktop-held")
    assert popup_menu(), "Holding a finger on a line of the Desktop opened no menu."
    mx, my, _w, _h = where("sona-desktop", "Open the Sona Main Menu")
    finger(f"tap {mx} {my}")
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Sona Main Menu$'"),
                                timeout=20)
    machine.screenshot("main-menu")
    escape()
    escape()

with subtest("Desktop: a double tap opens"):
    x, y, _w, _h = where("sona-desktop", "Home folder")
    finger(f"dtap {x} {y}")
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --class Thunar"), timeout=30)
    machine.screenshot("home-folder")
    machine.succeed(person("xdotool search --onlyvisible --class Thunar windowclose"))
    machine.sleep(2)

with subtest("Desktop: a finger drawn upward scrolls the list"):
    x, y, _w, _h = where("sona-desktop", "Home folder")
    finger(f"swipe {x} 700 {x} 120")
    machine.sleep(2)
    machine.screenshot("desktop-swiped")
    # The first lines have gone up, out of sight above the list; one
    # further down has come up into it.
    _x, top, _w, _h = where("sona-desktop", "Home folder")
    assert top < 0, f"The Desktop list did not scroll: Home folder is still at {top}."
    _x, now, _w, _h = where("sona-desktop", "note-30.txt")
    assert 30 < now < 700, f"note-30.txt is at {now}, not in sight."

no_tour()

with subtest("Talking Clock: a tap changes a setting; a held finger gives the alarm menu"):
    machine.succeed(person("sona-clock >/dev/null 2>&1 &"))
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Talking Clock$'"),
                                timeout=30)
    machine.sleep(2)
    x, y, _w, _h = where("sona-clock", "Chimes: *")
    finger(f"tap {x} {y}")
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Chimes$'"),
                                timeout=20)
    machine.screenshot("clock-chimes")
    escape()
    x, y, _w, _h = where("sona-clock", "No alarms or timers*")
    finger(f"hold {x} {y}")
    machine.screenshot("clock-held")
    assert popup_menu(), "Holding a finger on the alarms list opened no menu."
    mx, my, _w, _h = where("sona-clock", "Add an alarm")
    finger(f"tap {mx} {my}")
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Alarm time$'"),
                                timeout=20)
    escape()
    machine.succeed(person("xdotool search --name '^Talking Clock$' windowclose"))

with subtest("Sona Media Center: a tap selects, a double tap opens"):
    machine.succeed(person("mkdir -p ~/Music/Someone/Songs && for n in 1 2 3; do "
                           "cp /run/current-system/sw/share/sounds/freedesktop/stereo/bell.oga "
                           "~/Music/Someone/Songs/song$n.oga 2>/dev/null || echo > "
                           "~/Music/Someone/Songs/song$n.oga; done"))
    machine.succeed(person("sona-media-center >/dev/null 2>&1 &"))
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name 'Sona Media Center'"),
                                timeout=60)
    machine.sleep(3)
    x, y, _w, _h = where("sona-media-center", "Music Library")
    finger(f"tap {x} {y}")
    machine.sleep(2)
    x, y, _w, _h = where("sona-media-center", "Someone*")
    finger(f"tap {x} {y}")
    machine.screenshot("media-tapped")
    # One tap only selected it: the artist's list is not open.
    machine.fail(person("sona-test-touch where sona-media-center 'All songs by*'"))
    finger(f"dtap {x} {y}")
    where("sona-media-center", "All songs by*")
    machine.screenshot("media-double-tapped")
    machine.succeed(person("xdotool search --name 'Sona Media Center' windowclose"))
    machine.sleep(2)

with subtest("Talking Maps: the Menu button opens the settings menu"):
    machine.succeed(person("talking-maps >/dev/null 2>&1 &"))
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Talking Maps$'"),
                                timeout=60)
    # At its first start it shows its help, over the window: closed with a tap.
    x, y, _w, _h = where("talking-maps", "Close")
    finger(f"tap {x} {y}")
    machine.wait_until_fails(person("xdotool search --onlyvisible --name '^Talking Maps help$'"),
                             timeout=20)
    x, y, _w, _h = where("talking-maps", "Menu")
    finger(f"tap {x} {y}")
    machine.screenshot("maps-menu")
    assert popup_menu(), "The Menu button of Talking Maps opened no menu."
    escape()
    machine.succeed(person("xdotool search --name '^Talking Maps$' windowclose"))

with subtest("Virtual Cables: a finger held on a program opens its menu"):
    machine.succeed(person("virtual-cables >/dev/null 2>&1 &"))
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Virtual Cables$'"),
                                timeout=60)
    machine.sleep(3)
    # (The screen reader's own voice is always there to move. A device
    # has nothing in its menu until there is a cable.)
    x, y, _w, _h = where("virtual-cables", "Linda, playing to*")
    finger(f"hold {x} {y}")
    machine.screenshot("cables-held")
    assert popup_menu(), "Holding a finger on a program in Virtual Cables opened no menu."
    escape()
    machine.succeed(person("xdotool search --name '^Virtual Cables$' windowclose"))

with subtest("Leave window: a tap on Cancel closes it"):
    machine.succeed(person("sona-session quit shutdown >/dev/null 2>&1 &"))
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Leave Sona$'"),
                                timeout=30)
    machine.sleep(2)
    x, y, _w, _h = where("sona-session", "Cancel")
    finger(f"tap {x} {y}")
    machine.wait_until_fails(person("xdotool search --onlyvisible --name '^Leave Sona$'"),
                             timeout=20)
    # Still here: Cancel was what was tapped.
    machine.succeed("pgrep -u sona -f 'bin/[.]?sona-session'")
