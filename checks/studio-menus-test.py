#!/usr/bin/env python3
"""checks/studio-menus-test.py: Sona Studio's one list of commands
(sona-studio/sonastudio/commands.py), from which the menu bar, Find a
command (F3), the key list (Shift+F1) and the guide's list of commands
are all made.

    python3 checks/studio-menus-test.py SONA

No window: Python only. Part of the programs check. It checks that
    - every command has a menu, a line and a kind, and an id of its own;
    - no two commands have the same key in the same place, and no access
      key (Alt and a letter) is on two things (a menu and a part);
    - every key is one GTK can show in a menu, but for the few written as
      a range;
    - every key the key list names (the window's docstring, "In Song",
      "Anywhere" and the keys at its top) is some command's key, and every
      command's key is in the key list;
    - every command has what it does in ui_menus.actions, and nothing is
      there that is not a command;
    - the guide's list of commands is the one made from the list now;
    - Find a command finds by words of a line, a menu or a key;
    - what View hides is kept and read back, and a damaged file is no harm.
"""

import ast
import os
import re
import sys
import tempfile

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


SONA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
STUDIO = os.path.join(SONA, "sona-studio")
sys.path.insert(0, STUDIO)
from sonastudio import commands  # noqa: E402

C = commands.COMMANDS
ALL = commands.everything()

# ----- the list itself -----
ids = [c.id for c in ALL]
check(len(ids) == len(set(ids)), f"every command has an id of its own ({len(ids)} commands)")
menus = [m for m, _ in commands.MENUS]
check(menus == ["File", "Edit", "Clip", "Song", "Track", "Mix", "Tools", "View", "Help"],
      f"the menus, in order: {menus}")
check(all(c.menu in menus for c in ALL), "every command is in one of the menus")
check(all(c.label and c.label[0].isupper() for c in ALL), "every command has a line, beginning with a capital")
check(all(c.kind in ("do", "check", "choose") for c in ALL), "every command is a do, a check or a choose")
check(all(c.where in ("", "Song", "Loops") for c in ALL), "every command works anywhere, in Song or in Loops")
check(all(commands.in_menu(m) for m in menus), "no menu is empty")
check(sum(len(commands.in_menu(m)) for m in menus) == len(ALL), "every command is in exactly one menu")
labels = [(c.menu, c.label) for c in ALL]
check(len(labels) == len(set(labels)), "no two lines of a menu say the same")

# ----- keys -----
seen = {}
twice = []
for c in ALL:
    if c.id.startswith("go-"):
        continue        # (the parts' access keys: below)
    for k in c.keys:
        place = (k, c.where)
        if place in seen:
            twice.append(f"{k}{commands.where_words(c)}: {seen[place]} and {c.id}")
        seen[place] = c.id
check(not twice, f"no key is on two commands in the same place: {twice}")

ranges = [k for c in ALL for k in c.keys if commands.accelerator(k) is None]
check(ranges == ["Control+1 to Control+9"], f"every key is one GTK shows in a menu, but the ranges: {ranges}")
check(commands.accelerator("Control+Shift+V") == "<Control><Shift>v", "Control+Shift+V in GTK's words")
check(commands.accelerator("Alt+Shift+Up") == "<Alt><Shift>Up", "Alt+Shift+Up in GTK's words")
check(commands.accelerator("Shift+Comma") == "<Shift>comma", "Shift+Comma in GTK's words")
check(commands.accelerator("Page Down") == "Page_Down", "Page Down in GTK's words")
check(commands.accelerator("[") == "bracketleft", "[ in GTK's words")

