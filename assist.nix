# assist.nix: Sona Assist, asking a trusted helper to connect and fix this
# computer from a command line, even when the screen reader is not talking.
# The files and how it works are in assist/README.txt.
#
#     sona-assist           ask for help, in a window with a few fields
#                           (Sona Manager's Get Support category, which
#                           Control+Alt+H opens; pressed twice, this window
#                           opens speaking by itself)
#
# The helper's side is not part of Sona: only helpers' computers have it.

{
  lib,
  stdenv,
  python3,
  openssh,
  gtk3,
  gobject-introspection,
  wrapGAppsHook3,
  writeText,
}:

let
  python = python3.withPackages (p: [ p.pygobject3 ]);
  # Exactly which ssh programs to use, so that the session works even where
  # SSH is switched off in Sona Manager, and under sudo's short PATH.
  tools = writeText "sona-assist-tools.json" (builtins.toJSON {
    ssh = "${openssh}/bin/ssh";
    sshd = "${openssh}/bin/sshd";
    ssh-keygen = "${openssh}/bin/ssh-keygen";
  });
in
stdenv.mkDerivation {
  pname = "sona-assist";
  version = "2026.12.03";
  src = ./assist;
  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];
  dontBuild = true;
  installPhase = ''
    install -Dm755 sona-assist $out/bin/sona-assist
    share=$out/share/sona-assist
    install -Dm644 -t $share relay.json relay_known_hosts helpers.pub \
      SAS-LICENSE.txt README.txt desk
    # The key every Sona computer uses to reach the help desk (README.txt
    # says why it is public). Without it, sona-assist says it is missing.
    if [ -f client_key ]; then install -Dm644 -t $share client_key; fi
    cp ${tools} $share/tools.json
    sed -i "1s|.*|#!${python}/bin/python3|" $out/bin/sona-assist
  '';
  # ssh comes first on the PATH.
  preFixup = ''
    gappsWrapperArgs+=(--prefix PATH : ${lib.makeBinPath [ openssh ]})
  '';
  meta.description = "Ask a trusted Sona helper to connect and fix this computer";
}
