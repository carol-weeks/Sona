"""The agent window: the conversation, the message box, the buttons, the
dialogs and the keys, the same for every coding agent. What is particular
to one agent (its program, its language, its words, its own buttons) is
in its Agent and its Backend (see sonaagent/__init__.py)."""

import collections
import datetime
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import warnings

from .permissions import RulesError
from .common import (TEST_UPDATE, clip, end_all, for_speech, full_link, links_in, names,
                     lines_of, load_json, one_line, plain, reap, save_json, short_path,
                     spd_say, to_reader, when_words, Plain)

HISTORY_KEPT = 300
SESSIONS_KEPT = 1000
# Sona Manager's switch "AI helpers read their replies aloud" (Speech).
# sona-agent-speech looks for this same file.
SPEECH_OFF = os.path.expanduser("~/.config/sona/agent-speech-off")


def speak_choices(name):
    """How much is read aloud. Until one is chosen in the window, Sona
    Manager's switch decides: replies, or nothing when that is off."""
    return [("replies", "Replies", f"Replies: each reply of {name}'s, when it is finished"),
            ("all", "Everything", f"Everything: the replies, and each thing {name} does"),
            ("off", "Nothing", "Nothing: I read the conversation myself")]


def help_text(agent):
    """F1's text: what is the same in every agent window, with the agent's
    own parts (agent.help_* ) put in."""
    n, p = agent.name, agent.program
    return f"""{agent.title}

Type what you want in the message box and press Enter. {n}'s reply appears in the conversation and is read aloud when it is finished.

In the message box:
Enter sends the message, and "Message sent" is said with what it says. While {n} is working, Enter queues the message instead: "Message queued" is said with it. When {n} finishes, the first queued message is sent by itself, and "Queued message being sent" is said with it; the next goes when {n} has finished with that one, so each gets its own answer. Escape stops {n}, and puts queued messages back in the message box, so nothing is sent that you didn't mean.
Shift+Enter starts a new line.{agent.help_box}
Alt+Up Arrow and Alt+Down Arrow go back and forward through the messages you sent before, and read each one. Plain Up Arrow and Down Arrow do the same while the box is empty, or still shows an earlier message unchanged.

In the conversation:
The arrow keys read it like any text. It cannot be changed.
Alt+Up Arrow and Alt+Down Arrow go to the message before or after, and read it aloud.
Enter opens a link in your web browser, such as a GitHub page {n} names. Put the cursor on the line with the link and press Enter. If the cursor is on a link, that one opens. If the line has several links and the cursor is on none of them, a list asks which. Links are underlined.

Anywhere in the window:
F6 goes between the message box and the conversation. After a new reply it puts you at the start of that reply.
Escape stops {n} while it is working.
F2 says what {n} is doing now.
F1 opens this help.
Alt+1, Alt+2 and Alt+3 send one of the suggested follow-ups. They are the buttons right after the message box.
Alt+M goes to the message box, Alt+C to the conversation.{permissions_help(agent)}{agent.help_keys}

What {n} does:
{agent.help_does}When {n} runs tests, or waits on GitHub's checks, that is always said (unless Read aloud is on Nothing), and every minute until they finish the window says they are still running and for how long. When they finish it says whether they finished with no error, or with a failure or an error. F2 says it too. Tests {n} starts in the background are not followed: {n} reads them itself and says how they went.

When {n} needs you:
{agent.help_needs}

The buttons:
{agent.help_buttons}

Linda+Alt+A repeats the last reply. {p} in the terminal (type {agent.command}) is still there, and conversations can be carried on in either.
"""


def permissions_help(agent):
    """F1's lines for the Permissions dialog, when the agent has one."""
    rules = agent.permissions
    if rules is None:
        return ""
    n = agent.name
    return (f"\nControl+Shift+U, or the Permissions button, opens the Permissions list: the "
            f"folders {n} may work in besides the folder, and the rules for what {n} may do "
            f"without asking, must always ask about, or may never do. Enter on a folder or "
            f"a rule removes it, after asking. The lines at the end add one: a folder, a "
            f"command {n} may run without asking, a command it may never run"
            + (f", a file or folder {n} may change without asking" if rules.change_rule(
                os.path.expanduser("~"), True) else "")
            + (", or a rule you type yourself" if rules.own_example else "")
            + f". The rules are kept in {rules.where}, so they count when {agent.program} "
            f"runs in a terminal too. A change takes effect at once, or when {n} has finished "
            "what it is doing.")


def load_settings(agent):
    """The settings kept in agent.settings_file. Only what can be worked
    with is kept: one odd line in the file must not keep the window from
    opening."""
    data = load_json(agent.settings_file, dict)
    out = {"folder": data.get("folder") if isinstance(data.get("folder"), str) else None,
           "model": data.get("model") if isinstance(data.get("model"), str) else "default",
           "mode": data.get("mode") if data.get("mode") in names(agent.modes)
           else agent.default_mode or agent.modes[0][0],
           "speak": data.get("speak") if data.get("speak") in names(speak_choices(agent.name))
           else None,
           "suggest": data.get("suggest") is not False}
    out.update(agent.load_settings(data))
    return out


