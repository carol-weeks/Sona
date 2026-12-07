# sona-teamtalk-bot: the TeamTalk streaming bot that Sona Media Center's
# TeamTalk Bot page runs in the background. It is StreamerBot 2.4.5 (by
# kcrpine, MIT), made to run on a Sona computer with no Docker and no
# server: see README.md in this folder for what was changed and removed.
#
# It needs BearWare's TeamTalk SDK (teamtalk-sdk.nix), which Sona may not
# pass on. "teamtalk" is in this package's name, so ready-built.py keeps it
# out of Sona's ready-built store too, and each computer builds it (a copy
# of files, in seconds) and fetches the SDK from bearware.dk itself.
{ lib, stdenvNoCC, makeWrapper, python3, mpv-unwrapped, mpv, ffmpeg-headless, yt-dlp
, pulseaudio, go-librespot, xvfb, teamtalk-sdk }:

let
  python = python3.withPackages (ps: [
    ps.babel ps.beautifulsoup4 ps.cryptography ps.patool ps.portalocker ps.pydantic
    ps.requests ps.httpx ps.h2 ps.yt-dlp ps.websockets
    # Drives Google Chrome for the video and music sites (when Chrome is
    # installed, from Sona Manager); it uses that Chrome, not its own.
    ps.playwright
  ]);
in
stdenvNoCC.mkDerivation {
  pname = "sona-teamtalk-bot";
  version = "2.4.5-sona1";
  src = ./.;

  nativeBuildInputs = [ makeWrapper ];
  dontConfigure = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall
    share=$out/share/sona-teamtalk-bot
    mkdir -p $share
    cp -r bot locale mpv.py downloader.py StreamerBot.py \
      config_default.json project.env LICENSE README.md $share/
    # BearWare's TeamTalkPy comes with the SDK each computer downloads; it is
    # under the SDK's licence, so Sona doesn't keep a copy.
    cp -r ${teamtalk-sdk}/share/teamtalk-sdk/TeamTalkPy $share/TeamTalkPy
    find $share -name __pycache__ -prune -exec rm -rf {} +
    # pactl: Media Center makes the bot's own sound outlet with it; the
    # bot doesn't need it itself, but it is handy beside it.
    makeWrapper ${python}/bin/python3 $out/bin/sona-teamtalk-bot \
      --add-flags "$share/StreamerBot.py" \
      --set SONA_TEAMTALK_BOT 1 \
      --set SONA_LIBMPV ${mpv-unwrapped}/lib/libmpv.so \
      --prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath [ teamtalk-sdk ]} \
      --prefix PATH : ${lib.makeBinPath [ mpv ffmpeg-headless yt-dlp pulseaudio go-librespot xvfb ]} \
      --suffix PATH : /run/current-system/sw/bin
    runHook postInstall
  '';

  # For Sona's check (checks/teamtalk-bot-test.py), which runs the bot's
  # code with the bot's own Python.
  passthru = { inherit python; };

  meta = {
    description = "TeamTalk streaming bot for Sona Media Center (from StreamerBot)";
    license = with lib.licenses; [ mit unfree ];   # the bot is MIT; the SDK it needs isn't free
    mainProgram = "sona-teamtalk-bot";
    platforms = [ "x86_64-linux" ];
  };
}
