# checks/menu-edit-test.py: tests how the Sona Main Menu (sona-tools/sona-menu)
# keeps the changes a person makes to it: renamed and edited entries, their
# own order, their own groups, hidden entries, entries they made, launchers
# put on the Desktop, and Restore the original menu.
#
#     python3 checks/menu-edit-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only:
# no screen, no session bus, no GTK. Everything is read and written in a
# scratch folder, with made-up "system" program entries; nothing is spoken.
#
# Why it matters: the menu is how a blind person finds every program. A
# change that lands in the wrong file, changes a system file, loses an
# entry, or can't be undone would leave someone without their programs.

import atexit
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import stat
import sys
import tempfile

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else os.path.join(os.path.dirname(__file__), ".."))
SCRATCH = tempfile.mkdtemp(prefix="sona-menu-edit-test-")
atexit.register(shutil.rmtree, SCRATCH, ignore_errors=True)
HOME = os.path.join(SCRATCH, "home")
SYSTEM = os.path.join(SCRATCH, "system", "applications")
os.makedirs(HOME)
os.makedirs(SYSTEM)
os.environ["HOME"] = HOME
os.environ.pop("XDG_DATA_HOME", None)
os.environ["XDG_DATA_DIRS"] = os.path.dirname(SYSTEM)
os.environ.pop("XDG_CONFIG_HOME", None)
sys.dont_write_bytecode = True

loader = importlib.machinery.SourceFileLoader(
    "sona_menu", os.path.join(ROOT, "sona-tools/sona-menu"))
spec = importlib.util.spec_from_loader("sona_menu", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

count = 0
failures = []


def check(name, got, want):
    global count
    count += 1
    if got != want:
        failures.append(f"{name}: got {got!r}, wanted {want!r}")


def raises(name, fn, *args):
    global count
    count += 1
    try:
        fn(*args)
    except ValueError as e:
        return str(e)
    failures.append(f"{name}: no error")
    return None


def system_file(item_id, text):
    path = os.path.join(SYSTEM, item_id)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o444)       # the system's own files can't be written
    return path


def content(path):
    with open(path) as f:
        return f.read()


APPS = {
    "firefox.desktop": ("Firefox", "Network;WebBrowser;", "[Desktop Entry]\nType=Application\n"
                        "Name=Firefox\nName[de]=Feuerfuchs\nComment=Browse the web\n"
                        "Comment[de]=Im Netz\nExec=firefox %u\nTryExec=firefox\n"
                        "Categories=Network;WebBrowser;\n\n[Desktop Action new-window]\n"
                        "Name=New Window\nExec=firefox --new-window\n"),
    "xed.desktop": ("Xed", "Utility;TextEditor;", "[Desktop Entry]\nType=Application\n"
                    "Name=Xed\nExec=xed %U\nDBusActivatable=true\nCategories=Utility;TextEditor;\n"),
    "calc.desktop": ("Calculator", "Utility;", "[Desktop Entry]\nType=Application\n"
                     "Name=Calculator\nExec=calc\nCategories=Utility;\n"),
    "game.desktop": ("Swamp", "Game;", "[Desktop Entry]\nType=Application\nName=Swamp\n"
                     "Exec=swamp\nCategories=Game;\n"),
    "sound.desktop": ("Sound", "Settings;AudioVideo;", "[Desktop Entry]\nType=Application\n"
                      "Name=Sound\nExec=sound-settings\nCategories=Settings;AudioVideo;\n"),
    "odd.desktop": ("Oddity", "", "[Desktop Entry]\nType=Application\nName=Oddity\nExec=odd\n"),
}


def items():
    """What Gio would give the menu: the person's file where there is one,
    or else the system's; NoDisplay ones left out."""
    out = []
    ids = set(APPS)
    top = m.apps_dir()
    if os.path.isdir(top):
        for root, dirs, files in os.walk(top):
            for f in files:
                ids.add(os.path.relpath(os.path.join(root, f), top).replace(os.sep, "-"))
    for item_id in sorted(ids):
        path = m.user_file(item_id) or os.path.join(SYSTEM, item_id)
        if not os.path.exists(path):
            continue
        lines = m.read_lines(path)
        if m.entry_get(lines, "NoDisplay") == "true":
            continue
        cats = [c for c in (m.entry_get(lines, "Categories") or "").split(";") if c]
        out.append(m.Item(m.entry_get(lines, "Name"), m.entry_get(lines, "Comment") or "",
                          categories=cats, id=item_id, filename=path,
                          own=m.entry_get(lines, m.MARK) == "own"))
    out.sort(key=lambda i: i.low_name)
    return out


