#!/usr/bin/env python3
"""checks/studio-audioedit-test.py: Sona Studio's audio editing (sona-studio/
sonastudio/audioedit.py, the micro edits by 10 milliseconds, a sample and a
grid step in ticks.py and clips.py; the engine's side in engine/main.cpp:
runStretch's changes of the sound, fade shapes, file_scan).

    python3 checks/studio-audioedit-test.py SONA
        the model, no engine and no window (part of the programs check):
        trimming to the playhead, nudging by a time, fade shapes,
        crossfades and how the engine is given them, a clip's volume
        typed, backwards (and forwards again, exactly as it was), phase,
        mono, pitch, stretching to the tempo and to bars, strip silence,
        peaks, sound files brought in, bounce, freeze, the song file, undo
    python3 checks/studio-audioedit-test.py --engine SONA STUDIO
        with the real engine and no sound card: each change heard in a
        rendered sound file (backwards sample for sample, phase turned
        round, both sides as one, an octave up, twice as long, fade shapes
        by their level half way, a crossfade with no gap and no bump, the
        scan's stretches of sound and peaks, strip silence, a frozen track
        that sounds as it did) (part of the "studio" check)
"""

import json
import math
import os
import struct
import sys
import tempfile
import wave

failures = 0
passes = 0


def check(ok, what):
    global failures, passes
    if ok:
        passes += 1
    else:
        failures += 1
    print(("ok   " if ok else "FAIL ") + what, flush=True)


def finish():
    print(f"{passes} passed, {failures} failed" if failures else f"all {passes} passed")
    return 1 if failures else 0


def load(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    sys.dont_write_bytecode = True
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="studio-aed-config-")


# ----- sound files -----

RATE = 48000


def write_wav(path, sides, rate=RATE):
    """sides: [[float]] (one or two), written as 24-bit."""
    n = len(sides[0])
    with wave.open(path, "wb") as w:
        w.setnchannels(len(sides))
        w.setsampwidth(3)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            for side in sides:
                v = max(-1.0, min(1.0, side[i]))
                frames += struct.pack("<i", int(round(v * 8388607)))[:3]
        w.writeframes(bytes(frames))


def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(frames)
    full = float(1 << (8 * width - 1))
    step = width * channels
    sides = [[int.from_bytes(data[i + c * width:i + (c + 1) * width], "little", signed=True) / full
              for i in range(0, len(data), step)] for c in range(channels)]
    return {"rate": rate, "channels": channels, "sides": sides, "seconds": frames / rate}


def rms_db(side, a, b, rate):
    part = side[int(a * rate):int(b * rate)]
    if not part:
        return -200.0
    r = math.sqrt(sum(x * x for x in part) / len(part))
    return 20 * math.log10(r) if r > 0 else -200.0


def zero_hz(side, a, b, rate):
    part = side[int(a * rate):int(b * rate)]
    crossings = sum(1 for x, y in zip(part, part[1:]) if (x < 0) != (y < 0))
    return crossings / 2 / max(1e-9, b - a)


def test_sound(seconds=2.0, rate=RATE):
    """Not the same backwards: a 440 Hz tone from 0.1 to 0.6 s growing
    louder, silence, a 880 Hz burst from 1.2 to 1.4 s; the right side half
    as loud as the left."""
    left = []
    for i in range(int(seconds * rate)):
        t = i / rate
        v = 0.0
        if 0.1 <= t < 0.6:
            v = 0.2 + 0.6 * (t - 0.1) / 0.5
            v *= math.sin(2 * math.pi * 440 * t)
        elif 1.2 <= t < 1.4:
            v = 0.5 * math.sin(2 * math.pi * 880 * t)
        left.append(v)
    return [left, [x * 0.5 for x in left]]


# ----- the model -----

