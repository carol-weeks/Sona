# mega-hardware.nix: the drivers on Sona's big install disc (iso.nix) that
# not every computer may load, and how the disc picks the right one at
# startup by itself. Nobody chooses anything, and the boot menu is the
# same for every computer.
#
# What is on the disc, and why some drivers are not, is written down in
# the pull request that added this file ("The install disc carries more
# drivers and picks the right one by itself"). In short: almost every
# driver is part of the kernel and loads by itself, and the free and
# redistributable firmware (linux-firmware, sof-firmware, alsa-firmware
# and the rest) is already on the disc through NixOS's installer. What
# needed choosing is:
#   - graphics: NVIDIA's current driver, NVIDIA's 580 driver, or nouveau
#     (this file);
#   - Wi-Fi: Broadcom's wl driver for Intel Macs (broadcom-wifi.nix).
#
# ===== Graphics: which NVIDIA driver, chosen at startup =====
#
# One disc for every computer. At startup sona-live-graphics (below) asks
# installer/sona-hardware.py (live_graphics) which driver the graphics
# card needs. The newest NVIDIA card decides:
#   - GTX 16, RTX and newer (Turing, 2018, and later): NVIDIA's current
#     driver, with its open kernel modules. The free nouveau driver faults
#     on new cards (an RTX 5070, for one) soon after the desktop starts,
#     and the screen, and with it Linda, stops responding;
#   - GTX 750 and the GTX 900 and 1000 series (Maxwell, Pascal) and Volta:
#     NVIDIA's 580 driver, the last one for these cards, with its closed
#     kernel modules. NVIDIA's current driver doesn't know them any more;
#   - older NVIDIA cards (Kepler and before): nouveau. Their last NVIDIA
#     driver (470) doesn't build on Sona's kernel;
#   - no NVIDIA card: nothing is loaded here; the usual drivers load by
#     themselves.
# A laptop with built-in graphics and an NVIDIA card runs its desktop on
# the built-in graphics, with NVIDIA's driver loaded beside it.
#
# Two NVIDIA drivers on one disc: each comes in three parts that must all
# be of the same version, or the picture stays black:
#   1. the kernel modules (nvidia, nvidia_modeset, nvidia_uvm, nvidia_drm).
#      Both versions have the same module names. The current driver's are
#      in the system's usual module folder; the 580 driver's are in a
#      folder of their own (a complete copy of the kernel's modules with
#      the 580 driver in it), and modprobe is pointed at that folder
#      (MODULE_DIR) only when the 580 driver is the one wanted. All of
#      these modules are kept from loading by themselves (blacklisted);
#      only sona-live-graphics loads one of them.
#   2. the OpenGL and Vulkan libraries, which every program finds through
#      /run/opengl-driver (and /run/opengl-driver-32 for 32-bit games).
#      NixOS points these at the current driver's libraries while the
#      computer starts; for the 580 driver sona-live-graphics points them
#      at a second, complete set, made the same way NixOS makes the first.
#   3. the display server's NVIDIA module. The display server's settings
#      look for it in /run/sona-nvidia-x, which sona-live-graphics points
#      at the right version.
# All of this happens before the login (display-manager.service) starts.
# The second set is made by asking NixOS for this very system with the 580
# driver (extendModules), so it is exactly what an installed Sona with
# that driver gets, and the installer copies it from the disc.
#
# When NVIDIA's driver is the one running, the installer sets the new
# computer up with the same driver (installer/sona-hardware.py,
# sona_hardware), from this disc, with nothing to download.

{ config, lib, pkgs, extendModules, ... }:

let
  kernel = config.boot.kernelPackages;
  current = config.hardware.nvidia.package;
  legacy = kernel.nvidiaPackages.legacy_580;

  # This system as it would be with the 580 driver: where its libraries,
  # display server module and kernel modules come from.
  withLegacy = (extendModules {
    modules = [{
      hardware.nvidia.package = lib.mkForce legacy;
      hardware.nvidia.open = lib.mkForce false;
    }];
  }).config;
  # The same as NixOS's own graphics.nix makes for /run/opengl-driver.
  legacyGraphics = withLegacy.hardware.graphics;
  legacyDrivers = pkgs.buildEnv {
    name = "graphics-drivers";
    paths = [ legacyGraphics.package ] ++ legacyGraphics.extraPackages;
  };
  legacyDrivers32 = pkgs.buildEnv {
    name = "graphics-drivers-32bit";
    paths = [ legacyGraphics.package32 ] ++ legacyGraphics.extraPackages32;
  };
  # (system.modulesTree is already one folder of every module.)
  legacyModules = withLegacy.system.modulesTree;
in
{
  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia = {
    modesetting.enable = true;
    open = true;
    nvidiaSettings = true;
    package = kernel.nvidiaPackages.stable;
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
    # After NixOS has made /run/opengl-driver, so it is not put back.
    after = [ "systemd-modules-load.service" "systemd-tmpfiles-setup.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    path = [ pkgs.kmod pkgs.coreutils pkgs.python3 ];
    script = ''
      # The current driver's display server module, unless the 580 driver
      # is the one loaded below.
      ln -sfn ${current.bin} /run/sona-nvidia-x

      # none, nouveau, stable or legacy_580 (installer/sona-hardware.py).
      # Should the question itself fail, nothing is loaded here, as on a
      # computer without an NVIDIA card.
      choice="$(python3 -I ${./installer/sona-hardware.py} --live-graphics)" || choice=none
      case "$choice" in
        stable)
          echo "NVIDIA card: NVIDIA's current driver."
          modprobe -a nvidia nvidia_modeset nvidia_uvm nvidia_drm \
            || echo "NVIDIA's driver didn't load."
          ;;
        legacy_580)
          echo "NVIDIA card: NVIDIA's 580 driver."
          ln -sfn ${legacy.bin} /run/sona-nvidia-x
          ln -sfn ${legacyDrivers} /run/opengl-driver
          ln -sfn ${legacyDrivers32} /run/opengl-driver-32
          if ! MODULE_DIR=${legacyModules}/lib/modules \
               modprobe -a nvidia nvidia_modeset nvidia_uvm nvidia_drm; then
            # Back to what these cards had before: nouveau, with the usual
            # libraries.
            echo "NVIDIA's 580 driver didn't load; the nouveau driver instead."
            for module in nvidia_drm nvidia_uvm nvidia_modeset nvidia; do
              MODULE_DIR=${legacyModules}/lib/modules modprobe -r "$module" 2>/dev/null || true
            done
            ln -sfn ${current.bin} /run/sona-nvidia-x
            systemd-tmpfiles --create --prefix=/run/opengl-driver --prefix=/run/opengl-driver-32
            modprobe nouveau || echo "nouveau didn't load."
          fi
          ;;
        nouveau)
          echo "NVIDIA card: the nouveau driver."
          modprobe nouveau || echo "nouveau didn't load."
          ;;
        *)
          echo "No NVIDIA card: the usual drivers."
          ;;
      esac
    '';
  };

  # The display server gets no fixed driver. It picks one for each card
  # itself: NVIDIA's for a card that NVIDIA's kernel driver runs (the
  # OutputClass below, the same rule other distributions ship), and its
  # usual choice for everything else. NVIDIA's module is found through
  # /run/sona-nvidia-x, which sona-live-graphics points at the version
  # that is loaded.
  services.xserver.drivers = lib.mkForce [ ];
  services.xserver.externallyConfiguredDrivers = [ "nvidia" ];
  services.xserver.modules = [
    "/run/sona-nvidia-x"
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
}
