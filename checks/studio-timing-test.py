#!/usr/bin/env python3
"""checks/studio-timing-test.py: Sona Studio's timing check of the loop
library and its micro edits (sona-studio/tools/loop-timing.py,
sonastudio/library.py, ticks.py, clips.py, parts.py).

    python3 checks/studio-timing-test.py SONA
        no window, no engine, nothing but Python: the shipped table, the
        corrections applied to loops (and to songs saved before), what is
        said, the Timing filter; ticks, bars:beats:ticks with time
        signatures and tempo changes, the nudge amount and its file;
        moving, slipping and trimming every kind of clip by the nudge
        amount, undo, and the song file; the Notes window's nudges and a
        place typed as bar.beat.tick. Part of the programs check.

    python3 checks/studio-timing-test.py --analysis SONA
        needs numpy: the analysis sorts made-up loops of known tempo and
        start (on the beat, late, early, tempo off, not cut on a beat, no
        beat at all) as they are. Part of the studio check.

    python3 checks/studio-timing-test.py --engine SONA STUDIO
        the real sound engine, no sound card: a loop that came in late,
        one that came in early and one whose tempo was off land on the
        click within a few milliseconds at three tempos once corrected
        (and are heard to be off before); a slipped clip begins at the
        sample expected. Part of the studio check.

Settings go to a scratch XDG_CONFIG_HOME, never the person's own.
"""

import json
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


