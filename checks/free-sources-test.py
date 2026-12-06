"""Run with python3 checks/free-sources-test.py. Pass --serve to keep the
three local services running for a window test. It prints the settings.
Every sound served for playback is 30 seconds of silent PCM audio.
"""

import argparse
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import queue
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch
import urllib.parse
import wave
import zipfile


# The Sona folder is the first argument (the flake's check gives it);
# this checkout's own if there is none.
TOP = Path(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
           else Path(__file__).resolve().parents[1])
PROGRAM = TOP / "sona-media-center" / "sona-media-center"
UUID = "4fd68ec8-e7bb-4e93-b465-dea57f08a277"


def silence():
    output = io.BytesIO()
    with wave.open(output, "wb") as sound:
        sound.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
        sound.writeframes(bytes([128]) * (30 * 8000))
    return output.getvalue()


SOUND = silence()


def zipped(names):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.writestr(name, SOUND)
    return output.getvalue()


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", status=200, size=None):
        if kind == "application/json":
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if size != "unknown":
            self.send_header("Content-Length", str(len(data) if size is None else size))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        query = urllib.parse.parse_qs(url.query)
        server = self.server
        server.seen.append((path, query, self.headers.get("User-Agent")))
        base = server.base
        if path == "/lv/api/feed/audiobooks/":
            book = {"id": "41", "title": "Time Machine", "totaltimesecs": "14969",
                    "authors": [{"first_name": "H. G.", "last_name": "Wells"}],
                    "url_zip_file": base + "/sound/whole book.zip"}
            other = dict(book, id="42", title="Zip Book", totaltime="01:03:20", totaltimesecs=None)
            slow = dict(book, id="43", title="Slow Book")
            books = [book, other, slow]
            if "id" in query:
                books = [b for b in books if b["id"] in query["id"]]
                if books and query.get("extended") == ["1"] and books[0]["id"] != "42":
                    route = "slow" if books[0]["id"] == "43" else "first"
                    books[0]["sections"] = {
                        "b": {"section_number": "10", "title": "Ending",
                              "listen_url": base + "/sound/last.wav"},
                        "a": {"section_number": "2", "title": "Beginning",
                              "listen_url": base + f"/sound/{route}.wav"}}
                    books[0]["num_sections"] = "2"
            elif "title" in query:
                prefix = query["title"][0].removeprefix("^").lower()
                books = [b for b in books if b["title"].lower().startswith(prefix)]
            elif query.get("author", [""])[0].lower() != "wells":
                books = []
            if not books:
                return self.send({"error": "No records found"}, status=404)
            return self.send({"books": books})
        if path == "/ia/advancedsearch.php":
            q = query["q"][0]
            docs = [] if '"missing"' in q else [
                {"identifier": "night-show", "title": "Night Show",
                 "creator": ["Pat Green", "Ed Jones"], "year": 1954},
                {"identifier": "../file", "title": "Bad identifier"}]
            return self.send({"response": {"docs": docs, "numFound": len(docs)}})
        if path.startswith("/ia/metadata/"):
            files = [{"name": "a late.wav", "title": "Ending", "track": "2/2", "size": str(len(SOUND))},
                     {"name": "z first.shn", "track": "1/2", "title": "Beginning"},
                     {"name": "z first.wav", "original": "z first.shn", "length": "30.00"},
                     {"name": "image.jpg"}, {"name": "../bad.wav"},
                     {"name": "private.wav", "private": "true"}]
            files[2]["size"] = str(len(SOUND))
            data = {"night-show": {"metadata": {"title": "Night Show"}, "files": files},
                    "silent": {"metadata": {}, "files": [{"name": "cover.jpg"}]},
                    "restricted": {"metadata": {"access-restricted-item": "true"}, "files": files},
                    "malformed": {"files": 15},
                    # Only one file numbered, as in a real old time radio
                    # item: the names must give the order then.
                    "half-numbered": {"metadata": {"title": "Episodes"}, "files": [
                        {"name": "show_ep10.mp3", "track": "11"},
                        {"name": "show_ep2.mp3"}, {"name": "show_ep3.mp3"}]}}
            return self.send(data.get(path.split("/")[-1], {}))
        if path.startswith("/rb/"):
            station = {"stationuuid": UUID, "name": " Test Radio ", "countrycode": "GB",
                       "country": "The United Kingdom Of Great Britain And Northern Ireland",
                       "tags": "jazz,talk", "bitrate": 96, "url": base + "/sound/old.wav",
                       "url_resolved": base + "/sound/current.wav"}
            if path.endswith("/stations/search"):
                return self.send([] if query.get("name") == ["missing"] else [station])
            if path.endswith("/countries"):
                return self.send([{"name": station["country"], "iso_3166_1": "GB", "stationcount": 2}])
            if path.endswith("/tags"):
                return self.send([{"name": "jazz", "stationcount": 2}])
            if path == "/rb/json/url/" + UUID:
                server.clicks += 1
                return self.send({"ok": "true", "url": f"{base}/sound/play-{server.clicks}.wav"})
            if "/json/url/" in path:
                return self.send({"ok": "false", "url": ""})
            if "/json/stations/byuuid/" in path:
                return self.send([station] if path.endswith("/fallback") else [])
        if path == "/sound/whole book.zip":
            return self.send(zipped(["readme.txt", "disc/part10.wav", "disc/part2.wav"]), "application/zip")
        if path == "/sound/unsafe.zip":
            return self.send(zipped(["../../outside.wav"]), "application/zip")
        if path == "/sound/empty.zip":
            return self.send(zipped(["readme.txt"]), "application/zip")
        if path == "/sound/page.wav":
            return self.send(b"<html>offline", "text/html")
        if path == "/sound/broken.wav":
            return self.send(SOUND[:100], "audio/wav", size=len(SOUND))
        if path == "/sound/unknown.wav":
            return self.send(SOUND * 2, "audio/wav", size="unknown")
        if path == "/sound/slow.wav":
            # Gives a person time to Tab to progress or Stop downloading.
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(SOUND)))
            self.end_headers()
            try:
                for i in range(0, len(SOUND), 16000):
                    self.wfile.write(SOUND[i:i + 16000])
                    time.sleep(0.6)
            except (ConnectionResetError, BrokenPipeError):
                pass
            return
        if path.startswith(("/sound/", "/ia/download/night-show/")) and path.endswith(".wav"):
            return self.send(SOUND, "audio/wav")
        if path == "/bad-json":
            return self.send(b"oops", "text/plain")
        self.send({"error": "Unknown request"}, status=404)


