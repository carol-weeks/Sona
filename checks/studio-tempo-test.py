#!/usr/bin/env python3
"""checks/studio-tempo-test.py: Sona Studio's tempo changes, markers,
quantize and humanize (sona-studio/sonastudio/tempo.py, markers.py,
grid.py), with no window and no engine.

    python3 checks/studio-tempo-test.py SONA

SONA is the Sona folder. It checks the tempo maths both ways (seconds and
beats) at one tempo, across changes at once and gradual ones, with
decimals, inside changes of time signature, before the start (the
count-in); what the engine is given; recorded loops cut where the tempo
changes; recordings and pieces of sounds placed in seconds; the song file
(old songs unchanged, damaged changes left out) and undo; tempo changes
and markers moving with inserted, deleted, copied and pasted bars; MIDI
files written and read back with tempo changes (gradual ones too) and
markers; the words in producer, classical, jazz and band words; markers
added, numbered, renamed, deleted and found; quantize to every grid with
strength and swing, Q as it always was, and humanize the same every time.
The word choice is kept in a scratch XDG_CONFIG_HOME, never the person's
own.
"""

import os
import sys
import tempfile

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def same(got, want, what):
    check(got == want, f"{what}: {got!r}" + ("" if got == want else f" (wanted {want!r})"))


def near(a, b, by=1e-6):
    return abs(a - b) <= by


