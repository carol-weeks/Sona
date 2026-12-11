# coderabbit/package.nix: CodeRabbit's command line (coderabbit).
#
# CodeRabbit reviews Sona's pull requests on GitHub. Its command line
# reviews changes on the computer before they go up ("coderabbit review"),
# and reads what CodeRabbit found on a pull request in the form written
# for AI helpers ("coderabbit pullrequest NUMBER --show-prompts").
#
# This is CodeRabbit's own Linux build: one program file with its code
# packed inside it. It is copied as it is: not stripped and not patched,
# because changing the file breaks the code packed inside. It starts
# through nix-ld, which Sona turns on (sona.nix).
#
# The version and checksum are in version.json. The daily refresh
# (.github/workflows/refresh-versions.yml) takes them from CodeRabbit's
# release list (cli.coderabbit.ai/releases/latest/VERSION and SHA256SUMS).
# "coderabbit update" can't change it, as the system's programs can't be
# changed; Sona's updates bring new versions instead.
{ lib, stdenvNoCC, fetchurl, unzip }:

let
  pinned = lib.importJSON ./version.json;
in
stdenvNoCC.mkDerivation {
  pname = "coderabbit";
  inherit (pinned) version;

  # The checksum in CodeRabbit's SHA256SUMS is the zip file's own.
  src = fetchurl {
    url = "https://cli.coderabbit.ai/releases/${pinned.version}/coderabbit-linux-x64.zip";
    sha256 = pinned.sha256;
  };

  nativeBuildInputs = [ unzip ];
  sourceRoot = ".";
  dontStrip = true;
  dontPatchELF = true;
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 coderabbit $out/bin/coderabbit
    runHook postInstall
  '';

  meta = {
    description = "CodeRabbit's command line: AI code review before and after a pull request";
    homepage = "https://www.coderabbit.ai/cli";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "coderabbit";
  };
}
