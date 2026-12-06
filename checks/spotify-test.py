# checks/spotify-test.py: tests the part of Sona Media Center that plays
# Spotify through go-librespot, against stand-ins for go-librespot and for
# Spotify's Web API that run inside this test.
#
#     python3 checks/spotify-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# Nothing here talks to Spotify: the stand-ins listen on this computer
# alone (127.0.0.1), and nothing outside a scratch folder is read or
# written.
#
# The same file is the stand-ins, for trying the window by hand:
#     python3 checks/spotify-test.py --be-go-librespot --config_dir DIR
#     python3 checks/spotify-test.py --be-web-api PORT
# The go-librespot stand-in reads SPOTIFY_STANDIN: "premium" (the
# default), "free" (Spotify turns the account away) or "expire" (the sign
# in code runs out); SPOTIFY_STANDIN_APPROVE is how many seconds "you"
# take to agree on Spotify's page (2 if not set).
#
# Why it matters: the sign in must be yours alone, a free account or a
# sign in that ran out must be said in words a person can act on, a list
# must play on by itself and stop at its end, and the player must never
# be left running.

import http.server
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse

DURATION = 2000      # every stand-in song lasts two seconds
SONGS = {
    "spotify:track:t1": ("Dancing Queen", ["ABBA"], "Arrival"),
    "spotify:track:t2": ("Money, Money, Money", ["ABBA"], "Arrival"),
    "spotify:track:t3": ("Take On Me", ["a-ha"], "Hunting High and Low"),
}
CONTEXTS = {
    "spotify:album:a1": ["spotify:track:t1", "spotify:track:t2"],
    "spotify:artist:r1": ["spotify:track:t1", "spotify:track:t2"],
    "spotify:playlist:p1": ["spotify:track:t3", "spotify:track:t1"],
    "spotify:collection:tracks": ["spotify:track:t2", "spotify:track:t3"],
    "spotify:user:standin-user:collection": ["spotify:track:t2", "spotify:track:t3"],
}


def song(uri):
    if uri in SONGS:
        name, artists, album = SONGS[uri]
    else:
        name, artists, album = f"Song {uri.rsplit(':', 1)[-1]}", ["The Band"], "Fillers"
    # How go-librespot says the song is coded (its status since 0.10.6).
    return {"uri": uri, "name": name, "artist_names": artists, "album_name": album,
            "duration": DURATION, "format": "OGG_VORBIS_320", "codec": "vorbis",
            "bitrate": 320}


# ---------- the stand-in for go-librespot ----------

