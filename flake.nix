{
  description = "Sona Radio: iHeartRadio, TuneIn, Pandora and podcasts in one accessible window";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      each = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = each (pkgs: rec {
        sona-radio = pkgs.callPackage ./package.nix { };
        default = sona-radio;
      });

      apps = each (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.sona-radio}/bin/sona-radio";
        };
      });

      overlays.default = final: prev: {
        sona-radio = final.callPackage ./package.nix { };
      };

      # On NixOS: add this flake as an input, put
      # inputs.sona-radio.nixosModules.default in your modules, and set
      # programs.sona-radio.enable = true;
      nixosModules.default = { config, lib, pkgs, ... }: {
        options.programs.sona-radio.enable =
          lib.mkEnableOption "Sona Radio, for iHeartRadio, TuneIn and Pandora";
        config = lib.mkIf config.programs.sona-radio.enable {
          environment.systemPackages = [ (pkgs.callPackage ./package.nix { }) ];
        };
      };
    };
}
