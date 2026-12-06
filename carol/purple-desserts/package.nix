# Purple Desserts, Carol's three games in one window: Memory Match, Dress Up
# Shop and Cupcake Corner (Python and GTK 3). Its sounds are tones it
# makes itself; paplay plays them.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3, pulseaudio }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "purple-desserts";
  version = "1.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 purple_desserts.py $out/bin/purple-desserts
    substituteInPlace $out/bin/purple-desserts \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 purple-desserts.desktop $out/share/applications/purple-desserts.desktop
    install -Dm644 README.md $out/share/doc/purple-desserts/README.md
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/purple-desserts "''${gappsWrapperArgs[@]}" \
      --suffix PATH : ${lib.makeBinPath [ pulseaudio ]}
  '';

  meta = {
    license = lib.licenses.gpl3Only;
    description = "Three accessible games in one window: Memory Match, Dress Up Shop and Cupcake Corner";
    mainProgram = "purple-desserts";
    platforms = lib.platforms.linux;
  };
}
