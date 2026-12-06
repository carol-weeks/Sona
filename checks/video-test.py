"""Check Films and Videos with Python alone: python3 checks/video-test.py [SONA FOLDER].

The library is local. The stand-ins are a Videos folder, ffprobe's JSON
and mpv's control socket replies. With FFmpeg, also make tiny real films.
With mpv as well, exercise its real control socket with sound sent to null.
No display, desktop settings, film collection or website is needed.
"""

import atexit
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

root = Path(sys.argv.pop(1) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
scratch = tempfile.TemporaryDirectory(prefix="vid-", dir="/tmp")
atexit.register(scratch.cleanup)
home = Path(scratch.name)
for variable, directory in (("HOME", home), ("XDG_CONFIG_HOME", home / "config"),
                            ("XDG_CACHE_HOME", home / "cache"), ("XDG_RUNTIME_DIR", home / "run"),
                            ("XDG_STATE_HOME", home / "state"), ("XDG_DATA_HOME", home / "data")):
    directory.mkdir(mode=0o700, exist_ok=True)
    os.environ[variable] = str(directory)
for variable in ("DISPLAY", "WAYLAND_DISPLAY"):
    os.environ.pop(variable, None)
os.environ["SONA_MEDIA_MPV_ARGS"] = "--no-config --no-load-scripts --ao=null --vo=null --force-window=no"
mpv_config = home / "config/mpv"
mpv_config.mkdir()
(mpv_config / "mpv.conf").write_text("ao=null\n")
loader = importlib.machinery.SourceFileLoader("media", str(root / "sona-media-center/sona-media-center"))
media = importlib.util.module_from_spec(importlib.util.spec_from_loader("media", loader))
loader.exec_module(media)


def stream(index, tags=None, **flags):
    return {"index": index, "codec_type": "audio", "channels": 2,
            "tags": tags or {}, "disposition": flags}


STREAMS = [
    {"index": 0, "codec_type": "video"},
    stream(1, {"language": "eng"}, default=1),
    {"index": 2, "codec_type": "subtitle"},
    stream(3, {"language": "nar"}, visual_impaired=1, dependent=1),
    stream(4, {"LANGUAGE": "eng", "HANDLER_NAME": "English AD"}),
]
PROBE = {"format": {"duration": "80.90"}, "streams": STREAMS}
# An external file, a subtitle, and IDs that differ from both the file's
# stream indices and the order of its audio tracks.
PLAYER_TRACKS = [{"type": "audio", "ff-index": 4, "id": 7},
                 {"type": "sub", "ff-index": 2, "id": 1},
                 {"type": "audio", "ff-index": 1, "id": 3},
                 {"type": "audio", "ff-index": 1, "id": 8, "external": True}]


class Tracks(unittest.TestCase):
    def test_description_names_and_flags(self):
        for name in ("description", "Descriptive audio", "Audio Description", "[AD]", "en_AD",
                     "ad", "English DVS", "Described Video", "Audiodeskription"):
            for tag in ("title", "handler_name"):
                with self.subTest(name=name, tag=tag):
                    tracks = media.video_tracks([stream(9, {tag: name})])
                    self.assertEqual(media.video_pick(tracks), 1)
        for name in ("Additional Audio", "Director's commentary", "Radio", "DVSport"):
            self.assertIsNone(media.video_pick(media.video_tracks([stream(2, {"title": name})])))
        self.assertIsNone(media.video_pick(media.video_tracks([stream(2, visual_impaired="0")])))
        tracks = media.video_tracks([stream(4, {"language": "de"}, visual_impaired=1),
                                     stream(8, {"language": "eng", "title": "AD"}),
                                     stream(9, {"language": "eng"}, visual_impaired=1)])
        self.assertEqual(media.video_pick(tracks, "en_US.UTF-8"), 3)
        self.assertEqual(media.video_pick(tracks, "de-DE"), 1)
        self.assertEqual(media.video_pick(tracks, "fr"), 1)

    def test_fallback_labels_and_player_ids(self):
        tracks = media.video_tracks(STREAMS)
        self.assertEqual([t["number"] for t in tracks], [1, 3])
        self.assertEqual(media.video_pick(tracks), 3)
        self.assertEqual(media.video_label(tracks[1]), "English, audio description")
        available = media.video_available(tracks, PLAYER_TRACKS)
        self.assertEqual([t["aid"] for t in available], [3, 7])
        self.assertEqual(media.video_says(available, 3), "Sound track 2 of 2, English, audio description.")
        self.assertIn("English", media.video_says(tracks[:1], 1))
        plain = media.video_tracks([stream(1, {"title": "Commentary"}, default=1), stream(2)])
        self.assertEqual(media.video_first(plain), 2)
        self.assertEqual(media.video_first(plain[:1]), 1)
        self.assertIsNone(media.video_first([]))
        self.assertIn("no track marked", media.video_about({"length": 1, "tracks": plain}, {}))
        self.assertIn("no playable sound", media.video_about({"tracks": []}, {}))

    def test_folder_listing_and_probe_cache(self):
        folder = home / "My films"
        folder.mkdir()
        (home / "config/user-dirs.dirs").write_text('XDG_VIDEOS_DIR="$HOME/My films"\n')
        self.assertEqual(media.video_dir(), str(folder))
        for name in ("Series", "Series/Season 1", ".hidden"):
            (folder / name).mkdir()
        for name in ("Film 10.mkv", "Film 2.MP4", ".private.avi", "notes.txt", "Series/one.mov"):
            (folder / name).touch()
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps(PROBE).encode())
        with patch.object(media.subprocess, "run", return_value=result) as run:
            folders, videos = media.video_list(str(folder))
            self.assertEqual([f["name"] for f in folders], ["Series"])
            self.assertEqual([v["name"] for v in videos], ["Film 2", "Film 10"])
            self.assertEqual(run.call_count, 2)
            self.assertEqual(videos[0]["length"], 80)
            self.assertEqual(media.video_pick(videos[0]["tracks"]), 3)
            self.assertIn("audio description", media.video_about(videos[0], {"pos": 42}))
            self.assertIn("stopped 42 seconds in", media.video_about(videos[0], {"pos": 42}))
            self.assertIn("finished", media.video_about(videos[0], {"finished": True}))
            self.assertEqual(media.video_list(str(folder)), (folders, videos))
            self.assertEqual(run.call_count, 2)
            (folder / "Film 2.MP4").write_bytes(b"new file")
            (folder / "Film 10.mkv").unlink()
            media.video_list(str(folder))
            self.assertEqual(run.call_count, 3)
            self.assertNotIn(str(folder / "Film 10.mkv"), media.load_json(media.VIDEO_CACHE, {}))
            subfolders, subvideos = media.video_list(str(folder / "Series"))
            self.assertEqual(subfolders[0]["name"], "Season 1")
            self.assertEqual(subvideos[0]["name"], "one")
            self.assertEqual(media.video_list(str(folder / "Series/Season 1")), ([], []))
        for failure in (FileNotFoundError(), subprocess.TimeoutExpired("ffprobe", 30)):
            (folder / "broken.avi").touch()
            with patch.object(media.subprocess, "run", side_effect=failure):
                _, videos = media.video_list(str(folder))
                self.assertIn("error", videos[0])
            self.assertNotIn(str(folder / "broken.avi"), media.load_json(media.VIDEO_CACHE, {}))
        with patch.object(media.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"oops")):
            with self.assertRaises(OSError):
                media.video_probe(str(folder / "broken.avi"))


