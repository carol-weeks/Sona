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
    notes held by the pedal, and plays the recorded part back.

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
    check(i == 1 and said == "Pasted Pop bass, root and fifth on Electric bass, a new track, bars 9 to 12. "
                             "A loop of notes can't go on Drum kit: it only has drums.",
          f"a bass loop on the drum track goes on a new track, and why is said: {said!r}")
    i, said = song.paste(beat, 8 * 4, 0)
    check(i == 0 and said == "Pasted Basic beat on Drum kit, after Basic beat, bar 10."
          and [it["start"] for it in song.tracks[0]["items"]] == [32, 36],
          f"pasted where the track already has that loop: it carries the track on: {said!r}")
    song.undo()
    i, said = song.paste(beat, 8 * 4, 0, new_track=True)
    check(i == 2 and said == "Pasted Basic beat on Drum kit 2, a new track, bar 9.",
          f"pasted on a new track, from the track's menu: {said!r}")
    i, said = song.paste(bass, 8 * 4 + 16, 0)
    check(i == 1 and said == "Pasted Pop bass, root and fifth on Electric bass, bars 13 to 16. "
                             "A loop of notes can't go on Drum kit: it only has drums.",
          f"what a track can't play still goes on the track with its sound: {said!r}")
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
    arrange_model_tests(loops, song_mod, scratch)
    octave_model_tests(loops, song_mod, scratch)
    controls_model_tests(loops, song_mod, scratch)
    midifile_model_tests(loops, song_mod, scratch)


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
    song.paste(by_id(lib, 100002), 0, 0, new_track=True)
    song.root, song.mode = 0, "minor"
    oneshot = library._ready({"id": "mine:hit.wav", "name": "Hit", "file": "hit.wav", "category": "My loops",
                              "seconds": 2.6, "bpm": None, "beats": None, "stretch": False, "key": None}, "mine")
    _i, said = song.paste(oneshot, 16, 0, new_track=True)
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
    arrange_engine_tests(engine, loops, song_mod, drums, patches, scratch)
    midifile_engine_tests(engine, loops, song_mod, drums, patches, scratch)

    if demo:
        make_demo(engine, loops, song_mod, drums, patches, demo)

    code = engine.close(timeout=30)
    check(code == 0, f"the engine quits cleanly (exit {code})")
    midi_engine_tests(studio, env, loops, song_mod, drums, patches, scratch)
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
    octave_engine_tests(engine, peak, loops, song_mod, drums, patches, scratch)
    controls_engine_tests(engine, peak, wait_event, events, loops, song_mod, drums, patches, scratch)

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


# ----- a track's octave -----

def octave_model_tests(loops, song_mod, scratch):
    """Shift+Up and Shift+Down in Song: what is said, what is sent to the
    engine, undo, the song file, and a recording on a moved track."""
    from sonastudio import notes as note_words, octave, parts
    Song = song_mod.Song
    check([octave.words(n) for n in (0, -1, 2, -3)] == ["as it comes", "an octave lower", "two octaves higher",
                                                        "three octaves lower"], "octaves are said in plain words")
    song = Song()
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)        # Electric piano
    song.paste(loops.BY_ID["drums-basic"], 0, 1)            # Drum kit
    before = json.dumps(song.to_json(), sort_keys=True)
    plain = [n["pitch"] for n in song.engine_tracks("/drums", "")[0]["clips"][0]["notes"]]
    undos = len(song.undo_stack)
    said = octave.step(song, 0, -1)
    check(said == "Electric piano: an octave lower." and song.tracks[0]["octave"] == -1, f"Shift+Down: {said!r}")
    sent = song.engine_tracks("/drums", "")
    lower = [n["pitch"] for n in sent[0]["clips"][0]["notes"]]
    check(lower == [p - 12 for p in plain] and sent[0].get("transpose") == -12 and "transpose" not in sent[1],
          "  its loop goes to the engine an octave lower, and the engine is told to move what is played live")
    check(song.tracks[0]["items"][0]["loop"]["notes"] == loops.BY_ID["keys-pop-chords"]["notes"],
          "  the loop itself is kept as it was")
    check(song.row_words(song.tracks[0]) == "Electric piano, an octave lower" and "octave" not in song.what_is_at(0),
          f"  the track's line in Song says it: {song.row_words(song.tracks[0])!r}")
    song.step_volume(0, -2)
    check(song.row_words(song.tracks[0]) == "Electric piano, an octave lower, 2 decibels quieter",
          f"  with its volume after it: {song.row_words(song.tracks[0])!r}")
    song.undo()
    said = octave.step(song, 0, -1)
    said = octave.step(song, 0, -1)
    check(said == "Electric piano: three octaves lower.", f"twice more: {said!r}")
    said = octave.step(song, 0, -1)
    check(said == "Electric piano is as low as it goes: three octaves lower." and song.tracks[0]["octave"] == -3,
          f"the lowest: {said!r}")
    check(len(song.undo_stack) == undos + 3, "  each press that changes something is a thing to undo, the last one is not")
    said = song.undo()
    check(said == "Undid: move Electric piano an octave lower." and song.tracks[0]["octave"] == -2, f"undo: {said!r}")
    said = song.redo()
    check(said == "Redid: move Electric piano an octave lower." and song.tracks[0]["octave"] == -3, f"redo: {said!r}")
    for _ in range(3):
        said = octave.step(song, 0, 1)
    check(said == "Electric piano: as it comes." and "octave" not in song.tracks[0]
          and "transpose" not in song.engine_tracks("/drums", "")[0], f"back up three times: {said!r}")
    check(json.dumps(song.to_json(), sort_keys=True) == before, "  and the song file is as it was before any of it")
    for _ in range(4):
        said = octave.step(song, 0, 1)
    check(said == "Electric piano is as high as it goes: three octaves higher.", f"the highest: {said!r}")
    high = [n["pitch"] for n in song.engine_tracks("/drums", "")[0]["clips"][0]["notes"]]
    check(all(0 <= p <= 127 for p in high) and all((p - q) % 12 == 0 for p, q in zip(high, plain)),
          f"  no note leaves the range: {min(high)} to {max(high)}")
    check(octave.shifted(120, 12) == 120 and octave.shifted(5, -12) == 5 and octave.shifted(60, -36) == 24,
          "  a note that would go too high or too low stays in the last octave there is")
    said = octave.step(song, 1, 1)
    check(said == "Drum kit is a drum track: its notes are drums, not high or low notes, so it has no octave to change."
          and "octave" not in song.tracks[1], f"a drum track: {said!r}")
    audio = song.new_track("audio-bass")
    said = octave.step(song, 2, -1)
    check(said == "Recorded bass plays recorded sound, which has no notes to move an octave." and "octave" not in audio,
          f"a track of recorded sound: {said!r}")
    del song.tracks[2]

    # The song file.
    song.tracks[0]["octave"] = -2
    path = os.path.join(scratch, "Octaves" + song_mod.EXTENSION)
    song.name = "Octaves"
    song.save(path)
    with open(path) as f:
        data = json.load(f)
    check(data["tracks"][0].get("octave") == -2 and "octave" not in data["tracks"][1],
          "the octave is kept in the song file, only on the track that has one")
    again = Song.load(path)
    check(again.tracks[0].get("octave") == -2 and again.to_json() == song.to_json(), "  and comes back when it is opened")
    data["tracks"][0]["octave"] = 40
    data["tracks"][1]["octave"] = 1
    with open(path, "w") as f:
        json.dump(data, f)
    odd = Song.load(path)
    check(odd.tracks[0]["octave"] == 3 and "octave" not in odd.tracks[1],
          "  a wrong number is kept in bounds, and a drum track never has one")

    # What is played on a moved track is kept as the keys that were played,
    # and sounds as it did: the part is moved when it plays, as the live
    # notes were.
    song = Song()
    song.new_track("electric-piano")
    octave.step(song, 0, -1)
    played = [{"pitch": 60, "beat": 0.0, "length": 1.0, "velocity": 100}]
    i, said = parts.from_recording(song, 0, 0, played)
    part = song.tracks[0]["items"][0]["loop"]
    sent = song.engine_tracks("/drums", "")[0]
    check(i == 0 and part["notes"][0]["pitch"] == 60 and sent["clips"][0]["notes"][0]["pitch"] == 48
          and sent["transpose"] == -12,
          "a key played on a track an octave lower is kept as that key and plays an octave lower, as it was heard")
    edit = parts.Notes(song, 0, song.tracks[0]["items"][0])
    check(edit.line(edit.notes[0]).startswith("C 3, ") and note_words.note_name(48) == "C 3",
          f"  the Notes list names it as it sounds: {edit.line(edit.notes[0])!r}")
    # The track has no room at bar 1 any more: the next recording there
    # goes on a new track, which takes the octave, so it sounds the same.
    i, said = parts.from_recording(song, 0, 0, played)
    check(i == 1 and song.tracks[1].get("octave") == -1
          and song.engine_tracks("/drums", "")[1]["clips"][0]["notes"][0]["pitch"] == 48,
          f"  a recording that has to go on a new track takes the octave with it: {said!r}")
    # And should it ever land on a track that was there already, with
    # another octave, its notes are moved by the difference.
    other = song.new_track("electric-piano")
    part = parts.make("Part 9", "electric-piano", played, 4)
    octave.landed(song.tracks[0], other, False, part)
    other["items"].append({"start": 0.0, "loop": part})
    got = part["notes"][0]["pitch"]
    check(got == 48 and "octave" not in other and song.engine_tracks("/drums", "")[2]["clips"][0]["notes"][0]["pitch"] == 48,
          f"  on another track that is not moved, its notes are kept as they sounded ({got})")
    check(octave.keys_words(song.tracks[0]) == " This track is an octave lower, so the keys sound an octave lower than that."
          and octave.keys_words(other) == "", "the computer's keys say so when the track is moved")


def pitch_of(w, start, seconds=0.25):
    """The pitch of a steady note in a sound file (from read_signed), in
    hertz: the shortest time after which the sound repeats itself."""
    step = 4
    rate = w["rate"] / step
    a = int(start * w["rate"])
    x = w["x"][a:a + int(seconds * w["rate"])]
    x = [sum(x[i:i + step]) / step for i in range(0, len(x) - step, step)]
    mean = sum(x) / max(1, len(x))
    x = [v - mean for v in x]
    low, high = int(rate / 1500), int(rate / 40)
    if len(x) < 3 * high:
        return 0.0
    n = len(x) - high
    energy = sum(v * v for v in x[:n]) or 1e-12
    alike = [0.0] * (high + 1)
    for lag in range(low, high + 1):
        alike[lag] = sum(x[i] * x[i + lag] for i in range(n)) / energy
    best = max(alike)
    if best < 0.3:
        return 0.0
    for lag in range(low + 1, high):
        if alike[lag] >= 0.9 * best and alike[lag] >= alike[lag - 1] and alike[lag] >= alike[lag + 1]:
            # Between two samples: where a curve through the three is highest.
            y0, y1, y2 = alike[lag - 1], alike[lag], alike[lag + 1]
            shift = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) if (y0 - 2 * y1 + y2) else 0.0
            return rate / (lag + shift)
    return 0.0


def octave_engine_tests(engine, peak, loops, song_mod, drums, patches, scratch):
    """A track's octave with the real engine: the notes of the song, the
    notes played live, and what is recorded (the MIDI tests' engine)."""
    from sonastudio import octave, parts
    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=240, bpm=song.tempo, master_db=song.master_db(),
                           effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches))

    def render(name, end, tail=0.5):
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=end, tail=tail)
        return path if r.get("ok") and os.path.exists(path) else None

    # One long C 4 on an electric piano, as it comes, an octave lower, an octave higher.
    song = Song()
    song.tempo = 120
    song.new_track("electric-piano")
    parts.from_recording(song, 0, 0, [{"pitch": 60, "beat": 0.0, "length": 3.5, "velocity": 100}])
    heard = {}
    for name, steps in (("as it comes", 0), ("an octave lower", -1), ("an octave higher", 2)):
        for _ in range(abs(steps)):
            octave.step(song, 0, 1 if steps > 0 else -1)
        send(song)
        path = render("octave-" + name.replace(" ", "-"), song.end())
        heard[name] = pitch_of(read_signed(path), 0.4) if path else 0.0
    c4 = 261.63
    check(abs(heard["as it comes"] / c4 - 1) < 0.03 and abs(heard["an octave lower"] / c4 - 0.5) < 0.02
          and abs(heard["an octave higher"] / c4 - 2) < 0.08,
          f"a C 4 on a track sounds at {heard['as it comes']:.1f} Hz as it comes (261.6), "
          f"{heard['an octave lower']:.1f} an octave lower (130.8), {heard['an octave higher']:.1f} an octave higher (523.3)")

    # Notes played live are moved as well. The drum kit has a sound on some
    # notes only, so it tells which note arrived: 50 has none, 38 is the
    # snare. (The window gives a drum track no octave; the engine does not
    # mind which track is moved.)
    kit = loops.engine_sound("drums", drums, patches)

    def kit_track(transpose, clips=()):
        track = {"id": "k1", "sound": kit, "gain_db": 0.0, "audible": True, "clips": list(clips)}
        if transpose:
            track["transpose"] = transpose
        return [track]

    engine.call("song", bpm=120, master_db=-6.0, tracks=kit_track(0))
    engine.call("live", track="k1")
    time.sleep(0.5)
    engine.call("note", on=True, pitch=50, velocity=110)
    plain = peak(0.3)
    engine.call("note", on=False, pitch=50)
    engine.call("song", bpm=120, master_db=-6.0, tracks=kit_track(-12))
    engine.call("note", on=True, pitch=50, velocity=110)
    moved = peak(0.3)
    engine.call("note", on=False, pitch=50)
    time.sleep(0.4)
    engine.call("midi_test", message=[0x90, 50, 110])
    from_keys = peak(0.3)
    engine.call("midi_test", message=[0x80, 50, 0])
    check(plain < 0.001 and moved > 0.02 and from_keys > 0.02,
          f"live notes on a track that is an octave lower sound an octave lower: the same key is silent on the drum kit "
          f"as it comes ({plain:.4f}) and hits the snare when moved, from the computer's keys ({moved:.3f}) and from a "
          f"MIDI keyboard ({from_keys:.3f})")

    # What is recorded is the key that was played; played back through the
    # track's octave it is what was heard.
    engine.call("song", bpm=120, master_db=-6.0, tracks=[dict(kit_track(-12)[0], audible=False)])
    engine.call("live", track="k1")
    engine.call("click", on=True)
    engine.call("midi_test", play_on_clicks=50, count=12, ms=100)
    engine.call("record", **{"from": 4, "count_in": 4})
    time.sleep((4.5 + 8.6) * 0.5)
    r = engine.call("record_stop")
    engine.call("click", on=False)
    got = r.get("notes", [])
    check(len(got) == 8 and all(n["pitch"] == 50 for n in got),
          f"recording on a moved track keeps the keys that were played: {sorted({n['pitch'] for n in got})}, {len(got)} notes")
    clip = {"start": 0, "length": 16, "notes": [dict(n, length=0.25) for n in got]}
    engine.call("song", bpm=120, master_db=-6.0, tracks=kit_track(-12, [dict(clip, notes=octave.notes(clip["notes"], -12))]))
    path = render("octave-recorded", 16, tail=0)
    hits = onsets(read_wav(path)) if path else []
    engine.call("song", bpm=120, master_db=-6.0, tracks=kit_track(0, [clip]))
    path = render("octave-recorded-not-moved", 16, tail=0)
    silent = read_wav(path)["peak"] if path else 1.0
    expected = [(4 + n) * 0.5 for n in range(8)]
    check(len(hits) == 8 and all(abs(h - e) < 0.004 for h, e in zip(hits, expected)) and silent < 0.001,
          f"  and the part, moved as the track is, plays what was heard: the snare on the 8 beats "
          f"({[round(h, 3) for h in hits]}); not moved it would be silent ({silent:.4f})")

    # A key held while the track's octave changes is let go as the note it began as.
    song = Song()
    song.tempo = 120
    song.new_track("organ")
    send(song)
    engine.call("live", track=song.tracks[0]["id"])
    time.sleep(0.5)
    engine.call("midi_test", message=[0x90, 60, 100])
    time.sleep(0.3)
    held = peak(0.3)
    octave.step(song, 0, -1)
    send(song)
    engine.call("midi_test", message=[0x80, 60, 0])
    time.sleep(1.0)
    after = peak(0.4)
    check(held > 0.01 and after < held / 10,
          f"a key held while the octave is changed stops when it is let go ({held:.3f}, then {after:.4f})")
    send(Song())


