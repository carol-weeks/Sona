# checks/braille-test.py: braille displays (braille.nix, and "sona braille"
# in sona-tools/sona), in a virtual machine nobody sees.
#     nix build -L .#sona-braille-test
#
# There is no real braille display here. In its place:
# - a stand-in display BRLTTY drives (checks/braille-standin.py, a
#   CombiBraille on a pseudo-terminal), named in /etc/brltty.conf as Sona
#   Manager names a Bluetooth display;
# - a USB serial plug of the kind BRLTTY's udev rules take for a braille
#   display (QEMU's usb-serial, an FTDI 0403:6001), plugged in and pulled
#   out while the machine runs. Nothing answers on it, so BRLTTY finds no
#   display there, but it must start for it.
# What can't be tried here: Bluetooth, and a real display's own driver.

import shlex

machine.wait_for_unit("multi-user.target")


def as_user(user, command):
    return f"su - {user} -c {shlex.quote(command)}"


def brltty_units():
    return machine.succeed(
        "systemctl list-units --plain --no-legend --state=active 'brltty@*.service' "
        "| cut -d' ' -f1").split()


with subtest("The key is there, readable by the group brlapi only"):
    machine.succeed("test -s /etc/brlapi.key")
    assert machine.succeed("stat -c '%U:%G %a' /etc/brlapi.key").strip() == "root:brlapi 640"
    key = machine.succeed("sha256sum /etc/brlapi.key")
    machine.succeed(as_user("alice", "cat /etc/brlapi.key > /dev/null"))
    machine.fail(as_user("bob", "cat /etc/brlapi.key > /dev/null"))
    # No display chosen, none plugged in: no BRLTTY.
    assert brltty_units() == [], brltty_units()

with subtest("A USB braille plug starts BRLTTY, with the key"):
    machine.send_monitor_command("device_add usb-serial,bus=usb.0,chardev=brl,id=brlusb")
    machine.wait_until_succeeds(
        "systemctl list-units --plain --no-legend 'brltty@-sys-*.service' | grep -q .", timeout=30)
    unit = shlex.quote(machine.succeed(
        "systemctl list-units --plain --no-legend 'brltty@-sys-*.service' | cut -d' ' -f1").strip())
    machine.wait_until_succeeds(f"systemctl is-active {unit}", timeout=30)
    environment = machine.succeed(f"systemctl show -p Environment {unit}")
    assert "BRLTTY_API_PARAMETERS=auth=keyfile:/etc/brlapi.key" in environment, environment
    # udev told it which drivers fit the plug.
    machine.succeed(f"journalctl -b -u {unit} | grep -q 'executing command:.*brltty'")
    # Nothing answers on this plug, so BRLTTY has no display, but it lets
    # someone in the group brlapi in (exit 4: no display), and nobody else
    # (exit 3: turned away).
    machine.wait_until_succeeds("test -S /var/lib/BrlAPI/0", timeout=30)
    status, out = machine.execute(as_user("alice", "python3 /etc/sona-test/braille-client.py $SONA_TEST_LIBBRLAPI abc"))
    assert status == 4, (status, out)
    status, out = machine.execute(as_user("bob", "python3 /etc/sona-test/braille-client.py $SONA_TEST_LIBBRLAPI abc"))
    assert status == 3, (status, out)
    machine.send_monitor_command("device_del brlusb")
    machine.wait_until_fails(f"systemctl is-active {unit}", timeout=30)

with subtest("A chosen display: BRLTTY starts for it, and Linda's way of signing in works"):
    machine.succeed("systemd-run --unit=standin python3 /etc/sona-test/braille-standin.py "
                    "/run/braille-standin /tmp/cells")
    machine.wait_until_succeeds("test -L /run/braille-standin")
    # As Sona Manager writes it, with the stand-in in place of a
    # Bluetooth address (sona braille bluetooth only takes addresses).
    machine.succeed(
        "printf '%s\\n' '# Sona Manager, Braille display.' '# choice auto' "
        "'braille-driver cb' 'braille-device serial:/run/braille-standin' > /etc/brltty.conf")
    machine.wait_for_unit("brltty@-etc-brltty.conf.service")
    machine.wait_until_succeeds("test -s /tmp/cells", timeout=30)
    # Someone in the group brlapi gets in, and what they write is shown:
    # a b c are dots 1, 1-2 and 1-4.
    out = machine.succeed(as_user("alice", "python3 /etc/sona-test/braille-client.py $SONA_TEST_LIBBRLAPI abc"))
    assert "display: 40 by 1" in out, out
    machine.wait_until_succeeds("grep -q '^1 3 9 ' /tmp/cells", timeout=15)
    # Someone else is turned away.
    status, out = machine.execute(as_user("bob", "python3 /etc/sona-test/braille-client.py $SONA_TEST_LIBBRLAPI abc"))
    assert status == 3, (status, out)

