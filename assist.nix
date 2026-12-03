# assist.nix: Sona Assist, asking a trusted helper to connect and fix this
# computer from a command line, even when the screen reader is not talking.
# The files and how it works are in assist/README.txt.
#
#     sona-assist           ask for help (Control+Alt+H)
#     sona-assist-helper    the helper's side; does nothing on other computers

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
    install -Dm755 sona-assist-helper $out/bin/sona-assist-helper
    share=$out/share/sona-assist
    install -Dm644 -t $share relay.json relay_known_hosts helpers.pub \
      SAS-LICENSE.txt README.txt desk
    # The key every Sona computer uses to reach the help desk (README.txt
    # says why it is public). Without it, sona-assist says it is missing.
    if [ -f client_key ]; then install -Dm644 -t $share client_key; fi
    cp ${tools} $share/tools.json
    sed -i "1s|.*|#!${python}/bin/python3|" $out/bin/sona-assist $out/bin/sona-assist-helper
    # The helper's side listens from login. On a computer that isn't set
    # up as a helper it ends at once.
    mkdir -p $out/etc/xdg/autostart
    printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=Sona Assist helper" \
      "Comment=On a helper's computer: say when someone asks for help" \
      "Exec=sona-assist-helper watch" "NoDisplay=true" \
      > $out/etc/xdg/autostart/sona-assist-helper.desktop
  '';
  # ssh comes first on the PATH for both programs.
  preFixup = ''
    gappsWrapperArgs+=(--prefix PATH : ${lib.makeBinPath [ openssh ]})
  '';
  meta.description = "Ask a trusted Sona helper to connect and fix this computer";
}
