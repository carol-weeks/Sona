# netinst.nix: Sona's small network-install ISO.
#
# A second, separate installer image, next to the graphical one (iso.nix +
# installer.nix). This one is small and text-only: it boots straight to a
# plain console with Fenrir talking, never starts a desktop, and pulls Sona
# from the internet (github:chasecichorz/Sona) while it installs. It
# carries none of Sona's own sources, which is what keeps it small.
#
# On the console it runs sona-netinstall (installer/sona-netinstall.py),
# the talking, Debian-installer-style questions: sound card, voice,
# network (Wi-Fi if there's no wired network), time zone, keyboard,
# account, disk, then nixos-install.
#
# It works on Intel Macs too (hold Option at the chime to start from it):
# Broadcom's Wi-Fi driver is on it, see "Broadcom Wi-Fi" below.
#
# It needs only the speech it talks through, not the whole Sona desktop, so
# the pieces it shares with sona.nix (Speech Dispatcher with the three
# voices, and Fenrir) are set up here on their own rather than by importing
# sona.nix, which would pull in the whole desktop and make the image large.
#
# Build it with:
#     nix build .#sona-netinst-iso
# The ISO ends up in result/iso, named sona-netinst-....iso.

{ config, lib, pkgs, modulesPath, linda, ... }:

