# sona.nix: Sona, the part every Sona computer shares.
#
# This is the accessible desktop itself: the Sona desktop (sona-desktop.nix),
# the screen readers (Linda, Orca for those who choose it, and Fenrir on
# the text consoles), sound, and the programs. Chase's own computers use it through
# configuration.nix, and the Sona live ISO uses it through iso.nix.
#
# Things that only fit Chase (his account and password-free sudo) are in
# configuration.nix, not here.

{ config, lib, pkgs, linda, postroom, sona-bt-pair, station, sonobus, github-notifier, open-world, road-ready, space-battles, ... }:

let
  # Which services are on (Sona Manager's Services list, sona-tools.nix).
  on = config.sona.services;
  # Which of the programs that can be removed are installed
  # (sona-programs.nix): all of them, unless their person removed one.
  have = id: config.sona.programs.${id}.enable;
  # VMware is both a program and a service (the Services list).
  vmwareOn = on.vmware && have "vmware";

  # Start at the text console instead of the login screen: only for
  # someone who chose that (sona.textConsoleLogin, login-screen.nix) and
  # doesn't log in automatically.
  textLogin = config.sona.textConsoleLogin && !config.services.displayManager.autoLogin.enable;

  # The packages NixOS doesn't have, built from the recipe files next to
  # this one, and the Wine Sona uses.
  wine = pkgs.wineWow64Packages.unstable;
  # Wine's Mono (its stand-in for Microsoft .NET) and Gecko (its web
  # engine), in the versions this Wine asks for. Without them Wine opens
  # an "install Mono" window in every new Windows folder, and Sona
  # Manager's game setup waited behind it until it gave up. The files and
  # their versions come from NixOS's own Wine recipe, so they follow every
  # Wine update by themselves.
  wineSources = (import "${pkgs.path}/pkgs/applications/emulators/wine/sources.nix" {
    inherit pkgs;
  }).unstable;
  wine-addons =
    assert lib.assertMsg (wineSources.version == wine.version)
      "Wine ${wine.version} and its Mono and Gecko recipe (${wineSources.version}) differ.";
    pkgs.linkFarm "sona-wine-addons" (map (f: {
      name = "${f.dir}/${baseNameOf f.file.url}";
      path = f.file;
    }) [
      { dir = "mono"; file = wineSources.mono; }
      { dir = "gecko"; file = wineSources.gecko32; }
      { dir = "gecko"; file = wineSources.gecko64; }
    ]);
  virtual-cables = pkgs.callPackage ./virtual-cables.nix { };
  teamtalk = pkgs.callPackage ./teamtalk.nix { };
  rsgames = pkgs.callPackage ./rsgames.nix { };
  coderabbit = pkgs.callPackage ./coderabbit/package.nix { };
  barnard = pkgs.callPackage ./barnard.nix { };
  fenrir = pkgs.callPackage ./fenrir.nix { };

  # start-sona: start the desktop after logging in at a text console. It
  # runs the same session setup the login screen runs, then the Sona
  # desktop (sona-desktop.nix).
  # The keyboard descriptions the desktop uses (xkeyboard-config), with one
  # change: Shift+F10 gives the Menu key (the applications key). GTK
  # programs open the context menu on Shift+F10 themselves, but Qt programs
  # such as TeamTalk only do it for the Menu key, which many laptop
  # keyboards don't have. Plain F10, and Shift+F10 with Control or Alt, are
  # as before.
  sonaXkb = pkgs.runCommand "sona-xkb" { } ''
    cp -rL ${pkgs.xkeyboard-config}/share/X11/xkb $out
    chmod -R u+w $out

    # A key type like CTRL+ALT (which F10 has, for Control+Alt+F10), but
    # with Shift alone picking the second symbol and being used up by it,
    # so programs see Menu and not Shift+Menu.
    cat > type <<'EOF'
        type "SONA_SHIFT_F10_MENU" {
    	modifiers = Shift + LevelThree + Control + Alt;
    	map[None] = Level1;
    	map[Shift] = Level2;
    	map[LevelThree] = Level3;
    	map[LevelThree+Shift] = Level4;
    	preserve[LevelThree+Shift] = Shift;
    	map[Control] = Level1;
    	preserve[Control] = Control;
    	map[Control+Shift] = Level1;
    	preserve[Control+Shift] = Control+Shift;
    	map[Control+LevelThree] = Level3;
    	preserve[Control+LevelThree] = Control;
    	map[Control+LevelThree+Shift] = Level4;
    	preserve[Control+LevelThree+Shift] = Control+Shift;
    	map[Alt] = Level1;
    	map[Alt+Shift] = Level1;
    	preserve[Alt+Shift] = Shift;
    	map[Alt+LevelThree] = Level3;
    	map[Alt+LevelThree+Shift] = Level4;
    	preserve[Alt+LevelThree+Shift] = Shift;
    	map[Control+Alt] = Level5;
    	map[Control+Alt+Shift] = Level1;
    	preserve[Control+Alt+Shift] = Control+Shift;
    	map[Control+Alt+LevelThree] = Level3;
    	preserve[Control+Alt+LevelThree] = Control;
    	map[Control+Alt+LevelThree+Shift] = Level4;
    	preserve[Control+Alt+LevelThree+Shift] = Control+Shift;
    	level_name[Level1] = "Base";
    	level_name[Level2] = "Shift";
    	level_name[Level3] = "AltGr";
    	level_name[Level4] = "Shift AltGr";
    	level_name[Level5] = "Ctrl+Alt";
        };

    EOF
    grep -q '^    type "CTRL+ALT" {' $out/types/pc
    sed -i '/^    type "CTRL+ALT" {/{
      e cat type
    }' $out/types/pc

    grep -q 'key <FK10>.*XF86_Switch_VT_10' $out/symbols/srvr_ctrl
    sed -i 's|^\( *\)key <FK10>.*XF86_Switch_VT_10.*$|\1key <FK10>	{ type[group1] = "SONA_SHIFT_F10_MENU", [ F10, Menu, F10, F10, XF86_Switch_VT_10 ] };|' $out/symbols/srvr_ctrl
    grep -q 'SONA_SHIFT_F10_MENU' $out/symbols/srvr_ctrl
    grep -q 'SONA_SHIFT_F10_MENU' $out/types/pc
  '';

  # VMware's guest tools discs (the list; see vmware-tools.nix), and every
  # file name among them, including the signature kept beside a disc.
  vmwareTools = import ./vmware-tools.nix;
  vmwareToolsNames = lib.concatMap (d: [ d.name ] ++ map (e: e.name) (d.extra or [ ])) vmwareTools;

  sonaXinitrc = pkgs.writeShellScript "sona-xinitrc" ''
    export XDG_SESSION_TYPE=x11
    # Tells sona-session that start-sona started it, so that "log out and
    # straight back in" asks start-sona to start the desktop again.
    export SONA_STARTX=1
    exec ${config.services.displayManager.sessionData.wrapper} ${config.sona.sessionStart}
  '';
  # Is a keyboard plugged in that Fenrir can use? Fenrir stops with an error
  # when it finds none, so its service asks this first. It is the same test
  # Fenrir makes: a device with the A, Z and Enter keys, or the number pad's
  # 7, 5 and 1. The kernel lists each device's keys in
  # /sys/class/input/event*/device/capabilities/key, as hexadecimal words,
  # the last word being keys 0 to 63 and the one before it keys 64 to 127.
  fenrirKeyboardThere = pkgs.writeShellScript "fenrir-keyboard-there" ''
    for d in /sys/class/input/event*/device; do
      read -r name < "$d/name" 2>/dev/null || continue
      case "$name" in "fenrir "*|fenrir-uinput) continue ;; esac   # Fenrir's own
      read -r -a w < "$d/capabilities/key" 2>/dev/null || continue
      n=''${#w[@]}
      [ "$n" -ge 1 ] || continue
      lo=$((16#''${w[n-1]}))
      hi=0
      [ "$n" -ge 2 ] && hi=$((16#''${w[n-2]}))
      has() {
        if [ "$1" -lt 64 ]; then [ $(( (lo >> $1) & 1 )) -eq 1 ]
        else [ $(( (hi >> ($1 - 64)) & 1 )) -eq 1 ]; fi
      }
      # A=30, Z=44, Enter=28; number pad 7=71, 5=76, 1=79.
      if { has 30 && has 44 && has 28; } || { has 71 && has 76 && has 79; }; then
        exit 0
      fi
    done
    echo "No keyboard is plugged in, so Fenrir is waiting. It starts when one is."
    exit 1
  '';

  start-sona = pkgs.writeShellScriptBin "start-sona" ''
    case "$(tty 2>/dev/null)" in
      /dev/tty[0-9]*) ;;
      *) echo "start-sona starts the desktop from a text console. This is not a text console."
         exit 1 ;;
    esac
    if [ -n "$DISPLAY" ] || ${pkgs.procps}/bin/pgrep -u "$(id -u)" -f 'bin/[.]?sona-session' >/dev/null; then
      echo "Your desktop is already running."
      exit 1
    fi
    if ! command -v startx >/dev/null; then
      # LightDM starts the desktop on this computer (login-screen.nix).
      # When it is on the screen already, say where; never start it again
      # under someone else's desktop.
      if systemctl --quiet is-active display-manager.service; then
        echo "The Sona login screen is already running. Press Control+Alt+F1 to go to it."
        exit 0
      fi
      if [ "$(cat /etc/sona/login 2>/dev/null)" = automatic ]; then
        echo "Starting the Sona desktop. You are logged in automatically, and this text screen closes."
      else
        echo "Starting the Sona login screen. It talks, and this text screen closes."
      fi
      if systemctl --no-ask-password restart display-manager.service; then
        exit 0
      fi
      echo "The desktop could not be started from here. Restart the computer with:"
      echo "systemctl reboot"
      exit 1
    fi
    log="''${XDG_STATE_HOME:-$HOME/.local/state}/sona"
    mkdir -p "$log"
    # sona-session leaves this behind when it logs out to be started again
    # (after an update, from Sona Manager): then the desktop starts again
    # here instead of leaving the person at the console.
    again="$log/relogin"
    while :; do
      rm -f "$again"
      echo "Starting the Sona desktop."
      began=$(date +%s)
      startx ${sonaXinitrc} -- -keeptty "vt$XDG_VTNR" -xkbdir ${sonaXkb} > "$log/start-sona.log" 2>&1
      [ -e "$again" ] && [ $(( $(date +%s) - began )) -ge 15 ] || break
    done
    rm -f "$again"
    if [ $(( $(date +%s) - began )) -lt 15 ]; then
      echo "The desktop did not start. The reason is at the end of the file"
      echo "$log/start-sona.log"
    else
      echo "The desktop has closed. Type start-sona to start it again, or exit to log out."
    fi
  '';
  # Sona Bluetooth Pairing, by Carol Weeks (bt-pair.nix); its source is the
  # flake's sona-bt-pair input.
  sona-bt-pair-app = pkgs.callPackage ./bt-pair.nix { src = sona-bt-pair; };
  # Postroom, the email program; its source is the flake's postroom input.
  postroom-mail = pkgs.callPackage ./postroom.nix { src = postroom; };
  # Sona Media Center (once Sona Radio): radio, podcasts, music,
  # audiobooks and CDs. Its code lives in Sona, in the sona-media-center
  # folder; package.nix there says how it is built.
  sona-media-center-app = pkgs.callPackage ./sona-media-center/package.nix { };
  audiovault-desktop = pkgs.callPackage ./audiovault-desktop/package.nix { };
  # The TeamTalk bot that Media Center's TeamTalk Bot page runs: StreamerBot
  # (by kcrpine), made to run on a Sona computer (the teamtalk-bot folder),
  # with BearWare's TeamTalk SDK, which each computer fetches from
  # bearware.dk itself (teamtalk-sdk.nix). Media Center finds it on the
  # PATH, so Media Center itself stays in the ready-built store and these
  # never are.
  teamtalk-sdk = pkgs.callPackage ./teamtalk-sdk.nix { };
  sona-teamtalk-bot = pkgs.callPackage ./teamtalk-bot/package.nix { inherit teamtalk-sdk; };
  # Talking Maps: weather, maps, places nearby, directions and alerts. Its
  # code lives in Sona, in the talking-maps folder; package.nix there says
  # how it is built.
  talking-maps-app = pkgs.callPackage ./talking-maps/package.nix { };
  # Sona Jukebox: a listening room shared by the computers in a home. Its
  # code is in the sona-jukebox folder.
  sona-jukebox-app = pkgs.callPackage ./sona-jukebox/package.nix { };
  # Sona Studio: make songs from loops, by ear and with the keyboard (an
  # early first version). Its code is in the sona-studio folder.
  sona-studio-app = pkgs.callPackage ./sona-studio/package.nix { };
  # Carol's programs (the carol folder): LifePulse Atlas, a life simulation
  # game; Story Shelf, to write, read aloud and publish stories; and Purple
  # Desserts, three games in one window.
  lifepulse-atlas-game = pkgs.callPackage ./carol/lifepulse-atlas/package.nix { };
  storyshelf-app = pkgs.callPackage ./carol/storyshelf/package.nix { };
  purple-desserts-game = pkgs.callPackage ./carol/purple-desserts/package.nix { };
  alt-f4-closer-app = pkgs.callPackage ./alt-f4-closer/package.nix { };

  # GitHub Notifier (github.com/chasecichorz/github-notifier), a helper
  # that runs in the background from login. For someone signed in to
  # GitHub (gh auth login) it opens a window, which the screen reader
  # reads, when anything happens in their repositories. For everyone else
  # it does nothing. It has no menu entry: the github-notifier command
  # opens its window. To bring a new version into Sona:
  #     nix flake update github-notifier
  github-notifier-app = (pkgs.callPackage "${github-notifier}/package.nix" { }).overrideAttrs (old: {
    postFixup = (old.postFixup or "") + ''
      rm -f $out/share/applications/github-notifier.desktop
      # Listed in Sona Manager's Startup Programs, so it can be switched off.
      sed -i -e '/^NoDisplay=/d' -e '$ a Comment=Tells you what happens in your GitHub repositories, once you are signed in with gh' \
        $out/etc/xdg/autostart/github-notifier.desktop
    '';
  });
  # Josh's audio games, from their own GitHub. To bring new versions in:
  #     nix flake update open-world road-ready
  open-world-game =
    if builtins.pathExists "${open-world}/package.nix"
    then pkgs.callPackage "${open-world}/package.nix" { }
    else import "${open-world}/default.nix" { inherit pkgs; };
  road-ready-game = pkgs.callPackage "${road-ready}/sona/package.nix" { };
  # Chase's audio space combat game, from its own GitHub:
  #     nix flake update space-battles
  space-battles-game = pkgs.callPackage "${space-battles}/sona/package.nix" { };
  # OpenEVV for Speech Dispatcher, from the same OpenEVV source Linda uses.
  openevv-speechd = pkgs.callPackage ./openevv-speechd.nix { src = linda.inputs.openevv; };
  # RHVoice with English only: its 8 English voices (Alan, BDL, CLB, Dasha,
  # Evgeniy, KSP, Lyubov, SLT) instead of every language, which is about
  # 1 GB. To add a language later, keep its folder here too.
  rhvoice-english = pkgs.rhvoice.overrideAttrs (old: {
    postFixup = (old.postFixup or "") + ''
      cd $out/share/RHVoice
      for d in languages/*; do
        [ "$(basename "$d")" = English ] || rm -rf "$d"
      done
      for v in voices/*; do
        grep -q -i -E '^[[:space:]]*language[[:space:]]*=[[:space:]]*English' "$v/voice.info" || rm -rf "$v"
      done
    '';
  });
  sona-dictate = pkgs.callPackage ./dictate.nix { };
  sona-reader = pkgs.callPackage ./reader.nix { withOrca = have "orca"; };
  sona-assist = pkgs.callPackage ./assist.nix { };
  # Runs a Windows program with Wine when it's opened in the file manager.
  # Wine's own entry misses the type file managers give .exe files
  # (application/x-msdownload), so .exe files opened in the archive manager.
  windows-program-types = [
    "application/x-msdownload" "application/x-ms-dos-executable"
    "application/vnd.microsoft.portable-executable" "application/x-msi"
    "application/x-ms-shortcut" "application/x-bat"
  ];
  wine-open = pkgs.makeDesktopItem {
    name = "sona-wine";
    desktopName = "Wine (Windows program)";
    comment = "Run a Windows program; Linda reads it";
    exec = "wine start /unix %f";
    icon = "wine";
    noDisplay = true;
    mimeTypes = windows-program-types;
  };
in
{
  # Sona Manager (sona-tools.nix).
  imports = [ ./sona-tools.nix ./sona-desktop.nix ./login-screen.nix ./ready-built.nix ./braille.nix ./codex-access/module.nix ./kids.nix ./sona-programs.nix ];

  sona.codexAccess.enable = lib.mkDefault (have "codex");

  # ===== Network, time and language =====

  # NetworkManager: Sona Manager's Network category, and nmcli.
  networking.networkmanager.enable = true;

  # Sona Jukebox: other computers at home find a room (47830 and 47832),
  # join it (47830) and fetch its songs and sounds (47831). Nothing
  # listens on these until someone hosts a room, and joining needs the
  # room's code.
  # Closed when Sona Jukebox was removed (sona-programs.nix).
  networking.firewall.allowedTCPPorts = lib.mkIf (have "jukebox") [ 47830 47831 ];
  networking.firewall.allowedUDPPorts = lib.mkIf (have "jukebox") [ 47830 47832 ];

  # The Wi-Fi country, from the time zone (America/Chicago is the US), set
  # at startup. Without it Wi-Fi starts out in a careful worldwide mode
  # where 6 GHz networks can't be found, and only learns the country from
  # a router after connecting, then forgets it on every disconnect. So a
  # computer set to use 6 GHz (sona-wifi band 6) could start with no
  # Wi-Fi.
  hardware.wirelessRegulatoryDatabase = true;
  # Not on the install disc: its time zone is always the built-in one
  # (US Central), wherever it is started, and the wrong country's rules
  # can hide networks. An installed computer has the time zone its owner
  # chose.
  systemd.services.sona-wifi-country = lib.mkIf (config.sona.flake != "") {
    description = "Set the Wi-Fi country from the time zone";
    wantedBy = [ "multi-user.target" ];
    before = [ "NetworkManager.service" ];
    after = [ "systemd-modules-load.service" ];
    path = [ pkgs.iw pkgs.kmod pkgs.coreutils pkgs.gawk ];
    serviceConfig.Type = "oneshot";
    # Never hold up the network for long if a Wi-Fi driver hangs.
    serviceConfig.TimeoutStartSec = 10;
    script = ''
      zone=$(readlink -f /etc/localtime)
      zone=''${zone#*/zoneinfo/}
      country=$(awk -F'\t' -v z="$zone" '$3 == z { print $1; exit }' \
        ${pkgs.tzdata}/share/zoneinfo/zone.tab)
      if [ -n "$country" ]; then
        modprobe cfg80211 || true
        iw reg set "$country" || true
        echo "Wi-Fi country: $country (time zone $zone)"
      fi
    '';
  };

  # iPhone and iPad: internet through the phone's Personal Hotspot over a
  # USB cable, and access to the phone's files. usbmuxd pairs with the
  # phone (the phone asks "Trust this computer?"); after that the phone
  # shows up in NetworkManager as a wired connection.
  services.usbmuxd.enable = have "iphone";

  # These four are defaults: the installer replaces them with your choices.
  time.timeZone = lib.mkDefault "America/Chicago";
  i18n.defaultLocale = lib.mkDefault "en_US.UTF-8";
  console.keyMap = lib.mkDefault "us";

  # ===== The desktop =====

  # The Sona desktop itself is in sona-desktop.nix.
  # The terminal is Terminator. Linda reads it well (it is a VTE terminal),
  # and it can split one window into several terminals. Control+Alt+T
  # opens it (sona-desktop.nix).
  # Programs that need a terminal (Terminal=true in their menu entry) open
  # in Terminator too.
  xdg.terminal-exec = {
    enable = true;
    settings.default = [ "terminator.desktop" ];
  };
  # LightDM starts the desktop. Each computer turns on automatic login for
  # its own user, so you go straight to the desktop. Its login screen is
  # Sona's own, which talks (login-screen.nix): with automatic login off,
  # after a log out, and for anyone else who uses the computer.
  services.xserver.displayManager.lightdm.enable = !textLogin;
  # "Log out and straight back in" (sona-session relogin, after an update)
  # with automatic login on starts LightDM again, which logs in by itself
  # as when the computer starts, and so does start-sona at a text console.
  # This lets the person who logs in automatically do that without a
  # password, and nobody else.
  security.polkit.extraConfig =
    let user = config.services.displayManager.autoLogin.user; in
    lib.mkIf (!textLogin && user != null) ''
      polkit.addRule(function(action, subject) {
        if (action.id == "org.freedesktop.systemd1.manage-units" &&
            action.lookup("unit") == "display-manager.service" &&
            action.lookup("verb") == "restart" &&
            subject.user == "${user}" && subject.local && subject.active) {
          return polkit.Result.YES;
        }
      });
    '';

  # ===== Logging in at the text console =====

  # For whoever chose it (sona.textConsoleLogin, login-screen.nix), with
  # automatic login off, the computer starts at the text console, where
  # Fenrir reads the login. After logging in, "start-sona" starts the
  # desktop. (Before Sona's login screen talked, this was what automatic
  # login off meant.) The text consoles on Control+Alt+F2 to F6 are there
  # in every case.
  services.xserver.displayManager.startx.enable = textLogin;
  # Changing between the login screen and the text console in a running
  # system would take the login screen away, or bring it back, under the
  # desktop someone is working in and end it. So Sona Manager makes that
  # change for the next start instead of right away ("rebuild" in
  # sona-tools/sona). If you change sona.textConsoleLogin by hand, use
  # "nixos-rebuild boot" and restart.
  # Said by Fenrir above the place to type the user name.
  services.getty.helpLine = ''
    Welcome to Sona. Type your user name and press Enter, then type your
    password and press Enter. The password is not read out.
  '';
  # Said after logging in at a text console.
  environment.loginShellInit = ''
    case "$(tty 2>/dev/null)" in
      /dev/tty[0-9]*)
        if [ -z "$DISPLAY" ]; then
          echo "To start the Sona desktop, type start-sona and press Enter."
        fi ;;
    esac
  '';
  # Fenrir speaks through the first user's sound server (see Fenrir below).
  # "linger" starts that sound server when the computer starts, so there is
  # speech before anyone has logged in.
  # (It is set next to the scanner groups further down: users.users.NAME.linger.)
  # US keyboard layout in the desktop.
  services.xserver.xkb.layout = lib.mkDefault "us";
  # Shift+F10 opens the context menu in every program (see sonaXkb above).
  services.xserver.xkb.dir = lib.mkDefault "${sonaXkb}";
  environment.sessionVariables.XKB_CONFIG_ROOT = lib.mkDefault "${sonaXkb}";

  # ===== Screen reader and speech =====

  # The accessibility bus, which lets screen readers read programs. Linda's
  # instructions say it must be on.
  services.gnome.at-spi2-core.enable = true;

  # Start the screen reader every time you log in. This makes a startup
  # entry for it, which sona-session starts before the others.
  # sona-reader (reader.nix) starts Linda, unless the person logging in
  # chose Orca, and falls back to Linda if Orca doesn't come up.
  environment.etc."xdg/autostart/linda.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Screen reader
    Comment=Start the screen reader at login (Linda, unless you chose another)
    Exec=sona-reader start
    NoDisplay=true
  '';

  # Linda is the screen reader everyone starts with. Orca is installed
  # too, for people who choose it (Sona Manager's Speech category, or
  # Control+Alt+Shift+S to switch at once); it never starts by itself
  # (home.nix), only through sona-reader. (Orca was taken out on
  # December 6, 2026, and came back as a choice on December 8.)

  # speech-dispatcher, the speech service other programs talk through:
  # Fenrir on the text consoles, RS Games, TeamTalk's announcements, spd-say.
  # Linda has OpenEVV built in and doesn't need this.
  services.speechd.enable = true;
  # Its voice is OpenEVV (Eloquence), the same voice as Linda. RHVoice (8
  # English voices) and eSpeak NG are there too, for programs that let you
  # pick a voice. Only these three are loaded, so speech-dispatcher can never
  # fall back to the Pico voice, which is hard to understand.
  services.speechd.config =
    builtins.readFile "${config.services.speechd.package}/etc/speech-dispatcher/speechd.conf"
    + ''
      AddModule "openevv" "${openevv-speechd}/libexec/speech-dispatcher-modules/sd_openevv" "openevv.conf"
      AddModule "rhvoice" "${rhvoice-english}/libexec/speech-dispatcher-modules/sd_rhvoice" "rhvoice.conf"
      AddModule "espeak-ng" "sd_espeak-ng" "espeak-ng.conf"
      DefaultModule openevv
      DefaultLanguage "en"
      DefaultRate 50
    '';
  services.speechd.modules.openevv =
    builtins.readFile "${openevv-speechd}/etc/speech-dispatcher/modules/openevv.conf";
  services.speechd.modules.rhvoice = "";
  services.speechd.modules.espeak-ng =
    builtins.readFile "${config.services.speechd.package}/etc/speech-dispatcher/modules/espeak-ng.conf";

  # One MBROLA voice per language instead of all of them (about 680 MB
  # less), the same as NixOS's installer ISO does. Sona's voices are
  # OpenEVV, RHVoice and eSpeak NG; MBROLA is only an eSpeak NG extra.
  # Matching the ISO also means installing copies speech-dispatcher, eSpeak
  # NG, TeamTalk and RS Games from the ISO instead of downloading them.
  nixpkgs.overlays = [
    (_: prev: {
      mbrola-voices = prev.mbrola-voices.override { languages = [ "*1" ]; };
    })
    # Google Chrome (Popular Software in Sona Manager) only shows Linda its
    # web pages when it is told a screen reader is there, and it doesn't
    # notice Linda by itself, so pages read as nothing. This starts it with
    # its accessibility always on, however it is opened.
    (_: prev: {
      google-chrome = prev.google-chrome.override {
        commandLineArgs = "--force-renderer-accessibility";
      };
    })
    # Sona's own programs that are not installed by default. Sona Manager
    # adds them by these names (Popular Software, or "sona add NAME"); the
    # names are also in SONA_PROGRAMS in sona-tools/sona.
    (final: _: {
      sona-station = final.callPackage ./station.nix { src = station; };
      sona-sonobus = final.callPackage ./sonobus.nix { src = sonobus; };
      # Windows plugins for Sona Studio (yabridge and the Wine it needs,
      # about 1.9 GB: never on the install disc).
      sona-studio-windows-plugins = final.callPackage ./sona-studio/windows-plugins.nix { };
    })
    # More effects for Sona Studio, one pack at a time (none on the install
    # disc): sona-studio-effects-lsp, -calf, -x42, -airwindows, -chow, -zam
    # and -guitar (sona-studio/effect-packs.nix).
    # (The names are written out: an overlay's names must not depend on
    # what it makes.)
    (final: _:
      let packs = final.callPackage ./sona-studio/effect-packs.nix { }; in
      lib.genAttrs' [ "lsp" "calf" "x42" "airwindows" "chow" "zam" "guitar" ]
        (id: lib.nameValuePair "sona-studio-effects-${id}" packs.${id}))
    # More instruments for Sona Studio, the same way (none on the install
    # disc): sona-studio-instruments-obxd-tal, -string-machine, -helm,
    # -jc303, -synthv1, -gm-fluidr3 and -gm-musescore
    # (sona-studio/instrument-packs.nix).
    (final: _:
      let packs = final.callPackage ./sona-studio/instrument-packs.nix { }; in
      lib.genAttrs' [ "obxd-tal" "string-machine" "helm" "jc303" "synthv1" "gm-fluidr3" "gm-musescore" ]
        (id: lib.nameValuePair "sona-studio-instruments-${id}" packs.${id}))
  ];

  # ===== Fenrir, the screen reader for the text consoles =====

  # Linda reads the desktop. Fenrir reads the text consoles (Control+Alt+F2
  # to F6; F1 is the desktop), so there is still speech if the desktop
  # doesn't start. It lets go
  # of the keyboard by itself whenever the desktop is on the screen, so it
  # never gets in Linda's way. Sona Manager's Services list can switch it off.
  #
  # Fenrir needs a keyboard and stops with an error without one. So with no
  # keyboard plugged in (a wireless one whose receiver is out, say) it is
  # not started at all, instead of failing and being started again every
  # few seconds for as long as the computer is on. The udev rule below
  # starts it when a keyboard is plugged in.
  systemd.services.fenrir = lib.mkIf on.fenrir {
    description = "Fenrir, the console screen reader";
    wantedBy = [ "multi-user.target" ];
    after = [ "systemd-udev-settle.service" "systemd-vconsole-setup.service" "sound.target" ]
      ++ lib.optional textLogin "user@1000.service";
    wants = lib.optional textLogin "user@1000.service";
    # Fenrir runs as root, and so does the speech-dispatcher it starts for
    # its voice. Root has no sound server of its own, so both use the first
    # user's (uid 1000, the account the installer makes), which is running
    # because Sona logs in by itself, or, with automatic login off, because
    # of "linger" above.
    environment.PULSE_SERVER = "unix:/run/user/1000/pulse/native";
    path = [ pkgs.speechd ];
    serviceConfig = {
      # The OpenEVV voice, like Linda.
      ExecCondition = fenrirKeyboardThere;
      ExecStart = "${fenrir}/bin/fenrir -f -speech-module openevv";
      Restart = "on-failure";
      RestartSec = 3;
      StateDirectory = "fenrir";   # /var/lib/fenrir, its clipboard
    };
  };
  # Fenrir's settings, keyboard layouts and punctuation, copied the first time
  # so they can be changed afterwards.
  system.activationScripts.fenrirSettings = lib.mkIf on.fenrir ''
    if [ ! -e /etc/fenrirscreenreader ]; then
      cp -r ${fenrir}/etc/fenrirscreenreader /etc/fenrirscreenreader
      chmod -R u+w /etc/fenrirscreenreader
    fi
  '';
  # A keyboard was plugged in: start Fenrir, if it isn't running already.
  services.udev.extraRules = lib.mkIf on.fenrir ''
    ACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_KEYBOARD}=="1", ATTRS{name}!="fenrir*", TAG+="systemd", ENV{SYSTEMD_WANTS}+="fenrir.service"
  '';
  # Fenrir sends keys back through uinput.
  hardware.uinput.enable = lib.mkIf on.fenrir true;

  # BRLTTY, for braille displays: USB ones start it when plugged in,
  # Bluetooth ones are chosen in Sona Manager, Braille display. The rest
  # is in braille.nix.
  services.brltty.enable = on.braille;

  # ===== Sound =====

  # PipeWire, the sound system. Virtual Cables runs on it.
  services.pipewire = {
    enable = true;
    alsa.enable = true;
    # 32-bit sound, for Wine and Steam.
    alsa.support32Bit = have "wine" || have "steam";
    # Lets PulseAudio programs (TeamTalk, pactl, pavucontrol) use PipeWire.
    pulse.enable = true;
  };
  # Lets PipeWire run at high priority, so sound doesn't crackle.
  security.rtkit.enable = true;

  # ntsync: the kernel's help for Windows programs in Wine. Wine uses it by
  # itself when /dev/ntsync is there, so games and other Windows programs
  # wait for each other faster and stutter less. Without Wine it does
  # nothing.
  boot.kernelModules = [ "ntsync" ];

  # ===== Graphics =====

  # Graphics support, plus 32-bit graphics for Wine and Steam.
  hardware.graphics.enable = true;
  hardware.graphics.enable32Bit = have "wine" || have "steam";

  # NVIDIA's driver refuses to start the desktop when it finds no monitor:
  # none plugged in, one that is switched off, or one behind a switch box.
  # Many blind people run a computer with no monitor at all. For them that
  # meant no desktop, so no screen reader either: a computer that started
  # up silent, with nothing to say why. This tells the driver to start
  # anyway. The live ISO always had it (iso.nix), so Sona talked from the
  # USB stick and then went silent once it was installed. It applies
  # wherever NVIDIA's driver is used: set up by the installer, by Sona
  # Manager's Hardware category, or by hand.
  services.xserver.screenSection = lib.mkIf (lib.elem "nvidia" config.services.xserver.videoDrivers) ''
    Option "AllowEmptyInitialConfiguration"
  '';

  # ===== Everyday services =====

  # What Enter on a file in the file manager opens it with, for an account
  # that hasn't chosen for itself. People can still pick another program
  # in Default Programs or the file manager's Open With; their choice wins.
  #
  # A Windows program (.exe, .msi, .bat, shortcuts) runs with Wine.
  xdg.mime.defaultApplications = lib.optionalAttrs (have "wine") (lib.genAttrs windows-program-types (t: "sona-wine.desktop"))
    # Text files, scripts and program source open in Xed, the plain text
    # editor. Left to itself the desktop picked gVim, the first program in
    # its list that says it reads text, which is no editor to land in by
    # accident. A script opens to be read, not run.
    // lib.genAttrs [
      "text/plain" "text/english" "application/x-shellscript" "text/x-c" "text/x-c++"
      "text/x-c++hdr" "text/x-c++src" "text/x-chdr" "text/x-csrc" "text/x-java"
      "text/x-makefile" "text/x-moc" "text/x-pascal" "text/x-tcl" "text/x-tex"
      "text/x-python" "text/x-log" "text/markdown" "text/csv" "application/json"
    ] (t: "xed.desktop")
    # Pictures open in the picture viewer, not the web browser.
    // lib.genAttrs [
      "image/jpeg" "image/png" "image/gif" "image/webp" "image/bmp" "image/tiff"
      "image/svg+xml"
    ] (t: "xviewer.desktop")
    # Music and video open in VLC, and stay with it if another program that
    # plays them is installed later.
    // lib.optionalAttrs (have "vlc") (lib.genAttrs [
      "audio/mpeg" "audio/mp4" "audio/aac" "audio/flac" "audio/x-flac" "audio/ogg"
      "audio/x-vorbis+ogg" "audio/opus" "audio/x-opus+ogg" "audio/x-wav" "audio/wav"
      "audio/x-ms-wma" "audio/x-m4a" "audio/x-aiff" "audio/x-mpegurl" "audio/x-scpls"
      "video/mp4" "video/mpeg" "video/x-matroska" "video/webm" "video/quicktime"
      "video/x-msvideo" "video/x-ms-wmv" "video/x-flv" "video/ogg" "video/mp2t"
      "video/3gpp"
    ] (t: "vlc.desktop"))
    // {
    # PDFs open in Xreader, the document viewer, and folders in Thunar, the
    # file manager.
    "application/pdf" = "xreader.desktop";
    "inode/directory" = "thunar.desktop";
  } // lib.optionalAttrs (have "postroom") {
    # Postroom is the email program: Control+Alt+E and mail links open it.
    # People can pick Evolution or Thunderbird in Default Programs instead.
    "x-scheme-handler/mailto" = "io.github.postroom.Postroom.desktop";
  };

  # AppImages (single-file programs from websites) run when opened, like on
  # other Linux systems. Sona Manager's Advanced Software category has
  # "Run an AppImage" too.
  programs.appimage = {
    enable = have "appimage";
    binfmt = true;
  };

  # Power modes (Power saver, Balanced, Performance), the standard Linux
  # service that GNOME and KDE use too. Sona Manager's Power category
  # switches between them.
  services.power-profiles-daemon.enable = true;

  # Bluetooth. Blueman runs in the background (its tray icon, sound
  # devices, sending files). Pairing questions are asked by Carol Weeks's
  # Sona Bluetooth Pairing (bt-pair.nix) instead of Blueman's pop-ups,
  # which a screen reader often can't reach: it says the device's name and
  # code aloud and asks in an ordinary window, Enter for yes and Escape for
  # no. It starts at login; home.nix switches Blueman's own pairing
  # questions (its AuthAgent part) off, so the two don't compete. Sona
  # Manager's Bluetooth page pairs through it, and opens its "Your phone
  # on this computer" (sona-bt-pair --window --phone).
  hardware.bluetooth.enable = on.bluetooth;
  services.blueman.enable = on.bluetooth;
  # When its person removed Sona Bluetooth Pairing (sona-programs.nix),
  # Blueman asks the pairing questions again (home.nix).
  environment.etc."xdg/autostart/sona-bt-pair.desktop" = lib.mkIf (on.bluetooth && have "bluetooth-pairing") {
    text = ''
      [Desktop Entry]
      Type=Application
      Name=Sona Bluetooth Pairing
      Comment=Says a Bluetooth device's pairing code aloud and asks in a window
      Exec=${sona-bt-pair-app}/bin/sona-bt-pair
      NoDisplay=true
    '';
  };

  # Printing, and finding printers on the network by themselves (most new
  # printers work without a driver this way).
  # mkOverride 90: the installer's configuration.nix says
  # services.printing.enable = true too, and without this, switching
  # Printing off in Sona Manager made the two disagree and the change fail.
  services.printing.enable = lib.mkOverride 90 on.printing;
  services.avahi = lib.mkIf on.printing {
    enable = true;
    nssmdns4 = true;
    openFirewall = true;
  };

  # Scanners, including network scanners that need no driver.
  hardware.sane = lib.mkIf on.scanning {
    enable = true;
    extraBackends = [ pkgs.sane-airscan ];
  };
  # (Nothing is set here when nobody logs in automatically, so that
  # clearing the automatic login doesn't stop the system building.)
  users.users = let user = config.services.displayManager.autoLogin.user; in
    lib.optionalAttrs (user != null) {
      ${user} = {
        extraGroups = lib.mkIf on.scanning [ "scanner" "lp" ];
        # For speech before anyone has logged in: the login screen's voice
        # (login-screen.nix) and Fenrir's on the text consoles both use this
        # person's sound server, which would otherwise only run while they
        # are logged in. With automatic login too: after a log out, the
        # login screen still needs it.
        linger = true;
      };
    }
    # The "sshd" system account, for Sona Assist's own login service when
    # SSH is switched off (see "SSH" further down).
    // lib.optionalAttrs (!on.ssh) {
      sshd = {
        isSystemUser = true;
        group = "sshd";
        description = "SSH privilege separation, for Sona Assist";
      };
    };

  # Evolution, for email, contacts and calendar. Turning it on this way
  # also starts the background services it needs.
  programs.evolution.enable = have "evolution";

  # Fingerprint readers: once you set up your finger (Sona Manager, Set Up
  # Fingerprint, or "sona fingerprint"), it works instead of typing your
  # password for sudo and password windows. Harmless without a reader.
  services.fprintd.enable = on.fingerprint;

  # Compressed swap in memory.
  zramSwap.enable = true;

  # Lets programs downloaded from the internet, which expect a normal Linux
  # system, run on NixOS anyway.
  programs.nix-ld.enable = true;

  # ===== Wine =====

  # Linda reads Windows programs in Wine by itself (its own Wine bridge,
  # since December 2026), so Wine Access is no longer part of Sona.

  # Programs' helper folders in /run/current-system/sw/libexec. Added for
  # Wine Access once; kept, as other programs' helpers are found there now.
  environment.pathsToLink = [ "/libexec" ];

  # ===== Virtual Cables =====

  # The background services that keep each virtual cable running
  # (virtual-cable@, virtual-cable-listen@ and virtual-cable-feed@).
  systemd.packages = lib.optional (have "virtual-cables") virtual-cables;

  # ===== Programs =====

  # Allow programs that are free to use but not open source, like TeamTalk,
  # Brave, VMware, Steam and Claude Code.
  nixpkgs.config.allowUnfree = true;

  # Sona's own parts that are offered ready-built (ready-built.nix): the
  # ones NixOS's store does not have, that take time to build, and that we
  # may pass on. Left out on purpose: TeamTalk, RS Games and the Windows XP
  # look, which are not ours to hand out. Each computer goes on making
  # those from their makers' own downloads.
  sona.readyBuilt = [
    linda.packages.x86_64-linux.default
    openevv-speechd
    rhvoice-english
    fenrir
    barnard
    virtual-cables
    postroom-mail
    sona-media-center-app
    audiovault-desktop
    talking-maps-app
    sona-jukebox-app
    sona-studio-app
    # (Carol's programs are left out until she has given them a license;
    # see carol/LICENSE-PENDING.txt. They are quick to make on each
    # computer.)
    github-notifier-app
    open-world-game
    road-ready-game
    space-battles-game
    sona-dictate
    sona-reader
    sona-assist
    pkgs.sona-station
    pkgs.sona-sonobus
    sonaXkb
  ];

  environment.systemPackages = [
    # "How Sona works underneath" (HOW-SONA-WORKS.txt), for the curious:
    # /run/current-system/sw/share/doc/sona/how-sona-works.txt
    (pkgs.writeTextDir "share/doc/sona/how-sona-works.txt" (builtins.readFile ./HOW-SONA-WORKS.txt))
    # Linda, from its own flake.
    linda.packages.x86_64-linux.default
  ]
  # Wine and winetricks.
  ++ lib.optionals (have "wine") [ wine pkgs.winetricks ]
  # Virtual Cables.
  ++ lib.optional (have "virtual-cables") virtual-cables
  # TeamTalk 5, from BearWare's official Linux download (teamtalk.nix).
  ++ lib.optional (have "teamtalk") teamtalk
  # RS Games, accessible online games, from its official Linux build
  # (rsgames.nix).
  ++ lib.optional (have "rs-games") rsgames
  # iPhone and iPad tools: idevicepair (pairing) and ifuse (the phone's
  # files).
  ++ lib.optionals (have "iphone") [ pkgs.libimobiledevice pkgs.ifuse ]
  # Dictation: Alt+Shift+D, talk, Alt+Shift+D again (dictate.nix).
  ++ lib.optional (have "dictation") sona-dictate
  ++ [ sona-reader ]
  ++ lib.optional (have "orca") pkgs.orca
  ++ [
    # Sona Assist: ask a trusted helper to connect and fix this computer,
    # even when the screen reader isn't talking (assist.nix).
    sona-assist
  ]
  # Programs that come with Sona and that their person can remove
  # (sona-programs.nix; Sona Manager, or "sona remove NAME").
  # Sona Media Center: radio, podcasts, music, audiobooks and CDs in one
  # window, laid out like Sona Manager (the sona-media-center folder).
  # Its sona-radio command still works. Its TeamTalk Bot page runs
  # sona-teamtalk-bot (teamtalk-bot/package.nix), which goes with it.
  ++ lib.optionals (have "media-center") [ sona-media-center-app ]
  ++ [ audiovault-desktop ]
  ++ lib.optionals (have "media-center") [ sona-teamtalk-bot ]
  # Talking Maps: weather, maps, nearby places, directions, and alerts for
  # rain, sunny days, severe weather and traffic (the talking-maps folder).
  ++ lib.optional (have "talking-maps") talking-maps-app
  # Sona Jukebox: every computer at home plays the same queue together
  # (the sona-jukebox folder).
  ++ lib.optional (have "jukebox") sona-jukebox-app
  # Sona Studio: copy a loop, go to a bar, paste; songs from loops that
  # follow the song's tempo and key (the sona-studio folder).
  ++ lib.optional (have "sona-studio") sona-studio-app
  # GitHub Notifier, in the background, for people who use GitHub.
  ++ lib.optional (have "github-notifier") github-notifier-app
  # Josh's audio games: Open World and Road Ready (removable).
  ++ lib.optional (have "open-world") open-world-game
  ++ lib.optional (have "road-ready") road-ready-game
  # Chase's audio space combat game, Space Battles.
  ++ lib.optional (have "space-battles") space-battles-game
  # Carol's programs (the carol folder): LifePulse Atlas and Purple Desserts
  # in Games, Story Shelf in Office (removable).
  ++ lib.optional (have "lifepulse-atlas") lifepulse-atlas-game
  ++ lib.optional (have "storyshelf") storyshelf-app
  ++ lib.optional (have "purple-desserts") purple-desserts-game
  ++ lib.optional (have "alt-f4-closer") alt-f4-closer-app
  # Opening a Windows program in the file manager runs it with Wine.
  ++ lib.optional (have "wine") wine-open
  # Cloud storage (Google Drive, OneDrive, Dropbox...) for Sona Manager's
  # Cloud Storage category.
  ++ lib.optional (have "cloud-storage") pkgs.rclone
  # Barnard, a terminal client for Mumble voice chat (barnard.nix).
  ++ lib.optional (have "barnard") barnard
  ++ [
    # Fenrir, the console screen reader (fenrir.nix); it runs as a service
    # set up further up.
    fenrir
    # start-sona: starts the desktop from a text console.
    start-sona
  ]
  # Postroom, the email program made for screen readers (postroom.nix).
  ++ lib.optional (have "postroom") postroom-mail
  ++ lib.optionals (on.bluetooth && have "bluetooth-pairing") [
    # Sona Bluetooth Pairing (see Bluetooth above): sona-bt-pair,
    # sona-bt-pair-now, and its window with "Your phone on this computer".
    sona-bt-pair-app
    # Its window in the Main Menu, opened at "Your phone on this computer".
    (pkgs.makeDesktopItem {
      name = "sona-bt-pair";
      desktopName = "Your Phone on This Computer";
      genericName = "Bluetooth pairing and phone link";
      comment = "Pair a Bluetooth device, or see, hear and control your iPhone or Android phone here";
      exec = "${sona-bt-pair-app}/bin/sona-bt-pair --window --phone";
      icon = "phone";
      categories = [ "Utility" ];
    })
  ]
  # Web browser.
  ++ lib.optional (have "brave") pkgs.brave
  # Thunderbird, another email program (Postroom and Evolution are the
  # others).
  ++ lib.optional (have "thunderbird") pkgs.thunderbird
  # Spotify.
  ++ lib.optional (have "spotify") pkgs.spotify
  # Terminal tools, and Terminator, the terminal itself.
  ++ lib.optional (have "terminal") pkgs.terminator
  ++ lib.optionals (have "developer-tools") [ pkgs.git pkgs.vim ]
  ++ (with pkgs; [
    nano
    wget
    curl
    rsync
    screen
    socat
    w3m
    _7zz
    unzip
    unrar
    cabextract
    # More kinds of archive for the archive manager (Xarchiver), which uses
    # whichever of these it finds: zip makes .zip files (unzip only opens
    # them), and the rest open and make less common kinds.
    zip
    lzip
    lzop
    lz4
    lhasa
    arj
    brotli
    yt-dlp
    sox
    magic-wormhole
    translate-shell
    xdotool
    python3
  ])
  # Sound and media.
  ++ lib.optional (have "vlc") pkgs.vlc
  ++ [ pkgs.pavucontrol ]
  # The on-screen keyboard.
  ++ lib.optional (have "onboard") pkgs.onboard
  # The GitHub command line, and AI coding helpers for the terminal:
  # Claude Code (claude), OpenAI's Codex (codex) and Google's Antigravity
  # (agy). Claude Code and Codex read their replies aloud (sona-tools.nix).
  # Antigravity's graphical editor isn't usable with a screen reader, so
  # it's the terminal version. All three also have windows of Sona's
  # own, the Claude Code Window (sona-claude), the Codex Window
  # (sona-codex) and the Antigravity Window (sona-antigravity), in
  # sona-tools.nix, which run these same claude, codex and agy programs.
  # And CodeRabbit's command line (coderabbit), which reviews changes
  # before they go up and reads CodeRabbit's findings on a pull request
  # (coderabbit/package.nix).
  ++ lib.optionals (have "developer-tools") [ pkgs.gh ]
  ++ lib.optional (have "claude-code") pkgs.claude-code
  ++ lib.optional (have "codex") pkgs.codex
  ++ lib.optional (have "antigravity") pkgs.antigravity-cli
  ++ lib.optionals (have "developer-tools") [ coderabbit ]
  ++ [
    # Headset settings (battery, sidetone).
    pkgs.headsetcontrol
  ]
  # Game tools.
  ++ lib.optionals (have "steam") [ pkgs.mangohud pkgs.umu-launcher ];

  # The Sona README, at /etc/sona/README.txt, and how Sona Assist works,
  # at /etc/sona/sona-assist.txt (the README points there).
  environment.etc."sona/README.txt".source = ./README.txt;
  # The rules every AI helper on a Sona computer follows (Claude Code,
  # Codex, Gemini, Antigravity): how not to break the screen reader, and how
  # to fix it. Claude Code reads /etc/claude-code/CLAUDE.md by itself; for
  # the others, home.nix puts the same text into their own rules files.
  environment.etc."sona/ai-rules.md".source = ./ai-rules/on-a-sona-computer.md;
  environment.etc."claude-code/CLAUDE.md".source = ./ai-rules/on-a-sona-computer.md;
  environment.etc."sona/sona-assist.txt".source = ./assist/README.txt;

  # Turns on flakes, the way this setup is organized.
  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  # ===== More programs and services =====

  # VMware Workstation, with its networking and USB pass-through services.
  virtualisation.vmware.host.enable = vmwareOn;
  # "Install VMware Tools" in a virtual machine's menu needs the guest tools
  # discs in VMware's own folder, where VMware can't download them on NixOS.
  # They are too big to ship (see vmware-tools.nix), so VMware's folder gets
  # a link for each disc into /var/lib/sona/vmware-tools, and Sona Manager's
  # "VMware Guest Tools" category downloads the ones someone asks for there.
  # A disc that hasn't been downloaded is a link to nothing, which VMware
  # takes as "not there", as before.
  virtualisation.vmware.host.package = pkgs.vmware-workstation.overrideAttrs (old: {
    postInstall = (old.postInstall or "") + lib.concatMapStrings (name: ''
      ln -s /var/lib/sona/vmware-tools/${name} $out/lib/vmware/isoimages/${name}
    '') vmwareToolsNames;
  });
  systemd.tmpfiles.rules = lib.mkMerge [
    (lib.mkIf vmwareOn [ "d /var/lib/sona/vmware-tools 0755 root root -" ])
    # Wine looks for its Mono and Gecko installers in /usr/share/wine, so a
    # new Windows folder gets them at once, with no download and no window
    # to answer. One link per folder, so an update replaces both.
    (lib.mkIf (have "wine") [
      "d /usr/share/wine 0755 root root -"
      "L+ /usr/share/wine/mono - - - - ${wine-addons}/mono"
      "L+ /usr/share/wine/gecko - - - - ${wine-addons}/gecko"
    ])
    # The Claude desktop app is no longer part of Sona (December 2026: it
    # was unstable). While it was, Sona made /opt/claude-desktop with two
    # links into the app, because the app wrote that location into its
    # "open at login" entry. Left behind, the links would go on starting
    # the old app at login for a while, until its files were cleaned away,
    # and then lead nowhere. These take away what Sona put there: the two
    # links, and the folder if nothing else is in it. Anything of yours is
    # left alone, the app's own settings in your home folder too. (Tried
    # on a scratch folder: with something else in the folder, the folder
    # and that file stay, and systemd writes one line in its log about
    # it; on a computer that never had the folder nothing happens.)
    [
      "r /opt/claude-desktop/claude-desktop"
      "r /opt/claude-desktop/resources"
      "r /opt/claude-desktop"
    ]
  ];
  # The list of discs for Sona Manager, and the program that makes a disc
  # out of the one that VMware publishes as an installer.
  environment.etc."sona/vmware-tools.json" = lib.mkIf vmwareOn {
    text = builtins.toJSON {
      discs = vmwareTools;
      xorriso = "${pkgs.xorriso}/bin/xorriso";
    };
  };
  # VMware's USB pass-through can't work when Sona itself runs in a virtual
  # machine, and its failing to start made updates there look as if they had
  # failed. In a virtual machine it is skipped instead.
  systemd.services.vmware-usbarbitrator = lib.mkIf vmwareOn {
    unitConfig.ConditionVirtualization = "!vm";
  };

  # A fix for a bug in NixOS 26.11 (found 2026-11-28 while testing this
  # setup). NixOS 26.11 expects every kernel driver to come with a small
  # signature file, but its VMware drivers (vmmon and vmnet) are built
  # without one, so the whole system fails to build. These lines take
  # NixOS's normal set of kernel drivers and add the missing signatures to
  # the VMware ones with kmodigest, the tool NixOS uses for its own drivers.
  # Once NixOS fixes the bug, the .extend part can be deleted.
  #
  # The newest Linux kernel (linuxPackages_latest), not the long-term one:
  # newer kernels support newer hardware (Wi-Fi, Bluetooth, graphics).
  # A computer can go back to the long-term kernel with the Settings tab
  # or "boot.kernelPackages = lib.mkForce pkgs.linuxPackages;".
  boot.kernelPackages = pkgs.linuxPackages_latest.extend (final: prev: {
    vmware = prev.vmware.overrideAttrs (old: {
      nativeBuildInputs = old.nativeBuildInputs ++ [ pkgs.kmodigest ];
      # postFixup runs last, after the drivers are trimmed, so the
      # signatures stay valid.
      postFixup = (old.postFixup or "") + ''
        for module in $out/lib/modules/*/misc/*.ko; do
          kmodigest "$module"
        done
      '';
    });
  });

  # Steam, with the extra parts games need.
  programs.steam.enable = have "steam";
  # GameMode, which speeds the computer up while a game runs.
  programs.gamemode.enable = have "steam";

  # SSH, so you can log in to this computer from another one.
  services.openssh.enable = on.ssh;

  # Sona Assist runs a small login service of its own for the time of a
  # help session, and that service needs the "sshd" system account. With
  # SSH on, NixOS makes the account. With SSH switched off it has to be
  # made here, or nobody who switched SSH off could be helped.
  # (The account itself is with the other accounts, further up.)
  users.groups.sshd = lib.mkIf (!on.ssh) { };

  # Lets headsetcontrol talk to your headset without root.
  services.udev.packages = [ pkgs.headsetcontrol ];

  # Syncthing, which keeps folders in sync with your other devices. It runs
  # as the person who logs in automatically, with its settings in
  # ~/.local/state/syncthing. Open it from the menu (Syncthing Web UI).
  # It needs someone to run as, so it stays off when nobody logs in
  # automatically.
  services.syncthing = let user = config.services.displayManager.autoLogin.user; in lib.mkIf (user != null) {
    enable = on.syncthing;
    inherit user;
    # Lets other devices on your network find and sync with this one.
    openDefaultPorts = true;
    dataDir = "/home/${user}";
    configDir = "/home/${user}/.local/state/syncthing";
  };

  # ===== Keeping NixOS tidy =====

  # Stores identical files only once, which saves disk space.
  nix.settings.auto-optimise-store = true;
  # Scheduled cleaning. Once a day a timer runs "sona clean-scheduled",
  # which cleans when it is due. Unless it was changed in Sona Manager
  # (Disk Space, Scheduled cleaning) that is once a week: keep the current
  # system version and the two before it (for Undo and the boot menu) and
  # delete the older ones, then delete anything nothing uses any more. Other
  # old versions (per-person installs, desktop settings) go after 30 days.
  # Each person's trash and cache have their own timer (home.nix).
  systemd.services.sona-clean = {
    description = "Sona's scheduled cleaning";
    path = [ config.nix.package config.systemd.package ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "/run/current-system/sw/bin/sona clean-scheduled";
    };
  };
  systemd.timers.sona-clean = {
    description = "Sona's scheduled cleaning, checked once a day";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "daily";
      # If the computer was off at the time, do it after it starts.
      Persistent = true;
      RandomizedDelaySec = "1h";
    };
  };
}
