#!/usr/bin/env python3
# dictate-worker.py: the part of sona-dictate (dictate.nix) that writes
# down what was said, while it is still being said.
#
#   dictate-worker.py listen   writes down a recording while it is made
#   dictate-worker.py probe    finds out once whether the graphics card
#                              helps, and remembers it
#   dictate-worker.py big      fetches and tries the bigger speech model,
#                              for a fast graphics card
#
# Writing down while listening: whenever the person pauses, the part
# before the pause is written down, while they go on talking. When they
# stop, only the part since the last pause is left to do, so the text is
# there almost at once, however long they talked. Parts are only ever cut
# in a pause (never in a word), and each part is given the text before it,
# so Whisper keeps the sentence going as it would for the whole recording.
# The whole text is typed at the end, in one go, as before.
#
# The graphics card: Whisper can run on any graphics card through Vulkan
# (NVIDIA, AMD and Intel alike). Whether it really helps is tried once, in
# the background while the person talks: a short known sentence is written
# down on the graphics card and on the processor, and the card is used
# only if it got the words right and was faster. Software stand-ins
# (llvmpipe, lavapipe) never count. The answer is kept in
# ~/.cache/sona-dictate/graphics, and tried again only when the graphics
# driver, the card or Sona's Whisper changes. If the card ever fails while
# writing down, that part is done again on the processor at once, and the
# card is not used again until something changes.
#
# Only the Python standard library is used.

import argparse
import array
import fcntl
import hashlib
import os
import re
import subprocess
import sys
import time

FRAME = 480            # 30 ms of sound at 16000 a second
RATE = 16000
PAUSE_FRAMES = 20      # a pause is 0.6 seconds of quiet
MIN_PART = 4.0         # seconds: shorter parts lose Whisper too much context
LONG_PART = 25.0       # seconds: cut at the quietest moment if no pause comes
GRACE = 5.0            # seconds to wait for "finish" once the recording ends
BIG_MODEL = "large-v3-turbo-q5_0"
BIG_MIN_SIZE = 500_000_000
# The bigger model is only worth trying on a card that writes the short
# test sentence down this fast with the small model (milliseconds of
# Whisper's own "encode time"). The bigger model does about five times the
# work, so this keeps it well under a second.
BIG_ENCODE_MS = 60.0


def log(msg):
    """To the error output; and to a file, for finding out what happened,
    if SONA_DICTATE_DEBUG names one."""
    print("sona-dictate: " + msg, file=sys.stderr, flush=True)
    path = os.environ.get("SONA_DICTATE_DEBUG", "")
    if path.startswith("/"):
        try:
            with open(path, "a") as f:
                f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
        except OSError:
            pass


# ----- Whisper ---------------------------------------------------------

def clean(text):
    """The same clean-up dictate.nix does: no [BLANK_AUDIO], no (noise)."""
    text = text.replace("\n", " ")
    text = re.sub(r"\[[^]]*\]", "", text)
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"  +", " ", text)
    return text.strip()


def wav_bytes(samples):
    data = samples.tobytes()
    if sys.byteorder != "little":
        a = array.array("h", samples)
        a.byteswap()
        data = a.tobytes()
    n = len(data)
    head = (b"RIFF" + (36 + n).to_bytes(4, "little") + b"WAVEfmt "
            + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
            + (1).to_bytes(2, "little") + RATE.to_bytes(4, "little")
            + (RATE * 2).to_bytes(4, "little") + (2).to_bytes(2, "little")
            + (16).to_bytes(2, "little") + b"data" + n.to_bytes(4, "little"))
    return head + data


