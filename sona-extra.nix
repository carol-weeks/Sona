# sona-extra.nix: what Sona Manager changed, from three files in
# /etc/nixos (each one is only there once something was changed):
#   sona-extra-services.json  services switched on in the All Services tab,
#                             a list of names like [ "services.jellyfin" ]
#   sona-settings.json        settings changed in the System and Settings
#                             tabs: { "name": { "loc": [ ... ], "value": ... } }
#   sona-users.json           people added in the Accounts tab, and who is
#                             an administrator
#
# flake.nix uses it like this:
#   (import ./sona-extra.nix { dir = ./.; })

{ dir }: { lib, ... }:
let
  read = name: default:
    if builtins.pathExists (dir + "/${name}")
    then builtins.fromJSON (builtins.readFile (dir + "/${name}"))
    else default;
  services = read "sona-extra-services.json" [ ];
  settings = read "sona-settings.json" { };
  people = read "sona-users.json" { };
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
    }]
  );
}
