#!/usr/bin/env python3
"""checks/studio-touch-test.py: Sona Studio's Touch pads (drum pads, the
XY pad, the notes pad: sona-studio/sonastudio/touchpads.py) and the Touch
effects they play (sona-studio/engine/touchfx.h), with no window.

    python3 checks/studio-touch-test.py SONA
    python3 checks/studio-touch-test.py --engine STUDIO SURGE

SONA is the Sona folder; STUDIO the built sona-studio package, SURGE
its Surge XT (the sounds of the held note and the tune). The model
part checks the pads (a drum kit's sixteen, Sona Studio's own kit
playing its nearest drum, notes of the song's scale), where pad 1 is and
which key plays which pad, how loud a pad struck high or low is, the XY
pad's effects, their resting points, the words said for the point, the
arrow keys, and adding the Touch effects to a track or the whole song as
one thing to undo. The engine part renders the Touch effects: at rest
they leave the sound alone sample for sample; the filter closed takes
the highs away; the gate cuts a held note in time; the echo is heard
after a single hit; the beat repeat plays one beat over and over; and a
recorded XY move written as automation is heard changing.
"""

import math
import os
import struct
import sys
import tempfile
import wave

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def same(got, want, what):
    check(got == want, f"{what}: {got!r}" + ("" if got == want else f" (wanted {want!r})"))


