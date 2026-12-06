#!/usr/bin/env python3
"""Purple Desserts - three accessible games in one hub: Memory Match, Dress Up Shop, Cupcake Corner.
GTK3, fully keyboard playable, labelled for Orca, with sound effects."""
import os, sys, random, math, struct, wave, shutil, subprocess
from collections import Counter
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

# ---------- sound (synthesised at first run, no audio files needed) ----------
SOUNDS = {
    "click": [(440, .05)], "flip": [(660, .07)],
    "match": [(660, .1), (880, .15)], "wrong": [(220, .25)],
    "bake": [(300, .1), (400, .1), (500, .1), (700, .2)],
    "win": [(523, .12), (659, .12), (784, .12), (1047, .3)],
    "lose": [(392, .2), (330, .2), (262, .4)],
}
SOUND_DIR = os.path.join(GLib.get_user_cache_dir(), "purple-desserts")
PLAYER = shutil.which("paplay") or shutil.which("aplay")


def make_sounds():
    os.makedirs(SOUND_DIR, exist_ok=True)
    rate = 22050
    for name, notes in SOUNDS.items():
        path = os.path.join(SOUND_DIR, name + ".wav")
        if os.path.exists(path):
            continue
        frames = bytearray()
        for freq, dur in notes:
            n = int(rate * dur)
            for i in range(n):
                env = min(1, i / 200, (n - i) / 400)
                frames += struct.pack("<h", int(32767 * 0.4 * env * math.sin(2 * math.pi * freq * i / rate)))
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes(bytes(frames))