def model_tests(sona):
    load(sona)
    from sonastudio import audioedit as ae, clips, recordings, ticks, song as song_mod
    from sonastudio import tempo as tempos
    Song = song_mod.Song

    def rec_loop(name="Take 1", seconds=8.0, lead=0.25, tempo=120, file="take 1.wav"):
        return recordings.take_loop(1, file, {"seconds": seconds, "lead": lead}, tempo) | {"name": name}

    def song_with(loop, start=4.0, tempo=120):
        s = Song()
        s.tempo = tempo
        t = s.new_track(recordings.SOUND)
        t["items"].append({"start": start, "loop": loop})
        return s

    # ----- the nudge amount: a grid step, 10 milliseconds, a sample -----
    ticks.set_nudge("10-ms")
    s = song_with(rec_loop())
    beat, words = clips.move_by(s, 0, 5.0, 1)
    it = s.tracks[0]["items"][0]
    check(abs(tempos.span(s.tempos, 4.0, 0, it["start"] - 4.0) - 0.010) < 1e-9 and "10 milliseconds later" in words,
          f"Period with the nudge at 10 milliseconds moves the clip 10 ms later, not to a tick ({words})")
    ticks.set_nudge("sample")
    clips.move_by(s, 0, it["start"] + 0.5, -1)
    check(abs((it["start"] - 4.0) * 0.5 - (0.010 - 1 / 48000)) < 1e-9,
          "  by a sample back: one 48,000th of a second earlier")
    s.undo()
    s.undo()
    check(s.tracks[0]["items"][0]["start"] == 4.0, "  both undone")
    words = clips.trim(s, 0, 5.0, "start", 1)[1]
    check("1 sample later" in words, f"  trimming by a sample says so ({words})")
    s.undo()
    ticks.set_nudge("grid")
    s.grid = {"grid": "1/8"}
    _b, words = clips.move_by(s, 0, 5.0, 1)
    check(abs(s.tracks[0]["items"][0]["start"] - 4.5) < 1e-9 and "a grid step, an eighth note" in words,
          f"  a grid step is the song's grid, here an eighth note ({words})")
    s.undo()
    check(ticks.step_nudge(1) .startswith("Nudge: 10 milliseconds") and ticks.step_nudge(1).startswith("Nudge: 1 sample")
          and "finest" in ticks.step_nudge(1), "Alt+Period goes on from a tick to the grid, 10 ms and a sample")
    ticks.set_nudge("quarter")
    check(ticks.nudge_beats() == 0.25 and not ticks.timed(), "  the musical amounts are as they were")

    # ----- trim to the playhead -----
    s = song_with(rec_loop())
    _p, words = ae.trim_to(s, 0, 5.0, "start")
    it = s.tracks[0]["items"][0]
    check(it["start"] == 5.0 and abs(it["loop"]["cut"]["from_seconds"] - 0.5) < 1e-6
          and "starts 500 milliseconds later" in words,
          f"Alt+[ trims the start to the playhead; the sound stays in place ({words})")
    _p, words = ae.trim_to(s, 0, 7.0, "end")
    check(abs(s.item_end(it) - 7.0) < 1e-6 and "ends" in words and it["loop"]["cut"].get("end"),
          f"Alt+] trims the end ({words})")
    _p, words = ae.trim_to(s, 0, 5.0, "start")
    check(_p is None and "begins" in words, "  at the start already: said, nothing changed")
    s.undo()
    s.undo()
    check(s.tracks[0]["items"][0]["start"] == 4.0 and "cut" not in s.tracks[0]["items"][0]["loop"], "  undone")

    # ----- fade shapes -----
    s = song_with(rec_loop())
    clips.set_fade(s, 0, 4.0, "fade_in", 1.0)
    _p, words = ae.set_shape(s, 0, 4.0, "fade_in", "s")
    eng = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"][0]["audio"]
    check(eng.get("fade_in_shape") == "s" and eng.get("fade_in") and "S-curve" in words,
          f"a fade in shaped as an S-curve goes to the engine ({words})")
    ae.set_shape(s, 0, 4.0, "fade_out", "slow")
    eng = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"][0]["audio"]
    check(eng.get("fade_out_shape") == "convex", "  a fade out slow at first is convex")
    _p, words = ae.set_shape(s, 0, 4.0, "fade_out", "slow")
    check(_p is None and "already" in words, "  the same again: said, nothing changed")
    clips.step_volume(s, 0, 4.0, 1)
    check(s.tracks[0]["items"][0]["loop"]["clip"].get("fade_in_shape") == "s",
          "  a change of the clip's volume keeps the shapes")

    # ----- crossfades -----
    s = song_with(rec_loop(seconds=8.0))
    clips.split(s, 0, 8.0)
    _p, words = ae.set_xfade(s, 0, 8.0, 20)
    check("crossfades into" in words and "20 milliseconds" in words, f"a crossfade of 20 ms at the split ({words})")
    cl = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"]
    left, right = cl[0], cl[1]
    tm = s.tempos
    l_end = tm.seconds_at(left["start"] + left["length"])
    r_start = tm.seconds_at(right["start"])
    check(abs(l_end - tm.seconds_at(8.0) - 0.010) < 1e-6 and abs(tm.seconds_at(8.0) - r_start - 0.010) < 1e-6,
          f"  the two overlap by 10 ms either side of the join ({(l_end - r_start) * 1000:.1f} ms)")
    check(abs(left["audio"]["fade_out"] - 0.02) < 1e-6 and abs(right["audio"]["fade_in"] - 0.02) < 1e-6
          and "fade_out_shape" not in left["audio"] and "fade_in_shape" not in right["audio"],
          "  and fade evenly over the overlap")
    check(abs(right["audio"]["offset"] - (0.25 + 2.0 - 0.010)) < 1e-6,
          f"  the second begins 10 ms sooner in its sound ({right['audio'].get('offset')})")
    s2 = song_with(rec_loop())
    s2.tracks[0]["items"].append({"start": 24.0, "loop": rec_loop("Take 2")})
    _p, words = ae.set_xfade(s2, 0, 24.0, 20)
    check(_p is None and "does not touch" in words, "  clips that do not touch: said why")
    _p, words = ae.set_xfade(s, 0, 8.0, 0)
    check("No crossfade" in words and "xfade" not in (s.tracks[0]["items"][1]["loop"].get("clip") or {}),
          "  0 takes it away")

    # ----- a clip's volume typed -----
    s = song_with(rec_loop())
    _p, words = ae.set_gain(s, 0, 4.0, 4.5)
    check(clips.settings(s.tracks[0]["items"][0]["loop"])["db"] == 4.5 and "4.5 decibels louder" in words,
          f"its own volume typed in decibels ({words})")
    _p, words = ae.set_gain(s, 0, 4.0, 99)
    check(clips.settings(s.tracks[0]["items"][0]["loop"])["db"] == 24, "  kept within its limits")

    # ----- backwards -----
    lp = rec_loop(seconds=8.0, lead=0.25)
    s = song_with(lp)
    clips.split(s, 0, 6.0)          # two pieces: the second begins 1 s in
    first_before = json.dumps(s.tracks[0]["items"][1]["loop"], sort_keys=True)
    _p, words = ae.reverse(s, 0, 7.0, file_seconds=8.5)
    back = s.tracks[0]["items"][1]["loop"]
    # The piece played the file from 1.25 to 8.25 s (its lead 0.25, cut 1 s
    # in); in an 8.5 s file played backwards that is from 0.25 s on.
    check(back["clip"]["reverse"] and back["lead"] == 0 and abs(back["cut"]["from_seconds"] - 0.25) < 1e-6
          and back["cut"].get("end") and "backwards" in words,
          f"a piece plays backwards; its place counted in the backwards file ({back.get('cut')})")
    eng = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"][1]["audio"]
    check(eng.get("reverse") is True and abs(eng.get("offset", 0) - 0.25) < 1e-6,
          "  the engine is told to play it backwards from there")
    _p, words = ae.reverse(s, 0, 7.0, file_seconds=8.5)
    check(json.dumps(s.tracks[0]["items"][1]["loop"], sort_keys=True) == first_before and "forwards" in words,
          "  reversed again it is exactly as it was")
    _p, words = ae.reverse(s, 0, 7.0, file_seconds=None)
    check(_p is None and "measured" in words, "  without the file's length: said, nothing changed")
    whole = song_with(rec_loop(seconds=8.0, lead=0.25))
    ae.reverse(whole, 0, 4.0, file_seconds=8.25)
    wl = whole.tracks[0]["items"][0]["loop"]
    ae.trim_to(whole, 0, 6.0, "end")
    check(abs(wl["seconds"] - 8.0) < 1e-6 and whole.tracks[0]["items"][0]["loop"]["clip"]["reverse"],
          "  a backwards clip trims like any other")
    clips.as_it_came(whole, 0, 4.0)
    check(whole.tracks[0]["items"][0]["loop"].get("clip") == {"reverse": True},
          "  As it came keeps it backwards (its places are counted so)")

    # ----- phase, mono, pitch -----
    s = song_with(rec_loop())
    ae.toggle(s, 0, 4.0, "invert")
    _p, words = ae.toggle(s, 0, 4.0, "mono")
    ae.step_pitch(s, 0, 4.0, 100)
    _p, pwords = ae.step_pitch(s, 0, 4.0, 10)
    eng = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"][0]["audio"]
    check(eng.get("invert") and eng.get("mono") and abs(eng.get("semitones") - 1.1) < 1e-9,
          f"phase, mono and pitch go to the engine ({eng.get('semitones')} semitones)")
    check(pwords.endswith("1 semitone and 10 cents higher.") and "mono" in words,
          f"  said in plain words ({pwords})")
    ae.set_pitch(s, 0, 4.0, -5000)
    check(ae.own(s.tracks[0]["items"][0]["loop"])["pitch"] == -2400, "  two octaves down at most")
    check(ae.pitch_words(-1200) == "12 semitones lower" and ae.pitch_words(0) == "at its own pitch",
          "  pitch words")
    loopish = {"kind": "audio", "name": "Beat", "file": "x.flac", "file_bpm": 100, "beats": 8, "stretch": True,
               "source": "library", "key": None}
    s3 = Song()
    s3.tempo = 120
    s3.tracks.append({"id": "t9", "name": "L", "sound": "audio-drums", "mute": False, "solo": False, "volume": 0,
                      "instrument": None, "effects": [], "items": [{"start": 0.0, "loop": loopish}]})
    ae.step_pitch(s3, 0, 0.0, -300)
    eng = s3.engine_clip(s3.tracks[0]["items"][0], lambda lp: "/x/loop.flac")["audio"]
    check(abs(eng["semitones"] + 3.0) < 1e-9 and "ratio" not in eng, "  a recorded loop moved too, still following the tempo")
    _p, words = ae.stretch_to_beats(s3, 0, 0.0, 16)
    check(_p is None and "follows the song's tempo" in words, "  a loop that follows the tempo is not stretched by hand")

    # ----- stretching -----
    s = song_with(rec_loop(seconds=6.0, lead=0.2, tempo=100), tempo=120)
    s.tracks[0]["items"][0]["loop"]["tempo"] = 100
    _p, words = ae.stretch_to_tempo(s, 0, 4.0)
    lp = s.tracks[0]["items"][0]["loop"]
    check(abs(lp["ratio"] - 100 / 120) < 1e-6 and abs(lp["seconds"] - 5.0) < 1e-6 and abs(lp["lead"] - 0.2 * 100 / 120) < 1e-6
          and lp["tempo"] == 120 and "from 100 to 120" in words,
          f"recorded at 100, stretched to the song's 120: shorter, its lead too ({words})")
    eng = s.engine_tracks("", "", resolve=lambda lp: "/x/take.wav")[0]["clips"][0]["audio"]
    check(abs(eng.get("ratio", 0) - 100 / 120) < 1e-6, "  the engine is told the stretch")
    _p, words = ae.stretch_to_tempo(s, 0, 4.0)
    check(_p is None and "already" in words, "  at the tempo already: said")
    _p, words = ae.stretch_to_beats(s, 0, 4.0, 16)
    lp = s.tracks[0]["items"][0]["loop"]
    check(abs(s.item_end(s.tracks[0]["items"][0]) - 20.0) < 1e-3 and abs(lp["seconds"] - 8.0) < 1e-3,
          f"  to 4 bars: 16 beats long, 8 seconds ({words})")
    _p, words = ae.stretch_to_beats(s, 0, 4.0, 400)
    check(_p is None and ("four times" in words or "last bar" in words or "in the way" in words),
          f"  too far: said why ({words})")
    s.undo()
    s.undo()
    check(ae.ratio_of(s.tracks[0]["items"][0]["loop"]) == 1.0, "  undone")
    nt = song_with(rec_loop())
    nt.tracks[0]["items"][0]["loop"]["tempo"] = None
    _p, words = ae.stretch_to_tempo(nt, 0, 4.0)
    check(_p is None and "no tempo" in words, "  a sound with no tempo of its own: said to use bars")

    # ----- strip silence -----
    s = song_with(rec_loop(seconds=8.0))
    _p, words = ae.strip(s, 0, 4.0, [(0.5, 1.5), (3.0, 3.5), (6.0, 7.9)])
    items = s.tracks[0]["items"]
    check(len(items) == 3 and "is now 3 clips" in words, f"strip silence makes a clip of each sound ({words})")
    starts = [s.tempos.seconds_at(i["start"]) - s.tempos.seconds_at(4.0) for i in items]
    check(abs(starts[0] - (0.5 - ae.PAD_BEFORE)) < 1e-6 and abs(starts[1] - (3.0 - ae.PAD_BEFORE)) < 1e-6,
          "  each begins a little before its sound")
    cuts = [i["loop"]["cut"]["from_seconds"] for i in items]
    check(abs(cuts[0] - (0.5 - ae.PAD_BEFORE)) < 1e-6, "  and plays its sound from there")
    _p, words = ae.strip(s, 0, s.tracks[0]["items"][0]["start"] + 0.01, [(0.0, 99.0)])
    check(_p is None and "no silence" in words, "  a clip with no silence that long is kept")
    s.undo()
    check(len(s.tracks[0]["items"]) == 1, "  undone: one clip again")
    _p, words = ae.strip(s, 0, 4.0, [])
    check(_p is None and "silent throughout" in words, "  all silent: kept, and said")

    # ----- peaks -----
    s = song_with(rec_loop())
    it = s.tracks[0]["items"][0]
    peaks = ae.peaks_in_song(s, it, [[0.1, -20], [0.75, -3], [2.0, -6], [9.9, -1]], 3.5)
    check(len(peaks) == 2 and abs(peaks[0][0] - 5.0) < 1e-6, f"peaks rendered from beat 3.5 land in the clip ({peaks})")
    check(ae.next_peak(peaks, 4.0, 1)[0] == peaks[0][0] and ae.next_peak(peaks, peaks[0][0], 1) == peaks[1]
          and ae.next_peak(peaks, peaks[0][0], -1) is None, "  next and previous peak")
    check(ae.loudest(peaks)[1] == -3 and ae.level_words(-3) == "3 decibels below full level",
          "  the loudest, in words")

    # ----- sound files brought in -----
    s = Song()
    s.tempo = 120
    s.new_track("electric-piano")
    idx, words = ae.import_files(s, 0, 8.0, [("Vocal", "My song/Vocal.wav", 4.0)])
    check(idx == 1 and s.tracks[1]["name"] == "Vocal" and s.tracks[1]["items"][0]["start"] == 8.0
          and s.tracks[1]["items"][0]["loop"]["beats"] == 8 and "Brought in Vocal" in words,
          f"a sound file at the playhead, on a new track from a notes track ({words})")
    idx, words = ae.import_files(s, 1, 16.0, [("Vocal 2", "My song/Vocal 2.wav", 2.0)])
    check(idx == 1 and len(s.tracks[1]["items"]) == 2, "  onto the track you are on when it is one of recorded sound")
    idx, words = ae.import_files(s, 1, 0.0, [("Drums", "a/Drums.wav", 4), ("Bass", "a/Bass.wav", 4),
                                             ("Vocal", "a/Vocal.wav", 4)])
    names = [t["name"] for t in s.tracks[-3:]]
    check(names == ["Drums", "Bass", "Vocal 2"] and all(t["items"][0]["start"] == 0.0 for t in s.tracks[-3:])
          and "3 sound files" in words, f"  several stems each on a new track, lined up ({names})")
    s.undo()
    check(len(s.tracks) == 2, "  undone at once")
    folder = tempfile.mkdtemp(prefix="studio-aed-names-")
    open(os.path.join(folder, "Vocal.wav"), "w").close()
    check(ae.unique_name(folder, "Vocal", ".wav") == "Vocal 2.wav", "  a name already there gets a number")

    # ----- bounce and freeze -----
    s = Song()
    s.tempo = 120
    t = s.new_track("electric-piano")
    t["volume"] = -3
    t["pan"] = 20
    from sonastudio import loops
    s.paste(loops.BY_ID[next(iter(loops.BY_ID))], 0, 0) if False else None
    t["items"].append({"start": 4.0, "loop": {"name": "Chords", "bars": 2, "notes": [], "id": "x", "sound": "electric-piano"}})
    idx, words = ae.bounce(s, 0, "Song/Electric piano bounced.wav", 4.0, 4.0)
    b = s.tracks[1]
    check(idx == 1 and b["name"] == "Electric piano bounced" and b["volume"] == -3 and b["pan"] == 20
          and s.tracks[0]["mute"] and b["items"][0]["start"] == 4.0 and "muted" in words,
          f"bounce in place: a new track below, the same volume and pan, the track muted ({words})")
    s.undo()
    check(len(s.tracks) == 1 and not s.tracks[0]["mute"], "  undone")
    _i, words = ae.freeze(s, 0, "Song/Electric piano frozen.wav", 4.5, 4.0)
    check(ae.is_frozen(s.tracks[0]) and "frozen" in s.track_words(s.tracks[0]) and "F again" in words,
          f"freeze ({words})")
    et = s.engine_tracks("", "", resolve=lambda lp: "/x/" + lp["file"])[0]
    check(et["sound"] == {"kind": "audio"} and et["effects"] == [] and len(et["clips"]) == 1
          and et["clips"][0]["audio"]["file"].endswith("frozen.wav") and et["clips"][0]["start"] == 4.0
          and et["gain_db"] == -3, "  the engine plays the frozen file, with no instrument or effects")
    path = os.path.join(tempfile.mkdtemp(prefix="studio-aed-song-"), "F.sona-song")
    s.save(path)
    again = Song.load(path)
    check(again.tracks[0].get("frozen", {}).get("file") == "Song/Electric piano frozen.wav",
          "  kept in the song file")
    _i, words = ae.unfreeze(s, 0)
    check(not ae.is_frozen(s.tracks[0]) and "unfrozen" in words, "  unfreeze")
    _i, words = ae.unfreeze(s, 0)
    check(_i is None and "not frozen" in words, "  unfreezing what is not frozen: said")

    # ----- the song file keeps edited clips -----
    s = song_with(rec_loop())
    ae.trim_to(s, 0, 4.1, "end")       # a clip shorter than a beat
    ae.toggle(s, 0, 4.0, "mono")
    ae.set_shape(s, 0, 4.0, "fade_in", "fast")
    path = os.path.join(tempfile.mkdtemp(prefix="studio-aed-song-"), "E.sona-song")
    s.save(path)
    again = Song.load(path)
    lp = again.tracks[0]["items"][0]["loop"] if again.tracks[0]["items"] else {}
    check(ae.own(lp).get("mono") and ae.own(lp).get("fade_in_shape") == "fast" and abs(lp.get("beats", 0) - 0.1) < 1e-6,
          "a clip shorter than a beat, and its changes, come back from the song file")
    check("Edited: in mono" in clips.describe(lp), "  I tells what was changed")
    return finish()


