Sona
====

Sona is a Linux system made by and for blind people. It talks from the
moment you log in, so you never need sighted help to use it, install it, or
fix it.

Sona is built on NixOS. Sona is not an official NixOS project; questions
about Sona go to the Sona people, not to NixOS.


Download
--------

Website: https://sona-linux.sourceforge.io
Download the ISO: https://sourceforge.net/projects/sona-linux/files
Contact: support@sonalinux.com

Write the ISO to a USB stick of 16 GB or more (on Windows with Rufus, in
"DD Image mode", not "ISO Image mode"; balenaEtcher does not work at the
moment; on Mac or Linux with dd), start the computer from it, and Sona
talks straight away. See "Installing Sona" below.


What you get
------------

- The Sona desktop: Sona's own, made for the keyboard and a screen
  reader, with the Windows XP look. It has no panel and no icons to
  hunt for: the menu, the Desktop, notifications and the time are each
  one key away (see "The Sona desktop" below).
- Sound packs to choose from: Oxygen (the default), Sona's own five
  (Coffee House, Arcade, Orchestra, Woodland and Country; see
  sound-packs/README.txt), Windows XP, Ocean, Yaru and freedesktop. Pick one in Sona Manager's Sound category, under Sound
  pack. The log in, log out and USB plug-in sounds follow your choice. To
  add your own pack, put a sound theme folder in ~/.local/share/sounds.
- Linda, the screen reader. Linda is NVDA made to run on Linux, with the
  openevv voice. It starts by itself when you log in. Sona is made for
  Linda: its own programs and keys are built around it. Orca, the GNOME
  screen reader, is there too for those who prefer it: Control+Alt+Shift+S
  switches between Linda and Orca at once, and the one you switch to is
  the one that starts when you log in. You can also choose in Sona
  Manager's Speech category, under Screen reader. If Orca ever fails to
  start, Linda starts in its place. Sona also watches the accessibility
  bus, which every screen reader listens through: if it stops, it is
  started again by itself, and so is your screen reader, and Sona says
  so aloud. On the
  text consoles (Control+Alt+F2 to F6) a third screen reader, Fenrir,
  talks, so there is speech even if the desktop doesn't start.
- Linda Remote, which Sona Assist uses when a Sona helper connects (see below).
- Braille displays over USB and Bluetooth, with Linda (BRLTTY; see
  "Braille displays" below).
- Dictation: press Alt+Shift+D, talk, and press Alt+Shift+D again. What
  you said is typed where you are. It runs on this computer; nothing you
  say is sent anywhere. It writes down while you talk, so the text comes
  soon after you stop, and it uses the graphics card when that is faster.
  With a fast graphics card it fetches a more accurate speech model once
  (about 550 MB); a file ~/.config/sona/dictate-model with the word
  small in it keeps the small one.
- Programs made for Sona: Sona Manager (everything about the computer,
  see below), the Sona Main Menu, Sona Media Center (radio, podcasts,
  YouTube, music, audiobooks, films and television with audio
  description from Audio Vault, free audiobooks from LibriVox, radio
  from all over the world, old time radio from the Internet Archive,
  Spotify with a Premium account, SiriusXM with your own subscription,
  your Bandcamp purchases in FLAC, recording the radio, and CDs; F1 in
  it lists every key), Talking Maps (weather, places
  nearby, directions and weather alerts), the Talking Clock (chimes,
  alarms and timers), Postroom (email, made for screen readers), Virtual
  Cables, the Claude Code Window, the Codex Window and the Antigravity
  Window (the AI helpers Claude Code, Codex and Antigravity, each in a
  window, see below), and Sona Assist
  (help from a person, see below).
- More programs: Brave (web browser), Evolution (email, contacts and
  calendar), Thunderbird (email), Spotify, TeamTalk 5, RS Games
  (accessible online games, under Games in the menu), two audio games by
  Josh (Open World and Road Ready, also under Games), Space Battles
  (an audio space combat game in 3D sound, played with a controller or
  the keyboard, under Games; F1 in the game says its keys), four
  programs by Carol (LifePulse Atlas, a life simulation game, and
  Purple Desserts, three games for all ages, both under Games; Story Shelf,
  to write, read aloud and publish stories, poems and novels, under
  Office; Alt+F4 Closer, a small window that lets Alt+F4 close the
  window in front when a desktop does not, under Accessories; see
  carol/README.txt), VLC, Wine (Windows
  programs talk with Linda), Steam, VMware
  Workstation, Syncthing, the Terminator terminal, the Onboard on-screen
  keyboard, the AI coding helpers Claude Code and Codex for the terminal,
  which read their replies aloud, CodeRabbit's code reviewer, and many command line tools (git,
  yt-dlp, sox, wormhole and more).
- Programs made by members of the Sona team, which come with Sona and can
  be removed if you don't want them (see "Programs made by the Sona
  team" under Sona Manager): by Josh, Sona Media Center, Talking Maps,
  Sona Jukebox, Open World, Road Ready and the Talking Clock's sound
  packs; by Carol Weeks, Sona Bluetooth Pairing, LifePulse Atlas, Story
  Shelf, Purple Desserts and Alt+F4 Closer.
- Automatic login, so Linda can start talking straight away. If you turn
  it off, a login screen that talks by itself asks for your password (see
  "Logging in").
- A welcome window the first time you log in.
- The boot menu beeps when it appears, so you know the computer is about
  to start (on computers with a PC speaker or a sound chip that passes the
  beep on).


Sona Kids
---------

Sona Kids is a safe, locked mode for a small, sighted child. A kids
account logs in to a full-screen grid of big, colourful tiles instead of
the normal desktop. Each tile opens one program you chose, full-screen;
closing the program comes back to the grid. There is no way from Sona Kids
to the terminal, a web browser, the file manager or anyone else's files,
and the child cannot quit to the normal desktop. It is made for the
touchpad and touchscreen.

