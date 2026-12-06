# checks/audiovault-test.py: tests the part of Sona Media Center that talks
# to Audio Vault (films and television with audio description), against a
# small stand-in for the website that runs inside this test.
#
#     python3 checks/audiovault-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# The stand-in listens on this computer alone (127.0.0.1); the real
# audiovault.net is never asked, and nothing outside a scratch folder is
# read or written.
#
# Why it matters: what comes down is a file from the internet that gets
# unpacked into someone's home folder, and their password is kept. A zip
# must not be able to write outside its own folder, a web page must not be
# kept as if it were a film, and the password file must be theirs alone.

import atexit
import http.server
import importlib.machinery
import importlib.util
import io
import os
import shutil
import stat
import sys
import tempfile
import threading
import urllib.parse
import zipfile

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="audiovault-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")

EMAIL, PASSWORD = "someone@example.org", "correct horse"
MP3 = b"ID3" + b"\x00" * 5000


def a_zip(names):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name in names:
            z.writestr(name, MP3)
    return data.getvalue()


MOVIES = """<table><tr><th>ID</th><th>Name</th><th>Download</th></tr>
<tr><td>101</td><td>Spaceballs (1987) [AudioVault Original]</td><td><a href="{base}/download/101">Download</a></td></tr>
<tr><td>102</td><td>Spaceballs (1987) [TTS]</td><td><a href="{base}/download/102">Download</a></td></tr>
</table>"""
SHOWS = """<table><tr><th>ID</th><th>Name</th><th>Download</th></tr>
<tr><td>202</td><td>Family Guy - Season 02 (2000)</td><td><a href="{base}/download/202">Download</a></td></tr>
<tr><td>201</td><td>Family Guy - Season 01 (1999)</td><td><a href="{base}/download/201">Download</a></td></tr>
<tr><td>210</td><td>Family Guy S09E09 Road to the North Pole Pt 2</td><td><a href="{base}/download/210">Download</a></td></tr>
<tr><td>300</td><td>Planet Earth</td><td><a href="{base}/download/300">Download</a></td></tr>
</table>"""
DOWNLOADS = {
    101: ("audio/mpeg", 'attachment; filename="Spaceballs.mp3"', MP3),
    201: ("application/zip", 'attachment; filename="Family Guy S01.zip"',
          a_zip(["Family Guy S01/E10 last.mp3", "Family Guy S01/E2 second.mp3",
                 "Family Guy S01/E1 first.mp3", "Family Guy S01/readme.txt"])),
    # A zip that tries to write outside its folder.
    202: ("application/zip", 'attachment; filename="bad.zip"', a_zip(["../../escaped.mp3"])),
    # A web page where the film should be.
    300: ("text/html; charset=utf-8", "", b"<html>Sorry</html>"),
    # A zip with no sound in it.
    210: ("application/zip", 'attachment; filename="notes.zip"', a_zip(["notes.txt"])),
    # No name given at all: the kind of file has to decide.
    102: ("audio/mpeg", "", MP3),
}
signed_in_tokens = set()
seen = {"logins": 0}


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def base(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def signed_in(self):
        cookie = self.headers.get("Cookie") or ""
        return any(f"session={t}" in cookie for t in signed_in_tokens)

    def page(self, text, status=200, headers=()):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, where, headers=()):
        self.send_response(302)
        self.send_header("Location", self.base() + where)
        self.send_header("Content-Length", "0")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path == "/login":
            self.page('<form method="post"><input type="hidden" name="_token" value="tok123">'
                      '<input name="email"><input name="password"></form>')
        elif url.path in ("/movies", "/shows"):
            words = (query.get("search") or [""])[0].lower()
            table = MOVIES if url.path == "/movies" else SHOWS
            if words == "nothing":
                table = "<table><tr><th>ID</th><th>Name</th><th>Download</th></tr></table>"
            self.page(table.format(base=self.base()))
        elif url.path.startswith("/download/"):
            if not self.signed_in():
                self.redirect("/login")
                return
            number = int(url.path.rsplit("/", 1)[1])
            if number not in DOWNLOADS:
                self.page("gone", 404)
                return
            kind, disposition, body = DOWNLOADS[number]
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            if disposition:
                self.send_header("Content-Disposition", disposition)
            self.end_headers()
            self.wfile.write(body)
        elif url.path == "/home":
            self.page("welcome")
        else:
            self.page("no", 404)

    def do_POST(self):
        form = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        if self.path == "/login":
            seen["logins"] += 1
            good = (form.get("_token") == ["tok123"] and form.get("email") == [EMAIL]
                    and form.get("password") == [PASSWORD])
            if good:
                token = f"t{len(signed_in_tokens) + 1}"
                signed_in_tokens.add(token)
                self.redirect("/home", [("Set-Cookie", f"session={token}; Path=/")])
            else:
                self.redirect("/login")
        else:
            self.page("no", 404)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["SONA_AUDIOVAULT_URL"] = f"http://127.0.0.1:{server.server_port}"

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
        return False if kind is not Exception else str(e)
    return False


