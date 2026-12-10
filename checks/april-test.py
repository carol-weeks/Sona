# checks/april-test.py: the April 1st sounds (sound-packs/april/SOURCES.txt).
#
#     python3 checks/april-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python and
# bash only. Nothing is played: every player is a stand-in that writes down
# what it was asked to play, and every folder is a scratch folder. The date
# is pretended with SONA_MOO_DATE.
#
# It proves, for every place that plays a desktop sound effect:
#   - on 04-01 a moo is picked instead;
#   - on any other day nothing changes;
#   - with Event sounds off (or a sound's own switch off) nothing plays,
#     moo or not;
# and that the hidden April theme is not offered as a sound pack, and the
# moos are short.

import ast
import atexit
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="sona-april-test-")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
APRIL = os.path.join(ROOT, "sound-packs", "april")

count = 0
failures = []


def check(name, got, want):
    global count
    count += 1
    if got != want:
        failures.append(f"{name}: got {got!r}, wanted {want!r}")


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)
    return path


# ---------- a scratch home with one pack and the April theme ----------

HOME = os.path.join(TMP, "home")
SHARE = os.path.join(TMP, "share")
PACK = os.path.join(SHARE, "sounds", "testpack")
write(os.path.join(PACK, "index.theme"),
      "[Sound Theme]\nName=Test pack\nDirectories=stereo\n")
for event in ("dialog-information", "desktop-login", "device-added", "desktop-logout"):
    write(os.path.join(PACK, "stereo", event + ".oga"), "not really a sound")
# The April theme as home.nix makes it (the links are left out: they are
# only for programs that play through the desktop by name).
THEME = os.path.join(SHARE, "sounds", "sona-april")
os.makedirs(os.path.join(THEME, "moos"))
shutil.copy(os.path.join(APRIL, "index.theme"), THEME)
MOOS = sorted(f for f in os.listdir(APRIL) if f.endswith(".oga"))
for f in MOOS:
    shutil.copy(os.path.join(APRIL, f), os.path.join(THEME, "moos"))
MOO_DIR = os.path.join(THEME, "moos")

LOG = os.path.join(TMP, "played")
PLAYER = write(os.path.join(TMP, "bin", "paplay"),
               "#!/bin/sh\nfor a; do last=$a; done\necho \"$last\" >> " + LOG + "\n", 0o755)
DCONF = write(os.path.join(TMP, "bin", "dconf"),
              "#!/bin/sh\ncase \"$2\" in\n"
              "  */event-sounds) echo \"$TEST_EVENT_SOUNDS\" ;;\n"
              "  */theme-name) echo \"'testpack'\" ;;\nesac\n", 0o755)


def played():
    try:
        with open(LOG) as f:
            lines = [ln.strip() for ln in f if ln.strip()]
    except FileNotFoundError:
        lines = []
    if os.path.exists(LOG):
        os.remove(LOG)
    return lines


def env(date, event_sounds="true"):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "SONA_"))}
    e.update(HOME=HOME, XDG_DATA_HOME=os.path.join(HOME, ".local", "share"),
             XDG_DATA_DIRS=SHARE, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
             SONA_SOUND_PLAYER=PLAYER, SONA_DCONF=DCONF, TEST_EVENT_SOUNDS=event_sounds,
             PATH=os.path.join(TMP, "bin") + ":" + os.environ.get("PATH", ""))
    if date:
        e["SONA_MOO_DATE"] = date
    return e


def is_moo(path):
    return os.path.dirname(path) == MOO_DIR and os.path.basename(path) in MOOS


# ---------- sona-sounds.py: the desktop's sounds ----------
# (log in, log out, USB, windows, notifications, the power cable and
# battery, the login screen, Sona Manager's previews: all go through it)

SOUNDS = os.path.join(ROOT, "sona-sounds.py")


def sona_sounds(date, *args, event_sounds="true"):
    subprocess.run([sys.executable, SOUNDS, *args], env=env(date, event_sounds),
                   timeout=30, check=False)
    return played()


got = sona_sounds("04-01", "play", "dialog-information")
check("sona-sounds on 04-01 plays a moo", len(got) == 1 and is_moo(got[0]), True)
got = sona_sounds("04-01", "login")
check("log in sound on 04-01 is a moo", len(got) == 1 and is_moo(got[0]), True)
for day in ("03-31", "04-02", "12-10", "01-04"):
    got = sona_sounds(day, "play", "dialog-information")
    check(f"sona-sounds on {day} plays the pack's own sound",
          got, [os.path.join(PACK, "stereo", "dialog-information.oga")])
got = sona_sounds(None, "play", "dialog-information")
check("sona-sounds today (not April 1st when this runs) plays the pack's sound",
      got == [os.path.join(PACK, "stereo", "dialog-information.oga")],
      time.strftime("%m-%d") != "04-01")
check("Event sounds off: nothing on 04-01",
      sona_sounds("04-01", "play", "dialog-information", event_sounds="false"), [])
check("Event sounds off: log in sound silent on 04-01",
      sona_sounds("04-01", "login", event_sounds="false"), [])
check("Event sounds off: nothing on another day",
      sona_sounds("03-31", "play", "dialog-information", event_sounds="false"), [])
write(os.path.join(HOME, ".config", "sona", "sounds.json"), json.dumps({"login": False}))
check("the log in sound switched off stays off on 04-01", sona_sounds("04-01", "login"), [])
os.remove(os.path.join(HOME, ".config", "sona", "sounds.json"))
check("a sound the pack does not have stays silent on 04-01",
      sona_sounds("04-01", "play", "no-such-sound-anywhere"), [])
