# postroom.nix: Postroom, an accessible email program made for screen
# readers (github.com/chasecichorz/postroom). Its source is the "postroom"
# input in flake.nix; to bring a new Postroom version into Sona, run
#     nix flake update postroom
# in this folder, then commit flake.lock.
{ lib, stdenv, python3, gtk4, libsecret, glib, gobject-introspection,
  wrapGAppsHook4, src }:

let
  python = python3.withPackages (p: [ p.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "postroom";
  version = "0-unstable-${src.lastModifiedDate or "0"}";
  inherit src;
  nativeBuildInputs = [ gobject-introspection wrapGAppsHook4 ];
  buildInputs = [ gtk4 libsecret glib python ];
  dontBuild = true;
  installPhase = ''
    mkdir -p $out/lib/postroom $out/bin
    cp -r postroom $out/lib/postroom/
    if [ -d data ]; then cp -r data $out/lib/postroom/; fi
    cat > $out/bin/postroom <<SH
    #!${stdenv.shell}
    export PYTHONPATH=$out/lib/postroom
    exec ${python}/bin/python3 -m postroom "\$@"
    SH
    chmod +x $out/bin/postroom
    for f in data/*.desktop; do
      [ -e "$f" ] && install -Dm644 "$f" $out/share/applications/$(basename "$f")
    done
    true
  '';
  meta = {
    description = "Keyboard-first, screen reader friendly email client";
    homepage = "https://github.com/chasecichorz/postroom";
    license = lib.licenses.gpl3Plus;
    mainProgram = "postroom";
  };
}
