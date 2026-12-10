# barnard.nix: the recipe for Barnard, a talking-friendly terminal client
# for Mumble voice chat.
#
# NixOS doesn't have Barnard, so it is built here from Storm Dragon's
# continuation of it on git.stormux.org (the original, by bmmcginty, has
# not changed since 2023). It is written in Go, and uses OpenAL for sound,
# Opus for Mumble's voice and RNNoise for noise suppression.
#
# To update: change "rev" to the newest commit, set both hashes to "" and
# rebuild; Nix prints the right ones.

{
  lib,
  buildGoModule,
  fetchgit,
  pkg-config,
  openal,
  libopus,
  opusfile,
  rnnoise,
  libogg,
  makeWrapper,
  sox,
  coreutils,
  runtimeShell,
}:

buildGoModule {
  pname = "barnard";
  version = "2026.09.29-unstable-2026-11-11";

  src = fetchgit {
    url = "https://git.stormux.org/storm/barnard.git";
    rev = "e5b3e15e61cbe8de420a1aafa002aba9088f3937";
    hash = "sha256-eFIxZ1uboH2IABumV/LMgycVP0sq40J9OwG27eIpNjI=";
  };
  vendorHash = "sha256-1OvqzzrVff866uipgm9uMI9jIPZ6UMfxE6pFS19SXZU=";

  # barnard itself and barnard-ui, as Barnard's own build-barnard.sh builds.
  subPackages = [ "." "cmd/barnard-ui" ];

  # Sona's changes (barnard-notify.patch): the event sounds work, and a
  # chat message can never run as a command. Barnard's default notify
  # command put quotes around %what, so "$(...)" in someone's message ran
  # on the listener's computer; and barnard-sound.sh passed the message
  # through eval. The default command and the old saved one
  # (/usr/share/barnard/barnard-sound.sh, which NixOS does not have) now
  # point at the copy installed here.
  patches = [ ./barnard-notify.patch ];
  postPatch = ''
    substituteInPlace main.go config/notification_unix.go \
      --replace-fail "@soundScript@" "$out/share/barnard/barnard-sound.sh"
  '';

  nativeBuildInputs = [ pkg-config makeWrapper ];
  buildInputs = [ openal libopus opusfile libogg rnnoise ];

  # The sounds (sox's play); spoken notices are left off, because the
  # screen reader already reads Barnard's window (the script's notify=0
  # meant "on").
  postInstall = ''
    install -Dm755 extras/barnard-sound.sh $out/share/barnard/barnard-sound.sh
    substituteInPlace $out/share/barnard/barnard-sound.sh \
      --replace-fail "notify=0" "notify=" \
      --replace-fail "#!/bin/bash" "#!${runtimeShell}"
    wrapProgram $out/share/barnard/barnard-sound.sh \
      --prefix PATH : ${lib.makeBinPath [ sox coreutils ]}
  '';

  # Its tests need a sound card and a Mumble server.
  doCheck = false;

  meta = {
    description = "Terminal client for Mumble voice chat, made for screen reader users";
    homepage = "https://git.stormux.org/storm/barnard";
    license = lib.licenses.gpl2Only;
    platforms = lib.platforms.linux;
    mainProgram = "barnard";
  };
}