# A few moos, picked at random.
seen = set()
for _ in range(25):
    seen.update(sona_sounds("04-01", "play", "device-added"))
check("more than one moo is heard over many sounds", len(seen) > 1, True)
check("every one of them a moo", all(is_moo(p) for p in seen), True)
# The choice that was saved is not touched: sona-sounds only reads.
check("nothing was written into the scratch home's settings",
      os.path.exists(os.path.join(HOME, ".config", "dconf")), False)


# ---------- functions taken out of the other programs ----------
# They import GTK at the top, which this check does not have, so only the
# April functions are taken out of their source and run.

def functions(path, names, extra=None):
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    body = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "APRIL_THEME" for t in n.targets))]
    found = {n.name for n in body if isinstance(n, ast.FunctionDef)}
    check(f"{os.path.basename(path)} has {sorted(names)}", found, set(names))
    space = {"os": os, "time": time, "random": random, **(extra or {})}
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), space)
    return space


def with_env(date, fn, *args):
    saved = dict(os.environ)
    try:
        os.environ.clear()
        os.environ.update(env(date))
        return fn(*args)
    finally:
        os.environ.clear()
        os.environ.update(saved)


def source(path):
    with open(path) as f:
        return f.read()


# sona-settings: what it hands to programs that play sounds by name
# (libcanberra, through xsettingsd).
SETTINGS = os.path.join(ROOT, "sona-tools", "sona-settings")
s = functions(SETTINGS, {"april_today", "sound_theme_now"})
check("sona-settings on 04-01 hands out sona-april",
      with_env("04-01", s["sound_theme_now"], "testpack"), "sona-april")
for day in ("03-31", "04-02", "10-04"):
    check(f"sona-settings on {day} hands out the chosen pack",
          with_env(day, s["sound_theme_now"], "testpack"), "testpack")
check("sona-settings without the April theme keeps the chosen pack",
      with_env("04-01", lambda: (os.environ.update(XDG_DATA_DIRS=PACK),
                                 s["sound_theme_now"]("testpack"))[1]), "testpack")
text = source(SETTINGS)
check("sona-settings uses it for the sound theme",
      'Net/SoundThemeName "{sound_theme_now(g("sound", "theme-name"))}"' in text, True)
check("sona-settings still hands on the Event sounds switch",
      'Net/EnableEventSounds {int(bool(g("sound", "event-sounds")))}' in text, True)
check("sona-settings changes back by itself when the day changes",
      "elif april_today() != self.april:" in text, True)

# The Talking Clock's chimes, and the sound card chooser's chime.
for name, fn in (("sona-clock", "april_moo"), ("sona-sound", "april_moo")):
    path = os.path.join(ROOT, "sona-tools", name)
    m = functions(path, {fn})
    got = with_env("04-01", m[fn])
    check(f"{name} on 04-01 picks a moo", bool(got) and is_moo(got), True)
    for day in ("03-31", "04-02"):
        check(f"{name} on {day} picks nothing", with_env(day, m[fn]), None)
check("the clock's chimes use it",
      "play(april_moo() or path or chime_file(minute, now.hour))"
      in source(os.path.join(ROOT, "sona-tools", "sona-clock")), True)
check("the sound card chooser's chime uses it",
      '"-d", name, april_moo() or CHIME]'
      in source(os.path.join(ROOT, "sona-tools", "sona-sound")), True)

# Sona Manager does not offer the April theme as a pack.
m = functions(os.path.join(ROOT, "sona-tools", "sona"), {"sound_packs"})
packs = with_env("03-31", m["sound_packs"])
check("Sona Manager offers the test pack", ("testpack", "Test pack") in packs, True)
check("Sona Manager does not offer sona-april",
      any(n == "sona-april" for n, _ in packs), False)


# ---------- dictation's sounds (dictate.nix) ----------

nix = source(os.path.join(ROOT, "dictate.nix"))
start = nix.index("    say() {\n")
end = nix.index("\n    }\n", start) + len("\n    }\n")
say = nix[start:end].replace("''${", "${")
script = write(os.path.join(TMP, "say.sh"),
               "#!/usr/bin/env bash\nset -eu\nkind=$1\nloud=100\nsounds=/beeps\n"
               "soft=/soft\n" + say + "say start\nwait\n", 0o755)


def dictation(date, kind="beeps"):
    subprocess.run(["bash", script, kind], env=env(date), timeout=30, check=False)
    return played()


got = dictation("04-01")
check("dictation on 04-01 plays a moo", len(got) == 1 and is_moo(got[0]), True)
check("dictation on 03-31 plays its own beep", dictation("03-31"), ["/beeps/start.wav"])
check("dictation's sounds switched off stay off on 04-01", dictation("04-01", "off"), [])


# ---------- the moos themselves ----------

def ogg_seconds(path):
    with open(path, "rb") as f:
        data = f.read()
    i = data.index(b"\x01vorbis")
    rate = struct.unpack_from("<I", data, i + 12)[0]
    last = data.rindex(b"OggS")
    granule = struct.unpack_from("<q", data, last + 6)[0]
    return granule / rate


check("there are a few moos", len(MOOS) >= 3, True)
for f in MOOS:
    secs = ogg_seconds(os.path.join(APRIL, f))
    check(f"{f} is short ({secs:.2f} s)", 0.5 < secs <= 1.6, True)
sources = source(os.path.join(APRIL, "SOURCES.txt"))
for f in MOOS:
    check(f"{f} has its source written down", f in sources, True)
check("their licence is written down", "publicdomain/zero/1.0" in sources, True)


if failures:
    print("\n".join(failures))
    print(f"april-test: {len(failures)} of {count} checks failed")
    sys.exit(1)
print(f"april-test: all {count} checks passed")
