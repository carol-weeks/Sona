# sona-sounds.py: the desktop sounds MATE does not play by itself, from the
# sound pack chosen in MATE's Sound Preferences (Sound Theme).
#
#   sona-sounds play EVENT...   play the first of these sounds the pack has
#   sona-sounds login           the log in sound
#   sona-sounds session         stays running while you are logged in: plays
#                               a sound when a USB device is plugged in or
#                               pulled out, and the log out sound when you log
#                               out, restart or shut down
#
# MATE's power manager already plays the power cable and battery sounds, and
# MATE itself the window and error sounds, so those are not played here.
#
# Event names are the standard Linux ones (desktop-login, device-added...).
# A pack that has no sound for an event falls back to the pack it is based
# on (Inherits= in its index.theme), and last of all to freedesktop.

import configparser
import os
import subprocess
import sys
import time

PLAYER = os.environ.get("SONA_SOUND_PLAYER", "paplay")
DCONF = os.environ.get("SONA_DCONF", "dconf")
EXTENSIONS = (".oga", ".ogg", ".wav")

LOGIN = ["desktop-login", "service-login", "system-bootup"]
# Yaru calls its log out sound desktop-logoff.
LOGOUT = ["desktop-logout", "desktop-logoff", "service-logout", "system-shutdown"]


def setting(key):
	"""A value from MATE's sound settings, or None."""
	try:
		out = subprocess.run(
			[DCONF, "read", f"/org/mate/desktop/sound/{key}"],
			capture_output=True, text=True, timeout=5,
		).stdout.strip()
	except Exception:
		return None
	return out.strip("'") if out else None


def soundDirs():
	home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
	dirs = [home] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
	seen = []
	for d in dirs:
		d = os.path.join(d, "sounds")
		if d not in seen and os.path.isdir(d):
			seen.append(d)
	return seen


def themeFolders(theme, dirs):
	"""The folders that hold a theme's sounds, and the themes it inherits."""
	folders, inherits = [], []
	for d in dirs:
		index = os.path.join(d, theme, "index.theme")
		if not os.path.isfile(index):
			continue
		parser = configparser.ConfigParser(interpolation=None, strict=False)
		try:
			parser.read(index, encoding="utf-8")
		except Exception:
			continue
		section = parser["Sound Theme"] if parser.has_section("Sound Theme") else {}
		subdirs = [s.strip() for s in section.get("Directories", "stereo").split(",") if s.strip()]
		folders += [os.path.join(d, theme, s) for s in subdirs]
		inherits += [s.strip() for s in section.get("Inherits", "").split(",") if s.strip()]
	return folders, inherits


def findSound(events):
	dirs = soundDirs()
	themes, done = [setting("theme-name") or "freedesktop"], set()
	while themes:
		theme = themes.pop(0)
		if theme in done:
			continue
		done.add(theme)
		folders, inherits = themeFolders(theme, dirs)
		for event in events:
			for folder in folders:
				for ext in EXTENSIONS:
					path = os.path.join(folder, event + ext)
					if os.path.exists(path):
						return path
		themes += inherits
		if not themes and "freedesktop" not in done:
			themes.append("freedesktop")
	return None


# Sona Manager's Sound category can switch these off one by one:
# {"login": false, "logout": false, "usb": false}
SWITCHES = os.path.expanduser("~/.config/sona/sounds.json")


def enabled(kind):
	try:
		import json
		with open(SWITCHES) as f:
			return json.load(f).get(kind, True) is not False
	except Exception:
		return True


def play(events, wait=True, limit=8):
	if setting("event-sounds") == "false":
		return
	path = findSound(events)
	if not path:
		return
	try:
		if wait:
			# Never hold anything up for long, even if the sound system is stuck.
			# The log in sound holds nothing up, so it gets longer: some packs'
			# log in sounds are over 8 seconds (Oxygen's is 13).
			subprocess.run([PLAYER, path], timeout=limit)
		else:
			subprocess.Popen([PLAYER, path])
	except Exception:
		pass


def session():
	from gi.repository import Gio, GLib

	loop = GLib.MainLoop()

	# ----- USB devices -----
	# One sound per device, not one per part of it, and not a burst of them
	# when a hub with several devices on it comes or goes.
	try:
		import pyudev

		monitor = pyudev.Monitor.from_netlink(pyudev.Context())
		monitor.filter_by(subsystem="usb", device_type="usb_device")
		monitor.start()
		last = [0.0]

		def onUdev(_fd, _cond):
			device = monitor.poll(timeout=0)
			while device is not None:
				if (device.action in ("add", "remove") and time.monotonic() - last[0] > 1.0
						and enabled("usb")):
					last[0] = time.monotonic()
					play(["device-added"] if device.action == "add" else ["device-removed"], wait=False)
				device = monitor.poll(timeout=0)
			return True

		GLib.io_add_watch(monitor.fileno(), GLib.IO_IN, onUdev)
	except Exception as e:
		print(f"sona-sounds: no USB sounds: {e}", file=sys.stderr)

	# ----- Log out, restart and shut down -----
	# Signed up with the MATE session as a program that wants to know when
	# the session ends. MATE asks such programs before anything is stopped,
	# so the sound plays while the sound system still works, and MATE waits
	# for it to finish.
	try:
		bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

		def call(path, interface, method, args):
			return bus.call_sync(
				"org.gnome.SessionManager", path, interface, method, args,
				None, Gio.DBusCallFlags.NONE, -1, None,
			)

		def register(startupId):
			return call(
				"/org/gnome/SessionManager", "org.gnome.SessionManager", "RegisterClient",
				GLib.Variant("(ss)", ("sona-sounds", startupId)),
			).unpack()[0]

		# MATE gives a program it starts an ID to sign up with. Started some
		# other way, the ID may be another program's, so sign up without one.
		try:
			client = register(os.environ.get("DESKTOP_AUTOSTART_ID", ""))
		except GLib.Error:
			client = register("")
		private = "org.gnome.SessionManager.ClientPrivate"

		def answer():
			call(client, private, "EndSessionResponse", GLib.Variant("(bs)", (True, "")))

		def onSignal(_bus, _sender, _path, _interface, signal, _params):
			if signal == "QueryEndSession":
				answer()
			elif signal == "EndSession":
				if enabled("logout"):
					play(LOGOUT)
				answer()
				loop.quit()
			elif signal == "Stop":
				loop.quit()

		bus.signal_subscribe(
			"org.gnome.SessionManager", private, None, client, None,
			Gio.DBusSignalFlags.NONE, onSignal,
		)
	except Exception as e:
		print(f"sona-sounds: no log out sound: {e}", file=sys.stderr)

	loop.run()


def main():
	args = sys.argv[1:]
	if not args:
		print(__doc__ if __doc__ else "usage: sona-sounds play EVENT... | login | session")
		return 2
	if args[0] == "play" and len(args) > 1:
		play(args[1:])
	elif args[0] == "login":
		if enabled("login"):
			play(LOGIN, limit=60)
	elif args[0] == "session":
		session()
	elif args[0] == "find" and len(args) > 1:
		print(findSound(args[1:]) or "none")
	else:
		print("usage: sona-sounds play EVENT... | login | session | find EVENT...", file=sys.stderr)
		return 2
	return 0


if __name__ == "__main__":
	sys.exit(main())
