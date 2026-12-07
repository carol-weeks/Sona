# kids-iso.nix: the dedicated "Sona Kids" live image.
#
# It is an ordinary Sona (sona.nix) that boots straight into Sona Kids: the
# account that logs in automatically is a kids account (sona.kids.enable,
# kids.nix), so sona-session starts the locked, child-safe kids launcher
# instead of the normal desktop, and the text-console keys are blocked.
#
# Build it in the Sona folder with:
#     nix build .#sona-kids-iso
# The ISO ends up in result/iso, named sona-kids-....iso.
#
# A cheap x86 touch or 2-in-1 laptop is the computer this is meant for, so
# the NVIDIA-at-boot handling of the main live ISO (iso.nix) is left out:
# those machines use their built-in graphics, which load by themselves.
# That also keeps the closure smaller.

{ config, lib, pkgs, modulesPath, ... }:

{
  imports = [
    "${modulesPath}/installer/cd-dvd/installation-cd-graphical-calamares.nix"
    ./sona.nix
    ./broadcom-wifi.nix
  ];

  networking.hostName = "sona-kids";

  # Sona Kids for the whole computer: the automatic-login account below is
  # the kids account, and the console keys are locked (kids.nix).
  sona.kids.enable = true;

  boot.supportedFilesystems.zfs = lib.mkForce false;
  systemd.services.xe-daemon.unitConfig.ConditionVirtualization = "xen";
  systemd.services.xe-linux-distribution.unitConfig.ConditionVirtualization = "xen";

  # Log in automatically as the live kids user, with no screen reader (the
  # child can see). A grown-up can still turn the reader on with
  # Control+Alt+N (kids.nix).
  services.displayManager.autoLogin = {
    enable = true;
    user = "nixos";
  };
  users.users.nixos.extraGroups = [ "networkmanager" "audio" "video" "brlapi" ];

  # The file names and the USB stick's name say Sona Kids.
  image.baseName = lib.mkForce "sona-kids-${config.system.nixos.label}-x86_64-linux";
  isoImage.volumeID = lib.mkForce "sona-kids-${config.system.nixos.release}-x86_64";
  isoImage.appendToMenuLabel = lib.mkForce " Sona Kids live";
  isoImage.forceTextMode = true;
  isoImage.squashfsCompression = "zstd -Xcompression-level 6";

  system.stateVersion = "26.11";
}
