# rsgames.nix: the recipe that installs the RS Games client on NixOS.
#
# RS Games (rsgames.org) is a set of accessible online games for blind
# players. This takes the official Linux build from the RS Games release
# page on GitHub, a ready-made program with its own libraries inside, and
# makes it run on NixOS:
#   - It is started through nix-ld (which Sona turns on), with the few
#     libraries it expects from the system but does not bring: Wayland,
#     OpenGL, xcb and drm.
#   - Its own copy of the ALSA sound library is left out, so it uses
#     NixOS's. Its own copy can't read NixOS's settings that send ALSA sound
#     to PipeWire, and crashed at startup when it opened the sound card.
#   - It speaks through Speech Dispatcher, with the "speechd" Python module,
#     which the download doesn't include (on other Linux systems it comes
#     from python3-speechd). Without it RS Games is silent, so its menus
#     never speak. NixOS's copy of the module is added next to its own.
#   - Its sound_lib hands file names to the BASS sound library as wide
#     (Windows-style) text, which BASS on Linux reads as just "/", so every
#     sound and the music loaded as nothing. sound_lib is sealed inside the
#     program, so the fix goes in front of BASS instead: a small stand-in
#     libbass.so (rsgames/bass-filenames.c) passes every call to the real
#     BASS, turning file names into normal text on the way.
#   - Voice chat uses the TeamSpeak engine inside it, which reaches the
#     microphone through PipeWire's PulseAudio service.
# Its settings and logs go in ~/.ZGP.

{
  lib,
  stdenv,
  fetchurl,
  writeShellScript,
  symlinkJoin,
  wayland,
  libglvnd,
  libdrm,
  libxcb,
  alsa-lib,
  speechd,
  python3,
}:

let
  version = "2.3";

  # The system libraries it needs, in one folder for nix-ld.
  libs = symlinkJoin {
    name = "rsgames-libs";
    paths = map lib.getLib [ wayland libglvnd libdrm libxcb alsa-lib ];
  };
in
stdenv.mkDerivation {
  pname = "rsgames";
  inherit version;

  # When there is a new version, change "version" above, set the hash to ""
  # and rebuild, and Nix prints the new one.
  src = fetchurl {
    url = "https://github.com/rsgames-zgp/rsgames-client-releases/releases/download/v${version}/rsg-linux-x86_64.tar.gz";
    hash = "sha256-ZHxAnTkUzhgeZhmLJKpsAYF944/noskdKTfm1EmFfD4=";
  };

  # The program finds its parts through the folder it is in, so it is
  # copied as it is. The only thing built is the BASS stand-in.
  buildPhase = ''
    runHook preBuild
    bass=_internal/sound_lib/lib/x64
    mv $bass/libbass.so $bass/libbass-real.so
    $NM -D --defined-only $bass/libbass-real.so | awk '$2 == "T" { print $3 }' > bass-functions
    sh ${./rsgames/make-passthrough.sh} bass-functions > bass-passthrough.c
    $CC -shared -fPIC -O2 -o $bass/libbass.so ${./rsgames/bass-filenames.c} bass-passthrough.c -ldl
    rm bass-functions bass-functions.bass bass-passthrough.c
    runHook postBuild
  '';
  dontPatchELF = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    mkdir -p $out/share/rsgames
    cp -r . $out/share/rsgames/
    # NixOS's ALSA library is used instead (see the top of this file).
    rm -f $out/share/rsgames/_internal/libasound.so.2
    # Speech (see the top of this file).
    mkdir -p $out/share/rsgames/_internal/speechd
    for f in __init__.py client.py paths.py; do
      install -m644 ${speechd}/${python3.sitePackages}/speechd/$f $out/share/rsgames/_internal/speechd/$f
    done

    mkdir -p $out/bin
    cat > $out/bin/rsgames <<EOF
    #!${stdenv.shell}
    # Started through nix-ld, with the libraries it needs added to the ones
    # nix-ld already gives every downloaded program.
    export NIX_LD_LIBRARY_PATH="${libs}/lib:\''${NIX_LD_LIBRARY_PATH:-/run/current-system/sw/share/nix-ld/lib}"
    exec $out/share/rsgames/rsg "\$@"
    EOF
    chmod 755 $out/bin/rsgames

    # A menu entry, under Games.
    mkdir -p $out/share/applications
    cat > $out/share/applications/rsgames.desktop <<EOF
    [Desktop Entry]
    Type=Application
    Name=RS Games
    Comment=Accessible online games for blind players
    Exec=rsgames
    TryExec=rsgames
    Terminal=false
    Categories=Game;
    EOF
    runHook postInstall
  '';

  meta = {
    description = "RS Games client: accessible online games for blind players";
    homepage = "https://rsgames.org";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "rsgames";
  };
}
