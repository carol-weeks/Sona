# sona-desktop.nix: the Sona desktop. What you are logged in to.
#
# Sona used to run inside MATE. This file puts Sona's own desktop in its
# place, made of small parts that each do one job:
#
#   sona-session    starts everything at log in, and asks about shutting
#                   down, restarting and logging out   (sona-tools/sona-session)
#   Metacity        the window manager: windows, Alt+F4
#   sxhkd           the keys: Control+Alt+N and the rest (the list is below)
#   sona-settings   makes the settings take effect: the look, keyboard,
#                   mouse, touchpad, power, the lock   (sona-tools/sona-settings)
#   sona-notify     says notifications aloud and keeps a list of them
#   sona-desktop    the Desktop: your Desktop folder as one plain list. It
#                   also makes USB sticks and drives ready when plugged in
#   sona-switch     Alt+Tab: the list of open windows, read by the screen
#                   reader as you go   (sona-tools/sona-switch)
#   Thunar          the file manager
#
# There is no panel. What the panel showed is said by keys instead: the
# time (Control+Alt+K), notifications (Super+N), the menu (the Super key).
#
# The programs that came with MATE are replaced by ones that work the same
# way: Xed for text (was Pluma), Xreader for PDFs (was Atril), Xviewer for
# pictures (was Eye of MATE), Xarchiver for archives (was Engrampa), and
# GNOME's calculator.
#
# The settings a person had chosen in MATE are carried over to Sona's own
# the first time (home.nix), so nobody's desktop changes by this change.

{ config, lib, pkgs, ... }:

let
  # What the login screen (or start-sona) runs to start the desktop.
  sessionStart = pkgs.writeShellScript "sona-session-start" ''
    export XDG_CURRENT_DESKTOP=Sona
    export XDG_SESSION_DESKTOP=sona
    export DESKTOP_SESSION=sona
    export XDG_SESSION_TYPE=x11
    # Lets older (GTK 2) programs be read by a screen reader.
    export GTK_MODULES=gail:atk-bridge
    # Tell the services that start by themselves (the message bus's and
    # systemd's) which desktop this is.
    ${pkgs.dbus}/bin/dbus-update-activation-environment --systemd \
      XDG_CURRENT_DESKTOP XDG_SESSION_DESKTOP DESKTOP_SESSION XDG_SESSION_TYPE GTK_MODULES || true
    # The environment every program in the desktop is started with is
    # written down here, before sona-session's own start-up adds the
    # folders of its helpers to it (see clean_environment there).
    if [ -n "''${XDG_RUNTIME_DIR:-}" ] && [ -d "$XDG_RUNTIME_DIR" ]; then
      env -0 > "$XDG_RUNTIME_DIR/sona-session-env" 2>/dev/null \
        && export SONA_SESSION_ENV="$XDG_RUNTIME_DIR/sona-session-env"
    fi
    # The password window for administrator tasks.
    export SONA_POLKIT_AGENT=${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1
    exec /run/current-system/sw/bin/sona-session
  '';

  # The entry the login screen lists: one session, called Sona.
  xsession = (pkgs.writeTextFile {
    name = "sona-xsession";
    destination = "/share/xsessions/sona.desktop";
    text = ''
      [Desktop Entry]
      Type=Application
      Name=Sona
      Comment=The Sona desktop
      Exec=${sessionStart}
      DesktopNames=Sona
    '';
  }).overrideAttrs (_: { passthru.providedSessions = [ "sona" ]; });

  # The window manager, with two small changes (metacity-sona.patch):
  # Alt+F4 on the Desktop asks whether to shut down, as on Windows (it did
  # nothing there, and said nothing), and the window menu (Alt+Space)
  # opens with its first line chosen, so the screen reader reads it.
  metacity = pkgs.metacity.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ./metacity-sona.patch ];
  });

  # ===== The keys =====
  #
  # One key on a line, and under it, moved in, what it runs. A person's own
  # keys go in ~/.config/sona/keys, written the same way; that file is
  # read too.
  keys = ''
    # Control+Alt+T: a terminal (Terminator).
    ctrl + alt + t
        terminator

    # Control+Alt+N starts the screen reader, as it starts NVDA on Windows:
    # if it was closed it comes back, and if it is running it restarts.
    # That is Linda, unless you chose another (sona-reader, reader.nix).
    ctrl + alt + n
        sona-reader restart

    # Control+Alt+Shift+S switches the screen reader at once: Linda to
    # Orca, or Orca to Linda. The one switched to is kept as your choice,
    # and says itself when it starts (sona-reader switch, reader.nix).
    ctrl + alt + shift + s
        sona-reader switch

    # Alt+Shift+D: dictation. Press it, talk, and press it again; what you
    # said is typed into the window you are in.
    alt + shift + d
        sona-dictate

    # Control+Alt+K: the Talking Clock says the time and date.
    ctrl + alt + k
        sona-clock now

    # Super+Space: the Sona Main Menu. A tap of the Super (Windows) key
    # alone does the same (sona-super-tap, sona-tools.nix). Alt+F1 too, as in MATE.
    super + space
        sona-menu
    alt + F1
        sona-menu

    # Alt+Tab: Sona's window switcher. Hold Alt: each Tab goes to the next
    # window in the list (the one used last first), Shift+Tab back, and the
    # screen reader reads each one. Letting go of Alt goes there; Escape
    # stays where you were. Super+Tab does the same. Metacity's own
    # switcher, which screen readers can't read, is let go of in home.nix.
    alt + Tab
        sona-switch next
    alt + shift + Tab
        sona-switch previous
    super + Tab
        sona-switch next
    super + shift + Tab
        sona-switch previous

    # Alt+F2: run a command.
    alt + F2
        sona-desktop run

    # Control+Alt+S: the next sound output, said through it. For when
    # speech went to a sound card you can't hear.
    ctrl + alt + s
        sona-sound next

    # Control+Alt+H: Get Support. Sona Manager opens on that category, with
    # every way of getting help from a person. Without a screen reader
    # running, or pressed twice, Sona Assist opens instead, speaking by
    # itself, so it works when the screen reader doesn't.
    ctrl + alt + h
        sona support-key

    # Super+N: the list of notifications. Super+Shift+N says the newest
    # one again. Super+Control+N switches "do not disturb" on and off:
    # while it is on, notifications are kept but not said.
    super + n
        sona-notify show
    super + shift + n
        sona-notify last
    super + ctrl + n
        sona-notify quiet toggle

    # Control+Alt+E opens email, Control+Alt+W the web browser (the ones
    # chosen in Sona Manager's Default Programs) and Control+Shift+Alt+H
    # your home folder.
    ctrl + alt + e
        sona-desktop open email
    ctrl + alt + w
        sona-desktop open web
    ctrl + shift + alt + h
        sona-desktop open home

    # Control+Alt+Delete: shut down, restart, log out or sleep?
    ctrl + alt + Delete
        sona-session quit shutdown

    # Control+Alt+L: lock the screen.
    ctrl + alt + l
        sona-settings lock

    # The Print Screen key: a picture of the screen, saved in Pictures.
    Print
        sona-settings screenshot

    # The keys some keyboards have for volume, music, brightness and
    # programs.
    XF86AudioRaiseVolume
        sona-settings volume up
    XF86AudioLowerVolume
        sona-settings volume down
    XF86AudioMute
        sona-settings volume mute
    XF86AudioPlay
        sona-settings media play-pause
    XF86AudioPause
        sona-settings media pause
    XF86AudioStop
        sona-settings media stop
    XF86AudioNext
        sona-settings media next
    XF86AudioPrev
        sona-settings media previous
    XF86MonBrightnessUp
        sona-settings brightness up
    XF86MonBrightnessDown
        sona-settings brightness down
    XF86PowerOff
        sona-settings button power
    XF86Calculator
        gnome-calculator
    XF86Mail
        sona-desktop open email
    XF86HomePage
        sona-desktop open web
    XF86WWW
        sona-desktop open web
    XF86Explorer
        sona-desktop open home
  '';
