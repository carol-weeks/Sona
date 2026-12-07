# checks/teamtalk-bot-test.py: tests Sona's TeamTalk bot (the teamtalk-bot
# folder: StreamerBot, made to run in Sona Media Center) and Media Center's
# side of it:
#
# - nothing copy protected is ever downloaded: dl, dlp and both uploaders
#   refuse Apple Music, Amazon Music, Netflix, Disney+, Paramount+, Hulu,
#   Tubi and Spotify, and the Apple Music downloader, gamdl and dla are gone;
# - YouTube through yt-dlp (bot/services/youtube_bridge.py) answers only for
#   YouTube, takes a link "searched" for as that video, and resolves sound;
# - Media Center's control socket (bot/modules/local_control.py) runs
#   commands as the window's own admin user and sends their replies back;
# - the settings Media Center writes for the bot.
#
#     python3 checks/teamtalk-bot-test.py BOT_FOLDER [SONA_FOLDER]
#
# BOT_FOLDER is the installed bot (share/sona-teamtalk-bot) or the
# teamtalk-bot folder; it needs the bot's own Python, libTeamTalk5.so on
# LD_LIBRARY_PATH and libmpv in SONA_LIBMPV (flake.nix's teamtalk-bot check
# sets all three). Nothing is fetched and no TeamTalk server is needed.

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import types
from unittest import mock

bot_dir = os.path.abspath(sys.argv[1])
top = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="teamtalk-bot-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["XDG_RUNTIME_DIR"] = os.path.join(scratch, "run")
os.makedirs(os.environ["XDG_RUNTIME_DIR"], mode=0o700)
os.environ["SONA_TEAMTALK_BOT"] = "1"
sys.path.insert(0, bot_dir)

failed = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failed.append(what)


translator = types.SimpleNamespace(translate=lambda text: text)

# ----- nothing copy protected is downloaded -----
from bot.player.track import PROTECTED_SERVICES, Track  # noqa: E402
from bot.player.enums import State, TrackType  # noqa: E402

check("every copy-protected or subscription service is listed",
      set(PROTECTED_SERVICES) == {"am", "az", "nf", "dp", "pp", "hu", "tb", "sp"})
for gone in ("bot/services/gamdl_downloader.py", "bot/modules/apple_music_downloader.py",
             "bot/commands/artist_choice.py", "bot/commands/format_choice.py"):
    check(f"{gone} is not in Sona's bot", not os.path.exists(os.path.join(bot_dir, gone)))
source = ""
for folder, _subs, files in os.walk(os.path.join(bot_dir, "bot")):
    for name in files:
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                source += f.read()
check("nothing uses gamdl or the Apple Music downloader",
      "import gamdl" not in source and "apple_music_downloader" not in source)

from bot.commands import CommandProcessor  # noqa: E402
import bot.commands as commands_module  # noqa: E402
with open(commands_module.__file__, encoding="utf-8") as f:
    check("there is no dla command", '"dla"' not in f.read())

from bot.modules.uploader import Uploader  # noqa: E402
from bot.modules.playlist_uploader import PlaylistUploader  # noqa: E402
fake_bot = types.SimpleNamespace(config=None, ttclient=None, translator=translator)
with mock.patch("threading.Thread") as thread:
    up = Uploader(fake_bot)
    for service in PROTECTED_SERVICES:
        up(Track(service=service, url="https://example.org/x"), None)
    check("the uploader refuses every protected service", not thread.called)
    up(Track(service="yt", url="https://www.youtube.com/watch?v=aaaaaaaaaaa"), None)
    check("and still uploads a YouTube video", thread.called)
with mock.patch("threading.Thread") as thread:
    PlaylistUploader(fake_bot, up)([Track(service="yt"), Track(service="am")], None)
    check("the playlist uploader refuses a list with anything protected in it",
          not thread.called)

from bot.commands import user_commands  # noqa: E402
sent = []
processor = types.SimpleNamespace(
    bot=None, cache=None, cache_manager=None, config=None, config_manager=None,
    service_manager=None, task_processor=None, translator=translator,
    ttclient=types.SimpleNamespace(send_message=lambda text, user=None, **k: sent.append(text)),
    module_manager=types.SimpleNamespace(
        uploader=mock.Mock(), playlist_uploader=mock.Mock(get_status=lambda uid: None),
        streamer=types.SimpleNamespace(get=lambda arg, admin: [
            Track(service="am", url="https://music.apple.com/us/album/1", name="One"),
            Track(service="am", url="https://music.apple.com/us/album/2", name="Two")])),
    player=types.SimpleNamespace(state=State.Playing,
                                 track=Track(service="am", url="https://music.apple.com/x",
                                             type=TrackType.Default)),
    pending_playlist_download={})
