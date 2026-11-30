# sona-hardware.py: finds the graphics and the kind of computer while Sona
# is being installed, and returns the lines for configuration.nix that set
# them up. patch-calamares.py puts this into the installer. Run it by
# itself to see what it would write for this computer:
#     python3 sona-hardware.py
#
# NixOS's own hardware scan (hardware-configuration.nix) already sets up
# AMD and Intel processors, and VirtualBox, QEMU/KVM and Hyper-V virtual
# machines. AMD and Intel graphics work with Sona's normal setup. This adds
# what the scan leaves out:
#   - NVIDIA graphics: NVIDIA's own driver, and on a laptop that also has
#     Intel or AMD graphics, PRIME offload, so the built-in graphics run
#     the desktop and the NVIDIA card runs what is started with nvidia-offload
#   - VMware virtual machines: VMware's guest tools
#   - QEMU/KVM virtual machines: the guest agent, and shared clipboard and
#     screen resizing (SPICE)

import os
import subprocess

NVIDIA, INTEL, AMD = "0x10de", "0x8086", "0x1002"
# chassis_type values that mean a laptop, notebook, convertible or tablet.
PORTABLE = {"8", "9", "10", "11", "14", "30", "31", "32"}


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def graphics(sysfs="/sys"):
    """Every graphics card: (vendor, device id, PCI address)."""
    found = []
    base = os.path.join(sysfs, "bus/pci/devices")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return found
    for name in names:
        d = os.path.join(base, name)
        # Class 0x03xxxx is a display controller (VGA, 3D or other).
        if read(os.path.join(d, "class")).startswith("0x03"):
            found.append((read(os.path.join(d, "vendor")),
                          int(read(os.path.join(d, "device")) or "0", 16), name))
    return found


def bus_id(address):
    """0000:01:00.0 -> PCI:1:0:0, the form NixOS's PRIME settings take."""
    domain, bus, rest = address.split(":")
    device, function = rest.split(".")
    domain, bus, device, function = (int(x, 16) for x in (domain, bus, device, function))
    # A second PCI domain is rare; NixOS writes it as bus@domain.
    where = f"{bus}" if domain == 0 else f"{bus}@{domain}"
    return f"PCI:{where}:{device}:{function}"


def is_laptop(sysfs="/sys"):
    if read(os.path.join(sysfs, "class/dmi/id/chassis_type")) in PORTABLE:
        return True
    supplies = os.path.join(sysfs, "class/power_supply")
    try:
        return any(read(os.path.join(supplies, s, "type")) == "Battery"
                   for s in os.listdir(supplies))
    except OSError:
        return False


def virtual_machine():
    try:
        return subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True,
                              text=True).stdout.strip()
    except OSError:
        return ""


def nvidia_driver(device):
    """Which NVIDIA driver a card needs, by its device id, or None.

    GTX 16 and RTX cards (Turing, 2018) and newer: the current driver, with
    NVIDIA's open kernel modules. GTX 900 and 1000 (Maxwell, Pascal) and
    Volta: the 580 driver, the last one for them. Older cards stay on the
    free nouveau driver: their NVIDIA drivers no longer build on new kernels.
    """
    if device >= 0x1E00:
        return "stable", True
    if device >= 0x1340:
        return "legacy_580", False
    return None


def sona_hardware(sysfs="/sys"):
    cards = graphics(sysfs)
    nvidia = [c for c in cards if c[0] == NVIDIA]
    builtin = [c for c in cards if c[0] in (INTEL, AMD)]
    vm = virtual_machine()
    out = []

    if nvidia and not vm:
        card = nvidia[0]
        driver = nvidia_driver(card[1])
        if driver is None:
            out.append(
                "  # The NVIDIA card here is too old for NVIDIA's current drivers, so it\n"
                "  # uses the free nouveau driver.\n\n")
        else:
            package, open_modules = driver
            prime = is_laptop(sysfs) and builtin
            lines = [
                "  # ===== NVIDIA graphics (found by the installer) =====",
                "  services.xserver.videoDrivers = [ \"nvidia\" ];",
                "  hardware.nvidia = {",
                "    # Needed for the desktop and for PRIME.",
                "    modesetting.enable = true;",
                "    # NVIDIA's open kernel modules, for GTX 16, RTX and newer cards."
                if open_modules else
                "    # This card needs NVIDIA's closed kernel modules.",
                f"    open = {'true' if open_modules else 'false'};",
                "    nvidiaSettings = true;",
                f"    package = config.boot.kernelPackages.nvidiaPackages.{package};",
            ]
            if prime:
                integrated = builtin[0]
                which = "intelBusId" if integrated[0] == INTEL else "amdgpuBusId"
                lines += [
                    "    # This laptop also has built-in graphics. PRIME offload: the",
                    "    # built-in graphics run the desktop, which saves battery, and a",
                    "    # program started with nvidia-offload (for example",
                    "    # \"nvidia-offload steam\") runs on the NVIDIA card.",
                    "    prime = {",
                    "      offload.enable = true;",
                    "      offload.enableOffloadCmd = true;",
                    f"      {which} = \"{bus_id(integrated[2])}\";",
                    f"      nvidiaBusId = \"{bus_id(card[2])}\";",
                    "    };",
                ]
                if open_modules:
                    lines += [
                        "    # Turn the NVIDIA card off when nothing is using it.",
                        "    powerManagement.enable = true;",
                        "    powerManagement.finegrained = true;",
                    ]
            lines += ["  };", "", ""]
            out.append("\n".join(lines))

    if vm == "vmware":
        out.append(
            "  # ===== VMware virtual machine (found by the installer) =====\n"
            "  # VMware's guest tools: shared clipboard, screen resizing and a\n"
            "  # clean shut down from VMware.\n"
            "  virtualisation.vmware.guest.enable = true;\n\n")
    elif vm in ("qemu", "kvm"):
        out.append(
            "  # ===== QEMU/KVM virtual machine (found by the installer) =====\n"
            "  # The guest agent, and shared clipboard and screen resizing.\n"
            "  services.qemuGuest.enable = true;\n"
            "  services.spice-vdagentd.enable = true;\n\n")
    # VirtualBox and Hyper-V are set up by NixOS's own hardware scan.

    return "".join(out)


if __name__ == "__main__":
    print(sona_hardware() or "(nothing to add for this computer)")
