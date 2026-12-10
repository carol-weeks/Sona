# checks/apple-web-test.py: tests Sona Media Center's Apple Music player
# (AppleWeb): songs play in Apple's own web player, in a Firefox window,
# driven through Firefox's remote control (WebDriver BiDi). Here a
# stand-in "firefox" answers the remote control the way Apple's player
# does, so no browser and no internet are needed.
#
#     python3 checks/apple-web-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python with
# the websockets package (Sona Media Center needs it too).

import atexit
import importlib.machinery
import importlib.util
import json
import os
import queue
import shutil
import signal
import stat
import sys
import tempfile
import threading
import time

try:
    import websockets.sync.server  # noqa: F401
except ImportError:
    print("skip  Python's websockets package isn't here")
    sys.exit(0)

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="apple-web-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["LANG"] = "en_US.UTF-8"
LOG = os.path.join(scratch, "firefox.log")
os.environ["FAKE_FIREFOX_LOG"] = LOG

# The stand-in Firefox: Apple's player as a little state machine.
FAKE = os.path.join(scratch, "firefox")
with open(FAKE, "w") as f:
    f.write(f"#!{sys.executable}\n" + r'''
import json, os, re, sys
from websockets.sync.server import serve
args = sys.argv[1:]
port = int(args[args.index("--remote-debugging-port") + 1])
log = open(os.environ["FAKE_FIREFOX_LOG"], "a", buffering=1)
log.write("ARGS " + json.dumps(args) + "\n")
st = {"auth": False, "state": 0, "position": 0.0, "duration": 30.0, "ids": [], "index": 0, "volume": 0.5,
      "mix": -1, "autoplay": True}
NAMES = {"11": "Eleven", "12": "Twelve", "13": "Thirteen"}

def status():
    ids, i = st["ids"], st["index"]
    song = ids[i] if ids else ""
    return json.dumps({"ready": True, "auth": st["auth"], "state": st["state"],
                       "position": st["position"], "duration": st["duration"] if ids else 0,
                       "volume": st["volume"], "id": song, "name": NAMES.get(song, ""),
                       "artist": "The Testers" if song else "", "album": "Tests" if song else "",
                       "index": i, "count": len(ids), "mix": st["mix"],
                       "autoplay": st["autoplay"]})

def evaluate(expr):
    log.write("JS " + expr.replace("\n", " ") + "\n")
    if "__sonaMix = " in expr:
        # The smooth-endings watcher: only its fade is kept here (its
        # workings are tried in a real JavaScript engine, in
        # checks/apple-mix-test.js).
        st["mix"] = float(re.search(r"\((-?[\d.]+)\)$", expr).group(1))
        return "ok"
    if "nowPlayingItemIndex" in expr:
        return status()
    if "autoplayEnabled = " in expr:
        st["autoplay"] = "= true" in expr
        return "ok"
    if "playNext" in expr or "playLater" in expr:
        new = json.loads(re.search(r"songs: (\[.*?\])", expr).group(1))
        at = st["index"] + 1 if "playNext" in expr else len(st["ids"])
        st["ids"][at:at] = new
        return "ok"
    if "setQueue" in expr:
        st["ids"] = json.loads(re.search(r"songs: (\[.*?\])", expr).group(1))
        m = re.search(r"changeToMediaAtIndex\((\d+)\)", expr)
        st["index"], st["position"], st["state"] = int(m.group(1)) if m else 0, 0.0, 2
    elif "skipToNextItem" in expr:
        st["index"] = min(st["index"] + 1, len(st["ids"]) - 1); st["position"] = 0.0
    elif "skipToPreviousItem" in expr:
        st["index"] = max(st["index"] - 1, 0); st["position"] = 0.0
    elif "seekToTime(Math.max" in expr:
        st["position"] += float(re.search(r"\+ (-?[\d.]+)\)\)\)", expr).group(1))
        if st["position"] >= st["duration"]:
            if st["index"] + 1 >= len(st["ids"]):
                st["state"], st["position"] = 10, 0.0
            else:
                st["index"] += 1; st["position"] = 0.0
    elif "seekToTime(0)" in expr:
        st["position"] = 0.0
    elif "m.volume" in expr:
        st["volume"] = min(1, max(0, st["volume"] + float(re.search(r", (-?[\d.]+)\)$", expr).group(1))))
    elif "unauthorize" in expr:
        st["auth"] = False
    elif "authorize" in expr:
        st["auth"] = True
    elif ".stop()" in expr:
        st["state"] = 4
    elif "pause()" in expr:
        st["state"] = 3
    elif "play()" in expr:
        st["state"] = 2
    return "ok"

sessions = []

def handler(ws):
    for raw in ws:
        msg = json.loads(raw)
        method, params, result = msg["method"], msg.get("params") or {}, {}
        log.write("CALL " + method + "\n")
        if method == "session.new":
            if sessions:
                ws.send(json.dumps({"type": "error", "id": msg["id"], "error": "session not created",
                                    "message": "Maximum number of active sessions"}))
                continue
            sessions.append(1)
            result = {"sessionId": "s1", "capabilities": {}}
        elif method == "session.end":
            sessions.clear()
        elif method == "browsingContext.getTree":
            result = {"contexts": [{"context": "c1", "url": "https://music.apple.com/us/home"}]}
        elif method == "script.evaluate":
            value = evaluate(params["expression"])
            result = {"type": "success", "realm": "r", "result": {"type": "string", "value": value}}
        ws.send(json.dumps({"type": "success", "id": msg["id"], "result": result}))

with serve(handler, "127.0.0.1", port) as server:
    server.serve_forever()
''')
os.chmod(FAKE, 0o755)

