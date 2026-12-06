# checks/login-test.py: Sona's talking login screen (login-screen.nix,
# sona-tools/sona-login), in a virtual machine nobody sees. The computer
# has automatic login turned off the way Sona Manager turned it off before
# December 2026 (sona.consoleLogin), so this also shows that those people
# get the talking login screen now, not the text console.
#
#   - The login screen comes up and says "Sona login" and asks for the
#     password, out loud.
#   - A wrong password is said to be wrong.
#   - The right one logs in, the keyring is opened with it, and the
#     screen reader talks on the desktop.
#   - Logging out ends at the login screen, which talks again.
#
# Everything the machine's sound card plays is recorded, one file for each
# step, into this build's result (1-login-screen.wav and so on), so it can
# be listened to or turned into text afterwards:
#     nix build -L .#sona-login-test --print-out-paths
#
# Run it with:   nix build -L .#sona-login-test

import array
import os
import wave

# A recording with speech in it measures far above this; silence is zero.
HEARD = 0.002
VOICE_LOG = "journalctl -b -u sona-login-voice --no-pager -o cat"


def person(command):
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def capture(name):
    """Record the sound card into the result, from now until stop()."""
    path = os.path.join(str(machine.out_dir), name)
    machine.send_monitor_command(f"wavcapture {path} nowhere 44100 16 2")
    return path


def stop(path):
    machine.send_monitor_command("stopcapture 0")
    machine.sleep(1)
    with wave.open(path, "rb") as w:
        frames = w.readframes(w.getnframes())
    samples = array.array("h", frames)
    if not samples:
        return 0.0
    loud = (sum(s * s for s in samples) / len(samples)) ** 0.5 / 32768
    print(f"{os.path.basename(path)}: {loud:.5f} ({len(samples) // 88200} seconds)")
    return loud


def said(words, timeout=120):
    machine.wait_until_succeeds(f"{VOICE_LOG} | grep -qF 'Said: {words}'", timeout=timeout)


start_all()
first = capture("1-login-screen.wav")

with subtest("The login screen comes up and talks, instead of the text console"):
    machine.wait_for_unit("display-manager.service", timeout=300)
    machine.wait_until_succeeds("pgrep -u lightdm -f 'sona-login(-wrapped)? greeter'", timeout=180)
    machine.wait_for_unit("sona-login-voice.service", timeout=120)
    machine.succeed("test \"$(cat /etc/sona/login)\" = talking")
    said("Sona login. Password for Sona.")
    machine.sleep(10)
    print(machine.succeed(VOICE_LOG))
    print("The login screen is on virtual terminal", machine.succeed("fgconsole").strip())
    assert stop(first) > HEARD, "The login screen said nothing that reached the sound card."
    machine.screenshot("login-screen")

with subtest("A wrong password is said to be wrong"):
    wrong = capture("2-wrong-password.wav")
    machine.send_chars("not-it\n")
    said("Wrong password, try again.", timeout=60)
    machine.sleep(6)
    assert stop(wrong) > HEARD, "Nothing was heard after a wrong password."
    machine.fail("pgrep -u sona -f 'bin/[.]?sona-session'")

with subtest("The right password logs in, and the screen reader talks"):
    desktop = capture("3-desktop.wav")
    machine.send_chars("sona\n")
    try:
        machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=120)
    finally:
        print(machine.execute("cat /var/log/lightdm/*greeter*.log /var/log/lightdm/lightdm.log")[1])
    machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?metacity'", timeout=120)
    machine.wait_until_succeeds(person("linda -k"), timeout=240)
    machine.sleep(20)
    # A window opens: the screen reader must say its name.
    machine.execute(person("sona gui") + " >/dev/null 2>&1 &")
    machine.sleep(15)
    assert stop(desktop) > HEARD, "Nothing was heard after logging in."
    machine.screenshot("desktop")

with subtest("The keyring was opened with the login password"):
    # Made with the password typed at the login screen, and open, with no
    # question about it (sona-keyring's offer to take the password away
    # is only for automatic login).
    keyring = "/home/sona/.local/share/keyrings/login.keyring"
    machine.wait_until_succeeds(f"test -e {keyring}", timeout=60)
    machine.succeed(f"head -c 12 {keyring} | grep -q GnomeKeyring")
    locked = machine.succeed(person(
        "gdbus call --session --dest org.freedesktop.secrets "
        "--object-path /org/freedesktop/secrets/collection/login "
        "--method org.freedesktop.DBus.Properties.Get "
        "org.freedesktop.Secret.Collection Locked"))
    assert "false" in locked, "The keyring is locked after logging in: " + locked
    machine.fail("pgrep -u sona -f gcr-prompter")
    machine.fail("pgrep -u sona -f 'sona-keyring'")

with subtest("Logging out ends at the login screen, which talks again"):
    before = int(machine.succeed(f"{VOICE_LOG} | grep -c 'Said: Sona login' || true").strip())
    again = capture("4-after-log-out.wav")
    machine.succeed(person("sona-session logout"))
    machine.wait_until_fails("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=60)
    machine.wait_until_succeeds(
        f"[ $({VOICE_LOG} | grep -c 'Said: Sona login') -gt {before} ]", timeout=120)
    machine.sleep(8)
    assert stop(again) > HEARD, "The login screen said nothing after logging out."
    machine.succeed("systemctl is-active display-manager.service")

with subtest("Without its helper, the login screen still talks, by itself"):
    # On a computer where nobody was ever logged in automatically there is
    # no helper (sona-login-voice), and nobody's sound server runs before
    # logging in: the login screen then starts Speech Dispatcher in its own
    # account, with that account's own sound server.
    # The helper is kept from starting until the machine starts again. Its
    # door (/run/sona-login/voice) stays behind, with nobody answering it.
    machine.succeed("mkdir -p /run/systemd/system/sona-login-voice.service.d && "
                    "printf '[Service]\\nExecCondition=/run/current-system/sw/bin/false\\n' "
                    "> /run/systemd/system/sona-login-voice.service.d/off.conf && "
                    "systemctl daemon-reload")
    machine.succeed("systemctl stop sona-login-voice.service")
    machine.succeed("systemctl stop display-manager.service")
    machine.succeed("loginctl disable-linger sona && systemctl stop user@1000.service")
    alone = capture("5-without-helper.wav")
    machine.succeed("systemctl start display-manager.service")
    machine.wait_until_succeeds("pgrep -u lightdm -f 'sona-login(-wrapped)? greeter'", timeout=120)
    try:
        machine.wait_until_succeeds("pgrep -u lightdm -f speech-dispatcher", timeout=60)
        machine.sleep(12)
    finally:
        print(machine.execute("cat /var/log/lightdm/seat0-greeter.log")[1])
    assert stop(alone) > HEARD, "Without its helper, the login screen said nothing."
    machine.fail("systemctl is-active sona-login-voice.service")
