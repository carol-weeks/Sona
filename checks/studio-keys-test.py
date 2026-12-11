# checks/studio-keys-test.py: the keys of Sona Studio, typed in a virtual
# machine nobody sees, while the screen reader runs.
#
# Why: Sona's window tests read a window the way a screen reader does, but
# with no screen reader running. A key the screen reader keeps for itself
# is invisible to them. That is how the letter keys in Sona Studio's lists
# were lost: Linda searches a GTK list box by first letter, and takes every
# letter typed on its items. L, M, S and the rest never arrived, and every
# test passed.
#
# So here every key is typed on the machine's own keyboard (QEMU's, the way
# a person's key arrives: kernel, X server, Linda, program), with Linda
# running. For each key two things are checked:
#
#   - it arrived: Sona Studio, started with SONA_STUDIO_DEBUG=1, writes
#     down each key it gets;
#   - it did what it is for: what Sona Studio then said (it writes that
#     down too), and that Linda spoke it (Linda's log, which holds each
#     "Speaking [...]"). Once, what comes out of the sound card is
#     recorded into the result as well.
#
# Then the same keys on Sona Studio as it was before its lists were given
# the plain role "list" (made by flake.nix for this test only): there the
# letters must be lost. If they arrive, Linda no longer takes them, and
# this test no longer proves what it is for.
#
# Then the letter keys of Virtual Cables (L, H, S on a cable, M on a
# device) and of Sona Manager (T on a program in Search results; "nix" is
# a stand-in there, so nothing is fetched, tried or installed), each as it
# is now and as it was before.
#
# And how long a key takes from the keyboard to Sona Studio: with Linda as
# Sona starts it, with Linda writing its log, and with no screen reader.
#
# Every check is tried even when one before it failed; the list of what
# passed and what failed is printed at the end, and the test fails if
# anything did.
#
#     nix build -L .#sona-studio-keys-test
#
# flake.nix says what the machine is made of. Keys are named as QEMU names
# them: ret is Enter, spc is Space, esc is Escape.

import array
import datetime
import os
import re
import statistics
import time
import wave

# A recording with speech in it measures far above this; silence is zero.
HEARD = 0.002
LOG = "/home/sona/.local/state/linda/nvda.log"
WORK = "/tmp/keys-test"
STUDIO_LOG = WORK + "/studio.log"
NIX_LOG = WORK + "/nix.log"
RESULTS = []
NOTES = []          # things to tell at the end that are neither pass nor fail
LAGS = {}           # a name for the circumstances -> milliseconds, one for each key
HOST = {}           # the same, from outside the machine: (at least, at most), milliseconds
LABEL = ["with Linda writing its log"]
STREAK = [0]        # checks failed in a row
# For trying one part by hand: the parts to run, as words (timing studio
# before cables manager). Empty: all of them.
ONLY = os.environ.get("SONA_KEYS_TEST_ONLY", "").split()
# For showing by hand that this test can tell: the Sona Studio that the
# main part types at. "sona-test-studio-before" is Sona Studio as it was
# before the fix; with it the letters fail, each one by name.
STUDIO = os.environ.get("SONA_KEYS_TEST_STUDIO", "sona-studio")


def secs(n):
    return datetime.timedelta(seconds=n)


def person(command):
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def run(command, timeout=60):
    return machine.succeed(person(command), timeout=secs(timeout))


def ok(command, timeout=60):
    status, _ = machine.execute(person(command), timeout=secs(timeout))
    return status == 0


def background(command):
    machine.execute(person(command) + " >/dev/null 2>&1 &")


# (These two are asked many times for each key: "execute" keeps them out
# of the test's own log, where "succeed" writes two lines each time.)
def size(path):
    return int(machine.execute(f"stat -c %s {path} 2>/dev/null || echo 0")[1].strip() or 0)


def since(path, start):
    return machine.execute(f"tail -c +{start + 1} {path} 2>/dev/null || true")[1]


def press(*keys, pause=0.4):
    """Keys typed on the machine's own keyboard. (QEMU holds each for a
    tenth of a second.)"""
    for k in keys:
        machine.send_key(k, log=False)
        time.sleep(pause)


def type_words(words):
    for letter in words:
        press("spc" if letter == " " else letter, pause=0.25)


# ----- what Linda got and said -----

def mark():
    return size(LOG)


