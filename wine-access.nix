# wine-access.nix: the recipe that builds Wine Access for NixOS.
#
# NixOS has no Wine Access package of its own, so this file tells Nix how to
# build it, the same job the PKGBUILD does on Arch. You never run this file
# yourself: flake.nix hands it to Nix, which builds it during
# "sudo nixos-rebuild switch".
#
# Lines that start with # are comments. Nix skips them, so they are only here
# to explain things to people.

# The list in curly brackets names the tools this recipe needs. Nix fills
# them in by itself.
{
  lib,             # small helper functions, used for the license and description
  stdenv,          # the normal C and C++ build setup
  fetchgit,        # downloads source code from a git server
  cmake,           # the build tool Wine Access uses
  pkg-config,      # finds libraries for cmake
  glib,            # GLib and GIO, which Wine Access uses to talk on D-Bus
  libxcb,          # X11 window positions
  wine,            # the Wine that Wine Access is built against (flake.nix picks which one)
  pkgsCross,       # cross compilers, which build real Windows programs on Linux
}:

let
  # The two Windows compilers: one for 64-bit Windows programs, one for 32-bit.
  # On Arch these come from the mingw-w64-gcc package.
  mingw64 = pkgsCross.mingw-msvcrt-x86_64.buildPackages.gcc;
  mingw32 = pkgsCross.mingw-msvcrt-i686.buildPackages.gcc;
in
stdenv.mkDerivation {
  pname = "wine-access";
  # The version, matching the git tag below. To update Wine Access, change
  # this and the tag, then put the new hash in (see the note at "hash").
  version = "2026.10.31";

  # Where the source code comes from: Storm's git server, at the release tag.
  src = fetchgit {
    url = "https://git.stormux.org/storm/wine-access.git";
    rev = "refs/tags/2026.10.31";
    # A fingerprint of the source. If the download ever differs from it, the
    # build stops, so nobody can swap the code behind your back. When you
    # update the version, set this to "" and run the rebuild: Nix fails and
    # prints the right hash to paste in.
    hash = "sha256-JOInfS0rE/NL3goQvhqz0/iPtPpcg2JsFh3bdBsQW30=";
  };

  # Tools needed while building.
  nativeBuildInputs = [ cmake pkg-config wine mingw64 mingw32 ];
  # Libraries the finished program uses.
  buildInputs = [ glib libxcb ];

  # Settings passed to cmake, the same ones the Arch PKGBUILD uses.
  cmakeFlags = [
    # Use Wine's compilers (winegcc), so the helper runs inside Wine.
    "-DCMAKE_TOOLCHAIN_FILE=../winelib-toolchain.cmake"
    # Install the helper into lib/exec/wine-access in the package, where
    # Linda's Wine Access add-on looks for it on NixOS.
    "-DCMAKE_INSTALL_LIBEXECDIR=libexec"
    "-DWINE_ACCESS_INSTALL_DIR:PATH=libexec/wine-access"
  ];

  # Wine builds break with this hardening flag, so it is switched off.
  hardeningDisable = [ "fortify" ];

  # After installing: make the launcher runnable and add the docs and the
  # Orca extension, as the Arch package does.
  postInstall = ''
    chmod 755 $out/libexec/wine-access/wine-access.exe
    install -Dm644 ../README.md $out/share/doc/wine-access/README.md
    mkdir -p $out/share/wine-access/orca/wine_access
    cp ../orca/wine_access/*.py $out/share/wine-access/orca/wine_access/
  '';

  # A short description, shown by tools that list packages.
  meta = {
    description = "Wine accessibility helper with MSAA, NVDA Controller and Tolk support for screen readers";
    homepage = "https://git.stormux.org/storm/wine-access";
    license = lib.licenses.lgpl21Plus;
    platforms = [ "x86_64-linux" ];
  };
}
