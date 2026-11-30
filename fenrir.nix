# fenrir.nix: the recipe for Fenrir, the console screen reader.
#
# NixOS's "fenrir" package is an unrelated tool, so Fenrir is built here
# from Storm Dragon's source on git.stormux.org. It is written in Go, and
# uses libevdev (the keyboard), libvterm and X11, and ALSA.
#
# Fenrir looks for its sounds and scripts in /usr/share, which NixOS
# doesn't have, so those paths are pointed at this package. Its settings
# go in /etc/fenrirscreenreader (sona.nix copies them there the first time,
# so they can be changed).
#
# To update: change "rev" to the newest commit, set both hashes to "" and
# rebuild; Nix prints the right ones.

{
  lib,
  buildGoModule,
  fetchgit,
  pkg-config,
  libevdev,
  libx11,
  libvterm-neovim,
  alsa-lib,
}:

buildGoModule (finalAttrs: {
  pname = "fenrir";
  version = "2026.10.31-unstable-2026-11-08";

  src = fetchgit {
    url = "https://git.stormux.org/storm/fenrir.git";
    rev = "def1a202362f6117dee1555619af84bb1e44165a";
    hash = "sha256-qccjP9wOhuovSjYiTa6fVTIoBphNrxr/Nlz7LCGyfa8=";
  };
  vendorHash = "sha256-BCSB7EAmz1rPG9WFok9nVCt0Aldv/CmdkQr9Sd9Zak4=";

  subPackages = [ "cmd/fenrir" ];

  nativeBuildInputs = [ pkg-config ];
  buildInputs = [ libevdev libx11 libvterm-neovim alsa-lib ];

  # Its tests need a console, keyboards and a sound server.
  doCheck = false;

  postPatch = ''
    for f in $(grep -rl -e /usr/share/fenrirscreenreader -e /usr/share/sounds/fenrir --include='*.go' --include='*.toml' .); do
      substituteInPlace "$f" \
        --replace-quiet /usr/share/sounds/fenrirscreenreader "$out/share/sounds/fenrirscreenreader" \
        --replace-quiet /usr/share/sounds/fenrir "$out/share/sounds/fenrirscreenreader" \
        --replace-quiet /usr/share/fenrirscreenreader "$out/share/fenrirscreenreader"
    done
  '';

  postInstall = ''
    mkdir -p $out/etc/fenrirscreenreader $out/share/sounds/fenrirscreenreader $out/share/fenrirscreenreader
    cp -r config/settings config/keyboard config/punctuation $out/etc/fenrirscreenreader/
    cp -r config/sound/. $out/share/sounds/fenrirscreenreader/
    cp -r config/scripts $out/share/fenrirscreenreader/
    install -Dm644 docs/fenrir.1 $out/share/man/man1/fenrir.1
  '';

  meta = {
    description = "Console screen reader for Linux";
    homepage = "https://git.stormux.org/storm/fenrir";
    license = lib.licenses.gpl3Only;
    platforms = lib.platforms.linux;
    mainProgram = "fenrir";
  };
})
