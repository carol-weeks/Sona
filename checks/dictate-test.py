# checks/dictate-test.py: tests the part of dictation that writes down
# while the person is still talking, and decides about the graphics card
# (dictate-worker.py, used by dictate.nix).
#
#     python3 checks/dictate-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only:
# Whisper, the microphone and the graphics card are all stand-ins, so it
# runs anywhere in a few seconds. Nothing outside a scratch folder is read
# or written.
#
# Why it matters: dictation is used all day by people who cannot see what
# was typed. A piece cut in the middle of a word, a piece lost or written
# twice, or a graphics card that fails and takes the text with it would
# all be heard only later, if at all.

import array
import atexit
import importlib.machinery
import importlib.util
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else os.path.join(os.path.dirname(__file__), ".."))
WORKER = os.path.join(ROOT, "dictate-worker.py")
TMP = tempfile.mkdtemp(prefix="sona-dictate-test-")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
sys.dont_write_bytecode = True

loader = importlib.machinery.SourceFileLoader("dictate_worker", WORKER)
spec = importlib.util.spec_from_loader("dictate_worker", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

count = 0
failures = []


def check(name, got, want):
    global count
    count += 1
    if got != want:
        failures.append(f"{name}: got {got!r}, wanted {want!r}")


def script(name, text):
    path = os.path.join(TMP, name)
    with open(path, "w") as f:
        f.write("#!" + sys.executable + "\n" + text)
    os.chmod(path, 0o755)
    return path


# A stand-in for whisper-cli. It "hears" each loud stretch of the file as
# one word saying where it started in the whole recording (each stretch is
# a tone whose pitch gives its number), and notes what it was asked.
WHISPER = r'''
import array, os, sys, time
args = sys.argv[1:]
wav = args[args.index("-f") + 1]
log = os.environ["FAKE_LOG"]
mode = os.environ.get("FAKE_MODE", "")
with open(wav, "rb") as f:
    data = f.read()
a = array.array("h"); a.frombytes(data[44:])
with open(log, "a") as f:
    f.write("%s %d %s\n" % (os.path.basename(sys.argv[0]), len(a),
            "prompt" if "--prompt" in args else "-"))
if mode == "fail":
    print("ggml_vulkan: device lost", file=sys.stderr); sys.exit(1)
if mode == "slow":
    time.sleep(float(os.environ.get("FAKE_SLOW", "3")))
words, i, n = [], 0, len(a)
while i < n:
    if abs(a[i]) > 2000:
        j = i
        while j < n and any(abs(x) > 2000 for x in a[j:j + 80]):
            j += 80
        seg = a[i:j]
        # count zero crossings: the pitch says which word it was
        z = sum(1 for k in range(1, len(seg)) if (seg[k - 1] < 0) != (seg[k] < 0))
        words.append("w%d" % round(z / (2 * len(seg) / 16000) / 100))
        i = j
    else:
        i += 1
if "-np" not in args:
    print(os.environ.get("FAKE_LOG_LINES", ""), file=sys.stderr)
print(" " + " ".join(words) + (" [BLANK_AUDIO]" if not words else ""))
'''
cpu = script("whisper-cpu", WHISPER)
gpu = script("whisper-gpu", WHISPER)


def tone(word, seconds):
    f = word * 100
    return [int(8000 * math.sin(2 * math.pi * f * i / 16000)) for i in range(int(seconds * 16000))]


def quiet(seconds):
    # a little noise, like a real room
    return [((i * 7919) % 61) - 30 for i in range(int(seconds * 16000))]


def speech(plan):
    """plan: list of ("w", word, seconds) and ("q", seconds)."""
    out = []
    for p in plan:
        out += tone(p[1], p[2]) if p[0] == "w" else quiet(p[1])
    return array.array("h", out)


# The stand-in for pw-record: a program whose name is pw-record (that is
# what dictation looks for), writing the sound five times faster than real
# time.
RECORDER = r'''
import sys, time, signal
src, out = sys.argv[1], sys.argv[2]
data = open(src, "rb").read()
stop = []
signal.signal(signal.SIGINT, lambda *_: stop.append(1))
with open(out, "wb") as f:
    f.write(data[:44]); f.flush()
    pos = 44
    while pos < len(data) and not stop:
        f.write(data[pos:pos + 8000]); f.flush(); pos += 8000
        time.sleep(0.05)
    while not stop:
        time.sleep(0.05)
'''
rec_py = os.path.join(TMP, "recorder.py")
with open(rec_py, "w") as f:
    f.write(RECORDER)
os.symlink(sys.executable, os.path.join(TMP, "pw-record"))


def dictate(name, samples, choice=None, env=None, gpu_binary=None, early=None):
    """One dictation; returns (text, whisper log lines)."""
    run = os.path.join(TMP, name)
    os.makedirs(run)
    src = os.path.join(run, "source.wav")
    with open(src, "wb") as f:
        f.write(m.wav_bytes(samples))
    log = os.path.join(run, "log")
    open(log, "w").close()
    choice = choice or os.path.join(run, "graphics")
    e = dict(os.environ, FAKE_LOG=log, **(env or {}))
    wav = os.path.join(run, "speech.wav")
    rec = subprocess.Popen([os.path.join(TMP, "pw-record"), rec_py, src, wav])
    w = subprocess.Popen([sys.executable, WORKER, "listen", "--cpu", cpu,
                          "--gpu", gpu_binary or gpu, "--model", "m.bin",
                          "--dir", run, "--choice", choice, "--wav", wav,
                          "--run", run, "--rec", str(rec.pid), "--threads", "2"], env=e)
    # wait until all of it is "recorded", plus the time to write it down
    seconds = len(samples) / 16000
    time.sleep(early if early is not None else seconds / 5 + 3)
    rec.send_signal(2)
    rec.wait()
    open(os.path.join(run, "finish"), "w").close()
    w.wait(timeout=60)
    text = open(os.path.join(run, "text")).read() if os.path.exists(os.path.join(run, "text")) else None
    return text, open(log).read().split("\n")[:-1]


def choice_file(name, binary=gpu, **values):
    path = os.path.join(TMP, "choice-" + name)
    m.write_choice(path, dict({"key": m.graphics_key(binary)}, **values))
    return path


# ----- Cut in pauses only, nothing lost, nothing twice -----
plan = [("w", 3, 2.5), ("q", 0.3), ("w", 4, 2.5), ("q", 1.0),     # pause 1 s
        ("w", 5, 3.0), ("q", 0.25), ("w", 6, 2.0), ("q", 0.9),     # pause 0.9 s
        ("w", 7, 3.0), ("q", 0.2)]
text, log = dictate("pauses", speech(plan))
check("every word once, in order", text, "w3 w4 w5 w6 w7")
check("written down in three parts (two real pauses, short ones ignored)", len(log), 3)
check("every sample written down exactly once",
      sum(int(x.split()[1]) for x in log), len(speech(plan)))
check("later parts are given the text before them",
      [x.split()[2] for x in log], ["-", "prompt", "prompt"])
check("the processor, when nothing is known about the card",
      {x.split()[0] for x in log}, {"whisper-cpu"})

# ----- A short dictation is written down in one go, as always -----
text, log = dictate("short", speech([("w", 3, 1.5), ("q", 0.8), ("w", 4, 1.5)]))
check("short: both words", text, "w3 w4")
check("short: one run over the whole recording", len(log), 1)

# ----- Quiet at the end is not written down again -----
plan = [("w", 3, 5), ("q", 1.0), ("w", 4, 5), ("q", 3.0)]
text, log = dictate("quiet end", speech(plan))
check("quiet end: the words", text, "w3 w4")
check("quiet end: no run over the silence", len(log), 2)

# ----- The graphics card, when it has shown it works -----
CARD_LOG = ("ggml_vulkan: 0 = Intel(R) Arc(tm) Graphics (MTL) (Intel open-source Mesa driver)\n"
            "whisper_backend_init_gpu: using Vulkan0 backend")
plan = [("w", 3, 5), ("q", 1.0), ("w", 4, 5)]
c = choice_file("card", use="gpu", big="no")
text, log = dictate("card", speech(plan), choice=c, env={"FAKE_LOG_LINES": CARD_LOG})
check("card: the words", text, "w3 w4")
check("card: used for every part", {x.split()[0] for x in log}, {"whisper-gpu"})
check("card: still trusted", m.read_choice(c).get("use"), "gpu")

# ----- Whisper quietly used the processor instead (the card has gone) -----
c = choice_file("card gone", use="gpu", big="no")
text, log = dictate("card gone", speech(plan), choice=c)
check("card gone: the words", text, "w3 w4")
check("card gone: remembered", m.read_choice(c).get("use"), "cpu")

# ----- The card fails: the processor takes over, and it is remembered -----
broken = script("whisper-gpu-broken", "import sys\nsys.exit(1)\n")
c = choice_file("card fails", binary=broken, use="gpu", big="no")
text, log = dictate("card fails", speech(plan), choice=c, gpu_binary=broken)
check("card fails: still the words", text, "w3 w4")
check("card fails: remembered", m.read_choice(c).get("use"), "cpu")

# ----- A card from before a driver change is tried again, not trusted -----
c = os.path.join(TMP, "choice-old driver")
m.write_choice(c, {"key": "something else", "use": "gpu"})
text, log = dictate("old driver", speech(plan), choice=c)
check("old driver: processor until tried again", {x.split()[0] for x in log}, {"whisper-cpu"})

# ----- Stopping while a part is still being written down (slow computer) -----
plan = [("w", 3, 5), ("q", 1.0), ("w", 4, 3)]
text, log = dictate("slow", speech(plan), env={"FAKE_MODE": "slow", "FAKE_SLOW": "4"}, early=2.5)
check("slow: the words", text, "w3 w4")
check("slow: the unfinished part is done together with the rest",
      int(log[-1].split()[1]), len(speech(plan)))

# ----- The probe -----
probe_wav = os.path.join(TMP, "probe.wav")
with open(probe_wav, "wb") as f:
    f.write(m.wav_bytes(speech([("w", 3, 1), ("q", 0.3), ("w", 4, 1)])))
real_card = ("ggml_vulkan: 0 = AMD Radeon RX 7600 (RADV NAVI33) | uma: 0\n"
             "whisper_backend_init_gpu: using Vulkan0 backend\n"
             "whisper_print_timings:   encode time =    40.00 ms")
software = ("ggml_vulkan: 0 = llvmpipe (LLVM 21.1.8, 256 bits) (llvmpipe) | uma: 0\n"
            "ggml_vulkan: Warning: Device type is CPU. This is probably not the device you want.\n"
            "whisper_backend_init_gpu: using Vulkan0 backend")


def probe(name, gpu_log, gpu_mode="", has_device=True, expect="w3,w4"):
    # The processor takes half a second over the test sentence; a card
    # that is "slow" takes two.
    c = os.path.join(TMP, "probe-" + name)
    log = os.path.join(TMP, "probe-log-" + name)
    g = script("probe-gpu-" + name, "import os\nos.environ['FAKE_MODE'] = %r\n" % gpu_mode
               + "os.environ['FAKE_SLOW'] = '2'\n"
               + "os.environ['FAKE_LOG_LINES'] = %r\n" % gpu_log + WHISPER)
    m.has_graphics_device = lambda: has_device
    os.environ.update(FAKE_LOG=log, FAKE_MODE="slow", FAKE_SLOW="0.5")
    args = type("A", (), dict(cpu=cpu, gpu=g, model="m.bin", choice=c, threads=2,
                              wav=probe_wav, expect=expect))
    m.probe(args)
    return m.read_choice(c)


got = probe("real card", real_card)
check("probe: a real card that works is used", got.get("use"), "gpu")
check("probe: and is fast enough for the bigger model", got.get("big"), "maybe")
check("probe: software stand-in refused", probe("software", software).get("use"), "cpu")
check("probe: a card that gets the words wrong is refused",
      probe("wrong", real_card, expect="w3,w9").get("use"), "cpu")
check("probe: a card that fails is refused", probe("fails", real_card, gpu_mode="fail").get("use"), "cpu")
check("probe: a card slower than the processor is refused",
      probe("slow", real_card, gpu_mode="slow").get("use"), "cpu")
check("probe: no graphics device, nothing is run",
      probe("none", real_card, has_device=False).get("why"), "no graphics device")
c = os.path.join(TMP, "probe-real card")
before = os.path.getmtime(c)
time.sleep(0.05)
probe("real card", software)
check("probe: an answer is kept until something changes", os.path.getmtime(c), before)

os.environ.pop("FAKE_MODE")

# ----- Joining pieces cut at pauses: punctuation and capitals -----
for before, after, want in [
    ("I went to the store", "and bought milk.", "I went to the store and bought milk."),
    ("I went home", "Because it rained.", "I went home because it rained."),
    ("I bought apples,", "And pears.", "I bought apples, and pears."),
    ("the server.", "and then it worked.", "the server and then it worked."),
    ("the old Asus.", "And the Lenovo Yoga.", "the old Asus and the Lenovo Yoga."),
    ("works on 12 laptops so far.", "Including the old one.",
     "works on 12 laptops so far, including the old one."),
    ("I stayed home.", "Because it rained.", "I stayed home because it rained."),
    ("However...", "The Mac still has problems.", "However, the Mac still has problems."),
    ("the old Asus...", "Kevin has one.", "the old Asus. Kevin has one."),
    ("Can you come?", "yes I can.", "Can you come? Yes I can."),
    ("Thanks a lot.", "But it was late.", "Thanks a lot. But it was late."),
    ("Thanks a lot.", "Kevin agrees.", "Thanks a lot. Kevin agrees."),
    ("I went home", "Kevin was there.", "I went home Kevin was there."),
    ("He said", "I would come.", "He said I would come."),
    ("I met Mr.", "smith today.", "I met Mr. smith today."),
    ("I met Dr.", "And then left.", "I met Dr. And then left."),
    ("at 10.30.", "Then home.", "at 10.30. Then home."),
    ("I went to the store", "to the store and bought milk.", "I went to the store and bought milk."),
    ("very very", "very good.", "very very very good."),
    ("Hello there.  ", "  \"Quoted\" words.", 'Hello there. "Quoted" words.'),
    ("", "First piece.", "First piece."),
    ("Last piece.", "", "Last piece."),
]:
    check(f"join {before!r} + {after!r}", m.join(before, after), want)
w = m.Writer(None)
w.text = ["Can you send me the report", "By Friday?", "i need it for the meeting at 10:30.",
          "And Kevin wants to read it first."]
check("pieces joined into one text",
      w.joined(), "Can you send me the report by Friday? I need it for the meeting at 10:30 "
      "and Kevin wants to read it first.")

# ----- Clean-up of Whisper's notes -----
check("clean", m.clean(" [BLANK_AUDIO] Hello (wind blowing)  there\n"), "Hello there")

print(f"dictate-test: {count} checks, {len(failures)} failed")
for f in failures:
    print("  " + f)
sys.exit(1 if failures else 0)
