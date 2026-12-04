# Talking Maps: the window (Python and GTK 3). spd-say speaks alerts.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3, speechd-minimal }:

let
  # pycairo draws the free map pictures; tzdata gives time zones.
  python = python3.withPackages (ps: [ ps.pygobject3 ps.pycairo ps.tzdata ]);
in
stdenv.mkDerivation {
  pname = "talking-maps";
  version = "1.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 talking-maps $out/bin/talking-maps
    substituteInPlace $out/bin/talking-maps \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 talking-maps.desktop $out/share/applications/io.github.jhdrummer3.TalkingMaps.desktop
    install -Dm644 README.md $out/share/doc/talking-maps/README.md
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/talking-maps "''${gappsWrapperArgs[@]}" \
      --suffix PATH : ${lib.makeBinPath [ speechd-minimal ]}
  '';

  meta = {
    description = "Accessible maps, weather, nearby places, directions and alerts";
    homepage = "https://github.com/chasecichorz/Sona/tree/main/talking-maps";
    mainProgram = "talking-maps";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
