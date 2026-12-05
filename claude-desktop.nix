# claude-desktop.nix: the recipe that installs the Claude desktop app on NixOS.
#
# Claude Desktop is Anthropic's own app for Claude: Chat and Claude Code in
# a window, instead of the web page or the terminal. Anthropic makes it for
# Ubuntu and Debian only (a beta, code.claude.com/docs/en/desktop-linux),
# as a .deb package in its own package list. This takes that official
# package and makes it run on NixOS:
#   - The programs inside are pointed at NixOS's copies of the libraries
#     they need (autoPatchelfHook).
#   - The app looks for a dozen things at the fixed places Ubuntu keeps
#     them, such as /usr/bin/qemu-system-x86_64, /usr/share/OVMF,
#     /usr/bin/busctl, /usr/bin/secret-tool, /bin/ps and its own menu entry
#     in /usr/share/applications. NixOS has none of those places. So the
#     app is started inside a small Ubuntu-style folder layout (an "FHS
#     environment", buildFHSEnv) where they all exist. Your home folder,
#     sound, the desktop and the rest of the computer are the same inside
#     it as outside.
#   - Cowork, the part that runs long tasks in a virtual machine, needs
#     QEMU, its OVMF firmware and virtiofsd. They are in that layout too.
#     It also needs /dev/kvm and /dev/vhost-vsock, which NixOS lets every
#     logged-in person use.
#   - The app writes its own location into things it sets up for you: the
#     "open at login" entry, and the helper for the Claude browser
#     extension. That location has to stay the same from one version to the
#     next, and be there outside the layout too. So the app runs from
#     /opt/claude-desktop, and sona.nix makes /opt/claude-desktop on the
#     computer itself lead to the same program.
#   - It is told to turn its screen reader support on at once
#     (--force-renderer-accessibility), so Linda can read it from the first
#     window.
#   - The package's install script is for Ubuntu (it adds Anthropic's
#     package list to apt) and isn't run. The one useful thing it does,
#     telling the desktop about .mcpb, .dxt and .skill files, is done here.
# The app saves your sign-in in the desktop's keyring (GNOME Keyring, which
# Sona has). With automatic login the keyring has a blank password, so it
# opens without asking (sona-keyring, in sona-tools).
#
# The app doesn't update itself on Linux. A new version arrives when the
# version and hash below change.

{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,   # points the programs at NixOS's copies of the libraries they need
  dpkg,               # unpacks the .deb file
  makeShellWrapper,   # makes the starter, as a script
  buildFHSEnv,       # the Ubuntu-style folder layout the app runs in
  runCommand,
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
  git,
  procps,
  systemd,
  desktop-file-utils,
  qemu_kvm,
  OVMF,
  virtiofsd,
}:

let
  # When there is a new version, change "version" and set the hash to ""
  # and rebuild, and Nix prints the new one. The newest version is the last
  # line this prints:
  #   curl -s https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/main/binary-amd64/Packages | grep '^Version' | sort -V
  version = "18.19841.1";

  # Where the app runs from (see the top of this file).
  home = "/opt/claude-desktop";

  # QEMU's firmware, where Ubuntu's ovmf package has it.
  ovmf = runCommand "claude-desktop-ovmf" { } ''
    mkdir -p $out/share/OVMF
    ln -s ${OVMF.fd}/FV/OVMF_CODE.fd ${OVMF.fd}/FV/OVMF_VARS.fd $out/share/OVMF/
  '';

  # The app itself, unpacked and pointed at NixOS's libraries.
  unwrapped = stdenv.mkDerivation {
  pname = "claude-desktop-unwrapped";
  inherit version;

  src = fetchurl {
    url = "https://downloads.claude.ai/claude-desktop/apt/stable/pool/main/c/claude-desktop/claude-desktop_${version}_amd64.deb";
    hash = "sha256-4oakiXFUuHA/8/+Cy6CaQM+eyKgJcGSwahXOqfTiSVk=";
  };

  nativeBuildInputs = [ autoPatchelfHook dpkg makeShellWrapper wrapGAppsHook3 ];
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

  # The starter used inside the layout. It is made for the program here,
  # then pointed at the same program in ${home}.
  postFixup = ''
    makeShellWrapper $out/lib/claude-desktop/claude-desktop $out/bin/claude-desktop \
      "''${gappsWrapperArgs[@]}" \
      --add-flags --force-renderer-accessibility
    substituteInPlace $out/bin/claude-desktop \
      --replace-fail "$out/lib/claude-desktop/claude-desktop" "${home}/claude-desktop"
  '';
  };

  meta = {
    description = "Claude Desktop: Anthropic's app for Claude, with Chat, Cowork and Claude Code";
    homepage = "https://claude.ai";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "claude-desktop";
  };
in
buildFHSEnv {
  pname = "claude-desktop";
  inherit version meta;

  # What Ubuntu would have installed next to the app. Each of these is
  # something the app looks for at a fixed place or calls by name.
  targetPkgs = pkgs: [
    unwrapped
    # Cowork's virtual machine.
    qemu_kvm ovmf virtiofsd
    # busctl (asks the desktop what it supports), secret-tool (reads a
    # browser's saved sign-ins when you import from it),
    # update-desktop-database, ps and pgrep.
    systemd libsecret desktop-file-utils procps
    # Opening links, moving files to the trash, and the tools Claude Code
    # sessions use.
    xdg-utils glib bubblewrap socat openssh git
  ];

  runScript = "${unwrapped}/bin/claude-desktop";
  extraBwrapArgs = [ "--ro-bind ${unwrapped}/lib/claude-desktop ${home}" ]
    # The layout shows only some of the computer's /etc. These are more
    # settings folders and files the app, and the terminal and Claude Code
    # sessions inside it, read. Among them is /etc/claude-code, which makes
    # Claude Code screen reader friendly on Sona. One the computer doesn't
    # have is a link to nothing, which reads as "not there".
    ++ map (name: "--symlink /.host-etc/${name} /etc/${name}") [
      "claude-code" "claude-desktop" "codex" "sona" "speech-dispatcher"
      "xdg" "chromium" "opt" "set-environment" "environment.d" "inputrc"
      "nanorc" "gitconfig" "terminfo" "locale.conf" "hostname"
      "machine-info" "lsb-release" "services" "protocols" "host.conf"
      "gai.conf" "subuid" "subgid" "fuse.conf" "pipewire" "dbus-1" "X11"
      "systemd" "udev" "cups" "printcap" "nixos" "NIXOS"
    ];

  # The menu entry, icons and file types, for the desktop.
  extraInstallCommands = ''
    mkdir -p $out/share
    for d in applications icons pixmaps mime; do
      ln -s ${unwrapped}/share/$d $out/share/$d
    done
  '';

  # For sona.nix, which makes ${home} on the computer itself.
  passthru = { inherit unwrapped home; };
}
