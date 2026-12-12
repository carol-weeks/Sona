# Alt+F4 Closer, Carol's small window that lets Alt+F4 close the window in
# front on an X11 desktop (Python, GTK 3 and python-xlib).
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3 }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ps.xlib ]);
in
stdenv.mkDerivation {
  pname = "alt-f4-closer";
  version = "1.0";
  src = ./.;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontWrapGApps = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 alt-f4-closer.py $out/bin/alt-f4-closer
    sed -i '1s|^#!.*|#!${python}/bin/python3|; 2{/^#! nix-shell/d}' $out/bin/alt-f4-closer
    install -Dm644 alt-f4-closer.desktop $out/share/applications/alt-f4-closer.desktop
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/alt-f4-closer "''${gappsWrapperArgs[@]}"
  '';

  meta = {
    license = lib.licenses.gpl3Plus;
    description = "Lets Alt+F4 close the window that is in front";
    mainProgram = "alt-f4-closer";
    platforms = lib.platforms.linux;
  };
}
