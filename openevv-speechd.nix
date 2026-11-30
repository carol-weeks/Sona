# openevv-speechd.nix: OpenEVV (the Eloquence voice) for Speech Dispatcher.
#
# Linda has OpenEVV built in. This builds OpenEVV's own Speech Dispatcher
# module (sd_openevv), so everything else that talks through Speech
# Dispatcher can use the same voice too: Fenrir on the text consoles, RS
# Games, TeamTalk's announcements, spd-say.
#
# It is built from exactly the OpenEVV source Linda uses (Linda's flake
# input), so the two always stay in step.

{
  lib,
  stdenv,
  pkg-config,
  python3,
  speechd,
  glib,
  src,
}:

stdenv.mkDerivation {
  pname = "openevv-speechd";
  version = "0-unstable";
  inherit src;

  nativeBuildInputs = [ pkg-config python3 ];
  buildInputs = [ speechd glib ];

  enableParallelBuilding = true;
  buildFlags = [ "speechd" ];

  installPhase = ''
    runHook preInstall
    make speechd-install \
      PREFIX=$out \
      SPEECHD_MODULEDIR=$out/libexec/speech-dispatcher-modules \
      SPEECHD_CONFDIR=$out/etc/speech-dispatcher/modules
    runHook postInstall
  '';

  meta = {
    description = "OpenEVV (Eloquence) output module for Speech Dispatcher";
    homepage = "https://github.com/Mudb0y/openevv";
    platforms = [ "x86_64-linux" ];
  };
}