# The access keys: the menus' letters and the parts' letters, each on one thing.
menu_letters = [mn[mn.index("_") + 1].lower() for _m, mn in commands.MENUS]
part_letters = [k.split("+")[1].lower() for _p, _n, keys in commands.PARTS for k in keys]
both = sorted(set(menu_letters) & set(part_letters))
check(not both, f"no letter opens a menu and goes to a part: {both}")
check(len(menu_letters) == len(set(menu_letters)), f"each menu has a letter of its own: {menu_letters}")
check(len(part_letters) == len(set(part_letters)), f"each part has letters of its own: {part_letters}")
other_alt = {"left", "right", "down", "comma", "period", "slash"}      # pan, nudge, positions
check(not (set(menu_letters + part_letters) & other_alt), "no access key is a key of Sona Studio with Alt")
# The keys of the desktop and the screen readers with Alt and a letter
# (sona-desktop.nix: Alt+Shift+D is dictation, Alt+F1, Alt+F2, Alt+Tab).
check(all(len(x) == 1 for x in menu_letters + part_letters), "access keys are letters only (Alt+F1, Alt+F2 stay the desktop's)")
for part, _name, keys in commands.PARTS:
    go = commands.BY_ID.get("go-" + part)
    check(go is not None and go.keys == keys, f"View, Go to {part}: its keys are the part's: {go.keys if go else None}")
check({p for p, _n in commands.HIDEABLE} == {"library", "search", "loops", "boxes", "messages", "status"},
      "View can hide Library, Search, the list, the boxes, Messages and the status line (not Song)")

# ----- the key list (the window's docstring) and the commands -----
source = open(os.path.join(STUDIO, "sona-studio"), encoding="utf-8").read()
doc = ast.get_docstring(ast.parse(source))
keys_part = doc.split("Keys:\n", 1)[1]
keys_part = keys_part.split("\nSongs and sound files go", 1)[0]

SKIP_SECTIONS = ("In Library", "Search and filters", "In Loops")
NOT_COMMANDS = {"Tab", "Shift+Tab", "F10", "Alt", "Up", "Down"}      # moving about, the menu bar itself
menu_keys = {f"Alt+{x.upper()}" for x in menu_letters}


def doc_keys(text):
    """The keys of the key list's left column, where a command's keys are."""
    out, section = [], ""
    for line in text.splitlines():
        if re.match(r"^  \S", line):
            section = line.strip()
            continue
        m = re.match(r"^    (\S.*?)(?:\s{2,}|$)", line)
        if not m or section.startswith(SKIP_SECTIONS):
            continue
        column = m.group(1)
        if not re.match(r"^(Control|Shift|Alt|F\d|[A-Z\[\]]\b|Page|Comma|Minus|Space|Delete|Home|Left|Enter|"
                        r"Up|Tab|Menu)", column):
            continue
        for part in re.split(r",\s*|\s+and\s+|\s+or\s+", column):
            part = part.strip()
            if not part or part in ("Alt alone", "or Alt alone"):
                continue
            part = {"Menu key": "Menu"}.get(part, part)
            m2 = re.match(r"^(.*\+)?(\w+)/(\w+)$", part)
            if m2:
                out += [f"{m2[1] or ''}{m2[2]}", f"{m2[1] or ''}{m2[3]}"]
            elif part == "Control+1 to 9":
                out.append("Control+1 to Control+9")
            else:
                out.append(part)
    return out


in_doc = doc_keys(keys_part)
known = {k for c in ALL for k in c.keys}
missing = sorted({k for k in in_doc if k not in known and k not in NOT_COMMANDS and k not in menu_keys})
check(len(in_doc) > 80, f"the key list has its keys ({len(in_doc)} read)")
check(not missing, f"every key of the key list is a command's key: not one: {missing}")
# The other way round: every command's key is in the key list somewhere.
spoken = {"Control+1 to Control+9": "Control+1 to 9", "Control+Right": "Control+Left/Right", "Alt+Shift+Left": "Alt+Left",
          "Alt+Shift+Right": "Alt+Right", "Control+Shift+Z": "Control+Z", "Shift+Q": "Shift+Q"}
absent = sorted({k for c in ALL if c.where != "Loops" for k in c.keys
                 if spoken.get(k, k) not in keys_part})
check(not absent, f"every command's key is in the key list: not there: {absent}")
check(all(c.label.rstrip(".") in commands.key_list() for c in ALL),
      "the key list's part by menu has every command")