def run_whisper(binary, model, wav, threads, prompt="", timeout=None,
                quiet=True, abort=None, gentle=False):
    """Runs whisper-cli. Returns (ok, text, stderr, seconds); ok is None
    if abort(seconds so far) said to give up on it."""
    cmd = [binary, "-m", model, "-f", wav, "-nt", "-t", str(threads)]
    if quiet:
        cmd.append("-np")
    if prompt:
        cmd += ["--prompt", prompt]
    if gentle:
        # While the person is still talking: the screen reader and the
        # rest of the desktop go first.
        cmd = ["nice", "-n", "10"] + cmd
    start = time.monotonic()
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        return False, "", str(e), time.monotonic() - start
    while True:
        try:
            out, err = p.communicate(timeout=0.05)
            break
        except subprocess.TimeoutExpired:
            gone = timeout is not None and time.monotonic() - start > timeout
            if gone or (abort is not None and abort(time.monotonic() - start)):
                p.kill()
                p.communicate()
                return (False if gone else None), "", "timed out", time.monotonic() - start
    took = time.monotonic() - start
    out = out.decode("utf-8", "replace")
    err = err.decode("utf-8", "replace")
    return p.returncode == 0, out, err, took


# ----- Joining the pieces ---------------------------------------------

# Words that do not start with a capital letter in the middle of a
# sentence. Only these are ever made small at a join, so names (Kevin,
# Tuesday, Asus) keep their capital whatever happens. "I" is not here.
SMALL_WORDS = set("""
a an the and but or nor so yet for of to in on at by with from into onto
about as than then that which who whom whose what when where while if
because since until unless though although after before also too it its
is are was were be been being has have had do does did will would can
could shall should may might must not no this these those there here
we you he she they me him her us them my your his our their one some
any all each every more most just only even still very really maybe
including like please thanks thank
""".split())

# Words ending in a full stop that is not the end of a sentence.
ABBREVIATIONS = re.compile(
    r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|vs|etc|approx|no|e\.g|i\.e|a\.m|p\.m)\.|\b[A-Z]\.)$")


# Words that hardly ever begin a real sentence. After a full stop at a
# join they mean the pause came in the middle of the sentence: the stop
# becomes what goes before such a word.
GOES_ON = {"and": "", "or": "", "nor": "", "including": ",", "which": ",",
           "because": "", "than": ""}


def join(before, after):
    """Joins the text written down so far and the next piece, which was
    cut at a pause. Whisper sometimes ends a piece as if the sentence had
    ended, or starts one as if a new sentence began; only the two sides of
    the join are looked at, and only small, safe changes are made."""
    before, after = before.rstrip(), after.strip()
    if not before:
        return after
    if not after:
        return before
    # Whisper now and then repeats the end of its prompt: three or more
    # words the same on both sides are written only once.
    b_words, a_words = before.split(), after.split()
    for k in range(min(len(b_words), len(a_words), 8), 2, -1):
        norm = [re.sub(r"\W", "", w).lower() for w in b_words[-k:]]
        if norm == [re.sub(r"\W", "", w).lower() for w in a_words[:k]]:
            after = " ".join(a_words[k:])
            if not after:
                return before
            break
    m = re.match(r"([\"'(]*)([A-Za-z][\w']*)(.*)", after, re.S)
    first = m.group(2) if m else ""
    small = first.lower() in SMALL_WORDS and first != "I"

    def lower_first(text):
        return m.group(1) + first[0].lower() + first[1:] + m.group(3)

    def upper_first(text):
        return m.group(1) + first[0].upper() + first[1:] + m.group(3)

    if before.endswith("...") or before.endswith("\u2026"):
        # Whisper's sign for a sentence that was cut off: it goes on.
        before = before.rstrip(".\u2026").rstrip()
        if first and (first[0].islower() or small):
            before += ","
            after = lower_first(after)
        else:
            before += "."
    elif before.endswith("."):
        # A full stop, but the next piece goes on in small letters: the
        # sentence was not over.
        if first and first[0].islower() and not ABBREVIATIONS.search(before):
            before = before[:-1]
        elif first.lower() in GOES_ON and not ABBREVIATIONS.search(before) \
                and not before.endswith(".."):
            before = before[:-1] + GOES_ON[first.lower()]
            after = lower_first(after)
    elif before.endswith(("?", "!")):
        if first and first[0].islower():
            after = upper_first(after)
    elif first and first[0].isupper() and small:
        # No full stop before it (a comma, or nothing): the sentence goes
        # on, so "And", "The", "But" ... are not capitalized.
        after = lower_first(after)
    return before + " " + after


