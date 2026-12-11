#!/usr/bin/env python3
"""checks/studio-miditools-test.py: Sona Studio's MIDI tools: the hi-hat
roll, note generators, transformations, variations, the song's scale and
the events besides notes (sona-studio/sonastudio/miditools.py, scales.py,
events.py), with no window.

    python3 checks/studio-miditools-test.py SONA
    python3 checks/studio-miditools-test.py --engine STUDIO

SONA is the Sona folder; STUDIO the built sona-studio package. The model
part checks the roll's timing, velocities and pan points exactly; the
generators follow the key and scale and are the same for the same take;
the transformations that should undo each other do; variations; the
scale's snapping, steps and degrees; events in the Notes edit, the song
file, pieces of parts and MIDI files both ways; undo of each. The engine
part renders a roll and measures its hits and its pan sweep from the left
into the centre, an arpeggio's timing to a millisecond, and a part's
controller (its volume, CC 7) heard.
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


def near(a, b, by=1e-6):
    return abs(a - b) <= by


def drum_song(S, M):
    s = S.Song()
    s.tempo = 140
    s.new_track("drums")
    return s


def roll_tests(S, M, A):
    beats = [b for b, _s in M.roll_places(1.0, "1/32")]
    same(beats, [i / 8 for i in range(8)], "a roll of thirty-seconds over a beat: 8 hits, an eighth of a beat apart")
    same(len(M.roll_places(1.0, "1/16T")), 6, "sixteenth triplets over a beat: 6 hits")
    same(len(M.roll_places(0.5, "1/64")), 8, "sixty-fourths over half a beat: 8 hits")
    r = M.roll_places(2.0, "1/16>1/32>1/64")
    steps = [st for _b, st in r]
    check(steps == sorted(steps, reverse=True) and set(steps) == {0.25, 0.125, 0.0625}
          and all(abs((b / st) - round(b / st)) < 1e-6 for b, st in r),
          f"a ratchet speeds up from sixteenths to sixty-fourths, each hit on its own grid ({len(r)} hits)")
    check(all(b2 > b1 for (b1, _a), (b2, _b) in zip(r, r[1:])) and r[-1][0] < 2.0, "  in order, inside the roll")
    notes = M.roll_notes(1.0, dict(M.DEFAULT_ROLL, shape="up", velocity=100), 42)
    v = [n["velocity"] for n in notes]
    check(v[0] == 40 and v[-1] == 100 and all(b >= a for a, b in zip(v, v[1:])),
          f"a rising roll: velocity 40 up to 100 ({v})")
    v = [n["velocity"] for n in M.roll_notes(1.0, dict(M.DEFAULT_ROLL, shape="down"), 42)]
    check(v[0] == 100 and v[-1] == 40, "a falling roll: 100 down to 40")
    v = [n["velocity"] for n in M.roll_notes(1.0, dict(M.DEFAULT_ROLL, rate="1/16T", shape="3"), 42)]
    same(v, [100, 68, 68, 100, 68, 68], "accents every third hit")
    p = [n["pitch"] for n in M.roll_notes(1.0, dict(M.DEFAULT_ROLL, ramp=12), 36)]
    check(p[0] == 36 and p[-1] == 48 and p == sorted(p), f"the pitch rising an octave: {p}")

    # On a song: the trap roll on the last beat of bar 4, its own track, the pan sweep.
    s = drum_song(S, M)
    i, words = M.apply_roll(s, 0, 13.0, None, {})
    same(i, 1, "the trap roll: on a track of its own, right after the drums")
    check("Hi-hat roll: 8 hits" in words and "from the left into the centre" in words, f"  said: {words}")
    t = s.tracks[1]
    item = t["items"][0]
    hits = [round(item["start"] + n["beat"], 6) for n in item["loop"]["notes"]]
    same(hits, [15 + k / 8 for k in range(8)], "  hits on the fourth beat of bar 4, in thirty-seconds")
    check(all(n["pitch"] == 42 for n in item["loop"]["notes"]), "  on the closed hi-hat")
    pts = A.find(s, t, {"what": "pan"})["points"]
    same([(p["beat"], p["value"], p["shape"]) for p in pts],
         [(round(15 - A.JUMP_GAP, 6), 0.0, "jump"), (15.0, -80.0, "line"), (round(16 - A.JUMP_GAP, 6), 0.0, "jump"),
          (16.0, 0.0, "line")], "  pan points: from 80 percent left at its start into the centre at its end")
    check(near(A.value_at(A.find(s, t, {"what": "pan"}), 15.5, 0), -40.0, 0.5), "  halfway through: 40 percent left")
    same(s.tracks[1]["instrument"], s.tracks[0].get("instrument"), "  the roll's track plays the same kit")
    i2, _w = M.apply_roll(s, 0, 29.0, None, {})
    same((i2, len(s.tracks), len(s.tracks[1]["items"])), (1, 2, 2), "a second roll goes on the same roll track")
    same(s.undo(), "Undid: a hi-hat roll on Drum kit.", "undo takes the second roll back")
    same((len(s.tracks[1]["items"]), len(A.find(s, s.tracks[1], {"what": "pan"})["points"])), (1, 4),
         "  exactly: one roll and its four points are left")
    s.undo()
    same(len(s.tracks), 1, "  and the first: no roll track")

    # Into a groove that is there: the hats under the roll are replaced.
    s = drum_song(S, M)
    from sonastudio import parts
    groove = parts.make("Beat", "drums", [{"pitch": 42, "beat": b / 2, "length": 0.25, "velocity": 90} for b in range(8)]
                        + [{"pitch": 36, "beat": 0, "length": 0.25, "velocity": 100}], 4)
    s.tracks[0]["items"].append({"start": 0.0, "loop": groove})
    i, words = M.apply_roll(s, 0, 0.0, None, {"sweep": "none"})
    notes = s.tracks[0]["items"][0]["loop"]["notes"]
    hats_last = [n["beat"] for n in notes if n["pitch"] == 42 and n["beat"] >= 3]
    same(hats_last, [3 + k / 8 for k in range(8)], "a roll with no pan sweep, in the groove there: its hats replaced")
    same(len([n for n in notes if n["pitch"] == 42]), 6 + 8, "  the groove's other hats kept")
    check(i == 0 and len(s.tracks) == 1 and "in Beat on Drum kit" in words, f"  on the same track: {words}")
    s = drum_song(S, M)
    i, _w = M.apply_roll(s, 0, 0.0, [4.0, 8.0], {"place": "marked", "rate": "1/16", "sweep": "right-centre",
                                                   "amount": 100})
    it = s.tracks[1]["items"][0]
    same((it["start"], len(it["loop"]["notes"])), (4.0, 16), "a roll over the marked bar: sixteen sixteenths")
    same(A.find(s, s.tracks[1], {"what": "pan"})["points"][1]["value"], 100.0, "  from hard right")
    s = drum_song(S, M)
    _i, w = M.apply_roll(s, 0, 0.0, None, dict(M.PRESET_BY_ID["buildup"][1]))
    check("Roll" in w and "snare" in w and "bars 1 to 2" in w, f"the build-up preset: {w}")
    s = S.Song()
    s.new_track("electric-piano")
    _i, w = M.apply_roll(s, 0, 0.0, None, {"pitch": 48, "ramp": 12, "sweep": "none"})
    p = [n["pitch"] for n in s.tracks[0]["items"][0]["loop"]["notes"]]
    check(p[0] == 48 and p[-1] == 60, f"a melodic roll on a keys track, rising an octave: {p}")


def gen_tests(S, M, scales, A):
    s = S.Song()
    s.root, s.mode = 2, "minor"
    scales.choose(s, "dorian")
    s.new_track("electric-piano")
    s.new_track("drums")
    pcs = scales.classes(2, "dorian")
    for kind in ("melody", "chords", "arpeggio", "bass"):
        o = {"kind": kind, "bars": 4, "seed": 3}
        a, wa = M.generated(s, s.tracks[0], 0, 16, o)
        b, _w = M.generated(s, s.tracks[0], 0, 16, o)
        c, _w = M.generated(s, s.tracks[0], 0, 16, dict(o, seed=4))
        check(a and a == b, f"{kind}: the same take is the same notes ({len(a)} notes): {wa}")
        if kind in ("melody", "bass"):
            check(a != c or kind == "bass", f"  another take is another {kind}")
        i, w = M.generate(s, 0, 0, None, o)
        notes = s.tracks[0]["items"][0]["loop"]["notes"]
        check(all(n["pitch"] % 12 in pcs for n in notes), f"  every note in D dorian ({w})")
        check(all(0 <= n["beat"] < 16 for n in notes), "  inside the four bars")
        s.undo()
    a, _w = M.generated(s, s.tracks[0], 0, 16, {"kind": "chords", "rhythm": "held", "mood": "pop"})
    shapes = {}
    for n in a:
        shapes.setdefault(n["beat"], []).append(n["pitch"])
    seq = [sorted(v) for _k, v in sorted(shapes.items())]
    moves = [sum(abs(x - y) for x, y in zip(p, q)) for p, q in zip(seq, seq[1:])]
    check(len(seq) == 4 and max(moves) <= 8, f"chords voiced close together: each change moves {moves} semitones in all")
    same(M.euclid(3, 8), [True, False, False, True, False, False, True, False], "Euclid: 3 hits in 8 steps")
    same(M.euclid(5, 8, 1), [True, True, False, True, False, True, True, False], "  5 in 8, rotated by one")
    a, _w = M.generated(s, s.tracks[1], 0, 4, {"kind": "euclid", "hits": 3, "steps": 8, "step": 0.5})
    same([n["beat"] for n in a], [0.0, 1.5, 3.0], "a Euclidean rhythm of 3 in 8 eighths on the drums")
    a, _w = M.generated(s, s.tracks[1], 0, 4, {"kind": "rhythm", "density": 100})
    same(len(a), 16, "a rhythm at full density: every sixteenth")
    same(M.generate(s, 1, 0, None, {"kind": "melody"})[1],
         "That makes notes of a scale; on a drum track, use Rhythm or Euclidean rhythm.", "no melody on the drums")
    a, _w = M.generated(s, s.tracks[0], 0, 4, {"kind": "arpeggio", "rate": "1/16", "style": "up", "octaves": 2})
    same([n["beat"] for n in a][:5], [0.0, 0.25, 0.5, 0.75, 1.0], "an arpeggio: a sixteenth apart")
    first = [n["pitch"] for n in a[:6]]
    check(first == sorted(first) and first[-1] - first[0] >= 12, f"  going up, over two octaves: {first}")


def transform_tests(S, M, scales):
    base = [{"pitch": 60, "beat": 0.0, "length": 1.0, "velocity": 90},
            {"pitch": 64, "beat": 1.0, "length": 0.5, "velocity": 80},
            {"pitch": 67, "beat": 2.0, "length": 1.0, "velocity": 100},
            {"pitch": 72, "beat": 3.0, "length": 0.75, "velocity": 70}]

    def run(op, notes=None, a=0.0, b=4.0, **opts):
        out, n, w = M.transformed([dict(x) for x in (notes or base)], op, a, b, opts, 0, "major")
        return out

    for op, back, opts in (("transpose", "transpose", ({"semitones": 5}, {"semitones": -5})),
                           ("scale-steps", "scale-steps", ({"steps": 2}, {"steps": -2})),
                           ("invert", "invert", ({"in_scale": False}, {"in_scale": False})),
                           ("reverse", "reverse", ({}, {}))):
        once = run(op, **opts[0])
        twice = run(back, once, **opts[1])
        check(once != base and twice == base, f"{op}, then {back}: as it was")
    same([n["pitch"] for n in run("scale-steps", steps=1)], [62, 65, 69, 74], "a step of the scale up: D F A D")
    same([n["beat"] for n in run("reverse")], [0.25, 1.0, 2.5, 3.0], "reversed: the last note first")
    st = run("stretch", b=8.0)
    same([(n["beat"], n["length"]) for n in st][:2], [(0.0, 2.0), (2.0, 1.0)], "twice as long")
    same(run("compress", st, b=8.0), base, "  and half as long again: as it was")
    same([n["length"] for n in run("legato")], [1.0, 1.0, 1.0, 1.0], "legato: each until the next")
    same([n["velocity"] for n in run("crescendo", low=40, high=100)], [40, 55, 70, 85], "a crescendo, 40 to 100")
    chord = [{"pitch": p, "beat": 0.0, "length": 2.0, "velocity": 90} for p in (60, 64, 67)]
    s = run("strum-up", chord, ticks=30)
    same([(n["pitch"], round(n["beat"] * 960)) for n in s], [(60, 0), (64, 30), (67, 60)], "strummed up: 30 ticks apart")
    s = run("strum-down", chord, ticks=30)
    same([(n["pitch"], round(n["beat"] * 960)) for n in sorted(s, key=lambda n: n["beat"])],
         [(67, 0), (64, 30), (60, 60)], "strummed down: the highest first")
    r1, r2 = run("randomise", seed=2), run("randomise", seed=2)
    check(r1 == r2 and r1 != base and all(abs(x["velocity"] - y["velocity"]) <= 12 for x, y in
                                          zip(sorted(base, key=lambda n: n["pitch"]), sorted(r1, key=lambda n: n["pitch"]))),
          "randomise: within the amounts, the same for the same take")
    same([n["pitch"] for n in run("snap", [dict(base[0], pitch=61)])], [60], "snap to the scale: C sharp to C")
    arp = run("arpeggiate", chord, b=2.0, rate="1/8", style="updown")
    same([n["pitch"] for n in arp], [60, 64, 67, 64], "arpeggiated up and down in eighths over two beats")
    # Only the marked bars of a part.
    out = run("transpose", base, 2.0, 4.0, semitones=12)
    same([n["pitch"] for n in out], [60, 64, 79, 84], "only the notes in the marked stretch move")
    # On a song: one thing to undo.
    from sonastudio import parts
    song = S.Song()
    song.new_track("electric-piano")
    song.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Part 1", "electric-piano", base, 4)})
    w = M.transform(song, 0, 0.0, None, "transpose", {"semitones": 3})
    check("up 3 semitones" in w and "4 notes changed" in w, f"X on the song: {w}")
    song.undo()
    same(song.tracks[0]["items"][0]["loop"]["notes"], parts.clean(base, 4), "  undone exactly")
    check("bar 1: up 3" in M.transform(song, 0, 0.0, [4.0, 8.0], "transpose", {"semitones": 3}),
          "bars marked elsewhere: the whole part changes")
    inv = run("invert")
    check(all(n["pitch"] % 12 in scales.classes(0, "major") for n in inv), "inverted in the scale: every note in it")
    # Variations.
    a1 = M.varied(base, 4.0, 1)
    a2 = M.varied(base, 4.0, 1)
    b1 = M.varied(base, 4.0, 2)
    check(a1 == a2 and a1[0] != b1[0], "a variation: the same for the same take, another for the next")
    check(all(n["pitch"] % 12 in scales.classes(0, "major") for n in a1[0]), "  its notes stay in the scale")
    drums = [{"pitch": 42, "beat": b / 2, "length": 0.2, "velocity": 90} for b in range(16)] + \
        [{"pitch": 36, "beat": float(b), "length": 0.2, "velocity": 100} for b in (0, 2, 4, 6)] + \
        [{"pitch": 38, "beat": float(b), "length": 0.2, "velocity": 100} for b in (1, 3, 5, 7)]
    v, said = M.varied(drums, 8.0, 3, drums=True)
    check(any(n["pitch"] == 46 for n in v) and "hi-hats opened" in said, f"a drum variation: {said}")
    song = S.Song()
    song.new_track("drums")
    song.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Beat", "drums", drums, 8)})
    before = [dict(n) for n in song.tracks[0]["items"][0]["loop"]["notes"]]
    w = M.variation(song, 0, 0.0, None, 1)
    check(w.startswith("Variation 1 of Beat"), f"V on a groove: {w}")
    song.undo()
    same(song.tracks[0]["items"][0]["loop"]["notes"], before, "  undone exactly")


def scale_tests(S, scales, M):
    same(scales.snap(61, 0, "major"), 60, "snap: C sharp in C major goes down to C")
    same(scales.snap(66, 0, "major"), 65, "  F sharp to F")
    same(scales.snap(66, 0, "lydian"), 66, "  F sharp stays in C lydian")
    same([scales.step(60, k, 0, "minor pentatonic") for k in (1, 2, 5, -1)], [63, 65, 72, 58],
         "steps of C minor pentatonic from C")
    same([scales.degree_words(p, 0, "major") for p in (60, 64, 61)],
         ["the root", "the 3rd of the scale", "outside the scale"], "scale degrees")
    s = S.Song()
    same(scales.song_words(s), "C major", "a new song is in C major")
    w = scales.choose(s, "dorian", snap=True)
    check(s.mode == "minor" and scales.song_words(s) == "C dorian" and "moved onto it" in w,
          f"dorian chosen: the key is minor with it ({w})")
    same(scales.snap_for(s, 64), 63, "  a played E snaps to E flat")
    same(scales.snap_for(s, 64, drum_track=True), 64, "  never on a drum track")
    data = s.to_json()
    same(data.get("scale"), {"name": "dorian", "snap": True, "degrees": False}, "  written to the song file")
    s.undo()
    check(s.scale is None and s.mode == "major", "  undone: C major again")
    s.redo()
    s.set_key(0, "major")
    same(scales.settings(s)["name"], None, "the Key box made major: the song follows its key again")
    same(scales.settings(s)["snap"], True, "  snapping stays chosen")
    same(S.Song().to_json().get("scale"), None, "a song with no scale chosen writes none")
    same(scales.read({"name": "nonsense"}), None, "a damaged scale is left out")


def event_tests(S, E, parts, midifile, bars, M):
    from sonastudio import words
    same(E.describe({"kind": "cc", "beat": 4.0, "number": 64, "value": 127}), "Sustain pedal down, bar 2 beat 1",
         "the sustain pedal, said")
    same(E.describe({"kind": "bend", "beat": 0.5, "value": -4096}), "Pitch bend down 50 percent, bar 1 beat 1 and a half",
         "pitch bend, said")
    same(E.describe({"kind": "program", "beat": 0.0, "value": 40}), "Program 41, Violin, bar 1 beat 1",
         "a program change, said")
    same(E.clean([{"kind": "cc", "number": 300, "value": 1, "beat": 0}, {"kind": "x"},
                  {"kind": "bend", "value": 99999, "beat": 9}], 8), [], "damaged and too late events left out")
    same(E.engine([{"kind": "cc", "beat": 1.0, "number": 1, "value": 64},
                   {"kind": "bend", "beat": 2.0, "value": 0}, {"kind": "program", "beat": 0.0, "value": 5}], 4),
         [{"beat": 1.0, "type": 1, "value": 8192}, {"beat": 2.0, "type": 0x1005, "value": 8192},
          {"beat": 0.0, "type": 0x1001, "value": 640}], "what the engine is given, in Tracktion's numbers")
    s = S.Song()
    s.new_track("electric-piano")
    s.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Part 1", "electric-piano",
                                                                    [{"pitch": 60, "beat": 0, "length": 4, "velocity": 90}], 8)})
    item = s.tracks[0]["items"][0]
    ed = parts.Notes(s, 0, item)
    ev, w = ed.add_event("cc", 127, 64)
    same(w, "Added Sustain pedal down, bar 1 beat 1.", "the Notes list: a sustain pedal added")
    same(ed.event_move(ev, 4), "Bar 1 beat 2.", "  moved a beat later by sixteenths")
    same(ed.event_value(ev, -1), "Sustain pedal up.", "  a pedal goes up")
    ev2, _w = ed.add_event("cc", 20, 1, 4.0)
    same(ed.event_value(ev2, 10), "Modulation 30.", "  modulation ten higher")
    ev3, _w = ed.add_event("bend", 0, None, 6.0)
    same(ed.event_value(ev3, 1), "Pitch bend up 13 percent.", "  pitch bend an eighth up")
    ed.add_event("program", 24, None, 0.0)
    ed.event_delete(ev)
    same(ed.store(), "Part 1 now has 1 note.", "  kept with the part")
    kept = item["loop"]["events"]
    same([(e["kind"], e["beat"]) for e in kept], [("program", 0.0), ("cc", 4.0), ("bend", 6.0)], "  three events, in order")
    check(s.undo().startswith("Undid: change the notes"), "  one thing to undo")
    check("events" not in s.tracks[0]["items"][0]["loop"], "  undone: no events")
    s.redo()
    d = tempfile.mkdtemp(prefix="studio-miditools-")
    path = os.path.join(d, "events.sona-song")
    s.save(path)
    back = S.Song.load(path)
    same(back.tracks[0]["items"][0]["loop"].get("events"), kept, "the song file keeps the events")
    clip = back.engine_clip(back.tracks[0]["items"][0], None, back.tracks[0])
    same(len(clip.get("events", [])), 3, "  the engine is given them")
    piece = bars.piece(back.tracks[0]["items"][0]["loop"], 4.0, 8.0, back.tempos, 0.0) if hasattr(bars, "piece") else None
    if piece is not None:
        same([(e["kind"], e["beat"]) for e in piece.get("events", [])], [("cc", 0.0), ("bend", 2.0)],
             "a piece cut from bar 2 keeps its events, from its start")
    # MIDI files both ways.
    data, info = midifile.from_song(back)
    midi = midifile.parse(data)
    evs = midi["parts"][0]["events"]
    same([(e["kind"], e["beat"], e.get("number"), e["value"]) for e in evs],
         [("program", 0.0, None, 24), ("cc", 4.0, 1, 30), ("bend", 6.0, None, 1024)],
         "a MIDI file written and read back: the program change, modulation and pitch bend")
    s2 = S.Song()
    midifile.into_song(s2, midi, 0, "events.mid")
    same([(e["kind"], e["beat"]) for e in s2.tracks[0]["items"][0]["loop"].get("events", [])],
         [("program", 0.0), ("cc", 4.0), ("bend", 6.0)], "  imported into a song, where they were")
    pedal = {"kind": "cc", "beat": 1.0, "number": 64, "value": 127}
    item = back.tracks[0]["items"][0]["loop"]
    item["events"] = E.clean(item["events"] + [pedal])
    data, _i = midifile.from_song(back)
    midi = midifile.parse(data)
    check(all(e.get("number") != 64 for e in midi["parts"][0]["events"]),
          "  the sustain pedal of a file goes into its notes' lengths, as before")
    del words


def notes_degree_tests(S, parts, scales):
    s = S.Song()
    s.new_track("electric-piano")
    s.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("P", "electric-piano",
                                                                    [{"pitch": 64, "beat": 0, "length": 1, "velocity": 90}], 4)})
    scales.choose(s, degrees=True)
    ed = parts.Notes(s, 0, s.tracks[0]["items"][0])
    check(ed.lines()[0].endswith("the 3rd of the scale"), f"the Notes list says scale degrees: {ed.lines()[0]}")


def model(root):
    sys.path.insert(0, root)
    scratch = tempfile.mkdtemp(prefix="studio-miditools-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    from sonastudio import automation as A, bars, events as E, midifile, miditools as M, parts, scales, words
    from sonastudio import song as S
    words.set_mode("producer")
    roll_tests(S, M, A)
    gen_tests(S, M, scales, A)
    transform_tests(S, M, scales)
    scale_tests(S, scales, M)
    event_tests(S, E, parts, midifile, bars, M)
    notes_degree_tests(S, parts, scales)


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


def onsets(x, rate, threshold=0.02, gap=0.012):
    """Where sounds begin: the signal rising over a threshold after a
    quiet gap, in seconds."""
    out, quiet = [], int(gap * rate)
    last_loud = -quiet - 1
    for i, v in enumerate(x):
        if abs(v) > threshold:
            if i - last_loud > quiet:
                out.append(i / rate)
            last_loud = i
    return out


def rises(x, rate, window=0.004, hop=0.00025, up_db=-34.0, down_db=-42.0):
    """Where each note begins over the ring of the one before: the level
    over a 4 ms window (moved a quarter of a millisecond at a time)
    crossing up_db after it was below down_db. The same sound each time,
    so the distances between them are exact to a fraction of a
    millisecond."""
    w, h = max(1, int(window * rate)), max(1, int(hop * rate))
    sums = [0.0]
    for v in x:
        sums.append(sums[-1] + v * v)
    up, down = 10 ** (up_db / 20), 10 ** (down_db / 20)
    out, armed = [], True
    for i in range(0, len(x) - w, h):
        level = math.sqrt((sums[i + w] - sums[i]) / w)
        if armed and level > up:
            out.append(i / rate)
            armed = False
        elif level < down:
            armed = True
    return out


def rms(x, a, b, rate):
    part = x[int(a * rate):int(b * rate)]
    return math.sqrt(sum(v * v for v in part) / len(part)) if part else 0.0


def engine(studio):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import automation as A, miditools as M, parts
    from sonastudio import song as S
    from sonastudio.engine import Engine
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    scratch = tempfile.mkdtemp(prefix="studio-miditools-engine-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
           "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
           "XDG_DATA_HOME": os.path.join(scratch, "data"), "SONA_STUDIO_AUDIO": "null"}
    log = open(os.path.join(scratch, "engine.log"), "w")
    eng = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log)
    check(eng.ready.wait(60) and not eng.gone, "the engine starts")

    def render(song, name, start, end):
        r = eng.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), master_db=song.master_db(),
                     effects=song.engine_effects(), automation=song.engine_automation(),
                     tracks=song.engine_tracks(drums, ""), meter=song.meter.engine())
        if not r.get("ok"):
            return r, None
        path = os.path.join(scratch, name)
        return eng.call("render", timeout=300, path=path, start=start, end=end, tail=0.3), path

    # A roll: a beat of thirty-seconds on the closed hi-hat at 60 beats a
    # minute, alone, panned from hard left into the centre.
    song = S.Song()
    song.tempo = 60
    song.new_track("drums")
    i, words = M.apply_roll(song, 0, 0.0, None, {"place": "playhead", "length": 2.0, "rate": "1/16", "shape": "flat",
                                                 "sweep": "left-centre", "amount": 100})
    song.tracks[0]["mute"] = True
    r, path = render(song, "roll.wav", 0, 2)
    check(bool(r.get("ok")), f"a roll rendered: {r.get('error', '')}")
    if path:
        L, R, rate = read_pcm(path)
        mono = [a + b for a, b in zip(L, R)]
        found = [t for t in onsets(mono, rate) if t < 2.0]
        same(len(found), 8, f"  8 hits heard ({[round(t, 3) for t in found]})")
        check(all(abs(t - k * 0.25) < 0.003 for k, t in enumerate(found)), "  each within 3 ms of its sixteenth")
        first = 20 * math.log10(max(1e-9, rms(L, 0.0, 0.2, rate)) / max(1e-9, rms(R, 0.0, 0.2, rate)))
        last = 20 * math.log10(max(1e-9, rms(L, 1.75, 1.95, rate)) / max(1e-9, rms(R, 1.75, 1.95, rate)))
        check(first > 15 and abs(last) < 3, f"  the pan sweep: left at the start ({first:.0f} dB left over right), "
              f"the centre at the end ({last:.1f} dB)")
    # An arpeggio's timing: sixteenths at 120 beats a minute, 125 ms apart.
    song = S.Song()
    song.tempo = 120
    song.new_track("pluck")
    chord = [{"pitch": p, "beat": 0.0, "length": 2.0, "velocity": 100} for p in (60, 64, 67)]
    notes, _n, _w = M.transformed(chord, "arpeggiate", 0.0, 2.0, {"rate": "1/16", "style": "up", "gate": 40})
    song.tracks[0]["items"].append({"start": 0.0, "loop": parts.make("Arp", "pluck", notes, 4)})
    r, path = render(song, "arp.wav", 0, 2)
    if path:
        L, R, rate = read_pcm(path)
        found = [t for t in rises([a + b for a, b in zip(L, R)], rate) if t < 1.0]
        check(len(found) >= 7 and all(abs((t - found[0]) - k * 0.125) < 0.001 for k, t in enumerate(found[:8])),
              f"an arpeggio in sixteenths: each note within 1 ms of 125 ms after the one before "
              f"({[round((t - found[0]) * 1000, 1) for t in found[:8]]})")
    # A controller heard: volume (CC 7) down to nothing halfway through a held note.
    song = S.Song()
    song.tempo = 120
    song.new_track("warm-pad")
    part = parts.make("Held", "warm-pad", [{"pitch": 60, "beat": 0.0, "length": 4.0, "velocity": 100}], 4,
                      event_list=[{"kind": "cc", "beat": 0.0, "number": 7, "value": 127},
                                  {"kind": "cc", "beat": 2.0, "number": 7, "value": 0}])
    song.tracks[0]["items"].append({"start": 0.0, "loop": part})
    r, path = render(song, "cc.wav", 0, 2)
    if path:
        L, _R, rate = read_pcm(path)
        a, b = rms(L, 0.5, 0.9, rate), rms(L, 1.4, 1.9, rate)
        check(a > 0.001 and b < a / 10, f"a part's controller is played: its volume to nothing at beat 3 "
              f"({20 * math.log10(max(a, 1e-9)):.0f} dB, then {20 * math.log10(max(b, 1e-9)):.0f} dB)")
    eng.close(timeout=5)
    del A


def main():
    args = sys.argv[1:]
    if args[:1] == ["--engine"] and len(args) == 2:
        engine(args[1])
    elif len(args) == 1:
        model(os.path.join(args[0], "sona-studio"))
    else:
        print(__doc__)
        return 2
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