def play(name):
    if PLAYER:
        try:
            subprocess.Popen([PLAYER, os.path.join(SOUND_DIR, name + ".wav")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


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


def combo(items, name):
    c = Gtk.ComboBoxText()
    for i in items:
        c.append_text(i)
    c.set_active(0)
    c.get_accessible().set_name(name)
    return c


def labelled(text, widget):
    box = Gtk.Box(spacing=6)
    lab = Gtk.Label(label=text, use_underline=True, xalign=0)
    lab.set_mnemonic_widget(widget)
    box.pack_start(lab, False, False, 0)
    box.pack_start(widget, True, True, 0)
    return box


# ---------- Memory Match ----------
class Pairs(Gtk.Box):
    NAMES = ["Star", "Moon", "Sun", "Heart", "Cloud", "Flower", "Fish", "Bell"]
    title = "Memory Match"
    intro = ("Find the matching pairs. There are 16 cards in a 4 by 4 grid. "
             "Press Enter on a card to flip it. Tab or arrow keys move between cards.")

    def __init__(self, say):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.say = say
        self.grid = Gtk.Grid(row_spacing=6, column_spacing=6, column_homogeneous=True, row_homogeneous=True)
        self.pack_start(self.grid, True, True, 0)
        self.buttons = []
        for i in range(16):
            b = Gtk.Button()
            b.connect("clicked", self.on_click, i)
            self.grid.attach(b, i % 4, i // 4, 1, 1)
            self.buttons.append(b)

    def new_game(self):
        self.cards = self.NAMES * 2
        random.shuffle(self.cards)
        self.shown, self.matched, self.first, self.lock, self.moves = set(), set(), None, False, 0
        self.refresh()

    def first_widget(self):
        return self.buttons[0]

    def refresh(self):
        for i, b in enumerate(self.buttons):
            up = i in self.shown or i in self.matched
            b.set_label(self.cards[i] if up else "?")
            state = "matched, " + self.cards[i] if i in self.matched else (self.cards[i] if up else "face down")
            b.get_accessible().set_name(f"Card {i + 1}, row {i // 4 + 1}, column {i % 4 + 1}, {state}")

    def on_click(self, _b, i):
        if self.lock or i in self.matched or i in self.shown:
            return
        self.shown.add(i)
        play("flip")
        if self.first is None:
            self.first = i
            self.say(f"Card {i + 1} is {self.cards[i]}. Pick another card.")
        else:
            j, self.first = self.first, None
            self.moves += 1
            if self.cards[i] == self.cards[j]:
                self.matched |= {i, j}; self.shown -= {i, j}
                play("match")
                if len(self.matched) == 16:
                    play("win")
                    self.say(f"You found all pairs in {self.moves} moves! Press New game to play again.")
                else:
                    self.say(f"Match! {self.cards[i]}. {8 - len(self.matched) // 2} pairs left.")
            else:
                play("wrong")
                self.lock = True
                self.say(f"Card {i + 1} is {self.cards[i]}. No match with card {j + 1}, {self.cards[j]}.")
                GLib.timeout_add(1500, self.hide, i, j)
        self.refresh()

    def hide(self, i, j):
        self.shown -= {i, j}; self.lock = False; self.refresh()
        return False


# ---------- Dress Up Shop ----------
class Shop(Gtk.Box):
    COLORS = ["Red", "Blue", "Green", "Yellow", "Purple", "Orange"]
    title = "Dress Up Shop"
    intro = ("Crack the secret pattern of 4 colors. Colors never repeat. Choose a color for each slot, "
             "then press Check. You get 10 guesses. You are told how many are in the right place "
             "and how many are the right color in the wrong place.")

    def __init__(self, say):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.say = say
        self.slots = [combo(self.COLORS, f"Slot {i + 1} color") for i in range(4)]
        for i, c in enumerate(self.slots):
            self.pack_start(labelled(f"Slot _{i + 1}", c), False, False, 0)
        self.check = Gtk.Button(label="_Check my guess", use_underline=True)
        self.check.connect("clicked", self.on_check)
        self.pack_start(self.check, False, False, 0)
        self.log = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD)
        self.log.get_accessible().set_name("Guess history")
        sc = Gtk.ScrolledWindow(); sc.add(self.log)
        self.pack_start(sc, True, True, 0)

    def first_widget(self):
        return self.slots[0]

    def new_game(self):
        self.secret = random.sample(self.COLORS, 4)
        self.guesses, self.over = [], False
        self.log.get_buffer().set_text("")
        for c in self.slots:
            c.set_active(0)

    def on_check(self, _b):
        if self.over:
            self.say("Game over. Press New game."); return
        guess = [c.get_active_text() for c in self.slots]
        exact = sum(a == b for a, b in zip(guess, self.secret))
        color = sum((Counter(guess) & Counter(self.secret)).values()) - exact
        self.guesses.append(f"Guess {len(self.guesses) + 1}: {', '.join(guess)}. "
                            f"{exact} in the right place, {color} right color in the wrong place.")
        self.log.get_buffer().set_text("\n".join(self.guesses))
        if exact == 4:
            self.over = True; play("win")
            self.say(f"You cracked it in {len(self.guesses)} guesses! Press New game to play again.")
        elif len(self.guesses) >= 10:
            self.over = True; play("lose")
            self.say("Out of guesses. The pattern was " + ", ".join(self.secret) + ".")
        else:
            play("click")
            self.say(self.guesses[-1] + f" {10 - len(self.guesses)} guesses left.")


# ---------- Cupcake Corner ----------
class Cakes(Gtk.Box):
    OPTS = {"flavor": ["Vanilla", "Chocolate", "Strawberry", "Lemon"],
            "shape": ["Round", "Square", "Heart"],
            "icing": ["White", "Pink", "Brown", "Yellow"],
            "topping": ["Cherry", "Sprinkles", "Candle", "Nuts"]}
    title = "Cupcake Corner"
    intro = ("Customers order cakes. Pick the flavor, shape, icing and topping that match the order, "
             "then press Bake. 5 orders per game, 1 point for each perfect cake.")

    def __init__(self, say):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.say = say
        self.order_lab = Gtk.Label(xalign=0, wrap=True)
        # Sona: "Current order" as the description, so the screen reader reads
        # the order itself as the label's name.
        self.order_lab.get_accessible().set_description("Current order")
        # Sona: Tab stops here, so the order can be heard again.
        self.order_lab.set_selectable(True)
        self.pack_start(self.order_lab, False, False, 0)
        self.combos = {}
        for k, items in self.OPTS.items():
            self.combos[k] = combo(items, k.capitalize())
            self.pack_start(labelled(f"_{k.capitalize()}", self.combos[k]), False, False, 0)
        self.bake = Gtk.Button(label="_Bake the cake", use_underline=True)
        self.bake.connect("clicked", self.on_bake)
        self.pack_start(self.bake, False, False, 0)

    def first_widget(self):
        return self.combos["flavor"]

    def new_game(self):
        self.n, self.score, self.over = 0, 0, False
        self.next_order()

    def next_order(self):
        self.n += 1
        self.order = {k: random.choice(v) for k, v in self.OPTS.items()}
        o = self.order
        text = (f"Order {self.n} of 5: a {o['flavor']} cake, {o['shape']} shape, "
                f"{o['icing']} icing, topped with {o['topping']}.")
        self.order_lab.set_text(text)
        for c in self.combos.values():
            c.set_active(0)
        self.say(text)

    def on_bake(self, _b):
        if self.over:
            self.say("Game over. Press New game."); return
        wrong = [k for k in self.order if self.combos[k].get_active_text() != self.order[k]]
        play("bake")
        if wrong:
            msg = "Not quite. Wrong: " + ", ".join(wrong) + ". "
        else:
            self.score += 1
            msg = "Perfect cake! "
        if self.n >= 5:
            self.over = True
            GLib.timeout_add(700, lambda: (play("win" if self.score >= 3 else "lose"), False)[1])
            self.say(msg + f"All orders done. You scored {self.score} out of 5. Press New game to play again.")
        else:
            self.next_order()
            self.say(msg + self.order_lab.get_text())


# ---------- hub ----------
class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Purple Desserts", default_width=640, default_height=560)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=10)
        self.add(root)
        bar = Gtk.Box(spacing=6)
        self.back = Gtk.Button(label="_Menu", use_underline=True)
        self.back.connect("clicked", lambda *_: self.show_menu())
        self.newb = Gtk.Button(label="_New game", use_underline=True)
        self.newb.connect("clicked", lambda *_: self.start(self.game))
        bar.pack_start(self.back, False, False, 0)
        bar.pack_start(self.newb, False, False, 0)
        root.pack_start(bar, False, False, 0)

        self.stack = Gtk.Stack()
        root.pack_start(self.stack, True, True, 0)
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_accessible().set_description("Status")  # Sona: as the order above
        self.status.set_selectable(True)  # Sona: Tab stops here, to hear it again
        root.pack_start(self.status, False, False, 0)

        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        head = Gtk.Label(label="Welcome to Purple Desserts. Choose a game.", xalign=0)
        menu.pack_start(head, False, False, 0)
        self.games = {}
        for n, cls in enumerate((Pairs, Shop, Cakes), 1):
            g = cls(self.say)
            self.games[cls.title] = g
            self.stack.add_named(g, cls.title)
            b = Gtk.Button(label=f"_{n}  {cls.title}", use_underline=True)
            b.connect("clicked", lambda _b, g=g: self.start(g))
            menu.pack_start(b, False, False, 0)
            if n == 1:
                self.first_btn = b
        q = Gtk.Button(label="_Quit", use_underline=True)
        q.connect("clicked", lambda *_: app.quit())
        menu.pack_start(q, False, False, 0)
        self.stack.add_named(menu, "menu")
        self.game = None
        self.connect("key-press-event", self.on_key)
        make_sounds()
        self.show_all()
        self.show_menu()
        # Sona: said again once the window is up; said at once, the screen
        # reader is not listening to the window yet and misses it.
        GLib.timeout_add(1000, lambda: (announce(self, self.status.get_text()), False)[1])

    def say(self, text):
        self.status.set_text(text)
        announce(self, text)  # Sona: said aloud, not only shown

    def show_menu(self):
        self.game = None
        self.stack.set_visible_child_name("menu")
        self.back.hide(); self.newb.hide()
        self.set_title("Purple Desserts")
        self.say("Main menu. Press 1 for Memory Match, 2 for Dress Up Shop, 3 for Cupcake Corner, Q to quit.")
        self.first_btn.grab_focus()

    def start(self, g):
        if g is None:
            return
        self.game = g
        g.new_game()
        self.stack.set_visible_child_name(g.title)
        self.back.show(); self.newb.show()
        self.set_title("Purple Desserts - " + g.title)
        if g.title != "Cupcake Corner":
            self.say(g.title + ". " + g.intro)
        g.first_widget().grab_focus()

    def on_key(self, _w, ev):
        from gi.repository import Gdk
        if ev.keyval == Gdk.KEY_Escape and self.game:
            self.show_menu(); return True
        # Sona: on the main menu 1, 2 and 3 start a game and Q quits, as the
        # menu says; before, only Alt+1 and so on worked.
        if self.game is None and not ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            keys = {Gdk.KEY_1: 0, Gdk.KEY_KP_1: 0, Gdk.KEY_2: 1, Gdk.KEY_KP_2: 1,
                    Gdk.KEY_3: 2, Gdk.KEY_KP_3: 2}
            if ev.keyval in keys:
                self.start(list(self.games.values())[keys[ev.keyval]]); return True
            if ev.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
                self.get_application().quit(); return True
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.lennox.PurpleDesserts")

    def do_activate(self):
        (self.props.active_window or Window(self)).present()


if __name__ == "__main__":
    sys.exit(App().run([sys.argv[0]]))