def by_id(item_id):
    return next(i for i in items() if i.id == item_id)


def tree(layout=None, view="groups"):
    buf = io.StringIO()
    m.print_tree(items(), m.load_layout() if layout is None else layout, view, out=buf)
    return buf.getvalue().splitlines()


def shape(layout=None):
    programs, settings = m.classic_tree(items(), m.load_layout() if layout is None else layout)
    return [(name, [i.name for i in members]) for k, name, members in programs], \
        [i.name for i in settings]


for item_id, (name, cats, text) in APPS.items():
    system_file(item_id, text)
before = {f: content(os.path.join(SYSTEM, f)) for f in os.listdir(SYSTEM)}

# ----- The menu as the system gives it -----
check("groups A to Z, Other last, settings apart", shape({}),
      ([("Accessories", ["Calculator", "Xed"]), ("Games", ["Swamp"]),
        ("Internet", ["Firefox"]), ("Other", ["Oddity"])], ["Sound"]))
check("--tree as before", tree({})[:3], ["Programs", "    Accessories", "        Calculator"])
check("--tree one list", tree({}, "list")[:6],
      ["Programs", "    Calculator", "    Firefox", "    Oddity", "    Swamp", "    Xed"])
check("--tree ends with the session entries", tree({})[-2:], ["Log Out", "Shut Down or Restart"])
check("a spoiled layout is the original menu",
      shape({"order": [1], "custom": "x", "place": None, "names": 3, "group_order": {}}),
      shape({}))
check("no layout file: empty layout", m.load_layout(), {})
os.makedirs(os.path.dirname(m.LAYOUT), exist_ok=True)
with open(m.LAYOUT, "w") as f:
    f.write("[1, 2")
check("a broken layout file reads as empty", m.load_layout(), {})
os.remove(m.LAYOUT)

check("the file in use: the system's", m.entry_file("calc.desktop"),
      os.path.join(SYSTEM, "calc.desktop"))
check("no file for an unknown id", m.entry_file("nothing.desktop"), None)

# ----- .desktop lines -----
lines = m.read_lines(os.path.join(SYSTEM, "firefox.desktop"))
check("entry_get reads the main group only", m.entry_get(lines, "Exec"), "firefox %u")
new = m.entry_set(lines, "Name", "Web")
check("renaming takes the translations away", [l for l in new if l.startswith("Name")],
      ["Name=Web", "Name=New Window"])
check("an action's own name stays", "Name=New Window" in new, True)
new = m.entry_set(lines, "Keywords", "web;net;")
check("a new key goes into the main group, before the action",
      new.index("Keywords=web;net;") < new.index("[Desktop Action new-window]"), True)
check("a new key is not left after a blank line", new[new.index("Keywords=web;net;") - 1],
      "Categories=Network;WebBrowser;")
check("taking a key away", m.entry_get(m.entry_set(lines, "TryExec", None), "TryExec"), None)
check("a value is one line", m.entry_get(m.entry_set(lines, "Comment", "two\nlines"), "Comment"),
      "two lines")
check("keywords typed with commas", m.keywords_value("web, net;  browser ,"), "web;net;browser;")
check("no keywords", m.keywords_value(" , "), None)
check("keywords shown with commas", m.keywords_text("web;net;"), "web, net")
check("a plain path is left as it is", m.desktop_quote("/opt/game/run.sh"), "/opt/game/run.sh")
check("a path with spaces is quoted", m.desktop_quote('/home/a b/my "game"'),
      '"/home/a b/my \\"game\\""')
check("a percent sign is doubled", m.desktop_quote("/x/100%"), '"/x/100%%"')

# ----- Commands -----
check("empty command", m.check_command("  ")[0], "Type the command that starts the program.")
check("unclosed quotation mark", m.check_command('foo "bar')[0],
      "The command has a quotation mark that is not closed.")
check("a program that is there", m.check_command("sh -c true"), (None, None))
check("a program that is not there",
      m.check_command("no-such-program-sona --x"),
      (None, "no-such-program-sona was not found on this computer."))
exe = os.path.join(SCRATCH, "my game.sh")
with open(exe, "w") as f:
    f.write("#!/bin/sh\n")
os.chmod(exe, 0o755)
check("a quoted path that is there", m.check_command(m.desktop_quote(exe)), (None, None))
check("a path that is not a program", m.check_command(os.path.join(SCRATCH, "nothing"))[1]
      is not None, True)

# ----- Renaming and editing: the person's own copy, never the system's -----
ff = by_id("firefox.desktop")
path = m.change_entry(ff, {"Name": "Web Browser"})
check("the copy is in ~/.local/share/applications",
      path, os.path.join(HOME, ".local/share/applications/firefox.desktop"))
