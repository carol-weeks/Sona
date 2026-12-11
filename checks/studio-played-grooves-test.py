#!/usr/bin/env python3
"""checks/studio-played-grooves-test.py: Sona Studio's played grooves
(sona-studio/sonastudio/playedgrooves.py): real drummers' grooves from the
Groove MIDI Dataset, recorded as notes.

    python3 checks/studio-played-grooves-test.py SONA [--data FOLDER]
        No window and no engine (part of the programs check). A tiny
        made-up dataset, written here as MIDI files in the dataset's own
        form (a TD-11's keys, info.csv, a zip), is got through the real
        download job from a local web server; then: the index (styles,
        drummers, tempos, beats and fills, time signatures), the phrases
        cut at bar lines (1, 2, 4 and 8 bars, the silent ones left out, a
        fill whole), every hit where the drummer played it to a millionth
        of a beat and as hard, a hit played early before a bar line going
        with the bar after it, the TD-11's keys on the keys of each kind
        of kit, the lines said in all four word modes, pasting into a
        song, the credits file, and that the Sounds window and Get
        everything do not offer the grooves as instruments. With --data
        (the real dataset unpacked, e.g. from a scratch folder) it also
        indexes the real thing and prints how many there are.

    python3 checks/studio-played-grooves-test.py --engine STUDIO --plugins PATHS
        With the real sound engine and no sound card (part of the "studio"
        check): a played groove is rendered on Sona Studio's own kit and
        on an AVL drum kit, at two tempos, and each hit must begin where
        its beat says, within a millisecond.
"""

import csv
import http.server
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import threading
import wave
import zipfile

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def finish():
    print(f"\n{len(failures)} failed" if failures else "\nall passed", flush=True)
    return 1 if failures else 0


# ----- a made-up dataset, in the Groove MIDI Dataset's own form -----