user = types.SimpleNamespace(id=5, is_admin=False)
for service in PROTECTED_SERVICES:
    processor.player.track = Track(service=service, url="https://example.org/x",
                                   type=TrackType.Default)
    said = user_commands.DownloadCommand(processor)("", user)
    check(f"dl refuses {service}", "copy protected" in str(said))
said = user_commands.DownloadPlaylistCommand(processor)("", user)
check("dlp with Apple Music playing refuses", "copy protected" in str(said))
user_commands.DownloadPlaylistCommand(processor)._process(
    "https://music.apple.com/us/album/abc/1", user)
check("dlp with an Apple Music album link refuses",
      any("copy protected" in s for s in sent)
      and not processor.module_manager.playlist_uploader.called)
check("nothing was handed to the uploader", not processor.module_manager.uploader.called)

# ----- YouTube through yt-dlp -----
from bot.services import youtube_bridge as yb  # noqa: E402
from bot import errors  # noqa: E402

bridge = yb.YouTubeBridge()
for address in ("http://127.0.0.1:8000/tone.wav", "https://soundcloud.com/a/b",
                "https://evil.example/youtube.com/watch?v=x"):
    try:
        bridge.info(url=address)
        said = ""
    except errors.ServiceError as e:
        said = str(e)
    check(f"{address} isn't taken as YouTube (it is then played as it is)",
          said == "Invalid YouTube URL")
seen = []


def fake_extract(self, target, **more):
    seen.append((target, more))
    if target.startswith("ytsearch"):
        return {"entries": [{"id": "abcdefghijk", "title": "Found", "uploader": "Them",
                             "url": "https://www.youtube.com/watch?v=abcdefghijk"}]}
    if "music.youtube.com/search" in target:
        raise errors.ServiceError("no music")
    return {"id": "zzzzzzzzzzz", "title": "That one", "uploader": "Him",
            "webpage_url": target, "url": "https://rr1.googlevideo.com/audio",
            "http_headers": {"User-Agent": "UA"}, "duration": 200}


with mock.patch.object(yb.YouTubeBridge, "_extract", fake_extract):
    found = bridge.search("https://www.youtube.com/watch?v=zzzzzzzzzzz", 5)["entries"]
    check("a YouTube link searched for is that very video (qa LINK)",
          len(found) == 1 and found[0]["id"] == "zzzzzzzzzzz")
    found = bridge.search("some words", 3)["entries"]
    check("words are searched on YouTube",
          found[0]["title"] == "Found" and seen[-1][0] == "ytsearch3:some words")
    found = bridge.search("a song", 2, mode="music")["entries"]
    check("a YouTube Music search that fails falls back to YouTube",
          found and seen[-1][0] == "ytsearch2:a song")
    r = bridge.resolve(video_id="zzzzzzzzzzz")
    check("resolving gives the sound's address and its headers",
          r["url"] == "https://rr1.googlevideo.com/audio" and r["http_headers"]["User-Agent"] == "UA"
          and r["id"] == "zzzzzzzzzzz")
    count = len(seen)
    bridge.resolve(video_id="zzzzzzzzzzz")
    check("and a second resolve comes from memory", len(seen) == count)
check("there is no sign-in to keep", bridge.auth_status()["state"] == "no_session")

# ----- sign-in links and Spotify's player, on a Sona computer -----
from bot.modules import public_address  # noqa: E402
portal_cfg = types.SimpleNamespace(host="127.0.0.1", port=5001, public_url="http://127.0.0.1:5001")
base, _how = public_address.resolve(portal_cfg)
check("a sign-in link points at this computer", base == "http://127.0.0.1:5001")
check("with no warning that it only works here (it is used here)",
      public_address.reachability_warning(portal_cfg, base) is None)
from bot.player.engines import librespot_engine as le  # noqa: E402
os.environ["PULSE_SINK"] = "sona_ttbot_main"
engine = le.LibrespotEngine.__new__(le.LibrespotEngine)
engine._device_name, engine._port, engine._dir = "Sona Bot", 5002, scratch
engine._write_config()
with open(os.path.join(scratch, "config.yml")) as f:
    yml = f.read()