# ----- What the graphics card can do -------------------------------------

def read_first(path):
    try:
        with open(path, errors="replace") as f:
            return f.readline().strip()
    except OSError:
        return ""


def graphics_key(gpu_binary):
    """Changes when anything that decides the answer changes."""
    parts = [gpu_binary, os.path.realpath("/run/opengl-driver"),
             os.uname().release, read_first("/proc/driver/nvidia/version")]
    try:
        cards = sorted(os.listdir("/sys/class/drm"))
    except OSError:
        cards = []
    for c in cards:
        if re.fullmatch(r"card[0-9]+", c):
            d = "/sys/class/drm/%s/device" % c
            parts.append("%s:%s:%s" % (c, read_first(d + "/vendor"),
                                       read_first(d + "/device")))
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:32]


def read_choice(path):
    choice = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, v = line.rstrip("\n").partition("=")
                choice[k] = v
    except OSError:
        pass
    return choice


def write_choice(path, choice):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        for k, v in choice.items():
            f.write("%s=%s\n" % (k, v))
    os.replace(tmp, path)


def has_graphics_device():
    if os.path.exists("/dev/nvidia0"):
        return True
    try:
        return any(n.startswith("renderD") for n in os.listdir("/dev/dri"))
    except OSError:
        return False


SOFTWARE = re.compile(r"llvmpipe|lavapipe|swiftshader|softpipe", re.I)


def gpu_used(err):
    """The card Whisper's log says it used, or None if it used none (or
    only a software stand-in)."""
    if not re.search(r"using Vulkan\d+ backend", err):
        return None
    if "Device type is CPU" in err:
        return None
    m = re.search(r"ggml_vulkan: 0 = ([^|\n]*)", err)
    name = (m.group(1).strip() if m else "a Vulkan device")
    if SOFTWARE.search(name):
        return None
    return name


def timing(err, what):
    m = re.search(r"%s time =\s*([0-9.]+) ms" % what, err)
    return float(m.group(1)) if m else None


def right_words(text, words):
    t = text.lower()
    return all(w in t for w in words)


