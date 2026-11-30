# teamtalk.nix: the recipe that installs TeamTalk 5 on NixOS.
#
# NixOS has no TeamTalk package, so this takes BearWare's official Linux
# download (the Ubuntu 26 build) and makes it run on NixOS.
#
# Why TeamTalk brings its own Qt: with NixOS's Qt 6.12.0, TeamTalk crashes
# when the screen reader reads some of its windows (a text field at startup,
# the Alt menu). The crash is in Qt 6.12.0's accessibility code. So TeamTalk
# gets Ubuntu's own Qt 6.11.2 libraries, the Qt it was made for, and only
# TeamTalk uses them. The rest of the system keeps NixOS's Qt.
#
# The Ubuntu files come from snapshot.ubuntu.com, which keeps every file
# forever, so these links keep working after Ubuntu moves on to a newer Qt.

{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,   # points the programs at NixOS's copies of the libraries they need
  dpkg,               # unpacks Ubuntu's .deb files
  makeWrapper,
  coreutils,          # mkdir and cp for the starter, so it works even with no PATH
  # What TeamTalk and Ubuntu's Qt need from NixOS:
  glib, icu, pcre2, double-conversion, zstd, libb2, md4c, brotli,
  freetype, fontconfig, harfbuzz, graphite2, libpng, libjpeg, zlib,
  libxkbcommon, dbus, at-spi2-core, liburing, libproxy,
  libGL, libdrm, libglvnd, wayland, mesa,
  libxml2, openssl, alsa-lib, libpulseaudio, speechd, ffmpeg,
  systemdLibs, util-linux,
  libx11, libxcb, libxrender, libxext, libsm, libice, libxau, libxdmcp,
  libxscrnsaver, libxrandr, libxcb-util,
  libxcb-wm, libxcb-image, libxcb-keysyms, libxcb-render-util, libxcb-cursor,
}:

let
  version = "5.23";
  qtVersion = "6.11.2";

  # Ubuntu's Qt 6.11.2, one .deb per part. The hash is each file's
  # fingerprint, so Nix notices if a download is ever different.
  snapshot = "https://snapshot.ubuntu.com/ubuntu/20261129T000000Z/pool/universe/q";
  ubuntuQt = map (d: fetchurl { url = "${snapshot}/${d.dir}/${d.file}"; inherit (d) hash; }) [
    { dir = "qt6-base"; file = "libqt6core6t64_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-PxCwmcYVH9+aZdlKITZk5pPB02Ixcw8pD95ah0Ffydw="; }
    { dir = "qt6-base"; file = "libqt6dbus6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-NHRWdSJqJwOKoLWc6XG7cb42BqCsf5bs++FghZAdhMo="; }
    { dir = "qt6-base"; file = "libqt6gui6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-n6vQK5lrVE9XqFqcqycX8+qMSWWtFqBPJgVwCSfc/gk="; }
    { dir = "qt6-base"; file = "libqt6network6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-HlSRRp3J4LV76TL/9EL5nFPTcfolpU66eQDxRquy5gw="; }
    { dir = "qt6-base"; file = "libqt6opengl6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-Bls3NpSo+AEl8d/h79vNub/K9DS1t4a+Ha1GveeJ5kQ="; }
    { dir = "qt6-base"; file = "libqt6widgets6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-EkTODg7QVo4OHwBu8nVmfNysxXiW0MZO0AsFpHxLbO4="; }
    { dir = "qt6-base"; file = "libqt6xml6_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-MGJr2Gpqi1bBucD98gY2WjXokjQ6Bbv3L4ffeIunHpw="; }
    { dir = "qt6-base"; file = "qt6-qpa-plugins_6.11.2+dfsg-8_amd64.deb"; hash = "sha256-ZS25PG2viAbuPYqVIsIlEny4uMPtIpHM3WAz0LoJNoE="; }
    { dir = "qt6-multimedia"; file = "libqt6multimedia6_6.11.2-3_amd64.deb"; hash = "sha256-GB6NFrSNi9bTXiFbDtMk0duragv+feVouIcpXB9V/9k="; }
    { dir = "qt6-multimedia"; file = "libqt6multimediawidgets6_6.11.2-3_amd64.deb"; hash = "sha256-xWIlIjVk0hD1l6JzzuJZ6mmEoqsQkj4PyhzV1KEWKVg="; }
    { dir = "qt6-svg"; file = "libqt6svg6_6.11.2-2_amd64.deb"; hash = "sha256-CeeKSJ/TCrVG+5FJhrK1lUopNGQlBCC2cH8DHs3r4Kk="; }
    { dir = "qt6-speech"; file = "libqt6texttospeech6_6.11.2-2_amd64.deb"; hash = "sha256-VtQgFMeHeKZNRRV4HRbqZDC5VBN4iAehzt5/qTMcefE="; }
    # TeamTalk's own spoken announcements, through speech-dispatcher.
    { dir = "qt6-speech"; file = "qt6-speech-speechd-plugin_6.11.2-2_amd64.deb"; hash = "sha256-iBLCbE6Z+AfjDIEtkOylQxD7rZtO9/0sHGgR9ZwqPrw="; }
  ];
