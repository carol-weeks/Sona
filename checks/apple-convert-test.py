# checks/apple-convert-test.py: tests two parts of Sona Media Center:
#
# - Apple Music search: songs, albums and artists from Apple's public
#   search, against a stand-in for itunes.apple.com. Rows read well, links
#   are only Apple addresses (without the "uo" tracking part), an album's
#   songs come in order and an artist's albums newest first.
# - Convert Music: your own music files to another kind with ffmpeg. Names
#   (tags) are kept, nothing half written is left, a copy-protected file
#   is refused, and where the new files go. (The part that converts real
#   files needs ffmpeg and skips itself without it.)
#
#     python3 checks/apple-convert-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out).

import atexit
import http.server
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="apple-convert-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["LANG"] = "en_GB.UTF-8"
os.environ.pop("LC_ALL", None)
os.environ.pop("LC_MESSAGES", None)

failed = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failed.append(what)


SONG = {"wrapperType": "track", "kind": "song", "trackName": "Second Song",
        "artistName": "The Testers", "collectionName": "First Album",
        "trackTimeMillis": 200000, "trackExplicitness": "notExplicit",
        "previewUrl": "https://audio-ssl.itunes.apple.com/preview2.m4a",
        "trackViewUrl": "https://music.apple.com/gb/album/second-song/10?i=12&uo=4",
        "discNumber": 1, "trackNumber": 2}
FIRST = dict(SONG, trackName="First Song", trackNumber=1, trackExplicitness="explicit",
             trackViewUrl="https://music.apple.com/gb/album/first-song/10?i=11&uo=4")
DISC2 = dict(SONG, trackName="Disc Two Song", discNumber=2, trackNumber=1,
             previewUrl="http://insecure.example.org/x.m4a",
             trackViewUrl="https://evil.example.org/album/10")
ALBUM = {"wrapperType": "collection", "collectionId": 10, "collectionName": "First Album",
         "artistName": "The Testers", "trackCount": 3, "releaseDate": "2019-05-01T07:00:00Z",
         "collectionViewUrl": "https://music.apple.com/gb/album/first-album/10?uo=4"}
NEWER = dict(ALBUM, collectionId=20, collectionName="Newer Album", trackCount=1,
             releaseDate="2023-01-01T07:00:00Z")
ARTIST = {"wrapperType": "artist", "artistName": "The Testers", "artistId": 5,
          "primaryGenreName": "Rock",
          "artistLinkUrl": "https://music.apple.com/gb/artist/the-testers/5?uo=4"}
VIDEO = {"wrapperType": "track", "kind": "music-video", "trackName": "A Video"}


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        self.server.seen.append((url.path, q))
        if url.path == "/search":
            results = {"song": [SONG, VIDEO], "album": [ALBUM], "musicArtist": [ARTIST]}[q["entity"]]
            if q["term"] == "nothing":
                results = []
        elif url.path == "/lookup" and q.get("entity") == "song":
            results = [ALBUM, SONG, DISC2, FIRST]
        elif url.path == "/lookup" and q.get("entity") == "album":
            results = [ARTIST, ALBUM, NEWER]
        elif url.path == "/broken":
            results = None
        else:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps({"resultCount": len(results or []), "results": results}).encode() \
            if results is not None else b"<html>not json</html>"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
server.seen = []
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["SONA_ITUNES_URL"] = f"http://127.0.0.1:{server.server_address[1]}"

