# checks/hardware-test.py: tests the installer's hardware detection
# (installer/sona-hardware.py) against made-up computers.
#
#     python3 checks/hardware-test.py [FOLDER] [--nix]
#
# FOLDER is the Sona folder (this one if left out). With --nix, every piece
# of configuration.nix the detection writes is also given to Nix to read
# (nix-instantiate --parse), so a piece that isn't valid Nix is caught.
# "nix flake check" runs this with --nix.
#
# Why it matters: what sona-hardware.py writes decides whether a freshly
# installed computer has a picture at all, and whether the install even
# finishes. A blind person can't see a black screen to diagnose it. Each
# made-up computer below is a small copy of the kernel's /sys folder with
# only the files the detection reads.

import importlib.util
import os
import subprocess
import sys
import tempfile

args = [a for a in sys.argv[1:] if not a.startswith("--")]
ROOT = os.path.abspath(args[0] if args else os.path.join(os.path.dirname(__file__), ".."))
CHECK_NIX = "--nix" in sys.argv

spec = importlib.util.spec_from_file_location(
    "sona_hardware", os.path.join(ROOT, "installer/sona-hardware.py"))
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)

# Device ids of real cards.
RTX_5070, RTX_2060, GTX_1650 = 0x2F04, 0x1F08, 0x1F82
GTX_1060, GTX_970, GT_710 = 0x1C03, 0x13C4, 0x128B
INTEL_UHD, AMD_RADEON = 0x9A49, 0x1638


def computer(cards=(), chassis="3", batteries=(), modules=(), network=()):
    """A made-up /sys. cards and network: (vendor, device id, PCI address).
    batteries: (name, type, scope). chassis 3 is a desktop, 10 a notebook."""
    sysfs = tempfile.mkdtemp(prefix="sona-hw-")

    def put(path, text):
        path = os.path.join(sysfs, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text + "\n")

    put("class/dmi/id/chassis_type", chassis)
    os.makedirs(os.path.join(sysfs, "class/power_supply"), exist_ok=True)
    os.makedirs(os.path.join(sysfs, "bus/pci/devices"), exist_ok=True)
    for vendor, device, address in cards:
        put(f"bus/pci/devices/{address}/class", "0x030000")
        put(f"bus/pci/devices/{address}/vendor", vendor)
        put(f"bus/pci/devices/{address}/device", f"0x{device:04x}")
    for vendor, device, address in network:
        put(f"bus/pci/devices/{address}/class", "0x028000")
        put(f"bus/pci/devices/{address}/vendor", vendor)
        put(f"bus/pci/devices/{address}/device", f"0x{device:04x}")
    # Something that is neither, which must be ignored.
    put("bus/pci/devices/0000:00:1f.3/class", "0x040300")
    put("bus/pci/devices/0000:00:1f.3/vendor", hw.INTEL)
    put("bus/pci/devices/0000:00:1f.3/device", "0x7a50")
    for name, kind, scope in batteries:
        put(f"class/power_supply/{name}/type", kind)
        if scope:
            put(f"class/power_supply/{name}/scope", scope)
    for name in modules:
        os.makedirs(os.path.join(sysfs, "module", name), exist_ok=True)
    return sysfs


failures = []
count = 0


def check(name, condition, detail=""):
    global count
    count += 1
    if not condition:
        failures.append(f"{name}: {detail}" if detail else name)


def written(sysfs, vm=""):
    """What the installer would add to configuration.nix."""
    hw.virtual_machine = lambda: vm
    text = hw.sona_hardware(sysfs)
    if CHECK_NIX and text:
        with tempfile.NamedTemporaryFile("w", suffix=".nix", delete=False) as f:
            f.write("{ config, pkgs, ... }:\n{\n" + text + "}\n")
        r = subprocess.run(["nix-instantiate", "--parse", f.name],
                           capture_output=True, text=True)
        check("what was written is valid Nix", r.returncode == 0,
              r.stderr.strip()[-400:] + "\n" + text)
        os.unlink(f.name)
    return text