def local_site(port):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Site)
    server.base = f"http://127.0.0.1:{server.server_port}"
    server.seen, server.clicks = [], 0
    return server


def addresses(server):
    return {"SONA_LIBRIVOX_URL": server.base + "/lv", "SONA_RADIOBROWSER_URL": server.base + "/rb",
            "SONA_ARCHIVE_URL": server.base + "/ia"}


def load_program():
    loader = importlib.machinery.SourceFileLoader("media_center", str(PROGRAM))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mc = importlib.util.module_from_spec(spec)
    loader.exec_module(mc)
    return mc


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        home = tempfile.TemporaryDirectory(prefix="sona-free-")
        cls.addClassCleanup(home.cleanup)
        cls.site = local_site(0)
        cls.addClassCleanup(cls.site.server_close)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.site.shutdown)
        env = patch.dict(os.environ, dict(addresses(cls.site), HOME=home.name,
                         XDG_CACHE_HOME=home.name + "/cache", XDG_CONFIG_HOME=home.name + "/config",
                         no_proxy="127.0.0.1", NO_PROXY="127.0.0.1"))
        env.start()
        cls.addClassCleanup(env.stop)
        cls.mc = load_program()

    def setUp(self):
        self.site.seen.clear()
        self.site.clicks = 0
        folder = tempfile.TemporaryDirectory(dir=os.environ["HOME"])
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.updates = []
        self.book = {"name": "Time Machine", "identifier": "41"}

    def fetch(self, files, title="Recording", stop=lambda: False):
        work = self.mc.free_work(self.top, title)
        try:
            names = self.mc.free_fetch(files, work, lambda *a: self.updates.append(a), stop, "The service")
            return Path(self.mc.free_publish(work, names))
        except BaseException:
            self.mc.free_discard(work)
            raise

    def one(self, path, **extra):
        return [{"url": self.site.base + "/sound/" + path, "file": path, **extra}]

    def test_librivox_title_and_author(self):
        mc = self.mc
        results = mc.librivox_search("The Time Machine")
        self.assertEqual([r["name"] for r in results], ["Time Machine"])
        self.assertEqual(results[0]["about"], "by H. G. Wells, 4 hours 9 minutes")
        self.assertEqual([q["format"] for _, q, _ in self.site.seen], [["json"], ["json"]])
        self.assertEqual(self.site.seen[0][1]["title"], ["^Time Machine"])
        by_author = mc.librivox_search("H. G. Wells")
        self.assertEqual([b["identifier"] for b in by_author], ["41", "42", "43"])
        self.assertIn("1 hour 3 minutes", by_author[1]["about"])
        self.assertEqual(mc.librivox_search("missing"), [])

    def test_download_book_and_find_in_audiobooks(self):
        mc = self.mc
        files = mc.librivox_files(self.book)
        dest = self.fetch(files, self.book["name"])
        self.assertEqual(dest, self.top / "Time Machine")
        book, = mc.list_audiobooks(self.top)
        self.assertEqual([Path(f).name for f in book["files"]], ["001 Beginning.wav", "002 Ending.wav"])
        self.assertTrue(all(Path(f).read_bytes() == SOUND for f in book["files"]))
        self.assertEqual(self.updates[-1], (len(SOUND) * 2, 0, 2, 2))
        again = self.fetch(files, self.book["name"])
        self.assertEqual(again.name, "Time Machine 2")
        self.assertEqual(len(mc.list_audiobooks(self.top)), 2)

    def test_zip_fallback(self):
        files = self.mc.librivox_files({"identifier": "42"})
        dest = self.fetch(files)
        self.assertEqual(sorted(p.name for p in dest.iterdir()), ["001 part2.wav", "002 part10.wav"])
        self.assertTrue(self.updates[-1][-1])

    def test_download_failure_and_cancel_leave_no_tracks(self):
        for route, message in (("unsafe.zip", "unsafe"), ("empty.zip", "no sound"),
                               ("page.wav", "web page"), ("broken.wav", "try again")):
            with self.subTest(route=route), self.assertRaisesRegex(self.mc.FreeSourceError, message):
                self.fetch(self.one(route, zip=route.endswith(".zip")))
            self.assertEqual(list(self.top.iterdir()), [])
        self.assertEqual(sum(p.endswith("broken.wav") for p, _, _ in self.site.seen), 2)
        self.updates.clear()
        with self.assertRaises(self.mc.FreeSourceStopped):
            self.fetch(self.one("unknown.wav"), stop=lambda: any(a[0] for a in self.updates))
        self.assertEqual(list(self.top.iterdir()), [])

    def test_space_known_and_unknown(self):
        for path, size in (("unknown.wav", 0), ("first.wav", 0), ("first.wav", len(SOUND))):
            with self.subTest(path=path, size=size):
                self.site.seen.clear()
                with patch.object(self.mc.shutil, "disk_usage", return_value=types.SimpleNamespace(free=12)):
                    with self.assertRaisesRegex(self.mc.FreeSourceError, "free space"):
                        self.fetch(self.one(path, size=size))
                self.assertEqual(list(self.top.iterdir()), [])
                self.assertEqual(len(self.site.seen), 0 if size else 1)

    def test_new_copy_cannot_replace_old_files(self):
        old = self.top / "Existing"
        old.symlink_to(self.top.parent, target_is_directory=True)
        dest = self.fetch(self.one("first.wav"), "../../Existing")
        self.assertEqual(dest, self.top / "Existing 2")
        self.assertTrue(old.is_symlink())
        work = self.mc.free_work(self.top, "Existing")
        self.assertEqual(Path(work).parent, self.top / "Existing 3")
        files = self.one("first.wav") + self.one("last.wav")
        names = self.mc.free_fetch(files, work, lambda *a: None, lambda: False, "Archive")
        self.assertFalse(self.mc.audio_files(Path(work).parent))
        keep = Path(work).parent / names[-1]
        keep.write_text("from listener")
        with self.assertRaises(FileExistsError):
            self.mc.free_publish(work, names)
        self.mc.free_discard(work)
        self.assertEqual(list(keep.parent.iterdir()), [keep])
        self.assertEqual(keep.read_text(), "from listener")

    def test_archive_search_and_collections(self):
        mc = self.mc
        result, = mc.ia_search("Night Show")
        self.assertEqual((result["name"], result["about"]), ("Night Show", "by Pat Green, Ed Jones, 1954"))
        q = self.site.seen[-1][1]
        self.assertIn("mediatype:audio", q["q"][0])
        self.assertCountEqual(q["fl[]"], ["identifier", "title", "creator", "year"])
        self.assertEqual(mc.ia_search("missing"), [])
        self.assertEqual(mc.ia_search("?!"), [])
        self.assertEqual([s["name"] for s in mc.IA_STARTS],
                         ["Old Time Radio", "Live Music Archive", "Audio Books and Poetry"])
        for start in mc.IA_STARTS:
            mc.ia_search("", start["collection"])
            query = self.site.seen[-1][1]["q"][0]
            self.assertIn("collection:" + start["collection"], query)
            self.assertIn("etree" if start["collection"] == "etree" else "mediatype:audio", query)

    def test_archive_files_order_and_download(self):
        mc = self.mc
        files = mc.ia_item("night-show")["files"]
        self.assertEqual([f["name"] for f in files], ["Beginning", "Ending"])
        self.assertEqual(files[0]["about"], "30 seconds")
        self.assertIn("z%20first.wav", files[0]["url"])
        dest = self.fetch(files, "Night Show")
        self.assertEqual(sorted(f.name for f in dest.iterdir()), ["001 z first.wav", "002 a late.wav"])
        self.assertEqual(self.updates[-1], (2 * len(SOUND), 2 * len(SOUND), 2, 2))
        self.assertEqual([f["file"] for f in mc.ia_item("half-numbered")["files"]],
                         ["show_ep2.mp3", "show_ep3.mp3", "show_ep10.mp3"])
        self.assertEqual(mc.ia_item("silent")["files"], [])
        for identifier in ("gone", "restricted", "malformed", "../bad"):
            with self.subTest(identifier=identifier), self.assertRaises(mc.FreeSourceError):
                mc.ia_item(identifier)

    def test_radio_search_country_genre_favorite_click(self):
        mc = self.mc
        for kind, key, value in (("search", "name", "Test"), ("country", "countrycode", "GB"),
                                 ("tag", "tag", "jazz")):
            station, = mc.rb_list((kind, value))
            self.assertEqual(self.site.seen[-1][1][key], [value])
            self.assertEqual(station["id"], UUID)
            self.assertNotIn("url", station)
            self.assertIn("United Kingdom, jazz, talk, 96 kbps", station["about"])
        for kind, opens in (("countries", ("country", "GB")), ("tags", ("tag", "jazz"))):
            row, = mc.rb_list((kind,))
            self.assertEqual(row["open"], opens)
        self.assertEqual(mc.rb_list(("search", "missing")), [])
        self.assertEqual(self.site.clicks, 0)
        name, resolve = mc.SERVICES["radiobrowser"]
        self.assertEqual(name, "World Radio")
        self.assertTrue(resolve(UUID).endswith("play-1.wav"))
        self.assertTrue(resolve(UUID).endswith("play-2.wav"))
        self.assertTrue(resolve("fallback").endswith("current.wav"))
        with self.assertRaisesRegex(mc.FreeSourceError, "Search for it again"):
            resolve("gone")
        self.assertTrue(all(agent == "SonaMediaCenter/2.0" for _, _, agent in self.site.seen))

    def test_radio_discovery_and_failover(self):
        mc = self.mc
        def reverse(ip):
            return f"{ip}.api.radio-browser.info", [], []
        mc._rb_servers.clear()
        self.addCleanup(mc._rb_servers.clear)
        with patch.dict(os.environ, SONA_RADIOBROWSER_URL=""), patch.object(
                socket, "getaddrinfo", return_value=[(0, 0, 0, "", (ip, 443)) for ip in ("de1", "nl1")]
                ) as dns, patch.object(socket, "gethostbyaddr", side_effect=reverse), patch.object(
                mc.random, "shuffle") as shuffle:
            mirrors = mc.rb_servers()
            dns.assert_called_once_with("all.api.radio-browser.info", 443, proto=socket.IPPROTO_TCP)
            shuffle.assert_called_once()
            self.assertEqual(mirrors[:2], ["https://de1.api.radio-browser.info", "https://nl1.api.radio-browser.info"])
            with patch.object(mc, "free_json", side_effect=[mc.FreeSourceError("offline"), []]) as get:
                self.assertEqual(mc.rb_list(("top",)), [])
                self.assertEqual(get.call_count, 2)
            self.assertEqual(mc.rb_servers()[0], mirrors[1])

    def test_malformed_answer(self):
        with self.assertRaisesRegex(self.mc.FreeSourceError, "Try again"):
            self.mc.free_json(self.site.base + "/bad-json", "Radio Browser")

    def window(self):
        # Exercise the real window callbacks without importing GTK or starting
        # a display, a screen reader, or a player. Idle callbacks run only
        # when the test returns to its main thread, as in the window.
        callbacks = queue.Queue()
        class BaseWindow:
            pass
        gtk = types.SimpleNamespace(Window=BaseWindow)
        glib = types.SimpleNamespace(idle_add=lambda f, *a: callbacks.put((f, a)))
        gi = types.ModuleType("gi")
        gi.require_version = lambda *a: None
        repository = types.ModuleType("gi.repository")
        repository.Gtk, repository.Gdk, repository.GLib, repository.Gio = gtk, None, glib, None
        class StopBeforeWindow(Exception):
            pass
        with patch.dict(sys.modules, {"gi": gi, "gi.repository": repository}), patch.object(
                self.mc, "tidy_temp", side_effect=StopBeforeWindow), self.assertRaises(StopBeforeWindow):
            self.mc.run_gui()
        window_class, = BaseWindow.__subclasses__()
        win = window_class.__new__(window_class)
        win.current_id = Mock(return_value="worldradio")
        win.get_focus = Mock(return_value=None)
        win.say, win.status, win.stop, win.fav_list = Mock(), Mock(), Mock(), Mock()
        win.refresh_favorites, win.refresh_books, win.confirm = Mock(), Mock(), Mock(return_value=True)
        win.free_jobs, win.free_pages = [], {}
        for widget in ("ih_list", "ti_list", "br_list", "pd_list", "pc_list", "ep_list", "ps_list",
                       "yt_list", "lib_list", "ab_list", "dm_list", "cl_list", "vid_list", "cd_list",
                       "rec_list", "sp_list"):
            setattr(win, widget, Mock())
        for key, attr in (("worldradio", "wr_list"), ("archive", "ar_list"), ("librivox", "lv_list")):
            lb = Mock()
            lb.get_selected_row.return_value.get_index.return_value = 0
            setattr(win, attr, lb)
            win.free_pages[key] = {"list": lb, "frame": Mock(), "title": key, "start": [], "empty": "Empty.",
                                   "name": key, "trail": [], "keep": 0, "wanted": None}
        win.start_player = Mock(side_effect=lambda source, title, playing, **kw: setattr(win, "playing", playing))
        def dispatch():
            f, args = callbacks.get(timeout=5)
            return f(*args)
        return win, dispatch

    def test_window_radio_favorite_reopens_and_resolves_again(self):
        mc = self.mc
        win, dispatch = self.window()
        self.assertIs(win.page_list(), win.wr_list)
        station, = mc.rb_list(("search", "Test"))
        win.wr_list.get_selected_row.return_value.item = station
        with patch.object(mc, "FAVORITES", str(self.top / "favorites.json")), patch.object(
                mc.shutil, "which", return_value="/test/player"):
            win.favorite_selected()
            saved, = mc.load_favorites()
            self.assertEqual(saved, {"service": "radiobrowser", "id": UUID, "name": "Test Radio"})
            self.assertEqual(self.site.clicks, 0)
            win.play_selected()
            dispatch()
            win.current_id.return_value = "favorites"
            win.fav_list.get_selected_row.return_value.item = saved
            win.play_selected()
            dispatch()
            sources = [call.args[0] for call in win.start_player.call_args_list]
            self.assertEqual(sources, [self.site.base + "/sound/play-1.wav", self.site.base + "/sound/play-2.wav"])

    def test_window_download_book_and_resume(self):
        mc = self.mc
        win, dispatch = self.window()
        win.current_id.return_value = "librivox"
        win.lv_list.get_selected_row.return_value.item = self.book
        self.assertIs(win.page_list(), win.lv_list)
        with patch.object(mc, "AUDIOBOOK_DIR", str(self.top)), patch.object(
                mc, "AUDIOBOOK_STATE", str(self.top / ".state.json")):
            win.play_selected()
            win.play_selected()
            self.assertEqual(len(win.free_jobs), 1)
            win.free_progress("librivox")
            dispatch()
            self.assertEqual(win.free_jobs, [])
            win.refresh_books.assert_called_once()
            said = [call.args[0] for call in win.say.call_args_list]
            self.assertTrue(said[0].startswith("Downloading Time Machine"))
            self.assertIn("Time Machine is downloading already.", said)
            self.assertIn("Press Alt+A", said[-1])
            book, = mc.list_audiobooks()
            mc.save_json(mc.AUDIOBOOK_STATE, {book["path"]: {"pos": 17, "file": 1}})
            win.current_id.return_value = "audiobooks"
            win.ab_list.get_selected_row.return_value.item = {"book": book}
            win.play_selected()
            self.assertEqual(win.qpos, 1)
            self.assertEqual(win.start_player.call_args.args[0], book["files"][1])
            self.assertEqual(win.start_player.call_args.kwargs["start"], 14)
            win.current_id.return_value = "librivox"
            win.confirm.return_value = False
            win.play_selected()
            win.confirm.assert_called_once()
            self.assertEqual(win.free_jobs, [])

    def test_window_cancels_before_publication_and_on_close(self):
        mc = self.mc
        for close in (False, True):
            with self.subTest(close=close):
                win, dispatch = self.window()
                with patch.object(mc, "AUDIOBOOK_DIR", str(self.top)):
                    win.free_get("librivox", self.book)
                    if close:
                        win.free_closing()
                    else:
                        win.free_stop("librivox")
                    dispatch()
                self.assertEqual(list(self.top.iterdir()), [])
                self.assertEqual(win.free_jobs, [])
                if not close:
                    win.say.assert_called_with("Stopped downloading Time Machine.")

    def test_window_archive_navigation_queue_and_download(self):
        mc = self.mc
        win, dispatch = self.window()
        win.current_id.return_value = "archive"
        lb = win.ar_list
        row = lb.get_selected_row.return_value
        row.get_index.return_value = 0
        # Rendering and physical focus are checked separately with GTK.
        win.free_fill = Mock()
        page = win.free_pages["archive"]
        page["start"] = [dict(s, kind="start", folder=True) for s in mc.IA_STARTS]
        row.item = page["start"][0]
        self.assertIs(win.page_list(), lb)
        win.play_selected()
        dispatch()
        row.item = page["trail"][-1]["items"][0]
        win.play_selected()
        dispatch()
        files = page["trail"][-1]["items"]
        row.item = files[1]
        win.play_selected()
        self.assertEqual(win.qpos, 1)
        self.assertEqual(win.queue_word(), "file")
        self.assertEqual(win.start_player.call_args.args[0], files[1]["url"])
        row.item = files[0]
        win.play_selected()
        win.finished(win.playing)
        self.assertEqual(win.qpos, 1)
        self.assertEqual(win.start_player.call_args.args[0], files[1]["url"])
        win.finished(win.playing)
        self.assertEqual(win.queue, [])
        with patch.object(mc, "archive_folder", return_value=str(self.top)):
            win.archive_download()
            dispatch()
        self.assertEqual(len(list((self.top / "Night Show").glob("*.wav"))), 2)
        win.free_back("archive")
        self.assertEqual(page["trail"][-1]["items"][0]["name"], "Night Show")
        win.ar_find = Mock()
        win.ar_find.get_text.return_value = "missing"
        win.archive_search()
        dispatch()
        self.assertEqual(page["trail"][-1]["items"], [])
        self.assertIn("Nothing found in Old Time Radio", win.free_fill.call_args.args[2])
        win.ar_find.get_text.return_value = ""
        win.archive_search()
        self.assertEqual(page["trail"], [])
        self.assertEqual(len(win.free_fill.call_args.args[1]), 3)

    def test_back_discards_late_search_result(self):
        win, dispatch = self.window()
        win.free_fill = Mock()
        gate = threading.Event()
        self.addCleanup(gate.set)
        def fetch():
            gate.wait(4)
            return [{"name": "late"}]
        win.free_open("worldradio", "Search", fetch, "Searching.", lambda r: "Found.", "Empty.")
        win.free_back("worldradio")
        gate.set()
        dispatch()
        self.assertFalse(win.free_pages["worldradio"]["trail"])
        self.assertNotIn("Found.", [call.args[0] for call in win.say.call_args_list])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="serve the fixtures for a separate window test")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("folder", nargs="?", help="the Sona folder (this checkout if left out)")
    args = parser.parse_args()
    if args.serve:
        with local_site(args.port) as site:
            for key, value in addresses(site).items():
                print(f"export {key}={value}", flush=True)
            try:
                site.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
