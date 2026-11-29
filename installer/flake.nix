# flake.nix: the front page of this Sona computer's setup.
#
# Sona itself comes from github:chasecichorz/sona-nix, so "Update
# everything" in Sona Manager brings new Sona features, as well as NixOS
# and Linda updates. This computer's own parts are here in /etc/nixos:
#   configuration.nix and hardware-configuration.nix, which the installer
#   wrote (your account, disks, language and so on), and
#   the sona-*.json files Sona Manager keeps (programs, services, settings
#   and people you added).
#
# To change your system without Sona Manager, edit configuration.nix, then:
#     sudo nixos-rebuild switch --flake /etc/nixos#sona

{
  description = "A Sona computer";

  inputs.sona.url = "github:chasecichorz/sona-nix";

  outputs = { sona, ... }: {
    nixosConfigurations.sona = sona.lib.sonaSystem {
      dir = ./.;
      users = [ "@@username@@" ];
      modules = [ ./configuration.nix ];
    };
  };
}