def maths(tempo, meter):
    T = tempo.TempoMap
    # One tempo: as it always was.
    m = T(120)
    same([m.seconds_at(b) for b in (0, 1, 4, 8)], [0.0, 0.5, 2.0, 4.0], "one tempo, 120: seconds at beats 0, 1, 4, 8")
    same([m.beat_at(s) for s in (0, 0.5, 2.0)], [0.0, 1.0, 4.0], "  and back")
    same(m.engine(), [[0.0, 120.0]], "  the engine is given one step")
    same(m.seconds_at(-4), -2.0, "  before the start (the count-in) at the first tempo")
    # Decimals.
    m = T(92.5)
    check(near(m.seconds_at(92.5), 60.0) and tempo.number(92.5) == "92.5" and tempo.number(110.0) == "110"
          and tempo.tidy(92.456) == 92.46 and tempo.tidy(500) == 400 and tempo.tidy(5) == 20,
          "92.5 beats a minute: 92.5 beats last a minute; said 92.5, 110 (not 110.0); to a hundredth, 20 to 400")
    same([tempo.parse(t) for t in ("92.5", "92,5", "128 bpm", "10", "abc", "401")], [92.5, 92.5, 128, None, None, None],
         "  typed tempos")
    # At once: 120 for 8 beats, then 60.
    m = T(120, [{"beat": 8, "bpm": 60}])
    same([m.seconds_at(b) for b in (8, 9, 12)], [4.0, 5.0, 8.0], "120, then 60 at once from beat 8: seconds")
    same([m.beat_at(s) for s in (4.0, 5.0, 8.0)], [8.0, 9.0, 12.0], "  and back")
    same([m.bpm_at(b) for b in (7.99, 8, 20)], [120, 60, 60], "  the tempo at a beat")
    # Gradual: 120 down to 60 over 4 beats from beat 8, then held.
    m = T(120, [{"beat": 8, "bpm": 60, "ramp": 4}])
    same([m.bpm_at(b) for b in (8, 9, 10, 11, 12, 16)], [120, 105, 90, 75, 60, 60],
         "gradually from 120 to 60 over beats 8 to 12: the tempo in a straight line")
    steps = m.steps()
    check(len([s for s in steps if s[2]]) == 16 and near(steps[1][1], 120 - 60 * (0.125 / 4)),
          f"  played as 16 steps, four to a beat, each at the tempo in its middle ({steps[1][1]})")
    ramp_seconds = m.seconds_between(8, 12)
    exact = 4 * 60 / (120 - 60) * __import__("math").log(120 / 60)
    check(abs(ramp_seconds - exact) < 0.002, f"  the 4 beats take {ramp_seconds:.4f} s (exactly {exact:.4f}: within 2 ms)")
    back = all(near(m.beat_at(m.seconds_at(b / 8)), b / 8, 1e-9) for b in range(0, 160))
    check(back, "  every eighth of a beat from 0 to 20, to seconds and back, is where it was")
    check(all(m.seconds_at(a / 4) < m.seconds_at((a + 1) / 4) for a in range(80)), "  time only goes forward")
    same(m.engine()[-1], [12.0, 60.0], "  the engine's last step: 60 from beat 12")
    # A ramp cut short by the next change.
    m = T(100, [{"beat": 4, "bpm": 200, "ramp": 8}, {"beat": 8, "bpm": 80}])
    same([round(m.bpm_at(7.9999)), m.bpm_at(8)], [150, 80], "a gradual change cut short by the next: it reached 150, then 80")
    m = T(100, [{"beat": 4, "bpm": 200, "ramp": 8}, {"beat": 8, "bpm": 50, "ramp": 4}])
    same([m.bpm_at(8), m.bpm_at(10), m.bpm_at(12)], [150.0, 100.0, 50], "  a gradual change after it starts from 150")
    # From the very start.
    m = T(80, [{"beat": 0, "bpm": 160, "ramp": 8}])
    same([m.first, m.bpm_at(0), m.bpm_at(4), m.bpm_at(8)], [80, 80, 120, 160], "speeding up from the start: 80 to 160")
    m = T(80, [{"beat": 0, "bpm": 100}])
    same((m.first, m.changes), (100, []), "  a change at once at the start is the song's tempo")
    # Pieces of a recorded loop.
    m = T(120, [{"beat": 8, "bpm": 90}, {"beat": 16, "bpm": 60, "ramp": 4}])
    pieces = m.pieces(4, 24)
    same([(a, b) for a, b, _t in pieces], [(4, 8), (8, 16), (16, 17), (17, 18), (18, 19), (19, 20), (20, 24)],
         "a stretch of beats 4 to 24 cut where the tempo changes, a beat at a time in the ramp")
    check(all(near((b - a) * 60 / t, m.seconds_between(a, b), 1e-9) for a, b, t in pieces),
          "  each piece's tempo fills its time exactly")
    # Inside changes of time signature: bars still where meter.py says.
    mt = meter.Meter([(1, (4, 4)), (3, (3, 4)), (5, (7, 8))])
    m = T(120, [{"beat": mt.bar_start(3), "bpm": 90}, {"beat": mt.bar_start(5), "bpm": 140, "ramp": mt.bar_length_at(5)}])
    same([m.bpm_at(mt.bar_start(b)) for b in (1, 3, 4, 5, 6)], [120, 90, 90, 90, 140],
         "four-four, three-four from bar 3 (90 at once), seven-eight from bar 5 (to 140 over one bar)")
    same(tempo.over_words(mt, mt.bar_start(5), 3.5), "1 bar", "  a ramp of one bar of seven-eight is '1 bar'")
    same(tempo.over_words(mt, 1.0, 6), "6 beats", "  one that is not whole bars is said in beats")


