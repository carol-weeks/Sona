# Sona Media Center: the window (Python and GTK 3). mpv plays radio,
# podcasts and music; VLC plays audio CDs, and anything mpv can't;
# pianobar plays Pandora; cdparanoia and ffmpeg rip CDs; yt-dlp finds and
# downloads YouTube; go-librespot plays Spotify; spd-say speaks.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3
, mpv, vlc, pianobar, cdparanoia, ffmpeg-headless, yt-dlp, util-linux, speechd
, go-librespot }:

let
  # discid reads a CD's table of contents for MusicBrainz; mutagen reads
  # music files' tags; yt-dlp's cookie reader takes the Bandcamp sign in
  # from your web browser; websockets talks to the Firefox window Apple
  # Music plays in.
  python = python3.withPackages (ps: [ ps.pygobject3 ps.discid ps.mutagen ps.yt-dlp ps.websockets ]);
in
stdenv.mkDerivation {
  pname = "sona-media-center";
  version = "2.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 sona-media-center $out/bin/sona-media-center
    install -Dm755 sona-media-center-pandora-event $out/bin/sona-media-center-pandora-event
    substituteInPlace $out/bin/sona-media-center \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 sona-media-center.desktop $out/share/applications/sona-media-center.desktop
    install -Dm644 README.md $out/share/doc/sona-media-center/README.md
    runHook postInstall
  '';

  postFixup = ''
    # speechd, not speechd-minimal: that one is only the library, with no
    # spd-say in it.
    wrapProgram $out/bin/sona-media-center "''${gappsWrapperArgs[@]}" \
      --prefix PATH : ${lib.makeBinPath [ mpv vlc pianobar cdparanoia ffmpeg-headless yt-dlp go-librespot ]} \
      --suffix PATH : ${lib.makeBinPath [ util-linux speechd ]} \
      --set SONA_MEDIA_EVENT_HELPER $out/bin/sona-media-center-pandora-event
    # Sona Radio's command, for anyone (or any keyboard shortcut) still
    # using the old name.
    ln -s sona-media-center $out/bin/sona-radio
  '';

  meta = {
    description = "Radio, podcasts, YouTube, music, audiobooks and CDs in one accessible window";
    homepage = "https://github.com/chasecichorz/Sona/tree/main/sona-media-center";
    mainProgram = "sona-media-center";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