# Get the window's real methods without starting GTK, a desktop or speech.
# Stop at the class definition, before run_gui starts any work.
class GotWindow(Exception):
    pass


class WindowBase:
    def __init_subclass__(cls):
        raise GotWindow(cls)


glib = Mock()
glib.PRIORITY_DEFAULT = 0
glib.IOCondition = types.SimpleNamespace(IN=1, HUP=2)
repository = types.SimpleNamespace(Gtk=types.SimpleNamespace(Window=WindowBase), Gdk=Mock(), Gio=Mock(), GLib=glib)
with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": repository}):
    try:
        media.run_gui()
    except GotWindow as got:
        Window = got.args[0]


class Playback(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=home))
        self.path = str(self.folder / "My film.mkv")
        Path(self.path).touch()
        self.w = w = object.__new__(Window)
        w.player = w.playing = w.now = None
        w.rate = 1.0
        w.prefs = {"use_vlc": True}
        w.status = Mock()
        w.say = Mock()
        w.confirm = Mock(return_value=False)
        w.vid_list = Mock()
        w.vid_list.get_children.return_value = []
        self.set_video(media.video_tracks(STREAMS))

    def set_video(self, tracks):
        self.w.vid_list.get_selected_row.return_value.item = {
            "kind": "video", "video": {"path": self.path, "name": "My film", "tracks": tracks}}

    def test_open_back_empty_and_late_scan(self):
        w = self.w
        w.vid_trail = []
        w.vid_wanted = None
        w.vid_frame = Mock()
        w.current_id = lambda: "videos"
        w.page_list = lambda: w.vid_list
        rows = []
        w.vid_list.get_selected_row.return_value = None
        w.vid_list.get_row_at_index.side_effect = rows.__getitem__

        def select(row):
            w.vid_list.get_selected_row.return_value = row

        def fill(lb, items, empty):
            rows[:] = [types.SimpleNamespace(item=item, label=item["name"]) for item in items]
            select(rows[0])

        w.fill = fill
        w.vid_list.select_row.side_effect = select
        work = []
        done = []
        first = self.folder / "First"
        first.mkdir()
        last = self.folder / "Last"
        last.mkdir()
        Path(self.path).unlink()
        with (patch.object(media, "video_dir", return_value=str(self.folder)),
              patch.object(media.threading, "Thread",
                           side_effect=lambda target, daemon: types.SimpleNamespace(
                               start=lambda: work.append(target))),
              patch.object(glib, "idle_add", side_effect=lambda cb, *args: done.append((cb, args)))):
            def finish_scan():
                work.pop(0)()
                callback, args = done.pop(0)
                callback(*args)

            w.videos_refresh()
            finish_scan()
            self.assertEqual([r.item["name"] for r in rows], ["First", "Last"])
            select(rows[1])
            w.play_selected()
            self.assertEqual(w.vid_trail, [str(last)])
            self.assertIsNone(rows[0].item)
            finish_scan()
            self.assertIn("No videos in Last", rows[0].label)
            w.videos_refresh()
            work.pop(0)()  # this result arrives after the person presses Backspace
            w.videos_back()
            finish_scan()
            self.assertIn("Opening", rows[0].label)
            callback, args = done.pop(0)
            callback(*args)
            self.assertEqual(w.vid_list.get_selected_row().item["path"], str(last))
            last.rmdir()
            w.play_selected()
            finish_scan()
            self.assertIn("missing", rows[0].label)
            self.assertIn("Backspace", rows[0].label)

    def test_play_switch_stop_resume_and_finish(self):
        w = self.w

        class StandIn:
            def __init__(player, glib, url, title, on_event, start, volume, extra, speed):
                player.url = url
                player.position = start
                player.duration = 80
                player.send = Mock(return_value=True)
                player.stop = Mock()
                self.assertIn("--pause", extra)
                self.assertEqual(on_event, w.video_event)

        with patch.object(media, "Mpv", StandIn), patch.object(media.shutil, "which", return_value="found"):
            w.video_play()
            first = w.player
            w.video_event(first, "connected", None)
            first.send.assert_called_with("observe_property", 8, "track-list")
            w.video_event(first, "tracks", PLAYER_TRACKS)
            first.send.assert_called_with("set_property", "aid", 7, request_id=media.VIDEO_TRACK_REQUEST)
            w.video_event(first, "track-set", "success")
            first.send.assert_called_with("set_property", "pause", False)
            self.assertEqual(w.playing["about"], "English, audio description")
            self.assertIsNone(media.video_choice(self.path))
            w.video_next_track()
            first.send.assert_called_with("set_property", "aid", 3, request_id=media.VIDEO_TRACK_REQUEST)
            w.video_event(first, "track-set", "error")
            self.assertIsNone(media.video_choice(self.path))
            self.assertEqual(w.playing["track"], 3)
            w.video_next_track()
            w.video_event(first, "track-set", "success")
            self.assertEqual(media.video_choice(self.path), 1)
            self.assertIsNone(media.video_choice(str(self.folder / "Another film.mkv")))
            first.position = 44.2
            w.stop()
            w.video_play(from_start=True)
            w.confirm.assert_called_once()
            self.assertIsNone(w.player)
            w.video_play()
            second = w.player
            self.assertEqual(second.position, 41)
            w.video_event(first, "finished", None)
            self.assertIs(w.player, second)
            w.video_event(second, "tracks", PLAYER_TRACKS)
            second.send.assert_called_with("set_property", "aid", 3, request_id=media.VIDEO_TRACK_REQUEST)
            w.video_event(second, "track-set", "success")
            w.video_next_track()
            w.video_event(second, "track-set", "success")
            self.assertEqual(w.playing["track"], 3)
            self.assertEqual(media.video_choice(self.path), 3)
            second.position = 61
            w.video_event(second, "ended", "stopped early")
            self.assertEqual(media.load_json(media.AUDIOBOOK_STATE, {})[self.path]["pos"], 61)
            w.confirm.return_value = True
            w.video_play(from_start=True)
            third = w.player
            self.assertEqual(third.position, 0)
            w.video_start_timeout(third)
            self.assertEqual(media.load_json(media.AUDIOBOOK_STATE, {})[self.path]["pos"], 61)
            w.video_play()
            w.video_event(w.player, "tracks", PLAYER_TRACKS)
            w.video_event(w.player, "track-set", "success")
            w.video_event(w.player, "finished", None)
            self.assertTrue(media.load_json(media.AUDIOBOOK_STATE, {})[self.path]["finished"])
            w.video_play()
            self.assertEqual(w.player.position, 0)

    def test_unplayable_files_and_settings_error(self):
        w = self.w
        w.play_queue = Mock()
        self.set_video([])
        w.video_play()
        self.assertIn("no sound track", w.say.call_args.args[0])
        self.set_video(media.video_tracks(STREAMS))
        Path(self.path).unlink()
        w.video_play()
        self.assertIn("Look for new videos", w.say.call_args.args[0])
        Path(self.path).touch()
        with patch.object(media.shutil, "which", return_value=None):
            w.video_play()
        self.assertIn("Install mpv", w.say.call_args.args[0])
        w.play_queue.assert_not_called()
        playing = {"book": self.path, "name": "My film"}
        w.say.reset_mock()
        with patch.object(media, "save_json", side_effect=PermissionError()):
            for pos in (20, 35):
                w.save_book_place(playing, {"file": 0, "pos": pos})
        w.say.assert_called_once()
        w.save_book_place(playing, {"file": 0, "pos": 50})
        self.assertEqual(media.load_json(media.AUDIOBOOK_STATE, {})[self.path]["pos"], 50)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg and ffprobe are needed to make and read real test films")
    def test_real_film(self):
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "color=size=16x16:rate=2",
                        "-f", "lavfi", "-i", "sine=frequency=300",
                        "-f", "lavfi", "-i", "sine=frequency=600",
                        "-t", "8", "-map", "0:v", "-map", "1:a", "-map", "2:a",
                        "-c:v", "mpeg4", "-c:a", "aac", "-metadata:s:a:0", "language=eng",
                        "-metadata:s:a:1", "language=eng", "-disposition:a:0", "default",
                        "-disposition:a:1", "visual_impaired", self.path], check=True, timeout=30)
        info = media.video_probe(self.path)
        self.assertEqual(info["length"], 8)
        self.assertEqual(media.video_pick(info["tracks"]), 2)
        self.assertTrue(info["tracks"][1]["flagged"])
        mp4 = str(self.folder / "Handler only.mp4")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", self.path, "-map", "0",
                        "-c", "copy", "-disposition:a:1", "0", "-metadata:s:a:1",
                        "handler_name=English AD", mp4], check=True, timeout=30)
        track = media.video_probe(mp4)["tracks"][1]
        self.assertTrue(track["described"])
        self.assertFalse(track["flagged"])
        if not shutil.which("mpv"):
            self.skipTest("real file checks passed. mpv is absent for the sound track switch")
        self.set_video(info["tracks"])
        w = self.w
        w.video_play()
        player = w.player
        try:
            limit = time.monotonic() + 5
            while player.sock is None and time.monotonic() < limit:
                player.connect()
                time.sleep(.02)
            self.assertIsNotNone(player.sock, "mpv did not open its control socket")

            def wait_for(number):
                limit = time.monotonic() + 4
                while time.monotonic() < limit:
                    player.readable(None, None)
                    if w.playing.get("track") == number:
                        return
                    time.sleep(.02)
                self.fail(f"mpv did not confirm sound track {number}: {w.say.call_args_list}")

            wait_for(2)
            self.assertIn("audio description", w.playing["about"])
            # Ask mpv independently which stream it is actually decoding.
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as check:
                check.settimeout(3)
                check.connect(player.path)
                with check.makefile("rb") as replies:
                    def command(*words):
                        check.sendall((json.dumps({"command": words,
                                                   "request_id": 42}) + "\n").encode())
                        while True:
                            reply = json.loads(replies.readline())
                            if reply.get("request_id") == 42:
                                self.assertEqual(reply["error"], "success")
                                return reply.get("data")

                    # This client and the player's client are serviced
                    # independently. Allow the startup unpause to arrive.
                    limit = time.monotonic() + 3
                    while command("get_property", "pause") and time.monotonic() < limit:
                        time.sleep(.02)
                    self.assertFalse(command("get_property", "pause"))
                    self.assertFalse(any(t.get("selected") for t in command("get_property", "track-list")
                                         if t["type"] == "video"))
                    self.assertEqual(command("get_property", "aid"), 2)
                    command("set_property", "pause", True)
                    w.video_next_track()
                    wait_for(1)
                    self.assertEqual(command("get_property", "aid"), 1)
                    self.assertTrue(command("get_property", "pause"))
                    self.assertEqual(media.video_choice(self.path), 1)
                    w.video_next_track()
                    wait_for(2)
                    self.assertEqual(command("get_property", "aid"), 2)
                    command("seek", 5, "absolute+exact")
                    limit = time.monotonic() + 3
                    while player.position < 4 and time.monotonic() < limit:
                        player.ask_position()
                        player.readable(None, None)
                        time.sleep(.02)
                    w.stop()
                    saved = media.load_json(media.AUDIOBOOK_STATE, {})[self.path]["pos"]
                    self.assertGreaterEqual(saved, 4)
        finally:
            player.stop(now=True)
            player.cleanup()
        w.video_play()
        try:
            self.assertEqual(w.player.position, saved - 3)
        finally:
            w.player.stop(now=True)
            w.player.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
