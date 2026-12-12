# Adds Sona to the NixOS installer (Calamares). Run at build time by
# installer.nix with the installer's folder as the only argument.
import sys
root = sys.argv[1]
# sona-hardware.py, which finds NVIDIA graphics and virtual machines.
hardware = open(sys.argv[2]).read().split('\nif __name__ == "__main__":')[0]

# 1. Choose Full Sona or Minimal Sona: keep packagechooser in settings.conf and
#    offer the two Sona profiles in packagechooser.conf.
#    The "Unfree software" page is left out: Sona always allows unfree
#    programs (TeamTalk, VMware, Steam, Brave need it), and the page reads as
#    unlabeled text to a screen reader.
settings = root + "/etc/calamares/settings.conf"
t = open(settings).read()
assert t.count("  - notesqml@unfree\n") == 1
t = t.replace("  - notesqml@unfree\n", "", 1)
assert "  - packagechooser\n" in t
open(settings, "w").write(t)

chooser = root + "/etc/calamares/modules/packagechooser.conf"
open(chooser, "w").write('''mode: required
method: legacy
labels:
    step: "Programs"
default: sona
items:
    - id: sona
      name: "Full Sona (recommended)"
      description: "Every Sona program: office, email, media, games, studio, voice chat, Windows and Android tools, and coding helpers. Anything you don't want can be removed later in Sona Manager."
    - id: sona-minimal
      name: "Minimal Sona"
      description: "Just the desktop, the Linda screen reader, Sona Manager, the file manager, text editor, document and picture viewers, archive manager, Dictation, and the Brave web browser. Every other Sona program can be added later in Sona Manager."
''')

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

# A fault in finding the hardware must never stop an installation: then the
# installer goes on without those lines and notes it in its log.
old = '    if gs.value("packagechooser_packagechooser") == "gnome":'
assert s.count(old) == 1
s = s.replace(old, '''    if gs.value("packagechooser_packagechooser") in ("sona", "sona-minimal"):
        cfg += cfgsona
        # NVIDIA graphics and virtual machines (sona-hardware.py).
        try:
            cfg += sona_hardware()
        except Exception as e:
            libcalamares.utils.warning("Sona: this computer's hardware could not be looked at, so no lines were added for its graphics or virtual machine: {!r}".format(e))
    elif gs.value("packagechooser_packagechooser") == "gnome":''', 1)

# Sound, graphics and braille display permissions for the Sona user.
old = '        groups = ["networkmanager", "wheel"]'
assert s.count(old) == 1
s = s.replace(old, old + '\n        if gs.value("packagechooser_packagechooser") in ("sona", "sona-minimal"):\n            groups += ["audio", "video", "brlapi"]', 1)

# Sona always logs in automatically, so Linda starts talking without a
# silent login screen.
old = """            gs.value("autoLoginUser") is not None
            and gs.value("packagechooser_packagechooser") is not None"""
assert s.count(old) == 1
s = s.replace(old, """            (gs.value("autoLoginUser") is not None
             or gs.value("packagechooser_packagechooser") in ("sona", "sona-minimal"))
            and gs.value("packagechooser_packagechooser") is not None""", 1)

# Sona always allows unfree programs, so the installer also keeps closed
# drivers (some Wi-Fi cards need them) in hardware-configuration.nix.
old = '    if gs.value("nixos_allow_unfree"):'
assert s.count(old) == 1
s = s.replace(old, '    if gs.value("nixos_allow_unfree") or gs.value("packagechooser_packagechooser") in ("sona", "sona-minimal"):', 1)

# Default to Full Sona when packagechooser wasn't answered (for example an
# unattended install from Sona Linux Installer).
old = """def run():
    \"\"\"NixOS Configuration.\"\"\"
"""
assert s.count(old) == 1
s = s.replace(old, old + """    if not libcalamares.globalstorage.value("packagechooser_packagechooser"):
        libcalamares.globalstorage.insert("packagechooser_packagechooser", "sona")
""", 1)

