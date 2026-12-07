# sona-kids.nix: Sona Kids' launcher and music player (sona-tools/sona-kids).
#
# A GTK program: the full-screen tile grid a kids account logs in to, and a
# simple offline music player for the Music tile. GStreamer is for the
# player. kids.nix installs it and wires it into the session.

{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3, gst_all_1 }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "sona-kids";
  version = "2026.12.06";
  src = ./sona-tools/sona-kids;
  dontUnpack = true;
  dontBuild = true;
  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [
    gtk3
    python
    gst_all_1.gstreamer
    gst_all_1.gst-plugins-base
    gst_all_1.gst-plugins-good
    gst_all_1.gst-plugins-bad
    gst_all_1.gst-plugins-ugly
  ];
  installPhase = ''
    runHook preInstall
    install -Dm755 $src $out/bin/sona-kids
    substituteInPlace $out/bin/sona-kids \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    runHook postInstall
  '';
  meta = {
    description = "Sona Kids: a safe, locked, touch-friendly mode for children";
    mainProgram = "sona-kids";
    platforms = lib.platforms.linux;
  };
}
