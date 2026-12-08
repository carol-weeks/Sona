# virtual-cables.nix: the recipe that builds your Virtual Cables app for NixOS.
#
# The app's own files are in the virtual-cables folder next to this file, so
# this recipe needs nothing from the internet.

{
  lib,
  stdenv,
  python3,            # the Python the app runs on
  gtk3,               # the window toolkit the app uses
  gobject-introspection,
  wrapGAppsHook3,     # makes a small starter so Python can find GTK
  pipewire,           # gives pw-loopback, which makes the cables
  pulseaudio,         # gives pactl, which the app uses to list sound devices
  pavucontrol,        # the full sound settings window (Control+P in the app)
  ffmpeg,             # sends a cable to an Icecast server ("Send to Icecast")
}:

let
  # Python with the GTK bindings (PyGObject) added in.
  python = python3.withPackages (ps: [ ps.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "virtual-cables";
  version = "2026.12.07";

  # The app's files, from the folder next to this file.
  src = ./virtual-cables;

  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 python ];

  # Nothing to compile: it is one Python script.
  dontBuild = true;

  installPhase = ''
    # The program itself.
    install -Dm755 virtual-cables $out/bin/virtual-cables
    # Its menu entry, so it shows up in the menu.
    install -Dm644 virtual-cables.desktop $out/share/applications/virtual-cables.desktop
    # The background services that keep each cable running. They pointed at
    # /usr/bin on Arch, so they are changed to point at this package.
    for unit in virtual-cable@ virtual-cable-listen@ virtual-cable-feed@ virtual-cable-stream@; do
      install -Dm644 $unit.service $out/lib/systemd/user/$unit.service
      substituteInPlace $out/lib/systemd/user/$unit.service \
        --replace-fail /usr/bin/virtual-cables $out/bin/virtual-cables
    done
  '';

  # Tell the starter where pw-loopback, pactl, pavucontrol and ffmpeg are,
  # so the app finds them even when it is started by a background service.
  # (The full ffmpeg: the small one cannot record from the sound system.)
  preFixup = ''
    gappsWrapperArgs+=(--prefix PATH : ${lib.makeBinPath [ pipewire pulseaudio pavucontrol ffmpeg ]})
  '';

  # Change "#!/usr/bin/python3" on the first line to the Python above.
  postFixup = ''
    sed -i '1s|.*|#!${python}/bin/python3|' $out/bin/.virtual-cables-wrapped
  '';

  meta = {
    description = "Manage PipeWire virtual audio cables, like VB-Audio Cable";
    platforms = lib.platforms.linux;
    mainProgram = "virtual-cables";
  };
}