loader = importlib.machinery.SourceFileLoader(
    "media_center", os.path.join(top, "sona-media-center", "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)

# ----- Apple Music -----
check("the store is this computer's country (en_GB is gb)", mc.apple_country() == "gb")
songs = mc.apple_search("testers", "song")
check("a song search finds songs only, not music videos", len(songs) == 1)
song = songs[0]
check("a song reads as title, artist, album and length",
      song["name"] == "Second Song, by The Testers, from First Album, 3 minutes")
check("a song's link has no tracking part",
      song["link"] == "https://music.apple.com/gb/album/second-song/10?i=12")
check("a song keeps its preview", song["preview"].endswith("preview2.m4a"))
path, query = server.seen[-1]
check("the search asks the computer's store, for music, for songs",
      query.get("country") == "gb" and query.get("media") == "music"
      and query.get("entity") == "song")
albums = mc.apple_search("testers", "album")
check("an album reads as title, artist, songs and year",
      albums[0]["name"] == "First Album, by The Testers, 3 songs, 2019" and albums[0]["folder"])
artists = mc.apple_search("testers", "artist")
check("an artist reads as name and kind of music",
      artists[0]["name"] == "The Testers, Rock" and artists[0]["link"].endswith("/5"))
check("a search that finds nothing gives nothing", mc.apple_search("nothing", "song") == [])
inside = mc.apple_album(10)
check("an album's songs come in order, disc by disc",
      [s["title"] for s in inside] == ["First Song", "Second Song", "Disc Two Song"])
check("an explicit song says so", inside[0]["name"].endswith(", explicit"))
check("inside an album, its name isn't said again on each song",
      inside[1]["name"] == "Second Song, by The Testers, 3 minutes")
check("a link that isn't Apple's is dropped", inside[2]["link"] == "")
check("a preview that isn't https is dropped", inside[2]["preview"] == "")
check("an artist's albums come newest first",
      [a["title"] for a in mc.apple_artist(5)] == ["Newer Album", "First Album"])
for bad in ("http://music.apple.com/x", "https://music.apple.com.evil.org/x",
            "javascript:alert(1)", "file:///etc/passwd", None):
    check(f"{bad!r} is no Apple Music link", mc.apple_link(bad) == "")
try:
    mc.apple_get("broken")
    odd = False
except mc.FreeSourceError:
    odd = True
check("an answer that isn't JSON is said to be odd, not a crash", odd)

# ----- Convert Music: where the new files go -----
home = os.path.join(scratch, "Music")
check("next to the file, with the new ending",
      mc.convert_where(f"{home}/A/song.flac", f"{home}/A", "mp3") == f"{home}/A/song.mp3")
check("a file of the same kind gets (converted) in its name",
      mc.convert_where(f"{home}/A/song.mp3", f"{home}/A", "mp3") == f"{home}/A/song (converted).mp3")
check("in the Converted folder, the folders below the one added are kept",
      mc.convert_where(f"{home}/Rips/Artist/Album/01.flac", f"{home}", "opus",
                       f"{home}/Converted") == f"{home}/Converted/Rips/Artist/Album/01.opus")
check("a single file goes straight into the Converted folder",
      mc.convert_where("/tmp/x/song.wav", "/tmp/x", "m4a", f"{home}/Converted")
      == f"{home}/Converted/song.m4a")
check("every kind has an ending and a codec",
      all(v[1].startswith(".") and "-c:a" in v[3] for v in mc.CONVERT_FORMATS.values()))
try:
    mc.convert_probe(os.path.join(scratch, "locked.m4p"))
    refused = ""
except mc.ConvertError as e:
    refused = str(e)
check("a copy-protected .m4p is refused", "copy protected" in refused)

# ----- Convert Music: real files -----
if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("skip  converting real files: ffmpeg isn't here")
else:
    src = os.path.join(scratch, "src")
    os.makedirs(src)
    flac = os.path.join(src, "tone.flac")
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2", "-metadata", "title=Tone Song",
                    "-metadata", "artist=The Testers", flac], check=True)
    for fmt in mc.CONVERT_FORMATS:
        for quality in ("best", "small"):
            target = os.path.join(scratch, "out", f"{fmt}-{quality}", "tone" + mc.CONVERT_FORMATS[fmt][1])
            try:
                ok = mc.convert_file(flac, target, fmt, quality)
            except mc.ConvertError as e:
                ok = f"error: {e}"
            tags = {}
            if ok is True:
                out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                                      "-of", "json", target], capture_output=True, text=True)
                info = json.loads(out.stdout)
                tags = {k.lower(): v for k, v in (info["format"].get("tags") or {}).items()}
                for s in info["streams"]:
                    tags.update({k.lower(): v for k, v in (s.get("tags") or {}).items()})
            check(f"FLAC converts to {fmt} ({quality}), keeping its names",
                  ok is True and (fmt == "wav" or tags.get("title") == "Tone Song"))
    leftovers = [n for d, _s, files in os.walk(scratch) for n in files if ".part" in n]
    check("nothing half written is left", leftovers == [])
    # Stopping straight away leaves nothing behind.
    target = os.path.join(scratch, "stopped", "tone.mp3")
    check("a stopped conversion says so",
          mc.convert_file(flac, target, "mp3", "best", lambda: True) is False)
    check("and leaves nothing behind",
          not os.path.exists(target) and os.listdir(os.path.dirname(target)) == [])
    junk = os.path.join(src, "notes.mp3")
    with open(junk, "w") as f:
        f.write("this is not music\n")
    try:
        mc.convert_file(junk, os.path.join(scratch, "junk.flac"), "flac", "best")
        said = ""
    except mc.ConvertError as e:
        said = str(e)
    check("a file that isn't music is said to be so", "music file" in said or "no sound" in said)

if failed:
    print(f"\n{len(failed)} failed.")
    sys.exit(1)
print("\nAll passed.")
