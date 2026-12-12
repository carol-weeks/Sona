# sona-programs.nix: programs that come with Sona and can be removed.
#
# These programs are installed on every Sona computer, new or old, as they
# always were. What this file adds is that each person can uninstall them
# (Sona Manager, Popular Software or Installed Programs, or
# "sona remove NAME") and put them back the same way ("sona add NAME").
# Today the list is the programs made by the Sona team's own members, Josh
# and Carol Weeks. The catalog can grow (the "minimal Sona" work plans the
# same file for more of Sona's programs).
#
# The choice is kept in /etc/nixos/sona-programs.json, which flake.nix
# reads into sona.programChoice, like sona-services.json:
#
#     { "removed": [ "road-ready", "storyshelf" ] }
#
# No file, or a program not in "removed", means installed. So every Sona
# computer stays exactly as it was until its person removes something.
# Updates never write the file; only Sona Manager does. So a program that
# was removed stays removed through every update, and one that is put back
# stays.
#
# Each program has a switch, sona.programs.ID.enable, which the files that
# install it (sona.nix, home.nix, sona-tools.nix) look at. Something else
# of Sona's can keep a program that its person removed, when it cannot work
# without it: sona.programs.ID.neededBy (Sona Kids keeps Purple Desserts
# while a kids account's Memory Match tile needs it). /etc/sona/programs.json
# lists the catalog with each program's state, for Sona Manager.

{ config, lib, pkgs, ... }:

let
  # One entry per program that can be removed, in the order Sona Manager
  # lists them.
  #   name      what Sona Manager calls it
  #   by        who made it
  #   about     one line on what it is
  #   commands  the commands (and package names) it brings: "sona remove"
  #             and "sona add" take these names too, and a Desktop shortcut
  #             to a removed one says how to put it back
  #   with      what else changes when it is removed (said before removing)
  catalog = [
    { id = "media-center"; name = "Sona Media Center"; by = "Josh";
      about = "radio, podcasts, music, audiobooks, films, Audio Vault and the TeamTalk bot in one window";
      commands = [ "sona-media-center" "sona-radio" ];
      "with" = "Its TeamTalk bot goes with it. Music and video files still open in VLC. Your music, recordings and bookmarks stay in your home folder."; }
    { id = "talking-maps"; name = "Talking Maps"; by = "Josh";
      about = "weather, maps, places nearby, directions, and alerts for rain and severe weather";
      commands = [ "talking-maps" ];
      "with" = "Its weather and traffic alerts stop until it is put back."; }
    { id = "jukebox"; name = "Sona Jukebox"; by = "Josh";
      about = "every computer at home plays the same queue of music together";
      commands = [ "sona-jukebox" ];
      "with" = "The network ports it uses for a room at home are closed too."; }
    { id = "open-world"; name = "Open World"; by = "Josh";
      about = "an accessible open-world driving and life audio game";
      commands = [ "open-world" ]; }
    { id = "road-ready"; name = "Road Ready"; by = "Josh";
      about = "a driving test practice and life game that opens in Firefox";
      commands = [ "road-ready" ]; }
    { id = "clock-sounds"; name = "Talking Clock sound packs"; by = "Josh";
      about = "six more sets of chimes and alarm sounds for the Talking Clock: grandfather clock, church bells, cuckoo clock, farmyard, digital and calm";
      commands = [ "sona-clock-sounds" ];
      "with" = "The Talking Clock stays, with its Standard sounds: the Westminster chime and your desktop sound pack's alarm. A clock set to one of these packs uses the Standard sounds instead."; }
    { id = "bluetooth-pairing"; name = "Sona Bluetooth Pairing"; by = "Carol Weeks";
      about = "says a Bluetooth device's pairing code aloud and asks in a window the screen reader reads; and Your Phone on This Computer";
      commands = [ "sona-bt-pair" "sona-bt-pair-now" ];
      "with" = "Bluetooth still pairs, through Blueman's own pairing questions, which a screen reader may not always reach. Your Phone on This Computer goes with it."; }
    { id = "lifepulse-atlas"; name = "LifePulse Atlas"; by = "Carol Weeks";
      about = "a life simulation game";
      commands = [ "lifepulse-atlas" ]; }
    { id = "storyshelf"; name = "Story Shelf"; by = "Carol Weeks";
      about = "write, read aloud and publish stories";
      commands = [ "storyshelf" ];
      "with" = "Your stories stay in your home folder."; }
    { id = "purple-desserts"; name = "Purple Desserts"; by = "Carol Weeks";
      about = "three games in one window, Memory Match among them";
      commands = [ "purple-desserts" ];
      "with" = "While a Sona Kids account shows Memory Match, it stays installed for that."; }
    { id = "alt-f4-closer"; name = "Alt+F4 Closer"; by = "Carol Weeks";
      about = "a small window that lets Alt+F4 close the window in front, when a desktop does not";
      commands = [ "alt-f4-closer" ]; }
  ];
  ids = map (e: e.id) catalog;

  choice = config.sona.programChoice;
  removed = lib.filter (id: builtins.elem id ids) (choice.removed or [ ]);

  on = config.sona.programs;
in
{
  options.sona = {
    programChoice = lib.mkOption {
      type = lib.types.attrs;
      default = { };
      description = ''
        Which of Sona's removable programs were removed (from
        /etc/nixos/sona-programs.json): { removed = [ ids ]; }. Empty
        means everything is installed.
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
        default = !(builtins.elem e.id removed) || on.${e.id}.neededBy != [ ];
        description = "Whether ${e.name} (${e.about}) is installed. Set by sona-programs.json.";
      };
    }) catalog);
  };

  config = lib.mkMerge [
    {
      # For Sona Manager: every removable program, whether it is installed
      # now, whether its person removed it, and what keeps it.
      environment.etc."sona/programs.json".text = builtins.toJSON {
        inherit removed;
        programs = map (e: {
          inherit (e) id name by about commands;
          "with" = e."with" or "";
          installed = on.${e.id}.enable;
          removed = builtins.elem e.id removed;
          neededBy = on.${e.id}.neededBy;
        }) catalog;
      };
    }
  ];
}
