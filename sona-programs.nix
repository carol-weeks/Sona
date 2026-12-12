# sona-programs.nix: programs that come with Sona and can be uninstalled.
#
# Everything in Sona can be uninstalled in Sona Manager (Installed
# Programs, or "sona remove NAME") and put back the same way ("sona add
# NAME"). Programs in the catalog below know their descriptions, sizes and
# any background services or shortcuts that turn off with them; any other
# package in Installed Programs can also be uninstalled by name and put
# back.
#
# The choice is kept in /etc/nixos/sona-programs.json, which flake.nix
# reads into sona.programChoice, like sona-services.json:
#
#     { "base": "full", "removed": [ "sona-studio", "wine" ], "added": [ ] }
#
#   base     "full" (everything in the catalog) or "minimal" (only what
#            has minimal = true below: Brave and Dictation)
#   removed  programs or package names taken out on top of the base
#   added    catalog programs put back on top of a minimal base
#
# No file means base full and nothing removed: every Sona computer that
# was set up before this file existed stays exactly as it was. Updates
# never write the file; only Sona Manager and the installer do. So a
# program that was removed stays removed through every update, and a
# program Sona gains later comes to a full computer by itself and is only
# offered to a minimal one.
#
# Each catalog program has a switch, sona.programs.ID.enable, which the
# files that install it (sona.nix, sona-desktop.nix, sona-tools.nix,
# home.nix) look at. Something else of Sona's can keep a program that its
# person removed, when it cannot work without it: sona.programs.ID.neededBy
# (Sona Kids keeps Purple Desserts while a kids account's Memory Match
# tile needs it). /etc/sona/programs.json lists the catalog (and any other
# removed package names) with each program's state, for Sona Manager.

{ config, lib, pkgs, ... }:

