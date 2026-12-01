# iso.nix: the Sona live ISO.
#
# Boots straight into MATE with Linda talking, as the user "nixos" (no
# password). It has the normal NixOS graphical installer (Calamares) on it.
#
# Build it with:
#     nix build ~/nixos-setup#sona-iso
# The ISO ends up in the "result/iso" folder, named sona-....iso.

{ config, lib, pkgs, modulesPath, ... }:

{
  imports = [
    # NixOS's own graphical installer ISO, with Calamares. It has no desktop
    # of its own; Sona's MATE comes from sona.nix.
    "${modulesPath}/installer/cd-dvd/installation-cd-graphical-calamares.nix"
    ./sona.nix
  ];

  networking.hostName = "sona-live";

  # NixOS's installer ISO includes ZFS, which Sona's installer doesn't use
  # and which often doesn't support the newest kernel yet (Sona uses
  # linuxPackages_latest), so it's left out.
  boot.supportedFilesystems.zfs = lib.mkForce false;

  # Log in to MATE automatically as the live user.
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

  # Faster to build and still small enough.
  isoImage.squashfsCompression = "zstd -Xcompression-level 6";

  system.stateVersion = "26.11";
}
