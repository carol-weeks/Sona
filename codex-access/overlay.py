"""Accessible controls for the native Codex session."""

from bisect import bisect_right
import json
import os
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GLib, Gtk


class Overlay:
    def __init__(self):
        self.window = Gtk.Window(title="Codex accessibility")
        self.window.set_default_size(760, 540)
        self.window.connect("destroy", Gtk.main_quit)
        self.window.connect("key-press-event", self.keys)
        self.window.connect("set-focus", self.focus_changed)
        self.window.connect("notify::is-active", lambda *_: self.focus_changed())
        self.reading = False
        self.reading_idle = 0
        self.transcript_place = None
        self.document_text = ""
        self.document_sections = []
        self.document_starts = []
        self.files = []
        self.rows = {}
        self.prompt = Gtk.TextView(accepts_tab=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.prompt.get_accessible().set_name("Prompt")
        self.prompt.connect("key-press-event", self.space)
        self.heading = self.button("Conversation", lambda: self.navigate(1))
        self.heading.get_accessible().set_role(Atk.Role.HEADING)
        self.transcript = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.transcript.pack_start(self.heading, False, False, 0)
        self.empty = Gtk.Label(label="No conversation messages yet.", xalign=0)
        self.empty.set_no_show_all(True)
        self.transcript.pack_start(self.empty, False, False, 0)
        self.empty.show()
        self.transcript_scroll = self.scroll(self.transcript, 130)
        self.transcript.set_focus_vadjustment(self.transcript_scroll.get_vadjustment())
        self.status = Gtk.Label(label="Opening Codex", xalign=0)
        self.attach = Gtk.Button(label="Add files")
        send = self.button("Send", self.send)
        model = self.button("Choose ChatGPT model", lambda: self.emit("models"))
        access = self.button("Access layers", lambda: self.emit("profiles"))
        self.attach.connect("clicked", self.add_files)
        self.confirm = self.button("Confirmation", self.open_confirmation)
        self.confirm.set_no_show_all(True)
        self.controls = [send, self.prompt, self.attach, self.confirm,
                         model, access, self.button("Menu", self.menu)]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.main_focus = self.prompt
        self.views = Gtk.Stack()
        self.views.add_named(box, "main")
        self.document = Gtk.TextView(editable=False, cursor_visible=True, accepts_tab=False,
                                     wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=12, right_margin=12)
        self.document.get_accessible().set_name("Conversation")
        self.document.get_accessible().set_description(
            "Read with the arrow keys. H and Shift H move by heading. Alt V returns to the main view.")
        self.document.get_buffer().create_tag("heading", weight=700)
        self.views.add_named(self.scroll(self.document, 130), "conversation")
        self.window.add(self.views)
        box.pack_start(self.status, False, False, 0)
        box.pack_start(self.transcript_scroll, True, True, 0)
        box.pack_start(send, False, False, 0)
        box.pack_start(self.scroll(self.prompt, 85), False, False, 0)
        for widget in self.controls[2:]:
            box.pack_start(widget, False, False, 0)
        self.window.show_all()
        self.prompt.grab_focus()
        self.approvals = {}
        self.dialog = None
        self.transcript_thread = None

    @staticmethod
    def scroll(child, height):
        scroll = Gtk.ScrolledWindow(min_content_height=height)
        scroll.add(child)
        return scroll

    @staticmethod
    def button(label, action):
        button = Gtk.Button(label=label)
        button.connect("clicked", lambda *_: action())
        return button

    @staticmethod
    def emit(action, **values):
        print(json.dumps({"action": action, **values}), flush=True)

    def space(self, _, event):
        modifiers = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
        if event.keyval == Gdk.KEY_space and not event.state & modifiers:
            self.emit("space")
        return False

    def send(self):
        buffer = self.prompt.get_buffer()
        text = buffer.get_text(*buffer.get_bounds(), True).strip()
        if text or self.files:
            self.emit("send", text=text, files=self.files)

    def add_files(self, *_):
        picker = Gtk.FileChooserDialog(title="Add files", transient_for=self.window,
                                       action=Gtk.FileChooserAction.OPEN)
        picker.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Add", Gtk.ResponseType.OK)
        picker.set_select_multiple(True)
        picker.set_local_only(True)
        for path in self.files:
            picker.select_filename(path)
        if picker.run() == Gtk.ResponseType.OK:
            self.files = picker.get_filenames()
            self.attach.set_label(f"Add files ({len(self.files)} selected)")
        picker.destroy()

    def focus_changed(self, *_):
        if not self.reading_idle:
            self.reading_idle = GLib.idle_add(self.report_focus)

    def report_focus(self):
        self.reading_idle = 0
        focus = self.window.get_focus()
        for key, row in self.rows.items():
            if focus in row[:2]:
                self.transcript_place = key
                break
        reading = self.window.is_active() and (
            focus in (self.heading, self.document)
            or any(focus in row[:2] for row in self.rows.values()))
        if reading != self.reading:
            self.reading = reading
            self.emit("transcript_focus", reading=reading)
        return False

    def toggle_conversation(self):
        if self.views.get_visible_child_name() == "conversation":
            self.views.set_visible_child_name("main")
            target = self.main_focus
            (target if target.get_visible() else self.prompt).grab_focus()
        else:
            self.main_focus = self.window.get_focus() or self.prompt
            self.views.set_visible_child_name("conversation")
            self.document.grab_focus()

    def document_offset(self):
        buffer = self.document.get_buffer()
        return buffer.get_iter_at_mark(buffer.get_insert()).get_offset()

    def move_document_cursor(self, offset):
        buffer = self.document.get_buffer()
        buffer.place_cursor(buffer.get_iter_at_offset(offset))
        self.document.scroll_mark_onscreen(buffer.get_insert())

    def update_document(self, entries):
        parts = []
        sections = []
        offset = 0
        for key, label, text, approval in entries:
            body = offset + len(label) + 1
            sections.append((key, offset, body, text, approval))
            part = f"{label}\n{text}\n\n"
            parts.append(part)
            offset += len(part)
        content = "".join(parts) or self.empty.get_text()
        if content != self.document_text:
            old = self.document_text
            prefix = len(os.path.commonprefix((old, content)))
            previous = self.document_offset()
            current = bisect_right(self.document_starts, previous) - 1
            target = 0
            if current >= 0:
                old_key, old_start, _, _, _ = self.document_sections[current]
                index = next((i for i, section in enumerate(sections) if section[0] == old_key), None)
                if index is None and sections:
                    index = min(current, len(sections) - 1)
                if index is not None:
                    _, start, body, text, _ = sections[index]
                    target = min(start + previous - old_start, body + len(text))
            buffer = self.document.get_buffer()
            buffer.delete(buffer.get_iter_at_offset(prefix), buffer.get_end_iter())
            buffer.insert(buffer.get_end_iter(), content[prefix:])
            for _, start, body, _, _ in sections:
                if body > prefix:
                    buffer.apply_tag_by_name("heading", buffer.get_iter_at_offset(start),
                                             buffer.get_iter_at_offset(body - 1))
                    buffer.remove_tag_by_name("heading", buffer.get_iter_at_offset(body - 1),
                                              buffer.get_iter_at_offset(body))
            if self.document_offset() != target:
                self.move_document_cursor(target)
            self.document_text = content
        self.document_sections = sections
        self.document_starts = [section[1] for section in sections]

    def document_keys(self, key, ctrl, alt, shift):
        if alt or not self.document_sections:
            return False
        cursor = self.document_offset()
        index = bisect_right(self.document_starts, cursor) - 1
        _, start, body, text, approval = self.document_sections[index]
        if key == Gdk.KEY_h and not ctrl:
            if shift and cursor > start:
                target = index
            else:
                target = (index + (-1 if shift else 1)) % len(self.document_sections)
            self.move_document_cursor(self.document_starts[target])
            buffer = self.document.get_buffer()
            _, start, body, _, _ = self.document_sections[target]
            self.emit("read", text=buffer.get_text(buffer.get_iter_at_offset(start),
                                                   buffer.get_iter_at_offset(body - 1), True))
        elif ctrl and key == Gdk.KEY_r:
            self.emit("read", text=text)
        elif not ctrl and key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and cursor < body:
            if approval is not None:
                self.permission(approval)
            else:
                self.move_document_cursor(body)
                self.emit("read", text=text)
        else:
            return False
        return True

    def open_confirmation(self):
        if self.approvals:
            self.permission(next(iter(self.approvals)))

    def focus_row(self, row, read=False):
        heading, body, _ = row
        (body if read else heading).grab_focus()

    def read_row(self, row):
        self.focus_row(row, read=True)
        self.emit("read", text=row[1].get_text())

    def navigate(self, step=0):
        if not self.rows:
            self.heading.grab_focus()
            return
        rows = list(self.rows.values())
        focus = self.window.get_focus()
        current = next((index for index, row in enumerate(rows) if focus in row[:2]), None)
        if current is None and self.transcript_place in self.rows:
            current = list(self.rows).index(self.transcript_place)
        if current is None:
            current = 0 if step >= 0 else len(rows) - 1
        else:
            current = (current + step) % len(rows)
        self.focus_row(rows[current])

    def update_transcript(self, entries):
        focus = self.window.get_focus()
        focused = next((key for key, row in self.rows.items() if focus in row[:2]), None)
        old_index = list(self.rows).index(focused) if focused is not None else None
        is_body = focused is not None and focus == self.rows[focused][1]
        rows = {}
        reordered = list(self.rows) != [entry[0] for entry in entries]
        for position, (key, label, text, approval) in enumerate(entries, start=1):
            if key in self.rows:
                heading, body, _ = self.rows[key]
            else:
                body = Gtk.Label(xalign=0, wrap=True, selectable=True)
                heading = self.button(label, lambda key=key: self.open_row(key))
                heading.get_accessible().set_role(Atk.Role.HEADING)
                heading.get_accessible().add_relationship(Atk.RelationType.CONTROLLER_FOR,
                                                         body.get_accessible())
                self.transcript.pack_start(heading, False, False, 0)
                self.transcript.pack_start(body, False, False, 0)
                heading.show()
                body.show()
            if heading.get_label() != label:
                heading.set_label(label)
            if body.get_text() != text:
                body.set_text(text)
                body.get_accessible().set_name(text)
            if reordered:
                self.transcript.reorder_child(heading, position * 2)
                self.transcript.reorder_child(body, position * 2 + 1)
            rows[key] = heading, body, approval
        for key, (heading, body, _) in self.rows.items():
            if key not in rows:
                heading.destroy()
                body.destroy()
        self.rows = rows
        self.empty.set_visible(not rows)
        if focused is not None and focused not in rows:
            if rows:
                self.focus_row(list(rows.values())[min(old_index, len(rows) - 1)],
                               read=is_body)
            else:
                self.heading.grab_focus()

    def open_row(self, key):
        row = self.rows[key]
        if row[2] is not None:
            self.permission(row[2])
        else:
            self.read_row(row)

    def keys(self, _, event):
        focus = self.window.get_focus()
        key = event.keyval
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(event.state & Gdk.ModifierType.MOD1_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        letter = Gdk.keyval_to_lower(key)
        if ctrl and alt and letter == Gdk.KEY_c:
            self.emit("chats")
        elif ctrl and not alt and shift and letter == Gdk.KEY_o:
            self.emit("new_chat")
        elif ctrl and not alt and shift and letter == Gdk.KEY_m:
            self.emit("models")
        elif ctrl and not alt and letter == Gdk.KEY_w:
            self.emit("close_chat")
        elif ctrl and not alt and letter == Gdk.KEY_slash:
            self.help()
        elif ctrl and not alt and letter == Gdk.KEY_comma:
            self.menu(["Settings"])
        elif ctrl and not alt and (letter == Gdk.KEY_k or shift and letter == Gdk.KEY_p):
            self.menu()
        elif ctrl and not alt and key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and focus == self.prompt:
            self.send()
        elif ctrl and not alt and letter == Gdk.KEY_n:
            self.menu(["File"])
        elif alt and not ctrl and letter == Gdk.KEY_v:
            self.toggle_conversation()
        elif alt and not ctrl and letter == Gdk.KEY_m:
            self.menu()
        elif alt and not ctrl and letter == Gdk.KEY_c:
            self.emit("close_chat")
        elif focus == self.document:
            return self.document_keys(letter, ctrl, alt, shift)
        elif key == Gdk.KEY_Escape:
            self.navigate()
        elif key in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not (ctrl or alt):
            direction = -1 if shift or key == Gdk.KEY_ISO_Left_Tab else 1
            controls = [control for control in self.controls if control.get_visible()]
            start = controls.index(focus) if focus in controls else (-1 if direction > 0 else 0)
            controls[(start + direction) % len(controls)].grab_focus()
        elif letter == Gdk.KEY_h and focus != self.prompt and not (ctrl or alt):
            self.navigate(-1 if shift else 1)
        elif ctrl and not alt and letter == Gdk.KEY_r:
            for row in self.rows.values():
                if focus in row[:2]:
                    self.read_row(row)
                    break
            else:
                return False
        elif key in (Gdk.KEY_Up, Gdk.KEY_Down) and not (ctrl or alt):
            rows = list(self.rows.values())
            for index, row in enumerate(rows):
                if focus == row[0] and key == Gdk.KEY_Down:
                    self.read_row(row)
                    break
                if focus == row[1]:
                    if key == Gdk.KEY_Up:
                        self.focus_row(row)
                    elif index + 1 < len(rows):
                        self.focus_row(rows[index + 1])
                    break
                if focus == row[0] and index > 0:
                    self.read_row(rows[index - 1])
                    break
            else:
                return False
        else:
            return False
        return True

    def picker(self, title, groups, details=None, escape=None):
        if self.dialog:
            return
        dialog = Gtk.Dialog(title=title, transient_for=self.window, modal=True)
        self.dialog = dialog
        area = dialog.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        if details:
            context = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            context.get_accessible().set_name("Request details")
            context.get_buffer().set_text(details)
            area.pack_start(self.scroll(context, 100), True, True, 0)
        else:
            context = None
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scroll = self.scroll(choices, 180)
        choices.set_focus_vadjustment(scroll.get_vadjustment())
        area.pack_start(scroll, True, True, 0)
        dialog.set_default_size(480, 320)
        close = dialog.add_button("_Close", Gtk.ResponseType.CANCEL)
        buttons = []
        selected = None

        def choose(callback):
            nonlocal selected
            selected = callback
            dialog.response(Gtk.ResponseType.OK)

        for name, options in groups:
            if len(groups) > 1:
                label = Gtk.Label(label=name, xalign=0)
                label.get_accessible().set_role(Atk.Role.HEADING)
                choices.pack_start(label, False, False, 0)
            for label, callback in options:
                button = self.button(label, lambda callback=callback: choose(callback))
                buttons.append(button)
                choices.pack_start(button, False, False, 0)
        if not buttons:
            scroll.set_no_show_all(True)

        def keypress(_, event):
            focus = dialog.get_focus()
            key = event.keyval
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            if details and ctrl and Gdk.keyval_to_lower(key) == Gdk.KEY_r:
                context.grab_focus()
                self.emit("read", text=details)
            elif key in (Gdk.KEY_Up, Gdk.KEY_Down) and focus in buttons:
                step = 1 if key == Gdk.KEY_Down else -1
                buttons[(buttons.index(focus) + step) % len(buttons)].grab_focus()
            elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) and focus in buttons:
                focus.clicked()
            elif key == Gdk.KEY_Escape:
                dialog.response(Gtk.ResponseType.CANCEL)
            else:
                return False
            return True

        def response(_, choice):
            self.dialog = None
            dialog.destroy()
            callback = selected if choice == Gtk.ResponseType.OK else escape
            if callback:
                callback()

        dialog.connect("key-press-event", keypress)
        dialog.connect("response", response)
        dialog.show_all()
        (buttons[0] if buttons else context or close).grab_focus()

    def help(self):
        self.picker("Keyboard shortcuts", [("Shortcuts", [])], details=(
            "Tab and Shift Tab cycle through Send, Prompt, Add files, Model, Access layers, and Menu. "
            "Control Enter sends the prompt. Escape moves to the transcript. "
            "Alt V switches between the main view and a read-only conversation. Use arrow keys to read line by line. "
            "H moves to the next heading. Shift H moves to the previous heading. "
            "Down or Enter from a message heading reads its text aloud. Control R repeats the message. "
            "Control N opens File. Control Shift O starts a new chat. "
            "Alt M, Control K or Control Shift P opens the menu. Use Tab or the arrow keys to move and Enter to select. "
            "Control Shift M opens the model picker. "
            "Alt C or Control W closes the current chat. Control Alt C opens all chats. "
            "When input is needed, Tab from Add files to Confirmation and press Space. "
            "Use Up and Down to choose, Enter or Space to submit, and Control R to read details."
        ))

    def menu(self, categories=None):
        groups = {
            "File": [("New chat", lambda: self.emit("new_chat")), ("All chats", lambda: self.emit("chats")),
                     ("Close chat", lambda: self.emit("close_chat"))],
            "Conversation": [("Read conversation", self.toggle_conversation),
                             ("Add files", self.add_files)],
            "Settings": [("Choose ChatGPT model", lambda: self.emit("models")),
                         ("Access layers", lambda: self.emit("profiles"))],
        }
        names = list(groups) if categories is None else categories
        title = names[0] if len(names) == 1 else "Codex menu"
        self.picker(title, [(name, groups[name]) for name in names])

    def permission(self, token):
        request = self.approvals.get(token)
        if not request:
            return
        choices = [(label, lambda choice=choice: self.emit("approval", token=token, choice=choice))
                   for label, choice in request["choices"]]
        self.picker("Codex confirmation", [("Confirmation", choices)], request["text"])

    def update(self, data):
        kind = data["kind"]
        if kind == "snapshot":
            if self.transcript_thread != data["thread"]:
                self.update_transcript([])
                self.transcript_thread = data["thread"]
                self.transcript_place = None
                self.document_sections = []
                self.document_starts = []
                self.move_document_cursor(0)
            self.update_transcript(data["rows"])
            self.update_document(data["rows"])
            self.approvals = data["approvals"]
            if not self.approvals and self.window.get_focus() == self.confirm:
                self.attach.grab_focus()
            self.confirm.set_visible(bool(self.approvals))
            self.status.set_text(data["status"])
        elif kind == "sent":
            buffer = self.prompt.get_buffer()
            if buffer.get_text(*buffer.get_bounds(), True).strip() == data["text"]:
                buffer.set_text("")
            if self.files == data["files"]:
                self.files = []
                self.attach.set_label("Add files")
        elif kind == "choices":
            action = data["action"]
            choices = [(name, lambda value=value: self.emit(action, value=value))
                       for name, value in data["options"]]
            self.picker(data["title"], [(data["title"], choices)])
        elif kind == "error":
            self.status.set_text(data["text"])
        return False


def main():
    if not Gtk.init_check()[0]:
        return 1
    overlay = Overlay()

    def listen():
        for line in sys.stdin:
            GLib.idle_add(overlay.update, json.loads(line))
        GLib.idle_add(overlay.window.destroy)

    threading.Thread(target=listen, daemon=True).start()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