def split(tempo):
    m = tempo.TempoMap(120, [{"beat": 8, "bpm": 60, "ramp": 4}])
    clip = {"start": 6, "length": 8, "name": "L",
            "audio": {"file": "x", "stretch": True, "bpm": 90, "beats": 8, "into_beats": 2, "fade_in": True,
                      "fade_out": True}}
    out = tempo.split_clip(clip, m)
    same([(c["start"], c["length"]) for c in out], [(6, 2.0), (8, 1.0), (9, 1.0), (10, 1.0), (11, 1.0), (12, 2.0)],
         "a recorded loop across a gradual change is given to the engine in pieces")
    check(out[0]["audio"].get("fade_in") and not any(c["audio"].get("fade_in") for c in out[1:])
          and out[-1]["audio"].get("fade_out") and not any(c["audio"].get("fade_out") for c in out[:-1]),
          "  only the first fades in, only the last fades out")
    check(near(out[0]["audio"]["offset"], 2 * 60 / 120) and near(out[1]["audio"]["offset"], 4 * 60 / out[1]["audio"]["song_bpm"], 1e-6)
          and "offset" not in out[-1]["audio"],
          "  each begins where it is in the loop, in seconds at its own tempo (the last one at the loop's start)")
    plain = {"start": 0, "length": 4, "audio": {"file": "x", "stretch": True, "beats": 4}}
    same(tempo.split_clip(plain, tempo.TempoMap(120)), [plain], "  with one tempo, as it always was")


