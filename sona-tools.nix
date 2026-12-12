# sona-tools.nix: Sona Manager, the programs it adds, and the services it
# switches on and off.
#
# Sona Manager (the "sona" command, and the window in the Administration
# menu) keeps its lists in /etc/nixos:
#   sona-apps.json      programs people added (a plain list of names)
#   sona-services.json  services people switched on or off
# flake.nix reads both into sona.apps and sona.services below.

{ config, options, lib, pkgs, ... }:

let
  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);

  # A stand-in winmm.dll for Windows games whose anti-cheat calls Wine a
  # "speed hack" (Ambush does). The game checks whether the Windows timing
  # function timeGetTime starts with a jump, which is how cheat tools hook
  # it, and Wine's happens to. This one does the timing itself and passes
  # every other call to Wine's own winmm. Sona Manager's Audio Games puts
  # it in a game's folder when asked (Fixes for the selected game).
  winmm-proxy = pkgs.pkgsCross.mingw-msvcrt-x86_64.stdenv.mkDerivation {
    pname = "sona-winmm-proxy";
    version = "1";
    src = ./sona-tools/winmm-proxy;
    dontConfigure = true;
    dontFixup = true;
    buildPhase = "$CC -O2 -shared -nostartfiles -e DllMain -o winmm.dll winmm.c winmm.def -lkernel32";
    installPhase = "install -Dm644 winmm.dll $out/winmm.dll";
  };

  # The Talking Clock's sound packs, by Josh (clock-sounds/SOURCES.txt
  # says where each sound comes from; all are CC0). Installed unless their
  # person removed them (sona-programs.nix, id clock-sounds); the clock
  # (sona-tools/sona-clock) finds them in share/sona-clock/sounds and keeps
  # its Standard sounds without them.
  sona-clock-sounds = pkgs.runCommand "sona-clock-sounds" { } ''
    install -Dm644 -t $out/share/sona-clock/sounds ${./sona-tools/clock-sounds}/*
  '';

  sona-manager = pkgs.stdenv.mkDerivation {
    pname = "sona-manager";
    version = "2026.11.29";
    src = ./sona-tools;
    nativeBuildInputs = [ pkgs.gobject-introspection pkgs.wrapGAppsHook3 pkgs.glib ];
    # libwnck: the list of windows, for the window switcher (sona-switch).
    buildInputs = [ pkgs.gtk3 pkgs.libwnck python pkgs.libX11 pkgs.libXi ];
    # The one part in C: the tap of the Super key (sona-super-tap.c).
    buildPhase = ''
      runHook preBuild
      $CC -O2 -Wall -Werror -o sona-super-tap sona-super-tap.c -lXi -lX11
      runHook postBuild
    '';
    # The Sona desktop's own settings (org.sona.desktop.gschema.xml), so
    # that Sona Manager and sona-settings find them.
    preFixup = ''
      gappsWrapperArgs+=(--prefix XDG_DATA_DIRS : "$out/share/gsettings-schemas/$name")
      # These programs are also run where almost nothing is set up (at
      # startup and in an update, by home.nix), so the tools they call
      # are found even there.
      gappsWrapperArgs+=(--suffix PATH : "${lib.makeBinPath [ pkgs.dconf pkgs.dbus ]}:/run/current-system/sw/bin")
      # Maker Tuning (sona-tune) opens the maker's Windows driver to read
      # it; these only unpack files, nothing in the driver is run.
      gappsWrapperArgs+=(--suffix PATH : "${lib.makeBinPath [ pkgs.innoextract pkgs.cabextract pkgs._7zz ]}")
    '';
    installPhase = ''
      install -Dm755 sona $out/bin/sona
      # The Sona desktop (sona-desktop.nix says what each part is).
      install -Dm755 sona-session $out/bin/sona-session
      install -Dm755 sona-settings $out/bin/sona-settings
      install -Dm755 sona-desktop $out/bin/sona-desktop
      install -Dm755 sona-notify $out/bin/sona-notify
      install -Dm755 sona-switch $out/bin/sona-switch
      install -Dm644 org.sona.desktop.gschema.xml \
        $out/share/gsettings-schemas/$name/glib-2.0/schemas/org.sona.desktop.gschema.xml
      glib-compile-schemas --strict $out/share/gsettings-schemas/$name/glib-2.0/schemas
      install -Dm755 sona-agent-speech $out/bin/sona-agent-speech
      install -Dm755 sona-claude $out/bin/sona-claude
      install -Dm755 sona-codex $out/bin/sona-codex
      install -Dm755 sona-antigravity $out/bin/sona-antigravity
      # The common part of the agent windows (sona-claude, sona-codex,
      # sona-antigravity):
      # each finds it in ../lib/sona-agent beside its own bin folder.
      install -Dm644 -t $out/lib/sona-agent/sonaagent sonaagent/*.py
      install -Dm755 sona-clock $out/bin/sona-clock
      install -Dm755 sona-menu $out/bin/sona-menu
      install -Dm755 sona-sound $out/bin/sona-sound
      install -Dm755 sona-wifi $out/bin/sona-wifi
      # Maker Tuning: what this computer's maker put in its Windows sound
      # driver for this model, for Linux (sona-tune; Sona Manager's Maker
      # Tuning page reads it from share/sona).
      install -Dm755 sona-tune $out/bin/sona-tune
      install -Dm644 sona-tune $out/share/sona/sona_tune.py
      install -Dm755 sona-keyring $out/bin/sona-keyring
      install -Dm755 sona-super-tap $out/bin/sona-super-tap
      # (The Talking Clock's sound packs are a package of their own,
      # sona-clock-sounds below, so that they can be removed.)
      # Talking Clock: its window in the menu, and its background part
      # (chimes, alarms, timers) from login on.
      mkdir -p $out/share/applications
      cat > $out/share/applications/sona-clock.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Talking Clock
      Comment=Chimes every hour, half or quarter hour, alarms and timers that talk
      Exec=sona-clock
      Icon=alarm-clock
      Terminal=false
      Categories=Utility;Clock;
      EOF
      # The Claude Code Window: Claude Code (the claude program, sona.nix)
      # in a window made for screen readers. It finds claude by its name
      # when it runs. The program itself is not built into this package,
      # on purpose: Claude Code is not ours to pass on, and a package
      # that held it could not be offered ready-built (ready-built.py).
      cat > $out/share/applications/sona-claude.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Claude Code Window
      Comment=Claude Code, the AI helper, in a window made for screen readers
      Exec=sona-claude
      Icon=utilities-terminal
      Terminal=false
      Categories=Development;Utility;
      Keywords=AI;Claude;Anthropic;assistant;helper;chat;
      StartupWMClass=sona-claude
      EOF
      # The Codex Window: OpenAI's Codex (the codex program, sona.nix) in
      # a window made like the Claude Code Window. Codex is found by its
      # name when it runs, for the same reasons as Claude Code above.
      cat > $out/share/applications/sona-codex.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Codex Window
      Comment=Codex, OpenAI's AI helper for code, in a window made for screen readers
      Exec=sona-codex
      Icon=utilities-terminal
      Terminal=false
      Categories=Development;Utility;
      Keywords=AI;Codex;OpenAI;ChatGPT;assistant;helper;chat;
      StartupWMClass=sona-codex
      EOF
      # The Antigravity Window: Google's Antigravity (the agy program,
      # sona.nix) in a window made like the Claude Code Window. agy is found
      # by its name when it runs, for the same reasons as Claude Code above.
      cat > $out/share/applications/sona-antigravity.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Antigravity Window
      Comment=Antigravity, Google's AI helper for code, in a window made for screen readers
      Exec=sona-antigravity
      Icon=utilities-terminal
      Terminal=false
      Categories=Development;Utility;
      Keywords=AI;Antigravity;agy;Google;Gemini;assistant;helper;chat;
      StartupWMClass=sona-antigravity
      EOF
      # Notifications: the list of them, in the menu (Super+N opens it too).
      cat > $out/share/applications/sona-notify.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Notifications
      Comment=What programs told you, kept in a list; they are said aloud when they come
      Exec=sona-notify
      Icon=preferences-system-notifications
      Terminal=false
      Categories=Utility;
      EOF
      mkdir -p $out/etc/xdg/autostart
      cat > $out/etc/xdg/autostart/sona-clock.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Talking Clock chimes and alarms
      Exec=sona-clock daemon
      NoDisplay=true
      X-Sona-AutoRestart=true
      EOF
      # Sona Main Menu: kept ready from login on, so it opens at once, and
      # sona-super-tap, which opens it when the Super (Windows) key is
      # tapped alone (sona-super-tap.c). Holding Super with another key
      # still works as before.
      cat > $out/etc/xdg/autostart/sona-menu.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Sona Main Menu, ready in the background
      Exec=sona-menu --background
      NoDisplay=true
      X-Sona-AutoRestart=true
      EOF
      # On a computer with more than one sound output, the first log in
      # (and every start of the live ISO) goes through them one at a time,
      # saying "Press Enter to use this sound card", so speech ends up on
      # one you can hear. After that it only asks again when a sound
      # output appears that wasn't there before, or the chosen one is gone.
      cat > $out/etc/xdg/autostart/sona-sound-pick.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Choose a sound card, if there is more than one
      Exec=sona-sound pick --once
      NoDisplay=true
      EOF
      # Watches for Wi-Fi that keeps dropping while trying a 6 GHz band the
      # computer can't use, and offers to stay on another band (sona-wifi).
      cat > $out/etc/xdg/autostart/sona-wifi-watch.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Offer a fix when Wi-Fi keeps dropping
      Exec=sona-wifi watch
      NoDisplay=true
      X-Sona-AutoRestart=true
      EOF
      # With automatic login no password is typed, so a keyring with a
      # password would ask for it at every login. This gives a new login
      # keyring a blank password, and offers once to blank an old one's
      # (sona-keyring). Early, before programs open the keyring. Only used
      # when automatic login is on (below).
      cat > $out/etc/xdg/autostart/sona-keyring.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Keyring without a password question at automatic login
      Exec=sona-keyring login
      NoDisplay=true
      X-Sona-Autostart-Phase=Initialization
      EOF
      cat > $out/etc/xdg/autostart/sona-menu-key.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=Super key opens the Sona Main Menu
      Exec=sona-super-tap
      NoDisplay=true
      X-Sona-AutoRestart=true
      EOF
      install -Dm644 popular.json $out/share/sona/popular.json
      install -Dm644 ${winmm-proxy}/winmm.dll $out/share/sona/winmm-proxy.dll
      # The installer's hardware detection, for the Hardware category.
      install -Dm644 ${./installer/sona-hardware.py} $out/share/sona/sona_hardware.py
      install -Dm644 sona-manager.desktop $out/share/applications/sona-manager.desktop
      # Menu entries that open Sona Manager straight on one tab, in the
      # menu's Preferences and Administration groups.
      tab() {
        cat > $out/share/applications/sona-$1.desktop <<EOF
      [Desktop Entry]
      Type=Application
      Name=$2
      Comment=$3
      Exec=sona gui --tab $1
      Icon=$4
      Terminal=false
      Categories=$5
      EOF
      }
      tab sound "Sound" "Speakers, headphones, microphones and volume" audio-volume-high "Settings;HardwareSettings;"
      tab printers "Printers and Scanners" "Add and set up printers and scanners" printer "Settings;HardwareSettings;"
      tab network "Network and Wi-Fi" "Wi-Fi, wired networks and the internet connection" network-wireless "Settings;"
      tab speech "Speech" "Linda's voice, speed and other speech settings" preferences-desktop-accessibility "Settings;DesktopSettings;"
      tab startup "Startup Programs" "Programs that start when you log in" system-run "Settings;DesktopSettings;"
      tab accounts "Accounts" "Add and change the people who use this computer" system-users "Settings;System;"
      tab family "Family" "Sona Kids: a safe, locked, touch-friendly mode for children" applications-education "Settings;System;"
      tab recommended "Services" "Switch services such as Bluetooth, SSH and printing on and off" preferences-system "Settings;System;"
      tab bluetooth "Bluetooth" "Pair and connect headphones, speakers, keyboards and other devices" bluetooth "Settings;HardwareSettings;"
      tab braille "Braille Display" "Use a braille display over USB or Bluetooth" preferences-desktop-accessibility "Settings;HardwareSettings;"
      tab hardware "Hardware" "Find and fix hardware problems, like graphics or Wi-Fi drivers" computer "Settings;HardwareSettings;"
      tab tuning "Maker Tuning" "Tune this computer's sound from its maker's own drivers for this model" audio-speakers "Settings;HardwareSettings;"
      tab keyboard "Keyboard and Mouse" "Key repeat, mouse speed, and touchpad settings like tap to click" input-keyboard "Settings;HardwareSettings;"
      tab menu "Main Menu" "The Sona Main Menu's style, and how its programs are shown" start-here "Settings;DesktopSettings;"
      tab display "Display" "Screen resolution and the main screen" video-display "Settings;HardwareSettings;"
      tab defaults "Default Programs" "Which program opens web links, email, music, videos, pictures and documents" preferences-desktop "Settings;DesktopSettings;"
      tab cloud "Cloud Storage" "Google Drive, OneDrive, Dropbox and others as folders" folder-remote "Settings;"
      tab security "Sign-in and Security" "Password, fingerprint and face recognition" security-high "Settings;System;"
      tab power "Power" "Power mode, battery, brightness, and what the lid and power button do" battery "Settings;HardwareSettings;"
      tab system "System Information" "This computer's hardware and the Sona version" computer "Settings;System;"
      tab disk "Disk Space" "See what is using space, and free some" drive-harddisk "Settings;System;"
      tab health "Health Check" "Check the internet, sound, Linda and disk space" utilities-system-monitor "Settings;System;"
      tab update "Updates" "Check for updates, install them, and undo an update" system-software-update "Settings;System;"
      tab support "Get Support" "Ask a Sona helper, the developer or a sighted helper for help" help-browser "Settings;System;"
      tab games "Set Up an Audio Game" "Windows audio games, each set up so Linda reads them" applications-games "Game;"
      tab installed "Installed Programs" "Programs you have added, and removing them" system-software-install "Settings;System;"
      install -Dm644 sona-update-check.desktop $out/etc/xdg/autostart/sona-update-check.desktop
      install -Dm644 sona-welcome.desktop $out/etc/xdg/autostart/sona-welcome.desktop
    '';
    postFixup = ''
      for f in .sona-wrapped .sona-claude-wrapped .sona-codex-wrapped .sona-antigravity-wrapped .sona-clock-wrapped .sona-agent-speech-wrapped .sona-menu-wrapped .sona-sound-wrapped .sona-wifi-wrapped .sona-tune-wrapped .sona-keyring-wrapped .sona-session-wrapped .sona-settings-wrapped .sona-desktop-wrapped .sona-notify-wrapped .sona-switch-wrapped; do
        [ -e $out/bin/$f ] && sed -i '1s|.*|#!${python}/bin/python3|' $out/bin/$f
      done
    '';
    meta.mainProgram = "sona";
  };

  # The services in Sona Manager's Services list, and whether each one is on
  # when nobody has changed it.
  serviceDefaults = {
    ssh = true;          # log in from another computer
    syncthing = true;    # keep folders in sync with other devices
    bluetooth = true;
    printing = true;
    scanning = true;     # scanners
    fingerprint = true;  # fingerprint reader instead of typing the password
    braille = true;      # braille displays (BRLTTY)
    fenrir = true;       # Fenrir, the screen reader for the text consoles
    vmware = true;       # VMware Workstation's background services
    flatpak = false;     # more programs from Flathub
    tailscale = false;   # reach your computers from anywhere
    docker = false;      # containers
    filesharing = false; # share a folder with Windows and Mac computers
    airplay = false;     # an iPhone shows its screen here (AirPlay, UxPlay)
    autoupdate = false;  # update every night by itself
  };
  on = config.sona.services;

  # Every services.NAME and programs.NAME that NixOS can switch on, whether
  # it is on, and what it is, for Sona Manager's All Services list.
  everything = top: lib.concatMap (name:
    let
      o = options.${top}.${name};
      isSwitch = builtins.tryEval (lib.isAttrs o && o ? enable
        && lib.isOption o.enable && (o.enable.visible or true) != false);
      isOn = builtins.tryEval (config.${top}.${name}.enable == true);
      about = builtins.tryEval (let d = o.enable.description or ""; in
        if builtins.isString d then d else d.text or "");
    in lib.optional (isSwitch.success && isSwitch.value) {
      name = "${top}.${name}";
      on = isOn.success && isOn.value;
      description = if about.success then about.value else "";
    }) (builtins.attrNames options.${top});

  # The program behind a name someone added with Sona Manager, or null
  # when it can't be had any more. Three things can happen to a program
  # after it was added, and each used to stop the whole system building,
  # so that the computer got no more updates of any kind until the program
  # was taken out again:
  #   - NixOS removes or renames it. The old name is kept there, but only
  #     to stop with a message ("x has been renamed to y").
  #   - NixOS marks it as unsafe or broken, and then refuses to build it.
  #   - The name was never a program (a group of programs, for one).
  # builtins.tryEval catches the first two; lib.isDerivation the third.
  programFor = name:
    let
      found = builtins.tryEval (lib.attrByPath (lib.splitString "." name) null pkgs);
      p = if found.success then found.value else null;
    in
    if p != null && lib.isDerivation p && (builtins.tryEval p.drvPath).success
    then p else null;

  # Every program on the system (Sona's, the ones added with Sona Manager,
  # and the ones in home.nix), for the Installed Programs tab.
  added = lib.filter (p: p != null) (map programFor config.sona.apps);
  homePackages = lib.optionals (config ? home-manager)
    (lib.concatMap (u: u.home.packages or [ ]) (lib.attrValues config.home-manager.users));
  describe = from: p:
    let
      r = builtins.tryEval {
        name = p.pname or (lib.getName p);
        version = p.version or "";
        description = p.meta.description or "";
        added = builtins.elem p added;
        inherit from;
      };
    in lib.optional r.success r.value;
  # Every setting with a simple value (on or off, a number, words, or a
  # choice), for the Settings tab. Their values are looked up when one is
  # opened, because working some of them out here can fail.
  kindOf = t:
    if t.name == "nullOr" then
      (let k = kindOf t.nestedTypes.elemType; in if k == null then null else "null-" + k)
    else if t.name == "bool" then "bool"
    else if t.name == "enum" then "enum"
    else if t.name == "float" then "float"
    else if builtins.elem t.name [ "str" "nonEmptyStr" "singleLineStr" "path" ]
      || lib.hasPrefix "strMatching" t.name then "text"
    else if builtins.elem t.name [ "int" "port" ] || lib.hasPrefix "unsignedInt" t.name
      || lib.hasPrefix "signedInt" t.name || lib.hasPrefix "positiveInt" t.name
      || lib.hasPrefix "intBetween" t.name then "int"
    else null;
  choicesOf = t:
    if t.name == "nullOr" then choicesOf t.nestedTypes.elemType
    else if t.name == "enum" then
      map toString (lib.filter (v: builtins.isString v || builtins.isInt v)
        (t.functor.payload.values or [ ]))
    else [ ];
  settingsList = lib.concatMap (o:
    let
      r = builtins.tryEval (
        let k = kindOf o.type; in
        if (o.visible or true) != true || (o.internal or false) || (o.readOnly or false)
          || k == null then null
        else {
          name = lib.showOption o.loc;
          inherit (o) loc;
          kind = k;
          choices = choicesOf o.type;
          description = let d = o.description or ""; in
            if builtins.isString d then d else d.text or "";
        });
    in lib.optional (r.success && r.value != null) r.value)
    (lib.collect lib.isOption options)
    # Automatic login is two settings inside one, which the search above
    # doesn't look into, so they are listed here by hand.
    ++ [
      {
        name = "services.displayManager.autoLogin.enable";
        loc = [ "services" "displayManager" "autoLogin" "enable" ];
        kind = "bool";
        choices = [ ];
        description = "Log in automatically when the computer starts.";
      }
      {
        name = "services.displayManager.autoLogin.user";
        loc = [ "services" "displayManager" "autoLogin" "user" ];
        kind = "null-text";
        choices = [ ];
        description = "Who is logged in automatically.";
      }
    ];

  # The people who can log in, for the Accounts tab.
  people = lib.mapAttrsToList (name: u: {
    inherit name;
    description = u.description;
    admin = builtins.elem "wheel" u.extraGroups;
  }) (lib.filterAttrs (n: u: u.isNormalUser) config.users.users);

  # The System tab's settings, with their values now.
  systemSettings = {
    "networking.hostName" = config.networking.hostName;
    "time.timeZone" = config.time.timeZone;
    "i18n.defaultLocale" = config.i18n.defaultLocale;
    "services.xserver.xkb.layout" = config.services.xserver.xkb.layout;
    "services.displayManager.autoLogin.enable" = config.services.displayManager.autoLogin.enable;
    "services.displayManager.autoLogin.user" = config.services.displayManager.autoLogin.user;
    "sona.textConsoleLogin" = config.sona.textConsoleLogin;
    "security.sudo.wheelNeedsPassword" = config.security.sudo.wheelNeedsPassword;
  };

  # Which programs in the Popular Software list are on this computer.
  popular = builtins.fromJSON (builtins.readFile ./sona-tools/popular.json);
  popularState = builtins.listToAttrs (lib.concatMap (entry:
    let
      attr = builtins.elemAt entry 1;
      p = lib.attrByPath (lib.splitString "." attr) null pkgs;
      r = builtins.tryEval (p != null && builtins.elem p
        (config.environment.systemPackages ++ homePackages));
    in lib.optional (!lib.hasPrefix "service:" attr)
      (lib.nameValuePair attr (r.success && r.value))) popular);

  installed = lib.concatMap (describe "system") config.environment.systemPackages
    ++ lib.concatMap (describe "home") homePackages;
  user = config.services.displayManager.autoLogin.user;
in
{
  options.sona = {
    flake = lib.mkOption {
      type = lib.types.str;
      default = "";
      description = ''
        Where this computer's setup is, for example "/etc/nixos#sona".
        Sona Manager rebuilds the system from here. Empty on the live ISO.
      '';
    };
    # Sona Manager set this, until December 2026, when it turned automatic
    # login off, because the login screen didn't talk then. Now it does
    # (login-screen.nix), so this does nothing, and the people who turned
    # automatic login off get the talking login screen. It stays so that
    # settings files that still have it keep working. The text console is
    # sona.textConsoleLogin now.
    consoleLogin = lib.mkOption {
      type = lib.types.bool;
      default = false;
      visible = false;
      description = "No longer used: see sona.textConsoleLogin.";
    };
    apps = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Programs added with Sona Manager (from sona-apps.json).";
    };
    services = lib.mapAttrs (name: default: lib.mkOption {
      type = lib.types.bool;
      inherit default;
      description = "Whether the ${name} service is on (Sona Manager's Services list).";
    }) serviceDefaults;
  };

  config = lib.mkMerge [
    {
      # pciutils and usbutils name the hardware in the System tab's summary;
      # pactl and paplay (from pulseaudio, which works with PipeWire) run
      # the Sound tab.
      # Offered ready-built (ready-built.nix).
      sona.readyBuilt = [ sona-manager ];
      environment.systemPackages = [ sona-manager pkgs.pciutils pkgs.usbutils
        pkgs.pulseaudio ]
        ++ lib.optional config.sona.programs.clock-sounds.enable sona-clock-sounds
        ++ lib.concatMap (name:
          let found = programFor name; in
          # A program that has left NixOS, been renamed there, or that
          # NixOS won't build any more, is left out with a warning.
          # Stopping here would stop every update (see programFor).
          if found == null
          then lib.warn "Sona Manager: the program ${name} can't be installed any more (NixOS removed it, renamed it, or no longer builds it), so it was left out. Remove it in Installed Programs." [ ]
          else [ found ]) config.sona.apps;

      # AI coding helpers in the terminal read their replies aloud
      # (sona-agent-speech), because scrolling back doesn't work well with a
      # screen reader. (The Claude Code Window, sona-claude, runs Claude
      # Code too, and these hooks run there as well. It reads the replies
      # aloud itself, so it starts Claude Code with SONA_AGENT_SPEECH_OFF=1
      # and sona-agent-speech keeps quiet.)
      # These are settings for everyone on the computer;
      # people's own settings files stay theirs. Claude Code also gets its
      # screen reader mode. Its newer Screen Reader Mode ("axScreenReader"),
      # no progress bar, and no session name in the terminal's title are set
      # in each person's own ~/.claude/settings.json instead (sona-home.nix):
      # Claude Code only takes Screen Reader Mode from there.
      environment.etc."claude-code/managed-settings.json".text = builtins.toJSON {
        env = {
          CLAUDE_CODE_ACCESSIBILITY = "1";
          CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN = "1";
        };
        prefersReducedMotion = true;
        spinnerTipsEnabled = false;
        hooks = lib.genAttrs [ "UserPromptSubmit" "PermissionRequest" "Stop" ] (event: [{
          hooks = [{
            type = "command";
            command = "${sona-manager}/bin/sona-agent-speech --claude";
            timeout = 3;
          }];
        }]) // {
          PreToolUse = [{
            matcher = "AskUserQuestion";
            hooks = [{
              type = "command";
              command = "${sona-manager}/bin/sona-agent-speech --claude";
              timeout = 3;
            }];
          }];
        };
      };
      environment.etc."codex/config.toml".text = ''
        # Sona: read each finished Codex reply aloud (sona-agent-speech).
        notify = ["${sona-manager}/bin/sona-agent-speech", "--codex"]
      '';

      # After login: the welcome window (once) and the update check (once a
      # day, asking in a window if there are updates).
      environment.etc."xdg/autostart/sona-update-check.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-update-check.desktop";
      environment.etc."xdg/autostart/sona-keyring.desktop" = lib.mkIf
        config.services.displayManager.autoLogin.enable {
          source = "${sona-manager}/etc/xdg/autostart/sona-keyring.desktop";
        };
      environment.etc."xdg/autostart/sona-clock.desktop" =
        lib.mkIf config.sona.programs.talking-clock.enable {
          source = "${sona-manager}/etc/xdg/autostart/sona-clock.desktop";
        };
      environment.etc."xdg/autostart/sona-welcome.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-welcome.desktop";
      environment.etc."xdg/autostart/sona-menu.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-menu.desktop";
      environment.etc."xdg/autostart/sona-menu-key.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-menu-key.desktop";
      environment.etc."xdg/autostart/sona-sound-pick.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-sound-pick.desktop";
      environment.etc."xdg/autostart/sona-wifi-watch.desktop".source =
        "${sona-manager}/etc/xdg/autostart/sona-wifi-watch.desktop";

      environment.etc."sona/flake" = lib.mkIf (config.sona.flake != "") {
        text = config.sona.flake;
      };
      # Which services are on, for Sona Manager's Services list.
      environment.etc."sona/services.json".text = builtins.toJSON config.sona.services;
      environment.etc."sona/all-services.json".text =
        builtins.toJSON (everything "services" ++ everything "programs");
      environment.etc."sona/installed.json".text = builtins.toJSON installed;
      environment.etc."sona/popular.json".text = builtins.toJSON popularState;
      environment.etc."sona/settings.json".text = builtins.toJSON settingsList;
      environment.etc."sona/people.json".text = builtins.toJSON people;
      environment.etc."sona/system.json".text = builtins.toJSON systemSettings;
      # Fingerprint readers that work, for the System tab's summary.
      environment.etc."sona/fingerprint-readers.hwdb".source =
        "${pkgs.libfprint}/lib/udev/hwdb.d/60-autosuspend-libfprint-2.hwdb";
      # Keyboard layouts, for the System tab.
      environment.etc."sona/keyboards.lst".source =
        "${pkgs.xkeyboard_config}/share/xkeyboard-config-2/rules/base.lst";

      # The boot menu beeps when it appears, so you know the computer is
      # about to start. (Needs a PC speaker or a sound chip that passes the
      # beep on; many computers have one.)
      boot.loader.systemd-boot.extraInstallCommands = ''
        echo "beep yes" >> ${config.boot.loader.efi.efiSysMountPoint}/loader/loader.conf
      '';
    }

    # More programs from Flathub. Sona Manager searches it too when this is
    # on, and installs Flathub programs for your account only.
    (lib.mkIf on.flatpak {
      services.flatpak.enable = true;
      xdg.portal.enable = true;
      xdg.portal.extraPortals = [ pkgs.xdg-desktop-portal-gtk ];
    })

    # Tailscale: reach your computers from anywhere. After switching it on,
    # run "sudo tailscale up" once and open the link it gives to sign in.
    (lib.mkIf on.tailscale {
      services.tailscale.enable = true;
    })

    # Docker, for containers. The person who logs in automatically may use
    # it without sudo.
    (lib.mkIf on.docker {
      virtualisation.docker.enable = true;
      users.users = lib.optionalAttrs (user != null) {
        ${user}.extraGroups = [ "docker" ];
      };
    })

    # File sharing: the folder Shared in your home folder (really
    # /srv/shared) can be read by every computer on your network, Windows
    # and Mac too, without a password.
    (lib.mkIf on.filesharing {
      services.samba = {
        enable = true;
        openFirewall = true;
        settings = {
          global = {
            "map to guest" = "Bad User";
            "guest account" = "nobody";
          };
          Shared = {
            path = "/srv/shared";
            "read only" = "yes";
            "guest ok" = "yes";
            browseable = "yes";
          };
        };
      };
      # Lets Windows find this computer by itself.
      services.samba-wsdd = {
        enable = true;
        openFirewall = true;
      };
      # With nobody logging in automatically, the folder belongs to root
      # and no shortcut is made in a home folder.
      systemd.tmpfiles.rules =
        if user == null then [ "d /srv/shared 0755 root users -" ] else [
          "d /srv/shared 0755 ${user} users -"
          "L+ /home/${user}/Shared - - - - /srv/shared"
        ];
    })

    # iPhone screen mirroring: an iPhone shows its screen and plays its
    # sound (VoiceOver too) on this computer, through UxPlay, an AirPlay
    # receiver, from "Your phone on this computer" (Sona Bluetooth Pairing,
    # bt-pair.nix). Off until someone switches it on in Sona Manager
    # (Bluetooth page, or Services). It needs:
    # - Avahi to announce the computer on the home network and to let
    #   UxPlay announce "Sona Computer" there (also the computer's address,
    #   so the phone can find it);
    # - these ports open: TCP 7000, 7001 and 7100, UDP 6000, 6001 and 7011
    #   (UxPlay's fixed ports, uxplay -p), and UDP 5353 (Avahi).
    # Nothing listens on the TCP and UDP ports above until the person
    # chooses "Start phone screen and sound", and it stops when they choose
    # Stop or close the window.
    (lib.mkIf on.airplay {
      services.avahi = {
        enable = true;
        openFirewall = true;
        settings.publish = {
          disable-publishing = false;
          disable-user-service-publishing = false;
          publish-addresses = true;
        };
      };
      networking.firewall.allowedTCPPorts = [ 7000 7001 7100 ];
      networking.firewall.allowedUDPPorts = [ 6000 6001 7011 ];
    })

    # Update every night at 3:30 by itself ("sona update"). If the computer
    # is off then, it updates the next time it is on.
    (lib.mkIf (on.autoupdate && config.sona.flake != "") {
      systemd.services.sona-auto-update = {
        description = "Update Sona";
        after = [ "network-online.target" ];
        wants = [ "network-online.target" ];
        serviceConfig.Type = "oneshot";
        script = "${sona-manager}/bin/sona update";
      };
      systemd.timers.sona-auto-update = {
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnCalendar = "03:30";
          Persistent = true;
        };
      };
    })
  ];
}