def spoken(start):
    said_now = []
    for line in since(LOG, start).splitlines():
        if line.startswith("Speaking ["):
            said_now.extend(re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", line))
    # (Without the language Linda names before each thing it says: 'en_US'.)
    return " | ".join(a or b for a, b in said_now if not re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}", a or b))


def linda_keys(start):
    """The keys Linda itself wrote down since the mark, as it names them
    ("Input: kb(laptop):control+c"; a key that types a character is only
    "(typing key)", so that nothing a person types is kept)."""
    return ", ".join(re.findall(r"^Input: kb\([^)]*\):(.+)$", since(LOG, start), re.M))


def said(start, *words, timeout=20):
    """Waits until Linda has said each of these words (any case) since the
    mark. Returns what it said."""
    deadline = time.time() + timeout
    text = ""
    while time.time() < deadline:
        text = spoken(start)
        if all(w.lower() in text.lower() for w in words) and text:
            return text
        time.sleep(0.4)
    missing = [w for w in words if w.lower() not in text.lower()]
    raise AssertionError(f"Linda did not say {missing or 'anything'}; it said: {text or 'nothing'}")


# ----- sound, as it leaves the machine's sound card -----

def capture(name):
    path = os.path.join(str(machine.out_dir), name)
    machine.send_monitor_command(f"wavcapture {path} nowhere 44100 16 2")
    return path


def captured(path):
    machine.send_monitor_command("stopcapture 0")
    time.sleep(1)
    with wave.open(path, "rb") as w:
        frames = w.readframes(w.getnframes())
    samples = array.array("h", frames)
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5 / 32768


# ----- windows (their names only: no key is typed with xdotool) -----

def active():
    status, out = machine.execute(person("xdotool getactivewindow getwindowname 2>/dev/null"))
    return out.strip() if status == 0 else ""


def wait_active(pattern, timeout=30):
    deadline = time.time() + timeout
    now = ""
    while time.time() < deadline:
        now = active()
        if re.search(pattern, now, re.I):
            return now
        time.sleep(0.4)
    raise AssertionError(f"The keyboard is on {now!r}, not on a window like {pattern!r}")


def look(*words):
    """What a screen reader finds (checks/window-look.py); "" for nothing."""
    quoted = " ".join("'" + w.replace("'", "'\\''") + "'" for w in words)
    status, out = machine.execute(person(f"sona-test-look {quoted}"), timeout=secs(60))
    return out.strip() if status == 0 else ""


def started(command, log, pidfile):
    """Starts a program in the person's desktop. What it prints goes in
    the file, its errors in another beside it (LOG.errors)."""
    machine.succeed(f"mkdir -p {WORK} && chmod 777 {WORK} && rm -f {log} {log}.errors {pidfile}")
    machine.execute(person(f"{command} > {log} 2> {log}.errors & echo $! > {pidfile}")
                    + " >/dev/null 2>&1 &")
    machine.wait_for_file(pidfile, timeout=secs(30))


def ended(pidfile, timeout=30):
    """Stops the program started() started, by its own number, if it still runs."""
    machine.execute(f"kill $(cat {pidfile}) 2>/dev/null")
    machine.wait_until_fails(f"kill -0 $(cat {pidfile}) 2>/dev/null", timeout=secs(timeout))


def gone(pidfile):
    return machine.execute(f"kill -0 $(cat {pidfile}) 2>/dev/null")[0] != 0


SHOTS = [0]


def check(name, fn):
    print(f"=== {name}", flush=True)
    try:
        detail = fn()
        RESULTS.append((name, True, detail or ""))
        STREAK[0] = 0
        print(f"PASS {name}: {detail or ''}", flush=True)
    except Exception as e:  # noqa: BLE001
        SHOTS[0] += 1
        shot = f"fail-{SHOTS[0]:02d}"
        try:
            machine.screenshot(shot)
        except Exception:  # noqa: BLE001
            pass
        detail = f"{e} [keyboard on {active()!r}; picture {shot}.png]"
        RESULTS.append((name, False, detail))
        STREAK[0] += 1
        print(f"FAIL {name}: {detail}", flush=True)
    time.sleep(0.3)


def part(word):
    return not ONLY or word in ONLY


# ----- Sona Studio -----

KEY_LINE = re.compile(r"^key (\S+) ctrl=(True|False) shift=(True|False) playing=(True|False) "
                      r"auditioning=(True|False) lag=(\d+) at=([\d.]+)$")
STUDIO_PID = WORK + "/studio.pid"
MAIN = r" - Sona Studio$"


def studio_since(start):
    """The keys Sona Studio got, and what it had the screen reader say,
    since the mark in its own log. (The window writes these on standard
    output. The engine's lines are in the file of errors: written at the
    same moments, in the same file they ran into the window's now and
    then, and a line was missed.)"""
    keys, words = [], []
    for line in since(STUDIO_LOG, start).splitlines():
        m = KEY_LINE.match(line)
        if m:
            keys.append({"name": m[1], "ctrl": m[2] == "True", "shift": m[3] == "True",
                         "playing": m[4] == "True", "auditioning": m[5] == "True",
                         "lag": int(m[6]), "at": float(m[7])})
        elif line.startswith("say "):
            words.append(line[4:])
    return keys, words


def studio_start(command="sona-studio"):
    started(f"env SONA_STUDIO_DEBUG=1 SONA_STUDIO_AUDIO=null SONA_STUDIO_OPEN=true {command}", STUDIO_LOG, STUDIO_PID)
    wait_active(MAIN, timeout=90)
    machine.wait_until_succeeds(f"grep -qE '^say Sona Studio. F1 (says the keys|opens the guide)' {STUDIO_LOG}", timeout=secs(120))
    time.sleep(3)


class Lost(AssertionError):
    """A key that was typed and never reached the program."""


def arrived(start, name, ctrl, shift, wait):
    """The line Sona Studio wrote for this key, once it has it; None if
    it has not come after "wait" seconds. name: what GTK calls the key
    (or several names, where keyboards differ)."""
    names = (name,) if isinstance(name, str) else name
    deadline = time.time() + wait
    while True:
        keys, _ = studio_since(start)
        for k in keys:
            if k["name"] in names and (k["ctrl"], k["shift"]) == (ctrl, shift):
                return k
        if time.time() > deadline:
            return None
        time.sleep(0.15)


def typed(key, name, says=(), ctrl=False, shift=False, linda=None, wait=6.0, timeout=25):
    """Types one key. Sona Studio must get it (name is what GTK calls the
    key), say each of "says", and Linda must speak each of "linda" (the
    same words, unless given). Returns a line for the results."""
    ms, ml = size(STUDIO_LOG), mark()
    machine.send_key(key, log=False)
    got = arrived(ms, name, ctrl, shift, wait)
    if got is None:
        keys, words = studio_since(ms)
        raise Lost(f"{key} never reached Sona Studio. It got {[k['name'] for k in keys] or 'no key'}"
                   f" and said {words or 'nothing'}. Linda got: {linda_keys(ml) or 'no key'}; "
                   f"Linda said: {spoken(ml) or 'nothing'}. "
                   f"The keyboard is on: {look('focus', 'sona-studio') or 'nothing in Sona Studio'}")
    if LABEL[0]:
        LAGS.setdefault(LABEL[0], []).append(got["lag"])
    deadline = time.time() + timeout
    while True:
        _, words = studio_since(ms)
        text = " / ".join(words)
        missing = [w for w in says if w.lower() not in text.lower()]
        if not missing:
            break
        if time.time() > deadline:
            raise AssertionError(f"{key} arrived, but Sona Studio did not say {missing}; "
                                 f"it said: {text or 'nothing'}")
        time.sleep(0.2)
    heard = ""
    if linda is None:
        linda = says
    if linda:
        heard = said(ml, *linda)
    time.sleep(0.3)
    return f"arrived in {got['lag']} ms; said: {text[:160] or 'nothing'}" + (f"; Linda: {heard[:160]}" if heard else "")


def key_check(title, key, name, says=(), **more):
    if STREAK[0] >= 6 and STUDIO == "sona-studio":
        RESULTS.append((title, False, "not tried: six checks in a row had failed"))
        return
    check(title, lambda: typed(key, name, says, **more))


def to_main():
    """Back on Sona Studio's own window, whatever a check left open."""
    for _ in range(3):
        if re.search(MAIN, active()):
            return
        press("esc")
        time.sleep(0.7)


def song_ready(linda=None):
    """From the start: to Loops, copy the first loop, to Song, paste twice."""
    out = [typed("tab", "Tab", linda=() if linda == () else ("Loops",))]
    out.append(typed("ctrl-c", "c", ["Copied Basic beat"], ctrl=True, linda=linda))
    out.append(typed("tab", "Tab", linda=() if linda == () else ("Song",)))
    out.append(typed("ctrl-v", "v", ["Pasted Basic beat on Drum kit, a new track, bar 1"], ctrl=True, linda=linda))
    out.append(typed("ctrl-v", "v", ["Pasted Basic beat on Drum kit, after Basic beat, bar 2"], ctrl=True,
                     linda=linda))
    return " // ".join(out)


# ----- how long a key takes -----

TIMING_KEYS = ["l", "m", "s", "c", "k", "w", "t", "i"] * 3


def clock_between():
    """The machine's clock minus this computer's lies between these two
    numbers of seconds: each time the machine is asked for its time, the
    answer was made somewhere between asking and hearing."""
    low, high = float("-inf"), float("inf")
    for _ in range(15):
        a = time.time()
        inside = float(machine.execute("date +%s.%N")[1].strip())
        b = time.time()
        low, high = max(low, inside - b), min(high, inside - a)
    return low, high


def timing(label):
    """Types letters in Song and notes how long each took.

    Inside the machine: from the key going down (the X server's time for
    the key, which is the kernel's) to Sona Studio having it. Sona Studio
    works that out itself (lag, in its log).

    From outside: from QEMU being asked to press the key (this computer's
    clock) to Sona Studio having it (the machine's clock, which Sona Studio
    writes down). The two clocks can only be compared to within a few
    milliseconds, so this is given as "at least" and "at most"."""
    low, high = clock_between()
    found = []
    for key in TIMING_KEYS:
        ms = size(STUDIO_LOG)
        asked = time.time()
        machine.send_key(key, delay=None, log=False)
        got = arrived(ms, key, False, False, 6.0)
        if got is None:
            raise Lost(f"{key} never reached Sona Studio ({label})")
        found.append((got["lag"], got["at"] - asked))
        time.sleep(0.6)
    again = clock_between()
    low, high = max(low, again[0]), min(high, again[1])
    lags = [lag for lag, _ in found]
    LAGS[label] = lags
    HOST[label] = ([max(0.0, (took - high) * 1000) for _, took in found],
                   [(took - low) * 1000 for _, took in found])
    return f"{lag_words(lags)} inside the machine; from QEMU, {host_words(*HOST[label])}"


def lag_words(lags):
    """'24 keys: middle 2 ms, nine in ten within 3 ms, the longest 4 ms'"""
    ordered = sorted(lags)
    ninth = ordered[min(len(ordered) - 1, int(len(ordered) * 0.9))]
    return (f"{len(lags)} keys: middle {statistics.median(lags):.0f} ms, nine in ten within {ninth} ms, "
            f"the longest {ordered[-1]} ms")


def host_words(least, most):
    return (f"middle at least {statistics.median(least):.0f} and at most {statistics.median(most):.0f} ms, "
            f"the longest at most {max(most):.0f} ms")


# ===================================================================

start_all()
machine.wait_for_unit("multi-user.target")
machine.wait_for_x()
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=secs(180))
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?metacity'", timeout=secs(180))
machine.wait_until_succeeds(person("linda -k"), timeout=secs(240))
machine.wait_for_file("/home/sona/.Xauthority")
machine.succeed("xauth merge /home/sona/.Xauthority")
machine.wait_for_window("Sona tour", timeout=secs(240))
time.sleep(15)
press("esc")
time.sleep(3)
machine.succeed(f"mkdir -p {WORK} && chmod 777 {WORK}")
# Keys that newer Sona Studios have: tried where the one under test has them.
KEYS_HELP = run("sona-studio --help")
OCTAVE_KEYS = bool(re.search(r"^\s+Shift\+Up", KEYS_HELP, re.M))
MIDI_CONTROLS = "Control+Shift+M" in KEYS_HELP
MIDI_FILES = "Control+Shift+O" in KEYS_HELP
MICROPHONE = "Control+Shift+R" in KEYS_HELP
MIXING = "Shift+B" in KEYS_HELP and "Control+Shift+F" in KEYS_HELP
ARRANGE_KEYS = "Alt+Left" in KEYS_HELP and "Control+Shift+H" in KEYS_HELP
GENRE_KEYS = "Control+Shift+N" in KEYS_HELP      # genre starter kits (sonastudio/ui_grooves.py)
METER_KEYS = "Control+Shift+T" in KEYS_HELP      # time signatures (sonastudio/meter.py)
TIME_KEYS = "Control+Shift+P" in KEYS_HELP       # tempo changes, markers, quantize (sonastudio/ui_time.py)
NUDGE_KEYS = "Alt+Comma" in KEYS_HELP            # micro edits by the nudge amount (sonastudio/ui_nudge.py)
AUDIOEDIT_KEYS = "Alt+Page Down" in KEYS_HELP    # audio editing (sonastudio/ui_audioedit.py)
MENU_BAR = "Alt+B" in KEYS_HELP and "F3 " in KEYS_HELP     # the menu bar, Find a command (sonastudio/ui_menus.py)
LIBRARY = "Library" if MENU_BAR else "Loop kinds"           # (what Loop kinds is called now)

# ----- how long a key takes, with Linda as Sona starts it, and without -----

if part("timing"):
    LABEL[0] = ""
    studio_start()
    check("Sona Studio with Linda as Sona starts it: to Loops, copy, to Song, paste twice",
          lambda: song_ready(linda=()))
    check("How long a key takes with Linda, as Sona starts it",
          lambda: timing("with Linda, as Sona starts it"))
    run("linda -q")
    machine.wait_until_fails(person("linda -k"), timeout=secs(60))
    time.sleep(2)
    check("How long a key takes with no screen reader", lambda: timing("with no screen reader"))
    ended(STUDIO_PID)
    LABEL[0] = "with Linda writing its log"

# From here on Linda writes down what it says and the keys it gets
# (--debug-logging). A second Linda takes over from a first.
background("linda --debug-logging")
machine.wait_until_succeeds(f"grep -q 'Speaking \\[' {LOG}", timeout=secs(120))
time.sleep(5)

# ----- Sona Studio's keys, with Linda -----