folder = os.path.join(scratch, "Described Movies")
os.makedirs(folder)
nothing = lambda *a: None       # noqa: E731
never = lambda: False           # noqa: E731

# ----- words -----
check("a name's brackets come out", mc.av_spoken("Spaceballs (1987) [AudioVault Original]")
      == "Spaceballs (1987), AudioVault Original")
check("TTS is said in words", mc.av_spoken("Spaceballs (1987) [TTS]")
      == "Spaceballs (1987), described by a computer voice")

# ----- searching, signed out -----
av = mc.AudioVault()
found = av.search("anything")
films = [i for i in found if i["kind"] == "movie"]
shows = [i for i in found if i["kind"] == "show"]
check("two films found", [f["id"] for f in films] == [101, 102])
check("seasons are gathered under their programme",
      [s["name"] for s in shows] == ["Family Guy", "Planet Earth"])
guy = shows[0]["seasons"]
check("seasons in order, a single episode after them",
      [s["id"] for s in guy] == [201, 202, 210])
check("a season is named plainly", guy[0]["name"] == "Season 1 (1999)")
check("an episode is named plainly",
      guy[2]["name"] == "Season 9, episode 9: Road to the North Pole Pt 2")
check("a season knows what its folder will be called",
      guy[0]["title"] == "Family Guy, Season 1 (1999)")
check("a search with no results gives an empty list", av.search("nothing") == [])

# ----- downloading needs a sign in -----
check("no account: a download asks for a sign in",
      raises(mc.AudioVaultSignIn, lambda: av.download(101, folder, nothing, never)))
check("nothing is left behind by that", os.listdir(folder) == [])
check("a wrong password is refused in plain words",
      raises(mc.AudioVaultSignIn, lambda: av.sign_in(EMAIL, "wrong"))
      == "Audio Vault did not accept that email address and password.")
av.sign_in(EMAIL, PASSWORD)
mc.av_save_account(EMAIL, PASSWORD)
check("the account is kept", mc.av_account() == (EMAIL, PASSWORD))
for path in (mc.AUDIOVAULT_ACCOUNT, mc.AUDIOVAULT_COOKIES):
    mode = stat.S_IMODE(os.stat(path).st_mode)
    check(f"{os.path.basename(path)} can be read by its owner only", mode == 0o600)

# ----- a film: one sound file -----
steps = []
part, name = av.download(101, folder, lambda d, t: steps.append((d, t)), never)
check("the name comes from Audio Vault", name == "Spaceballs.mp3")
check("progress was reported, to the end", steps and steps[-1] == (len(MP3), len(MP3)))
where = mc.av_keep(part, name, "Spaceballs (1987), AudioVault Original", folder)
check("a film is kept under its title",
      where == os.path.join(folder, "Spaceballs (1987), AudioVault Original.mp3")
      and open(where, "rb").read() == MP3)
