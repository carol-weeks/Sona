# checks/removable-programs-test.py: programs that come with Sona and can
# be removed and put back (sona-programs.nix), in Sona Manager
# (sona-tools/sona), and the Talking Clock without its sound packs
# (sona-tools/sona-clock).
#
#     python3 checks/removable-programs-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# Everything happens in a scratch folder that stands in for /etc/nixos and
# /etc/sona: the real files are never read or written, and nothing is
# rebuilt (the rebuild is a stand-in that says whether it "worked").
#
# What it proves: "sona remove" takes a program that comes with Sona by its
# id, its command or its name, and writes it into sona-programs.json;
# "sona add" puts it back; a program a part of Sona still needs (Sona
# Kids) is said to stay; a failed rebuild leaves the files exactly as they
# were, also when there was no file before; other keys in the file are
# kept; programs added from NixOS work as before, also together with
# Sona's own in one go; Restore My Setup takes only ids this Sona knows;
# and the Talking Clock offers only its Standard sounds, and falls back to
# them, when its sound packs are gone.

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile

TOP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="removable-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ.update(HOME=os.path.join(scratch, "home"),
                  XDG_CONFIG_HOME=os.path.join(scratch, "home", ".config"),
                  XDG_CACHE_HOME=os.path.join(scratch, "home", ".cache"),
                  XDG_DATA_DIRS=os.path.join(scratch, "share"))
ETC = os.path.join(scratch, "etc-nixos")
STATE = os.path.join(scratch, "etc-sona")
os.makedirs(ETC)
os.makedirs(STATE)
os.makedirs(os.environ["HOME"])

failures = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


m = load("sona_manager", os.path.join(TOP, "sona-tools", "sona"))
m.APPS_FILE = os.path.join(ETC, "sona-apps.json")
m.PREVIOUS_FILE = os.path.join(ETC, ".sona-apps-previous.json")
m.PROGRAMS_FILE = os.path.join(ETC, "sona-programs.json")
m.PROGRAMS_STATE = os.path.join(STATE, "programs.json")
m.INSTALLED_STATE = os.path.join(STATE, "installed.json")
m.FLAKE_FILE = os.path.join(STATE, "flake")
# The functions' own defaults were fixed when the file was read: point
# them at the scratch folder too, so nothing can reach the real /etc/nixos.
m.load_apps.__defaults__ = (m.APPS_FILE,)
m.save_apps.__defaults__ = (m.APPS_FILE,)
m.load_choice.__defaults__ = (m.PROGRAMS_FILE,)
m.load_removed.__defaults__ = (m.PROGRAMS_FILE,)
m.save_removed.__defaults__ = (m.PROGRAMS_FILE,)
with open(m.FLAKE_FILE, "w") as f:
    f.write(ETC + "#sona")
# Never the real nix or nixos-rebuild.
builds = []
build_works = [True]


def stand_in_rebuild(log):
    builds.append(load_removed_now())
    return build_works[0]


def load_removed_now():
    try:
        with open(m.PROGRAMS_FILE) as f:
            return json.load(f).get("removed")
    except OSError:
        return None


m.rebuild = stand_in_rebuild
m.exists = lambda name: name in ("hello", "audacity")

# The catalog as sona-programs.nix writes it, read straight from that file
# so the test follows it.
with open(os.path.join(TOP, "sona-programs.nix")) as f:
    nix = f.read()
ids = [line.split('"')[1] for line in nix.splitlines() if line.strip().startswith("{ id = ")]
TEAM_IDS = {"clock-sounds", "media-center", "talking-maps", "jukebox",
            "open-world", "road-ready", "bluetooth-pairing", "lifepulse-atlas",
            "purple-desserts", "storyshelf", "alt-f4-closer"}
MINIMAL_IDS = {"brave", "dictation"}
check("the catalog has all 40 removable programs", len(ids) == 40 and "media-center" in ids
      and "bluetooth-pairing" in ids and "clock-sounds" in ids and "alt-f4-closer" in ids
      and "brave" in ids and "evolution" in ids)


