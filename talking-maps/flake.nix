{
  description = "Talking Maps: accessible maps, weather, nearby places, directions and alerts";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      each = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = each (pkgs: rec {
        talking-maps = pkgs.callPackage ./package.nix { };
        default = talking-maps;
      });

      apps = each (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.talking-maps}/bin/talking-maps";
        };
      });

      overlays.default = final: prev: {
        talking-maps = final.callPackage ./package.nix { };
      };
    };
}
