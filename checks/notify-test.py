# checks/notify-test.py: tests how Sona's notification program
# (sona-tools/sona-notify) turns what a program sends into the words that
# are spoken and listed, and how it reads its settings and its saved list.
#
#     python3 checks/notify-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only:
# no session bus, no screen, no sound. Nothing outside a scratch folder is
# read or written, and nothing is spoken.
#
# Why it matters: a notification is only heard. Markup read out as
# "less than b greater than", a web address spelled letter by letter, or a
# hundred kilobytes of text sent to the voice make it useless, and a
# settings file or list file that was mended by hand must never stop the
# notifications from coming.

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else os.path.join(os.path.dirname(__file__), ".."))
# The program works out where its files are when it is loaded: in a
# scratch folder, not in the home folder of whoever runs this.
HOME = tempfile.mkdtemp(prefix="sona-notify-test-")
atexit.register(shutil.rmtree, HOME, ignore_errors=True)
os.environ["HOME"] = HOME
sys.dont_write_bytecode = True

loader = importlib.machinery.SourceFileLoader(
    "sona_notify", os.path.join(ROOT, "sona-tools/sona-notify"))
spec = importlib.util.spec_from_loader("sona_notify", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

count = 0
failures = []


def check(name, got, want):
    global count
    count += 1
    if got != want:
        failures.append(f"{name}: got {got!r}, wanted {want!r}")


body, summary = m.clean_body, m.clean_summary

# ----- Markup is taken out, and only markup -----
check("bold and italic", body("<b>Bold</b> and <i>italic</i> and <u>under</u>"),
      "Bold and italic and under")
check("a link keeps its words",
      body('See <a href="https://example.com/a/b?c=d">the page</a> now'), "See the page now")
check("a picture gives its description",
      body('Look <img src="file:///x.png" alt="A cat"/> here'), "Look A cat here")
check("a picture without one", body('Look <img src="x.png"> here'), "Look here")
check("a line break is a new sentence", body("First line<br/>Second line<br>Third"),
      "First line. Second line. Third")
check("paragraphs", body("<p>One.</p><p>Two</p>"), "One. Two")
check("upper case", body("<B>Loud</B><BR>next"), "Loud. next")
check("entities", body("Tom &amp; Jerry &lt;3 &quot;hi&quot; a&nbsp;b"), 'Tom & Jerry <3 "hi" a b')
check("an escaped tag stays text", body("Type &lt;b&gt; for bold"), "Type <b> for bold")
check("less than stays", body("if a < b and c > d"), "if a < b and c > d")
check("an email address stays", body("From Bob <bob@example.com>"), "From Bob <bob@example.com>")
check("an unknown tag stays", body("Use <vector> and <stdio.h>"), "Use <vector> and <stdio.h>")
check("an unclosed tag", body("<b unclosed and more"), "<b unclosed and more")
check("only brackets", body("<<<>>>"), "<<<>>>")
check("a bogus entity", body("AT&T &bogus; &#xZZ;"), "AT&T &bogus; &#xZZ;")

# ----- Web addresses are not spelled out -----
check("a bare address", body("Get it at https://www.example.com/very/long/path?x=1&y=2."),
      "Get it at link to example.com.")
check("an address in brackets", body("(see http://example.org/a)"), "(see link to example.org)")
check("a file's address", body("Saved: file:///home/me/Pictures/My%20shot.png"),
      "Saved: My shot.png")
check("an email link", body("Write to mailto:bob@example.com today"),
      "Write to bob@example.com today")
check("a link whose words are an address",
      body('<a href="https://example.com/x">https://example.com/x</a>'), "link to example.com")
check("a broken address", body("odd http://[::1/x end"), "odd link end")
check("in a summary too", summary("New: https://example.com/abc"), "New: link to example.com")

# ----- Lines, spaces and characters that are no text -----
check("lines become sentences", body("one\ntwo.\n\nthree\r\nfour\rfive"),
      "one. two. three. four. five")
check("spaces", body("  a \t b   c  "), "a b c")
check("control characters", body("a\x07b\x1b[31mred\x00\x7f\x9fz"), "a b [31mred z")
check("half a character", body("a\ud800b"), "a b")
check("other scripts and emoji stay", body("שלום 你好 \U0001f600"),
      "שלום 你好 \U0001f600")
check("a summary is one line", summary("  Hello\n  world\x07 "), "Hello world")

# ----- Long text is cut, and quickly -----
long = body("word " * 30000)
check("a 150 KB body is cut", (len(long) <= m.BODY_LIMIT + 40, long[-24:]),
      (True, "(The rest was left out.)"))
started = time.monotonic()
for nasty in ("<a " * 40000, "<" * 120000, "&" * 120000, "<b>" * 40000, "<img alt='" * 20000,
              "https://" * 20000, "x" * 5000000, "<p>a</p>" * 20000):
    check("a nasty body stays short", len(body(nasty)) <= m.BODY_LIMIT + 40, True)
check("nasty bodies take no time", time.monotonic() - started < 5, True)
check("a long summary is cut at a word", summary("alpha " * 100)[-8:], "alpha...")
check("cut at the end of a sentence",
      m.cut("One two three four. Five six seven eight nine ten", 24, " More."),
      "One two three four. More.")
check("cut at a word", m.cut("One two three four five six seven", 18, " More."),
      "One two three four... More.")
check("cut inside a word", m.cut("One two three fourteen", 17, ""), "One two three...")
check("short text is left", m.cut("Short.", 10, " More."), "Short.")


# ----- The sentence that is spoken and listed -----
def sentence(app, heading, text):
    return m.sentence({"app": app, "summary": heading, "body": text})


check("program, summary, body", sentence("Firefox", "Download finished", "file.iso"),
      "Firefox: Download finished. file.iso")
check("a summary that ends its sentence", sentence("Mail", "New mail!", "From Bob"),
      "Mail: New mail! From Bob")
check("a summary that ends in a colon", sentence("Mail", "From Bob:", "Hello"),
      "Mail: From Bob: Hello")
check("no body", sentence("Sona", "Updates are ready", ""), "Sona: Updates are ready")
check("no program", sentence("", "Battery low", "10 percent left"),
      "Battery low. 10 percent left")
check("a program that names itself", sentence("Sona", "Sona is up to date", ""),
      "Sona is up to date")
check("a name that only starts the same", sentence("Mail", "Mailbox full", ""),
      "Mail: Mailbox full")
check("no words at all", sentence("Chat", "", ""), "Chat: a notification with no words")
said = m.spoken("Chat: " + "word " * 200)
check("what is spoken is cut", (len(said) <= m.SPEAK_LIMIT + 20, said[-22:]),
      (True, "word... There is more."))

# ----- How long ago -----
for seconds, want in ((0, "just now"), (59, "just now"), (60, "1 minute ago"),
                      (125, "2 minutes ago"), (3599, "59 minutes ago"), (3600, "1 hour ago"),
                      (7300, "2 hours ago"), (86400, "yesterday"), (3 * 86400, "3 days ago"),
                      (-500, "just now")):
    check(f"{seconds} seconds ago", m.ago(seconds), want)

# ----- A line of the window -----
item = {"id": 1, "app": "Mail", "summary": "New mail from Bob", "body": "Hello there",
        "time": 1000.0}
check("a plain line", m.row_text(item, 1130.0),
      "Mail: New mail from Bob. Hello there. 2 minutes ago.")
check("a line with what the notification offers",
      m.row_text({**item, "default": True, "actions": [["reply", "Reply"], ["read", "Read"]]},
                 1000.0),
      "Mail: New mail from Bob. Hello there. just now. Enter opens it. Buttons: Reply, Read.")
check("a line without its time", m.row_text(item, None), "Mail: New mail from Bob. Hello there.")

# ----- Settings: only a plain true or false counts -----
usual = {"quiet": False, "speak": True, "sound": True}
check("no settings file", m.load_settings(), usual)
os.makedirs(os.path.dirname(m.CONFIG))
for text in ("", "not json", "[1, 2]", '{"quiet": "yes", "speak": 0, "sound": null}'):
    with open(m.CONFIG, "w") as f:
        f.write(text)
    check(f"a settings file that says {text!r}", m.load_settings(), usual)
with open(m.CONFIG, "w") as f:
    json.dump({"quiet": True, "sound": False, "later": [1]}, f)
check("settings, and what a newer Sona added",
      m.load_settings(), {"quiet": True, "speak": True, "sound": False, "later": [1]})
check("do not disturb off", (m.set_quiet(False), m.load_settings()["quiet"]), (False, False))
check("do not disturb the other way round", (m.set_quiet(None), m.load_settings()["later"]),
      (True, [1]))
check("nothing left beside the settings", os.listdir(os.path.dirname(m.CONFIG)),
      ["notifications.json"])

# ----- The saved list: what can be used is used -----
check("no list file", m.load_list(), ([], 1))
os.makedirs(os.path.dirname(m.STATE))
for text in ("", "nonsense", "[]", '{"items": "x", "next_id": "y"}'):
    with open(m.STATE, "w") as f:
        f.write(text)
    check(f"a list file that says {text!r}", m.load_list(), ([], 1))
with open(m.STATE, "w") as f:
    json.dump({"next_id": 3, "items": [
        7, None, {"id": "x"}, {"id": 3}, {"id": 4, "time": "now"}, {"id": True, "time": 1},
        {"id": 2 ** 40, "time": 1}, {"id": 6, "time": float("inf")},
        {"id": 5, "time": 1.5, "summary": ["x"], "app": "Ok", "body": "\ud800bad\nline"},
        {"id": 5, "time": 2.5, "summary": "the same number twice"}]}, f)
check("a list file with odd entries", m.load_list(),
      ([{"id": 5, "time": 1.5, "asked": False, "app": "Ok", "summary": "", "body": "bad line",
         "tag": ""}], 6))

if failures:
    print(f"Sona's notification program FAILED {len(failures)} of {count} checks:")
    for failure in failures:
        print("  - " + failure)
    sys.exit(1)
print(f"Sona's notification program passed all {count} checks of its words, settings "
      "and saved list.")