The tiles Sona ships with are Learn and Play (GCompris), Draw (Tux Paint),
Stickers (KTuberling), Memory Match (Carol's Purple Desserts) and Music (a
simple offline player for songs in the child's Music folder). The list is
a plain file a parent can edit: the child's own
~/.config/sona/kids-tiles.json, or /etc/sona/kids.json for the whole
computer. Each tile is a label, a command, and an icon and colour.

To make a kids account: Sona Manager, Family, "Make a new kids account".
Or, for an account that already exists, select it there and "Turn Sona
Kids on". The child's files (drawings, game progress) are kept, like any
account's. In a terminal:

  sona kids add conner "Conner" then a password
  sona kids on USERNAME        (or off)
  sona kids list

Leaving Sona Kids needs a grown-up: press Control+Alt+Shift+Q, or press
and hold the top-left corner for two seconds, then type the parent's
password. Control+Alt+Shift+Q works everywhere, also inside a game that
fills the screen. A small window then offers to close the game that is
open (if one is), the settings (Sona Manager), the screen reader, or
logging out.

The screen reader is off in Sona Kids, because the child can see. A parent
can turn it on for a kids account (Sona Manager, Family, "Screen reader in
Sona Kids on or off"; in a terminal, sona kids reader USERNAME on), from
the grown-up window, or with Control+Alt+N at any time, so a blind parent
can use Sona Kids too.

There is also a dedicated "Sona Kids" image that boots straight into kids
mode. Build it in the Sona folder with: nix build .#sona-kids-iso


Keys worth knowing
------------------

These work anywhere on the desktop.

- Super (the Windows key), tapped and let go, or Super+Space: the Sona
  Main Menu.
- Control+Alt+N: start the screen reader, or start it again if it has
  stopped talking. It starts the one you chose, Linda or Orca.
- Control+Alt+Shift+S: switch the screen reader, from Linda to Orca or
  from Orca to Linda. Sona says which one it switches to, and keeps it as
  your choice. To go back, press it again.
- Control+Alt+S: go to the next sound output and say its name through it.
  Press it until you hear speech.
- Control+Alt+H: get help from a person (Sona Manager's Get Support).
  Pressed twice, or when no screen reader is running: Sona Assist, which
  speaks by itself.
- Control+Alt+K: the time and date.
- Alt+Shift+D: dictation. Press it, talk, press it again.
- Control+Alt+T: a terminal.
- Control+Alt+E: email. Control+Alt+W: the web browser.
  Control+Shift+Alt+H: your home folder.
- Super+D: the Desktop, where this README and What's new in Sona are.
- Super+N: the list of notifications. Super+Shift+N says the newest one
  again. Super+Control+N switches "do not disturb" on and off.
- Alt+Tab: go to another window. Hold Alt and press Tab: a list of every
  open window appears, the one you used last first, and the screen
  reader reads the window you would go to. Each Tab goes one further,
  Shift+Tab goes back, the arrow keys work too. Let go of Alt to go
  there; Escape (with Alt still held) stays where you were. A quick
  Alt+Tab goes back to the window you were in before. Two windows of the
  same program are two lines, and minimized windows are there too.
  Super+Tab does the same.
- Alt+F4: close the window; on the Desktop it asks about shutting down,
  as on Windows. Alt+F2: run a command. Alt+F1: the Sona Main Menu, like
  the Super key.
- Super+Page Down and Super+Page Up: the next and the previous
  workspace, for those who use more than one. Control+Alt with the arrow
  keys is left to Linda, which uses it to move through tables.
- Control+Alt+Delete: shut down, restart, log out or sleep.
- Control+Alt+L: lock the screen. Sona says "Screen locked"; type your
  password and press Enter to unlock.
- Print Screen: a picture of the screen, saved in your Pictures folder.
- The keyboard's volume keys change the volume. Its music keys (play,
  pause, next, previous) work for the program that is playing, and say
  so when nothing is open to play. Its brightness keys say the new
  brightness.
- Shift+F10: the context menu (the right-click menu), in every program,
  for keyboards with no Applications key. While a menu is open, the keys
  in this list wait: press Escape to close the menu first.
- Control+Alt+F2: a text console, where Fenrir talks. Control+Alt+F1 goes
  back to the desktop.
- When the computer starts, the boot menu beeps. Down Arrow and then
  Enter right after the beep starts the system as it was before the last
  change (see "How Sona is put together").


Linda keys
----------

Linda uses the laptop keyboard layout. The Linda key is Caps Lock or
Insert. Most NVDA commands work the same, for example:

- Linda+N: the Linda menu, with all settings.
- Linda+Q: quit Linda.
- Control: stop speaking.
- Linda+1: input help. While it is on, pressing a key tells you what it
  does instead of doing it. Press Linda+1 again to turn it off.
- Linda+Alt+A: say the last reply of Claude Code or Codex again. Pressed
  twice, it opens in a window you can read with the arrow keys.


Braille displays
----------------

Linda shows braille on a braille display through BRLTTY, which Sona
starts for you. (Linda's own display drivers, from NVDA, only work on
Windows. On Linux, BRLTTY is the way in.)

- Over USB: plug the display in and switch it on. BRLTTY starts by
  itself for it, and Linda finds it a few seconds later. Nothing to set
  up.
- Over Bluetooth: first pair the display, in Sona Manager, Devices,
  Bluetooth: put the display in pairing mode, choose Search for devices,
  then select it and press Enter. Then go to Devices, Braille Display
  (the "Pair a display in Bluetooth" button there takes you to
  Bluetooth), select your display in the list and press Enter. From then
  on BRLTTY looks for it at every start of the computer, and finds it
  again by itself, within a few seconds, when it is switched on or comes
  back in range. A USB display still works while one is chosen.
  HumanWare displays that connect as a Bluetooth keyboard-like device
  (Brailliant BI 20X and 40X, BrailleOne, Chameleon 20, Mantis Q40, NLS
  eReader) work this way too.
- "Any display over USB or Bluetooth" in the same list lets BRLTTY look
  for a display by its Bluetooth name. "USB only" goes back to how it
  was at first.
- In a terminal: sona braille says how it is set up, sona braille list
  shows the paired Bluetooth devices, and sona braille bluetooth ADDRESS
  NAME, sona braille auto or sona braille usb changes it.

In Linda: Linda+N, Preferences, Settings, Braille.
- Braille display: Automatic (as Sona sets it) or BRLTTY. Either one
  uses BRLTTY. If you chose another display there, braille won't show.
- Output table and Input table: the braille code. For contracted
  English braille choose "English (Unified English Braille Code) grade
  2" for both, to read and to type in grade 2.

If no braille shows: check that Braille displays is On in Sona Manager,
Services; that the Bluetooth display is paired and switched on; and
that Linda's braille display is Automatic or BRLTTY.


Getting help when you are stuck: Sona Assist
-------------------------------------------

Sona Assist is for when something is wrong that you can't fix, even when
the screen reader is not talking. It speaks by itself.

1. Press Control+Alt+H. Sona Manager opens on its Get Support category.
   Press the first button, Ask a Sona helper to connect. (Or type
   sona-assist in a terminal.)
   If nothing is talking, press Control+Alt+H twice. Then the Sona Assist
   window opens straight away and speaks by itself: every field, every
   key you type and every message. It does the same when no screen
   reader is running. F1 in the window switches that on and off.
2. A window opens with a few fields: what you need help with, how to
   reach you, and your name. Tab moves between them.
3. Type your password in the last field. This step needs an
   administrator. Your password is never spoken.
4. Press Ask for help.
5. Wait. A trusted Sona helper is told that you are waiting. When one
   connects, you are told. The helper works on your computer from a
   command line, as the administrator, so they can read and change
   anything on it. If it suits the problem better, the helper can also
   switch on Linda Remote for you, and then hears and controls your
   desktop the way you do. Linda restarts when that happens.
6. Press End the help session to end it. After that nobody can connect.

Nothing is left behind afterwards: no account, no password, no setting.
It also ends by itself after four hours, or when you restart. How it works
is written out in the file /etc/sona/sona-assist.txt. The idea comes from
SAS, by Storm Dragon.

Getting help from a sighted helper
----------------------------------

For Aira, Be My Eyes or a sighted friend, who use TeamViewer rather than
NVDA Remote. TeamViewer's own window doesn't work with screen readers, so
Sona Manager does it for you:

1. In Sona Manager, choose Get Help from a Sighted Helper (in the Actions
   menu, or the button in the Get Support category). The first time, it
   installs TeamViewer, which takes a few minutes.
2. A window shows the TeamViewer ID and a new password, spelled out.
   Copy the ID and password puts them on the clipboard, to paste in a
   message.
3. Your helper connects with them.
4. When you're done, choose Stop sighted help. That ends the connection
   and changes the password to one nobody knows, so nobody can connect
   again until you start it.

In a terminal: sona sighted-help, and sona sighted-help stop.


Installing Sona
---------------

1. Start the computer from the Sona USB stick. Sona boots straight to the
   desktop and Linda starts talking. The installer opens by itself. It is
   also in the menu: System Tools, Install Sona.
   Installing needs the internet. If the computer isn't online yet, a
   window "Connect to the internet to install Sona" comes first, with the
   Wi-Fi networks in range, strongest first. Arrow to yours and press
   Enter, type its password (it is not shown or read out) and press Enter
   again. The installer starts by itself once the internet works, and so
   it does if you plug in a network cable instead. Keys: Alt+W the list,
   Alt+P the password, Alt+C Connect, Alt+L look for networks again,
   Escape stops installing, after asking once (the question's first
   answer is Go back). A network that doesn't show its name: choose "Other
   network" at the end of the list and type its name (Alt+N) and password.
   It also works with a mouse or a touchscreen: double click or double tap
   a network, or choose it and press Connect. The Wi-Fi network you join
   here is kept for the installed Sona, so it is online from its first
   start.
2. Choose your location, keyboard, user name, and Programs: Full Sona
   (recommended, every Sona program except Evolution, which you can add
   later if you want it) or Minimal Sona (just the desktop, Linda, Sona
   Manager, file manager, text editor, document and picture viewers,
   archive manager, Dictation, and the Brave web browser; any other Sona
   program can be added later in Sona Manager).
3. Partitions: "Erase disk" removes everything on the chosen disk and
   installs Sona there. Check that it's the right disk: everything on it
   is gone afterwards. The pictures of the disk on this page (Current and
   After) have no labels; tab past them to reach the buttons.
4. Install, then restart and take out the USB stick.

On an Intel Mac, hold the Option key at the startup chime and choose
"EFI Boot". Both install discs carry Broadcom's Wi-Fi driver, which most
Macs from about 2008 to 2015 need, and the installed Sona keeps it. That
driver is old and has known security holes; a USB Wi-Fi adapter is the
safer choice. Macs from 2018 on (with Apple's T2 chip) do not work yet.

If the computer won't start from the USB stick, or says "Secure Boot
violation", switch Secure Boot off in the computer's setup screen first.
Sona can't start while it is on. On a Lenovo, press F2 or F1 right after
turning on (or the small Novo button on some models), then look under
Security. F12 picks the USB stick to start from.

The installer finds your hardware by itself: disks, Wi-Fi, sound,
graphics and so on.
- AMD and Intel graphics work as they are.
- NVIDIA graphics get NVIDIA's own driver, already on the USB stick, both
  while Sona runs from the stick and on the installed computer. The stick
  carries two NVIDIA drivers and picks the right one by itself when it
  starts; there is nothing to choose. GTX 16, RTX and newer cards get
  NVIDIA's current driver. GTX 750, GTX 900 and GTX 1000 cards get
  NVIDIA's 580 driver, the last one made for them. On a laptop that also
  has Intel or AMD graphics, the installer sets up PRIME offload: the
  built-in graphics run the desktop, which saves battery, and a program
  started with nvidia-offload (for example "nvidia-offload steam") runs
  on the NVIDIA card.
- NVIDIA cards older than the GTX 750 and GTX 900 series stay on the free
  nouveau driver. Their last NVIDIA driver no longer works with Sona's
  Linux kernel.
- If NVIDIA's driver didn't load from the stick, the computer starts on
  the free driver, and Sona Manager's Hardware category sets NVIDIA's
  driver up after installing, when the internet is connected.
- In a virtual machine (VMware, VirtualBox, QEMU/KVM or Hyper-V), Sona gets
  that machine's guest tools: shared clipboard and screen resizing.
The installer writes what it found into configuration.nix, under headings
that say "found by the installer".


Installing from Windows, without a USB stick
--------------------------------------------

The Sona Linux Installer is a Windows program that installs Sona from a
running Windows 10 or 11, with no USB stick: next to Windows, or in place
of it. It works with NVDA and Narrator, and speaks each step itself when
no screen reader is running. Download SonaLinuxInstaller.exe from
https://sonalinux.com/ (the download page), or from
https://github.com/chasecichorz/sona-linux-installer/releases.

1. Run SonaLinuxInstaller.exe and say yes when Windows asks to let it make
   changes. It checks the computer and says plainly what is in the way:
   it needs a UEFI computer with a GPT disk, Secure Boot off (a sighted
   helper switches it off in the firmware settings; the program can
   restart straight into them), the charger plugged in, the internet for
   the download, and about 11 GB free on drive C.
2. Choose "Next to Windows" (pick how many gigabytes Sona gets, at least
   40) or "Replace Windows" (it asks twice, naming the disk, and offers to
   copy your Documents, Desktop, Music, Pictures, Videos and Downloads to
   a USB drive first). Then your user name, password and computer name.
   If Windows is on Wi-Fi, it offers to carry that network over to Sona.
3. It downloads Sona's install disc (about 9 GB, from sonalinux.com or
   SourceForge) and
   checks its fingerprint, reads you a summary, and only then changes
   anything: it shrinks drive C with Windows' own tools, makes a 9 GB
   partition called SONAWIN, copies the disc onto it, deletes the download
   from drive C, and adds a startup entry used once. If anything goes
   wrong before the restart, it puts everything back.
4. The computer restarts into the install disc, which starts as from a
   USB stick: the Sona desktop with Linda talking. Instead of the usual
   installer, a window opens that says what is going to happen and gives
   you 30 seconds to press Escape and stop before anything is changed.
   Then Sona installs from that partition by itself, says how far it is,
   and restarts into Sona. A few small pieces still come from the
   internet, so the disc connects first, by cable or to the Wi-Fi network
   carried over from Windows; with no internet it stops before changing
   anything.
5. At Sona's first start, the SONAWIN partition is removed and Sona gets
   its space. (It can't go sooner: the install runs from it.)

Sona next to Windows
--------------------

Next to Windows, every start of the computer beeps (on computers that
pass the beep on) and shows a boot menu for 5 seconds: Sona first (the
menu calls it NixOS), then Windows. To start Windows, press W (or the Down arrow),
then Enter. Easier: in Sona, the window that asks "Shut down, restart, log
out or sleep?" (Control+Alt+Delete) also has "Restart into Windows"
(Alt+W), which restarts straight into Windows once; the next start is
Sona again. In a terminal:
sona-session windows. From Windows, just restart to come back to Sona.

If BitLocker is on, Windows may ask for its recovery key when started
from Sona's boot menu: save the key first, or turn BitLocker off.


If you hear nothing: more than one sound card
---------------------------------------------

A computer can have several sound outputs: its speakers or headphone
jack, a monitor's HDMI sound, a USB headset. If Sona picks one you can't
hear, the computer seems dead.

- When the live USB starts on a computer with more than one output, and
  the first time you log in on one after installing, Sona goes through
  the outputs one at a time. It first says "Choose a sound card. Escape
  leaves the sound as it was." Then, on each output, it plays a chime
  and says "Press Enter to use this sound card", and waits a few
  seconds. Press Enter when you hear it, or Escape to keep the sound as
  it was. It goes round three times, then leaves things as they were.
  Only sound cards are offered: a virtual cable is not one of them.
- After you have chosen, it does not ask again at every log in. It asks
  only when a sound output appears that was never there before (a new
  USB headset, say), or when the one you chose is gone. To stop it asking
  at all, open Sona Manager, Sound, and switch off "Ask which sound card
  to use when a new one is found". The button "Choose a sound card by
  listening" there starts it whenever you want.
- If the one you chose is away when you log in (a USB headset that is
  switched off) and you don't answer, the sound is on another output
  only until yours returns. Switch the headset on, and the sound and
  your screen reader go back to it by themselves.
- At any time, Control+Alt+S goes to the next sound output and says its
  name through it. Press it until you hear speech.
- Sona Manager's Sound category has the same outputs in a list, with
  volume, mute and test buttons.
- Sona Manager's Headset category (in the Devices group) is for USB and
  wireless gaming headsets from Logitech, SteelSeries, HyperX, Corsair,
  Sony, Audeze and others. It tells you the battery level and changes
  what your headset allows: sidetone (hearing your own voice), the
  microphone noise filter, lights, voice prompts and more. In a
  terminal, the same is done by the headsetcontrol command.


Logging in
----------

Sona logs you in by itself when the computer starts (automatic login).
You can turn that off in Sona Manager: Accounts, Automatic login. Then,
and whenever you log out, Sona's login screen comes up. It talks by
itself, before any screen reader is running:

- It says "Sona login". If only one person uses the computer, it says
  "Password for" and their name straight away. If several people do, it
  says who is in the list: choose yourself with the up and down arrows
  and press Enter.
- Type your password and press Enter. For each letter it only says
  "star", never the letter. Backspace says "deleted". If Caps Lock is
  switched on or off, it says so.
- A wrong password: it says "Wrong password, try again", with a sound.
- The right one: it says "Logging in", your desktop starts, and Linda
  talks as always. Your keyring (saved passwords) is opened with the
  password you typed.

Keys on the login screen:

- F1 or Alt+H: say the keys.
- Alt+W: say again where you are.
- Escape: back to the list of people, or to typing a user name.
- Alt+E: someone who isn't in the list; type the user name. The letters
  of a user name are said as you type them.
- Alt+S: shut down. Alt+R: restart. Both ask first: Enter does it,
  Escape goes back.
- Tab: the buttons, which are said as you reach them. Control: stop
  speaking.

Sighted people can use it with the mouse or a touch screen too: it has a
large field for the password and large buttons.

The login screen speaks with the voice and on the sound card of the
person the computer logged in automatically (or used to), the same way
Fenrir does on the text consoles. Its sounds follow that person's sound
pack, and Event sounds switched off in Sona Manager means no sounds.

The text consoles are still there: Control+Alt+F2 to F6, where Fenrir
talks. If you would rather the computer started at a text console when
automatic login is off, as Sona did before December 2026, turn on the
setting sona.textConsoleLogin (Sona Manager, Settings) and restart. After
logging in there, type start-sona to start the desktop.


The Sona Main Menu
------------------

Tap the Super key (the Windows key) and let go, or press Super+Space. The
Sona Main Menu opens. It is a plain menu, laid out like the Windows 2000
Start menu:

- Programs: your programs, in groups such as Internet and Office, or as
  one list from A to Z. The last entry in Programs switches between the
  two.
- Settings: everything that changes how the computer works.
- Files: your home folder.
- Search: one list of everything with a "Type to search" box. Type a few
  letters; when you stop, the best match is said. Enter starts it, and
  Down Arrow goes into the list.
- Help, Run, Log Out, and Shut Down or Restart.

Arrow keys move. Right Arrow or Enter opens a submenu and Left Arrow goes
back. A letter jumps to the entries that start with it. Escape closes,
and so do Alt+F4 and the key that opened it (Super, Super+Space or
Alt+F1).

Sona Manager's Main Menu category chooses the style (this menu, or the
search list straight away) and how Programs are shown. Alt+F1 opens the
Sona Main Menu too.

Arranging the menu your way. On any program, setting or group, press the
Menu key or Shift+F10 (or right click, or hold a finger on it). A small
menu of actions opens:

- On a program or setting: Open; Rename; Edit (its name, the command that
  starts it, its description, its group, and words to find it by); Move
  up and Move down; Move to group; Add to Desktop; Hide from the menu; and
  Delete, for an entry you made yourself.
- On a group: New entry here; Rename group; Move group up and down; and
  Delete group, for a group you made (its programs go back to the groups
  they came from).
- Everywhere: New program entry; New group; Show a hidden entry; and
  Restore the original menu, which undoes all of it. Entries you made
  yourself are kept.

Keys that do the same at once: F2 renames, Alt+Enter edits, Alt+Up and
Alt+Down move, Delete hides (or deletes an entry you made, after asking),
and Control+N makes a new program entry. They work in the search list
too. Each change is said aloud, and the menu opens again on the entry you
were on.

Your changes are kept the standard way, so every program that lists
programs agrees: a .desktop file of your own in ~/.local/share/applications
(Sona's own files are never changed). Your own order and your own groups
are in ~/.config/sona/menu-layout.json. Add to Desktop puts a launcher in
your Desktop folder; the Desktop starts it with Enter.


The Sona desktop
----------------

Sona has a desktop of its own. It used to run inside the MATE desktop;
what you chose there (the look, the sounds, keyboard, mouse and power
settings, keys you made) was carried over.

- The Desktop (Super+D) is one plain list of what is in your Desktop
  folder, with your home folder and the trash at the top. Enter opens
  the selected one. The Menu key or Shift+F10 shows what else can be
  done, and has "Shut down, restart or log out" too. Delete moves it
  to the trash, F2 renames it, and a letter jumps to the next name that
  starts with it.
- Files is Thunar. It starts in its list view, one file on a line. Its
  left pane has your folders, the trash, and USB sticks and drives.
- Notifications are said aloud when they come, and kept. Super+N opens
  the list: Enter does what the notification offers, Tab goes to its
  other buttons, Delete removes it, Escape closes the list.
  Super+Control+N (or the Do not disturb box in that window) stops them
  being said; they are still kept. Press it again to hear them again.
- A USB stick or drive is ready to use when you plug it in, and Sona
  says so. It is on the Desktop, after the trash, and in Files; it no
  longer opens a window by itself. Before you unplug it, press the Menu
  key on it on the Desktop and choose Safely remove; Sona says when it
  can be unplugged.
- There is no panel. The time: Control+Alt+K. Sound, network, Bluetooth
  and the battery: Sona Manager. Open windows: Alt+Tab (hold Alt, and
  each Tab reads the next window).
- The look (theme, icons, window borders, text size) is in Sona
  Manager's Display category. High Contrast themes are there.
- The programs: Xed for text files, Xreader for PDFs, Xviewer for
  pictures, Xarchiver for archives such as .zip files, and Calculator.
- The battery: Sona says when it is low (10 percent) and very low
  (3 percent).
- The screen lock is off unless you switch it on (Sona Manager, Power:
  "Lock the screen when not in use"). A locked screen says
  nothing: type your password and press Enter. A rising tone means it
  is waiting for the password, a falling tone that the password was
  wrong.
- Your own keys go in the file .config/sona/keys in your home folder
  (make it if it is not there). Write the key on one line and, under
  it, moved in by a few spaces, what it should run. For example:

      ctrl + alt + j
          xed

  The keys work after you log in again. Keys you had made in MATE's
  Keyboard Shortcuts were put in that file for you.


The Claude Code Window
----------------------

Claude Code is Anthropic's AI helper: you tell it in plain words what you
want done on the computer or in your code, and it does it, asking first.
In a terminal (type claude) its replies scroll by. The Claude Code Window
is the same Claude Code in a window made for screen readers. It is in the
menu under Programming, or type sona-claude.

The window has two parts. The conversation is a plain text that you read
with the arrow keys, like a document. The message box is where you type.

- Enter sends your message. Shift+Enter starts a new line.
- Each reply is read aloud when it is finished. Linda+Alt+A repeats it.
  The "Read aloud" button chooses what is spoken: replies, everything
  Claude does, or nothing.
- F6 goes between the message box and the conversation. After a new
  reply it puts you at the start of that reply. In the conversation,
  Alt+Up Arrow and Alt+Down Arrow go to the message before or after and
  read it.
- Enter in the conversation opens a link on that line in your web
  browser, such as a GitHub page Claude names. If the line has several
  and the cursor is on none of them, a list asks which.
- Up Arrow in the empty message box brings back the messages you sent
  before; Alt+Up Arrow and Alt+Down Arrow do so at any time. "My
  messages" lists them.
- Enter says "Message sent" with what you wrote. While Claude is
  working, Enter queues the message instead ("Message queued", with what
  you wrote). When Claude finishes, queued messages are sent one at a
  time, each with "Queued message being sent". Escape stops Claude and
  puts queued messages back in the message box.
- Each thing Claude does is said the same way, with the file's name and
  then its folder: "Claude is editing sona.nix, in ~/Projects/Sona",
  "Claude is deleting old.txt, in ~/Documents". When Claude runs tests
  or waits on GitHub's checks, the window says every minute that they
  are still running, and then whether they ended with an error.
- Escape stops Claude while it works. F2 says what it is doing.
- When Claude wants to run a command or change a file, a dialog says
  what it wants to do. Allow lets it once. Allow always stops it asking
  about the same kind of thing, and the dialog says what that covers.
  Deny refuses. When Claude has a question for you, the choices come as
  a dialog too.
- After each reply up to three suggested follow-ups appear as buttons
  right after the message box. Alt+1, Alt+2 and Alt+3 send them. They
  come from a second, small request to Claude, which is given your last
  message and the reply. "Suggest follow-ups" switches this off.
- The other buttons: New conversation, Resume (carry on an earlier
  conversation, also one from the terminal), Model, Permission mode,
  Folder (where Claude works), Commands (Claude Code's slash commands),
  Copy last reply and Save conversation. Each has an Alt key, and F1
  reads all of this in the window.
- Remote Control lets you carry on the conversation from the Claude app
  on your phone, or at claude.ai/code in a web browser, while Claude
  keeps working on this computer with its files. Control+Shift+R, or the
  Remote Control button, turns it on and off; typing /rc or
  /remote-control in the message box does the same, and /rc with a name
  after it gives the conversation that name on your phone. When it is
  on, the window says so: open the Claude app or claude.ai/code and
  choose the conversation. Its link is written in the conversation, and
  Control+Shift+L copies it. What you type on the phone appears in the
  window as "From your phone or the web", and is read aloud; Claude's
  replies are shown and read in the window as always. When it is turned
  off on the phone, or the connection is lost or comes back, that is
  said. The button and F2 say whether it is on. If your Claude Code
  settings (~/.claude/settings.json) have "remoteControlAtStartup":
  true, the window turns it on by itself each time Claude Code starts,
  as the terminal does. It needs Claude Code signed in with a claude.ai
  account.

It uses your own Claude account. If Claude Code is not signed in yet, the
window says so, and its Sign in button opens a terminal where Claude Code
asks you to sign in.

What you chose in the window (folder, model, permission mode, what is
read aloud) is kept in claude.json in the folder .config/sona in your
home folder. Next to it are claude-history.json, the messages you sent,
and claude-sessions.json, which conversations were started in the
window. The conversations themselves are kept by Claude Code, as always.
Resume lists the ones from the window and from the terminal, not the
ones other programs start in the background.


The Codex Window
----------------

Codex is OpenAI's AI helper for code, used with your ChatGPT account. In
a terminal (type codex) it has Sona's Codex keys and overlay. The Codex
Window is the same Codex in a window made like the Claude Code Window:
the same two parts, the same keys, the same dialogs, and replies read
aloud the same way. It is in the menu under Programming, or type
sona-codex.

Everything above for the Claude Code Window is true of the Codex Window
too, with Codex in place of Claude. What is Codex's own:

- Permission mode: Read only, Ask before commands, Auto (Codex's own
  choice, where it changes files and runs commands in the folder and
  asks before anything else), or Full access (it never asks; the window
  asks you first whether you mean it).
- Reasoning effort, next to Model: how long Codex thinks before it
  answers.
- Control+Shift+Enter sends a message at once while Codex works, to
  change what it is doing, instead of queuing it.
- Its own buttons, each with a key: Review (Control+Shift+R; a code
  review of the changes not committed, against a branch, of a commit, or
  of what you describe), Show changes (Control+Shift+D; what Codex
  changed, to read, copy or save), Shorten conversation
  (Control+Shift+K), Usage and limits (Control+Shift+L; how much of your
  plan's Codex limits is used, and when they start again), Attach files
  (Control+Shift+A; files and pictures for your next message), Web
  search (Control+Shift+W), Skills (Control+Shift+S), Tool servers
  (Control+Shift+M), Copy conversation (Control+Shift+F; try another
  way and keep this one), Take back (Control+Shift+Z; Codex forgets your
  last message, files stay as they are), Run a command (Control+Shift+X;
  you run it, and Codex sees what it wrote) and Fast mode
  (Control+Shift+T). Write AGENTS.md (Control+Shift+I), Name
  conversation (Control+Shift+N), Archive conversation and Sign out are
  in Commands, which lists all of them with their keys.
- If Codex is not signed in, its Sign in button opens ChatGPT's sign-in
  page in your web browser.

The window and Sona's Codex overlay for the terminal don't get in each
other's way, and a reply is never read twice. What you chose is kept in
codex.json in .config/sona, next to codex-history.json and
codex-sessions.json. Conversations are kept by Codex, so one started in
the window can be carried on in the terminal (codex resume) and the other
way round.


The Antigravity Window
----------------------

Antigravity is Google's AI helper for code, used with your Google
account. In a terminal, type agy. The Antigravity Window is the same
Antigravity in a window made like the Claude Code Window: the same two
parts, the same keys, the same dialogs, and replies read aloud the same
way. It is in the menu under Programming, or type sona-antigravity.

Everything above for the Claude Code Window is true of the Antigravity
Window too, with Antigravity in place of Claude. What is Antigravity's
own:

- Permission mode: Ask first (Antigravity's own choice, following your
  permission settings), Accept edits (it changes files in the folder
  without asking), Plan (it plans carefully and shows you the plan
  first), Auto (it works in its sandbox by itself; not every account has
  it yet, and the window says so if yours does not), or Full access (it
  never asks; the window asks you first whether you mean it).
- Reasoning effort, next to Model: how long Antigravity thinks before it
  answers. Which efforts there are depends on the model.
- Its own buttons, each with a key; where the Codex Window has the same
  thing, the key is the same: Show changes (Control+Shift+D), Shorten
  conversation (Control+Shift+K), Usage and account (Control+Shift+L),
  Attach files (Control+Shift+A; files and pictures for your next
  message), Reasoning effort (Control+Shift+E), Commands and skills
  (Control+Shift+S; Antigravity's own, such as /goal, /plan, /browser
  and /grill-me, put in the message box), Tool servers (Control+Shift+M;
  switch on or off, add, remove), Plugins (Control+Shift+P; install,
  switch on or off, uninstall, or bring in Claude Code's), Agent
  (Control+Shift+G; Antigravity's own, or one of yours, from the next
  new conversation), Sandbox (Control+Shift+B; the commands Antigravity
  runs are held in its terminal sandbox), Workspace folders
  (Control+Shift+O; more folders it may work in), Continue last
  conversation (Control+Shift+C), What's new in Antigravity
  (Control+Shift+H) and Open in a terminal (Control+Shift+Y; for what
  only works there: remote agents and projects, /usage, /rewind, /fork).
  Remote control and Sign out are in Commands, which lists all of them
  with their keys, and Antigravity's slash commands after them.
- If Antigravity is not signed in, its Sign in button offers the ways it
  has: your Google account in your web browser (the usual one), Gemini
  Enterprise, or a terminal with a code to paste.
- Suggested follow-ups are off at first in this window, because
  Antigravity keeps each request for them as a conversation of its own.
  "Suggest follow-ups" switches them on; Resume leaves those
  conversations out.

What you chose is kept in antigravity.json in .config/sona, next to
antigravity-history.json and antigravity-sessions.json. Conversations
are kept by Antigravity, so one started in the window can be carried on
in the terminal (/resume, or Open in a terminal) and the other way round.


CodeRabbit in the terminal
--------------------------

CodeRabbit is an AI code reviewer. On GitHub it reviews pull requests.
Its terminal program, coderabbit, is part of Sona. Type these in a
terminal, inside a git folder:

- coderabbit auth login: sign in with your CodeRabbit account, once.
- coderabbit review: review the changes you have not sent up yet, in
  plain text.
- coderabbit pullrequest NUMBER --show-prompts: what CodeRabbit found on
  a GitHub pull request, in the form AI helpers such as Claude Code and
  Codex can act on.
- coderabbit doctor: check that everything is ready.

Sona's updates bring new versions of it. Its own "coderabbit update"
can't change the copy Sona installed.


Sona Media Center
-----------------

Radio, podcasts, YouTube, Spotify, SiriusXM, Bandcamp, your music,
audiobooks, described films and CDs in one window. It is in the Main
Menu under Sound and Video. F1 in it lists every key; the main ones:

- Alt and a letter goes to a category, for example Alt+F Favorites,
  Alt+I iHeartRadio, Alt+O Podcasts, Alt+Y YouTube, Alt+M Music
  Library, Alt+Q Spotify, Alt+Z SiriusXM, Alt+K Bandcamp, Alt+L Log.
- Enter plays what is selected. Control+P pauses, Control+S stops,
  Control+I says what is playing, Control+Up and Control+Down change the
  volume, Control+D adds a station to Favorites.
- Control+O plays an address: a radio stream, or a YouTube or other page
  whose sound can be played. Control+Shift+C copies the address of what
  is playing, to send to someone.
- Control+Shift+O plays a file: choose one or more sound or video files
  anywhere on the computer, and they play at once, one after another.
- Show Queue (in the list of categories) is for running a radio show:
  build the running order ahead of time, move songs, play one next, save
  and load it as an M3U8 playlist. Each song that plays is written in a
  play log, one plain text file a day in Music, Shows, Play logs. The
  Menu key or a right click on the list shows everything it can do.
- Crossfade (Media menu, or the Show Queue page): off, or 2 to 10
  seconds of each song fading into the next, for music only. Books,
  podcasts, films, CDs and the radio never overlap.
- SiriusXM needs your own subscription; type your SiriusXM email address
  and password on its page. It uses the same way in as SiriusXM's own
  web player, so it may stop working for a while when SiriusXM changes
  that. SiriusXM channels can't be recorded.
- Bandcamp lists what you bought there and downloads it in FLAC into
  your Music folder. Sign in at bandcamp.com in your web browser first;
  the page then takes that sign in from the browser.
- Spotify plays at 320 kilobits a second for Premium accounts, the best
  Spotify allows players other than its own apps. Its lossless sound
  can't be had outside Spotify's own apps.


Sona Studio: making music from loops
------------------------------------

An early first version, to try. Sona Studio makes songs the way Logic
does with loops: hear loops, copy one, go to a bar of the song, paste it.
It is in the Main Menu under Sound and Video. It comes with 50 loops
made by Sona itself (drums, bass, keys and synths), played by the free
Surge XT synthesizer and Sona's own drum kit. Every loop follows the
song's tempo, and every loop but the drums follows its key, so loops
always fit together. Loops with the same name at the start ("Pop
chords", "Pop bass", "Pop pad") are made to be played together.

F1 in Sona Studio opens its guide in the web browser: every part of
Sona Studio explained step by step, in sections with headings, starting
with "Start here: your first song in five minutes", and ending with every
key by window. Shift+F1 shows the short list of keys in a window instead. What follows here is a summary.

The menu bar: F10, or Alt pressed and let go alone, opens it at File.
Every command of Sona Studio is in it, each line with its key: File,
Edit, Clip, Song, Track, Mix, Tools, View and Help, opened straight away
with Alt+F, Alt+E, Alt+C, Alt+N, Alt+T, Alt+X, Alt+O, Alt+V and Alt+H. No line is
greyed out: one that can't act says why. F3, Find a command: type a few
letters of what you want ("loud", "marker", "control+x"), Down goes to
the commands found, each with its menu and its key, and Enter does one.
View shows and hides parts of the window you don't use (Library, Search
and filters, the list of loops, the Tempo, Key and Time signature boxes,
Messages, the status line); a hidden part leaves the Tab order too, and
the choice is kept.

Words: View, Words chooses how Sona Studio
speaks. Automatic, from the song, is the default: each song speaks the
words of its style, from the genre it was started from (Control+Shift+N)
or from the styles of the first loops and grooves added to it, and says
so once, for example "Jazz words, from your loops". Once decided, a
song's words stay, and are kept in the song file. Song, This song's
words changes them, or decides again. Or choose one way for every song,
which always wins: Producer words (bars, decibels, tracks). Classical
words say measures, parts, dynamics like mezzo forte and tempo markings
like Allegro. Jazz words say bars and beats as counted ("the and of
three"), parts and takes, levels like medium loud, tempos like medium or
up-tempo, keys like "in F", chord symbols like D minor 7, and choruses
when the loop goes round the whole song. Band words say bars, parts and
takes, verse and chorus, levels like medium or loud, tempos like
mid-tempo or upbeat, keys like "in G", chords like E minor or D 7, and
"sitting out" for a muted part. Electronic music and hip hop get producer
words, orchestral and cinematic music classical words, jazz, blues, funk,
soul and gospel jazz words, and pop, rock, country, folk, Latin, reggae
and live or world loops band words. A choice made before stays as it was.

Tab moves between Library (it was called Loop kinds), Loops, Song,
Tempo, Key, Time signature and Messages (and Search and the filters, for
recorded loops). Alt+B (or Alt+K) goes straight to Library, Alt+R to
Search, Alt+L to Loops, Alt+S to Song, Alt+P to Tempo (it was Alt+E,
which now opens Edit), Alt+Y to Key, Alt+M to Time signature and Alt+A
to Messages (they shared Alt+M before). The main keys:

- In Loops: Up and Down play each loop (a recorded loop as it was
  recorded; it follows the song's tempo and key once pasted);
  Space or Escape stops it. Control+C copies the loop.
- While the song plays, Up and Down in Loops play each loop (and each
  groove) along with the song, in time, as it would sound pasted in: from
  the next bar line (a loop shorter than a bar: the next beat), at the
  song's tempo, a little under the song's level. Another loop takes over
  on its own next bar line. Escape stops the loop and the song plays on;
  Space stops both. P in Loops switches this off and on (then a loop
  stops the song and plays alone, as before); Control+Up and
  Control+Down make previews louder and quieter. The View menu has
  these and "Previews follow the song's key".
- In Song: Up and Down go through the tracks, each saying what it has at
  the playhead. Left and Right move the playhead a bar and say the bar
  number; Control+Left and Control+Right move it a beat. Home and End go
  to the start and the end of the song.
- Control+V pastes the copied loop at the playhead, on the track you are
  on. Where that track already has a loop, it goes on right after it, so
  pressing Control+V again and again carries the track on, and Sona
  Studio says where it went. It need not be the loop the track started
  with: any loop of notes goes on any track of notes and is played by
  that track's sound (a bass line pasted on the piano track is played
  by the piano), any drum loop goes on a drum track, and any recorded
  loop goes on a track of recorded loops. What a track can't play goes
  on a track with its own sound, and Sona Studio says why, for example
  "Pasted Basic beat on Drum kit, bars 5 to 8. A drum loop can't go on
  Electric piano: it has no drums."
- Control+T pastes the copied loop on a new track, with its own sound:
  to lay a loop on top of another one, or to give a bass line a bass of
  its own. It is in the track's menu too (Enter on the track).
  Control+Shift+V asks how many times to paste a loop, one after
  another. Control+G goes to a bar. In Song, Control+X cuts the loop or
  part at the playhead: it is copied, and taken away.
- Time signatures. A new song is in four-four. The Time signature box,
  after Key, sets the whole song's time (4/4, 3/4, 2/4, 6/8, 12/8, 9/8,
  2/2, 5/4, 7/8 and more, or Other). Control+Shift+T sets the time from
  the playhead's bar on: type it like 3/4 or 6/8, and Sona Studio says,
  for example, "Now in three-four time from bar 9". It is in the Song
  menu too, and Control+Z undoes it. Six-eight, nine-eight and
  twelve-eight are counted in dotted quarters, each three eighths; two-two
  in half notes; seven-eight in eighths. Bars, beats, Control+Left and
  Right, the loop marks, inserting and copying bars, the count-in before
  recording, the click (a higher click on each bar's first beat; in
  six-eight every eighth, the dotted beats louder) and MIDI files all
  follow it. Sona Studio's own loops and the loop library's are in
  four-four: pasted into a song in another time, Sona Studio says so and
  how many times to paste one so it ends on a bar line.
- W says what is at the playhead on every track, for example "Bar 9:
  Drum kit, Basic beat; Electric bass, Pop bass". T says the tempo where
  you are (and the next tempo change), the key, the time signature and
  where you are.
- Tempo changes. Shift+T sets a tempo change at the playhead: type the
  tempo (20 to 400, decimals too, like 92.5), then choose "At once" or
  "Gradually, over some bars" and how many bars. Sona Studio says it,
  for example "Bar 29: slowing down to 80 beats a minute over 4 bars".
  Control+Shift+P lists the tempo changes: Enter changes one, Delete
  takes it away. Inside a gradual change T says "slowing down, now 95
  beats a minute, to 80 by bar 33". Notes, loops (recorded loops are
  stretched piece by piece), the click, the count-in, Auto pan,
  recordings and the exported sound file all follow the tempo where they
  are. Classical words say ritardando, accelerando and a tempo.
- Markers: Control+J puts a marker at the playhead (while the song plays,
  where it is), named Marker 1, Marker 2 and so on, with no question. J
  and Shift+J in Song go to the next marker and the one before;
  Control+1 to Control+9 go to the first nine. Control+Shift+J lists
  them: Enter goes to one, F2 renames it, Delete takes it away. A marker
  is said when you land on it and as the song plays past it.
- Space plays from the playhead and stops. Square brackets mark where a
  loop of bars starts and ends ([ at the first bar, ] at the last), and L
  turns that loop on and off. With no bars marked, L loops the whole
  song, from bar 1 to its last bar. Shift+L forgets the marked bars. M mutes a track, S plays it alone (solo).
- Control+Up and Control+Down make the track you are on louder or
  quieter, one decibel a press, and say where it is now, for example
  "Drum kit: 3 decibels quieter". Control+Shift+Up and
  Control+Shift+Down do the same for the whole song. "Normal volume" is
  how a sound comes. A track's line in Song says its volume when it is
  not the normal one. Volumes are saved with the song, and Control+Z
  undoes them.
- Alt+Left and Alt+Right move the track you are on to the left or to
  the right (its "pan"), a step a press: a little left, left, hard
  left, and the same on the right. Alt+Down puts it back in the centre.
  With Shift too, the steps are finer and are said as a number, for
  example "45 percent left". A track's line in Song says where it is
  when it is not in the centre. A sound moved to one side stays as loud
  as it was. It is heard at once while the song plays, saved with the
  song, and in the sound file you export; Control+Z undoes it. The
  whole song stays in the centre. For a sound that moves left and right
  by itself, see Auto pan under effects, below.
- Shift+Up and Shift+Down move the track you are on an octave higher or
  lower: its loops, its parts, and what you play on it with a MIDI
  keyboard or the computer's keys. Sona Studio says where it is now, for
  example "Electric piano: an octave lower", and the track's line in
  Song says it too, until it is back "as it comes". It goes three
  octaves each way. Use it when a sound sits too low or too high: a
  bass line you gave to bells stays low until you move the track up.
  What you record on such a track plays back as you heard it. The Drum
  kit has no octave (its notes are drums), nor has a track of recorded
  loops. It is saved with the song, and Control+Z undoes it.
- C turns a click on each beat on and off, with a higher click on the
  first beat of each bar. It is heard while the song plays, not while
  you hear a loop in Loops, and it is never in the sound file you
  export. It is off each time Sona Studio starts.
- Too loud: when the song gets so loud that the sound distorts, Sona
  Studio says so once while it plays, with the bar and by about how
  much, for example "Too loud at bar 9, by about 3 decibels". It says
  it two seconds after it began, so that the number is the most it was
  over in that time. Turn the whole song down by that much with
  Control+Shift+Down, or one track with Control+Down. It speaks again
  only when you changed a volume, or muted a track, and the song is
  still too loud. Exporting checks the sound file too, and says so if
  it is too loud.
- Delete removes the loop at the playhead on the track; Control+Delete
  removes the whole track. Control+Z undoes and says what it undid;
  Control+Y does it again.
- Minus and Plus change the tempo by 5 (the tempo the playhead is in,
  when the song changes tempo); the Tempo and Key fields set them
  exactly.
- Control+S saves the song, Control+O opens one, Control+N starts a new
  one, and Control+E makes a sound file of the whole song (a WAV file,
  until other choices are made with Control+Shift+F). Songs and sound
  files go in Music, Sona Studio. (MIDI files: see "MIDI files" below.)

Bars and sections: a chorus in the middle of a song

A song grows in the middle as well as at its end. These keys work on
the whole song, every track at once, at the bar the playhead is in. The Edit
and Song menus have every one of them; they are also the last line of a
track's menu.

- Control+I inserts empty bars. It asks how many (8, unless you type
  another number). Everything from the playhead's bar on moves that much
  later, on every track, and Sona Studio says, for example, "Inserted 8
  empty bars at bar 17. What was there now starts at bar 25." Fill the
  new bars with other loops; after them the song carries on exactly as
  it did. A loop that began before that bar and ran across it is cut in
  two there: what you heard before the bar stays, and the rest moves on
  with everything else. Sona Studio says which loop that was.
- Control+D deletes bars: it asks how many, takes them out on every
  track, and what came after moves earlier to close the gap. It says
  what went with them.
- Control+B copies bars of the whole song, every track, from the
  playhead's bar. Control+Shift+B pastes them at the playhead: it makes
  room there first, as Control+I does, so nothing is covered. To have a
  chorus again later in the song, copy it once, go to the bar where it
  should come, and press Control+Shift+B.
- Control+H gives the bar at the playhead a name, such as Verse or
  Chorus. A section starts there and runs to the next name. When the
  playhead comes into a section its name is said after the bar number
  ("Bar 17, Chorus"), also while the song plays; T says the section you
  are in. H goes to the next section and Shift+H to the one before.
  Control+Shift+H lists the sections with their bars: Enter goes to
  one, F2 gives it another name, Delete takes the name away.
- On a bar where a section starts, Control+D and Control+B offer the
  length of that section, so deleting or copying a whole chorus is one
  key and Enter. Where bars marked with [ start, they offer those.
- Section names, and the bars marked with [ and ], move with inserted
  and deleted bars. Each of these is undone with Control+Z. Section
  names are saved with the song.
- While Play notes is on, H is a note: use the Song menu then (Alt+N),
  or turn Play notes off with N first.

Mixing: buses, sends, sidechain, automation, export choices, autosave
---------------------------------------------------------------------

- Shift+B makes a bus: a track of its own kind, said "bus", that plays
  no loops and mixes what tracks send to it (one reverb for many tracks,
  a drums bus). It has effects (E), volume, pan, mute and solo. Buses
  stay on when another track is solo ("solo-safe").
- B on a track opens its Sends: A or Insert adds a send to a bus, Left
  and Right make it a decibel quieter or louder, Enter types a level, P
  takes it before or after the track's volume, Delete takes it away. The
  last line is where the track's sound goes: to the whole song, or into
  a bus.
- An effect that can listen to another track (Sona Studio's own
  Compressor, the Calf Sidechain compressor, gate and limiter) has
  "Listens to" as the first line of its settings: Enter there chooses
  the track, for example a kick that ducks the bass.
- A on a track opens its Automation (Shift+A: the whole song's): volume,
  pan, mute, each send, and any setting of its sound or effects that
  moves by itself as the song plays. Each is a list of points, "Bar 9:
  3 decibels quieter, straight line to the next point". Insert or A adds
  a point at the playhead, Left and Right change it, Enter types a value,
  Shift+Left and Shift+Right move it, C chooses a straight line, a
  smooth curve or a jump, Delete takes it away, Control+C and Control+V
  copy and paste points. Control+Shift+A records automation while the
  song plays: what you move (volume, pan, mute, a setting, a MIDI knob)
  is written as points, in touch mode at first (latch and write are in
  the Mix menu, How recording writes).
- Control+Shift+F: export choices, kept with the song: WAV, FLAC, MP3,
  Ogg Vorbis or Opus; 44.1, 48 or 96 kHz; 16, 24 or 32-bit; dither; the
  quality; a loudness target (minus 14 LUFS for streaming and others);
  the whole song, the marked bars or between two markers; and each track
  and each bus as a file of its own.
- Shift+F2 renames a track or bus; Alt+Shift+Up and Alt+Shift+Down move
  it up or down.
- A song with unsaved changes is autosaved every 2 minutes to a file of
  its own, never over your song; if Sona Studio stops without saving, it
  offers the song back the next time. Saving over a song keeps the last
  5 saves in Music, Sona Studio, Backups. Both are changed in the File
  menu: Autosave, Backups kept.

Clips, how loud, exports and templates (ideas from REAPER and OSARA)
-----------------------------------------------------------------------

A clip is one thing on a track: a loop, a part you played, or a
recording.

- Page Down and Page Up in Song go to the next and the previous clip on
  the track you are on, and say its name, its bar and which of how many
  it is, for example "Pop bass, bar 9, clip 3 of 5".
- Shift+Left and Shift+Right move the clip at the playhead a beat earlier
  or later; with Control as well, a bar. The playhead goes with it. A
  clip does not go over another one or before the start of the song.
- Control+K splits the clip at the playhead in two there. Delete then
  takes the half at the playhead away: that is how a recording is
  trimmed. Control+Z undoes either.
- Micro edits, by the nudge amount: one setting for every nudge key, from
  a beat down to a tick (960 ticks to a quarter note). Alt+Comma and
  Alt+Period make it coarser and finer (it starts at a sixteenth note and
  is kept for every song). Comma and Period move the clip at the playhead
  earlier and later; Shift+Comma and Shift+Period slip what is inside it,
  the clip staying where it is; Control+Comma and Control+Period trim its
  start, Control+Shift+Comma and Control+Shift+Period its end. Each says
  exactly where, for example "bar 3, beat 2, plus 12 ticks". Slash says
  where exactly the playhead and the clip are. In the Notes list (F2),
  Shift+Left, Shift+Right, Shift+L and Shift+S go by the nudge amount,
  and G puts the note at a place typed as bar.beat.tick, like 5.2.480.
- Positions as bars, beats and ticks: Alt+Slash (or the View menu) has
  every place said as three numbers, "5, 2, 480", as Pro Tools, Logic and
  Cakewalk show them. Off at first; Alt+Slash again turns it off.
- The loop library's timing was checked: loops that came in late or
  early, or whose tempo or length was a little off, now land on the click.
  I on a loop says "Timing checked", what was put right, or "Timing
  uncertain" (no clear beat: it plays as it came). The Timing filter can
  show only the checked ones.
- Shift+Enter opens the clip's menu (it is also in the track's menu).
  For a recording, a recorded loop or one of My loops it also has: its
  own volume louder and quieter, Normalize (its loudest moment a decibel
  below the top), Fade in and Fade out (from a sixteenth note to 4 bars),
  and As it came. These are kept with the song and go with the clip when
  it is copied. I says them.
- Audio editing, in the Clip menu (Alt+C) and the clip's menu: Alt+[ and
  Alt+] trim the clip's start and end to the playhead; the nudge amount
  goes on past a tick to a grid step, 10 milliseconds and 1 sample; fade
  shapes (even, slow at first, fast at first, S-curve); a crossfade with
  the clip just before (10 to 500 milliseconds); the clip's own volume
  typed in decibels; Reverse; pitch in semitones and cents, its speed
  kept; Phase invert; Mono; stretch a recording to the song's tempo or to
  a length in bars; Strip silence (what counts as silence and for how
  long, as plain choices); Alt+Page Down and Alt+Page Up go from peak to
  peak in the clip, Alt+Home to its loudest moment. Bring in sound files
  at the playhead (several at once each on a track of its own, lined
  up); Bounce this track in place (a recording of it on a new track
  below, the track muted and kept); F freezes the track you are on, or
  unfreezes it. After each edit about three seconds from just before it
  are played, so it is heard; Clip, Hear each edit turns that off. Each
  is undone with Control+Z and saved with the song.
- Shift+Space while the song plays stops it and leaves the playhead where
  it stopped, so a place found by ear can be worked on. Space still stops
  and goes back to where playing began.
- Control+L says how loud the whole song is: the bar of its loudest
  moment and how far below the top that is, and its loudness in LUFS,
  with what streaming services would do with it (they play songs at about
  minus 14). Control+Shift+L says the same of the track you are on,
  alone. Nothing is played aloud: it is measured in a moment.
- The File menu also has: Export the marked bars (the bars marked
  with [ and ], as a sound file of their own); Export each track as a
  sound file of its own (in a folder "SONG tracks", each as long as the
  song so they line up in another program); Save as a template (the
  tracks with their sounds, effects, volume and pan, and the tempo and
  key, with nothing on them); and New song from a template. Templates are
  in Music, Sona Studio, Templates.
- Any style of music: Control+Shift+N (or File, New song from a genre)
  makes a new song from one of 31 genres and variants: pop, rock, metal,
  blues (also a slow twelve eight blues), jazz (also a jazz waltz), swing
  and big band, funk, soul and R and B (also a six eight ballad), gospel
  (also a twelve eight ballad), country (also a country waltz),
  bluegrass, folk, salsa, bossa nova, cumbia, reggaeton, reggae, hip hop,
  trap, house, techno, drum and bass, ambient, orchestral and film, a
  string quartet and a minuet. It asks the genre, tempo, key and length
  (the genre's own are offered), then makes the band's tracks with real
  instruments and a calm first arrangement in named sections, written as
  notes in your key. Grooves, in Library, has every genre's drum
  grooves and fills, bass lines, chords and melodies one at a time: Enter
  goes into a genre and a player, Up and Down play each pattern,
  Control+C copies, Control+V pastes on your track, Control+T on a new
  track with the band's instrument, Backspace goes back, I says what it
  is. Each style is in its own time signature: a new waltz song is in
  three-four, the soul ballad in six-eight, the slow blues and the gospel
  ballad in twelve-eight. The last line of Grooves is Played grooves:
  about 8,000 drum grooves and fills played by ten real drummers, kept as
  notes with every hit where it was played (Magenta's Groove MIDI
  Dataset, CC BY 4.0, credited when you export). Enter gets them the
  first time (3 MB), then shows them by style and tempo, said like "Funk,
  96 beats a minute, 4 bars, drummer 3, beat"; two lines at the top show
  beats or fills only, or one length only. Up and Down play them,
  Control+C, Control+V and Control+T as above; they play on the kit of
  the drum track they land on.

Another sound for a track, its settings, and effects

A track starts with the sound of the first loop you paste on it. In Song,
on a track, these open a window each (and Enter or the Menu key on a
track opens a menu with all of them, with playing and recording notes,
and with copy, mute, solo, louder, quieter, an octave higher or lower,
and delete):

- O: Sounds. On the left are the kinds of sound: Sona Studio's own;
  then "Real instruments", 128 of them by family (pianos, organs,
  guitars, basses, strings, brass, reeds, flutes and more); then
  everything in Surge XT, the synthesizer that comes with Sona Studio
  (about 3,000 sounds, by kind: basses, keys, leads, pads and so on);
  then every other instrument plugin on the computer. Four more
  synthesizers come with Sona Studio, each under its own name: Dexed,
  the DX7 synthesizer of the 1980s; Odin2, with about 260 sounds of its
  own ("NAME, preset in GROUP", such as Bass, Pads, Leads, Keys);
  ZynAddSubFX, with 1,150 sounds ("NAME, BANK"); and Vitalium, the free
  version of Vital, which has no sounds of its own: you start from its
  plain sound and shape it with P.
  Tab goes to Search, and again to the sounds of the kind. Up and Down
  play each
  sound with the track's own notes, so you hear what your song would
  sound like; Space stops it or plays it again. Enter takes the sound,
  Escape leaves the track as it was. The track takes the sound's name.
  Words typed in Search find sounds in every kind; Down goes to them.
  A sound you take is made about as loud as the one before it, so your
  song stays balanced. Loops you paste later on a track whose sound you
  chose are played by that sound. A new sound plays the same notes as
  the old one, as high or as low as they were; Shift+Up and Shift+Down
  in Song move the track an octave. A drum track is offered drum kits:
  Sona Studio's own, and five kits of real recorded drums (Black Pearl,
  Red Zeppelin, Blonde Bop, Blonde Bop HotRod, and Buskman's Holiday
  percussion), and four synthesized kits made by Geonkick (Time kit,
  Dark Side of Synth kit, Unfa's kit, Digital samba kit). A drum track
  also has "Synthesized kicks, made by Geonkick": 44 kick drums, each of
  which plays only the kick drum of the loops on its track. Geonkick's
  kits and most of its kicks ask for credit when you share a song (CC
  BY); Sona Studio writes the credits file when you export. A track of
  recorded loops has its own sound and none to
  choose. A plugin's own sounds (programs and presets, and VST3 preset
  files in .vst3/presets in your home folder or /usr/share/vst3/presets)
  are listed under its name. When the track has only a few notes, Up
  and Down play a demo made for that kind of instrument (chords, a bass
  line, a tune or a groove, in the song's key); D switches between
  "Hear it with your track's notes" and "Hear its demo", and the choice
  is kept.
- Instruments, the last lines of Library: every sound a track can
  have, to browse like loops. Enter goes into a kind, Backspace goes
  back, Up and Down play each instrument's demo, Search finds them.
  Control+C copies one; in Song, Control+V gives the track you are on
  that sound (a drum kit goes on a drum track), Control+T makes a new
  track with it, and in an empty song Control+V makes that track.
- Sampled instruments: real recorded instruments, free for any music.
  They are downloaded once, when you ask: in Sounds (O), the kind "Get
  sampled instruments" has a line for each collection, with what is in
  it and how big it is; Enter asks, then gets it, and says the progress
  while you go on working (Enter again stops it; what came is kept, and
  it goes on after Sona Studio was closed). Several can be got at the
  same time: Enter on another line starts it too; three are got at once
  and the others wait their turn. Each line says how far it is, and
  progress is said in one sentence for all of them ("3 downloads: 40, 12
  and 5 percent"). The last line, Get everything, gets every collection
  not here yet: it says the whole size and the free room first, and warns
  plainly when it will not fit, but does not refuse. The
  collections: Pianos (about 850 MB: the Salamander concert grand, an
  upright, an old honky-tonk piano, two electric pianos); Guitars,
  basses, organs and drums (about 590 MB: classical and electric guitars,
  ukulele, two basses, four organs, accordion, tenor saxophone, clarinet,
  and MuldjordKit, a real drum kit); Percussion, world instruments and
  synthesizers (about 210 MB); Orchestra (about 2.2 GB, VSCO 2
  Community Edition: strings, brass, woodwinds, harp, orchestral
  percussion, pipe organ); Versilian keyboards (about 1.3 GB, from the
  Versilian Community Sample Library: a Kawai grand, a Yamaha upright,
  five harpsichords, a Renaissance organ, three FM pianos); Versilian
  folk and world instruments (about 760 MB: recorders, ocarina,
  harmonicas, didgeridoo, harps, dan tranh, psaltery, kalimbas, mbiras,
  balafon, vibraphone, marimba, chimes and more); Karoryfer guitars and
  basses (about 900 MB: Growlybass, Emilyguitar, Black and Green
  Guitars); Karoryfer strings, brass and reeds (about 1 GB: a double bass,
  a cello, a tuba, alto and baritone saxophones, bagpipes, String
  Cyborgs); and Osiris piano (about 490 MB). All of these new ones are
  CC0, free for any music. Their instruments are then in
  Sounds as "Sampled instruments: Pianos" and so on; drum kits are
  offered on drum tracks. DrumGizmo kits are there too, one line each:
  big drum kits recorded with a microphone on every drum, played by
  DrumGizmo, which comes with Sona Studio. The DRS kit (a rock and pop
  kit, 2.8 GB to download, about 410 MB stays), MuldjordKit 3 (metal and
  rock, 2.5 GB, about 480 MB stays), Aasimonster (death metal, 2.4 GB,
  about 400 MB stays), CrocellKit (a big metal and rock kit, 5.6 GB to
  download, about 16 GB free needed while it is made ready, about
  1.3 GB stays), the Shitty kit (a raw garage kit, 370 MB) and the
  Sommerhack kit (things that are not drums, 12 MB). When one has downloaded, Sona Studio mixes its microphones into
  left and right and removes what it does not need, which takes a minute
  or so and is said; it is then offered on drum tracks. The Salamander
  piano, MuldjordKit and the DrumGizmo kits ask for credit when you
  share a song (CC BY): Sona Studio writes the credits file when you
  export. A song whose sampled instrument is not on this
  computer says so when it is opened; that track plays its own sound
  meanwhile. They are kept in .local/share/sona-studio/samples in your
  home folder.
- P: the settings of the track's sound, every one of them as a line,
  for example "A Filters: A Filter 1 Cutoff: 454.53 Hz". Surge XT has
  several hundred, so there is a Search field above the list. Left and
  Right make the setting a little lower or higher and say the new
  value; Page Down and Page Up change it more; Home and End go to the
  lowest and the highest; Enter lets you type a value (a number the way
  the line shows it, a name such as "Saw", or a percentage such as
  "50%"); Backspace puts it back. Space plays the song and stops it, so
  you hear the change. Escape closes the window; what you changed is
  kept with the song, and Control+Z then undoes the whole visit.
- E: the effects of the track; Shift+E: the effects of the whole song.
  A adds one: Reverb (the sound of a room), Echo, Tone (bass, middle,
  treble), Compressor (evens out loud and quiet), Chorus, Phaser,
  Low-pass filter, Auto pan, and then every effect plugin on the
  computer. Auto pan moves the sound left and right by itself, in time
  with the song; its two settings are how fast (from once every 4 bars
  to twice a beat) and how wide. Some
  come with Sona Studio: the Dragonfly reverbs (a hall, a room, a
  plate), and Automatic mastering, which belongs on the whole song
  (Shift+E): it makes a finished song even and loud enough by itself.
  Effects work one after another. Enter opens an effect's settings,
  the same kind of list as above. B switches an effect off and on
  without taking
  it away, Alt+Up and Alt+Down move it earlier or later, Delete takes
  it away. Each of these can be undone.

F1 in each of these windows says its keys. Sounds and effects are kept
in the song file, and they are in the sound file you export. What you
play on a MIDI keyboard or on the computer's keys, and the parts you
record, are played by the sound the track has, through its effects.
While Play notes is on, the letters play notes, E, O and P among them:
open Sounds, Settings and Effects from the track's menu then (Enter or
the Menu key), or turn Play notes off with N first.

Plugins: Sona Studio uses instruments and effects in the VST3, LV2 and
VST2 formats. It finds those installed with Sona Manager, and those you
put in these folders in your home folder: .vst3 (VST3), .lv2 (LV2), and
.vst or .lxvst (VST2 for Linux: files that end in .so). A plugin that is
there in more than one format is offered once: VST3 first, then LV2,
then VST2. A VST2 plugin's own programs (its presets) are sounds in the
Sounds window, as any plugin's are. CLAP plugins can't be used yet: the
sound engine Sona Studio is built on can't load them; many CLAP plugins
come as VST3 or LV2 too (Surge XT does). The first time you open
the Sounds window or the Effects window, Sona Studio looks for plugins
by itself, and says "Looking for plugins." if that takes more than a
moment. F5 in the Sounds window
or the Effects window looks for new ones and says what it found. A
plugin that crashes, or never answers, while it is being looked at is
left out and named; the song plays on meanwhile. Shift+F5 also tries
those again. If a song uses a
plugin that is not on this computer, Sona Studio says which one when
the song is opened, and plays the rest. Plugins you buy that are made for
Linux, such as Pianoteq or the u-he synthesizers, work the same way: put
them in .vst3 or .lv2 in your home folder and press F5. Kontakt does not
work (it is made for Windows and Mac, and is used through its own
window), but many Kontakt libraries also come as SFZ files, which sfizz
plays: the sampled instruments above are SFZ too.

More effects: seven packs of free effects can be added when you want
them (they are not installed at first, and not on the install disc). In
the Effects window (E or Shift+E), press A; the line above "Windows
plugins..." at the end of the list is "Get more effects...". Enter on it
lists the packs, each with whether it is installed, its size and what is
in it:
- Studio effects: LSP (about 105 MB): compressors, limiters, gates,
  expanders, de-essers, equalizers, multiband dynamics, delays, chorus,
  flanger, phaser.
- Studio effects: Calf (about 150 MB): reverb, vintage delay, compressor,
  equalizers, chorus, rotary speaker, tape, saturator, vinyl and more.
- Studio effects: x42 (about 110 MB): an equalizer, a peak limiter, a
  compressor, autotune, stereo balance.
- Studio effects: Airwindows (about 45 MB): about 180 small effects.
- Studio effects: Chow (about 95 MB): tape machine, phaser, Centaur
  overdrive.
- Studio effects: ZamAudio (about 70 MB): ZamVerb (a convolution reverb
  with real rooms built in), a maximizer, compressors, equalizers and
  more.
- Studio effects: Guitar (about 65 MB): Guitarix and GxPlugins, guitar
  and bass amplifiers, cabinets and pedals.
Enter installs the one that is chosen, as Sona Manager does (the
password window asks first, if your computer needs a password); Alt+A,
Install all packs, installs every one not installed, after saying the
whole size and the free room. Sona
Studio says how far it has got, then looks for the new effects by
itself and says how many came, for example "18 new effects in the list
of effects to add". Delete removes a pack again. The most useful effects
of each pack have a plain name and say what they do, such as "LSP
Compressor (evens out loud and quiet)", and come first in the list. The
packs are also in Sona Manager's Popular Software, under Making audio
and video, or: sona add sona-studio-effects-lsp (or calf, x42,
airwindows, chow, zam, guitar).

More instruments: in the Sounds window (O), the last kind but one is
"Get more instruments...". Enter on it lists packs of free instruments,
each with whether it is installed, its size and what is in it; Enter
installs one as Sona Manager does, Delete removes it, Alt+A installs all
that are not installed (after saying the whole size and the free room):
- Studio instruments: OB-Xd and TAL-NoiseMaker (about 75 MB): two
  analog-style synthesizers and Wolpertinger; TAL-NoiseMaker's 347 sounds
  are named by kind ("Dirty Snow, lead"), basses first.
- Studio instruments: String Machine (about 50 MB): the string ensemble
  keyboards of the 1970s, 18 sounds.
- Studio instruments: Helm (about 150 MB): a synthesizer with 274
  sounds, by kind.
- Studio instruments: JC303 acid bass (about 80 MB): the TB-303 bass.
- Studio instruments: synthv1 (about 690 MB, it brings Qt): a classic
  two-oscillator synthesizer with many settings.
- Studio instruments: FluidR3 sound set (about 220 MB) and MuseScore
  General sound set (about 285 MB): other recordings for the 128 Real
  instruments. The kind just before the Real instruments, "Real
  instruments' sound set", chooses which set they come from (GeneralUser
  GS, which comes with Sona Studio, at first). The choice is yours, for
  every song; a track keeps the set it was given. A song whose set is not
  on this computer plays GeneralUser GS and says so when it is opened.
After installing, Sona Studio looks for the new instruments and says
how many came; after removing one, its instruments leave the list when
Sona Studio is opened again. The packs are also in Sona Manager's
Popular Software, under Making audio and video, or: sona add
sona-studio-instruments-helm (or obxd-tal, string-machine, jc303,
synthv1, gm-fluidr3, gm-musescore).

Windows plugins: instruments and effects made for Windows, in the VST3
or the VST2 format, can be used too. They run in Wine, through a program called
yabridge. This needs an extra program that is not installed by itself,
because it takes about 1.9 GB: in Sona Manager, go to Popular Software,
and under Making audio and video choose "Windows plugins for Sona
Studio". In Sona Studio, the last line of the kinds in the Sounds window
(O), and the last line of the effects to add in the Effects window (E,
then A), is "Windows plugins...". Enter on it opens a small window:
- When the extra program is not installed, the window says so and how
  to get it, and has a button that opens Sona Manager on Popular
  Software. Press Look again, or F5, when it is installed.
- When it is, the window lists your Windows plugins. A adds one, and
  asks where it comes from: an installer (.exe or .msi) or a zip file;
  an installer, going through its own window; or a folder. A VST2
  plugin's .dll file can also be chosen on its own. From a zip file or a
  folder, Sona Studio takes whatever in it ends in .vst3, and each .dll
  that is a VST2 plugin (not the other .dll files beside it). An
  installer is run without showing its window when it is of a kind that
  can be; Sona Studio then says whether a plugin appeared. If none did,
  add it again the second way: the installer's own window opens, which
  is a Windows window that the screen reader reads; choose the 64-bit
  VST3 version there if it asks (VST2 works too), and leave the folder
  as it suggests. The
  first time, Wine needs a minute to get ready.
- Sona Studio then looks for the plugin and says whether it can be used,
  for example "Glass Pad is ready: an instrument." In the list, a VST2
  plugin has "(VST2)" after its name. It is then among the
  kinds of sound, or the effects to add, with "(Windows)" after its name
  in the Sounds window.
- Delete removes the plugin that is chosen, after asking. Songs that
  use it then play without it. F5 makes the plugins ready again and
  looks for them.
Sona Studio keeps Windows plugins in a Wine folder of its own (in your
home folder, .local/share/sona-studio/wine), apart from your games and
other Windows programs. VST2 plugins go in its folder Program Files,
VstPlugins, which installers are told about; Sona Studio also looks in
the other usual VST2 folders there. Only 64-bit plugins can be used. Not every Windows plugin works this way, and plugins with strong
copy protection often do not. If the Windows side of
a plugin crashes, Sona Studio deals with it as with any plugin that
crashes (below).

If a plugin crashes: plugins are programs by other people, and one that
crashes while your song plays, or while it is loaded, stops Sona Studio's
sound engine. So does one that stops answering while the song plays: the
sound would stop for good, so after fifteen seconds Sona Studio treats
it the same way, and says "stopped answering" instead of "crashed". Your
song is not in that engine, and is never lost. Sona
Studio starts the engine again by itself, switches that plugin off in
your song, and says so in one sentence, for example "The plugin Fuzz
crashed. Sona Studio started its sound engine again and switched Fuzz
off on Electric piano. Your song is safe." The song is stopped; Space
plays it again, without that plugin.
- An effect that crashed stays in the Effects window, as "switched off
  after it crashed". B switches it on again when you want to try it
  once more.
- An instrument that crashed is set aside, with its settings. Its track
  plays Sona Studio's own sound meanwhile, and its line in Song says
  "its sound NAME crashed and is switched off". The track's menu (Enter)
  has "Switch NAME on again"; taking the same sound again in the Sounds
  window (O) does the same.
- A plugin that crashes while you are only hearing it in the Sounds
  window changes nothing in your song. Sona Studio leaves that plugin
  alone until it is opened again.
All of this is kept with the song and can be undone. If the engine stops
again right away and Sona Studio cannot tell why, or three times in a
row, it stops trying, and asks you to save the song (Control+S) and to
close Sona Studio and open it again.

The loop library: about 8,000 recorded loops

Besides its own loops, Sona Studio can have about 8,000 loops recorded
by people (drums, bass, keys, guitar, synths, pads, vocals and other
sounds), from the Freesound Loop Dataset. They are not part of Sona: in
Library, the last line is "Get the loop library"; press Enter on it (or
Tools, Get the loop library).
It is downloaded once from Zenodo, a research archive: 8.8 GB. Then the
loops are unpacked and made ready, which takes a few minutes, and the
download is removed; about 4 GB stays. While it is made it needs about
13 GB free; Sona Studio says so first if there is not enough room.
Progress is said every 5 percent, and you can go on making music
meanwhile. Enter on that line again stops it; if Sona Studio is closed
while it downloads, it goes on from where it was the next time.

Only loops that anyone may use in songs are kept: those given to
everyone (CC0) and those that ask to be credited (CC BY). When you export
a song that uses loops of the second kind, Sona Studio also writes NAME
credits.txt next to the sound file. If you share the song, put those
credits with it, for example in its description.

- In Library, the recorded loops come after Sona Studio's own, one
  line for each kind of instrument, and "All recorded loops".
- Then come Search, Style, Tempo, Key and Sort. Type words in Search (a
  name, an instrument, a style, who made it); Down or Enter goes to the
  loops found. Tempo can be "Near the song's tempo".
- Each line says the name, the instrument, the tempo, the key and the
  length, for example "Funky guitar riff, Guitar, 96 beats a minute, A
  minor, 2 bars". A long list shows 200 at a time; Enter on the last
  line, "More loops", shows the next ones.
- Up and Down play each loop as it was recorded, at its own speed and
  key. Pasted in the song, it plays at the song's tempo and in the
  song's key (never moved more than 6 semitones, and drums never). K,
  anywhere, turns the key part off and on: then recorded loops keep
  their own key.
- I says who made the loop, its licence, its style and its Freesound
  page. In Song, I says it for the loop at the playhead.
- Control+C and Control+V copy and paste them like any loop; they go on
  tracks called Recorded drums, Recorded bass and so on.
- A song that uses a recorded loop that is not on this computer (for
  example a song from someone else) says which loops are missing when it
  is opened; the rest plays, and nothing is lost when it is saved.

Your own loops: put .wav, .flac, .ogg or .mp3 files in Music, Sona
Studio, My loops (the folder is there already), and they are in Loop
kinds under My loops. A tempo in the file name, like "Funk 95 bpm.wav"
or "120BPM beat.flac", makes a loop follow the song's tempo. Without one
it plays once, as it is.

Playing notes, and recording what you play

A MIDI keyboard works as soon as it is plugged in, before or after Sona
Studio starts. Sona Studio says "MIDI keyboard connected" and its name.
From then on its keys play the track you are on in Song, through that
track's instrument, whether the song is playing or not. Its pedal, pitch
bend and modulation wheel work too. On the Drum kit track the keys hit
the drums. A track of recorded loops has no instrument, and Sona Studio
says so. Control+M says which keyboards are connected.

No MIDI keyboard? In Song, N turns "Play notes" on: the computer's keys
become a piano for the track you are on.

- The middle row of letters, A S D F G H J K, is the white keys from C.
  W, E, T, Y and U, in the row above, are the black keys between them.
  L and the semicolon go on up, with O and P as their black keys.
- Z and X move the keys an octave down and up. Comma and period play
  softer and louder.
- Several keys together make a chord. (Some computer keyboards can't
  tell more than a few keys held down at once.)
- On the Drum kit track the middle row hits the drums: A kick, S snare,
  D closed hi-hat, F open hi-hat, G clap, H and J toms, K crash, L ride.
- Space, the arrow keys, C for the click and M for mute still do what
  they always do. N or Escape turns Play notes off; so does leaving
  Song.
- In a song with no tracks yet, N first makes a track to play on: with
  the sound of the loop you copied or chose in Loops, or else an
  electric piano.

F4 turns "say notes" on and off: each note is said as you play it ("C
4"), and a chord by its name ("C major"). It is off unless you turn it
on, because speech always comes a moment after the music.

Touch pads: Control+Shift+D (or Tools, Touch pads) opens pads to play
with your fingers on a touchscreen, several at once, or with the mouse or
the keys. They play the track you were on in Song. F11 fills the screen
with them; F1 says the keys; Escape closes. Four pages: Alt+D Drum pads,
Alt+X the XY pad, Alt+N the notes pad, Alt+B drum pads and XY pad side by
side.

- Drum pads: 16 pads, pad 1 at the bottom left. On a drum track each is a
  drum, on another track a note of the song's scale. Struck higher up a
  pad is louder (or by how hard it is pressed, if the touchscreen tells).
  Keys: Z X C V pads 1 to 4, A S D F 5 to 8, Q W E R 9 to 12, 1 2 3 4 13
  to 16, held as long as the key. Comma and period: softer and louder.
  Each pad is a button the screen reader reads, "Pad 1, kick".
- The XY pad: one finger on a square moves two settings. At first the
  filter of the Touch effects (across: how open, up: how much it rings);
  the Effect drop-down (Alt+E) also has Echo, Beat repeat (a stutter) and
  Gate, all in time with the song, or Settings you choose (Alt+A for
  across and Alt+P for up: any setting of the track's sound, its effects
  or the whole song's effects). On (Alt+O): the whole song, or this track.
  The first move adds the Touch effects there and says so (Control+Z
  takes them away); at rest they leave the sound exactly as it was.
  Lifting the finger (Alt+L) goes back to the start, or holds. Slash, or
  a tap with a second finger, says where the point is: "cutoff 60
  percent, resonance 30 percent". From the keys: the arrow keys move the
  point while held (Shift slower, Control faster); letting go is lifting
  the finger.
- The notes pad: two rows of 8 notes of the song's scale, the upper an
  octave higher. A finger sliding along a row plays each note it comes
  to. Keys: A to K the lower row, Q to I the upper; Z and X an octave
  down and up.
- Control+R records what you play on the pads into the track, as R in
  Song does, and the XY pad's moves as automation; Space or Control+R
  stops. With automation recording on (Control+Shift+A), the XY pad's
  moves are written whenever the song plays.

Recording: R, in Song, records what you play on the track you are on,
from the bar the playhead is in. You hear four clicks, one bar, and then
it records, while the rest of the song plays along. After the four
clicks the click is on or off as you set it with C. Space or R ends the
recording. Sona Studio then says, for example, "Recorded 14 notes on
Electric piano, bars 5 to 8".

- What you recorded is a part. It sits on the track like a loop: Left
  and Right find it, W names it, Delete removes it, and Control+Z undoes
  the recording.
- If the track already has a loop where you played, the part goes on a
  new track with the same sound, and Sona Studio says so.
- Notes land where you played them. Q quantizes the part at the
  playhead: at first every note moves to the nearest sixteenth note.
  Shift+Q chooses the grid (quarter to thirty-second notes, or
  triplets), the strength (100 percent onto the grid, 50 half way) and
  the swing (0 to 75 percent; 33 is a triplet shuffle); the song keeps
  the choice for Q. U humanizes the part: each note a few milliseconds
  earlier or later and a little softer or harder, the same every time;
  Shift+U chooses how much. Control+Z brings your own timing back.
- Control+C in Song copies the loop or part at the playhead on the track
  you are on; Control+V pastes it at another bar, as with loops.
- A part keeps its own notes when you change the song's key. It follows
  the tempo.
- Notes are recorded, and how hard you played them. A note held by the
  pedal is as long as the pedal held it. Pitch bend and the modulation
  wheel are heard while you play, but they are not recorded.

Notes as a list: F2, in Song, opens the notes of the part at the
playhead, one line for each note, said the way a musician would say it:
"C 4, bar 1 beat 2, a quarter note, loud".

- Up and Down go through the notes, and each is played as you come to
  it. Space plays it again.
- Left and Right move the note earlier and later by a sixteenth note.
- U and D move it up and down a semitone; with Shift, an octave. On the
  Drum kit track they go to the next and the previous drum.
- L and S make it longer and shorter. Plus and Minus make it louder and
  softer.
- A adds a note after the one you are on. A key played on a MIDI
  keyboard adds that note, so a tune can be put in one note at a time.
- Delete removes the note. Escape closes the list; one Control+Z then
  takes back everything you changed there.
- E (or Shift+Insert) adds a controller (sustain pedal, modulation,
  expression and the rest), a pitch bend or a program change. Each is a
  line too, like "Sustain pedal down, bar 2 beat 1": Left and Right move
  it, U and D change it, Enter types its value, Delete removes it. They
  are played with the part and kept in MIDI files.
- K: each note says its scale degree ("the 3rd of the scale"), or not.

F2 on one of Sona Studio's own loops shows its notes too. If you change
them, that loop becomes a part of this song, with the notes it has now.

MIDI tools, in Song, on the track you are on (also in its menu, Enter).
They write notes in the song's scale, at the playhead or in the bars
marked with [ and ], and each is one Control+Z. Their windows have Hear
it (Alt+H): it plays the change with the song before you keep it.

- D: a hi-hat roll, the quick trap "brrr": its rate (sixteenths to
  sixty-fourths, triplets, or a ratchet that speeds up), length, drum or
  note, velocity shape, pitch rising or falling, and a pan sweep, from
  the left into the centre at first, written as pan automation. With a
  sweep it goes on a track of its own, so only the roll moves. Presets:
  trap roll, triplet roll, ratchet, build-up, 808 roll. Shift+D: the last
  roll again.
- G: generate a rhythm, a Euclidean rhythm, an arpeggio, a chord
  progression of a mood, a melody or a bass line. The same take number
  makes the same notes; Shift+G makes the next take.
- X: transform the part at the playhead: transpose, move by scale steps,
  invert, reverse, twice as long or half, legato, staccato, randomise,
  strum, velocity rising, falling or swelling, snap to the scale,
  arpeggiate.
- V: a variation of the part or groove at the playhead; V again for the
  next.
- Shift+K: the song's scale on its key (dorian, pentatonics, blues and
  more), snapping the notes played with N to it, and scale degrees in
  the Notes list.

Grooves (Loop kinds) now have ten drum grooves and roll fills, eight
bass lines, eight chord patterns and six tunes for every genre's players.

Knobs, sliders and buttons of a MIDI controller

A MIDI keyboard or controller with knobs, sliders or buttons can turn the
settings of a sound or an effect, and start and stop the song.

- A knob for a setting: open the settings of a track's sound (P) or of
  an effect (Enter on it in Effects), go to a setting, and press L. Sona
  Studio says "Move a knob or a slider on your MIDI controller". Move
  one, and it says, for example, "Knob 74 on Launchkey now turns Filter
  Cutoff". From then on that knob turns that setting, over its whole
  range, whichever track you are on and whether the song plays or not.
  A moment after you stop turning, Sona Studio says the new value once.
  The setting's line shows its knob ("... , knob 74").
- L again on that setting, or Shift+Delete, takes the knob away. Escape
  stops learning. A knob has one job: learned for another setting, it
  leaves the first.
- Knobs are kept with the song, on the sound or the effect they belong
  to, and what a knob changed is kept too and undone with Control+Z.
- Control+Shift+M opens MIDI controls. Its first list is the buttons
  for every song: Play and stop, Record, Click on and off, Go to the
  start. Enter on a line, then press a button, a pad or a key on your
  controller: that button does that from now on, in every song. Delete
  takes it away. Its second list (Tab) is the knobs set in this song,
  for example "Knob 74: Electric piano, Filter Cutoff"; Enter or Delete
  on one takes it away.
- If your controller has Play, Stop and Record buttons that send the
  standard messages (MIDI Machine Control), they work without learning.
- A knob or button that has a job no longer plays or changes the
  instrument itself. Knobs that turn endlessly and send steps instead of
  a position are not supported yet.

MIDI files

Sona Studio reads and writes MIDI files (.mid): the files of notes that
music programs and keyboards pass to one another, and that can be found
for many songs.

- Control+Shift+O imports a MIDI file into the song you have open, from
  the bar the playhead is in. Each track of the file becomes a track of
  the song, with one part holding its notes. (A file that keeps
  everything in one track gets a track for each instrument.) Its drums
  go on a drum track with Sona Studio's drum kit. Every other track gets
  the instrument the file asks for, from the 128 real instruments, and
  is named as the file names it, or else for its instrument. Sona Studio
  then says, for example, "Imported Yesterday.mid: 5 tracks, 812 notes,
  bars 1 to 64". One Control+Z takes the whole import back.
- The tempo: an empty song takes the file's tempo, and its key if the
  file names one. If your song already has loops or parts, Sona Studio
  asks whether to keep the song's tempo or take the file's; either way
  the notes keep their places in the bars.
- If the file changes its tempo on the way, an empty song (or one that
  takes the file's tempo) takes the changes too; a song that keeps its
  own tempo keeps it, and Sona Studio says so. The file's markers become
  the song's. Exporting writes the song's tempo changes (a gradual one as
  small steps, read back as one gradual change) and markers. An empty song takes the file's time
  signatures too, with every change. Imported into a song in another
  time, the song keeps its own, and Sona Studio says the file's bars are
  not the song's. Exporting a MIDI file writes the song's time
  signatures.
- Control+O opens a MIDI file as a new song: the same, into an empty
  song. Control+S then saves it as a Sona Studio song.
- What you imported are parts like those you record: F2 shows their
  notes, Q tidies them, O gives a track another sound, Shift+Up and
  Shift+Down move it an octave, and they can be copied and pasted.
- Control+Shift+E exports your song as a MIDI file: NAME.mid in Music,
  Sona Studio, where the sound file from Control+E goes too. It has one
  track for each track of the song that has notes: its loops as they
  sound in the song's key, its parts, in the octave the track is in,
  with the song's tempo and key. Each track is given the standard
  (General MIDI) instrument it plays, or the nearest to its sound, and
  drums are where other programs expect them. Tracks of recorded loops
  hold sound, not notes, and are left out; so are tracks that are
  muted. Sona Studio says which.

Recording from a microphone

Sona Studio records your voice, or an instrument, from a microphone or
from any sound input: a headset, a USB microphone, a sound interface, a
line in. Nothing is ever recorded unless you press Control+R, and the
microphone is only open while you check it or record from it.

First check the microphone: Control+Shift+R, anywhere. It lists the
computer's sound inputs by name. The first line, "The computer's
microphone", is whichever one the computer itself uses (the one chosen
in Sona Manager, Sound).

- Up and Down go through the inputs. Enter uses the one you are on from
  now on, and listens to it for three seconds: speak or play as you will
  when you record. Then Sona Studio says "Good level", "Too quiet: move
  closer, or turn the input up", or "Too loud: it distorts". There is no
  meter to look at; this is it. The input's volume is in Sona Manager,
  Sound, in the list of microphones. Listen again after you change
  something.
- If it says "Nothing was heard", the microphone is switched off, muted,
  or not the one you think.
- H turns "Hear yourself while recording" on and off (it is also a
  check box there). It is off unless you turn it on: with speakers
  instead of headphones the microphone would hear itself, and it howls.
  With it on you hear yourself a moment late; many people prefer it
  off.
- Escape closes the list. Your choices are kept.

Then record: in Song, go to the bar where you want to come in, and
press Control+R. You hear four clicks, one bar, and then it records,
while the song plays along. After the four clicks the click is on or
off as you set it with C. Space or Control+R ends the recording (so do
the Stop and Record buttons of a MIDI controller, if you gave it some).
Sona Studio then says, for example, "Recorded 12 seconds on Microphone,
bars 5 to 9". Use headphones, or the microphone records the song as
well.

- The recording goes on the track you are on if that is a Microphone
  track with room there. Recorded again from the same bar, over a
  recording that is there, it becomes a take of that recording (see
  "Several tracks at once, punch, loop recording and takes" below). If
  the track is taken there otherwise, it goes on a new track
  (Microphone 2), and stays where you sang it. From another kind
  of track it goes on a Microphone track with room, or a new one.
- It sits on the track like a loop: Left and Right find it, W names it,
  I says when it was recorded and where its sound file is, Delete
  removes it, Control+C and Control+V copy and paste it, and Control+Z
  undoes the recording.
- It plays as it was recorded. It is not moved when you change the
  song's tempo or key, so set those before you record.
- What you play on the click lands on the beat: Sona Studio takes into
  account how long the sound takes to reach you and to come back. If
  you come in a little early, that is kept too.
- If it was too loud, or came in quiet, Sona Studio says so after the
  recording. If nothing was heard at all, nothing is kept, and it says
  so.
- Each recording is a sound file (WAV) in Music, Sona Studio,
  Recordings, in a folder with the song's name: take 1, take 2 and so
  on. For a song you have not saved yet, the folder has the song's name
  and the time; those recordings stay there when you save the song
  later. Sona Studio never removes a recording's sound file, also not
  when you delete or undo it in the song: remove the ones you don't
  want in Files.
- An exported song (Control+E) has your recordings in it. A song whose
  recording files are gone says which are missing when it is opened;
  the rest plays.
- If the microphone you chose is not plugged in, Sona Studio says so
  and records nothing. It never records from another one instead.
- If a plugin crashes while you record (or the sound engine stops for
  any other reason), what you recorded until about a second before is
  kept and put in the song, and the sentence about the crash ends with
  "The recording from the microphone stopped there, and what came
  before is kept", and where it is. If nothing could be kept, it says
  so.
- Both keys are in the track's menu too, near its end (Enter or the
  Menu key on a track): just before its last line, the whole song's
  menu, so Up twice from its first line reaches them.

Several tracks at once, punch, loop recording and takes

- Shift+R in Song arms the track you are on (again: not armed). With
  tracks armed, Control+R records all of them at once, each from its
  own input, all landing together on the beat. A track of notes that is
  armed records what MIDI keyboards play at the same time. One
  Control+Z takes the whole recording back. With no track armed,
  Control+R records the microphone on the track you are on, as above.
- Shift+I chooses a track's input: the sound input (L listens to it),
  its channels ("Channel 3, mono" for a microphone on a sound
  interface's third input, "Channels 1 and 2, stereo"), and monitoring.
  For a track of notes: the MIDI keyboard it records, and whether a new
  recording over a part is a new take, is merged into it, or replaces
  its notes in those bars.
- Shift+M: monitoring off, on, or automatic (while armed, when the song
  is stopped or recording). You hear the input through the track's
  effects, volume and pan, and Sona Studio says how late it is heard.
  Use headphones. It is never in an exported file.
- Shift+P: punch in and out. Mark bars with [ and ], press Shift+P, and
  Control+R keeps only what comes in between them; what is outside
  stays. Control+Shift+I, Recording options, types the punch points
  (bar.beat.tick, or from the markers), and sets the pre-roll, the
  post-roll and the count-in (none, one or two bars).
- With Loop on, Control+R is loop recording: each time round the marked
  bars is a take, said as it begins ("Take 2").
- Y and Shift+Y in Song: the next take of the recording or part at the
  playhead, and the one before, said with when it was recorded.
- Control+Shift+Y: the Takes window. The takes and the sections of the
  comp as lists: Left and Right choose each section's take, Space hears
  the section with the song, K cuts a section, J joins it to the next,
  Plus and Minus change the crossfades, F flattens the comp into one
  recording. All of it can be undone.
- Shift+W says what is armed and how the next recording goes.


Radio shows with Virtual Cables
-------------------------------

Virtual Cables can send any cable to an Icecast radio server, with the
title of the song that is playing. Open Virtual Cables (Sound and Video
in the menu), select a cable and press S, or use the "Send to Icecast"
button. The first time, it asks for the server, port, mount point, user
name (usually "source") and password; Control+Shift+S, or the "Stream
settings" button, changes them later. A whole address with port and
mount point can be pasted as the server. MP3 at 128 kilobits is the
default. The cable's line says "sending to Icecast" while it is on the
air. If the connection drops it connects again by itself and says so.
A wrong password stops it and says so. It goes on sending when the
window is closed; while the window is closed or in the background, it
tells you of changes in a notification.

Song titles: Sona Media Center, and most other media players, tell the
desktop what they play. Virtual Cables sends "Artist - Title" to the
station each time the song changes, from whichever player started
playing last. A "title between songs" can be set for while nothing
plays. Titles work with MP3 and AAC streams only.

The password is kept apart from the other settings, in a file only you
can read (~/.config/virtual-cables/stream-passwords.json), and is never
on a command line.

Set up a radio show (in the Actions menu, F10, or the button) makes
three cables for a live show with TeamTalk callers. Show: your
microphone and the music (play Sona Media Center into Show Input).
Callers: TeamTalk plays into it, and you hear it. On air: Show and
Callers together; send this one to Icecast. TeamTalk hears Show Output,
so callers never hear themselves come back. If TeamTalk is running, it
is moved there for you; you can also choose a program to play into Show.
Use headphones: speakers would let your microphone pick up the callers.


Station: radio broadcasting
---------------------------

Station is an optional program for people who broadcast: live radio
shows from the terminal, made for screen readers. It has a playlist, a
music library, carts (jingles on the function keys), a link that puts
TeamTalk callers on the air without them hearing themselves back,
recording in several formats, and streaming to an AzuraCast or Icecast
server with song titles.

It is not installed by default. To add it: Sona Manager, Popular
Software, Music and video, Station. Or in a terminal: sona add
sona-station. It then appears in the menu under Sound and Video. Press h
inside it for every key, one per line, and capital Q to quit. Its guide
is /run/current-system/sw/share/doc/station/README.txt.


SonoBus: playing music and talking together
-------------------------------------------

SonoBus (sonobus.net) sends high-quality sound between people over the
internet with very little delay, so a band can rehearse, or friends can
sing or talk together, each at home. Everyone joins the same "group" by
name, with a password if the group has one. SonoBus's own window cannot
be read by a screen reader, so Sona has a window of its own for it,
called SonoBus in the menu. It runs SonoBus in the background, from
Sona's copy of SonoBus with a control socket
(github.com/chasecichorz/sonobus).

It is not installed by default. To add it: Sona Manager, Popular
Software, Music and video, SonoBus. Or in a terminal: sona add
sona-sonobus. It then appears in the menu under Sound and Video.

The window has views; Tab moves between them: your saved Groups, the
People in the group, your own sound (microphone volume, mute, hearing
yourself, recording), the Chat, and Messages. F10 opens the menus, F1
lists every key, and every action also has a button for the mouse.

- Control+N adds a group: a name for your list, the group name everyone
  uses, the password, your name as the others see it, and the server
  (normally aoo.sonobus.net, the free public SonoBus server). Enter on a
  group joins it, or leaves it.
- In People, each line says the person, their volume, whether you muted
  them, and the delay to them. Left and Right arrows change their
  volume, Control+M mutes them for you, S is solo, B their buffer
  (Automatic is right almost always), P a private message.
- Control+Shift+M mutes your microphone, Control+Shift+Up and Down make
  it louder or quieter, Control+Shift+H lets you hear yourself.
- Control+T goes to the message box; Enter sends. New messages are
  spoken.
- Control+R starts and stops recording, into Music, SonoBus.

SonoBus uses your default microphone and speakers. Audio, Sound Device
lets you choose devices for SonoBus alone, which can be a little faster.
Use headphones: with speakers, the others hear themselves back. Your
saved groups, with their passwords, are in ~/.config/sona/sonobus.json,
which only you can read.

For a group on your own network, sonobus-aooserver (installed with it)
is a connection server of your own: run "sonobus-aooserver -p 10998" on
one computer, and give the others its address as the server, for
example 192.168.1.20:10998.


Windows audio games
-------------------

Sona Manager's Audio Games category sets up a Windows audio game so that
Linda reads it. Give it the game's zip file, its installer or its folder.
The game then appears in the menu under Games.

Every game gets its own Windows folder (a Wine prefix), inside Games in
your home folder. Nothing a game installs or changes can reach another
game or program, and removing a game removes all of it.

If a game doesn't work, select it and choose Fixes for the selected game.
Each fix changes that one game only:

- Read the log from the last time it ran.
- Run it once with a detailed log, to see why it crashes. Read the log
  afterwards; Copy all of it puts it on the clipboard to send to someone.
- Windows version the game sees: Windows XP, 7, 8.1, 10 or 11. Some old
  games only start when they think they are on an older Windows.
- Windows' own voices (SAPI): off or on. Sona turns them off for games
  that talk to a screen reader, because Wine's own voices make some of
  those crash at the start, and Linda reads them anyway. Turn them on for
  a game that only talks with SAPI voices.
- Speed hack alert fix: off or on. Some games (Ambush, by Altai Studio)
  say "Security Alert, Speed Hack" about half a minute after starting,
  and stop. They are wrong: their cheat check trips over how Wine keeps
  time. The fix gives that one game its own timing file. It is for
  64-bit games.
- Install a part of Windows the game needs: the Visual C++ runtimes, the
  Visual Basic 6 runtime (many older audio games), .NET Framework 4.8,
  DirectX 9 extras, DirectMusic, XACT and XAudio, or DirectShow. These are
  downloaded from Microsoft.
- Open the game's folder.

In a terminal: sona game (it lists what it can do).


TeamTalk sound packs
--------------------

Sona Manager's TeamTalk category adds sound packs to TeamTalk 5. Give it
the pack's zip, 7z or rar file, or its folder. If the file has several
packs in it, each one gets its own folder. Then in TeamTalk, choose the
pack under Preferences, Sound Events, Sound pack. If TeamTalk is open,
close it and start it again first, so it sees the new pack.

A TeamTalk sound pack is a folder of .wav files named after TeamTalk's
sound events, like user_msg.wav or newuser.wav. Files with other names
are left out. Sounds in .ogg, .mp3 or .flac are turned into .wav.

The packs are in the .tt5/sounds folder in your home folder; Open the
sound packs folder in the TeamTalk category opens it. TeamTalk runs from a
copy in .tt5/program, because it only finds packs next to its own
program. Your TeamTalk settings stay in .config/BearWare.dk.

In a terminal: sona teamtalk-sounds (list, add FILE-OR-FOLDER, remove
NAME, folder).


Zoom meetings with Linda
------------------------

Linda comes with Zoom Enhancements, an add-on like the Zoom Accessibility
Enhancements add-on for NVDA on Windows. In a Zoom meeting it says who
enters the waiting room, who is admitted, joins and leaves, who leaves
the waiting room without being admitted, when someone mutes, unmutes or
starts or stops video, host and co-host changes, recording, screen
sharing, raised hands, chat messages, breakout rooms, remote control of
a screen, and Team Chat messages. You hear these even when you are in
another window. It also says when the Participants panel
(Alt+U) or the Chat panel (Alt+H) opens or closes, and puts you in the
participant list when it opens. On a person in the list, Linda reads
their state after their name, such as "phone, muted, video off". When
you press Enter in the chat's message box, it says what was sent, such
as "Message sent to everyone: hello", or "File sent to everyone:
notes.pdf" for files you picked with the chat's File button. Zoom
itself is in Sona Manager's Popular Software.

Keep the Participants panel open for the most: Zoom for Linux only shows
names, mute and video in that list. With it closed you still hear who
joins and leaves, but not their state, and not someone giving up in the
waiting room.

- Linda+Alt+Shift+A: go to the Admit button for someone in the waiting
  room. From another program's window it tells you to go to the Zoom
  window and press Space.
- Linda+Alt+Shift+Z: switch between speaking all Zoom alerts, speaking
  only the kinds you chose, a beep, and off.
- Linda+Alt+Z: the last Zoom alert. Pressed twice, the recent ones in a
  window you can read with the arrow keys.
- Linda+Control+Shift+Z: the Zoom Enhancements settings, also in Linda's
  Preferences. Choose there which kinds of alert are spoken.

If something is not said that should be, turn on "Log Zoom events for
tuning" in the settings, have a meeting, and send the file
.local/state/linda/zoom-events.log from your home folder to Sona's
developer. It holds what Zoom said, including chat, so read it first.


Sona Manager: adding programs, updating, undoing
------------------------------------------------

Sona Manager does the everyday upkeep for you. Open it from the menu:
System, Administration, Sona Manager. The categories are in a list down
the left side, in six groups: Software, Sound and Speech, Devices, Network
and Accounts, System, and Updates and Help. On a group, the Right arrow
key (or Enter) opens it and its categories appear under it; the Left
arrow key closes it again. Tab from a group reaches a button for each of
its categories. Control+Page Down goes to the next category, Control+Page Up to the
one before, and Alt with a letter goes straight to one (F1 lists them).
Tab moves around inside the category you are on; in a list, the arrow keys
move and Tab leaves the list. The Categories menu (F10, then Right
arrow) hides the categories you don't use.

You never have to know a shortcut. After each list there are buttons for
what you can do with the line you are on, such as Change the selected
setting, Switch on or off, Uninstall or Try it; Tab from the list reaches
them. The keys named below (Enter, Space, Delete, T, Plus, Minus, M) are
shortcuts for those same buttons.

- Find New Software (Alt+N): type what you want (for example: email,
  or audio editor) and press Enter. In the results, Space or Enter picks
  a program (press it again to unpick it), and T tries it once without
  installing it. When you have picked everything you want, Install
  picked programs (Control+Enter in the list, or the button below it)
  asks once and installs them all together; No clears your picks.
- Popular Software (Alt+P): programs most people want, like Discord,
  Zoom, Signal, Chrome, LibreOffice, Audacity, OBS and Steam. Show picks
  a kind: chat and calls, web browsers, music and video, games and so
  on. Space or Enter picks one to install, the same as in Find New
  Software (your picks are shared between the two categories). Delete
  uninstalls one you installed, after asking. T tries it without
  installing. Under Making audio and video are the packs of more effects
  for Sona Studio ("Studio effects: LSP" and six more), with their
  sizes; they can also be installed from Sona Studio's Effects window.
  Under Made by the Sona team are the programs made by Josh and Carol
  Weeks that come with Sona (see below).
- Installed Programs (Alt+I): every program on the computer. Uninstall
  (or Delete) removes any program, including core parts of Sona (after a
  warning first). Enter on a removed program puts it back. Try it (or T)
  runs one.
- Startup Programs (Alt+O): the programs that start when you log in.
  Enter or Space switches one on or off; Add a program adds one.
- Recommended Services (Alt+M): see Services below.
- All Services (Alt+V): every service NixOS has, see below.
- Accounts (Alt+U): the people who can log in. Add a person, change a
  password, make someone an administrator or not, choose who logs in
  automatically, or remove a person you added (their files stay).
  "Password for system changes" chooses whether administrators type
  their password before changing the system; Sona asks for it unless
  you turn that off.
- Sound (Alt+S): speakers, headphones and microphones. Each list has
  buttons to use the selected one, make it louder or quieter, mute it
  and test it; in the list, Enter uses it, Plus and Minus change its
  volume, M mutes it, and T tests it (a microphone test records four
  seconds and plays it back).
- Speech (Alt+E): Linda's voice, speed, pitch, volume and punctuation,
  and Speech Dispatcher's speed, pitch, volume and voice.
- Network (Alt+W): Wi-Fi networks in range; Connect to the selected
  network (or Enter) connects. Saved networks: Forget the selected
  saved network (or Delete) forgets one. Also turns Wi-Fi on or off.
- Main Menu: the Sona Main Menu's style, and how its Programs are shown.
- Printers and Scanners (Alt+C): add a printer (most printers on your
  network or plugged in work without a driver), print a test page,
  choose the default, and scan a page into your Documents folder.
- System (Alt+Y): computer name, time zone, language and keyboard
  layout. Enter changes the selected one.
  Below them is a summary of the computer's hardware, like the summary
  in Windows' System Information: model, processor, memory, graphics,
  screen, sound, network, drives, battery, camera, fingerprint reader
  and USB devices. Copy the summary puts it on the clipboard, to paste
  into a message to someone helping you.
- VMware Guest Tools: download the tools discs VMware needs for
  "Install VMware Tools" in a virtual machine: the usual ones (Windows
  10 and 11, and Linux) with one button, or others one at a time.
- Disk Space (Alt+D): what is using the drive, and buttons to clean
  up old system versions, empty the trash and clear the cache.
  "Remove all older system versions" keeps only the version the
  computer is running: use it when everything works and you want a
  short boot menu. Until the next change there is then no older version
  in the boot menu to fall back on.
- Health Check (Alt+K): checks the internet, sound, Linda, disk space,
  background services, battery, clock and updates, and says what to do
  about anything wrong. Copy the report gives it to you to paste into a
  message to someone helping you. On the live USB, Test This Computer in
  the menu opens it, to try a computer before installing.
- Settings (Alt+G, advanced): every setting NixOS has with a simple
  value (on or off, a number, words, or a choice from a list): about
  10,000 of them. Search, then press Enter on one: the window says what
  it is now and what it does. Save changes it, and Put back Sona's
  default undoes your change. If a change breaks something, Undo last
  change puts the system back.
- Recent Changes (Alt+R): the changes made with Sona Manager, newest
  first. Undo the selected change (or Enter on one) goes back to how
  things were before it.
- Get Support: every way of getting help from a person: a Sona helper
  who connects and fixes the computer (Sona Assist), or a sighted helper
  with TeamViewer. Control+Alt+H opens
  Sona Manager here from anywhere.
- Updates (Alt+T): check for updates, undo the last change, and choose
  how Sona and Linda update. Check for updates looks for new versions and, if there
  are any, asks whether to install them now. If you say not now, an
  "Install pending updates" button appears here for later. Sona also
  checks each time you log in, and a notification says whether there
  are updates.
  "Linda updates" chooses whether Linda is updated with Sona, about
  once a week after Sona has tried it, or comes straight from Linda's
  developers, with their newest at every update.
  When an update changes something that only takes effect after a
  restart, or after logging out and back in, the window at the end says
  what changed and offers to restart or log out now.
- Log (Alt+L): everything Sona Manager has said.
- F1: keyboard help. F10: the menus.

Installing, updating and undoing ask for your password and can take a
few minutes. A message tells you when they are done.

When you log in, Sona checks for updates once a day. If there are any, a
window asks whether to update now. Choose Update now, or Not now to be
asked again tomorrow. To check yourself: Check for Updates in Sona
Manager's Actions menu, or sona check in a terminal.

The same things work in a terminal:

    sona find audio editor
    sona add audacity
    sona remove audacity
    sona list
    sona try audacity
    sona check
    sona update
    sona undo

The programs you add are kept in /etc/nixos/sona-apps.json.

Removing and putting back programs that come with Sona
------------------------------------------------------

Any program on a Sona computer can be removed and put back later.
Removing one asks first and, for core parts of Sona (Linda, speech, the
desktop or Sona Manager), warns clearly before going ahead. Your choice
stays through every update until you put the program back. Existing
computers keep all of their programs until you remove one. New
installations choose Full Sona (everything except Evolution) or Minimal
Sona at install time, and can add or remove any program afterwards.

To remove one: Sona Manager, Installed Programs, select it and press
Delete or Uninstall. For programs under "Made by the Sona team", you can
also use Popular Software, Show "Made by the Sona team", and press
Delete. After uninstalling, Sona Manager offers to remove older system
versions to free disk space. To put a removed program back: select it in
Installed Programs and press Enter (or pick it in Popular Software), or
run in a terminal:

    sona remove talking-maps
    sona add talking-maps
    sona list                   (also says what you removed, or if Minimal Sona is active)

The programs with their own Sona names (alongside any package name from
Installed Programs, such as linda or yaru):

- brave, dictation, orca, talking-clock, terminal, calculator,
  developer-tools, claude-code, codex, antigravity, postroom,
  thunderbird, evolution, vlc, spotify, sona-studio, virtual-cables,
  teamtalk, barnard, rs-games, wine, steam, vmware, appimage,
  cloud-storage, github-notifier, iphone, onboard, space-battles.

- media-center: Sona Media Center, by Josh, with its TeamTalk bot.
  Without it, music and video files still open in VLC, and your
  music, recordings and bookmarks stay in your home folder.
- talking-maps: Talking Maps, by Josh. Its weather and traffic alerts
  stop while it is removed.
- jukebox: Sona Jukebox, by Josh. The network ports it opens for a
  room at home (TCP 47830 and 47831, UDP 47830 and 47832) close with it.
- open-world and road-ready: Josh's audio games.
- clock-sounds: the Talking Clock's sound packs, by Josh (grandfather
  clock, church bells, cuckoo clock, farmyard, digital and calm). The
  Talking Clock stays, with its Standard sounds: the Westminster chime
  and your desktop sound pack's alarm. A clock set to one of the packs
  uses the Standard sounds instead.
- bluetooth-pairing: Sona Bluetooth Pairing, by Carol Weeks. Without
  it, Bluetooth still pairs, but Blueman's own windows ask the pairing
  questions again, and a screen reader may not always reach them. Your
  Phone on This Computer goes with it; in Sona Manager's Bluetooth page,
  its button offers to put it back.
- lifepulse-atlas, storyshelf, purple-desserts and alt-f4-closer:
  Carol's programs. While a Sona Kids account shows Memory Match, Purple
  Desserts stays installed for it, even if it was removed. Alt+F4 Closer
  lets Alt+F4 close the window in front when a desktop does not handle
  it itself, and sits under Accessories in the Main Menu.

Your choices (base, removed, added) are kept in
/etc/nixos/sona-programs.json.


Services
--------

Sona Manager's Recommended Services category switches things on and off. Select one and
press Enter or Space; it asks before changing anything.

- SSH: log in to this computer from another one. On.
- Syncthing: keep folders in sync with your other devices. On.
- Bluetooth, Printing, Fingerprint reader, Braille displays: On.
- VMware: the background services VMware Workstation needs. On.
- Flatpak: many more programs from Flathub. When it is on, Find programs
  also searches Flathub, and Flathub programs install for your account
  without a password. Off.
- Tailscale: reach your computers from anywhere. After switching it on,
  run sudo tailscale up once and open the link it gives to sign in. Off.
- Docker: containers. Off.
- File sharing: the Shared folder in your home folder can be read by
  Windows and Mac computers on your network, without a password. Off.
- Automatic updates: update every night at 3:30 by itself. Off.
- iPhone screen mirroring: an iPhone can show its screen and play its
  sound here (AirPlay), from Your phone on this computer. It announces
  this computer on your home network and opens the ports AirPlay uses
  (see Bluetooth, pairing and your phone). Off.

In a terminal: sona service lists them, and sona service ssh off (or on)
switches one. Your changes are kept in /etc/nixos/sona-services.json.

All Services (advanced): this category lists every service and switch NixOS
has, about 1500 of them. Type words in its Find box (for example: media
server) and press Enter, then Tab to the list, and press Enter or Space
on one to switch it on or off. Most are for servers, so only switch on
what you know you need. Some need more settings than a switch; if one
won't switch on, nothing is changed and the Log category says why. Services
that are part of Sona itself can't be switched off here.

In a terminal: sona service --all media lists the matching ones, and
sona service services.jellyfin on switches one on. These are kept in
/etc/nixos/sona-extra-services.json.

The Accounts, System and Settings categories keep their changes in
/etc/nixos/sona-users.json and /etc/nixos/sona-settings.json. They win
over Sona's own settings, so nothing else has to be edited.


Faster Google Drive with your own Google key
--------------------------------------------

Sona Manager, Cloud Storage, shows Google Drive as a folder in Cloud in
your home folder. Out of the box it signs in to Google with a key that
rclone (the program behind the Cloud folder) shares with everybody who
uses it. Google lets that shared key ask only so many questions, for all
of them together, so folders are slow to show their files, and Google
has said it will close that shared key one day.

A Google key of your own fixes both. It is free, and made once, in about
ten minutes, in your web browser. Nothing changes for an account until
you choose it: an account you already have keeps the shared key until
you select it in Cloud Storage and press "Use my own Google key".

When you add a Google Drive account, Sona Manager asks how it should
sign in: "With my own Google key" or "With rclone's shared key". The
window for your own key shows these steps too, with a button that
copies them and one that opens Google's Cloud console. The Client
secret box shows dots, and the screen reader does not read it back.

You do this once, in your web browser, signed in to the Google account
whose Drive you want. It is free. Google's Cloud console is a big web
page; your screen reader's headings and buttons lists help to find
things on it. The names in quotes are the names Google shows.

1. Go to console.cloud.google.com/projectcreate
   If Google asks you to agree to its terms first, agree.
   In "Project name", type a name, for example My Sona Drive.
   Press "Create". Wait until Google says the project is made, and
   make sure it is the project selected at the top of the page.

2. Turn on Google Drive for the project.
   Go to console.cloud.google.com/apis/library/drive.googleapis.com
   Press "Enable".

3. Say who the key is for.
   Go to console.cloud.google.com/auth/overview
   Press "Get started".
   "App name": type a name, for example Sona Drive.
   "User support email": choose your own address. Press "Next".
   "Audience": choose "External". Press "Next".
   "Contact information": type your own address. Press "Next".
   Check the box to agree to Google's user data policy.
   Press "Continue", then "Create".

4. Add yourself as a test user.
   In the list of pages on the left, go to "Audience".
   Under "Test users", press "Add users", type your own Google
   address, and press "Save".

5. Publish it. Don't skip this: without it, Google signs Sona out
   of your Drive every 7 days.
   Still on "Audience", under "Publishing status", press
   "Publish app", then "Confirm".
   Google does not need to check your app. It is used by you alone.

6. Make the key.
   In the list of pages on the left, go to "Clients".
   Press "Create client".
   "Application type": choose "Desktop app".
   "Name": type a name, for example Sona.
   Press "Create".
   Google now shows "Client ID" and "Client secret". Copy both, or
   press "Download JSON" to keep them in a file: Google may show the
   secret only this once.

7. Put the key into Sona.
   In Sona Manager, Cloud Storage: when you add a Google Drive
   account, choose "With my own Google key". For an account you
   already have, select it and press "Use my own Google key".
   Paste the Client ID (it ends in .apps.googleusercontent.com) and
   the Client secret, and press "Sign in".

8. Sign in. Your web browser opens Google's sign in page.
   Google says "Google hasn't verified this app". That is expected:
   the app is your own. Press "Advanced", then "Go to" and your app's
   name ("unsafe" is part of that link's name).
   If Google asks which parts of your Google account the app may use,
   check the box for your Google Drive files, then press "Continue".
   When the browser says "Success", come back to Sona Manager.

Your key is kept on this computer only, in rclone's settings file in
your home folder, which only you can read. To stop using it, select
the account in Cloud Storage, press "Use my own Google key", and
choose to go back to rclone's shared key.

Each line of the Cloud Storage list says which key a Google Drive
account uses.


Backups and saving your setup
-----------------------------

Sona Manager's Backup menu:

- Back Up My Files: copies Desktop, Documents, Downloads, Music,
  Pictures and Videos to a folder you choose, for example a USB drive.
  Doing it again only copies what changed.
- Restore My Files: copies them back. Files you changed since the backup
  are kept.
- Save My Setup: saves the programs you added, your services, your Linda
  settings and your Flathub programs.
- Restore My Setup: on a new Sona computer, puts all of that back.

In a terminal: sona backup DIR, sona restore-files DIR, sona save-setup
DIR, sona restore-setup DIR.


Bluetooth, pairing and your phone
---------------------------------

Sona Manager, Devices, Bluetooth lists your Bluetooth devices. Search for
devices finds new ones in pairing mode; Enter on one pairs, trusts and
connects it (or connects or disconnects one that is paired), and Delete
forgets it. Let other devices find this computer gets it ready to pair
for 3 minutes: Bluetooth on, visible, and ready to be asked.

When a device asks to pair, Sona Bluetooth Pairing says the device's name
and its code aloud and asks in an ordinary window, which the screen reader
reads: Enter is "Yes, pair" and Escape is "No, refuse". Choose yes only if
the device shows the same code. Nothing pairs unless you say yes, and a
device you said yes to is trusted, so it reconnects by itself later. A
headset that needs a code is offered 0000; press Enter to use it. A
device that was never paired asks before it connects. Blueman's own
pairing pop-ups are switched off for this (in Blueman's plugin list,
AuthAgent; switch it back on there if you prefer them).

Your phone on this computer (the button on the Bluetooth page, or Your
Phone on This Computer in the Main Menu) opens the same program at that
part. Choose My phone is an iPhone, or an Android phone, then:

- Start phone keyboard: this computer becomes a Bluetooth keyboard called
  Sona Keyboard. Pair it on the phone, then go to the Phone keyboard
  button: every key goes to the phone, and F1 to F12 send VoiceOver or
  TalkBack commands (F1 says them; F12 leaves).
- Start phone screen and sound, iPhone: the phone's screen and sound,
  VoiceOver too, come to this computer as "Sona Computer" (Control
  Center, Screen Mirroring). This needs Let an iPhone show its screen
  here on the Bluetooth page switched on once (a password is asked). It
  announces this computer on your home network and opens TCP ports 7000,
  7001 and 7100 and UDP ports 5353, 6000, 6001 and 7011. Nothing answers
  on them until you start the phone screen, and it stops when you choose
  Stop or close the window. Switch it off the same way.
- Start phone screen, sound and control, Android: with a USB cable and USB
  debugging on, or Connect Android over Wi-Fi (Wireless debugging), the
  phone's screen opens in a window called Android phone; its sound plays
  here (Android 11 and newer) and what you type there goes to the phone.
- How to use this explains each step for your kind of phone.

Sona Bluetooth Pairing is by Carol Weeks, a Sona user
(github.com/carol-weeks/sona-bt-pair), under the GNU Affero General Public
License, version 3; Sona builds it from her repository. Its licence and
README are in /run/current-system/sw/share/doc/sona-bt-pair. It can be
removed ("sona remove bluetooth-pairing", see Programs made by the Sona
team); Blueman's own pairing pop-ups then ask again.


Fingerprint reader
------------------

If your computer has a fingerprint reader, you can use your finger
instead of typing your password for sudo and password windows. To set it
up: Sona Manager, Actions menu, Set Up Fingerprint. A terminal opens and
tells you when to put your finger on the reader and lift it, about ten
times. In a terminal: sona fingerprint (and sona fingerprint test, sona
fingerprint remove).

When sudo asks for your finger and you would rather type your password,
press Control+C once and it asks for the password instead.


Maker Tuning: your computer's own sound settings from its maker
---------------------------------------------------------------

Makers tune every model in its Windows sound driver: an equalizer that
makes small laptop speakers sound full (Dolby on many Lenovo laptops),
and how the sound chip's sockets and speakers are wired. Maker Tuning
gets the same for Linux, without Windows.

Sona Manager, Devices, Maker Tuning:

- Check this computer: finds your computer's maker and model, looks it up
  in the maker's own driver list (the one the maker's Windows updater
  reads), downloads the sound driver made for it (usually 100 to 500 MB),
  reads what Linux can use, and deletes the download. Nothing is changed
  and nothing from the driver is run. The list then says what was found.
- Listen without the tuning, Listen with the tuning: a short sample
  (a beat, a chord and a hi-hat) on the built-in speakers.
- Apply the speaker tuning, Undo the speaker tuning: the tuning becomes
  a sound output of its own, "Built-in speakers, tuned by the maker's
  settings", which plays into the built-in speakers only. Headphones,
  USB headsets and Bluetooth are never changed, and when headphones are
  plugged into the laptop's own socket the tuning steps aside by itself.
- Apply the pin settings, Undo the pin settings: only when the maker's
  driver wires the sound chip differently from your BIOS. It asks for an
  administrator's password, takes a few minutes and works after a
  restart; it can also be undone in Updates.

It also mentions what else it noticed (a newer BIOS, a battery charge
limit or power modes Linux supports) without changing anything.

In a terminal: sona-tune check, sona-tune listen before (or after),
sona-tune apply, sona-tune undo, sona-tune status.

So far ASUS (motherboards and laptops) and Lenovo computers are looked
up, and Dolby's tuning is read. Other makers, and Realtek's, Waves' and
Bang and Olufsen's tunings, are listed as "not yet". Most desktops have
no built-in speakers, so there they find nothing to tune.


How Sona is put together
------------------------

Sona itself (the desktop, Sona Manager, Linda and the programs) comes
from github.com/chasecichorz/Sona. That is how updates bring new Sona
features as well as fixes: every Sona computer gets the new Sona the next
time it updates.

Every Sona computer gets the same version of Sona. (There used to be a
testing version too; it was taken out on December 7, 2026, and the next
update moves a computer that was on it back to the stable one.)

Your computer's own part is in /etc/nixos:

- configuration.nix: your own settings, written by the installer: your
  user name, language, time zone and disks. This is the file you change.
- hardware-configuration.nix: your computer's hardware, found by the
  installer. You normally leave it alone.
- flake.nix: says this computer is a Sona computer, and gets Sona from
  GitHub.
- flake.lock: which version of Sona this computer has. Updating changes
  it; Sona's own flake.lock then picks the versions of NixOS, Linda and
  Home Manager that go with it.
- sona-apps.json, sona-services.json, sona-settings.json and the other
  sona-*.json files: what you changed with Sona Manager.

Every change you make creates a new version of the system. The old
versions stay in the boot menu, so if a change breaks something, restart
and pick the previous version. The boot menu lists the newest version
first. You don't need to see the screen: right after the boot menu beeps,
press Down Arrow once and then Enter to start the version before. Press
Down Arrow twice for the one before that.


Changing your system
--------------------

1. Edit /etc/nixos/configuration.nix (for example: sudo nano
   /etc/nixos/configuration.nix).
2. Apply it:

       sudo nixos-rebuild switch --flake /etc/nixos#sona

To add a program, find its name at search.nixos.org (Packages), and add it
to the "packages" list of your user in configuration.nix, for example:

    packages = with pkgs; [ audacity ];

The installer sets up NVIDIA graphics by itself. If you add an NVIDIA
card (GTX 16, RTX or newer) to a computer later, add these lines to
configuration.nix:

    services.xserver.videoDrivers = [ "nvidia" ];
    hardware.nvidia.open = true;
    hardware.nvidia.modesetting.enable = true;

For a GTX 750, GTX 900 or GTX 1000 card, NVIDIA's 580 driver with its
closed modules instead:

    services.xserver.videoDrivers = [ "nvidia" ];
    hardware.nvidia.open = false;
    hardware.nvidia.modesetting.enable = true;
    hardware.nvidia.package = config.boot.kernelPackages.nvidiaPackages.legacy_580;

(Sona Manager's Hardware category does either for you.)


Trying a program without installing it
--------------------------------------

You can run any program for a test without installing it:

    nix shell nixpkgs#audacity -c audacity

When you close it, it is not installed. If you like it, add it to
configuration.nix as above.


Updating
--------

Check for updates in Sona Manager, and saying yes when it asks, gets the
newest Sona: new Sona Manager features, and the newest fixes for NixOS, Linda and your programs. In a
terminal, the same thing is:

    sona update

If something is wrong after an update, restart and pick the previous
version in the boot menu: right after it beeps, press Down Arrow once and
then Enter.


Good to know
------------

- sudo asks for your password.
- Sona's own programs (Linda, the voices, Sona Manager and the others)
  are downloaded ready-built from Sona's own server, so an update does
  not have to build them on your computer. Each one is signed, and a
  changed one is refused. If the server is down, they are built on your
  computer instead. To switch this off: Sona Manager, Settings, search
  for ready-built.
- SSH is on, so you can log in to your computer from another computer on
  your network with your user name and password.
- Syncthing runs for your user. Open it from the menu (Syncthing Web UI).
- Old system versions are cleaned up once a week (you can change this in
  Sona Manager, Disk Space, Scheduled cleaning): the current version and
  the two before it are kept, so the boot menu has those three. Other old
  versions, such as per-person installs and desktop settings, are deleted
  after 30 days.

How Sona works underneath
-------------------------

For the technically curious: what in Sona is NixOS and what is Sona's
own, how Sona Manager's choices become NixOS settings, how the Main Menu
finds programs, and how updates stay current. It is in HOW-SONA-WORKS.txt
(on a Sona computer: /run/current-system/sw/share/doc/sona/how-sona-works.txt)
and on the website: https://sona-linux.sourceforge.io/how-sona-works.html

Licence
-------

Sona is free software under the GNU General Public License, version 3 or
(at your option) any later version. The full text is in the file LICENSE.
You may use, study, share and change Sona under its terms.

A few parts carry their own licence file and keep it:
- teamtalk-bot: MIT licence (it began as Gumerov Amir Eduardovich's
  TTMediaBot). MIT allows it to be shared as part of Sona.
- Programs and data Sona brings in from elsewhere (NixOS, Linda, voices,
  sound packs taken from other projects, the loop library and so on) keep
  their own licences.
