# home.nix: your own settings, looked after by Home Manager.
#
# configuration.nix sets up the whole computer. This file sets up your own
# account: your MATE settings, the XP look, the sound packs, and what plays
# when you log in and out or plug in a USB device. It is applied every time you run nixos-rebuild, so a
# new computer gets the same desktop as the old one.
#
# MATE keeps its settings in a settings store called dconf. Each group below
# under "dconf.settings" is one folder of that store. You can still change
# settings in MATE's Control Center as normal, but the ones written here go
# back to these values at the next rebuild. To keep a change for good, change
# it here instead.
#
# What is a matter of taste is not written there: the look of the desktop,
# the screensaver and screen lock, Num Lock, and the sounds. Those are set
# once for a new account ("desktopDefaults" and "soundPackDefault" further
# down) and then left alone, so what someone chose stays through updates.

{ pkgs, lib, ... }:

let
  xp = pkgs.callPackage ./xp-theme.nix { };

  # sona-sounds plays the sounds MATE does not play by itself (log in, log
  # out, USB devices), from the sound pack chosen in Sound Preferences.
  sona-sounds = pkgs.writeShellScriptBin "sona-sounds" ''
    export SONA_SOUND_PLAYER=${pkgs.pulseaudio}/bin/paplay
    export SONA_DCONF=${pkgs.dconf}/bin/dconf
    export GI_TYPELIB_PATH=${pkgs.glib.out}/lib/girepository-1.0
    exec ${pkgs.python3.withPackages (p: [ p.pygobject3 p.pyudev p.xlib ])}/bin/python3 ${./sona-sounds.py} "$@"
  '';

  # sona-dconf: reads or sets one of this account's desktop settings (they
  # are kept in a store called dconf) from a place where no desktop is
  # running: Home Manager's steps, at startup and at every update.
  #
  #   sona-dconf read KEY           prints the value; nothing if it has none
  #   sona-dconf default KEY VALUE  gives KEY this value only if it has none
  #
  # Why it exists. The settings tool used to be started with a message bus
  # of its own (dbus-run-session), inside "$( )" to catch what it printed.
  # The tool asks that bus for the desktop's file helpers (gvfs), which
  # nothing here needs, and they outlive the bus. Sometimes one of them
  # kept the "$( )" open, and the step never finished. Home Manager gave up
  # after five minutes, and logging in waits for Home Manager, so the
  # computer sat silent for five minutes at startup. That happened on one
  # start in four in the test virtual machine (checks/vm-test.py). On other
  # starts the helper crashed instead: the "gvfsd-fuse" crash in the logs
  # after every start.
  #
  # So reading is done without a bus, which it never needed. Setting needs
  # the bus, but what it prints goes nowhere, so nothing can wait on it.
  # The file helpers are switched off for both. And every call has a time
  # limit, so whatever else goes wrong, startup carries on.
  sona-dconf = pkgs.writeShellScript "sona-dconf" ''
    export GIO_USE_VFS=local
    dconf=${pkgs.dconf}/bin/dconf
    limit="${pkgs.coreutils}/bin/timeout 20"
    case "''${1:-}" in
      read)
        $limit $dconf read "$2" 2>/dev/null < /dev/null || true
        ;;
      default)
        if [ -z "$($limit $dconf read "$2" 2>/dev/null < /dev/null || true)" ]; then
          if [ -n "''${DBUS_SESSION_BUS_ADDRESS:-}" ]; then
            $limit $dconf write "$2" "$3" > /dev/null 2>&1 < /dev/null || true
          else
            $limit ${pkgs.dbus}/bin/dbus-run-session --dbus-daemon=${pkgs.dbus}/bin/dbus-daemon \
              $dconf write "$2" "$3" > /dev/null 2>&1 < /dev/null || true
          fi
        fi
        ;;
    esac
    exit 0
  '';

  # The sound packs. Pick one in Sona Manager's Sound category, under Sound
  # pack. Add your own by putting a sound theme folder in
  # ~/.local/share/sounds.
  soundPacks = [
    xp                                   # Windows XP
    pkgs.kdePackages.oxygen-sounds       # Oxygen, from KDE
    pkgs.kdePackages.ocean-sound-theme   # Ocean, from KDE
    pkgs.yaru-theme                      # Yaru, from Ubuntu
    pkgs.sound-theme-freedesktop         # freedesktop, the plain standard set
  ];