# ----- the knobs and buttons of a MIDI controller -----

def controls_model_tests(loops, song_mod, scratch):
    """MIDI learn with no engine: what is said, what the song keeps, undo,
    the song file, the program's own buttons and their file."""
    from sonastudio import controls, sounds
    Song = song_mod.Song
    knob = {"kind": "cc", "channel": 1, "number": 74, "device": "Launchkey"}
    other = {"kind": "cc", "channel": 2, "number": 75, "device": "Launchkey"}
    pad = {"kind": "note", "channel": 10, "number": 36, "device": "Launchkey"}
    cw = controls.control_words
    check((cw(knob), cw(knob, capital=True, device=True), cw(other), cw(knob, button=True), cw(pad))
          == ("knob 74", "Knob 74 on Launchkey", "knob 75, channel 2", "button 74", "the key C 2, channel 10"),
          f"controls are named: {cw(knob, capital=True, device=True)!r}, {cw(other)!r}, {cw(pad)!r}")
    check(controls.read_source({"kind": "cc", "channel": 1, "number": 300}) is None
          and controls.read_source({"kind": "cc", "number": True}) is None
          and controls.read_source({"kind": "sysex", "number": 1}) is None
          and controls.read_source({"kind": "cc", "number": 7}) == {"kind": "cc", "channel": 1, "number": 7},
          "what is not a control is not taken for one")

    song = Song()
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)        # Electric piano, t1
    song.paste(loops.BY_ID["drums-basic"], 0, 1)            # Drum kit, t2
    song.name = "Knobs"
    plain = json.dumps(song.to_json(), sort_keys=True)
    cutoff = {"id": "p-cutoff", "name": "Filter Cutoff", "n": 3}
    volume = {"id": "p-volume", "name": "Volume", "n": 4}
    undos = len(song.undo_stack)
    said = controls.bind(song, ("track", 0), cutoff, knob)
    check(said == "Knob 74 on Launchkey now turns Filter Cutoff."
          and song.tracks[0].get("controls") == [dict(knob, param="p-cutoff", name="Filter Cutoff")]
          and len(song.undo_stack) == undos + 1, f"a knob is given a setting: {said!r}")
    check(controls.lines(song)[0][1] == "Knob 74: Electric piano, Filter Cutoff"
          and controls.suffix(song, ("track", 0), "p-cutoff") == ", knob 74"
          and controls.suffix(song, ("track", 0), "p-volume") == "",
          f"  the list of knobs has it: {controls.lines(song)[0][1]!r}")
    sent = controls.engine_bindings(song)
    check(sent == [{"id": "t1//p-cutoff", "kind": "cc", "channel": 1, "number": 74, "track": "t1", "param": "p-cutoff"}],
          f"  and the engine is told: {sent}")
    said = controls.bind(song, ("track", 0), volume, knob)
    check(said == "Knob 74 on Launchkey now turns Volume. It no longer turns Filter Cutoff of Electric piano."
          and [b["param"] for b in song.tracks[0]["controls"]] == ["p-volume"],
          f"the same knob for another setting leaves the first: {said!r}")
    said = controls.bind(song, ("track", 0), volume, other)
    check(said == "Knob 75, channel 2, on Launchkey now turns Volume." and len(song.tracks[0]["controls"]) == 1
          and song.tracks[0]["controls"][0]["number"] == 75, f"another knob for a setting takes the first one's place: {said!r}")
    said = song.undo()
    check(said == "Undid: give knob 75, channel 2 to Volume of Electric piano."
          and song.tracks[0]["controls"][0]["number"] == 74, f"  undo: {said!r}")

    # An effect's settings: of a track, and of the whole song.
    echo, _said = sounds.add_effect(song, 1, {"kind": "builtin", "type": "delay", "name": "Echo"})
    hall, _said = sounds.add_effect(song, None, {"kind": "builtin", "type": "reverb", "name": "Reverb"})
    controls.bind(song, ("effect", 1, echo), {"id": "mix", "name": "Mix proportion"}, other)
    said = controls.bind(song, ("effect", None, hall), {"id": "room", "name": "Room size"}, {"kind": "cc", "channel": 1, "number": 21})
    check(said == "Knob 21 now turns Room size."
          and [text for _key, text in controls.lines(song)] == [
              "Knob 74: Electric piano, Volume", "Knob 75, channel 2: Echo on Drum kit, Mix proportion",
              "Knob 21: Reverb on the whole song, Room size"],
          f"knobs for effects: {[text for _key, text in controls.lines(song)]}")
    sent = controls.engine_bindings(song)
    check(sent[1] == {"id": f"t2/{echo}/mix", "kind": "cc", "channel": 2, "number": 75, "track": "t2", "effect": echo, "param": "mix"}
          and sent[2] == {"id": f"/{hall}/room", "kind": "cc", "channel": 1, "number": 21, "effect": hall, "param": "room"},
          "  the engine is told which effect each belongs to")
    gone = [text for _key, text in controls.lines(song, missing={"t1//p-volume"})]
    check(gone[0] == "Knob 74: Electric piano, Volume, which is not there now" and "not there" not in gone[1],
          f"  a knob whose setting the engine did not find says so in the list: {gone[0]!r}")

    # The song file.
    path = os.path.join(scratch, "Knobs" + song_mod.EXTENSION)
    song.save(path)
    with open(path) as f:
        data = json.load(f)
    check(data["tracks"][0]["controls"][0]["param"] == "p-volume" and "controls" not in data["tracks"][1]
          and data["tracks"][1]["effects"][0]["controls"][0]["param"] == "mix"
          and data["effects"][0]["controls"][0]["name"] == "Room size",
          "knobs are kept in the song file, on the track or the effect they belong to")
    again = Song.load(path)
    check([text for _key, text in controls.lines(again)] == [text for _key, text in controls.lines(song)]
          and again.to_json() == song.to_json(), "  and come back when it is opened")
    data["tracks"][0]["controls"] += [{"kind": "cc", "number": 500, "param": "x"}, {"kind": "note", "number": 1, "param": "y"},
                                      {"kind": "cc", "number": 3}, "nonsense",
                                      {"kind": "cc", "channel": 1, "number": 74, "param": "twice"}]
    data["tracks"][1]["effects"][0]["controls"] = {"not": "a list"}
    with open(path, "w") as f:
        json.dump(data, f)
    odd = Song.load(path)
    check([b["param"] for b in odd.tracks[0]["controls"]] == ["p-volume"] and "controls" not in odd.tracks[1]["effects"][0],
          "  what is not a knob in the file is left out, and a knob is taken once")

    # Taking away; an effect that goes takes its knobs with it.
    where, binding = controls.find_source(song, other)
    said = controls.unbind(song, where, binding)
    check(said == "Knob 75, channel 2 no longer turns Mix proportion of Echo on Drum kit."
          and "controls" not in song.tracks[1]["effects"][0], f"a knob is taken away: {said!r}")
    said = song.undo()
    check(said == "Undid: take knob 75, channel 2 away from Mix proportion of Echo on Drum kit."
          and len(controls.every(song)) == 3, f"  undo: {said!r}")
    sounds.remove_effect(song, None, hall)
    check(len(controls.every(song)) == 2, "an effect that is removed takes its knob with it")
    song.undo()
    check(len(controls.every(song)) == 3 and controls.find_source(song, {"kind": "cc", "channel": 1, "number": 21}) is not None,
          "  and undo brings both back")
    for where, binding in list(controls.every(song)):
        controls.unbind(song, where, binding)
    sounds.remove_effect(song, 1, echo)
    sounds.remove_effect(song, None, hall)
    check(json.dumps(song.to_json(), sort_keys=True) == plain,
          "a song with no knobs is written as it was before there were any")

    # A knob's moves are kept with the song as the plugin's state: one
    # after another they are one thing to undo.
    undos = len(song.undo_stack)
    first = controls.keep_knob_state(song, ("track", 0), "x1:-1:AAAA")
    second = controls.keep_knob_state(song, ("track", 0), "x1:-1:BBBB")
    same = controls.keep_knob_state(song, ("track", 0), "x1:-1:BBBB")
    check(first and second and not same and song.tracks[0]["instrument"]["state"] == "x1:-1:BBBB"
          and len(song.undo_stack) == undos + 1, "a knob's moves are kept with the song, and are one thing to undo")
    song.step_volume(0, -1)
    controls.keep_knob_state(song, ("track", 0), "x1:-1:CCCC")
    check(len(song.undo_stack) == undos + 3, "  after something else was done, the next move is a new thing to undo")
    said = song.undo()
    check(said == "Undid: settings of Electric piano." and song.tracks[0]["instrument"]["state"] == "x1:-1:BBBB",
          f"  undo: {said!r}")

    # The program's own buttons: kept for the person, in a small file.
    path = os.path.join(scratch, "config", "sona-studio", "midi-controls.json")
    program = controls.Program(path)
    check(program.actions == {} and program.line("play_stop") == "Play and stop: not set",
          f"with no file, no button is set: {program.line('play_stop')!r}")
    button = {"kind": "cc", "channel": 1, "number": 41, "device": "Launchkey"}
    said = program.set("play_stop", button)
    check(said == "Button 41 on Launchkey now plays and stops the song."
          and program.line("play_stop") == "Play and stop: button 41 on Launchkey", f"a button is learned: {said!r}")
    said = program.set("record", pad)
    check(said == "The key C 2, channel 10, on Launchkey now starts and ends recording.", f"a pad for Record: {said!r}")
    said = program.set("click", button)
    check(said == "Button 41 on Launchkey now turns the click on and off. It is no longer the button for Play and stop."
          and "play_stop" not in program.actions, f"a button has one job: {said!r}")
    again = controls.Program(path)
    check(again.actions == program.actions and again.find(pad) == "record" and again.find(knob) is None,
          "the buttons are kept in a file in the settings folder, and read again")
    song = Song()
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)
    controls.bind(song, ("track", 0), cutoff, button)
    controls.bind(song, ("track", 0), volume, knob)
    sent = controls.engine_bindings(song, program)
    check([b["id"] for b in sent] == ["action:record", "action:click", "t1//p-volume"]
          and sent[0] == {"id": "action:record", "kind": "note", "channel": 10, "number": 36, "action": "record"},
          f"the engine is told the buttons first; a knob of the song that is one of them is left to the button: "
          f"{[b['id'] for b in sent]}")
    said = program.clear("click")
    check(said == "Button 41 no longer turns the click on and off." and controls.Program(path).actions == {"record": pad},
          f"a button is taken away: {said!r}")
    check(program.clear("start") == "No button is set for Go to the start.", "  one that was never set says so")
    with open(path, "w") as f:
        f.write("{not json")
    check(controls.Program(path).actions == {}, "a damaged file is no buttons, not an error")