with subtest("While the chosen display's BRLTTY runs, a USB plug starts no second one"):
    machine.send_monitor_command("device_add usb-serial,bus=usb.0,chardev=brl,id=brlusb")
    machine.wait_until_succeeds(
        "journalctl -b | grep -q \"brltty@-sys-.*Skipped due to 'exec-condition'\"",
                                timeout=30)
    assert brltty_units() == ["brltty@-etc-brltty.conf.service"], brltty_units()

with subtest("sona braille usb: back to USB only, and the plugged-in one gets its BRLTTY"):
    out = machine.succeed("python3 /etc/sona-test/sona braille usb")
    print(out)
    machine.fail("test -e /etc/brltty.conf")
    machine.wait_until_succeeds(
        "systemctl list-units --plain --no-legend --state=active 'brltty@-sys-*.service' "
        "| grep -q .", timeout=30)
    assert "brltty@-etc-brltty.conf.service" not in brltty_units(), brltty_units()

with subtest("sona braille auto: one BRLTTY, for USB and Bluetooth"):
    out = machine.succeed("python3 /etc/sona-test/sona braille auto")
    print(out)
    machine.succeed("grep -q '^braille-device usb:,bluetooth:$' /etc/brltty.conf")
    assert machine.succeed("stat -c '%a' /etc/brltty.conf").strip() == "644"
    machine.wait_until_succeeds(
        "test \"$(systemctl list-units --plain --no-legend --state=active 'brltty@*.service' "
        "| cut -d' ' -f1)\" = brltty@-etc-brltty.conf.service", timeout=30)

with subtest("sona braille bluetooth: the file names the display"):
    machine.succeed("python3 /etc/sona-test/sona braille bluetooth b0:fb:15:12:50:03 "
                    "Brailliant BI 40X 65-4000-004896")
    machine.succeed("grep -q '^braille-device hid:address=B0:FB:15:12:50:03,usb:$' /etc/brltty.conf")
    machine.succeed("grep -q '^braille-driver hw,' /etc/brltty.conf")
    machine.wait_for_unit("brltty@-etc-brltty.conf.service")
    machine.fail("python3 /etc/sona-test/sona braille bluetooth not-an-address Display")

with subtest("The same key after every start, and a key with the wrong owner is put right"):
    assert machine.succeed("sha256sum /etc/brlapi.key") == key
    machine.succeed("chown root:root /etc/brlapi.key && chmod 600 /etc/brlapi.key")
    machine.succeed("python3 /etc/sona-test/sona braille auto")
    machine.wait_for_unit("brltty@-etc-brltty.conf.service")
    assert machine.succeed("stat -c '%U:%G %a' /etc/brlapi.key").strip() == "root:brlapi 640"
    assert machine.succeed("sha256sum /etc/brlapi.key") == key

with subtest("At the next start of the computer, BRLTTY starts for the chosen display"):
    machine.succeed(
        "printf '%s\\n' '# Sona Manager, Braille display.' '# choice auto' "
        "'braille-driver cb' 'braille-device serial:/run/braille-standin' > /etc/brltty.conf")
    machine.shutdown()
    machine.start()
    machine.wait_for_unit("multi-user.target")
    # The stand-in comes after BRLTTY this time, as a display switched on
    # after the computer: BRLTTY must find it by itself.
    machine.wait_for_unit("brltty@-etc-brltty.conf.service")
    machine.succeed("rm -f /tmp/cells")
    machine.succeed("systemd-run --unit=standin python3 /etc/sona-test/braille-standin.py "
                    "/run/braille-standin /tmp/cells")
    machine.wait_until_succeeds("test -s /tmp/cells", timeout=60)
    out = machine.succeed(as_user("alice", "python3 /etc/sona-test/braille-client.py $SONA_TEST_LIBBRLAPI abc"))
    assert "display: 40 by 1" in out, out
    machine.wait_until_succeeds("grep -q '^1 3 9 ' /tmp/cells", timeout=15)
    assert machine.succeed("sha256sum /etc/brlapi.key") == key
