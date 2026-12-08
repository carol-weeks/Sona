# installer.nix: adds Sona to the NixOS installer on the live ISO.
#
# The installer (Calamares) gets "Sona" as the first desktop choice. When
# Sona is chosen, it puts a small flake.nix (installer/flake.nix) and its
# flake.lock in the new computer's /etc/nixos and installs from them. That
# flake gets Sona from github:chasecichorz/Sona, locked to the exact
# Sona this ISO was built from, and "Update everything" later brings new
# Sona versions. Installing still needs the internet (the new computer's
# system has parts the live disc doesn't carry), so "Install Sona" first
# offers to join a Wi-Fi network (installer/sona-start-installer.py).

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

  # What "Install Sona" runs: when the internet doesn't work yet, a window
  # to join a Wi-Fi network comes first (installer/sona-start-installer.py),
  # because installing needs the internet and the installer itself has no
  # Wi-Fi page. When it works, the installer starts at once.
  sona-start-installer = pkgs.stdenv.mkDerivation {
    name = "sona-start-installer";
    dontUnpack = true;
    nativeBuildInputs = [ pkgs.wrapGAppsHook3 pkgs.gobject-introspection ];
    buildInputs = [ pkgs.gtk3 ];
    installPhase = ''
      install -Dm755 ${./installer/sona-start-installer.py} $out/bin/sona-start-installer
      sed -i '1s|.*|#!${pkgs.python3.withPackages (ps: [ ps.pygobject3 ])}/bin/python3|' $out/bin/sona-start-installer
    '';
    preFixup = ''
      gappsWrapperArgs+=(--prefix PATH : "${lib.makeBinPath [ pkgs.networkmanager pkgs.speechd ]}")
    '';
  };

  # "Install Sona" in the menu, under System Tools. The installer also
  # opens by itself when the live ISO starts (the calamares-nixos change
  # below sends that through sona-start-installer too).
  install-sona-menu = pkgs.makeDesktopItem {
    name = "install-sona";
    desktopName = "Install Sona";
    comment = "Install Sona on this computer";
    exec = "sona-start-installer";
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
      # NixOS starts the installer when the live disc starts, and lists it
      # as "Install System", with calamares-nixos's own menu entry. Both now
      # go through sona-start-installer, so that a computer that isn't
      # online yet can join Wi-Fi first.
      calamares-nixos = final.symlinkJoin {
        name = "calamares-nixos-sona";
        paths = [ prev.calamares-nixos ];
        postBuild = ''
          entry=$out/share/applications/calamares.desktop
          cp --remove-destination "$(readlink -f $entry)" $entry
          sed -i 's|^Exec=.*|Exec=sona-start-installer|' $entry
          grep -qx 'Exec=sona-start-installer' $entry
        '';
        inherit (prev.calamares-nixos) meta;
      };
    })
  ];

  environment.systemPackages = [ sona-install sona-start-installer install-sona-menu test-computer-menu ];

  # NetworkManager's check for a sign-in page (a hotel's or school's Wi-Fi
  # that wants you to sign in on a web page first), on the live disc only,
  # so that "Install Sona" can say that instead of just "no internet". It
  # asks GNOME's check page, as Fedora and Ubuntu do.
  networking.networkmanager.settings.connectivity = {
    enabled = true;
    uri = "http://nmcheck.gnome.org/check_network_status.txt";
    response = "NetworkManager is online";
    interval = 300;
  };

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