copy = m.read_lines(path)
check("the copy has the new name", m.entry_get(copy, "Name"), "Web Browser")
check("the copy is marked as made by the menu", m.entry_get(copy, m.MARK), "changed")
check("the copy keeps the rest", m.entry_get(copy, "Comment"), "Browse the web")
check("the copy keeps the actions", "[Desktop Action new-window]" in copy, True)
check("renamed in the tree", shape()[0][2], ("Internet", ["Web Browser"]))
ff = by_id("firefox.desktop")
m.change_entry(ff, {"Comment": "The web", **m.command_changes("firefox --private %u")})
copy = m.read_lines(ff.filename)
check("a second change goes into the same copy", m.entry_get(copy, "Name"), "Web Browser")
check("new command", m.entry_get(copy, "Exec"), "firefox --private %u")
check("TryExec goes with a new command", m.entry_get(copy, "TryExec"), None)
check("comment translations go", [l for l in copy if l.startswith("Comment")], ["Comment=The web"])
xed = by_id("xed.desktop")
m.change_entry(xed, m.command_changes("xed --new-window %U"))
check("D-Bus starting goes with a new command",
      m.entry_get(m.read_lines(by_id("xed.desktop").filename), "DBusActivatable"), None)

# ----- Moving to another group: Categories, so other menus agree -----
layout = {}
check("categories for Games", m.categories_for(["Network", "WebBrowser", "GTK"], "Games"),
      ["WebBrowser", "GTK", "Game"])
check("categories for Other", m.categories_for(["Utility", "TextEditor"], "Other"), ["TextEditor"])
check("categories for Settings", m.categories_for(["Utility"], m.SETTINGS_KEY), ["Settings"])
check("categories out of Settings", m.categories_for(["Settings", "AudioVideo"], "Accessories"),
      ["Utility"])
calc = by_id("calc.desktop")
m.change_entry(calc, {"Categories": ";".join(m.categories_for(calc.categories, "Games")) + ";"})
check("Calculator moved to Games", shape(layout)[0][1], ("Games", ["Calculator", "Swamp"]))
calc = by_id("calc.desktop")
m.change_entry(calc, {"Categories": ";".join(m.categories_for(calc.categories,
                                                              m.SETTINGS_KEY)) + ";"})
check("Calculator moved to Settings", shape(layout)[1], ["Calculator", "Sound"])

# ----- Own order -----
ids = [i.id for i in m.classic_tree(items(), layout)[1]]
check("move down", m.move_item(layout, m.SETTINGS_KEY, ids, "calc.desktop", 1), True)
check("Settings in the new order", shape(layout)[1], ["Sound", "Calculator"])
ids = [i.id for i in m.classic_tree(items(), layout)[1]]
check("can't go below the bottom", m.move_item(layout, m.SETTINGS_KEY, ids, "calc.desktop", 1),
      False)
check("not moved", shape(layout)[1], ["Sound", "Calculator"])
check("can't move what isn't there", m.move_item(layout, m.SETTINGS_KEY, ids, "x.desktop", -1),
      False)
m.save_layout(layout)
check("the order is kept in menu-layout.json",
      json.load(open(m.LAYOUT))["order"][m.SETTINGS_KEY], ["sound.desktop", "calc.desktop"])
check("--tree shows the order", tree()[tree().index("Settings") + 1:][:2],
      ["    Sound", "    Calculator"])

# ----- Own groups -----
check("a group needs a name", raises("empty group name", m.new_group, layout, "  "),
      "Type a name for the group.")
check("a group can't take a name that is there",
      raises("same name", m.new_group, layout, "games"), "There is already a group called games.")
check("nor Settings", raises("Settings", m.new_group, layout, "Settings"),
      "There is already a group called Settings.")
key = m.new_group(layout, "My Games")
check("own group key", key, "custom:My Games")
check("an own group is shown when empty", ("My Games", []) in shape(layout)[0], True)
check("--tree shows an empty own group", "    My Games" in tree(layout), True)
m.place_in(layout, "game.desktop", key)
check("a program put in an own group", ("My Games", ["Swamp"]) in shape(layout)[0], True)
check("and gone from where it was", [g for g, ms in shape(layout)[0] if g == "Games"], [])
check("its file is not changed", m.user_file("game.desktop"), None)
m.rename_group(layout, key, "Audio Games")
check("own group renamed", ("Audio Games", ["Swamp"]) in shape(layout)[0], True)
check("renaming to a taken name",
      raises("rename taken", m.rename_group, layout, key, "Internet"),
      "There is already a group called Internet.")