check("Spotify plays into the bot's own sound outlet", 'audio_device: "sona_ttbot_main"' in yml)
check("and leaves the keyboard's music keys alone", "mpris_enabled: false" in yml)
check("go-librespot is found on the PATH on Sona",
      le._go_librespot().endswith("go-librespot"))

# ----- the sites played in Google Chrome -----
from bot.player.engines import browser_engine as be  # noqa: E402
with mock.patch.dict(os.environ, {"PATH": scratch}), \
        mock.patch.dict(os.environ, {}, clear=False):
    os.environ.pop("SONA_CHROME", None)
    check("without Google Chrome the sites aren't offered", not be.BrowserEngine.is_supported())
    try:
        be.BrowserEngine(os.path.join(scratch, "browser")).initialize()
        said = ""
    except errors.EngineUnavailableError as e:
        said = str(e)
    check("and the reason says to install Chrome from Sona Manager",
          "Sona Manager" in said and "Google Chrome" in said)
    fake_chrome = os.path.join(scratch, "google-chrome-stable")
    with open(fake_chrome, "w") as f:
        f.write("#!/bin/sh\n")
    os.chmod(fake_chrome, 0o755)
    check("with Google Chrome installed they are", be.BrowserEngine.is_supported()
          and be.sona_chrome() == fake_chrome)

from bot.services import browser_service as bs  # noqa: E402
check("Apple Music in the bot keeps no way to hand its sign-in to a downloader",
      not hasattr(bs.AppleMusicService, "cookies") and not hasattr(be.BrowserEngine, "cookies"))
am_help = bs.AppleMusicService.help_intro(types.SimpleNamespace(translator=translator))
check("and its help says it plays but isn't downloaded",
      "cannot be downloaded" in am_help and "dla" not in am_help)

# ----- Media Center's control socket -----
from bot.modules import local_control as lc  # noqa: E402
from bot.TeamTalk.structs import Channel, ChannelType, Flags  # noqa: E402
from bot.TeamTalk import TeamTalk  # noqa: E402

received = []
stand_in = types.SimpleNamespace(
    config=types.SimpleNamespace(teamtalk=types.SimpleNamespace(nickname="Test Bot")),
    ttclient=types.SimpleNamespace(flags=Flags.CONNECTED | Flags.AUTHORIZED,
                                   channel=Channel(1, "Music", "", 10, ChannelType.Default)),
    player=types.SimpleNamespace(state=State.Playing, volume=40,
                                 track=types.SimpleNamespace(name="A song", url="")),
    command_processor=lambda message: received.append(message))
path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "sona-media-center", "test", "control.sock")
control = lc.LocalControl(stand_in, path)
control.start()
check("the socket's folder is yours only", os.stat(os.path.dirname(path)).st_mode & 0o077 == 0)
client = socket.socket(socket.AF_UNIX)
client.connect(path)
client.settimeout(5)
client.sendall(b'{"status": true}\n{"cmd": "p some song"}\nnot json\n')
status = json.loads(client.recv(65536).decode().splitlines()[0])["status"]
check("status says connected, logged in, the channel, the song and the volume",
      status["connected"] and status["logged_in"] and status["channel"] == "Music"
      and status["track"] == "A song" and status["volume"] == 40 and status["state"] == "Playing")
end = time.time() + 5
while not received and time.time() < end:
    time.sleep(0.05)
message = received[0] if received else None
check("a command reaches the bot as the window's own admin user",
      message is not None and message.text == "p some song"
      and message.user.id == lc.LOCAL_USER_ID and message.user.is_admin
      and message.user.username == lc.LOCAL_USERNAME)
# A reply to the window's user goes down the socket, not to TeamTalk.
tt_sent = []
fake_tt = types.SimpleNamespace(local_control=control,
                                tt=types.SimpleNamespace(doTextMessage=tt_sent.append,
                                                         getMyUserID=lambda: 1,
                                                         getMyChannelID=lambda: 1))
TeamTalk.send_message(fake_tt, "Playing A song", message.user)
TeamTalk.send_message(fake_tt, "Hello again", lc.LOCAL_USER_ID)
lines = []
end = time.time() + 5
while len(lines) < 2 and time.time() < end:
    lines += [json.loads(x) for x in client.recv(65536).decode().splitlines() if x]
check("replies to the window come back on the socket",
      [x.get("reply") for x in lines[:2]] == ["Playing A song", "Hello again"])
