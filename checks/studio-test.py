#!/usr/bin/env python3
"""checks/studio-test.py: Sona Studio, its loops, its songs and its engine.

    python3 checks/studio-test.py --model SONA        the loops and songs only
    python3 checks/studio-test.py STUDIO SURGE [--plugins A:B:C] [--demo FOLDER]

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
    of bars, and checks silence after stop,
  - turns a track and the whole song down and up and measures the sound
    file, hears the click on each beat (and that it is not in a sound
    file), and checks that a song that is too loud is told apart from one
    that is not, while it plays and in the exported file,
  - plugs in and takes out a made-up MIDI keyboard while a song plays,
    plays notes live on a track and measures how soon they sound, records
    notes played exactly on the clicks (they must land on the beats) and
    notes held by the pedal, and plays the recorded part back,
  - records from made-up microphones (the stand-in device's test inputs):
    someone who claps on every click must be found on the beats in the
    sound file and in the exported song; silence, an input that gives
    nothing and one that is not there are told apart; quiet, good and too
    loud are measured; undo, copy and paste work on a recording.

--demo FOLDER also leaves a 16-bar example song there, made by pasting
loops, as a song file and as a WAV.

Sounds, plugins and effects (sonastudio/sounds.py, engine/plugins.h): a
track is given a Surge XT patch and must sound different, and about as
loud as before; a setting of the instrument is changed, the sound changes,
and it comes back from the saved song; effects on a track and on the whole
song change the sound, and switching one off puts it back; a plugin that
is not there is said and the rest plays. --plugins names packages with
more plugins (lib/vst3, lib/lv2), which the flake check gives: the General
MIDI Synth (its 128 instruments are chosen with a MIDI program), the AVL
drum kits on a drum track, Dexed with its own programs, an MDA effect.
With a C compiler at hand (cc), two made-up VST3 plugins are built, one
that crashes when it is looked at and one that never answers: both must
be skipped and named while a song goes on playing.

The loop library (sonastudio/library.py) is tried on a tiny made-up copy
of the Freesound Loop Dataset, made here: a few short generated loops, one
under a licence that must be left out (CC BY-NC) and one under Sampling+.
--model tries choosing the tempo, key, kind and style of each loop, the
download from a local web server (stopped half way and gone on with, a
damaged one refused, a server error ridden out), finding loops, songs
with recorded loops (saved, opened, a missing loop kept) and the credits.
The engine part also makes the library with ffmpeg and checks that a 2-bar
loop at 90 beats a minute lasts 2 bars in a song at 120, that a loop in A
minor sounds in C minor in a song in C minor, and how loud loops are.

    python3 checks/studio-test.py --library FOLDER [--real FSL10K.zip annotations.zip]

makes the library from the made-up dataset (or the real one) in FOLDER
and says how long it took and how many loops of each kind there are.

Nothing is played out loud.
"""

import http.server
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import threading
import time
import wave
import zipfile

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
    check(i == 0 and said == "Pasted Basic beat on Drum kit, after Basic beat, bar 10."
          and [it["start"] for it in song.tracks[0]["items"]] == [32, 36],
          f"pasted where the track already has that loop: it carries the track on: {said!r}")
    song.undo()
    i, said = song.paste(beat, 8 * 4, 0, new_track=True)
    check(i == 2 and said == "Pasted Basic beat on Drum kit 2, a new track, bar 9.",
          f"pasted on a new track, from the track's menu: {said!r}")
    i, said = song.paste(bass, 8 * 4 + 16, 0)
    check(i == 1 and said == "Pasted Pop bass, root and fifth on Electric bass, because Drum kit has another sound, bars 13 to 16.",
          f"another sound still goes on its own track: {said!r}")
    song.undo()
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
    volume_model_tests(loops, song_mod, scratch)
    sounds_model_tests(loops, song_mod, scratch)
    midi_model_tests(loops, song_mod, scratch)
    mic_model_tests(loops, song_mod, scratch)


def volume_model_tests(loops, song_mod, scratch):
    """A track's volume and the whole song's: what is said, undo, files."""
    Song = song_mod.Song
    vw = song_mod.volume_words
    check((vw(0), vw(-1), vw(-3), vw(1), vw(4)) == ("normal volume", "1 decibel quieter", "3 decibels quieter",
                                                     "1 decibel louder", "4 decibels louder"),
          "volumes are said in plain words")
    song = Song()
    song.paste(loops.BY_ID["drums-basic"], 0, 0)
    song.paste(loops.BY_ID["bass-pop-fifth"], 0, 1)
    base = [t["gain_db"] for t in song.engine_tracks("/drums", "")]
    check(song.master_db() == -6, "a new song is at normal volume (6 decibels of room in the engine)")
    undos = len(song.undo_stack)
    said = [song.step_volume(0, -1) for _ in range(3)]
    check(said[-1] == "Drum kit: 3 decibels quieter." and said[0] == "Drum kit: 1 decibel quieter.",
          f"a track quieter, three presses: {said[-1]!r}")
    sent = [t["gain_db"] for t in song.engine_tracks("/drums", "")]
    check(sent == [base[0] - 3, base[1]], f"  the engine gets it 3 decibels down, the other track as it was: {sent}")
    check(song.row_words(song.tracks[0]) == "Drum kit, 3 decibels quieter"
          and song.row_words(song.tracks[1]) == "Electric bass",
          f"  its line in Song says so: {song.row_words(song.tracks[0])!r}")
    check("quieter" not in song.what_is_at(0), "  what is at the playhead stays short")
    check(len(song.undo_stack) == undos + 1, "  three presses are one thing to undo")
    said = song.undo()
    check(said == "Undid: volume of Drum kit, normal volume to 3 decibels quieter."
          and song.tracks[0]["volume"] == 0, f"  undo: {said!r}")
    said = song.redo()
    check(said == "Redid: volume of Drum kit, normal volume to 3 decibels quieter."
          and song.tracks[0]["volume"] == -3, f"  redo: {said!r}")
    song.step_volume(0, 1)
    check(len(song.undo_stack) == undos + 2 and song.tracks[0]["volume"] == -2,
          "  a press after an undo or redo is a new thing to undo")
    song.step_volume(1, 1)
    check(song.undo() == "Undid: volume of Electric bass, normal volume to 1 decibel louder.",
          "  another track is another thing to undo")
    before = len(song.undo_stack)
    song.step_volume(1, 1)
    song.step_volume(1, -1)
    check(len(song.undo_stack) == before and song.tracks[1]["volume"] == 0,
          "  up and straight back down leaves nothing to undo")
    for _ in range(60):
        said = song.step_volume(1, 1)
    check(said == "Electric bass is as loud as it goes: 12 decibels louder." and song.tracks[1]["volume"] == 12,
          f"the loudest: {said!r}")
    for _ in range(60):
        said = song.step_volume(1, -1)
    check(said == "Electric bass is as quiet as it goes: 30 decibels quieter. M mutes it."
          and song.tracks[1]["volume"] == -30, f"the quietest: {said!r}")
    said = [song.step_song_volume(-1) for _ in range(2)][-1]
    check(said == "The whole song: 2 decibels quieter." and song.master_db() == -8, f"the whole song: {said!r}")
    song.paste(loops.BY_ID["drums-basic"], 4, 0)
    song.step_song_volume(-1)
    check(song.undo() == "Undid: volume of the whole song, 2 decibels quieter to 3 decibels quieter."
          and song.volume == -2, "  a paste in between: the presses after it are undone on their own")
    for _ in range(60):
        said = song.step_song_volume(1)
    check(said == "The whole song is as loud as it goes: 6 decibels louder." and song.master_db() == 0,
          f"  its loudest: {said!r}")

    path = os.path.join(scratch, "Volumes" + song_mod.EXTENSION)
    song.name = "Volumes"
    song.save(path)
    again = Song.load(path)
    check(again.volume == 6 and [t["volume"] for t in again.tracks] == [-2, -30]
          and again.to_json() == song.to_json(), "volumes are kept in the song file")
    with open(path) as f:
        data = json.load(f)
    data.pop("volume")
    data["tracks"][0].pop("volume")
    data["tracks"][1]["volume"] = 500
    with open(path, "w") as f:
        json.dump(data, f)
    old = Song.load(path)
    check(old.volume == 0 and [t["volume"] for t in old.tracks] == [0, 12],
          "a song from before volumes opens at normal volume, and a wrong number is kept in bounds")


# ----- the loop library -----

RATE = 44100


def tone_wav(path, seconds, clicks_every=None, freq=None, level=0.5):
    """A short mono WAV: a click every clicks_every seconds (a 1 kHz blip
    of 9 ms), or a steady sine at freq."""
    n = int(round(seconds * RATE))
    data = bytearray(n * 2)
    if clicks_every:
        k = 0
        while k * clicks_every < seconds - 0.001:
            s0 = int(round(k * clicks_every * RATE))
            for i in range(400):
                if s0 + i < n:
                    v = int(32767 * level * math.sin(2 * math.pi * 1000 * i / RATE) * (1 - i / 400))
                    struct.pack_into("<h", data, (s0 + i) * 2, v)
            k += 1
    elif freq:
        for i in range(n):
            struct.pack_into("<h", data, i * 2, int(32767 * level * math.sin(2 * math.pi * freq * i / RATE)))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(data))


CC0 = "http://creativecommons.org/publicdomain/zero/1.0/"
BY = "http://creativecommons.org/licenses/by/3.0/"

# id: (name, user, licence, metadata bpm, seconds, what it sounds like,
#      tags, AudioCommons key and confidence, expert annotations)
FIXTURE = {
    "100001": ("Funky_Drums_90bpm.wav", "drummer", CC0, 90, 8 * 60 / 90, ("clicks", 60 / 90),
               ["drums", "funk", "loop"], ("C major", 0.9),
               [{"bpm": "90", "key": "none", "mode": "none", "genres": ["live sounds"],
                 "instrumentation": {"percussion": True}}]),
    "100002": ("Deep Bass Loop - (120 BPM)", "bassist", BY, 120, 2.0, ("sine", 220.0),
               ["bass", "dubstep"], ("A minor", 0.8), []),
    "100003": ("Nice Pad", "padder", "http://creativecommons.org/licenses/by-nc/3.0/", 100, 2.4, ("sine", 330.0),
               ["pad"], ("C major", 0.9), []),
    "100004": ("Sampled thing", "sampler", "http://creativecommons.org/licenses/sampling+/1.0/", 100, 2.4,
               ("sine", 330.0), ["synth"], ("C major", 0.9), []),
    "100005": ("Synth Arp", "synthy", CC0, 100, 4 * 60 / 100, ("sine", 261.63),
               ["electronic"], ("G major", 0.9),
               [{"bpm": "100", "key": "c", "mode": "maj", "genres": ["electronic"]},
                {"bpm": "100", "key": "c", "mode": "maj", "genres": ["electronic", "house / techno"]}]),
    "100006": ("strange_noise_128bpm_take2", "noisy", BY, 128, 8 * 60 / 128, ("clicks", 60 / 128),
               ["noise", "experimental"], ("D minor", 0.2),
               [{"bpm": "64", "defined_tempo": False, "key": "none", "mode": "none", "genres": []}]),
    "100007": ("Lost loop", "nobody", CC0, 120, 2.0, None, ["loop"], ("C major", 0.5), []),
}


def make_dataset(folder):
    """A tiny made-up Freesound Loop Dataset, laid out like the real one:
    (FSL10K.zip, annotations.zip)."""
    os.makedirs(folder, exist_ok=True)
    zpath = os.path.join(folder, "FSL10K.zip")
    apath = os.path.join(folder, "annotations.zip")
    meta = {}
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z, zipfile.ZipFile(apath, "w") as a:
        for sid, (name, user, lic, bpm, seconds, sound, tags, (tonality, conf), expert) in FIXTURE.items():
            meta[sid] = {"username": user, "name": name, "license": lic, "tags": tags, "num_ratings": 1,
                         "avg_rating": 4.0, "num_downloads": int(sid) - 100000, "id": int(sid),
                         "pack_name": "Test pack", "annotations": {"bpm": bpm}}
            if sound:
                wav = os.path.join(folder, f"{sid}.wav")
                if sound[0] == "clicks":
                    tone_wav(wav, seconds, clicks_every=sound[1])
                else:
                    tone_wav(wav, seconds, freq=sound[1], level=0.3)
                z.write(wav, f"audio/wav/{sid}_{user}.wav.wav")
                os.remove(wav)
            z.writestr(f"ac_analysis/{sid}_{user}_analysis.json",
                       json.dumps({"tempo": bpm, "tonality": tonality, "tonality_confidence": conf}))
            for n, ann in enumerate(expert):
                a.writestr(f"annotations/{n + 1}/sound-{sid}.json", json.dumps(ann))
        z.writestr("metadata.json", json.dumps(meta))
        z.writestr("parent_genres.json", json.dumps({"100002": ["bass music", "electronic"]}))
    return zpath, apath