check("the unfinished file is gone", not os.path.exists(part))
part, name = av.download(102, folder, nothing, never)
check("with no name given, the kind of file decides the ending", name.endswith(".mp3"))
where2 = mc.av_keep(part, name, "Spaceballs (1987), AudioVault Original", folder)
check("a second one of the same title does not write over the first",
      where2 != where and os.path.exists(where) and os.path.exists(where2))

# ----- a season: a zip -----
part, name = av.download(201, folder, nothing, never)
where = mc.av_keep(part, name, "Family Guy, Season 1 (1999)", folder)
check("a season is unpacked into a folder of its own", os.path.isdir(where)
      and os.path.basename(where) == "Family Guy, Season 1 (1999)")
check("only its sound files are taken, flat",
      sorted(os.listdir(where), key=mc.natural) == ["E1 first.mp3", "E2 second.mp3", "E10 last.mp3"])
check("the zip itself is gone", not os.path.exists(part))
books = mc.list_audiobooks(folder)
season = next(b for b in books if b["title"] == "Family Guy, Season 1 (1999)")
check("it is listed with its parts in order",
      [os.path.basename(f) for f in season["files"]] == ["E1 first.mp3", "E2 second.mp3", "E10 last.mp3"])
check("the films are listed too", {b["title"] for b in books} >= {
    "Spaceballs (1987), AudioVault Original", "Family Guy, Season 1 (1999)"})

# ----- what must be refused -----
before = sorted(os.listdir(folder))
part, name = av.download(202, folder, nothing, never)
check("a zip that points outside its folder is refused",
      raises(mc.AudioVaultError, lambda: mc.av_keep(part, name, "Bad", folder))
      == "Audio Vault sent a zip file that is not safe to open.")
check("and wrote nothing, anywhere",
      sorted(os.listdir(folder)) == before
      and not os.path.exists(os.path.join(scratch, "escaped.mp3"))
      and not os.path.exists(os.path.join(os.path.dirname(scratch), "escaped.mp3")))
part, name = av.download(210, folder, nothing, never)
check("a zip with no sound in it is refused",
      raises(mc.AudioVaultError, lambda: mc.av_keep(part, name, "Notes", folder))
      == "Audio Vault sent a zip file with no sound in it.")
check("a web page is not kept as a film",
      raises(mc.AudioVaultError, lambda: av.download(300, folder, nothing, never)))
check("one that Audio Vault no longer has is said so",
      raises(mc.AudioVaultError, lambda: av.download(999, folder, nothing, never))
      == "Audio Vault no longer has that one.")
check("a stopped download leaves nothing behind",
      raises(mc.AudioVaultStopped, lambda: av.download(101, folder, nothing, lambda: True)) is not False
      and sorted(os.listdir(folder)) == before)

# ----- the sign in is remembered, and renewed when it has run out -----
logins = seen["logins"]
again = mc.AudioVault()
part, name = again.download(101, folder, nothing, never)
mc.av_remove(part)
check("another run is still signed in (the cookies were kept)", seen["logins"] == logins)
signed_in_tokens.clear()        # the site forgets everyone
part, name = again.download(101, folder, nothing, never)
mc.av_remove(part)
check("a sign in that ran out is renewed by itself, once", seen["logins"] == logins + 1)
mc.av_save_account(EMAIL, "changed elsewhere")
signed_in_tokens.clear()
check("a password that no longer works is said, not tried for ever",
      raises(mc.AudioVaultSignIn, lambda: again.download(101, folder, nothing, never)))
mc.av_forget()
check("signing out forgets the account and the cookies",
      mc.av_account() is None and not os.path.exists(mc.AUDIOVAULT_COOKIES))

# ----- the website is away -----
server.shutdown()
server.server_close()
check("no answer from Audio Vault is said in plain words",
      raises(mc.AudioVaultError, lambda: mc.AudioVault().search("x"))
      == "Audio Vault could not be reached. Check the internet connection and try again.")

print()
if failed:
    print(f"{len(failed)} failed:")
    for what in failed:
        print("  " + what)
    sys.exit(1)
print("All the Audio Vault checks passed.")
