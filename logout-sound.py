# logout-sound.py: plays the shutdown sound when you log out, restart or
# shut down.
#
# It signs up with the MATE session as a program that wants to know when
# the session ends. MATE asks every such program first, before anything is
# stopped, so the sound plays while the sound system still works. MATE waits
# for the sound to finish, then carries on.
#
# Run as: python3 logout-sound.py PLAYER SOUND

import os
import subprocess
import sys

from gi.repository import Gio, GLib

player, sound = sys.argv[1], sys.argv[2]
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
loop = GLib.MainLoop()


def call(path, interface, method, args):
	return bus.call_sync(
		"org.gnome.SessionManager", path, interface, method, args,
		None, Gio.DBusCallFlags.NONE, -1, None,
	)


client = call(
	"/org/gnome/SessionManager", "org.gnome.SessionManager", "RegisterClient",
	GLib.Variant("(ss)", ("sona-logout-sound", os.environ.get("DESKTOP_AUTOSTART_ID", ""))),
).unpack()[0]
private = "org.gnome.SessionManager.ClientPrivate"


def answer():
	call(client, private, "EndSessionResponse", GLib.Variant("(bs)", (True, "")))


def onSignal(_bus, _sender, _path, _interface, signal, _params):
	if signal == "QueryEndSession":
		# Yes, the session may end.
		answer()
	elif signal == "EndSession":
		# Play the sound to the end, but never hold the session up for long.
		try:
			subprocess.run([player, sound], timeout=8)
		except Exception:
			pass
		answer()
		loop.quit()
	elif signal == "Stop":
		loop.quit()


bus.signal_subscribe(
	"org.gnome.SessionManager", private, None, client, None,
	Gio.DBusSignalFlags.NONE, onSignal,
)
loop.run()