def found(sysfs, vm="", commands=()):
    """What Sona Manager's Hardware category would offer to fix."""
    hw.virtual_machine = lambda: vm
    hw.failed_firmware = lambda: []
    return {f["id"]: f for f in hw.findings(sysfs, have_command=lambda c: c in commands)}


NV, IN, AM = hw.NVIDIA, hw.INTEL, hw.AMD

# ----- PCI addresses, as NixOS's PRIME settings want them -----
check("bus id", hw.bus_id("0000:01:00.0") == "PCI:1:0:0", hw.bus_id("0000:01:00.0"))
# The kernel writes hexadecimal; X wants decimal. Bus 0a is 10.
check("bus id is decimal", hw.bus_id("0000:0a:00.0") == "PCI:10:0:0", hw.bus_id("0000:0a:00.0"))
check("bus id, device and function", hw.bus_id("0000:00:1f.3") == "PCI:0:31:3",
      hw.bus_id("0000:00:1f.3"))
check("bus id, second domain", hw.bus_id("0001:02:00.0") == "PCI:2@1:0:0",
      hw.bus_id("0001:02:00.0"))

# ----- Which NVIDIA driver -----
for card, want in [(RTX_5070, ("stable", True)), (RTX_2060, ("stable", True)),
                   (GTX_1650, ("stable", True)), (GTX_1060, ("legacy_580", False)),
                   (GTX_970, ("legacy_580", False)), (GT_710, None)]:
    check(f"driver for card {card:#06x}", hw.nvidia_driver(card) == want,
          str(hw.nvidia_driver(card)))

# ----- A desktop with one new NVIDIA card, its driver running (this ISO) -----
s = computer(cards=[(NV, RTX_5070, "0000:01:00.0")], modules=["nvidia"])
t = written(s)
check("desktop RTX: NVIDIA's driver", 'videoDrivers = [ "nvidia" ]' in t, t)
check("desktop RTX: open modules", "open = true;" in t, t)
check("desktop RTX: current driver", "nvidiaPackages.stable;" in t, t)
check("desktop RTX: no PRIME", "prime" not in t, t)
check("desktop RTX: nothing left to fix", "nvidia" not in found(s))

# ----- A desktop with built-in graphics, an NVIDIA card and a wireless mouse -----
# The mouse reports a battery. It must not turn the desktop into a laptop:
# PRIME there would put the picture on the built-in graphics, and a monitor
# plugged into the NVIDIA card would show nothing.
s = computer(cards=[(IN, INTEL_UHD, "0000:00:02.0"), (NV, RTX_2060, "0000:01:00.0")],
             batteries=[("hidpp_battery_0", "Battery", "Device")], modules=["nvidia"])
check("desktop with a wireless mouse is not a laptop", not hw.is_laptop(s))
t = written(s)
check("desktop with two graphics chips: NVIDIA's driver", "nvidiaPackages.stable;" in t, t)
check("desktop with two graphics chips: no PRIME", "prime" not in t, t)

# ----- A laptop with Intel and NVIDIA graphics -----
s = computer(cards=[(IN, INTEL_UHD, "0000:00:02.0"), (NV, RTX_2060, "0000:01:00.0")],
             chassis="10", batteries=[("BAT0", "Battery", "")], modules=["nvidia"])
check("notebook is a laptop", hw.is_laptop(s))
t = written(s)
check("Intel laptop: PRIME offload", "offload.enable = true;" in t, t)
check("Intel laptop: Intel bus id", 'intelBusId = "PCI:0:2:0";' in t, t)
check("Intel laptop: NVIDIA bus id", 'nvidiaBusId = "PCI:1:0:0";' in t, t)
check("Intel laptop: card sleeps when unused", "powerManagement.finegrained = true;" in t, t)

# ----- A laptop with AMD and NVIDIA graphics, whose chassis type says nothing -----
# Only its own battery (no scope, or "System") says it is a laptop.
s = computer(cards=[(AM, AMD_RADEON, "0000:06:00.0"), (NV, GTX_1650, "0000:01:00.0")],
             chassis="1", batteries=[("BAT1", "Battery", "System")], modules=["nvidia"])