in
{
  options.sona.sessionStart = lib.mkOption {
    type = lib.types.path;
    internal = true;
    readOnly = true;
    default = sessionStart;
    description = "The script that starts the Sona desktop (start-sona uses it too).";
  };

  config = {
    # The X11 graphics system, which Linda reads best.
    services.xserver.enable = true;
    services.displayManager.sessionPackages = [ xsession ];
    services.displayManager.defaultSession = "sona";

    environment.etc."sona/keys".text =
      let
        off = id: !(config.sona.programs.${id}.enable);
      in
      lib.replaceStrings
        (lib.optionals (off "terminal") [ "    ctrl + alt + t\n        terminator\n" ]
          ++ lib.optionals (off "dictation") [ "    alt + shift + d\n        sona-dictate\n" ]
          ++ lib.optionals (off "talking-clock") [ "    ctrl + alt + k\n        sona-clock now\n" ]
          ++ lib.optionals (off "calculator") [ "    XF86Calculator\n        gnome-calculator\n" ])
        (lib.optionals (off "terminal") [ "" ]
          ++ lib.optionals (off "dictation") [ "" ]
          ++ lib.optionals (off "talking-clock") [ "" ]
          ++ lib.optionals (off "calculator") [ "" ])
        keys;

    # ===== What the desktop is made of =====

    environment.systemPackages = [ metacity ] ++ (with pkgs; [
      sxhkd
      xsettingsd
      xkbset            # sticky keys and the other typing help
      xprintidle        # how long since a key or the mouse was used
      numlockx
      xsecurelock       # the screen lock, for those who switch it on
      playerctl         # the keyboard's music keys
      libnotify         # notify-send
      dconf
      polkit_gnome
      # The file manager's and other programs' own settings windows.
      desktop-file-utils
      glib
      gtk3.out          # gtk-launch
      shared-mime-info
      xdg-utils
      xdg-user-dirs     # makes Documents, Music, Pictures... for a new account
      yelp              # "Contents" in programs' Help menus
      # Looks to choose from: the standard GTK ones (Adwaita, and High
      # Contrast for low vision). MATE's own collection of looks stays
      # installed as well, as plain data, so that a look someone chose
      # there (BlackMATE or ContrastHigh, say) is still there.
      gnome-themes-extra
      adwaita-icon-theme
      mate-themes
      mate-icon-theme
      # The programs.
      xed-editor        # text editor
      xreader           # PDFs and other documents
      xviewer           # pictures
      xarchiver         # archives (.zip, .tar.gz, .7z...)
    ]) ++ lib.optional config.sona.programs.calculator.enable pkgs.gnome-calculator;

    # Thunar, the file manager, with its archive menu entries. xfconf is
    # where it keeps its own settings.
    #
    # The archive plugin only looks for its helper scripts (*.tap) in its
    # own folder, which has ones for Ark, File Roller and Engrampa but not
    # Xarchiver, Sona's archive manager. Without this, "Extract Here" and
    # "Extract To" in the menu said "No suitable archive manager found".
    # Xarchiver ships its own xarchiver.tap, so put it where the plugin
    # looks.
    programs.thunar = {
      enable = true;
      plugins = [
        (pkgs.thunar-archive-plugin.overrideAttrs (old: {
          postInstall = (old.postInstall or "") + ''
            ln -s ${pkgs.xarchiver}/libexec/thunar-archive-plugin/xarchiver.tap \
              $out/libexec/thunar-archive-plugin/xarchiver.tap
          '';
        }))
      ];
    };
    programs.xfconf.enable = true;
    # "Open Terminal Here" in Thunar opens Terminator.
    environment.etc."xdg/Thunar/uca.xml" = lib.mkIf config.sona.programs.terminal.enable {
      text = ''
        <?xml version="1.0" encoding="UTF-8"?>
        <actions>
        <action>
          <icon>utilities-terminal</icon>
          <name>Open Terminal Here</name>
          <unique-id>sona-terminal-here</unique-id>
          <command>terminator --working-directory=%f</command>
          <description>Open a terminal in this folder</description>
          <patterns>*</patterns>
          <startup-notify/>
          <directories/>
        </action>
        </actions>
      '';
    };

    # ===== The services a desktop needs (MATE used to ask for these) =====

    programs.dconf.enable = true;
    # Shell integration for VTE terminals (Terminator).
    programs.bash.vteIntegration = lib.mkDefault true;
    programs.system-config-printer.enable = lib.mkIf config.services.printing.enable (lib.mkDefault true);
    services.gnome.glib-networking.enable = true;
    services.gnome.gnome-keyring.enable = true;
    services.gnome.gcr-ssh-agent.enable = lib.mkDefault true;
    # (The same fix NixOS applies for other desktops that systemd doesn't
    # start: tell programs where the SSH key agent is.)
    environment.extraInit = lib.optionalString config.services.gnome.gcr-ssh-agent.enable ''
      if [ -z "$SSH_AUTH_SOCK" ] && [ -n "$XDG_RUNTIME_DIR" ]; then
        export SSH_AUTH_SOCK="$XDG_RUNTIME_DIR/gcr/ssh"
      fi
    '';
    # The trash, USB sticks, phones and network folders in the file manager.
    services.gvfs.enable = true;
    services.udisks2.enable = true;
    # Battery and lid information.
    services.upower.enable = true;
    services.libinput.enable = lib.mkDefault true;
    security.polkit.enable = true;
    environment.pathsToLink = [ "/share" ];

    # Flatpak programs ask the desktop for file windows and settings
    # through "portals"; Sona answers with the plain GTK ones.
    xdg.portal.config.common.default = lib.mkDefault [ "gtk" ];
  };
}
