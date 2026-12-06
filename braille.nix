# braille.nix: braille displays, over USB and Bluetooth, through BRLTTY.
#
# sona.nix switches BRLTTY on (services.brltty.enable, the "braille"
# service in Sona Manager). NixOS's own BRLTTY module leaves three things
# undone, and without them no braille ever reached Linda:
#
# 1. The key. Linda's braille driver signs in to BRLTTY (its BrlAPI) with
#    the key in /etc/brlapi.key. Nothing made that file readable for the
#    people who use the computer: NixOS's module makes it, the first time a
#    USB display is plugged in, readable by root alone. Now it is made the
#    same way, then given to the group brlapi (everyone Sona makes an
#    account for is in it) and to BRLTTY's own user. An existing key is
#    never replaced, only given those owners.
#
# 2. Where BRLTTY looks for the key. nixpkgs' BRLTTY looks for it inside
#    its own folder in /nix/store, where it can never be, so it turned
#    every program away ("Authentication failed"). It is told to use
#    /etc/brlapi.key, which is where Linda looks.
#
# 3. Bluetooth displays, and displays BRLTTY can't tell from their USB
#    plug. BRLTTY starts by itself for a USB display when it is plugged in
#    (its udev rules), but for a Bluetooth display only when
#    /etc/brltty.conf names it. Sona Manager, Braille display, writes that
#    file (sona braille ..., in sona-tools/sona). BRLTTY's brltty.path
#    starts BRLTTY as soon as the file is there, and at every start of the
#    computer after that. BRLTTY looks for the display again by itself
#    every few seconds, so a display switched on later, or one that comes
#    back after going out of range, is found again.
#    The file Sona Manager writes also names "usb:", so that one BRLTTY
#    drives a USB display too. While it is there, the BRLTTY that would
#    start by itself for a USB display stays away (ExecCondition below):
#    two would fight over the display and over Linda's connection.
#    A /etc/brltty.conf written by someone else is left to BRLTTY's own
#    rules.
#
# The braille table (for example Unified English Braille grade 2) is Linda's
# choice: Linda menu, Preferences, Settings, Braille.

{ config, lib, pkgs, ... }:

let
  keyFile = "/etc/brlapi.key";

  # Makes the key when there is none (32 random bytes, as BRLTTY's own
  # brltty-genkey does), and gives it the owners it needs. Never replaces
  # a key: the one someone has keeps working for every program using it.
  brlapiKey = pkgs.writeShellScript "sona-brlapi-key" ''
    set -eu
    PATH=${lib.makeBinPath [ pkgs.coreutils ]}
    if [ ! -e ${keyFile} ]; then
      umask 077
      head -c 32 /dev/urandom > ${keyFile}.sona-new
      mv ${keyFile}.sona-new ${keyFile}
    fi
    chown root:brlapi ${keyFile}
    chmod 0640 ${keyFile}
  '';

  # ExecCondition of every BRLTTY: one that udev starts for a USB display
  # (its instance is the device's /sys or /dev path) stays away while
  # Sona Manager's /etc/brltty.conf is there, because that BRLTTY looks on
  # USB too. Exit 1 means "skip", not "failed".
  onlyOneBrltty = pkgs.writeShellScript "sona-brltty-only-one" ''
    case "''${1:-}" in
      /sys/*|/dev/*)
        if ${pkgs.gnugrep}/bin/grep -qs '^# Sona Manager' /etc/brltty.conf; then
          echo "The braille display chosen in Sona Manager is driven by the BRLTTY for /etc/brltty.conf, which looks on USB too." >&2
          exit 1
        fi
        ;;
    esac
    exit 0
  '';
in
lib.mkIf config.services.brltty.enable {
  systemd.services."brltty@" = {
    # Where BRLTTY's sign-in key is (2 above). Through the environment, so
    # it holds for every BRLTTY: the one for /etc/brltty.conf and the ones
    # udev starts for USB displays. (BRLTTY's systemd-wrapper starts it
    # with -E, so it reads this.)
    environment.BRLTTY_API_PARAMETERS = "auth=keyfile:${keyFile}";
    serviceConfig = {
      ExecCondition = "${onlyOneBrltty} %I";
      # "!": as root, though BRLTTY itself runs as its own user.
      ExecStartPre = [ "!${brlapiKey}" ];
    };
  };

  # The key, also at every start of the computer and every update, so it
  # is there and readable before BRLTTY first starts. After the groups are
  # made: brlapi is one of them.
  system.activationScripts.sonaBrlapiKey = {
    deps = [ "users" ];
    text = "${brlapiKey} || true";
  };
}