def song_tests(S, tempo, bars, recordings, library, scratch):
    song = S.Song()
    song.tempo = 120
    song.paste(S.loops.BY_ID["drums-basic"], 0, 0, times=8)
    had = len(song.undo_stack)
    same(tempo.put_change(song, 0, 100), "The song's tempo, from the start: 100 beats a minute.",
         "Shift+T at bar 1 sets the song's tempo")
    words = tempo.put_change(song, 16, 80, 8)
    same(words, "Bar 5: slowing down to 80 beats a minute over 2 bars.", "Shift+T at bar 5, gradually over 2 bars")
    same(tempo.put_change(song, 32, 92.5), "Bar 9: up to 92.5 beats a minute.", "  and at bar 9 at once")
    same(tempo.put_change(song, 40, 92.5), "The tempo at bar 11 is 92.5 already.", "  a change to the tempo it is is none")
    same(len(song.undo_stack) - had, 3, "  three things to undo")
    song.undo()
    same(song.tempos.changes, [{"beat": 16, "bpm": 80, "ramp": 8}], "  undo takes the last away")
    song.redo()
    same(tempo.remove_change(song, 32), "The tempo change at bar 9 is gone: from there it is 80 beats a minute.",
         "Delete in the list takes one away")
    song.undo()
    # The song file.
    path = os.path.join(scratch, "t.sona-song")
    song.markers = [{"beat": 4, "name": "Verse"}, {"beat": 18.5, "name": "Hit"}]
    song.grid = {"grid": "1/8", "swing": 33}
    song.save(path)
    again = S.Song.load(path)
    same((again.tempo, again.tempos.changes, again.markers, again.grid),
         (100, song.tempos.changes, song.markers, {"grid": "1/8", "swing": 33}),
         "the song file keeps the tempo, its changes, the markers and the grid")
    old = S.Song()
    old.tempo = 120
    data = old.to_json()
    check("tempo_changes" not in data and "markers" not in data and "grid" not in data and data["tempo"] == 120,
          "  a song without any writes no new fields: an older Sona Studio reads it as before")
    with open(path, "w") as f:
        f.write('{"format": "sona-studio-song", "name": "Old", "tempo": 300.5, "tracks": [], '
                '"tempo_changes": [{"beat": -1, "bpm": 90}, {"beat": "x"}, {"beat": 8, "bpm": 9999}, 7], '
                '"markers": [{"beat": 2}, {"beat": 4, "name": " A "}]}')
    got = S.Song.load(path)
    same((got.tempo, got.tempos.changes, got.markers), (300.5, [{"beat": 8, "bpm": 400}], [{"beat": 4, "name": "A"}]),
         "  damaged changes and markers are left out; tempos kept between 20 and 400")
    # Engine: the steps go with the song.
    same(song.engine_tempos()[:2], [[0.0, 100.0], [16.0, 99.6875]], "the engine is given the tempo's steps")
    # Bars inserted, deleted, copied and pasted carry tempo changes and markers.
    s = S.Song()
    s.tempo = 120
    s.paste(S.loops.BY_ID["drums-basic"], 0, 0, times=12)
    s.tempos.put(16, 90)
    s.tempos.put(32, 60, 8)
    s.markers = [{"beat": 18, "name": "Hit"}, {"beat": 33, "name": "Slow"}]
    bars.insert(s, 8, 2)                 # 2 bars at bar 3
    same([c["beat"] for c in s.tempos.changes] + [m["beat"] for m in s.markers], [24, 40, 26, 41],
         "2 bars inserted at bar 3: the tempo changes and markers after it move 8 beats later")
    s.undo()
    bars.insert(s, 36, 1)                # inside the ramp (32 to 40)
    same(s.tempos.changes[-1], {"beat": 32, "bpm": 60, "ramp": 12},
         "  a bar inserted inside a gradual change makes it a bar longer")
    s.undo()
    bars.delete(s, 16, 1)                # bar 5: the change at once to 90 goes, the tempo after stays 90
    check(s.tempos.bpm_at(16) == 90 and s.tempos.bpm_at(36) == 60 and s.markers == [{"beat": 29, "name": "Slow"}],
          f"bar 5 deleted: the change there goes but the tempo after stays 90; the marker in it goes: "
          f"{s.tempos.changes} {s.markers}")
    s.undo()
    clip, _w = bars.copy_bars(s, 16, 2)        # bars 5 and 6, at 90, with the Hit marker
    words = bars.paste_bars(s, clip, 0)        # at bar 1
    check(s.tempos.bpm_at(0) == 90 and s.tempos.bpm_at(8) == 120 and s.tempos.bpm_at(24) == 90
          and any(m["name"] == "Hit" and m["beat"] == 2 for m in s.markers),
          f"bars copied at 90 and pasted at bar 1 play at 90, then the song goes on at 120: {s.tempos.changes}; {words}")
    # A sound played as it is, cut in two inside a gradual change: its
    # seconds (not its beats) are what is cut.
    m = tempo.TempoMap(120, [{"beat": 4, "bpm": 60, "ramp": 4}])
    loop = {"kind": "audio", "name": "Voice", "file": "v.flac", "sound": "audio-recorded", "stretch": False,
            "seconds": 6.0, "beats": 10}
    first = bars.piece(loop, 0, 6, m, 0)
    second = bars.piece(loop, 6, 10, m, 0)
    check(near(first["seconds"], m.seconds_at(6)) and near(second["cut"]["from_seconds"], m.seconds_at(6)),
          f"a sound played as it is, cut at beat 6 inside a gradual change: {first['seconds']:.4f} s and the rest")
    # A recording begins its "lead" before its bar, in seconds at the tempo there.
    rec = {"kind": "audio", "source": "recording", "name": "Take 1", "file": "r.wav", "seconds": 4.0, "lead": 0.25,
           "beats": 8, "stretch": False}
    clip = {"start": 8.0, "length": 8.0, "audio": {"file": "r.wav"}}
    recordings.engine_clip(clip, rec, m)
    check(near(m.seconds_between(clip["start"], 8.0), 0.25, 1e-9) and clip["start"] + clip["length"] >= 8 + m.beats_after(8, 4.0) - 1e-9,
          f"a recording at beat 8, after a gradual change: it begins 0.25 s before, as played ({clip['start']:.4f})")
    same(recordings.beats_for(4.0, m, 8), 4, "  4 seconds at 60 are 4 beats")
    same(library.beats_at(loop, m, 8), 6, "  a loop of 6 seconds that plays as it is, pasted at beat 8, takes 6 beats")
    take = recordings.take_loop(1, "x/take.wav", {"seconds": 1.0}, m, now=0, at=6)
    same(take["tempo"], 90, "  a take remembers the tempo where it was recorded")


