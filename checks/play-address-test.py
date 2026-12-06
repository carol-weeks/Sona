# checks/play-address-test.py: tests Play an Address (Control+O) in Sona
# Media Center: what a typed web address may be, and the short name it is
# given. (The idea is from StreamerBot, by kcrpine: its "u" command plays
# any link.)
#
#     python3 checks/play-address-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only,
# and nothing is fetched.
#
# Why it matters: an address kept in Favorites is played again later, so it
# must only ever be a web address, never a file or a program on the computer.

import atexit
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile

top = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="play-address-test-")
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


name, play = mc.SERVICES["address"]
check("a typed address is a station of its own kind, shown as a web address",
      name == "Web address")
check("a web address plays as it is",
      play("https://stream.example.org/live.mp3") == "https://stream.example.org/live.mp3")
for bad in ("file:///etc/passwd", "/home/someone/song.mp3", "javascript:alert(1)",
            "ytdl://ytsearch:anything"):
    try:
        play(bad)
        refused = False
    except ValueError:
        refused = True
    check(f"{bad} is not played from Favorites", refused)
check("a short name is its site and the end of its path",
      mc.address_name("https://radio.example.org/streams/jazz%20one.mp3")
      == "radio.example.org, jazz one.mp3")
check("an address with no path is its site",
      mc.address_name("https://www.youtube.com/") == "www.youtube.com")
check("a station must have played a while before it is connected again by itself",
      mc.RECONNECT_AFTER >= 10)

if failed:
    print(f"\n{len(failed)} Play an Address check(s) FAILED.")
    sys.exit(1)
print("\nAll the Play an Address checks passed.")
