# sonobus.nix: SonoBus, for playing music and talking together over the
# internet with very little delay, in a window made for screen readers.
#
# Two parts:
#  - SonoBus itself (sonobus.net, GPL 3), from Sona's copy of it at
#    github.com/chasecichorz/sonobus (the "sonobus" input in flake.nix). That
#    copy adds a control socket, so SonoBus can run without its own window,
#    which screen readers cannot read, and be driven by another program
#    (its doc/control-socket.md). It also builds sonobus-aooserver, a
#    connection server of your own for groups on a local network. To bring
#    in a newer version of it, run
#        nix flake update sonobus
#    in this folder, then commit flake.lock.
#  - The window (the sonobus-window folder): Python and GTK, like Sona's
#    other windows. It starts SonoBus without its window and shows the
#    groups, the people, your microphone and the chat.
#
# It is not installed by default: it is in Sona Manager's Popular Software
# (Music and video), or "sona add sona-sonobus".
#
# Sound: SonoBus uses ALSA or JACK. Through PipeWire both work. The window
# uses PipeWire's ALSA device, so SonoBus follows the default microphone
# and speakers; for someone who picks devices for SonoBus alone, JACK goes
# through PipeWire's JACK library, given to SonoBus here (what pw-jack
# does).

{ lib, stdenv, callPackage, python3, gtk3, gobject-introspection,
  wrapGAppsHook3, pipewire, xdg-utils, src }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
  sonobus = callPackage "${src}/nix/package.nix" { inherit src; };
in
stdenv.mkDerivation {
  pname = "sona-sonobus";
  version = "1.0-sonobus-${sonobus.version}";

  src = ./sonobus-window;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];

  dontBuild = true;

  installPhase = ''
    install -Dm755 sona-sonobus $out/bin/sona-sonobus
    install -Dm644 sona-sonobus.desktop $out/share/applications/sona-sonobus.desktop
    # A connection server of your own, for groups on a local network.
    ln -s ${sonobus}/bin/sonobus-aooserver $out/bin/sonobus-aooserver
    install -Dm644 ${sonobus}/share/doc/sonobus/control-socket.md $out/share/doc/sona-sonobus/control-socket.md
  '';

  # Where SonoBus and PipeWire's JACK library are, and xdg-open for the
  # recordings folder.
  preFixup = ''
    gappsWrapperArgs+=(
      --set SONA_SONOBUS_BIN ${sonobus}/bin/sonobus
      --set SONA_SONOBUS_JACK_LIB ${lib.getLib pipewire.jack}/lib
      --prefix PATH : ${lib.makeBinPath [ xdg-utils ]}
    )
  '';

  # "#!/usr/bin/python3" on the first line becomes the Python above.
  postFixup = ''
    sed -i '1s|.*|#!${python}/bin/python3|' $out/bin/.sona-sonobus-wrapped
  '';

  passthru = { inherit sonobus; };

  meta = {
    description = "SonoBus, in a window made for screen readers";
    homepage = "https://github.com/chasecichorz/sonobus";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
    mainProgram = "sona-sonobus";
  };
}
