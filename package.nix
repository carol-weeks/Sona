# Sona Radio: the window (Python and GTK 3), with mpv for iHeartRadio and
# TuneIn, pianobar for Pandora, and speech-dispatcher for spd-say.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3
, mpv, pianobar, speechd-minimal }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "sona-radio";
  version = "1.2";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 sona-radio $out/bin/sona-radio
    install -Dm755 sona-radio-pandora-event $out/bin/sona-radio-pandora-event
    substituteInPlace $out/bin/sona-radio \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 sona-radio.desktop $out/share/applications/sona-radio.desktop
    install -Dm644 README.md $out/share/doc/sona-radio/README.md
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/sona-radio "''${gappsWrapperArgs[@]}" \
      --prefix PATH : ${lib.makeBinPath [ mpv pianobar ]} \
      --suffix PATH : ${lib.makeBinPath [ speechd-minimal ]} \
      --set SONA_RADIO_EVENT_HELPER $out/bin/sona-radio-pandora-event
  '';

  meta = {
    description = "Listen to iHeartRadio, TuneIn, Pandora and podcasts in one accessible window";
    homepage = "https://github.com/jhdrummer3/sona-radio";
    mainProgram = "sona-radio";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
