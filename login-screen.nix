# login-screen.nix: Sona's talking login screen (sona-tools/sona-login).
#
# LightDM is what starts the desktop, with or without automatic login.
# Its login screen (its "greeter") is Sona's own: it says "Sona login",
# asks for the password out loud, says "star" for each letter of it, says
# when a password is wrong, and has keys for help, shutting down and
# restarting. So when automatic login is off (Sona Manager, Accounts,
# Automatic login), and after a log out, the computer waits at a screen
# that talks, and nobody needs to know how to start a screen reader.
#
# Before December 2026 the login screen didn't talk, so with automatic
# login off the computer started at the text console instead, where
# Fenrir reads the login, and "start-sona" started the desktop. That is
# still there for whoever wants it: sona.textConsoleLogin (below).

{ config, lib, pkgs, ... }:

let
  dm = config.services.displayManager;
  # The person whose sound server the login screen speaks through: the one
  # who logs in automatically, or did before that was turned off (Sona
  # Manager only turns "enable" off and keeps the name). sona.nix keeps
  # their sound server running from the start of the computer ("linger").
  person = dm.autoLogin.user;
  lightdm = config.services.xserver.displayManager.lightdm.enable;

  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);
  speechd = config.services.speechd.package;

  sona-login = pkgs.stdenv.mkDerivation {
    pname = "sona-login";
    version = "2026.12.06";
    src = ./sona-tools/sona-login;
    dontUnpack = true;
    dontBuild = true;
    nativeBuildInputs = [ pkgs.gobject-introspection pkgs.wrapGAppsHook3 ];
    buildInputs = [ pkgs.gtk3 python pkgs.lightdm ];
    installPhase = ''
      install -Dm755 $src $out/bin/sona-login
    '';
    preFixup = ''
      # Speech Dispatcher's own Python library, to talk to it.
      gappsWrapperArgs+=(--prefix PYTHONPATH : "${speechd}/${python.sitePackages}")
    '';
  };

  # What LightDM looks in for its login screen: a folder with one entry.
  greeter = pkgs.writeTextDir "sona-login.desktop" ''
    [Desktop Entry]
    Name=Sona login
    Comment=Sona's talking login screen
    Exec=${sona-login}/bin/sona-login greeter
    Type=Application
  '';
in
{
  options.sona.textConsoleLogin = lib.mkOption {
    type = lib.types.bool;
    default = false;
    description = ''
      With automatic login off, start at the text console, where Fenrir
      reads the login, instead of Sona's talking login screen. After
      logging in there, "start-sona" starts the desktop. (This is how Sona
      worked before December 2026.) Takes effect at the next start of the
      computer.
    '';
  };

  config = lib.mkMerge [
    {
      # How this computer logs in, for sona-session and Sona Manager:
      # automatic, talking (Sona's login screen) or console.
      environment.etc."sona/login".text =
        if !lightdm then "console"
        else if dm.autoLogin.enable then "automatic"
        else "talking";
      environment.systemPackages = [ sona-login ];
      sona.readyBuilt = [ sona-login ];
    }
    (lib.mkIf lightdm {
      services.xserver.displayManager.lightdm.greeter = {
        package = greeter;
        name = "sona-login";
      };
      services.xserver.displayManager.lightdm.greeters.gtk.enable = false;
      # The desktop the login screen starts: Sona's.
      services.xserver.displayManager.lightdm.extraSeatDefaults =
        lib.optionalString (dm.defaultSession != null) "user-session = ${dm.defaultSession}";

      # The login screen's voice (see "Its voice" in sona-tools/sona-login).
      # Only the lightdm account (the login screen) and the person can open
      # the folder its door is in.
      systemd.tmpfiles.rules = lib.mkIf (person != null) [
        "d /run/sona-login 2750 ${person} lightdm -"
      ];
      systemd.services.sona-login-voice = lib.mkIf (person != null) {
        description = "The voice of Sona's login screen";
        wantedBy = [ "display-manager.service" ];
        after = [ "systemd-tmpfiles-setup.service" "user.slice" ];
        path = [ speechd pkgs.pulseaudio "/run/current-system/sw" ];
        serviceConfig = {
          User = person;
          # Its own Speech Dispatcher, apart from the one in the person's
          # desktop, which lives in /run/user/NUMBER.
          RuntimeDirectory = "sona-login-voice";
          Environment = [ "XDG_RUNTIME_DIR=/run/sona-login-voice" ];
          ExecStart = pkgs.writeShellScript "sona-login-voice" ''
            # The person's sound server (it runs from the start of the
            # computer, see "linger" in sona.nix): where Fenrir speaks too.
            export PULSE_SERVER="unix:/run/user/$(id -u)/pulse/native"
            exec ${sona-login}/bin/sona-login voice
          '';
          Restart = "always";
          RestartSec = 2;
          UMask = "0077";
        };
      };
    })
  ];
}