if part("studio"):
    studio_start(STUDIO)

    # Genre starter kits, while the song is still new (so no question
    # about keeping changes comes first): New song from a genre, and
    # Grooves in Library, with I typed on its list.
    if GENRE_KEYS:
        def genre_question():
            ms, m = size(STUDIO_LOG), mark()
            out = typed("ctrl-shift-n", "N", ctrl=True, shift=True)
            now = wait_active("^New song from a genre$", timeout=15)
            heard = said(m, "Genre")
            press("esc")
            wait_active(MAIN, timeout=15)
            _, words = studio_since(ms)
            assert not any("A new song" in w for w in words), words
            return f"{out}; window {now!r}, closed with Escape, no new song; Linda: {heard[:120]}"

        check("Control+Shift+N asks for a genre, Escape makes nothing", genre_question)
        key_check(f"End in {LIBRARY}: the last kind", "end", "End")
        key_check("Up: Grooves", "up", "Up", linda=("Grooves",))
        key_check("Tab goes to the genres", "tab", "Tab", linda=("Pop",))
        key_check("Enter goes into Pop", "ret", "Return", ["Pop: 5 players"])
        key_check("Down: the drums", "down", "Down", linda=("Drums",))
        key_check("Enter shows the drum grooves", "ret", "Return", ["Drums: 14 patterns"])
        key_check("I in Grooves says what the groove is", "i", "i", ["Pop, Drums: Pop backbeat: 2 bars"])
        key_check("Backspace goes back to the players", "backspace", "BackSpace", linda=("Drums",))
        key_check("Backspace goes back to the genres", "backspace", "BackSpace", linda=("Pop",))
        key_check(f"Shift+Tab goes back to {LIBRARY}", "shift-tab", ("ISO_Left_Tab", "Tab"), shift=True)
        key_check("Home: Sona Studio's own drum loops again", "home", "Home", linda=("Drums",))
    else:
        NOTES.append("Genre starter kits (Control+Shift+N, Grooves) are not in this Sona Studio, so they were "
                     "not tried.")

    check(f"Tab goes from {LIBRARY} to Loops",
          lambda: typed("tab", "Tab", linda=("Loops", "Basic beat")))

    def loops_list():
        where = look("focus", "sona-studio")
        assert re.search(r"^list item \| Basic beat.* \| list \| Loops", where), \
            f"The keyboard should be on a loop, a list item in a list: {where}"
        return where

    check("Loops is a plain list for the screen reader (not a list box, which Linda searches)", loops_list)
    key_check("I in Loops says what the loop is", "i", "i",
              ["Basic beat. 1 bar", "One of Sona Studio's own loops"])

    def loops_space():
        out = [typed("spc", "space")]
        time.sleep(1.5)
        # The next key's line says whether the loop was being heard.
        ms = size(STUDIO_LOG)
        out.append(typed("spc", "space"))
        keys, _ = studio_since(ms)
        assert keys and keys[0]["auditioning"], "Space did not start the loop playing"
        time.sleep(1)
        ms = size(STUDIO_LOG)
        out.append(typed("i", "i", ["Basic beat"]))
        keys, _ = studio_since(ms)
        assert keys and not keys[0]["auditioning"], "The second Space did not stop the loop"
        return "Space played the loop, Space stopped it. " + out[0]

    check("Space in Loops plays the loop, and stops it", loops_space)
    key_check("Down in Loops goes to the next loop", "down", "Down", linda=("Four on the floor",))
    key_check("Up in Loops goes back", "up", "Up", linda=("Basic beat",))
    # Previews with the song (ui_preview.py): P switches them, Control+Up
    # and Control+Down set their level.
    key_check("P in Loops switches previews with the song off", "p", "p", ["Preview with the song off"])
    key_check("P again switches them on", "p", "p", ["Preview with the song on"])
    key_check("Control+C in Loops copies the loop", "ctrl-c", "c", ["Copied Basic beat"], ctrl=True)
    key_check("Tab goes on to Song", "tab", "Tab", linda=("Song",))
    key_check("Control+V pastes the loop on a new track", "ctrl-v", "v",
              ["Pasted Basic beat on Drum kit, a new track, bar 1"], ctrl=True)
    key_check("Control+V again carries the track on", "ctrl-v", "v",
              ["Pasted Basic beat on Drum kit, after Basic beat, bar 2"], ctrl=True)

    def song_list():
        where = look("focus", "sona-studio")
        assert re.search(r"^list item \| Drum kit.* \| list \| Song", where), \
            f"The keyboard should be on the track, a list item in a list: {where}"
        return where

    check("Song is a plain list for the screen reader", song_list)

    # The letters of Song. Each of these was lost while Linda took them.
    key_check("L turns the loop on, round the whole song", "l", "l", ["Loop on, the whole song, bars 1 to 2"])
    key_check("Shift+L with no bars marked says so", "shift-l", "L",
              ["No bars are marked"], shift=True)
    key_check("[ marks where the loop starts", "bracket_left", "bracketleft", ["Loop starts at bar 1"])
    key_check("] marks where the loop ends", "bracket_right", "bracketright", ["Loop ends after bar 1"])
    key_check("Shift+L forgets the marked bars", "shift-l", "L",
              ["The marked bars are forgotten"], shift=True)
    key_check("L turns the loop off", "l", "l", ["Loop off"])
    key_check("M mutes the track", "m", "m", ["Drum kit muted"])
    key_check("M again lets it play", "m", "m", ["Drum kit plays again"])
    key_check("S makes the track solo", "s", "s", ["Drum kit solo"])
    key_check("S again ends solo", "s", "s", ["Drum kit: solo off"])
    key_check("C turns the click on", "c", "c", ["Click on"])
    key_check("C turns the click off", "c", "c", ["Click off"])
    key_check("T says tempo, key and place", "t", "t", ["Playhead at bar 1", "110 beats a minute"])
    key_check("W says what is at the playhead", "w", "w", ["Bar 1: Drum kit, Basic beat"])
    key_check("K lets recorded loops keep their key", "k", "k", ["Recorded loops keep their own key"])
    key_check("K again has them follow the song", "k", "k", ["Recorded loops follow the song's key"])
    key_check("I in Song says what the loop is", "i", "i", ["Basic beat. 1 bar"])
    key_check("Q tidies the timing (nothing to tidy in a loop)", "q", "q", ["its timing is tidy already"])

    # What Linda says must really come out of the sound card: recorded.
    def out_loud():
        path = capture("studio-keys-speech.wav")
        time.sleep(1)
        out = [typed("l", "l", ["Loop on, the whole song"])]
        time.sleep(5)
        out.append(typed("m", "m", ["Drum kit muted"]))
        time.sleep(4)
        out.append(typed("m", "m", ["Drum kit plays again"]))
        time.sleep(4)
        out.append(typed("l", "l", ["Loop off"]))
        time.sleep(3)
        loud = captured(path)
        assert loud > HEARD, f"L, M, M and L were answered, but no sound came out ({loud})"
        return f"recorded in studio-keys-speech.wav, loudness {loud:.4f}"

    check("L and M are answered out loud (the sound card is recorded)", out_loud)

    # Play notes: the letters become a piano (on the drum track, drums).
    key_check("F4 has notes said as they are played", "f4", "F4", ["Notes are said as you play"])
    key_check("N turns Play notes on", "n", "n", ["Play notes on", "hits the drums"])
    key_check("A, while Play notes is on, hits the kick", "a", "a", ["kick"])

    def snare_not_solo():
        ms = size(STUDIO_LOG)
        out = typed("s", "s", ["snare"])
        time.sleep(1)
        _, words = studio_since(ms)
        assert not any("solo" in w.lower() for w in words), f"S made the track solo while Play notes was on: {words}"
        return out

    check("S, while Play notes is on, hits the snare (and is not solo)", snare_not_solo)
    key_check("D, while Play notes is on, hits the hi-hat", "d", "d", ["hi-hat"])
    key_check("N turns Play notes off", "n", "n", ["Play notes off"])
    key_check("F4 again: notes are not said", "f4", "F4", ["Notes are not said"])

    def touch_pads():
        """The Touch pads (Control+Shift+D): every letter of the drum pads
        reaches its pad with Linda running (the window writes "pad on PITCH
        VELOCITY"), and Slash on the XY pad is said."""
        ml = mark()
        machine.send_key("ctrl-shift-d", log=False)
        wait_active("^Touch pads")
        said(ml, "Pad 1")
        wanted = {"z": 36, "x": 38, "c": 42, "v": 46, "a": 39, "s": 37, "d": 45, "f": 48,
                  "q": 49, "w": 51, "e": 70, "r": 42}
        lost = []
        for k, pitch in wanted.items():
            start = size(STUDIO_LOG)
            machine.send_key(k, log=False)
            deadline = time.time() + 6
            while not re.search(rf"^pad on {pitch} ", since(STUDIO_LOG, start), re.M):
                if time.time() > deadline:
                    lost.append(k)
                    break
                time.sleep(0.15)
        assert not lost, f"These pad keys never played their pad: {lost}. Linda got: {linda_keys(ml)}"
        ml2 = mark()
        start = size(STUDIO_LOG)
        machine.send_key("alt-x", log=False)
        time.sleep(1.5)
        machine.send_key("slash", log=False)
        machine.wait_until_succeeds(f"tail -c +{start + 1} {STUDIO_LOG} | grep -q '^say cutoff 100 percent'",
                                    timeout=secs(20))
        heard = said(ml2, "cutoff 100 percent")
        machine.send_key("esc", log=False)
        wait_active(MAIN)
        return f"12 pad keys played their pads; Slash on the XY pad: {heard[:120]}"

    check("Touch pads: the drum pads' letters reach their pads with Linda, Slash says the XY pad", touch_pads)

    # The windows a letter opens.
    def window(key, name, says, title, shift=False, linda=None, ctrl=False):
        def fn():
            # (The first of them looks at every plugin once, which takes a while.)
            out = typed(key, name, says, shift=shift, linda=linda, timeout=120, ctrl=ctrl)
            now = wait_active(title, timeout=20)
            press("esc")
            wait_active(MAIN, timeout=20)
            return f"{out}; window {now!r}, closed with Escape"
        return fn

    def drum_sounds():
        ms, ml = size(STUDIO_LOG), mark()
        out = typed("o", "o", linda=())
        deadline = time.time() + 120
        while time.time() < deadline:
            _, words = studio_since(ms)
            text = " / ".join(words)
            if "is the only drum kit" in text:
                # (That was the fault this test found: in a new account
                # nothing had looked for plugins yet. Now the Sounds window
                # has the engine look first: ui_plugins.with_plugins.)
                raise AssertionError("O on the drum track of a new song, in a new account, said: \"" + text + "\" "
                                     "Sona Studio comes with five more drum kits: it must look for plugins first.")
            if "Sounds for Drum kit" in text:
                now = wait_active("^Sounds for Drum kit$", timeout=20)
                heard = said(ml, "Sounds for Drum kit")
                press("esc")
                wait_active(MAIN, timeout=20)
                return f"{out}; {text[:120]}; window {now!r}, closed with Escape; Linda: {heard[:120]}"
            time.sleep(0.3)
        raise AssertionError("O arrived, but neither the drum kits nor a reason was said")

    check("O on the drum track offers the drum kits, in an account where nothing ever looked for plugins", drum_sounds)

    def settings():
        ms, ml = size(STUDIO_LOG), mark()
        out = typed("p", "p", linda=())
        deadline = time.time() + 30
        while time.time() < deadline:
            _, words = studio_since(ms)
            text = " / ".join(words)
            if "has no settings" in text:
                return f"{out}; {text}; Linda: {said(ml, 'has no settings')[:120]}"
            if "Settings of" in text:
                now = wait_active("^Settings of ", timeout=20)
                heard = said(ml, "Settings of")
                press("esc")
                wait_active(MAIN, timeout=20)
                return f"{out}; {text[:120]}; window {now!r}, closed with Escape; Linda: {heard[:120]}"
            time.sleep(0.3)
        raise AssertionError("P arrived, but neither the settings nor a reason was said")

    check("P on the drum track says its sound has no settings (or opens them)", settings)
    check("E opens the track's effects, Escape closes them",
          window("e", "e", ["Effects of Drum kit"], "^Effects of Drum kit$"))
    check("Shift+E opens the effects of the whole song",
          window("shift-e", "E", ["Effects of the whole song"], "^Effects of the whole song$", shift=True))

    # The MIDI tools (December 11, 2026): V, Shift+D and the windows D, G,
    # X and Shift+K open.
    key_check("V makes a variation of the loop", "v", "v", ["Variation 1 of Basic beat"])
    key_check("V again: the next variation", "v", "v", ["Variation 2 of Basic beat"])
    key_check("Control+Z takes the variation back", "ctrl-z", "z", ["Undid: variation 2"], ctrl=True)
    key_check("Shift+D makes a trap roll on a track of its own", "shift-d", "D",
              ["Hi-hat roll: 8 hits", "from the left into the centre"], shift=True)
    key_check("Control+Z takes the roll back", "ctrl-z", "z", ["Undid: a hi-hat roll"], ctrl=True)
    check("D opens the hi-hat roll's window, Escape closes it",
          window("d", "d", [], "^Hi-hat roll$", linda=("Hi-hat roll",)))
    check("G opens Generate notes, Escape closes it",
          window("g", "g", [], "^Generate notes$", linda=("Generate notes",)))
    check("X opens Transform notes, Escape closes it",
          window("x", "x", [], "^Transform notes$", linda=("Transform notes",)))
    check("Shift+K opens the song's scale, Escape closes it",
          window("shift-k", "K", [], "^Scale of the song$", shift=True, linda=("Scale of the song",)))

    def effects_a():
        typed("e", "e", ["Effects of Drum kit"], timeout=120)
        wait_active("^Effects of Drum kit$", timeout=20)
        time.sleep(1.5)
        where = look("focus", "sona-studio")
        m = mark()
        press("a")
        now = wait_active("^Add an effect to Drum kit$", timeout=15)
        heard = said(m, "Reverb")
        press("esc")
        wait_active("^Effects of Drum kit$", timeout=15)
        press("esc")
        wait_active(MAIN, timeout=15)
        return f"in Effects the keyboard was on: {where}; A opened {now!r}; Linda: {heard[:120]}"

    check("A in the Effects window's list offers the effects to add (a letter in another list)", effects_a)

    def record():
        out = [typed("r", "r", ["Recording from bar 1"])]
        time.sleep(3)
        out.append(typed("spc", "space", ["Nothing was played, so nothing was recorded"]))
        return " // ".join(out)

    check("R records from the playhead, Space ends it", record)

    # Recording on armed tracks, punch and takes (December 11, 2026).
    key_check("Shift+R arms the track for recording", "shift-r", "R", ["Armed: Drum kit", "1 track armed"], shift=True)
    key_check("Shift+W says what is armed", "shift-w", "W", ["1 track armed", "Count-in"], shift=True)
    check("Shift+I opens the track's input and monitoring, Escape closes it",
          window("shift-i", "I", [], "^Input and monitoring of Drum kit$", shift=True,
                 linda=("Input and monitoring of Drum kit",)))
    key_check("Shift+R again: not armed", "shift-r", "R", ["Drum kit not armed"], shift=True)
    key_check("Shift+M on a track of notes says it has no input to hear", "shift-m", "M", ["Drum kit plays notes"],
              shift=True)
    key_check("Shift+P: punch in and out", "shift-p", "P", ["Punch"], shift=True)
    key_check("Shift+P again", "shift-p", "P", ["Punch"], shift=True)
    key_check("Y on a loop says only recordings have takes", "y", "y", ["not a recording"])
    key_check("Shift+Y too", "shift-y", "Y", ["not a recording"], shift=True)
    key_check("Control+Shift+Y too", "ctrl-shift-y", "Y", ["not a recording"], ctrl=True, shift=True)
    check("Control+Shift+I opens Recording options, Escape closes it",
          window("ctrl-shift-i", "I", [], "^Recording options$", linda=("Recording options",), ctrl=True, shift=True))

    # A second track, of notes, for the windows O and P open: back to Loop
    # kinds, down to Keys, its first loop copied and pasted in Song.
    def preview_with_song():
        out = [typed("spc", "space")]           # the song plays (from Song)
        time.sleep(1.0)
        out.append(typed("shift-tab", "ISO_Left_Tab", shift=True, linda=("Loops",)))
        out.append(typed("down", "Down"))
        time.sleep(2.0)
        # The next key's line says whether the song plays and a loop is heard.
        ms = size(STUDIO_LOG)
        out.append(typed("ctrl-up", "Up", ["Preview 3 decibels louder"], ctrl=True))
        keys, _ = studio_since(ms)
        assert keys and keys[0]["playing"] and keys[0]["auditioning"], \
            f"Down in Loops while the song played did not preview the loop with it: {keys[:1]}"
        out.append(typed("ctrl-down", "Down", ["Preview level as set by the song"], ctrl=True))
        out.append(typed("spc", "space"))       # Space in Loops stops both
        time.sleep(1.0)
        ms = size(STUDIO_LOG)
        out.append(typed("tab", "Tab", linda=("Song",)))
        keys, _ = studio_since(ms)
        assert keys and not keys[0]["playing"] and not keys[0]["auditioning"], \
            f"Space in Loops did not stop the song and the preview: {keys[:1]}"
        return "Down previewed the loop with the song; Space stopped both. " + " // ".join(out)

    check("While the song plays, Down in Loops previews the next loop with it; Control+Up and Control+Down "
          "its level; Space stops both", preview_with_song)
    key_check("Shift+Tab goes back from Song to Loops", "shift-tab", "ISO_Left_Tab", shift=True,
              linda=("Loops",))
    key_check(f"Shift+Tab again goes to {LIBRARY}", "shift-tab", "ISO_Left_Tab", shift=True,
              linda=(LIBRARY, "Drums"))
    key_check(f"Down in {LIBRARY} goes to Bass", "down", "Down", linda=("Bass, 12 loops",))
    key_check("Down again goes to Keys", "down", "Down", linda=("Keys, 9 loops",))

    def search_box():
        # My loops has a search box. Letters typed there are text: they
        # must not turn the click on, say the tempo or loop the song.
        typed("down", "Down", linda=("Synths",))
        typed("down", "Down", linda=("My loops",))
        typed("tab", "Tab", linda=("Search",))
        ms = size(STUDIO_LOG)
        for letter in "ctl":
            typed(letter, letter, linda=())
        time.sleep(1.5)
        _, words = studio_since(ms)
        text = look("text", "sona-studio", "Search loops")
        assert text == "ctl", f"The search box should hold ctl: {text!r}"
        acted = [w for w in words if w.startswith(("Click", "Loop o", "New song"))]
        assert not acted, f"Letters typed in the search box did something else too: {acted}"
        for _ in "ctl":
            typed("backspace", "BackSpace", linda=())
        typed("shift-tab", "ISO_Left_Tab", shift=True, linda=("My loops",))
        typed("up", "Up", linda=("Synths",))
        typed("up", "Up", linda=("Keys, 9 loops",))
        return f"the search box held {text!r}; Sona Studio said only: {' / '.join(words) or 'nothing'}"

    check("Letters typed in the search box are text, not keys of Sona Studio", search_box)
    key_check("Tab goes to the loops of Keys", "tab", "Tab", linda=("Home chords, electric piano",))
    key_check("Control+C copies a loop of notes", "ctrl-c", "c", ["Copied Home chords, electric piano"],
              ctrl=True)
    key_check("Tab goes to Song again", "tab", "Tab", linda=("Drum kit: Basic beat",))
    key_check("Control+V puts it on a track of its own", "ctrl-v", "v",
              ["Pasted Home chords, electric piano on Electric piano, a new track"], ctrl=True)

    def sounds_window():
        ms = size(STUDIO_LOG)
        # (The first time, every plugin is looked at once, which takes a while.)
        out = typed("o", "o", ["Sounds for Electric piano"], timeout=180)
        now = wait_active("^Sounds for Electric piano$", timeout=30)
        time.sleep(2)
        where = look("focus", "sona-studio")
        assert " | list | " in where, f"In Sounds the keyboard should be in a plain list: {where}"
        m = mark()
        press("down")
        heard = said(m, "")
        press("esc")
        wait_active(MAIN, timeout=20)
        time.sleep(1)
        _, words = studio_since(ms)
        assert any("keeps its sound" in w for w in words), f"Escape did not leave the sound as it was: {words}"
        return (f"{out[:200]}; window {now!r}, keyboard on: {where}; Down, Linda: {heard[:100]}; "
                "Escape: Electric piano keeps its sound")

    check("O on a track of notes opens Sounds, Down hears a sound, Escape leaves the track as it was",
          sounds_window)

    def settings_window():
        ml = mark()
        out = typed("p", "p", ["Settings of "], timeout=60)
        now = wait_active("^Settings of ", timeout=30)
        heard = said(ml, "Settings of")
        time.sleep(1.5)
        where = look("focus", "sona-studio")
        assert " | list | " in where, f"In Settings the keyboard should be in a plain list: {where}"
        m = mark()
        press("down")
        heard_down = said(m, ":")
        learn = ""
        if MIDI_CONTROLS:
            # L on a setting learns a knob of a MIDI controller for it.
            # None is plugged in here, and it says so: the letter arrived.
            ms, m = size(STUDIO_LOG), mark()
            press("l")
            learn = "; L, Linda: " + said(m, "No MIDI controller is connected")[:80]
            _, words = studio_since(ms)
            assert any("No MIDI controller is connected" in w for w in words), words
        press("esc")
        wait_active(MAIN, timeout=20)
        return (f"{out[:160]}; window {now!r}, keyboard on: {where}; Down, Linda: {heard_down[:100]}{learn}; "
                f"closed with Escape; Linda: {heard[:100]}")

    check("P on a track of notes opens the settings of its sound"
          + (", L there asks for a knob" if MIDI_CONTROLS else "") + ", Escape closes them", settings_window)
    check("E on a track of notes opens its effects, Escape closes them",
          window("e", "e", ["Effects of Electric piano"], "^Effects of Electric piano$"))

    if OCTAVE_KEYS:
        key_check("Shift+Up moves the track an octave higher", "shift-up", "Up",
                  ["Electric piano: an octave higher"], shift=True)
        key_check("Shift+Down moves it back", "shift-down", "Down", ["Electric piano: as it comes"], shift=True)
    else:
        NOTES.append("Shift+Up and Shift+Down (the track's octave) are not in this Sona Studio, "
                     "so they were not tried.")
    # Pan, sections and bars of the whole song (sonastudio/ui_arrange.py),
    # on the Electric piano track, with the playhead at bar 1.
    def name_here(name, bar):
        def fn():
            ms, m = size(STUDIO_LOG), mark()
            out = typed("ctrl-h", "h", ctrl=True)
            now = wait_active("^Name a section$", timeout=15)
            said(m, "Name of the section")
            type_words(name)
            press("ret")
            wait_active(MAIN, timeout=15)
            heard = said(m, f"{name} starts at bar {bar}")
            _, words = studio_since(ms)
            assert any(f"{name} starts at bar {bar}" in w for w in words), words
            return f"{out}; window {now!r}; typed {name}, Enter; Linda: {heard[-120:]}"
        return fn

    def answered(key, name, title, question, *after, shift=False):
        """A key with Control that asks a number; Enter takes the number
        offered, and Sona Studio must then say each of "after" (none:
        Escape instead, and nothing changes)."""
        def fn():
            ms, m = size(STUDIO_LOG), mark()
            out = typed(key, name, ctrl=True, shift=shift)
            now = wait_active(title, timeout=15)
            said(m, question)
            if not after:
                press("esc")
                wait_active(MAIN, timeout=15)
                return f"{out}; window {now!r}, closed with Escape; Linda: {spoken(m)[:120]}"
            press("ret")
            wait_active(MAIN, timeout=15)
            heard = said(m, *after)
            _, words = studio_since(ms)
            text = " / ".join(words)
            assert all(a in text for a in after), f"Sona Studio did not say {after}: {text}"
            return f"{out}; window {now!r}, Enter; said: {text[:160]}; Linda: {heard[-120:]}"
        return fn

    def song_menu():
        m = mark()
        out = typed("f10", "F10")
        heard = said(m, "Insert bars")
        press("esc")
        time.sleep(1)
        return f"{out}; Linda: {heard[:120]}"

    def sections_window():
        m = mark()
        out = typed("ctrl-shift-h", "H", ["Sections: 2"], ctrl=True, shift=True)
        now = wait_active("^Sections$", timeout=15)
        heard = said(m, "Verse")
        time.sleep(1)
        where = look("focus", "sona-studio")
        assert " | list | Sections" in where, f"In Sections the keyboard should be in a plain list: {where}"
        press("esc")
        wait_active(MAIN, timeout=15)
        return f"{out}; window {now!r}, keyboard on: {where}; Linda: {heard[:120]}; closed with Escape"

    if ARRANGE_KEYS:
        key_check("Alt+Right moves the track a little to the right", "alt-right", "Right",
                  ["Electric piano: a little right"])
        key_check("Alt+Right again: right", "alt-right", "Right", ["Electric piano: right"])
        key_check("Alt+Shift+Left: a finer step back, said as a number", "alt-shift-left", "Left",
                  ["Electric piano: 55 percent right"], shift=True)
        key_check("Alt+Down puts the track back in the centre", "alt-down", "Down", ["Electric piano: centre"])
        check("Control+H names the section at bar 1 (Verse)", name_here("Verse", 1))
        key_check("Right goes to bar 2", "right", "Right", ["Bar 2"])
        check("Control+H names the section at bar 2 (Chorus)", name_here("Chorus", 2))
        key_check("Home goes to bar 1, into Verse", "home", "Home", ["Bar 1, Verse"])
        key_check("H goes to the next section", "h", "h", ["Chorus, bar 2"])
        key_check("Shift+H goes to the section before", "shift-h", "H", ["Verse, bar 1"], shift=True)
        check("Control+Shift+H lists the sections, Escape closes the list", sections_window)
        if not MENU_BAR:
            check("F10 opens the Song menu", song_menu)
        check("Control+I asks how many bars to insert (Escape: none)",
              answered("ctrl-i", "i", "^Insert bars$", "Insert how many empty bars"))
        check("Control+D asks how many bars to delete (Escape: none)",
              answered("ctrl-d", "d", "^Delete bars$", "Delete how many bars"))
        check("Control+B copies the bars of Verse",
              answered("ctrl-b", "b", "^Copy bars$", "Copy how many bars", "Copied bar 1"))
        key_check("Control+Shift+B pastes them at the playhead", "ctrl-shift-b", "B",
                  ["Pasted 1 bar at bar 1"], ctrl=True, shift=True)
        key_check("Control+Z undoes the pasted bars", "ctrl-z", "z", ["Undid: paste 1 bar at bar 1"], ctrl=True)
        key_check("Control+T pastes the copied loop on a new track", "ctrl-t", "t",
                  ["Pasted Home chords, electric piano on", "a new track"], ctrl=True)
        key_check("Control+Z undoes that paste", "ctrl-z", "z", ["Undid: paste Home chords"], ctrl=True)
        key_check("Control+Z takes the name Chorus away again", "ctrl-z", "z", ["Undid: name bar 2 Chorus"],
                  ctrl=True)
        key_check("Control+Z takes the name Verse away again", "ctrl-z", "z", ["Undid: name bar 1 Verse"],
                  ctrl=True)
        if METER_KEYS:
            check("Control+Shift+T asks for the time signature from this bar (Escape: as it was)",
                  answered("ctrl-shift-t", "T", "^Time signature$", "Time signature from bar", shift=True))
            check("Control+Shift+T, Enter on the time offered: it is that time already",
                  answered("ctrl-shift-t", "T", "^Time signature$", "Time signature from bar",
                           "in four-four time already", shift=True))
        else:
            NOTES.append("Control+Shift+T (time signatures) is not in this Sona Studio, so it was not tried.")
    else:
        NOTES.append("Pan, sections and bars (Alt+arrows, H, Control+H, I, D, B, T, F10) are not in this "
                     "Sona Studio, so they were not tried.")
    key_check("Up in Song goes back to the drum track", "up", "Up", linda=("Drum kit: Basic beat",))

    # The menu bar, Find a command, the access keys (sonastudio/ui_menus.py,
    # commands.py). A menu has the keyboard while it is open: Escape twice
    # leaves it and the menu bar, back on the track.
    def opens_menu(key, name, *heard, says=()):
        def fn():
            m = mark()
            out = typed(key, name, says, linda=())
            got = said(m, *heard)
            press("esc", "esc", pause=0.6)
            time.sleep(1)
            where = look("focus", "sona-studio")
            assert "Drum kit" in where, f"Escape twice should leave the menus, back on the track: {where}"
            return f"{out}; Linda: {got[:160]}; back on {where[:60]}"
        return fn

    def goes_to(key, name, part):
        def fn():
            out = typed(key, name, linda=())
            time.sleep(1)
            where = look("focus", "sona-studio")
            assert part in where, f"The keyboard should be in {part}: {where}"
            return f"{out}; the keyboard is on: {where[:100]}"
        return fn

    def find_command():
        ms, m = size(STUDIO_LOG), mark()
        out = typed("f3", "F3", ["Find a command"])
        now = wait_active("^Find a command$", timeout=15)
        type_words("mute")
        time.sleep(1.5)
        _, words = studio_since(ms)
        assert any(w.startswith("1 command") for w in words), f"Typing mute should leave 1 command: {words}"
        heard = spoken(m)
        press("ret")
        wait_active(MAIN, timeout=15)
        deadline = time.time() + 10
        while time.time() < deadline:
            _, words = studio_since(ms)
            if any("Drum kit muted" in w for w in words):
                break
            time.sleep(0.2)
        assert any("Drum kit muted" in w for w in words), f"Enter on Track > Mute should mute: {words}"
        return f"{out}; window {now!r}; typed mute; Linda: {heard[-120:]}; Enter: Drum kit muted"

    if MENU_BAR:
        check("F10 opens the menu bar at File", opens_menu("f10", "F10", "File"))
        check("Alt+E opens the Edit menu, on Undo", opens_menu("alt-e", "e", "Undo"))
        check("Alt+F opens the File menu, on New song", opens_menu("alt-f", "f", "New song"))
        check("Alt+T opens the Track menu", opens_menu("alt-t", "t", "track's menu"))
        check("Alt pressed and let go alone opens the menu bar", opens_menu("alt", ("Alt_L", "Alt_R"), "File"))
        check("F3: Find a command; typing mute finds Track > Mute; Enter mutes the track", find_command)
        key_check("M lets the track play again", "m", "m", ["Drum kit plays again"])
        check("Alt+P goes to Tempo", goes_to("alt-p", "p", "Tempo"))
        check("Alt+A goes to Messages", goes_to("alt-a", "a", "Messages"))
        # (The Time signature box is a button inside a drop-down list, which
        # the look at the focus does not find: Linda saying it is the proof.)
        key_check("Alt+M goes to Time signature", "alt-m", "m", linda=("Time signature",))
        check("Alt+B goes to Library", goes_to("alt-b", "b", "Library"))
        check("Alt+S goes back to Song", goes_to("alt-s", "s", "Drum kit"))
        key_check("Control+X cuts the loop at the playhead", "ctrl-x", "x", ["Cut Basic beat from Drum kit"],
                  ctrl=True)
        key_check("Control+Z puts it back", "ctrl-z", "z", ["Undid"], ctrl=True)
    else:
        NOTES.append("The menu bar, Find a command and the new access keys are not in this Sona Studio, so they "
                     "were not tried.")
    if OCTAVE_KEYS:
        key_check("Shift+Up on the drum track says it has no octave", "shift-up", "Up",
                  ["Drum kit is a drum track"], shift=True)

    # The keys that are not letters.
    key_check("Right moves the playhead a bar on", "right", "Right", ["Bar 2, Basic beat"])
    key_check("Left moves it a bar back", "left", "Left", ["Bar 1, Basic beat"])
    key_check("Control+Right moves it a beat on", "ctrl-right", "Right", ["Bar 1 beat 2"], ctrl=True)
    key_check("Control+Left moves it a beat back", "ctrl-left", "Left", ["Bar 1"], ctrl=True)
    key_check("End goes to the end of the song", "end", "End", ["the end of the song"])
    key_check("Home goes to the start", "home", "Home", ["Bar 1"])
    key_check("Minus makes the song slower", "minus", "minus", ["105 beats a minute"])
    key_check("Plus makes it faster", "shift-equal", "plus", ["110 beats a minute"], shift=True)

    # Micro edits by the nudge amount (sonastudio/ui_nudge.py): Comma,
    # Period and Slash, with Shift, Control and Alt. Basic beat is at bar 1
    # and bar 2; the nudge amount is a quarter of a beat at first.
    if NUDGE_KEYS:
        key_check("Comma: the clip can't go before the start", "comma", "comma",
                  ["Basic beat is at the start of the song"])
        key_check("Period: the next clip is in the way", "dot", "period", ["Basic beat can't go a quarter of a beat later"])
        key_check("Shift+Period slips what is inside the clip later", "shift-dot", ("greater", "period"),
                  ["Inside Basic beat: a quarter of a beat later"], shift=True)
        key_check("Shift+Comma slips it back", "shift-comma", ("less", "comma"),
                  ["Inside Basic beat: a quarter of a beat earlier"], shift=True)
        key_check("Control+Period trims the clip's start later", "ctrl-dot", "period",
                  ["its start a quarter of a beat later"], ctrl=True)
        key_check("Control+Comma trims it earlier again", "ctrl-comma", "comma",
                  ["its start a quarter of a beat earlier"], ctrl=True)
        key_check("Control+Shift+Comma trims the clip's end earlier", "ctrl-shift-comma", ("less", "comma"),
                  ["its end a quarter of a beat earlier"], ctrl=True, shift=True)
        for _ in range(5):
            key_check("Control+Z undoes a micro edit", "ctrl-z", "z", ["Undid: "], ctrl=True)
        key_check("Alt+Period: a finer nudge amount", "alt-dot", "period", ["Nudge: an eighth of a beat"])
        key_check("Alt+Comma: a coarser one", "alt-comma", "comma", ["Nudge: a quarter of a beat"])
        key_check("Slash says the playhead and the clip exactly", "slash", "slash",
                  ["Playhead at bar 1, beat 1", "Basic beat begins at bar 1, beat 1"])
        key_check("Alt+Slash: positions as bars, beats and ticks", "alt-slash", "slash",
                  ["Positions as bars, beats and ticks: on"])
        key_check("Alt+Slash again: off", "alt-slash", "slash", ["Positions as bars, beats and ticks: off"])
        key_check("Home goes back to the start", "home", "Home", ["Bar 1"])
    else:
        NOTES.append("Micro edits (Comma, Period, Slash) are not in this Sona Studio, so they were not tried.")

    # Audio editing (sonastudio/ui_audioedit.py): F is a letter of Song,
    # as L and M are; the Alt keys on a loop of notes say what they are for.
    if AUDIOEDIT_KEYS:
        key_check("Alt+Home on a loop of notes: peaks are for recorded sound", "alt-home", "Home",
                  ["Basic beat is notes, not recorded sound"])
        key_check("Alt+] at the clip's start: move into it first", "alt-bracket_right", "bracketright",
                  ["Move the playhead into Basic beat to trim its end there"])
        key_check("F freezes the track", "f", "f", ["Drum kit is frozen"], wait=10.0, timeout=60)
        key_check("F again unfreezes it", "f", "f", ["Drum kit is unfrozen"])
        if MENU_BAR:
            check("Alt+C opens the Clip menu, on Trim the clip's start", opens_menu("alt-c", "c", "Trim the clip's start"))
    else:
        NOTES.append("Audio editing (Alt+Page Down, F) is not in this Sona Studio, so it was not tried.")

    # Tempo changes, markers, quantize and humanize (sonastudio/ui_time.py):
    # J and U are letters of Song, as L and M are; the others ask in a
    # window of their own, closed here with Escape.
    def asks(key, name, title, after, ctrl=False, shift=False, says=()):
        def fn():
            ms, m = size(STUDIO_LOG), mark()
            out = typed(key, name, says, ctrl=ctrl, shift=shift)
            now = wait_active(title, timeout=15)
            time.sleep(1)
            where = look("focus", "sona-studio")
            press("esc")
            wait_active(MAIN, timeout=15)
            deadline = time.time() + 10
            while after and time.time() < deadline:
                _, words = studio_since(ms)
                if any(after in w for w in words):
                    break
                time.sleep(0.2)
            heard = said(m, after) if after else spoken(m)[:120]
            return f"{out}; window {now!r}, keyboard on: {where}; Escape; Linda: {heard[-120:]}"
        return fn

    if TIME_KEYS:
        key_check("J with no markers says so", "j", "j", ["No markers yet"])
        key_check("Control+J adds a marker at the playhead", "ctrl-j", "j", ["Marker 1, Marker 1, at bar 1"],
                  ctrl=True)
        key_check("Right goes to bar 2 (for the markers)", "right", "Right", ["Bar 2"])
        key_check("Shift+J goes to the marker before", "shift-j", "J", ["Marker 1, Marker 1, bar 1"], shift=True)
        key_check("J: no marker after the last", "j", "j", ["No more markers after this"])
        key_check("Control+1 goes to marker 1", "ctrl-1", "1", ["Marker 1, Marker 1, bar 1"], ctrl=True)
        check("Control+Shift+J lists the markers, Escape closes the list",
              asks("ctrl-shift-j", "J", "^Markers$", "", ctrl=True, shift=True, says=["Markers: 1"]))
        check("Shift+T asks for a tempo change at the playhead (Escape: as it was)",
              asks("shift-t", "T", "^Tempo change at bar 1$", "The tempo is as it was", shift=True))
        check("Control+Shift+P lists the tempo changes, Escape closes the list",
              asks("ctrl-shift-p", "P", "^Tempo changes$", "", ctrl=True, shift=True, says=["No tempo changes yet"]))
        key_check("U humanizes the loop at the playhead (it becomes a part)", "u", "u",
                  ["Humanized Basic beat", "part of this song now"])
        key_check("Control+Z undoes it", "ctrl-z", "z", ["Undid: humanize Basic beat"], ctrl=True)
        check("Shift+U asks how much to humanize (Escape: nothing)",
              asks("shift-u", "U", "^Humanize$", "Nothing was humanized", shift=True))
        check("Shift+Q asks how to quantize (Escape: nothing)",
              asks("shift-q", "Q", "^Quantize$", "Nothing was quantized", shift=True))
        key_check("Control+Z takes the marker away again", "ctrl-z", "z", ["Undid: add the marker Marker 1"],
                  ctrl=True)
    else:
        NOTES.append("Tempo changes, markers, quantize and humanize (Shift+T, J, U) are not in this Sona Studio, "
                     "so they were not tried.")

    def play_stop():
        out = [typed("spc", "space")]
        time.sleep(1.5)
        out.append(typed("t", "t", ["Playing"]))
        typed("spc", "space")
        time.sleep(1)
        out.append(typed("t", "t", ["Playhead at"]))
        return " // ".join(out)

    check("Space plays the song and stops it", play_stop)

    GUIDE = "Shift+F1" in KEYS_HELP
    if GUIDE:
        # F1 opens the guide in the web browser (a stand-in here,
        # SONA_STUDIO_OPEN=true); Shift+F1 is the window of keys.
        check("F1 opens the guide", lambda: typed("f1", "F1", ["Opening Sona Studio's guide"]))

    def keys_window():
        m = mark()
        if GUIDE:
            typed("shift-f1", "F1", shift=True)
        else:
            typed("f1", "F1")
        now = wait_active("^Sona Studio keys$", timeout=15)
        heard = said(m, "Sona Studio keys")
        press("esc")
        wait_active(MAIN, timeout=15)
        return f"window {now!r}; Linda: {heard[:120]}"

    check("F1 (Shift+F1 with the guide) shows the keys, Escape closes them", keys_window)

    def menu(key, name, shift=False):
        def fn():
            m = mark()
            out = typed(key, name, shift=shift)
            heard = said(m, "Sound... (O)")
            press("esc")
            time.sleep(1)
            return f"{out}; Linda: {heard[:120]}"
        return fn

    def linda_own():
        ms, m = size(STUDIO_LOG), mark()
        press("insert-t")
        heard = said(m, "Sona Studio")
        time.sleep(1)
        keys, words = studio_since(ms)
        assert not any(k["name"] in ("t", "T") for k in keys) and not words, \
            f"T reached Sona Studio though it was typed with Linda's own key: {keys}, {words}"
        return (f"Linda got: {linda_keys(m)}; Linda: {heard[:100]}; Sona Studio got "
                f"{[k['name'] for k in keys] or 'no key'}")

    check("Insert+T stays Linda's (it says the window's name; Sona Studio gets no T)", linda_own)
    check("Enter opens the track's menu", menu("ret", "Return"))
    # (QEMU's name for the Menu key is "compose". Shift+F10 is the key
    # "Menu" with Shift to GTK on this keyboard layout, F10 on others.)
    check("The Menu key opens the track's menu", menu("compose", "Menu"))
    check("Shift+F10 opens the track's menu", menu("shift-f10", ("F10", "Menu"), shift=True))

    # The Control keys.
    key_check("Control+C in Song copies what is at the playhead", "ctrl-c", "c",
              ["Copied Basic beat from Drum kit"], ctrl=True)
    key_check("Control+V pastes it after what is there", "ctrl-v", "v",
              ["Pasted Basic beat on Drum kit, after Basic beat, bar 3"], ctrl=True)
    key_check("Control+Z undoes the paste", "ctrl-z", "z", ["Undid: paste Basic beat at bar 3"], ctrl=True)
    key_check("Control+Y does it again", "ctrl-y", "y", ["Redid: paste Basic beat at bar 3"], ctrl=True)
    key_check("Control+Z undoes it once more", "ctrl-z", "z", ["Undid: paste Basic beat at bar 3"], ctrl=True)
    key_check("Control+Up makes the track louder", "ctrl-up", "Up", ["Drum kit: 1 decibel louder"], ctrl=True)
    key_check("Control+Down makes it quieter", "ctrl-down", "Down", ["Drum kit: normal volume"], ctrl=True)
    key_check("Control+Shift+Up makes the whole song louder", "ctrl-shift-up", "Up",
              ["The whole song: 1 decibel louder"], ctrl=True, shift=True)
    key_check("Control+Shift+Down makes it quieter", "ctrl-shift-down", "Down",
              ["The whole song: normal volume"], ctrl=True, shift=True)
    key_check("Control+M says which MIDI keyboards there are", "ctrl-m", "m", ["MIDI keyboard"], ctrl=True)

    def midi_controls():
        out = typed("ctrl-shift-m", "M", ["MIDI controls: "], ctrl=True, shift=True)
        now = wait_active("^MIDI controls$", timeout=20)
        time.sleep(1.5)
        where = look("focus", "sona-studio")
        assert " | list | Buttons for every song" in where, \
            f"In MIDI controls the keyboard should be in the plain list of buttons: {where}"
        # L learns the button for this line. No controller is plugged in
        # here, and it says so: the letter arrived.
        ms, m = size(STUDIO_LOG), mark()
        press("l")
        heard = said(m, "No MIDI controller is connected")
        _, words = studio_since(ms)
        assert any("No MIDI controller is connected" in w for w in words), words
        press("esc")
        wait_active(MAIN, timeout=20)
        return f"{out[:200]}; window {now!r}, keyboard on: {where}; L, Linda: {heard[:80]}; closed with Escape"

    if MIDI_CONTROLS:
        check("Control+Shift+M opens MIDI controls, L in its list asks for a button, Escape closes it",
              midi_controls)
    else:
        NOTES.append("Control+Shift+M (MIDI controls) is not in this Sona Studio, so it was not tried.")

    def microphone():
        # Sona Studio runs on its stand-in sound device here, which has no
        # sound input at all, and says so: both keys arrived. Nothing is
        # recorded, no microphone is opened, and the machine's sound
        # system is not asked.
        out = typed("ctrl-r", "r", ["No sound input was found"], ctrl=True)
        m = mark()
        out += " // " + typed("ctrl-shift-r", "R", ctrl=True, shift=True)
        now = wait_active("^Check the microphone$", timeout=20)
        time.sleep(1.5)
        where = look("focus", "sona-studio")
        assert " | list | Sound inputs" in where, \
            f"In Check the microphone the keyboard should be in the plain list of sound inputs: {where}"
        heard = said(m, "No sound input was found")
        # H in that list turns "Hear yourself while recording" on and off:
        # a letter key in a list, which Linda must leave to Sona Studio.
        both = []
        for state in ("on", "off"):
            ms, m = size(STUDIO_LOG), mark()
            press("h")
            both.append(said(m, f"Hear yourself while recording: {state}"))
            _, words = studio_since(ms)
            assert any(f"Hear yourself while recording: {state}" in w for w in words), words
        press("esc")
        wait_active(MAIN, timeout=20)
        return (f"{out[:260]}; window {now!r}, keyboard on: {where[:120]}; Linda: {heard[:80]}; H, Linda: {both[0][:60]}; "
                f"H again, Linda: {both[1][:50]}; closed with Escape")

    if MICROPHONE:
        check("Control+R says there is no sound input here; Control+Shift+R opens Check the microphone, "
              "H in its list arrives, Escape closes it", microphone)
    else:
        NOTES.append("Control+R and Control+Shift+R (the microphone) are not in this Sona Studio, so they were "
                     "not tried.")

    def asks(key, name, title, words, shift=False):
        """A key with Control that opens a window with a question. Linda
        must say these words of it ("": anything at all, as for the
        windows that choose a file, which GTK makes); Escape closes it."""
        def fn():
            m = mark()
            out = typed(key, name, ctrl=True, shift=shift)
            now = wait_active(title, timeout=15)
            said(m, words)
            time.sleep(1)
            heard = spoken(m)
            press("esc")
            wait_active(MAIN, timeout=15)
            return f"{out}; window {now!r}, closed with Escape; Linda: {heard[:120]}"
        return fn

    check("Control+G asks for a bar", asks("ctrl-g", "g", "^Go to a bar$", "Go to bar"))
    check("Control+Shift+V asks how many times to paste",
          asks("ctrl-shift-v", "V", "^Paste a number of times$", "how many times", shift=True))
    check("Control+S asks for the song's name", asks("ctrl-s", "s", "^Save the song$", "Name of the song"))
    key_check("Control+E exports the song", "ctrl-e", "e", ["Exporting the song", "Exported New song.wav"],
              ctrl=True, timeout=90)
    if MIDI_FILES:
        key_check("Control+Shift+E exports the song's notes as a MIDI file", "ctrl-shift-e", "E",
                  ["Exported New song.mid", "It is in Music, Sona Studio"], ctrl=True, shift=True)
        check("Control+Shift+O asks which MIDI file to import",
              asks("ctrl-shift-o", "O", "^Import a MIDI file$", "", shift=True))
    else:
        NOTES.append("Control+Shift+O and Control+Shift+E (MIDI files) are not in this Sona Studio, "
                     "so they were not tried.")

    # Mixing (sonastudio/ui_mix.py): automation, sends, buses, renaming
    # and moving, recording automation, export choices. Each window is
    # closed again and each change undone, so the song is as it was for
    # what comes after. A, C and R in the Automation window's points, and
    # A and P in the Sends window, are letters in lists of their own.
    def in_dialog(key, words, timeout=15):
        """A key typed in one of Sona Studio's own windows (they do not
        write down the keys they get): what it did must be said, by Sona
        Studio and by Linda."""
        ms, m = size(STUDIO_LOG), mark()
        press(key)
        deadline = time.time() + timeout
        while time.time() < deadline:
            _, got = studio_since(ms)
            if any(words in w for w in got):
                return f"{key}: {said(m, words)[:100]}"
            time.sleep(0.3)
        _, got = studio_since(ms)
        raise AssertionError(f"{key} in the window did not lead to {words!r}; Sona Studio said {got or 'nothing'}; "
                             f"Linda got: {linda_keys(m) or 'no key'}")

    def mix_automation():
        typed("a", "a", ["Automation of Drum kit"], timeout=30)
        wait_active("^Automation of Drum kit$", timeout=20)
        time.sleep(1.5)
        m = mark()
        press("tab")
        out = [f"Tab: {said(m, 'does not move yet')[:80]}"]
        out.append(in_dialog("a", "Added a point, 1 of 1"))
        out.append(in_dialog("c", "it counts once a point comes after this one"))
        press("r")
        now = wait_active("^How recording writes$", timeout=15)
        press("esc")
        wait_active("^Automation of Drum kit$", timeout=15)
        press("esc")
        wait_active(MAIN, timeout=15)
        out.append(typed("ctrl-z", "z", ["Undid: shape of a point"], ctrl=True))
        out.append(typed("ctrl-z", "z", ["Undid: add a point to Volume"], ctrl=True))
        return " // ".join(out) + f"; R opened {now!r}"

    def mix_sends():
        typed("b", "b", ["Sends of Drum kit"], timeout=30)
        wait_active("^Sends of Drum kit$", timeout=20)
        time.sleep(1.5)
        press("a")
        now = wait_active("^Send to which bus$", timeout=15)
        time.sleep(1)
        press("ret")
        wait_active("^New bus$", timeout=15)
        time.sleep(1)
        out = [f"A opened {now!r}", in_dialog("ret", "sends to Reverb bus")]
        wait_active("^Sends of Drum kit$", timeout=15)
        time.sleep(0.5)
        out.append(in_dialog("p", "taken before the track's volume"))
        press("esc")
        wait_active(MAIN, timeout=15)
        out.append(typed("ctrl-z", "z", ["Undid: send of Drum kit to Reverb bus before the volume"], ctrl=True))
        out.append(typed("ctrl-z", "z", ["Undid: send Drum kit to Reverb bus"], ctrl=True))
        out.append(typed("ctrl-z", "z", ["Undid: add the bus Reverb bus"], ctrl=True))
        return " // ".join(out)

    def mix_asks(key, name, title, after, ctrl=False, shift=False):
        def fn():
            ms = size(STUDIO_LOG)
            out = typed(key, name, ctrl=ctrl, shift=shift, linda=())
            now = wait_active(title, timeout=15)
            time.sleep(1)
            press("esc")
            wait_active(MAIN, timeout=15)
            deadline = time.time() + 10
            while time.time() < deadline and not any(after in w for w in studio_since(ms)[1]):
                time.sleep(0.3)
            _, words = studio_since(ms)
            assert any(after in w for w in words), f"After Escape, {after!r} was not said: {words}"
            return f"{out}; window {now!r}; Escape: {after}"
        return fn

    if MIXING:
        check("A opens the track's automation; A, C and R in its points add a point, shape it, choose how "
              "recording writes", mix_automation)
        check("B opens the track's sends; A adds a send (and a bus), P takes it before the volume", mix_sends)
        check("Shift+B asks for a new bus's name (Escape: none)",
              mix_asks("shift-b", "B", "^New bus$", "No bus was made", shift=True))
        check("Shift+F2 asks for a new name (Escape: as it was)",
              mix_asks("shift-f2", "F2", "^Rename$", "Drum kit keeps its name", shift=True))
        key_check("Alt+Shift+Down moves the track down", "alt-shift-down", "Down",
                  ["Drum kit moved down, after Electric piano: track 2 of 2"], shift=True)
        key_check("Alt+Shift+Up moves it back up", "alt-shift-up", "Up",
                  ["Drum kit moved up, before Electric piano: track 1 of 2"], shift=True)
        key_check("Control+Shift+A turns recording automation on", "ctrl-shift-a", "A",
                  ["Recording automation on, in touch"], ctrl=True, shift=True)
        key_check("Control+Shift+A again turns it off", "ctrl-shift-a", "A", ["Recording automation off"],
                  ctrl=True, shift=True)
        check("Control+Shift+F shows the export choices (Escape: nothing exported)",
              mix_asks("ctrl-shift-f", "F", "^Export$", "Nothing was exported", ctrl=True, shift=True))
    else:
        NOTES.append("Automation, sends and buses (A, B, Shift+B) are not in this Sona Studio, so they were "
                     "not tried.")

    def notes_window():
        m = mark()
        typed("f2", "F2")
        now = wait_active("^Notes of Basic beat$", timeout=15)
        heard = [said(m, "kick")]
        time.sleep(1.5)
        where = look("focus", "sona-studio")
        m = mark()
        press("u")
        heard.append(said(m, "rim click"))
        m = mark()
        press("d")
        heard.append(said(m, "kick"))
        m = mark()
        press("l")
        heard.append(said(m, "eighth note"))
        m = mark()
        press("s")
        heard.append(said(m, "sixteenth note"))
        if NUDGE_KEYS:
            # By the nudge amount (a quarter of a beat), and G: a place typed.
            m = mark()
            press("shift-right")
            heard.append(said(m, "quarter of a beat later"))
            m = mark()
            press("g")
            wait_active("^Put the note at$", timeout=15)
            press("esc")
            wait_active("^Notes of Basic beat$", timeout=15)
            heard.append(said(m, "Not moved"))
        # K: scale degrees said; E: a controller, pitch bend or program change.
        m = mark()
        press("k")
        heard.append(said(m, "Scale degrees"))
        m = mark()
        press("e")
        wait_active("^Add an event$", timeout=15)
        press("esc")
        wait_active("^Notes of Basic beat$", timeout=15)
        heard.append(said(m, "No event was added"))
        ms = size(STUDIO_LOG)
        press("esc")
        wait_active(MAIN, timeout=15)
        time.sleep(1)
        _, words = studio_since(ms)
        return (f"window {now!r}, keyboard on: {where}; U, D, L, S, K and E each answered; Linda: "
                + " / ".join(h[-60:] for h in heard) + f"; closing said: {' / '.join(words)[:120]}")

    check("F2 opens the notes; U, D, L and S in that list change a note; K and E answer", notes_window)
    key_check("Control+Z undoes what the Notes window did", "ctrl-z", "z", ["Undid"], ctrl=True)
    key_check("Delete removes the loop at the playhead", "delete", "Delete",
              ["Deleted Basic beat from Drum kit, bar 1"])
    key_check("Control+Delete removes the track", "ctrl-delete", "Delete", ["Deleted the track Drum kit"],
              ctrl=True)

    def new_song_asks():
        m = mark()
        out = typed("ctrl-n", "n", ctrl=True)
        heard = said(m, "Save the changes to New song")
        press("esc")
        wait_active(MAIN, timeout=15)
        time.sleep(1)
        where = look("focus", "sona-studio")
        assert "Electric piano" in where, f"After Escape the song should be as it was: {where}"
        return f"{out}; Linda: {heard[:120]}; Escape left the song as it was"

    check("Control+N asks about the changes first, Escape goes back to the song", new_song_asks)
    key_check("Control+Delete removes the other track", "ctrl-delete", "Delete",
              ["Deleted the track Electric piano"], ctrl=True)
    key_check("Control+N starts a new song", "ctrl-n", "n", ["A new, empty song"], ctrl=True)

    check("Control+O asks which song to open", asks("ctrl-o", "o", "^Open a song$", ""))

    def messages():
        text = look("text", "sona-studio", "Messages")
        for words in ("Copied Basic beat", "Loop on, the whole song, bars 1 to 2", "Drum kit muted",
                      "Click on", "Recorded loops keep their own key", "Deleted the track Drum kit",
                      "A new, empty song"):
            assert words in text, f"Messages does not hold {words!r}: {text[-600:]}"
        return f"{len(text.splitlines())} lines; the last: {text.splitlines()[-1]}"

    check("Messages holds what the keys did", messages)

    def quit_studio():
        to_main()
        out = typed("ctrl-q", "q", ctrl=True, linda=())
        machine.wait_until_fails(f"kill -0 $(cat {STUDIO_PID})", timeout=secs(30))
        return out + "; Sona Studio closed"

    check("Control+Q closes Sona Studio", quit_studio)
    if not gone(STUDIO_PID):
        ended(STUDIO_PID)
    machine.copy_from_machine(STUDIO_LOG)
    machine.copy_from_machine(STUDIO_LOG + ".errors")

