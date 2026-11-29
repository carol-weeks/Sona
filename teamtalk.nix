# teamtalk.nix: the recipe that installs TeamTalk 5 on NixOS.
#
# NixOS has no TeamTalk package, so this takes BearWare's official Linux
# download (the Ubuntu 26 build) and makes it run on NixOS.

{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,   # points the program at NixOS's copies of the libraries it needs
  qt6,                # the Qt window toolkit TeamTalk is made with
  libX11,
  libXScrnSaver,      # gives libXss, which TeamTalk uses to notice when you are away
  openssl,
  alsa-lib,
  libpulseaudio,
  writeShellScript,
}:

let
  version = "5.23";
in
stdenv.mkDerivation {
  pname = "teamtalk";
  inherit version;

  # The official download from bearware.dk. The hash is the download's
  # fingerprint; when you update the version, set it to "" and rebuild, and
  # Nix prints the new one.
  src = fetchurl {
    url = "https://bearware.dk/teamtalk/v${version}/teamtalk-v${version}-ubuntu26-x86_64.tgz";
    hash = "sha256-wqzjrNVsOcTjJ1J+6xdWFlfvdWxGe1gQQBdb8c3YEcM=";
  };

  # wrapQtAppsHook makes a starter that tells Qt where its parts are,
  # including the Qt accessibility support your screen reader needs.
  nativeBuildInputs = [ autoPatchelfHook qt6.wrapQtAppsHook ];
  buildInputs = [
    qt6.qtbase
    qt6.qtmultimedia
    qt6.qtspeech        # TeamTalk's text-to-speech announcements
    libX11
    libXScrnSaver
    openssl
    alsa-lib
    libpulseaudio
    stdenv.cc.cc.lib    # libstdc++
  ];

  dontBuild = true;

  # TeamTalk is built for Ubuntu's Qt 6.10. With NixOS's Qt 6.12 it crashes at
  # startup when Qt loads the GTK theme plugin (also the portal one). Qt's own
  # plain theme works, and the screen reader support does not depend on it.
  qtWrapperArgs = [ "--set QT_QPA_PLATFORMTHEME generic" ];

  installPhase = ''
    # Everything from the download's client folder: the program, its sound
    # files, help, translations and default settings.
    mkdir -p $out/share/teamtalk5 $out/lib $out/libexec
    cp -r client/help client/languages client/sounds client/README \
          client/TeamTalk5.ini.default $out/share/teamtalk5/
    cp client/TeamTalk5.ini $out/share/teamtalk5/
    install -Dm755 client/teamtalk5 $out/libexec/teamtalk5
    install -Dm755 client/libTeamTalk5.so $out/lib/libTeamTalk5.so
    install -Dm644 License.txt $out/share/licenses/teamtalk/LICENSE

    # TeamTalk looks for its languages, sounds, help and default settings in
    # the folder the program is in, not in ~/.tt5. Link them in next to it.
    for d in languages sounds help TeamTalk5.ini.default; do
      ln -s $out/share/teamtalk5/$d $out/libexec/$d
    done
  '';

  # TeamTalk looks for its sounds and settings next to itself. Like the Arch
  # package, the starter copies them into ~/.tt5 the first time and runs
  # TeamTalk from there, so your settings stay in ~/.tt5. Your existing ~/.tt5
  # from Arch keeps working.
  postFixup = ''
    mkdir -p $out/bin
    cat > $out/bin/teamtalk5 <<EOF
    #!${stdenv.shell}
    if [ ! -d "\$HOME/.tt5" ]; then
      mkdir -p "\$HOME/.tt5"
      cp -r $out/share/teamtalk5/. "\$HOME/.tt5/"
      chmod -R u+w "\$HOME/.tt5"
    fi
    cd "\$HOME/.tt5"
    exec $out/libexec/teamtalk5 "\$@"
    EOF
    chmod 755 $out/bin/teamtalk5
    # The short names the Arch package has.
    ln -s teamtalk5 $out/bin/tt5

    # A menu entry, so TeamTalk shows up in the desktop's menu.
    mkdir -p $out/share/applications
    cat > $out/share/applications/teamtalk.desktop <<EOF
    [Desktop Entry]
    Type=Application
    Name=TeamTalk 5
    Comment=Voice and text chat
    Exec=$out/bin/teamtalk5
    Categories=Network;Chat;
    EOF
  '';

  meta = {
    description = "TeamTalk 5 voice conferencing client";
    homepage = "https://bearware.dk";
    license = lib.licenses.unfree;
    platforms = [ "x86_64-linux" ];
    mainProgram = "teamtalk5";
  };
}