def midi_tests(S, midifile, tempo, scratch):
    from sonastudio import parts
    s = S.Song()
    s.tempo = 120
    s.tempos.put(8, 90)
    s.tempos.put(16, 60, 8)
    s.tempos.put(28, 92.5)
    s.tempos.put(40, 140, 6)
    s.new_track("drums")
    s.tracks[0]["items"].append({"start": 0, "loop": parts.make("B", "drums", [
        {"pitch": 36, "beat": float(b), "length": 0.5, "velocity": 100} for b in range(48)], 48)})
    s.markers = [{"beat": 4, "name": "Verse"}, {"beat": 18.5, "name": "Hit"}]
    data, _info = midifile.from_song(s)
    midi = midifile.parse(data)
    same(midi["markers"], [(4.0, "Verse"), (18.5, "Hit")], "a MIDI file keeps the markers as marker events")
    first, changes = midifile.changes_of(midi["tempo_map"])
    same((first, changes), (120.0, s.tempos.changes), "  and the tempo changes, the gradual ones read back as gradual")
    t = S.Song()
    _i, words = midifile.into_song(t, midi, 0, "song.mid", take_tempo=True, take_key=True)
    check(t.tempos.changes == s.tempos.changes and t.markers == s.markers and "4 times" in words and "2 markers" in words,
          f"  opened as a new song: the same tempo changes and markers ({words})")
    near_all = all(abs(t.tempos.seconds_at(b) - s.tempos.seconds_at(b)) < 0.001 for b in range(48))
    check(near_all, "  every beat at the same second as in the song written")
    # Into a song that keeps its own tempo: the changes are not taken.
    u = S.Song()
    u.tempo = 100
    u.paste(S.loops.BY_ID["drums-basic"], 0, 0)
    _i, words = midifile.into_song(u, midi, 4, "song.mid", take_tempo=False)
    check(u.tempos.plain() and u.tempo == 100 and "keeps its own tempo" in words,
          f"  imported into a song that keeps its tempo: no changes taken ({words})")
    # A file from elsewhere with uneven changes keeps them as they are.
    other = [(0, 100.0), (4, 110.0), (6, 130.0), (11, 70.0)]
    same(midifile.changes_of(other), (100.0, [{"beat": 4, "bpm": 110}, {"beat": 6, "bpm": 130}, {"beat": 11, "bpm": 70}]),
         "  uneven changes from another program stay changes at once")
    same(midifile.song_tempo({"tempo": 333.333}), 333.33, "  a file at 333.333 is 333.33, not cut to 240")


def word_tests(words, tempo, S, meter):
    song = S.Song()
    meter.use(song.meter)
    song.tempos.put(56, 80, 8)
    song.tempos.put(96, 110)
    want = {
        "producer": ("Bar 15: slowing down to 80 beats a minute over 2 bars",
                     "slowing down, now 102.5 beats a minute, to 80 by bar 17; next, bar 25: up to 110 beats a minute"),
        "classical": ("Measure 15: ritardando to 80 beats per minute over 2 measures, Andante",
                      "ritardando, now 102.5 beats per minute, to 80 by measure 17; next, measure 25: a tempo, 110 "
                      "beats per minute, Moderato"),
        "jazz": ("Bar 15: slowing down to 80 over 2 bars, medium-slow tempo",
                 "slowing down, now 102.5 beats a minute, to 80 by bar 17; next, bar 25: up to 110 beats a minute, "
                 "medium tempo"),
        "band": ("Bar 15: slowing down to 80 over 2 bars, mid-tempo",
                 "slowing down, now 102.5 beats a minute, to 80 by bar 17; next, bar 25: up to 110 beats a minute, "
                 "upbeat"),
    }
    for mode, (change, here) in want.items():
        words.set_mode(mode)
        same(words.text(tempo.change_words(song, song.tempos.changes[0])), change, f"{mode} words: a gradual change")
        same(words.text(tempo.here_words(song, 58)), here, "  T inside it")
    words.set_mode("classical")
    same([words.tempo_change(100, 132), words.tempo_change(132, 100), words.tempo_change(80, 110, None, 110),
          words.tempo_change(60, 120, "4 bars")],
         ["più mosso, 132 beats per minute, Allegro", "meno mosso, 100 beats per minute, Moderato",
          "a tempo, 110 beats per minute, Moderato", "accelerando to 120 beats per minute over 4 bars, Allegro"],
         "classical: più mosso, meno mosso, a tempo, accelerando")
    words.set_mode("jazz")
    same([words.tempo_change(120, 240), words.tempo_change(200, 100)],
         ["double time, 240 beats a minute", "half time, 100 beats a minute"], "jazz: double time and half time")
    same(words.tempo(92.5), "92.5 beats a minute, medium-slow tempo", "  a tempo with decimals")
    words.set_mode("producer")
    meter.use(None)


