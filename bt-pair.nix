# bt-pair.nix: Sona Bluetooth Pairing, by Carol Weeks
# (github.com/carol-weeks/sona-bt-pair). Its source is the "sona-bt-pair"
# input in flake.nix; to bring a new version into Sona, run
#     nix flake update sona-bt-pair
# in this folder, check that this file still builds it, and commit
# flake.lock.
#
# It is under the GNU Affero General Public License, version 3: it stays in
# Carol's own repository, Sona only builds it, and her LICENSE and README
# go with it (share/doc/sona-bt-pair).
#
# What it gives:
#   sona-bt-pair           the pairing helper (a BlueZ agent): when a device
#                          asks to pair, it says the name and the code aloud
#                          and asks in an ordinary window (Enter yes, Escape
#                          no). sona.nix starts it at login.
#   sona-bt-pair-now       get ready to pair: Bluetooth on, the helper
#                          running, this computer visible for 3 minutes.
#   sona-bt-pair --window  its window: "Pair a new device" and "Your phone
#                          on this computer" (iPhone and Android).
#
# What Sona changes (so Carol can take what she likes):
#   bt-pair-phone.patch    --phone opens the window at "Your phone on this
#                          computer" (Sona Manager's Bluetooth page uses it).
#   bt-pair-sona-message.patch
#                          when the iPhone screen can't be offered, the
#                          message says where Sona switches it on (for Sona
#                          only; not one for Carol).
{ lib, stdenv, python3, gtk3, gobject-introspection, wrapGAppsHook3,
  speechd, procps, util-linux, bluez, gnused, coreutils, uxplay, scrcpy,
  android-tools, src }:

let
  python = python3.withPackages (p: [ p.pygobject3 ]);
in
stdenv.mkDerivation {
  pname = "sona-bt-pair";
  version = "1.2-unstable-${src.lastModifiedDate or "0"}";
  inherit src;
  patches = [ ./bt-pair-phone.patch ./bt-pair-sona-message.patch ];
  nativeBuildInputs = [ wrapGAppsHook3 gobject-introspection ];
  buildInputs = [ gtk3 python ];
  dontBuild = true;
  installPhase = ''
    runHook preInstall
    install -Dm755 sona-bt-pair.py $out/bin/sona-bt-pair
    substituteInPlace $out/bin/sona-bt-pair \
      --replace-fail "#!/usr/bin/env python3" "#!${python}/bin/python3"
    install -Dm644 phone_link.py $out/lib/sona-bt-pair/phone_link.py
    install -Dm755 pair-now.sh $out/bin/sona-bt-pair-now
    substituteInPlace $out/bin/sona-bt-pair-now \
      --replace-fail "#!/usr/bin/env bash" "#!${stdenv.shell}" \
      --replace-fail "@helper@" "$out/bin/sona-bt-pair"
    install -Dm644 LICENSE $out/share/doc/sona-bt-pair/LICENSE
    install -Dm644 README.md $out/share/doc/sona-bt-pair/README.md
    runHook postInstall
  '';
  preFixup = ''
    # Speech, the pairing tools, UxPlay (the iPhone screen) and scrcpy and
    # adb (the Android screen). The system's own come first.
    gappsWrapperArgs+=(--suffix PATH : ${lib.makeBinPath [ speechd procps util-linux bluez uxplay scrcpy android-tools ]})
    # sona-bt-pair-now is a plain script: the same tools after the system's.
    sed -i "2i export PATH=\"\$PATH:${lib.makeBinPath [ procps util-linux bluez speechd gnused coreutils ]}\"" $out/bin/sona-bt-pair-now
  '';
  meta = {
    description = "Accessible Bluetooth pairing, and your phone's screen, sound and keyboard on this computer";
    homepage = "https://github.com/carol-weeks/sona-bt-pair";
    license = lib.licenses.agpl3Only;
    mainProgram = "sona-bt-pair";
  };
}