def controls_engine_tests(engine, peak, wait_event, events, loops, song_mod, drums, patches, scratch):
    """MIDI learn with the real engine (the MIDI tests' engine, whose
    made-up keyboard is plugged in): a knob turns a setting and the sound
    changes, it is told once when it stops, it comes back from a saved
    song, and a knob with a job does not reach the instrument."""
    from sonastudio import controls, parts, sounds
    Song = song_mod.Song

    def send(song, program=None):
        r = engine.call("song", timeout=240, bpm=song.tempo, master_db=song.master_db(),
                        effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches))
        c = engine.call("controls", bindings=controls.engine_bindings(song, program))
        return r, c

    def render(song, name):
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=0.5)
        return level(read_signed(path), 0.1, 1.5) if r.get("ok") and os.path.exists(path) else -200.0

    def cc(number, value, channel=1):
        engine.call("midi_test", message=[0xB0 + channel - 1, number, value])

    def setting(target, param_id):
        return next((q for q in engine.call("params", **target).get("params", []) if q.get("id") == param_id), {})

    def told(name, seconds=1.0):
        """The news of that kind that came within the time."""
        time.sleep(seconds)
        got = [ev for ev in events if ev.get("event") == name]
        for ev in got:
            events.remove(ev)
        return got

    song = Song()
    song.tempo = 120
    song.new_track("electric-piano")
    tid = song.tracks[0]["id"]
    parts.from_recording(song, 0, 0, [{"pitch": 60 + p, "beat": 0.0, "length": 3.5, "velocity": 100} for p in (0, 4, 7)])
    send(song)
    listed = engine.call("params", track=tid).get("params", [])
    volume = next((q for q in listed if q["name"] == "Global Volume"), None)
    check(volume is not None and all(isinstance(q.get("id"), str) and q["id"] for q in listed)
          and len({q["id"] for q in listed}) == len(listed),
          f"every setting has an id of its own that a knob can be tied to ({len(listed)} settings)")
    if volume is None:
        return
    knob = {"kind": "cc", "channel": 1, "number": 74, "device": "Made-up keys"}

    # Learning: the next knob moved is told, and nothing else is done with it.
    events.clear()
    engine.call("learn", on=True, what="knob")
    engine.call("midi_test", message=[0x90, 60, 100])       # a key is not a knob
    engine.call("midi_test", message=[0x80, 60, 0])
    cc(0, 3)                                                # nor is bank select
    time.sleep(0.2)
    early = [ev for ev in events if ev.get("event") == "learned"]
    cc(74, 9)
    ev = wait_event("learned")
    check(not early and ev == {"event": "learned", "kind": "cc", "channel": 1, "number": 74, "value": 9, "device": "Made-up keys"},
          f"learning: a key and bank select are passed over, the first knob moved is told with the keyboard's name: {ev}")
    cc(74, 80)
    time.sleep(0.2)
    check(abs(setting({"track": tid}, volume["id"]).get("value", 0) - volume["value"]) < 1e-6
          and not [e for e in events if e.get("event") == "learned"],
          "  the knob that was learned does nothing more until it is given its job, and learning is over")
    engine.call("learn", on=True, what="button")
    engine.call("midi_test", message=[0x99, 36, 90])
    ev = wait_event("learned")
    engine.call("midi_test", message=[0x89, 36, 0])
    check(ev is not None and (ev.get("kind"), ev.get("channel"), ev.get("number")) == ("note", 10, 36),
          f"  for a button, a pad is learned too: {ev}")
    engine.call("learn", on=True)
    engine.call("learn", on=False)
    cc(20, 5)
    time.sleep(0.2)
    check(not [e for e in events if e.get("event") == "learned"], "  learning that was called off learns nothing")

    # The knob turns the setting: over its whole range, at once.
    said = controls.bind(song, ("track", 0), volume, knob)
    r, c = send(song)
    check(c.get("ok") and c.get("bound") == 1 and c.get("unresolved") == [], f"the engine takes the knob ({said!r}): {c}")
    events.clear()
    cc(74, 127)
    top = setting({"track": tid}, volume["id"])
    loud = render(song, "knob-up")
    cc(74, 64)
    half = setting({"track": tid}, volume["id"])
    quiet = render(song, "knob-half")
    cc(74, 0)
    bottom = setting({"track": tid}, volume["id"])
    check(abs(top.get("value", 0) - 1.0) < 1e-6 and abs(half.get("value", 0) - 64 / 127) < 1e-3 and bottom.get("value") == 0.0,
          f"the knob sets the setting over its whole range: {top.get('text')}, {half.get('text')}, {bottom.get('text')}")
    check(loud - quiet > 6, f"  and the sound changes: the song is {loud - quiet:.1f} dB quieter with the volume knob half way down")

    # Said once, when the knob has stopped.
    told("control")
    for value in range(10, 100, 6):
        cc(74, value)
        time.sleep(0.02)
    time.sleep(0.15)
    during = [ev for ev in events if ev.get("event") == "control"]
    after = told("control", 0.8)
    now = setting({"track": tid}, volume["id"])
    check(not during and len(after) == 1 and after[0].get("text") == now.get("text") and after[0].get("n") == volume["n"]
          and after[0].get("track") == tid and after[0].get("name") == "Global Volume",
          f"fifteen moves of the knob are told once, a moment after it stopped: {after}")

    # Kept with the song, and back from the song file.
    cc(74, 64)
    st = engine.call("plugin_state", track=tid)
    kept = controls.keep_knob_state(song, ("track", 0), st.get("state", ""))
    path = os.path.join(scratch, "Knob song" + song_mod.EXTENSION)
    song.name = "Knob song"
    song.save(path)
    send(Song())                # the track and its instrument are gone
    cc(74, 100)                 # (and nothing breaks when the knob has nothing to turn)
    again = Song.load(path)
    r, c = send(again)
    tid2 = again.tracks[0]["id"]
    back = setting({"track": tid2}, volume["id"])
    reopened = render(again, "knob-reopened")
    check(kept and c.get("bound") == 1 and c.get("unresolved") == [] and abs(back.get("value", 0) - 64 / 127) < 1e-3
          and abs(reopened - quiet) < 1.0,
          f"saved and opened again, the song sounds as the knob left it ({reopened - quiet:+.2f} dB) ...")
    cc(74, 127)
    turned = setting({"track": tid2}, volume["id"])
    check(abs(turned.get("value", 0) - 1.0) < 1e-6, f"  ... and the knob still turns the setting: {turned.get('text')}")
    told("control")

    # A knob with a job is not passed on to the instrument. The pedal is a
    # controller too (64): as it comes it holds a note; given a job, it
    # does that and the note ends with the key.
    organ = Song()
    organ.tempo = 120
    organ.new_track("organ")
    oid = organ.tracks[0]["id"]
    send(organ)
    engine.call("live", track=oid)
    time.sleep(0.5)

    def pedalled():
        engine.call("midi_test", message=[0x90, 60, 100])
        time.sleep(0.3)
        cc(64, 127)
        engine.call("midi_test", message=[0x80, 60, 0])
        time.sleep(0.8)
        held = peak(0.3)
        cc(64, 0)
        time.sleep(1.0)
        return held, peak(0.3)

    free, _up = pedalled()
    organ_volume = next(q for q in engine.call("params", track=oid).get("params", []) if q["name"] == "Global Volume")
    controls.bind(organ, ("track", 0), organ_volume, {"kind": "cc", "channel": 1, "number": 64})
    send(organ)
    bound, _up = pedalled()
    check(free > 0.01 and bound < free / 10,
          f"a controller with a job does not reach the instrument: the pedal holds a note as it comes ({free:.3f}); "
          f"given a setting to turn, it does not ({bound:.4f})")
    told("control")

    # A setting of an effect, one of Tracktion's own; and a knob whose setting is not there.
    echo, _said = sounds.add_effect(organ, 0, {"kind": "builtin", "type": "delay", "name": "Echo"})
    send(organ)
    fx = engine.call("params", track=oid, effect=echo).get("params", [])
    mix = next((q for q in fx if "ix" in q["name"]), None)
    if mix is not None:
        controls.bind(organ, ("effect", 0, echo), mix, {"kind": "cc", "channel": 3, "number": 12})
    organ.tracks[0].setdefault("controls", []).append({"kind": "cc", "channel": 1, "number": 99, "param": "no-such-setting",
                                                         "name": "Gone"})
    r, c = send(organ)
    cc(12, 127, channel=3)
    high = setting({"track": oid, "effect": echo}, mix["id"]) if mix else {}
    cc(12, 0, channel=3)
    low = setting({"track": oid, "effect": echo}, mix["id"]) if mix else {}
    cc(12, 127, channel=1)      # the same number on another channel is another knob
    other = setting({"track": oid, "effect": echo}, mix["id"]) if mix else {}
    check(mix is not None and high.get("value") == 1.0 and low.get("value") == 0.0 and other.get("value") == 0.0,
          f"a knob on channel 3 turns a setting of an effect ({high.get('text')}, {low.get('text')}); the same number on "
          f"channel 1 does not")
    check(c.get("bound") == 3 and c.get("unresolved") == [f"{oid}//no-such-setting"],
          f"a knob whose setting is not on this sound is named as such: {c.get('unresolved')}")
    cc(99, 50)
    told("control", 0.6)

    # Buttons for what the program does: the window is told, once for each press.
    program = controls.Program()
    program.set("play_stop", {"kind": "cc", "channel": 1, "number": 41})
    program.set("record", {"kind": "note", "channel": 10, "number": 37})
    r, c = send(organ, program)
    events.clear()
    cc(41, 127)
    cc(41, 0)
    time.sleep(0.4)
    cc(41, 127)
    cc(41, 0)
    engine.call("midi_test", message=[0x99, 37, 100])
    engine.call("midi_test", message=[0x89, 37, 0])
    acts = [ev.get("action") for ev in told("control_action", 0.4)]
    check(acts == ["play_stop", "play_stop", "record"],
          f"buttons: a press is told once (not its letting go), and a pad can be one: {acts}")
    quiet_pad = peak(0.3)
    check(quiet_pad < 0.001, f"  a pad with a job plays no note ({quiet_pad:.4f})")

    # A controller's own Play, Stop and Record buttons (MIDI Machine Control).
    for command in (0x02, 0x01, 0x06, 0x05):
        engine.call("midi_test", message=[0xF0, 0x7F, 0x7F, 0x06, command, 0xF7])
    acts = [ev.get("action") for ev in told("control_action", 0.4)]
    check(acts == ["play", "stop", "record", "start"], f"the standard Play, Stop, Record and Rewind messages are told: {acts}")
    check(not engine.call("state").get("playing"), "  (the engine leaves the doing to the window)")
    engine.call("controls", bindings=[])
    send(Song())


# ----- MIDI files -----

def midi_chunk(tag, body):
    return tag + struct.pack(">I", len(body)) + body


# A format 0 file written by hand, byte for byte: one track with two
# channels, running status, note-ons with no velocity for note-offs, and
# a time between events that takes two bytes.
MIDI_FORMAT_0 = midi_chunk(b"MThd", bytes.fromhex("0000 0001 0060")) + midi_chunk(b"MTrk", bytes.fromhex(
    "00 FF 03 05 54 75 6E 65 30"    # the name: Tune0
    "00 FF 51 03 07 A1 20"          # 500,000 microseconds a beat: 120 beats a minute
    "00 C0 05"                      # channel 1: program 5, Electric piano 2
    "00 90 3C 64"                   # C 4 down, at the start
    "60 3C 00"                      # a beat later (96 ticks): C 4 with no velocity, so up; no status byte
    "00 40 50"                      # E 4 down, still no status byte
    "30 80 40 00"                   # half a beat later: E 4 up, a real note-off
    "00 99 24 7F"                   # channel 10: the kick
    "0C 24 00"                      # up
    "81 00 23 60"                   # 128 ticks later (two bytes): note 35, the other bass drum
    "0C 23 00"
    "00 FF 2F 00"))

# A format 1 file by hand: a track of tempo, time and key; a flute with a
# name, a volume and the pedal; and a track with two channels in it.
MIDI_FORMAT_1 = midi_chunk(b"MThd", bytes.fromhex("0000 0006 0001 0003 01E0")[4:]) + midi_chunk(b"MTrk", bytes.fromhex(
    "00 FF 03 05 57 61 6C 74 7A"    # Waltz
    "00 FF 58 04 03 02 18 08"       # 3/4 time
    "00 FF 59 02 FE 00"             # two flats, major: B flat major
    "00 FF 51 03 0A 2C 2B"          # 90 beats a minute
    "8F 00 FF 51 03 09 27 C0"       # at beat 4: 100 beats a minute
    "00 FF 2F 00")) + midi_chunk(b"MTrk", bytes.fromhex(
    "00 FF 03 05 46 6C 75 74 65"    # Flute
    "00 C1 49"                      # channel 2: program 73, Flute
    "00 B1 07 40"                   # its volume: 64
    "00 91 48 5A"                   # C 5 for a beat
    "83 60 81 48 40"
    "83 60 B1 40 7F"                # at beat 2 the pedal goes down
    "00 91 4C 5A"                   # E 5, let go after half a beat ...
    "81 70 81 4C 00"
    "85 50 B1 40 00"                # ... but held by the pedal until beat 4
    "00 FF 2F 00")) + midi_chunk(b"MTrk", bytes.fromhex(
    "00 93 30 64"                   # channel 4: C 3 for two beats (no program: a piano)
    "00 92 43 64"                   # channel 3: G 4 for a beat
    "83 60 82 43 00"
    "83 60 83 30 00"
    "00 C2 28"                      # channel 3's program comes late: 40, Violin
    "00 FF 2F 00"))