class RangeServer:
    """A local web server for the download tests: serves files with HTTP
    ranges, slowly if asked, and fails the first request with 500 if asked."""

    def __init__(self, folder):
        self.folder = folder
        self.ranges = []
        self.fail_next = 0
        self.slow = 0.0
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.ranges.append(self.headers.get("Range"))
                if outer.fail_next:
                    outer.fail_next -= 1
                    self.send_error(500)
                    return
                path = os.path.join(outer.folder, self.path.split("?")[0].lstrip("/"))
                if not os.path.isfile(path):
                    self.send_error(404)
                    return
                size = os.path.getsize(path)
                start = 0
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    start = int(rng[6:].split("-")[0] or 0)
                if start >= size:
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206 if rng else 200)
                self.send_header("Content-Length", str(size - start))
                if rng:
                    self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
                self.end_headers()
                with open(path, "rb") as f:
                    f.seek(start)
                    while True:
                        block = f.read(16384)
                        if not block:
                            break
                        try:
                            self.wfile.write(block)
                        except OSError:
                            return
                        if outer.slow:
                            time.sleep(outer.slow)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def md5_file(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def library_model_tests(library, song_mod, scratch):
    """The library without ffmpeg or the engine."""
    data = os.path.join(scratch, "dataset")
    zpath, apath = make_dataset(data)

    # Choosing a tempo, key, kind and style, and leaving out what may not be used.
    entries, left_out = library.plan(zpath, apath)
    by = {e["fs_id"]: e for e, _m in entries}
    check(sorted(by) == [100001, 100002, 100005, 100006],
          f"only CC0 and CC BY loops are kept: {sorted(by)}")
    check(left_out == {"licence": 2, "no sound": 1}, f"  left out: {left_out} (NC and Sampling+; one with no sound)")
    d, b, a, n = by[100001], by[100002], by[100005], by[100006]
    check(d["name"] == "Funky Drums" and d["category"] == "Drums" and d["bpm"] == 90 and d["bpm_from"] == "expert",
          f"a drum loop: {d['name']!r}, {d['category']}, {d['bpm']} from {d['bpm_from']}")
    check(d["key"] is None and d["key_from"] == "expert",
          f"  the experts heard no key, so it has none (not the analysis's C major): {d['key']}")
    check(d["license"] == "CC0" and d["url"] == "https://freesound.org/s/100001/" and d["creator"] == "drummer",
          f"  licence, creator and address: {d['license']}, {d['creator']}, {d['url']}")
    check(d["styles"] == ["Live sounds"], f"  style from the experts: {d['styles']}")
    check(b["name"] == "Deep Bass Loop" and b["category"] == "Bass" and b["bpm"] == 120 and b["bpm_from"] == "creator",
          f"a bass loop: {b['name']!r}, {b['category']}, {b['bpm']} from {b['bpm_from']}")
    check(b["key"] == {"root": 9, "mode": "minor"} and b["key_from"] == "analysis" and b["key_sure"],
          f"  key from the analysis, sure enough: {b['key']} {b['key_sure']}")
    check(b["styles"] == ["Bass music", "Electronic"] and b["license"] == "CC BY 3.0",
          f"  style from the dataset, CC BY: {b['styles']}, {b['license']}")
    check(a["key"] == {"root": 0, "mode": "major"} and a["key_from"] == "expert" and a["category"] == "Synths",
          f"the experts' key comes before the analysis's: {a['key']} ({a['key_from']}), {a['category']}")
    check(n["bpm"] == 128 and n["bpm_from"] == "creator" and n["key"] is None and n["name"] == "Strange noise take2",
          f"no steady tempo heard by the experts: the maker's {n['bpm']}; name {n['name']!r}; key {n['key']}")
    check(n["category"] == "Other", f"  a noise is Other: {n['category']}")
    check(library.choose_key([], "D minor", 0.2)[2] is False, "a key the analysis is unsure of is not used to move a loop")

    check(library.beats_and_fit(8 * 60 / 90, 90) == (8, 90.0, True), "2 bars at 90: 8 beats, cut cleanly")
    beats, file_bpm, clean = library.beats_and_fit(5.40, 90)
    check(beats == 8 and abs(file_bpm - 8 * 60 / 5.40) < 0.01 and clean,
          f"a loop a little long is fitted exactly: {beats} beats at {file_bpm}")
    check(library.beats_and_fit(6.2, 90)[2] is False, "a loop cut off the beat is marked")
    check(library.clean_name("Song7_DRUMS_Fa_3:4_120bpms.wav", 120) == "Song7 DRUMS Fa 3:4"
          and library.clean_name("120.wav", 120) == "",
          "names lose file endings and tempo words")
    check(library.bpm_from_name("my beat 120bpm") == 120 and library.bpm_from_name("Funk 95 BPM take 2") == 95
          and library.bpm_from_name("guitar take 3") is None, "a tempo is found in a file name")

    # Moving to the song's key: the nearer way, never more than 6.
    am, cmaj, emaj = {"root": 9, "mode": "minor"}, {"root": 0, "mode": "major"}, {"root": 4, "mode": "major"}
    check(library.shift_to(am, 0, "major") == 0 and library.shift_to(am, 0, "minor") == 3
          and library.shift_to(cmaj, 9, "major") == -3 and library.shift_to(emaj, 10, "major") == 6,
          "keys: A minor in C major 0, in C minor +3; C major to A major -3; E to B flat +6")
    assert all(abs(library.shift_to({"root": r, "mode": m}, s, sm)) <= 6
               for r in range(12) for s in range(12) for m in ("major", "minor") for sm in ("major", "minor"))

    # The download: stopped half way, gone on with, a damaged one, a server error.
    served = os.path.join(scratch, "served")
    os.makedirs(served)
    big = os.path.join(served, "FSL10K.zip")
    shutil.copy(zpath, big)
    with open(big, "ab") as f:
        f.write(os.urandom(2_000_000))   # bigger, so stopping part way is easy
    size, md5 = os.path.getsize(big), md5_file(big)
    server = RangeServer(served)
    dest = os.path.join(scratch, "dl", "FSL10K.zip")
    try:
        cancel = threading.Event()
        server.slow = 0.01
        seen = []

        def progress(have, total):
            seen.append(have)
            if have > total // 3:
                cancel.set()
        try:
            library.download(server.url + "FSL10K.zip?download=1", dest, size, md5, progress, cancel)
            check(False, "a stopped download raises Cancelled")
        except library.Cancelled:
            part = os.path.getsize(dest + ".part")
            check(size // 3 < part < size and not os.path.exists(dest),
                  f"stopped a third of the way: {part:,} of {size:,} bytes kept in .part")
        server.slow = 0
        server.ranges.clear()
        server.fail_next = 1
        library.download(server.url + "FSL10K.zip?download=1", dest, size, md5, None, None, wait=0.05)
        check(server.ranges[-1] == f"bytes={part}-" and len(server.ranges) == 2,
              f"it goes on from where it stopped, after a server error: {server.ranges}")
        check(os.path.exists(dest) and not os.path.exists(dest + ".part") and md5_file(dest) == md5,
              "  the whole file is there and checked")
        bad = os.path.join(scratch, "dl", "bad.zip")
        try:
            library.download(server.url + "FSL10K.zip", bad, size, "0" * 32, None, None)
            check(False, "a damaged download is refused")
        except library.LibraryError as e:
            check("damaged" in str(e) and not os.path.exists(bad) and not os.path.exists(bad + ".part"),
                  f"a damaged download is refused and removed: {e}")
        try:
            library.download(server.url + "nothing.zip", bad, size, md5, None, None, attempts=2, wait=0.01)
            check(False, "a missing file is said")
        except library.LibraryError as e:
            check("try again later" in str(e), f"a download that can't be had is said plainly: {e}")
    finally:
        server.close()

    # Room on the disk, said in plain words.
    job = library.Job(lambda w: None, files=[{"name": "x.zip", "url": "", "size": 10 ** 15, "md5": ""}],
                      folder=os.path.join(scratch, "dl2"), library=os.path.join(scratch, "lib2"))
    words = job.check_space()
    check(words is not None and "not enough room" in words and "GB free" in words,
          f"not enough room is said: {words}")
    need, keep = library.space_needed(library.SOURCE, os.path.join(scratch, "nothing"))
    check(12e9 < need < 14e9 and 3e9 < keep < 5e9,
          f"the real library: {library.gigabytes(need)} needed at the peak, {library.gigabytes(keep)} kept")

    # Finding loops.
    lib = []
    for e, _m in entries:
        seconds = FIXTURE[str(e["fs_id"])][4]
        beats, file_bpm, clean = library.beats_and_fit(seconds, e["bpm"])
        lib.append(library._ready(dict(e, seconds=seconds, lufs=-20.0, beats=beats, file_bpm=file_bpm,
                                       clean_cut=clean, gain_db=0.0), "library"))
    check([lp["name"] for lp in library.find(lib, category="Drums")] == ["Funky Drums"], "find by kind")
    check([lp["fs_id"] for lp in library.find(lib, words="bass")] == [100002], "find by words")
    check([lp["fs_id"] for lp in library.find(lib, tempo="near", song_tempo=118)] == [100002, 100006],
          "find near the song's tempo (118: 120 and 128)")
    check([lp["fs_id"] for lp in library.find(lib, key="song", song_key=(0, "major"))] == [100002, 100005],
          "find loops in the song's key as they are (C major: A minor and C major)")
    check([lp["fs_id"] for lp in library.find(lib, sort="popular")] == [100006, 100005, 100002, 100001],
          "most downloaded first")
    many = [dict(lib[0], name=f"Loop {i}", fs_id=i, _hay=None) for i in range(8000)]
    t = time.monotonic()
    library.find(many, words="loop 7", sort="tempo")
    check(time.monotonic() - t < 1.0, f"finding among 8,000 loops is quick: {time.monotonic() - t:.3f} s")
    words = library.describe(by_id(lib, 100002))
    check(words == "Deep Bass Loop, Bass, 120 beats a minute, A minor, 1 bar",
          f"a recorded loop is said: {words!r}")

    # Songs with recorded loops.
    Song = song_mod.Song
    libdir = os.path.join(scratch, "lib")
    os.makedirs(libdir, exist_ok=True)
    for lp in lib:
        open(os.path.join(libdir, lp["file"]), "wb").close()
    mine_dir = os.path.join(scratch, "mine")
    os.makedirs(mine_dir)
    open(os.path.join(mine_dir, "hit.wav"), "wb").close()
    resolve = library.resolver(libdir, mine_dir)
    song = Song()
    song.tempo = 120
    i, said = song.paste(by_id(lib, 100001), 0, 0, times=2)
    check(said == "Pasted Funky Drums 2 times on Recorded drums, a new track, bars 1 to 4.", f"paste: {said!r}")
    check(song.end() == 16 and "_hay" not in song.tracks[0]["items"][0]["loop"]
          and "tags" not in song.tracks[0]["items"][0]["loop"], "  2 bars each; the song keeps no search words")
    song.paste(by_id(lib, 100002), 0, 0)
    song.root, song.mode = 0, "minor"
    oneshot = library._ready({"id": "mine:hit.wav", "name": "Hit", "file": "hit.wav", "category": "My loops",
                              "seconds": 2.6, "bpm": None, "beats": None, "stretch": False, "key": None}, "mine")
    _i, said = song.paste(oneshot, 16, 0)
    check(song.tracks[2]["name"] == "My loops" and song.tracks[2]["items"][0]["loop"]["beats"] == 6,
          f"a loop of your own with no tempo plays as it is: 2.6 s at 120 takes 6 beats ({said})")
    sent = song.engine_tracks("/drums", "", resolve)
    drums_clip, bass_clip, mine_clip = sent[0]["clips"][0], sent[1]["clips"][0], sent[2]["clips"][0]
    check(sent[0]["sound"] == {"kind": "audio"} and drums_clip["audio"]["stretch"] and drums_clip["audio"]["bpm"] == 90
          and drums_clip["audio"]["beats"] == 8 and drums_clip["audio"]["semitones"] == 0
          and drums_clip["audio"]["file"] == os.path.join(libdir, "100001.flac"),
          f"what is sent for a recorded loop: {drums_clip['audio']}")
    check(bass_clip["audio"]["semitones"] == 3, f"  A minor in a C minor song goes up 3: {bass_clip['audio']['semitones']}")
    check(not mine_clip["audio"]["stretch"] and mine_clip["length"] == 6, f"  your own loop is not stretched: {mine_clip}")
    said = song.toggle_follow_key()
    check(song.engine_tracks("/drums", "", resolve)[1]["clips"][0]["audio"]["semitones"] == 0
          and said == "Recorded loops keep their own key.", f"K: {said}")
    song.toggle_follow_key()
    words = song.what_is_at(1)
    check(words == "Bar 1 beat 2: Recorded drums, Funky Drums; Recorded bass, Deep Bass Loop.", f"what is here: {words!r}")

    path = os.path.join(scratch, "With loops" + song_mod.EXTENSION)
    song.name = "With loops"
    song.save(path)
    again = Song.load(path)
    check(again.to_json() == song.to_json(), "a song with recorded loops is saved and opened again the same")
    check(again.missing(resolve) == [], "  nothing missing")
    os.remove(os.path.join(libdir, "100002.flac"))
    again = Song.load(path)
    missing = again.missing(resolve)
    check([lp["name"] for lp in missing] == ["Deep Bass Loop"] and len(again.tracks) == 3,
          f"a missing loop is found and kept in the song: {[lp['name'] for lp in missing]}")
    check(len(again.engine_tracks("/drums", "", resolve)[1]["clips"]) == 0, "  and not sent to the engine")
    again.save(path)
    check("Deep Bass Loop" in open(path).read(), "  saving keeps it")

    # Credits.
    text = song.credits()
    check(text is not None and '"Deep Bass Loop" by bassist, https://freesound.org/s/100002/, licensed CC BY 3.0.' in text,
          "the credits name the CC BY loop, its maker, its address and licence")
    check("With thanks" in text and '"Funky Drums" by drummer' in text and text.index("Deep Bass") < text.index("With thanks"),
          "  and thank the CC0 one after")
    check("Nice Pad" not in text and "Hit" not in text, "  nothing else")
    check(Song().credits() is None, "a song with no recorded loops has no credits")


def by_id(loops_list, fs_id):
    return next(lp for lp in loops_list if lp.get("fs_id") == fs_id)


def library_build_tests(library, scratch, ffmpeg="ffmpeg"):
    """Makes the library from the made-up dataset with ffmpeg."""
    data = os.path.join(scratch, "dataset-build")
    zpath, apath = make_dataset(data)
    out = os.path.join(scratch, "library")
    said = []
    index = library.build(zpath, apath, out, lambda n, of: said.append((n, of)), ffmpeg=ffmpeg)
    files = sorted(f for f in os.listdir(out))
    check(files == ["100001.flac", "100002.flac", "100005.flac", "100006.flac", "index.json"],
          f"the library is made: {files}")
    check(said[-1] == (4, 4) and not index["failed"], f"  progress said: {said[-1]}; failed {index['failed']}")
    loops_ = library.load_index(out)
    d = by_id(loops_, 100001)
    check(d["beats"] == 8 and abs(d["seconds"] - 8 * 60 / 90) < 0.01 and d["clean_cut"] and d["sound"] == "audio-drums",
          f"  measured: {d['beats']} beats, {d['seconds']} s")
    check(all(isinstance(lp["lufs"], float) for lp in loops_) and all(-20 <= lp["gain_db"] <= 15 for lp in loops_),
          f"  loudness: {[lp['lufs'] for lp in loops_]}, gain {[lp['gain_db'] for lp in loops_]}")
    with open(os.path.join(out, "100001.flac"), "rb") as f:
        check(f.read(4) == b"fLaC", "  the sounds are FLAC")
    # Stopped part way and made again: what was made is kept.
    os.remove(os.path.join(out, "index.json"))
    index = library.build(zpath, apath, out, ffmpeg=ffmpeg)
    check(len(index["loops"]) == 4, "made again from where it was")
    return out, loops_


def library_lock_test(library, scratch):
    """Two Sona Studio windows never get the loop library at the same time."""
    folder = os.path.join(scratch, "lock-test")
    said = []

    class Slow(library.Job):
        def _run(self):
            time.sleep(0.8)
            return True
    a = Slow(said.append, None, lambda ok: said.append(("first", ok)), folder=folder)
    b = Slow(said.append, None, lambda ok: said.append(("second", ok)), folder=folder)
    a.start()
    time.sleep(0.2)
    b.start()
    b.thread.join()
    a.thread.join()
    c = Slow(said.append, None, lambda ok: said.append(("later", ok)), folder=folder)
    c.start()
    c.thread.join()
    check(said == ["The loop library is already being got by another Sona Studio window. It goes on there.",
                   ("second", False), ("first", True), ("later", True)],
          f"only one window gets the loop library at a time, and the next may once it is done: {said}")


def library_job_test(library, scratch, ffmpeg="ffmpeg"):
    """Get the loop library from start to end, from a local web server."""
    data = os.path.join(scratch, "dataset-job")
    zpath, apath = make_dataset(data)
    with zipfile.ZipFile(zpath, "a") as z:      # big enough to stop part way
        z.writestr("padding.bin", os.urandom(2_000_000), compress_type=zipfile.ZIP_STORED)
    files = [{"name": "FSL10K.zip", "url": None, "size": os.path.getsize(zpath), "md5": md5_file(zpath)},
             {"name": "annotations.zip", "url": None, "size": os.path.getsize(apath), "md5": md5_file(apath)}]
    server = RangeServer(data)
    for f in files:
        f["url"] = server.url + f["name"] + "?download=1"
    said, done = [], []
    folder, lib = os.path.join(scratch, "job-dl"), os.path.join(scratch, "job-lib")
    try:
        # Sona Studio closed while it downloads: it is to go on next time.
        server.slow = 0.05
        job = library.Job(said.append, None, done.append, ffmpeg=ffmpeg, files=files, library=lib, folder=folder)
        job.start()
        time.sleep(0.6)
        job.stop(closing=True)
        job.thread.join(10)
        part = os.path.join(folder, "FSL10K.zip.part")
        check(library.Job.unfinished(folder) and os.path.exists(part) and done == [False] and not said,
              f"closed while downloading: it goes on next time ({os.path.getsize(part) if os.path.exists(part) else 0}"
              " bytes kept, nothing said)")
        server.slow = 0
        server.ranges.clear()
        job = library.Job(said.append, None, done.append, ffmpeg=ffmpeg, files=files, library=lib, folder=folder)
        job.run()
        check(server.ranges[0] not in (None, "bytes=0-"), f"  and it went on from there: {server.ranges[0]}")
        done.remove(False)
    finally:
        server.close()
    check(done == [True] and "ready: 4 recorded loops" in said[-1], f"Get the loop library: {said[-1]}")
    check(not os.path.exists(os.path.join(folder, "FSL10K.zip")) and library.installed(lib)
          and not library.Job.unfinished(folder), "  the download is removed, the library is there")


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


def engine_tests(studio, surge, demo, extra=""):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import library, loops, song as song_mod
    from sonastudio.engine import Engine
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="studio-test-")
    model_tests(loops, song_mod, scratch)
    library_model_tests(library, song_mod, scratch)
    library_build_tests(library, scratch)
    library_job_test(library, scratch)
    check(len([f for f in os.listdir(drums) if f.endswith(".wav")]) == len(loops.drums.KIT),
          f"the drum kit was made: {sorted(os.listdir(drums))}")

    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch, "TMPDIR": scratch, "XDG_RUNTIME_DIR": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"),
        "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "SONA_STUDIO_PLUGIN_PATH": surge + (":" + extra if extra else ""),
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
    time.sleep(0.2)             # (a mute fades the track out over a block or two)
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

    volume_click_loud_tests(engine, loops, song_mod, drums, patches, scratch)
    sounds_engine_tests(engine, loops, song_mod, drums, patches, scratch, bool(extra))
    recorded_loop_tests(engine, song_mod, scratch, read_wav)

    if demo:
        make_demo(engine, loops, song_mod, drums, patches, demo)

    code = engine.close(timeout=30)
    check(code == 0, f"the engine quits cleanly (exit {code})")
    midi_engine_tests(studio, env, loops, song_mod, drums, patches, scratch)
    mic_engine_tests(studio, env, loops, song_mod, drums, patches, scratch)
    errors.close()
    scan_tests(studio, surge, loops, song_mod, drums, scratch)
    if failures:
        with open(os.path.join(scratch, "engine.log")) as f:
            print("engine's own messages:\n  " + "\n  ".join(f.read().splitlines()[-30:]))
    print(f"took {time.monotonic() - started:.1f} s")


# ----- MIDI keyboards, playing live, recording, parts -----

def midi_model_tests(loops, song_mod, scratch):
    """Notes in words, parts, tidying and changing notes: no engine."""
    from sonastudio import notes, parts
    Song = song_mod.Song
    check((notes.note_name(60), notes.note_name(61), notes.note_name(61, True), notes.note_name(21), notes.note_name(108))
          == ("C 4", "C sharp 4", "D flat 4", "A 0", "C 8"), "notes are named with their octave, middle C is C 4")
    check(notes.uses_flats(5, "major") and notes.uses_flats(0, "minor") and not notes.uses_flats(7, "major")
          and not notes.uses_flats(9, "minor"), "flat keys call the black keys flats, sharp keys sharps")
    chords = {(60, 64, 67): "C major", (57, 60, 64): "A minor", (64, 67, 72): "C major", (60, 64, 67, 70): "C seventh",
              (57, 60, 64, 67): "A minor seventh", (60, 64, 67, 69): "C sixth", (62, 65, 68): "D diminished",
              (60, 65, 67): "C suspended fourth", (60, 61, 62): None, (60, 64): None}
    got = {k: notes.chord_name(k) for k in chords}
    check(got == chords, f"chords are named: {[v for v in got.values() if v]}")
    check((notes.played_words([60]), notes.played_words([60, 64]), notes.played_words([58, 62, 65], True),
           notes.played_words([36, 42], drum_track=True))
          == ("C 4", "C 4, E 4", "B flat major", "kick, closed hi-hat"), "what is played is said: a note, two notes, a chord, drums")
    lengths = {0.25: "a sixteenth note", 0.5: "an eighth note", 0.47: "an eighth note", 0.75: "a dotted eighth note",
               1: "a quarter note", 1.2: "about a quarter note", 1.5: "a dotted quarter note", 2: "a half note",
               3: "a dotted half note", 4: "a whole note", 8: "2 bars", 0.62: "about a dotted eighth note",
               1 / 3: "an eighth note of a triplet", 0.1: "very short", 1.25: "1 and a quarter beats",
               2.5: "2 and a half beats", 6: "6 beats"}
    got = {k: notes.length_words(k) for k in lengths}
    check(got == lengths, f"lengths are said as note values: {[v for k, v in got.items() if lengths[k] != v] or 'all'}")
    places = {0: "bar 1 beat 1", 5: "bar 2 beat 2", 5.5: "bar 2 beat 2 and a half", 5.25: "bar 2 beat 2 and a quarter",
              5.75: "bar 2 beat 2 and three quarters", 5.03: "bar 2 beat 2", 5.1: "a little after bar 2 beat 2",
              4.93: "a little before bar 2 beat 2"}
    got = {k: notes.place_words(k) for k in places}
    check(got == places, f"places are said to the sixteenth note: {[v for k, v in got.items() if places[k] != v] or 'all'}")
    check([notes.loudness_words(v) for v in (20, 52, 96, 108, 124)] == ["very soft", "soft", "medium", "loud", "very loud"]
          and all(notes.loudness_words(v) == name for name, v in notes.LEVELS), "loudness is said in words")
    check(notes.describe({"pitch": 60, "beat": 5, "length": 1, "velocity": 108}) == "C 4, bar 2 beat 2, a quarter note, loud"
          and notes.describe({"pitch": 38, "beat": 1, "length": 0.25, "velocity": 90}, drum_track=True)
          == "snare, bar 1 beat 2, medium", "a note is one line: C 4, bar 2 beat 2, a quarter note, loud")
    check((notes.key_pitch("a", 4), notes.key_pitch("w", 4), notes.key_pitch("k", 4), notes.key_pitch("a", 3),
           notes.key_pitch("q", 4), notes.key_pitch("a", 4, True), notes.key_pitch("s", 4, True))
          == (60, 61, 72, 48, None, 36, 38), "the computer's keys: A is C, W the black key after it; on drums A is the kick")
    check("white keys from C 4" in notes.keys_words(4) and "A kick, S snare" in notes.keys_words(4, True),
          "the keys are said when Play notes starts")

    # What was played becomes a part on the song.
    song = Song()
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)        # bars 1 to 4 of Electric piano
    played = [{"pitch": 60, "beat": 16.02, "length": 0.9, "velocity": 100},
              {"pitch": 64, "beat": 17.03, "length": 0.45, "velocity": 80},
              {"pitch": 67, "beat": 21.9, "length": 1.2, "velocity": 110}]
    i, said = parts.from_recording(song, 0, 16, played)
    check(i == 0 and said == "Recorded 3 notes on Electric piano, bars 5 to 6.", f"a recording becomes a part: {said!r}")
    item = song.tracks[0]["items"][1]
    part = item["loop"]
    check(item["start"] == 16 and part["kind"] == "part" and part["name"] == "Part 1" and part["bars"] == 2
          and [n["beat"] for n in part["notes"]] == [0.02, 1.03, 5.9], "  whole bars, from the bar it began in, its notes counted from there")
    check(song.what_is_at(16) == "Bar 5: Electric piano, Part 1.", f"  it is in the song like a loop: {song.what_is_at(16)!r}")
    i, said = parts.from_recording(song, 0, 0, [{"pitch": 60, "beat": 0.0, "length": 1, "velocity": 100}])
    check(i == 1 and said == "Recorded 1 note on Electric piano 2, a new track, because Electric piano already has a "
                             "loop there, bar 1.", f"where the track is taken, a new track with the same sound: {said!r}")
    check(parts.from_recording(song, 0, 32, []) == (None, "Nothing was played, so nothing was recorded."),
          "nothing played: nothing recorded")
    check(song.undo() == "Undid: record Part 2 on Electric piano 2, bar 1.", "undo names the recording")
    song.redo()
    c_major = [n["pitch"] for n in loops.realise(part, 0, "major")]
    check(c_major == [60, 64, 67] == [n["pitch"] for n in loops.realise(part, 9, "minor")],
          "a part keeps its notes in any key (and an older Sona Studio plays it as it is)")
    song.set_key(9, "minor")
    sent = song.engine_tracks("/drums", "")
    check([n["pitch"] for n in sent[0]["clips"][1]["notes"]] == [60, 64, 67] and sent[0]["clips"][0]["notes"][0]["pitch"] == 57,
          "  the song's key changed: the loop follows, the part does not")
    song.undo()
    path = os.path.join(scratch, "Parts" + song_mod.EXTENSION)
    song.name = "Parts"
    song.save(path)
    check(Song.load(path).to_json() == song.to_json(), "parts are kept in the song file")

    # Copy and paste.
    i, said = song.paste(part, 32, 0)
    check(i == 0 and said == "Pasted Part 1 on Electric piano, bars 9 to 10.", f"a part is pasted like a loop: {said!r}")
    song.tracks[0]["items"][2]["loop"]["notes"][0]["pitch"] = 72
    check(part["notes"][0]["pitch"] == 60, "  the copy is its own")
    song.undo()

    # Tidying the timing.
    said = parts.tidy(song, 0, 16)
    part = song.tracks[0]["items"][1]["loop"]       # (undo and redo made the song's tracks anew)
    check(said == "Tidied the timing of Part 1 to sixteenth notes: 3 of 3 notes changed.", f"tidy: {said!r}")
    check([(n["beat"], n["length"]) for n in part["notes"]] == [(0.0, 1.0), (1.0, 0.5), (6.0, 1.25)],
          f"  starts and lengths are on sixteenth notes: {[(n['beat'], n['length']) for n in part['notes']]}")
    check(parts.tidy(song, 0, 16) == "The timing of Part 1 is tidy already.", "  again: tidy already")
    check(parts.tidy(song, 0, 0) == "Pop chords, electric piano is one of Sona Studio's own loops: its timing is tidy "
                                    "already.", "  one of Sona's loops is tidy already")
    check(parts.tidy(song, 0, 100) == "Nothing on Electric piano here to tidy.", "  nothing there")
    check(song.undo() == "Undid: tidy the timing of Part 1." and song.tracks[0]["items"][1]["loop"]["notes"][0]["beat"] == 0.02,
          "  undo brings the played timing back")
    song.redo()

    # Changing notes by hand.
    item = song.tracks[0]["items"][1]
    edit = parts.Notes(song, 0, item)
    check(edit.lines() == ["C 4, bar 5 beat 1, a quarter note, loud", "E 4, bar 5 beat 2, an eighth note, medium",
                           "G 4, bar 6 beat 3, 1 and a quarter beats, loud"], f"the notes as lines: {edit.lines()}")
    said = [edit.move(1), edit.move(-1), edit.move(-1)]
    check(said == ["Bar 5 beat 1 and a quarter.", "Bar 5 beat 1.", "It is at the start of the part."], f"earlier and later: {said}")
    said = [edit.pitch(1), edit.pitch(12), edit.pitch(-13)]
    check(said == ["C sharp 4.", "C sharp 5.", "C 4."], f"up and down: {said}")
    said = [edit.length(1), edit.length(-1), edit.length(-1), edit.length(-1), edit.length(-1), edit.length(-1)]
    check(said == ["1 and a quarter beats.", "A quarter note.", "A dotted eighth note.", "An eighth note.",
                   "A sixteenth note.", "It is as short as it goes: a sixteenth note."], f"longer and shorter: {said}")
    said = [edit.loudness(-1), edit.loudness(1), edit.loudness(1), edit.loudness(1)]
    check(said == ["Medium.", "Loud.", "Very loud.", "It is as loud as it goes."], f"louder and softer: {said}")
    said = edit.add()
    check(said == "Added C 4, bar 5 beat 1 and a quarter." and edit.index == 1 and len(edit.notes) == 4,
          f"a note added after the one the person is on: {said!r}")
    said = edit.add(72, 50)
    check(said == "Added C 5, bar 5 beat 1 and a half." and edit.current()["velocity"] == 50,
          f"  and the note a keyboard played: {said!r}")
    said = edit.delete()
    check(said == "Deleted C 5, bar 5 beat 1 and a half." and len(edit.notes) == 4, f"delete: {said!r}")
    edit.index = len(edit.notes) - 1
    grown = [edit.add() for _ in range(3)]
    check(any(said.endswith(" The part is 3 bars long now.") for said in grown) and edit.beats == 12,
          f"a note past the end makes the part a bar longer: {grown}")
    song.paste(loops.BY_ID["keys-pop-chords"], 28, 0)           # bar 8: the part may grow no further than that
    undo_here = len(song.undo_stack)
    said = [edit.add() for _ in range(8)][-1]
    check(said == "There is no room for another note: the part ends here, and the track has a loop after it.",
          f"  but not into the next loop: {said!r}")
    said = edit.store()
    check(said == f"Part 1 now has {len(edit.notes)} notes." and item["loop"]["bars"] == 3
          and len(song.undo_stack) == undo_here + 1, f"closing puts them in the song, as one thing to undo: {said!r}")
    check(song.undo() == "Undid: change the notes of Part 1." and len(song.tracks[0]["items"][1]["loop"]["notes"]) == 3,
          "  and undo takes the whole visit back")
    unchanged = parts.Notes(song, 0, song.tracks[0]["items"][1])
    check(unchanged.store() is None, "  a visit that changed nothing leaves nothing to undo")
    edit = parts.Notes(song, 0, song.tracks[0]["items"][0])
    edit.pitch(1)
    said = edit.store()
    loop = song.tracks[0]["items"][0]["loop"]
    check(said == "Pop chords, electric piano is now a part of this song, Pop chords, changed, with 24 notes. It keeps "
                  "these notes when the key changes." and loop["kind"] == "part" and loop["name"] == "Pop chords, changed",
          f"one of Sona's loops, changed, becomes a part of this song: {said!r}")
    drum_song = Song()
    drum_song.paste(loops.BY_ID["drums-basic"], 0, 0)
    edit = parts.Notes(drum_song, 0, drum_song.tracks[0]["items"][0])
    check(edit.lines()[0] == "kick, bar 1 beat 1, loud" or edit.lines()[0].startswith("kick, bar 1 beat 1, "),
          f"on the drum track the notes are the drums: {edit.lines()[0]!r}")
    check(edit.pitch(1) == "rim click.", "  and up goes to the next drum of the kit")
    check(parts.has_instrument("drums") and parts.has_instrument("organ") and not parts.has_instrument("audio-drums"),
          "a track of recorded loops has no instrument to play")