in
{
  # Install the XP theme and icons, the sound packs and sona-sounds into
  # your account.
  home.packages = [ sona-sounds ] ++ soundPacks;

  dconf.settings = {
    # ===== Accessibility =====

    # The XP look is not here: it is where a new account starts, and after
    # that the look is the person's own choice (desktopDefaults below).
    "org/mate/desktop/interface" = {
      # Keeps programs readable by screen readers.
      accessibility = true;
    };

    # ===== Sounds =====

    # The sound pack, event sounds and click sounds aren't set here, so
    # what you choose in Sona Manager's Sound category stays chosen. New
    # accounts start with Oxygen and event sounds on (soundPackDefault
    # below); click sounds stay off, MATE's default.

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

    # Control+Alt+T opens a terminal, Terminator (below). Control+Alt+N
    # starts the screen reader, as it starts NVDA on Windows: if it was
    # closed it comes back, and if it is running it restarts. That is Linda, unless you
    # chose another (sona-reader, reader.nix).
    # The terminal MATE opens: with Control+Alt+T, "Open in Terminal" in
    # the file manager, and the menu. Terminator, not MATE Terminal
    # (sona.nix). -x runs a command in it.
    "org/mate/desktop/applications/terminal" = {
      exec = "terminator";
      exec-arg = "-x";
    };
    "org/mate/marco/global-keybindings" = {
      run-command-terminal = "<Primary><Alt>t";
      run-command-1 = "<Primary><Alt>n";
      # Alt+Shift+D: dictation. Press it, talk, and press it again; what
      # you said is typed into the window you are in.
      run-command-2 = "<Alt><Shift>d";
      # Control+Alt+K: the Talking Clock says the time and date.
      run-command-3 = "<Primary><Alt>k";
      # Super+Space: the Sona Main Menu. A tap of the Super (Windows) key
      # alone does the same (xcape, sona-tools.nix).
      run-command-4 = "<Mod4>space";
      # Control+Alt+S: the next sound output, said through it. For when
      # speech went to a sound card you can't hear. (run-command-5 is
      # left for Sona Manager's Main Menu category, which gives it Alt+F1.)
      run-command-6 = "<Primary><Alt>s";
      # Control+Alt+H: Get Support. Sona Manager opens on that category,
      # with every way of getting help from a person. Without a screen
      # reader running, or pressed twice, Sona Assist opens instead,
      # speaking by itself, so it works when the screen reader doesn't.
      run-command-7 = "<Primary><Alt>h";
      # Super+D (Windows+D): show the desktop, as on Windows. MATE's own
      # key for it is Control+Alt+D.
      show-desktop = "<Mod4>d";
    };
    "org/mate/marco/keybinding-commands" = {
      command-1 = "sona-reader restart";
      command-2 = "sona-dictate";
      command-3 = "sona-clock now";
      command-4 = "sona-menu";
      command-6 = "sona-sound next";
      command-7 = "sona support-key";
    };
    # Control+Alt+E opens email, Control+Alt+W the web browser and
    # Control+Shift+Alt+H your home folder.
    "org/mate/settings-daemon/plugins/media-keys" = {
      email = "<Primary><Alt>e";
      www = "<Primary><Alt>w";
      home = "<Primary><Shift><Alt>h";
    };
    # No screensaver, no screen lock and Num Lock off are where a new
    # account starts, not rules (desktopDefaults below).

    # ===== Log out, restart and shut down =====
    # Make sure nothing has hidden Log Out, Switch User or Shut Down from
    # the menu, the Alt+F4 desktop dialog or Ctrl+Alt+Delete. These go back
    # on at every update, in case a setting got changed by mistake.
    "org/mate/lockdown" = {
      disable-log-out = false;
      disable-user-switching = false;
      disable-lock-screen = false;
      disable-command-line = false;
    };
    "org/gnome/desktop/lockdown" = {
      disable-log-out = false;
      disable-user-switching = false;
      disable-lock-screen = false;
      disable-command-line = false;
    };
    # Ask before logging out or shutting down, so the dialog with Shut Down
    # and Restart comes up.
    "org/mate/session" = {
      logout-prompt = true;
    };
  };

  # ===== Cloud storage =====

  # Each cloud account added in Sona Manager's Cloud Storage category shows
  # up as a folder in ~/Cloud, from login on. sona-cloud@NAME runs
  # "rclone mount" for the account called NAME.
  systemd.user.services."sona-cloud@" = {
    Unit = {
      Description = "Cloud storage %i, in the Cloud folder";
      After = [ "network-online.target" ];
    };
    Service = {
      Type = "notify";
      Environment = "PATH=/run/wrappers/bin";
      # If the program behind a cloud folder is ever killed (the computer
      # ran out of memory, say), the folder is left behind "not connected":
      # nothing can be done with it, and starting again failed for ever,
      # until the next login. So a leftover is let go of first, and again
      # whenever the program stops for any reason. The "-" in front means:
      # carry on when there was nothing to let go of (-q: and say nothing).
      ExecStartPre = [
        "-/run/wrappers/bin/fusermount3 -uzq %h/Cloud/%i"
        "${pkgs.coreutils}/bin/mkdir -p %h/Cloud/%i"
      ];
      # A folder's list of files is remembered for a day instead of five
      # minutes. Asking the service again is slow (Google Drive can take
      # half a minute), and meanwhile the folder looks empty. Changes made
      # elsewhere still show up: rclone asks the service what changed once
      # a minute, for the services that can say (Google Drive, OneDrive,
      # Dropbox, Box, pCloud).
      ExecStart = "${pkgs.rclone}/bin/rclone mount %i: %h/Cloud/%i --vfs-cache-mode full --dir-cache-time 24h --poll-interval 1m";
      ExecStop = "/run/wrappers/bin/fusermount3 -u %h/Cloud/%i";
      ExecStopPost = "-/run/wrappers/bin/fusermount3 -uzq %h/Cloud/%i";
      Restart = "on-failure";
      RestartSec = 15;
    };
    # No [Install] here: Home Manager would try to start the template itself.
    # Sona Manager adds each account with "systemctl --user add-wants".
  };

  # ===== Scheduled cleaning of the trash and the cache =====

  # Once a day this runs "sona clean-home-scheduled", which does nothing
  # unless cleaning the trash or the cache was turned on in Sona Manager
  # (Disk Space, Scheduled cleaning) and it is due.
  systemd.user.services.sona-clean-home = {
    Unit.Description = "Sona's scheduled cleaning of the trash and the cache";
    Service = {
      Type = "oneshot";
      ExecStart = "/run/current-system/sw/bin/sona clean-home-scheduled";
    };
  };
  systemd.user.timers.sona-clean-home = {
    Unit.Description = "Sona's scheduled cleaning of the trash and the cache, checked once a day";
    Timer = {
      OnCalendar = "daily";
      Persistent = true;
      RandomizedDelaySec = "30m";
    };
    Install.WantedBy = [ "timers.target" ];
  };

  # ===== The menu =====

  # Sona Manager's tabs have their own menu entries (sona-tools.nix). These
  # MATE entries do the same jobs, so they are hidden from the menu to
  # avoid two of each. They still work if started another way (the volume
  # icon on the panel still opens MATE's sound settings).
  xdg.dataFile = lib.genAttrs
    (map (id: "applications/${id}.desktop") [
      "mate-volume-control"       # Sound: Sona's Sound tab
      "system-config-printer"     # Print Settings: Printers and Scanners
      "cups"                      # Manage Printing (a web page): the same
      "mate-session-properties"   # Startup Applications: Startup Programs
      "mate-system-info"          # System Information: Sona's System tab
      "blueman-manager"           # Bluetooth Manager: Sona's Bluetooth tab
      "blueman-adapters"          # Bluetooth Adapters: the same tab
      "mate-power-preferences"    # Power Management: Sona's Power tab
      "mate-default-applications-properties" # Preferred Applications: Default Programs
      "mate-display-properties"   # Displays: Sona's Display tab
      "mate-keyboard"             # Keyboard: Keyboard and Mouse
      "mate-settings-mouse"       # Mouse: Keyboard and Mouse
      "mate-time-admin"           # Time And Date: the System tab's time zone; the
                                  # clock sets itself from the internet
      "mate-about-me"             # About Me: Accounts, and Sign-in and Security
      "mate-at-properties"        # Assistive Technologies: switching these off
                                  # can stop Linda reading programs
      "mate-screensaver-preferences" # Screensaver: Sona keeps it off
      "mate-network-properties"   # Network Proxy: rarely needed
      "mate-notification-properties" # Popup Notifications: only where they appear
      "mozo"                      # Main Menu: the menu editor, hard to use
    ])
    (path: {
      text = ''
        [Desktop Entry]
        Type=Application
        Name=Hidden
        NoDisplay=true
      '';
    });

  # Your speech-dispatcher choices from Sona Manager's Speech category sit
  # on top of the system's settings file, which says where this version's
  # speech engines are. After each update the personal file is rebuilt from
  # the new system file, so it never points at engines that were removed.
  home.activation.speechdRefresh = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    if [ -x /run/current-system/sw/bin/sona ]; then
      /run/current-system/sw/bin/sona speech-refresh || true
    fi
  '';

  # ===== The sound pack, log in and log out sounds, USB sounds =====

  # Home Manager's own settings step (dconfSettings) starts the settings
  # tool with a message bus of its own, too. This runs before it and
  # switches the desktop's file helpers off for the rest of the run, so
  # that step no longer starts them either, only for them to crash when
  # the bus goes away (see sona-dconf at the top of this file).
  home.activation.noFileHelpers = lib.hm.dag.entryBefore [ "dconfSettings" ] ''
    export GIO_USE_VFS=local
  '';

  # ===== The look, the screen lock and Num Lock: set once, then yours =====

  # A new account starts with the Windows XP look (Luna for buttons, menus,
  # window borders and title bars, and the XP icons), no screensaver, no
  # screen lock, and Num Lock off. These are starting points. Once an
  # account has a value for one of them it is left alone, so a look someone
  # chose (a high-contrast theme, for someone with low vision), a screen
  # lock they switched on, or Num Lock left on stays through every update.
  #
  # They used to be written at every update, which put Sona's choices back
  # over the person's own. The first update after that stopped, Home
  # Manager clears them (it clears whatever it no longer writes). So what
  # each one is gets remembered before Home Manager's step and put back
  # after it: nobody's desktop changes by the change itself, not even for
  # someone who had just picked another look.
  home.activation.desktopRemember = lib.hm.dag.entryBefore [ "dconfSettings" ] ''
    declare -A sonaWas=()
    for key in \
        /org/mate/desktop/interface/gtk-theme \
        /org/mate/desktop/interface/icon-theme \
        /org/mate/marco/general/theme \
        /org/mate/screensaver/idle-activation-enabled \
        /org/mate/screensaver/lock-enabled \
        /org/mate/desktop/peripherals/keyboard/numlock-state; do
      sonaWas[$key]=$(${sona-dconf} read "$key")
    done
  '';
  home.activation.desktopDefaults = lib.hm.dag.entryAfter [ "dconfSettings" ] ''
    # once KEY VALUE: if KEY has no value, give it the one it had before
    # this update, or else VALUE, where a new account starts.
    once() {
      ${sona-dconf} default "$1" "''${sonaWas[$1]:-$2}"
    }
    once /org/mate/desktop/interface/gtk-theme "'Windows XP Luna'"
    once /org/mate/desktop/interface/icon-theme "'Windows XP'"
    # Marco is MATE's window manager.
    once /org/mate/marco/general/theme "'Windows XP Luna'"
    once /org/mate/screensaver/idle-activation-enabled false
    once /org/mate/screensaver/lock-enabled false
    once /org/mate/desktop/peripherals/keyboard/numlock-state "'off'"
    unset -f once
    unset sonaWas
  '';

  # A new account starts with the Oxygen sound pack. Once a pack is picked,
  # it is left alone, even by rebuilds.
  home.activation.soundPackDefault = lib.hm.dag.entryAfter [ "dconfSettings" ] ''
    ${sona-dconf} default /org/mate/desktop/sound/theme-name "'oxygen'"
    # Event sounds start on (MATE's own default is off). Once someone
    # switches them off in Sona Manager's Sound category, that stays.
    ${sona-dconf} default /org/mate/desktop/sound/event-sounds true
  '';

  # The log in sound. This makes a MATE startup entry.
  xdg.configFile."autostart/sona-login-sound.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Log in sound
    Exec=${sona-sounds}/bin/sona-sounds login
    NoDisplay=true
  '';

  # USB device sounds, and the log out sound when you log out, restart or
  # shut down. sona-sounds asks the MATE session to tell it when the session
  # is about to end and plays the sound then, before the sound system stops.
  # (A service that played it as it was stopped came too late: by then the
  # sound system was already gone.)
  xdg.configFile."autostart/sona-sounds.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Desktop sounds
    Exec=${sona-sounds}/bin/sona-sounds session
    NoDisplay=true
    X-MATE-AutoRestart=true
  '';

  # The Home Manager release this file was first written for. Like
  # system.stateVersion, leave it alone.
  home.stateVersion = "26.11";
}