check("a computer with its own battery is a laptop", hw.is_laptop(s))
t = written(s)
check("AMD laptop: AMD bus id", 'amdgpuBusId = "PCI:6:0:0";' in t, t)
check("AMD laptop: no Intel bus id", "intelBusId" not in t, t)

# ----- A laptop with only NVIDIA graphics -----
s = computer(cards=[(NV, RTX_2060, "0000:01:00.0")], chassis="10",
             batteries=[("BAT0", "Battery", "")], modules=["nvidia"])
t = written(s)
check("NVIDIA-only laptop: NVIDIA's driver", "nvidiaPackages.stable;" in t, t)
check("NVIDIA-only laptop: no PRIME", "prime" not in t, t)

# ----- A GTX 1060 running on the disc's 580 driver: the installer keeps it -----
# The install disc (mega-hardware.nix) loads NVIDIA's 580 driver for GTX 900
# and 1000 cards; the new computer gets the same one, with closed modules.
s = computer(cards=[(NV, GTX_1060, "0000:01:00.0")], modules=["nvidia"])
t = written(s)
check("GTX 1060 on the 580 driver: NVIDIA's driver", 'videoDrivers = [ "nvidia" ]' in t, t)
check("GTX 1060 on the 580 driver: the 580 driver", "nvidiaPackages.legacy_580;" in t, t)
check("GTX 1060 on the 580 driver: closed modules", "open = false;" in t, t)
check("GTX 1060 on the 580 driver: nothing left to fix", "nvidia" not in found(s))
# A laptop with a GTX 1050 and Intel graphics: PRIME, but the card can't
# be switched off with closed modules, so no fine-grained power saving.
s = computer(cards=[(IN, INTEL_UHD, "0000:00:02.0"), (NV, GTX_1060, "0000:01:00.0")],
             chassis="10", batteries=[("BAT0", "Battery", "")], modules=["nvidia"])
t = written(s)
check("Pascal laptop on the 580 driver: the 580 driver", "nvidiaPackages.legacy_580;" in t, t)
check("Pascal laptop on the 580 driver: PRIME offload", "offload.enable = true;" in t, t)
check("Pascal laptop on the 580 driver: no fine-grained power saving",
      "finegrained" not in t, t)

# ----- Which driver the install disc loads at startup -----
for name, cards, want in [
        ("no graphics card at all", [], "none"),
        ("Intel only", [(IN, INTEL_UHD, "0000:00:02.0")], "none"),
        ("AMD only", [(AM, AMD_RADEON, "0000:06:00.0")], "none"),
        ("RTX 5070", [(NV, RTX_5070, "0000:01:00.0")], "stable"),
        ("GTX 1650", [(NV, GTX_1650, "0000:01:00.0")], "stable"),
        ("GTX 1060", [(NV, GTX_1060, "0000:01:00.0")], "legacy_580"),
        ("GTX 970", [(NV, GTX_970, "0000:01:00.0")], "legacy_580"),
        ("GTX 750 Ti (first Maxwell)", [(NV, 0x1380, "0000:01:00.0")], "legacy_580"),
        ("Titan V (Volta)", [(NV, 0x1D81, "0000:01:00.0")], "legacy_580"),
        ("GT 710 (Kepler)", [(NV, GT_710, "0000:01:00.0")], "nouveau"),
        ("Intel laptop with a GTX 1060",
         [(IN, INTEL_UHD, "0000:00:02.0"), (NV, GTX_1060, "0000:01:00.0")], "legacy_580"),
        ("old card first, new card second",
         [(NV, GTX_1060, "0000:01:00.0"), (NV, RTX_5070, "0000:02:00.0")], "stable"),
        ("Kepler first, Pascal second",
         [(NV, GT_710, "0000:01:00.0"), (NV, GTX_970, "0000:02:00.0")], "legacy_580")]:
    s = computer(cards=cards)
    check(f"disc's driver for {name}", hw.live_graphics(s) == want, hw.live_graphics(s))
