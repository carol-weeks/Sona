# xp-theme.nix: the recipe for your Windows XP look and sounds.
#
# It puts together three things, each downloaded from where it lives:
#   - the Windows XP Luna theme (window borders, buttons, menus), made by the
#     B00merang Project for Linux desktops
#   - the Windows XP icons, also from B00merang
#   - the real Windows XP sounds, from archive.org (the same download your
#     Arch XP kit used)
# They are where a new account's look starts (org.sona.desktop.gschema.xml).

{
  lib,
  stdenvNoCC,
  fetchFromGitHub,
  fetchurl,
  unzip,
}:

let
  # The Luna theme. "rev" is the exact version; "hash" is its fingerprint.
  themes = fetchFromGitHub {
    owner = "B00merang-Project";
    repo = "Windows-XP";
    rev = "7637830906823af40a3cd7e7079be753d8b7d679";
    hash = "sha256-6fWionYwQidx6VnXPcehQRNG4M71c2VxcVpZgCdBzQc=";
  };

  # The XP icons.
  icons = fetchFromGitHub {
    owner = "B00merang-Artwork";
    repo = "Windows-XP";
    rev = "24e95ad2b12c55dd11883ee7066525527d944039";
    hash = "sha256-xHc7JRXwgiiHRl18CnMV+Zwic9BU4XoNoEvkDbmyo/8=";
  };

  # The XP sounds (16-bit, 44.1 kHz WAV files in a zip).
  sounds = fetchurl {
    url = "https://archive.org/download/windows-xp-system-sounds-16-bit-44100-hz/Windows%20XP%20System%20Sounds%2016%20Bit%2044100%20Hz.zip";
    hash = "sha256-dGXP1pKnA557u0sUpTXyau9kAk7dUjjlYJxzStQsioA=";
  };

  # Which XP sound plays for which desktop event. The names on the left are
  # the standard Linux event names that the desktop and programs ask for; the
  # names on the right are the XP sound files.
  soundMap = {
    "desktop-login" = "Windows XP Startup";
    "desktop-logout" = "Windows XP Shutdown";
    "system-bootup" = "Windows XP Startup";
    "system-shutdown" = "Windows XP Shutdown";
    "dialog-error" = "Windows XP Critical Stop";
    "dialog-warning" = "Windows XP Exclamation";
    "dialog-information" = "Windows XP Ding";
    "dialog-question" = "Windows XP Ding";
    "bell" = "Windows XP Default";
    "bell-window-system" = "Windows XP Default";
    "bell-terminal" = "Windows XP Default";
    "message" = "Windows XP Balloon";
    "message-new-instant" = "Windows XP Notify";
    "message-new-email" = "Windows XP Notify";
    "complete" = "Windows XP Print complete";
    "window-minimized" = "Windows XP Minimize";
    "window-unminimized" = "Windows XP Restore";
    "window-maximized" = "Windows XP Restore";
    "trash-empty" = "Windows XP Recycle";
    "device-added" = "Windows XP Hardware Insert";
    "device-removed" = "Windows XP Hardware Remove";
    "device-failed" = "Windows XP Hardware Fail";
    "battery-low" = "Windows XP Battery Low";
    "battery-caution" = "Windows XP Battery Critical";
    "power-plug" = "Windows XP Hardware Insert";
    "power-unplug" = "Windows XP Hardware Remove";
    "phone-incoming-call" = "Windows XP Ringin";
    "phone-outgoing-calling" = "Windows XP Ringout";
  };
in
stdenvNoCC.mkDerivation {
  pname = "windows-xp-theme";
  version = "2026.11.28";

  dontUnpack = true;
  nativeBuildInputs = [ unzip ];

  installPhase = ''
    # The Luna look, in the folder desktops read themes from.
    mkdir -p $out/share/themes
    cp -r "${themes}/Windows XP Luna" $out/share/themes/

    # The icons.
    mkdir -p "$out/share/icons/Windows XP"
    cp -r ${icons}/. "$out/share/icons/Windows XP/"
    chmod -R u+w "$out/share/icons/Windows XP"
    # A few icon files have spaces in their names. Icon names can't contain
    # spaces, so nothing uses them, and they break the icon index that
    # NixOS builds, so they are left out. The old index file is dropped too;
    # NixOS makes a fresh one.
    find "$out/share/icons/Windows XP" -mindepth 1 -name "* *" -delete
    rm -f "$out/share/icons/Windows XP/.icon-theme.cache"
    # Drop any icon links that pointed at those removed files.
    find "$out/share/icons/Windows XP" -xtype l -delete

    # The sounds, as a Linux sound theme called windows-xp.
    unzip -q ${sounds} -d xp
    dir=$out/share/sounds/windows-xp
    mkdir -p $dir/stereo
    cp xp/*.wav $dir/stereo/
    cat > $dir/index.theme <<EOF
    [Sound Theme]
    Name=Windows XP
    Comment=The Windows XP system sounds
    Directories=stereo
    Inherits=freedesktop

    [stereo]
    OutputProfile=stereo
    EOF
    # Give each event its XP sound, as a link to the WAV file.
    ${lib.concatStringsSep "\n" (lib.mapAttrsToList (event: file: ''
      ln -s "${file}.wav" "$dir/stereo/${event}.wav"
    '') soundMap)}
  '';

  meta = {
    description = "Windows XP Luna theme, icons and system sounds";
    platforms = lib.platforms.all;
  };
}