m.rename_group(layout, "Internet", "The Web")
check("a standard group renamed", ("The Web", ["Web Browser"]) in shape(layout)[0], True)
m.rename_group(layout, "Internet", "Internet")
check("renamed back: nothing kept", layout["names"].get("Internet"), None)
again = m.new_group(layout, "My Games")
check("a new group with the old name of a renamed one", again, "custom:My Games 2")
check("it shows its name", m.group_name(layout, again), "My Games")
keys = [k for k, n, ms in m.classic_tree(items(), layout)[0]]
check("groups A to Z, Other last", keys,
      ["Accessories", "custom:My Games", "Internet", "custom:My Games 2", "Other"])
check("move group up", m.move_group(layout, keys, "Other", -1), True)
check("groups in the new order", [k for k, n, ms in m.classic_tree(items(), layout)[0]],
      ["Accessories", "custom:My Games", "Internet", "Other", "custom:My Games 2"])
check("the top group can't go up", m.move_group(layout, keys, "Accessories", -1), False)
check("delete a standard group",
      raises("standard group", m.delete_group, layout, "Internet"),
      "Only a group you made can be deleted.")
check("delete an own group: its programs go back", m.delete_group(layout, key), ["game.desktop"])
check("Swamp is back in Games", ("Games", ["Swamp"]) in shape(layout)[0], True)
check("the deleted group is gone from the order", key in layout["group_order"], False)
check("all groups to choose from",
      [k for k, n in m.all_groups(layout, m.classic_tree(items(), layout)[0])][-3:],
      ["Education", "System Tools", m.SETTINGS_KEY])
m.save_layout(layout)

# ----- Hiding and showing again -----
m.hide(layout, by_id("odd.desktop"))
m.save_layout(layout)
check("hidden: gone from the menu", any(i.id == "odd.desktop" for i in items()), False)
check("hidden: NoDisplay in the person's copy",
      m.entry_get(m.read_lines(m.user_file("odd.desktop")), "NoDisplay"), "true")
check("hidden entries listed", m.hidden_entries(m.load_layout()), [("odd.desktop", "Oddity")])
check("the system's file is not changed", content(os.path.join(SYSTEM, "odd.desktop")),
      before["odd.desktop"])
check("unhide", m.unhide(layout, "odd.desktop"), True)
check("shown again", any(i.id == "odd.desktop" for i in items()), True)
check("no longer listed as hidden", m.hidden_entries(layout), [])
check("unhide of a file that is gone", m.unhide(layout, "gone.desktop"), False)
# A program whose only entry is the person's own (as Wine makes them, in a
# folder inside): changed where it is.
wine = os.path.join(m.apps_dir(), "wine", "Programs", "Hero.desktop")
os.makedirs(os.path.dirname(wine))
with open(wine, "w") as f:
    f.write("[Desktop Entry]\nType=Application\nName=A Hero's Call\nExec=wine hero.exe\n")
hero = by_id("wine-Programs-Hero.desktop")
check("a Wine entry is found by its id", hero.filename, wine)
check("the file in use for it", m.entry_file("wine-Programs-Hero.desktop"), wine)
check("the file in use once changed: the person's", m.entry_file("firefox.desktop"),
      os.path.join(m.apps_dir(), "firefox.desktop"))
m.hide(layout, hero)
check("hidden where it is", m.entry_get(m.read_lines(wine), "NoDisplay"), "true")
check("no copy beside it", os.path.exists(os.path.join(m.apps_dir(),
                                                       "wine-Programs-Hero.desktop")), False)
check("no mark on a file the menu did not make", m.entry_get(m.read_lines(wine), m.MARK), None)
m.save_layout(layout)

# ----- Entries of the person's own -----
own_id, own_path = m.new_entry("My Game!", m.desktop_quote(exe), "A game", "Games", "fun, play")
check("own entry id", own_id, "sona-menu-my-game.desktop")
own = m.read_lines(own_path)
check("own entry command", m.entry_get(own, "Exec"), m.desktop_quote(exe))
check("own entry group", m.entry_get(own, "Categories"), "Game;")
check("own entry words", m.entry_get(own, "Keywords"), "fun;play;")
check("own entry mark", m.entry_get(own, m.MARK), "own")
check("own entry in the menu", ("Games", ["My Game!", "Swamp"]) in shape(layout)[0], True)
own2, path2 = m.new_entry("My Game", "sh", "", "Other")
check("same name: a second file", own2, "sona-menu-my-game-2.desktop")
check("no categories for Other", m.entry_get(m.read_lines(path2), "Categories"), None)
check("delete own", m.delete_own(layout, by_id(own2)), True)
check("deleted", os.path.exists(path2), False)
check("not deleted: a program that is not the person's",
      m.delete_own(layout, by_id("calc.desktop")), False)