in
stdenv.mkDerivation {
  pname = "teamtalk";
  inherit version;

  # The official download from bearware.dk. When you update the version, set
  # the hash to "" and rebuild, and Nix prints the new one.
  src = fetchurl {
    url = "https://bearware.dk/teamtalk/v${version}/teamtalk-v${version}-ubuntu26-x86_64.tgz";
    hash = "sha256-wqzjrNVsOcTjJ1J+6xdWFlfvdWxGe1gQQBdb8c3YEcM=";
  };

  nativeBuildInputs = [ autoPatchelfHook dpkg makeWrapper ];
  buildInputs = [
    stdenv.cc.cc.lib
    glib icu pcre2 double-conversion zstd libb2 md4c brotli
    freetype fontconfig harfbuzz graphite2 libpng libjpeg zlib
    libxkbcommon dbus at-spi2-core liburing libproxy
    libGL libdrm libglvnd wayland mesa
    libxml2 openssl alsa-lib libpulseaudio speechd ffmpeg
    systemdLibs util-linux
    libx11 libxcb libxrender libxext libsm libice libxau libxdmcp
    libxscrnsaver libxrandr libxcb-util
    libxcb-wm libxcb-image libxcb-keysyms libxcb-render-util libxcb-cursor
  ];

  # Some Qt plugins TeamTalk never uses (for phones, kiosks and video) want
  # libraries NixOS names differently. They are left as they are.
  autoPatchelfIgnoreMissingDeps = true;
  dontBuild = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall

    # Ubuntu's Qt, unpacked into a folder of its own.
    mkdir -p ubuntu
    for deb in ${lib.concatStringsSep " " ubuntuQt}; do
      dpkg-deb -x "$deb" ubuntu
    done
    mkdir -p $out/lib/qt6
    cp -a ubuntu/usr/lib/x86_64-linux-gnu/libQt6*.so* $out/lib/
    cp -a ubuntu/usr/lib/x86_64-linux-gnu/qt6/plugins $out/lib/qt6/plugins

    # Everything from the download's client folder: the program, its sound
    # files, help, translations and default settings.
    mkdir -p $out/share/teamtalk5 $out/libexec
    cp -r client/help client/languages client/sounds client/README \
          client/TeamTalk5.ini.default client/TeamTalk5.ini $out/share/teamtalk5/
    install -Dm755 client/teamtalk5 $out/libexec/teamtalk5
    install -Dm755 client/libTeamTalk5.so $out/lib/libTeamTalk5.so
    install -Dm644 License.txt $out/share/licenses/teamtalk/LICENSE

    # TeamTalk looks for its languages, sounds, help and default settings in
    # the folder the program is in, not in ~/.tt5. Link them in next to it.
    for d in languages sounds help TeamTalk5.ini.default; do
      ln -s $out/share/teamtalk5/$d $out/libexec/$d
    done

    runHook postInstall
  '';

  # The starter. Qt is told to load only Ubuntu's Qt plugins, never NixOS's
  # Qt 6.12 ones. Like the Arch package, it copies the sounds and settings
  # into ~/.tt5 the first time and runs TeamTalk from there, so your
  # settings stay in ~/.tt5.
  postFixup = ''
    makeWrapper $out/libexec/teamtalk5 $out/bin/teamtalk5 \
      --set QT_PLUGIN_PATH $out/lib/qt6/plugins \
      --set QT_QPA_PLATFORM_PLUGIN_PATH $out/lib/qt6/plugins/platforms \
      --set QT_QPA_PLATFORMTHEME generic \
      --unset QML2_IMPORT_PATH \
      --unset NIXPKGS_QT6_QML_IMPORT_PATH \
      --run 'if [ ! -d "$HOME/.tt5" ]; then ${coreutils}/bin/mkdir -p "$HOME/.tt5"; ${coreutils}/bin/cp -r '"$out"'/share/teamtalk5/. "$HOME/.tt5/"; ${coreutils}/bin/chmod -R u+w "$HOME/.tt5"; fi; cd "$HOME/.tt5"'
    # The short name the Arch package has.
    ln -s teamtalk5 $out/bin/tt5

    # A menu entry, so TeamTalk shows up in the desktop's menu. It starts
    # teamtalk5 by name, so it always runs the TeamTalk that is installed now,
    # even if the menu remembered an older copy.
    mkdir -p $out/share/applications
    cat > $out/share/applications/teamtalk.desktop <<EOF
    [Desktop Entry]
    Type=Application
    Name=TeamTalk 5
    Comment=Voice and text chat
    Exec=teamtalk5
    TryExec=teamtalk5
    Terminal=false
    StartupNotify=true
    Categories=Network;Chat;
    EOF
  '';

  meta = {
    description = "TeamTalk 5 voice conferencing client, with Ubuntu's Qt ${qtVersion}";
    homepage = "https://bearware.dk";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "teamtalk5";
  };
}