def midi_engine_tests(studio, base_env, loops, song_mod, drums, patches, scratch):
    """A made-up MIDI keyboard, live notes, and recording, with the real
    engine and no sound card. Nothing here needs a MIDI device, and
    nothing is sent to one."""
    from sonastudio import parts
    from sonastudio.engine import Engine
    Song = song_mod.Song
    events = []

    def start_engine(extra=None):
        env = dict(base_env, SONA_STUDIO_TEST_MIDI="1", **(extra or {}))
        log = open(os.path.join(scratch, "engine-midi.log"), "a")
        e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log, on_event=events.append)
        ok = e.ready.wait(60) and not e.gone
        return e, ok, log

    engine, ok, log = start_engine()
    check(ok, "the engine starts again, for the MIDI tests")

    def send(song):
        return engine.call("song", timeout=120, bpm=song.tempo, master_db=song.master_db(),
                           tracks=song.engine_tracks(drums, patches))

    def peak(seconds):
        engine.call("state")
        time.sleep(seconds)
        return engine.call("state").get("null_peak", 0)

    def wait_event(name, seconds=3.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for ev in events:
                if ev.get("event") == name:
                    events.remove(ev)
                    return ev
            time.sleep(0.02)
        return None

    def heard_after(play, seconds=0.5):
        """How long after "play" is called sound is first heard, or None."""
        engine.call("state")
        began = time.monotonic()
        play()
        while time.monotonic() - began < seconds:
            if engine.call("state").get("null_peak", 0) > 0.004:
                return time.monotonic() - began
            time.sleep(0.002)
        return None

    m = engine.call("midi")
    check(m.get("ok") and isinstance(m.get("keyboards"), list)
          and not [k for k in m["keyboards"] if k.lower().startswith("midi through")],
          f"the keyboards there are: {m.get('keyboards')} (the kernel's Midi Through is not one)")

    # A keyboard is plugged in and taken out while a song plays: the song goes on.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=8)       # t1
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 1)            # t2
    send(song)
    engine.call("play", loop=[0, 16], **{"from": 0})
    time.sleep(0.5)
    before = engine.call("state")
    engine.call("midi_test", connect="Made-up keys")
    ev = wait_event("midi_connected")
    check(ev is not None and ev.get("name") == "Made-up keys" and "Made-up keys" in ev.get("keyboards", []),
          f"a keyboard plugged in is told to the window: {ev}")
    time.sleep(1.0)
    engine.call("midi_test", disconnect="Made-up keys")
    ev = wait_event("midi_disconnected")
    check(ev is not None and ev.get("name") == "Made-up keys" and "Made-up keys" not in ev.get("keyboards", ["x"]),
          f"and one taken out: {ev}")
    time.sleep(1.0)
    after = engine.call("state")
    moved = (after.get("beat", 0) - before.get("beat", 0)) % 16
    check(after.get("playing") and 3.5 < moved < 6.5 and after.get("null_peak", 0) > 0.02,
          f"  the song went on playing all the while ({moved:.2f} beats in about 2.5 seconds)")
    engine.call("stop")
    engine.call("midi_test", connect="Made-up keys")
    wait_event("midi_connected")

    # Live notes go to the track named, through its instrument, with the song stopped.
    for _ in range(20):         # (the piano rings on for a while)
        if peak(0.3) < 0.001:
            break
    check(peak(0.3) < 0.001, "the song is stopped and silent")
    r = engine.call("live", track="t1")
    check(r.get("ok") and r.get("track") == "t1" and r.get("instrument") is True, f"the drum track is the one to play: {r}")
    delays = []
    for _ in range(5):
        d = heard_after(lambda: engine.call("note", on=True, pitch=38, velocity=110))
        engine.call("note", on=False, pitch=38)
        delays.append(d)
        time.sleep(0.4)
    check(all(d is not None and d < 0.06 for d in delays),
          f"a note from the computer's keys sounds at once: {[round(d * 1000) if d else None for d in delays]} ms")
    d = heard_after(lambda: engine.call("midi_test", message=[0x99, 36, 100]))    # a pad on channel 10
    engine.call("midi_test", message=[0x89, 36, 0])
    check(d is not None and d < 0.06, f"and a note from a keyboard: {round(d * 1000) if d else None} ms")
    time.sleep(0.5)
    engine.call("live", track="t2")
    d = heard_after(lambda: engine.call("midi_test", message=[0x90, 60, 100]))
    time.sleep(0.3)
    held = peak(0.2)
    engine.call("midi_test", message=[0x80, 60, 0])
    time.sleep(1.5)
    released = peak(0.3)
    check(d is not None and d < 0.08 and held > 0.01 and released < held / 10,
          f"the piano's track: a key sounds ({round(d * 1000) if d else None} ms) and stops when let go "
          f"({held:.3f}, then {released:.4f})")
    song.toggle(1, "mute")
    send(song)
    time.sleep(0.2)             # (a mute fades the track out over a block or two)
    engine.call("midi_test", message=[0x90, 60, 100])
    muted = peak(0.4)
    engine.call("midi_test", message=[0x80, 60, 0])
    song.toggle(1, "mute")
    send(song)
    check(muted < 0.001, f"  it is that track which plays: muted, nothing is heard ({muted:.4f})")

    # A key held when the track is left is let go.
    engine.call("midi_test", message=[0x90, 64, 100])
    time.sleep(0.3)
    engine.call("live", track="t1")
    time.sleep(1.5)
    check(peak(0.3) < 0.003, "going to another track lets go of the keys held on the one before")

    # The pedal holds a note; without it the note ends when the key comes up.
    organ = Song()
    organ.tempo = 120
    organ.paste(loops.BY_ID["keys-organ-pop"] if "keys-organ-pop" in loops.BY_ID else
                next(lp for lp in loops.LOOPS if lp["sound"] == "organ"), 0, 0)
    organ.toggle(0, "mute")
    send(organ)
    organ.toggle(0, "mute")
    organ.tracks[0]["items"].clear()        # the organ's track, with nothing on it
    send(organ)
    engine.call("live", track=organ.tracks[0]["id"])
    engine.call("midi_test", message=[0x90, 60, 100])
    time.sleep(0.3)
    engine.call("midi_test", message=[0xB0, 64, 127])
    engine.call("midi_test", message=[0x80, 60, 0])
    time.sleep(0.8)
    with_pedal = peak(0.3)
    engine.call("midi_test", message=[0xB0, 64, 0])
    time.sleep(1.0)
    pedal_up = peak(0.3)
    check(with_pedal > 0.01 and pedal_up < with_pedal / 10,
          f"the pedal holds a note on a track with no loops on it ({with_pedal:.3f}), until it comes up ({pedal_up:.4f})")

    # A track with no instrument, and no track.
    engine.call("song", bpm=120, master_db=-6.0,
                tracks=[{"id": "a1", "sound": {"kind": "audio"}, "gain_db": 0.0, "audible": True, "clips": []}])
    r = engine.call("live", track="a1")
    n = engine.call("note", on=True, pitch=60)
    engine.call("midi_test", message=[0x90, 60, 100])
    ev = wait_event("midi_unused")
    check(r.get("instrument") is False and n.get("ok") is False and "no instrument" in n.get("error", "")
          and ev is not None and ev.get("reason") == "no instrument",
          f"a track of recorded loops has no instrument: {n.get('error')!r}, {ev}")
    engine.call("live", track=None)
    engine.call("midi_test", message=[0x90, 60, 100])
    ev = wait_event("midi_unused")
    check(ev is not None and ev.get("reason") == "no track", f"and with no track, the window is told: {ev}")
    engine.call("midi_test", message=[0x80, 60, 0])

    # The window can be told each note a keyboard plays.
    engine.call("midi_echo", on=True)
    engine.call("midi_test", message=[0x90, 67, 90])
    ev = wait_event("note")
    engine.call("midi_test", message=[0x80, 67, 0])
    off = wait_event("note")
    engine.call("midi_echo", on=False)
    check(ev == {"event": "note", "on": True, "pitch": 67, "velocity": 90} and off is not None and off.get("on") is False,
          f"notes are told to the window when it asks: {ev}")

    # Recording. A player who plays the snare exactly when each click is
    # heard: the notes must be on the beats. The drum track is muted, so
    # only the clicks are heard (by the player, and in what is measured).
    def record_on_clicks(e, tempo, start, send_song):
        quiet = Song()
        quiet.tempo = tempo
        quiet.paste(loops.BY_ID["drums-basic"], 0, 0)
        quiet.toggle(0, "mute")
        send_song(e, quiet)
        e.call("live", track="t1")
        e.call("click", on=True)
        e.call("midi_test", play_on_clicks=38, count=12, ms=100)
        r = e.call("record", **{"from": start, "count_in": 4})
        ok = r.get("ok") and r.get("recording") and r.get("playing") and r.get("beat", 0) < start - 3.9
        time.sleep((4.5 + 8.6) * 60 / tempo)
        r = e.call("record_stop")
        e.call("click", on=False)
        return ok, r

    def send_to(e, a_song):
        return e.call("song", timeout=120, bpm=a_song.tempo, master_db=a_song.master_db(),
                      tracks=a_song.engine_tracks(drums, patches))

    recorded = None
    for tempo, start in ((120, 4), (97, 0)):
        ok, r = record_on_clicks(engine, tempo, start, send_to)
        got = r.get("notes", [])
        off = [abs(n["beat"] - round(n["beat"])) * 60000 / tempo for n in got]
        beats = [round(n["beat"]) for n in got]
        lengths = [n["length"] * 60000 / tempo for n in got]
        check(ok and r.get("ok") and beats == list(range(start, start + 8)) and max(off, default=99) < 3.0
              and all(85 < ms < 115 for ms in lengths) and r.get("from") == start and r.get("end", 0) > start + 7.9,
              f"recording at {tempo} beats a minute from beat {start}, after a count-in"
              f"{' that begins before the start of the song' if start == 0 else ''}: 8 notes played on the clicks are "
              f"within {max(off, default=99):.2f} ms of the beats (and the four played in the count-in are left out)")
        if recorded is None:
            recorded = (tempo, start, got)
    check(not engine.call("state").get("recording"), "  and the recording is over")

    # The count-in clicks even with the click off; after it the click is as it was set.
    quiet = Song()
    quiet.tempo = 120
    quiet.paste(loops.BY_ID["drums-basic"], 0, 0)
    quiet.toggle(0, "mute")
    send(quiet)
    engine.call("live", track="t1")
    engine.call("record", **{"from": 8, "count_in": 4})
    time.sleep(0.3)
    count_in = peak(1.8)
    time.sleep(0.5)
    in_song = peak(1.0)
    r = engine.call("record_stop")
    check(count_in > 0.05 and in_song < 0.001 and r.get("ok") and r.get("notes") == [],
          f"with the click off, the count-in still clicks ({count_in:.2f}) and the song after it does not ({in_song:.4f})")
    r = engine.call("record_stop")
    check(r.get("ok") is False, f"  stopping twice: {r.get('error')!r}")

    # The pedal while recording: the note lasts until the pedal comes up.
    engine.call("record", **{"from": 0, "count_in": 4})
    while engine.call("state").get("beat", -9) < 0.5:
        time.sleep(0.02)
    engine.call("midi_test", message=[0x90, 62, 80])
    time.sleep(0.25)
    engine.call("midi_test", message=[0xB0, 64, 127])
    engine.call("midi_test", message=[0x80, 62, 0])
    time.sleep(1.0)
    engine.call("midi_test", message=[0xB0, 64, 0])
    time.sleep(0.3)
    engine.call("midi_test", message=[0x90, 65, 80])       # still held when recording ends
    time.sleep(0.25)
    r = engine.call("record_stop")
    got = r.get("notes", [])
    check(len(got) == 2 and got[0]["pitch"] == 62 and 2.3 < got[0]["length"] < 2.8 and got[0]["velocity"] == 80
          and got[1]["pitch"] == 65 and 0.3 < got[1]["length"] < 0.8,
          f"a note held by the pedal is as long as the pedal held it ({got[0]['length'] if got else 0:.2f} beats; the key "
          f"was down for half a beat), and a key still down ends with the recording")

    # The song plays along while recording.
    along = Song()
    along.tempo = 120
    along.paste(loops.BY_ID["drums-basic"], 0, 0, times=4)
    send(along)
    engine.call("record", **{"from": 0, "count_in": 4})
    time.sleep(2.6)
    playing_along = peak(1.0)
    engine.call("record_stop")
    check(playing_along > 0.05, f"the song plays along while recording (peak {playing_along:.2f})")

    # What was recorded, as a part on the drum track: it plays back on the beats, and is in the sound file.
    tempo, start, got = recorded
    song = Song()
    song.tempo = tempo
    song.new_track("drums")
    i, said = parts.from_recording(song, 0, start, got)
    check(i == 0 and said == "Recorded 8 notes on Drum kit, bars 2 to 3.", f"the recording becomes a part: {said!r}")
    r = send(song)
    path = os.path.join(scratch, "recorded-part.wav")
    r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=0)
    hits = []
    if r2.get("ok") and os.path.exists(path):
        w = read_wav(path)
        hits = onsets(w)
    expected = [(start + n) * 60 / tempo for n in range(8)]
    check(r.get("ok") and not r.get("problems") and len(hits) == 8
          and all(abs(h - e) < 0.004 for h, e in zip(hits, expected)),
          f"the part plays back as it was played, and is in the sound file: hits at "
          f"{[round(h, 3) for h in hits]} ({[round(e, 3) for e in expected]})")

    joined_tests(engine, peak, loops, song_mod, drums, patches, scratch)

    code = engine.close(timeout=30)
    check(code == 0, f"the engine quits cleanly after the MIDI tests (exit {code})")
    log.close()

    # The way the clock is fed when there is a real sound card (midi.h).
    events.clear()
    engine, ok, log = start_engine({"SONA_STUDIO_CLOCK": "plugin"})
    if ok:
        ok, r = record_on_clicks(engine, 120, 4, send_to)
        got = r.get("notes", [])
        off = [abs(n["beat"] - round(n["beat"])) * 500 for n in got]
        check(ok and len(got) == 8 and max(off, default=99) < 4.0,
              f"the clock as it is fed with a real sound card: notes on the clicks are within {max(off, default=99):.2f} ms "
              f"of the beats")
        # That clock is a plugin on the whole song, where the song's
        # effects are too (sounds.py): they must leave it alone.
        from sonastudio import sounds
        fx = Song()
        fx.tempo = 120
        fx.paste(loops.BY_ID["drums-basic"], 0, 0)
        first, _said = sounds.add_effect(fx, None, {"kind": "builtin", "type": "lowpass", "name": "Low-pass filter"})
        second, _said = sounds.add_effect(fx, None, {"kind": "builtin", "type": "reverb", "name": "Reverb"})
        r1 = engine.call("song", timeout=120, bpm=fx.tempo, master_db=fx.master_db(), effects=fx.engine_effects(),
                         tracks=fx.engine_tracks(drums, patches))
        ok, r = record_on_clicks(engine, 120, 4, send_to)
        got = r.get("notes", [])
        off = [abs(n["beat"] - round(n["beat"])) * 500 for n in got]
        check(r1.get("ok") and ok and len(got) == 8 and max(off, default=99) < 4.0,
              f"with two effects on the whole song, recording still works: {len(got)} notes within "
              f"{max(off, default=99):.2f} ms of the beats")
        sounds.move_effect(fx, None, second, -1)
        sounds.remove_effect(fx, None, first)
        engine.call("song", timeout=120, bpm=fx.tempo, master_db=fx.master_db(), effects=fx.engine_effects(),
                    tracks=fx.engine_tracks(drums, patches))
        sounds.remove_effect(fx, None, second)
        engine.call("song", timeout=120, bpm=fx.tempo, master_db=fx.master_db(), effects=fx.engine_effects(),
                    tracks=fx.engine_tracks(drums, patches))
        ok, r = record_on_clicks(engine, 120, 4, send_to)
        check(ok and len(r.get("notes", [])) == 8, f"  and after they were moved and taken away: {len(r.get('notes', []))} notes")
        engine.close(timeout=30)
    else:
        check(False, "the engine starts with the other clock")
    log.close()
    if failures:
        with open(os.path.join(scratch, "engine-midi.log")) as f:
            print("engine's own messages (MIDI tests):\n  " + "\n  ".join(f.read().splitlines()[-30:]))