def midifile_model_tests(loops, song_mod, scratch):
    """Reading MIDI files written by hand, putting one into a song, and a
    song written as a MIDI file and read back."""
    from sonastudio import midifile, octave, parts, sounds
    Song = song_mod.Song

    def near(a, b, by=1 / 480 + 0.0002):
        return abs(a - b) <= by

    def brief(notes):
        return [(n["pitch"], round(n["beat"], 3), round(n["length"], 3), n["velocity"]) for n in notes]

    # ----- reading -----
    m = midifile.parse(MIDI_FORMAT_0)
    keys, kit = (m["parts"] + [None, None])[:2]
    check(m["format"] == 0 and m["name"] == "Tune0" and m["tempo"] == 120.0 and m["tempo_changes"] == 0
          and m["signatures"] == [(4, 4)] and m["key"] is None and len(m["parts"]) == 2 and m["notes"] == 4,
          f"a format 0 file written by hand is read: {m['name']!r}, {m['tempo']} beats a minute, {len(m['parts'])} channels")
    check(keys and keys["channel"] == 1 and keys["program"] == 5 and not keys["drums"] and keys["name"] == ""
          and brief(keys["notes"]) == [(60, 0.0, 1.0, 100), (64, 1.0, 0.5, 80)],
          f"  channel 1: running status and a note-on with no velocity are understood: {brief(keys['notes']) if keys else None}")
    check(kit and kit["channel"] == 10 and kit["drums"] and brief(kit["notes"]) == [(36, 1.5, 0.125, 127), (35, 2.958, 0.125, 96)],
          f"  channel 10 is drums, and a time of two bytes is read: {brief(kit['notes']) if kit else None}")
    m = midifile.parse(MIDI_FORMAT_1)
    names = [(p["name"], p["channel"], p["program"], p["volume"]) for p in m["parts"]]
    check(m["format"] == 1 and m["name"] == "Waltz" and abs(m["tempo"] - 90) < 0.01 and m["tempo_changes"] == 1
          and m["signatures"] == [(3, 4)] and m["key"] == (10, "major"),
          f"a format 1 file: {m['name']!r}, {m['tempo']:.2f} beats a minute and one change, {m['signatures']}, key {m['key']}")
    check(names == [("Flute", 2, 73, 64), ("", 4, None, None), ("", 3, 40, None)],
          f"  its tracks, and the two channels of one track apart: {names}")
    check(brief(m["parts"][0]["notes"]) == [(72, 0.0, 1.0, 90), (76, 2.0, 2.0, 90)],
          f"  a note held by the pedal lasts until the pedal comes up: {brief(m['parts'][0]['notes'])}")
    for what, data in (("a text file", b"This is not music."), ("half a file", MIDI_FORMAT_1[:20]),
                       ("a header with no tracks", MIDI_FORMAT_0[:14]),
                       ("a track that ends in the middle of a number", MIDI_FORMAT_0[:14] + midi_chunk(b"MTrk", b"\x81"))):
        try:
            midifile.parse(data)
            check(False, f"{what} is refused")
        except midifile.NotMidi as e:
            check(str(e).endswith("."), f"{what} is refused: {e}")
    cut = midifile.parse(MIDI_FORMAT_0[:-6])        # the end of the track is missing
    check(len(cut["parts"]) == 2, "a file that stops early gives the notes it has")
    path = os.path.join(scratch, "tune.mid")
    with open(path, "wb") as f:
        f.write(MIDI_FORMAT_0)
    check(midifile.load(path)["notes"] == 4, "a file is read from the disc")
    try:
        midifile.load(os.path.join(scratch, "no-such.mid"))
        check(False, "a file that is not there is refused")
    except midifile.NotMidi as e:
        check("could not be read" in str(e), f"a file that is not there: {e}")

    # ----- into a song -----
    song = Song()
    i, said = midifile.into_song(song, midifile.parse(MIDI_FORMAT_0), 0, "tune.mid", gm=True, take_tempo=True, take_key=True)
    check(i == 0 and said == "Imported tune.mid: 2 tracks, 4 notes, bar 1. The tempo is the file's, 120 beats a minute.",
          f"into an empty song: {said!r}")
    t0, t1 = song.tracks
    check(song.tempo == 120 and t0["name"] == "Electric piano 2" and t0["sound"] == "electric-piano"
          and t0["instrument"]["plugin"] == sounds.GM_SYNTH and t0["instrument"]["midi_program"] == 5
          and t1["name"] == "Drum kit" and t1["sound"] == "drums" and not t1.get("instrument"),
          f"  the piano is the General MIDI Synth's, channel 10 is Sona Studio's drum kit: {[t['name'] for t in song.tracks]}")
    check([n["pitch"] for n in t1["items"][0]["loop"]["notes"]] == [36, 36] and parts.is_part(t0["items"][0]["loop"])
          and t0["items"][0]["loop"]["name"] == "tune" and t0["items"][0]["start"] == 0,
          "  each is a part, and a drum the kit has not is the nearest it has")
    check(song.undo() == "Undid: import tune.mid." and song.tracks == [] and song.tempo == 110, "  one Control+Z takes it all back")
    song.redo()
    # A second file, at bar 5 of a song that has notes: the song's tempo stays.
    i, said = midifile.into_song(song, midifile.parse(MIDI_FORMAT_1), 17, "Waltz.mid", gm=True)
    check(i == 2 and said == ("Imported Waltz.mid: 3 tracks, 4 notes, bar 5. The file changes its tempo 1 time; Sona Studio "
                              "plays all of it at one tempo, the file's first. The file is in 3/4 time; Sona Studio counts "
                              "bars in fours, so its bars are not the file's."), f"into a song with notes, at bar 5: {said!r}")
    names = [(t["name"], t["volume"], t["items"][0]["start"]) for t in song.tracks[2:]]
    check(song.tempo == 120 and song.root == 0 and names == [("Flute", 0, 16.0), ("Acoustic grand piano", 0, 16.0), ("Violin", 0, 16.0)],
          f"  names from the file, else the instrument's; the song keeps its tempo and key: {names}")
    i, said = midifile.into_song(song, midifile.parse(MIDI_FORMAT_1), 0, "Waltz.mid", gm=False)
    names = [(t["name"], t["sound"], bool(t.get("instrument"))) for t in song.tracks[5:]]
    check(names == [("Flute 2", "lead", False), ("Electric piano", "electric-piano", False), ("Warm pad", "warm-pad", False)]
          and said.endswith("The General MIDI Synth is not on this computer, so the nearest of Sona Studio's own sounds play it."),
          f"without the General MIDI Synth, the nearest of Sona Studio's own sounds: {names}")
    empty = Song()
    i, said = midifile.into_song(empty, {"parts": []}, 0, "silence.mid")
    check(i is None and said == "silence.mid has no notes, so nothing was imported." and not empty.undo_stack,
          f"a file with no notes: {said!r}")
    fast = dict(midifile.parse(MIDI_FORMAT_0), tempo=300.0)
    i, said = midifile.into_song(empty, fast, 0, "fast.mid", take_tempo=True)
    check(empty.tempo == 240 and "The file's tempo, 300, is faster than Sona Studio goes: it plays at 240." in said,
          f"a tempo Sona Studio does not go to: {said!r}")
    long_one = {"parts": [{"name": "", "channel": 1, "program": 0, "drums": False, "volume": 100,
                           "notes": [{"pitch": 60, "beat": float(b), "length": 1.0, "velocity": 90} for b in (0, 3994, 4100)]},
                          {"name": "", "channel": 2, "program": 0, "drums": False, "volume": 50,
                           "notes": [{"pitch": 60, "beat": 8.5, "length": 1.0, "velocity": 90}]}],
                "tempo": 100.0, "tempo_changes": 0, "signatures": [(4, 4)], "key": None}
    late = Song()
    i, said = midifile.into_song(late, long_one, 0, "long.mid")
    check(said == "Imported long.mid: 2 tracks, 3 notes, bars 1 to 999. It goes on past bar 999, the end, and was cut off there."
          and late.tracks[1]["items"][0]["start"] == 8.0 and late.tracks[1]["items"][0]["loop"]["bars"] == 1
          and late.tracks[1]["volume"] == -12 and late.tracks[0]["volume"] == 0,
          f"a part begins with the bar of its first note; the file's volumes set the tracks apart; too long is cut: {said!r}")

    # ----- a song as a MIDI file, and back -----
    song = Song()
    song.name = "Round trip"
    song.tempo = 96
    song.set_key(2, "minor")
    song.paste(loops.BY_ID["keys-pop-chords"], 0, 0)                    # in D minor
    song.paste(loops.BY_ID["bass-pop-fifth"], 0, 1, times=2)
    song.paste(loops.BY_ID["drums-funk"], 4, 2)
    song.new_track("lead")
    played = [{"pitch": 67, "beat": 0.3333, "length": 0.6667, "velocity": 77}, {"pitch": 72, "beat": 1.0, "length": 2.51, "velocity": 101},
              {"pitch": 74, "beat": 5.125, "length": 0.05, "velocity": 1}]
    parts.from_recording(song, 3, 8, played)
    octave.step(song, 1, -1)                                            # the bass an octave lower
    sounds.set_instrument(song, 3, {"kind": "plugin", "plugin": sounds.GM_SYNTH, "plugin_name": "General MIDI Synth",
                                    "name": "Trumpet", "midi_program": 56, "gain_db": 6.0})
    song.step_volume(1, -6)
    audio = song.new_track("audio-drums")
    audio["items"].append({"start": 0.0, "loop": {"kind": "audio", "name": "Break", "file": "x.flac", "beats": 8,
                                                  "sound": "audio-drums", "bpm": 96}})
    song.paste(loops.BY_ID["synth-pop-pad"], 0, 5)
    song.toggle(5, "mute")
    data, info = midifile.from_song(song)
    check(data is not None and data[:4] == b"MThd" and info == {"tracks": 4, "notes": info["notes"], "audio": 1,
                                                                "muted": ["Warm pad"], "shared": False},
          f"a song is written as a MIDI file: {info}")
    said = midifile.export_words("Round trip.mid", info)
    check(said == "Exported Round trip.mid: 4 tracks. 1 track of recorded sound was left out: a MIDI file holds notes only. "
                  "Left out because it is not heard now: Warm pad.", f"  what is said: {said!r}")
    m = midifile.parse(data)
    got = [(p["name"], p["channel"], p["program"], p["drums"]) for p in m["parts"]]
    check(m["format"] == 1 and m["name"] == "Round trip" and abs(m["tempo"] - 96) < 0.001 and m["key"] == (2, "minor")
          and got == [("Electric piano", 1, 4, False), ("Electric bass", 2, 33, False), ("Drum kit", 10, None, True),
                      ("Trumpet", 3, 56, False)],
          f"  read back: the name, 96 beats a minute, D minor, a program for each track, drums on channel 10: {got}")
    back = Song()
    i, said = midifile.into_song(back, m, 0, "Round trip.mid", gm=True, take_tempo=True, take_key=True)
    same = True
    worst = 0.0
    for was, now in zip([song.tracks[i] for i in (0, 1, 2, 3)], back.tracks):
        a, b = midifile.track_notes(song, was), midifile.track_notes(back, now)
        same = same and len(a) == len(b)
        for x, y in zip(a, b):
            same = same and x[2:] == y[2:] and near(x[0], y[0]) and near(max(x[1], 0.05), max(y[1], 0.05))
            worst = max(worst, abs(x[0] - y[0]))
    total = sum(len(midifile.track_notes(song, t)) for t in song.tracks[:4])
    check(same and len(back.tracks) == 4 and info["notes"] == total == m["notes"],
          f"  export and import again: the same {total} notes, each within {worst * 60000 / 96:.2f} ms of where it was")
    bass = midifile.track_notes(song, song.tracks[1])
    check(min(n[2] for n in bass) < 36 and back.tracks[1]["volume"] == -6 and back.tracks[0]["volume"] == 0
          and back.tempo == 96 and (back.root, back.mode) == (2, "minor")
          and back.tracks[3]["instrument"]["midi_program"] == 56 and "octave" not in back.tracks[1],
          "  the bass is written an octave lower, as it sounds; volumes, tempo, key and the trumpet come back")
    check(midifile.from_song(Song())[0] is None
          and midifile.nothing_words(midifile.from_song(Song())[1]) == "The song has no notes, so there is nothing to export as a MIDI file.",
          "a song with no notes is not written")
    many = Song()
    for n in range(17):
        many.new_track("organ")
        parts.from_recording(many, n, 0, [{"pitch": 60, "beat": 0.0, "length": 1.0, "velocity": 90}])
    data, info = midifile.from_song(many)
    channels = sorted({p["channel"] for p in midifile.parse(data)["parts"]})
    check(info["tracks"] == 17 and info["shared"] and channels == [c for c in range(1, 17) if c != 10]
          and "more tracks of notes than a MIDI file has channels" in midifile.export_words("Many.mid", info),
          f"more tracks than channels: they share, and it is said (channels {channels})")