def be_go_librespot(args):
    folder = args[args.index("--config_dir") + 1]
    config = open(os.path.join(folder, "config.yml")).read()
    port = int(re.search(r"^  port: (\d+)$", config, re.M).group(1))
    mode = os.environ.get("SPOTIFY_STANDIN", "premium")
    approve = float(os.environ.get("SPOTIFY_STANDIN_APPROVE", "2"))
    state_path = os.path.join(folder, "state.json")
    lock = threading.Lock()
    s = {"ready": False, "code": None, "order": [], "index": 0, "playing": False,
         "paused": False, "offset": 0.0, "since": 0.0, "volume": 50, "context": None,
         "tokens": 0, "listed": {}}
    print('time="now" level=info msg="running go-librespot 0.10.6 (stand-in)"', flush=True)

    def log(method, path, body):
        with open(os.path.join(folder, "requests.jsonl"), "a") as f:
            f.write(json.dumps({"method": method, "path": path, "body": body}) + "\n")

    def sign_in():
        try:
            creds = json.load(open(state_path)).get("credentials") or {}
        except (OSError, ValueError):
            creds = {}
        if creds.get("username"):
            time.sleep(0.3)
            s["ready"] = True
            return
        s["code"] = {"url": "https://spotify.com/pair?code=ABC123", "code": "ABC123",
                     "expires_at": "2026-12-06T12:00:00Z"}
        print('time="now" level=info msg="to complete authentication visit '
              'https://spotify.com/pair?code=ABC123 and, if prompted, enter code ABC123"',
              flush=True)
        time.sleep(approve)
        s["code"] = None
        if mode == "expire":
            print('time="now" level=fatal msg="failed running app" error="failed exchanging '
                  'device code: oauth2: \\"expired_token\\""', flush=True)
            os._exit(1)
        if mode == "free":
            print('time="now" level=fatal msg="failed running app" error="failed authenticating '
                  'accesspoint with device authorization: accesspoint login failed: '
                  'PremiumAccountRequired "', flush=True)
            os._exit(1)
        fd = os.open(state_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"device_id": "x", "credentials": {"username": "standin-user",
                                                          "data": "c2VjcmV0"}}, f)
        s["ready"] = True

    def position():
        """Where playing is, moving on to the next song at the end of one."""
        while s["playing"] and not s["paused"]:
            pos = s["offset"] + (time.monotonic() - s["since"]) * 1000
            if pos < DURATION:
                return pos
            s["index"] += 1
            s["offset"], s["since"] = 0.0, time.monotonic() - (pos - DURATION) / 1000
            if s["index"] >= len(s["order"]):
                s["playing"] = False
        return s["offset"]

    class Api(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def answer(self, data=None, status=200):
            body = b"" if data is None else json.dumps(data).encode()
            self.send_response(204 if data is None and status == 200 else status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query)
            with lock:
                if url.path == "/":
                    return self.answer({"playback_ready": s["ready"]})
                if url.path == "/auth/code":
                    return self.answer(s["code"])
                if not s["ready"]:
                    return self.answer(None)
                if url.path == "/status":
                    pos = position()
                    track = None
                    if s["playing"]:
                        track = dict(song(s["order"][s["index"]]), position=int(pos))
                    return self.answer({
                        "username": "standin-user", "stopped": not s["playing"],
                        "paused": s["paused"] and s["playing"], "buffering": False,
                        "volume": s["volume"], "volume_steps": 100,
                        "context_uri": s["context"], "track": track})
                if url.path == "/library/playlists":
                    return self.answer({"total": 2, "offset": 0, "limit": 500, "items": [
                        {"uri": "spotify:playlist:p1", "name": "Road trip", "length": 2,
                         "owner_username": "standin-user", "folder": []},
                        {"uri": "spotify:playlist:p2", "name": "Discover Weekly", "length": 30,
                         "owner_username": "spotify", "folder": ["Made for you"]}]})
                if url.path == "/library/albums":
                    return self.answer({"total": 1, "offset": 0, "limit": 500, "items": [
                        {"uri": "spotify:album:a1", "name": "Arrival",
                         "artist_names": ["ABBA"], "year": 1976}]})
                if url.path == "/library/artists":
                    return self.answer({"total": 0, "offset": 0, "limit": 500, "items": []})
                if url.path == "/context/tracks":
                    uri = q["uri"][0]
                    if uri not in CONTEXTS:
                        return self.answer({}, 400)
                    # Gathered in the background: not ready the first time,
                    # names missing the second, all there the third.
                    seen = s["listed"][uri] = s["listed"].get(uri, 0) + 1
                    uris = CONTEXTS[uri]
                    tracks = [{"uri": u, "track": song(u) if seen >= 3 or n == 0 else None}
                              for n, u in enumerate(uris)]
                    return self.answer({"uri": uri, "ready": seen >= 2,
                                        "length": len(uris) if seen >= 2 else 0,
                                        "cached": sum(1 for t in tracks if t["track"])
                                        if seen >= 2 else 0,
                                        "tracks": tracks if seen >= 2 else []})
            self.answer({}, 404)

        def do_POST(self):
            url = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw) if raw.strip() else {}
            log("POST", url.path, body)
            with lock:
                if not s["ready"]:
                    return self.answer(None)
                p = url.path
                if p == "/token":
                    s["tokens"] += 1
                    return self.answer({"token": f"token-{s['tokens']}"})
                if p == "/player/play":
                    uri = body.get("uri", "")
                    if "bad" in uri:
                        s["playing"] = False      # can't be played: it never starts
                        return self.answer(None)
                    order = CONTEXTS.get(uri, [uri])
                    s["order"], s["context"] = order, uri
                    skip = body.get("skip_to_uri")
                    s["index"] = order.index(skip) if skip in order else 0
                    s["playing"], s["paused"] = True, False
                    s["offset"], s["since"] = 0.0, time.monotonic()
                elif p == "/player/pause" and s["playing"]:
                    s["offset"] = position()
                    s["paused"] = True
                elif p == "/player/resume" and s["playing"]:
                    s["paused"], s["since"] = False, time.monotonic()
                elif p == "/player/next" and s["playing"]:
                    s["index"] += 1
                    s["offset"], s["since"] = 0.0, time.monotonic()
                    if s["index"] >= len(s["order"]):
                        s["playing"] = False
                elif p == "/player/seek" and s["playing"]:
                    pos = position() + body["position"] if body.get("relative") \
                        else body["position"]
                    s["offset"], s["since"] = max(0, pos), time.monotonic()
                elif p == "/player/volume":
                    s["volume"] = max(0, min(100, s["volume"] + body["volume"]
                                             if body.get("relative") else body["volume"]))
            self.answer(None)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Api)
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
    threading.Thread(target=sign_in, daemon=True).start()
    print(f'time="now" level=info msg="api server listening on 127.0.0.1:{port}"', flush=True)
    server.serve_forever()


