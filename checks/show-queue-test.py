# checks/show-queue-test.py: tests the parts of Sona Media Center's Show
# Queue and Crossfade that need no window and no sound: saving and loading
# a running order as an M3U8 playlist, the day's play log, moving a song to
# play next, what a line of the list says, and when and how two songs
# overlap.
#
#     python3 checks/show-queue-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only,
# and nothing is played or fetched.
#
# Why it matters: a radio show is run from this list, the play log is what
# a station sends for its music licences, and a fade that starts at the
# wrong time, or dips in loudness, is heard by every listener.

import atexit
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile
import time

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="show-queue-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")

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


# --- where things go ---
music = os.path.join(scratch, "Music")
check("saved shows go in Shows in the Music folder",
      mc.shows_folder() == os.path.join(music, "Shows"))
check("play logs go in Play logs inside Shows",
      mc.play_log_folder() == os.path.join(music, "Shows", "Play logs"))

# --- lengths and lines ---
check("a length is minutes and seconds", mc.show_length(225) == "3:45")
check("an hour or more has hours", mc.show_length(3723) == "1:02:03")
check("an unknown length says nothing", mc.show_length(0) == "")
e = {"path": "/m/a.flac", "title": "Blue Train", "artist": "John Coltrane", "length": 643}
check("a line says title, artist, length and state",
      mc.show_line(e, "played") == "Blue Train, by John Coltrane, 10:43, played")
check("a line with no artist or length leaves them out",
      mc.show_line({"path": "/m/x.mp3", "title": "Jingle"}, "next") == "Jingle, next")

# --- play next ---
names = ["a", "b", "c", "d", "e"]
out, at = mc.show_play_next(names, 4, 1)
check("a song after the one playing moves to just after it",
      out == ["a", "b", "e", "c", "d"] and at == 2)
out, at = mc.show_play_next(names, 0, 3)
check("a song before the one playing moves to just after it",
      out == ["b", "c", "d", "a", "e"] and at == 3)
check("play next leaves the list it was given alone", names == ["a", "b", "c", "d", "e"])

# --- saving and loading ---
songs = os.path.join(music, "Show songs")
os.makedirs(songs)
paths = []
for n in ("01 Opening.mp3", "02 Song, with a comma.flac", "03 Ünïcode.ogg"):
    p = os.path.join(songs, n)
    with open(p, "wb") as f:
        f.write(b"not really sound")
    paths.append(p)
entries = [mc.show_entry(paths[0], {"title": "Opening", "track_artist": "Band - One",
                                     "album": "Live", "length": 61}),
           mc.show_entry(paths[1], {"title": "Song, with a comma", "artist": "Two",
                                     "length": 200}),
           mc.show_entry(paths[2], {})]
check("a file with no tags is named after itself, less its number, with no artist",
      entries[2]["title"] == "Ünïcode" and entries[2]["artist"] == "")
show = os.path.join(music, "Shows", "Monday.m3u8")
mc.m3u8_write(show, entries)
text = open(show, encoding="utf-8").read()
check("the saved playlist starts with #EXTM3U", text.startswith("#EXTM3U\n"))
check("each song has an #EXTINF line with its length and name",
      "#EXTINF:61,Band - One - Opening\n" + paths[0] + "\n" in text
      and "#EXTINF:-1,Ünïcode\n" in text)
check("no temporary file is left behind", sorted(os.listdir(os.path.dirname(show))) == ["Monday.m3u8"])

back, missing, skipped = mc.m3u8_read(show, tags=lambda p: {})
check("loading gives the same files in the same order", [b["path"] for b in back] == paths)
check("with no tags, artist and title come from #EXTINF (split at the last ' - ')",
      back[0]["artist"] == "Band - One" and back[0]["title"] == "Opening"
      and back[0]["length"] == 61)
check("a title with a comma survives", back[1]["title"] == "Song, with a comma"
      and back[1]["artist"] == "Two")
check("an unknown length (-1) is 0", back[2]["length"] == 0)
check("nothing loaded is marked as played", not any(b["played"] for b in back))
check("nothing was missing or skipped", missing == [] and skipped == [])

back, _, _ = mc.m3u8_read(show, tags=lambda p: {"title": "Tagged", "artist": "Real"})
check("a file's own tags win over #EXTINF", back[0]["title"] == "Tagged"
      and back[0]["artist"] == "Real")

other = os.path.join(scratch, "other.m3u")
with open(other, "wb") as f:
    f.write(("\ufeff#EXTM3U\r\n"
            "#EXTINF:30,Relative\r\nMusic/Show songs/01 Opening.mp3\r\n"
            "file://" + paths[1].replace(" ", "%20").replace(",", "%2C") + "\r\n"
            "https://stream.example.org/live.mp3\r\n"
            "/nowhere/gone.mp3\r\n"
            "# a remark\r\n\r\n").encode("utf-8"))
