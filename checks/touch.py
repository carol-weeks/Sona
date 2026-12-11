#!/usr/bin/env python3
"""checks/touch.py: a made-up touchscreen, for checks/touch-test.py.

Runs inside the test's virtual machine only. It makes a touchscreen out
of nothing (the kernel's uinput), which the X server takes for a real
one, and then does with it what a finger does:

    touch.py serve FIFO              keep the touchscreen, take orders
    echo "tap X Y" > FIFO            a tap at that point of the screen
    echo "dtap X Y" > FIFO           a double tap
    echo "hold X Y" > FIFO           a finger held still for a second
    echo "swipe X1 Y1 X2 Y2" > FIFO  a finger drawn from one point to another
    echo "fdown N X Y" > FIFO        finger N (1 to 9) goes down and stays there,
    echo "fmove N X Y" > FIFO        moves,
    echo "fup N" > FIFO              lifts: several fingers at once

X and Y are in screen points. The screen size is given when serving
(--size WIDTHxHEIGHT), so points can be turned into the touchscreen's own
numbers: it covers the whole screen, as a built-in touchscreen does.

    touch.py where PROGRAM NAME      where on the screen a part of a
                                     window is, by the name the screen
                                     reader knows it by: "X Y W H"

PROGRAM is part of the program's name (sona-clock), NAME the whole name
of the part, or its start followed by "*". Only parts that are showing.
"""

import sys
import time

TOP = 32767


def make():
    from evdev import AbsInfo, UInput, ecodes as e
    axis = AbsInfo(value=0, min=0, max=TOP, fuzz=0, flat=0, resolution=0)
    caps = {
        e.EV_KEY: [e.BTN_TOUCH],
        e.EV_ABS: [(e.ABS_X, axis), (e.ABS_Y, axis),
                   (e.ABS_MT_SLOT, AbsInfo(0, 0, 9, 0, 0, 0)),
                   (e.ABS_MT_TRACKING_ID, AbsInfo(0, 0, 65535, 0, 0, 0)),
                   (e.ABS_MT_POSITION_X, axis), (e.ABS_MT_POSITION_Y, axis)],
    }
    return UInput(caps, name="Sona test touchscreen", input_props=[e.INPUT_PROP_DIRECT])


def where(program, name):
    import pyatspi
    for app in pyatspi.Registry.getDesktop(0):
        if app is None or program not in (app.name or ""):
            continue
        todo = [app]
        while todo:
            node = todo.pop(0)
            try:
                here = node.name or ""
                states = node.getState()
                fits = here == name or (name.endswith("*") and here.startswith(name[:-1]))
                if fits and states.contains(pyatspi.STATE_SHOWING):
                    box = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                    if box.width > 0 and box.height > 0:
                        return f"{box.x} {box.y} {box.width} {box.height}"
                todo.extend(c for c in node if c is not None)
            except Exception:  # noqa: BLE001  (a part that went away meanwhile)
                continue
    return None


class Finger:
    def __init__(self, ui, width, height):
        self.ui, self.width, self.height, self.ident = ui, width, height, 0
        self.held = set()           # the fingers (slots) down now, for fdown, fmove, fup

    def at(self, x, y):
        return (round(x * TOP / (self.width - 1)), round(y * TOP / (self.height - 1)))

    def down(self, x, y):
        from evdev import ecodes as e
        self.ident += 1
        ax, ay = self.at(x, y)
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_SLOT, 0)
        ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.ident)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_X, ax)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_Y, ay)
        ui.write(e.EV_KEY, e.BTN_TOUCH, 1)
        ui.write(e.EV_ABS, e.ABS_X, ax)
        ui.write(e.EV_ABS, e.ABS_Y, ay)
        ui.syn()

    def move(self, x, y):
        from evdev import ecodes as e
        ax, ay = self.at(x, y)
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_X, ax)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_Y, ay)
        ui.write(e.EV_ABS, e.ABS_X, ax)
        ui.write(e.EV_ABS, e.ABS_Y, ay)
        ui.syn()

    def up(self):
        from evdev import ecodes as e
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
        ui.write(e.EV_KEY, e.BTN_TOUCH, 0)
        ui.syn()

    def tap(self, x, y):
        self.down(x, y)
        time.sleep(0.06)
        self.up()

    def dtap(self, x, y):
        self.tap(x, y)
        time.sleep(0.12)
        self.tap(x, y)

    def hold(self, x, y):
        self.down(x, y)
        time.sleep(1.2)
        self.up()

    def swipe(self, x1, y1, x2, y2):
        self.down(x1, y1)
        steps = 20
        for i in range(1, steps + 1):
            time.sleep(0.02)
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
        time.sleep(0.05)
        self.up()


    # Several fingers at once: each in its own slot of the touchscreen.
    def fdown(self, n, x, y):
        from evdev import ecodes as e
        n = int(n)
        self.ident += 1
        ax, ay = self.at(x, y)
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_SLOT, n)
        ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.ident)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_X, ax)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_Y, ay)
        if not self.held:
            ui.write(e.EV_KEY, e.BTN_TOUCH, 1)
            ui.write(e.EV_ABS, e.ABS_X, ax)
            ui.write(e.EV_ABS, e.ABS_Y, ay)
        self.held.add(n)
        ui.syn()

    def fmove(self, n, x, y):
        from evdev import ecodes as e
        ax, ay = self.at(x, y)
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_SLOT, int(n))
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_X, ax)
        ui.write(e.EV_ABS, e.ABS_MT_POSITION_Y, ay)
        if int(n) == min(self.held, default=int(n)):
            ui.write(e.EV_ABS, e.ABS_X, ax)
            ui.write(e.EV_ABS, e.ABS_Y, ay)
        ui.syn()

    def fup(self, n):
        from evdev import ecodes as e
        n = int(n)
        ui = self.ui
        ui.write(e.EV_ABS, e.ABS_MT_SLOT, n)
        ui.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
        self.held.discard(n)
        if not self.held:
            ui.write(e.EV_KEY, e.BTN_TOUCH, 0)
        ui.syn()
        # (tap and the others use slot 0, as before)
        ui.write(e.EV_ABS, e.ABS_MT_SLOT, 0)
        ui.syn()


def serve(fifo, size):
    width, height = (int(n) for n in size.split("x"))
    finger = Finger(make(), width, height)
    print("touchscreen ready", flush=True)
    while True:
        with open(fifo) as orders:
            for line in orders:
                words = line.split()
                if not words:
                    continue
                getattr(finger, words[0])(*(float(w) for w in words[1:]))
                print("done:", line.strip(), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["where"] and len(sys.argv) == 4:
        found = where(sys.argv[2], sys.argv[3])
        print(found or "")
        sys.exit(0 if found else 1)
    if sys.argv[1:2] == ["serve"] and len(sys.argv) == 5 and sys.argv[3] == "--size":
        serve(sys.argv[2], sys.argv[4])
    else:
        print(__doc__)
        sys.exit(2)
