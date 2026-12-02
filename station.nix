# station.nix: Station, radio broadcasting from the terminal, made for
# screen reader users (github.com/chasecichorz/station). Its source is the
# "station" input in flake.nix; to bring a new Station version into Sona,
# run
#     nix flake update station
# in this folder, then commit flake.lock.
#
# Live shows with a playlist, a music library, carts (jingles on keys),
# TeamTalk callers put on the air without echo, recording, and streaming
# to an AzuraCast or Icecast server. Arrow keys and Tab, like Barnard.
#
# It is not installed by default: it is in Sona Manager's Popular Software
# (Music and video), or "sona add sona-station".
#
# Written in Go with only Go's own library. It runs ffmpeg for decoding,
# encoding and streaming, pacat and pactl for PipeWire sound, and spd-say
# for spoken messages, so those are put on its PATH here.

{ lib, buildGoModule, makeWrapper, makeDesktopItem, copyDesktopItems,
  ffmpeg, pulseaudio, speechd, src }:

buildGoModule {
  pname = "station";
  version = "0-unstable-${src.lastModifiedDate or "0"}";
  inherit src;
  vendorHash = null;      # no Go modules besides Go's own library

  nativeBuildInputs = [ makeWrapper copyDesktopItems ];

  # The tests play sound through PipeWire, which the build doesn't have.
  doCheck = false;

  postInstall = ''
    wrapProgram $out/bin/station \
      --prefix PATH : ${lib.makeBinPath [ ffmpeg pulseaudio speechd ]}
    install -Dm644 README.txt $out/share/doc/station/README.txt
  '';

  desktopItems = [
    (makeDesktopItem {
      name = "station";
      desktopName = "Station";
      comment = "Radio broadcasting from the terminal, made for screen readers";
      exec = "station";
      icon = "audio-x-generic";
      terminal = true;
      categories = [ "AudioVideo" "Audio" ];
      keywords = [ "radio" "broadcast" "stream" "dj" "playlist" ];
    })
  ];

  meta = {
    description = "Radio broadcasting from the terminal, made for screen reader users";
    homepage = "https://github.com/chasecichorz/station";
    mainProgram = "station";
    platforms = lib.platforms.linux;
  };
}