# ----- recording from a microphone -----

PACTL_SOURCES = """[
 {"index": 52, "state": "SUSPENDED", "name": "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor",
  "description": "Monitor of Built-in Audio Analog Stereo", "monitor_source": "alsa_output.pci-0000_00_1f.3.analog-stereo",
  "properties": {"device.class": "monitor", "device.description": "Monitor of Built-in Audio Analog Stereo"}},
 {"index": 60, "state": "SUSPENDED", "name": "alsa_input.usb-Logitech_A50-00.mono-fallback",
  "description": "Logitech A50 Mono", "monitor_source": "",
  "properties": {"device.class": "sound", "device.description": "Logitech A50 Mono"}},
 {"index": 61, "state": "SUSPENDED", "name": "alsa_input.usb-Focusrite_Scarlett_2i2-00.analog-stereo",
  "description": "Scarlett 2i2 Analog Stereo", "monitor_source": "", "properties": {}},
 {"index": 62, "state": "IDLE", "name": "cable-a", "description": "", "properties": {"device.description": "Cable A"}}
]"""


def mic_model_tests(loops, song_mod, scratch):
    """Recording from a microphone, with no engine: the person's choice,
    the inputs there are, the words for a level, where takes go, and a
    recording as an item of the song."""
    from sonastudio import library, recordings as rec
    Song = song_mod.Song

    # The choice is kept under XDG_CONFIG_HOME/sona-studio.
    old_config = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "mic-config")
    try:
        path = rec.config_path()
        check(path == os.path.join(scratch, "mic-config", "sona-studio", "microphone.json"),
              f"the chosen microphone is kept under XDG_CONFIG_HOME, sona-studio: {os.path.relpath(path, scratch)}")
        check(rec.load_choice() == {"input": "", "name": "", "hear": False},
              "with nothing chosen: the computer's own microphone, and Hear yourself off")
        saved = rec.save_choice({"input": "alsa_input.usb-Logitech_A50-00.mono-fallback", "name": "Logitech A50 Mono",
                                 "hear": True})
        check(saved and rec.load_choice() == {"input": "alsa_input.usb-Logitech_A50-00.mono-fallback",
                                              "name": "Logitech A50 Mono", "hear": True},
              "a choice is kept and read again")
        with open(path, "w") as f:
            f.write("{not json")
        check(rec.load_choice() == {"input": "", "name": "", "hear": False}, "a damaged choice file counts as no choice")
        with open(path, "w") as f:
            f.write('{"input": 5, "hear": "yes"}')
        check(rec.load_choice() == {"input": "", "name": "", "hear": False},
              "  and so do values that make no sense (Hear yourself stays off)")
    finally:
        if old_config is None:
            del os.environ["XDG_CONFIG_HOME"]
        else:
            os.environ["XDG_CONFIG_HOME"] = old_config

    # The inputs there are, by their plain names; never the monitors.
    found = rec.parse_sources(PACTL_SOURCES)
    check([i["name"] for i in found] == ["Logitech A50 Mono", "Scarlett 2i2 Analog Stereo", "Cable A"]
          and found[0]["id"] == "alsa_input.usb-Logitech_A50-00.mono-fallback",
          f"the computer's sound inputs by plain names, without what it plays itself: {[i['name'] for i in found]}")
    check(rec.parse_sources("not json") == [] and rec.parse_sources("{}") == [], "  nonsense from the sound system is no inputs")

    class Ran:
        def __init__(self, out, code=0):
            self.stdout, self.returncode = out, code
    asked = []

    def fake_pactl(cmd, **_kw):
        asked.append(cmd)
        return Ran(PACTL_SOURCES) if "list" in cmd else Ran("alsa_input.usb-Logitech_A50-00.mono-fallback\n")

    def no_pactl(cmd, **_kw):
        raise OSError("no pactl")
    rows = rec.inputs({"ok": True, "inputs": [], "system": True}, lambda: rec.system_inputs(fake_pactl))
    check([r["words"] for r in rows] == ["The computer's microphone: Logitech A50 Mono", "Logitech A50 Mono",
                                         "Scarlett 2i2 Analog Stereo", "Cable A"]
          and rows[0]["id"] == "" and asked[0][:1] == ["pactl"],
          f"the list to choose from starts with the computer's own microphone, by name: {[r['words'] for r in rows]}")
    check(rec.inputs({"ok": True, "inputs": [], "system": True}, lambda: rec.system_inputs(no_pactl)) is None,
          "  when the sound system can't be asked, that is known (None), not 'no inputs'")
    check(rec.inputs({"ok": True, "inputs": [], "system": True}, lambda: ([], "")) == [], "  no input at all is an empty list")
    asked.clear()
    rows_test = rec.inputs({"ok": True, "system": False, "inputs": [{"id": "test:tone", "name": "Test tone"}]},
                           lambda: rec.system_inputs(fake_pactl))
    check([r["id"] for r in rows_test] == ["", "test:tone"] and not asked,
          "  with the engine's stand-in sound device only its made-up inputs are offered, and pactl is not run")
    check(rec.inputs({"ok": True, "system": False, "inputs": []}, lambda: rec.system_inputs(fake_pactl)) == [] and not asked,
          "  and with none of those there is no input")
    choice = {"input": "alsa_input.usb-Focusrite_Scarlett_2i2-00.analog-stereo", "name": "Scarlett 2i2 Analog Stereo",
              "hear": False}
    check(rec.chosen_index(rows, choice) == 2 and rec.gone_words(rows, choice) is None
          and rec.chosen_index(rows, {"input": "gone"}) == 0, "the chosen input is found in the list")
    gone = rec.gone_words(rows[:2], choice)
    check(gone == "Scarlett 2i2 Analog Stereo is not connected. Plug it in, or choose another sound input with "
                  "Control+Shift+R.", f"an input that was chosen and is gone is said: {gone!r}")
    check(rec.gone_words(None, choice) is None and rec.gone_words(rows[:1], {"input": ""}) is None,
          "  nothing is said when the list is not known, or the computer's own microphone is the choice")

    # The level, in words.
    words = {kind: rec.level_words({"peak_db": peak, "clipped": clipped, "arrived": True})
             for kind, peak, clipped in (("quiet", -46.0, 0), ("good", -12.0, 0), ("edge", -29.0, 0),
                                         ("loud", 0.0, 0.3), ("hot", -0.5, 0), ("nothing", -100.0, 0))}
    check(words["good"] == "Good level." and words["edge"] == "Good level.", f"a good level: {words['good']!r}")
    check(words["quiet"] == "Too quiet: move closer, or turn the input up in Sona Manager, Sound.",
          f"too quiet: {words['quiet']!r}")
    check(words["loud"] == "Too loud: it distorts. Move back, or turn the input down in Sona Manager, Sound."
          and words["hot"] == words["loud"], f"too loud: {words['loud']!r}")
    check(words["nothing"] == "Nothing was heard from the microphone. Is it switched on, plugged in and not muted?"
          and rec.level_kind({"peak_db": -20, "arrived": False}) == "nothing" and rec.level_kind(None) == "nothing",
          f"nothing at all: {words['nothing']!r}")
    check(rec.level_words({"peak_db": -100, "arrived": False, "error": "The sound input was unplugged."}, "Scarlett")
          == "Nothing was heard from Scarlett. The sound input was unplugged.", "  with the reason, when there is one")

    # Where takes go.
    song = Song()
    first = rec.song_folder(song, now=1796824800)
    check(first.startswith("New song, 20") and rec.song_folder(song, now=1796829999) == first,
          f"a song that was never saved keeps its takes in a folder named for the moment: {first!r}")
    song.name, song.path = "Summer/rain", os.path.join(scratch, "x.sona-song")
    check(rec.song_folder(song) == "Summer-rain", "a saved song's takes go in a folder with its name (no slash in it)")
    takes = os.path.join(scratch, "Recordings", "Summer-rain")
    check(rec.next_take(takes) == (1, "take 1.wav"), "the first take is take 1")
    os.makedirs(takes)
    for name in ("take 1.wav", "Take 2.wav", ".take 3.4242.part.wav"):
        open(os.path.join(takes, name), "w").close()
    check(rec.next_take(takes) == (4, "take 4.wav"), f"the next take gets a number no file has: {rec.next_take(takes)[1]}")

    # A recording in the song.
    song = Song()
    song.tempo = 120
    take = {"path": os.path.join(takes, "take 1.wav"), "seconds": 9.6, "lead": 0.15, "rate": 44100.0, "channels": 1}
    loop = rec.take_loop(1, "Summer-rain/take 1.wav", take, song.tempo, now=1796824800)
    check(loop["kind"] == "audio" and loop["source"] == "recording" and loop["beats"] == 20 and loop["stretch"] is False
          and loop["sound"] == "audio-mine" and loop["file"] == "Summer-rain/take 1.wav" and loop["gain_db"] == 0.0,
          f"a take as an item of the song: {loop['name']}, {loop['beats']} beats, played as it is")
    i, said = rec.place(song, 0, 16, loop)
    check(i == 0 and said == "Recorded 10 seconds on Microphone, a new track, bars 5 to 9." and song.tracks[0]["name"] == "Microphone",
          f"the first recording makes a track called Microphone: {said!r}")
    check(song.what_is_at(16) == "Bar 5: Microphone, Take 1." and song.row_words(song.tracks[0]) == "Microphone",
          f"  it is in the song: {song.what_is_at(16)!r}")
    loop2 = rec.take_loop(2, "Summer-rain/take 2.wav", dict(take, seconds=3.0), song.tempo)
    i, said = rec.place(song, 0, 40, loop2)
    check(i == 0 and said == "Recorded 3 seconds on Microphone, bars 11 to 12." and len(song.tracks) == 1,
          f"the next one goes on that track when there is room: {said!r}")
    loop3 = rec.take_loop(3, "Summer-rain/take 3.wav", dict(take, seconds=65.2), song.tempo)
    i, said = rec.place(song, 0, 32, loop3)
    check(i == 1 and said == "Recorded 1 minute 5 seconds on Microphone 2, a new track, bars 9 to 41."
          and song.tracks[1]["name"] == "Microphone 2" and song.tracks[1]["items"][0]["start"] == 32,
          f"where the track is taken, it stays where it was sung, on a new track: {said!r}")
    song.paste(loops.BY_ID["drums-basic"], 0, 0)
    drums_at = next(n for n, t in enumerate(song.tracks) if t["sound"] == "drums")
    i, said = rec.place(song, drums_at, 0, rec.take_loop(4, "Summer-rain/take 4.wav", dict(take, seconds=1.2), 120))
    check(i == 0 and said == "Recorded 1 second on Microphone, bar 1.",
          f"from a track of another kind it goes on a Microphone track that has room there, as pasting does: {said!r}")
    i, said = rec.place(song, drums_at, 32, rec.take_loop(5, "Summer-rain/take 5.wav", dict(take, seconds=8.0), 120))
    check(i == 3 and said == "Recorded 8 seconds on Microphone 3, a new track, bars 9 to 12.",
          f"  and on a new track when none has: {said!r}")
    check(song.undo() == "Undid: record Take 5 on Microphone 3, bars 9 to 12." and len(song.tracks) == 3
          and song.redo() == "Redid: record Take 5 on Microphone 3, bars 9 to 12." and len(song.tracks) == 4,
          "a recording is one thing to undo, and to redo")
    said = song.delete_at(0, 16)
    check(said == "Deleted Take 1 from Microphone, bars 5 to 9." and song.undo().startswith("Undid: delete Take 1"),
          f"it is deleted like a loop: {said!r}")
    copied = next(item["loop"] for item in song.tracks[0]["items"] if item["start"] == 16)
    i, said = song.paste(copied, 64, 0)
    said = rec.pasted(song, i, said, copied)
    check(i == 0 and said == "Pasted Take 1 on Microphone, bars 17 to 21." and len(song.tracks[0]["items"]) == 4,
          f"and copied and pasted like one: {said!r}")
    i, said = song.paste(copied, 64, drums_at)
    said = rec.pasted(song, i, said, copied)
    check(song.tracks[i]["sound"] == "audio-mine" and "Pasted Take 1 on" in said, f"  from a track of another kind too: {said!r}")
    alone = Song()
    i, said = alone.paste(copied, 0, 0)
    said = rec.pasted(alone, i, said, copied)
    check(alone.tracks[0]["name"] == "Microphone" and said == "Pasted Take 1 on Microphone, a new track, bars 1 to 5.",
          f"  a track that pasting makes for a recording is called Microphone too: {said!r}")
    mine = Song()
    mine.tempo = 120
    mine.new_track("audio-mine")
    i, said = rec.place(mine, 0, 0, loop)
    check(i == 0 and said == "Recorded 10 seconds on My loops, bars 1 to 5.",
          f"a track of your own loops counts as a track of recorded sound: {said!r}")

    # The song file: recordings come back; a song without them has no new keys.
    path = os.path.join(scratch, "with-takes.sona-song")
    song.name = "Summer rain"
    song.save(path)
    again = Song.load(path)
    check(again.to_json() == song.to_json() and rec.is_recording(again.tracks[0]["items"][0]["loop"]),
          "a song with recordings is the same when saved and opened again")
    plain = Song()
    plain.paste(loops.BY_ID["drums-basic"], 0, 0)
    data = plain.to_json()
    check(sorted(data) == ["follow_key", "format", "key", "name", "tempo", "tracks", "version", "volume"]
          and sorted(data["tracks"][0]) == ["items", "mute", "name", "solo", "sound", "volume"] and data["version"] == 2,
          "a song without recordings is written with the same keys as before")
    check(song.credits() is None, "recordings need no credits")

    # The sound files: found in Recordings, said when missing, never looked for outside.
    folder = os.path.join(scratch, "Recordings")
    resolve = rec.resolver(library.resolver(os.path.join(scratch, "no-library"), None), folder)
    check(resolve(copied) == os.path.join(folder, "Summer-rain", "take 1.wav"), "a recording's sound file is found in Recordings")
    missing = again.missing(resolve)
    words_missing = rec.missing_words(missing)
    check(sorted(lp["name"] for lp in missing) == ["Take 2", "Take 3", "Take 4", "Take 5"] and words_missing.startswith(
          "4 recordings are missing, so they are silent: ") and "Take 3 (Summer-rain/take 3.wav)" in words_missing,
          f"recordings whose sound files are gone are said: {words_missing!r}")
    check(rec.missing_words([m for m in missing if m["name"] == "Take 2"]).startswith(
          "A recording is missing, so it is silent: Take 2 (Summer-rain/take 2.wav).")
          and rec.missing_words([loops.BY_ID["drums-basic"]]) is None, "  one of them, and none")
    check(resolve(dict(copied, file="../take 1.wav")) is None and resolve(dict(copied, file="/etc/passwd")) is None,
          "  a path that leads out of Recordings is not followed")
    old = library.resolver(os.path.join(scratch, "no-library"), folder)
    check(old(copied) is None and "Take 1" in [lp["name"] for lp in again.missing(old)],
          "an older Sona Studio takes a recording for a loop that is missing: the song opens, and keeps it")

    # What the engine is given: the file begins a moment before the bar.
    clips = again.engine_tracks("", "", resolve)[0]["clips"]
    at_bar_5 = next(c for c in clips if abs(c["start"] - 15.7) < 1e-6)
    check(abs(at_bar_5["length"] - 20.3) < 1e-6 and at_bar_5["audio"]["stretch"] is False
          and "offset" not in at_bar_5["audio"] and at_bar_5["audio"]["gain_db"] == 0.0,
          f"the engine starts a recording at bar 5 a moment before the bar: beat {at_bar_5['start']:.2f}")
    early = Song()
    early.tempo = 120
    rec.place(early, 0, 0, loop)
    clip = early.engine_tracks("", "", resolve)[0]["clips"][0]
    check(clip["start"] == 0.0 and abs(clip["audio"]["offset"] - 0.15) < 1e-9 and abs(clip["length"] - 20) < 1e-6,
          f"at the very start of the song it is played from that much into its file: {clip['audio']['offset']:.2f} s")
    early.set_tempo(240)
    clip = early.engine_tracks("", "", resolve)[0]["clips"][0]
    check(abs(clip["length"] - 9.6 * 4) < 1e-6 and clip["audio"]["stretch"] is False,
          "when the tempo changes later it still plays to its end, as it is")

    # Words.
    said = rec.describe(loop)
    check(said.startswith("Take 1: 10 seconds, recorded here on ") and "It plays once, as it is" in said
          and said.endswith("Its sound file: Music, Sona Studio, Recordings, Summer-rain, take 1.wav."),
          f"about a recording: {said!r}")
    good = {"ok": True, "take": take, "level": {"peak_db": -9.0, "rms_db": -24.0, "clipped": 0.0}, "gaps": 0, "lost": 0.0}
    check(rec.outcome(good, 5) == (take, ""), "a good recording needs no more words")
    check(rec.outcome(dict(good, level={"peak_db": 0.0, "clipped": 0.01}), 5)[1].startswith("Careful: it was too loud"),
          "one that was too loud is said")
    check(rec.outcome(dict(good, level={"peak_db": -41.0, "clipped": 0.0}), 5)[1]
          == "It came in quiet. Control+Shift+R checks the level.", "and one that came in quiet")
    check("there are 2 short silences in it" in rec.outcome(dict(good, gaps=2), 5)[1], "gaps are said")
    check(rec.outcome(dict(good, stopped="The sound input was unplugged."), 5)
          == (take, "The recording ends early. The sound input was unplugged. What came before is kept."),
          "an input that was pulled out while recording: what came before is kept, and that is said")
    check(rec.outcome({"ok": True, "silent": True, "level": {"peak_db": -100.0}}, 5)
          == (None, "Nothing was heard from the microphone, so nothing was kept. Control+Shift+R checks the microphone."),
          "silence is not kept, and said")
    check(rec.outcome({"ok": True, "nothing": True}, 5) == (None, "Stopped before bar 5, so nothing was recorded.")
          and rec.outcome({"ok": False, "error": "That sound input is not there. Is it plugged in?"}, 5)
          == (None, "Nothing was recorded. That sound input is not there. Is it plugged in?"),
          "stopping in the count-in, and an input that can't be opened")
    check(rec.seconds_words(0.4) == "1 second" and rec.seconds_words(59.6) == "1 minute"
          and rec.seconds_words(125) == "2 minutes 5 seconds", "lengths in words")


def read_take(path):
    """A recording (a 24-bit WAV, or any other width)."""
    with wave.open(path, "rb") as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(frames)
    full = float(1 << (8 * width - 1))
    step = width * channels
    sides = [[int.from_bytes(data[i + c * width:i + (c + 1) * width], "little", signed=True) / full
              for i in range(0, len(data), step)] for c in range(channels)]
    mono = [max(abs(side[i]) for side in sides) for i in range(frames)]
    return {"rate": rate, "channels": channels, "width": width, "seconds": frames / rate, "peak": max(mono, default=0),
            "mono": mono, "sides": sides}


