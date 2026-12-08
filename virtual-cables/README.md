# Virtual Cables

Virtual audio cables for PipeWire, like VB-Audio Cable on Windows, with a
GTK window built for screen readers (Orca, Cthulhu). Keyboard first,
Barnard-style: Tab moves between views, F10 opens the Actions menu,
F1 opens keyboard help.

Each cable makes two devices:
- "<name> Input": an output device. Programs play into it.
- "<name> Output": a microphone. Programs record from it.

What it can do:
- Add (Control+N), rename, delete and turn cables on or off.
- Listen: hear a cable on your default output.
- Apps list: move any running program's playback or recording to a cable
  or back to real hardware. PipeWire remembers the choice.
- Devices list: feed any microphone, line in, or "everything playing on"
  an output into one or more cables.
- Cables can feed other cables (a loop is refused).
- Listen can leave out the microphones (H on a cable): you hear only
  the programs, while the microphones still go into the cable.
- Volume for every app and device: Left and Right arrows on a line, or
  the Volume slider after each list. Control+M mutes.
- Refresh button (Alt+R, Control+R); the lists also update every 2 seconds.

Cables run as systemd user services, so they come back at login and
nothing restarts PipeWire. Settings live in ~/.config/virtual-cables.

## Needs
- PipeWire, with its pulse layer and WirePlumber (the normal setup on
  current Arch, Fedora, Ubuntu and Debian).
- pw-loopback (comes with PipeWire) and pactl.
- Python 3 with PyGObject and GTK 3.
- systemd (it runs each cable as a user service).
- Optional: pavucontrol for full sound settings.

Package names:
- Arch: python-gobject gtk3 pipewire pipewire-pulse libpulse wireplumber
- Debian and Ubuntu: python3-gi gir1.2-gtk-3.0 pipewire pipewire-pulse
  pipewire-bin wireplumber pulseaudio-utils
- Fedora: python3-gobject gtk3 pipewire pipewire-pulseaudio pipewire-utils
  wireplumber pulseaudio-utils

install.sh checks for these and says what is missing.

## Install on Arch (all users)
    makepkg -si

## Install on any distro
Just for you, no root:

    ./install.sh

For every user on the computer:

    sudo ./install.sh --system

Either way, each person makes their own cables in the app. Cables are
per user and start at that user's login.

## Remove
- Arch package: sudo pacman -R virtual-cables
- Your own install: ./uninstall.sh
- All-users install: sudo ./uninstall.sh --system
