#!/usr/bin/env python3
"""checks/studio-test.py: Sona Studio's sound engine, with a real instrument.

    python3 checks/studio-test.py ENGINE SURGE [--no-play]

ENGINE is the sona-studio-engine program, SURGE the Surge XT package (the
folder that has lib/vst3 in it). The engine is started with no window and
no sound card, and is told to:

  - find its instruments (Surge XT must be among them, as VST3),
  - load Surge XT and list its settings, and change one,
  - step to the next preset, if it has any,
  - make a pattern and render 4 bars at 120 beats a minute to a WAV file,
    which must last 8 seconds and must not be silent,
  - render the same at 90 beats a minute: 10.67 seconds,
  - play the loop for real through the stand-in sound device (a device
    that runs in real time and throws the sound away), which must hear
    sound and move the play position. --no-play leaves this out.

Nothing is played out loud. flake.nix runs it as the "studio" check.
"""

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


class Engine:
    def __init__(self, program, env):
        self.proc = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, env=env, bufsize=1)
        self.next_id = 0
        self.errors = []
        threading.Thread(target=self.drain, daemon=True).start()
        first = self.line(60)
        check(first.get("event") == "ready", "the engine starts and says it is ready")

    def drain(self):
        for line in self.proc.stderr:
            self.errors.append(line.rstrip())

    def line(self, timeout):
        result = {}

        def read():
            text = self.proc.stdout.readline()
            if text:
                result.update(json.loads(text))
        t = threading.Thread(target=read, daemon=True)
        t.start()
        t.join(timeout)
        if t.is_alive():
            raise SystemExit("the engine did not answer in time")
        return result

    def __call__(self, cmd, timeout=120, **args):
        self.next_id += 1
        args.update(id=self.next_id, cmd=cmd)
        self.proc.stdin.write(json.dumps(args) + "\n")
        self.proc.stdin.flush()
        while True:
            answer = self.line(timeout)
            if not answer:
                raise SystemExit(f"the engine stopped while doing {cmd}")
            if answer.get("id") == self.next_id:
                return answer

    def close(self):
        try:
            self("quit", timeout=20)
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except (SystemExit, OSError, subprocess.TimeoutExpired):
            self.proc.kill()
            self.proc.wait()
        return self.proc.returncode


def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(frames)
    if width != 2:
        raise SystemExit(f"expected 16-bit samples, got {width * 8}")
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    peak = max((abs(s) for s in samples), default=0) / 32768.0
    rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples))) / 32768.0
    # How loud each half second is, so a file that is loud only at the
    # start (one note and then nothing) is caught.
    step = rate // 2 * channels
    parts = [max((abs(s) for s in samples[i:i + step]), default=0) / 32768.0
             for i in range(0, len(samples), step)]
    return {"rate": rate, "channels": channels, "seconds": frames / rate,
            "peak": peak, "rms": rms, "parts": parts}


