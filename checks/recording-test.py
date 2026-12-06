# checks/recording-test.py: tests Sona Media Center's recordings of the
# radio, its timed recordings, and podcasts that download by themselves,
# against small stand-ins that run inside this test.
#
#     python3 checks/recording-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# The stand-in website listens on this computer alone (127.0.0.1); no real
# station or podcast is asked. systemctl is a stand-in too, so no real
# timer is ever set: the unit files are written into a scratch folder and
# their text is checked. With ffmpeg on PATH (not inside a Nix build), real
# recordings are made from the stand-in "station" as well; without it,
# that part skips itself.
#
# Why it matters: a timed recording happens with nobody watching, so a
# mistake is only found when the programme someone wanted is not there; and
# podcasts that tidy themselves away must never remove an episode that
# hasn't been listened to.

import atexit
import datetime
import http.server
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="recording-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")

# The stand-in systemctl: it writes down what it was asked, and does nothing.
asked = os.path.join(scratch, "systemctl.log")
standin = os.path.join(scratch, "systemctl")
with open(standin, "w") as f:
    f.write(f"#!{sys.executable}\nimport sys\n"
            f"open({asked!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n")
os.chmod(standin, 0o755)
os.environ["SONA_MEDIA_SYSTEMCTL"] = standin
program = os.path.join(scratch, "sona-media-center")
with open(program, "w") as f:
    f.write("#!/bin/sh\n")
os.chmod(program, 0o755)
os.environ["SONA_MEDIA_COMMAND"] = program

failures = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


# ----- the stand-in website: a podcast feed, its episodes, a "station" -----

NOW = time.time()
feed_items = []          # (id, title, when) the feed lists, newest first
sound = {"mp3": b"", "aac": b""}


def feed_xml(base):
    items = "".join(
        f"<item><guid>{i}</guid><title>{t}</title>"
        f"<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime(w))}</pubDate>"
        f'<enclosure url="{base}/episode/{i}.mp3" type="audio/mpeg"/></item>'
        for i, t, w in feed_items)
    return f'<?xml version="1.0"?><rss><channel><title>Test Cast</title>{items}</channel></rss>'


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        if self.path == "/feed.xml":
            body = feed_xml(base).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/episode/"):
            body = b"ID3" + self.path.encode() * 50
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path in ("/station.mp3", "/station.aac"):
            # A live station: the sound comes slowly, as a stream does.
            data = sound[self.path.rsplit(".", 1)[1]]
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg" if self.path.endswith("mp3")
                             else "audio/aac")
            self.end_headers()
            try:
                for i in range(0, len(data), 2000):
                    self.wfile.write(data[i:i + 2000])
                    self.wfile.flush()
                    time.sleep(0.1)
            except OSError:
                pass
        elif self.path == "/refused":
            self.send_response(403)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"

