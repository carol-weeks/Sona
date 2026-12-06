#!/usr/bin/env python3
"""checks/studio-test.py: Sona Studio, its loops, its songs and its engine.

    python3 checks/studio-test.py --model SONA        the loops and songs only
    python3 checks/studio-test.py STUDIO SURGE [--demo FOLDER]

SONA is the Sona folder; STUDIO is the built sona-studio package, SURGE
the Surge XT package. --model needs nothing but Python and is part of the
programs check. The second form starts the real engine with no window and
no sound card (a stand-in device that runs in real time and throws the
sound away), and is the "studio" check in flake.nix. It:

  - makes songs the way the keys do (paste, paste 4 times, delete, undo,
    redo, save and open) and checks what would be said,
  - renders a song with a drum loop pasted at bar 3 and checks that the
    first sound starts at bar 3 to the millisecond, and nothing before,
  - renders every sound (the drum kit and the Surge XT patches) and checks
    none is silent or too loud,
  - hears a loop on its own, plays the song from a bar, goes round a loop
    of bars, and checks silence after stop.

--demo FOLDER also leaves a 16-bar example song there, made by pasting
loops, as a song file and as a WAV.

Nothing is played out loud.
"""

import math
import os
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


def finish():
    print(f"{len(failures)} failure(s)" if failures else "all passed")
    return 1 if failures else 0


# ----- the loops and songs, with no engine -----

