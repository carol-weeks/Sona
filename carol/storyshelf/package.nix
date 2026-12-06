# Story Shelf, Carol's program to write, read aloud and publish stories
# (Python and GTK 3). Read Aloud goes through speech-dispatcher, with its
# Python client; espeak-ng is only for when that is not there.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3, speechd-minimal, espeak-ng }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "storyshelf";
  version = "1.0.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 storyshelf.py $out/bin/storyshelf
    substituteInPlace $out/bin/storyshelf \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 storyshelf.desktop $out/share/applications/storyshelf.desktop
    install -Dm644 README.md $out/share/doc/storyshelf/README.md
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/storyshelf "''${gappsWrapperArgs[@]}" \
      --prefix PYTHONPATH : ${speechd-minimal}/${python3.sitePackages} \
      --suffix PATH : ${lib.makeBinPath [ espeak-ng ]}
  '';

  meta = {
    license = lib.licenses.gpl3Only;
    description = "Accessible program to write, read aloud and publish stories, poems and novels";
    mainProgram = "storyshelf";
    platforms = lib.platforms.linux;
  };
}
