# checks/bandcamp-test.py: tests the part of Sona Media Center that lists
# your Bandcamp purchases and downloads them in FLAC, against a stand-in for
# bandcamp.com that runs inside this test.
#
#     python3 checks/bandcamp-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# The stand-in listens on this computer alone (127.0.0.1); the real
# bandcamp.com is never asked, and nothing outside a scratch folder is read
# or written. Its answers are made up from what bandcamp.com's own pages
# send, as other open-source tools read them; no real Bandcamp account was
# used. The web browser is a stand-in too: a made-up yt-dlp cookie reader.
#
# Why it matters: what comes down is a zip from the internet that gets
# unpacked into someone's Music folder, and their sign in is kept. A zip
# must not write outside its folder, the sign in must be theirs alone and
# go to Bandcamp only, and only Bandcamp's sign in is taken from the
# browser.

import atexit
import html
import http.cookiejar
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import types
import urllib.parse
import zipfile

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="bandcamp-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.makedirs(os.path.join(scratch, "Music"))

IDENTITY = "7%09abc%3D%3D%09%7B%22id%22%3A42%7D"     # as a browser keeps it
FLAC = b"fLaC" + b"\x00" * 4000
MP3 = b"ID3" + b"\x00" * 4000


def a_zip(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return data.getvalue()


FILES = {
    "album1": ("application/zip", "Night Drive - Neon Roads.zip", a_zip({
        "Night Drive - Neon Roads - 01 Start.flac": FLAC,
        "Night Drive - Neon Roads - 02 Middle.flac": FLAC,
        "cover.jpg": b"\xff\xd8jpeg", "setup.exe": b"MZ"})),
    "track2": ("audio/flac", "Lone Singer - Morning.flac", FLAC),
    "bad3": ("application/zip", "bad.zip", a_zip({"../../escaped.flac": FLAC})),
    "mp3only4": ("audio/mpeg", "Old Band - Demo.mp3", MP3),
    "page5": ("text/html", "", b"<html>Sorry</html>"),
}
ITEMS = [
    {"item_id": 1, "item_type": "album", "tralbum_type": "a", "band_name": "Night Drive",
     "item_title": "Neon Roads", "sale_item_type": "a", "sale_item_id": 11, "token": "t1"},
    {"item_id": 2, "item_type": "track", "tralbum_type": "t", "band_name": "Lone Singer",
     "item_title": "Morning", "sale_item_type": "t", "sale_item_id": 22, "token": "t2"},
    {"item_id": 9, "item_type": "package", "band_name": "Vinyl People",
     "item_title": "On Record", "sale_item_type": "p", "sale_item_id": 99, "token": "t3"},
    # Page two.
    {"item_id": 3, "item_type": "album", "tralbum_type": "a", "band_name": "Trouble",
     "item_title": "Escape", "sale_item_type": "a", "sale_item_id": 33, "token": "t4"},
    {"item_id": 4, "item_type": "album", "tralbum_type": "a", "band_name": "Old Band",
     "item_title": "Demo", "sale_item_type": "a", "sale_item_id": 44, "token": "t5"},
    {"item_id": 5, "item_type": "album", "tralbum_type": "a", "band_name": "Web",
     "item_title": "Page", "sale_item_type": "a", "sale_item_id": 55, "token": "t6"},
]
WHICH = {1: "album1", 2: "track2", 3: "bad3", 4: "mp3only4", 5: "page5"}
seen = {"cookies_elsewhere": 0, "stat": 0, "pages": []}


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def base(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def signed_in(self):
        return (self.headers.get("Cookie") or "") == f"identity={IDENTITY}"

    def reply(self, body, kind="application/json", headers=()):
        body = body if isinstance(body, bytes) else (
            body.encode() if isinstance(body, str) else json.dumps(body).encode())
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        if url.path == "/api/fan/2/collection_summary":
            if not self.signed_in():
                return self.reply({"error": True, "error_message": "must be logged in"})
            return self.reply({"fan_id": 42, "collection_summary": {
                "fan_id": 42, "username": "listener"}})
        if url.path == "/download":
            if not self.signed_in():
                return self.reply("<html>sign in</html>", "text/html")
            item = int(q["id"][0])
            name = WHICH[item]
            formats = {"mp3-320": {"url": f"{self.base()}/download/file?n={name}"}}
            if name != "mp3only4":
                formats["flac"] = {"url": f"{self.base()}/download/file?n={name}"}
            blob = {"digital_items": [{"item_id": item, "downloads": formats}]}
            return self.reply('<html><div id="pagedata" data-blob="'
                              + html.escape(json.dumps(blob), quote=True) + '"></div></html>',
                              "text/html")
        if url.path == "/statdownload/file":
            seen["stat"] += 1
            if q["n"][0] == "track2":
                # Not ready at that address: Bandcamp names another.
                new = f"{self.base()}/download/file?n=track2&fresh=1"
                return self.reply("if ( window.Downloads ) { Downloads.statResult ( "
                                  + json.dumps({"result": "ok", "download_url": new})
                                  + " ) };", "text/javascript")
            return self.reply("var _statDL_result = { result: 'ok'};", "text/javascript")
        if url.path == "/download/file":
            name = q["n"][0]
            if name == "track2" and "fresh" not in q:
                return self.reply(b"stale", "text/html")
            kind, filename, body = FILES[name]
            headers = [("Content-Disposition", f'attachment; filename="{filename}"')] \
                if filename else []
            return self.reply(body, kind, headers)
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        if self.path == "/api/fancollection/1/collection_items":
            if not self.signed_in():
                return self.reply({"error": True, "error_message": "must be logged in"})
            seen["pages"].append(body["older_than_token"])
            page = ITEMS[:3] if body["older_than_token"] != "t3" else ITEMS[3:]
            redownload = {f"{i['sale_item_type']}{i['sale_item_id']}":
                          f"{self.base()}/download?id={i['item_id']}"
                          for i in page if i["sale_item_type"] != "p"}
            return self.reply({"items": page, "more_available": body["older_than_token"] != "t3",
                               "redownload_urls": redownload})
        self.send_response(404)
        self.end_headers()


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["SONA_BANDCAMP_URL"] = f"http://127.0.0.1:{server.server_port}"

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


def raises(kind, call):
    try:
        call()
    except kind as e:
        return str(e) or True
    except Exception as e:  # noqa: BLE001
        return f"wrong kind: {type(e).__name__}: {e}"
    return None


# ----- the sign in, from a stand-in web browser -----
def cookie(domain, name, value, expires=2000000000):
    return http.cookiejar.Cookie(0, name, value, None, False, domain, True,
                                 domain.startswith("."), "/", False, True, expires, False,
                                 None, None, {})


browsers = {}


def extract_cookies_from_browser(browser, profile=None, logger=None, **_):
    if browser not in browsers:
        raise ValueError(f"could not find {browser} cookies database")
    jar = http.cookiejar.CookieJar()
    for c in browsers[browser]:
        jar.set_cookie(c)
    return jar


yt_dlp = types.ModuleType("yt_dlp")
yt_dlp.cookies = types.ModuleType("yt_dlp.cookies")
yt_dlp.cookies.extract_cookies_from_browser = extract_cookies_from_browser
sys.modules["yt_dlp"] = yt_dlp
sys.modules["yt_dlp.cookies"] = yt_dlp.cookies

said = raises(mc.BandcampError, lambda: mc.bc_browser_identity("vivaldi"))
check("a browser that isn't there is said by name", isinstance(said, str) and
      "couldn't read Vivaldi's sign ins" in said)
browsers["brave"] = [cookie(".google.com", "SID", "secret-google"),
                     cookie(".bandcamp.com", "session", "not-this")]
said = raises(mc.BandcampSignIn, lambda: mc.bc_browser_identity("brave"))
check("a browser not signed in to Bandcamp says to sign in there first",
      isinstance(said, str) and "isn't signed in to Bandcamp" in said)
browsers["brave"].append(cookie(".bandcamp.com", "identity", IDENTITY))
browsers["brave"].append(cookie("evil-bandcamp.com", "identity", "not-bandcamps"))
identity = mc.bc_browser_identity("brave")
check("only Bandcamp's own sign in is taken, just as the browser keeps it",
      identity == IDENTITY)

check("a sign in Bandcamp doesn't know is said",
      isinstance(raises(mc.BandcampSignIn, lambda: mc.Bandcamp("wrong").who()), str))
fan, who = mc.Bandcamp(identity).who()
check("Bandcamp says who is signed in", (fan, who) == (42, "listener"))
mc.bc_save({"identity": identity, "fan_id": fan, "name": who})
mode = stat.S_IMODE(os.stat(mc.BANDCAMP_ACCOUNT).st_mode)
check("the sign in is kept in a file only you can read", mode == 0o600)

# ----- your purchases -----
items = mc.Bandcamp().collection(42, mc.bc_have)
check("every purchase is listed, both pages, the newest first",
      [i["title"] for i in items] == ["Neon Roads", "Morning", "On Record", "Escape", "Demo",
                                      "Page"])
check("the second page is asked for from where the first ended", seen["pages"][1] == "t3")
check("an album's row says it is an album, and by whom",
      items[0]["about"] == "album by Night Drive")
check("a song bought on its own says it is a song", items[1]["about"] == "song by Lone Singer")
check("a record with no download says so",
      "no download" in items[2]["about"] and not items[2]["download"])

# ----- downloading -----
music = os.path.join(scratch, "Music")


def fetch(item):
    part, name, fmt = mc.Bandcamp().download(item, music, lambda d, t: None, lambda: False)
    return mc.bc_keep(part, name, item, music), fmt


where, fmt = fetch(items[0])
check("an album comes in FLAC, into Music, as the artist, then the album",
      fmt == "FLAC" and where == os.path.join(music, "Night Drive", "Neon Roads"))
check("its music and cover are kept, a program in the zip isn't",
      sorted(os.listdir(where)) == ["Night Drive - Neon Roads - 01 Start.flac",
                                    "Night Drive - Neon Roads - 02 Middle.flac", "cover.jpg"])
check("Bandcamp was asked whether the file was ready first", seen["stat"] >= 1)
check("it is then known to be on this computer",
      mc.bc_have("Night Drive", "Neon Roads", "album", music))
again = mc.Bandcamp().collection(42, lambda a, t, k: mc.bc_have(a, t, k, music))
check("and the list says so", again[0]["about"] == "album by Night Drive, on this computer")

where, fmt = fetch(items[1])
check("a song on its own goes into the artist's Singles, from the address Bandcamp "
      "gave when it wasn't ready",
      os.listdir(where) == ["Lone Singer - Morning.flac"] and where.endswith("Singles"))
check("and is known to be here", mc.bc_have("Lone Singer", "Morning", "track", music))

said = raises(mc.BandcampError, lambda: fetch(items[2]))
check("a record with no download is said", isinstance(said, str) and "no download" in said)
said = raises(mc.BandcampError, lambda: fetch(items[3]))
check("a zip that would write outside its folder is refused",
      isinstance(said, str) and "not safe" in said
      and not os.path.exists(os.path.join(scratch, "escaped.flac"))
      and not os.path.exists(os.path.join(music, "escaped.flac")))
where, fmt = fetch(items[4])
check("a purchase with no FLAC comes as the best MP3, and says so", fmt == "MP3")
said = raises(mc.BandcampError, lambda: fetch(items[5]))
check("a web page where the music should be is refused",
      isinstance(said, str) and "web page" in said)
check("no half-downloaded files are left behind",
      not [n for n in os.listdir(music) if n.startswith(".downloading")])

stopped = raises(mc.BandcampStopped, lambda: mc.Bandcamp().download(
    items[0], music, lambda d, t: None, lambda: True))
check("a download can be stopped", stopped is not None and
      not [n for n in os.listdir(music) if n.startswith(".downloading")])

# ----- the sign in goes to Bandcamp only -----
said = raises(mc.BandcampError, lambda: mc.Bandcamp().open("http://example.org/x"))
check("an address that isn't Bandcamp's, and not https, is refused", isinstance(said, str))
sent = {}
real_urlopen = mc.urllib.request.urlopen


def capture(req, timeout=None):
    sent[urllib.parse.urlparse(req.full_url).hostname] = req.get_header("Cookie")
    return io.BytesIO(b"")


mc.urllib.request.urlopen = capture
mc.bc_save({"identity": IDENTITY, "fan_id": 42, "name": "listener"})
for address in ("https://bandcamp.com/x", "https://listener.bandcamp.com/x",
                "https://p4.bcbits.com/download/x", "https://bandcamp.com.example.org/x"):
    mc.Bandcamp().open(address)
mc.urllib.request.urlopen = real_urlopen
check("the sign in goes to bandcamp.com and its own addresses, and nowhere else",
      sent == {"bandcamp.com": f"identity={IDENTITY}",
               "listener.bandcamp.com": f"identity={IDENTITY}",
               "p4.bcbits.com": None, "bandcamp.com.example.org": None})

# ----- signing out -----
mc.bc_forget()
check("signing out removes the sign in", mc.bc_account() is None
      and not os.path.exists(mc.BANDCAMP_ACCOUNT))
check("and Bandcamp then asks to sign in first",
      isinstance(raises(mc.BandcampSignIn, lambda: mc.Bandcamp()), str))

if failed:
    print(f"\n{len(failed)} Bandcamp check(s) FAILED.")
    sys.exit(1)
print("\nAll the Bandcamp checks passed.")