let
  fenrir = pkgs.callPackage ./fenrir.nix { };

  # OpenEVV (Eloquence) for Speech Dispatcher, from the same OpenEVV source
  # Linda uses, exactly as in sona.nix.
  openevv-speechd = pkgs.callPackage ./openevv-speechd.nix { src = linda.inputs.openevv; };

  # RHVoice, English voices only (about 1 GB less than every language),
  # exactly as in sona.nix.
  rhvoice-english = pkgs.rhvoice.overrideAttrs (old: {
    postFixup = (old.postFixup or "") + ''
      cd $out/share/RHVoice
      for d in languages/*; do
        [ "$(basename "$d")" = English ] || rm -rf "$d"
      done
      for v in voices/*; do
        grep -q -i -E '^[[:space:]]*language[[:space:]]*=[[:space:]]*English' "$v/voice.info" || rm -rf "$v"
      done
    '';
  });

  # The installer program and the files it installs from.
  installer = pkgs.runCommand "sona-netinstall" { } ''
    mkdir -p $out/bin $out/share/sona-netinstall
    cp ${./installer/sona-netinstall.py} $out/share/sona-netinstall/sona-netinstall.py
    cp ${./installer/flake.nix} $out/share/sona-netinstall/flake.nix
    cp ${./installer/sona-hardware.py} $out/share/sona-netinstall/sona-hardware.py
    cat > $out/bin/sona-netinstall <<EOF
    #!${pkgs.runtimeShell}
    exec ${pkgs.python3}/bin/python3 $out/share/sona-netinstall/sona-netinstall.py "\$@"
    EOF
    chmod +x $out/bin/sona-netinstall
  '';

  # Fenrir reads /run/sona-voice for the speech module to talk in; the
  # installer's voice step writes the chosen one there and restarts Fenrir.
  fenrir-start = pkgs.writeShellScript "sona-fenrir-start" ''
    module="$(cat /run/sona-voice 2>/dev/null || echo openevv)"
    exec ${fenrir}/bin/fenrir -f -speech-module "$module"
  '';
in
{
  imports = [
    # NixOS's minimal installer ISO (newest kernel, no ZFS), with no desktop
    # of its own. Everything accessible is added below.
    "${modulesPath}/installer/cd-dvd/installation-cd-minimal-new-kernel-no-zfs.nix"
    # Sona's own parts come ready-built, so installing downloads Linda and
    # the voices instead of building them on the new computer.
    ./ready-built.nix
  ];

  networking.hostName = "sona-netinst";

  # What stands on the console before the installer starts. Fenrir reads
  # all of it aloud, so it is one short line. NixOS's own notice there
  # (its version number, the empty passwords, where SSH keys go, nmtui)
  # took forty seconds to hear before the installer's first word.
  services.getty.greetingLine = lib.mkForce "Sona network installer.";
  services.getty.helpLine = lib.mkForce "";

  # A serial console as well as the screen, so the installer can be driven
  # headless (over a serial line, or a remote console) as well as at the
  # keyboard. It still auto-runs on the screen's first console; a serial
  # connection gets a plain shell, from which "sona-netinstall" starts it.
  boot.kernelParams = [ "console=ttyS0,115200" "console=tty0" ];

  # Name the image like the graphical one, but marked "netinst".
  image.baseName = lib.mkForce "sona-netinst-${config.system.nixos.label}-x86_64-linux";
  isoImage.volumeID = lib.mkForce "sona-netinst-${config.system.nixos.release}-x86_64";
  isoImage.appendToMenuLabel = lib.mkForce " Sona netinst";
  # Plain-text boot menu, for the same reason as the graphical ISO: some
  # computers hang switching GRUB to its picture mode.
  isoImage.forceTextMode = true;
  # Squeezed hard: the download is to stay under 2 gigabytes. It takes
  # longer to build, and no longer to start.
  isoImage.squashfsCompression = "zstd -Xcompression-level 19";

  # ===== Kept small =====
  #
  # Nothing here is needed to ask the questions and install from the
  # internet. Together it was about 700 MB of the image.
  # - The copy of all of NixOS's package descriptions (the install takes
  #   them from the internet, through the flake).
  system.installer.channel.enable = false;
  nixpkgs.flake.setNixPath = false;
  nixpkgs.flake.setFlakeRegistry = false;
  # - The manuals. Nobody reads them from a talking console installer.
  documentation.enable = false;
  documentation.doc.enable = false;
  documentation.nixos.enable = false;
  # - The MBROLA voices (270 MB) that eSpeak NG can borrow, and the Flite
  #   voice in Speech Dispatcher. The installer offers three voices and
  #   these are not among them.
  nixpkgs.overlays = [
    (final: prev: {
      espeak-ng = prev.espeak-ng.override { mbrolaSupport = false; };
      speechd = prev.speechd.override { withFlite = false; };
    })
  ];

  # ===== The live user and automatic login on the console =====

  # The minimal installer ISO already logs the user "nixos" (uid 1000) in
  # automatically on the console, with sudo that needs no password. This
  # adds what the installer needs on top: sound (audio), and "linger" so
  # that user's sound server starts with the computer, the same trick
  # sona.nix uses, so Fenrir's speech-dispatcher (which borrows uid 1000's
  # sound) can talk before and during login.
  users.users.nixos.extraGroups = [ "audio" "video" "networkmanager" "input" ];
  users.users.nixos.linger = true;
  security.sudo.wheelNeedsPassword = false;

  # On the first console, start the installer. (A second console, with a
  # plain root shell, is still there on Control+Alt+F2 if anything goes wrong.)
  environment.loginShellInit = ''
    if [ "$(tty 2>/dev/null)" = /dev/tty1 ] && [ -z "$SONA_INSTALL_STARTED" ]; then
      export SONA_INSTALL_STARTED=1
      sona-netinstall
    fi
  '';

  # ===== Sound =====

  services.pipewire = {
    enable = true;
    alsa.enable = true;
    pulse.enable = true;
  };

  # ===== Speech Dispatcher, with Sona's three voices =====
  #
  # The same three voices as a full Sona (sona.nix): OpenEVV (the default,
  # like Linda), RHVoice and eSpeak NG. Only these are loaded, so speech
  # never falls back to a hard-to-understand voice.
  services.speechd.enable = true;
  services.speechd.config =
    builtins.readFile "${config.services.speechd.package}/etc/speech-dispatcher/speechd.conf"
    + ''
      AddModule "openevv" "${openevv-speechd}/libexec/speech-dispatcher-modules/sd_openevv" "openevv.conf"
      AddModule "rhvoice" "${rhvoice-english}/libexec/speech-dispatcher-modules/sd_rhvoice" "rhvoice.conf"
      AddModule "espeak-ng" "sd_espeak-ng" "espeak-ng.conf"
      DefaultModule openevv
      DefaultLanguage "en"
      DefaultRate 50
    '';
  services.speechd.modules.openevv =
    builtins.readFile "${openevv-speechd}/etc/speech-dispatcher/modules/openevv.conf";
  services.speechd.modules.rhvoice = "";
  services.speechd.modules.espeak-ng =
    builtins.readFile "${config.services.speechd.package}/etc/speech-dispatcher/modules/espeak-ng.conf";

  # ===== Fenrir, reading the console =====
  #
  # Fenrir reads the installer aloud. It runs as root and, like sona.nix,
  # borrows the live user's sound server (uid 1000), which is running
  # because that user is logged in automatically and lingers.
  systemd.services.fenrir = {
    description = "Fenrir, the console screen reader";
    wantedBy = [ "multi-user.target" ];
    after = [ "systemd-udev-settle.service" "systemd-vconsole-setup.service"
              "sound.target" "user@1000.service" ];
    wants = [ "user@1000.service" ];
    environment.PULSE_SERVER = "unix:/run/user/1000/pulse/native";
    path = [ pkgs.speechd ];
    serviceConfig = {
      ExecStart = fenrir-start;
      Restart = "on-failure";
      RestartSec = 3;
      StateDirectory = "fenrir";
    };
  };
  system.activationScripts.fenrirSettings = ''
    if [ ! -e /etc/fenrirscreenreader ]; then
      cp -r ${fenrir}/etc/fenrirscreenreader /etc/fenrirscreenreader
      chmod -R u+w /etc/fenrirscreenreader
    fi
  '';
  hardware.uinput.enable = true;

  # ===== Network: NetworkManager, so the installer's Wi-Fi step works =====
  #
  # NetworkManager runs its own wpa_supplicant for Wi-Fi, so the separate
  # one must be off to avoid two of them fighting over the card.
  networking.wireless.enable = lib.mkForce false;
  networking.networkmanager.enable = true;

  # ===== Broadcom Wi-Fi, for Intel Macs =====
  #
  # Most Intel Macs from about 2008 to 2015 have a Broadcom Wi-Fi card
  # that only Broadcom's own "wl" driver runs, and many of them have no
  # network socket: without the driver on this image there would be no
  # way to install at all. So the driver is on the image.
  #
  # It is not free software and it is old, with known security holes
  # (NixOS marks it insecure), so it is allowed by name here, and nothing
  # else that is unfree or insecure is.
  nixpkgs.config.allowUnfreePredicate = pkg: lib.hasPrefix "broadcom-sta" (lib.getName pkg);
  nixpkgs.config.allowInsecurePredicate = pkg: lib.hasPrefix "broadcom-sta" (lib.getName pkg);
  boot.extraModulePackages = [ config.boot.kernelPackages.broadcom_sta ];
  # The driver says it fits every Wi-Fi card there is, from any maker, so
  # left to itself it would load on every computer. It is kept from
  # loading, and sona-broadcom-wifi loads it only where a card needs it.
  boot.blacklistedKernelModules = [ "wl" ];
  # Before NetworkManager looks for Wi-Fi: on a computer with one of those
  # cards (sona-hardware.py knows which), the free drivers that took the
  # card and can't run it let go of it, and wl takes it. Every other
  # computer is left alone, the newer Macs too, whose Broadcom cards
  # (BCM4350, BCM43602) the free brcmfmac driver runs.
  systemd.services.sona-broadcom-wifi = {
    description = "Broadcom's Wi-Fi driver, on the computers that need it";
    wantedBy = [ "multi-user.target" ];
    wants = [ "systemd-udev-settle.service" ];
    after = [ "systemd-udev-settle.service" ];
    before = [ "NetworkManager.service" ];
    path = [ pkgs.kmod pkgs.python3 ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    script = ''
      cards="$(python3 -I ${installer}/share/sona-netinstall/sona-hardware.py --wl-cards)"
      [ -n "$cards" ] || exit 0
      # The free drivers, where nothing else needs them (ssb also runs
      # some old network sockets; then it stays).
      for module in b43 b43legacy brcmsmac bcma ssb; do
        modprobe -r "$module" 2>/dev/null || true
      done
      # A card one of them still holds is let go.
      for card in $cards; do
        if [ -e "/sys/bus/pci/devices/$card/driver" ]; then
          echo "$card" > "/sys/bus/pci/devices/$card/driver/unbind" || true
        fi
      done
      # (A module kept from loading automatically can still be loaded
      # by name, which is this.)
      modprobe wl
    '';
  };

  # ===== What the installer needs on the live image =====
  environment.systemPackages = [
    installer
    fenrir
    # pactl, for the installer's talking sound-card step (it talks to the
    # running PipeWire through its PulseAudio side).
    pkgs.pulseaudio
    pkgs.python3
    pkgs.parted
    pkgs.gptfdisk
    pkgs.dosfstools
    pkgs.e2fsprogs
    pkgs.util-linux
    pkgs.mkpasswd
    pkgs.networkmanager
    pkgs.pciutils
    pkgs.git
    pkgs.nixos-install-tools
  ];

  # Keep the live image from assuming it will configure itself from a
  # channel; the install uses the flake.
  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  system.stateVersion = "26.11";
}
