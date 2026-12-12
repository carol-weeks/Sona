#!/usr/bin/env nix-shell
#! nix-shell -i python3 -p "python3.withPackages (ps: with ps; [ pygobject3 xlib ])" gtk3 gobject-introspection pango gdk-pixbuf atk
#
# alt-f4-closer.py
#
# Lets Alt+F4 close the window that is in front, on an X11 desktop.
# Written for NixOS, using GTK 3 for its own small window.
#
# Copyright (C) 2026
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# How to run:
#   ./alt-f4-closer.py              open the small window
#   ./alt-f4-closer.py --minimized  start minimized
#
# How it works:
#   The script asks the X server to send it the Alt+F4 key press.
#   When that happens, it finds the active window and asks the window
#   manager to close it politely (_NET_CLOSE_WINDOW), the same as
#   pressing the close button. Desktop and panel windows are left alone.
#
# If your desktop already handles Alt+F4, the X server refuses the
# request. The script then says so in its window and does nothing harmful.

import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from Xlib import X, XK, display, error, protocol  # noqa: E402


def announce(widget, text):
    """Sona: have the screen reader say a line now. Linda does not read a
    status line that only changes, so the line is sent as an accessibility
    announcement, as Sona's own programs do (spd-say only where none can
    be sent)."""
    try:
        widget.get_accessible().emit("announcement", text)
        return
    except Exception:
        pass
    try:
        subprocess.Popen(["spd-say", "-P", "message", "--", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass

# Windows of these types are never closed.
PROTECTED_TYPES = ("_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_DOCK")


class AltF4Closer:
    def __init__(self):
        self.xdisplay = display.Display()
        self.root = self.xdisplay.screen().root
        self.active = False
        self.keycode = self.xdisplay.keysym_to_keycode(XK.string_to_keysym("F4"))
        # Alt alone, and Alt together with Caps Lock and/or Num Lock.
        self.modifier_sets = [
            X.Mod1Mask,
            X.Mod1Mask | X.LockMask,
            X.Mod1Mask | X.Mod2Mask,
            X.Mod1Mask | X.LockMask | X.Mod2Mask,
        ]
        self.watch_id = GLib.io_add_watch(
            self.xdisplay.fileno(), GLib.IO_IN, self.on_x_event
        )

    # Grabbing the key

    def start(self):
        """Ask X for Alt+F4. Returns True when it worked."""
        if self.active:
            return True
        failed = error.CatchError(error.BadAccess)
        for modifiers in self.modifier_sets:
            self.root.grab_key(
                self.keycode,
                modifiers,
                True,
                X.GrabModeAsync,
                X.GrabModeAsync,
                onerror=failed,
            )
        self.xdisplay.sync()
        if failed.get_error():
            self.stop()
            return False
        self.active = True
        return True

    def stop(self):
        for modifiers in self.modifier_sets:
            self.root.ungrab_key(self.keycode, modifiers)
        self.xdisplay.sync()
        self.active = False

    # Handling events

    def on_x_event(self, _fd, _condition):
        while self.xdisplay.pending_events():
            event = self.xdisplay.next_event()
            if event.type == X.KeyPress and event.detail == self.keycode:
                self.close_active_window()
        return True

    def close_active_window(self):
        window = self.get_active_window()
        if window is None or self.is_protected(window):
            return
        message = protocol.event.ClientMessage(
            window=window,
            client_type=self.xdisplay.intern_atom("_NET_CLOSE_WINDOW"),
            data=(32, [X.CurrentTime, 2, 0, 0, 0]),
        )
        self.root.send_event(
            message,
            event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask,
        )
        self.xdisplay.flush()

    def get_active_window(self):
        atom = self.xdisplay.intern_atom("_NET_ACTIVE_WINDOW")
        prop = self.root.get_full_property(atom, X.AnyPropertyType)
        if not prop or not len(prop.value) or prop.value[0] == 0:
            return None
        return self.xdisplay.create_resource_object("window", prop.value[0])

    def is_protected(self, window):
        atom = self.xdisplay.intern_atom("_NET_WM_WINDOW_TYPE")
        try:
            prop = window.get_full_property(atom, X.AnyPropertyType)
        except error.XError:
            return False
        if not prop:
            return False
        names = [self.xdisplay.get_atom_name(a) for a in prop.value]
        return any(name in PROTECTED_TYPES for name in names)


class MainWindow(Gtk.Window):
    def __init__(self, closer, minimized):
        super().__init__(title="Alt+F4 Closer")
        self.closer = closer
        self.set_default_size(420, 180)
        self.set_border_width(12)
        self.connect("destroy", Gtk.main_quit)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(box)

        intro = Gtk.Label(
            label="While this is switched on, pressing Alt+F4 closes "
            "the window that is in front."
        )
        intro.set_line_wrap(True)
        intro.set_xalign(0)
        # Sona: Tab can reach the intro text to hear it again.
        intro.set_selectable(True)
        intro.set_can_focus(True)
        box.pack_start(intro, False, False, 0)

        # Accessibility: every control has a spoken name and description,
        # a keyboard shortcut (Alt plus the underlined letter), and can be
        # reached with Tab. The status text can take focus, so a screen
        # reader user can Tab to it and hear the current state.
        self.toggle = Gtk.CheckButton.new_with_mnemonic("_Alt+F4 closes windows")
        self.toggle.connect("toggled", self.on_toggled)
        acc = self.toggle.get_accessible()
        acc.set_name("Alt F4 closes windows")
        acc.set_description(
            "When checked, pressing Alt and F4 closes the window that is in front."
        )
        box.pack_start(self.toggle, False, False, 0)

        self.status = Gtk.Label()
        self.status.set_line_wrap(True)
        self.status.set_xalign(0)
        self.status.set_selectable(True)
        self.status.set_can_focus(True)
        # Sona: the label's name stays its text, so Tab reads the status itself,
        # not only the word "Status".
        self.status.get_accessible().set_description("Status")
        box.pack_start(self.status, True, True, 0)

        quit_button = Gtk.Button.new_with_mnemonic("_Quit")
        quit_button.connect("clicked", lambda _b: Gtk.main_quit())
        quit_button.get_accessible().set_description("Stop the program and exit.")
        box.pack_end(quit_button, False, False, 0)

        self.set_focus(self.toggle)

        self.ready = False
        self.toggle.set_active(True)  # also tries to start
        self.ready = True

        if minimized:
            self.iconify()
        else:
            # Sona: wait until the window is up so the screen reader hears it.
            GLib.timeout_add(600, self._announce_initial)

    def _announce_initial(self):
        announce(self, self.status.get_text())
        return False

    def on_toggled(self, button):
        if button.get_active():
            if self.closer.start():
                self.status.set_text("On. Alt+F4 will close the front window.")
            else:
                self.status.set_text(
                    "Alt+F4 is already used by your desktop, so it cannot "
                    "be taken over. Your desktop most likely closes windows "
                    "with Alt+F4 already."
                )
                button.handler_block_by_func(self.on_toggled)
                button.set_active(False)
                button.handler_unblock_by_func(self.on_toggled)
        else:
            self.closer.stop()
            if not self.status.get_text().startswith("Alt+F4 is already"):
                self.status.set_text("Off.")
        if getattr(self, "ready", False):
            announce(self, self.status.get_text())


def main():
    if "--help" in sys.argv or "-h" in sys.argv:
        print("Usage: alt-f4-closer.py [--minimized]")
        return 0
    try:
        closer = AltF4Closer()
    except Exception as exc:  # no X11 display, for example on Wayland
        print("Cannot connect to an X11 display: %s" % exc, file=sys.stderr)
        return 1
    window = MainWindow(closer, "--minimized" in sys.argv)
    window.show_all()
    if "--minimized" in sys.argv:
        window.iconify()
    Gtk.main()
    closer.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