def midifile_engine_tests(engine, loops, song_mod, drums, patches, scratch):
    """MIDI files with the real engine: a file written by hand is heard
    with the right notes at the right moments, and a song written as a
    MIDI file and read back sounds as it did."""
    from sonastudio import midifile, sounds
    Song = song_mod.Song

    def send(song):
        return engine.call("song", timeout=300, bpm=song.tempo, master_db=song.master_db(),
                           effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches))

    def render_solo(song, index, name, end=None):
        for i in range(len(song.tracks)):
            song.tracks[i]["solo"] = i == index
        send(song)
        path = os.path.join(scratch, name + ".wav")
        r = engine.call("render", timeout=300, path=path, start=0, end=end or song.end(), tail=0.5)
        for track in song.tracks:
            track["solo"] = False
        return path if r.get("ok") and os.path.exists(path) else None

    gm = sounds.has_plugin(engine.call("plugins").get("instruments", []), sounds.GM_SYNTH)
    if not gm:
        print("     (no --plugins: the General MIDI Synth is not there, so Sona Studio's own sounds play the file)")
    path = os.path.join(scratch, "by-hand.mid")
    with open(path, "wb") as f:
        f.write(MIDI_FORMAT_0)
    song = Song()
    i, said = midifile.into_song(song, midifile.load(path), 0, "by-hand.mid", gm=gm, take_tempo=True, take_key=True)
    r = send(song)
    check(i == 0 and r.get("ok") and not r.get("problems") and song.tempo == 120,
          f"a MIDI file written by hand goes to the engine: {said!r} {r.get('problems', '')}")
    keys = render_solo(song, 0, "midi-keys", end=4)
    kit = render_solo(song, 1, "midi-kit", end=4)
    if keys and kit:
        w = read_signed(keys)
        first, second = pitch_of(w, 0.12, 0.3), pitch_of(w, 0.62, 0.3)
        start = first_sound(read_wav(keys), 0.01)
        check(abs(first / 261.63 - 1) < 0.03 and abs(second / 329.63 - 1) < 0.03 and start is not None and start < 0.03,
              f"  its piano plays C 4 at the start ({first:.1f} Hz) and E 4 on the second beat ({second:.1f} Hz)")
        hits = onsets(read_wav(kit), gap=0.4)
        check(len(hits) == 2 and abs(hits[0] - 0.75) < 0.004 and abs(hits[1] - 284 / 96 * 0.5) < 0.004,
              f"  its two bass drums are heard at {[round(h, 3) for h in hits]} s (0.75 and 1.479): the one the drum kit "
              f"has not is played by the one it has")
    else:
        check(False, "  the imported song is rendered")
    if gm and keys:
        plain = Song()
        midifile.into_song(plain, midifile.load(path), 0, "by-hand.mid", gm=False, take_tempo=True)
        own = render_solo(plain, 0, "midi-keys-own", end=4)
        different, why = other_sound(read_signed(keys), read_signed(own)) if own else (False, "no sound file")
        loud, soft = level(read_signed(keys), 0.0, 1.0), level(read_signed(own), 0.0, 1.0) if own else -200
        check(different and abs(loud - soft) < 9,
              f"  the General MIDI Synth's electric piano is another sound than Sona Studio's own ({why}), "
              f"and about as loud ({loud - soft:+.1f} dB)")

    # A song of Sona Studio's own loops, written as a MIDI file and read
    # back: the same sounds play it, so it must sound the same.
    song = Song()
    song.name = "As MIDI"
    song.tempo = 104
    song.set_key(7, "major")
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
    song.paste(loops.BY_ID["bass-home-walk"], 0, 1)
    data, info = midifile.from_song(song)
    path = os.path.join(scratch, "As MIDI.mid")
    with open(path, "wb") as f:
        f.write(data or b"")
    back = Song()
    i, said = midifile.into_song(back, midifile.load(path), 0, "As MIDI.mid", gm=False, take_tempo=True, take_key=True)
    check(info["tracks"] == 2 and [t["sound"] for t in back.tracks] == ["drums", "electric-bass"] and back.tempo == 104
          and (back.root, back.mode) == (7, "major"), f"a song written as a MIDI file and read back: {said!r}")
    results = []
    for index, name in ((0, "drums"), (1, "bass")):
        a = render_solo(song, index, f"asmidi-{name}-before")
        b = render_solo(back, index, f"asmidi-{name}-after")
        if not (a and b):
            results.append(None)
            continue
        wa, wb = read_wav(a), read_wav(b)
        ha, hb = onsets(wa, gap=0.1), onsets(wb, gap=0.1)
        apart = max((abs(x - y) for x, y in zip(ha, hb)), default=9.0) if len(ha) == len(hb) else 9.0
        results.append((len(ha), apart * 1000, abs(level(read_signed(a)) - level(read_signed(b)))))
    check(all(r is not None and r[0] >= 4 and r[1] < 2.0 and r[2] < 1.0 for r in results),
          f"  it sounds the same: the drums' {results[0][0] if results[0] else 0} beginnings of sound within "
          f"{results[0][1] if results[0] else 0:.2f} ms and {results[0][2] if results[0] else 0:.2f} dB, the bass's "
          f"{results[1][0] if results[1] else 0} within {results[1][1] if results[1] else 0:.2f} ms and "
          f"{results[1][2] if results[1] else 0:.2f} dB")
    send(Song())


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
    check(i == 0 and said == "Pasted Pop organ, offbeat stabs on Acoustic grand piano, played by this track's sound, "
                             "bars 5 to 8.",
          f"  a loop of another sound, pasted on it, is played by it: {said!r}")
    song.undo()
    i, said = song.paste(loops.BY_ID["drums-basic"], 16, 0)
    check(i == 1, "  but drums still go to the drum track")
    song.undo()
    said = song.undo()
    check(said == "Undid: sound of Electric piano to Acoustic grand piano." and song.tracks[0]["name"] == "Electric piano"
          and song.tracks[0]["instrument"] is None, f"  undo: {said!r}")
    i, said = song.paste(loops.BY_ID["keys-pop-organ"], 16, 0)
    check(i == 0 and "on Electric piano, played by this track's sound" in said,
          f"  a track with its own sound takes any loop of notes too, and plays it: {said!r}")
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


# ----- pan, pasting on the track you are on, bars and sections -----

def pan_gains(place):
    """How loud left and right are for a place from -1 to 1, as
    engine/pan.h works it out: together they stay as loud."""
    if abs(place) < 0.0005:
        return 1.0, 1.0
    if place <= -0.9995:
        return math.sqrt(2), 0.0
    if place >= 0.9995:
        return 0.0, math.sqrt(2)
    angle = (place + 1) * math.pi / 4
    return math.sqrt(2) * math.cos(angle), math.sqrt(2) * math.sin(angle)


def arrange_model_tests(loops, song_mod, scratch):
    """Pan (pan.py), pasting a different loop on the same track (song.py),
    bars and sections (bars.py): what is said, undo, the song file."""
    from sonastudio import pan
    Song = song_mod.Song
    beat = loops.BY_ID["drums-basic"]
    bass = loops.BY_ID["bass-pop-fifth"]

    # ----- pan -----
    check([pan.words(p) for p in (0, -30, -60, -100, 30, 60, 100, 45, -5)]
          == ["centre", "a little left", "left", "hard left", "a little right", "right", "hard right",
              "45 percent right", "5 percent left"], "a track's place is said in words, or as a number between them")
    song = Song()
    song.paste(beat, 0, 0)
    song.paste(bass, 0, 0, new_track=True)
    plain = song.to_json()
    sent = song.engine_tracks("/drums", "")
    check(all("pan" not in t for t in sent) and all("pan" not in t for t in plain["tracks"]),
          "a track in the centre: nothing about pan is sent to the engine or written in the song")
    undos = len(song.undo_stack)
    said = [pan.step(song, 0, -1) for _ in range(3)]
    check(said == ["Drum kit: a little left.", "Drum kit: left.", "Drum kit: hard left."],
          f"a track to the left, three presses: {said}")
    check(pan.of(song.tracks[0]) == -100 and song.engine_tracks("/drums", "")[0]["pan"] == -1.0
          and "pan" not in song.engine_tracks("/drums", "")[1], "  the engine gets -1 for it, nothing for the other track")
    check(song.row_words(song.tracks[0]) == "Drum kit, hard left" and song.row_words(song.tracks[1]) == "Electric bass",
          f"  its line in Song says so: {song.row_words(song.tracks[0])!r}")
    check("left" not in song.what_is_at(0), "  what is at the playhead stays short")
    said = pan.step(song, 0, -1)
    check(said == "Drum kit is hard left already: it goes no further.", f"  no further: {said!r}")
    check(len(song.undo_stack) == undos + 1, "  three presses are one thing to undo")
    said = song.undo()
    check(said == "Undid: pan of Drum kit, centre to hard left." and pan.of(song.tracks[0]) == 0
          and "pan" not in song.tracks[0], f"  undo: {said!r}")
    said = song.redo()
    check(said == "Redid: pan of Drum kit, centre to hard left." and pan.of(song.tracks[0]) == -100, f"  redo: {said!r}")
    said = pan.centre(song, 0)
    check(said == "Drum kit: centre." and "pan" not in song.tracks[0] and len(song.undo_stack) == undos + 2,
          f"back to the centre, a new thing to undo after a redo: {said!r}")
    check(pan.centre(song, 0) == "Drum kit is in the centre already.", "  and it says so when it is there")
    before = len(song.undo_stack)
    pan.step(song, 1, 1)
    pan.step(song, 1, 1)
    said = pan.step(song, 1, 1, fine=True)
    check(said == "Electric bass: 65 percent right." and pan.of(song.tracks[1]) == 65, f"a finer step is said as a number: {said!r}")
    said = [pan.step(song, 1, -1, fine=True) for _ in range(2)]
    check(said == ["Electric bass: right.", "Electric bass: 55 percent right."], f"  and passes the places with names: {said}")
    said = pan.step(song, 1, -1)
    check(said == "Electric bass: a little right.", f"  a big step from between two places goes to the next one: {said!r}")
    check(len(song.undo_stack) == before + 1
          and song.undo() == "Undid: pan of Electric bass, centre to a little right.",
          "  big and fine steps on one track, one after another, are one thing to undo")
    pan.step(song, 1, 1)
    pan.step(song, 0, 1)
    check(song.undo() == "Undid: pan of Drum kit, centre to a little right.", "  another track is another thing to undo")
    before = len(song.undo_stack)
    song.step_volume(1, -1)
    pan.step(song, 1, 1)
    check(len(song.undo_stack) == before + 2 and song.undo() == "Undid: pan of Electric bass, a little right to right.",
          "  a change of volume in between: the pan after it is undone on its own")
    song.undo()
    before = len(song.undo_stack)
    pan.step(song, 0, -1)
    pan.step(song, 0, 1)
    check(len(song.undo_stack) == before and "pan" not in song.tracks[0], "  left and straight back leaves nothing to undo")
    said = pan.set_to(song, 0, -45)
    check(said == "Drum kit: 45 percent left.", f"a place given as a number: {said!r}")
    path = os.path.join(scratch, "Panned" + song_mod.EXTENSION)
    song.name = "Panned"
    song.save(path)
    again = Song.load(path)
    check([pan.of(t) for t in again.tracks] == [-45, 30] and again.to_json() == song.to_json(),
          "pan is kept in the song file")
    with open(path) as f:
        data = json.load(f)
    check(data["tracks"][0]["pan"] == -45 and data["tracks"][1]["pan"] == 30, "  as whole numbers, -100 to 100")
    data["tracks"][0]["pan"] = 5000
    data["tracks"][1]["pan"] = "left"
    with open(path, "w") as f:
        json.dump(data, f)
    odd = Song.load(path)
    check([pan.of(t) for t in odd.tracks] == [100, 0], "  a wrong number is kept in bounds, and nonsense is the centre")
    pan.centre(song, 0)
    pan.centre(song, 1)
    song.name = plain["name"]
    check(song.to_json() == plain, "  back in the centre, the song is written exactly as before there was pan")
    check(sounds_of(song_mod).BUILTIN_NAMES.get("autopan", "").startswith("Auto pan"),
          "Auto pan is among the effects that are always there")
    paste_model_tests(loops, song_mod)
    bars_model_tests(loops, song_mod, scratch)


def recorded(name, sound, beats, bpm=120, **more):
    """A recorded loop as the loop library has them (no sound file: the
    model does not need one)."""
    loop = {"kind": "audio", "source": "library", "id": "fsl-" + name, "name": name, "file": name + ".flac",
            "sound": sound, "category": "Other", "seconds": beats * 60 / (bpm or 120), "bpm": bpm, "file_bpm": bpm,
            "beats": beats, "stretch": True, "key": None, "key_sure": False, "gain_db": 0.0}
    loop.update(more)
    return loop


def paste_model_tests(loops, song_mod):
    """Control+V on the track you are on: every loop the track can play
    goes there; what it can't play goes elsewhere, and why is said."""
    from sonastudio import parts
    Song = song_mod.Song
    beat = loops.BY_ID["drums-basic"]
    funk = loops.BY_ID["drums-funk"]
    bass = loops.BY_ID["bass-pop-fifth"]
    chords = loops.BY_ID["keys-pop-chords"]
    organ = loops.BY_ID["keys-pop-organ"]
    rec_drums = recorded("Funky Drums", "audio-drums", 8)
    rec_bass = recorded("Deep Bass", "audio-bass", 4)
    song = Song()
    i, said = song.paste(chords, 0, 0)
    check(i == 0 and said == "Pasted Pop chords, electric piano on Electric piano, a new track, bars 1 to 4.",
          f"the first loop makes its track: {said!r}")
    i, said = song.paste(bass, 0, 0)
    check(i == 0 and said == "Pasted Pop bass, root and fifth on Electric piano, after Pop chords, electric piano, "
                             "played by this track's sound, bars 5 to 8.",
          f"a bass loop pasted on the piano track goes on that track, after what is there: {said!r}")
    sent = song.engine_tracks("/drums", "")
    check(len(sent) == 1 and len(sent[0]["clips"]) == 2 and max(n["pitch"] for n in sent[0]["clips"][1]["notes"]) < 60
          and song.tracks[0]["items"][1]["loop"]["sound"] == "electric-bass",
          "  it keeps its own notes, down where a bass plays; the track's sound plays them")
    i, said = song.paste(organ, 32, 0)
    check(i == 0 and said == "Pasted Pop organ, offbeat stabs on Electric piano, played by this track's sound, "
                             "bars 9 to 12.", f"pasted at the end of what is there, it carries the track on: {said!r}")
    i, said = song.paste(chords, 20, 0)
    check(i == 0 and said == "Pasted Pop chords, electric piano on Electric piano, after Pop organ, offbeat stabs, "
                             "bars 13 to 16.", f"  a loop of the track's own sound needs no such words: {said!r}")
    i, said = song.paste(beat, 0, 0)
    check(i == 1 and said == "Pasted Basic beat on Drum kit, a new track, bar 1. A drum loop can't go on Electric piano: "
                             "it has no drums.", f"a drum loop on the piano track: why not, and where it went: {said!r}")
    i, said = song.paste(beat, 4, 0, times=3)
    check(i == 1 and said == "Pasted Basic beat 3 times on Drum kit, bars 2 to 4. A drum loop can't go on Electric piano: "
                             "it has no drums.", f"  again, a number of times: the drum track that is there takes it: {said!r}")
    i, said = song.paste(funk, 0, 1)
    check(i == 1 and said == "Pasted Funk on Drum kit, after Basic beat, bars 5 to 6.",
          f"another drum loop on the drum track goes on that track: {said!r}")
    i, said = song.paste(bass, 0, 1)
    check(i == 2 and said == "Pasted Pop bass, root and fifth on Electric bass, a new track, bars 1 to 4. "
                             "A loop of notes can't go on Drum kit: it only has drums.", f"a loop of notes on the drum track: {said!r}")
    i, said = song.paste(rec_drums, 0, 0)
    check(i == 3 and said == "Pasted Funky Drums on Recorded drums, a new track, bars 1 to 2. A recorded loop can't go on "
                             "Electric piano: it plays notes, not recorded sound.", f"a recorded loop on the piano track: {said!r}")
    i, said = song.paste(rec_drums, 0, 1)
    check(i == 4 and said == "Pasted Funky Drums on Recorded drums 2, a new track, bars 1 to 2. A recorded loop can't go "
                             "on Drum kit: it plays drums, not recorded sound.", f"  and on the drum track: {said!r}")
    song.undo()
    i, said = song.paste(rec_bass, 0, 3)
    check(i == 3 and said == "Pasted Deep Bass on Recorded drums, after Funky Drums, bar 3.",
          f"any recorded loop goes on any track of recorded loops: {said!r}")
    i, said = song.paste(chords, 0, 3)
    check(i == 4 and said == "Pasted Pop chords, electric piano on Electric piano 2, a new track, bars 1 to 4. A loop of "
                             "notes can't go on Recorded drums: it plays recorded sound, and has no instrument.",
          f"a loop of notes on a track of recorded loops (the piano track is taken there): {said!r}")
    i, said = song.paste(beat, 8, 3)
    check(said.endswith("A drum loop can't go on Recorded drums: it plays recorded sound, and has no drums."),
          f"  and a drum loop: {said!r}")
    before = len(song.tracks)
    i, said = song.paste(bass, 0, 0, new_track=True)
    check(i == before and said == "Pasted Pop bass, root and fifth on Electric bass 2, a new track, bars 1 to 4.",
          f"Paste on a new track gives it a track and a sound of its own: {said!r}")
    check(song.undo() == "Undid: paste Pop bass, root and fifth at bar 1." and len(song.tracks) == before, "  undo takes the track away again")
    part = parts.make("Part 1", "drums", [{"pitch": 36, "beat": 0, "length": 0.25, "velocity": 100}], 4)
    i, said = song.paste(part, 40, 1)
    check(i == 1 and said == "Pasted Part 1 on Drum kit, bar 11.", f"a drum part on the drum track: {said!r}")
    i, said = song.paste(part, 40, 0)
    check(i == 5 and said == "Pasted Part 1 on Drum kit 2, bar 11. A drum loop can't go on Electric piano: it has no drums.",
          f"  and not on the piano track: it goes on the drum track that has room there: {said!r}")