def setup(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    scratch = tempfile.mkdtemp(prefix="studio-timing-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    os.environ["XDG_DATA_HOME"] = os.path.join(scratch, "data")
    return scratch


# ----- the table, and the corrections -----

def table_tests(library):
    with open(library.TIMING_FILE, encoding="utf-8") as f:
        data = json.load(f)
    same(data.get("format"), "sona-studio-loop-timing", "the timing table ships with Sona Studio")
    t = library.timing_table()
    total = len(t["ok"]) + len(t["uncertain"]) + len(t["fixed"])
    check(total > 7500, f"  it covers the library: {len(t['ok'])} on the beat, {len(t['fixed'])} put right, "
                        f"{len(t['uncertain'])} uncertain ({total} loops)")
    check(not (t["ok"] & t["uncertain"]) and not (set(t["fixed"]) & (t["ok"] | t["uncertain"])),
          "  no loop is in two of them")
    bad = [k for k, v in t["fixed"].items()
           if not (20 <= v["file_bpm"] <= 400 and v["beats"] >= 1 and abs(v.get("start", 0)) <= 0.12)]
    same(bad, [], "  every correction is a sane tempo, a whole number of beats and a start within 120 ms")
    th = data.get("thresholds", {})
    check(th.get("ok_ms") == 15.0 and th.get("max_shift_ms") == 120.0, f"  its thresholds are written in it: {th}")


def loop_entry(fs_id, bpm=120.0, beats=8, file_bpm=None, seconds=None):
    file_bpm = file_bpm or bpm
    return {"id": f"fsl-{fs_id}", "fs_id": fs_id, "name": f"Loop {fs_id}", "creator": "someone", "license": "CC0",
            "url": f"https://freesound.org/s/{fs_id}/", "bpm": bpm, "bpm_from": "creator", "key": None,
            "key_sure": False, "category": "Drums", "styles": [], "tags": [], "file": f"{fs_id}.flac",
            "seconds": seconds or beats * 60.0 / file_bpm, "lufs": -20.0, "gain_db": 0.0, "beats": beats,
            "file_bpm": file_bpm, "clean_cut": True}


def correction_tests(library, S, scratch):
    path = os.path.join(scratch, "timing.json")
    with open(path, "w") as f:
        json.dump({"format": "sona-studio-loop-timing", "version": 1, "ok": [1], "uncertain": [2],
                   "fixed": {"3": {"file_bpm": 120.0, "beats": 8, "start": 0.04, "was": "late"},
                             "4": {"file_bpm": 125.0, "beats": 8, "start": 0.0, "was": "tempo"},
                             "5": {"file_bpm": 120.0, "beats": 8, "start": -0.02, "was": "early"},
                             "6": {"file_bpm": 100.0, "beats": 16, "start": 0.0, "was": "tempo"}}}, f)
    t = library.timing_table(path)
    library._timing = t
    lib = os.path.join(scratch, "library")
    os.makedirs(lib, exist_ok=True)
    entries = [loop_entry(1), loop_entry(2), loop_entry(3), loop_entry(4, bpm=120, file_bpm=120, seconds=3.84),
               loop_entry(5), loop_entry(6, bpm=110, beats=15, file_bpm=110), loop_entry(7)]
    with open(os.path.join(lib, "index.json"), "w") as f:
        json.dump({"format": library.FORMAT, "version": 1, "loops": entries}, f)
    loops = {lp["fs_id"]: lp for lp in library.load_index(lib)}
    same([loops[i].get("timing") for i in range(1, 8)],
         ["checked", "uncertain", "fixed", "fixed", "fixed", "fixed", None], "each loop gets what the check found")
    check(near(loops[3]["start"], 0.04) and loops[3]["bpm"] == 120.0 and "bpm_given" not in loops[3],
          "  a loop that came in late starts 40 ms into its file; its tempo stays")
    check(loops[4]["bpm"] == 125.0 and loops[4]["bpm_given"] == 120 and loops[4]["file_bpm"] == 125.0
          and "start" not in loops[4], "  a loop whose tempo was off gets the found one; the given one is kept")
    check(loops[6]["beats"] == 16 and loops[6]["bars"] == 4, "  a length that was off: 16 beats, 4 bars")
    audio = library.engine_audio(loops[3], "/x.flac", 0, "major")
    same(audio.get("start"), 0.04, "the engine is told where one time round begins")
    same(library.engine_audio(loops[5], "/x.flac", 0, "major").get("start"), -0.02, "  early: before the end")
    check("start" not in library.engine_audio(loops[1], "/x.flac", 0, "major"), "  not for a loop on the beat")
    check("start" not in library.engine_audio(dict(loops[3], stretch=False), "/x.flac", 0, "major"),
          "  nor for a sound played as it is")
    d = library.details(loops[3])
    check("Timing checked and put right: it came in 40 milliseconds late. It now lands on the click." in d,
          f"  I says it: {d[d.find('Timing'):]}")
    check("its tempo is 125, not 120 as it was given" in library.details(loops[4]), "  and a tempo put right")
    check("Timing uncertain" in library.details(loops[2]) and "Timing checked: it is on the beat."
          in library.details(loops[1]), "  uncertain, and checked")
    check(library.timing_words(loops[7]) == "", "  a loop not in the table says nothing of it")
    same(sorted(lp["fs_id"] for lp in library.find(list(loops.values()), timing="checked")), [1, 3, 4, 5, 6],
         "the Timing filter: only loops whose timing was checked")
    same(len(library.find(list(loops.values()))), 7, "  Any timing shows them all")
    mine = dict(loops[2], source="mine", timing=None)
    check(library.find([mine], timing="checked") == [mine], "  your own loops are always shown")

    # A song saved before the check: its loops get it, when their length stays.
    song = S.Song()
    old3 = dict(library._ready(dict(entries[2]), "library"))
    for k in ("timing", "start"):
        old3.pop(k, None)
    old6 = dict(library._ready(dict(entries[5]), "library"))
    for k in ("timing",):
        old6.pop(k, None)
    old6.update(beats=15, file_bpm=110, bars=15 / 4)
    old6.pop("bpm_given", None)
    old6["bpm"] = 110
    song.paste(old3, 0, 0)
    song.paste(old6, 16, 0)
    piece = dict(old3, cut={"round": 8, "from": 2}, beats=6)
    song.tracks[0]["items"].append({"start": 40, "loop": piece})
    fpath = os.path.join(scratch, "old.sona-song")
    song.save(fpath)
    back = S.Song.load(fpath)
    got = {i["start"]: i["loop"] for i in back.tracks[0]["items"]}
    check(got[0].get("timing") == "fixed" and near(got[0].get("start", 0), 0.04),
          "an older song: a loop that came in late is put right when it is opened")
    check("timing" not in got[16] and got[16]["beats"] == 15,
          "  one whose length would change is left as it is (the song keeps its shape)")
    check("timing" not in got[40], "  a piece of a loop is left as it is")
    library._timing = None


# ----- ticks -----

def tick_tests(ticks, meter, S, words):
    same(ticks.PPQ, 960, "960 ticks to a quarter note")
    same([ticks.snap(x) for x in (1.0, 1 + 1 / 960 + 1e-7, 0.5)], [1, round(1 + 1 / 960, 9), 0.5],
         "places kept to the nearest tick (whole beats stay whole)")
    m = meter.Meter()
    same(ticks.bbt(0, m), (1, 1, 0), "bars:beats:ticks: the start is 1, 1, 0")
    same(ticks.bbt(4 * 4 + 1.5, m), (5, 2, 480), "  bar 5, beat 2, 480 ticks")
    same(ticks.bbt_words(4 * 4 + 1 + 12 / 960, m), "5, 2, 12", "  said 5, 2, 12")
    m68 = meter.Meter()
    m68.set([(1, (4, 4)), (3, (6, 8))])
    # Bar 3 starts at beat 8; in 6/8 a beat is an eighth (480 ticks).
    same(ticks.bbt(8 + 0.5 + 100 / 960, m68), (3, 2, 100), "  in 6/8 a beat is an eighth: 3, 2, 100")
    same(ticks.bbt(8 + 3, m68), (4, 1, 0), "  and a bar of 6/8 is 3 quarter notes")
    m78 = meter.Meter()
    m78.set([(1, (7, 8))])
    same(ticks.bbt(3.0, m78), (1, 7, 0), "  in 7/8 the seventh eighth")
    same(ticks.parse("5.2.480", m), 17.5, "a place typed as 5.2.480")
    same([ticks.parse(t, m) for t in ("5:2:480", "5 2 480", "5.2", "5")], [17.5, 17.5, 17, 16],
         "  5:2:480, 5 2 480, 5.2, 5")
    same([ticks.parse(t, m) for t in ("5.5.0", "5.2.960", "0.1.0", "x", "1.2.3.4")], [None] * 5,
         "  not places: a fifth beat in 4/4, 960 ticks, bar 0, words, four numbers")
    same(ticks.parse("3.2.100", m68), 8 + 0.5 + round(100 / 960, 9), "  in 6/8, 3.2.100")
    words.set_mode("producer")
    same(ticks.fine_words(4 * 4 + 1 + 12 / 960, m=m), "bar 5, beat 2, plus 12 ticks", "fine words: bar 5, beat 2, plus 12 ticks")
    same(ticks.fine_words(4 * 4 + 1, True, m), "Bar 5, beat 2", "  on the beat: no ticks")
    same(ticks.fine_words(8 + 1.5 + 1 / 960, m=m68), "bar 3, beat 2, plus 1 tick", "  in 6/8 the beat is the dotted quarter")
    words.set_mode("classical")
    same(ticks.fine_words(1 / 960, m=m), "measure 1, beat 1, plus 1 tick", "  classical words: measure")
    words.set_mode("producer")
    # The settings.
    same((ticks.load(), ticks.nudge_name(), ticks.bbt_on())[1:], ("quarter", False),
         "at first: a sixteenth note, positions in the song's words")
    same(ticks.step_nudge(1), "Nudge: an eighth of a beat, a thirty-second note.", "a finer nudge")
    for _ in range(2):
        ticks.step_nudge(1)
    same(ticks.step_nudge(1), "Nudge: 1 tick.", "  down to 1 tick")
    same(ticks.nudge_beats(), 1 / 960, "  1 tick is a 960th of a beat")
    # Then the times (audioedit.py): a grid step, 10 milliseconds, a sample.
    for _ in range(3):
        ticks.step_nudge(1)
    same(ticks.step_nudge(1), "Nudge: 1 sample, the finest there is.", "  and on to 1 sample")
    for _ in range(9):
        ticks.step_nudge(-1)
    same(ticks.step_nudge(-1), "Nudge: a beat, the coarsest there is.", "  up to a beat")
    ticks.set_nudge("10-ticks")
    ticks.set_bbt(True)
    ticks.save()
    ticks.set_nudge("beat")
    ticks.set_bbt(False)
    same(ticks.load(), {"bbt": True, "nudge": "10-ticks"}, "the nudge amount and positions are kept in their file")
    check(os.path.exists(ticks.settings_path()) and ticks.settings_path().startswith(os.environ["XDG_CONFIG_HOME"]),
          f"  in the scratch XDG_CONFIG_HOME: {ticks.settings_path()}")
    same(S.place_words(17.5, m=m), "5, 2, 480", "  with it on, every place is said as bars, beats and ticks")
    from sonastudio import notes as N
    same(N.place_words(17.5, m=m), "5, 2, 480", "  in the Notes list too")
    same(ticks.fine_words(17.5, m=m), "5, 2, 480", "  and in what the nudges say")
    ticks.set_bbt(False)
    same(S.place_words(17.5, m=m), "Bar 5 beat 2", "  off: as before")
    ticks.set_nudge("quarter")
    ticks.save()


# ----- micro edits -----

def clip_tests(S, clips, ticks, library, loops, tempo, parts, scratch):
    ticks.set_nudge("tick")
    song = S.Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 4, 0)     # bar 2, 4 bars
    same(song.tracks[0]["items"][0]["start"], 4, "a drum loop at bar 2")
    new, said = clips.move_by(song, 0, 5, 1)
    same(song.tracks[0]["items"][0]["start"], round(4 + 1 / 960, 9), "Period: a tick later")
    same(said, "Basic beat 1 tick later, now at bar 2, beat 1, plus 1 tick.", "  said exactly")
    check(near(new, 5 + 1 / 960, 1e-9), "  the playhead goes with it")
    ticks.set_nudge("sixteenth")
    clips.move_by(song, 0, new, -1)
    same(song.tracks[0]["items"][0]["start"], round(4 + 1 / 960 - 0.0625, 9), "  a sixteenth of a beat earlier")
    same(song.undo(), "Undid: move Basic beat a sixteenth of a beat earlier.", "  undone")
    song.undo()
    same(song.tracks[0]["items"][0]["start"], 4, "  and back where it was")
    ticks.set_nudge("beat")
    length = S.loop_beats(loops.BY_ID["drums-basic"])
    song.paste(loops.BY_ID["drums-basic"], 4 + length, 0)
    _n, said = clips.move_by(song, 0, 5, 1)
    check("in the way" in said and song.tracks[0]["items"][0]["start"] == 4, f"  not into the next clip: {said}")
    # With a tempo change and a change of time signature: places stay beats.
    song2 = S.Song()
    song2.tempos.set([{"beat": 8, "bpm": 60}], first=120)
    song2.set_meter(3, (3, 4))
    song2.paste(loops.BY_ID["drums-basic"], 8, 0)
    ticks.set_nudge("half")
    clips.move_by(song2, 0, 8, 1)
    same(song2.tracks[0]["items"][0]["start"], 8.5, "after a tempo change and in 3/4: half a beat later is beat 8.5")
    same(ticks.fine_words(8.5, m=song2.meter), "bar 3, beat 1, plus 480 ticks", "  said in the bar of 3/4")
    ticks.set_bbt(True)
    same(ticks.fine_words(8.5, m=song2.meter), "3, 1, 480", "  as bars, beats and ticks")
    ticks.set_bbt(False)
    # The song file keeps the ticks.
    ticks.set_nudge("tick")
    clips.move_by(song2, 0, 8.5, 1)
    p = os.path.join(scratch, "ticks.sona-song")
    song2.save(p)
    back = S.Song.load(p)
    same(back.tracks[0]["items"][0]["start"], round(8.5 + 1 / 960, 9), "the song file keeps a place to the tick")

    # Slip: a recorded loop that goes round.
    entry = library._ready(dict(loop_entry(9, beats=8)), "library")
    song3 = S.Song()
    song3.tempo = 120
    song3.paste(entry, 0, 0)
    ticks.set_nudge("quarter")
    said = clips.slip(song3, 0, 0, 1)
    loop = song3.tracks[0]["items"][0]["loop"]
    same(loop.get("cut"), {"round": 8, "from": 7.75}, "slip later: a recorded loop begins a quarter beat before its end")
    same(said, "Inside Loop 9: a quarter of a beat later. The clip stays at bar 1, beat 1.", "  said")
    clip = song3.engine_clip(song3.tracks[0]["items"][0], lambda lp: "/x.flac")
    check(near(clip["audio"]["offset"], 7.75 * 0.5) and clip["start"] == 0 and clip["audio"]["beats"] == 8,
          f"  the engine plays from 3.875 s into one time round: {clip['audio'].get('offset')}")
    clips.slip(song3, 0, 0, -1)
    same(song3.tracks[0]["items"][0]["loop"].get("cut"), None, "  and back: nothing is cut")
    clips.slip(song3, 0, 0, -1)
    same(song3.tracks[0]["items"][0]["loop"].get("cut"), {"round": 8, "from": 0.25}, "  earlier: begins 0.25 in")
    same(song3.undo().split(":")[0], "Undid", "  undone")
    # Slip: a sound played as it is (a recording).
    rec = {"kind": "audio", "source": "recording", "id": "rec:x", "name": "Take 1", "file": "x/take 1.wav",
           "sound": "audio-mine", "seconds": 4.0, "lead": 0.1, "beats": 8, "stretch": False, "gain_db": 0}
    song4 = S.Song()
    song4.tempo = 120
    song4.new_track("audio-mine")
    song4.tracks[0]["items"].append({"start": 0, "loop": rec})
    said = clips.slip(song4, 0, 0, 1)
    check("begins where its sound begins" in said, f"a recording can't come later than its sound begins: {said}")
    clips.slip(song4, 0, 0, -1)
    r = song4.tracks[0]["items"][0]["loop"]
    check(near(r["cut"]["from_seconds"], 0.125) and near(r["seconds"], 3.875),
          "  earlier: it begins 125 ms into its sound (a quarter beat at 120)")
    clips.slip(song4, 0, 0, 1)
    check("cut" not in song4.tracks[0]["items"][0]["loop"], "  and later again: back where it was")
    # Slip: notes go round.
    song5 = S.Song()
    song5.paste(loops.BY_ID["drums-basic"], 0, 0)
    before = [n["beat"] for n in song5.tracks[0]["items"][0]["loop"]["notes"]]
    ticks.set_nudge("beat")
    clips.slip(song5, 0, 0, 1)
    after = [n["beat"] for n in song5.tracks[0]["items"][0]["loop"]["notes"]]
    same(sorted(after), sorted(((b + 1) % length) for b in before), "slip notes: a beat later, the last beat comes round")

    # Trim.
    song6 = S.Song()
    song6.tempo = 120
    song6.paste(entry, 4, 0)
    ticks.set_nudge("half")
    new, said = clips.trim(song6, 0, 6, "start", 1)
    it = song6.tracks[0]["items"][0]
    check(it["start"] == 4.5 and it["loop"]["beats"] == 7.5 and it["loop"]["cut"] == {"round": 8, "from": 0.5},
          f"trim the start later: the clip begins half a beat later, what is heard stays: {it}")
    same(said, "Loop 9: its start half a beat later, it begins at bar 2, beat 1, plus 480 ticks.", "  said")
    clips.trim(song6, 0, 6, "start", -1)
    clips.trim(song6, 0, 6, "start", -1)
    it = song6.tracks[0]["items"][0]
    check(it["start"] == 3.5 and it["loop"]["beats"] == 8.5 and it["loop"]["cut"] == {"round": 8, "from": 7.5},
          f"  earlier than it was: it goes round, so the end of the loop is heard first: {it['loop'].get('cut')}")
    clip = song6.engine_clip(it, lambda lp: "/x.flac")
    check(clip["audio"]["beats"] == 8 and near(clip["length"], 8.5), "  the engine still goes round every 8 beats")
    ticks.set_nudge("beat")
    clips.trim(song6, 0, 6, "end", -1)
    same(song6.tracks[0]["items"][0]["loop"]["beats"], 7.5, "trim the end a beat earlier")
    clips.trim(song6, 0, 6, "end", 1)
    clips.trim(song6, 0, 6, "end", 1)
    same(song6.tracks[0]["items"][0]["loop"]["beats"], 9.5, "  and later, past where it was")
    for _ in range(6):
        song6.undo()
    it = song6.tracks[0]["items"][0]
    check(it["start"] == 4 and it["loop"]["beats"] == 8 and "cut" not in it["loop"], "  all undone")
    # Notes: trim the start earlier moves the notes with it.
    song7 = S.Song()
    song7.paste(loops.BY_ID["drums-basic"], 8, 0)
    first = min(n["beat"] for n in song7.tracks[0]["items"][0]["loop"]["notes"])
    clips.trim(song7, 0, 8, "start", -1)
    it = song7.tracks[0]["items"][0]
    check(it["start"] == 7 and S.loop_beats(it["loop"]) == length + 1 and
          min(n["beat"] for n in it["loop"]["notes"]) == first + 1,
          "a loop of notes begins a beat earlier; its notes stay where they were")
    ticks.set_nudge("quarter")
    s = clips.exact_words(song7, 0, 8)
    check(s.startswith("Playhead at bar 3, beat 1. Nudge: a quarter of a beat, a sixteenth note. Basic beat begins at "
                       f"bar 2, beat 4 and ends at {ticks.fine_words(8 + length, m=song7.meter)}."), f"Slash: {s}")

    # The Notes window, by the nudge amount.
    song8 = S.Song()
    song8.paste(loops.BY_ID["drums-basic"], 0, 0)
    edit = parts.Notes(song8, 0, song8.tracks[0]["items"][0])
    note = edit.current()
    at = note["beat"]
    ticks.set_nudge("tick")
    said = edit.nudge(1 / 960)
    check(near(note["beat"], at + 1 / 960, 1e-9) and said == "1 tick later, Bar 1, beat 1, plus 1 tick.",
          f"Notes: a note a tick later: {said}")
    ticks.set_nudge("10-ticks")
    old = note["length"]
    said = edit.stretch(10 / 960)
    check(near(note["length"], old + 10 / 960, 1e-9), f"  10 ticks longer: {said}")
    said = edit.put_at(ticks.parse("1.3.240", song8.meter))
    check(near(note["beat"], 2.25) and said == "Bar 1, beat 3, plus 240 ticks.", f"  put at 1.3.240: {said}")
    said = edit.put_at(99)
    same(said, "That is after the end of the part.", "  not past the end")
    said = edit.store()
    check(bool(said), "  one thing to undo when the window closes")
    same(song8.undo().startswith("Undid"), True, "  undone")
    ticks.set_nudge("quarter")


# ----- the analysis (numpy) -----

def analysis_tests(sona):
    import importlib.util
    import numpy as np
    spec = importlib.util.spec_from_file_location("lt", os.path.join(sona, "sona-studio", "tools", "loop-timing.py"))
    lt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lt)
    R = lt.RATE
    rng = np.random.default_rng(3)

    def drums(bpm, beats, late=0.0, tail=0.0):
        p = 60.0 / bpm
        n = int(round((beats * p + tail) * R))
        x = np.zeros(n)
        for k in range(beats * 2):
            i = int(round((late + k * p / 2) * R)) % n
            L = min(n - i, int(0.12 * R))
            tt = np.arange(L) / R
            kick = np.sin(2 * np.pi * 55 * tt * (1 + 2 * np.exp(-tt * 40))) * np.exp(-tt * 14)
            hat = rng.standard_normal(L) * np.exp(-tt * 80) * 0.3
            x[i:i + L] += (kick if k % 2 == 0 else hat)
        return x

    def played(x, bpm):
        """beats and file_bpm as library.beats_and_fit makes them."""
        sec = len(x) / R
        exact = sec * bpm / 60
        beats = max(1, round(exact))
        clean = abs(exact - beats) <= max(0.15, 0.01 * beats)
        return beats, (beats * 60 / sec if clean else bpm)

    for bpm in (90, 120, 140):
        x = drums(bpm, 16)
        r = lt.analyse(x, R, bpm, *played(x, bpm))
        check(r["class"] == "ok" and r["fix"] is None and abs(r["late_ms"]) < 3,
              f"a loop on the beat at {bpm}: {r['class']}, {r['late_ms']} ms")
    for bpm, late in ((120, 0.03), (100, 0.06), (140, 0.02)):
        x = drums(bpm, 16, late=late)
        r = lt.analyse(x, R, bpm, *played(x, bpm))
        check(r["class"] == "late" and r["fix"] and abs(r["fix"]["start"] - late) < 0.003,
              f"one that comes in {late * 1000:.0f} ms late at {bpm}: {r['class']}, start {r['fix'] and r['fix']['start']}")
    x = drums(120, 16, late=-0.025)
    r = lt.analyse(x, R, 120, *played(x, 120))
    check(r["class"] == "early" and r["fix"] and abs(r["fix"]["start"] + 0.025) < 0.003,
          f"one that comes in 25 ms early: {r['class']}, {r['fix']}")
    x = drums(116, 16)
    r = lt.analyse(x, R, 120, *played(x, 120))
    check(r["class"] == "tempo" and r["fix"] and abs(r["fix"]["file_bpm"] - 116) < 0.05 and r["fix"]["beats"] == 16,
          f"one at 116 said to be 120: {r['class']}, {r['fix']}, drift was {r['drift_ms']} ms")
    x = drums(120, 16, tail=0.6)
    r = lt.analyse(x, R, 120, *played(x, 120))
    check(r["class"] == "length" and r["fix"]["beats"] == 16 and abs(r["fix"]["file_bpm"] - 120) < 0.1,
          f"one with 0.6 s of tail after 16 beats (it went round after 17): {r['class']}, {r['fix']}")
    pad = np.sin(2 * np.pi * 220 * np.arange(8 * R) / R) * np.minimum(1, np.arange(8 * R) / (3 * R))
    r = lt.analyse(pad, R, 120, *played(pad, 120))
    same(r["class"], "uncertain", "a pad that swells, with no beat")
    noise = rng.standard_normal(8 * R) * 0.1
    r = lt.analyse(noise, R, 120, *played(noise, 120))
    same(r["class"], "uncertain", "noise")
    x = drums(120, 16, late=0.25)
    r = lt.analyse(x, R, 120, *played(x, 120))
    check(r["fix"] is None or abs(r["fix"]["start"]) < 0.003,
          f"one that begins half a beat in (on its off-beat): never moved by half a beat: {r['class']}, {r['fix']}")
    t = lt.table({1: {"class": "ok", "fix": None}, 2: {"class": "late", "fix": {"file_bpm": 120, "beats": 8, "start": 0.03}},
                  3: {"class": "uncertain", "fix": None}}, [{"fs_id": 1}, {"fs_id": 2}, {"fs_id": 3}])
    same((t["ok"], t["uncertain"], t["fixed"]), ([1], [3], {"2": {"file_bpm": 120, "beats": 8, "start": 0.03, "was": "late"}}),
         "the table it writes")


