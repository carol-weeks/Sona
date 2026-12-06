{ lib, stdenvNoCC, makeWrapper, wrapGAppsHook3, gobject-introspection, gtk3
, python3, codex, speechd }:

let
  python = python3.withPackages (ps: [ ps.pygobject3 ps.websockets ]);
in stdenvNoCC.mkDerivation {
  pname = "sona-codex-access";
  version = "0.1.0";
  src = ./.;
  nativeBuildInputs = [ makeWrapper wrapGAppsHook3 gobject-introspection ];
  buildInputs = [ gtk3 python ];
  dontBuild = true;
  installPhase = ''
    runHook preInstall
    install -Dm644 access.py "$out/libexec/sona-codex/access.py"
    install -Dm644 dialogs.py "$out/libexec/sona-codex/dialogs.py"
    install -Dm644 overlay.py "$out/libexec/sona-codex/overlay.py"
    makeWrapper ${python}/bin/python3 "$out/bin/codex" \
      --add-flags "$out/libexec/sona-codex/access.py" \
      --set SONA_CODEX_BIN "${codex}/bin/codex" \
      --prefix PATH : "${lib.makeBinPath [ speechd ]}"
    install -Dm644 skills/sona-codex-access/SKILL.md \
      "$out/share/sona-codex/skills/sona-codex-access/SKILL.md"
    runHook postInstall
  '';
  meta = {
    description = "Speech and accessible dialogs for the Codex terminal on Sona";
    mainProgram = "codex";
    platforms = lib.platforms.linux;
  };
}