def model_tests(loops, song_mod, scratch):
    Song = song_mod.Song
    n = len(loops.LOOPS)
    check(n >= 40, f"{n} loops come with it")
    for cat in loops.CATEGORIES:
        check(len(loops.in_category(cat)) >= 8, f"  {cat}: {len(loops.in_category(cat))} loops")
    check(len({lp["id"] for lp in loops.LOOPS}) == n, "every loop has its own id")
    check(all(lp["sound"] in loops.SOUNDS for lp in loops.LOOPS), "every loop has a sound that exists")
    words = loops.describe(loops.BY_ID["keys-pop-chords"])
    check(words == "Pop chords, electric piano. 4 bars, follows the song's tempo and key.", f"a loop is said: {words!r}")
    words = loops.describe(loops.BY_ID["drums-basic"])
    check(words == "Basic beat. 1 bar, follows the song's tempo.", f"a drum loop is said: {words!r}")

    bad = []
    for lp in loops.LOOPS:
        if not lp["notes"]:
            bad.append(f"{lp['id']} has no notes")
        for note in lp["notes"]:
            if not 0 <= note["beat"] < lp["bars"] * 4:
                bad.append(f"{lp['id']}: a note at beat {note['beat']} is outside the loop")
        for mode in ("major", "minor"):
            scale = loops.MAJOR if mode == "major" else loops.MINOR
            for root in range(12):
                for note in loops.realise(lp, root, mode):
                    if not 0 <= note["pitch"] <= 127:
                        bad.append(f"{lp['id']}: pitch {note['pitch']}")
                    if lp["category"] != "Drums" and (note["pitch"] - root) % 12 not in scale:
                        bad.append(f"{lp['id']} in {loops.key_name(root, mode)}: {note['pitch']} is not in the key")
    check(not bad, "every loop stays in every key, inside the loop, in range" + (f": {bad[:5]}" if bad else ""))
    c = loops.realise(loops.BY_ID["keys-pop-chords"], 0, "major")
    a = loops.realise(loops.BY_ID["keys-pop-chords"], 9, "minor")
    check(c[0]["pitch"] == 60 and a[0]["pitch"] == 57, f"loops follow the key: C major starts on {c[0]['pitch']}, "
                                                       f"A minor on {a[0]['pitch']}")
    check(loops.key_name(1, "major") == "D flat major" and loops.key_name(1, "minor") == "C sharp minor",
          "keys are named the way musicians say them")

    beat = loops.BY_ID["drums-basic"]
    bass = loops.BY_ID["bass-pop-fifth"]
    song = Song()
    check(song.what_is_at(0) == "Bar 1: nothing. The song is empty.", f"an empty song: {song.what_is_at(0)!r}")
    i, said = song.paste(beat, 8 * 4, 0)
    check(i == 0 and said == "Pasted Basic beat on Drum kit, a new track, bar 9.", f"first paste: {said!r}")
    check(song.tracks[0]["items"][0]["start"] == 32, "  it lands on bar 9 (beat 32)")
    i, said = song.paste(bass, 8 * 4, 0)
    check(i == 1 and "Electric bass, a new track, because Drum kit has another sound" in said,
          f"a bass loop on the drum track goes on a new track: {said!r}")
    i, said = song.paste(beat, 8 * 4, 0)
    check(i == 2 and "Drum kit 2" in said and "already has a loop there" in said,
          f"a second drum loop at the same bar: {said!r}")
    i, said = song.paste(beat, 0, 0, times=4)
    check(i == 0 and said == "Pasted Basic beat 4 times on Drum kit, bars 1 to 4.", f"paste 4 times: {said!r}")
    check([it["start"] for it in song.tracks[0]["items"]] == [0, 4, 8, 12, 32], "  four loops, one after another")
    words = song.what_is_at(8 * 4 + 1)
    check(words == "Bar 9 beat 2: Drum kit, Basic beat; Electric bass, Pop bass, root and fifth; "
                   "Drum kit 2, Basic beat.", f"what is at the playhead: {words!r}")
    check(song.end() == 48, f"the song ends after bar 12 (beat {song.end()})")
    said = song.delete_at(1, 33)
    check(said == "Deleted Pop bass, root and fifth from Electric bass, bars 9 to 12.", f"delete: {said!r}")
    said = song.delete_at(1, 33)
    check(said == "Nothing on Electric bass at bar 9 beat 2.", f"delete where there is nothing: {said!r}")
    said = song.undo()
    check(said == "Undid: delete Pop bass, root and fifth from Electric bass, bars 9 to 12.", f"undo: {said!r}")
    check(len(song.tracks[1]["items"]) == 1, "  the bass is back")
    said = song.undo()
    check(said == "Undid: paste Basic beat 4 times at bar 1.", f"undo again: {said!r}")
    check(len(song.tracks[0]["items"]) == 1, "  the four loops are gone")
    said = song.redo()
    check(said == "Redid: paste Basic beat 4 times at bar 1." and len(song.tracks[0]["items"]) == 5, f"redo: {said!r}")
    song.set_tempo(96)
    song.set_key(9, "minor")
    check(song.undo() == "Undid: key C major to A minor." and song.mode == "major", "undo a key change")
    check(song.undo() == "Undid: tempo 110 to 96." and song.tempo == 110, "undo a tempo change")
    song.redo()
    song.toggle(2, "solo")
    check([song.audible(t) for t in song.tracks] == [False, False, True], "solo: only that track is heard")
    song.toggle(2, "solo")
    song.toggle(0, "mute")
    check([song.audible(t) for t in song.tracks] == [False, True, True], "mute: that track is not heard")
    song.toggle(0, "mute")

    sent = song.engine_tracks("/drums", "")
    check(len(sent) == 3 and sent[0]["clips"][0]["start"] == 0 and sent[0]["sound"]["kind"] == "sampler"
          and sent[1]["sound"] == {"kind": "synth"}, "what is sent to the engine (no Surge XT: the plain synth)")

    path = os.path.join(scratch, "Test song" + song_mod.EXTENSION)
    song.name = "Test song"
    song.save(path)
    again = Song.load(path)
    check(again.to_json() == song.to_json() and not again.changed, "a song saved and opened again is the same")
    with open(path, "w") as f:
        f.write("{not json")
    try:
        Song.load(path)
        check(False, "a damaged song file is refused")
    except ValueError as e:
        check("damaged" in str(e), f"a damaged song file is refused: {e}")
    check(song_mod.place_words(0) == "Bar 1" and song_mod.place_words(37) == "Bar 10 beat 2",
          "places are said as bars and beats")


# ----- the engine -----

def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(frames)
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    mono = [max(abs(samples[i]), abs(samples[i + 1])) / 32768 for i in range(0, len(samples) - 1, 2)] \
        if channels == 2 else [abs(s) / 32768 for s in samples]
    peak = max(mono, default=0)
    rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples))) / 32768
    return {"rate": rate, "channels": channels, "width": width, "seconds": frames / rate,
            "peak": peak, "rms": rms, "mono": mono}


def first_sound(w, threshold=0.02):
    for i, s in enumerate(w["mono"]):
        if s > threshold:
            return i / w["rate"]
    return None