# ----- with the engine -----

def engine_tests(sona, studio):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    sys.dont_write_bytecode = True
    from sonastudio import audioedit as ae, clips, library, recordings as rec
    from sonastudio import song as song_mod
    from sonastudio.engine import Engine
    Song = song_mod.Song
    scratch = tempfile.mkdtemp(prefix="studio-aed-engine-")
    folder = os.path.join(scratch, "Recordings")
    os.makedirs(os.path.join(folder, "S"))
    resolve = rec.resolver(library.resolver(os.path.join(scratch, "no-library"), None), folder)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
           "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": scratch + "/config", "XDG_DATA_HOME": scratch + "/data",
           "XDG_CACHE_HOME": scratch + "/cache", "SONA_STUDIO_AUDIO": "null"}
    log = open(os.path.join(scratch, "engine.log"), "a")
    e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log)
    check(e.ready.wait(60) and not e.gone, "the engine starts")
    src = test_sound()
    write_wav(os.path.join(folder, "S", "take 1.wav"), src)
    tempo = 120

    def song_of(seconds=2.0, start=4.0):
        s = Song()
        s.tempo = tempo
        t = s.new_track(rec.SOUND)
        lp = rec.take_loop(1, "S/take 1.wav", {"seconds": seconds, "lead": 0.0}, tempo)
        t["items"].append({"start": start, "loop": lp})
        return s

    n = [0]

    def render(s, start=4.0, end=8.0):
        r = e.call("song", timeout=120, bpm=s.tempo, tempos=s.engine_tempos(), master_db=0.0,
                   tracks=s.engine_tracks("", "", resolve), meter=s.meter.engine())
        if not r.get("ok"):
            print("   song:", r)
        n[0] += 1
        out = os.path.join(scratch, f"r{n[0]}.wav")
        rr = e.call("render", timeout=300, path=out, start=start, end=end, tail=0, bits=24, rate=48000)
        if not rr.get("ok"):
            print("   render:", rr)
            return None
        return read_wav(out)

    plain = render(song_of())
    L = plain["sides"][0]
    check(plain is not None and rms_db(L, 0.1, 0.6, RATE) > -20 and rms_db(L, 0.7, 1.1, RATE) < -80,
          "a recording renders as it is (sound, then silence)")
    # The level the song gives it: the plain render against the source.
    ratio = max(abs(x) for x in L[:RATE]) / max(abs(x) for x in src[0][:RATE])

    # Backwards, sample for sample.
    s = song_of()
    ae.reverse(s, 0, 4.0, file_seconds=2.0)
    w = render(s)
    R = w["sides"][0]
    srcrev = list(reversed(src[0]))
    diff = max(abs(R[i] - srcrev[i] * ratio) for i in range(0, 2 * RATE - 10, 7))
    check(diff < 0.002, f"backwards: the sound reversed, sample for sample (at most {diff:.5f} apart)")
    # Phase turned round.
    s = song_of()
    ae.toggle(s, 0, 4.0, "invert")
    w = render(s)
    diff = max(abs(w["sides"][0][i] + L[i]) for i in range(0, 2 * RATE - 10, 7))
    check(diff < 0.002, f"phase inverted: every sample turned round ({diff:.5f})")
    # Both sides as one.
    s = song_of()
    ae.toggle(s, 0, 4.0, "mono")
    w = render(s)
    l, r = w["sides"]
    same = max(abs(a - b) for a, b in zip(l[:2 * RATE:5], r[:2 * RATE:5]))
    before = max(abs(a - b) for a, b in zip(plain["sides"][0][:2 * RATE:5], plain["sides"][1][:2 * RATE:5]))
    check(same < 0.002 and before > 0.05, f"mono: both sides the same ({same:.5f}; {before:.3f} before)")
    # An octave higher, the same length.
    s = song_of()
    ae.set_pitch(s, 0, 4.0, 1200)
    w = render(s)
    hz = zero_hz(w["sides"][0], 0.25, 0.5, RATE)
    check(abs(hz - 880) < 25 and rms_db(w["sides"][0], 0.7, 1.1, RATE) < -40,
          f"an octave up: 440 Hz is heard at {hz:.0f} Hz, its silence still where it was")
    # Twice as long.
    s = song_of()
    ae.stretch_to_beats(s, 0, 4.0, 8)
    w = render(s, 4.0, 14.0)
    hz = zero_hz(w["sides"][0], 0.5, 1.0, RATE)
    loud = rms_db(w["sides"][0], 2.45, 2.75, RATE)
    check(abs(hz - 440) < 15 and loud > -20 and rms_db(w["sides"][0], 1.5, 2.2, RATE) < -40,
          f"stretched to twice as long: the same pitch ({hz:.0f} Hz), the burst at 2.4 s, not 1.2 s")
    # Fade shapes: the level half way through a fade in.
    steady = os.path.join(folder, "S", "steady.wav")
    write_wav(steady, [[0.5 * math.sin(2 * math.pi * 300 * i / RATE) for i in range(4 * RATE)]])

    def faded(shape):
        s = Song()
        s.tempo = tempo
        t = s.new_track(rec.SOUND)
        t["items"].append({"start": 4.0, "loop": rec.take_loop(1, "S/steady.wav", {"seconds": 4.0, "lead": 0}, tempo)})
        clips.set_fade(s, 0, 4.0, "fade_in", 2.0)       # a second
        if shape:
            ae.set_shape(s, 0, 4.0, "fade_in", shape)
        w = render(s, 4.0, 8.0)
        return rms_db(w["sides"][0], 0.45, 0.55, RATE) - rms_db(w["sides"][0], 1.2, 1.8, RATE)
    lin, slow, fast, scurve = faded(None), faded("slow"), faded("fast"), faded("s")
    check(abs(lin + 6.0) < 1.0 and slow < lin - 2 and fast > lin + 2 and abs(scurve - lin) < 2.5,
          f"fade shapes half way in: even {lin:.1f} dB, slow at first {slow:.1f}, fast at first {fast:.1f}, "
          f"S-curve {scurve:.1f}")
    # A crossfade: a steady tone split and crossfaded: no gap, no bump.
    s = Song()
    s.tempo = tempo
    t = s.new_track(rec.SOUND)
    t["items"].append({"start": 4.0, "loop": rec.take_loop(1, "S/steady.wav", {"seconds": 4.0, "lead": 0}, tempo)})
    clips.split(s, 0, 6.0)
    ae.set_xfade(s, 0, 6.0, 50)
    w = render(s, 4.0, 8.0)
    blocks = [rms_db(w["sides"][0], 0.9 + k * 0.005, 0.905 + k * 0.005, RATE) for k in range(40)]
    check(max(blocks) - min(blocks) < 0.5,
          f"a crossfade of 50 ms in a steady tone: no gap and no bump ({min(blocks):.1f} to {max(blocks):.1f} dB)")
    s2 = Song()
    s2.tempo = tempo
    t = s2.new_track(rec.SOUND)
    t["items"].append({"start": 4.0, "loop": rec.take_loop(1, "S/steady.wav", {"seconds": 4.0, "lead": 0}, tempo)})
    clips.split(s2, 0, 6.0)
    w2 = render(s2, 4.0, 8.0)
    dip = [rms_db(w2["sides"][0], 0.9 + k * 0.005, 0.905 + k * 0.005, RATE) for k in range(40)]
    check(min(dip) < min(blocks) - 1.0, f"  (without it, the cut's own quick fades dip to {min(dip):.1f} dB)")

    # The scan: stretches of sound, peaks.
    sc = e.call("file_scan", file=os.path.join(folder, "S", "take 1.wav"), threshold_db=-45, min_silence=0.25)
    sounds = sc.get("sounds") or []
    check(sc.get("ok") and abs(sc.get("seconds", 0) - 2.0) < 1e-3 and len(sounds) == 2
          and abs(sounds[0][0] - 0.1) < 0.01 and abs(sounds[0][1] - 0.6) < 0.01 and abs(sounds[1][0] - 1.2) < 0.01,
          f"the scan finds the two sounds ({sounds})")
    pk = sc.get("peaks") or []
    check(pk and abs(sc.get("peak_seconds", 0) - 0.6) < 0.01 and all(0.1 <= p[0] <= 1.41 for p in pk),
          f"  its loudest moment at the end of the growing tone, {len(pk)} peaks, all in the sound")
    sc = e.call("file_scan", file=os.path.join(folder, "S", "take 1.wav"), threshold_db=-45, min_silence=1.0)
    check(len(sc.get("sounds") or []) == 1, "  a gap shorter than the minimum is not a gap")
    check(not e.call("file_scan", file=os.path.join(folder, "nothing.wav")).get("ok"), "  a missing file: refused")

    # Strip silence through the scan of the clip as rendered.
    s = song_of()
    w = render(s, 4.0, 8.0)
    scan = e.call("file_scan", file=os.path.join(scratch, f"r{n[0]}.wav"), threshold_db=-45, min_silence=0.25)
    ae.strip(s, 0, 4.0, [tuple(x) for x in scan["sounds"]])
    w = render(s, 4.0, 8.0)
    check(len(s.tracks[0]["items"]) == 2 and rms_db(w["sides"][0], 0.2, 0.5, RATE) > -20
          and rms_db(w["sides"][0], 1.25, 1.35, RATE) > -20 and rms_db(w["sides"][0], 0.75, 1.1, RATE) < -90,
          "strip silence: two clips, both sounds heard, nothing between")

    # Freeze: a notes track rendered and played from the file sounds the same.
    from sonastudio import loops
    s = Song()
    s.tempo = tempo
    lp = next(lp for lp in loops.LOOPS if lp.get("category") == "Drums") if hasattr(loops, "LOOPS") else None
    if lp is None:
        lp = next(v for v in loops.BY_ID.values() if "drum" in v.get("sound", ""))
    s.paste(lp, 0, 0)
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    tracks = s.engine_tracks(drums, "", resolve)
    tracks, feeding = ae.render_tracks(s, 0, tracks)
    e.call("song", timeout=120, bpm=s.tempo, tempos=s.engine_tempos(), master_db=0.0, tracks=tracks,
           meter=s.meter.engine())
    span = ae.track_span(s, s.tracks[0])
    frozen = os.path.join(folder, "S", "Drums frozen.wav")
    rr = e.call("render", timeout=300, path=frozen, start=span[0], end=span[1], tail=2, bits=24, rate=48000)
    sc = e.call("file_scan", file=frozen)
    ae.freeze(s, 0, "S/Drums frozen.wav", sc.get("seconds", 0), span[0])

    def full(song):
        e.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), master_db=0.0,
               tracks=song.engine_tracks(drums, "", resolve), meter=song.meter.engine())
        n[0] += 1
        out = os.path.join(scratch, f"r{n[0]}.wav")
        e.call("render", timeout=300, path=out, start=0, end=span[1], tail=0, bits=24, rate=48000)
        return read_wav(out)
    a = full(s)
    s.undo()
    b = full(s)
    m = min(len(a["sides"][0]), len(b["sides"][0]))
    d = max(abs(x - y) for x, y in zip(a["sides"][0][:m:3], b["sides"][0][:m:3]))
    top = max(abs(x) for x in b["sides"][0][:m])
    check(rr.get("ok") and top > 0.05 and d < 0.003,
          f"a frozen track sounds as it did (at most {d:.4f} apart, loudest {top:.2f})")
    e.close()
    return finish()


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--engine":
        return engine_tests(sys.argv[2], sys.argv[3])
    return model_tests(sys.argv[1])


if __name__ == "__main__":
    sys.exit(main())
