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
- Send to Icecast (S on a cable): sends the cable's Output to an Icecast
  server with ffmpeg, as MP3, AAC or Opus, and keeps at it: it connects
  again by itself if the stream drops, and stops if the server refuses
  the password. It runs as a user service (virtual-cable-stream@<id>),
  so it goes on when the window is closed. It is never started by
  itself at login.
- Song titles: while sending, it watches the desktop's media players
  (MPRIS) and sends "Artist - Title" to Icecast whenever the song
  changes (MP3 and AAC only).
- Stream settings (Control+Shift+S): server, port, mount point, user
  name, password, format, bitrate, stream name, description, and a
  title for while nothing plays. The password is kept apart, in
  ~/.config/virtual-cables/stream-passwords.json (mode 600), and never
  goes on a command line.
- Set up a radio show: makes the cables Show, Callers and On air for a
  live show with TeamTalk callers, and moves TeamTalk to them, so that
  callers are on the air but never hear themselves back.
- Who is on the air, for the radio show: F9 takes the talk off the air
  so listeners hear only the music, and puts it back; Control+1 puts
  everyone on the air, Control+2 only your microphone and the music,
  Control+3 music only. TeamTalk still hears you and the music, and you
  still hear the callers. On air takes the music (Show's Input), the
  microphone and Callers as three separate feeds; a feed that is off
  the air is muted at once and is not played into On air at all, also
  when it starts again at login, so talk never slips onto the air.
- Buttons under the cable list for all of the cable actions, for the
  mouse and touch too.

Cables run as systemd user services, so they come back at login and
nothing restarts PipeWire. Settings live in ~/.config/virtual-cables.

## Needs
- PipeWire, with its pulse layer and WirePlumber (the normal setup on
  current Arch, Fedora, Ubuntu and Debian).
- pw-loopback (comes with PipeWire) and pactl.
- Python 3 with PyGObject and GTK 3.
- systemd (it runs each cable as a user service).
- Optional: pavucontrol for full sound settings.
- Optional: ffmpeg, with PulseAudio input, for Send to Icecast.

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
