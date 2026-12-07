{ stdenvNoCC, python3, makeWrapper, wrapGAppsHook3, gobject-introspection, gtk3 }:
let
  python = python3.withPackages (ps: [ ps.pygobject3 ps.beautifulsoup4 ]);
in stdenvNoCC.mkDerivation {
  pname = "audiovault-desktop";
  version = "1.1.0";
  src = ./.;
  nativeBuildInputs = [ makeWrapper wrapGAppsHook3 gobject-introspection ];
  buildInputs = [ gtk3 python ];
  dontBuild = true;
  installPhase = ''
    runHook preInstall
    install -Dm644 app.py "$out/libexec/audiovault-desktop/app.py"
    install -Dm644 catalog.py "$out/libexec/audiovault-desktop/catalog.py"
    makeWrapper ${python}/bin/python3 "$out/bin/audiovault-desktop" \
      --add-flags "-B $out/libexec/audiovault-desktop/app.py"
    install -Dm644 audiovault-desktop.desktop "$out/share/applications/audiovault-desktop.desktop"
    runHook postInstall
  '';
  meta.mainProgram = "audiovault-desktop";
}
