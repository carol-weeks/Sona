#!/usr/bin/env python3
"""checks/studio-meter-test.py: Sona Studio's time signatures
(sona-studio/sonastudio/meter.py), with no window and no engine.

    python3 checks/studio-meter-test.py SONA

SONA is the Sona folder. It checks bars and beats both ways in 2/4, 3/4,
4/4, 5/4, 6/8, 7/8, 9/8, 12/8 and 2/2, and in a song that changes time;
where each bar starts, the counted beat (a dotted quarter in six-eight),
the grid tidying uses, the count-in before recording, the click; places
said in producer, classical and jazz words; the song file (old files are
four-four, unchanged); undo; inserting, deleting, copying and pasting
bars across a change; a recorded part; pasting a four-four loop into a
waltz; a MIDI file written and read back with its changes of time. The
word choice is kept in a scratch XDG_CONFIG_HOME, never the person's own.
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


def maths(meter):
    M = meter.Meter
    # (signature, bar length, counted beats, beat length, clicks [(offset, level)])
    table = [
        ((2, 4), 2, 2, 1, [(0, 2), (1, 1)]),
        ((3, 4), 3, 3, 1, [(0, 2), (1, 1), (2, 1)]),
        ((4, 4), 4, 4, 1, [(0, 2), (1, 1), (2, 1), (3, 1)]),
        ((5, 4), 5, 5, 1, [(0, 2), (1, 1), (2, 1), (3, 1), (4, 1)]),
        ((6, 8), 3, 2, 1.5, [(0, 2), (0.5, 0), (1, 0), (1.5, 1), (2, 0), (2.5, 0)]),
        ((7, 8), 3.5, 7, 0.5, [(i * 0.5, 2 if i == 0 else 1) for i in range(7)]),
        ((9, 8), 4.5, 3, 1.5, [(i * 0.5, 2 if i == 0 else (1 if i % 3 == 0 else 0)) for i in range(9)]),
        ((12, 8), 6, 4, 1.5, [(i * 0.5, 2 if i == 0 else (1 if i % 3 == 0 else 0)) for i in range(12)]),
        ((2, 2), 4, 2, 2, [(0, 2), (2, 1)]),
    ]
    for sig, length, pulses, plen, clicks in table:
        m = M([(1, sig)])
        ok = (meter.bar_length(sig) == length and meter.pulses(sig) == pulses and meter.pulse_length(sig) == plen
              and meter.clicks(sig) == clicks)
        starts = [m.bar_start(b) for b in (1, 2, 3, 10)]
        ok = ok and starts == [0, length, 2 * length, 9 * length]
        # Both ways: every counted beat of bars 1 to 5 is found again.
        back = all(m.locate(m.beat_at(bar, p))[:2] == (bar, p) for bar in range(1, 6) for p in range(1, pulses + 1))
        # Just before a bar line is the bar before; on it, the bar.
        edge = m.bar_of(3 * length - 0.01) == 3 and m.bar_of(3 * length) == 4
        # The grid tidying uses (sixteenths) meets every bar line.
        grid = all(abs(m.snap(m.bar_start(b) + 0.06, 0.25) - m.bar_start(b)) < 1e-9 for b in range(1, 9))
        check(ok and back and edge and grid,
              f"{sig[0]}/{sig[1]}: a bar is {length} quarter notes, counted in {pulses} beats of {plen}, bars at "
              f"{starts[:3]}..., places found both ways, the sixteenth grid on every bar line; clicks {clicks}")
    # Count-in: one bar of the time recording begins in.
    m = M([(1, (4, 4)), (9, (3, 4)), (13, (6, 8)), (15, (7, 8))])
    counts = [m.bar_length_at(m.bar_of(m.bar_start(b))) for b in (1, 9, 13, 15)]
    same(counts, [4, 3, 3, 3.5], "a count-in is one bar of the time where recording begins")
    # Changes: 4/4 for 8 bars, then 3/4, 6/8 from 13, 7/8 from 15.
    same([m.bar_start(b) for b in (8, 9, 10, 13, 14, 15, 16)], [28, 32, 35, 44, 47, 50, 53.5],
         "4/4 for 8 bars, 3/4 from 9, 6/8 from 13, 7/8 from 15: where the bars start")
    same([m.bar_of(b) for b in (31.9, 32, 34.9, 35, 44, 46.9, 47, 53.4, 53.5)], [8, 9, 9, 10, 13, 13, 14, 15, 16],
         "  and the bar of a beat")
    same([m.locate(b)[:3] for b in (33, 45.5, 46, 51.5)], [(9, 2, 0), (13, 2, 0), (13, 2, 1), (15, 4, 0)],
         "  the counted beat: 3/4 beat 2; 6/8 beat 2 and its second eighth; 7/8 beat 4")
    same([m.pulse_line(44, 1), m.pulse_line(45.5, 1), m.pulse_line(47, -1), m.pulse_line(53.0, 1)], [45.5, 47, 45.5, 53.5],
         "  Control+Right and Left go by the counted beat, and stop at the bar line")
    same(m.ceil_bar(33.2), 35, "  the next bar line")
    same(m.bar_count(32, 44), 4, "  bars from bar 9 to bar 13")
    eng = m.engine()
    same([(e["beat"], e["bar_beats"]) for e in eng], [(0.0, 4.0), (32.0, 3.0), (44.0, 3.0), (50.0, 3.5)],
         "  what the engine is told for the click")
    # Before the song: bars of the first time.
    same((m.bar_start(0), m.bar_of(-1)), (-4.0, 0), "the bar before bar 1 is one of the first time signature")
    # Editing.
    e = M([(1, (4, 4)), (9, (3, 4))])
    e.insert(9, [(4, 4)] * 2)
    same(e.changes, [(1, (4, 4)), (11, (3, 4))], "two bars of four-four inserted at bar 9: the waltz moves to bar 11")
    e.insert(11, [(3, 4)])
    same(e.changes, [(1, (4, 4)), (11, (3, 4))], "  one of three-four at bar 11: it starts there still")
    e.delete(10, 2)
    same(e.changes, [(1, (4, 4)), (10, (3, 4))], "  bars 10 and 11 deleted: what came after keeps its time")
    e.set_from(10, (4, 4))
    same(e.changes, [(1, (4, 4))], "  bar 10 set to four-four like the bars before it: no change is left")
    e.set_from(5, (5, 4))
    e.set_from(7, (6, 8))
    e.set_from(5, (2, 4))
    same(e.changes, [(1, (4, 4)), (5, (2, 4)), (7, (6, 8))], "  a change replaced keeps the one after it")
    same([meter.parse(t) for t in ("3/4", "six eight", "12-8", "7 / 8", "17/4", "3/5", "abc")],
         [(3, 4), (6, 8), (12, 8), (7, 8), None, None, None], "typed time signatures")
    same(M.from_json(M([(1, (3, 4)), (5, (6, 8))]).to_json()).changes, [(1, (3, 4)), (5, (6, 8))],
         "kept in a song file and read back")
    same(M.from_json("damaged").changes, [(1, (4, 4))], "  a damaged one is four-four")


def words_tests(words, notes, song_mod, meter):
    song = song_mod.Song()
    song.meter.set([(1, (4, 4)), (9, (3, 4)), (13, (6, 8))])
    meter.use(song.meter)
    try:
        words.set_mode(words.PRODUCER)
        same([song_mod.place_words(b) for b in (0, 33, 44, 45.5)], ["Bar 1", "Bar 9 beat 2", "Bar 13", "Bar 13 beat 2"],
             "producer: places count the beats of each bar's time")
        same([notes.place_words(b) for b in (33.5, 44.5, 45, 46.5)],
             ["bar 9 beat 2 and a half", "bar 13 beat 1, second eighth", "bar 13 beat 1, third eighth",
              "bar 13 beat 2, third eighth"], "producer: notes in three-four and six-eight")
        same(song_mod.bars_words(32, 44), "bars 9 to 12", "producer: a span")
        words.set_mode(words.CLASSICAL)
        same([words.place(33), notes.place_words(44.5), notes.place_words(45)],
             ["Measure 9, beat 2", "measure 13, the and of beat 1", "measure 13, the a of beat 1"],
             "classical: measures, and six-eight counted 1 and a")
        words.set_mode(words.JAZZ)
        same([notes.place_words(44), notes.place_words(46), notes.place_words(33.5)],
             ["bar 13, on the one", "bar 13, the and of two", "bar 9, the and of two"],
             "jazz: as counted, in three and in six-eight")
        same(words.pushed(34.5, 1.0), "pushed into bar 10", "jazz: the and of three in a waltz, over the bar line, is "
             "pushed")
        words.set_mode(words.BAND)
        same([words.place(33), notes.place_words(44.5), notes.place_words(45), notes.place_words(33.5)],
             ["Bar 9, beat 2", "bar 13, the and of beat 1", "bar 13, the a of beat 1", "bar 9, the and of beat 2"],
             "band: bars, and six-eight counted 1 and a")
        same(words.text(song.meter_words()), "four-four time, three-four time from bar 9, six-eight time from bar 13",
             "band: the song's time signatures, said as they are")
        words.set_mode(words.CLASSICAL)
        same(words.text(song.meter_words()),
             "four-four time, three-four time from measure 9, six-eight time from measure 13",
             "classical: the song's time signatures, with measures")
        words.set_mode(words.PRODUCER)
        same(song.meter_words(), "four-four time, three-four time from bar 9, six-eight time from bar 13",
             "the song's time signatures in words")
        same(words.time_signature(12, 8), "twelve-eight time", "time signatures said, not written")
    finally:
        words.set_mode(words.PRODUCER)
        meter.use(None)


def song_tests(song_mod, loops, bars, parts, meter, scratch):
    Song = song_mod.Song
    # Old song files: four-four, and written as they were.
    s = Song()
    s.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
    data = s.to_json()
    check("meter" not in data, "a song all in four-four is written as songs always were (no time signatures)")
    path = os.path.join(scratch, "old.sona-song")
    s.save(path)
    back = Song.load(path)
    same(back.meter.changes, [(1, (4, 4))], "  and an old song opens in four-four")
    # Set, said, undone, saved, read back.
    s = Song()
    same(s.set_meter(1, (3, 4)), "The song is in three-four time now.", "the whole song in three-four")
    same(s.set_meter(9, (4, 4)), "Now in four-four time from bar 9.", "four-four from bar 9")
    same(s.set_meter(9, (4, 4)), "Bar 9 is in four-four time already.", "  again: already")
    same(s.set_meter(5, (6, 8)), "Now in six-eight time from bar 5. At bar 9 it changes to four-four time.",
         "six-eight from bar 5, before the change at 9")
    same(s.set_meter(5, (3, 4)), "Bar 5 goes on in three-four time, like the bars before it. At bar 9 it changes "
         "to four-four time.", "  and back")
    same(s.undo(), "Undid: time signature from bar 5, six-eight time to three-four time.", "undo says what it undid")
    same(s.meter.changes, [(1, (3, 4)), (5, (6, 8)), (9, (4, 4))], "  and the time signatures are as they were")
    same(s.set_meter(3, (17, 4)).split(".")[0], "That is not a time signature", "a time signature that can't be")
    path = os.path.join(scratch, "meter.sona-song")
    s.sections = [{"beat": 24.0, "name": "Chorus"}]
    s.save(path)
    back = Song.load(path)
    check(back.meter.changes == s.meter.changes and back.sections == s.sections
          and back.to_json()["sections"] == [{"bar": 9, "name": "Chorus"}],
          f"saved and opened again: the same time signatures, the section still at bar 9: {back.to_json().get('meter')}")
    # Paste a four-four loop into a waltz.
    w = Song()
    w.set_meter(1, (3, 4))
    meter.use(w.meter)
    try:
        _i, said = w.paste(loops.BY_ID["drums-basic"], 0, 0)
        check("Basic beat is in four-four time and the song is in three-four time here, so its bars are not the "
              "song's: it ends inside bar 2, at bar 2 beat 2. Pasted 3 times one after another, it ends on a bar "
              "line." in said, f"a four-four loop pasted into a waltz says so, and how to fit it: {said}")
        _i, said = w.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
        check("it ends with bar 4." in said, f"  pasted twice more after it, it ends on a bar line: {said}")
        same(w.what_is_at(9).split(":")[0], "Bar 4", "  places in a waltz are counted in threes")
        # Bars across a change.
        b = Song()
        b.paste(loops.BY_ID["drums-basic"], 0, 0, times=8)   # bars 1 to 8 of four-four
        b.set_meter(5, (3, 4))
        meter.use(b.meter)
        said = bars.insert(b, b.meter.bar_start(5), 2)
        check(said.startswith("Inserted 2 empty bars at bar 5") and b.meter.changes == [(1, (4, 4)), (5, (3, 4))]
              and b.meter.bar_start(7) == 22, f"two bars inserted at the waltz's first bar are bars of three: {said}")
        said = bars.delete(b, b.meter.bar_start(5), 2)
        check(b.meter.changes == [(1, (4, 4)), (5, (3, 4))] and said.startswith("Deleted bars 5 to 6"),
              f"  and deleted again: {said}")
        clip, said = bars.copy_bars(b, 0, 2)
        check(clip["beats"] == 8 and clip["meter"] == [[4, 4], [4, 4]], f"two bars of four-four copied: {said}")
        said = bars.paste_bars(b, clip, b.meter.bar_start(6))
        check(b.meter.changes == [(1, (4, 4)), (5, (3, 4)), (6, (4, 4)), (8, (3, 4))],
              f"  pasted into the waltz at bar 6, they keep their own time, and the waltz goes on after them: "
              f"{b.meter.changes}; {said}")
        b.undo()
        same(b.meter.changes, [(1, (4, 4)), (5, (3, 4))], "  undo puts the time signatures back")
        # A recorded part ends on the song's own bar line.
        r = Song()
        r.set_meter(1, (3, 4))
        r.new_track("electric-piano")
        meter.use(r.meter)
        i, said = parts.from_recording(r, 0, 3.0, [{"pitch": 60, "beat": 3.2, "length": 3.0, "velocity": 90}])
        item = r.tracks[0]["items"][0]
        check(item["start"] == 3 and song_mod.loop_beats(item["loop"]) == 6 and "bars 2 to 3" in said,
              f"a part recorded at bar 2 of a waltz lasts two bars of three: {said}")
        # Tidy, on a sixteenth grid from the bar line, in seven-eight.
        se = meter.Meter([(1, (7, 8))])
        same([se.snap(b, 0.25) for b in (3.6, 3.65, 7.1)], [3.5, 3.75, 7.0], "the grid in seven-eight meets its bar lines")
    finally:
        meter.use(None)


def midi_tests(song_mod, loops, midifile, meter):
    s = song_mod.Song()
    s.set_meter(1, (3, 4))
    s.paste(loops.BY_ID["bass-pop-eighths"], 0, 0, times=3)
    s.set_meter(5, (6, 8))
    s.set_meter(7, (7, 8))
    data, info = midifile.from_song(s)
    midi = midifile.parse(data)
    same(midi["meter"], [(1, (3, 4)), (5, (6, 8)), (7, (7, 8))],
         "a song in 3/4, 6/8 from bar 5 and 7/8 from bar 7, written as a MIDI file and read back")
    check(b"\xff\x58\x04\x06\x03\x24\x08" in data, "  six-eight is written with its click on the dotted quarter (36 clocks)")
    new = song_mod.Song()
    _i, said = midifile.into_song(new, midi, 0, "back.mid", take_tempo=True, take_key=True)
    check(new.meter.changes == s.meter.changes and "The time is the file's" in said,
          f"  opened as a new song, it takes the file's time signatures: {said}")
    four = song_mod.Song()
    four.paste(loops.BY_ID["drums-basic"], 0, 0)
    _i, said = midifile.into_song(four, midi, 0, "back.mid")
    check("so the file's bars are not the song's" in said and four.meter.plain(),
          f"  imported into a song in four-four, the song keeps its time and says so: {said}")
    # A change in the middle of a bar starts with the next one.
    got = midifile.meter_of({0: (4, 4), 6 * 480: (3, 4)}, lambda t: t / 480)
    same(got, [(1, (4, 4)), (3, (3, 4))], "a file's change in the middle of a bar begins with the next bar")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    sona = os.path.abspath(sys.argv[1])
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    scratch = tempfile.mkdtemp(prefix="studio-meter-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    from sonastudio import bars, loops, meter, midifile, notes, parts, song as song_mod
    from sonastudio import words
    words.set_mode(words.PRODUCER)
    maths(meter)
    words_tests(words, notes, song_mod, meter)
    song_tests(song_mod, loops, bars, parts, meter, scratch)
    midi_tests(song_mod, loops, midifile, meter)
    if failures:
        print(f"\n{len(failures)} failed")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