back, missing, skipped = mc.m3u8_read(other, tags=lambda p: {})
check("paths relative to the playlist, and file:// addresses, are found",
      [b["path"] for b in back] == paths[:2])
check("a byte order mark and Windows line ends are fine", back[0]["title"] == "Relative")
check("a missing file is reported, not loaded", missing == ["/nowhere/gone.mp3"])
check("a web address is reported, not loaded",
      skipped == ["https://stream.example.org/live.mp3"])
with open(other, "wb") as f:
    f.write(b"#EXTINF:12,Caf\xe9\n" + paths[0].encode() + b"\n")
back, _, _ = mc.m3u8_read(other, tags=lambda p: {})
check("an old Latin-1 .m3u is read", back and back[0]["title"] == "Caf\xe9")

# --- the play log ---
logs = os.path.join(scratch, "logs")
when = time.mktime((2026, 12, 7, 14, 3, 22, 0, 0, -1))
log = mc.play_log_add({"title": "Blue\tTrain", "artist": "John Coltrane", "album": "Blue Train",
                       "length": 643, "path": "/m/a.flac"}, when=when, folder=logs)
mc.play_log_add({"title": "Jingle", "path": "/m/j.wav"}, when=when + 400, folder=logs)
check("one file a day, named by the date", os.path.basename(log) == "2026-12-07.txt")
lines = open(log, encoding="utf-8").read().splitlines()
check("it starts with the day in words and the column names",
      lines[0] == "Sona Media Center play log for Monday, December 7, 2026"
      and lines[1] == "Time\tTitle\tArtist\tAlbum\tLength\tFile")
check("each song is a line: time, title, artist, album, length, file",
      lines[2] == "14:03:22\tBlue Train\tJohn Coltrane\tBlue Train\t10:43\t/m/a.flac")
check("a second song is added below, and the heading isn't repeated",
      len(lines) == 4 and lines[3] == "14:10:02\tJingle\t\t\t\t/m/j.wav")
log2 = mc.play_log_add({"title": "Next day", "path": "/m/n.mp3"}, when=when + 86400,
                       folder=logs)
check("the next day gets a file of its own", os.path.basename(log2) == "2026-12-08.txt")

# --- crossfade timing ---
check("Crossfade can be off or 2 to 10 seconds", mc.CROSSFADE_CHOICES == (0, 2, 4, 6, 8, 10))
check("off means no overlap", mc.crossfade_length(0, 200, 200) == 0)
check("the setting is used for full-length songs", mc.crossfade_length(6, 200, 180) == 6)
check("never more than a third of the song playing", mc.crossfade_length(10, 15, 200) == 5)
check("never more than a third of the next song, when its length is known",
      mc.crossfade_length(10, 200, 9) == 3)
check("an unknown next length doesn't stop the fade", mc.crossfade_length(4, 200, 0) == 4)
check("an unknown length of the song playing means no overlap",
      mc.crossfade_length(4, 0, 200) == 0)
check("under a second is no overlap at all", mc.crossfade_length(10, 2.5, 200) == 0)
check("a broken setting is no overlap", mc.crossfade_length("x", 200, 200) == 0)
check("the next song starts a moment before the fade is due",
      mc.crossfade_due(4.2, 4) and not mc.crossfade_due(4.4, 4))
check("not when off", not mc.crossfade_due(1, 0))
check("not at the very end: then it just finishes", not mc.crossfade_due(0.1, 4))
check("the skip fade is short", 0 < mc.CROSSFADE_SKIP <= 2)

# --- crossfade levels ---
check("at the start the old song is at the volume, the new one silent",
      mc.fade_levels(0, 80) == (80, 0))
check("at the end the old one is silent, the new one at the volume",
      mc.fade_levels(1, 80) == (0, 80))
check("past the end stays at the end", mc.fade_levels(1.7, 80) == (0, 80))
ok = True
for i in range(11):
    p = i / 10
    old, new = mc.fade_levels(p, 100)
    # mpv's loudness is the cube of its volume: together the two must carry
    # the same power as one song all the way through (no dip in the middle).
    power = (old / 100) ** 6 + (new / 100) ** 6
    ok = ok and abs(power - 1) < 0.02
check("together the two are as loud as one song all through the fade", ok)
olds = [mc.fade_levels(i / 20, 100)[0] for i in range(21)]
news = [mc.fade_levels(i / 20, 100)[1] for i in range(21)]
check("the old song only ever gets quieter, the new one louder",
      olds == sorted(olds, reverse=True) and news == sorted(news))

if failed:
    print(f"\n{len(failed)} Show Queue check(s) FAILED.")
    sys.exit(1)
print("\nAll the Show Queue and Crossfade checks passed.")
