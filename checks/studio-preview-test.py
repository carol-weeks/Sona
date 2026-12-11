#!/usr/bin/env python3
"""checks/studio-preview-test.py: loops previewed WITH the song, in time
(sona-studio/sonastudio/preview.py, ui_preview.py, and "preview" in
engine/main.cpp).

    python3 checks/studio-preview-test.py SONA
        no window, no engine, nothing but Python: the settings and their
        file, what is said, a bar line or a beat to begin on, the level
        from the song, what the engine is sent, the key. Part of the
        programs check.

    python3 checks/studio-preview-test.py --engine SONA STUDIO
        the real sound engine with its stand-in sound device, playing in
        real time, what it "plays" captured: a song of clicks on the left,
        loops previewed on the right. At two tempos, across a tempo change,
        round marked bars and when changing loops, every click of a
        preview lands within a few milliseconds of the song's beat, begins
        on the bar line the engine names, and the loop before stops there
        with no doubled click. The preview's level next to the song's is
        measured; a loop heard with the song stopped is as before (alone,
        as recorded, from its start); the key moved by Signalsmith Stretch
        is measured for pitch and noise. Part of the studio check.

Settings go to a scratch XDG_CONFIG_HOME, never the person's own.
"""

import array
import json
import math
import os
import random
import struct
import sys
import tempfile
import time
import wave

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def same(got, want, what):
    check(got == want, f"{what}: {got!r}" + ("" if got == want else f" (wanted {want!r})"))