def marker_tests(S, markers, bars):
    song = S.Song()
    song.paste(S.loops.BY_ID["drums-basic"], 0, 0, times=4)

    def pw(b, c=True):
        return S.place_words(b, c, song.meter)
    m, w = markers.add(song, 6.5, pw)
    same(w, "Marker 1, Marker 1, at bar 2 beat 3.", "Control+J at bar 2 beat 3: Marker 1 (no question asked)")
    m2, _w = markers.add(song, 2, pw)
    same([x["name"] for x in song.markers], ["Marker 2", "Marker 1"], "  the markers are in order of place")
    same(markers.number_of(song, m2), 1, "  and numbered in that order")
    _m, w = markers.add(song, 2, pw)
    check(_m is None and "already" in w and len(song.markers) == 2, f"  a second one at the same place is said, not made: {w}")
    same(markers.rename(song, m, "Hit", pw), "Renamed the marker Marker 1 to Hit.", "F2 renames")
    same([markers.next_one(song, 0, 1)["name"], markers.next_one(song, 2, 1)["name"], markers.next_one(song, 6.5, -1)["name"],
          markers.next_one(song, 6.5, 1)], ["Marker 2", "Hit", "Marker 2", None], "J and Shift+J find the next and the one before")
    same([x["name"] for x in markers.passed(song, 1.9, 7)], ["Marker 2", "Hit"], "  passed while playing, in order")
    same(markers.by_number(song, 2)["name"], "Hit", "  Control+2 goes to the second")
    same(markers.remove(song, m2, pw), "Deleted the marker Marker 2, bar 1 beat 3.", "Delete takes one away")
    song.undo()
    same(len(song.markers), 2, "  and undo brings it back")