def system_built(removed, needed=None, base="full", added=None):
    """/etc/sona/programs.json as the system would be built from removed."""
    needed = needed or {}
    added_set = set(added or [])
    progs = [{"id": i, "name": {"media-center": "Sona Media Center",
                                 "talking-maps": "Talking Maps",
                                 "purple-desserts": "Purple Desserts"}.get(i, i),
              "by": "Josh" if i in TEAM_IDS else "", "about": "about " + i,
              "minimal": i in MINIMAL_IDS,
              "commands": {"media-center": ["sona-media-center", "sona-radio"],
                           "talking-maps": ["talking-maps"],
                           "purple-desserts": ["purple-desserts"]}.get(i, [i]),
              "with": "Something goes with it." if i == "media-center" else "",
              "installed": ((base == "full" or i in MINIMAL_IDS or i in added_set)
                            and i not in removed) or bool(needed.get(i)),
              "removed": i in removed, "neededBy": needed.get(i, [])} for i in ids]
    with open(m.PROGRAMS_STATE, "w") as f:
        json.dump({"base": base, "removed": removed, "added": sorted(added_set),
                   "programs": progs}, f)


said = []
log = said.append
system_built([])

# Nothing removed yet: no file, every program installed.
check("no file: nothing is removed", m.load_removed() == [])
check("no file: Talking Maps is installed", m.is_installed("talking-maps"))
check("an unknown id counts as installed (an older system)", m.is_installed("no-such"))

# Removed by its command name.
out = m.do_remove(["sona-media-center"], log)
check("remove by command writes the id", load_removed_now() == ["media-center"])
check("the rebuild saw the new file", builds[-1] == ["media-center"])
check("the result names it and says how to put it back",
      "Sona Media Center" in out and "sona add media-center" in out
      and "Something goes with it." in out)
system_built(["media-center"])
check("sona list knows it is removed", [p["id"] for p in m.removable_programs()
                                         if p["removed"]] == ["media-center"])

# Removing it again does nothing.
check("removing it again changes nothing", m.do_remove(["media-center"], log)
      == "Nothing to remove." and load_removed_now() == ["media-center"])

# By its name, and together with a program added from NixOS.
with open(m.APPS_FILE, "w") as f:
    json.dump(["hello"], f)
out = m.do_remove(["Talking Maps", "hello"], log)
check("remove by name, and a NixOS program in the same go",
      load_removed_now() == ["media-center", "talking-maps"] and m.load_apps() == []
      and "Talking Maps" in out and "hello" in out)
system_built(["media-center", "talking-maps"])

# A failed build puts everything back.
build_works[0] = False
try:
    m.do_remove(["purple-desserts"], log)
    check("a failed build is an error", False)
except RuntimeError:
    check("a failed build is an error", True)
check("a failed build leaves the file as it was",
      load_removed_now() == ["media-center", "talking-maps"])
build_works[0] = True

# Put back, by id, together with a new NixOS program.
out = m.do_add(["talking-maps", "audacity"], log)
check("put back by id, and add a NixOS program",
      load_removed_now() == ["media-center"] and m.load_apps() == ["audacity"]
      and "Talking Maps" in out and "audacity" in out)
system_built(["media-center"])
check("adding one that is installed says so", m.do_add(["talking-maps"], log)
      == "Nothing to add.")

# Other keys in the file are kept (the minimal Sona work plans more).
with open(m.PROGRAMS_FILE, "w") as f:
    json.dump({"base": "full", "removed": ["media-center"], "added": []}, f)
m.do_add(["sona-radio"], log)
with open(m.PROGRAMS_FILE) as f:
    data = json.load(f)
check("put back by its other command; other keys kept",
      data == {"base": "full", "removed": [], "added": []})
system_built([])