def setup(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    scratch = tempfile.mkdtemp(prefix="studio-preview-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    os.environ["XDG_DATA_HOME"] = os.path.join(scratch, "data")
    return scratch


def loop_entry(name, bpm, beats, seconds, lufs=None, key=None):
    return {"id": f"t-{name}", "name": name, "kind": "audio", "source": "library", "file": f"{name}.wav",
            "sound": "audio-drums", "category": "Drums", "bpm": bpm, "beats": beats, "file_bpm": bpm,
            "bars": beats / 4, "stretch": True, "gain_db": 0.0, "seconds": seconds, "key": key,
            "timing": "checked", "lufs": lufs}


# ----- no engine -----

def model_tests(scratch):
    from sonastudio import preview, loops, meter
    from sonastudio import song as S
    path = preview.settings_path()
    same(path, os.path.join(scratch, "config", "sona-studio", "preview.json"), "the settings are kept in XDG_CONFIG_HOME")
    got = preview.load()
    same(got, {"with_song": True, "level": 0, "follow_key": True}, "at first: with the song, at the song's level, in its key")
    check(preview.toggle_with_song().startswith("Preview with the song off") and not preview.with_song(),
          "P switches it off, and says so")
    check(os.path.exists(path) and json.load(open(path))["with_song"] is False, "  and it is kept")
    check("plays along" in preview.toggle_with_song() and preview.with_song(), "  P again: on")
    same(preview.step_level(1), "Preview 3 decibels louder than the song sets it.", "Control+Up")
    for _ in range(10):
        preview.step_level(1)
    same(preview.level(), preview.LEVEL_HIGH, "  no louder than the top")
    same(preview.step_level(1), "The preview is as loud as it goes.", "  and says so")
    for _ in range(20):
        preview.step_level(-1)
    same(preview.level(), preview.LEVEL_LOW, "Control+Down: no quieter than the bottom")
    while preview.level() != 0:
        preview.step_level(1)
    same(preview.level_words(), "level as set by the song.", "back where it began")
    with open(path, "w") as f:
        f.write("{damaged")
    same(preview.load(), preview.DEFAULT, "a damaged settings file: as at first")
    with open(path, "w") as f:
        json.dump({"with_song": "yes", "level": 99, "follow_key": False}, f)
    same(preview.load(), {"with_song": True, "level": preview.LEVEL_HIGH, "follow_key": False},
         "  wrong values are left out or kept in range")
    check("follow the song's key" in preview.toggle_follow_key() and preview.follow_key(),
          "the key setting switches and says so")
    os.remove(path)
    preview.load()

    song = S.Song()
    song.tempo = 120
    drums = loops.BY_ID["drums-basic"]
    song.paste(drums, 0, 0, times=4)
    same(preview.step_for(song, 0, 4), "bar", "a loop of a bar begins on a bar line")
    same(preview.step_for(song, 0, 8), "bar", "  of two bars too")
    same(preview.step_for(song, 0, 2), "beat", "  one of half a bar on the next beat")
    song.meter.set([(1, (3, 4))])
    same(preview.step_for(song, 0, 3), "bar", "  in three-four, a loop of three beats on the bar line")
    song.meter.set([(1, meter.DEFAULT)])
    one = preview.song_level_db(song, 0)
    same(round(one, 3), 0.0, "the song's level: one track at its own volume")
    song.paste(drums, 0, 0, times=4, new_track=True)
    check(abs(preview.song_level_db(song, 0) - 10 * math.log10(2)) < 1e-6, "  two tracks: 3 decibels more")
    song.tracks[1]["volume"] = -6
    check(abs(preview.song_level_db(song, 0) - 10 * math.log10(1 + 10 ** -0.6)) < 1e-6,
          "  each track with its own volume")
    song.tracks[1]["mute"] = True
    check(abs(preview.song_level_db(song, 0)) < 1e-6, "  a muted track does not count")
    same(preview.song_level_db(song, song.end() + 8), None, "after the end: nothing plays")
    same(preview.offset_db(song, 0), -preview.PREVIEW_UNDER_DB, "the preview sits 4 decibels under the song")
    same(preview.offset_db(song, song.end() + 8), -preview.PREVIEW_UNDER_DB, "  where nothing plays, 4 under its own level")
    preview.step_level(1)
    same(preview.offset_db(song, 0), 3 - preview.PREVIEW_UNDER_DB, "  with Control+Up once, 3 more")
    preview.step_level(-1)
    r = preview.request(song, 2.5, 4.0, gain_db=-2.0)
    same(r, {"step": "bar", "until": song.end() + 4, "gain_db": -6.0, "length": 4.0},
         "what the engine is sent: the step, to half a bar past where the window stops, the level")

    lp = dict(loop_entry("keyed", 100.0, 8, 4.8, key={"root": 2, "mode": "minor"}), key_sure=True, category="Keys")
    song.root, song.mode = 4, "minor"
    a = preview.audio(lp, "/x/keyed.wav", song)
    check(a["stretch"] and a["bpm"] == 100.0 and a["beats"] == 8, "a recorded loop is previewed as pasted: it follows the tempo")
    check(a["semitones"] == 2, f"  and moved to the song's key: {a['semitones']} semitones")
    song.follow_key = False
    same(preview.audio(lp, "/x/keyed.wav", song)["semitones"], 0, "  not with the song's K off")
    song.follow_key = True
    preview.toggle_follow_key()
    same(preview.audio(lp, "/x/keyed.wav", song)["semitones"], 0, "  nor with Previews follow the song's key off")
    preview.toggle_follow_key()
    lp["start"] = 0.031
    same(preview.audio(lp, "/x/keyed.wav", song).get("start"), 0.031, "  with its timing correction")


# ----- the engine -----

RATE = 44100


def write_wav(path, left, right):
    n = max(len(left), len(right))
    data = array.array("h")
    for i in range(n):
        for ch in (left, right):
            v = ch[i] if i < len(ch) else 0.0
            data.append(int(max(-1.0, min(1.0, v)) * 32767))
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())


def clicks(bpm, beats, levels):
    """Clicks on each beat (a 1 kHz blip of 5 ms); levels[k % len] each."""
    p = 60.0 / bpm
    n = int(round(beats * p * RATE))
    out = [0.0] * n
    for k in range(beats):
        s0 = int(round(k * p * RATE))
        lvl = levels[k % len(levels)]
        for i in range(220):
            if s0 + i < n:
                out[s0 + i] = lvl * math.sin(2 * math.pi * 1000 * i / RATE) * (1 - i / 220)
    return out


def read_capture(path):
    with open(path, "rb") as f:
        data = f.read()
    a = array.array("f")
    a.frombytes(data[: len(data) // 8 * 8])
    return a[0::2], a[1::2]


def onsets(x, threshold, quiet=0.06):
    """[(seconds, peak)] where the sound first goes over the threshold."""
    out = []
    i, n = 0, len(x)
    gap = int(quiet * RATE)
    while i < n:
        if abs(x[i]) > threshold:
            peak = max(abs(v) for v in x[i:i + 300])
            out.append((i / RATE, peak))
            i += gap
        else:
            i += 1
    return out


class Rig:
    def __init__(self, sona, studio, scratch):
        from sonastudio.engine import Engine
        self.scratch = scratch
        self.capture = os.path.join(scratch, "played.f32")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
               "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
               "XDG_DATA_HOME": os.path.join(scratch, "data"), "XDG_CACHE_HOME": os.path.join(scratch, "cache"),
               "SONA_STUDIO_AUDIO": "null", "SONA_STUDIO_PLUGIN_PATH": "",
               "SONA_STUDIO_TEST_CAPTURE": self.capture}
        self.engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env,
                             stderr=open(os.path.join(scratch, "engine.log"), "w"))
        check(self.engine.ready.wait(60) and not self.engine.gone, "the engine starts")

    def start(self):
        if os.path.exists(self.capture):
            os.remove(self.capture)
        open(self.capture, "wb").close()
        time.sleep(0.05)

    def finish(self):
        self.engine.call("stop")
        time.sleep(0.1)
        os.rename(self.capture, self.capture + ".done")
        time.sleep(0.1)
        left, right = read_capture(self.capture + ".done")
        os.remove(self.capture + ".done")
        return left, right


def song_of(S, loop, lib, tempo, bars, tempos=None):
    from sonastudio import library
    song = S.Song()
    song.tempo = tempo
    song.follow_key = False
    if tempos:
        for change in tempos:
            song.tempos.put(*change)
    song.paste(loop, 0, 0, times=bars * 4 // int(loop["beats"]))
    return song, library.resolver(lib)


def send_song(rig, song, resolve):
    r = rig.engine.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), meter=song.meter.engine(),
                        tracks=song.engine_tracks("", "", resolve))
    check(r.get("ok") and not r.get("problems"), f"  the song is sent ({r.get('problems') or 'no problems'})")