def heard(song):
    """Every note of a song with the beat it is heard at: {(track,
    beat, pitch, length)}; for recorded loops (track, beat, name)."""
    out = set()
    for t in song.engine_tracks("/drums", "", lambda lp: "/sound/" + lp["file"]):
        for c in t["clips"]:
            for n in c.get("notes", []):
                out.add((t["id"], round(c["start"] + n["beat"], 4), n["pitch"], round(n["length"], 4)))
            if "audio" in c:
                out.add((t["id"], round(c["start"], 4), c["name"], round(c["length"], 4),
                         round(c["audio"].get("offset", 0.0), 4)))
    return out


def bars_model_tests(loops, song_mod, scratch):
    """Insert, delete, copy and paste bars; sections; pieces of loops."""
    from sonastudio import bars, parts
    Song = song_mod.Song
    beat = loops.BY_ID["drums-basic"]
    bass = loops.BY_ID["bass-pop-fifth"]
    chords = loops.BY_ID["keys-pop-chords"]

    # ----- a piece of a loop -----
    first = bars.piece(chords, 0, 8, 120)
    rest = bars.piece(chords, 8, 16, 120)
    check(first["bars"] == 2 and rest["bars"] == 2 and "beats" not in first and first["name"] == chords["name"]
          and len(first["notes"]) + len(rest["notes"]) == len(chords["notes"]) and min(n["beat"] for n in rest["notes"]) == 0
          and all(n["beat"] < 8 for n in first["notes"] + rest["notes"]),
          f"a loop of notes cut in two: each piece has the notes that begin in it ({len(first['notes'])} and "
          f"{len(rest['notes'])} of {len(chords['notes'])})")
    long_note = {"id": "x", "name": "Held", "category": "Keys", "sound": "organ", "bars": 2, "fold": False, "group": "",
                 "notes": [{"degree": 0, "beat": 0, "length": 7.5, "velocity": 90},
                           {"degree": 2, "beat": 6, "length": 1.5, "velocity": 90}]}
    a, b = bars.piece(long_note, 0, 4, 120), bars.piece(long_note, 4, 8, 120)
    check(a["notes"] == [{"degree": 0, "beat": 0, "length": 4, "velocity": 90}]
          and b["notes"] == [{"degree": 2, "beat": 2, "length": 1.5, "velocity": 90}],
          "  a note held across the cut ends at it, and is not struck again after it")
    odd = bars.piece(chords, 2, 8, 120)
    check(odd["beats"] == 6 and odd["bars"] == 2 and song_mod.loop_beats(odd) == 6,
          "  a piece that is not whole bars says how many beats it has")
    check(bars.piece(chords, 0, 16, 120) == chords and bars.piece(chords, 16, 20, 120) is None,
          "  the whole of a loop is the loop; nothing is no piece")
    part = parts.make("Part 1", "electric-piano", [{"pitch": 60, "beat": b_, "length": 0.5, "velocity": 100}
                                                   for b_ in (0, 3, 4.5, 7)], 8)
    p2 = bars.piece(part, 4, 8, 120)
    check(parts.is_part(p2) and [n["beat"] for n in p2["notes"]] == [0.5, 3] and p2["bars"] == 1,
          "  a piece of a part is a part")
    rec = recorded("Funky Drums", "audio-drums", 8)
    r1, r2 = bars.piece(rec, 0, 4, 100), bars.piece(rec, 4, 8, 100)
    check(r1["beats"] == 4 and r1["cut"] == {"round": 8, "from": 0} and r2["cut"] == {"round": 8, "from": 4}
          and r2["file"] == rec["file"] and r2["id"] == rec["id"],
          f"a recorded loop cut in two: each piece knows where in the loop it begins: {r1['cut']}, {r2['cut']}")
    r3 = bars.piece(r2, 2, 4, 100)
    check(r3["cut"] == {"round": 8, "from": 6} and r3["beats"] == 2, "  a piece of a piece counts from the start of the loop")
    song = Song()
    song.tempo = 100
    song.tracks.append({"id": "t1", "name": "Recorded drums", "sound": "audio-drums", "mute": False, "solo": False,
                        "volume": 0, "instrument": None, "effects": [],
                        "items": [{"start": 0, "loop": r1}, {"start": 12, "loop": r2}, {"start": 16, "loop": r3},
                                  {"start": 20, "loop": rec}]})
    clips = song.engine_tracks("", "", lambda lp: "/x/" + lp["file"])[0]["clips"]
    check(clips[0]["audio"]["beats"] == 8 and "offset" not in clips[0]["audio"] and clips[0]["audio"].get("fade_out")
          and not clips[0]["audio"].get("fade_in") and clips[0]["length"] == 4,
          f"  the engine is given the first piece from the start of the loop, fading out at the cut: {clips[0]['audio']}")
    check(abs(clips[1]["audio"]["offset"] - 4 * 0.6) < 1e-9 and clips[1]["audio"].get("fade_in")
          and not clips[1]["audio"].get("fade_out") and clips[1]["audio"]["beats"] == 8,
          f"  the second from 4 beats in (2.4 seconds at 100), fading in: {clips[1]['audio']}")
    check(clips[2]["audio"].get("fade_in") and not clips[2]["audio"].get("fade_out") and "offset" not in clips[3]["audio"]
          and "fade_in" not in clips[3]["audio"], "  and a loop that was never cut is given as it always was")
    once = recorded("Hit", "audio-mine", 6, bpm=None, file_bpm=None, stretch=False, seconds=2.6)
    o1, o2 = bars.piece(once, 0, 4, 120), bars.piece(once, 4, 6, 120)
    check(o1["seconds"] == 2.0 and o1["cut"] == {"from_seconds": 0.0, "end": True} and o2["cut"] == {"from_seconds": 2.0}
          and abs(o2["seconds"] - 0.6) < 1e-6 and o2["beats"] == 2,
          f"a sound played as it is, cut in two: its place in the sound is kept in seconds: {o1['cut']}, {o2['cut']}")
    song.tracks[0]["items"] = [{"start": 0, "loop": o1}, {"start": 8, "loop": o2}]
    song.tempo = 120
    clips = song.engine_tracks("", "", lambda lp: "/x/" + lp["file"])[0]["clips"]
    check(clips[0]["length"] == 4 and clips[0]["audio"].get("fade_out") and clips[1]["audio"]["offset"] == 2.0
          and clips[1]["start"] == 8, f"  what the engine is given: {clips[0]['length']} beats, then from {clips[1]['audio']['offset']} s in")
    song.tempo = 60
    clips = song.engine_tracks("", "", lambda lp: "/x/" + lp["file"])[0]["clips"]
    check(clips[0]["length"] == 2 and clips[1]["audio"]["offset"] == 2.0,
          "  at half the tempo the first piece still ends where it was cut in the sound (2 seconds: 2 beats)")
    # Bars put in and taken out again: the pieces of a recorded loop are one loop again.
    song.tempo = 120
    song.tracks[0]["items"] = [{"start": 0, "loop": dict(rec)}, {"start": 8, "loop": dict(once)}]
    was = [dict(i, loop=dict(i["loop"])) for i in song.tracks[0]["items"]]
    bars.insert(song, 4, 2)
    bars.insert(song, 20, 1)
    check(len(song.tracks[0]["items"]) == 4, "  (two recorded loops, each cut in two by inserted bars)")
    bars.delete(song, 20, 1)
    bars.delete(song, 4, 2)
    check(song.tracks[0]["items"] == was, "  the bars deleted again: each is one loop again, exactly as it was")
    take = dict(once, lead=0.25)
    t2 = bars.piece(take, 4, 6, 120)
    song.tracks[0]["items"] = [{"start": 8, "loop": t2}]
    song.tempo = 120
    clips = song.engine_tracks("", "", lambda lp: "/x/" + lp["file"])[0]["clips"]
    check(clips[0]["audio"]["offset"] == 2.25, "  a sound file that begins a moment before its place: that moment is counted")

    # ----- insert bars -----
    def new_song():
        s_ = Song()
        s_.tempo = 120
        s_.paste(beat, 0, 0, times=8)                   # drums, bars 1 to 8
        s_.paste(chords, 0, 0, new_track=True)          # piano, bars 1 to 4
        s_.paste(chords, 16, 1)                         # and 5 to 8
        s_.paste(bass, 8, 0, new_track=True)            # bass, bars 3 to 6: across bar 5
        return s_
    song = new_song()
    before = heard(song)
    before_json = song.to_json()
    said = bars.insert(song, 17.5, 8)
    check(said == "Inserted 8 empty bars at bar 5. What was there now starts at bar 13. Pop bass, root and fifth on "
                  "Electric bass ran across bar 5 and was cut in two there.", f"insert 8 bars at bar 5: {said!r}")
    check(song.end() == 64 and [i["start"] for i in song.tracks[0]["items"]] == [0, 4, 8, 12, 48, 52, 56, 60]
          and [(i["start"], song_mod.loop_beats(i["loop"])) for i in song.tracks[2]["items"]] == [(8, 8), (48, 8)],
          "  everything from bar 5 on is 8 bars later; the bass loop is in two pieces, bars 3 to 4 and 13 to 14")
    moved = {(t, b_ + 32 if b_ >= 16 else b_, p, ln) for t, b_, p, ln in before}
    check(heard(song) == moved, f"  every note is heard where it was, or exactly 8 bars later ({len(moved)} notes)")
    check(not any(16 <= n[1] < 48 for n in heard(song)), "  the eight new bars are empty")
    check(song.moved == ("insert", 16.0, 32), f"  how places moved is noted for the window: {song.moved}")
    check(bars.moved_range(song.moved, 8, 24) == (8, 56) and bars.moved_range(song.moved, 16, 24) == (48, 56)
          and bars.moved_range(song.moved, 0, 16) == (0, 16),
          "  marked bars across the place grow by the new bars, those after it move, those before stay")
    said = song.undo()
    check(said == "Undid: insert 8 bars at bar 5." and song.to_json() == before_json and song.moved == ("delete", 16.0, 32),
          f"  undo puts the song back exactly, and says how places moved back: {said!r}")
    check(song.redo() == "Redid: insert 8 bars at bar 5." and song.moved == ("insert", 16.0, 32) and heard(song) == moved,
          "  redo")
    said = bars.insert(song, 64, 4)
    check(said == "Bar 17 is after the end of the song, which ends with bar 16: there is nothing to move. Just paste here.",
          f"insert after the end of the song: {said!r}")
    check(bars.insert(Song(), 0, 4) == "The song is empty, so there is nothing to move. Paste a loop first.",
          "  and in an empty song")
    said = bars.insert(song, 0, 1)
    check(said == "Inserted 1 empty bar at bar 1. What was there now starts at bar 2.", f"one bar at the very start: {said!r}")
    song.undo()
    far = Song()
    far.paste(beat, (song_mod.MAX_BARS - 3) * 4, 0)
    check(bars.insert(far, 0, 4) == f"That would move the end of the song past bar {song_mod.MAX_BARS}, the last there is."
          and not far.undo_stack[1:], "  not past the last bar there is")

    # ----- delete bars -----
    said = bars.delete(song, 16, 8)
    check(said == "Deleted bars 5 to 12, which were empty. What came after now starts at bar 5.", f"delete the empty bars again: {said!r}")
    check(heard(song) == before and len(song.tracks[2]["items"]) == 2,
          "  the song is heard exactly as at first (the bass loop stays in its two pieces, one after the other)")
    check(song.moved == ("delete", 16.0, 32) and bars.moved_range(song.moved, 8, 56) == (8, 24)
          and bars.moved_range(song.moved, 20, 40) is None and bars.moved_place(song.moved, 50) == 18,
          "  marked bars shrink with them, and are forgotten when they were inside")
    song = new_song()
    said = bars.delete(song, 8, 2)
    check(said == "Deleted bars 3 to 4 with what was in them: 4 loops or parts of loops on 3 tracks. "
                  "What came after now starts at bar 3.", f"delete bars 3 and 4: {said!r}")
    kept = {(t, b_ - 8 if b_ >= 16 else b_, p, min(ln, 8 - b_) if b_ < 8 else ln) for t, b_, p, ln in before
            if not 8 <= b_ < 16}
    check(heard(song) == kept and song.end() == 24,
          "  what was in them is gone, what came after is 2 bars earlier, and nothing else changed")
    check([(i["start"], song_mod.loop_beats(i["loop"])) for i in song.tracks[1]["items"]] == [(0, 8), (8, 16)]
          and [(i["start"], song_mod.loop_beats(i["loop"])) for i in song.tracks[2]["items"]] == [(8, 8)],
          "  a loop that was partly in them lost that part")
    check(song.undo() == "Undid: delete bars 3 to 4." and heard(song) == before, "  undo")
    said = bars.delete(song, 4, 2)
    check([(i["start"], song_mod.loop_beats(i["loop"])) for i in song.tracks[1]["items"]] == [(0, 4), (4, 4), (8, 16)],
          "bars taken out of the middle of a loop: its two ends close up")
    song.undo()
    said = bars.delete(song, 24, 8)
    check(said == "Deleted bars 7 to 8 with what was in them: 3 loops or parts of loops on 2 tracks."
          and song.end() == 24, f"more bars than the song has left: only those there are: {said!r}")
    song.undo()
    said = bars.delete(song, 28, 1)
    check(said.startswith("Deleted bar 8 with what was in it: 2 loops or parts of loops on 2 tracks."), f"one bar: {said!r}")
    song.undo()
    check(bars.delete(song, 40, 4) == "There is nothing at bar 11 to delete: the song ends with bar 8.",
          "  and nothing after the end")
    check(bars.delete(Song(), 0, 4) == "The song is empty, so there are no bars to delete.", "  or in an empty song")

    # ----- sections -----
    said = [bars.name_section(song, 0, "Verse"), bars.name_section(song, 18, "  Chorus "), bars.name_section(song, 16, "Chorus")]
    check(said == ["Verse starts at bar 1.", "Chorus starts at bar 5.", "Bar 5 is already the start of Chorus."],
          f"bars are given names: {said}")
    check([bars.section_words(song, s_) for s_ in song.sections] == ["Verse: bars 1 to 4", "Chorus: bars 5 to 8"],
          f"  each section runs to the next: {[bars.section_words(song, s_) for s_ in song.sections]}")
    check(bars.section_at(song, 15)["name"] == "Verse" and bars.section_at(song, 16)["name"] == "Chorus",
          "  a place is in the section that began last")
    check(bars.entered(song, 12, 16) == "Chorus" and bars.entered(song, 16, 20) is None and bars.entered(song, 20, 0) == "Verse"
          and bars.entered(song, None, 4) == "Verse", "  the name is said when the playhead comes into a section, not inside it")
    check(bars.next_section(song, 0, 1) == (16.0, "Chorus, bar 5") and bars.next_section(song, 20, -1) == (16.0, "Chorus, bar 5")
          and bars.next_section(song, 16, -1) == (0.0, "Verse, bar 1")
          and bars.next_section(song, 16, 1) == (None, "There is no section after this one.")
          and bars.next_section(song, 0, -1) == (None, "There is no section before this one."),
          "  the next section and the one before, from anywhere")
    check(bars.next_section(Song(), 0, 1)[1] == "No sections are named yet. Control+H names the bar at the playhead.",
          "  with none named, how to name one is said")
    said = bars.name_section(song, 16, "Refrain")
    check(said == "Chorus, from bar 5, is now called Refrain." and song.undo() == "Undid: name bar 5 Refrain, not Chorus.",
          f"a section gets another name: {said!r}")
    path = os.path.join(scratch, "Sections" + song_mod.EXTENSION)
    song.name = "Sections"
    song.save(path)
    with open(path) as f:
        data = json.load(f)
    again = Song.load(path)
    check(data["sections"] == [{"bar": 1, "name": "Verse"}, {"bar": 5, "name": "Chorus"}]
          and again.sections == song.sections and again.to_json() == song.to_json(),
          f"sections are kept in the song file: {data['sections']}")
    data["sections"] = [{"bar": 5, "name": "Chorus"}, {"bar": 0, "name": "Nowhere"}, {"bar": 5, "name": "Twice"},
                        {"bar": 3, "name": "  "}, "nonsense", {"bar": 2, "name": "Bridge"}]
    with open(path, "w") as f:
        json.dump(data, f)
    check([(s_["beat"], s_["name"]) for s_ in Song.load(path).sections] == [(4.0, "Bridge"), (16.0, "Chorus")],
          "  what is not a name at a bar is left out")
    check("sections" not in before_json and "sections" not in new_song().to_json(),
          "  a song with no sections is written as it always was")

    # Sections move with inserted and deleted bars.
    said = bars.insert(song, 8, 4)
    check([bars.section_words(song, s_) for s_ in song.sections] == ["Verse: bars 1 to 8", "Chorus: bars 9 to 12"],
          f"bars inserted into the verse: the chorus keeps its name, 4 bars later: {[bars.section_words(song, s_) for s_ in song.sections]}")
    song.undo()
    check([s_["beat"] for s_ in song.sections] == [0.0, 16.0], "  undo moves the names back")
    said = bars.delete(song, 16, 4)
    check(said.endswith("The section Chorus went with them.") and [s_["name"] for s_ in song.sections] == ["Verse"],
          f"the chorus deleted, to its end: its name goes with it: {said!r}")
    song.undo()
    said = bars.delete(song, 16, 2)
    check("went with" not in said and [bars.section_words(song, s_) for s_ in song.sections] == ["Verse: bars 1 to 4", "Chorus: bars 5 to 6"],
          f"the first half of the chorus deleted: the name stays with what is left of it: {said!r}")
    song.undo()
    said = bars.delete(song, 8, 4)
    check([bars.section_words(song, s_) for s_ in song.sections] == ["Verse: bars 1 to 2", "Chorus: bars 3 to 4"],
          f"bars deleted across the start of the chorus: its name is where what is left of it begins: "
          f"{[bars.section_words(song, s_) for s_ in song.sections]}")
    song.undo()
    said = bars.name_section(song, 16, "")
    check(said == "Bar 5 is no longer the start of Chorus." and len(song.sections) == 1
          and bars.name_section(song, 16, "") == "Bar 5 has no name.", f"a name is taken away: {said!r}")
    song.undo()

    # ----- copy bars, paste bars -----
    clip, said = bars.copy_bars(song, 16, 4)
    check(said == "Copied bars 5 to 8: 6 loops or parts of loops on 3 tracks." and bars.clip_words(clip) == "4 bars, copied from bar 5"
          and clip["sections"] == [{"beat": 0.0, "name": "Chorus"}], f"copy the chorus, every track: {said!r}")
    check(len(song.undo_stack) and heard(song) == before, "  copying changes nothing")
    said = bars.paste_bars(song, clip, 32)
    check(said == "Pasted 4 bars at bar 9: bars 9 to 12." and song.end() == 48,
          f"pasted at the end of the song: {said!r}")
    chorus = {(t, b_ + 16, p, min(ln, 32 - b_)) for t, b_, p, ln in before if 16 <= b_ < 32}
    check({n for n in heard(song) if n[1] >= 32} == chorus | {n for n in heard(song) if n[1] >= 32 and n[0] == "t3"}
          and {n for n in heard(song) if n[1] < 32} == before,
          "  the chorus is heard again from bar 9, on the tracks it was on, and the rest is as it was")
    check([bars.section_words(song, s_) for s_ in song.sections] == ["Verse: bars 1 to 4", "Chorus: bars 5 to 8", "Chorus: bars 9 to 12"],
          "  with its name")
    said = bars.paste_bars(song, clip, 8)
    check(said == "Pasted 4 bars at bar 3: bars 3 to 6. What was there now starts at bar 7. Pop chords, electric piano "
                  "on Electric piano ran across bar 3 and was cut in two there.", f"pasted in the middle of the verse: {said!r}")
    check([bars.section_words(song, s_) for s_ in song.sections]
          == ["Verse: bars 1 to 2", "Chorus: bars 3 to 6", "Verse: bars 7 to 8", "Chorus: bars 9 to 12", "Chorus: bars 13 to 16"],
          "  the verse goes on after it under its own name")
    check({(t, b_ - 8, p, ln) for t, b_, p, ln in heard(song) if 8 <= b_ < 24}
          == {(t, b_ - 16, p, min(ln, 32 - b_)) for t, b_, p, ln in before if 16 <= b_ < 32},
          "  bars 3 to 6 are the chorus now, note for note")
    check(song.undo() == "Undid: paste 4 bars at bar 3." and song.moved == ("delete", 8.0, 16), "  undo, and the marked bars move back")
    from sonastudio import pan, sounds
    pan.step(song, 2, -1)
    song.step_volume(2, -1)
    sounds.add_effect(song, 2, {"kind": "builtin", "type": "delay", "name": "Echo"})
    clip, _said = bars.copy_bars(song, 16, 4)
    song.delete_track(2)
    said = bars.paste_bars(song, clip, 0)
    made = song.tracks[-1]
    check(said.endswith("Electric bass is a new track: the one these bars came from is gone.")
          and made["name"] == "Electric bass" and len(made["items"]) == 1,
          f"a track that was deleted since is made again for its bars: {said!r}")
    check(pan.of(made) == -30 and made["volume"] == -1 and [e["name"] for e in made["effects"]] == ["Echo"]
          and made["effects"][0]["uid"] not in [e["uid"] for t in song.tracks[:-1] for e in t["effects"]],
          "  as it was: a little left, a decibel quieter, with its echo")
    empty, said = bars.copy_bars(song, 400, 2)
    check(empty is None and said == "Bars 101 to 102 are empty, so nothing was copied.", f"empty bars are not copied: {said!r}")