# ----- the engine -----

RATE = 44100


def clicks_wav(path, bpm, beats, late=0.0, tail=0.0):
    """A loop of clicks on each beat (a 1 kHz blip of 5 ms), the first
    "late" seconds after the start of the file (less than 0: the last one
    that much before the end, as a loop that comes in early)."""
    p = 60.0 / bpm
    n = int(round((beats * p + tail) * RATE))
    data = bytearray(n * 2)
    for k in range(beats):
        s0 = int(round((late + k * p) * RATE)) % n
        for i in range(220):
            if s0 + i < n:
                v = int(30000 * math.sin(2 * math.pi * 1000 * i / RATE) * (1 - i / 220))
                struct.pack_into("<h", data, (s0 + i) * 2, v)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(data))
    return n / RATE


def hits(path, threshold=0.15, quiet=0.1):
    with wave.open(path) as w:
        ch, rate = w.getnchannels(), w.getframerate()
        d = w.readframes(w.getnframes())
    s = struct.unpack(f"<{len(d) // 2}h", d)
    mono = [max(abs(s[i]), abs(s[i + 1])) / 32768 for i in range(0, len(s) - 1, 2)] if ch == 2 else [abs(v) / 32768 for v in s]
    out, last = [], -10.0
    for i, v in enumerate(mono):
        if v > threshold and i / rate - last > quiet:
            out.append(i / rate)
            last = i / rate
        elif v > threshold:
            last = i / rate
    return out