def preview_fields(preview, song, loop, path, beat):
    from sonastudio import library
    fields = {"sound": {"kind": "audio"}, "gain_db": 0.0, "name": loop["name"], "notes": [],
              "length": library.beats_at(loop, song.tempos, beat), "audio": preview.audio(loop, path, song)}
    fields.update(preview.request(song, beat, float(fields["length"]), 0.0))
    return fields


def beat_grid(left, downbeat=0.3, beat=0.1):
    """The song's beats in the capture: [(seconds, is the first of a bar)]."""
    return [(t, p > downbeat) for t, p in onsets(left, beat)]


def engine_tests(sona, studio):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import library, preview
    from sonastudio import song as S
    scratch = tempfile.mkdtemp(prefix="studio-preview-engine-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    preview.load()
    lib = os.path.join(scratch, "lib")
    os.makedirs(lib)
    # The song: clicks on the left, the first of each bar louder.
    write_wav(os.path.join(lib, "song.wav"), clicks(120, 4, [0.9, 0.4, 0.4, 0.4]), [])
    song_loop = loop_entry("song", 120.0, 4, 2.0)
    # Loops to preview, on the right: A at 100 (stretched to the song), B at 130, two bars.
    write_wav(os.path.join(lib, "a.wav"), [], clicks(100, 4, [0.8]))
    write_wav(os.path.join(lib, "b.wav"), [], clicks(130, 8, [0.4]))
    loop_a = loop_entry("a", 100.0, 4, 2.4)
    loop_b = loop_entry("b", 130.0, 8, 8 * 60 / 130)
    rig = Rig(sona, studio, scratch)

    def run(tempo, tempos=None, play_from=0.0, loop=None, wait_a=4.0, wait_b=4.0, use_b=True, bars=32):
        song, resolve = song_of(S, song_loop, lib, tempo, bars, tempos)
        send_song(rig, song, resolve)
        rig.start()
        rig.engine.call("play", loop=loop, **{"from": play_from})
        time.sleep(0.8)
        here = rig.engine.call("state")["beat"]
        ra = rig.engine.call("preview", timeout=60, **preview_fields(preview, song, loop_a,
                                                                      os.path.join(lib, "a.wav"), here))
        time.sleep(wait_a)
        rb = None
        if use_b:
            here = rig.engine.call("state")["beat"]
            rb = rig.engine.call("preview", timeout=60, **preview_fields(preview, song, loop_b,
                                                                          os.path.join(lib, "b.wav"), here))
            time.sleep(wait_b)
        left, right = rig.finish()
        return ra, rb, left, right

    def timing(name, ra, rb, left, right, loop_len=None, first_beat=0):
        check(ra.get("ok") and "at" in ra, f"{name}: the preview is placed: {ra.get('error') or 'at beat ' + str(ra.get('at'))}")
        grid = beat_grid(left)
        # Beat 0 of the song is the first click (the capture starts before playing).
        song_beats = [t for t, _d in grid]
        rights = onsets(right, 0.05)
        errs = [min(abs(t - g) for g in song_beats) * 1000 for t, _p in rights]
        check(len(rights) >= 4 and max(errs) <= 5.0,
              f"  every click of the previews ({len(rights)}) within {max(errs) if errs else 0:.1f} ms of the song's beat")
        first = rights[0][0] if rights else -1
        idx = min(range(len(song_beats)), key=lambda i: abs(song_beats[i] - first)) if song_beats else -1
        start = int(round(ra.get("at", -1)))
        if loop_len is None:
            same(idx + first_beat, start, "  the first click of the preview is on the beat the engine named")
        else:
            # Round marked bars: the beats repeat; the beat within the marked bars.
            same((idx % loop_len), start % loop_len, "  the first click of the preview is on the beat the engine named")
        check(grid and grid[idx][1] if 0 <= idx < len(grid) else False, "  which is the first beat of a bar")
        return grid, rights, song_beats

    # 1. Two tempos, and changing loops.
    for tempo in (90, 140):
        ra, rb, left, right = run(tempo)
        grid, rights, song_beats = timing(f"at {tempo}", ra, rb, left, right)
        check(rb and rb.get("ok"), f"  B is placed at beat {rb.get('at') if rb else None}")
        b_at = song_beats[int(round(rb["at"]))] if rb and rb.get("ok") and int(round(rb["at"])) < len(song_beats) else 0
        a_after = [t for t, p in rights if p > 0.17 and t > b_at - 0.002]
        b_before = [t for t, p in rights if p <= 0.17 and t < b_at - 0.002]
        same((len(a_after), len(b_before)), (0, 0), "  A stops where B begins, and B does not begin early")
        at_change = [p for t, p in rights if abs(t - b_at) < 0.01]
        b_level = [p for t, p in rights if t > b_at + 0.01]
        check(at_change and b_level and at_change[0] <= max(b_level) * 1.25,
              f"  no doubled click where they change: {at_change[0] if at_change else None:.3f} "
              f"(B alone {max(b_level) if b_level else 0:.3f})")
        a_count = len([1 for t, p in rights if p > 0.17])
        b_count = len([1 for t, p in rights if p <= 0.17])
        check(a_count >= 4 and b_count >= 4, f"  A heard {a_count} times, B {b_count}, no beat left out "
              f"({len(rights)} of {len([t for t in song_beats if t >= song_beats[int(round(ra['at']))] - 0.002])})")

    # 2. Across a tempo change (100, then 140 from bar 5), and a gradual one.
    ra, _rb, left, right = run(100, tempos=[(16, 140)], play_from=8.0, wait_a=6.0, use_b=False)
    grid, rights, song_beats = timing("across a tempo change, 100 then 140 at bar 5", ra, None, left, right,
                                      first_beat=8)
    after = [t for t, _p in rights if t > song_beats[16 - 8] + 0.01] if len(song_beats) > 9 else []
    check(len(after) >= 4, f"  heard after the change: {len(after)} clicks, every one on a beat at 140")
    # (play_from 8: the first song click is beat 8)
    ra, _rb, left, right = run(100, tempos=[(12, 130, 16)], play_from=4.0, wait_a=8.0, use_b=False)
    timing("a gradual tempo change, 100 to 130 over bars 4 to 7", ra, None, left, right, first_beat=4)

    # 3. Round marked bars (bars 1 to 4): the second time round too.
    ra, _rb, left, right = run(120, loop=[0, 16], wait_a=9.0, use_b=False)
    grid, rights, song_beats = timing("round marked bars 1 to 4", ra, None, left, right, loop_len=16)
    first = rights[0][0] if rights else 0
    expected = [t for t in song_beats if t >= first - 0.002]
    check(len(rights) >= len(expected) - 1 and len(expected) >= 12,
          f"  every beat after it begins, round and round: {len(rights)} of {len(expected)}")

    # 4. A loop of notes (Sona Studio's own drum kit, a rim click on each
    # beat), heard in both ears: on the song's beats, counted from its first.
    from sonastudio import drums
    kit = os.path.join(scratch, "drums")
    drums.make(kit)
    song, resolve = song_of(S, song_loop, lib, 120, 16)
    send_song(rig, song, resolve)
    rig.start()
    rig.engine.call("play", **{"from": 0.0})
    time.sleep(0.8)
    notes = [{"pitch": 37, "beat": float(k), "length": 0.25, "velocity": 110} for k in range(4)]
    fields = {"sound": drums.sound(kit), "gain_db": 0.0, "length": 4, "notes": notes}
    fields.update(preview.request(song, rig.engine.call("state")["beat"], 4.0, 0.0))
    rn = rig.engine.call("preview", timeout=60, **fields)
    time.sleep(4.0)
    left, right = rig.finish()
    t0 = onsets(left, 0.1)[0][0]
    rights = onsets(right, 0.05)
    errs = [abs(t - t0 - round((t - t0) / 0.5) * 0.5) * 1000 for t, _p in rights]
    check(rn.get("ok") and len(rights) >= 4 and max(errs) <= 3.0,
          f"a loop of notes (the drum kit): {len(rights)} hits, every one within {max(errs) if errs else 0:.1f} ms "
          f"of the song's beat")
    same(int(round((rights[0][0] - t0) / 0.5)) if rights else None, int(round(rn.get("at", -1))),
         "  the first on the bar line the engine named")

    # 5. The level next to the song: noise, two tracks on the left, the preview on the right.
    rnd = random.Random(7)
    for name in ("n1", "n2", "n3"):
        noise = [rnd.gauss(0, 0.1) for _ in range(int(2.0 * RATE))]
        write_wav(os.path.join(lib, f"{name}.wav"), noise if name != "n3" else [], noise if name == "n3" else [])
    n1, n2 = loop_entry("n1", 120.0, 4, 2.0, lufs=-20.0), loop_entry("n2", 120.0, 4, 2.0, lufs=-20.0)
    n3 = loop_entry("n3", 120.0, 4, 2.0, lufs=-20.0)
    song = S.Song()
    song.tempo = 120
    song.paste(n1, 0, 0, times=8)
    song.tracks.append({"id": "t-two", "name": "Two", "sound": "audio-drums", "mute": False, "solo": False,
                        "volume": 0, "items": [dict(i, loop=n2) for i in song.tracks[0]["items"]]})
    resolve = library.resolver(lib)
    for level, want in ((0, -4.0), (3, -1.0)):
        while preview.level() != level:
            preview.step_level(1 if preview.level() < level else -1)
        send_song(rig, song, resolve)
        rig.start()
        rig.engine.call("play", **{"from": 0.0})
        time.sleep(0.5)
        r = rig.engine.call("preview", timeout=60, **preview_fields(preview, song, n3, os.path.join(lib, "n3.wav"), 1.0))
        time.sleep(3.5)
        left, right = rig.finish()
        at = float(r.get("at", 4))
        s0 = int((at * 0.5 + 0.8) * RATE)
        s1 = min(len(right), s0 + int(1.5 * RATE))

        def rms(x):
            return math.sqrt(sum(v * v for v in x[s0:s1]) / max(1, s1 - s0)) if s1 > s0 else 1e-9
        got = 20 * math.log10(max(1e-9, rms(right)) / max(1e-9, rms(left)))
        check(abs(got - want) <= 1.0, f"the preview's level next to the song's (two tracks), the setting "
                                      f"{level:+d}: {got:.1f} dB (wanted {want:.1f} within 1)")
    while preview.level() != 0:
        preview.step_level(1 if preview.level() < 0 else -1)

    # 6. With the song stopped, a loop is heard as before: on its own, as recorded, from its start.
    song, resolve = song_of(S, song_loop, lib, 120, 8)
    send_song(rig, song, resolve)
    rig.start()
    as_recorded = dict(loop_a, stretch=False)
    audio = dict(library.engine_audio(loop_a, os.path.join(lib, "a.wav"), song.root, song.mode, False),
                 stretch=False, semitones=0)
    audio.pop("start", None)
    r = rig.engine.call("audition", timeout=60, sound={"kind": "audio"}, gain_db=0.0,
                        length=library.beats_at(as_recorded, song.tempos), name="a", audio=audio, notes=[])
    time.sleep(5.5)
    left, right = rig.finish()
    rights = onsets(right, 0.05)
    lefts = onsets(left, 0.05)
    gaps = [b[0] - a[0] for a, b in zip(rights, rights[1:])]
    # (2.4 seconds is 4.8 beats at the song's 120: it goes round every 5 beats, 2.5 seconds.)
    check(r.get("ok") and not lefts and len(rights) >= 4
          and all(abs(g - 0.6) < 0.003 or abs(g - 0.7) < 0.003 for g in gaps)
          and abs(sum(gaps[:4]) - 2.5) < 0.005 if len(gaps) >= 4 else False,
          f"the song stopped: a loop on its own (no song: {len(lefts)} clicks), at its own tempo, 100, going "
          f"round every 5 beats (clicks {', '.join(f'{g:.3f}' for g in gaps)} s apart)")
    # From its start: the loop's four clicks, then the longer gap where it
    # goes round. Without its first hit it would begin 0.6, 0.6, 0.7.
    # (Once, playing began before Tracktion had built it anew for the
    # loop, and the first hit was lost: "readyToPlay" in engine/main.cpp.)
    check(len(gaps) >= 4 and all(abs(g - 0.6) < 0.003 for g in gaps[:3]) and abs(gaps[3] - 0.7) < 0.003,
          "  from its start: the first hit is heard")
    # A preview asked for with the song stopped is refused, so the window hears it alone.
    r = rig.engine.call("preview", **preview_fields(preview, song, loop_a, os.path.join(lib, "a.wav"), 0))
    check(not r.get("ok") and r.get("not_playing"), "a preview with the song stopped is refused (heard alone instead)")
    rig.engine.call("audition_stop")

    # 7. The key: Signalsmith Stretch moves a tone (as it moves a pasted loop,
    # and a preview with the song): its pitch, and what else it adds.
    tone = [0.3 * math.sin(2 * math.pi * 220 * i / RATE) for i in range(int(2.0 * RATE))]
    write_wav(os.path.join(lib, "tone.wav"), tone, tone)
    for semis in (2, -5):
        lp = loop_entry("tone", 120.0, 4, 2.0)
        au = library.engine_audio(lp, os.path.join(lib, "tone.wav"), "C", "major", False)
        au["semitones"] = semis
        song = S.Song()
        song.tempo = 120
        song.follow_key = False
        song.paste(lp, 0, 0, times=2)
        tracks = song.engine_tracks("", "", resolve)
        for c in tracks[0]["clips"]:
            c["audio"] = dict(c["audio"], file=os.path.join(lib, "tone.wav"), semitones=semis)
        rig.engine.call("song", timeout=120, bpm=120, tracks=tracks)
        out = os.path.join(scratch, f"tone{semis}.wav")
        rig.engine.call("render", timeout=300, path=out, start=0, end=8, tail=0)
        with wave.open(out) as w:
            d = w.readframes(w.getnframes())
        s = struct.unpack(f"<{len(d) // 2}h", d)
        # Inside one time round (where it goes round, a moved tone can't join up).
        x = [s[i] / 32768 for i in range(0, len(s), 2)][int(0.1 * RATE):int(1.9 * RATE)]
        cents, noise = tone_quality(x, 220 * 2 ** (semis / 12))
        check(abs(cents) <= 10 and noise <= -40, f"a tone moved {semis:+d} semitones: {cents:+.1f} cents from where it "
                                                f"should be, what else is in it {noise:.1f} dB under the tone")
    rig.engine.close()


def tone_quality(x, f1):
    """The pitch of a tone, in cents from f1 (from where it rises through
    zero, once a period), and the level of all that is not the tone, in
    decibels under it (a tone of the pitch found, fitted and taken away)."""
    ups = []
    for i in range(1, len(x)):
        if x[i - 1] < 0 <= x[i]:
            ups.append(i - 1 + (-x[i - 1]) / (x[i] - x[i - 1]))
    if len(ups) < 10:
        return 999.0, 0.0
    f = (len(ups) - 1) / ((ups[-1] - ups[0]) / RATE)
    cents = 1200 * math.log2(f / f1)
    n = len(x)
    fitted = [0.0] * n
    for g in (f,):
        c = [math.cos(2 * math.pi * g * i / RATE) for i in range(n)]
        s_ = [math.sin(2 * math.pi * g * i / RATE) for i in range(n)]
        a = 2.0 / n * sum(v * w for v, w in zip(x, c))
        b = 2.0 / n * sum(v * w for v, w in zip(x, s_))
        for i in range(n):
            fitted[i] += a * c[i] + b * s_[i]
    rest = sum((v - w) ** 2 for v, w in zip(x, fitted))
    tones = sum(w * w for w in fitted)
    return cents, 10 * math.log10(max(rest, 1e-12) / max(tones, 1e-12))


def main():
    args = sys.argv[1:]
    if args and args[0] == "--engine":
        setup(args[1])
        engine_tests(args[1], args[2])
    else:
        sona = args[0] if args else os.path.join(os.path.dirname(__file__), "..")
        scratch = setup(sona)
        model_tests(scratch)
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
