# installer.nix: adds Sona to the NixOS installer on the live ISO.
#
# The installer (Calamares) gets "Sona" as the first desktop choice. When
# Sona is chosen, it puts a small flake.nix (installer/flake.nix) and its
# flake.lock in the new computer's /etc/nixos and installs from them. That
# flake gets Sona from github:chasecichorz/Sona, locked to the exact
# Sona this ISO was built from, so installing needs no download, and
# "Update everything" later brings new Sona versions.

{ config, lib, pkgs, sonaInputs, sonaSelf, ... }:

let
  # The new computer's flake.lock: Sona, as this ISO has it, and the
  # versions Sona's own flake.lock picks for NixOS, Linda and Home Manager.
  sonaLock = builtins.fromJSON (builtins.readFile ./flake.lock);
  github = { type = "github"; owner = "chasecichorz"; repo = "Sona"; };
  sonaNode = nested.root // {
    original = github;
    # Locked to the copy of Sona on this ISO, which the new computer keeps
    # (Sona's flake.nix keeps its sources), so installing and rebuilding
    # work without the internet. The first update gets Sona from GitHub.
    locked = {
      type = "path";
      path = sonaSelf.outPath;
      inherit (sonaSelf) narHash;
      lastModified = sonaSelf.lastModified or 0;
    };
  };
  # Sona's own lock, one level down: a "follows" in it names a path from
  # its root, which is now the "sona" node.
  nested = lib.mapAttrs (name: node: node // lib.optionalAttrs (node ? inputs) {
    inputs = lib.mapAttrs (n: v: if builtins.isList v then [ "sona" ] ++ v else v) node.inputs;
  }) sonaLock.nodes;
  installLock = {
    inherit (sonaLock) version;
    root = "root";
    nodes = nested // {
      root = { inputs = { sona = "sona"; }; };
      sona = sonaNode;
    };
  };

  sona-install = pkgs.runCommand "sona-install" { } ''
    dest=$out/share/sona-install
    mkdir -p $dest
    cp ${./installer/flake.nix} $dest/flake.nix
    cp ${pkgs.writeText "flake.lock" (builtins.toJSON installLock)} $dest/flake.lock
    cp ${./README.txt} $dest/README.txt
  '';

  # "Install Sona" in the MATE menu, under System Tools. The installer also
  # opens by itself when the live ISO starts.
  install-sona-menu = pkgs.makeDesktopItem {
    name = "install-sona";
    desktopName = "Install Sona";
    comment = "Install Sona on this computer";
    exec = "pkexec calamares";
    icon = "system-software-install";
    categories = [ "System" ];
  };

  # Test This Computer: Sona Manager's Health Check, and the System tab's
  # hardware summary, before installing.
  test-computer-menu = pkgs.makeDesktopItem {
    name = "sona-test-computer";
    desktopName = "Test This Computer";
    comment = "Check the sound, network and hardware work, before installing Sona";
    exec = "sona gui --tab health";
    icon = "utilities-system-monitor";
    categories = [ "System" ];
  };
in
{
  nixpkgs.overlays = [
    (final: prev: {
      calamares-nixos-extensions = prev.calamares-nixos-extensions.overrideAttrs (old: {
        postInstall = (old.postInstall or "") + ''
          ${final.python3}/bin/python3 ${./installer/patch-calamares.py} $out ${./installer/sona-hardware.py}
        '';
      });
    })
  ];

  environment.systemPackages = [ sona-install install-sona-menu test-computer-menu ];

  # Spoken progress in the installer: says each step (partitioning,
  # formatting, installing Sona and how far along) after Install is
  # pressed, instead of silence until it finishes.
  systemd.services.sona-install-speech = {
    description = "Say what the Sona installer is doing";
    wantedBy = [ "multi-user.target" ];
    path = [ pkgs.util-linux pkgs.coreutils pkgs.speechd ];
    serviceConfig = {
      ExecStart = "${pkgs.python3}/bin/python3 ${./installer/sona-install-speech.py} ${config.services.displayManager.autoLogin.user}";
      Restart = "always";
    };
  };

  # The sources of NixOS, Linda and Home Manager, so the installer doesn't
  # have to download them.
  system.extraDependencies = sonaInputs;
}