def model(root):
    sys.path.insert(0, root)
    scratch = tempfile.mkdtemp(prefix="studio-touch-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    from sonastudio import automation as A, scales, sounds, touchpads as T, words
    from sonastudio import song as S
    words.set_mode("producer")

    song = S.Song()
    song.new_track("drums")
    pads = T.pads_for(song, song.tracks[0])
    same(len(pads), 16, "a drum track has 16 pads")
    same([p for p, _w in pads[:4]], [36, 38, 42, 46], "  the first four: kick, snare, closed and open hi-hat")
    same(pads[0][1], "kick", "  pad 1 is the kick")
    same(len({p for p, _w in pads}), 16 - 5, "  Sona Studio's own kit plays its nearest drum for the five it has not")
    check("cowbell" in pads[14][1] and "rim click" in pads[14][1],
          f"  and says so: {pads[14][1]!r}")
    song.tracks[0]["instrument"] = {"kind": "plugin", "plugin": "LV2:avl", "name": "Red Zeppelin"}
    pads = T.pads_for(song, song.tracks[0])
    same((pads[14], len({p for p, _w in pads})), ((56, "cowbell"), 16), "  a General MIDI kit: sixteen drums")

    song = S.Song()
    song.root, song.mode = 2, "minor"
    song.new_track("pluck")
    pads = T.pads_for(song, song.tracks[0])
    same([p for p, _w in pads[:8]], [50, 52, 53, 55, 57, 58, 60, 62],
         "an instrument's pads: D natural minor from D 3, upwards")
    same(pads[2][1], "F 3", "  each named as a note")
    scales.choose(song, "minor pentatonic")
    same([p for p, _w in T.notes_pad(song)[:6]], [62, 65, 67, 69, 72, 74],
         "the notes pad follows the scale chosen (D minor pentatonic from D 4)")
    same(len(T.notes_pad(song)), 16, "  two rows of 8")
    same([p - q for (p, _a), (q, _b) in zip(T.notes_pad(song)[8:], T.notes_pad(song)[:8])], [12] * 8,
         "  the upper row an octave above the lower")
    song.root, song.mode = 10, "major"
    song.scale = None
    same(T.notes_pad(song)[3][1], "E flat 5", "  a key with flats says flats")

    same(T.grid_place(0), (0, 3), "pad 1 is at the bottom left")
    same(T.grid_place(15), (3, 0), "pad 16 at the top right")
    same([T.pad_at(*T.grid_place(k)) for k in range(16)], list(range(16)), "  and back, every pad")
    same([T.key_pad(k, T.DRUM_KEYS) for k in ("z", "v", "q", "4", "p")], [0, 3, 8, 15, None],
         "Z pad 1, V pad 4, Q pad 9, 4 pad 16, P none")
    same(T.pad_words(0, "kick"), "Pad 1, kick", "  a pad's name")
    same([T.key_pad(k, T.NOTE_KEYS) for k in ("a", "k", "q", "i")], [0, 7, 8, 15],
         "the notes pad: A to K the lower row, Q to I the upper")

    same((T.velocity_at(0.0), T.velocity_at(1.0), T.velocity_at(0.5)), (127, 36, 82),
         "higher in a pad is louder: top, bottom, middle")
    same((T.velocity_at(0.9, pressure=1.0), T.velocity_at(0.0, pressure=0.0)), (127, 127),
         "  pressure counts instead when the touchscreen gives it")
    same((T.velocity_at(-3), T.velocity_at(7)), (127, 36), "  never out of range")

    same([e[0] for e in T.EFFECTS], ["filter", "echo", "repeat", "gate"], "the XY pad's effects")
    xa, ya, rest = T.effect_axes("filter")
    same((xa["param"], ya["param"], rest), ("cutoff", "resonance", (1.0, 0.0)),
         "  the filter sweep: X the cutoff, Y the resonance, resting wide open")
    for eid in ("echo", "repeat", "gate"):
        _x, _y, r = T.effect_axes(eid)
        check(r[1] == 0.0, f"  {eid} rests at nothing (Y at the bottom)")
    same(T.values_words(xa, ya, 0.6, 0.3), "cutoff 60 percent, resonance 30 percent", "what Slash says")
    ex, ey, _r = T.effect_axes("echo")
    same(T.values_words(ex, ey, 0.67, 0.5), "echo time an eighth note, echo 50 percent", "  for the echo")
    rx, ry, _r = T.effect_axes("repeat")
    same(T.axis_words(rx, 1.0), "repeat length a thirty-second note", "  the repeat's shortest")
    same(T.values_words({"name": "Cutoff"}, {"name": "Volume"}, 0.25, 1.0), "Cutoff 25 percent, Volume 100 percent",
         "  settings chosen by hand")
    same(T.key_move(0.5, 0.5, "Right"), (0.52, 0.5), "Right moves the point a little across")
    same(T.key_move(0.5, 0.5, "Up", ctrl=True), (0.5, 0.6), "  Control+Up much further up")
    same(T.key_move(0.5, 0.5, "Left", shift=True), (0.495, 0.5), "  Shift+Left a very little")
    same(T.key_move(1.0, 0.0, "Down"), (1.0, 0.0), "  never past the edge")
    same(T.point_from(50, 0, 100, 100), (0.5, 1.0), "the top middle of the square: X half, Y all the way")

    song = S.Song()
    song.new_track("pluck")
    e, said = T.ensure_touchfx(song, 0)
    check(e is not None and e["type"] == "touchfx" and "Touch effects added to" in said, f"Touch effects added to a track: {said!r}")
    e2, said2 = T.ensure_touchfx(song, 0)
    same((e2 is e, said2), (True, ""), "  only once")
    g, said = T.ensure_touchfx(song, None)
    check(g is not None and g in song.effects and "the whole song" in said, f"  and to the whole song: {said!r}")
    song.undo()
    same(T.find_touchfx(song, None), None, "  undone as one thing")
    check("touchfx" in dict(sounds.BUILTIN_EFFECTS), "the Touch effects are among the effects to add")

    # A move of the XY pad while automation records, as the window writes it.
    song = S.Song()
    song.new_track("pluck")
    e, _s = T.ensure_touchfx(song, 0)
    r = A.Recorder("latch")
    r.armed = True
    r.start(0.0)
    wanted = {"what": "param", "effect": e["uid"], "param": "cutoff", "name": "Filter", "owner": "Touch effects"}
    for k, v in enumerate((1.0, 0.8, 0.5, 0.2)):
        r.touch(song, song.tracks[0], wanted, 4.0 + k, v, float(k) * 0.1)
    said = r.stop(song, 12.0)
    lane = A.find(song, song.tracks[0], wanted)
    check("Recorded automation" in said and lane is not None and len(lane["points"]) >= 3,
          f"an XY move recorded becomes points of the Touch effects' filter: {said!r}")


# ----- the engine -----

def read_pcm(path):
    with wave.open(path, "rb") as w:
        rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(n)
    full = 32768.0 if width == 2 else 8388608.0
    if width == 2:
        s = struct.unpack(f"<{len(data) // 2}h", data)
    else:
        s = [int.from_bytes(data[i:i + 3], "little", signed=True) for i in range(0, len(data), 3)]
    s = [x / full for x in s]
    return (s, s, rate) if ch == 1 else (s[0::2], s[1::2], rate)


def rms(x, a, b, rate):
    part = x[int(a * rate):int(b * rate)]
    return math.sqrt(sum(v * v for v in part) / len(part)) if part else 0.0


def highs(x, a, b, rate):
    """How much there is of the highs: the level of the sound's steps from
    one sample to the next."""
    part = x[int(a * rate):int(b * rate)]
    d = [part[i + 1] - part[i] for i in range(len(part) - 1)]
    return math.sqrt(sum(v * v for v in d) / len(d)) if d else 0.0


def db(v):
    return 20 * math.log10(max(v, 1e-9))


def corr(x, a, b, rate, by):
    """How alike the sound is with itself 'by' seconds later (1: the same)."""
    i0, i1, k = int(a * rate), int(b * rate), int(by * rate)
    p = x[i0:i1]
    q = x[i0 + k:i1 + k]
    n = min(len(p), len(q))
    p, q = p[:n], q[:n]
    sp, sq = math.sqrt(sum(v * v for v in p)), math.sqrt(sum(v * v for v in q))
    if sp == 0 or sq == 0:
        return 0.0
    return sum(u * v for u, v in zip(p, q)) / (sp * sq)


def engine(studio, surge):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import automation as A, parts, touchpads as T
    from sonastudio import song as S
    from sonastudio.engine import Engine
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="studio-touch-engine-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
           "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
           "XDG_DATA_HOME": os.path.join(scratch, "data"), "SONA_STUDIO_AUDIO": "null",
           "SONA_STUDIO_PLUGIN_PATH": surge}
    log = open(os.path.join(scratch, "engine.log"), "w")
    eng = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log)
    check(eng.ready.wait(60) and not eng.gone, "the engine starts")

    def render(song, name, start=0, end=8, tail=0.0):
        """From beat start to beat end (at 120 beats a minute, 8 beats are 4 seconds)."""
        r = eng.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), master_db=song.master_db(),
                     effects=song.engine_effects(), automation=song.engine_automation(),
                     tracks=song.engine_tracks(drums, patches), meter=song.meter.engine())
        if not r.get("ok"):
            check(False, f"the song is taken: {r.get('error')}")
            return None
        path = os.path.join(scratch, name)
        r = eng.call("render", timeout=300, path=path, start=start, end=end, tail=tail)
        check(bool(r.get("ok")), f"  {name} rendered" + ("" if r.get("ok") else f": {r.get('error')}"))
        return read_pcm(path) if r.get("ok") else None

    def drum_part(hits, bars=1):
        return parts.make("Hits", "drums", [{"pitch": p, "beat": b, "length": 0.25, "velocity": 110} for b, p in hits],
                          bars)

    def lane(param):
        return {"what": "param", "effect": None, "param": param, "name": param, "owner": "Touch effects"}

    # 1. At rest: the sound as it was, sample for sample (a track and the whole song).
    song = S.Song()
    song.tempo = 120
    song.new_track("drums")
    song.tracks[0]["items"].append({"start": 0.0, "loop": drum_part([(b * 0.5, (36, 42, 38, 42)[b % 4])
                                                                     for b in range(16)], 2)})
    dry = render(song, "dry.wav")
    T.ensure_touchfx(song, 0)
    T.ensure_touchfx(song, None)
    rest = render(song, "rest.wav")
    if dry and rest:
        diff = max(abs(a - b) for a, b in zip(dry[0] + dry[1], rest[0] + rest[1]))
        check(diff == 0.0 and len(dry[0]) == len(rest[0]),
              f"at rest the Touch effects leave the sound alone, sample for sample (largest difference {diff})")
    ps = eng.call("params", track=song.tracks[0]["id"], effect=song.tracks[0]["effects"][0]["uid"])
    same([p.get("id") for p in ps.get("params", [])],
         ["cutoff", "resonance", "echo", "echotime", "repeat", "repeatlength", "gate", "gaterate"],
         "the Touch effects' settings, as the XY pad asks for them")
    same([p.get("text") for p in ps.get("params", [])][:4], ["100 percent", "0 percent", "0 percent", "an eighth note"],
         "  their words at rest")

    # 2. The filter closed: the hi-hats lose their highs.
    uid = song.tracks[0]["effects"][0]["uid"]

    def lane_of(param):
        w = lane(param)
        w["effect"] = uid
        return w
    A.add_point(song, song.tracks[0], lane_of("cutoff"), 0, 0.15, "jump")
    closed = render(song, "closed.wav")
    if dry and closed:
        a, b = highs(dry[0], 0, 4, dry[2]), highs(closed[0], 0, 4, closed[2])
        check(db(b) < db(a) - 20, f"the filter closed takes the highs away: {db(a):.0f} dB, closed {db(b):.0f} dB")
    A.add_point(song, song.tracks[0], lane_of("resonance"), 0, 0.9, "jump")
    ringing = render(song, "ringing.wav")
    if closed and ringing:
        a, b = rms(closed[0], 0, 4, closed[2]), rms(ringing[0], 0, 4, ringing[2])
        check(b > a * 1.5 and max(abs(v) for v in ringing[0]) < 1.0,
              f"  with resonance it rings louder at its edge, and does not blow up: {db(a):.0f} dB, then {db(b):.0f} dB")
    song.tracks[0]["automation"] = []

    # 3. The gate on a held note, eighth notes at 120: on 125 ms, off 125 ms.
    pad = S.Song()
    pad.tempo = 120
    pad.new_track("warm-pad")
    pad.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Held", "warm-pad", [
        {"pitch": 60, "beat": 0.0, "length": 8.0, "velocity": 100}], 2)})
    e, _w = T.ensure_touchfx(pad, 0)
    w = {"what": "param", "effect": e["uid"], "param": "gate", "name": "Gate", "owner": "Touch effects"}
    A.add_point(pad, pad.tracks[0], w, 0, 1.0, "jump")
    A.add_point(pad, pad.tracks[0], {"what": "param", "effect": e["uid"], "param": "gaterate", "name": "Gate speed",
                                     "owner": "Touch effects"}, 0, 1 / 3, "jump")
    gated = render(pad, "gate.wav")
    if gated:
        L, _R, rate = gated
        on = sum(rms(L, 0.5 + k * 0.25 + 0.02, 0.5 + k * 0.25 + 0.1, rate) for k in range(6))
        off = sum(rms(L, 0.5 + k * 0.25 + 0.145, 0.5 + k * 0.25 + 0.23, rate) for k in range(6))
        check(on > 0.001 and db(off) < db(on) - 30,
              f"the gate cuts a held note in time, eighth notes: {db(on / 6):.0f} dB on, {db(off / 6):.0f} dB off")

    # 4. The echo after a single kick: an eighth note later it comes again.
    one = S.Song()
    one.tempo = 120
    one.new_track("drums")
    one.tracks[0]["items"].append({"start": 0.0, "loop": drum_part([(0.0, 38)])})
    plain = render(one, "one.wav")
    e, _w = T.ensure_touchfx(one, 0)
    A.add_point(one, one.tracks[0], {"what": "param", "effect": e["uid"], "param": "echo", "name": "Echo",
                                     "owner": "Touch effects"}, 0, 0.8, "jump")
    echoed = render(one, "echo.wav")
    if plain and echoed:
        rate = plain[2]
        a, b = rms(plain[0], 0.25, 0.32, rate), rms(echoed[0], 0.25, 0.32, rate)
        c = rms(echoed[0], 0.5, 0.57, rate)
        check(db(b) > db(a) + 12 and c > 0.0005,
              f"the echo: the snare again an eighth note later ({db(a):.0f} dB without, {db(b):.0f} dB with), "
              f"and again ({db(c):.0f} dB)")

    # 5. The beat repeat: from beat 2, the beat that comes then over and over.
    mel = S.Song()
    mel.tempo = 120
    mel.new_track("pluck")
    mel.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Tune", "pluck", [
        {"pitch": p, "beat": k * 0.5, "length": 0.4, "velocity": 100}
        for k, p in enumerate((60, 64, 67, 72, 71, 67, 65, 62, 60, 59, 57, 55, 53, 52, 50, 48))], 2)})
    tune = render(mel, "tune.wav")
    e, _w = T.ensure_touchfx(mel, 0)
    rw = {"what": "param", "effect": e["uid"], "param": "repeat", "name": "Beat repeat", "owner": "Touch effects"}
    A.add_point(mel, mel.tracks[0], rw, 0, 0.0, "jump")
    A.add_point(mel, mel.tracks[0], rw, 2, 1.0, "jump")
    A.add_point(mel, mel.tracks[0], {"what": "param", "effect": e["uid"], "param": "repeatlength",
                                     "name": "Repeat length", "owner": "Touch effects"}, 0, 0.0, "jump")
    rep = render(mel, "repeat.wav")
    if tune and rep:
        rate = rep[2]
        a = corr(tune[0], 1.55, 1.95, rate, 0.5)
        b = corr(rep[0], 1.55, 1.95, rate, 0.5)
        c = corr(rep[0], 1.55, 1.95, rate, 1.0)
        check(b > 0.95 and c > 0.95 and a < 0.8,
              f"the beat repeat plays one beat over and over: beat after beat alike {b:.2f} and {c:.2f} "
              f"(the tune itself {a:.2f})")
        # (Surge XT's pluck is not the same twice, sample for sample: by how alike.)
        d = corr(rep[0], 0.0, 0.45, rate, 0.5)
        check(d < 0.8, f"  before it is turned up, the tune goes on as it was (a beat and the next alike {d:.2f})")

    # 6. An XY move written as automation, played back: the filter closing over the second bar.
    song = S.Song()
    song.tempo = 120
    song.new_track("drums")
    song.tracks[0]["items"].append({"start": 0.0, "loop": drum_part([(b * 0.25, 42) for b in range(16)], 1)})
    song.tracks[0]["items"].append({"start": 4.0, "loop": drum_part([(b * 0.25, 42) for b in range(16)], 1)})
    e, _w = T.ensure_touchfx(song, None)
    rec = A.Recorder("latch")
    rec.armed = True
    rec.start(0.0)
    want = {"what": "param", "effect": e["uid"], "param": "cutoff", "name": "Filter", "owner": "Touch effects"}
    for k in range(9):
        rec.touch(song, None, want, 4.0 + k * 0.5, 1.0 - k * 0.1, k * 0.05)
    rec.stop(song, 8.0)
    moved = render(song, "moved.wav")
    if moved:
        L, _R, rate = moved
        a, b = highs(L, 0.2, 1.8, rate), highs(L, 3.6, 3.95, rate)
        check(db(b) < db(a) - 15, f"an XY move recorded is heard: the hi-hats open in bar 1 ({db(a):.0f} dB of highs), "
                                  f"closed at the end of bar 2 ({db(b):.0f} dB)")
    eng.close(timeout=5)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--engine"] and len(args) == 3:
        engine(args[1], args[2])
    elif len(args) == 1:
        model(os.path.join(args[0], "sona-studio"))
    else:
        print(__doc__)
        return 2
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