check("Calculator still there", any(i.id == "calc.desktop" for i in items()), True)

# ----- Add to Desktop -----
desk = os.path.join(HOME, "Schreibtisch")
os.makedirs(os.path.join(HOME, ".config"), exist_ok=True)
with open(os.path.join(HOME, ".config", "user-dirs.dirs"), "w") as f:
    f.write('# made by xdg-user-dirs-update\nXDG_DESKTOP_DIR="$HOME/Schreibtisch"\n')
check("the Desktop folder from user-dirs.dirs", m.desktop_folder(), desk)
os.makedirs(desk)
calc = by_id("calc.desktop")
where, made = m.add_to_desktop(calc)
check("added to the Desktop", (where, made), (os.path.join(desk, "calc.desktop"), True))
launcher = m.read_lines(where)
check("the launcher is executable", bool(os.stat(where).st_mode & stat.S_IXUSR), True)
check("the launcher has the name", m.entry_get(launcher, "Name"), "Calculator")
check("the launcher starts the program", m.entry_get(launcher, "Exec"), "calc")
check("the launcher has no menu mark", m.entry_get(launcher, m.MARK), None)
check("a second time: already there", m.add_to_desktop(calc), (where, False))
check("one launcher only", sorted(os.listdir(desk)), ["calc.desktop"])
hidden_ff = by_id("firefox.desktop")
m.hide(layout, hidden_ff)
where, made = m.add_to_desktop(hidden_ff)
check("a hidden program can go on the Desktop, shown", m.entry_get(m.read_lines(where),
                                                                   "NoDisplay"), None)
check("its launcher has its new name", m.entry_get(m.read_lines(where), "Name"), "Web Browser")
with open(os.path.join(desk, "mine.desktop"), "w") as f:
    f.write("[Desktop Entry]\nType=Application\nName=Swamp\nExec=swamp\n")
check("one with the same name is there already", m.add_to_desktop(by_id("game.desktop")),
      (os.path.join(desk, "mine.desktop"), False))
os.remove(os.path.join(HOME, ".config", "user-dirs.dirs"))
check("no user-dirs.dirs: ~/Desktop", m.desktop_folder(), os.path.join(HOME, "Desktop"))
where, made = m.add_to_desktop(by_id("game.desktop"))
check("the Desktop folder is made if missing", (where, made),
      (os.path.join(HOME, "Desktop", "game.desktop"), True))
m.save_layout(layout)

# ----- Restore the original menu -----
check("before restore: the layout is not empty", m.load_layout() != {}, True)
deleted, changed = m.restore()
check("restore: what it changed", (deleted, sorted(changed)),
      (4, ["calc.desktop", "firefox.desktop", "odd.desktop", "wine-Programs-Hero.desktop",
           "xed.desktop"]))
check("restore: the layout is gone", os.path.exists(m.LAYOUT), False)
check("restore: copies the menu made are gone",
      [m.user_file(i) for i in ("firefox.desktop", "xed.desktop", "calc.desktop",
                                "odd.desktop")], [None, None, None, None])
check("restore: own entries are kept", m.user_file(own_id), own_path)
check("restore: a hidden Wine entry is shown again",
      m.entry_get(m.read_lines(wine), "NoDisplay"), None)
check("restore: the Wine entry is kept", os.path.exists(wine), True)
want = shape({})
check("restore: the original menu, with own and Wine entries",
      want, ([("Accessories", ["Calculator", "Xed"]),
              ("Games", ["My Game!", "Swamp"]), ("Internet", ["Firefox"]),
              ("Other", ["A Hero's Call", "Oddity"])], ["Sound"]))
check("restore: the Desktop launchers stay", sorted(os.listdir(desk)),
      ["calc.desktop", "firefox.desktop", "mine.desktop"])

# ----- Never a system file -----
check("the system's files are as they were",
      {f: content(os.path.join(SYSTEM, f)) for f in os.listdir(SYSTEM)}, before)
check("nothing half-written left behind",
      [os.path.join(r, f) for r, d, fs in os.walk(SCRATCH) for f in fs if f.endswith(".new")], [])

if failures:
    print(f"menu-edit-test: {len(failures)} of {count} checks failed:", file=sys.stderr)
    for f in failures:
        print("  " + f, file=sys.stderr)
    sys.exit(1)
print(f"menu-edit-test: all {count} checks passed")