def engine_tests(sona, studio):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import clips, library, song as S, ticks
    from sonastudio.engine import Engine
    scratch = tempfile.mkdtemp(prefix="studio-timing-engine-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
           "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
           "XDG_DATA_HOME": os.path.join(scratch, "data"), "XDG_CACHE_HOME": os.path.join(scratch, "cache"),
           "SONA_STUDIO_AUDIO": "null", "SONA_STUDIO_PLUGIN_PATH": ""}
    os.environ["XDG_CONFIG_HOME"] = env["XDG_CONFIG_HOME"]
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env,
                    stderr=open(os.path.join(scratch, "engine.log"), "w"))
    check(engine.ready.wait(60) and not engine.gone, "the engine starts")
    lib = os.path.join(scratch, "lib")
    os.makedirs(lib)
    cases = [  # (name, file's own tempo, late, tempo it was given, correction)
        ("late", 120.0, 0.04, 120.0, {"file_bpm": 120.0, "beats": 8, "start": 0.04}),
        ("early", 120.0, -0.03, 120.0, {"file_bpm": 120.0, "beats": 8, "start": -0.03}),
        ("tempo", 116.0, 0.0, 120.0, {"file_bpm": 116.0, "beats": 8, "start": 0.0}),
    ]
    for name, own, late, given, fix in cases:
        path = os.path.join(lib, f"{name}.wav")
        seconds = clicks_wav(path, own, 8, late)
        exact = seconds * given / 60
        beats = max(1, round(exact))
        clean = abs(exact - beats) <= max(0.15, 0.01 * beats)
        base = {"id": f"t-{name}", "name": name, "kind": "audio", "source": "library", "file": f"{name}.wav",
                "sound": "audio-drums", "category": "Drums", "bpm": given, "beats": beats,
                "file_bpm": beats * 60 / seconds if clean else given, "bars": beats / 4, "stretch": True,
                "gain_db": 0.0, "seconds": seconds, "key": None, "timing": "x"}
        after = dict(base, file_bpm=fix["file_bpm"], beats=fix["beats"], bars=fix["beats"] / 4)
        if fix["start"]:
            after["start"] = fix["start"]
        resolve = library.resolver(lib)
        for tempo in (90, 120, 140):
            errs = {}
            for when, loop in (("before", base), ("after", after)):
                song = S.Song()
                song.tempo = tempo
                song.follow_key = False
                song.paste(loop, 0, 0, times=2)
                r = engine.call("song", timeout=120, bpm=tempo, tracks=song.engine_tracks("", "", resolve))
                out = os.path.join(scratch, f"{name}-{tempo}-{when}.wav")
                engine.call("render", timeout=300, path=out, start=0, end=16, tail=0)
                p = 60.0 / tempo
                # (A stretched sound may leave a trace of the next time
                # round right at the end of the song: only what is inside it.)
                got = [h for h in hits(out) if h < 16 * p - 0.005]
                e = [abs(h - round(h / p) * p) * 1000 for h in got]
                errs[when] = (max(e) if e else 999.0, len(got), r.get("problems"))
            b, a = errs["before"], errs["after"]
            check(a[0] <= 4.0 and a[1] == 16 and b[0] >= 10.0,
                  f"a loop that was {name} at {tempo}: every click of it within {a[0]:.1f} ms of the beat once put "
                  f"right ({a[1]} of 16), {b[0]:.1f} ms off before")
    # A slipped clip begins at the sample expected.
    path = os.path.join(lib, "on.wav")
    seconds = clicks_wav(path, 120.0, 8)
    loop = {"id": "t-on", "name": "On", "kind": "audio", "source": "library", "file": "on.wav", "sound": "audio-drums",
            "category": "Drums", "bpm": 120.0, "beats": 8, "file_bpm": 120.0, "bars": 2, "stretch": True,
            "gain_db": 0.0, "seconds": seconds, "key": None, "timing": "checked"}
    song = S.Song()
    song.tempo = 120
    song.paste(loop, 4, 0)
    engine.call("song", timeout=120, bpm=120, tracks=song.engine_tracks("", "", library.resolver(lib)))
    out = os.path.join(scratch, "unslipped.wav")
    engine.call("render", timeout=300, path=out, start=0, end=12, tail=0)
    got = hits(out)
    lag = got[0] - 2.0 if got else 0.0       # where a click is found, after where it begins
    check(got and abs(lag) * RATE <= 4, f"a clip at bar 2: its first click at {got[0] if got else None} s")
    ticks.set_nudge("tick")
    for _ in range(96):
        clips.slip(song, 0, 4, 1)        # 96 ticks: a tenth of a beat, 50 ms at 120
    r = engine.call("song", timeout=120, bpm=120, tracks=song.engine_tracks("", "", library.resolver(lib)))
    out = os.path.join(scratch, "slip.wav")
    engine.call("render", timeout=300, path=out, start=0, end=12, tail=0)
    got = hits(out)
    want = 2.0 + 0.05 + lag
    check(got and abs(got[0] - want) * RATE <= 1, f"a clip slipped 96 ticks later: its first click at "
                                                   f"{got[0] if got else None} s ({want:.6f} s, within a sample)")
    ticks.set_nudge("half")
    clips.trim(song, 0, 4, "start", 1)
    engine.call("song", timeout=120, bpm=120, tracks=song.engine_tracks("", "", library.resolver(lib)))
    engine.call("render", timeout=300, path=out, start=0, end=12, tail=0)
    got = hits(out)
    check(got and abs(got[0] - 2.55 - lag) * RATE <= 1, f"  its start trimmed half a beat later: the first click is the "
                                                  f"one at 2.55 s: {got[0] if got else None}")
    engine.close()


def main():
    args = sys.argv[1:]
    if args and args[0] == "--analysis":
        analysis_tests(args[1])
    elif args and args[0] == "--engine":
        setup(args[1])
        engine_tests(args[1], args[2])
    else:
        sona = args[0] if args else os.path.join(os.path.dirname(__file__), "..")
        scratch = setup(sona)
        from sonastudio import clips, library, loops, meter, parts, tempo, ticks, words
        from sonastudio import song as S
        words.set_mode("producer")
        table_tests(library)
        correction_tests(library, S, scratch)
        tick_tests(ticks, meter, S, words)
        clip_tests(S, clips, ticks, library, loops, tempo, parts, scratch)
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