# ----- the same keys on Sona Studio as it was before -----

LETTERS = [("l", "l", False), ("shift-l", "L", True), ("m", "m", False), ("s", "s", False),
           ("c", "c", False), ("t", "t", False), ("w", "w", False), ("k", "k", False), ("i", "i", False),
           ("n", "n", False), ("q", "q", False), ("a", "a", False), ("b", "b", False)]

if part("before"):
    LABEL[0] = "before the fix (keys that arrived)"
    STREAK[0] = 0
    studio_start("sona-test-studio-before")

    def came(key, name, shift=False, wait=3.0):
        """Types the key. The line Sona Studio wrote for it, or None if it
        never got there."""
        ms = size(STUDIO_LOG)
        machine.send_key(key, log=False)
        got = arrived(ms, name, False, shift, wait)
        time.sleep(0.4)
        return got

    def lost(key, name, shift=False):
        return came(key, name, shift) is None

    check("Before the fix: Tab still goes to Loops", lambda: typed("tab", "Tab", linda=("Loops",)))

    def before_loops():
        where = look("focus", "sona-studio")
        assert re.search(r"^list item \| Basic beat.* \| list box \| Loops", where), \
            f"Before the fix the keyboard should be on a list item in a list box: {where}"
        m = mark()
        assert lost("i", "i"), ("I reached Sona Studio although Loops is a list box: Linda no longer "
                                "takes letters typed in a list box, so this test proves nothing now")
        return f"{where}; I was typed and never arrived; Linda got: {linda_keys(m) or 'no key'}"

    check("Before the fix: I in Loops is lost (Linda takes it)", before_loops)
    check("Before the fix: Control+C, Tab and Control+V still arrive", lambda: " // ".join([
        typed("ctrl-c", "c", ["Copied Basic beat"], ctrl=True),
        typed("tab", "Tab", linda=("Song",)),
        typed("ctrl-v", "v", ["Pasted Basic beat on Drum kit, a new track"], ctrl=True),
        typed("ctrl-v", "v", ["Pasted Basic beat on Drum kit, after Basic beat"], ctrl=True)]))

    def before_song():
        where = look("focus", "sona-studio")
        assert re.search(r"^list item \| Drum kit.* \| list box \| Song", where), \
            f"Before the fix the keyboard should be on a list item in a list box: {where}"
        m, ms = mark(), size(STUDIO_LOG)
        came = [key for key, name, shift in LETTERS if not lost(key, name, shift)]
        _, words = studio_since(ms)
        got = linda_keys(m)
        assert not came, (f"These letters reached Sona Studio although Song is a list box: {came}. Linda no "
                          "longer takes letters typed in a list box, so this test proves nothing now")
        assert not words, f"Sona Studio said something though no letter reached it: {words}"
        return (f"{where}; {len(LETTERS)} letters typed ({' '.join(k for k, _, _ in LETTERS)}), none "
                f"arrived, Sona Studio said nothing; Linda got: {got}")

    check("Before the fix: every letter in Song is lost (L, Shift+L, M, S, C, T, W, K, I, N, Q, A, B)", before_song)

    def before_others():
        # Not letters, but keys that type a character: told, not judged.
        tried = [("bracket_left", "bracketleft"), ("bracket_right", "bracketright"), ("minus", "minus"),
                 ("equal", "equal"), ("spc", "space")]
        got = [(key, came(key, name)) for key, name in tried]
        if dict(got)["spc"] is not None:
            press("spc")                # (Space arrived and plays the song: stopped again)
        NOTES.append("Before the fix, of the other keys that type a character, these were lost in Song: "
                     + (", ".join(k for k, g in got if g is None) or "none") + "; these arrived: "
                     + (", ".join(f"{k} (in {g['lag']} ms)" for k, g in got if g is not None) or "none") + ".")
        return NOTES[-1]

    check("Before the fix: the brackets, minus, plus and Space in Song (told, not judged)", before_others)
    check("Before the fix: keys with Control still arrive in Song",
          lambda: typed("ctrl-up", "Up", ["Drum kit: 1 decibel louder"], ctrl=True))
    ended(STUDIO_PID)
    machine.execute(f"cp {STUDIO_LOG} {WORK}/studio-before.log")
    machine.copy_from_machine(f"{WORK}/studio-before.log")
    LABEL[0] = "with Linda writing its log"