# A failed build with no file before leaves no file.
os.remove(m.PROGRAMS_FILE)
build_works[0] = False
try:
    m.do_remove(["storyshelf"], log)
except RuntimeError:
    pass
check("a failed build with no file before leaves none", not os.path.exists(m.PROGRAMS_FILE))
build_works[0] = True

# Something Sona Kids needs: removed, and said to stay for now.
out = m.do_remove(["purple-desserts"], log)
check("removing what Sona Kids needs is written down",
      load_removed_now() == ["purple-desserts"])
system_built(["purple-desserts"], {"purple-desserts": ["Sona Kids"]})
out2 = m.do_add(["purple-desserts"], log)
check("put back while kept: it is taken off the removed list",
      load_removed_now() == [] and "Purple Desserts" in out2)
system_built(["purple-desserts"], {"purple-desserts": ["Sona Kids"]})
state = m.removable_state(m.removable("purple-desserts"))
check("Popular Software says it is kept for Sona Kids", "Sona Kids" in state)
# do_remove of a needed one says so (the state file says neededBy).
os.remove(m.PROGRAMS_FILE)
system_built([], {"purple-desserts": ["Sona Kids"]})
out = m.do_remove(["purple-desserts"], log)
check("removing what Sona Kids uses says it stays while Sona Kids uses it",
      "stays installed while Sona Kids uses it" in out)

# Popular Software has the team's category with every program.
m.POPULAR_LIST = os.path.join(TOP, "sona-tools", "popular.json")
m.POPULAR_STATE = os.path.join(STATE, "popular.json")
m.installed_programs = lambda: []
m.all_services = lambda words=(): []
system_built(["road-ready"])
items = [i for i in m.popular() if i[0] == m.TEAM_CATEGORY]
check("Popular Software lists only the 11 team programs under Made by the Sona team",
      sorted(i[1] for i in items) == sorted(TEAM_IDS))
check("a removed one says Enter picks it to put it back",
      next(i[4] for i in items if i[1] == "road-ready").startswith("removed;"))
check("an installed one says it can be removed",
      next(i[4] for i in items if i[1] == "open-world") == m.REMOVABLE)

# Removing any non-catalog or core package, and putting it back.
os.remove(m.PROGRAMS_FILE)
system_built([])
with open(m.INSTALLED_STATE, "w") as f:
    json.dump([
        {"name": "linda", "added": False, "version": "1", "description": "screen reader"},
        {"name": "yaru", "added": False, "version": "1", "description": "theme"},
    ], f)
orig_installed_programs = m.installed_programs
m.installed_programs = lambda: [("linda", "1", False, "screen reader"),
                                ("yaru", "1", False, "theme")]
said.clear()
out = m.do_remove(["linda", "yaru"], log)
check("removing raw and core packages warns on core and writes both to removed",
      load_removed_now() == ["linda", "yaru"]
      and any("Warning:" in s for s in said)
      and "sona add linda yaru" in out)
check("extra_removed lists non-catalog removed packages",
      m.extra_removed() == ["linda", "yaru"])
check("putting back raw and core packages removes them from removed",
      "linda" in m.do_add(["linda", "yaru"], log) and load_removed_now() == [])

# Minimal Sona: add extra catalog program, remove it, remove a minimal-base program.
m.save_choice(removed=[], added=[], base="minimal")
system_built([], base="minimal")
m.do_add(["vlc"], log)
with open(m.PROGRAMS_FILE) as f:
    data = json.load(f)
check("Minimal Sona: adding vlc adds it to added",
      data == {"base": "minimal", "removed": [], "added": ["vlc"]})
system_built([], base="minimal", added=["vlc"])
m.do_remove(["vlc"], log)
with open(m.PROGRAMS_FILE) as f:
    data = json.load(f)
check("Minimal Sona: removing added vlc takes it out of added without adding to removed",
      data == {"base": "minimal", "removed": [], "added": []})
m.do_remove(["brave"], log)
with open(m.PROGRAMS_FILE) as f:
    data = json.load(f)