check("and none of them goes to TeamTalk", tt_sent == [])
client.close()
control.close()
check("closing removes the socket", not os.path.exists(path))

# ----- Media Center's side -----
loader = importlib.machinery.SourceFileLoader(
    "media_center", os.path.join(top, "sona-media-center", "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)

settings = mc.ttbot_settings()
check("a new bot's settings: port 10333, channel /, nickname Sona Bot",
      settings["tcp_port"] == "10333" and settings["channel"] == "/"
      and settings["nickname"] == "Sona Bot" and settings["hostname"] == "")
check("nothing starts without a server", "address" in (mc.ttbot_problem(settings) or ""))
settings.update(hostname=" tt.example.org ", username="bot", password="secret", tcp_port="1234",
                udp_port="", admins="me, you ,", license_name="Me", license_key="KEY")
check("with a server and a user name it may start", mc.ttbot_problem(settings) is None)
old = {"config_version": 3, "general": {"language": "pt"},
       "teamtalk": {"status": "Hi", "users": {"banned_users": ["x"]}},
       "services": {"yt": {"search_results": 3}, "sp": {"enabled": True}}}
cfg = mc.ttbot_config(settings, 4567, old, portal_port=5001, spotify_port=5002)
tt = cfg["teamtalk"]
check("the server, the ports (UDP as TCP when empty) and the account",
      tt["hostname"] == "tt.example.org" and tt["tcp_port"] == 1234 and tt["udp_port"] == 1234
      and tt["username"] == "bot" and tt["password"] == "secret")
check("admins are a list, without blanks", tt["users"]["admins"] == ["me", "you"])
check("the SDK licence goes in", tt["license_name"] == "Me" and tt["license_key"] == "KEY")
check("changes made with the bot's own menu stay",
      cfg["general"]["language"] == "pt" and tt["status"] == "Hi"
      and tt["users"]["banned_users"] == ["x"] and cfg["services"]["yt"]["search_results"] == 3)
check("mpv plays into the bot's own outlet, through pulse",
      cfg["sound_devices"]["output_device_name"] == f"pulse/{mc.TTBOT_SINK}")
check("and the bot sends that outlet's sound to the channel",
      cfg["sound_devices"]["input_device_name"] == f"{mc.TTBOT_SINK}.monitor")
check("YouTube plays, with no browser sign-in",
      cfg["services"]["yt"]["enabled"] and not cfg["services"]["yt"]["browser_sign_in"])
check("every service is on: YouTube, podcasts, Spotify, AudioVault and the sites "
      "played in Chrome", all(cfg["services"][s]["enabled"] for s in
                              ("yt", "ytm", "pc", "sp", "av", "nf", "dp", "am", "az", "pp",
                               "hu", "tb")))
check("the page can connect every account that needs one",
      [c for c, _n in mc.TTBOT_ACCOUNTS] == ["sp", "av", "nf", "dp", "am", "az", "pp", "hu"])
check("Spotify's player gets the free port, and the bot's nickname",
      cfg["services"]["sp"]["api_port"] == 5002 and cfg["services"]["sp"]["device_name"] == "Sona Bot")
portal = cfg["auth_portal"]
check("the account portal is on, on this computer only, with its links pointing here",
      portal["enabled"] and portal["host"] == "127.0.0.1" and portal["port"] == 5001
      and portal["public_url"] == "http://127.0.0.1:5001")
check("the stream relay gets the free port given", cfg["player"]["stream_proxy_port"] == 4567)
check("a refused password is said plainly",
      "user name or password" in (mc.ttbot_trouble("ERROR Invalid username or password") or ""))
banner = ('TeamTalk 5 DLL running in TRAIL MODE.\nCheck out the "License TeamTalk 5 SDK" '
          "section in the SDK's documentation for licensing information!")
check("the SDK's start-up banner alone isn't taken for an ended trial",
      mc.ttbot_trouble(banner) is None)
check("an expired trial is said, with what to do",
      "licence" in (mc.ttbot_trouble(banner + "\nTrial period expired") or ""))
mc.ttbot_save_settings(settings)
check("the page's settings are readable only by you",
      os.stat(mc.TTBOT_SETTINGS).st_mode & 0o077 == 0)
check("and come back as they were saved", mc.ttbot_settings()["hostname"] == " tt.example.org ")

if failed:
    print(f"\n{len(failed)} failed.")
    sys.exit(1)
print("\nAll passed.")