PATTERN = [{"pitch": 48 + (i % 4) * 3, "beat": i * 0.5, "length": 0.4, "velocity": 110} for i in range(8)]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        print(__doc__)
        return 2
    program, surge = args
    play = "--no-play" not in sys.argv

    scratch = tempfile.mkdtemp(prefix="studio-test-")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
        "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "XDG_RUNTIME_DIR": scratch,
        "SONA_STUDIO_PLUGIN_PATH": surge,
        "SONA_STUDIO_AUDIO": "null",
        "TMPDIR": scratch,
    }
    # No display, no session bus, no sound server: the engine must not
    # need any of them.
    started = time.monotonic()
    engine = Engine(program, env)

    hello = engine("hello")
    check(hello.get("ok") and "Tracktion" in hello.get("engine", ""), f"hello: {hello.get('engine')}, JUCE {hello.get('juce')}")

    t0 = time.monotonic()
    found = engine("scan", timeout=300)
    names = [(d["name"], d["format"]) for d in found.get("instruments", [])]
    check(("Surge XT", "VST3") in names, f"Surge XT is found as VST3 ({time.monotonic() - t0:.1f} s): {names}")
    surge_ids = [d["id"] for d in found.get("instruments", []) if d["name"] == "Surge XT" and d["format"] == "VST3"]
    if not surge_ids:
        engine.close()
        return finish()

    again = engine("instruments")
    check(len(again.get("instruments", [])) == len(names), "the list is kept after the scan")

    t0 = time.monotonic()
    loaded = engine("load", plugin=surge_ids[0])
    check(loaded.get("ok"), f"Surge XT loads ({time.monotonic() - t0:.1f} s): {loaded.get('params')} settings, "
                            f"{loaded.get('presets')} presets, preset {loaded.get('preset')!r}"
                            + ("" if loaded.get("ok") else f" ERROR {loaded.get('error')}"))
    if not loaded.get("ok"):
        engine.close()
        return finish()

    params = engine("params").get("params", [])
    check(len(params) > 10 and all(p.get("name") for p in params), f"{len(params)} settings, each with a name")
    print("     the first settings: " + "; ".join(f"{p['name']} = {p['value']}" for p in params[:6]))
    smooth = next((p for p in params if p["steps"] == 0 and 0.05 < p["normalised"] < 0.95), None)
    if smooth:
        moved = engine("param_step", index=smooth["index"], steps=1).get("param", {})
        check(moved.get("normalised", 0) > smooth["normalised"] and moved.get("value") != smooth["value"],
              f"one step up: {smooth['name']} {smooth['value']} -> {moved.get('value')}")
        back = engine("param_step", index=smooth["index"], steps=-1).get("param", {})
        check(back.get("normalised", 1) < moved.get("normalised", 0),
              f"one step down: {back.get('value')}")
    stepped = next((p for p in params if 2 <= p["steps"] <= 20), None)
    if stepped:
        moved = engine("param_step", index=stepped["index"], steps=1).get("param", {})
        check(moved.get("value") != stepped["value"] or stepped["normalised"] >= 1,
              f"a setting with {stepped['steps']} choices moves one choice: {stepped['name']} {stepped['value']} -> {moved.get('value')}")
        engine("param_set", index=stepped["index"], value=stepped["normalised"])

    if loaded.get("presets", 0) > 1:
        nxt = engine("preset", step=1)
        check(nxt.get("ok") and nxt.get("name"), f"next preset: {nxt.get('name')!r}, {nxt.get('index')} of {nxt.get('count')}")
        prev = engine("preset", step=-1)
        check(prev.get("ok"), f"previous preset: {prev.get('name')!r}")
    else:
        none = engine("preset", step=1)
        check(not none.get("ok"), f"no presets is said plainly: {none.get('error')}")

    check(engine("tempo", bpm=120).get("bpm") == 120, "tempo 120")
    pat = engine("pattern", bars=1, fill=4, notes=PATTERN)
    check(pat.get("ok") and pat.get("notes") == 32 and pat.get("bars") == 4, f"a one-bar pattern fills 4 bars: {pat}")

    for bpm, seconds in ((120, 8.0), (90, 4 * 4 * 60 / 90)):
        engine("tempo", bpm=bpm)
        path = os.path.join(scratch, f"loop-{bpm}.wav")
        r = engine("render", path=path, bars=4, timeout=300)
        check(r.get("ok") and os.path.exists(path), f"render at {bpm}: {r.get('render_seconds', 0):.2f} s to render"
                                                    + ("" if r.get("ok") else f" ERROR {r.get('error')}"))
        if not os.path.exists(path):
            continue
        w = read_wav(path)
        check(abs(w["seconds"] - seconds) < 0.01, f"  it lasts {w['seconds']:.3f} s (4 bars at {bpm}: {seconds:.3f} s)")
        check(w["rate"] == 44100 and w["channels"] == 2, f"  44100 Hz stereo ({w['rate']} Hz, {w['channels']} channels)")
        check(w["peak"] > 0.05 and w["rms"] > 0.01, f"  not silent: peak {w['peak']:.3f}, RMS {w['rms']:.4f}")
        quiet = [i for i, p in enumerate(w["parts"]) if p < 0.01]
        check(not quiet, f"  sound all the way through (quiet half seconds: {quiet})")
        if bpm == 120:
            keep = os.environ.get("STUDIO_TEST_KEEP")
            if keep:
                os.makedirs(keep, exist_ok=True)
                os.replace(path, os.path.join(keep, "surge-4-bars-120.wav"))

    if play:
        engine("tempo", bpm=120)
        engine("state")  # clears the loudest level heard so far
        before = engine("play")
        check(before.get("playing"), "play: the loop plays")
        time.sleep(3)
        during = engine("state")
        check(during.get("playing") and during.get("seconds", 0) > 1.0,
              f"  the play position moves: {during.get('seconds', 0):.2f} s, bar {during.get('bar')}")
        check(during.get("null_peak", 0) > 0.05, f"  the stand-in sound device hears it: peak {during.get('null_peak', 0):.3f}")
        time.sleep(6)
        later = engine("state")
        check(later.get("playing") and later.get("seconds", 99) < during.get("seconds", 0),
              f"  it loops: after 9 s of playing the position is {later.get('seconds', 0):.2f} s of 8")
        stopped = engine("stop")
        check(not stopped.get("playing"), "stop")
        time.sleep(0.5)
        engine("state")
        time.sleep(1)
        silent = engine("state")
        check(silent.get("null_peak", 1) < 0.001, f"  silent after stop: peak {silent.get('null_peak', 0):.4f}")

    code = engine.close()
    check(code == 0, f"the engine quits cleanly (exit {code})")
    if failures:
        print("engine's own messages:\n  " + "\n  ".join(engine.errors[-40:]))
    print(f"took {time.monotonic() - started:.1f} s")
    return finish()


def finish():
    print(f"{len(failures)} failure(s)" if failures else "all passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
