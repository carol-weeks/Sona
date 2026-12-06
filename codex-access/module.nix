{ config, lib, pkgs, ... }:
let
  cfg = config.sona.codexAccess;
  package = pkgs.callPackage ./package.nix {};
in {
  options.sona.codexAccess.enable = lib.mkEnableOption "Sona accessibility shortcuts in the Codex terminal";

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ (lib.hiPrio package) ];
    environment.etc."codex/skills/sona-codex-access/SKILL.md".source =
      "${package}/share/sona-codex/skills/sona-codex-access/SKILL.md";
  };
}
