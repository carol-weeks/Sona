# iso.nix: the Sona live ISO.
#
# Boots straight into the Sona desktop with Linda talking, as the user "nixos" (no
# password). It has the normal NixOS graphical installer (Calamares) on it.
#
# Build it in the Sona folder with:
#     nix build .#sona-iso
# The ISO ends up in the "result/iso" folder, named sona-....iso.

{ config, lib, pkgs, modulesPath, sona-linux-installer, ... }:

{
  imports = [
    # NixOS's own graphical installer ISO, with Calamares. It has no desktop
    # of its own; Sona's desktop comes from sona.nix.
    "${modulesPath}/installer/cd-dvd/installation-cd-graphical-calamares.nix"
    ./sona.nix
    # Broadcom's Wi-Fi driver, for Intel Macs (hold Option at the chime to
    # start from the disc).
    ./broadcom-wifi.nix
    # Starting this disc from Windows, with no USB stick: the Sona Linux
    # Installer (github:chasecichorz/sona-linux-installer) puts the disc on
    # a partition of its own and restarts into it, and the disc then
    # installs Sona with the answers given in Windows.
    sona-linux-installer.nixosModules.sona-from-windows
  ];

  sona.fromWindows = {
    enable = true;
    # The same hardware finder the Calamares installer uses.
    hardwareScript = ./installer/sona-hardware.py;
  };

  networking.hostName = "sona-live";

  # NixOS's installer ISO includes ZFS, which Sona's installer doesn't use
  # and which often doesn't support the newest kernel yet (Sona uses
  # linuxPackages_latest), so it's left out.
  boot.supportedFilesystems.zfs = lib.mkForce false;

  # NixOS's installer starts the helper for Xen servers (XenServer and
  # XCP-ng) on every computer. Anywhere else it stops at startup with an
  # error, and shows as a failed service. Now it only starts inside Xen.
  systemd.services.xe-daemon.unitConfig.ConditionVirtualization = "xen";
  systemd.services.xe-linux-distribution.unitConfig.ConditionVirtualization = "xen";

  # Log in automatically as the live user.
  services.displayManager.autoLogin = {
    enable = true;
    user = "nixos";
  };
  # The live user's extra permissions, the same as on Chase's computers.
  users.users.nixos.extraGroups = [ "networkmanager" "audio" "video" "brlapi" ];

  # NetworkManager handles Wi-Fi. It runs wpa_supplicant itself (NixOS's
  # networkmanager module turns networking.wireless on, controlled by
  # NetworkManager), so networking.wireless must not be forced off here: that
  # left the live system with no wpa_supplicant, and Wi-Fi stayed
  # "unavailable" with no networks found.

  # Call it Sona: the ISO file is sona-<version>-x86_64-linux.iso and the
  # USB stick's name is sona-<release>-x86_64.
  image.baseName = lib.mkForce "sona-${config.system.nixos.label}-x86_64-linux";
  isoImage.volumeID = lib.mkForce "sona-${config.system.nixos.release}-x86_64";
  isoImage.appendToMenuLabel = lib.mkForce " Sona live";

  # The USB stick's boot menu (GRUB) uses plain text, not pictures. On some
  # computers, Lenovo laptops among them, GRUB stopped with a blank screen
  # while it switched to its picture mode, and Sona never started. Text
  # works on every computer, and nobody here needs the pictures.
  isoImage.forceTextMode = true;

  # Faster to build and still small enough.
  isoImage.squashfsCompression = "zstd -Xcompression-level 6";

  # ===== Graphics: NVIDIA's driver or the usual one, chosen at startup =====
  #
  # One ISO for every computer. NVIDIA's driver is on it, and at startup
  # sona-live-graphics (below) looks at the graphics card:
  #   - an NVIDIA GTX 16, RTX or newer card: NVIDIA's driver. The free
  #     nouveau driver faults on new cards (an RTX 5070, for one) soon
  #     after the desktop starts, and the screen, and with it Linda, stops
  #     responding;
  #   - an older NVIDIA card: nouveau, as before. NVIDIA's current driver
  #     doesn't know those cards;
  #   - anything else: the usual drivers, which load by themselves.
  # A laptop with built-in graphics and an NVIDIA card runs its desktop on
  # the built-in graphics, with NVIDIA's driver loaded beside it.
  #
  # When NVIDIA's driver is the one running, the installer sets the new
  # computer up with it too (installer/sona-hardware.py), from this ISO,
  # with nothing to download.
  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia = {
    modesetting.enable = true;
    open = true;
    nvidiaSettings = true;
    package = config.boot.kernelPackages.nvidiaPackages.stable;
  };
  # NixOS would load NVIDIA's kernel modules on every computer, and stop
  # nouveau on every computer. Neither loads by itself here;
  # sona-live-graphics loads the right one. (NixOS's NVIDIA settings
  # already keep nouveau from loading by itself.)
  boot.blacklistedKernelModules = [ "nvidia" "nvidia_modeset" "nvidia_drm" "nvidia_uvm" ];
  systemd.services.sona-live-graphics = {
    description = "Choose the graphics driver for this computer";
    requiredBy = [ "display-manager.service" ];
    before = [ "display-manager.service" ];
    after = [ "systemd-modules-load.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    path = [ pkgs.kmod pkgs.coreutils ];
    script = ''
      # With more than one NVIDIA card the newest decides, the one with the
      # highest device id, as newest_nvidia does in
      # installer/sona-hardware.py. The first card found used to decide, so
      # an old card in the first slot put a new one beside it on nouveau.
      newest=
      for card in /sys/bus/pci/devices/*; do
        case "$(cat "$card/class")" in
          0x03*) ;;
          *) continue ;;
        esac
        [ "$(cat "$card/vendor")" = 0x10de ] || continue
        # A card whose id can't be read counts as the oldest there is, as
        # it does in sona-hardware.py: alone, it gets nouveau as before.
        device=$(cat "$card/device") || device=
        [ -n "$device" ] || device=0
        if [ -z "$newest" ] || [ "$((device))" -gt "$((newest))" ]; then
          newest=$device
        fi
      done
      # The same rule as nvidia_driver in installer/sona-hardware.py:
      # 0x1E00 and up are GTX 16, RTX and newer.
      if [ -z "$newest" ]; then
        echo "No NVIDIA card: the usual drivers."
      elif [ "$((newest))" -ge "$((0x1E00))" ]; then
        echo "NVIDIA card $newest: NVIDIA's driver."
        modprobe -a nvidia nvidia_modeset nvidia_uvm nvidia_drm \
          || echo "NVIDIA's driver didn't load."
      else
        echo "NVIDIA card $newest: the nouveau driver."
        modprobe nouveau || echo "nouveau didn't load."
      fi
    '';
  };
  # The display server gets no fixed driver. It picks one for each card
  # itself: NVIDIA's for a card that NVIDIA's kernel driver runs (the
  # OutputClass below, the same rule other distributions ship), and its
  # usual choice for everything else.
  services.xserver.drivers = lib.mkForce [ ];
  services.xserver.externallyConfiguredDrivers = [ "nvidia" ];
  services.xserver.modules = [
    config.hardware.nvidia.package.bin
    pkgs.xf86-video-fbdev
  ];
  services.xserver.config = lib.mkAfter ''
    Section "OutputClass"
      Identifier "nvidia"
      MatchDriver "nvidia-drm"
      Driver "nvidia"
      Option "AllowEmptyInitialConfiguration"
    EndSection
  '';

  system.stateVersion = "26.11";
}
