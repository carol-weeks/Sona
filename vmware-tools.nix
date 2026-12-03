# VMware's guest tools discs: what "Install VMware Tools" puts in a virtual
# machine's CD drive, so the guest gets its drivers, the right screen size,
# a shared clipboard and shared folders.
#
# On other systems VMware downloads these the first time one is needed, into
# its own folder. On NixOS that folder can't be written to, so the menu item
# did nothing useful. VMware publishes every disc at packages.vmware.com;
# they are fetched from there and put where VMware looks (see sona.nix).
#
# The names are the ones VMware's list (isoimages_manifest.txt) asks for.
# "frozen" discs are VMware's last ones for systems it no longer updates.
{ lib, runCommand, fetchurl, xorriso }:

let
  base = "https://packages.vmware.com/tools";
  disc = path: sha256: fetchurl { url = "${base}/${path}"; inherit sha256; };

  windowsVersion = "13.1.10-25901045";
  discs = {
    # Windows 10 and 11, and Windows Server, 64-bit.
    "windows.iso" = disc "releases/13.1.10/windows/VMware-tools-windows-${windowsVersion}.iso"
      "09s1wiyyl1zb5amd0d0252hqi1d3203fpdwjspb084i2f1s37nja";
    "windows.iso.sig" = disc "releases/13.1.10/windows/VMware-tools-windows-${windowsVersion}.iso.sig"
      "1w72gh61wvmkdyp5wy54bxdcrjpdi17xyp5hxca6z5zsqr0azy8b";
    # Windows Vista and Server 2008.
    "winVista.iso" = disc "frozen/windows/WindowsToolsVista/SP2/windows.iso"
      "8f1cc3181055891b98672f715e0ca7bbe4018960eae945d7a4b9f640c44c3d79";
    # Windows 2000, XP and Server 2003.
    "winPreVista.iso" = disc "frozen/windows/winPreVista.iso"
      "aab73d3ef4668beec725541c08c41042bb22fc86cd5563310fc170b952631d8a";
    # Windows 95, 98, Me and NT 4.
    "winPre2k.iso" = disc "frozen/windows/winPre2k.iso"
      "a17a11d65f841d213ffc2d6681acdf849c380e77055334c7a8127c1373991ebb";
    # Linux. (A current Linux usually has open-vm-tools in its own packages,
    # which is better; this disc is for the ones that don't.)
    "linux.iso" = disc "frozen/linux/linux.iso"
      "4e66b286b743d9cf788c487295b1dec3c6071d657674f650aadc23e8900758ff";
    # Very old Linux.
    "linuxPreGlibc25.iso" = disc "frozen/linux/linuxPreGlibc25.iso"
      "aef8f747bd9a6e84d139c57b8c1f8e87c83a9b9df69cd09602030190fec21973";
    # macOS, new and old.
    "darwin.iso" = disc "frozen/darwin/darwin.iso"
      "e0c96286f376b30e2c2362bd991709f0f6bc6ebd911be4056a58da8698c49236";
    "darwinPre15.iso" = disc "frozen/darwin/darwinPre15.iso"
      "ef33fc5d152fd9db27cac0b1f21160226dfa5e5b7a501ffa25818682f3b4aaa0";
    "freebsd.iso" = disc "frozen/freebsd/freebsd.iso"
      "75535f7e1362dd976d343c5aad4dbe0d297844fbd963de3936989edb0d927da9";
    "solaris.iso" = disc "frozen/solaris/solaris.iso"
      "4666b0adfec6636ecda60bfab889cbf28f06f77526442628a70789fd76823e70";
    "netware.iso" = disc "frozen/netware/netware.iso"
      "2c89993d811f5d90f7b0e2a286e9339907055e51ecb16f25509e5c4517326487";
  };

  # 32-bit Windows 7, 8 and 10: VMware's last tools for them are 12.4.9,
  # published as an installer and not as a disc, so a disc is made around it.
  windows32 = fetchurl {
    url = "${base}/releases/12.4.9/windows/x86/VMware-tools-12.4.9-24964244-i386.exe";
    sha256 = "1cfxn9al1xrijvwsb8nmbqwp2nc6kb2fz9rnrbxb031xcaav472d";
  };
in
runCommand "sona-vmware-tools" { nativeBuildInputs = [ xorriso ]; } ''
  mkdir -p $out
  ${lib.concatStringsSep "\n" (lib.mapAttrsToList (name: file: "ln -s ${file} $out/${name}") discs)}

  mkdir disc
  cp ${windows32} disc/setup.exe
  cat > disc/README.txt <<'TXT'
  VMware Tools 12.4.9 for 32-bit Windows.
  Run setup.exe on this disc to install it.
  TXT
  xorriso -as mkisofs -quiet -V "VMware Tools" -J -R -o $out/windows-x86.iso disc
''
