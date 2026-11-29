# home.nix: your own settings, looked after by Home Manager.
#
# configuration.nix sets up the whole computer. This file sets up your own
# account: your MATE settings, the XP look and sounds, and what plays when
# you log in and out. It is applied every time you run nixos-rebuild, so a
# new computer gets the same desktop as the old one.
#
# MATE keeps its settings in a settings store called dconf. Each group below
# under "dconf.settings" is one folder of that store. You can still change
# settings in MATE's Control Center as normal, but the ones written here go
# back to these values at the next rebuild. To keep a change for good, change
# it here instead.

{ pkgs, ... }:

let
  xp = pkgs.callPackage ./xp-theme.nix { };
  # The command that plays a sound file through PipeWire.
  play = "${pkgs.pulseaudio}/bin/paplay";
  sound = name: "${xp}/share/sounds/windows-xp/stereo/${name}.wav";
in
{
  # Install the XP theme, icons and sounds into your account.
  home.packages = [ xp ];

  dconf.settings = {
    # ===== The XP look =====

    "org/mate/desktop/interface" = {
      # Windows XP Luna for buttons, menus and windows' insides.
      gtk-theme = "Windows XP Luna";
      # Windows XP icons.
      icon-theme = "Windows XP";
      # Keeps programs readable by screen readers.
      accessibility = true;
    };
    # Luna window borders and title bars. Marco is MATE's window manager.
    "org/mate/marco/general" = {
      theme = "Windows XP Luna";
    };

    # ===== The XP sounds =====

    "org/mate/desktop/sound" = {
      theme-name = "windows-xp";
      # Play sounds for events like errors, minimizing and emptying the trash.
      event-sounds = true;
      # No click sounds on every button press: with a screen reader talking
      # too, they would get in the way.
      input-feedback-sounds = false;
    };

    # ===== Screen readers =====

    # Programs made for GNOME check these. Accessibility on, and Orca does
    # not start by itself, so it never talks over Linda. (GNOME had turned
    # this on, which is why Orca and Linda started together.)
    "org/gnome/desktop/interface" = {
      toolkit-accessibility = true;
    };
    "org/gnome/desktop/a11y/applications" = {
      screen-reader-enabled = false;
    };

    # ===== Your MATE settings from Arch =====

    # Control+Alt+T opens a terminal. Control+Alt+N starts Linda, as it
    # starts NVDA on Windows: if Linda was closed it comes back, and if it
    # is running it restarts.
    "org/mate/marco/global-keybindings" = {
      run-command-terminal = "<Primary><Alt>t";
      run-command-1 = "<Primary><Alt>n";
    };
    "org/mate/marco/keybinding-commands" = {
      command-1 = "linda";
    };
    # Control+Alt+E opens email, Control+Alt+W the web browser and
    # Control+Shift+Alt+H your home folder.
    "org/mate/settings-daemon/plugins/media-keys" = {
      email = "<Primary><Alt>e";
      www = "<Primary><Alt>w";
      home = "<Primary><Shift><Alt>h";
    };
    # No screensaver and no screen lock.
    "org/mate/screensaver" = {
      idle-activation-enabled = false;
      lock-enabled = false;
    };
    # Num Lock starts off.
    "org/mate/desktop/peripherals/keyboard" = {
      numlock-state = "off";
    };
  };

  # ===== Log in and log out sounds =====

  # The XP startup sound when you log in. This makes a MATE startup entry.
  xdg.configFile."autostart/xp-login-sound.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Windows XP startup sound
    Exec=${play} "${sound "desktop-login"}"
    NoDisplay=true
  '';

  # The XP shutdown sound when you log out, restart or shut down. A small
  # background service does nothing while you are logged in, and plays the
  # sound as it is stopped, before the sound system itself stops.
  systemd.user.services.xp-logout-sound = {
    Unit = {
      Description = "Play the Windows XP shutdown sound when the session ends";
      PartOf = [ "graphical-session.target" ];
      After = [ "graphical-session.target" "pipewire.service" "pipewire-pulse.service" ];
    };
    Service = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${pkgs.coreutils}/bin/true";
      ExecStop = "${play} \"${sound "desktop-logout"}\"";
      TimeoutStopSec = 10;
    };
    Install.WantedBy = [ "graphical-session.target" ];
  };

  # The Home Manager release this file was first written for. Like
  # system.stateVersion, leave it alone.
  home.stateVersion = "26.11";
}