def probe(a):
    key = graphics_key(a.gpu)
    old = read_choice(a.choice)
    if old.get("key") == key:
        return 0
    os.makedirs(os.path.dirname(a.choice), exist_ok=True)
    lock = open(a.choice + ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0       # another one is already finding out
    choice = {"key": key, "use": "cpu", "big": "no"}
    words = a.expect.split(",")
    if not has_graphics_device():
        choice["why"] = "no graphics device"
        write_choice(a.choice, choice)
        return 0
    # The first run on a card also prepares the card's programs, which
    # can take some seconds once; it is not timed.
    ok, out, err, _ = run_whisper(a.gpu, a.model, a.wav, a.threads,
                                  timeout=180, quiet=False)
    card = gpu_used(err) if ok else None
    if not ok or not card or not right_words(out, words):
        choice["why"] = ("no usable graphics card" if ok and not card else
                         "graphics card failed or got the words wrong")
        write_choice(a.choice, choice)
        return 0
    ok, out, err, gpu_s = run_whisper(a.gpu, a.model, a.wav, a.threads,
                                      timeout=60, quiet=False)
    if not ok or not right_words(out, words):
        choice["why"] = "graphics card failed or got the words wrong"
        write_choice(a.choice, choice)
        return 0
    encode = timing(err, "encode")
    ok_c, _, _, cpu_s = run_whisper(a.cpu, a.model, a.wav, a.threads)
    choice["card"] = card
    choice["gpu-seconds"] = "%.2f" % gpu_s
    choice["cpu-seconds"] = "%.2f" % cpu_s if ok_c else "failed"
    if ok_c and gpu_s >= cpu_s:
        choice["why"] = "the processor is faster"
    else:
        choice["use"] = "gpu"
        choice["why"] = "the graphics card is faster"
        if encode is not None and encode <= BIG_ENCODE_MS:
            choice["big"] = "maybe"
    write_choice(a.choice, choice)
    log("graphics: %s (%s)" % (choice["use"], choice["why"]))
    return 0


def big(a):
    """Fetches the bigger model once, and keeps it only if the card runs
    it right, and faster than the processor runs the small one."""
    choice = read_choice(a.choice)
    if choice.get("use") != "gpu" or choice.get("big") != "maybe":
        return 0
    lock = open(a.choice + ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    target = os.path.join(a.dir, "ggml-%s.bin" % BIG_MODEL)
    if not (os.path.exists(target) and os.path.getsize(target) >= BIG_MIN_SIZE):
        tmp = os.path.join(a.dir, ".download-big")
        subprocess.run(["rm", "-rf", tmp])
        os.makedirs(tmp)
        try:
            subprocess.run(["notify-send", "Dictation",
                            "This computer's graphics card can use a more accurate "
                            "speech model. It is being downloaded in the background "
                            "(about 550 MB), once. Dictation works as usual meanwhile."],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            r = subprocess.run([a.download, BIG_MODEL, "."], cwd=tmp,
                               stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=3600)
            got = os.path.join(tmp, "ggml-%s.bin" % BIG_MODEL)
            if r.returncode != 0 or os.path.getsize(got) < BIG_MIN_SIZE:
                raise OSError("cut off")
            os.replace(got, target)
        except (OSError, subprocess.TimeoutExpired):
            # No internet now: try again another time.
            subprocess.run(["rm", "-rf", tmp])
            return 0
        subprocess.run(["rm", "-rf", tmp])
    words = a.expect.split(",")
    # The first run prepares the card; then the better of two is timed,
    # so that a busy moment does not decide it.
    run_whisper(a.gpu, target, a.wav, a.threads, timeout=300)
    ok, out, _, s = run_whisper(a.gpu, target, a.wav, a.threads, timeout=120)
    ok2, out2, _, s2 = run_whisper(a.gpu, target, a.wav, a.threads, timeout=120)
    ok = ok and ok2 and right_words(out, words) and right_words(out2, words)
    s = min(s, s2)
    try:
        cpu_s = float(choice.get("cpu-seconds", ""))
    except ValueError:
        cpu_s = 0.0
    choice = read_choice(a.choice)
    # Kept if the card writes the test sentence down in under a second and
    # a half, or faster than the processor does with the small model:
    # either way the last piece is ready quicker than dictation ever was.
    if ok and s < max(cpu_s, 1.5):
        choice["big"] = "yes"
        choice["big-seconds"] = "%.2f" % s
    else:
        choice["big"] = "no"
        try:
            os.remove(target)
        except OSError:
            pass
    write_choice(a.choice, choice)
    return 0


# ----- Writing down while listening --------------------------------------

def alive(pid):
    try:
        with open("/proc/%d/comm" % pid) as f:
            return f.read().strip() == "pw-record"
    except (OSError, ValueError):
        return False


class Recording:
    """Reads the sound pw-record has written so far."""

    def __init__(self, path):
        self.path = path
        self.offset = None
        self.samples = array.array("h")
        self.spare = b""

    def find_data(self, f):
        head = f.read(4096)
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            return None
        pos = 12
        while pos + 8 <= len(head):
            cid = head[pos:pos + 4]
            size = int.from_bytes(head[pos + 4:pos + 8], "little")
            if cid == b"data":
                return pos + 8
            pos += 8 + size + (size & 1)
        return None

    def read(self):
        try:
            with open(self.path, "rb") as f:
                if self.offset is None:
                    self.offset = self.find_data(f)
                    if self.offset is None:
                        return
                f.seek(self.offset)
                data = self.spare + f.read()
        except OSError:
            return
        self.offset += len(data) - len(self.spare)
        whole = len(data) - (len(data) & 1)
        self.spare = data[whole:]
        a = array.array("h")
        a.frombytes(data[:whole])
        if sys.byteorder != "little":
            a.byteswap()
        self.samples.extend(a)


def frame_levels(samples, start, levels):
    """Adds the loudness of every whole 30 ms frame not yet measured."""
    n = len(samples) // FRAME
    for i in range(start, n):
        part = samples[i * FRAME:(i + 1) * FRAME]
        levels.append((sum(x * x for x in part) / FRAME) ** 0.5)
    return n


def quiet_level(levels):
    """How loud a frame may be and still count as a pause: well above the
    room's own noise, and always far below the voice (a tenth of it), so
    that a recording that is nearly all talking is never taken for one
    long pause."""
    s = sorted(levels)
    floor = s[len(s) // 20]
    loud = s[(len(s) * 9) // 10]
    return max(min(floor * 4, loud * 0.1), 30.0)


def find_cut(levels, first, last, quiet):
    """The frame to cut at: the middle of the latest pause between frames
    first and last, or None."""
    run_end = None
    best = None
    i = last - 1
    while i >= first:
        if levels[i] < quiet:
            if run_end is None:
                run_end = i
            if run_end - i + 1 >= PAUSE_FRAMES:
                # Walk to the start of this quiet stretch.
                j = i
                while j > first and levels[j - 1] < quiet:
                    j -= 1
                best = (j + run_end) // 2
                break
        else:
            run_end = None
        i -= 1
    return best


def quietest(levels, first, last):
    best, at = None, None
    for i in range(first, last - 6):
        v = sum(levels[i:i + 7])
        if best is None or v < best:
            best, at = v, i + 3
    return at


class Writer:
    def __init__(self, a):
        self.a = a
        self.text = []
        self.took = []      # how long the parts so far took

    def joined(self):
        text = ""
        for t in self.text:
            text = join(text, t)
        return text

    def give_up(self, finish):
        """When the person stops while a part is being written down: give
        it up (and do it together with the rest) unless it is more than
        half done, judging by the parts before it."""
        def check(elapsed):
            if not os.path.exists(finish):
                return False
            if not self.took:
                return True
            return elapsed < 0.5 * sum(self.took) / len(self.took)
        return check

    def models(self):
        """(binary, model, on the card) to use now."""
        a = self.a
        choice = read_choice(a.choice)
        if a.gpu and choice.get("use") == "gpu" and choice.get("key") == graphics_key(a.gpu):
            m = a.model
            bigm = os.path.join(a.dir, "ggml-%s.bin" % BIG_MODEL)
            if choice.get("big") == "yes" and not a.small_only and os.path.exists(bigm):
                m = bigm
            return a.gpu, m, True
        return a.cpu, a.model, False

    def write(self, samples, final, abort=None):
        """Writes one part down. False if abort() gave up on it, to be
        written down together with the rest instead."""
        a = self.a
        wav = os.path.join(a.run, "part.wav")
        with open(wav, "wb") as f:
            f.write(wav_bytes(samples))
        prompt = self.joined()[-600:]
        binary, model, on_card = self.models()
        seconds = len(samples) / RATE
        began = time.monotonic()
        if on_card:
            ok, out, err, _ = run_whisper(binary, model, wav, a.threads, prompt,
                                          timeout=30 + 2 * seconds, abort=abort,
                                          gentle=not final, quiet=False)
            if ok is None:
                os.remove(wav)
                return False
            if ok and not gpu_used(err):
                # Whisper quietly did it on the processor instead (the card
                # has gone, or its driver did not load): slow with the
                # bigger model, and not what was meant. Counted as a failure.
                ok, err = False, "the graphics card was not used"
            if not ok:
                # The card failed: this part on the processor now, and the
                # card not again until something changes. Taking too long
                # may be a card still preparing itself, so that only
                # counts the second time.
                log("graphics card failed (%s); using the processor"
                    % (err.strip().splitlines() or ["?"])[-1])
                choice = read_choice(a.choice)
                slow = int(choice.get("too-slow", "0") or 0) + 1 if err == "timed out" else 2
                if slow >= 2:
                    choice.update({"use": "cpu", "why": "graphics card failed while writing down"})
                else:
                    choice["too-slow"] = str(slow)
                write_choice(a.choice, choice)
                on_card = False
        if not on_card:
            ok, out, err, _ = run_whisper(a.cpu, a.model, wav, a.threads, prompt,
                                          abort=abort, gentle=not final)
        os.remove(wav)
        if ok is None:
            if os.environ.get("SONA_DICTATE_DEBUG"):
                log("a part of %.1f s given up: the person stopped" % seconds)
            return False
        if os.environ.get("SONA_DICTATE_DEBUG"):
            log("%s part of %.1f s on the %s: %s" % ("last" if final else "a", seconds,
                "graphics card" if on_card else "processor", "ok" if ok else "failed"))
        if not ok:
            raise RuntimeError("whisper failed")
        if not final:
            self.took.append(time.monotonic() - began)
        t = clean(out)
        if t:
            self.text.append(t)
        return True


def listen(a):
    finish = os.path.join(a.run, "finish")
    rec = Recording(a.wav)
    w = Writer(a)
    levels = []
    measured = 0
    cut = 0           # frames before this are written down
    ended_at = None
    seen = False
    began = time.monotonic()
    while True:
        done = os.path.exists(finish)
        rec.read()
        measured = frame_levels(rec.samples, measured, levels)
        if done:
            break
        if os.path.exists(a.wav):
            seen = True
        elif seen or time.monotonic() - began > GRACE:
            return 0                       # stopped some other way
        if time.monotonic() - began > 660:
            return 0
        if not alive(a.rec):
            if ended_at is None:
                ended_at = time.monotonic()
            elif time.monotonic() - ended_at > GRACE:
                return 0
        have = measured - cut
        if have * FRAME / RATE >= MIN_PART + 1 and measured > 50:
            quiet = quiet_level(levels)
            first = cut + int(MIN_PART * RATE / FRAME)
            at = find_cut(levels, first, measured, quiet)
            if at is None and have * FRAME / RATE >= LONG_PART:
                at = quietest(levels, cut + int(15 * RATE / FRAME), measured - 15)
            if at is not None and at > cut:
                # If the person stops while this part has only just begun
                # (a slow computer), it is given up and done together with
                # the rest: one run over the end of the recording is never
                # slower than one over the whole recording, as before.
                if w.write(rec.samples[cut * FRAME:at * FRAME], False,
                           abort=w.give_up(finish)):
                    cut = at
                continue
        time.sleep(0.15)
    # The rest, from the last cut to the end. If parts were already
    # written down and nothing louder than a pause came after, there is
    # nothing left to write down (the person paused before pressing).
    rest = rec.samples[cut * FRAME:]
    if cut == 0:
        w.write(rest, True)
    elif len(rest) >= FRAME * 7:
        quiet = quiet_level(levels)
        if max(levels[cut:measured] or [0.0]) >= quiet:
            w.write(rest, True)
    out = os.path.join(a.run, "text")
    tmp = out + ".part"
    with open(tmp, "w") as f:
        f.write(w.joined())
    os.replace(tmp, out)
    return 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["listen", "probe", "big"])
    p.add_argument("--cpu", required=True, help="whisper-cli for the processor")
    p.add_argument("--gpu", default="", help="whisper-cli built with Vulkan")
    p.add_argument("--model", required=True)
    p.add_argument("--dir", default="", help="where the models are")
    p.add_argument("--choice", required=True, help="the file the answer is kept in")
    p.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    p.add_argument("--wav", required=True)
    p.add_argument("--run", default="")
    p.add_argument("--rec", type=int, default=0, help="pw-record's process number")
    p.add_argument("--expect", default="", help="probe: words that must be heard")
    p.add_argument("--download", default="", help="the model download program")
    p.add_argument("--small-only", action="store_true",
                   help="never the bigger model (~/.config/sona/dictate-model says small)")
    a = p.parse_args()
    if a.mode == "probe":
        return probe(a) if a.gpu else 0
    if a.mode == "big":
        return big(a) if a.gpu else 0
    return listen(a)


if __name__ == "__main__":
    sys.exit(main())