def mic_engine_tests(studio, base_env, loops, song_mod, drums, patches, scratch):
    """Recording from made-up microphones, with the real engine and its
    stand-in sound device. No sound input of the computer is opened or
    needed: the check runs where there is no sound hardware at all."""
    from sonastudio import library, recordings as rec
    from sonastudio.engine import Engine
    Song = song_mod.Song
    events = []
    folder = os.path.join(scratch, "mic", "Recordings")
    resolve = rec.resolver(library.resolver(os.path.join(scratch, "no-library"), None), folder)

    def start_engine(extra=None):
        env = dict(base_env, **(extra or {}))
        log = open(os.path.join(scratch, "engine-mic.log"), "a")
        e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log, on_event=events.append)
        return e, e.ready.wait(60) and not e.gone, log

    def wait_event(name, seconds=8.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for ev in events:
                if ev.get("event") == name:
                    events.remove(ev)
                    return ev
            time.sleep(0.02)
        return None

    def send(e, song):
        return e.call("song", timeout=120, bpm=song.tempo, master_db=song.master_db(),
                      tracks=song.engine_tracks(drums, patches, resolve))

    def peak(e, seconds):
        e.call("state")
        time.sleep(seconds)
        return e.call("state").get("null_peak", 0)

    def parts_left():
        return [f for _d, _s, fs in os.walk(folder) for f in fs if f.endswith(".part.wav")]

    # With no made-up inputs (as in every other test) there is no input at all.
    engine, ok, log = start_engine()
    inputs = engine.call("inputs") if ok else {}
    r = engine.call("record_audio", input="", path=os.path.join(folder, "none.wav"), **{"from": 0, "count_in": 4}) if ok else {}
    c = engine.call("input_check", input="") if ok else {}
    check(ok and inputs.get("inputs") == [] and inputs.get("system") is False and inputs.get("open") is False
          and r.get("ok") is False and r.get("error") == "There is no sound input on this computer."
          and c.get("ok") is False and rec.inputs(inputs) == [],
          f"with the stand-in sound device there is no sound input, and that is said: {r.get('error')!r}")
    if ok:
        engine.close(timeout=30)
    log.close()

    engine, ok, log = start_engine({"SONA_STUDIO_TEST_INPUT": "1"})
    check(ok, "the engine starts again, with made-up microphones")
    if not ok:
        log.close()
        return
    inputs = engine.call("inputs")
    ids = [i["id"] for i in inputs.get("inputs", [])]
    st = engine.call("state")
    check("test:clicks" in ids and "test:silence" in ids and inputs.get("open") is False
          and st.get("input_open") is False and st.get("recording_audio") is False,
          f"the made-up inputs are listed, and none is open when the engine has just started: {len(ids)} inputs")
    rows = rec.inputs(inputs)
    check(rows[0]["id"] == "" and rows[1]["words"] == "Test claps on the clicks", "  the window's list is made from them")

    # Someone who claps exactly when each click is heard: the claps must be
    # on the beats, in the sound file and in the song. The drum track is
    # muted, so only the clicks are heard.
    def clap_along(e, tempo, start, name, bars_before=None):
        quiet = Song()
        quiet.tempo = tempo
        quiet.paste(loops.BY_ID["drums-basic"], 0, 0)
        quiet.toggle(0, "mute")
        send(e, quiet)
        e.call("click", on=True)
        path = os.path.join(folder, "Claps", name)
        r = e.call("record_audio", input="test:clicks", path=path, **{"from": start, "count_in": 4})
        began = r.get("ok") and r.get("recording_audio") and r.get("input_open") and r.get("playing") \
            and r.get("beat", 0) < start - 3.9
        time.sleep((4.5 + 8.6) * 60 / tempo)
        r = e.call("record_audio_stop")
        e.call("click", on=False)
        return began, r

    takes = {}
    for tempo, start in ((120, 4), (97, 0)):
        began, r = clap_along(engine, tempo, start, f"take {len(takes) + 1}.wav")
        take = r.get("take") or {}
        off, w = [99.0], None
        if take.get("path") and os.path.exists(take["path"]):
            w = read_take(take["path"])
            hits = onsets(w)[:8]
            off = [(h - take["lead"] - k * 60 / tempo) * 1000 for k, h in enumerate(hits)] if len(hits) == 8 else [99.0]
        check(began and r.get("ok") and w is not None and max(abs(x) for x in off) < 2.0 and r.get("from") == start
              and r.get("end", 0) > start + 7.9 and abs(take.get("seconds", 0) - (r["end"] - start) * 60 / tempo) < 0.01,
              f"recording a microphone at {tempo} beats a minute from beat {start}, after a count-in"
              f"{' that begins before the start of the song' if start == 0 else ''}: 8 claps on the clicks are "
              f"{min(off):.2f} to {max(off):.2f} ms from the beats in the sound file")
        if w is not None:
            before = max(w["mono"][:int((take["lead"] - 0.002) * w["rate"])], default=0)
            check(w["width"] == 3 and w["channels"] == 1 and w["rate"] == 44100 and abs(take["lead"] - 0.15) < 1e-9
                  and before < 0.001 and r.get("timing", {}).get("by") == "count",
                  f"  a 24-bit sound file, one channel (both sides were the same), which begins {take['lead']} s before "
                  f"the bar; the claps of the count-in are not in it (peak before the bar {before:.4f})")
            takes[(tempo, start)] = take
    st = engine.call("state")
    check(st.get("recording_audio") is False and st.get("input_open") is False and not parts_left(),
          "  the input is closed again, and nothing is left behind but the sound files")

    # The takes in a song: they play back, are in the exported file on the
    # beats, and undo, copy and paste work on them.
    for (tempo, start), take in takes.items():
        song = Song()
        song.tempo = tempo
        rel = os.path.relpath(take["path"], folder)
        loop = rec.take_loop(1, rel, take, tempo)
        i, said = rec.place(song, 0, start, loop)
        r = send(engine, song)
        path = os.path.join(scratch, f"mic-export-{tempo}.wav")
        r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=0)
        hits = onsets(read_wav(path)) if r2.get("ok") and os.path.exists(path) else []
        expected = [(start + k) * 60 / tempo for k in range(8)]
        off = [(h - x) * 1000 for h, x in zip(hits, expected)] if len(hits) >= 8 else [99.0]
        check(r.get("ok") and not r.get("problems") and max(abs(x) for x in off) < 3.0,
              f"the recording is in the exported song, on the beats from bar {start // 4 + 1}"
              f"{' (played from a moment into its file, at the very start)' if start == 0 else ''}: "
              f"{min(off):.2f} to {max(off):.2f} ms ({said})")
        if start == 0:
            continue
        engine.call("play", loop=None, **{"from": start})
        heard = peak(engine, 1.2)
        engine.call("stop")
        check(heard > 0.1, f"  it plays back in the song (peak {heard:.2f})")
        # The song at another tempo: the recording is not stretched.
        song.set_tempo(60)
        send(engine, song)
        r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end() + 8, tail=0)
        hits = onsets(read_wav(path)) if r2.get("ok") else []
        gaps = [b - a for a, b in zip(hits, hits[1:])]
        check(len(hits) >= 8 and abs(hits[0] - start * 1.0) < 0.003 and all(abs(g - 60 / tempo) < 0.002 for g in gaps[:7]),
              f"  with the song at 60 it starts at its bar and plays as it was recorded: claps {60 / tempo} s apart, all there")
        song.undo()
        # Copy and paste, then undo and redo.
        copied = song.tracks[0]["items"][0]["loop"]
        j, said = song.paste(copied, start + 16, 0)
        said = rec.pasted(song, j, said, copied)
        send(engine, song)
        r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=0)
        hits = onsets(read_wav(path)) if r2.get("ok") else []
        first = [h for h in hits if h < (start + 16) * 60 / tempo - 0.1]
        second = [h - 16 * 60 / tempo for h in hits if h >= (start + 16) * 60 / tempo - 0.1]
        check(j == 0 and len(first) >= 8 and len(second) >= 8
              and all(abs(a - b) < 0.001 for a, b in zip(first[:8], second[:8])),
              f"  copied and pasted four bars on, it is there twice, the same ({said})")
        song.undo()
        song.undo()
        r = send(engine, song)
        r2 = engine.call("render", timeout=300, path=path, start=0, end=16, tail=0)
        check(r.get("tracks") == 0 and (not r2.get("ok") or read_wav(path)["peak"] < 0.001),
              "  undone, it is gone from the song (its sound file stays)")
        check(os.path.exists(take["path"]) and song.redo().startswith("Redid: record Take 1 on Microphone")
              and send(engine, song).get("tracks") == 1, "  and redo brings it back")
        gone = Song()
        gone.tempo = tempo
        rec.place(gone, 0, 0, dict(loop, file="Claps/not there.wav", id="rec:x"))
        r = engine.call("song", bpm=tempo, tracks=[{"id": "t1", "sound": {"kind": "audio"}, "gain_db": 0, "audible": True,
                                                    "clips": [{"start": 0, "length": 8, "name": "Take 9", "audio": {
                                                        "file": os.path.join(folder, "Claps", "not there.wav"),
                                                        "stretch": False, "bpm": 0, "beats": 8, "semitones": 0,
                                                        "gain_db": 0}}]}])
        check(gone.missing(resolve) and send(engine, gone).get("tracks") == 1 and "missing" in r.get("problems", ""),
              f"  a recording whose sound file is gone: the model knows, and the engine says so too ({r.get('problems')!r})")

    # Silence, an input that gives nothing, one that is not there, and stopping in the count-in.
    engine.call("song", bpm=120, master_db=-6.0, tracks=[])

    def record(kind, seconds, start=0, count_in=0, name=None, **more):
        path = os.path.join(folder, "Kinds", name or f"{kind}.wav")
        r = engine.call("record_audio", input="test:" + kind, path=path, **{"from": start, "count_in": count_in}, **more)
        if not r.get("ok"):
            return r
        time.sleep(seconds)
        return engine.call("record_audio_stop")

    r = record("silence", 1.0)
    check(r.get("ok") and r.get("silent") is True and not r.get("take") and not os.path.exists(os.path.join(folder, "Kinds", "silence.wav"))
          and rec.outcome(r, 1)[1].startswith("Nothing was heard from the microphone"),
          f"silence is told apart: nothing is kept ({rec.outcome(r, 1)[1]!r})")
    r = record("dead", 1.0)
    check(r.get("ok") is False and r.get("error") == "No sound arrived from the sound input. Is it still plugged in?"
          and not parts_left(), f"an input that gives nothing: {r.get('error')!r}")
    r = record("missing", 1.0)
    st = engine.call("state")
    check(r.get("ok") is False and r.get("error") == "That sound input is not there. Is it plugged in?"
          and st.get("playing") is False and st.get("recording_audio") is False,
          f"an input that is not there: nothing starts ({r.get('error')!r})")
    r = record("tone", 0.7, start=8, count_in=4)
    check(r.get("ok") and r.get("nothing") is True and rec.outcome(r, 3) == (None, "Stopped before bar 3, so nothing was recorded."),
          "stopped in the count-in: nothing was recorded, and that is said")
    r = engine.call("record_audio_stop")
    check(r.get("ok") is False and r.get("error") == "Nothing is being recorded.", f"stopping twice: {r.get('error')!r}")
    first = record("tone", 0.6, name="twice.wav")
    again = record("tone", 0.6, name="twice.wav")
    check(first.get("ok") and again.get("ok") is False and "already" in again.get("error", ""),
          f"a sound file that is there is never written over: {again.get('error')!r}")

    # How loud: a tone that is quiet, good, too loud, in the recording and in a check.
    for kind, wanted in (("quiet", "quiet"), ("tone", "good"), ("loud", "loud")):
        r = record(kind, 0.8)
        level = dict(r.get("level") or {}, arrived=True)
        took = time.monotonic()
        c = engine.call("input_check", input="test:" + kind, seconds=1.0, skip=0.4)
        ev = wait_event("input_level") or {}
        took = time.monotonic() - took
        check(r.get("ok") and rec.level_kind(level) == wanted and c.get("ok") and rec.level_kind(ev) == wanted
              and abs(ev.get("peak_db", 0) - level["peak_db"]) < 0.1 and abs(ev.get("seconds", 0) - 1.0) < 0.03
              and 1.3 < took < 2.2 and engine.call("state").get("input_open") is False,
              f"a {kind if kind != 'tone' else 'good'} level is measured (peak {level['peak_db']:.1f} dB) and said: "
              f"{rec.level_words(ev)!r}; the check listened {ev.get('seconds', 0):.2f} s and closed the input")
    c = engine.call("input_check", input="test:silence", seconds=0.5)
    ev = wait_event("input_level") or {}
    check(c.get("ok") and rec.level_kind(ev) == "nothing" and ev.get("arrived") is True, f"a check that hears silence: {rec.level_words(ev)!r}")
    c = engine.call("input_check", input="test:dead", seconds=0.5)
    ev = wait_event("input_level") or {}
    check(c.get("ok") and ev.get("arrived") is False and rec.level_kind(ev) == "nothing", "  and one that gets nothing at all ends by itself")
    c = engine.call("input_check", input="test:missing")
    check(c.get("ok") is False and "not there" in c.get("error", ""), f"  an input that is not there can't be checked: {c.get('error')!r}")
    engine.call("input_check", input="test:tone", seconds=5.0)
    time.sleep(0.3)
    was_open = engine.call("state").get("input_open")
    engine.call("input_check_stop")
    check(was_open is True and engine.call("state").get("input_open") is False and wait_event("input_level", 0.8) is None,
          "  a check can be ended early: the input is closed at once and nothing more is said")

    # One side only is put in the middle; two different sides stay two.
    one, two = record("left", 0.8), record("stereo", 0.8)
    w1 = read_take(one["take"]["path"]) if one.get("take") else None
    w2 = read_take(two["take"]["path"]) if two.get("take") else None
    check(w1 is not None and w2 is not None and w1["channels"] == 1 and w1["peak"] > 0.2 and w2["channels"] == 2
          and max(abs(a - b) for a, b in zip(*w2["sides"])) > 0.05,
          "a microphone on one side of a sound interface becomes one channel (in the middle); two different sides stay two")

    # Hear yourself while recording: off unless asked for.
    heard = {}
    for monitor in (False, True):
        engine.call("record_audio", input="test:tone", path=os.path.join(folder, "Kinds", f"hear-{monitor}.wav"),
                    monitor=monitor, **{"from": 0, "count_in": 0})
        time.sleep(0.3)
        heard[monitor] = peak(engine, 0.8)
        engine.call("record_audio_stop")
    time.sleep(0.3)
    after = peak(engine, 0.4)
    check(heard[False] < 0.001 and 0.2 < heard[True] < 0.3 and after < 0.001,
          f"hear yourself while recording: silent unless asked for ({heard[False]:.4f}), heard when asked ({heard[True]:.2f}), "
          f"and not after the recording ({after:.4f})")

    # The count-in clicks with the click off; playing, stopping and exporting end a recording.
    engine.call("record_audio", input="test:silence", path=os.path.join(folder, "Kinds", "count.wav"), **{"from": 8, "count_in": 4})
    time.sleep(0.3)
    count_in = peak(engine, 1.6)
    engine.call("stop")
    st = engine.call("state")
    check(count_in > 0.05 and st.get("recording_audio") is False and st.get("input_open") is False and not parts_left()
          and not os.path.exists(os.path.join(folder, "Kinds", "count.wav")),
          f"the count-in clicks with the click off ({count_in:.2f}); Stop ends a recording, closes the input and keeps nothing")
    engine.call("record_audio", input="test:tone", path=os.path.join(folder, "Kinds", "play.wav"), **{"from": 0, "count_in": 4})
    time.sleep(0.3)
    engine.call("play", loop=None, **{"from": 0})
    st = engine.call("state")
    engine.call("stop")
    check(st.get("recording_audio") is False and st.get("input_open") is False and not parts_left(), "  and so does Play")
    code = engine.close(timeout=30)
    check(code == 0, f"the engine quits cleanly after the microphone tests (exit {code})")
    log.close()

    # An input that is late (and says so), with the clock fed the way a
    # real sound card feeds it.
    engine, ok, log = start_engine({"SONA_STUDIO_TEST_INPUT": "clicks", "SONA_STUDIO_TEST_INPUT_LATENCY_MS": "37",
                                    "SONA_STUDIO_CLOCK": "plugin"})
    if ok:
        began, r = clap_along(engine, 120, 4, "late.wav")
        take = r.get("take") or {}
        off = [99.0]
        if take.get("path"):
            hits = onsets(read_take(take["path"]))[:8]
            off = [(h - take["lead"] - k * 0.5) * 1000 for k, h in enumerate(hits)] if len(hits) == 8 else [99.0]
        check(began and max(abs(x) for x in off) < 3.0,
              f"an input that is 37 ms late and says so, with the clock as a real sound card feeds it: the claps are "
              f"{min(off):.2f} to {max(off):.2f} ms from the beats (spread {r.get('timing', {}).get('spread_ms', 99):.2f} ms)")
        # The input with no name is the one the environment names here.
        r = engine.call("input_check", input="", seconds=0.3)
        ev = wait_event("input_level") or {}
        check(r.get("ok") and ev.get("arrived") is True, "  the computer's own microphone can be checked too")
        engine.close(timeout=30)
    else:
        check(False, "the engine starts with a late input")
    log.close()
    if failures:
        with open(os.path.join(scratch, "engine-mic.log")) as f:
            print("engine's own messages (microphone tests):\n  " + "\n  ".join(f.read().splitlines()[-30:]))