loader = importlib.machinery.SourceFileLoader(
    "media_center", os.path.join(top, "sona-media-center", "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)

failed = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failed.append(what)


class FakeGLib:
    """Just enough of GLib: idle_add and child_watch_add, run by pump()."""
    PRIORITY_DEFAULT = 0

    def __init__(self):
        self.calls = queue.Queue()

    def idle_add(self, fn, *args):
        self.calls.put(lambda: fn(*args))

    def child_watch_add(self, _priority, pid, fn):
        def wait():
            _, status = os.waitpid(pid, 0)
            self.calls.put(lambda: fn(pid, status))
        threading.Thread(target=wait, daemon=True).start()


glib = FakeGLib()
events = []


def on_event(lib, kind, data):
    events.append((kind, data))


def wait_for(kind, test=lambda d: True, timeout=20):
    """Run what GLib would run until an event of this kind comes."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for i, (k, d) in enumerate(events):
            if k == kind and test(d):
                del events[:i + 1]
                return d, True
        try:
            glib.calls.get(timeout=0.2)()
        except queue.Empty:
            pass
    return None, False


def js_log():
    with open(LOG) as f:
        return f.read()


# ----- the pieces -----
check("each song's link is its Apple Music address",
      mc.apple_song_link("1474815898", "us") == "https://music.apple.com/us/song/1474815898")
check("no link for something that isn't a song number", mc.apple_song_link("x1") == "")
js = mc.apple_play_js(["11", "12", "x13';alert(1)//"], 9)
check("only song numbers reach Apple's page", '["11", "12"]' in js and "alert" not in js)
check("the place to start is kept inside the songs", "changeToMediaAtIndex(1)" in js)
try:
    mc.apple_play_js(["abc"], 0)
    refused = False
except ValueError:
    refused = True
check("nothing to play is refused", refused)
prefs = mc.apple_prefs_text()
check("Firefox may play protected media (Widevine)",
      'user_pref("media.eme.enabled", true);' in prefs
      and 'user_pref("media.gmp-widevinecdm.enabled", true);' in prefs)
check("the keyboard's music keys are left to Sona Media Center",
      'user_pref("media.hardwaremediakeys.enabled", false);' in prefs)

# ----- the player, against the stand-in -----
lib = mc.AppleWeb(glib, on_event, program=FAKE)
signed, ok = wait_for("ready")
check("Apple's player gets ready", ok and signed is False)
args = json.loads(js_log().split("ARGS ", 1)[1].split("\n", 1)[0])
check("Firefox runs with a profile of its own, apart from everyday Firefox",
      "--no-remote" in args and args[args.index("--profile") + 1] == mc.APPLE_PROFILE)
check("it opens Apple Music in the computer's country",
      args[-1] == "https://music.apple.com/us/home")
check("the profile is readable only by you",
      stat.S_IMODE(os.stat(mc.APPLE_PROFILE).st_mode) == 0o700)
with open(os.path.join(mc.APPLE_PROFILE, "user.js")) as f:
    check("its settings are written in the profile", f.read() == prefs)

lib.play(["11", "12", "13"], 1)
song, ok = wait_for("song")
check("playing from the second song starts it",
      ok and song["id"] == "12" and song["name"] == "Twelve" and song["by"] == "The Testers"
      and song["index"] == 1 and song["count"] == 3)
lib.pause()
paused, ok = wait_for("paused")
check("pause pauses", ok and paused is True and lib.paused)
lib.pause()
paused, ok = wait_for("paused")
check("and again carries on", ok and paused is False)
check("next song isn't the last", lib.next_song() is None)
song, ok = wait_for("song")
check("next song plays the next", ok and song["id"] == "13")
time.sleep(1.5)
check("at the last song, next says so", lib.next_song() == "This is the last song.")
check("near a song's start, previous goes back a song", lib.previous_song() is None)
song, ok = wait_for("song")
check("and the one before plays", ok and song["id"] == "12")
lib.volume(5)
lib.sign_in()
signed, ok = wait_for("signed_in")
check("signing in is noticed", ok and signed is True)
check("louder turns Apple's volume up", "MusicKit.getInstance(), 0.05)" in js_log())
lib.add(["21", "22"], "next")
lib.add(["23"], "later")
time.sleep(1.5)
check("Play next and Add to queue reach Apple's queue",
      "m.playNext({songs: [\"21\", \"22\"]})" in js_log()
      and "m.playLater({songs: [\"23\"]})" in js_log() and lib.count == 6)
check("adding songs doesn't stop the song playing", lib.active and lib.song == "12")
check("Crossfade off: the watcher is put in, idle", "})(0.0)" in js_log())
check("Apple's Autoplay is turned off at first", "m.autoplayEnabled = false" in js_log())
lib.set_autoplay(True)
time.sleep(1.5)
check("the switch turns Autoplay on", "m.autoplayEnabled = true" in js_log())
lib.set_autoplay(False)
lib.set_mix(6)
time.sleep(1.5)
check("Crossfade on reaches Apple's page", "})(6.0)" in js_log())
lib.next_song()
song, ok = wait_for("song")
check("Play next's song comes right after", ok and song["id"] == "21")
lib.play(["11", "12", "13"], 1)
_, ok = wait_for("song", lambda d: d["id"] == "12")
lib.seek(1000)
song, ok = wait_for("song")
check("the end of a song goes on to the next", ok and song["id"] == "13")
time.sleep(1.5)
lib.seek(1000)
_, ok = wait_for("finished")
check("the end of the last song is the end", ok and not lib.active)
lib.speed(1)
words, ok = wait_for("message")
check("faster and slower say they can't be done", ok and "can't" in words)
lib.sign_out()
signed, ok = wait_for("signed_in")
check("signing out is noticed", ok and signed is False)
lib.stop(now=True)
words, ok = wait_for("ended")
check("closing the window closes Apple Music's, saying nothing",
      ok and words is None and lib.proc.poll() is not None)

# Closed by you: said.
lib = mc.AppleWeb(glib, on_event, program=FAKE)
_, ok = wait_for("ready")
os.kill(lib.proc.pid, signal.SIGTERM)
words, ok = wait_for("ended")
check("the Apple Music window closed by hand is said", ok and "closed" in (words or ""))

which = mc.shutil.which
mc.shutil.which = lambda name: None
try:
    mc.AppleWeb(glib, on_event)
    missing = False
except mc.AppleWebError as e:
    missing = "Firefox isn't installed" in str(e)
finally:
    mc.shutil.which = which
check("without Firefox, it says so", missing)

# ----- the window: Play next, Add to queue, Crossfade -----
# The window's own code, without GTK, a display or a screen reader (as in
# checks/free-sources-test.py): idle callbacks run when dispatch() says.
import types
from unittest.mock import Mock, patch

callbacks = queue.Queue()


class BaseWindow:
    pass


class StopBeforeWindow(Exception):
    pass


masks = types.SimpleNamespace(CONTROL_MASK=4, SHIFT_MASK=1, MOD1_MASK=8)
gdk = types.SimpleNamespace(ModifierType=masks, keyval_name=lambda v: v)
gi = types.ModuleType("gi")
gi.require_version = lambda *a: None
repository = types.ModuleType("gi.repository")
repository.Gtk = types.SimpleNamespace(Window=BaseWindow)
repository.Gdk, repository.Gio = gdk, None
repository.GLib = types.SimpleNamespace(idle_add=lambda f, *a: callbacks.put((f, a)))
try:
    with patch.dict(sys.modules, {"gi": gi, "gi.repository": repository}), \
            patch.object(mc, "tidy_temp", side_effect=StopBeforeWindow):
        mc.run_gui()
except StopBeforeWindow:
    pass
window_class, = BaseWindow.__subclasses__()


def dispatch():
    f, args = callbacks.get(timeout=5)
    return f(*args)


class FakeApple:
    def __init__(self, active):
        self.active, self.gone, self.ready = active, False, True
        self.added, self.played, self.mix = [], [], None

    def add(self, ids, where):
        self.added.append((ids, where))

    def play(self, ids, index):
        self.played.append((ids, index))

    def set_mix(self, secs):
        self.mix = secs


said = []
win = window_class.__new__(window_class)
win.say = lambda text, **kw: said.append(text)
win.status, win.stop, win.am_list, win.tabs = Mock(), Mock(), Mock(), Mock()
SONG = {"kind": "song", "id": "11", "title": "Eleven, by The Testers", "name": "Eleven"}
ALBUM = {"kind": "album", "id": "99", "title": "Tests"}


def select(item):
    win.am_list.get_selected_row.return_value = types.SimpleNamespace(item=item) if item else None


select(None)
win.apple = win.player = None
win.apple_add("next")
check("Play next with nothing selected says what to do",
      said[-1] == "Select a song or an album first.")

playing = FakeApple(active=True)
win.apple = win.player = playing
select(SONG)
win.apple_add("next")
check("Play next adds the song after the one playing",
      playing.added[-1] == (["11"], "next") and said[-1] == "Eleven, by The Testers plays next.")
win.apple_add("later")
check("Add to queue adds it at the end",
      playing.added[-1] == (["11"], "later")
      and said[-1] == "Eleven, by The Testers added to the end of the queue.")

select(ALBUM)
with patch.object(mc, "apple_album", return_value=[{"id": "31", "name": "A"}, {"id": "32", "name": "B"}]):
    win.apple_add("next")
    dispatch()
check("Play next on an album adds all its songs",
      playing.added[-1] == (["31", "32"], "next") and said[-1] == "Tests (2 songs) plays next.")

with patch.object(mc, "apple_album", side_effect=OSError("no network")):
    win.apple_add("later")
    dispatch()
check("an album that can't be fetched is said", said[-1].startswith("Apple Music couldn't be reached"))

idle = FakeApple(active=False)
win.apple, win.player = idle, None
win.apple_start = lambda: idle
select(SONG)
win.apple_add("later")
check("with nothing from Apple Music playing, the song plays now",
      idle.played == [(["11"], 0)] and not idle.added and win.player is idle
      and "plays now" in said[-1])

win.apple, win.player = playing, playing
win.tabs.get_visible_child_name.return_value = "applemusic"
n = len(playing.added)
win.show_next()
check("Control+Shift+N on the Apple Music page is Play next",
      len(playing.added) == n + 1 and playing.added[-1][1] == "next")
win.apple_copy = Mock()
win.on_free_key = Mock(return_value=False)
win.on_apple_key(types.SimpleNamespace(keyval="E", state=masks.CONTROL_MASK | masks.SHIFT_MASK))
check("Control+Shift+E in the list is Add to queue", playing.added[-1][1] == "later")
win.on_apple_key(types.SimpleNamespace(keyval="c", state=masks.CONTROL_MASK))
check("Control+C still copies the link", win.apple_copy.called)

win.prefs, win.crossfade_items, win.crossfade_syncing = {}, [], False
with patch.object(mc, "save_json"):
    win.crossfade_set(6)
check("Crossfade reaches the Apple Music player, and says so",
      playing.mix == 6 and "Apple Music" in said[-1])
with patch.object(mc, "save_json"):
    win.crossfade_set(0)
check("Crossfade off reaches it too", playing.mix == 0)

playing.set_autoplay = Mock()
with patch.object(mc, "save_json") as saved:
    win.apple_autoplay_toggled(Mock(get_active=Mock(return_value=True)))
check("the Autoplay switch on: kept, sent to Apple's player, and said",
      win.prefs["apple_autoplay"] is True and saved.called
      and playing.set_autoplay.call_args.args == (True,) and said[-1].startswith("Autoplay on"))
with patch.object(mc, "save_json"):
    win.apple_autoplay_toggled(Mock(get_active=Mock(return_value=False)))
check("the Autoplay switch off: the music stops when the queue ends",
      playing.set_autoplay.call_args.args == (False,)
      and said[-1] == "Autoplay off: the music stops after the last song in the queue.")

# The smooth-endings watcher itself, in a real JavaScript engine.
node = shutil.which("node")
if node:
    for name, text in (("mix.js", mc.apple_mix_js(4)),
                       ("vol.js", mc.APPLE_VOLUME_JS.replace("%STEP%", "0.1")),
                       ("status.js", mc.APPLE_STATUS_JS)):
        with open(os.path.join(scratch, name), "w") as f:
            f.write(text)
    import subprocess
    run = subprocess.run([node, os.path.join(top, "checks", "apple-mix-test.js"), scratch],
                         capture_output=True, text=True)
    print(run.stdout + run.stderr, end="")
    check("Apple Music's smooth endings work (checks/apple-mix-test.js)",
          run.returncode == 0)
else:
    print("skip  smooth endings: node isn't here")
if failed:
    print(f"\n{len(failed)} failed.")
    sys.exit(1)
print("\nAll passed.")