def engine_tests(studio, surge, demo):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import loops, song as song_mod
    from sonastudio.engine import Engine
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="studio-test-")
    model_tests(loops, song_mod, scratch)
    check(len([f for f in os.listdir(drums) if f.endswith(".wav")]) == len(loops.drums.KIT),
          f"the drum kit was made: {sorted(os.listdir(drums))}")

    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch, "TMPDIR": scratch, "XDG_RUNTIME_DIR": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
        "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "SONA_STUDIO_PLUGIN_PATH": surge,
        "SONA_STUDIO_AUDIO": "null",
    }
    # No display, no session bus, no sound server: the engine must not
    # need any of them.
    started = time.monotonic()
    errors = open(os.path.join(scratch, "engine.log"), "w")
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=errors)
    check(engine.ready.wait(60) and not engine.gone, "the engine starts and says it is ready")
    hello = engine.call("hello")
    check(hello.get("ok") and "Tracktion" in hello.get("engine", ""), f"hello: {hello.get('engine')}, {hello.get('juce')}")
    found = engine.call("scan", timeout=300)
    names = [(d["name"], d["format"]) for d in found.get("instruments", [])]
    check(("Surge XT", "VST3") in names, f"Surge XT is found as VST3: {names}")

    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=120, bpm=song.tempo, tracks=song.engine_tracks(drums, patches))

    # A drum loop pasted at bar 3: at 120 beats a minute bar 3 starts at 4 s.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-crash"], 2 * 4, 0)
    r = send(song)
    check(r.get("ok") and r.get("tracks") == 1 and not r.get("problems"), f"the song goes to the engine: {r}")
    path = os.path.join(scratch, "bar3.wav")
    r = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=1)
    check(r.get("ok") and os.path.exists(path), f"render: {r.get('render_seconds', 0):.2f} s to render "
                                                f"{r.get('error', '')}")
    if os.path.exists(path):
        w = read_wav(path)
        onset = first_sound(w)
        check(w["rate"] == 44100 and w["channels"] == 2 and w["width"] == 2, "  44100 Hz, stereo, 16 bits")
        check(onset is not None and abs(onset - 4.0) < 0.003, f"  the first sound is at bar 3: {onset} s (4.000)")
        check(max(w["mono"][:int(3.99 * 44100)]) < 0.001, "  silence before it")

    # Paste 4 times, then the third copy is deleted: hits at bars 1, 2, 4.
    song = Song()
    song.tempo = 90
    song.paste(loops.BY_ID["drums-crash"], 0, 0, times=4)
    song.delete_at(0, 8)
    send(song)
    path = os.path.join(scratch, "pasted.wav")
    engine.call("render", timeout=300, path=path, start=0, end=16, tail=0)
    if os.path.exists(path):
        w = read_wav(path)
        bar = 4 * 60 / 90
        hits = []
        quiet = True
        level = w["peak"] / 2
        for i, s in enumerate(w["mono"]):
            if s > level and quiet and (not hits or i / w["rate"] - hits[-1] > 0.5):
                hits.append(i / w["rate"])
            quiet = s < level
        expected = [0, bar, 3 * bar]
        check(len(hits) == 3 and all(abs(h - e) < 0.003 for h, e in zip(hits, expected)),
              f"paste 4 times and delete the third: hits at {[round(h, 3) for h in hits]} "
              f"({[round(e, 3) for e in expected]})")

    # Every sound, through a loop that uses it.
    for sound_id in loops.SOUNDS:
        loop = next(lp for lp in loops.LOOPS if lp["sound"] == sound_id)
        song = Song()
        song.tempo = 120
        song.paste(loop, 0, 0)
        r = send(song)
        path = os.path.join(scratch, f"{sound_id}.wav")
        r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=1)
        if not (r.get("ok") and r2.get("ok") and os.path.exists(path)):
            check(False, f"{sound_id}: {r} {r2}")
            continue
        w = read_wav(path)
        check(not r.get("problems") and 0.015 < w["rms"] < 0.2 and w["peak"] < 0.6,
              f"{loops.SOUNDS[sound_id]['name']} ({loop['name']}): RMS {w['rms']:.3f}, peak {w['peak']:.2f}"
              f" {r.get('problems', '')}")

    # Hearing a loop on its own, then the song.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=8)
    song.paste(loops.BY_ID["bass-pop-eighths"], 0, 1, times=2)
    send(song)
    engine.call("state")
    lp = loops.BY_ID["keys-pop-chords"]
    a = engine.call("audition", sound=loops.engine_sound(lp["sound"], drums, patches), length=16,
                    notes=loops.realise(lp, 0, "major"))
    check(a.get("ok") and a.get("playing"), f"a loop is heard on its own {a.get('error', '')}")
    time.sleep(1.5)
    s = engine.call("state")
    check(s.get("auditioning") and s.get("null_peak", 0) > 0.02, f"  it sounds: peak {s.get('null_peak', 0):.3f}")
    engine.call("audition_stop")
    time.sleep(0.6)
    engine.call("state")
    time.sleep(0.6)
    s = engine.call("state")
    check(not s.get("playing") and s.get("null_peak", 1) < 0.001, f"  and stops: peak {s.get('null_peak', 0):.4f}")

    p = engine.call("play", loop=None, **{"from": 16})
    check(p.get("ok") and p.get("playing") and 15.9 < p.get("beat", 0) < 16.5, f"play from bar 5: beat {p.get('beat')}")
    time.sleep(1.5)
    s = engine.call("state")
    check(s.get("null_peak", 0) > 0.02 and 17.5 < s.get("beat", 0) < 20, f"  it sounds and moves on: beat {s.get('beat', 0):.2f}, "
                                                                          f"peak {s.get('null_peak', 0):.3f}")
    p = engine.call("play", loop=[8, 12], **{"from": 8})
    time.sleep(3.5)
    s = engine.call("state")
    check(s.get("playing") and 8 <= s.get("beat", 0) < 12, f"a loop of bar 3 goes round: after 3.5 s at beat {s.get('beat', 0):.2f}")
    song.toggle(0, "mute")
    song.toggle(1, "mute")
    send(song)
    engine.call("state")
    time.sleep(1)
    s = engine.call("state")
    check(s.get("null_peak", 1) < 0.01, f"every track muted while playing: silent (peak {s.get('null_peak', 0):.4f})")
    song.toggle(0, "mute")
    song.toggle(1, "mute")
    send(song)
    engine.call("stop")
    time.sleep(0.6)
    engine.call("state")
    time.sleep(0.6)
    s = engine.call("state")
    check(not s.get("playing") and s.get("null_peak", 1) < 0.001, f"stop: silent (peak {s.get('null_peak', 0):.4f})")

    if demo:
        make_demo(engine, loops, song_mod, drums, patches, demo)

    code = engine.close(timeout=30)
    check(code == 0, f"the engine quits cleanly (exit {code})")
    errors.close()
    if failures:
        with open(os.path.join(scratch, "engine.log")) as f:
            print("engine's own messages:\n  " + "\n  ".join(f.read().splitlines()[-30:]))
    print(f"took {time.monotonic() - started:.1f} s")