# ---------- the stand-in for Spotify's Web API ----------

WEB = {"searches": 0}


def web_answer(words, kinds, limit, offset):
    fillers = [{"uri": f"spotify:track:f{n}", "name": f"Song f{n}",
                "artists": [{"name": "The Band"}], "album": {"name": "Fillers"}}
               for n in range(22)]
    tracks = [{"uri": u, "name": SONGS[u][0], "artists": [{"name": a} for a in SONGS[u][1]],
               "album": {"name": SONGS[u][2]}} for u in SONGS] + fillers
    everything = {
        "track": tracks,
        "album": [{"uri": "spotify:album:a1", "name": "Arrival", "artists": [{"name": "ABBA"}],
                   "release_date": "1976-10-11"}],
        "artist": [{"uri": "spotify:artist:r1", "name": "ABBA"}],
        # Spotify leaves empty places in its lists, and has lately called a
        # playlist's songs "items".
        "playlist": [None, {"uri": "spotify:playlist:p1", "name": "Road trip",
                            "owner": {"display_name": "Someone"}, "items": {"total": 2}}],
    }
    if words == "nothing":
        everything = {k: [] for k in everything}
    return {k + "s": {"items": everything[k][offset:offset + limit],
                      "total": len(everything[k])} for k in kinds}


class WebApi(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        if url.path != "/v1/search":
            return self.reply(404, {})
        WEB["searches"] += 1
        # The first token handed out is taken to have run out already.
        if token in ("", "token-1"):
            return self.reply(401, {"error": {"status": 401, "message": "expired"}})
        if q.get("q") == "busy":
            return self.reply(429, {}, [("Retry-After", "30")])
        self.reply(200, web_answer(q.get("q"), q["type"].split(","), int(q.get("limit", 20)),
                                   int(q.get("offset", 0))))

    def reply(self, status, data, headers=()):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


if len(sys.argv) > 1 and sys.argv[1] == "--be-go-librespot":
    be_go_librespot(sys.argv)
    sys.exit(0)
if len(sys.argv) > 1 and sys.argv[1] == "--be-web-api":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), WebApi).serve_forever()
    sys.exit(0)


# ---------- the checks ----------

import atexit  # noqa: E402
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import tempfile  # noqa: E402

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else
                      os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="spotify-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["XDG_RUNTIME_DIR"] = scratch
os.environ.pop("PULSE_SINK", None)
os.environ["SPOTIFY_STANDIN_APPROVE"] = "1"
standin = os.path.join(scratch, "go-librespot")
with open(standin, "w") as f:
    f.write(f"#!/bin/sh\nexec {sys.executable} {os.path.abspath(__file__)} --be-go-librespot \"$@\"\n")
