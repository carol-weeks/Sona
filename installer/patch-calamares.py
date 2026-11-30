# Adds Sona to the NixOS installer (Calamares). Run at build time by
# installer.nix with the installer's folder as the only argument.
import sys
root = sys.argv[1]
# sona-hardware.py, which finds NVIDIA graphics and virtual machines.
hardware = open(sys.argv[2]).read().split('\nif __name__ == "__main__":')[0]

# 1. Only two choices: Sona (the default) and a talking console with no
#    desktop. The other desktops are removed, because they would install a
#    system with no screen reader running.
conf = root + "/etc/calamares/modules/packagechooser.conf"
s = open(conf).read()
s = s.replace("default: gnome", "default: sona", 1)
assert s.count("items:\n") == 1
s = s[:s.index("items:\n")] + '''items:
    - id: sona
      packages: [ sona ]
      name: Sona
      description: "Sona: the MATE desktop with the Linda screen reader talking from the moment you log in, the Windows XP look and sounds, TeamTalk, Wine with Wine Access, and Linda Remote set up for Sona support."

    - id: ""
      packages: [ ]
      name: "No desktop, talking console"
      description: "A text console only, with no desktop. Speakup reads the console with the eSpeak NG voice from the moment the computer starts. For servers and people who like the command line."
'''
open(conf, "w").write(s)

# The "Unfree software" page is left out: Sona always allows unfree
# programs (TeamTalk, VMware, Steam, Brave need it), and the page reads as
# unlabeled text to a screen reader.
settings = root + "/etc/calamares/settings.conf"
t = open(settings).read()
assert t.count("  - notesqml@unfree\n") == 1
t = t.replace("  - notesqml@unfree\n", "", 1)
open(settings, "w").write(t)

# 2. What Sona adds to the configuration.nix the installer writes.
py = root + "/lib/calamares/modules/nixos/main.py"
s = open(py).read()
cfgsona = '''
cfgsona = """\\
  # ===== Sona =====
  # Sona itself comes from github:chasecichorz/Sona (see flake.nix), so
  # Update everything in Sona Manager brings new Sona features too.

"""
'''
anchor = "\ndef run():"
assert s.count(anchor) == 1
s = s.replace(anchor, cfgsona + "\n" + hardware + "\n" + anchor, 1)

old = '    if gs.value("packagechooser_packagechooser") == "gnome":'
assert s.count(old) == 1
s = s.replace(old, '    if gs.value("packagechooser_packagechooser") == "sona":\n        cfg += cfgsona\n        # NVIDIA graphics and virtual machines (sona-hardware.py).\n        cfg += sona_hardware()\n    elif gs.value("packagechooser_packagechooser") == "gnome":', 1)

# Sound, graphics and braille display permissions for the Sona user.
old = '        groups = ["networkmanager", "wheel"]'
assert s.count(old) == 1
s = s.replace(old, old + '\n        if gs.value("packagechooser_packagechooser") == "sona":\n            groups += ["audio", "video", "brlapi"]', 1)

# Sona always logs in automatically, so Linda starts talking without a
# silent login screen.
old = """            gs.value("autoLoginUser") is not None
            and gs.value("packagechooser_packagechooser") is not None"""
assert s.count(old) == 1
s = s.replace(old, """            (gs.value("autoLoginUser") is not None
             or gs.value("packagechooser_packagechooser") == "sona")
            and gs.value("packagechooser_packagechooser") is not None""", 1)

# Sona always allows unfree programs, so the installer also keeps closed
# drivers (some Wi-Fi cards need them) in hardware-configuration.nix.
old = '    if gs.value("nixos_allow_unfree"):'
assert s.count(old) == 1
s = s.replace(old, '    if gs.value("nixos_allow_unfree") or gs.value("packagechooser_packagechooser") == "sona":', 1)

# "No desktop" gets Speakup console speech with espeakup, and the espeak-ng
# command for the user.
cfgespeakup = '''
cfgespeakup = """\\
  # Speakup reads the text console aloud with the eSpeak NG voice
  # (espeakup), from the moment the computer starts.
  boot.kernelModules = [ "speakup_soft" ];
  systemd.services.espeakup = {
    description = "Speakup console speech with eSpeak NG";
    wantedBy = [ "multi-user.target" ];
    after = [ "systemd-modules-load.service" "sound.target" ];
    serviceConfig = {
      Type = "forking";
      PIDFile = "/run/espeakup.pid";
      ExecStart = "${pkgs.espeakup}/bin/espeakup --default-voice=en";
      Restart = "always";
    };
  };

"""
'''
anchor = "\ndef run():"
assert s.count(anchor) == 1
s = s.replace(anchor, cfgespeakup + anchor, 1)
old = '''    else:
        catenate(variables, "pkgs", "")'''
assert s.count(old) == 1
s = s.replace(old, '''    else:
        cfg += cfgespeakup
        catenate(variables, "pkgs", " espeak-ng ")''', 1)

# 3. For Sona, put Sona's flake.nix and flake.lock next to
#    configuration.nix and install from them.
old = '''    progress = NixProgress()
'''
new = '''    if gs.value("packagechooser_packagechooser") == "sona":
        subprocess.check_output(
            ["pkexec", "sh", "-c",
             'cp -r /run/current-system/sw/share/sona-install/. "$1/etc/nixos/" && '
             'chmod -R u+w "$1/etc/nixos" && '
             'sed -i "s/@@username@@/$2/" "$1/etc/nixos/flake.nix"',
             "sh", root_mount_point, gs.value("username")],
            stderr=subprocess.STDOUT,
        )
        nixosInstallCmd.extend(["--flake", root_mount_point + "/etc/nixos#sona"])

    progress = NixProgress()
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
open(py, "w").write(s)
print("Sona added to the installer")