check("Minimal Sona: removing Brave from minimal base puts it in removed",
      data == {"base": "minimal", "removed": ["brave"], "added": []})
m.installed_programs = orig_installed_programs
if os.path.exists(m.INSTALLED_STATE):
    os.remove(m.INSTALLED_STATE)
os.remove(m.PROGRAMS_FILE)
system_built([])

# Restore My Setup: only ids this Sona knows, keeping base and added.
saved = os.path.join(scratch, "saved", "sona-setup")
os.makedirs(saved)
with open(os.path.join(saved, "sona-programs.json"), "w") as f:
    json.dump({"removed": ["storyshelf", "something-else"]}, f)
said.clear()
got = m.restore_checked(saved, log)
check("Restore My Setup keeps known ids and skips the rest",
      json.loads(got[m.PROGRAMS_FILE]) == {"removed": ["storyshelf"]}
      and any("something-else" in s for s in said))
with open(os.path.join(saved, "sona-programs.json"), "w") as f:
    json.dump({"base": "minimal", "removed": ["brave"], "added": ["vlc", "nope"]}, f)
said.clear()
got = m.restore_checked(saved, log)
check("Restore My Setup keeps minimal base and known added ids",
      json.loads(got[m.PROGRAMS_FILE]) == {"added": ["vlc"], "base": "minimal", "removed": ["brave"]}
      and any("nope" in s for s in said))
with open(os.path.join(saved, "sona-programs.json"), "w") as f:
    json.dump({"removed": "storyshelf"}, f)
try:
    m.restore_checked(saved, log)
    check("a damaged sona-programs.json is refused", False)
except RuntimeError:
    check("a damaged sona-programs.json is refused", True)
check("Undo and Recent Changes keep sona-programs.json too",
      m.PROGRAMS_FILE in m.managed_files())

# The Talking Clock without its sound packs.
clock = load("sona_clock", os.path.join(TOP, "sona-tools", "sona-clock"))
clock.SOUND_DIRS = [os.path.join(scratch, "no-sounds")]
check("without the packs only Standard is offered",
      clock.installed_choices(clock.PACKS) == [("standard", "Standard")])
check("without the packs only the Westminster chime is offered",
      [k for k, _ in clock.installed_choices(clock.CHIME_SOUNDS)] == ["westminster"])
check("without the packs only the desktop's alarm is offered",
      [k for k, _ in clock.installed_choices(clock.ALARM_CHOICES)] == ["desktop"])
check("a chime from a removed pack can't be made, so the Westminster one plays",
      clock.struck_file("church", 0, 3) is None)
data = dict(clock.DEFAULTS, alarm_sound="cuckoo")
clock.find_sound = lambda names: "/desktop/alarm.oga"
check("an alarm from a removed pack rings with the desktop's alarm",
      clock.alarm_path(data) == "/desktop/alarm.oga")
clock.SOUND_DIRS = [os.path.join(TOP, "sona-tools", "clock-sounds")]
check("with the packs every pack is offered",
      len(clock.installed_choices(clock.PACKS)) == len(clock.PACKS))
check("with the packs the pack's alarm rings",
      clock.alarm_path(data).endswith("alarm_cuckoo.ogg"))
# Installed as their own package: found through XDG_DATA_DIRS.
share = os.path.join(scratch, "share", "sona-clock", "sounds")
os.makedirs(share)
shutil.copy(os.path.join(TOP, "sona-tools", "clock-sounds", "chime_calm.wav"), share)
clock2 = load("sona_clock2", os.path.join(TOP, "sona-tools", "sona-clock"))
check("the packs are found in share/sona-clock/sounds on XDG_DATA_DIRS",
      clock2.pack_sound("chime_calm.wav") == os.path.join(share, "chime_calm.wav"))

if failures:
    print(f"{len(failures)} failed.")
    sys.exit(1)
print("All removable program checks passed.")
