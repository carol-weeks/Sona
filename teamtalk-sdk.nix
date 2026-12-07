# teamtalk-sdk.nix: BearWare's TeamTalk 5 SDK library (libTeamTalk5.so),
# which Sona Media Center's TeamTalk Bot uses to talk to TeamTalk servers.
#
# The SDK is BearWare's, not free software. Without a licence key it runs as
# BearWare's trial ("the binaries included with the TeamTalk SDK are trials
# which will disable themselves after 30 days of use"); with a licence name
# and key, entered on the TeamTalk Bot page, it doesn't. Only the owner of a
# licence key may pass it on, so Sona never does: each computer downloads it
# from bearware.dk itself, as StreamerBot's Docker image does. Its name has
# "teamtalk" in it, so ready-built.py never puts it, or anything that needs
# it, in Sona's ready-built store.
{ lib, stdenv, fetchurl, p7zip, autoPatchelfHook, openssl, alsa-lib, libpulseaudio }:

stdenv.mkDerivation rec {
  pname = "teamtalk-sdk";
  version = "5.23a";

  src = fetchurl {
    url = "https://bearware.dk/teamtalksdk/v${version}/tt5sdk_v${version}_ubuntu26_x86_64.7z";
    hash = "sha256-g3LTWNNKz4XCARBrHnuvN3O2Mus2TkcvLVrWznEGD8Y=";
  };

  nativeBuildInputs = [ p7zip autoPatchelfHook ];
  buildInputs = [ openssl alsa-lib libpulseaudio stdenv.cc.cc.lib ];

  unpackPhase = ''
    runHook preUnpack
    7z x -y -bd "$src" > /dev/null
    runHook postUnpack
  '';
  dontConfigure = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    sdk=$(echo tt5sdk_*)
    install -Dm755 "$sdk/Library/TeamTalk_DLL/libTeamTalk5.so" "$out/lib/libTeamTalk5.so"
    install -Dm644 "$sdk/Library/TeamTalk_DLL/TeamTalk.h" "$out/include/TeamTalk.h"
    install -Dm644 "$sdk/License.txt" "$out/share/doc/teamtalk-sdk/License.txt"
    # BearWare's Python wrapper for the library (TeamTalkPy), part of the SDK
    # and under its licence too, so it comes from here and not from Sona.
    mkdir -p "$out/share/teamtalk-sdk"
    cp -r "$sdk/Library/TeamTalkPy" "$out/share/teamtalk-sdk/TeamTalkPy"
    rm -rf "$out/share/teamtalk-sdk/TeamTalkPy/test"
    # The SDK's own server, used only by Sona's tests of the TeamTalk Bot.
    install -Dm755 "$sdk/Server/tt5srv" "$out/libexec/teamtalk-sdk/tt5srv"
    runHook postInstall
  '';

  meta = {
    description = "BearWare's TeamTalk 5 SDK library, for Sona Media Center's TeamTalk Bot";
    homepage = "https://bearware.dk/?page_id=279";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
  };
}