def joined_tests(engine, peak, loops, song_mod, drums, patches, scratch):
    """Playing and recording notes on a track that was given a sound, with
    effects: the MIDI tests' engine, and the sounds of sounds.py."""
    from sonastudio import parts, sounds
    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=240, bpm=song.tempo, master_db=song.master_db(),
                           effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches))

    def render(song, name, tail=1.0):
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=tail)
        return read_signed(path) if r.get("ok") and os.path.exists(path) else None

    # A part recorded on a track that was given a sound.
    lib = sounds.surge_library(patches, os.path.join(scratch, "no-such-folder"))
    pick = next(p for p in lib if p["category"] == "Brass" and not p["author"])
    song = Song()
    song.tempo = 120
    song.new_track("electric-piano")
    tid = song.tracks[0]["id"]
    sounds.set_instrument(song, 0, {"kind": "surge", "patch": pick["patch"], "name": pick["name"], "gain_db": -3.0})
    played = [{"pitch": 60 + p, "beat": 0.0, "length": 1.9, "velocity": 100} for p in (0, 4, 7)]
    played += [{"pitch": 72, "beat": 2.0 + i * 0.5, "length": 0.4, "velocity": 100} for i in range(4)]
    i, said = parts.from_recording(song, 0, 0, played)
    check(i == 0 and said == f"Recorded 7 notes on {pick['name']}, bar 1.", f"recording on a track that was given a sound: {said!r}")
    r = send(song)
    chosen = render(song, "joined-part-chosen")
    sounds.set_instrument(song, 0, None)
    send(song)
    own = render(song, "joined-part-own")
    different, why = other_sound(chosen, own) if chosen and own else (False, "no sound file")
    check(r.get("ok") and not r.get("problems") and different, f"  the part plays with that sound, not the track's first one: {why}")
    song.undo()
    echo, _said = sounds.add_effect(song, 0, {"kind": "builtin", "type": "delay", "name": "Echo"})
    send(song)
    fx = engine.call("params", track=tid, effect=echo)
    mix = next((q for q in fx.get("params", []) if "ix" in q["name"]), None)
    if mix:
        engine.call("param", track=tid, effect=echo, n=mix["n"], to="highest")
        st = engine.call("plugin_state", track=tid, effect=echo)
        sounds.keep_state(song, ("effect", 0, echo), st.get("state", ""))
    send(song)
    wet = render(song, "joined-part-echo")
    start_chosen = level(chosen, 0.0, 0.1) if chosen else 0
    start_wet = level(wet, 0.0, 0.1) if wet else 0
    check(mix is not None and wet and start_wet < start_chosen - 20 and level(wet, 0.3, 1.0) > -50,
          f"  and with the track's effects: an echo with nothing but echo starts late ({start_wet:.0f} dB in the first "
          f"tenth of a second, {start_chosen:.0f} without)")
    sounds.remove_effect(song, 0, echo)
    send(song)

    # Live notes on it.
    r = engine.call("live", track=tid)
    engine.call("state")
    engine.call("note", on=True, pitch=60, velocity=100)
    heard = peak(0.4)
    engine.call("note", on=False, pitch=60)
    check(r.get("ok") and r.get("instrument") is True and heard > 0.01,
          f"the computer's keys play the sound the track was given (peak {heard:.3f})")
    time.sleep(1.0)

    plugins = engine.call("plugins").get("instruments", [])
    if not sounds.has_plugin(plugins, sounds.GM_SYNTH):
        print("     (no --plugins: live notes on the General MIDI Synth and a real drum kit are not tried)")
        send(Song())
        return

    # The General MIDI Synth's instrument is chosen with a MIDI program,
    # which live notes never send: it must hold.
    def held(program):
        song = Song()
        song.tempo = 120
        song.new_track("warm-pad")
        sounds.set_instrument(song, 0, {"kind": "plugin", "plugin": sounds.GM_SYNTH, "plugin_name": "General MIDI Synth",
                                        "name": sounds.GM_NAMES[program], "midi_program": program, "gain_db": 6.0})
        parts.from_recording(song, 0, 0, [{"pitch": 60 + p, "beat": 0.0, "length": 3.9, "velocity": 100} for p in (0, 4, 7)])
        send(song)
        engine.call("live", track=song.tracks[0]["id"])
        time.sleep(0.3)
        engine.call("state")
        engine.call("note", on=True, pitch=64, velocity=100)
        time.sleep(0.1)
        early = peak(0.3)
        time.sleep(0.8)
        late = peak(0.3)
        engine.call("note", on=False, pitch=64)
        for pitch in (60, 62, 65):          # a few more, as someone playing would
            engine.call("note", on=True, pitch=pitch, velocity=90)
            time.sleep(0.15)
            engine.call("note", on=False, pitch=pitch)
        time.sleep(0.5)
        w = render(song, f"joined-gm-{program}")
        return early, late, (level(w, 1.2, 1.5) - level(w, 0.1, 0.4)) if w else -99

    # (This engine has looked for no plugins itself: it has the list the
    # engine before it kept. An LV2 plugin must load all the same.)
    early, late, organ = held(19)
    check(early > 0.01 and late > early * 0.6 and organ > -3,
          f"a key held on the church organ holds (peak {early:.3f}, a second later {late:.3f}), and after live notes "
          f"its recorded part is still the organ ({organ:+.1f} dB over a held chord)")
    early, late, piano = held(0)
    check(early > 0.01 and late < early * 0.6 and piano < organ - 3,
          f"  the piano, for comparison, dies away both ways ({early:.3f} then {late:.3f}; {piano:+.1f} dB)")

    # The computer's keys hit the drums of another drum kit.
    song = Song()
    song.tempo = 120
    song.new_track("drums")
    kit = next(s["instrument"] for s in sounds.kinds("drums", plugins, patches)[0]["sounds"] if s["instrument"])
    sounds.set_instrument(song, 0, dict(kit, gain_db=0.0))
    send(song)
    r = engine.call("live", track=song.tracks[0]["id"])
    time.sleep(0.3)
    engine.call("state")
    engine.call("note", on=True, pitch=38, velocity=110)
    snare = peak(0.3)
    engine.call("note", on=False, pitch=38)
    check(r.get("instrument") is True and parts.is_drums(song.tracks[0]["sound"]) and snare > 0.01,
          f"on a drum track with a kit of real drums, a key hits its snare (peak {snare:.3f})")
    send(Song())


def decibels(ratio):
    return 20 * math.log10(max(ratio, 1e-9))


# ----- sounds, plugins and effects -----

def sounds_model_tests(loops, song_mod, scratch):
    """Choosing a sound, effects, what is said, undo and files; no engine."""
    from sonastudio import sounds
    Song = song_mod.Song
    surge = os.path.join(scratch, "surge-xt", "patches_factory")
    for rel in ("patches_factory/Keys/Soft Keys", "patches_factory/Pads/Wide Pad", "patches_factory/Templates/Init",
                "patches_3rdparty/Bob/Keys/Glass Keys", "patches_3rdparty/Bob/Bass/Deep",
                "patches_3rdparty/LinnStrument MPE/Keys/Bendy", "patches_3rdparty/Ann/Atmospheres/Night"):
        path = os.path.join(scratch, "surge-xt", rel + ".fxp")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
    user = os.path.join(scratch, "my-surge")
    os.makedirs(os.path.join(user, "Mine"), exist_ok=True)
    open(os.path.join(user, "Mine", "My sound.fxp"), "wb").close()
    lib = sounds.surge_library(surge, user)
    cats = sounds.surge_categories(lib)
    check([p["name"] for p in lib] == ["Soft Keys", "Wide Pad", "Night", "Deep", "Glass Keys", "My sound"]
          and cats == ["Keys", "Pads", "Atmospheres", "Basses", "Your own patches"],
          f"Surge XT's patches by category, templates and MPE left out: {cats}")
    check(sounds.surge_patch_path("patches_3rdparty/Bob/Keys/Glass Keys", surge)
          == os.path.join(scratch, "surge-xt", "patches_3rdparty", "Bob", "Keys", "Glass Keys.fxp"),
          "  a patch's file is found under Surge XT's folder")

    plugins = [
        {"key": "VST3:Surge XT:1", "name": "Surge XT", "format": "VST3"},
        {"key": "LV2:https://surge", "name": "Surge XT", "format": "LV2"},
        {"key": sounds.GM_SYNTH, "name": "General MIDI Synth", "format": "LV2"},
        {"key": sounds.AVL_KITS + "RedZeppelin", "name": "Red Zeppelin Drumkit", "format": "LV2"},
        {"key": sounds.AVL_KITS + "RedZeppelinMulti", "name": "Red Zeppelin Drumkit Multi", "format": "LV2"},
        {"key": sounds.AVL_KITS + "BlackPearl", "name": "Black Pearl Drumkit", "format": "LV2"},
        {"key": "VST3:Dexed:2", "name": "Dexed", "format": "VST3"},
    ]
    kinds = sounds.kinds("electric-piano", plugins, surge, user)
    labels = [sounds.kind_label(k) for k in kinds]
    check(labels[0] == "Sona Studio's own sounds, 8" and labels[1] == "Real instruments: Piano, 8"
          and labels[16] == "Real instruments: Sound effects, 8" and labels[17] == "Surge XT: Keys, 2"
          and labels[-1] == "Dexed" and len(labels) == 23,
          f"the kinds of sound for a track of notes, real instruments before Surge XT: {labels[:2]} ... {labels[17:]}")
    own = kinds[0]["sounds"]
    check(own[2]["label"] == "Electric piano, this track's own sound" and own[2]["instrument"] is None
          and own[0]["instrument"] == {"kind": "sona", "sound": "electric-bass", "name": "Electric bass"},
          "  Sona Studio's own sounds, the track's own one said so")
    piano = kinds[1]["sounds"][0]
    check(piano["label"] == "Acoustic grand piano" and piano["instrument"]["midi_program"] == 0
          and kinds[4]["sounds"][0]["instrument"]["midi_program"] == 24 and len(sounds.GM_NAMES) == 128,
          "  the General MIDI Synth's 128 instruments, by family, each with its MIDI program")
    check(kinds[17]["sounds"][1]["label"] == "Glass Keys, by Bob"
          and kinds[17]["sounds"][1]["instrument"]["patch"] == "patches_3rdparty/Bob/Keys/Glass Keys",
          "  other people's Surge XT patches say whose they are")
    found = [f["label"] for f in sounds.search(kinds, "keys bob")]
    check(found == ["Glass Keys, by Bob"] and len(sounds.search(kinds, "piano")) >= 9
          and sounds.search(kinds, " ") == [], f"search looks in every kind: {found}")
    dexed = sounds.with_programs(kinds[-1], [{"n": 0, "name": "BRASS 1"}, {"n": 1, "name": "E.PIANO 1"}])
    check(sounds.kind_label(dexed) == "Dexed, 3" and dexed["sounds"][0]["label"] == "Dexed, as it comes"
          and dexed["sounds"][2]["instrument"]["program"] == 1, "a plugin's own programs join its kind")
    no_gm = [sounds.kind_label(k) for k in sounds.kinds("electric-piano", plugins[:2], surge, user)]
    check(not any("Real instruments" in k for k in no_gm) and no_gm[1].startswith("Surge XT"),
          "without the General MIDI Synth, real instruments are simply not listed")
    drum_kinds = sounds.kinds("drums", plugins, surge, user)
    check([s["label"] for s in drum_kinds[0]["sounds"]] == ["Sona Studio's drum kit", "Black Pearl drum kit, real recorded drums",
                                                            "Red Zeppelin drum kit, real recorded drums"]
          and [k["label"] for k in drum_kinds] == ["Drum kits", "Dexed"],
          f"a drum track is offered drum kits: {[s['label'] for s in drum_kinds[0]['sounds']]}")
    offer = sounds.effect_offer({"name": "master_me", "format": "VST3", "maker": "Klaus Scheuermann"})
    check(offer == ("Automatic mastering", "Automatic mastering (makes the whole song even and loud enough, by itself; "
                                           "the plugin master_me, by Klaus Scheuermann)")
          and sounds.effect_offer({"name": "Dragonfly Hall Reverb", "format": "VST3", "maker": "Michael Willis"})
          == ("Dragonfly Hall Reverb", "Dragonfly Hall Reverb (VST3, by Michael Willis)"),
          f"an effect plugin whose name says little is offered under a plain one: {offer[1]!r}")
    check(sounds.kinds("audio-drums", plugins, surge, user) == [], "a track of recorded loops has no sounds to choose")

    # A track is given a sound.
    song = Song()
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    song.paste(loops.BY_ID["drums-basic"], 0, 1)
    before = song.to_json()
    check("instrument" not in before["tracks"][0] and "effects" not in before,
          "a song with no chosen sounds and no effects is written as it always was")
    sent = song.engine_tracks("/drums", surge)
    said = sounds.set_instrument(song, 0, dict(piano["instrument"], gain_db=3.5))
    check(said == "Electric piano is now Acoustic grand piano." and song.tracks[0]["name"] == "Acoustic grand piano",
          f"a track is given a sound and takes its name: {said!r}")
    now = song.engine_tracks("/drums", surge)[0]
    check(now["sound"] == {"kind": "plugin", "plugin": sounds.GM_SYNTH, "name": "General MIDI Synth", "midi_program": 0}
          and now["gain_db"] == 3.5 and now["clips"] == sent[0]["clips"],
          f"  the engine gets the plugin, its MIDI program and its balancing gain: {now['sound']}")
    i, said = song.paste(loops.BY_ID["keys-pop-organ"], 16, 0)
    check(i == 0 and said == "Pasted Pop organ, offbeat stabs on Acoustic grand piano, bars 5 to 8.",
          f"  a loop of another sound, pasted on it, is played by it: {said!r}")
    song.undo()
    i, said = song.paste(loops.BY_ID["drums-basic"], 16, 0)
    check(i == 1, "  but drums still go to the drum track")
    song.undo()
    said = song.undo()
    check(said == "Undid: sound of Electric piano to Acoustic grand piano." and song.tracks[0]["name"] == "Electric piano"
          and song.tracks[0]["instrument"] is None, f"  undo: {said!r}")
    i, said = song.paste(loops.BY_ID["keys-pop-organ"], 16, 0)
    check(i == 2 and "because Electric piano has another sound" in said,
          "  a track with its own sound takes only its own loops, as before")
    song.undo()
    song.redo()     # nothing to redo: the paste and its undo came after
    sounds.set_instrument(song, 0, {"kind": "sona", "sound": "warm-pad", "name": "Warm pad"})
    now = song.engine_tracks("/drums", "")[0]
    check(now["gain_db"] == loops.SOUNDS["warm-pad"]["gain_db"] and song.tracks[0]["name"] == "Warm pad",
          "another of Sona Studio's own sounds comes with its own balance")
    said = sounds.set_instrument(song, 0, {"kind": "surge", "patch": "patches_factory/Keys/Soft Keys", "name": "Soft Keys"})
    now = song.engine_tracks("/drums", surge)[0]
    check(said == "Warm pad is now Soft Keys." and now["sound"]["plugin"] == "Surge XT"
          and now["sound"]["patch"].endswith("surge-xt/patches_factory/Keys/Soft Keys.fxp"),
          f"a Surge XT patch: {said!r}")
    said = sounds.keep_state(song, ("track", 0), "x1:-1:abc")
    check(said == "The settings of Soft Keys are kept with the song."
          and song.engine_tracks("/drums", surge)[0]["sound"]["state"] == "x1:-1:abc"
          and sounds.keep_state(song, ("track", 0), "x1:-1:abc") is None,
          "changed settings are kept as the plugin's state, once")
    check(song.undo() == "Undid: settings of Soft Keys." and "state" not in song.tracks[0]["instrument"],
          "  and a visit to the settings is one thing to undo")
    song.redo()
    said = sounds.keep_state(song, ("track", 1), "t1:<PLUGIN/>")
    check(song.tracks[1]["instrument"]["kind"] == "sona" and song.tracks[1]["name"] == "Drum kit",
          "settings changed on a track's own sound keep that sound")
    song.undo()
    said = sounds.set_instrument(song, 0, None)
    check(said == "Soft Keys is now Electric piano." and song.tracks[0]["instrument"] is None, f"back to its own sound: {said!r}")
    song.undo()

    # Effects.
    uid, said = sounds.add_effect(song, 0, {"kind": "builtin", "type": "reverb", "name": sounds.BUILTIN_NAMES["reverb"]})
    check(said == "Reverb added to Soft Keys, effect 1 of 1." and uid == "e1", f"an effect on a track: {said!r}")
    uid2, said = sounds.add_effect(song, 0, {"kind": "plugin", "plugin": "LV2:urn:delay", "name": "MDA Delay"})
    uid3, said3 = sounds.add_effect(song, None, {"kind": "builtin", "type": "compressor",
                                                 "name": sounds.BUILTIN_NAMES["compressor"]})
    check(said3 == "Compressor added to the whole song, effect 1 of 1." and len({uid, uid2, uid3}) == 3,
          f"  and on the whole song: {said3!r}")
    said = sounds.toggle_effect(song, 0, uid)
    check(said == "Reverb switched off." and sounds.effect_words(song.tracks[0]["effects"][0]) == "Reverb, switched off",
          f"  switched off without taking it away: {said!r}")
    said = sounds.move_effect(song, 0, uid, 1)
    check(said == "Reverb moved later: effect 2 of 2." and [e["name"] for e in song.tracks[0]["effects"]] == ["MDA Delay", "Reverb"]
          and sounds.move_effect(song, 0, uid, 1) == "Reverb is already the last.", f"  moved: {said!r}")
    sounds.keep_state(song, ("effect", 0, uid), "t1:<PLUGIN type=\"reverb\"/>")
    eng = song.engine_tracks("/drums", surge)[0]["effects"]
    check(eng == [{"uid": uid2, "kind": "plugin", "on": True, "name": "MDA Delay", "plugin": "LV2:urn:delay"},
                  {"uid": uid, "kind": "builtin", "on": False, "name": "Reverb", "type": "reverb",
                   "state": "t1:<PLUGIN type=\"reverb\"/>"}]
          and song.engine_effects()[0]["type"] == "compressor", "  what the engine gets, in order")
    check(song.undo() == "Undid: settings of Reverb on Soft Keys."
          and song.undo() == "Undid: move Reverb later on Soft Keys."
          and song.undo() == "Undid: switch off Reverb on Soft Keys.", "  each can be undone, with words")
    song.redo(), song.redo(), song.redo()

    path = os.path.join(scratch, "Sounds" + song_mod.EXTENSION)
    song.name = "Sounds"
    song.save(path)
    again = Song.load(path)
    check(again.to_json() == song.to_json() and again.tracks[0]["instrument"]["state"] == "x1:-1:abc"
          and [e["name"] for e in again.tracks[0]["effects"]] == ["MDA Delay", "Reverb"]
          and again.effects[0]["type"] == "compressor" and again.next_effect == 4,
          "sounds and effects are kept in the song file")
    said = sounds.remove_effect(again, None, again.effects[0]["uid"])
    check(said == "Compressor removed from the whole song." and again.undo() == "Undid: remove Compressor from the whole song."
          and len(again.effects) == 1, f"  an effect is removed, and comes back with undo: {said!r}")
    with open(path) as f:
        data = json.load(f)
    data["tracks"][0]["instrument"] = {"kind": "plugin", "name": 5}
    data["tracks"][1]["instrument"] = {"kind": "nonsense"}
    data["tracks"][0]["effects"] = [{"kind": "builtin", "type": "no-such"}, "junk", {"kind": "builtin", "type": "delay"}]
    data["effects"] = "junk"
    with open(path, "w") as f:
        json.dump(data, f)
    odd = Song.load(path)
    check(odd.tracks[0]["instrument"] is None and odd.tracks[1]["instrument"] is None
          and [e["name"] for e in odd.tracks[0]["effects"]] == ["Echo"] and odd.effects == [],
          "a song file with things that make no sense still opens; they are left out")

    check(sounds.balance(-22.0, -26.0, -10.0) == 4.0 and sounds.balance(-22.0, -30.0, -3.0) == 3.0
          and sounds.balance(-22.0, -100.0, -100.0) == 0.0 and sounds.balance(-22.0, -70.0, -60.0) == 24.0,
          "a chosen sound is made as loud as the one before it, but its loudest moment never over full level")
    cache = os.path.join(scratch, "loudness", "known.json")
    known = sounds.Loudness(cache)
    key = sounds.measure_key({"kind": "plugin", "plugin": "X", "state": "s"}, "electric-piano")
    known.put(key, -21.123, -8.5)
    check(sounds.Loudness(cache).get(sounds.measure_key({"kind": "plugin", "plugin": "X"}, "electric-piano")) == (-21.12, -8.5)
          and sounds.Loudness(cache).get("other") is None, "measurements are kept between runs")
    notes, beats = sounds.phrase("electric-bass")
    drum_notes, drum_beats = sounds.phrase("drums")
    check(beats == 8 and min(n["pitch"] for n in notes) == 36 and drum_beats == 8 and len(drum_notes) > 10,
          "the notes a sound is measured with sit where the track's own notes sit")


def read_signed(path):
    """A sound file as one list of numbers from -1 to 1 (left and right
    added), with its rate."""
    with wave.open(path, "rb") as w:
        rate, channels, frames = w.getframerate(), w.getnchannels(), w.getnframes()
        data = w.readframes(frames)
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    if channels == 2:
        mono = [(samples[i] + samples[i + 1]) / 65536 for i in range(0, len(samples) - 1, 2)]
    else:
        mono = [s / 32768 for s in samples]
    return {"rate": rate, "x": mono}


def level(w, start=0.0, end=None):
    """How loud a stretch of it is (RMS), in decibels."""
    a = int(start * w["rate"])
    b = len(w["x"]) if end is None else int(end * w["rate"])
    part = w["x"][a:b]
    return decibels(math.sqrt(sum(v * v for v in part) / max(1, len(part))))


def brightness(w, start=0.0, end=None):
    """Times a second the sound crosses zero: more for a brighter sound."""
    a = int(start * w["rate"])
    b = len(w["x"]) if end is None else int(end * w["rate"])
    part = w["x"][a:b]
    crossings = sum(1 for i in range(1, len(part)) if (part[i - 1] < 0) != (part[i] < 0))
    return crossings / max(0.001, len(part) / w["rate"])


def other_sound(a, b):
    """Whether two sound files are plainly different sounds: brighter or
    duller by a fifth, or one rings on where the other dies away."""
    bright = abs(brightness(a) - brightness(b)) / max(1.0, brightness(a), brightness(b))
    shape = abs((level(a, 0.6, 0.9) - level(a, 0.0, 0.3)) - (level(b, 0.6, 0.9) - level(b, 0.0, 0.3)))
    return bright > 0.2 or shape > 3.0, f"brightness {brightness(a):.0f} and {brightness(b):.0f}, shape apart by {shape:.1f} dB"