# ----- Virtual Cables -----

CABLES_PID = WORK + "/cables.pid"
CABLES = "^Virtual Cables"


def cables_focus(wanted, tries=40):
    """Tab until the keyboard is in the list with that name. Returns where
    it is, or "" if the list was never reached (it is empty)."""
    for _ in range(tries):
        where = look("focus", "virtual-cables")
        if where.endswith("| " + wanted):
            return where
        press("tab", pause=0.3)
    return ""


def listening():
    return ok("systemctl --user is-active --quiet virtual-cable-listen@cable1.service")


if part("cables"):
    STREAK[0] = 0
    started("virtual-cables", WORK + "/cables.log", CABLES_PID)
    wait_active(CABLES, timeout=60)
    time.sleep(3)

    def add_cable():
        m = mark()
        press("ctrl-n")
        wait_active("^Add Cable$", timeout=15)
        press("ret")
        wait_active(CABLES, timeout=30)
        heard = said(m, "Added Virtual Cable", timeout=40)
        time.sleep(2)
        where = look("focus", "virtual-cables")
        assert re.search(r"^list item \| Virtual Cable.* \| list \| Cables", where), \
            f"The keyboard should be on the new cable, a list item in a list: {where}"
        return f"{where}; Linda: {heard[-100:]}"

    check("Virtual Cables: Control+N and Enter add a cable, in the machine's own sound system", add_cable)

    def cable_key(key, words, state=None):
        def fn():
            m = mark()
            press(key)
            heard = said(m, words, timeout=40)
            time.sleep(1)
            if state is not None:
                assert listening() == state, f"After {key} the cable is {'not ' if state else ''}listened to"
            text = look("text", "virtual-cables", "Messages")
            assert words in text, f"Messages does not hold {words!r}: {text[-300:]}"
            return f"Linda: {heard[-120:]}"
        return fn

    check("Virtual Cables: L on a cable listens to it", cable_key("l", "Listening to Virtual Cable.", True))
    check("Virtual Cables: L again stops listening",
          cable_key("l", "Stopped listening to Virtual Cable.", False))
    check("Virtual Cables: H leaves the microphones out when listening",
          cable_key("h", "now plays only what programs play"))
    check("Virtual Cables: H again puts them back", cable_key("h", "now plays microphones"))

    def cable_s():
        m = mark()
        press("s")
        heard = said(m, "First say where to send Virtual Cable", timeout=30)
        time.sleep(1.5)
        now = active()
        press("esc")
        wait_active(CABLES, timeout=20)
        return f"window {now!r}, closed with Escape; Linda: {heard[-120:]}"

    check("Virtual Cables: S on a cable asks where to send it (Icecast)", cable_s)

    def device_m():
        where = cables_focus("Devices")
        if not where:
            NOTES.append("Virtual Cables: the Devices list could not be reached with Tab (no microphone "
                         "in the machine?), so M on a device was not tried.")
            return NOTES[-1]
        assert " | list | Devices" in where, f"Devices should be a plain list: {where}"
        m = mark()
        press("m")
        heard = said(m, "Virtual Cable", timeout=20)
        press("esc")
        time.sleep(1)
        return f"{where}; M opened the device's menu; Linda: {heard[-120:]}"

    check("Virtual Cables: M on a device opens its menu", device_m)
    ended(CABLES_PID)

    # As it was before: the cable made above is still there.
    started("sona-test-cables-before", WORK + "/cables-before.log", CABLES_PID)
    wait_active(CABLES, timeout=60)
    time.sleep(4)

    def cables_before():
        where = look("focus", "virtual-cables")
        assert re.search(r"^list item \| Virtual Cable.* \| list box \| Cables", where), \
            f"Before the fix the keyboard should be on the cable, a list item in a list box: {where}"
        m = mark()
        press("l")
        time.sleep(4)
        text = look("text", "virtual-cables", "Messages")
        assert "Listening" not in text and not listening(), \
            ("L reached Virtual Cables although Cables is a list box: Linda no longer takes letters "
             "typed in a list box, so this test proves nothing now")
        press("h")
        time.sleep(3)
        text = look("text", "virtual-cables", "Messages")
        assert "now plays" not in text, "H reached Virtual Cables although Cables is a list box"
        return f"{where}; L and H were typed and did nothing; Linda got: {linda_keys(m) or 'no key'}"

    check("Virtual Cables before the fix: L and H on a cable are lost", cables_before)
    ended(CABLES_PID)

