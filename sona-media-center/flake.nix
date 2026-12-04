{
  description = "Sona Media Center: radio, podcasts, music, audiobooks and CDs in one accessible window";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      each = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = each (pkgs: rec {
        sona-media-center = pkgs.callPackage ./package.nix { };
        default = sona-media-center;
      });

      apps = each (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.sona-media-center}/bin/sona-media-center";
        };
      });

      overlays.default = final: prev: {
        sona-media-center = final.callPackage ./package.nix { };
      };

      # On NixOS: add this flake as an input, put
      # inputs.sona-media-center.nixosModules.default in your modules, and set
      # programs.sona-media-center.enable = true;
      nixosModules.default = { config, lib, pkgs, ... }: {
        options.programs.sona-media-center.enable =
          lib.mkEnableOption "Sona Media Center, for iHeartRadio, TuneIn and Pandora";
        config = lib.mkIf config.programs.sona-media-center.enable {
          environment.systemPackages = [ (pkgs.callPackage ./package.nix { }) ];
        };
      };
    };
}