def run(agent, folder):
    """Opens the window for agent, working in folder (None: the folder
    used last), and returns when it is closed."""
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("Pango", "1.0")
    from gi.repository import Gtk, Gdk, Gio, GLib, GObject, Pango

    GLib.set_prgname(agent.prgname)
    GLib.set_application_name(agent.title)
    N, P, TITLE = agent.name, agent.program, agent.title
    SPEAK = speak_choices(N)

    # Whether this computer's ATK can hand a line to the screen reader as
    # an announcement, which it says in its own voice whichever window has
    # the focus (as Sona Manager does).
    try:
        gi.require_version("Atk", "1.0")
        from gi.repository import Atk
        can_announce = "announcement" in GObject.signal_list_names(Atk.Object)
    except (ImportError, ValueError):
        can_announce = False

    def post(function, *args):
        GLib.idle_add(lambda: function(*args) and False)

    def mods(event):
        return event.state & Gtk.accelerator_get_default_mod_mask()

    class Window(Gtk.Window):
        def __init__(self):
            super().__init__(title=TITLE)
            self.agent = agent
            self.post = post
            self.set_default_size(900, 720)
            self.settings = load_settings(agent)
            self.history = [p for p in load_json(agent.history_file, list)
                            if isinstance(p, str) and p.strip()]
            self.own = [x for x in load_json(agent.sessions_file, list) if isinstance(x, str)]
            self.folder = folder or self.settings["folder"] or os.path.expanduser("~")
            if not os.path.isdir(self.folder):
                self.folder = os.path.expanduser("~")
            # The permission mode right now. The agent may change it itself
            # at times, for this conversation only (a plan was approved,
            # "Allow always" for file changes). What is kept for next time
            # is only what was chosen with the button.
            self.mode_now = self.settings["mode"]
            self.requests = collections.deque()    # requests waiting their turn
            self.asking = False
            self.polling = False
            self.polls = 0
            self.only_control = False
            self.status_text = ""
            self.session = None        # the conversation's number, for Resume
            self.reload_waiting = False    # permissions changed while it worked
            self.busy = False          # the agent is working on a message
            self.queued = []           # messages sent while it works, sent after
            self.tests = {}            # tests it is running: tool id -> what, when, timer
            self.stopping = False      # Stop was pressed for this message
            self.started = 0.0
            self.doing = ""            # the last thing it did, for F2
            self.dialogs = {}          # open dialogs for its requests, by request
            self.entries = []          # where each message starts in the conversation
            self.stream = None         # the reply coming in: [Plain, raw text, shown up to]
            self.unread = None         # where the newest reply starts, until it is visited
            self.last_prompt = ""
            self.last_reply = ""       # its last reply, as written (for Copy)
            self.turn_reply = ""       # the reply to the message being worked on
            self.loading = False       # an earlier conversation is being fetched
            self.spoke = False         # a reply was read aloud for this message
            self.hist_at = None        # which earlier message the box shows, if any
            self.draft = ""
            self.filling = False       # the box is being filled by the window itself
            self.models = list(agent.models)
            self.signed_in = None
            self.suggest_turn = 0      # which message the follow-ups are for
            self.suggesting = [None]   # the running request for follow-ups
            self.spd_used = False
            self.closed = False
            self.backend = agent.backend(self)
            self.build()
            self.connect("delete-event", self.on_close)
            self.connect("key-press-event", self.on_key)
            self.connect("key-release-event", self.on_key_release)
            self.show_all()
            self.sign_in_button.hide()
            self.suggest_box.hide()
            self.box.grab_focus()
            self.note(agent.welcome, speak=False)
            self.begin()
            threading.Thread(target=self.check_sign_in, daemon=True).start()

        # ----- building -----
        def build(self):
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.set_border_width(8)
            self.add(outer)
            panes = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
            outer.pack_start(panes, True, True, 0)

            # The conversation: one plain text, read with the arrow keys
            # line by line, word by word, like a document. (A list with a
            # row for each message would read a long reply in one piece,
            # with no way to go through it slowly or copy a part.)
            top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.out = Gtk.TextView()
            self.out.set_editable(False)
            self.out.set_cursor_visible(True)   # so the arrow keys move through it
            self.out.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.out.set_accepts_tab(False)     # Tab leaves the text
            self.out.set_left_margin(6)
            self.out.set_right_margin(6)
            self.buf = self.out.get_buffer()
            # Links are underlined, so they can be seen; Enter opens them.
            self.link_tag = self.buf.create_tag("link", underline=Pango.Underline.SINGLE)
            self.out.get_accessible().set_name("Conversation")
            self.out.get_accessible().set_description(
                "Read only. Alt+Up and Alt+Down go from message to message. "
                "Enter opens the link on the line.")
            self.out.connect("key-press-event", self.on_out_key)
            # A click (or a tap) on a link opens it, as Enter does.
            self.out.connect("event-after", self.on_out_click)
            self.out.connect("focus-in-event", self.on_out_focus)
            top.pack_start(self.labelled("_Conversation", self.out), False, False, 0)
            self.out_scroll = Gtk.ScrolledWindow()
            self.out_scroll.set_shadow_type(Gtk.ShadowType.IN)
            self.out_scroll.add(self.out)
            top.pack_start(self.out_scroll, True, True, 0)
            panes.pack1(top, True, False)

            bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.box = Gtk.TextView()
            self.box.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.box.set_accepts_tab(False)
            self.box.set_left_margin(6)
            self.box.set_right_margin(6)
            self.box.get_accessible().set_name(f"Message to {N}")
            self.box.get_accessible().set_description(agent.box_description)
            self.box.connect("key-press-event", self.on_box_key)
            self.box.get_buffer().connect("changed", self.on_box_changed)
            bottom.pack_start(self.labelled(
                f"_Message to {N} (Enter sends, Shift+Enter starts a new line)", self.box),
                False, False, 0)
            scroll = Gtk.ScrolledWindow()
            scroll.set_shadow_type(Gtk.ShadowType.IN)
            scroll.set_min_content_height(70)
            scroll.add(self.box)
            bottom.pack_start(scroll, True, True, 0)
            panes.pack2(bottom, False, False)
            panes.set_position(430)
            # Tab goes conversation, message box, buttons. Left to itself,
            # GTK puts whichever of the two parts is smaller first, so the
            # order would change with the size of the window.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")     # (an old call, and the only one for this)
                panes.set_focus_chain([top, bottom])

            # Suggested follow-ups: right after the message box, so one Tab
            # from there reaches the first. One under the other, so each
            # has room for all of its words.
            self.suggest_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.suggest_box.pack_start(Gtk.Label(label="Suggested follow-ups:", xalign=0),
                                        False, False, 0)
            self.suggest_buttons = []
            for n in range(3):
                b = Gtk.Button.new_with_mnemonic("")
                b.connect("clicked", self.on_suggestion, n)
                self.suggest_box.pack_start(b, False, False, 0)
                self.suggest_buttons.append(b)
            outer.pack_start(self.suggest_box, False, False, 0)

            def row(*buttons):
                line = Gtk.Box(spacing=6)
                for b in buttons:
                    line.pack_start(b, True, True, 0)
                outer.pack_start(line, False, False, 0)

            self.sign_in_button = self.button(agent.sign_in_label, self.sign_in)
            self.model_button = self.button("", self.choose_model)
            self.mode_button = self.button("", self.choose_mode)
            self.folder_button = self.button("", self.choose_folder)
            self.speak_button = self.button("", self.choose_speak)
            self.suggest_check = Gtk.CheckButton.new_with_mnemonic("S_uggest follow-ups")
            self.suggest_check.set_active(self.settings["suggest"])
            self.suggest_check.connect("toggled", self.on_suggest_toggled)
            row(self.button("_Send", self.send), self.button("S_top", self.stop),
                self.button("_New conversation", self.new_conversation),
                self.button("_Resume...", self.resume),
                self.button("My messa_ges...", self.pick_history),
                self.sign_in_button)
            extra = []
            if agent.permissions is not None:
                # No Alt letter is free for it: Control+Shift+U.
                self.permissions_button = self.button("Permissions...", self.permissions_dialog)
                self.permissions_button.get_accessible().set_description("Control+Shift+U")
                extra.append(self.permissions_button)
            row(self.model_button, *agent.model_row(self), self.mode_button, self.folder_button,
                *extra)
            row(self.button("Comman_ds...", self.pick_command),
                self.button("Cop_y last reply", self.copy_reply),
                self.button("Sa_ve conversation...", self.save_conversation),
                self.speak_button, self.suggest_check, self.button("_Help", self.help))
            for more in agent.more_rows(self):
                row(*more)
            self.status = Gtk.Statusbar()
            outer.pack_start(self.status, False, False, 0)
            self.relabel()
            self.set_status(f"Starting {P}.")

        def button(self, label, action):
            b = Gtk.Button.new_with_mnemonic(label)
            b.connect("clicked", lambda w: action())
            return b

        def labelled(self, text, widget):
            label = Gtk.Label.new_with_mnemonic(text)
            label.set_xalign(0)
            label.set_mnemonic_widget(widget)
            return label

        def relabel(self):
            """The buttons that show a choice say what is chosen."""
            self.model_button.set_label("M_odel: " + self.model_name().replace("_", "__"))
            self.mode_button.set_label(agent.mode_label + self.mode_name())
            self.folder_button.set_label("_Folder: " + short_path(self.folder).replace("_", "__"))
            self.speak_button.set_label("Read _aloud: " + names(SPEAK)[self.speaking()])
            agent.relabel(self)

        def model_name(self):
            model = self.settings["model"]
            return dict(self.models).get(model, model).split(":")[0]

        def mode_name(self):
            return names(agent.modes).get(self.mode_now, self.mode_now)

        def speaking(self):
            return self.settings["speak"] or ("off" if os.path.exists(SPEECH_OFF) else "replies")

        def save(self):
            try:
                save_json(agent.settings_file, {**self.settings, "folder": self.folder})
            except OSError as e:
                self.note(f"Your choice could not be saved: {e.strerror or e}.")

        # ----- saying things -----
        def announce(self, text):
            """A short line for the screen reader to say now, whichever
            window has the focus."""
            if can_announce:
                try:
                    self.get_accessible().emit("announcement", text)
                    return
                except Exception:  # noqa: BLE001
                    pass
            self.spd_used = spd_say(text) or self.spd_used

        def speak_reply(self, text):
            """A reply, to the screen reader: Linda's add-on first (it can
            repeat the reply), then an announcement, then Speech
            Dispatcher."""
            if not text.strip():
                return
            if not to_reader(text, "reply", agent.source):
                self.announce(text)

        def set_status(self, text):
            self.status_text = text
            self.status.pop(0)
            self.status.push(0, text)

        def note(self, text, speak=True):
            """A line of the window's own in the conversation, also said."""
            self.entry(text + "\n")
            if speak:
                self.announce(text)

        # ----- the conversation text -----
        def append(self, text):
            """Adds to the end without moving the place someone is reading
            at. (The cursor sits at the end to begin with, and text put in
            there would carry it along.)"""
            buf = self.buf
            at = buf.get_iter_at_mark(buf.get_insert())
            keep = at.get_offset() if at.is_end() else None
            adj = self.out_scroll.get_vadjustment()
            at_bottom = adj.get_value() + adj.get_page_size() >= adj.get_upper() - 40
            begin = buf.get_end_iter().get_offset()
            buf.insert(buf.get_end_iter(), text)
            for start, end, _url in links_in(text):
                buf.apply_tag(self.link_tag, buf.get_iter_at_offset(begin + start),
                              buf.get_iter_at_offset(begin + end))
            if keep is not None:
                buf.place_cursor(buf.get_iter_at_offset(keep))
            # For someone watching: follow the newest text, unless they
            # have scrolled back or are reading in it.
            if at_bottom and not self.out.is_focus():
                GLib.idle_add(self.scroll_to_end)

        def scroll_to_end(self):
            adj = self.out_scroll.get_vadjustment()
            adj.set_value(adj.get_upper() - adj.get_page_size())
            return False

        def entry(self, text):
            """A new message in the conversation: an empty line before it,
            and its start remembered, for Alt+Up and Alt+Down."""
            if self.buf.get_char_count():
                self.append("\n")
            mark = self.buf.create_mark(None, self.buf.get_end_iter(), True)
            self.entries.append(mark)
            self.append(text)
            return mark

        def entry_text(self, index):
            start = self.buf.get_iter_at_mark(self.entries[index])
            end = (self.buf.get_iter_at_mark(self.entries[index + 1])
                   if index + 1 < len(self.entries) else self.buf.get_end_iter())
            return self.buf.get_text(start, end, False).strip()

        def move_entry(self, step):
            """Alt+Up and Alt+Down in the conversation."""
            if not self.entries:
                self.announce("The conversation is empty.")
                return
            here = self.buf.get_iter_at_mark(self.buf.get_insert()).get_offset()
            starts = [self.buf.get_iter_at_mark(m).get_offset() for m in self.entries]
            now = max([i for i, s in enumerate(starts) if s <= here] or [0])
            # Up from the middle of a message goes to its start first.
            if step < 0 and here > starts[now]:
                to = now
            else:
                to = now + step
            if to < 0:
                self.announce("That is the first message.")
                return
            if to >= len(self.entries):
                self.announce("That is the last message.")
                return
            self.buf.place_cursor(self.buf.get_iter_at_mark(self.entries[to]))
            self.out.scroll_to_mark(self.buf.get_insert(), 0.05, True, 0, 0)
            # The screen reader reads a line when an arrow key moved to it,
            # but knows nothing of this key, so the message is said here.
            self.announce(clip(self.entry_text(to), 20000))

        def on_out_key(self, widget, event):
            name = Gdk.keyval_name(event.keyval) or ""
            if (mods(event) == Gdk.ModifierType.MOD1_MASK
                    and name in ("Up", "Down", "KP_Up", "KP_Down")):
                self.move_entry(-1 if name.endswith("Up") else 1)
                return True
            if not mods(event) and name in ("Return", "KP_Enter", "ISO_Enter"):
                self.open_link_here()
                return True
            return False

        def on_out_click(self, view, event):
            if event.type == Gdk.EventType.BUTTON_RELEASE:
                if event.get_button()[1] != 1:
                    return
            elif event.type != Gdk.EventType.TOUCH_END:
                return
            if self.buf.get_has_selection():
                return      # text was being selected, not a link clicked
            _ok, x, y = event.get_coords()
            kind = view.get_window_type(event.window)
            if kind != Gtk.TextWindowType.TEXT:
                return
            bx, by = view.window_to_buffer_coords(kind, int(x), int(y))
            found = view.get_iter_at_location(bx, by)
            here = found[1] if isinstance(found, tuple) else found
            if here is not None and here.has_tag(self.link_tag):
                self.buf.place_cursor(here)
                self.open_link_here()

        def open_link_here(self):
            """Enter in the conversation: open the link on the cursor's line.
            The one the cursor is on, the only one there, or, with several,
            the one chosen from a list."""
            here = self.buf.get_iter_at_mark(self.buf.get_insert())
            start = here.copy()
            start.set_line_offset(0)
            end = here.copy()
            if not end.ends_line():
                end.forward_to_line_end()
            text = self.buf.get_text(start, end, False)
            at = here.get_line_offset()
            links = links_in(text)
            if not links:
                self.announce("There is no link on this line.")
                return
            url = next((u for s, e, u in links if s <= at <= e), None)
            if url is None and len(links) == 1:
                url = links[0][2]
            if url is None:
                urls = list(dict.fromkeys(u for _s, _e, u in links))
                url = self.choose("Open which link?", [(u, u) for u in urls], ok="_Open")
                if url is None:
                    return
            self.open_link(full_link(url))

        def open_link(self, url):
            self.announce("Opening " + re.sub(r"^https?://(www\.)?", "", url).rstrip("/"))
            try:
                Gio.AppInfo.launch_default_for_uri(url, None)
                return
            except GLib.Error:
                pass
            try:
                subprocess.Popen(["xdg-open", url], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except OSError:
                self.tell("The link could not be opened: no web browser was found. "
                          "Copy it from the conversation instead.")

        def on_out_focus(self, widget, event):
            # Coming to the conversation after a new reply: start at that
            # reply, not where the cursor was left.
            if self.unread is not None:
                self.buf.place_cursor(self.buf.get_iter_at_mark(self.unread))
                self.out.scroll_to_mark(self.buf.get_insert(), 0.05, True, 0, 0)
                self.unread = None
            return False

        # ----- the message box -----
        def box_text(self):
            b = self.box.get_buffer()
            return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

        def fill_box(self, text):
            self.filling = True
            b = self.box.get_buffer()
            b.set_text(text)
            b.place_cursor(b.get_end_iter())
            self.filling = False

        def on_box_changed(self, buf):
            # Typing in an earlier message makes it a new one: the arrow
            # keys are for moving in it again.
            if not self.filling and self.hist_at is not None:
                self.hist_at = None

        def on_box_key(self, widget, event):
            name = Gdk.keyval_name(event.keyval) or ""
            held = mods(event)
            if name in ("Return", "KP_Enter", "ISO_Enter"):
                if held and agent.box_key(self, name, held):
                    return True
                if held in (Gdk.ModifierType.SHIFT_MASK, Gdk.ModifierType.CONTROL_MASK):
                    self.box.get_buffer().insert_at_cursor("\n")
                    self.box.scroll_mark_onscreen(self.box.get_buffer().get_insert())
                elif held == 0:
                    self.send()
                else:
                    return False
                return True
            if name in ("Up", "Down", "KP_Up", "KP_Down"):
                step = -1 if name.endswith("Up") else 1
                if held == Gdk.ModifierType.MOD1_MASK:
                    self.history_move(step, True)
                    return True
                if held == 0 and self.history_key(step):
                    return True
            return False

        def history_key(self, step):
            """Plain Up or Down: an earlier message, but only while the
            box is empty or still shows one unchanged, and the cursor is
            on the first line (Up) or the last (Down). A message being
            written is never replaced by an arrow key. Returns whether the
            key was used. Nothing is said here: the screen reader reads
            the line the cursor is on after an arrow key, as in any text
            box."""
            text = self.box_text()
            showing = self.hist_at is not None and text == self.history[self.hist_at]
            if text and not showing:
                return False
            if not text and (step > 0 or not self.history):
                return False
            b = self.box.get_buffer()
            line = b.get_iter_at_mark(b.get_insert()).get_line()
            if (step < 0 and line != 0) or (step > 0 and line != b.get_line_count() - 1):
                return False
            if step < 0 and self.hist_at == 0:
                return False
            self.history_move(step, False)
            return True

        def history_move(self, step, say):
            if not self.history:
                self.announce("You have not sent a message yet.")
                return
            if self.hist_at is None:
                if step > 0:
                    self.announce("This is the newest. Alt+Up goes back.")
                    return
                self.draft = self.box_text()
                to = len(self.history) - 1
            else:
                to = self.hist_at + step
            if to < 0:
                self.announce("That is the oldest message.")
                return
            if to >= len(self.history):
                # Past the newest: back to what was being written.
                self.hist_at = None
                self.fill_box(self.draft)
                if say:
                    self.announce(self.draft or "Empty. A new message.")
                return
            self.hist_at = to
            self.fill_box(self.history[to])
            if say:
                self.announce(self.history[to])

        def remember(self, text):
            if self.history and self.history[-1] == text:
                return
            self.history.append(text)
            del self.history[:-HISTORY_KEPT]
            try:
                save_json(agent.history_file, self.history, private=True)
            except OSError:
                pass        # Up and Down still work until the window closes

        def took(self, text):
            """A message from the box went (or waits): the box is emptied
            when it still shows it, and it is kept for Up and Down."""
            self.remember(text)
            self.hist_at = None
            self.draft = ""
            if text == self.box_text().strip():
                self.fill_box("")

        # ----- the conversation with the agent -----
        def begin(self, resume=None):
            """Starts the agent for a conversation (a new one, or resume)."""
            self.end()
            self.mode_now = self.settings["mode"]
            self.relabel()
            wrong = self.backend.start(self.folder, resume)
            if wrong:
                self.set_status(f"{P} is not running.")
                self.note(wrong)
                return False
            self.set_status("Ready.")
            return True

        def end(self):
            """Stops the agent and forgets what was open with it."""
            self.backend.end()
            self.requests.clear()
            for dialog in list(self.dialogs.values()):
                dialog.response(Gtk.ResponseType.NONE)
            self.busy = self.stopping = False
            self.stream = None
            self.clear_suggestions()
            self.forget_tests()
            self.unqueue()

        def send(self, text=None, from_queue=False):
            if text is None:
                text = self.box_text().strip()
            if not text:
                self.announce("Type a message first.")
                self.box.grab_focus()
                return
            if not from_queue and agent.own_command(self, text):
                # The window does this one itself, at once, even while the
                # agent works.
                self.took(text)
                return
            if self.busy:
                # Like the agent in the terminal: a message written while
                # it works waits, and is sent when it has finished.
                self.queued.append(text)
                self.took(text)
                self.set_status(self.working_words())
                self.say_sent("Message queued: ", text)
                return
            if self.loading:
                self.announce("One moment. The earlier conversation is being fetched.")
                return
            if not self.backend.running():
                # It ended (or never started): carry on the same
                # conversation in a new one.
                if not self.begin(self.session):
                    return
            if not self.backend.send(text):
                self.note(f"The message could not be handed to {P}. Try again.")
                if from_queue:
                    self.queued.insert(0, text)
                    self.unqueue()
                return
            if not from_queue:
                self.took(text)
            self.say_sent("Queued message being sent: " if from_queue else "Message sent: ",
                          text)
            self.clear_suggestions()
            self.entry("You: " + text + "\n")
            self.last_prompt = text
            self.busy, self.stopping, self.spoke = True, False, False
            self.turn_reply = ""
            self.unread = None
            self.started = time.monotonic()
            self.doing = ""
            self.set_status(self.working_words())

        def work(self, said):
            """The agent starts on something that is not a message from
            the box (a review, say): said is the line for the conversation.
            From here it is as if a message was sent."""
            self.clear_suggestions()
            self.entry(said + "\n")
            self.busy, self.stopping, self.spoke = True, False, False
            self.turn_reply = ""
            self.unread = None
            self.started = time.monotonic()
            self.doing = ""
            self.set_status(self.working_words())

        def working_words(self):
            n = len(self.queued)
            waiting = ("" if not n else " 1 message is queued." if n == 1
                       else f" {n} messages are queued.")
            return f"{N} is working." + waiting + " Escape stops it."

        def say_sent(self, head, text):
            """Says that a message went, or waits, and what it says, so it
            is plain which of the two happened. Not with Read aloud on
            Nothing."""
            if self.speaking() == "off":
                return
            words = head + clip(for_speech(text) or text, 2000)
            # As an alert to Linda: a reply being read is cut in on and
            # then carries on, instead of being cut off.
            if not to_reader(words, "alert", agent.source):
                self.announce(words)

        def send_queued(self):
            """The agent has finished: the next message that waited goes
            now, and the one after it when it has finished with that, so
            each gets its own answer."""
            if self.queued and not self.busy and not self.closed:
                self.send(self.queued.pop(0), from_queue=True)
            return False

        def unqueue(self):
            """The messages that waited are not sent after all (it was
            stopped, or could not finish): they go back in the message
            box, before anything typed there since, to send again or
            change."""
            if not self.queued:
                return
            n, text, self.queued = len(self.queued), "\n\n".join(self.queued), []
            now = self.box_text().strip()
            self.fill_box(text + ("\n\n" + now if now else ""))
            self.announce("Your queued message was not sent. It is back in the message box."
                          if n == 1 else f"Your {n} queued messages were not sent. They are "
                          "back in the message box.")

        # ----- tests the agent runs -----
        def watch_tests(self, ident, words, background):
            """The agent started tests (or waits on GitHub's checks): say
            how they are going every minute until they finish, as they can
            take many minutes, and say how they ended."""
            what = words.split(": ", 1)[-1]
            kind = "GitHub's checks" if words.startswith("waiting on GitHub") else "The tests"
            if background:
                # No word of their end comes here: the agent reads them
                # itself, and says how they went.
                return
            timer = GLib.timeout_add_seconds(TEST_UPDATE, self.tests_update, ident)
            self.tests[ident] = {"what": what, "kind": kind, "started": time.monotonic(),
                                 "timer": timer}
            self.set_status(f"{kind} are running: {one_line(what, 80)}. Escape stops {N}.")

        def test_progress(self, test):
            minutes = int((time.monotonic() - test["started"]) // 60)
            long = ("less than a minute" if minutes < 1 else "1 minute" if minutes == 1
                    else f"{minutes} minutes")
            return f"{test['kind']} are still running, {long} in: {one_line(test['what'], 120)}."

        def tests_update(self, ident):
            test = self.tests.get(ident)
            if test is None or not self.busy:
                self.tests.pop(ident, None)
                return False
            words = self.test_progress(test)
            self.set_status(words)
            if self.speaking() != "off" and not self.stopping:
                self.announce(words)
            return True

        def tool_finished(self, ident, failed):
            """What a tool gave back. Only tests watched above need it:
            they have finished, and how they ended is said."""
            test = self.tests.pop(str(ident or ""), None)
            if test is None:
                return
            GLib.source_remove(test["timer"])
            minutes = int((time.monotonic() - test["started"]) // 60)
            took = ("" if minutes < 1 else " after 1 minute" if minutes == 1
                    else f" after {minutes} minutes")
            verdict = ("finished with a failure or an error" if failed
                       else "finished with no error")
            words = f"{test['kind']} {verdict}{took}: {one_line(test['what'], 120)}."
            self.entry(words + "\n")
            if self.speaking() != "off" and not self.stopping:
                self.announce(words)
            self.set_status(self.working_words())

        def forget_tests(self):
            for test in self.tests.values():
                GLib.source_remove(test["timer"])
            self.tests = {}

        def stop(self):
            if not self.busy or not self.backend.running():
                self.announce(f"{N} is not working.")
                return
            if self.stopping:
                return
            self.stopping = True
            self.set_status("Stopping.")
            self.backend.interrupt()
            # If it does not answer, it is ended; the conversation is kept
            # and the next message carries on with it.
            GLib.timeout_add_seconds(6, self.stop_hard, self.backend.token())

        def stop_hard(self, token):
            if token is not None and token is self.backend.token() and self.busy \
                    and self.stopping:
                self.end()
                self.set_status("Ready.")
                self.note(f"Stopped. {P} did not answer, so it was ended. Your next "
                          "message carries on the conversation.")
            return False

        # ----- what the backend tells -----
        def session_started(self, ident):
            """The conversation has its number: remembered as one of this
            window's, for Resume."""
            self.session = ident
            if ident not in self.own:
                self.own = (self.own + [ident])[-SESSIONS_KEPT:]
                try:
                    save_json(agent.sessions_file, self.own, private=True)
                except OSError:
                    pass

        def reply_piece(self, text):
            """A piece of a reply as it is written."""
            if self.stream is None:
                self.start_reply()
            self.stream[1] += text
            # Whole lines only: the marks of a line (a heading, a
            # list, bold) are taken out when all of it is there.
            raw = self.stream[1]
            upto = raw.rfind("\n") + 1
            if upto > self.stream[2]:
                self.append(self.stream[0].feed(raw[self.stream[2]:upto]))
                self.stream[2] = upto

        def start_reply(self):
            self.stream = [Plain(), "", 0]
            mark = self.entry(f"{N}: ")
            if self.unread is None:
                self.unread = mark

        def finish_reply(self, text, aborted):
            """A whole reply has come. What was not shown yet is shown,
            and it is read aloud."""
            if self.stream is None:
                self.start_reply()
            shown = self.stream[1][:self.stream[2]]
            rest = text[len(shown):] if text.startswith(shown) else self.stream[1][self.stream[2]:]
            self.append(self.stream[0].feed(rest, last=True))
            self.stream = None
            self.last_reply = text
            if aborted or self.stopping:
                return
            self.turn_reply = text
            if self.speaking() == "off":
                return
            self.spoke = True
            self.speak_reply(for_speech(text) or "The reply is only code.")

        def tool_line(self, words, ident=None, background=False):
            """The agent does something: a line "Claude is ..." in the
            conversation, said with Read aloud on Everything, and tests
            followed until they end."""
            if not words:
                return
            self.doing = words
            self.entry(f"{N} is " + words + "\n")
            tests = words.startswith(("running tests", "waiting on GitHub"))
            if (self.speaking() == "all" or tests and self.speaking() != "off") \
                    and not self.stopping:
                self.announce(f"{N} is " + words)
            if tests:
                self.watch_tests(str(ident or ""), words, background)

        def turn_done(self, problem=None, signed_out=False):
            """The end of the work on one message. problem: what went
            wrong, in the agent's words."""
            was_stopping = self.stopping
            self.busy = self.stopping = False
            if self.reload_waiting and not self.queued:
                # Changed permissions wait for the work to be over.
                GLib.idle_add(lambda: self.reload_agent() and False)
            self.forget_tests()
            if self.stream is not None:     # cut off in the middle
                self.finish_reply(self.stream[1], True)
            self.set_status("Ready.")
            if was_stopping:
                self.note("Stopped.")
                self.unqueue()
                return
            if problem is not None:
                if signed_out:
                    self.session = None     # nothing was said in it yet
                    self.not_signed_in()
                else:
                    self.note(f"{P} could not finish: " + plain(problem))
                self.unqueue()
                return
            if self.queued:
                # A message waited for this: it goes now, and follow-ups
                # for a reply that is already answered would be no use.
                GLib.idle_add(self.send_queued)
                return
            if not self.spoke and self.speaking() != "off":
                # The work ended without a reply to read aloud: say so,
                # or nothing would tell that it is over.
                self.announce(f"{N} has finished.")
            if self.settings["suggest"] and self.turn_reply:
                self.suggest_turn += 1
                threading.Thread(target=self.fetch_suggestions, daemon=True, args=(
                    self.suggest_turn, self.last_prompt, self.turn_reply)).start()

        def mode_changed(self, mode):
            """The agent says it is in another permission mode (see
            mode_now)."""
            if isinstance(mode, str) and mode != self.mode_now:
                self.mode_now = mode
                self.relabel()

        def changed(self, kind, value, ok, why=None):
            """The answer to a change of the model, the permission mode or
            another setting (backend.change)."""
            if ok:
                self.settings[kind] = value
                if kind == "mode":
                    self.mode_now = value
                self.save()
                self.relabel()
                self.announce(agent.changed_words(self, kind))
            else:
                self.note(f"{P} did not take that: " + str(why or "it did not say why") + ".")

        def exited(self, code, said, lost):
            """The agent's program ended. said: its last words on its
            error output; lost: the conversation to carry on was not
            found."""
            was_busy = self.busy
            self.requests.clear()
            for dialog in list(self.dialogs.values()):
                dialog.response(Gtk.ResponseType.NONE)
            self.busy = self.stopping = False
            if self.stream is not None:
                self.finish_reply(self.stream[1], True)
            self.set_status(f"{P} is not running. Your next message starts it again.")
            self.forget_tests()
            self.unqueue()
            if lost:
                self.session = None
                self.note("That conversation could not be found any more, so this is a "
                          "new one. Send your message again: Alt+Up brings it back.")
            elif was_busy or code != 0:
                self.note(f"{P} stopped by itself"
                          + (f" (error {code})" if code else "")
                          + (": " + said if said else ".")
                          + " Your next message starts it again, in the same conversation.")

        # ----- requests: permission, questions, plans -----
        def request(self, m):
            """The agent asks for something. One at a time: when it wants
            to do two things at once, the second dialog opens when the
            first is answered, not on top of it."""
            self.requests.append(m)
            if self.asking:
                return
            self.asking = True
            try:
                while self.requests:
                    m = self.requests.popleft()
                    if self.backend.running():
                        self.backend.handle_request(m)
            finally:
                self.asking = False

        def withdraw(self, number):
            """The agent no longer needs an answer (it was stopped, say):
            the dialog for it closes."""
            dialog = self.dialogs.get(number)
            if dialog is not None:
                dialog.response(Gtk.ResponseType.NONE)
            for waiting in [r for r in self.requests if self.backend.request_id(r) == number]:
                self.requests.remove(waiting)

        def attention(self, dialog, text):
            """A dialog that came by itself. If the person is in another
            program, the desktop opens it behind that one and nothing
            reads it; so then its words are said as an announcement, and
            it asks for attention. The keyboard is not taken away from
            the other program: a key meant for that one would press a
            button here."""
            def check():
                if dialog.get_visible() and not dialog.is_active():
                    self.announce(f"{TITLE}: {text}")
                    dialog.set_urgency_hint(True)
                return False
            GLib.timeout_add(700, check)

        def guard(self, dialog):
            """For its first second a dialog that came by itself takes no
            key: an Enter or Space meant for the message being typed must
            not allow a command that has not been heard yet."""
            opened = time.monotonic()
            dialog.connect("key-press-event",
                           lambda w, e: time.monotonic() - opened < 1.0)

        def ask_command_start(self, command, start):
            """The start of the commands to allow from now on, or None.
            start: the start offered."""
            got = self.ask_text(
                "Allow commands starting with",
                "_Commands that start with this run without asking:",
                text=start,
                note=(f"{N} can then run any command that starts with these words, "
                      "whatever comes after them. For example, allowing \"ssh "
                      "root@example.net\" lets it do anything on that computer without "
                      "asking. Make it as long as you need: \"git status\" allows less "
                      "than \"git\"."))
            got = (got or "").strip()
            for end in (":*", " *", "*"):
                if got.endswith(end):
                    got = got[:-len(end)].strip()
            return got or None

        def permission_dialog(self, number, head, details, yes, no, other, title, always,
                              command):
            """A request with buttons. Its answer: 1 yes, 2 Allow always
            (only when always says what it would do), 5 Allow commands
            starting with (only for a command), 3 no, 4 other, or
            Gtk.ResponseType.NONE when the request went away."""
            d = self.message_dialog(title, head)
            shown = clip(details, 700)
            if always:
                shown += "\n\nAllow always would also " + always + ", without asking again."
            d.format_secondary_text(shown)
            if len(details) > 700:
                # All of it, to go through with the arrow keys.
                view = Gtk.TextView()
                view.set_editable(False)
                view.set_cursor_visible(True)
                view.set_accepts_tab(False)
                view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
                view.get_buffer().set_text(details)
                view.get_accessible().set_name("All of it")
                sw = Gtk.ScrolledWindow()
                sw.set_min_content_height(200)
                sw.set_min_content_width(560)
                sw.add(view)
                d.get_message_area().pack_start(sw, True, True, 0)
            first = d.add_button(yes, 1)
            if always:
                d.add_button("Allow al_ways", 2)
            if command:
                d.add_button("Allow commands _starting with...", 5)
            d.add_button(no, 3)
            if other:
                d.add_button(other, 4)
            d.set_default_response(1)
            self.guard(d)
            self.dialogs[number] = d
            d.show_all()
            # Always on the first button, also when there is a text above
            # it to read: the same key does the same thing every time.
            first.grab_focus()
            self.attention(d, head)
            answer = d.run()
            d.destroy()
            self.dialogs.pop(number, None)
            return answer

        def ask_question(self, number, question, options, many, n, total, secret=False,
                         other=True, heard=None):
            """A question of the agent's with choices, in a dialog: the
            chosen label (labels with commas when many), the answer typed,
            or None when it was not answered. options: (label,
            description); other: an answer of one's own can be typed;
            heard: the question as it is said when the dialog opens behind
            another program (question itself when None)."""
            d = self.message_dialog(
                f"{N} has a question" + (f" ({n} of {total})" if total > 1 else ""), question)
            typed_only = not options and not other
            d.format_secondary_text(
                "Type your answer in the box below. Enter answers." if typed_only else
                ("Check every one that fits" if many else "Choose one with the arrow keys")
                + (", or type your own answer in the box below" if other else "")
                + ". Enter answers.")
            area = d.get_message_area()
            choices, first = [], None
            for label, description in options:
                text = label + (": " + description if description else "")
                if many:
                    b = Gtk.CheckButton.new_with_label(text)
                else:
                    b = Gtk.RadioButton.new_with_label_from_widget(first, text)
                    first = first or b
                b.get_child().set_line_wrap(True)
                area.pack_start(b, False, False, 0)
                choices.append((label, b))
            own = Gtk.Entry()
            own.set_activates_default(True)
            own.set_visibility(not secret)
            own.get_accessible().set_name("Your own answer")
            if other or typed_only:
                area.pack_start(self.labelled(
                    "Your _answer:" if typed_only
                    else "Your _own answer (leave empty to use a choice):", own), False, False, 0)
                area.pack_start(own, False, False, 0)
            d.add_button("_Don't answer", Gtk.ResponseType.CANCEL)
            d.add_button("_Answer", Gtk.ResponseType.OK)
            d.set_default_response(Gtk.ResponseType.OK)
            self.guard(d)
            self.dialogs[number] = d
            d.show_all()
            (choices[0][1] if choices else own).grab_focus()
            self.attention(d, f"{N} has a question. "
                           + (question if heard is None else heard))
            got = None
            while True:
                answer = d.run()
                if answer != Gtk.ResponseType.OK:
                    break
                typed = own.get_text().strip()
                picked = [label for label, b in choices if b.get_active()]
                if many:
                    got = ", ".join(picked + ([typed] if typed else []))
                else:
                    got = typed or (picked[0] if picked else "")
                if got:
                    break
                got = None
                self.announce("Choose an answer, or type one.")
            d.destroy()
            self.dialogs.pop(number, None)
            return got

        # ----- suggested follow-ups -----
        def fetch_suggestions(self, turn, prompt, reply):
            found = agent.suggest(prompt, reply, self.suggesting)
            post(self.show_suggestions, turn, found)

        def show_suggestions(self, turn, found):
            # Too late (another message was sent meanwhile), or none.
            if turn != self.suggest_turn or self.busy or not found or self.closed:
                return
            for n, b in enumerate(self.suggest_buttons):
                if n < len(found):
                    b.text = found[n]
                    b.set_label(f"_{n + 1} " + found[n].replace("_", "__"))
                    b.get_child().set_xalign(0)
                    b.get_child().set_line_wrap(True)
                    b.show()
                else:
                    b.hide()
            self.suggest_box.show()

        def clear_suggestions(self):
            self.suggest_turn += 1      # an answer still on its way is dropped
            proc, self.suggesting[0] = self.suggesting[0], None
            if proc is not None and hasattr(proc, "poll") and proc.poll() is None:
                reap(proc, 0)
            elif proc is not None and callable(proc):
                proc()      # a request of the backend's own: this cancels it
            # The keyboard must not be left on a button that goes away.
            if any(b.is_focus() for b in self.suggest_buttons):
                self.box.grab_focus()
            self.suggest_box.hide()

        def on_suggestion(self, button, n):
            self.send(button.text)

        def on_suggest_toggled(self, check):
            self.settings["suggest"] = check.get_active()
            self.save()
            if not check.get_active():
                self.clear_suggestions()

        # ----- signing in -----
        def check_sign_in(self):
            state = agent.sign_in_state()
            post(self.sign_in_known, state)

        def sign_in_known(self, state):
            before, self.signed_in = self.signed_in, state
            if state is False and before is not False:
                self.not_signed_in()
            elif state and before is False:
                if self.sign_in_button.is_focus():
                    self.box.grab_focus()
                self.sign_in_button.hide()
                self.note(f"{P} is signed in. Type a message and press Enter.")
                self.begin(self.session)

        def not_signed_in(self):
            self.signed_in = False
            self.sign_in_button.show()
            self.note(agent.not_signed_in_words)

        def sign_in(self):
            if agent.sign_in(self) and not self.polling:
                self.polling, self.polls = True, 0
                GLib.timeout_add_seconds(4, self.sign_in_poll)

        def sign_in_poll(self):
            # Looked at again every few seconds until it is signed in, the
            # window closes, or ten minutes have gone by.
            self.polls += 1
            if self.closed or self.signed_in or self.polls > 150:
                self.polling = False
                return False
            threading.Thread(target=self.check_sign_in, daemon=True).start()
            return True

        # ----- the buttons -----
        def new_conversation(self):
            if self.busy and not self.confirm(f"{N} is still working. Stop it and start a "
                                              "new conversation?"):
                return
            self.session = None
            self.clear_conversation()
            if self.begin():
                self.note(f"New conversation, in {short_path(self.folder)}. The one before "
                          "is kept: Resume lists it.")
            self.box.grab_focus()

        def clear_conversation(self):
            self.end()
            self.loading = False
            for mark in self.entries:
                self.buf.delete_mark(mark)
            self.entries = []
            self.buf.set_text("")
            self.unread = None
            self.last_reply = self.last_prompt = ""

        def resume(self):
            if self.busy and not self.confirm(f"{N} is still working. Stop it and go to "
                                              "another conversation?"):
                return
            self.backend.list_conversations(self.resume_from)

        def resume_from(self, sessions):
            """The earlier conversations (dicts with id, time, folder and
            title), to choose one from."""
            sessions = [s for s in sessions if s["id"] != self.session]
            if not sessions:
                self.tell("There are no earlier conversations yet.")
                return
            labels = []
            for s in sessions:
                where = ("" if s["folder"] in (None, self.folder)
                         else f", in {short_path(s['folder'])}")
                labels.append((s["id"], f"{when_words(s['time'])}{where}: {s['title']}"))
            got = self.choose("Resume a conversation", labels, ok="_Resume")
            if not got:
                return
            chosen = next(s for s in sessions if s["id"] == got)
            self.carry_on(chosen)

        def carry_on(self, chosen):
            """Goes to an earlier conversation: what was said in it is
            fetched, and the agent is started to carry on with it."""
            if chosen["folder"] and os.path.isdir(chosen["folder"]):
                self.folder = chosen["folder"]
                self.save()
                self.relabel()
            self.session = chosen["id"]
            self.clear_conversation()
            self.loading = True
            self.note("Getting the earlier conversation.", speak=False)
            self.backend.conversation_text(
                chosen, lambda said: self.resumed(chosen["id"], said))

        def resumed(self, session, said):
            if session != self.session or self.closed:
                return
            self.loading = False
            self.clear_conversation()
            for who, text in said:
                if who == "you":
                    self.entry("You: " + text + "\n")
                else:
                    self.entry(f"{N}: " + plain(text) + "\n")
                    self.last_reply = text
            if self.begin(session):
                self.note(f"This conversation is resumed, in {short_path(self.folder)}. "
                          + ("What was said before is above. " if said else "")
                          + "Type a message to carry on.")
            self.box.grab_focus()

        def pick_history(self):
            if not self.history:
                self.tell("You have not sent a message yet.")
                return
            rows = [(i, one_line(p, 200)) for i, p in reversed(list(enumerate(self.history)))]
            got = self.choose("Messages you sent, newest first", rows, ok="_Put in the message box")
            if got is not None:
                self.hist_at = None
                self.fill_box(self.history[got])
                self.box.grab_focus()

        def choose_model(self):
            got = self.choose("Model", self.models, self.settings["model"])
            if got is None or got == self.settings["model"]:
                return
            self.change("model", got)

        def choose_mode(self):
            got = self.choose(agent.mode_title, lines_of(agent.modes), self.mode_now)
            if got is None:
                return
            if got == self.mode_now:
                # The agent is in it already (it switched by itself, for
                # this conversation). Chosen here, it is kept for next time.
                if got != self.settings["mode"]:
                    self.settings["mode"] = got
                    self.save()
                    self.announce(agent.changed_words(self, "mode"))
                return
            if not agent.mode_allowed(self, got):
                return
            self.change("mode", got)

        def change(self, kind, value):
            """The model, the permission mode or another of the agent's
            settings: the agent is told now, in the middle of the
            conversation, and it is kept for next time when the agent took
            it. The backend answers "asked" (the answer comes to
            changed()), "done" (taken now), or None (not running: it is
            used when it starts)."""
            how = self.backend.change(kind, value)
            if how == "asked":
                return
            if how == "done":
                self.changed(kind, value, True)
                return
            self.settings[kind] = value
            if kind == "mode":
                self.mode_now = value
            self.save()
            self.relabel()

        # ----- Permissions (Control+Shift+U) -----
        def reload_agent(self):
            """The agent started again, carrying on the conversation, so
            changed rules and folders count. While it works, that waits
            for it to finish (turn_done)."""
            if self.busy or self.queued:
                self.reload_waiting = True
                return False
            self.reload_waiting = False
            if self.backend.running():
                self.begin(self.session)
            return False

        def permissions_dialog(self):
            rules = agent.permissions
            while True:
                try:
                    folders, found = rules.folders(self), rules.rules()
                except RulesError as e:
                    self.note(str(e))
                    return
                words = dict(rules.kinds)
                rows = [(("folder", d), f"Folder {N} may also work in: {short_path(d)}")
                        for d in folders]
                rows += [(("rule", kind, rule), f"{words.get(kind, kind)}: {rules.show(rule)}")
                         for kind, rule in found]
                rows.append((("add-folder",), f"Add a folder {N} may work in..."))
                if rules.change_rule(os.path.expanduser("~"), True):
                    rows.append((("add-change",),
                                 f"Let {N} change a file or folder without asking..."))
                rows.append((("add-command", rules.allow_kind),
                             f"Let {N} run a command without asking..."))
                rows.append((("add-command", rules.deny_kind), f"Never let {N} run a command..."))
                if rules.own_example:
                    rows.append((("add-own",), "Type a rule yourself..."))
                got = self.choose("Permissions. Enter on a folder or a rule removes it", rows,
                                  ok="_Choose")
                if not got:
                    return
                try:
                    done = self.permission_step(rules, got, folders)
                except (RulesError, OSError) as e:
                    self.note(str(e) if isinstance(e, RulesError)
                              else f"The change could not be saved: {e.strerror or e}.")
                    continue
                if done:
                    self.note(done + (f" It counts once {N} has finished." if self.busy
                                      else ""))
                    self.backend.permissions_changed()

        def permission_step(self, rules, got, folders):
            """One line of the Permissions list chosen. Returns what was
            done, in words, or None when nothing was."""
            if got[0] == "folder":
                if not self.confirm(f"Remove {short_path(got[1])} from the folders {N} may "
                                    "work in?"):
                    return None
                rules.set_folders(self, [d for d in folders if d != got[1]])
                return f"Removed the folder {short_path(got[1])}."
            if got[0] == "rule":
                text = f"{dict(rules.kinds).get(got[1], got[1])}: {rules.show(got[2])}"
                if not self.confirm(f"Remove this rule? {text}"):
                    return None
                rules.remove(got[1], got[2])
                return f"Removed the rule. {text}."
            if got[0] == "add-folder":
                path = self.pick_path(f"A folder {N} may work in too", True, "_Add this folder")
                if not path or path in folders or path == self.folder:
                    return None
                rules.set_folders(self, folders + [path])
                return f"{N} may work in {short_path(path)} too."
            if got[0] == "add-change":
                which = self.choose(f"What may {N} change without asking?",
                                    [("folder", "A folder, and everything in it"),
                                     ("file", "One file")])
                if not which:
                    return None
                path = self.pick_path(f"What {N} may change without asking",
                                      which == "folder", "_Choose")
                if not path:
                    return None
                rule = rules.change_rule(path, which == "folder")
                rules.add(rules.allow_kind, rule)
                return f"Added: {dict(rules.kinds)[rules.allow_kind]}: {rules.show(rule)}."
            if got[0] == "add-command":
                kind = got[1]
                allow = kind == rules.allow_kind
                command = self.ask_text(
                    "A command " + (f"{N} may run without asking" if allow
                                    else f"{N} may never run"),
                    "_Command:", note="The start of the command, for example npm test. "
                    "Every command that starts with it counts.")
                if command is None:
                    return None
                rule = rules.command_rule(command)
                if not rule:
                    self.note("That is not a command that can be made a rule.")
                    return None
                rules.add(kind, rule)
                return f"Added: {dict(rules.kinds)[kind]}: {rules.show(rule)}."
            if got[0] == "add-own":
                rule = self.ask_text("Type a rule yourself", "_Rule:", note=rules.own_example)
                rule = (rule or "").strip()
                if not rule:
                    return None
                kind = self.choose(f"The rule {rule}", [(k, w) for k, w in rules.kinds])
                if not kind:
                    return None
                rules.add(kind, rule)
                return f"Added: {dict(rules.kinds)[kind]}: {rules.show(rule)}."
            return None

        def pick_path(self, title, folder, ok):
            d = Gtk.FileChooserDialog(
                title=title, transient_for=self,
                action=Gtk.FileChooserAction.SELECT_FOLDER if folder
                else Gtk.FileChooserAction.OPEN)
            d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            d.add_button(ok, Gtk.ResponseType.OK)
            d.set_current_folder(os.path.expanduser("~"))
            path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            return path

        def choose_folder(self):
            d = Gtk.FileChooserDialog(title=f"The folder {N} works in", transient_for=self,
                                      action=Gtk.FileChooserAction.SELECT_FOLDER)
            d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            d.add_button("_Use this folder", Gtk.ResponseType.OK)
            d.set_current_folder(self.folder)
            got = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            if not got or got == self.folder or not os.path.isdir(got):
                return
            if (self.busy or len(self.entries) > 1) and not self.confirm(
                    f"Work in {short_path(got)}? This starts a new conversation there. "
                    "The one you are in is kept: Resume lists it."):
                return
            self.folder = got
            self.save()
            self.relabel()
            self.session = None
            self.clear_conversation()
            if self.begin():
                self.note(f"New conversation, in {short_path(self.folder)}.")
            self.box.grab_focus()

        def choose_speak(self):
            got = self.choose("Read aloud", lines_of(SPEAK), self.speaking())
            if got is None:
                return
            self.settings["speak"] = got
            self.save()
            self.relabel()
            self.announce("Read aloud: " + names(SPEAK)[got])

        def pick_command(self):
            rows = self.backend.command_rows()
            got = self.choose(agent.commands_title, rows, ok=agent.commands_ok)
            if got:
                self.backend.command_chosen(got)

        def put_command(self, text, words):
            """A command put in the message box, to add to and send."""
            self.hist_at = None
            self.fill_box(text)
            self.box.grab_focus()
            self.announce(words)

        def copy_reply(self):
            if not self.last_reply:
                self.announce("There is no reply yet.")
                return
            self.copy(self.last_reply)

        def copy(self, text, said="Copied."):
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(text, -1)
            clipboard.store()       # so it is still there when this window is closed
            self.announce(said)

        def save_conversation(self):
            text = self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), False)
            if not self.entries:
                self.announce("The conversation is empty.")
                return
            self.save_text(text, "Save the conversation",
                           f"{N} conversation {datetime.datetime.now():%Y-%m-%d %H-%M}.txt",
                           "The conversation")

        def save_text(self, text, title, name, what):
            d = Gtk.FileChooserDialog(title=title, transient_for=self,
                                      action=Gtk.FileChooserAction.SAVE)
            d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            d.add_button("_Save", Gtk.ResponseType.OK)
            d.set_do_overwrite_confirmation(True)
            documents = os.path.expanduser("~/Documents")
            d.set_current_folder(documents if os.path.isdir(documents) else os.path.expanduser("~"))
            d.set_current_name(name)
            path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            if not path:
                return
            try:
                with open(path, "w") as f:
                    f.write(text if text.endswith("\n") else text + "\n")
            except OSError as e:
                self.tell(f"{what} could not be saved: {e.strerror or e}.")
                return
            self.announce(f"Saved as {os.path.basename(path)}.")

        def help(self):
            self.show_text(f"{TITLE} help", help_text(agent), "Help")

        def show_text(self, title, text, name, buttons=()):
            """A long text to read with the arrow keys, in a dialog of its
            own. buttons: (label, action) beside Close."""
            d = Gtk.Dialog(title=title, transient_for=self, modal=True)
            for n, (label, _action) in enumerate(buttons):
                d.add_button(label, 100 + n)
            d.add_button("_Close", Gtk.ResponseType.CLOSE)
            d.set_default_size(640, 560)
            view = Gtk.TextView()
            view.set_editable(False)
            view.set_cursor_visible(True)
            view.set_accepts_tab(False)
            view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            view.set_left_margin(8)
            view.set_right_margin(8)
            view.get_buffer().set_text(text)
            view.get_buffer().place_cursor(view.get_buffer().get_start_iter())
            view.get_accessible().set_name(name)
            sw = Gtk.ScrolledWindow()
            sw.add(view)
            d.get_content_area().pack_start(sw, True, True, 0)
            d.show_all()
            view.grab_focus()
            while True:
                answer = d.run()
                if answer >= 100 and answer - 100 < len(buttons):
                    buttons[answer - 100][1]()
                    continue
                break
            d.destroy()

        # ----- small dialogs -----
        def message_dialog(self, title, text):
            """A dialog that a screen reader reads out when it opens: its
            name, then its words. (Of the kind "other": for the other
            kinds GTK gives the dialog the name "Question" or
            "Information" whatever its title is.)"""
            d = Gtk.MessageDialog(transient_for=self, modal=True,
                                  message_type=Gtk.MessageType.OTHER,
                                  buttons=Gtk.ButtonsType.NONE, text=text)
            d.set_title(title)
            d.get_accessible().set_name(title)
            # A long word (a path, a web address) is broken where the line
            # ends. Left whole, it made the dialog wider than the screen.
            for label in d.get_message_area().get_children():
                if isinstance(label, Gtk.Label):
                    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            return d

        def confirm(self, text):
            d = Gtk.MessageDialog(transient_for=self, modal=True,
                                  message_type=Gtk.MessageType.QUESTION,
                                  buttons=Gtk.ButtonsType.YES_NO, text=text)
            answer = d.run()
            d.destroy()
            return answer == Gtk.ResponseType.YES

        def tell(self, text):
            d = Gtk.MessageDialog(transient_for=self, modal=True,
                                  message_type=Gtk.MessageType.INFO,
                                  buttons=Gtk.ButtonsType.OK, text=text)
            d.run()
            d.destroy()

        def ask_text(self, title, label, text="", note=None):
            d = Gtk.Dialog(title=title, transient_for=self, modal=True)
            d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            d.add_button("_OK", Gtk.ResponseType.OK)
            d.set_default_response(Gtk.ResponseType.OK)
            area = d.get_content_area()
            area.set_border_width(8)
            entry = Gtk.Entry()
            entry.set_activates_default(True)
            entry.set_width_chars(50)
            entry.set_text(text)
            entry.get_accessible().set_name(label.replace("_", ""))
            if note:
                # Read with the field: its description, and shown above it.
                entry.get_accessible().set_description(note)
                words = Gtk.Label(label=note, xalign=0)
                words.set_line_wrap(True)
                words.set_max_width_chars(60)
                area.pack_start(words, False, False, 4)
            area.pack_start(self.labelled(label, entry), False, False, 0)
            area.pack_start(entry, False, False, 4)
            d.show_all()
            entry.grab_focus()
            got = entry.get_text() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            return got

        def choose(self, title, options, current=None, ok="_Choose"):
            """A list to pick one line from. A letter goes to the next
            line that starts with it. Returns the line's key, or None."""
            d = Gtk.Dialog(title=title, transient_for=self, modal=True)
            d.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            d.add_button(ok, Gtk.ResponseType.OK)
            d.set_default_size(620, 420)
            lb = Gtk.ListBox()
            lb.set_selection_mode(Gtk.SelectionMode.BROWSE)
            lb.get_accessible().set_name(title)
            for key, text in options:
                row = Gtk.ListBoxRow()
                row.key, row.text = key, text
                label = Gtk.Label(label=text, xalign=0)
                label.set_line_wrap(True)
                label.set_margin_start(6)
                row.add(label)
                row.get_accessible().set_name(text)
                lb.add(row)
            sw = Gtk.ScrolledWindow()
            sw.add(lb)
            d.get_content_area().pack_start(sw, True, True, 0)
            lb.connect("row-activated", lambda *_: d.response(Gtk.ResponseType.OK))

            def on_key(widget, event):
                # Only letters, digits and signs: Escape, Enter and the
                # like are keys with a "letter" of their own too, and must
                # go on to close or answer the dialog.
                letter = chr(Gdk.keyval_to_unicode(event.keyval) or 0).lower()
                if mods(event) or not letter.isprintable() or letter.isspace():
                    return False
                rows = lb.get_children()
                now = lb.get_selected_row()
                start = rows.index(now) + 1 if now in rows else 0
                for row in rows[start:] + rows[:start]:
                    if row.text.lower().startswith(letter):
                        lb.select_row(row)
                        row.grab_focus()
                        return True
                return False
            lb.connect("key-press-event", on_key)
            d.show_all()
            rows = lb.get_children()
            first = next((r for r in rows if r.key == current), rows[0] if rows else None)
            if first is not None:
                lb.select_row(first)
                first.grab_focus()
            got = None
            if d.run() == Gtk.ResponseType.OK and lb.get_selected_row() is not None:
                got = lb.get_selected_row().key
            d.destroy()
            return got

        # ----- keys for the whole window -----
        def on_key(self, widget, event):
            name = Gdk.keyval_name(event.keyval) or ""
            self.only_control = name in ("Control_L", "Control_R")
            if (agent.permissions is not None and name in ("u", "U")
                    and mods(event) == Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                self.permissions_dialog()
                return True
            if mods(event):
                return bool(agent.window_key(self, name, mods(event)))
            if name == "F6":
                (self.out if self.box.is_focus() else self.box).grab_focus()
                return True
            if name == "F1":
                self.help()
                return True
            if name == "F2":
                self.say_status()
                return True
            if name == "Escape" and self.busy:
                self.stop()
                return True
            return False

        def on_key_release(self, widget, event):
            # Control by itself stops the screen reader's own speech. What
            # Speech Dispatcher is saying for this window (when there was
            # no screen reader to hand it to) is stopped the same way.
            name = Gdk.keyval_name(event.keyval) or ""
            if name in ("Control_L", "Control_R") and self.only_control and self.spd_used:
                spd = shutil.which("spd-say")
                if spd:
                    subprocess.Popen([spd, "-C"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            return False

        def say_status(self):
            if self.busy:
                seconds = int(time.monotonic() - self.started)
                long = (f"{seconds} seconds" if seconds < 120
                        else f"{seconds // 60} minutes")
                n = len(self.queued)
                self.announce(f"{N} is working, for {long} now."
                              + (f" Most recently, {N} is {self.doing}." if self.doing else "")
                              + "".join(f" {self.test_progress(t)}" for t in self.tests.values())
                              + agent.working_extra(self)
                              + ("" if not n else " 1 message is queued." if n == 1
                                 else f" {n} messages are queued."))
            else:
                self.announce(f"{self.status_text} Model: {self.model_name()}. "
                              + agent.status_extra(self)
                              + f"Folder: {short_path(self.folder)}.")

        def on_close(self, *_):
            if self.busy and not self.confirm(f"{N} is still working. Close the window and "
                                              "stop it?"):
                return True
            self.closed = True
            self.end()
            Gtk.main_quit()
            return False

    # For the backends: GTK, as the window has it.
    Window.Gtk, Window.Gdk, Window.GLib = Gtk, Gdk, GLib
    Window()
    # Asked to end (logging out, or "kill"): close down in order, so that
    # the agent is not left running behind.
    try:
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix
        on_signal = GLibUnix.signal_add
    except (ImportError, ValueError):
        on_signal = GLib.unix_signal_add        # its name in older GLib

    def told_to_end():
        # Not Gtk.main_quit: with a dialog open, that waits for the dialog
        # to be answered. Everything worth keeping is saved as it changes.
        end_all()
        os._exit(0)
    for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        on_signal(GLib.PRIORITY_HIGH, number, told_to_end)
    try:
        Gtk.main()
    finally:
        end_all()