loader = importlib.machinery.SourceFileLoader(
    "media_center", os.path.join(top, "sona-media-center", "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)
shown = []
mc.notify = lambda summary, body="": shown.append((summary, body)) or True

# ----- times of day -----

for typed, want in [("7:30 PM", (19, 30)), ("7.30pm", (19, 30)), ("7 p.m.", (19, 0)),
                    ("19:30", (19, 30)), ("12 AM", (0, 0)), ("12 pm", (12, 0)),
                    ("noon", (12, 0)), ("midnight", (0, 0)), ("0705", (7, 5)),
                    ("9", (9, 0)), ("13 PM", None), ("7:75", None), ("25:00", None),
                    ("soon", None), ("", None)]:
    check(f"{typed!r} is read as {want}", mc.parse_clock(typed) == want)
check("times are said the usual way",
      [mc.clock_text(*t) for t in [(19, 30), (7, 0), (12, 0), (0, 0), (0, 15)]]
      == ["7:30 PM", "7 AM", "noon", "midnight", "12:15 AM"])

# ----- when a timed recording is due -----

today = datetime.date.today()
monday = today - datetime.timedelta(days=today.weekday())        # this week's Monday
weekly = {"id": "abcd1234", "service": "iheart", "station_id": "1", "name": "WXYZ 100% Jazz\nFM",
          "hour": 19, "minute": 30, "minutes": 60, "days": [0, 2]}
start = mc.local_time(monday - datetime.timedelta(days=7), 0, 0)
end = mc.local_time(monday + datetime.timedelta(days=7), 0, 0)
due = mc.occurrences(weekly, start, end)
check("a weekly recording is due on its days only, at its time",
      [datetime.datetime.fromtimestamp(w).strftime("%a %H:%M") for w in due]
      == ["Mon 19:30", "Wed 19:30"] * 2)
check("it is said as every Monday and Wednesday",
      mc.timed_words(weekly) == "every Monday and Wednesday at 7:30 PM, for 1 hour")
check("every day of the week is said as every day",
      mc.timed_words(dict(weekly, days=list(range(7)))).startswith("every day at"))
check("the next one is found", mc.next_time(weekly, start) == due[0])
once = dict(weekly, id="once0001", date=(today + datetime.timedelta(days=1)).isoformat(),
            days=None, minutes=90)
check("a one-off recording is due once",
      len(mc.occurrences(once, time.time(), time.time() + 3 * 86400)) == 1)
check("a one-off recording is said with its day",
      ", for 1 hour 30 minutes" in mc.timed_words(once) and mc.timed_words(once).startswith("once,"))

# ----- the systemd units -----

units = mc.record_units(weekly)
service = units["sona-media-center-record-abcd1234.service"]
timer = units["sona-media-center-record-abcd1234.timer"]
check("the service starts this program's --record", f"ExecStart={program} --record abcd1234" in service)
check("the station's name is one line, and % is doubled",
      "Description=Sona Media Center: record WXYZ 100%% Jazz FM\n" in service)
check("the timer says when, in systemd's words", "OnCalendar=Mon,Wed *-*-* 19:30:00\n" in timer)
check("a one-off timer has its date",
      f"OnCalendar={once['date']} 19:30:00\n" in mc.record_units(once)[
          "sona-media-center-record-once0001.timer"])
check("a missed time is not made up later", "Persistent=false" in timer)
check("no unit names a /nix/store path", "/nix/store" not in service + timer)
analyze = shutil.which("systemd-analyze")
if analyze:
    folder = os.path.join(scratch, "verify")
    os.makedirs(folder)
    for name, text in {**units, **mc.podcast_units()}.items():
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)
    out = subprocess.run([analyze, "verify", *sorted(
        os.path.join(folder, n) for n in os.listdir(folder))],
        capture_output=True, text=True,
        env=dict(os.environ, SYSTEMD_LOG_LEVEL="warning"))
    # Only what is said about these units counts: the computer's own
    # units may have something to say too.
    noise = [ln for ln in out.stderr.splitlines() if "sona-media-center" in ln]
    check("systemd-analyze verify finds nothing wrong with the units "
          + (" | ".join(noise) if noise else ""), not noise)
else:
    print("skip  systemd-analyze verify (not here)")

open(asked, "w").close()
check("setting the timer works", mc.timed_on(weekly) is None)
here = os.path.join(scratch, "config", "systemd", "user")
check("the unit files are in ~/.config/systemd/user",
      sorted(os.listdir(here)) == sorted(units))
said = open(asked).read().splitlines()
check("systemd is told: reload, enable, start the timer",
      said == ["--user daemon-reload", "--user enable sona-media-center-record-abcd1234.timer",
               "--user start sona-media-center-record-abcd1234.timer"])
open(asked, "w").close()
mc.timed_on(weekly)
check("the same again changes nothing, and does not reload",
      "--user daemon-reload" not in open(asked).read())
open(asked, "w").close()
changed = dict(weekly, hour=20)
mc.timed_on(changed, restart=True)
check("a change of time restarts the timer",
      "--user restart sona-media-center-record-abcd1234.timer" in open(asked).read())
open(asked, "w").close()
check("removing works", mc.timed_off("abcd1234") is None)
check("its files are gone", os.listdir(here) == [])
check("its timer is stopped and switched off",
      open(asked).read().startswith(
          "--user disable --now sona-media-center-record-abcd1234.timer\n"))

# ----- what is said about recordings when the window opens -----

now = time.time()
last_week = dict(weekly, id="week0001", days=list(range(7)), made=now - 10 * 86400)
gone_once = dict(weekly, id="gone0001", days=None,
                 date=(today - datetime.timedelta(days=2)).isoformat(), made=now - 5 * 86400)
done_due = mc.occurrences(last_week, now - 3 * 86400, now - 2 * 86400)[0]
mc.save_recordings({"timed": [last_week, gone_once], "checked": now - 3 * 86400, "files": {},
                    "runs": [{"id": "week0001", "name": "WXYZ", "due": done_due + 20,
                              "started": done_due + 20, "ended": done_due + 3600,
                              "files": ["x.mp3"]}]})
said, over = mc.recordings_missed(now)
missed = [s for s in said if s.startswith("Missed")]
check("each day it couldn't record is said once, the one that happened is not",
      len(missed) == len(mc.occurrences(last_week, now - 3 * 86400, now - 120)) - 1 + 1)
check("the one-off that couldn't happen is said, and taken off the list",
      over == ["gone0001"] and [t["id"] for t in mc.load_recordings()["timed"]] == ["week0001"])
check("the missed recording says why", "computer was off or asleep" in missed[0])
said, over = mc.recordings_missed(time.time())
check("nothing is said twice", said == [] and over == [])

# ----- podcasts that download by themselves -----

DAY = 86400
feed_items[:] = [(f"ep{n}", f"Episode {n}", NOW - (8 - n) * DAY) for n in range(8, 0, -1)]
mc.save_podcasts({"subscriptions": [
    {"title": "Test Cast", "feed": f"{BASE}/feed.xml", "added": NOW - 7.5 * DAY, "auto": True},
    {"title": "Other", "feed": f"{BASE}/nothing.xml", "added": NOW}],
    "episodes": {}})
out = mc.podcast_auto_check(3)
check("the three newest new episodes are downloaded",
      [e for _, e, _ in out["got"]] == ["Episode 8", "Episode 7", "Episode 6"])
check("a podcast without the switch is not even looked at", out["failed"] == [])
folder = os.path.join(scratch, "Podcasts", "Test Cast")
check("they go where a download made by hand goes", len(os.listdir(folder)) == 3)
st = mc.load_podcasts()["episodes"]
key = f"{BASE}/feed.xml|"
check("each is marked as downloaded by itself",
      all(st[key + e].get("auto") and os.path.exists(st[key + e]["file"])
          for e in ("ep8", "ep7", "ep6")))
out = mc.podcast_auto_check(3)
check("the next look downloads nothing again", out["got"] == [])

# Someone deletes one; it must not come back.
os.remove(st[key + "ep6"]["file"])
mc.episode_set(f"{BASE}/feed.xml", "ep6", file=None)
# Someone downloads an older one by hand and listens to it.
by_hand = mc.download_path("Test Cast", {"url": f"{BASE}/episode/ep2.mp3", "when": NOW - 6 * DAY,
                                          "title": "Episode 2"})
mc.download_file(f"{BASE}/episode/ep2.mp3", by_hand)
mc.episode_set(f"{BASE}/feed.xml", "ep2", file=by_hand, played=True)
# 8 and 7 are listened to; three new ones come out.
mc.episode_set(f"{BASE}/feed.xml", "ep8", played=True)
mc.episode_set(f"{BASE}/feed.xml", "ep7", played=True)
feed_items[:0] = [(f"ep{n}", f"Episode {n}", NOW + (n - 8) * 3600) for n in (11, 10, 9)]
out = mc.podcast_auto_check(3)
check("the three new ones come down", sorted(e for _, e, _ in out["got"])
      == ["Episode 10", "Episode 11", "Episode 9"])
st = mc.load_podcasts()["episodes"]
check("one you deleted stays deleted", not st[key + "ep6"].get("file"))
check("older ones that were played are removed, beyond the newest 3",
      not st[key + "ep8"].get("file") and not st[key + "ep7"].get("file"))
check("one downloaded by hand is kept", os.path.exists(by_hand))
check("what was played is still remembered as played",
      st[key + "ep8"].get("played") and st[key + "ep7"].get("played"))
# None played: nothing may go, even past the number to keep.
feed_items[:0] = [("ep12", "Episode 12", NOW + 4 * 3600)]
mc.podcast_auto_check(1)
st = mc.load_podcasts()["episodes"]
check("an episode not yet played is never removed",
      all(os.path.exists(st[key + e]["file"]) for e in ("ep9", "ep10", "ep11", "ep12")))
check("the words for a notification name the podcast and the episode",
      mc.podcast_auto_words([("Test Cast", "Episode 12", "x")])
      == "New episode downloaded: Test Cast: Episode 12.")

# The window and the hourly timer never do it at the same time.
import fcntl  # noqa: E402
with open(os.path.join(scratch, "config", "sona-media-center", "podcast-downloads.lock"), "w") as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    check("while another is looking, it leaves it alone", mc.podcast_auto_check(3) is None)

open(asked, "w").close()
check("the hourly timer is set while a podcast downloads by itself",
      mc.podcast_units_sync() is None
      and os.path.exists(os.path.join(here, "sona-media-center-podcasts.timer")))
check("its service starts --fetch-podcasts",
      f"ExecStart={program} --fetch-podcasts" in open(
          os.path.join(here, "sona-media-center-podcasts.service")).read())
data = mc.load_podcasts()
for s in data["subscriptions"]:
    s.pop("auto", None)
mc.save_podcasts(data)
mc.podcast_units_sync()
check("and taken away when none does", os.listdir(here) == [])

# ----- recording, with the real ffmpeg -----

if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("skip  recording a stream (no ffmpeg here)")
else:
    for kind, args in (("mp3", ["-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3"]),
                       ("aac", ["-c:a", "aac", "-b:a", "64k", "-f", "adts"])):
        sound[kind] = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=30",
             *args, "-"], capture_output=True, check=True).stdout
    check("an MP3 station is kept as MP3", mc.record_kind(f"{BASE}/station.mp3") == ".mp3")
    check("an AAC station is kept as AAC", mc.record_kind(f"{BASE}/station.aac") == ".aac")
    path = mc.recording_path("Test FM", time.time(), ".mp3")
    proc = mc.record_start(f"{BASE}/station.mp3", path)
    time.sleep(4)
    mc.record_stop(proc)
    length = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    check(f"Control+R's recording is a file that plays ({length.strip()} seconds)",
          mc.recording_kept(path) and float(length or 0) > 1)
    check("it is in Music, Radio Recordings",
          os.path.dirname(path) == os.path.join(scratch, "Music", "Radio Recordings"))
    check("a second one in the same minute does not take its name",
          mc.recording_path("Test FM", time.time(), ".mp3") != path)
    proc = mc.record_start(f"{BASE}/refused", mc.recording_path("Refused", time.time(), ".mp3"))
    proc.wait(timeout=20)
    check("a station that refuses says so in plain words",
          "refused a second connection" in mc.record_error(proc))

    # A timed recording, as its timer starts it, stopped after a few seconds.
    mc.SERVICES["iheart"] = ("iHeartRadio", lambda station: f"{BASE}/station.aac")
    timed = {"id": "time0001", "service": "iheart", "station_id": "7", "name": "Test AAC",
             "hour": 0, "minute": 0, "minutes": 1, "made": time.time(),
             "date": today.isoformat()}
    lt = time.localtime()
    timed["hour"], timed["minute"] = lt.tm_hour, lt.tm_min
    mc.save_recordings({"timed": [timed], "runs": [], "files": {}, "checked": time.time()})
    mc.timed_on(timed)
    shown.clear()
    began = time.time()
    run = mc.record_timed("time0001", should_stop=lambda: time.time() - began > 5)
    files = run and run.get("files") or []
    check("the timed recording made a file", len(files) == 1 and mc.recording_kept(files[0])
          and files[0].endswith(".aac"))
    check("it was told with a notification at the start and the end",
          [s for s, _ in shown] == ["Recording Test AAC", "Recorded Test AAC"])
    data = mc.load_recordings()
    check("a one-off is taken off the list once done", data["timed"] == [])
    check("and its timer removed", not os.path.exists(
        os.path.join(here, "sona-media-center-record-time0001.timer")))
    check("the run is written down, so it isn't called missed",
          data["runs"][-1].get("ended") and data["runs"][-1].get("files") == files)
    check("the recording's station is known for the list",
          data["files"].get(files[0], {}).get("station") == "Test AAC")
    check("a timed recording that was removed does nothing",
          mc.record_timed("time0001") is None)

server.shutdown()
if failures:
    print(f"\n{len(failures)} failed.")
    sys.exit(1)
print("\nAll passed.")
