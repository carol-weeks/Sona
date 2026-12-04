# claude-desktop.nix: the recipe that installs the Claude desktop app on NixOS.
#
# Claude Desktop is Anthropic's own app for Claude: Chat and Claude Code in
# a window, instead of the web page or the terminal. Anthropic makes it for
# Ubuntu and Debian only (a beta, code.claude.com/docs/en/desktop-linux),
# as a .deb package in its own package list. This takes that official
# package and makes it run on NixOS:
#   - The programs inside are pointed at NixOS's copies of the libraries
#     they need (autoPatchelfHook).
#   - The starter adds the small tools the app calls by name, which Ubuntu
#     installs next to it: xdg-open, gio (to move files to the trash),
#     bubblewrap, socat and ssh.
#   - It is told to turn its screen reader support on at once
#     (--force-renderer-accessibility), so Linda can read it from the first
#     window.
#   - The package's install script is for Ubuntu (it adds Anthropic's
#     package list to apt) and isn't run. The one useful thing it does,
#     telling the desktop about .mcpb, .dxt and .skill files, is done here.
# The app saves your sign-in in the desktop's keyring (GNOME Keyring, which
# Sona has).
#
# What doesn't work: Cowork. It runs its tasks in a virtual machine and
# expects QEMU and its firmware where Ubuntu keeps them.
#
# The app doesn't update itself on Linux. A new version arrives when the
# version and hash below change.

{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,   # points the programs at NixOS's copies of the libraries they need
  dpkg,               # unpacks the .deb file
  makeWrapper,
  wrapGAppsHook3,     # the settings GTK programs need (file dialogs, icons)
  alsa-lib,
  at-spi2-atk,
  at-spi2-core,
  cairo,
  cups,
  dbus,
  expat,
  glib,
  gtk3,
  libdrm,
  libgbm,
  libGL,
  libnotify,
  libsecret,
  libuuid,
  libxkbcommon,
  nspr,
  nss,
  pango,
  pipewire,
  libseccomp,
  libcap_ng,
  libpulseaudio,
  libayatana-appindicator,
  systemdLibs,
  vulkan-loader,
  libx11,
  libxcb,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxrandr,
  libxtst,
  xdg-utils,
  bubblewrap,
  socat,
  openssh,
}:

let
  # When there is a new version, change "version" and set the hash to ""
  # and rebuild, and Nix prints the new one. The newest version is the last
  # line this prints:
  #   curl -s https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/main/binary-amd64/Packages | grep '^Version' | sort -V
  version = "18.19841.1";
in
stdenv.mkDerivation {
  pname = "claude-desktop";
  inherit version;

  src = fetchurl {
    url = "https://downloads.claude.ai/claude-desktop/apt/stable/pool/main/c/claude-desktop/claude-desktop_${version}_amd64.deb";
    hash = "sha256-4oakiXFUuHA/8/+Cy6CaQM+eyKgJcGSwahXOqfTiSVk=";
  };

  nativeBuildInputs = [ autoPatchelfHook dpkg makeWrapper wrapGAppsHook3 ];
  buildInputs = [
    stdenv.cc.cc.lib
    alsa-lib at-spi2-atk at-spi2-core cairo cups dbus expat glib gtk3
    libdrm libgbm libnotify libsecret libuuid libxkbcommon nspr nss pango
    systemdLibs pipewire libseccomp libcap_ng
    libx11 libxcb libxcomposite libxdamage libxext libxfixes libxrandr libxtst
  ];
  # Libraries the app only looks for once it is running.
  runtimeDependencies = map lib.getLib [
    systemdLibs libGL libnotify libsecret libayatana-appindicator
    pipewire libpulseaudio vulkan-loader
  ];

  dontBuild = true;
  dontStrip = true;
  # One starter, made below, instead of one around every program inside.
  dontWrapGApps = true;

  unpackPhase = ''
    runHook preUnpack
    # Not "dpkg-deb -x": one file inside is marked to run as root, which
    # isn't allowed in a build. It is unpacked as an ordinary file.
    dpkg-deb --fsys-tarfile $src | tar -x --no-same-permissions --no-same-owner
    runHook postUnpack
  '';

  installPhase = ''
    runHook preInstall

    mkdir -p $out/lib $out/share
    cp -r usr/lib/claude-desktop $out/lib/claude-desktop
    cp -r usr/share/applications usr/share/icons usr/share/pixmaps $out/share/

    # What the package's install script would do for .mcpb, .dxt and .skill
    # files.
    install -Dm644 $out/lib/claude-desktop/resources/linux-mime/com.anthropic.Claude.xml \
      $out/share/mime/packages/com.anthropic.Claude.xml

    runHook postInstall
  '';

  # The starter. The app finds its parts through the folder it is in, so it
  # stays in lib/claude-desktop and the starter runs it from there.
  postFixup = ''
    makeWrapper $out/lib/claude-desktop/claude-desktop $out/bin/claude-desktop \
      "''${gappsWrapperArgs[@]}" \
      --suffix PATH : ${lib.makeBinPath [ xdg-utils glib bubblewrap socat openssh ]} \
      --add-flags --force-renderer-accessibility
  '';

  meta = {
    description = "Claude Desktop: Anthropic's app for Claude, with Chat and Claude Code";
    homepage = "https://claude.ai";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "claude-desktop";
  };
}