let
  # One entry per program in the catalog, in the order Sona Manager lists
  # them under Installed Programs (and under Made by the Sona team in
  # Popular Software when "by" is non-empty).
  #   name      what Sona Manager calls it
  #   by        team member who made it ("" if not a team program)
  #   about     one line on what it is
  #   commands  the commands and package names it brings
  #   minimal   whether Minimal Sona has it
  #   mb        roughly how many megabytes uninstalling it frees once old
  #             versions are cleaned away
  #   with      what else changes when it is removed (said before removing)
  catalog = [
    { id = "brave"; name = "Brave"; by = "";
      about = "the web browser";
      commands = [ "brave" ]; minimal = true; mb = 620; }
    { id = "dictation"; name = "Dictation"; by = "";
      about = "Alt+Shift+D, talk, and Alt+Shift+D again types what you said";
      commands = [ "sona-dictate" ]; minimal = true; mb = 280; }
    { id = "orca"; name = "Orca"; by = "";
      about = "the second screen reader; Control+Alt+Shift+S switches between Linda and Orca";
      commands = [ "orca" ]; minimal = false; mb = 50;
      "with" = "Linda stays your screen reader, and Control+Alt+Shift+S no longer switches."; }
    { id = "talking-clock"; name = "Talking Clock"; by = "";
      about = "chimes, alarms and timers that talk; Control+Alt+K says the time";
      commands = [ "sona-clock" ]; minimal = false; mb = 0;
      "with" = "Its chimes, alarms and timers stop, and Control+Alt+K no longer says the time."; }
    { id = "clock-sounds"; name = "Talking Clock sound packs"; by = "Josh";
      about = "six more sets of chimes and alarm sounds for the Talking Clock: grandfather clock, church bells, cuckoo clock, farmyard, digital and calm";
      commands = [ "sona-clock-sounds" ]; minimal = false; mb = 0;
      "with" = "The Talking Clock stays, with its Standard sounds: the Westminster chime and your desktop sound pack's alarm. A clock set to one of these packs uses the Standard sounds instead."; }
    { id = "terminal"; name = "Terminal (Terminator)"; by = "";
      about = "the terminal, Control+Alt+T";
      commands = [ "terminator" ]; minimal = false; mb = 10;
      "with" = "Control+Alt+T and Open Terminal Here in the file manager no longer open a terminal."; }
    { id = "calculator"; name = "Calculator"; by = "";
      about = "GNOME's calculator";
      commands = [ "gnome-calculator" ]; minimal = false; mb = 70; }
    { id = "developer-tools"; name = "Developer tools"; by = "";
      about = "git, vim, the GitHub command line (gh) and CodeRabbit";
      commands = [ "git" "vim" "gh" "coderabbit" ]; minimal = false; mb = 160; }
    { id = "claude-code"; name = "Claude Code"; by = "";
      about = "Anthropic's AI helper, in the terminal and in the Claude Code Window";
      commands = [ "claude-code" "claude" "sona-claude" ]; minimal = false; mb = 400;
      "with" = "The Claude Code Window goes too."; }
    { id = "codex"; name = "Codex"; by = "";
      about = "OpenAI's AI helper, in the terminal and in the Codex Window";
      commands = [ "codex" "sona-codex" "sona-codex-access" ]; minimal = false; mb = 700;
      "with" = "The Codex Window and Codex's screen reader shortcuts go too."; }
    { id = "antigravity"; name = "Antigravity"; by = "";
      about = "Google's AI helper, in the terminal and in the Antigravity Window";
      commands = [ "antigravity-cli" "agy" "sona-antigravity" ]; minimal = false; mb = 270;
      "with" = "The Antigravity Window goes too."; }
    { id = "postroom"; name = "Postroom"; by = "";
      about = "the email program made for screen readers";
      commands = [ "postroom" ]; minimal = false; mb = 1; }
    { id = "thunderbird"; name = "Thunderbird"; by = "";
      about = "another email program";
      commands = [ "thunderbird" ]; minimal = false; mb = 400; }
    { id = "evolution"; name = "Evolution"; by = "";
      about = "email, contacts and calendar";
      commands = [ "evolution" "evolution-with-plugins" ]; minimal = false; mb = 480; }
    { id = "media-center"; name = "Sona Media Center"; by = "Josh";
      about = "radio, podcasts, music, audiobooks, films, Audio Vault and the TeamTalk bot in one window";
      commands = [ "sona-media-center" "sona-radio" "sona-teamtalk-bot" ]; minimal = false; mb = 290;
      "with" = "Its TeamTalk bot goes with it. Music and video files still open in VLC. Your music, recordings and bookmarks stay in your home folder."; }
    { id = "vlc"; name = "VLC"; by = "";
      about = "plays music and video files";
      commands = [ "vlc" ]; minimal = false; mb = 310;
      "with" = "Music and video files no longer open in VLC by themselves."; }
    { id = "spotify"; name = "Spotify"; by = "";
      about = "Spotify's own program";
      commands = [ "spotify" ]; minimal = false; mb = 420; }
    { id = "sona-studio"; name = "Sona Studio"; by = "";
      about = "make songs from loops, with its instruments";
      commands = [ "sona-studio" ]; minimal = false; mb = 1120;
      "with" = "Songs you made stay in your Music folder."; }
    { id = "virtual-cables"; name = "Virtual Cables"; by = "";
      about = "send sound from one program to another";
      commands = [ "virtual-cables" ]; minimal = false; mb = 1;
      "with" = "Cables you made stop working until it is put back."; }
    { id = "talking-maps"; name = "Talking Maps"; by = "Josh";
      about = "weather, maps, places nearby, directions, and alerts for rain and severe weather";
      commands = [ "talking-maps" ]; minimal = false; mb = 1;
      "with" = "Its weather and traffic alerts stop until it is put back."; }
    { id = "jukebox"; name = "Sona Jukebox"; by = "Josh";
      about = "every computer at home plays the same queue of music together";
      commands = [ "sona-jukebox" ]; minimal = false; mb = 1;
      "with" = "The network ports it uses for a room at home are closed too."; }
    { id = "teamtalk"; name = "TeamTalk"; by = "";
      about = "voice chat";
      commands = [ "teamtalk" ]; minimal = false; mb = 90; }
    { id = "barnard"; name = "Barnard"; by = "";
      about = "Mumble voice chat in the terminal";
      commands = [ "barnard" ]; minimal = false; mb = 16; }
    { id = "rs-games"; name = "RS Games"; by = "";
      about = "accessible games to play online";
      commands = [ "rsgames" "rs-games" ]; minimal = false; mb = 530; }
    { id = "open-world"; name = "Open World"; by = "Josh";
      about = "an accessible open-world driving and life audio game";
      commands = [ "open-world" ]; minimal = false; mb = 35; }
    { id = "road-ready"; name = "Road Ready"; by = "Josh";
      about = "a driving test practice and life game that opens in Firefox";
      commands = [ "road-ready" ]; minimal = false; mb = 660; }
    { id = "space-battles"; name = "Space Battles"; by = "";
      about = "an audio space combat game";
      commands = [ "space-battles" ]; minimal = false; mb = 10; }
    { id = "bluetooth-pairing"; name = "Sona Bluetooth Pairing"; by = "Carol Weeks";
      about = "says a Bluetooth device's pairing code aloud and asks in a window the screen reader reads; and Your Phone on This Computer";
      commands = [ "sona-bt-pair" "sona-bt-pair-now" "sona-bt-pair.desktop" ]; minimal = false; mb = 1;
      "with" = "Bluetooth still pairs, through Blueman's own pairing questions, which a screen reader may not always reach. Your Phone on This Computer goes with it."; }
    { id = "lifepulse-atlas"; name = "LifePulse Atlas"; by = "Carol Weeks";
      about = "a life simulation game";
      commands = [ "lifepulse-atlas" ]; minimal = false; mb = 1; }
    { id = "purple-desserts"; name = "Purple Desserts"; by = "Carol Weeks";
      about = "three games in one window, Memory Match among them";
      commands = [ "purple-desserts" ]; minimal = false; mb = 1;
      "with" = "While a Sona Kids account shows Memory Match, it stays installed for that."; }
    { id = "storyshelf"; name = "Story Shelf"; by = "Carol Weeks";
      about = "write, read aloud and publish stories";
      commands = [ "storyshelf" ]; minimal = false; mb = 1;
      "with" = "Your stories stay in your home folder."; }
    { id = "alt-f4-closer"; name = "Alt+F4 Closer"; by = "Carol Weeks";
      about = "a small window that lets Alt+F4 close the window in front, when a desktop does not";
      commands = [ "alt-f4-closer" ]; minimal = false; mb = 1; }
    { id = "wine"; name = "Wine"; by = "";
      about = "runs Windows programs and audio games";
      commands = [ "wine" "wine-wow64" "winetricks" "sona-wine" "sona-wine.desktop" ]; minimal = false; mb = 1000;
      "with" = "Windows programs and games you set up stay in your home folder, but don't run until Wine is put back. Set Up an Audio Game needs Wine. When Steam is gone too, the 32-bit graphics and sound parts go as well (about 1 GB more)."; }
    { id = "steam"; name = "Steam"; by = "";
      about = "Steam, with GameMode, MangoHud and umu";
      commands = [ "steam" "steam-run" "mangohud" "umu-launcher" "gamemode" ]; minimal = false; mb = 280;
      "with" = "When Wine is gone too, the 32-bit graphics and sound parts go as well (about 1 GB more)."; }
    { id = "vmware"; name = "VMware Workstation"; by = "";
      about = "virtual machines";
      commands = [ "vmware-workstation" "vmware" ]; minimal = false; mb = 530;
      "with" = "Your virtual machines stay in your home folder."; }
    { id = "appimage"; name = "AppImage support"; by = "";
      about = "single-file programs from websites run when opened";
      commands = [ "appimage-run" ]; minimal = false; mb = 40; }
    { id = "cloud-storage"; name = "Cloud Storage"; by = "";
      about = "Google Drive, OneDrive, Dropbox and others as folders (rclone)";
      commands = [ "rclone" ]; minimal = false; mb = 110;
      "with" = "Your cloud folders stop showing until it is put back; nothing in the cloud is touched."; }
    { id = "github-notifier"; name = "GitHub Notifier"; by = "";
      about = "tells people who use GitHub what happens in their repositories";
      commands = [ "github-notifier" ]; minimal = false; mb = 1; }
    { id = "iphone"; name = "iPhone and iPad support"; by = "";
      about = "internet through the phone, and the phone's files";
      commands = [ "libimobiledevice" "ifuse" "idevicepair" ]; minimal = false; mb = 1; }
    { id = "onboard"; name = "On-screen keyboard (Onboard)"; by = "";
      about = "a keyboard on the screen";
      commands = [ "onboard" ]; minimal = false; mb = 30; }
  ];
  entries = catalog;
  ids = map (e: e.id) entries;

  choice = config.sona.programChoice;
  base = choice.base or "full";
  rawRemoved = choice.removed or [ ];
  rawAdded = choice.added or [ ];

  entryRemoved = e:
    builtins.elem e.id rawRemoved || lib.any (c: builtins.elem c rawRemoved) e.commands;
  entryAdded = e:
    builtins.elem e.id rawAdded || lib.any (c: builtins.elem c rawAdded) e.commands;
  isOn = e:
    if entryRemoved e then false
    else if entryAdded e then true
    else base != "minimal" || (e.minimal or false);

  on = config.sona.programs;
  gone = lib.filter (id: !on.${id}.enable) ids;

  keptCommands = lib.concatMap (e:
    if on.${e.id}.neededBy != [ ] then [ e.id ] ++ e.commands else [ ]
  ) entries;

  filterRemoved = xs:
    if rawRemoved == [ ] then xs
    else lib.filter (p:
      let n = p.pname or (lib.getName p); in
      !(builtins.elem n rawRemoved) || builtins.elem n keptCommands
    ) xs;

  extraRemoved = lib.filter (r:
    !lib.any (e: e.id == r || builtins.elem r e.commands) entries
  ) rawRemoved;

  # Said by a key or a menu entry whose program was uninstalled:
  #     sona-not-installed ID
  # Only on computers where something was uninstalled, so a full computer
  # has exactly the programs it had.
  notInstalled = pkgs.writeShellApplication {
    name = "sona-not-installed";
    runtimeInputs = [ pkgs.coreutils pkgs.speechd pkgs.libnotify pkgs.python3 ];
    text = ''
      name=$(python3 -I -c '
      import json, sys
      try:
          items = json.load(open("/etc/sona/programs.json"))["programs"]
          print(next(p["name"] for p in items if p["id"] == sys.argv[1]))
      except Exception:
          print(sys.argv[1])
      ' "''${1:-}")
      text="$name is not installed. You can put it back in Sona Manager, Installed Programs."
      echo "$text"
      notify-send -a Sona "$name is not installed" "You can put it back in Sona Manager, Installed Programs." 2>/dev/null || true
      # Said aloud too: a notification can go unheard.
      spd-say -- "$text" 2>/dev/null || true
    '';
  };
in
{
  options.environment.systemPackages = lib.mkOption {
    apply = filterRemoved;
  };

  options.sona = {
    programChoice = lib.mkOption {
      type = lib.types.attrs;
      default = { };
      description = ''
        Which of Sona's programs are installed (from
        /etc/nixos/sona-programs.json): { base = "full" or "minimal";
        removed = [ ids ]; added = [ ids ]; }. Empty means full, with
        nothing removed.
      '';
    };
    programs = lib.listToAttrs (map (e: lib.nameValuePair e.id {
      neededBy = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [ ];
        description = ''
          Parts of Sona that cannot work without ${e.name}, and so keep it
          installed even when its person removed it.
        '';
      };
      enable = lib.mkOption {
        type = lib.types.bool;
        default = isOn e || on.${e.id}.neededBy != [ ];
        description = "Whether ${e.name} (${e.about}) is installed. Set by sona-programs.json.";
      };
    }) entries);
    programsCatalog = lib.mkOption {
      type = lib.types.listOf lib.types.attrs;
      default = entries;
      readOnly = true;
      internal = true;
      description = "Sona's catalog programs that can be uninstalled (sona-programs.nix).";
    };
    programsKeptCommands = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = keptCommands;
      readOnly = true;
      internal = true;
      description = "Package and command names kept by neededBy even if removed.";
    };
  };

  config = lib.mkMerge [
    {
      # For Sona Manager's Installed Programs and Popular Software: every
      # catalog program (plus any other package name removed by hand),
      # whether it is installed now, whether its person removed it, and
      # what keeps it.
      environment.etc."sona/programs.json".text = builtins.toJSON {
        inherit base;
        removed = rawRemoved;
        added = rawAdded;
        programs = map (e: {
          inherit (e) id name by about commands minimal mb;
          "with" = e."with" or "";
          installed = on.${e.id}.enable;
          removed = entryRemoved e;
          neededBy = on.${e.id}.neededBy;
        }) entries ++ map (r: {
          id = r;
          name = r;
          by = "";
          about = "part of Sona";
          commands = [ r ];
          "with" = "";
          minimal = true;
          mb = 0;
          installed = false;
          removed = true;
          neededBy = [ ];
        }) extraRemoved;
      };
    }
    (lib.mkIf (gone != [ ]) {
      environment.systemPackages = [ notInstalled ];
    })
  ];
}
