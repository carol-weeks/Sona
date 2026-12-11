# checks/siriusxm-test.py: tests the part of Sona Media Center that plays
# SiriusXM with your own subscription, against a stand-in for SiriusXM's web
# player gateway that runs inside this test.
#
#     python3 checks/siriusxm-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only;
# with ffmpeg on the PATH it also plays a locked stream right through the
# go-between, as mpv would. Nothing here talks to SiriusXM: the stand-in
# listens on this computer alone (127.0.0.1), and nothing outside a scratch
# folder is read or written. The stand-in's answers are made up from what
# open-source SiriusXM players expect; no real SiriusXM account was used.
#
# Why it matters: the password is kept, so its file must be yours alone,
# and the go-between hands out a key with your session, so nothing else on
# the computer may use it, and it must fetch nothing but SiriusXM's own
# addresses. A wrong password, a session that ran out and a changed
# SiriusXM must all be said in plain words.

import atexit
import http.server
import importlib.machinery
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="siriusxm-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["XDG_STATE_HOME"] = os.path.join(scratch, "state")

EMAIL, PASSWORD = "listener@example.org", "correct horse"
KEY_ID = "0f0e0d0c-0b0a-4909-8807-060504030201"
KEY = bytes(range(16))
HITS = "194adbca-34d6-cb94-b153-3488ee563308"
seen = {"devices": 0, "logins": 0, "tunes": 0, "keys": 0, "expire_next": False,
        "auth": []}
tokens = set()
# Filled in when ffmpeg can make a locked stream (see the end).
hls = {"media": None, "pieces": {}}


def media_playlist():
    if hls["media"]:
        return hls["media"]
    return ("#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:10\n#EXT-X-MEDIA-SEQUENCE:7\n"
            f'#EXT-X-KEY:METHOD=AES-128,URI="https://api.edge-gateway.siriusxm.com/playback/key/v1/{KEY_ID}"\n'
            "#EXTINF:10.0,\npieces/seg7.aac\n#EXTINF:10.0,\npieces/seg8.aac\n")


