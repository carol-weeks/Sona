# LifePulse Atlas, Carol's life simulation game (Python and GTK 3).
# canberra-gtk-play plays its sound cues; it follows the desktop's
# "Event sounds" switch by itself.
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3, libcanberra-gtk3, makeWrapper }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "lifepulse-atlas";
  version = "1.0.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 makeWrapper ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    mkdir -p $out/share/lifepulse-atlas
    cp -r core ui_gtk3 data main.py $out/share/lifepulse-atlas/
    install -Dm644 lifepulse-atlas.desktop $out/share/applications/lifepulse-atlas.desktop
    install -Dm644 README.md $out/share/doc/lifepulse-atlas/README.md
    runHook postInstall
  '';

  postFixup = ''
    makeWrapper ${python}/bin/python3 $out/bin/lifepulse-atlas \
      "''${gappsWrapperArgs[@]}" \
      --add-flags $out/share/lifepulse-atlas/main.py \
      --suffix PATH : ${lib.makeBinPath [ libcanberra-gtk3 ]}
  '';

  meta = {
    license = lib.licenses.gpl3Only;
    description = "Accessible life simulation game: jobs, school, the DMV, marriage and family";
    mainProgram = "lifepulse-atlas";
    platforms = lib.platforms.linux;
  };
}