def make_demo(engine, loops, song_mod, drums, patches, folder):
    """A 16-bar song made only by pasting, the way the keys do it."""
    song = song_mod.Song("Sona Studio example")
    song.tempo = 100
    song.root, song.mode = 9, "minor"

    def paste(loop_id, bar, times=1):
        track = next((i for i, t in enumerate(song.tracks) if t["sound"] == loops.BY_ID[loop_id]["sound"]), 0)
        song.paste(loops.BY_ID[loop_id], (bar - 1) * 4, track, times)

    paste("synth-pop-pad", 1, 4)
    paste("keys-pop-chords", 5, 3)
    paste("drums-crash", 5)
    paste("drums-basic", 6, 3)
    paste("drums-busy", 9, 7)
    paste("drums-fill", 16)
    paste("bass-pop-fifth", 5, 3)
    paste("synth-pop-melody", 9, 2)
    paste("synth-pop-arp", 13)
    song.undo_stack.clear()
    os.makedirs(folder, exist_ok=True)
    song.save(os.path.join(folder, song.name + song_mod.EXTENSION))
    engine.call("song", bpm=song.tempo, tracks=song.engine_tracks(drums, patches))
    path = os.path.join(folder, song.name + ".wav")
    r = engine.call("render", timeout=600, path=path, start=0, end=song.end(), tail=3)
    w = read_wav(path) if r.get("ok") else {"seconds": 0, "peak": 0, "rms": 0}
    check(r.get("ok") and w["peak"] < 0.99 and w["rms"] > 0.03,
          f"the example song: {path}, {w['seconds']:.1f} s, peak {w['peak']:.2f}, RMS {w['rms']:.3f}")
    for bar in (1, 5, 9, 13, 16):
        print("     " + song.what_is_at((bar - 1) * 4))


def main():
    args = [a for a in sys.argv[1:]]
    if args[:1] == ["--model"] and len(args) == 2:
        sys.path.insert(0, os.path.join(args[1], "sona-studio"))
        from sonastudio import loops, song
        model_tests(loops, song, tempfile.mkdtemp(prefix="studio-model-"))
        return finish()
    demo = None
    if "--demo" in args:
        i = args.index("--demo")
        demo = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        print(__doc__)
        return 2
    engine_tests(args[0], args[1], demo)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