def sounds_engine_tests(engine, loops, song_mod, drums, patches, scratch, have_extra):
    """Chosen sounds, settings, effects, with the real engine."""
    from sonastudio import sounds
    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=240, bpm=song.tempo, master_db=song.master_db(),
                           effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches))

    def render(song, name, tail=1.0, end=None):
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=end or song.end(), tail=tail)
        return r, (read_signed(path) if r.get("ok") and os.path.exists(path) else None)

    def measured(track_sound, instrument):
        notes, beats = sounds.phrase(track_sound)
        m = engine.call("measure", timeout=240, sound=sounds.engine_sound(instrument, track_sound, drums, patches),
                        notes=notes, length=beats)
        return m.get("rms_db", -100.0), m.get("peak_db", -100.0), m

    def balanced(track_sound, instrument):
        """The instrument with the gain the window would give it."""
        own_rms, _own_peak, _ = measured(track_sound, None)
        rms, peak, m = measured(track_sound, instrument)
        target = own_rms + loops.SOUNDS[track_sound]["gain_db"]
        return dict(instrument, gain_db=sounds.balance(target, rms, peak)), m

    found = engine.call("plugins")
    plugins = found.get("instruments", [])
    surge_key = next((p["key"] for p in plugins if p["name"] == "Surge XT" and p["format"] == "VST3"), "")
    check(surge_key.startswith("VST3:Surge XT:") and found.get("builtin") == [t for t, _n in sounds.BUILTIN_EFFECTS],
          f"the plugins that were found have names a song can keep: {surge_key}; Tracktion's effects: {found.get('builtin')}")

    # A track is given a Surge XT patch: another sound, about as loud.
    lib = sounds.surge_library(patches, os.path.join(scratch, "no-such-folder"))
    check(len(lib) > 2500 and len(sounds.surge_categories(lib)) > 20,
          f"Surge XT's library: {len(lib)} patches in {len(sounds.surge_categories(lib))} categories")
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    tid = song.tracks[0]["id"]
    send(song)
    r, own = render(song, "sound-own")
    pick = next(p for p in lib if p["category"] == "Brass" and not p["author"])
    inst, m = balanced("electric-piano", {"kind": "surge", "patch": pick["patch"], "name": pick["name"]})
    check(m.get("ok") and -60 < m.get("rms_db", -100) < 0, f"a sound is measured: {pick['name']} {m.get('rms_db', 0):.1f} dB, "
                                                           f"loudest {m.get('peak_db', 0):.1f}, so {inst['gain_db']:+.1f}")
    said = sounds.set_instrument(song, 0, inst)
    r = send(song)
    r2, new = render(song, "sound-new")
    different, why = other_sound(own, new) if own and new else (False, "no sound file")
    check(r.get("ok") and not r.get("problems") and different, f"{said} It is another sound: {why}")
    apart = level(new) - level(own) if own and new else 99
    check(abs(apart) < 4.5, f"  and about as loud: {apart:+.1f} dB from the sound before")
    said = song.undo()
    send(song)
    r, back = render(song, "sound-back")
    different, why = other_sound(own, back) if own and back else (True, "no sound file")
    check(not different and abs(level(back) - level(own)) < 1.0,
          f"  {said} It is the sound from before: {why}, {level(back) - level(own):+.2f} dB")
    song.redo()
    send(song)

    # The instrument's settings, as a list.
    p = engine.call("params", track=tid)
    params = p.get("params", [])
    names = [q["name"] for q in params]
    check(p.get("ok") and len(params) > 300 and "Global Volume" in names and not any(n.startswith("MIDI CC") for n in names),
          f"the instrument's settings are a list: {len(params)} of {p.get('name')}")
    cutoff = next((q for q in params if q["name"] == "A Filter 1 Cutoff"), None)
    check(cutoff is not None and cutoff["group"] == "A Filters" and "Hz" in cutoff["text"] and cutoff["default"] == -1,
          f"  each with its group and its value in the plugin's words: {cutoff}")
    volume = next(q for q in params if q["name"] == "Global Volume")
    a = engine.call("param", track=tid, n=volume["n"], step=-10)
    b = engine.call("param", track=tid, n=volume["n"], step=-1)
    check(a.get("changed") and b.get("changed") and b["value"] < a["value"] < volume["value"] and a["text"] != volume["text"]
          and b["text"] != a["text"], f"  a little less, then less: {volume['text']}, {a.get('text')}, {b.get('text')}")
    half = engine.call("param", track=tid, n=volume["n"], text="50%")
    odd = engine.call("param", track=tid, n=volume["n"], text="purple")
    check(abs(half.get("value", 0) - 0.5) < 0.01 and odd.get("understood") is False and odd.get("value") == half.get("value"),
          f"  a typed value is taken ({half.get('text')}); nonsense changes nothing")
    none = engine.call("param", track=tid, n=volume["n"], to="default")
    check(none.get("no_default") is True and none.get("changed") is False,
          "  Surge XT does not say where its settings start, and nothing pretends it does")
    low = engine.call("param", track=tid, n=volume["n"], to="lowest")
    send(song)
    r, quiet = render(song, "setting-quiet")
    check(low.get("value") == 0 and quiet and level(quiet) < level(new) - 20,
          f"  Global Volume at its lowest ({low.get('text')}): the sound file is {level(quiet) - level(new):.0f} dB quieter")
    st = engine.call("plugin_state", track=tid)
    said = sounds.keep_state(song, ("track", 0), st.get("state", ""))
    check(st.get("ok") and st["state"].startswith("x1:") and said == f"The settings of {pick['name']} are kept with the song.",
          f"  its whole state is handed out for the song: {len(st.get('state', ''))} letters")
    path = os.path.join(scratch, "Settings" + song_mod.EXTENSION)
    song.name = "Settings"
    song.save(path)
    send(Song())                      # every track goes, and its instrument with it
    again = Song.load(path)
    r = send(again)
    r2, restored = render(again, "setting-restored")
    check(r.get("ok") and not r.get("problems") and restored and abs(level(restored) - level(quiet)) < 1.5,
          f"the saved song, opened: the setting is back ({level(restored) - level(new):.0f} dB)")
    said = again.undo() if again.undo_stack else None
    song.undo()                       # the settings: back to the patch as it comes
    r = send(song)
    r2, loud = render(song, "setting-undone")
    check(loud and abs(level(loud) - level(new)) < 1.5, f"undo of the settings: the patch as it comes again ({level(loud) - level(new):+.1f} dB)")

    # Effects on a track.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["synth-pop-arp"], 0, 0)
    tid = song.tracks[0]["id"]
    send(song)
    end = song.end() * 60 / 120       # where the notes stop, in seconds

    def after(w):
        return level(w, end + 0.1, end + 0.6)

    r, dry = render(song, "fx-dry", tail=2)
    echo, said = sounds.add_effect(song, 0, {"kind": "builtin", "type": "delay", "name": sounds.BUILTIN_NAMES["delay"]})
    r = send(song)
    r2, wet = render(song, "fx-echo", tail=2)
    check(r.get("ok") and not r.get("problems") and after(wet) > after(dry) + 2,
          f"{said} Its echoes ring on after the notes: {after(wet):.1f} dB there, {after(dry):.1f} without")
    said = sounds.toggle_effect(song, 0, echo)
    send(song)
    r, off = render(song, "fx-echo-off", tail=2)
    check(abs(after(off) - after(dry)) < 1 and abs(level(off, 0, end) - level(dry, 0, end)) < 0.5,
          f"  {said} The sound is as it was without: {after(off):.1f} dB after the notes")
    sounds.toggle_effect(song, 0, echo)
    send(song)
    fx = engine.call("params", track=tid, effect=echo)
    fxp = {q["name"]: q for q in fx.get("params", [])}
    check(fx.get("ok") and 2 <= len(fxp) <= 12, f"  the effect's settings: {[(q['name'], q['text']) for q in fx.get('params', [])]}")
    feedback = next((q for q in fx.get("params", []) if "eedback" in q["name"]), None)
    mix = next((q for q in fx.get("params", []) if "ix" in q["name"]), None)
    if feedback and mix:
        d = engine.call("param", track=tid, effect=echo, n=mix["n"], to="default")
        check(d.get("ok") and not d.get("no_default") and d.get("text") == mix["text"],
              f"  one of Tracktion's own effects does say where its settings start: {d.get('text')}")
        s2 = engine.call("param", track=tid, effect=echo, n=mix["n"], to="lowest")
        st = engine.call("plugin_state", track=tid, effect=echo)
        sounds.keep_state(song, ("effect", 0, echo), st.get("state", ""))
        send(song)
        r, less = render(song, "fx-echo-less", tail=2)
        check(st.get("state", "").startswith("t1:") and after(less) < after(wet) - 2 and abs(after(less) - after(dry)) < 1,
              f"  its mix at the lowest ({s2.get('text')}): no echoes, {after(less):.1f} dB after the notes")
        path = os.path.join(scratch, "Effects" + song_mod.EXTENSION)
        song.name = "Effects"
        song.save(path)
        send(Song())
        again = Song.load(path)
        r = send(again)
        r2, restored = render(again, "fx-restored", tail=2)
        check(r.get("ok") and not r.get("problems") and abs(after(restored) - after(less)) < 1
              and again.tracks[0]["effects"][0].get("state", "").startswith("t1:"),
              f"  the saved song, opened: the effect and its settings are back ({after(restored):.1f} dB)")
        song.undo()                   # the settings: the effect as it comes
        send(song)
        r, again_wet = render(song, "fx-echo-undone", tail=2)
        check(abs(after(again_wet) - after(wet)) < 1.5, f"  undo of its settings: as it comes again ({after(again_wet):.1f} dB)")
    else:
        check(False, f"the echo has a feedback and a mix setting: {list(fxp)}")
    room, said = sounds.add_effect(song, 0, {"kind": "builtin", "type": "reverb", "name": sounds.BUILTIN_NAMES["reverb"]})
    r = send(song)
    said = sounds.move_effect(song, 0, room, -1)
    r2 = send(song)
    r3, both = render(song, "fx-two", tail=2)
    check(r.get("ok") and r2.get("ok") and not r2.get("problems") and both is not None,
          f"  two effects, and one moved in front of the other: {said}")
    said = sounds.remove_effect(song, 0, echo)
    sounds.remove_effect(song, 0, room)
    send(song)
    r, gone = render(song, "fx-gone", tail=2)
    check(abs(after(gone) - after(dry)) < 1, f"  {said} Both taken away: as it was ({after(gone):.1f} dB after the notes)")

    # An effect on the whole song, in the exported file.
    bright = brightness(dry, 0, end)
    filt, said = sounds.add_effect(song, None, {"kind": "builtin", "type": "lowpass", "name": sounds.BUILTIN_NAMES["lowpass"]})
    send(song)
    fx = engine.call("params", effect=filt)
    freq = next((q for q in fx.get("params", []) if "req" in q["name"]), None)
    if freq:
        engine.call("param", effect=filt, n=freq["n"], value=0.02)
        st = engine.call("plugin_state", effect=filt)
        sounds.keep_state(song, ("effect", None, filt), st.get("state", ""))
    send(song)
    r, dull = render(song, "fx-song-filter", tail=2)
    check(freq is not None and (brightness(dull, 0, end) < bright * 0.75 or level(dull, 0, end) < level(dry, 0, end) - 3),
          f"{said} The exported song is duller: brightness {brightness(dull, 0, end):.0f}, was {bright:.0f}; "
          f"{level(dull, 0, end) - level(dry, 0, end):+.1f} dB")
    sounds.toggle_effect(song, None, filt)
    send(song)
    r, clear = render(song, "fx-song-filter-off", tail=2)
    check(abs(brightness(clear, 0, end) - bright) < bright * 0.1 and abs(level(clear, 0, end) - level(dry, 0, end)) < 0.5,
          "  switched off: as bright and as loud as before")

    # Something that is not on this computer.
    odd = Song()
    odd.tempo = 120
    odd.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    odd.paste(loops.BY_ID["drums-basic"], 0, 1, times=4)
    sounds.set_instrument(odd, 0, {"kind": "plugin", "plugin": "VST3:Nowhere Synth:abc123", "name": "Nowhere Synth"})
    sounds.add_effect(odd, 1, {"kind": "plugin", "plugin": "LV2:urn:nowhere:effect", "name": "Nowhere Echo"})
    r = send(odd)
    r2, rest = render(odd, "missing")
    check(r.get("ok") and "The instrument Nowhere Synth is not on this computer." in r.get("problems", "")
          and "The effect Nowhere Echo is not on this computer, so it is left out." in r.get("problems", "")
          and rest and level(rest) > -40,
          f"a song with an instrument and an effect that are not here: {r.get('problems')!r}; the rest plays")
    odd.paste(loops.BY_ID["drums-basic"], 16, 1)
    r = send(odd)
    check(r.get("ok") and not r.get("problems"), f"  and it is said once, not at every change of the song: {r.get('problems')!r}")
    send(Song())

    if not have_extra:
        print("     (no --plugins: the General MIDI Synth, the AVL drum kits, Dexed and an LV2 effect are not tried)")
        return

    # More than Surge XT.
    names = {p["key"]: p["name"] for p in plugins}
    check(sounds.GM_SYNTH in names and sounds.AVL_KITS + "BlackPearl" in names
          and any(p["name"] == "Dexed" for p in plugins),
          f"more plugins are found: {sorted(set(names.values()))[:8]} ...")
    kinds = sounds.kinds("electric-piano", plugins, patches, os.path.join(scratch, "no-such-folder"))
    check(sounds.kind_label(kinds[1]) == "Real instruments: Piano, 8"
          and not any(k["label"].startswith("Black Pearl") or k["label"] == "Surge XT" for k in kinds),
          f"the Sounds window's kinds with them: {len(kinds)} kinds, {sum(len(k['sounds']) for k in kinds)} sounds")

    # The General MIDI Synth: the instrument is chosen with a MIDI program.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["synth-pop-pad"], 0, 0)      # long chords
    gm = {"kind": "plugin", "plugin": sounds.GM_SYNTH, "plugin_name": "General MIDI Synth"}
    made = {}
    for program in (0, 19, 73):
        inst, m = balanced("warm-pad", dict(gm, name=sounds.GM_NAMES[program], midi_program=program))
        sounds.set_instrument(song, 0, inst)
        r = send(song)
        r2, w = render(song, f"gm-{program}")
        made[program] = w
        check(r.get("ok") and not r.get("problems") and w and level(w) > -45,
              f"General MIDI Synth, {sounds.GM_NAMES[program]}: {level(w):.1f} dB, brightness {brightness(w):.0f}, "
              f"a chord held for 1.5 seconds changes by {level(w, 1.2, 1.5) - level(w, 0.1, 0.4):+.1f} dB")
    piano_fades = level(made[0], 1.2, 1.5) - level(made[0], 0.1, 0.4)
    organ_holds = level(made[19], 1.2, 1.5) - level(made[19], 0.1, 0.4)
    check(piano_fades < organ_holds - 3, f"  the piano dies away ({piano_fades:+.1f} dB), the church organ does not ({organ_holds:+.1f} dB)")
    apart = max(abs(level(made[a]) - level(made[b])) for a in made for b in made)
    check(apart < 6, f"  balanced, they are within {apart:.1f} dB of each other")
    organ = dict(song.tracks[0]["instrument"])
    sounds.set_instrument(song, 0, dict(gm, name=sounds.GM_NAMES[19], midi_program=19, gain_db=made and 0.0))
    send(Song())                      # the instrument goes
    r = send(song)                    # and is made anew
    r2, anew = render(song, "gm-anew")
    again_holds = level(anew, 1.2, 1.5) - level(anew, 0.1, 0.4)
    check(abs(again_holds - organ_holds) < 2, f"  made anew, it is the church organ again ({again_holds:+.1f} dB), not the piano")
    engine.call("play", loop=None, **{"from": 0})
    time.sleep(1.2)
    s = engine.call("state")
    engine.call("stop")
    check(s.get("playing") and s.get("null_peak", 0) > 0.01, f"  and it plays: peak {s.get('null_peak', 0):.3f}")
    gp = engine.call("params", track=song.tracks[0]["id"])
    check(gp.get("ok") and gp.get("params") == [], "  it has no settings, and the list is simply empty")
    del organ

    # A drum track with a kit of real recorded drums.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
    send(song)
    r, own = render(song, "kit-own")
    kit = next(s["instrument"] for s in sounds.kinds("drums", plugins, patches)[0]["sounds"] if s["instrument"])
    inst, m = balanced("drums", kit)
    said = sounds.set_instrument(song, 0, inst)
    r = send(song)
    r2, real = render(song, "kit-real")
    different = abs(brightness(real) - brightness(own)) / max(brightness(real), brightness(own)) > 0.1 if real and own else False
    check(r.get("ok") and not r.get("problems") and real and different and abs(level(real) - level(own)) < 5,
          f"{said} Other drums ({brightness(real):.0f} against {brightness(own):.0f}), {level(real) - level(own):+.1f} dB from Sona's kit")

    # A plugin with programs of its own.
    dexed = next(p for p in plugins if p["name"] == "Dexed")
    plain = {"kind": "plugin", "plugin": dexed["key"], "name": "Dexed", "plugin_name": "Dexed"}
    pr = engine.call("programs", timeout=120, sound=sounds.engine_sound(plain, "electric-piano", drums, patches))
    progs = pr.get("programs", [])
    check(pr.get("ok") and len(progs) >= 8, f"Dexed's own programs: {len(progs)}, the first {[q['name'] for q in progs[:3]]}")
    kind = sounds.with_programs({"label": "Dexed", "plugin": dexed, "sounds": [{"label": "Dexed, as it comes", "instrument": plain}]},
                                progs)
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    heard = []
    for sound in (kind["sounds"][1], kind["sounds"][4]):
        inst, m = balanced("electric-piano", sound["instrument"])
        sounds.set_instrument(song, 0, inst)
        r = send(song)
        r2, w = render(song, "dexed-" + str(sound["instrument"]["program"]))
        heard.append(w)
        check(r.get("ok") and not r.get("problems") and w and level(w) > -45, f"  {sound['label']}: {level(w):.1f} dB")
    different, why = other_sound(heard[0], heard[1])
    check(different, f"  two of its programs are two sounds: {why}")
    dp = engine.call("params", track=song.tracks[0]["id"])
    algo = next((q for q in dp.get("params", []) if q["name"] == "ALGORITHM"), None)
    if algo:
        one = engine.call("param", track=song.tracks[0]["id"], n=algo["n"], step=-1 if algo["value"] > 0.5 else 1)
        check(one.get("changed") and one.get("text") != algo["text"],
              f"  a setting with few places moves to the next one at a single press: ALGORITHM {algo['text']} to {one.get('text')}")
    else:
        check(False, "Dexed has a setting called ALGORITHM")

    # Heard in the Sounds window and not taken: the plugin goes again.
    piano = {"kind": "plugin", "plugin": "LV2:http://drobilla.net/plugins/mda/Piano"}
    notes, beats = sounds.phrase("electric-piano")
    a = engine.call("audition", timeout=120, sound=piano, notes=notes, length=beats)
    time.sleep(0.8)
    s = engine.call("state")
    stopped = engine.call("audition_stop", forget=True)
    check(a.get("ok") and s.get("auditioning") and s.get("null_peak", 0) > 0.005 and stopped.get("ok")
          and not stopped.get("playing"), f"a plugin is heard in the Sounds window (peak {s.get('null_peak', 0):.3f}), "
                                          f"and let go of when the window closes")
    a = engine.call("audition", timeout=120, sound=piano, notes=notes, length=beats)
    time.sleep(0.6)
    s = engine.call("state")
    engine.call("audition_stop", forget=True)
    check(a.get("ok") and s.get("null_peak", 0) > 0.005, "  and loaded again when it is wanted again")

    # An effect that is a plugin.
    effects = found.get("effects", [])
    mda = next((p for p in effects if p["name"] == "MDA RingMod"), None) or next((p for p in effects if p["name"].startswith("MDA")), None)
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    send(song)
    r, dry = render(song, "lv2fx-dry")
    uid, said = sounds.add_effect(song, 0, {"kind": "plugin", "plugin": mda["key"], "name": mda["name"]})
    r = send(song)
    r2, wet = render(song, "lv2fx-wet")
    changed = abs(brightness(wet) - brightness(dry)) / max(brightness(wet), brightness(dry)) > 0.1 or abs(level(wet) - level(dry)) > 1.5
    check(r.get("ok") and not r.get("problems") and changed,
          f"{said} An LV2 effect changes the sound: brightness {brightness(dry):.0f} to {brightness(wet):.0f}, "
          f"{level(wet) - level(dry):+.1f} dB")
    fx = engine.call("params", track=song.tracks[0]["id"], effect=uid)
    check(fx.get("ok") and len(fx.get("params", [])) >= 2, f"  and its settings are a list: {[(q['name'], q['text']) for q in fx.get('params', [])][:4]}")
    send(Song())