os.chmod(standin, 0o755)
os.environ["SONA_MEDIA_LIBRESPOT"] = standin
web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), WebApi)
threading.Thread(target=web.serve_forever, daemon=True).start()
os.environ["SONA_MEDIA_SPOTIFY_WEB"] = f"http://127.0.0.1:{web.server_port}/v1"

loader = importlib.machinery.SourceFileLoader(
    "media_center", os.path.join(top, "sona-media-center", "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)
mc.SPOTIFY_START_WAIT = 4
mc.SPOTIFY_LIST_WAIT = 10

failed = []


def check(what, ok):
    print(("ok      " if ok else "FAILED  ") + what)
    if not ok:
        failed.append(what)


def raises(kind, work):
    try:
        work()
    except kind as e:
        return str(e)
    return None


class FakeGLib:
    """Just enough of GLib for the player: what it hands to the window's
    loop is kept, and run by pump(), here in the test's own thread."""
    PRIORITY_DEFAULT = 0

    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()

    def idle_add(self, fn, *args):
        with self.lock:
            self.calls.append((fn, args))

    def child_watch_add(self, _priority, pid, fn):
        def wait(proc_of=lambda: next(p for p in procs if p.pid == pid)):
            proc = proc_of()
            while proc.poll() is None:
                time.sleep(0.05)
            self.idle_add(fn, pid, proc.returncode << 8 if proc.returncode >= 0 else 0)
        threading.Thread(target=wait, daemon=True).start()

    def pump(self):
        with self.lock:
            calls, self.calls = self.calls, []
        for fn, args in calls:
            fn(*args)


procs = []
_popen = mc.subprocess.Popen


def remembered_popen(*a, **k):
    p = _popen(*a, **k)
    procs.append(p)
    return p


mc.subprocess.Popen = remembered_popen
glib = FakeGLib()
events = []


def on_event(lib, kind, data):
    events.append((kind, data))


def wait_for(kind, seconds=10, after=0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        glib.pump()
        for n, (k, d) in enumerate(events[after:], after):
            if k == kind:
                return n, d
        time.sleep(0.05)
    return None, None


def requests(lib_folder=None):
    try:
        with open(os.path.join(mc.SPOTIFY_DIR, "requests.jsonl")) as f:
            return [json.loads(line) for line in f]
    except OSError:
        return []


# ----- go-librespot's settings -----
conf = mc.spotify_config(41234, 'odd "sink" name')
check("the settings name the port and the sound output, safely quoted",
      "  port: 41234\n" in conf and 'audio_device: "odd \\"sink\\" name"' in conf)
check("the settings keep it to this computer, without its own music keys or autoplay",
      "address: 127.0.0.1" in conf and "zeroconf_enabled: false" in conf
      and "mpris_enabled: false" in conf and "disable_autoplay: true" in conf
      and "type: device_auth" in conf)
check("the settings ask for the best sound Spotify gives other players, and not FLAC "
      "(which would stop go-librespot from starting)",
      "\nbitrate: 320\n" in conf and "flac" not in conf.lower().replace("(flac)", ""))

# ----- the quality, in words -----
check("320 kilobits of Ogg Vorbis is said as such",
      mc.spotify_quality({"codec": "vorbis", "bitrate": 320}) ==
      "320 kilobits a second, Ogg Vorbis")
check("a lossless song, should Spotify ever send one, is said as lossless",
      mc.spotify_quality({"codec": "flac", "bitrate": None}) == "FLAC, lossless")
check("a status that doesn't say gives nothing",
      mc.spotify_quality({}) == "" and mc.spotify_quality(None) == "")

# ----- why it stopped, in plain words -----
said, forget = mc.spotify_trouble('level=fatal msg="failed running app" error="accesspoint '
                                  'login failed: PremiumAccountRequired "')
check("no Premium is said plainly, and the sign in is forgotten",
      said == mc.SPOTIFY_NO_PREMIUM and forget)
said, forget = mc.spotify_trouble('level=fatal msg="x" error="BadCredentials"')
check("a sign in Spotify no longer takes means signing in again",
      "Sign in again" in said and forget)
said, forget = mc.spotify_trouble('level=fatal error="failed exchanging device code"')
check("a sign in code that ran out says to start again", "start again" in said and forget)
said, forget = mc.spotify_trouble('level=fatal error="dial tcp: lookup apresolve.spotify.com: '
                                  'no such host"')
check("no internet is said as such, and the sign in is kept",
      "internet connection" in said and not forget)
said, forget = mc.spotify_trouble('level=fatal error="could not lock config directory"')
check("a second window is said as such", "another Sona Media Center window" in said)
said, _ = mc.spotify_trouble('level=info msg="fine"\nlevel=error msg="weird thing" '
                             'error="went wrong"')
check("anything else gives its own words", said == "Spotify's player stopped: weird thing: "
      "went wrong")
check("a log that says nothing gives nothing", mc.spotify_trouble("level=info msg=x") ==
      (None, False))

# ----- reading the Web API's answers -----
rows = mc.spotify_search_items(web_answer("abba", ["track", "album", "artist", "playlist"],
                                          10, 0), "all")
check("a search lists songs, then albums, artists and playlists, skipping empty places",
      [r["kind"] for r in rows] == ["track"] * 10 + ["album", "artist", "playlist"])
check("a song's row says it is a song, by whom, from what",
      rows[0]["about"] == "song, by ABBA, from Arrival")
check("an album's row says its artist and year", rows[10]["about"] == "album, by ABBA, 1976")
check("a playlist's row counts its songs (Spotify's newer word for them too)",
      rows[12]["about"] == "playlist, 2 songs, by Someone")
check("rows that aren't Spotify's are dropped",
      mc.spotify_item("track", {"uri": "file:///etc/passwd", "name": "x"}) is None)

# ----- signing in -----
check("not signed in at first", mc.spotify_account() is None)
lib = mc.Librespot(glib, on_event)
n, code = wait_for("code")
check("the sign in address and code arrive while it waits",
      code == {"url": "https://spotify.com/pair?code=ABC123", "code": "ABC123"})
n, user = wait_for("ready")
check("agreeing on Spotify's page signs in", user == "standin-user" and lib.ready)
check("the sign in is kept, and found again", mc.spotify_account() == "standin-user")
mode = stat.S_IMODE(os.stat(mc.SPOTIFY_DIR).st_mode)
check("its folder is yours alone", mode == 0o700)
check("its settings and its messages are yours alone",
      all(stat.S_IMODE(os.stat(os.path.join(mc.SPOTIFY_DIR, f)).st_mode) == 0o600
          for f in ("config.yml", "go-librespot.log")))

# ----- searching -----
rows = lib.search("abba", "all")
check("a search with a token that ran out gets a new one by itself",
      len(rows) == 13 and lib.token == "token-2")
rows = lib.search("abba", "track")
check("songs only: up to thirty, ten at a time",
      len(rows) == 25 and all(r["kind"] == "track" for r in rows))
check("a search with no answers is an empty list", lib.search("nothing", "all") == [])
msg = raises(mc.SpotifyError, lambda: lib.search("busy", "all"))
check("too many searches says how long to wait", msg and "Wait about 30 seconds" in msg)

# ----- your own lists -----
pl = lib.library("playlist")
check("your playlists are listed, with their songs and folders",
      [p["about"] for p in pl] == ["playlist, 2 songs",
                                   "playlist, 30 songs, made by Spotify, in the folder Made for you"])
check("your albums are listed", lib.library("album")[0]["about"] == "album, by ABBA, 1976")
check("no followed artists is an empty list", lib.library("artist") == [])
songs = lib.listing("spotify:album:a1")
check("an album's songs come in order, once Spotify has sent all the names",
      [s["name"] for s in songs] == ["Dancing Queen", "Money, Money, Money"]
      and all(s["context"] == "spotify:album:a1" for s in songs))
liked = lib.listing(mc.SPOTIFY_LIKED, "spotify:user:standin-user:collection")
check("liked songs are listed, to be played as your collection",
      liked[0]["context"] == "spotify:user:standin-user:collection")
check("something that can't be listed is said",
      raises(mc.SpotifyError, lambda: lib.listing("spotify:show:nope")) ==
      "Spotify can't list what is in that.")

# ----- playing -----
events.clear()
lib.play("spotify:album:a1", skip_to="spotify:track:t2")
n, row = wait_for("song")
check("an album plays from the song chosen", row and row["name"] == "Money, Money, Money")
check("the quality of the song playing is known, for Control+I",
      lib.quality == "320 kilobits a second, Ogg Vorbis")
check("go-librespot was asked for the album, from that song",
      {"uri": "spotify:album:a1", "skip_to_uri": "spotify:track:t2"} in
      [r["body"] for r in requests() if r["path"] == "/player/play"])
n, _ = wait_for("finished", 8)
check("the end of the album is the end: nothing plays by itself after it",
      n is not None and not lib.active)

events.clear()
lib.play_tracks(["spotify:track:t3", "spotify:track:t1"], 0)
n, first = wait_for("song")
n2, second = wait_for("song", 8, n + 1 if n is not None else 0)
check("a search's songs play one after another",
      first and second and first["name"] == "Take On Me" and second["name"] == "Dancing Queen")
n, _ = wait_for("finished", 8)
check("and stop after the last", n is not None)

events.clear()
lib.play("spotify:playlist:p1")
wait_for("song")
lib.pause()
check("pausing says so at once", events[-1] == ("paused", True) and lib.paused)
time.sleep(1.5)
glib.pump()
check("and stays paused", lib.paused and lib.active)
lib.pause()
check("carrying on says so", events[-1] == ("paused", False))
lib.volume(-5)
time.sleep(0.5)
check("the volume goes down by a step",
      {"volume": -5, "relative": True} in [r["body"] for r in requests()
                                           if r["path"] == "/player/volume"])
said = lib.next_song()
check("Control+N in a playlist asks for the next song", said == "Next song.")
os.environ["PULSE_SINK"] = "headset"
lib.play("spotify:album:a1")
time.sleep(0.5)
check("a sound output chosen in the menu is passed on before playing",
      {"device": "headset"} in [r["body"] for r in requests() if r["path"] == "/player/output"])
os.environ.pop("PULSE_SINK")
lib.stop()
time.sleep(0.5)
check("stopping pauses Spotify", requests()[-1]["path"] == "/player/pause" and not lib.active)

events.clear()
lib.play_tracks(["spotify:track:bad"], 0)
n, why = wait_for("failed", 8)
check("a song that never starts is said, not waited for for ever",
      why and "didn't start playing" in why)

events.clear()
web.shutdown()
web.server_close()
msg = raises(mc.SpotifyError, lambda: lib.search("abba", "all"))
check("no answer from Spotify is said in plain words",
      msg == "Spotify couldn't be reached. Check the internet connection and try again.")

# ----- ending -----
proc = procs[-1]
lib.stop(now=True)
check("closing the window ends go-librespot", proc.poll() is not None)
n, data = wait_for("ended", 5)
check("ended on purpose says nothing", data == (None, False))

events.clear()
started = mc.Librespot(glib, on_event)
n, _ = wait_for("ready", 5)
check("next time, the kept sign in is used without asking", n is not None and
      not any(k == "code" for k, _ in events))
started.stop(now=True)
wait_for("ended", 5)

mc.spotify_forget()
check("signing out removes everything it kept", not os.path.exists(mc.SPOTIFY_DIR))

os.environ["SPOTIFY_STANDIN"] = "free"
events.clear()
free = mc.Librespot(glib, on_event)
n, data = wait_for("ended", 8)
check("a free account is told it needs Premium, and nothing is kept",
      data == (mc.SPOTIFY_NO_PREMIUM, True) and mc.spotify_account() is None)

os.environ["SPOTIFY_STANDIN"] = "expire"
events.clear()
late = mc.Librespot(glib, on_event)
n, data = wait_for("ended", 8)
check("a sign in that wasn't finished in time is said",
      data and data[0] and "wasn't finished in time" in data[0])
check("no go-librespot is left running", all(p.poll() is not None for p in procs))

print()
if failed:
    print(f"{len(failed)} failed:")
    for what in failed:
        print("  " + what)
    sys.exit(1)
print("All the Spotify checks passed.")