def var(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def smf(hits, bpm, sig=(4, 4)):
    """A format 0 MIDI file as the dataset has them: 480 ticks a beat,
    channel 10. hits: [(tick, key, velocity)], each 60 ticks long."""
    events = [(0, b"\xff\x51\x03" + int(60000000 / bpm).to_bytes(3, "big")),
              (0, b"\xff\x58\x04" + bytes([sig[0], {2: 1, 4: 2, 8: 3}[sig[1]], 24, 8]))]
    for tick, key, vel in hits:
        events.append((tick, bytes([0x99, key, vel])))
        events.append((tick + 60, bytes([0x89, key, 64])))
    events.sort(key=lambda e: (e[0], e[1][0] == 0x99))
    body, now = b"", 0
    for tick, data in events:
        body += var(tick - now) + data
        now = tick
    body += var(0) + b"\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480) + b"MTrk" + struct.pack(">I", len(body)) + body


# A funk beat at 96, nine bars of 4/4 (so 8 whole bars and a last hit):
# hi-hat edge (22) on eighths a little late, kick, snare with a rim shot
# (40) and ghost notes, the next bar's kick played 21 ticks early.
def funk_hits():
    hits = []
    for bar in range(9):
        b = bar * 1920
        for i in range(8):
            hits.append((b + i * 240 + 7 + (i % 3), 22, 60 + (i * 7) % 40))
        if bar:
            hits.append((b - 21, 36, 101))                 # early: belongs to this bar
        else:
            hits.append((b, 36, 99))
        hits.append((b + 960 + 3, 36, 88))
        hits.append((b + 480 - 2, 40 if bar % 2 else 38, 117))
        hits.append((b + 1440 + 11, 38, 112))
        hits.append((b + 1200 + 5, 38, 23))                # a ghost note
    return [h for h in hits if h[0] < 8 * 1920 + 10]


def rock_hits():
    """Four bars at 120 of which bars 3 and 4 are almost silent (one hit):
    1-bar and 2-bar phrases of bars 1 and 2 only."""
    hits = []
    for bar in range(2):
        b = bar * 1920
        for i in range(4):
            hits.append((b + i * 480, 42, 80))
        hits.append((b, 36, 100))
        hits.append((b + 960, 38, 110))
    hits.append((3 * 1920 + 100, 51, 70))
    return hits


def fill_hits():
    """A one-bar fill at 96: toms and their rims, floor tom rim (58), and a
    crash edge (55) on the next bar's one, which is not the fill's."""
    keys = [48, 50, 45, 47, 43, 58, 43, 43]
    hits = [(i * 240 + 4, k, 90 + i) for i, k in enumerate(keys)]
    hits.append((1920 - 3, 55, 120))
    return hits


def waltz_hits():
    """Three bars of 6/8 at 70 (three beats a bar): ride, its bell and
    edge, the hi-hat open (46 and its edge 26) and its pedal (44)."""
    hits = []
    for bar in range(3):
        b = bar * 1440
        for i in range(6):
            hits.append((b + i * 240, (51, 59, 53, 46, 26, 44)[i], 70 + i))
        hits.append((b, 36, 100))
        hits.append((b + 720, 37, 90))
    return hits


FILES = [
    # (file, style, bpm, beat or fill, signature, hits, drummer)
    ("drummer3/session1/1_funk-purdieshuffle_96_beat_4-4.mid", "funk/purdieshuffle", 96, "beat", (4, 4), funk_hits, 3),
    ("drummer1/session2/7_rock_120_beat_4-4.mid", "rock", 120, "beat", (4, 4), rock_hits, 1),
    ("drummer3/session1/2_funk_96_fill_4-4.mid", "funk", 96, "fill", (4, 4), fill_hits, 3),
    ("drummer6/session1/1_rock_70_beat_6-8.mid", "rock", 70, "beat", (6, 8), waltz_hits, 6),
]


def make_dataset(where):
    """The made-up dataset as a zip like Magenta's: groove/info.csv, the
    MIDI files, and a stray macOS "Icon\\r" file, as the real one has."""
    files = {}
    rows = []
    for name, style, bpm, kind, sig, hits, drummer in FILES:
        files[name] = smf(hits(), bpm, sig)
        rows.append({"drummer": f"drummer{drummer}", "session": os.path.dirname(name),
                     "id": name[:-4], "style": style, "bpm": bpm, "beat_type": kind,
                     "time_signature": f"{sig[0]}-{sig[1]}", "midi_filename": name, "audio_filename": "",
                     "duration": 1.0, "split": "train"})
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    path = os.path.join(where, "groove-test.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("groove/info.csv", out.getvalue())
        z.writestr("groove/Icon\r", b"")
        z.writestr("groove/LICENSE", "Creative Commons Attribution 4.0")
        for name, data in files.items():
            z.writestr("groove/" + name, data)
    return path, files


def serve(folder):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=folder, **k)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


# ----- no engine -----

def model_tests(sona, data=None):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    scratch = tempfile.mkdtemp(prefix="played-grooves-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    import hashlib
    from sonastudio import grooves, playedgrooves as pg, samples, song as song_mod, sounds
    from sonastudio import words as musical

    # The real catalogue line: pinned, CC BY 4.0, not an instrument.
    real = samples.collection(pg.CID)
    pack = real["packs"][0]
    check(samples.is_grooves(real) and pack["license"] == "CC BY 4.0" and pack["page"] == pg.PAGE
          and pack["url"] == "https://storage.googleapis.com/magentadata/datasets/groove/groove-v1.0.0-midionly.zip"
          and pack["size"] == 3260318 and pack["sha256"].startswith("651cbc52") and pack["ext"] == ".zip"
          and real not in samples.COLLECTIONS,
          f"the real played grooves: {pack['url']}, {samples.size_words(pack['size'])}, {pack['license']}, pinned")
    lines = sounds.get_lines([])
    check(all(ln["collection"] != pg.CID for ln in lines), "  not offered in the Sounds window's Get sampled instruments")
    check(all(c["id"] != pg.CID for c in samples.instrument_collections()),
          "  nor in Get everything (it gets the collections of sampled instruments)")

    # The made-up dataset, got through the real job from a local server.
    web = os.path.join(scratch, "web")
    os.makedirs(web)
    zpath, files = make_dataset(web)
    server, url = serve(web)
    coll = json.loads(json.dumps(samples.GROOVE_COLLECTIONS[0]))
    coll["packs"][0].update(url=url + "groove-test.zip", size=os.path.getsize(zpath),
                            sha256=hashlib.sha256(open(zpath, "rb").read()).hexdigest(), bytes=os.path.getsize(zpath))
    source = os.path.join(scratch, "source.json")
    with open(source, "w") as f:
        json.dump([coll], f)
    folder = os.path.join(scratch, "samples")
    os.environ["SONA_STUDIO_SAMPLES"] = folder
    os.environ["SONA_STUDIO_SAMPLES_SOURCE"] = source
    check(not pg.here() and pg.load() is None, "at first the played grooves are not here")
    said, done = [], []
    job = samples.Job(pg.CID, said.append, None, done.append)
    job.run()
    server.shutdown()
    check(done == [True] and pg.here() and samples.has(pg.CID) and samples.installed() == [],
          f"got through the download job: {said[-1] if said else said}")
    check(said and said[-1].startswith("Played grooves are ready: ") and "in Grooves, in the Library" in said[-1],
          "  and it says where they are")
    check(not os.path.exists(os.path.join(folder, "download", "gmd.zip")), "  the download is not kept")

    index = pg.load()
    perf = {p["file"].split("/", 1)[-1]: p for p in index["performances"]}
    funk = perf["groove/drummer3/session1/1_funk-purdieshuffle_96_beat_4-4.mid"]
    rock = perf["groove/drummer1/session2/7_rock_120_beat_4-4.mid"]
    fill = perf["groove/drummer3/session1/2_funk_96_fill_4-4.mid"]
    waltz = perf["groove/drummer6/session1/1_rock_70_beat_6-8.mid"]
    check(len(index["performances"]) == 4 and (funk["style"], funk["sub"], funk["drummer"], funk["bpm"], funk["kind"])
          == ("funk", "purdieshuffle", 3, 96, "beat") and fill["kind"] == "fill" and waltz["sig"] == [6, 8],
          "the index: style, drummer, tempo, beat or fill, time signature of each")
    check(funk["phrases"] == [[0, 1], [1, 1], [2, 1], [3, 1], [0, 2], [2, 2], [4, 2], [6, 2], [0, 4], [4, 4], [0, 8]],
          f"  a beat of 8 bars: 1-bar phrases (4 at most), 2, 4 and 8 bars at its bar lines: {funk['phrases']}")
    check(rock["phrases"] == [[0, 1], [1, 1], [0, 2]], f"  the silent bars of a beat are left out: {rock['phrases']}")
    check(fill["phrases"] == [[0, 1]], f"  a fill is one phrase, its own length: {fill['phrases']}")
    check(waltz["phrases"] == [[0, 1], [1, 1], [2, 1], [0, 2]], f"  six-eight: bars of three beats: {waltz['phrases']}")

    # Human timing, exactly.
    every = pg.all_phrases(index)
    one = next(ph for ph in every if ph["file"] == funk["file"] and ph["first"] == 2 and ph["bars"] == 2)
    raw = pg.td11_notes(one)
    want = []
    for tick, key, vel in funk_hits():
        at = tick / 480 - 8.0
        if -pg.EARLY <= at < 8.0 - pg.EARLY:
            want.append((round(at + 8.0 if at < 0 else at, 6), key, vel))
    got = [(n["beat"], n["pitch"], n["velocity"]) for n in raw]
    check(sorted(got) == sorted(want) and len(got) == 2 * 13,
          f"bars 3 and 4: every hit where it was played, to a millionth of a beat, and as hard ({len(got)} hits)")
    late = [n for n in raw if n["beat"] > 7.9]
    check([(n["beat"], n["velocity"]) for n in late] == [(round(8 - 21 / 480, 6), 101)]
          and not any(n["beat"] == 0.0 and n["pitch"] == 36 for n in raw),
          f"  the kick played 21 ticks before bar 3 is bar 3's: at the phrase's end, leading into it again: {late}")
    check(not any(abs(n["beat"] - round(n["beat"] * 4) / 4) < 1e-9 and n["pitch"] == 22 for n in raw),
          "  nothing moved to a grid (the hi-hat stays a little late)")
    f1 = next(ph for ph in every if ph["file"] == fill["file"])
    fr = pg.td11_notes(f1)
    check(len(fr) == 8 and max(n["beat"] for n in fr) < 4 and all(n["pitch"] != 55 for n in fr),
          "  a fill's crash on the next bar's one is not the fill's")

    # The TD-11's keys on each kind of kit.
    for fam in grooves.FAMILIES:
        keys = {k[grooves.FAMILIES.index(fam)] for k in grooves.DRUMS.values()}
        check(all(grooves.drum_key(name, fam) in keys for name in pg.TD11.values())
              and set(pg.TD11) >= {22, 26, 36, 37, 38, 40, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 55, 57,
                                   58, 59},
              f"every TD-11 key goes to a drum the {fam} kits have")
    gm = {k: pg.to_kit([{"pitch": k, "beat": 0, "length": 0.1, "velocity": 1}], "gm")[0]["pitch"] for k in pg.TD11}
    check(gm[22] == 42 and gm[26] == 46 and gm[40] == 38 and gm[58] == 41 and gm[55] == 49 and gm[59] == 51
          and gm[50] == 48 and gm[47] == 45 and gm[44] == 44 and gm[53] == 53,
          "  General MIDI: hi-hat edges to the hi-hat, snare rim to the snare, tom rims to their toms, edges to "
          "their cymbals")
    avl = {k: pg.to_kit([{"pitch": k, "beat": 0, "length": 0.1, "velocity": 1}], "avl")[0]["pitch"] for k in pg.TD11}
    sona = {k: pg.to_kit([{"pitch": k, "beat": 0, "length": 0.1, "velocity": 1}], "sona")[0]["pitch"] for k in pg.TD11}
    check(avl[48] == 45 and avl[43] == 41 and avl[36] == 36 and sona[44] == 42 and sona[53] == 51 and sona[43] == 45,
          "  the AVL kits' toms and Sona Studio's own kit's drums")

    # The lists, and the lines in every word mode.
    styles = dict(pg.styles(every))
    check(styles == {"funk": 12, "rock": 7}, f"styles: {styles}")
    check(pg.ranges(every, "rock") == [(0, 4), (3, 3)] and len(pg.all_phrases(index, "fill")) == 1
          and len(pg.all_phrases(index, "beat", 4)) == 2 and len(pg.all_phrases(index, "all", 8)) == 2,
          "  by tempo range; only fills; only 4 bars; fills kept when one length is chosen")
    four = next(ph for ph in every if ph["file"] == funk["file"] and ph["bars"] == 4 and ph["first"] == 0)
    said_lines = {}
    for mode in musical.MODES:
        musical.set_mode(mode)
        said_lines[mode] = pg.line(four)
    musical.set_mode(musical.PRODUCER)
    check(said_lines["producer"] == "Funk, Purdie shuffle, 96 beats a minute, 4 bars, drummer 3, beat",
          f"  said: {said_lines['producer']!r}")
    check(said_lines["classical"] == "Funk, Purdie shuffle, 96 beats per minute, Andante, 4 measures, drummer 3, beat"
          and said_lines["jazz"].startswith("Funk, Purdie shuffle, 96 beats a minute, ")
          and said_lines["band"].startswith("Funk, Purdie shuffle, 96 beats a minute, "),
          f"  in classical, jazz and band words: {said_lines['classical']!r}, {said_lines['jazz']!r}, "
          f"{said_lines['band']!r}")
    wl = pg.line(next(ph for ph in every if ph["file"] == waltz["file"] and ph["bars"] == 2))
    fl = pg.line(f1)
    check(wl == "Rock, 70 beats a minute, 2 bars, six-eight time, drummer 6, beat"
          and fl == "Funk, 96 beats a minute, 1 bar, drummer 3, fill",
          f"  a six-eight beat and a fill: {wl!r}, {fl!r}")

    # A part, pasted into a song; saved; credited.
    part = pg.part(one, "avl", {"kind": "plugin", "plugin": "x", "name": "Kit"}, -2)
    Song = song_mod.Song
    song = Song()
    song.tempo = 133
    index_, words = song.paste(part, 4.0, 0, times=2)
    item = song.tracks[index_]["items"][0]
    kept = item["loop"]
    check(words.startswith("Pasted ") and kept["credit"] == pg.CREDIT and "_td11" not in kept and kept["bars"] == 2
          and [n["beat"] for n in kept["notes"]] == [n["beat"] for n in raw]
          and [n["velocity"] for n in kept["notes"]] == [n["velocity"] for n in raw],
          f"pasted twice at bar 2 of a song at 133: {words!r}; the hits as played, the credit kept")
    check(all(n["pitch"] == grooves.drum_key(pg.TD11[r["pitch"]], "avl") for n, r in zip(kept["notes"], raw)),
          "  on the AVL kit's keys")
    path = os.path.join(scratch, "song.sona-song")
    song.save(path)
    back = Song.load(path)
    check(pg.uses(back) and back.tracks[0]["items"][0]["loop"]["notes"] == kept["notes"],
          "  saved and opened again: the same hits, still credited")
    credits = back.credits() or ""
    check(back.needs_credit() and "Groove MIDI Dataset by Google LLC (Magenta)" in credits
          and "licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)" in credits
          and "Changed: cut into phrases" in credits and pg.PAGE in credits,
          "  the credits file names the dataset, its makers, the licence and what was changed")
    check(Song().credits() is None or "Groove MIDI" not in (Song().credits() or ""), "  a song without them does not")
    if data:
        real_tests(pg, data, scratch)
    shutil.rmtree(scratch, ignore_errors=True)


def real_tests(pg, data, scratch):
    """The real dataset (unpacked in a scratch folder): indexed, counted."""
    import collections
    import time
    store = os.path.join(scratch, "real", pg.CID)
    os.makedirs(store)
    shutil.copytree(data, os.path.join(store, "gmd"))
    t = time.monotonic()
    n = pg.build(os.path.join(store, "gmd"), os.path.join(scratch, "real"))
    index = pg.load(os.path.join(scratch, "real"))
    every = pg.all_phrases(index)
    check(len(index["performances"]) == 1150 and n == len(every) and n > 5000,
          f"the real dataset: 1,150 performances, {n:,} phrases, indexed in {time.monotonic() - t:.1f} s")
    print("    by style:", ", ".join(f"{pg.style_name(s)} {c}" for s, c in pg.styles(every)))
    print("    by kind and length:", dict(collections.Counter((p['kind'], p['bars']) for p in every)))


# ----- with the engine -----

def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, ch = w.getframerate(), w.getnchannels()
        data = w.readframes(w.getnframes())
    a = struct.unpack(f"<{len(data) // 2}h", data)
    mono = [max(abs(a[i]), abs(a[i + 1])) / 32768 for i in range(0, len(a) - 1, 2)] if ch == 2 \
        else [abs(v) / 32768 for v in a]
    return rate, mono


FRACTION = float(os.environ.get("ONSET_FRACTION", "0.5"))


def onset(mono, rate, around, window=0.03):
    """Where a hit expected near "around" seconds begins: the first sample
    over a part (FRACTION) of the loudest one near it."""
    a, b = max(0, int((around - window) * rate)), min(len(mono), int((around + window) * rate))
    if b <= a:
        return None
    top = max(mono[a:b])
    if top < 0.01:
        return None
    for i in range(a, b):
        if mono[i] >= top * FRACTION:
            return i / rate
    return None


def engine_tests(studio, plugins):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import genres, grooves, playedgrooves as pg, song as song_mod
    from sonastudio.engine import Engine
    scratch = tempfile.mkdtemp(prefix="played-grooves-engine-")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch, "TMPDIR": scratch, "XDG_RUNTIME_DIR": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"), "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "SONA_STUDIO_PLUGIN_PATH": plugins, "SONA_STUDIO_AUDIO": "null",
    }
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env,
                    stderr=open(os.path.join(scratch, "engine.log"), "w"))
    check(engine.ready.wait(60) and not engine.gone, "the engine starts")
    have = {d["key"] for d in engine.call("scan", timeout=300).get("instruments", [])}
    drums_dir = os.path.join(studio, "share", "sona-studio", "drums")
    avl = genres.AVL + "BlackPearl"
    check(avl in have, f"the AVL kit is there ({avl})")
    # A played groove as the dataset has them: off the grid, early and
    # late, kick and snare far enough apart to hear each begin; the same
    # strength for each drum, so the kit's own start can be measured once.
    played = [(-0.047, 36), (0.981, 38), (2.013, 36), (2.71, 36), (3.958, 38), (5.036, 36), (6.0, 38), (6.979, 36)]
    raw = [{"pitch": k, "beat": round(b % 8.0, 6), "length": 0.1, "velocity": 100} for b, k in played]
    raw.sort(key=lambda n: n["beat"])
    ph = {"file": "", "style": "funk", "sub": "", "drummer": 1, "bpm": 96, "kind": "beat", "sig": [4, 4],
          "first": 0, "bars": 2}
    real_td11 = pg.td11_notes
    pg.td11_notes = lambda _ph, base=None: [dict(n) for n in raw]
    # (The AVL kits begin each note at the start of their own steps of 64
    # samples, 1.45 ms: measured, every hit of a drum began at the same
    # place in those steps. So for them a hit is expected at the step its
    # moment falls in; the engine's part is still checked to the sample.)
    kits = [("Sona Studio's own kit", None, "sona", 1),
            ("the AVL Black Pearl kit", {"kind": "plugin", "plugin": avl, "name": "Black Pearl",
                                         "plugin_name": "AVL Drumkits"}, "avl", 64)]
    try:
        for kit_name, inst, family, step in kits:
            start = {}
            for key in (36, 38):        # each drum's own start, alone on the beat
                song = song_mod.Song()
                song.tempo = 120
                song.paste({"id": "part", "kind": "part", "name": "one", "category": "Drums", "sound": "drums",
                            "bars": 1, "fold": False, "group": "",
                            "notes": [{"pitch": grooves.drum_key(pg.TD11[key], family), "beat": 0.0, "length": 0.1,
                                       "velocity": 100}]}, 0, 0)
                song.tracks[0]["instrument"] = inst
                engine.call("song", timeout=120, bpm=song.tempo, tracks=song.engine_tracks(drums_dir, ""))
                path = os.path.join(scratch, f"alone-{family}-{key}.wav")
                engine.call("render", timeout=300, path=path, start=0, end=4, tail=1)
                rate, mono = read_wav(path)
                start[key] = onset(mono, rate, 0.0, 0.05)
            check(all(v is not None and v < 0.02 for v in start.values()),
                  f"{kit_name}: a kick and a snare alone begin at {start}")
            for bpm in (96, 133):
                part = pg.part(ph, family, inst)
                song = song_mod.Song()
                song.tempo = bpm
                song.paste(part, 4.0, 0, times=2)
                song.tracks[0]["instrument"] = inst
                r = engine.call("song", timeout=120, bpm=song.tempo, tracks=song.engine_tracks(drums_dir, ""))
                path = os.path.join(scratch, f"groove-{family}-{bpm}.wav")
                r2 = engine.call("render", timeout=300, path=path, start=0, end=song.end(), tail=1)
                if not (r.get("ok") and r2.get("ok")):
                    check(False, f"{kit_name} at {bpm}: rendered: {r} {r2}")
                    continue
                rate, mono = read_wav(path)
                spb = 60.0 / bpm
                worst, missing = 0.0, 0
                for copy in range(2):
                    for n in raw:
                        key = next(k for k in (36, 38) if grooves.drum_key(pg.TD11[k], family) == n["pitch"])
                        at = (4.0 + copy * 8.0 + n["beat"]) * spb
                        at = math.ceil(at * rate / step - 1e-9) * step / rate
                        want = at + (start[key] or 0.0)
                        got = onset(mono, rate, want, 0.02)
                        if os.environ.get("ONSET_DEBUG"):
                            print("     ", key, round(want, 4), got and round((got - want) * 1000, 2))
                        if got is None:
                            missing += 1
                        else:
                            worst = max(worst, abs(got - want))
                check(missing == 0 and worst < 0.001,
                      f"{kit_name} at {bpm} beats a minute: {2 * len(raw) - missing} hits, each within "
                      f"{worst * 1000:.2f} ms of where the drummer played it (a millisecond allowed)"
                      + (f"; the kit's own steps of {step} samples taken into account" if step > 1 else ""))
    finally:
        pg.td11_notes = real_td11
    engine.call("song", timeout=60, bpm=120, tracks=[])


def main():
    args = sys.argv[1:]
    plugins = ""
    if "--plugins" in args:
        i = args.index("--plugins")
        plugins = args[i + 1]
        del args[i:i + 2]
    data = None
    if "--data" in args:
        i = args.index("--data")
        data = args[i + 1]
        del args[i:i + 2]
    if args[:1] == ["--engine"] and len(args) == 2:
        engine_tests(args[1], plugins)
        return finish()
    if len(args) != 1:
        print(__doc__)
        return 2
    model_tests(args[0], data)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
