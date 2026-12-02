# iso-nvidia.nix: what the NVIDIA edition of the Sona ISO adds to iso.nix.
#
# The regular ISO starts NVIDIA cards on the free nouveau driver. On new
# cards (an RTX 5070, for one) nouveau faults soon after the desktop
# starts, and the screen, and with it Linda, stops responding. This edition
# runs NVIDIA's own driver from the start, and installs it too, with no
# downloading: what the installer writes for the new computer
# (installer/sona-hardware.py) uses the same driver that is on this ISO.
#
# It is for GTX 16, RTX and newer cards, the ones NVIDIA's open kernel
# modules support. Older NVIDIA cards, and computers without NVIDIA
# graphics, use the regular ISO.
#
# On a laptop that also has built-in graphics, the installed system gets
# PRIME offload (the installer finds the two chips). The live system
# can't: PRIME needs each chip's address, which is different on every
# laptop. There the live desktop runs on the NVIDIA card, and the laptop's
# own screen may stay dark until Sona is installed; speech works.
#
# Build it with:
#     nix build .#sona-iso-nvidia

{ config, lib, ... }:

{
  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia = {
    modesetting.enable = true;
    open = true;
    nvidiaSettings = true;
    package = config.boot.kernelPackages.nvidiaPackages.stable;
  };
  # Start the desktop even when no screen is wired to the NVIDIA card, as
  # on most laptops with two graphics chips. Without this there would be
  # no desktop at all, and so no speech.
  services.xserver.screenSection = ''
    Option "AllowEmptyInitialConfiguration" "true"
  '';

  # sona-nvidia-<version>-x86_64-linux.iso, on a stick named
  # sona-nvidia-<release>.
  image.baseName = lib.mkOverride 40 "sona-nvidia-${config.system.nixos.label}-x86_64-linux";
  isoImage.volumeID = lib.mkOverride 40 "sona-nvidia-${config.system.nixos.release}";
  isoImage.appendToMenuLabel = lib.mkOverride 40 " Sona live, NVIDIA";
}
