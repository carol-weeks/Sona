"""Native GTK dialogs support Linda and Orca through the desktop accessibility bus."""

import json
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk


def conversation(data, compose=False):
    window = Gtk.Window(title="Message Codex" if compose else "Codex conversation")
    window.set_default_size(760, 520)
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, margin=12)
    window.add(outer)
    if not compose:
        lines = Gtk.ListStore(str)
        for entry in data.get("history", []):
            for index, line in enumerate(entry["text"].splitlines()):
                lines.append([f'{entry["label"]}. {line}' if index == 0 else line or "Blank line"])
        if not len(lines):
            lines.append(["No conversation messages yet."])
        table = Gtk.TreeView(model=lines, headers_visible=False)
        table.get_accessible().set_name("Conversation. Up and Down read one line at a time.")
        table.append_column(Gtk.TreeViewColumn("Conversation", Gtk.CellRendererText(), text=0))
        scroller = Gtk.ScrolledWindow()
        scroller.add(table)
        outer.pack_start(scroller, True, True, 0)
    label = Gtk.Label(label="_Message", use_underline=True, xalign=0)
    outer.pack_start(label, False, False, 0)
    prompt = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
    prompt.get_accessible().set_name("Message to Codex")
    prompt.get_buffer().set_text(data.get("draft", {}).get("prompt", ""))
    prompt_scroll = Gtk.ScrolledWindow()
    prompt_scroll.set_min_content_height(78)
    prompt_scroll.add(prompt)
    label.set_mnemonic_widget(prompt)
    outer.pack_start(prompt_scroll, False, True, 0)
    send = Gtk.Button.new_with_mnemonic("_Send")
    send.set_halign(Gtk.Align.START)
    outer.pack_start(send, False, False, 0)
    result = {}

    def submit(*_):
        buffer = prompt.get_buffer()
        text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True).strip()
        if text:
            result["prompt"] = text
            window.destroy()
        else:
            prompt.grab_focus()

    def escape(_, event):
        if event.keyval == Gdk.KEY_Escape:
            window.destroy()
            return True
        return False

    send.connect("clicked", submit)
    window.connect("key-press-event", escape)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    if compose:
        prompt.grab_focus()
    else:
        table.grab_focus()
        table.set_cursor(Gtk.TreePath.new_from_indices([0]))
    Gtk.main()
    return result


def choose_model(data):
    dialog = Gtk.Dialog(title="Select the model", modal=True)
    dialog.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Select", Gtk.ResponseType.OK)
    picker = Gtk.ComboBoxText()
    picker.get_accessible().set_name("Codex model")
    for model in data["models"]:
        picker.append(model["model"], model.get("displayName") or model["model"])
    picker.set_active(0)
    dialog.get_content_area().add(picker)
    dialog.show_all()
    picker.grab_focus()
    response = dialog.run()
    model = picker.get_active_id()
    dialog.destroy()
    return {"model": model} if response == Gtk.ResponseType.OK and model else {}


def choose_files(data):
    picker = Gtk.FileChooserDialog(title="Choose files for Codex", action=Gtk.FileChooserAction.OPEN)
    picker.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Continue", Gtk.ResponseType.OK)
    picker.set_select_multiple(True)
    picker.set_local_only(True)
    draft = data.get("draft", {})
    for path in draft.get("files", []):
        picker.select_filename(path)
    files = picker.get_filenames() if picker.run() == Gtk.ResponseType.OK else []
    picker.destroy()
    if not files:
        return {}
    dialog = Gtk.Dialog(title="Send selected files to Codex", modal=True)
    dialog.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Send", Gtk.ResponseType.OK)
    body = dialog.get_content_area()
    body.set_spacing(8)
    body.set_border_width(12)
    selected = Gtk.Label(label="Selected files\n" + "\n".join(files), xalign=0, wrap=True, selectable=True)
    body.add(selected)
    label = Gtk.Label(label="_Message", use_underline=True, xalign=0)
    body.add(label)
    entry = Gtk.Entry()
    entry.get_accessible().set_name("Message about the selected files")
    entry.set_text(draft.get("prompt", ""))
    entry.set_activates_default(True)
    label.set_mnemonic_widget(entry)
    body.add(entry)
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog.show_all()
    entry.grab_focus()
    response = dialog.run()
    text = entry.get_text().strip()
    dialog.destroy()
    if response == Gtk.ResponseType.OK:
        return {"files": files, "prompt": text or "Please inspect the selected files."}
    return {}


if __name__ == "__main__":
    if not Gtk.init_check()[0]:
        sys.exit("Sona desktop display is unavailable.")
    data = json.load(sys.stdin)
    kind = sys.argv[1]
    if kind in {"conversation", "compose"}:
        result = conversation(data, compose=kind == "compose")
    else:
        result = choose_model(data) if kind == "model" else choose_files(data)
    if result:
        print(json.dumps(result))
