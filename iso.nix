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
    # The drivers only some computers may load (NVIDIA's), and how the
    # disc picks the right one at startup.
    ./mega-hardware.nix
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

  # Call it Sona: the ISO file is simply sona.iso, easy to remember (the
  # NixOS version in the old name was not Sona's and confused people). A
  # new disc replaces the old one under the same name. The USB stick's name
  # is sona-<release>-x86_64.
  image.baseName = lib.mkForce "sona";
  isoImage.volumeID = lib.mkForce "sona-${config.system.nixos.release}-x86_64";
  isoImage.appendToMenuLabel = lib.mkForce " Sona live";

  # The USB stick's boot menu (GRUB) uses plain text, not pictures. On some
  # computers, Lenovo laptops among them, GRUB stopped with a blank screen
  # while it switched to its picture mode, and Sona never started. Text
  # works on every computer, and nobody here needs the pictures.
  isoImage.forceTextMode = true;

  # Faster to build and still small enough.
  isoImage.squashfsCompression = "zstd -Xcompression-level 6";

  # ===== Graphics =====
  # NVIDIA's current driver and its 580 driver are both on the disc, and
  # the right one (or nouveau) is chosen at startup: mega-hardware.nix.

  system.stateVersion = "26.11";
}