SCAN_PLUGIN = """
#include <stdlib.h>
#include <unistd.h>
__attribute__((constructor)) static void sona_studio_test_plugin(void)
{
#ifdef HANG
    for (;;) pause();
#else
    abort();
#endif
}
"""


def scan_tests(studio, surge, loops, song_mod, drums, scratch):
    """Two made-up VST3 plugins, one that crashes when it is looked at and
    one that never answers: skipped and named, while a song plays on."""
    from sonastudio.engine import Engine
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        print("     (no C compiler: plugins that crash or hang in the scan are not tried)")
        return
    import subprocess
    folder = os.path.join(scratch, "bad-plugins")
    for name, flags in (("Crasher", []), ("Sleeper", ["-DHANG"])):
        inner = os.path.join(folder, "lib", "vst3", name + ".vst3", "Contents", "x86_64-linux")
        os.makedirs(inner)
        source = os.path.join(scratch, name + ".c")
        with open(source, "w") as f:
            f.write(SCAN_PLUGIN)
        subprocess.run([cc, "-shared", "-fPIC", *flags, "-o", os.path.join(inner, name + ".so"), source], check=True)
    home = os.path.join(scratch, "scan-home")
    os.makedirs(home)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "TMPDIR": scratch, "XDG_RUNTIME_DIR": home,
           "XDG_CONFIG_HOME": os.path.join(home, "config"), "XDG_DATA_HOME": os.path.join(home, "data"),
           "XDG_CACHE_HOME": os.path.join(home, "cache"),
           "SONA_STUDIO_PLUGIN_PATH": surge + ":" + folder, "SONA_STUDIO_AUDIO": "null", "SONA_STUDIO_SCAN_TIMEOUT": "4"}
    events = []
    errors = open(os.path.join(scratch, "scan-engine.log"), "w")
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=errors, on_event=events.append)
    check(engine.ready.wait(60) and not engine.gone, "a second engine starts, with two bad plugins in its folders")
    song = song_mod.Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=4)
    engine.call("song", bpm=song.tempo, tracks=song.engine_tracks(drums, ""))
    engine.call("play", loop=[0, 16], **{"from": 0})
    began = time.monotonic()
    r = engine.call("scan", background=True, timeout=20)
    check(r.get("ok") and r.get("scanning") is True and time.monotonic() - began < 2,
          "looking for plugins starts and the engine answers at once")
    slowest, playing, beats = 0.0, True, []
    while time.monotonic() - began < 90 and not any(e.get("event") == "scanned" for e in events):
        asked = time.monotonic()
        s = engine.call("state", timeout=30)
        slowest = max(slowest, time.monotonic() - asked)
        playing = playing and bool(s.get("playing"))
        beats.append(s.get("beat", 0))
        time.sleep(0.25)
    done = next((e for e in events if e.get("event") == "scanned"), {})
    took = time.monotonic() - began
    check(bool(done) and playing and slowest < 1.0 and len(set(round(b, 1) for b in beats)) > 5,
          f"it took {took:.1f} s; meanwhile the song played on and the engine answered within {slowest:.2f} s")
    failed = done.get("failed", [])
    names = [p["name"] for p in done.get("instruments", [])]
    check("Crasher" in failed and "Sleeper (it did not answer)" in failed and "Surge XT" in names,
          f"the plugin that crashed and the one that never answered are named: {failed}; found: {sorted(set(names))}")
    check(engine.call("hello").get("ok") and not engine.gone, "the engine is alive")
    asked = time.monotonic()
    r = engine.call("scan", timeout=60)
    check(r.get("ok") and time.monotonic() - asked < 3 and "Crasher" in r.get("failed", []) and r.get("new") == [],
          f"looking again is quick: what failed is remembered and not tried again ({time.monotonic() - asked:.1f} s)")
    asked = time.monotonic()
    r = engine.call("scan", fresh=True, timeout=90)
    names = [p["name"] for p in r.get("instruments", [])]
    check(r.get("ok") and time.monotonic() - asked > 3 and "Sleeper (it did not answer)" in r.get("failed", [])
          and "Surge XT" in names and engine.call("state").get("playing"),
          f"asked to, it tries them again ({time.monotonic() - asked:.1f} s), keeps what it knew, and the song still plays")
    engine.call("stop")
    code = engine.close(timeout=30)
    errors.close()
    check(code == 0, f"that engine quits cleanly (exit {code})")


def volume_click_loud_tests(engine, loops, song_mod, drums, patches, scratch):
    """Track and song volume, the click, and telling when it is too loud."""
    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=120, bpm=song.tempo, master_db=song.master_db(),
                           tracks=song.engine_tracks(drums, patches))

    def render(song, name, tail=0):
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=tail)
        return r, (read_wav(path) if r.get("ok") and os.path.exists(path) else None)

    # Volume: the same drum loop as it comes, the track 6 down, the song 6
    # down, the track 6 up.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
    send(song)
    r, normal = render(song, "vol-normal")
    check(r.get("ok") and normal and not r.get("too_loud") and abs(r.get("peak", 0) - normal["peak"]) < 0.01,
          f"a sound file's loudest level is told: {r.get('peak', 0):.3f} (measured {normal['peak'] if normal else 0:.3f})")
    for _ in range(6):
        song.step_volume(0, -1)
    send(song)
    # To the same file as before: the new sound must take the old one's
    # place (Tracktion alone leaves the old file and says nothing).
    r, w = render(song, "vol-normal")
    d = decibels(w["rms"] / normal["rms"]) if w and normal else 0
    check(abs(d + 6) < 0.3, f"a track 6 decibels quieter is {d:.2f} decibels down in the sound file, "
                            f"exported again under the same name")
    left = [f for f in os.listdir(scratch) if f.endswith(".part.wav")]
    check(not left, f"  nothing is left over from making it: {left}")
    song.undo()
    for _ in range(6):
        song.step_song_volume(-1)
    send(song)
    r, w = render(song, "vol-song-down")
    d = decibels(w["rms"] / normal["rms"]) if w and normal else 0
    check(abs(d + 6) < 0.3, f"the whole song 6 decibels quieter is {d:.2f} decibels down")
    song.undo()
    for _ in range(6):
        song.step_volume(0, 1)
    send(song)
    r, w = render(song, "vol-track-up")
    d = decibels(w["rms"] / normal["rms"]) if w and normal else 0
    check(abs(d - 6) < 0.3 and not r.get("too_loud"), f"a track 6 decibels louder is {d:.2f} decibels up")
    song.undo()
    send(song)

    # The click: on each beat while the song plays, the first beat of a bar
    # another sound; not when off, not while a loop is heard on its own,
    # and never in a sound file. A track with no sound in it plays, so
    # nothing but the click is heard.
    quiet = Song()
    quiet.tempo = 120
    quiet.paste(loops.BY_ID["drums-basic"], 0, 0, times=4)
    quiet.toggle(0, "mute")
    send(quiet)

    def heard(seconds=1.6):
        engine.call("state")
        time.sleep(seconds)
        return engine.call("state")

    engine.call("play", loop=[0, 16], **{"from": 0})
    s = heard()
    check(s.get("playing") and s.get("null_peak", 1) < 0.001 and s.get("click") is False,
          f"no click until it is asked for: peak {s.get('null_peak', 0):.4f}")
    c = engine.call("click", on=True)
    s = heard()
    click_level = s.get("null_peak", 0)
    check(c.get("ok") and c.get("click") is True and 0.05 < click_level < 0.9 and s.get("click") is True,
          f"click on, while playing: it is heard at once, peak {click_level:.3f}")
    check(s.get("peak_db", 0) < -60, f"  the click is not counted as the song's loudness: {s.get('peak_db', 0):.1f} dB")
    engine.call("click", on=False)
    time.sleep(0.4)
    s = heard(1.2)
    check(s.get("null_peak", 1) < 0.001, f"click off: silent again, peak {s.get('null_peak', 0):.4f}")
    engine.call("stop")
    engine.call("click", on=True)
    engine.call("play", loop=None, **{"from": 0})
    s = heard()
    check(s.get("null_peak", 0) > 0.05, f"click on, then play: it clicks, peak {s.get('null_peak', 0):.3f}")
    lp = loops.BY_ID["drums-basic"]
    # (a drum loop with every note far too quiet to hear, so only a click could be heard)
    hush = [dict(n, velocity=1) for n in loops.realise(lp, 0, "major")]
    engine.call("audition", sound=loops.engine_sound(lp["sound"], drums, patches), length=4, notes=hush,
                gain_db=-60.0)
    time.sleep(0.5)
    s = heard()
    check(s.get("auditioning") and s.get("null_peak", 1) < 0.01,
          f"  no click while a loop is heard on its own: peak {s.get('null_peak', 0):.4f}")
    engine.call("audition_stop")
    crash = Song()
    crash.tempo = 120
    crash.paste(loops.BY_ID["drums-crash"], 2 * 4, 0)
    send(crash)
    r, w = render(crash, "click-not-in-file")
    before = max(w["mono"][:int(3.9 * 44100)]) if w else 1
    check(r.get("ok") and before < 0.001, f"  and none in a sound file: two silent bars stay silent (peak {before:.4f})")
    engine.call("click", on=False)

    # Too loud. Six tracks of the same loud loops, each turned right up:
    # more than a sound file can hold. Playing it must say by how much;
    # turned down by that much, it must not.
    loud = Song()
    loud.tempo = 120
    for n in range(3):
        loud.paste(loops.BY_ID["drums-basic"], 0, 99, times=2)
        loud.paste(loops.BY_ID["bass-pop-eighths"], 0, 99)
    for i in range(len(loud.tracks)):
        for _ in range(12):
            loud.step_volume(i, 1)
    send(loud)
    r, w = render(loud, "too-loud")
    check(r.get("ok") and r.get("too_loud") is True and r.get("peak", 0) > 0.999,
          f"a song that is too loud: the sound file is said to be too loud (peak {r.get('peak', 0):.4f})")
    engine.call("play", loop=[0, 8], **{"from": 0})
    over = -100.0
    for _ in range(17):      # the whole two bars, and a little more
        time.sleep(0.25)
        over = max(over, engine.call("state").get("peak_db", -100))
    check(over > 1.0, f"  and while it plays, it is {over:.1f} decibels over")
    down = math.ceil(over) + 1
    for _ in range(down):
        loud.step_song_volume(-1)
    extra = max(0, down + loud.volume)       # what the whole song's volume could not take
    for i in range(len(loud.tracks)):
        for _ in range(extra):
            loud.step_volume(i, -1)
    send(loud)
    time.sleep(0.5)
    engine.call("state")
    after = -100.0
    for _ in range(17):
        time.sleep(0.25)
        after = max(after, engine.call("state").get("peak_db", -100))
    check(-6.0 < after <= 0.0, f"  turned down by {down}: {after:.1f} decibels, no longer over")
    engine.call("stop")
    r, w = render(loud, "loud-turned-down")
    check(r.get("ok") and r.get("too_loud") is False and r.get("peak", 1) < 0.9995,
          f"  and its sound file is not too loud any more (peak {r.get('peak', 0):.4f})")
    # The engine is left as a new song has it, for the tests that follow.
    send(Song())
    time.sleep(0.6)
    engine.call("state")


def onsets(w, level=None, gap=0.2):
    """When each click starts, in seconds."""
    level = level or w["peak"] / 3
    hits, quiet = [], True
    for i, s in enumerate(w["mono"]):
        if s > level and quiet and (not hits or i / w["rate"] - hits[-1] > gap):
            hits.append(i / w["rate"])
        quiet = s < level
    return hits


def frequency(w, start, seconds):
    """The pitch of a steady tone, from where it crosses zero going up."""
    rate = w["rate"]
    a, b = int(start * rate), int((start + seconds) * rate)
    sig = w["signed"][a:b]
    ups = [i for i in range(1, len(sig)) if sig[i - 1] < 0 <= sig[i]]
    if len(ups) < 3:
        return 0.0
    return (len(ups) - 1) * rate / (ups[-1] - ups[0])


def recorded_loop_tests(engine, song_mod, scratch, read_wav):
    """Recorded loops through the engine: stretched to the song's tempo,
    moved to its key, about as loud as the other sounds."""
    from sonastudio import library
    libdir = os.path.join(scratch, "library")
    loops_ = library.load_index(libdir)
    resolve = library.resolver(libdir, None)
    Song = song_mod.Song
    drums = by_id(loops_, 100001)        # 2 bars at 90: a click on every beat
    bass = by_id(loops_, 100002)         # 1 bar at 120, a 220 Hz tone, A minor

    def render(song, name, end=None, tail=0):
        r = engine.call("song", timeout=120, bpm=song.tempo, tracks=song.engine_tracks("", "", resolve))
        path = os.path.join(scratch, name)
        r2 = engine.call("render", timeout=300, path=path, start=0, end=end or song.end(), tail=tail)
        if not (r.get("ok") and r2.get("ok") and os.path.exists(path)):
            check(False, f"{name}: {r} {r2}")
            return None
        w = read_wav(path)
        with wave.open(path, "rb") as f:
            data = f.readframes(f.getnframes())
        w["signed"] = struct.unpack(f"<{len(data) // 2}h", data)[::2]
        return w

    # A 2-bar loop at 90 in a song at 120 lasts 2 bars at 120: 4 seconds.
    song = Song()
    song.tempo = 120
    song.paste(drums, 4, 0)                       # at bar 2, 2 seconds in
    w = render(song, "stretched.wav", end=16, tail=1)
    if w:
        hits = onsets(w)
        expected = [2 + 0.5 * k for k in range(8)]
        late = [round(h - e, 3) for h, e in zip(hits, expected)]
        check(len(hits) == 8 and max(abs(x) for x in late) < 0.012,
              f"a 2-bar loop at 90 in a song at 120: 8 beats, 0.5 s apart, from bar 2: off by {late} s")
        last = max(i for i, s in enumerate(w["mono"]) if s > 0.01) / w["rate"]
        check(5.4 < last < 6.05, f"  and it ends after 2 bars at 120 (6.0 s), not at 90 (7.33 s): last sound {last:.3f} s")
        check(max(w["mono"][:int(1.99 * w["rate"])], default=0) < 0.01, "  nothing before bar 2")

    # Pasted twice in a row: 16 clicks, in time across the join.
    song = Song()
    song.tempo = 120
    song.paste(drums, 0, 0, times=2)
    w = render(song, "twice.wav")
    if w:
        hits = onsets(w)
        off = [round(h - 0.5 * k, 3) for k, h in enumerate(hits)]
        check(len(hits) == 16 and max(abs(x) for x in off) < 0.012, f"pasted twice: 16 beats in time: off by {off}")

    # Slower than the loop: 90 in a song at 60.
    song = Song()
    song.tempo = 60
    song.paste(drums, 0, 0)
    w = render(song, "slower.wav")
    if w:
        # (The last few samples may hold the start of the next time round.)
        hits = [h for h in onsets(w) if h < w["seconds"] - 0.01]
        off = [round(h - k, 3) for k, h in enumerate(hits)]
        check(len(hits) == 8 and max(abs(x) for x in off) < 0.012, f"slowed from 90 to 60: off by {off}")

    # The key: a tone loop in A minor (220 Hz) in a song in C minor goes
    # up 3 semitones, to C (261.6 Hz); with K off it stays at 220.
    song = Song()
    song.tempo = 120
    song.root, song.mode = 0, "minor"
    song.paste(bass, 0, 0, times=2)
    w = render(song, "key.wav")
    if w:
        f = frequency(w, 0.5, 2.5)
        check(abs(f - 261.63) < 3, f"a loop in A minor in a song in C minor sounds in C: {f:.1f} Hz (261.6)")
        rms = math.sqrt(sum(x * x for x in w["signed"][int(0.5 * 44100):int(3.5 * 44100)]) / (3 * 44100)) / 32768
        check(0.015 < rms < 0.2 and w["peak"] < 0.6, f"  about as loud as the other sounds: RMS {rms:.3f}, peak {w['peak']:.2f}")
    song.toggle_follow_key()
    w = render(song, "own-key.wav")
    if w:
        f = frequency(w, 0.5, 2.5)
        check(abs(f - 220) < 3, f"  with K off it keeps its own key: {f:.1f} Hz (220)")

    # Hearing a recorded loop on its own.
    audio = library.engine_audio(drums, resolve(drums), 0, "major")
    a = engine.call("audition", sound={"kind": "audio"}, gain_db=0.0, length=8, name=drums["name"], audio=audio,
                    notes=[])
    check(a.get("ok") and a.get("playing"), f"a recorded loop is heard on its own {a.get('error', '')}")
    time.sleep(1.5)
    s = engine.call("state")
    check(s.get("null_peak", 0) > 0.02, f"  it sounds: peak {s.get('null_peak', 0):.3f}")
    engine.call("audition_stop")
    a = engine.call("audition", sound={"kind": "audio"}, gain_db=0.0, length=8, name="gone",
                    audio=dict(audio, file="/nowhere/gone.flac"), notes=[])
    check(not a.get("ok") and "missing" in a.get("error", ""), f"  a missing one is said: {a.get('error')}")
    engine.call("audition_stop")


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


def library_report(args):
    """Makes a library and says what is in it."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sona-studio"))
    from sonastudio import library
    folder = args[0]
    if args[1:2] == ["--real"]:
        zpath, apath = args[2], args[3]
    else:
        zpath, apath = make_dataset(os.path.join(folder, "dataset"))
    started = time.monotonic()
    index = library.build(zpath, apath, os.path.join(folder, "loops"), ffmpeg=os.environ.get("FFMPEG", "ffmpeg"))
    took = time.monotonic() - started
    loops_ = index["loops"]
    size = sum(os.path.getsize(os.path.join(folder, "loops", f)) for f in os.listdir(os.path.join(folder, "loops")))
    print(f"{len(loops_)} loops in {took:.0f} s, {size / 1e9:.2f} GB; left out: {index['left_out']}; "
          f"failed: {len(index['failed'])}")
    for what, key in (("kind", "category"), ("licence", "license"), ("tempo from", "bpm_from"),
                      ("key from", "key_from")):
        counts = {}
        for lp in loops_:
            counts[lp.get(key)] = counts.get(lp.get(key), 0) + 1
        print(f"{what}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))
    counts = {}
    for lp in loops_:
        for st in lp["styles"] or ["no style"]:
            counts[st] = counts.get(st, 0) + 1
    print("style: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))
    print(f"cut cleanly on a beat: {sum(1 for lp in loops_ if lp['clean_cut'])}; "
          f"key sure enough to move: {sum(1 for lp in loops_ if library.follows_key(dict(lp)))}")
    return 0


def main():
    args = [a for a in sys.argv[1:]]
    if args[:1] == ["--model"] and len(args) == 2:
        sys.path.insert(0, os.path.join(args[1], "sona-studio"))
        from sonastudio import library, loops, song
        scratch = tempfile.mkdtemp(prefix="studio-model-")
        model_tests(loops, song, scratch)
        library_model_tests(library, song, scratch)
        library_lock_test(library, scratch)
        return finish()
    if args[:1] == ["--library"]:
        return library_report(args[1:])
    demo = None
    if "--demo" in args:
        i = args.index("--demo")
        demo = args[i + 1]
        del args[i:i + 2]
    extra = ""
    if "--plugins" in args:
        i = args.index("--plugins")
        extra = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        print(__doc__)
        return 2
    engine_tests(args[0], args[1], demo, extra)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