# ----- Sona Manager -----

MANAGER_PID = WORK + "/manager.pid"
MANAGER = "^Sona Manager"


def manager_search(command):
    """Opens Sona Manager at Find New Software, searches for "keystest"
    (the stand-in for nix answers with two made-up programs) and leaves
    the keyboard on the first result. Returns where the keyboard is."""
    machine.succeed(f"rm -f {NIX_LOG}")
    started(f"env SONA_TEST_NIX_LOG={NIX_LOG} {command} gui --tab find", WORK + "/manager.log", MANAGER_PID)
    wait_active(MANAGER, timeout=90)
    time.sleep(4)
    for _ in range(30):
        where = look("focus", ".sona-wrapped")
        if "Search for new software" in where.split(" | ")[1:2]:
            break
        press("tab", pause=0.3)
    else:
        raise AssertionError(f"The search box was not reached with Tab; the keyboard is on: {where}")
    m = mark()
    type_words("keystest")
    press("ret")
    said(m, "Found 2 programs", timeout=60)
    time.sleep(2)
    return look("focus", ".sona-wrapped")


def nix_asked():
    return machine.succeed(f"cat {NIX_LOG} 2>/dev/null || true")


if part("manager"):
    STREAK[0] = 0

    def manager_t():
        where = manager_search("sona")
        assert re.search(r"^list item \| keystest-first.* \| list \| Search results", where), \
            f"The keyboard should be on the first result, a list item in a list: {where}"
        m = mark()
        press("t")
        heard = said(m, "Getting keystest-first ready to try", "Couldn't get keystest-first ready to try",
                     timeout=60)
        asked = nix_asked()
        assert re.search(r"^nix build .*nixpkgs#keystest-first$", asked, re.M), \
            f"T did not ask for the program to be fetched: {asked}"
        assert not re.search(r"^nix (shell|run|profile)", asked, re.M), f"Something was started: {asked}"
        return (f"{where}; T asked the stand-in for nix to fetch keystest-first, which it refused; nothing "
                f"was fetched or started; Linda: {heard[-170:]}")

    check("Sona Manager: T on a program in Search results tries it (a stand-in for nix: nothing is fetched)",
          manager_t)
    ended(MANAGER_PID)

    def manager_before():
        where = manager_search("sona-test-manager-before")
        assert re.search(r"^list item \| keystest-first.* \| list box \| Search results", where), \
            f"Before the fix the keyboard should be on a list item in a list box: {where}"
        m = mark()
        press("t")
        time.sleep(5)
        asked = nix_asked()
        assert "nix build" not in asked and "ready to try" not in spoken(m), \
            ("T reached Sona Manager although Search results is a list box: Linda no longer takes letters "
             "typed in a list box, so this test proves nothing now")
        return f"{where}; T was typed and did nothing; Linda got: {linda_keys(m) or 'no key'}"

    check("Sona Manager before the fix: T in Search results is lost", manager_before)
    ended(MANAGER_PID)

# ===================================================================

machine.copy_from_machine(LOG)
print("\n\n===== Keys with the screen reader running: results =====", flush=True)
failed = [r for r in RESULTS if not r[1]]
for name, passed, detail in RESULTS:
    print(f"{'PASS' if passed else 'FAIL'}: {name}", flush=True)
    if not passed or detail:
        print(f"      {detail[:700]}", flush=True)
for note in NOTES:
    print(f"NOTE: {note}", flush=True)
print("\nHow long a key takes, from going down in the machine to Sona Studio having it:", flush=True)
for label, lags in LAGS.items():
    if lags:
        print(f"  {label}: {lag_words(lags)}", flush=True)
print("From QEMU being asked to press the key to Sona Studio having it (two clocks, so only roughly):",
      flush=True)
for label, (least, most) in HOST.items():
    print(f"  {label}: {host_words(least, most)}", flush=True)
print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed.", flush=True)
assert not failed, f"{len(failed)} key checks failed: " + "; ".join(n for n, _, _ in failed)
