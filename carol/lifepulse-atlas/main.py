#!/usr/bin/env python3
import os
import sys
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from ui_gtk3.app import LifePulseAtlasWindow


class LifePulseAtlasApp(Gtk.Application):
    def __init__(self, data_path):
        super().__init__(application_id="org.lifepulse.Atlas")
        self.data_path = data_path

    def do_activate(self):
        win = LifePulseAtlasWindow(self, self.data_path)
        win.present()


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    data_path = os.path.join(base, "data", "world_data.json")
    app = LifePulseAtlasApp(data_path)
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