def grid_tests(S, grid, parts, tempo):
    song = S.Song()
    song.tempo = 120
    played = [{"pitch": 60, "beat": b, "length": 0.23, "velocity": 90} for b in (0.03, 0.52, 0.97, 1.6, 2.24, 2.77)]
    part = parts.make("Played", "electric-piano", played, 4)
    song.new_track("electric-piano")
    song.tracks[0]["items"].append({"start": 0, "loop": part})
    # Q as it always was.
    expect, _n = parts.tidied(part["notes"], 4)
    words = grid.quantize(song, 0, 0)
    same(song.tracks[0]["items"][0]["loop"]["notes"], expect, f"Q with nothing chosen: sixteenth notes as always ({words})")
    song.undo()
    m = song.meter

    def starts(s):
        new, _n = grid.quantized(song.tracks[0]["items"][0]["loop"]["notes"], 0, 4, m, dict(grid.DEFAULT, **s))
        return [n["beat"] for n in new]
    same(starts({"grid": "1/4"}), [0.0, 1.0, 1.0, 2.0, 2.0, 3.0], "quarter notes")
    same(starts({"grid": "1/8"}), [0.0, 0.5, 1.0, 1.5, 2.0, 3.0], "eighth notes")
    same(starts({"grid": "1/32"}), [0.0, 0.5, 1.0, 1.625, 2.25, 2.75], "thirty-second notes")
    same(starts({"grid": "1/8T"}), [0.0, 0.6667, 1.0, 1.6667, 2.3333, 2.6667], "eighth-note triplets")
    same(starts({"grid": "1/8", "strength": 50}), [0.015, 0.51, 0.985, 1.55, 2.12, 2.885], "eighths at 50 percent")
    same(starts({"grid": "1/8", "swing": 33}), [0.0, 0.665, 1.0, 1.665, 2.0, 3.0],
         "eighths with swing 33 percent: the off beats a triplet late")
    same(starts({"grid": "1/8T", "swing": 50}), starts({"grid": "1/8T"}), "  no swing with triplets")
    mt = song.meter
    mt.set([(1, (7, 8))])
    near_line = grid.target(mt, 3.4, 1.0, 0)
    same(near_line, 3.5, "  in seven-eight the grid meets the bar line: 3.4 goes to the next bar (3.5), not 3")
    mt.set([])
    s = dict(grid.DEFAULT, grid="1/8", swing=33)
    words = grid.quantize(song, 0, 0, s)
    check(words.startswith("Quantized Played to eighth notes, swing 33 percent:"), f"Shift+Q's choices: {words}")
    # Humanize: the same every time, so undo and redo are exact.
    song.undo()
    before = [dict(n) for n in song.tracks[0]["items"][0]["loop"]["notes"]]
    w1 = grid.humanize(song, 0, 0)
    once = [dict(n) for n in song.tracks[0]["items"][0]["loop"]["notes"]]
    song.undo()
    same(song.tracks[0]["items"][0]["loop"]["notes"], before, "humanize, then undo: as it was")
    grid.humanize(song, 0, 0)
    same(song.tracks[0]["items"][0]["loop"]["notes"], once, f"  humanize again: exactly the same changes ({w1})")
    song.undo()
    song.redo()
    same(song.tracks[0]["items"][0]["loop"]["notes"], once, "  and redo gives them back")
    shifts = [abs(a["beat"] - b["beat"]) for a, b in zip(once, before)]
    check(max(shifts) <= 0.02 + 1e-9 and any(x > 0 for x in shifts) and any(a["velocity"] != b["velocity"] for a, b in zip(once, before)),
          f"  each start within 10 ms (0.02 beats at 120), velocities changed: {[round(x, 4) for x in shifts]}")
    # One of Sona Studio's own loops becomes a part.
    song2 = S.Song()
    song2.paste(S.loops.BY_ID["drums-basic"], 0, 0)
    w = grid.humanize(song2, 0, 0)
    check(parts.is_part(song2.tracks[0]["items"][0]["loop"]) and "part of this song now" in w,
          f"humanizing one of Sona Studio's own loops makes it a part: {w}")
    same(grid.quantize(song2, 0, 99), f"Nothing on {song2.tracks[0]['name']} here to quantize.", "  nothing there: said")
    grid.choose(song2, dict(grid.DEFAULT, grid="1/8"))
    same(song2.grid, {"grid": "1/8"}, "  the choices kept with the song are only what differs")
    same(grid.read({"grid": "1/7", "strength": 500, "swing": True}), {"strength": 100}, "  damaged choices left out")


def main():
    sona = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..")
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    scratch = tempfile.mkdtemp(prefix="studio-tempo-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    from sonastudio import bars, grid, library, markers, meter, midifile, parts, recordings, tempo
    from sonastudio import song as S
    from sonastudio import words
    words.set_mode("producer")
    maths(tempo, meter)
    split(tempo)
    song_tests(S, tempo, bars, recordings, library, scratch)
    midi_tests(S, midifile, tempo, scratch)
    word_tests(words, tempo, S, meter)
    marker_tests(S, markers, bars)
    grid_tests(S, grid, parts, tempo)
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