check("Edit (Alt+E)" in commands.key_list() and "Song (Alt+N)" in commands.key_list(),
      "the key list says each menu's letter")

# ----- what each command does (ui_menus.actions) -----
tree = ast.parse(open(os.path.join(STUDIO, "sonastudio", "ui_menus.py"), encoding="utf-8").read())
acts = None
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == "actions":
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Dict) \
                    and any(isinstance(t, ast.Name) and t.id == "out" for t in sub.targets):
                acts = {k.value for k in sub.value.keys if isinstance(k, ast.Constant)}
check(acts is not None, "ui_menus.actions has its table")
acts = acts or set()
# Added in loops there: the View lines, the Go to lines, the choices.
acts |= {commands.hide_id(p) for p, _n in commands.HIDEABLE}
acts |= {"go-" + p for p, _n, _k in commands.PARTS}
acts |= {c.id for c in C if c.kind == "choose"}
check(not sorted(set(ids) - acts), f"every command does something: not: {sorted(set(ids) - acts)}")
check(not sorted(acts - set(ids)), f"nothing does something that is not a command: {sorted(acts - set(ids))}")
menus_source = open(os.path.join(STUDIO, "sonastudio", "ui_menus.py"), encoding="utf-8").read()
choices_source = menus_source.split("\ndef choices(", 1)[1].split("\ndef ", 1)[0]
for cid in [c.id for c in C if c.kind == "choose"]:
    check(f'"{cid}"' in choices_source, f"{cid} has its choices (ui_menus.choices)")

# ----- the guide -----
guide = open(os.path.join(STUDIO, "guide.html"), encoding="utf-8").read()
if commands.GUIDE_START in guide and commands.GUIDE_END in guide:
    block = guide.split(commands.GUIDE_START, 1)[1].split(commands.GUIDE_END, 1)[0].strip()
    check(block == commands.guide_html().strip(),
          "the guide's list of commands is the one made from the list now "
          "(python3 sona-studio/tools/commands-in-guide.py writes it)")
else:
    check(False, "the guide has its list of commands, between its two markers")
check(guide.count("Loop kinds") == 1, "the guide says Loop kinds only once: that Library used to be called so")

# ----- Find a command -----
def found(words):
    return [c.id for c in commands.find(words)]


check(len(commands.find("")) == len(ALL), "nothing typed: every command")
check("automation" in found("automation") and "song-automation" in found("automation"),
      f"automation: both automations: {found('automation')}")
check(found("track automation") == ["automation"], f"track automation: Track > Automation only: {found('track automation')}")
check("cut" in found("control+x"), f"a key finds its command: control+x: {found('control+x')}")
check(found("zzzz") == [], "words nothing has: nothing")
check(commands.path_words(commands.BY_ID["automation"]) == "Track > Automation, A in Song",
      f"a command as Find shows it: {commands.path_words(commands.BY_ID['automation'])}")
check(commands.path_words(commands.BY_ID["find"]) == "Help > Find a command, F3",
      f"Find itself: {commands.path_words(commands.BY_ID['find'])}")

# ----- View, kept for next time -----
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "sona-studio", "view.json")
    check(commands.load_view(path) == set(), "nothing kept yet: nothing hidden")
    commands.save_view({"messages", "library"}, path)
    check(commands.load_view(path) == {"messages", "library"}, "what was hidden is read back")
    with open(path, "w") as f:
        f.write('{"hidden": ["messages", "nonsense"]}')
    check(commands.load_view(path) == {"messages"}, "a part Sona Studio doesn't know is let go")
    with open(path, "w") as f:
        f.write("not json")
    check(commands.load_view(path) == set(), "a damaged file: nothing hidden, no harm")
    check(not [n for n in os.listdir(os.path.dirname(path)) if n != "view.json"], "no file left beside it")

print(f"{len(failures)} failure(s)" if failures else "all passed")
sys.exit(1 if failures else 0)