# 3. For Sona, put Sona's flake.nix and flake.lock next to
#    configuration.nix and install from them. With them goes what this
#    computer needed to work while installing (sona-hardware.json), and
#    whether Full Sona or Minimal Sona was chosen (sona-programs.json).
old = '''    progress = NixProgress()
'''
new = '''    if gs.value("packagechooser_packagechooser") in ("sona", "sona-minimal"):
        # What made this computer work while installing and has to be there
        # from the new computer's first start goes into sona-hardware.json
        # (sona-extra.nix reads it). So far: Broadcom's Wi-Fi driver, when
        # it is what the Wi-Fi is running on now (many Intel Macs). Without
        # it the new computer would start with no Wi-Fi, and so with no
        # way to fetch the driver. A fault here never stops the install.
        sona_hardware_file = ""
        try:
            import json as sona_json
            sona_found = hardware_json()
            if sona_found:
                sona_hardware_file = sona_json.dumps(sona_found)
        except Exception as e:
            libcalamares.utils.warning("Sona: this computer's hardware could not be looked at, so nothing was noted for its Wi-Fi driver: {!r}".format(e))
        import json as sona_prog_json
        sona_choice = (
            {"base": "minimal", "removed": [], "added": []}
            if gs.value("packagechooser_packagechooser") == "sona-minimal"
            else {"base": "full", "removed": ["evolution"], "added": []}
        )
        sona_programs_file = sona_prog_json.dumps(sona_choice, indent=2)
        subprocess.check_output(
            ["pkexec", "sh", "-c",
             'cp -r /run/current-system/sw/share/sona-install/. "$1/etc/nixos/" && '
             'chmod -R u+w "$1/etc/nixos" && '
             'sed -i "s/@@username@@/$2/" "$1/etc/nixos/flake.nix" && '
             '{ [ -z "$3" ] || echo "$3" > "$1/etc/nixos/sona-hardware.json"; } && '
             'echo "$4" > "$1/etc/nixos/sona-programs.json"',
             "sh", root_mount_point, gs.value("username"), sona_hardware_file, sona_programs_file],
            stderr=subprocess.STDOUT,
        )
        nixosInstallCmd.extend(["--flake", root_mount_point + "/etc/nixos#sona"])

    progress = NixProgress()
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)

# 3b. The Wi-Fi networks joined on the live disc (with sona-start-installer
#     or otherwise) go to the new computer too, so that it is online from
#     its first start without typing the password again. NetworkManager
#     keeps each one, password included, in a file only root can read; the
#     copy is made the same way (mode 600, owned by root). A network that
#     was joined only for the live disc's own user is made one for
#     everyone, as the new computer has no such user. A fault here never
#     stops the install.
old = '''        nixosInstallCmd.extend(["--flake", root_mount_point + "/etc/nixos#sona"])
'''
assert s.count(old) == 1
s = s.replace(old, old + '''        try:
            sona_wifi_from = "/etc/NetworkManager/system-connections"
            sona_wifi_to = root_mount_point + sona_wifi_from
            for sona_name in sorted(os.listdir(sona_wifi_from)):
                sona_path = os.path.join(sona_wifi_from, sona_name)
                if not sona_name.endswith(".nmconnection") or not os.path.isfile(sona_path):
                    continue
                with open(sona_path) as sona_f:
                    sona_text = sona_f.read()
                if "\\ntype=wifi\\n" not in "\\n" + sona_text:
                    continue
                sona_text = "".join(sona_line for sona_line in sona_text.splitlines(True)
                                    if not sona_line.startswith("permissions="))
                os.makedirs(sona_wifi_to, mode=0o700, exist_ok=True)
                sona_fd = os.open(os.path.join(sona_wifi_to, sona_name),
                                  os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(sona_fd, "w") as sona_f:
                    sona_f.write(sona_text)
                libcalamares.utils.debug("Sona: Wi-Fi network {} carried over".format(sona_name))
        except Exception as e:
            libcalamares.utils.warning("Sona: the Wi-Fi networks of the live disc could not be carried over: {!r}".format(e))
''', 1)

# 4. Spoken progress while Sona installs. Each 10 percent, and the end,
#    is written to the installer's log as a "SONA-SAY:" line, which
#    sona-install-speech (installer.nix) reads and says.
old = """            libcalamares.job.setprogress(mapped)
"""
assert s.count(old) == 1
s = s.replace(old, old + """            tenth = int(progress.fraction * 10)
            if 0 < tenth < 10 and tenth > sona_said:
                sona_said = tenth
                libcalamares.utils.debug("SONA-SAY: Installing Sona, {} percent.".format(tenth * 10))
""", 1)
old = """    progress = NixProgress()
"""
assert s.count(old) == 1
s = s.replace(old, old + "    sona_said = 0\n", 1)
old = """    libcalamares.job.setprogress(INSTALL_PROGRESS_END)
    return None"""
assert s.count(old) == 1
s = s.replace(old, """    libcalamares.utils.debug("SONA-SAY: Sona is installed.")
""" + old, 1)
# When installing Sona fails, that is said too, at once and whatever
# Calamares writes in its log afterwards. The words are the ones
# sona-install-speech uses for any failed installation (FAILED there), so
# that the sentence is said once.
for old in ('            return (_("nixos-install failed"), _(output))\n',
            '        return (_("nixos-install failed"), _("Installation failed to complete"))\n'):
    assert s.count(old) == 1
    indent = old[:len(old) - len(old.lstrip())]
    s = s.replace(old, indent + '''libcalamares.utils.debug("SONA-SAY: The installation failed. The installer's window says why.")
''' + old, 1)

# The result must still be a program Python can read. A mistake here would
# otherwise only show when someone presses Install.
compile(s, py, "exec")
open(py, "w").write(s)
print("Sona added to the installer")
