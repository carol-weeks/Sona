# VMware's guest tools discs: what "Install VMware Tools" puts in a virtual
# machine's CD drive, so the guest gets its drivers, the right screen size,
# a shared clipboard and shared folders.
#
# On other systems VMware downloads these the first time one is needed, into
# its own folder. On NixOS that folder can't be written to. Together the
# discs are about 560 MB, which would make Sona's install disc too big for
# an 8 GB USB stick, so they are not part of Sona. This file is only the
# list of them: where VMware publishes each one (packages.vmware.com), its
# SHA-256, and which guests it is for. Sona Manager's "VMware Guest Tools"
# category downloads the ones someone asks for into
# /var/lib/sona/vmware-tools, where VMware's folder has links to them (see
# sona.nix).
#
# "name" is what VMware's own list (isoimages_manifest.txt) calls the disc.
# "usual" discs are the ones most people need. "frozen" discs are VMware's
# last ones for systems it no longer updates.
let
  base = "https://packages.vmware.com/tools";
  windows = "13.1.10-25901045";
in
[
  {
    name = "windows.iso";
    guests = "Windows 10 and 11, and Windows Server, 64-bit";
    megabytes = 145;
    usual = true;
    url = "${base}/releases/13.1.10/windows/VMware-tools-windows-${windows}.iso";
    sha256 = "4ada337470221204d6d592b7eb0610a38588a1280234d0aa2aeb07ea7de44127";
    # VMware's signature for the disc, kept beside it.
    extra = [{
      name = "windows.iso.sig";
      url = "${base}/releases/13.1.10/windows/VMware-tools-windows-${windows}.iso.sig";
      sha256 = "0bf9af40c6fa976f14ebb05cdf4f88edcacc5a5fa4785eae6fb36e1e0c7ce2f0";
    }];
  }
  {
    name = "linux.iso";
    guests = "Linux (a current Linux usually has open-vm-tools in its own packages, which is better)";
    megabytes = 54;
    usual = true;
    url = "${base}/frozen/linux/linux.iso";
    sha256 = "4e66b286b743d9cf788c487295b1dec3c6071d657674f650aadc23e8900758ff";
  }
  {
    # VMware's last tools for 32-bit Windows are 12.4.9, published as an
    # installer and not as a disc, so a disc is made with it on as setup.exe.
    name = "windows-x86.iso";
    guests = "Windows 7, 8 and 10, 32-bit";
    megabytes = 51;
    wrap = "setup.exe";
    url = "${base}/releases/12.4.9/windows/x86/VMware-tools-12.4.9-24964244-i386.exe";
    sha256 = "4d1cb295623d0cb0faca36a7efc49a865971395ed5a2a5f99631f74055b2ddb1";
  }
  {
    name = "winVista.iso";
    guests = "Windows Vista and Server 2008";
    megabytes = 137;
    url = "${base}/frozen/windows/WindowsToolsVista/SP2/windows.iso";
    sha256 = "8f1cc3181055891b98672f715e0ca7bbe4018960eae945d7a4b9f640c44c3d79";
  }
  {
    name = "winPreVista.iso";
    guests = "Windows 2000, XP and Server 2003";
    megabytes = 69;
    url = "${base}/frozen/windows/winPreVista.iso";
    sha256 = "aab73d3ef4668beec725541c08c41042bb22fc86cd5563310fc170b952631d8a";
  }
  {
    name = "winPre2k.iso";
    guests = "Windows 95, 98, Me and NT 4";
    megabytes = 13;
    url = "${base}/frozen/windows/winPre2k.iso";
    sha256 = "a17a11d65f841d213ffc2d6681acdf849c380e77055334c7a8127c1373991ebb";
  }
  {
    name = "linuxPreGlibc25.iso";
    guests = "very old Linux, from before 2007";
    megabytes = 52;
    url = "${base}/frozen/linux/linuxPreGlibc25.iso";
    sha256 = "aef8f747bd9a6e84d139c57b8c1f8e87c83a9b9df69cd09602030190fec21973";
  }
  {
    name = "darwin.iso";
    guests = "macOS 10.11 and later";
    megabytes = 3;
    url = "${base}/frozen/darwin/darwin.iso";
    sha256 = "e0c96286f376b30e2c2362bd991709f0f6bc6ebd911be4056a58da8698c49236";
  }
  {
    name = "darwinPre15.iso";
    guests = "Mac OS X before 10.11";
    megabytes = 3;
    url = "${base}/frozen/darwin/darwinPre15.iso";
    sha256 = "ef33fc5d152fd9db27cac0b1f21160226dfa5e5b7a501ffa25818682f3b4aaa0";
  }
  {
    name = "freebsd.iso";
    guests = "FreeBSD";
    megabytes = 17;
    url = "${base}/frozen/freebsd/freebsd.iso";
    sha256 = "75535f7e1362dd976d343c5aad4dbe0d297844fbd963de3936989edb0d927da9";
  }
  {
    name = "solaris.iso";
    guests = "Solaris";
    megabytes = 16;
    url = "${base}/frozen/solaris/solaris.iso";
    sha256 = "4666b0adfec6636ecda60bfab889cbf28f06f77526442628a70789fd76823e70";
  }
  {
    name = "netware.iso";
    guests = "NetWare";
    megabytes = 1;
    url = "${base}/frozen/netware/netware.iso";
    sha256 = "2c89993d811f5d90f7b0e2a286e9339907055e51ecb16f25509e5c4517326487";
  }
]