class Gateway(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def base(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def reply(self, data, status=200, kind="application/json"):
        body = data if isinstance(data, bytes) else (
            data.encode() if isinstance(data, str) else json.dumps(data).encode())
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def bearer(self):
        return (self.headers.get("Authorization") or "").removeprefix("Bearer ")

    def browser_like(self):
        return "Mozilla/5.0" in (self.headers.get("User-Agent") or "")

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(size) or b"{}")
        if not self.browser_like():
            return self.reply("<html>Forbidden</html>", 403, "text/html")
        path = self.path.split("?")[0]
        if path == "/device/v1/devices":
            seen["devices"] += 1
            return self.reply({"deviceId": "dev-1", "grant": "device-grant"}, 201)
        if path == "/session/v1/sessions/anonymous":
            if self.bearer() != "device-grant":
                return self.reply({"code": "unauthorized"}, 401)
            return self.reply({"accessToken": "anon-token",
                               "accessTokenExpiresAt": "2099-01-01T00:00:00Z"})
        if path == "/identity/v1/identities/authenticate/password":
            if self.bearer() != "anon-token":
                return self.reply({"code": "unauthorized"}, 401)
            special = {"locked@example.com": ({"code": "userServices.identity.accountLocked"}, 403),
                       "busy@example.com": ({"code": "tooManyRequests"}, 429),
                       "odd@example.com": ({"code": "userServices.identity.somethingNew",
                                            "description": "Something new happened"}, 400),
                       "otp@example.com": ({"challengeId": "c-1", "challengeType": "otp"}, 200)}
            if body.get("handle") in special:
                answer, status = special[body["handle"]]
                return self.reply(answer, status)
            if body != {"handle": EMAIL, "password": PASSWORD}:
                return self.reply({"code": "userServices.identity.badCredentials"}, 400)
            return self.reply({"identityId": "id-1", "grant": "identity-grant"})
        if path == "/session/v1/sessions/authenticated":
            if self.bearer() != "identity-grant":
                return self.reply({"code": "unauthorized"}, 401)
            seen["logins"] += 1
            token = f"access-{seen['logins']}"
            tokens.add(token)
            return self.reply({"session": {"accessToken": token,
                                           "accessTokenExpiresAt": "2099-01-01T00:00:00Z"}})
        if not self.signed_in():
            return self.reply({"code": "unauthorized"}, 401)
        if path == "/playback/play/v1/tuneSource":
            seen["tunes"] += 1
            if body.get("id") == "not-mine":
                return self.reply({"streams": [{"urls": []}]})
            return self.reply({"streams": [{"urls": [
                {"url": self.base() + "/hls/backup.m3u8", "isPrimary": False},
                {"url": self.base() + "/hls/master.m3u8", "isPrimary": True}]}]})
        if path == "/playback/play/v1/liveUpdate":
            now = time.time()

            def stamp(t):
                return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
            return self.reply({"items": [
                {"artistName": "Old Band", "name": "Old Song", "startTime": stamp(now - 600),
                 "endTime": stamp(now - 300)},
                {"artistName": "Dua Lipa", "name": "Houdini", "startTime": stamp(now - 60),
                 "endTime": stamp(now + 120)}]})
        return self.reply({"message": "no"}, 404)

    def signed_in(self):
        token = self.bearer()
        seen["auth"].append(token)
        if seen["expire_next"] and token in tokens:
            seen["expire_next"] = False
            tokens.discard(token)
        return token in tokens

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path.startswith("/hls/"):
            # The stream needs no sign in, only the look of a web browser.
            if not self.browser_like():
                return self.reply("<html>Forbidden</html>", 403, "text/html")
            if url.path == "/hls/master.m3u8":
                return self.reply("#EXTM3U\n"
                                  "#EXT-X-STREAM-INF:BANDWIDTH=64000,CODECS=\"mp4a.40.2\"\n"
                                  "low/variant_64k.m3u8\n"
                                  "#EXT-X-STREAM-INF:BANDWIDTH=281600,CODECS=\"mp4a.40.2\"\n"
                                  "high/variant_256k.m3u8\n", kind="application/vnd.apple.mpegurl")
            if url.path == "/hls/high/variant_256k.m3u8":
                return self.reply(media_playlist(), kind="application/vnd.apple.mpegurl")
            name = url.path.rsplit("/", 1)[-1]
            if name in hls["pieces"]:
                return self.reply(hls["pieces"][name], kind="audio/aac")
            if name.startswith("seg"):
                return self.reply(b"piece " + name.encode(), kind="audio/aac")
            return self.reply("no", 404, "text/plain")
        if not self.browser_like():
            return self.reply("<html>Forbidden</html>", 403, "text/html")
        if not self.signed_in():
            return self.reply({"code": "unauthorized"}, 401)
        if url.path == "/relationship/v1/container/all-channels":
            q = urllib.parse.parse_qs(url.query)
            if q.get("entityId") != ["403ab6a5-d3c9-4c2a-a722-a94a6a5fd056"]:
                return self.reply({"message": "no"}, 404)

            def channel(ident, name, number, about, kind="channel-linear", **deco):
                return {"entity": {"id": ident, "type": kind, "texts": {
                    "title": {"default": name}, "description": {"default": about}}},
                    "decorations": dict(channelNumber=number, contentTypeLabel="Music", **deco)}
            return self.reply({"container": {"id": "c", "sets": [{"items": [
                channel("howard-100", "Howard 100", 100, "Howard Stern", unentitled=True),
                channel(HITS, "SiriusXM Hits 1", 2, "Today's hits"),
                {"entity": {"id": "show-1", "type": "show",
                            "texts": {"title": {"default": "A show"}}}},
                channel("xtra-1", "Pop Rocks Xtra", None, "More pop", kind="channel-xtra"),
                channel(HITS, "SiriusXM Hits 1", 2, "Today's hits"),
            ]}]}})
        if url.path.startswith("/playback/key/v1/"):
            seen["keys"] += 1
            if url.path.rsplit("/", 1)[-1] != KEY_ID:
                return self.reply({"message": "no"}, 404)
            import base64
            return self.reply({"keyId": KEY_ID, "key": base64.b64encode(KEY).decode()})
        return self.reply({"message": "no"}, 404)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["SONA_SIRIUSXM_API"] = f"http://127.0.0.1:{server.server_port}"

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


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


# ----- signing in -----
check("not signed in at first", mc.sxm_account() is None)
said = raises(mc.SiriusXMSignIn, lambda: mc.SiriusXM().sign_in(EMAIL, "wrong"))
check("a wrong password is said plainly", isinstance(said, str) and
      "did not accept that email address and password" in said)
check("and nothing is kept", mc.sxm_account() is None)
check("a wrong password also says what to do without a password",
      isinstance(said, str) and "with Apple or Google" in said)
said = raises(mc.SiriusXMSignIn, lambda: mc.SiriusXM().sign_in("locked@example.com", "x"))
check("a locked account is said as locked", isinstance(said, str) and "locked" in said)
said = raises(mc.SiriusXMError, lambda: mc.SiriusXM().sign_in("busy@example.com", "x"))
check("too many tries says wait", isinstance(said, str) and "too many sign in tries" in said)
said = raises(mc.SiriusXMSignIn, lambda: mc.SiriusXM().sign_in("odd@example.com", "x"))
check("an unknown reason gives SiriusXM's own words and code", isinstance(said, str)
      and "Something new happened" in said and "somethingNew" in said)
said = raises(mc.SiriusXMSignIn, lambda: mc.SiriusXM().sign_in("otp@example.com", "x"))
check("an extra check (a code) is said plainly", isinstance(said, str) and "extra check" in said)
check("still nothing is kept", mc.sxm_account() is None)
log = open(mc.SIRIUSXM_LOG).read() if os.path.exists(mc.SIRIUSXM_LOG) else ""
check("the sign in steps are logged", "check the email address and password: 401" not in log
      and "check the email address and password: 403 userServices.identity.accountLocked" in log)
check("the log has no email address, password or session",
      log and EMAIL not in log and PASSWORD not in log and "wrong" not in log
      and "anon-token" not in log and "device-grant" not in log and "@" not in log)
check("an extra check's log names what was asked", "fields: challengeId,challengeType" in log)
mc.SiriusXM().sign_in(EMAIL, PASSWORD)
check("the right password signs in", mc.sxm_account() == (EMAIL, PASSWORD))
mode = stat.S_IMODE(os.stat(mc.SIRIUSXM_ACCOUNT).st_mode)
check("the password and session are in a file only you can read", mode == 0o600)
check("this computer was registered once", seen["devices"] == 1)
check("the session is a web player's one", mc.sxm_state().get("token") == "access-1")
mc.SiriusXM().sign_in(EMAIL, PASSWORD)
check("signing in again uses the same registration", seen["devices"] == 1)

# ----- the channels -----
channels = mc.SiriusXM().channels()
check("channels only (no shows), each once, by number, those with none last",
      [c["name"] for c in channels] == ["SiriusXM Hits 1", "Howard 100", "Pop Rocks Xtra"])
check("a channel's row says its number, kind and description",
      channels[0]["about"] == "channel 2, Music, Today's hits")
check("a channel not in your plan says so", channels[1]["about"].endswith("not in your plan"))
check("a channel is a station that plays through SiriusXM, and can be a favorite",
      channels[0]["service"] == "siriusxm" and channels[0]["id"] == f"channel-linear:{HITS}"
      and "siriusxm" in mc.SERVICES)
check("SiriusXM channels may not be recorded", "siriusxm" in mc.NOT_RECORDED)

# ----- a session that ran out -----
logins = seen["logins"]
seen["expire_next"] = True
check("a session SiriusXM no longer takes is renewed by itself, once",
      len(mc.SiriusXM().channels()) == 3 and seen["logins"] == logins + 1)
state = mc.sxm_state()
state["until"] = "2000-01-01T00:00:00Z"
mc.sxm_save(state)
logins = seen["logins"]
mc.SiriusXM().channels()
check("a session about to run out is renewed before it is used",
      seen["logins"] == logins + 1)

# ----- what is on -----
check("what is on now is the song playing now, not the one before",
      mc.SiriusXM().now_playing(f"channel-linear:{HITS}") == "Dua Lipa, Houdini")
check("nothing known is nothing said", mc.sxm_now({"items": []}) is None
      and mc.sxm_now("odd") is None)

# ----- the go-between -----
url = mc.sxm_url(f"channel-linear:{HITS}")
relay = mc.SiriusXMRelay.get()
check("a channel plays from this computer alone, at an address with a secret in it",
      url.startswith("http://127.0.0.1:") and relay.secret in url)
check("the best sound is chosen (256 kilobits, not 64)",
      relay.playlist.endswith("/hls/high/variant_256k.m3u8"))
status, body = get(url)
text = body.decode()
check("the playlist comes through", status == 200 and "#EXTINF:10.0," in text)
check("its key is fetched through the go-between",
      f'URI="{relay.base}/key/{KEY_ID}"' in text and "siriusxm.com" not in text.split("piece?")[0])
pieces = [ln for ln in text.splitlines() if ln.startswith(relay.base + "/piece?u=")]
check("so are its pieces", len(pieces) == 2)
status, body = get(f"{relay.base}/key/{KEY_ID}")
check("the key is the sixteen bytes SiriusXM gave", status == 200 and body == KEY)
keys = seen["keys"]
get(f"{relay.base}/key/{KEY_ID}")
check("the key is asked for once, not for every piece", seen["keys"] == keys)
status, body = get(pieces[0])
check("a piece comes through as it is", status == 200 and body == b"piece seg7.aac")
wrong = url.replace(relay.secret, "guessed")
check("without the secret nothing is given", get(wrong)[0] == 404
      and get(f"http://127.0.0.1:{relay.server.server_port}/key/{KEY_ID}")[0] == 404)
other = relay.base + "/piece?u=" + urllib.parse.quote("http://example.org/x", safe="")
check("the go-between fetches nothing but SiriusXM's own addresses", get(other)[0] == 502)
check("nor a key that isn't one", get(f"{relay.base}/key/..%2f..%2fetc")[0] in (404, 502))
said = raises(mc.SiriusXMError, lambda: mc.sxm_url("channel-linear:not-mine"))
check("a channel not offered says it may not be in your plan",
      isinstance(said, str) and "may not be in your plan" in said)
said = raises(mc.SiriusXMError, lambda: mc.sxm_url("favourite:odd"))
check("a station that isn't a channel is said", isinstance(said, str) and "isn't" in said)
check("SiriusXM's words are said when a channel won't play (they are an OSError)",
      issubclass(mc.SiriusXMError, OSError))

# ----- a changed SiriusXM -----
check("a playlist with no key id is said to need an update",
      "needs updating" in str(raises(mc.SiriusXMError, lambda: mc.sxm_rewrite(
          '#EXT-X-KEY:METHOD=AES-128,URI="https://x.siriusxm.com/key"\n', "https://x/",
          str, str))))
check("a channel list it can't read is said to need an update",
      mc.sxm_channels({"container": {"sets": [{"items": [{"odd": 1}]}]}}) == [])

# ----- no internet -----
real = mc.SIRIUSXM_API
mc.SIRIUSXM_API = "http://127.0.0.1:9"
said = raises(mc.SiriusXMError, lambda: mc.SiriusXM().call("GET", "x"))
mc.SIRIUSXM_API = real
check("no internet is said as such", isinstance(said, str) and "couldn't be reached" in said)

# ----- signing out -----
mc.sxm_forget()
check("signing out removes the password and the session",
      not os.path.exists(mc.SIRIUSXM_ACCOUNT) and mc.sxm_account() is None)
said = raises(mc.SiriusXMSignIn, lambda: mc.SiriusXM().channels())
check("and SiriusXM then asks to sign in first", isinstance(said, str) and "Sign in" in said)

# ----- a locked stream, played right through (needs ffmpeg) -----
if shutil.which("ffmpeg"):
    mc.SiriusXM().sign_in(EMAIL, PASSWORD)
    work = os.path.join(scratch, "hls")
    os.makedirs(work)
    with open(os.path.join(work, "key.bin"), "wb") as f:
        f.write(KEY)
    with open(os.path.join(work, "keyinfo"), "w") as f:
        f.write(f"https://api.edge-gateway.siriusxm.com/playback/key/v1/{KEY_ID}\n"
                f"{os.path.join(work, 'key.bin')}\n")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=8", "-c:a", "aac", "-f", "hls",
                    "-hls_time", "2", "-hls_list_size", "0", "-hls_key_info_file",
                    os.path.join(work, "keyinfo"), "-hls_segment_filename",
                    os.path.join(work, "seg%d.ts"), os.path.join(work, "out.m3u8")],
                   check=True)
    hls["media"] = open(os.path.join(work, "out.m3u8")).read()
    for name in os.listdir(work):
        if name.startswith("seg"):
            hls["pieces"][name] = open(os.path.join(work, name), "rb").read()
    url = mc.sxm_url(f"channel-linear:{HITS}")
    got = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", url, "-f", "s16le", "-"],
                         capture_output=True, timeout=60)
    check("a locked stream plays right through the go-between (ffmpeg decoded "
          f"{len(got.stdout)} bytes)", got.returncode == 0 and len(got.stdout) > 44100 * 2 * 6)
else:
    print("skip  a locked stream, played right through (ffmpeg isn't here)")

if failed:
    print(f"\n{len(failed)} SiriusXM check(s) FAILED.")
    sys.exit(1)
print("\nAll the SiriusXM checks passed.")
