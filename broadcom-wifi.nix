# broadcom-wifi.nix: Broadcom's own Wi-Fi driver on Sona's install discs,
# for Intel Macs.
#
# Most Intel Macs from about 2008 to 2015 have a Broadcom Wi-Fi card that
# only Broadcom's own "wl" driver runs, and many of them have no network
# socket: without the driver on the disc there would be no way to get
# online, and so no way to install or to fetch the driver. So the driver
# is on both discs: the big one (iso.nix) and the network installer
# (netinst.nix). Hold Option at the Mac's chime to start from the disc.
#
# When this driver is the one running the Wi-Fi while Sona is installed,
# the installer sets the new computer up with it too
# (installer/sona-hardware.py, hardware_json; sona-extra.nix).
#
# The driver is not free software and it is old, with known security
# holes (NixOS marks it insecure), so it is allowed by name here.

{ config, lib, pkgs, ... }:

{
  nixpkgs.config.allowUnfreePredicate = pkg: lib.hasPrefix "broadcom-sta" (lib.getName pkg);
  nixpkgs.config.allowInsecurePredicate = pkg: lib.hasPrefix "broadcom-sta" (lib.getName pkg);
  boot.extraModulePackages = [ config.boot.kernelPackages.broadcom_sta ];
  # The driver says it fits every Wi-Fi card there is, from any maker, so
  # left to itself it would load on every computer. It is kept from
  # loading, and sona-broadcom-wifi loads it only where a card needs it.
  boot.blacklistedKernelModules = [ "wl" ];
  # Before NetworkManager looks for Wi-Fi: on a computer with one of those
  # cards (sona-hardware.py knows which), the free drivers that took the
  # card and can't run it let go of it, and wl takes it. Every other
  # computer is left alone, the newer Macs too, whose Broadcom cards
  # (BCM4350, BCM43602) the free brcmfmac driver runs.
  systemd.services.sona-broadcom-wifi = {
    description = "Broadcom's Wi-Fi driver, on the computers that need it";
    wantedBy = [ "multi-user.target" ];
    wants = [ "systemd-udev-settle.service" ];
    after = [ "systemd-udev-settle.service" ];
    before = [ "NetworkManager.service" ];
    path = [ pkgs.kmod pkgs.python3 ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    script = ''
      cards="$(python3 -I ${./installer/sona-hardware.py} --wl-cards)"
      [ -n "$cards" ] || exit 0
      # The free drivers, where nothing else needs them (ssb also runs
      # some old network sockets; then it stays).
      for module in b43 b43legacy brcmsmac bcma ssb; do
        modprobe -r "$module" 2>/dev/null || true
      done
      # A card one of them still holds is let go.
      for card in $cards; do
        if [ -e "/sys/bus/pci/devices/$card/driver" ]; then
          echo "$card" > "/sys/bus/pci/devices/$card/driver/unbind" || true
        fi
      done
      # (A module kept from loading automatically can still be loaded
      # by name, which is this.)
      modprobe wl
    '';
  };
}