# A card whose id can't be read counts as the oldest there is.
s = computer(cards=[(NV, GTX_1060, "0000:01:00.0")])
open(os.path.join(s, "bus/pci/devices/0000:01:00.0/device"), "w").close()
check("disc's driver for an NVIDIA card with no readable id", hw.live_graphics(s) == "nouveau",
      hw.live_graphics(s))
check("disc's driver with no /sys", hw.live_graphics("/nonexistent-sona-test") == "none")
# What the disc's startup service runs, as a program of its own.
r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "installer/sona-hardware.py"),
                    "--live-graphics"], capture_output=True, text=True)
check("--live-graphics answers with one word", r.returncode == 0 and
      r.stdout.strip() in ("none", "nouveau", "stable", "legacy_580"), r.stdout + r.stderr)

# ----- A GTX 1060 on nouveau (the 580 driver didn't load): the installer leaves it -----
s = computer(cards=[(NV, GTX_1060, "0000:01:00.0")], modules=["nouveau"])
t = written(s)
check("GTX 1060: installer sets no NVIDIA driver", "videoDrivers" not in t, t)
check("GTX 1060: says where to set it up", "Sona Manager, Hardware" in t, t)
f = found(s)
check("GTX 1060: Hardware offers the 580 driver",
      f.get("nvidia", {}).get("config") == {"nvidia": {"package": "legacy_580", "open": False}},
      str(f.get("nvidia")))

# ----- A new card whose driver did not load on the live system -----
s = computer(cards=[(NV, RTX_5070, "0000:01:00.0")])
t = written(s)
check("driver not loaded: installer sets no NVIDIA driver", "videoDrivers" not in t, t)
f = found(s)
check("driver not loaded: Hardware offers the current driver",
      f.get("nvidia", {}).get("config") == {"nvidia": {"package": "stable", "open": True}},
      str(f.get("nvidia")))

# ----- A laptop the Hardware category sets up later -----
s = computer(cards=[(IN, INTEL_UHD, "0000:00:02.0"), (NV, GTX_1060, "0000:01:00.0")],
             chassis="9", batteries=[("BAT0", "Battery", "")])
f = found(s)
check("old laptop card: Hardware offers PRIME with the 580 driver",
      f.get("nvidia", {}).get("config") == {"nvidia": {
          "package": "legacy_580", "open": False,
          "prime": {"nvidia": "PCI:1:0:0", "intel": "PCI:0:2:0"}}},
      str(f.get("nvidia")))

# ----- Two NVIDIA cards: the newest decides the driver, wherever it sits -----
# The first card found used to decide. An old card in the first slot then
# left a new card beside it on nouveau, which stops responding on new cards.
for order, cards in (("old card first", [(NV, GTX_1060, "0000:01:00.0"), (NV, RTX_5070, "0000:02:00.0")]),
                     ("new card first", [(NV, RTX_5070, "0000:01:00.0"), (NV, GTX_1060, "0000:02:00.0")])):
    s = computer(cards=cards, modules=["nvidia"])
    t = written(s)
    check(f"two NVIDIA cards, {order}: NVIDIA's current driver", "nvidiaPackages.stable;" in t, t)
    check(f"two NVIDIA cards, {order}: open modules", "open = true;" in t, t)
    s = computer(cards=cards)
    f = found(s)
    check(f"two NVIDIA cards, {order}, driver not loaded: Hardware offers the current driver",
          f.get("nvidia", {}).get("config", {}).get("nvidia", {}).get("package") == "stable",
          str(f.get("nvidia")))
# Two old cards still get what an old card gets.
s = computer(cards=[(NV, GT_710, "0000:01:00.0"), (NV, GTX_1060, "0000:02:00.0")], modules=["nouveau"])
t = written(s)
check("two old NVIDIA cards: installer sets no NVIDIA driver", "videoDrivers" not in t, t)
f = found(s)
check("two old NVIDIA cards: Hardware offers the 580 driver for the newer",
      f.get("nvidia", {}).get("config", {}).get("nvidia", {}).get("package") == "legacy_580",
      str(f.get("nvidia")))

