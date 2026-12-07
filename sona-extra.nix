# sona-extra.nix: what Sona Manager changed, from three files in
# /etc/nixos (each one is only there once something was changed):
#   sona-extra-services.json  services switched on in the All Services tab,
#                             a list of names like [ "services.jellyfin" ]
#   sona-settings.json        settings changed in the System and Settings
#                             tabs: { "name": { "loc": [ ... ], "value": ... } }
#   sona-users.json           people added in the Accounts tab, and who is
#                             an administrator
#   sona-hardware.json        fixes from the Hardware category, like
#                             { "nvidia": { "package": "stable", "open": true,
#                               "prime": { "nvidia": "PCI:1:0:0", "intel": ... } } }
#
# flake.nix uses it like this:
#   (import ./sona-extra.nix { dir = ./.; })

{ dir }: { lib, config, ... }:
let
  read = name: default:
    if builtins.pathExists (dir + "/${name}")
    then builtins.fromJSON (builtins.readFile (dir + "/${name}"))
    else default;
  services = read "sona-extra-services.json" [ ];
  settings = read "sona-settings.json" { };
  people = read "sona-users.json" { };
  hardware = read "sona-hardware.json" { };
  kernel = config.boot.kernelPackages;
in
{
  config = lib.mkMerge (
    map (name: lib.setAttrByPath (lib.splitString "." name ++ [ "enable" ]) true) services
    # Settings win over Sona's own (but not over lib.mkForce).
    ++ lib.mapAttrsToList (name: s: lib.setAttrByPath s.loc (lib.mkOverride 60 s.value)) settings
    ++ [{
      users.users = lib.mapAttrs (name: p: lib.mkMerge [
        (lib.mkIf (p.new or false) {
          isNormalUser = true;
          description = p.description or "";
          extraGroups = [ "networkmanager" "audio" "video" "brlapi" ];
        })
        { extraGroups = lib.optional (p.admin or false) "wheel"; }
      ]) people;
      # Sona Kids accounts (Sona Manager's Family tab, kids.nix): a child's
      # account logs in to the locked kids launcher. "accessibility" starts
      # the screen reader for it, so a blind parent can use it too.
      sona.kids.users = lib.attrNames (lib.filterAttrs (_: p: p.kids or false) people);
      sona.kids.readerUsers = lib.attrNames
        (lib.filterAttrs (_: p: (p.kids or false) && (p.accessibility or false)) people);
    }]
    # Hardware fixes (the Hardware category, installer/sona-hardware.py).
    ++ lib.optional (hardware ? nvidia) (let n = hardware.nvidia; in {
      services.xserver.videoDrivers = [ "nvidia" ];
      hardware.nvidia = {
        modesetting.enable = true;
        open = n.open;
        nvidiaSettings = true;
        package = kernel.nvidiaPackages.${n.package};
        # Only laptops with two graphics chips have "prime". (n.prime or { })
        # because NixOS looks inside this even when it's off, and a desktop
        # with only an NVIDIA card has no "prime" at all.
        prime = let p = n.prime or { }; in lib.mkIf (n ? prime) ({
          offload.enable = true;
          offload.enableOffloadCmd = true;
          nvidiaBusId = p.nvidia or "";
        } // lib.optionalAttrs (p ? intel) { intelBusId = p.intel; }
          // lib.optionalAttrs (p ? amd) { amdgpuBusId = p.amd; });
        powerManagement = lib.mkIf ((n ? prime) && n.open) {
          enable = true;
          finegrained = true;
        };
      };
    })
    ++ lib.optional (hardware.broadcom-wl or false) {
      boot.kernelModules = [ "wl" ];
      boot.extraModulePackages = [ kernel.broadcom_sta ];
      boot.blacklistedKernelModules = [ "b43" "bcma" "ssb" "brcmsmac" "brcmfmac" ];
      # NixOS marks it insecure; the Hardware category says so before this.
      nixpkgs.config.permittedInsecurePackages = [ kernel.broadcom_sta.name ];
    }
    ++ lib.optional (hardware.vmware-guest or false) {
      virtualisation.vmware.guest.enable = true;
    }
    ++ lib.optional (hardware.qemu-guest or false) {
      services.qemuGuest.enable = true;
      services.spice-vdagentd.enable = true;
    }
    # Face recognition (Howdy) with an IR camera, from Sign-in and Security.
    ++ lib.optional (hardware ? face) {
      services.howdy = {
        enable = true;
        settings.video.device_path = hardware.face.device;
      };
      services.linux-enable-ir-emitter = {
        enable = true;
        device = hardware.face.video;
      };
    }
    ++ lib.optional (hardware.all-firmware or false) {
      hardware.enableAllFirmware = true;
    }
  );
}
