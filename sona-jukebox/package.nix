# Sona Jukebox: a shared listening room for the computers in a home
# (Python and GTK 3). mpv plays; spd-say speaks. The sound board's own
# sounds are made here, when Sona is built, so none belong to anyone else.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3
, mpv, speechd-minimal }:

let
  # mutagen reads songs' names from their tags.
  python = python3.withPackages (ps: [ ps.pygobject3 ps.mutagen ]);
in
stdenv.mkDerivation {
  pname = "sona-jukebox";
  version = "1.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 sona-jukebox $out/bin/sona-jukebox
    substituteInPlace $out/bin/sona-jukebox \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    ${python}/bin/python3 sona-jukebox --make-sounds $out/share/sona-jukebox/sounds
    install -Dm644 sona-jukebox.desktop $out/share/applications/sona-jukebox.desktop
    install -Dm644 README.md $out/share/doc/sona-jukebox/README.md
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/sona-jukebox "''${gappsWrapperArgs[@]}" \
      --prefix PATH : ${lib.makeBinPath [ mpv ]} \
      --suffix PATH : ${lib.makeBinPath [ speechd-minimal ]} \
      --set SONA_JUKEBOX_SOUNDS $out/share/sona-jukebox/sounds
  '';

  meta = {
    description = "A shared listening room: every computer at home plays the same queue together";
    homepage = "https://github.com/chasecichorz/Sona/tree/main/sona-jukebox";
    mainProgram = "sona-jukebox";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