# ----- A card too old for any NVIDIA driver -----
s = computer(cards=[(NV, GT_710, "0000:01:00.0")], modules=["nouveau"])
t = written(s)
check("GT 710: no NVIDIA driver", "videoDrivers" not in t, t)
check("GT 710: says why", "too old" in t, t)
check("GT 710: Hardware offers nothing", "nvidia" not in found(s))

# ----- Virtual machines -----
s = computer(cards=[("0x15ad", 0x0405, "0000:00:0f.0")])
t = written(s, vm="vmware")
check("VMware: guest tools", "virtualisation.vmware.guest.enable = true;" in t, t)
check("VMware: Hardware offers the tools when missing", "vmware-guest" in found(s, vm="vmware"))
check("VMware: nothing to offer with the tools there",
      "vmware-guest" not in found(s, vm="vmware", commands=["vmtoolsd"]))
t = written(s, vm="kvm")
check("KVM: guest agent", "services.qemuGuest.enable = true;" in t, t)
check("KVM: clipboard and resizing", "services.spice-vdagentd.enable = true;" in t, t)
t = written(s, vm="oracle")
check("VirtualBox: left to NixOS's own scan", t == "", t)
# An NVIDIA card handed to a virtual machine is not set up by the installer.
s = computer(cards=[(NV, RTX_2060, "0000:01:00.0")], modules=["nvidia"])
t = written(s, vm="kvm")
check("NVIDIA card inside a virtual machine: left alone", "videoDrivers" not in t, t)

# ----- Ordinary computers get nothing added -----
s = computer(cards=[(IN, INTEL_UHD, "0000:00:02.0")], chassis="10",
             batteries=[("BAT0", "Battery", "")])
check("Intel laptop: nothing added", written(s) == "", written(s))
check("Intel laptop: nothing to fix", found(s) == {}, str(found(s)))
s = computer(cards=[(AM, AMD_RADEON, "0000:06:00.0")])
check("AMD desktop: nothing added", written(s) == "", written(s))
# A /sys with nothing readable in it must not stop the installer.
check("empty /sys: nothing added", written(tempfile.mkdtemp(prefix="sona-hw-")) == "")
check("missing /sys: nothing added", written("/nonexistent-sona-test") == "")

# ----- Broadcom Wi-Fi that needs the wl driver -----
s = computer(network=[(hw.BROADCOM, 0x43A0, "0000:03:00.0")])
check("Broadcom wl card: Hardware offers the driver", "broadcom-wl" in found(s))
s = computer(network=[(hw.BROADCOM, 0x43A0, "0000:03:00.0")], modules=["wl"])
check("Broadcom wl card with the driver: nothing to fix", "broadcom-wl" not in found(s))
s = computer(network=[(hw.BROADCOM, 0x4331, "0000:02:00.0")])
check("Broadcom 4331 (2011 and 2012 Macs): counted as a wl card",
      [c[2] for c in hw.wl_cards(s)] == ["0000:02:00.0"])
check("Broadcom wl card, driver not running: installer writes nothing",
      hw.hardware_json(s) == {})
s = computer(network=[(hw.BROADCOM, 0x4331, "0000:02:00.0")], modules=["wl"])
check("Broadcom wl card running on wl: installer keeps the driver",
      hw.hardware_json(s) == {"broadcom-wl": True})
# A 2015 MacBook Pro's card, which the free brcmfmac driver runs.
s = computer(network=[(hw.BROADCOM, 0x43BA, "0000:03:00.0")], modules=["wl"])
check("Broadcom 43602 (brcmfmac): not a wl card",
      hw.wl_cards(s) == [] and hw.hardware_json(s) == {} and found(s) == {})
s = computer(network=[(IN, 0x2725, "0000:03:00.0")])
check("Intel Wi-Fi: nothing to fix", found(s) == {}, str(found(s)))

if failures:
    print(f"The installer's hardware detection FAILED {len(failures)} of {count} checks:")
    for failure in failures:
        print("  - " + failure)
    sys.exit(1)
print(f"The installer's hardware detection passed all {count} checks"
      + (", and what it writes is valid Nix." if CHECK_NIX else "."))