def sounds_of(song_mod):
    from sonastudio import sounds
    return sounds


def read_stereo(path):
    """(left, right, rate): each side's samples, -1 to 1."""
    with wave.open(path, "rb") as w:
        rate, channels, frames = w.getframerate(), w.getnchannels(), w.getnframes()
        data = w.readframes(frames)
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    if channels == 1:
        return [x / 32768 for x in samples], [x / 32768 for x in samples], rate
    return [x / 32768 for x in samples[0::2]], [x / 32768 for x in samples[1::2]], rate


def rms_of(samples):
    return math.sqrt(sum(x * x for x in samples) / max(1, len(samples)))


def my_loop(folder, name, seconds, bpm, beats, **tone):
    """A made-up loop of the person's own (a sound file in "My loops"),
    as library.my_loops gives them."""
    tone_wav(os.path.join(folder, name + ".wav"), seconds, **tone)
    return {"kind": "audio", "source": "mine", "id": "mine:" + name + ".wav", "name": name, "file": name + ".wav",
            "sound": "audio-mine", "category": "My loops", "seconds": seconds, "lufs": None, "bpm": bpm,
            "file_bpm": bpm, "beats": beats, "stretch": bool(bpm), "key": None, "key_sure": False, "gain_db": 0.0}


def arrange_engine_tests(engine, loops, song_mod, drums, patches, scratch):
    """Pan and Auto pan, measured in sound files and while playing; bars
    inserted in a song with a recorded loop."""
    from sonastudio import library, pan, sounds
    Song = song_mod.Song
    mine = os.path.join(scratch, "arrange-loops")
    os.makedirs(mine, exist_ok=True)
    resolve = library.resolver(None, mine)
    tone = my_loop(mine, "Steady tone", 2.0, 120, 4, freq=440.0, level=0.25)     # one bar at 120

    def send(song):
        return engine.call("song", timeout=120, bpm=song.tempo, master_db=song.master_db(),
                           effects=song.engine_effects(), tracks=song.engine_tracks(drums, patches, resolve))

    def render(song, name, end=None, tail=0):
        r = send(song)
        path = os.path.join(scratch, name + ".wav")
        r2 = engine.call("render", timeout=300, path=path, start=0, end=end or song.end(), tail=tail)
        if not (r.get("ok") and not r.get("problems") and r2.get("ok") and os.path.exists(path)):
            check(False, f"{name}: {r} {r2}")
            return None
        return read_stereo(path)

    # ----- a track's place -----
    song = Song()
    song.tempo = 120
    song.paste(tone, 0, 0, times=4)
    centre = render(song, "pan-centre")
    if not centre:
        return
    left0, right0, rate = centre
    body = slice(int(0.2 * rate), int(7.8 * rate))
    base = rms_of(left0[body])
    check(base > 0.02 and abs(decibels(rms_of(right0[body]) / base)) < 0.05,
          f"in the centre a sound is as loud on both sides: left {base:.4f}, right {rms_of(right0[body]):.4f}")
    worst, whole, lines = 0.0, 0.0, []
    for place in (-30, -60, -100, 30, 100):
        song.tracks[0]["pan"] = place
        got = render(song, f"pan{place}")
        if not got:
            continue
        gl, gr = pan_gains(place / 100)
        l, r = rms_of(got[0][body]) / base, rms_of(got[1][body]) / base
        worst = max(worst, abs(l - gl), abs(r - gr))
        whole = max(whole, abs(decibels(math.sqrt((l * l + r * r) / 2))))
        lines.append(f"{pan.words(place)}: left {decibels(max(l, 1e-6)):+.1f} dB, right {decibels(max(r, 1e-6)):+.1f} dB")
    check(len(lines) == 5 and worst < 0.01, f"moved to a side, each side is as loud as it should be: {'; '.join(lines)}")
    check(whole < 0.05, f"  and the two sides together stay as loud as in the centre (within {whole:.3f} dB)")
    song.tracks[0]["pan"] = -100
    hard = render(song, "pan-hard-left")
    check(hard is not None and max(abs(x) for x in hard[1]) == 0.0, "  hard left, the right side is silent")
    song.tracks[0].pop("pan")
    again = render(song, "pan-centre-again")
    check(again is not None and again[0] == left0 and again[1] == right0,
          "  back in the centre, the sound file is the same as before, sample for sample")

    # A track with an instrument and an effect: the echo moves with it.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-crash"], 0, 0)
    sounds.add_effect(song, 0, {"kind": "builtin", "type": "delay", "name": sounds.BUILTIN_NAMES["delay"]})
    song.tracks[0]["pan"] = 100
    got = render(song, "pan-drums", end=8, tail=1)
    check(got is not None and rms_of(got[1]) > 0.005 and rms_of(got[0]) < rms_of(got[1]) / 200,
          f"a drum track with an echo, hard right: all of it is on the right "
          f"(left {rms_of(got[0]) if got else 0:.5f}, right {rms_of(got[1]) if got else 0:.5f})")

    # While it plays.
    song = Song()
    song.tempo = 120
    song.paste(tone, 0, 0, times=8)
    song.tracks[0]["pan"] = -100
    send(song)
    engine.call("play", loop=[0, 32], **{"from": 0})
    time.sleep(0.8)
    engine.call("state")
    time.sleep(0.8)
    s = engine.call("state")
    check(s.get("playing") and s.get("null_left", 0) > 0.02 and s.get("null_right", 1) < 0.0005,
          f"while it plays, hard left: left {s.get('null_left', 0):.3f}, right {s.get('null_right', 0):.5f}")
    song.tracks[0]["pan"] = 100
    send(song)
    time.sleep(0.5)
    engine.call("state")
    time.sleep(0.8)
    s = engine.call("state")
    check(s.get("playing") and s.get("null_right", 0) > 0.02 and s.get("null_left", 1) < 0.0005,
          f"  moved hard right while it plays: the song goes on, left {s.get('null_left', 0):.5f}, "
          f"right {s.get('null_right', 0):.3f}")
    # A track that was never moved gets its place while the song plays.
    song.tracks[0].pop("pan")
    song.paste(tone, 0, 0, times=8, new_track=True)
    song.toggle(0, "mute")
    send(song)
    time.sleep(0.4)
    song.tracks[1]["pan"] = -100
    send(song)
    time.sleep(0.6)
    engine.call("state")
    time.sleep(0.8)
    s = engine.call("state")
    check(s.get("playing") and s.get("null_left", 0) > 0.02 and s.get("null_right", 1) < 0.0005,
          f"  a track moved for the first time while the song plays: it goes on, left {s.get('null_left', 0):.3f}, "
          f"right {s.get('null_right', 0):.5f}")
    engine.call("stop")

    # ----- bars inserted and deleted -----
    from sonastudio import bars

    def hits_in(song, name, end=None):
        r = send(song)
        path = os.path.join(scratch, name + ".wav")
        r2 = engine.call("render", timeout=300, path=path, start=0, end=end or song.end(), tail=0)
        if not (r.get("ok") and not r.get("problems") and r2.get("ok") and os.path.exists(path)):
            check(False, f"{name}: {r} {r2}")
            return None, None
        w = read_wav(path)
        return [round(h, 3) for h in onsets(w, level=0.05, gap=0.1)], w

    def near(got, expected, within):
        return got is not None and len(got) == len(expected) and all(abs(g - e) < within for g, e in zip(got, expected))

    # Loops written as notes: the drum loop four times, two bars put in
    # at bar 3. What was in bars 3 and 4 is in bars 5 and 6, as it was.
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=4)
    _h, before = hits_in(song, "bars-notes-before")
    said = bars.insert(song, 8, 2)
    _h, after = hits_in(song, "bars-notes-after")
    if before and after:
        rate_ = before["rate"]
        a_from, a_to = int(4.6 * rate_), int(7.9 * rate_)
        same = max(abs(a_ - b_) for a_, b_ in zip(before["mono"][a_from:a_to],
                                                  after["mono"][a_from + 4 * rate_:a_to + 4 * rate_]))
        start_same = max(abs(a_ - b_) for a_, b_ in zip(before["mono"][:int(3.9 * rate_)], after["mono"][:int(3.9 * rate_)]))
        gap = max(after["mono"][int(5.5 * rate_):int(7.99 * rate_)])
        check(abs(after["seconds"] - 12.0) < 0.01 and same < 0.003 and start_same < 0.0005 and gap < 0.002,
              f"two bars inserted at bar 3 of a drum track: bars 1 and 2 as they were, then silence, then what was in "
              f"bars 3 and 4, the same (differences {start_same:.5f} and {same:.5f}, the new bars {gap:.5f}): {said}")

    # A recorded loop that follows the tempo, with a click every beat and
    # a half: cut at bar 2, its second piece must begin 4 beats into the
    # loop, not at its start.
    clicks = my_loop(mine, "Odd clicks", 4.0, 120, 8, clicks_every=0.75)
    song = Song()
    song.tempo = 120
    song.paste(clicks, 0, 0, times=2)
    original, _w = hits_in(song, "bars-clicks-before")
    beats_before = [0, 1.5, 3, 4.5, 6, 7.5, 8, 9.5, 11, 12.5, 14, 15.5]
    check(near(original, [b_ * 0.5 for b_ in beats_before], 0.003), f"a loop with a click every beat and a half, twice: {original}")
    said = bars.insert(song, 4, 1)
    check(said.endswith("Odd clicks on My loops ran across bar 2 and was cut in two there."), f"a bar inserted at bar 2: {said!r}")
    beats_after = [0, 1.5, 3, 8.5, 10, 11.5, 12, 13.5, 15, 16.5, 18, 19.5]
    got, w = hits_in(song, "bars-clicks-after")
    check(near(got, [b_ * 0.5 for b_ in beats_after], 0.003),
          f"  the clicks are where they were, or a bar later: at beats {[round(g * 2, 2) for g in got or []]} ({beats_after})")
    if w:
        quiet = max(w["mono"][int(1.6 * w["rate"]):int(4.2 * w["rate"])])
        check(quiet < 0.003, f"  the new bar is silent, and the cut does not click ({quiet:.5f})")
    song.tempo = 90
    got, w = hits_in(song, "bars-clicks-90")
    # (The last few samples may hold the start of the next time round.)
    got = [h for h in got or [] if h < w["seconds"] - 0.01] if w else got
    check(near(got, [b_ * 60 / 90 for b_ in beats_after], 0.012),
          f"  at 90 beats a minute (the loop stretched) the pieces keep their places: at beats "
          f"{[round(g * 1.5, 2) for g in got or []]}")
    song.tempo = 120
    clip, _said = bars.copy_bars(song, 8, 1)
    said = bars.paste_bars(song, clip, song.end())
    got, _w = hits_in(song, "bars-clicks-copied")
    check(near(got, [b_ * 0.5 for b_ in beats_after + [20.5, 22, 23.5]], 0.003),
          f"  the bar with the second piece, copied and pasted at the end, sounds the same there: {said} "
          f"{[round(g * 2, 2) for g in (got or [])[-3:]]}")
    song.undo()
    said = bars.delete(song, 4, 1)
    got, _w = hits_in(song, "bars-clicks-back")
    check(near(got, [b_ * 0.5 for b_ in beats_before], 0.003), f"  the bar deleted again: as at first ({said})")

    # A sound that is played as it is (no tempo): 2.6 seconds, a click
    # every three quarters of a second.
    shot = my_loop(mine, "One shot", 2.6, None, None, clicks_every=0.75)
    song = Song()
    song.tempo = 120
    song.paste(shot, 0, 0)
    got, _w = hits_in(song, "bars-shot-before")
    check(near(got, [0, 0.75, 1.5, 2.25], 0.003) and song.end() == 6, f"a sound played as it is: {got}")
    bars.insert(song, 4, 1)
    got, _w = hits_in(song, "bars-shot-after")
    check(near(got, [0, 0.75, 1.5, 4.25], 0.003), f"  a bar inserted at bar 2 (2 seconds in): its last click is a bar later: {got}")
    song.tempo = 60
    got, _w = hits_in(song, "bars-shot-60")
    check(near(got, [0, 0.75, 1.5, 8.25], 0.003),
          f"  at half the tempo each piece still holds the same part of the sound: {got}")

    # ----- Auto pan -----
    def sweep_error(got, base_level, tempo, sweep_beats, width, seconds):
        """How far each side is from where Auto pan should have it, at
        its worst, looking every twentieth of a second."""
        l_all, r_all, rate_ = got
        step = int(0.05 * rate_)
        worst_, turns = 0.0, []
        for i in range(step, int(seconds * rate_) - 2 * step, step):
            mid_beat = (i + step / 2) / rate_ * tempo / 60
            gl, gr = pan_gains(-width * math.sin(2 * math.pi * mid_beat / sweep_beats))
            l = rms_of(l_all[i:i + step]) / base_level
            r = rms_of(r_all[i:i + step]) / base_level
            worst_ = max(worst_, abs(l - gl), abs(r - gr))
            turns.append((r - l) / max(1e-6, l + r))
        # How often the sound crosses the centre going right: once a sweep.
        crossings = [i for i in range(1, len(turns)) if turns[i - 1] < 0 <= turns[i]]
        return worst_, crossings

    song = Song()
    song.tempo = 120
    song.paste(tone, 0, 0, times=4)
    uid, said = sounds.add_effect(song, 0, {"kind": "builtin", "type": "autopan", "name": sounds.BUILTIN_NAMES["autopan"]})
    check(said == "Auto pan added to My loops, effect 1 of 1.", f"Auto pan is added like any effect: {said!r}")
    got = render(song, "autopan")
    track = {"track": song.tracks[0]["id"], "effect": uid}
    params = engine.call("params", **track).get("params", [])
    check([(p["name"], p["text"]) for p in params] == [("How fast", "once a bar"), ("How wide", "80 percent")]
          and params[0].get("steps") == 6, f"its settings: {[(p['name'], p['text']) for p in params]}")
    if got:
        worst, crossings = sweep_error(got, base, 120, 4, 0.8, 8.0)
        # At 120, once a bar is once every 2 seconds: the sound is back in
        # the centre, going right, at 1, 3, 5 and 7 seconds.
        times = [round((c + 1) * 0.05, 2) for c in crossings]
        check(worst < 0.05, f"Auto pan, once a bar at 120: left and right are where they should be all the way "
                            f"(worst {worst:.3f} of full level)")
        check(len(times) == 4 and all(abs(t - e) < 0.08 for t, e in zip(times, [1, 3, 5, 7])),
              f"  one sweep takes a bar: through the centre going right at {times} s (1, 3, 5, 7)")
        l, r = rms_of(got[0][body]) / base, rms_of(got[1][body]) / base
        check(abs(decibels(math.sqrt((l * l + r * r) / 2))) < 0.1, "  and the sound stays as loud as a whole")
    r1 = engine.call("param", n=0, text="twice a bar", **track)
    r2 = engine.call("param", n=1, text="100", **track)
    check(r1.get("text") == "twice a bar" and r1.get("understood") and r2.get("text") == "100 percent",
          f"its settings are changed in plain words: {r1.get('text')!r}, {r2.get('text')!r}")
    state = engine.call("plugin_state", **track).get("state", "")
    said = sounds.keep_state(song, ("effect", 0, uid), state)
    check(said == "The settings of Auto pan are kept with the song." and "width" in state, f"  and kept with the song: {said!r}")
    # In a saved song, at another tempo, given to a new engine track.
    path = os.path.join(scratch, "Auto pan" + song_mod.EXTENSION)
    song.name = "Auto pan"
    song.save(path)
    opened = Song.load(path)
    opened.tempo = 90
    plain = Song()
    plain.tempo = 90
    plain.paste(tone, 0, 0, times=4)
    ref = render(plain, "autopan-90-without")
    got = render(opened, "autopan-90")
    if ref and got:
        seconds = 16 * 60 / 90
        base90 = rms_of(ref[0][int(0.3 * rate):int((seconds - 0.3) * rate)])
        worst, crossings = sweep_error(got, base90, 90, 2, 1.0, seconds)
        times = [round((c + 1) * 0.05, 2) for c in crossings]
        expected = [round((1 + 2 * k) * 60 / 90, 2) for k in range(8)]
        check(worst < 0.08, f"the saved song at 90, twice a bar, all the way: left and right follow the new tempo "
                            f"(worst {worst:.3f})")
        check(len(times) == 8 and all(abs(t - e) < 0.08 for t, e in zip(times, expected)),
              f"  through the centre going right at {times} s ({expected})")
        # A third of a second before each of those (half a beat) it is hard left.
        quietest = max(rms_of(got[1][int((t - 1 / 3) * rate) - 200:int((t - 1 / 3) * rate) + 200]) for t in expected[1:])
        check(quietest < 0.02 * base90, f"  all the way: hard left, the right side is all but silent ({quietest / base90:.4f})")
    # Switched off, it is gone; and on the whole song it moves everything.
    sounds.toggle_effect(opened, 0, opened.tracks[0]["effects"][0]["uid"])
    got = render(opened, "autopan-off")
    if ref and got:
        check(abs(rms_of(got[0][body]) - rms_of(got[1][body])) < 0.002, "switched off, the sound stays in the centre")
    whole = Song()
    whole.tempo = 120
    whole.paste(tone, 0, 0, times=4)
    whole.paste(loops.BY_ID["drums-basic"], 0, 0, times=4, new_track=True)
    sounds.add_effect(whole, None, {"kind": "builtin", "type": "autopan", "name": sounds.BUILTIN_NAMES["autopan"]})
    got = render(whole, "autopan-song")
    if got:
        early = slice(int(0.3 * rate), int(0.7 * rate))     # going left
        late = slice(int(1.3 * rate), int(1.7 * rate))      # going right
        check(rms_of(got[0][early]) > 1.5 * rms_of(got[1][early]) and rms_of(got[1][late]) > 1.5 * rms_of(got[0][late]),
              "Auto pan on the whole song moves every track: left in the first half of a bar, right in the second")
    # (The song is left with an effect on the whole of it: the engine must
    # still quit cleanly, which it did not before.)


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
