#!/usr/bin/env python3
"""checks/studio-genres-test.py: Sona Studio's genre starter kits
(sona-studio/sonastudio/genres.py, grooves.py).

    python3 checks/studio-genres-test.py SONA
        No window and no engine (part of the programs check): every genre
        and every variant makes a new song in every length and in keys of
        each of its modes; every player writes every one of its patterns
        over every one of its progressions without errors; notes inside
        each instrument's range, inside their part, in whole bars of the
        genre's time (three beats a bar for a waltz); swing really moves
        the second eighth note; the same choice always writes the same
        notes; a key a fifth up moves every pitched note a fifth (or an
        octave less); drums go on the keys of the kit that plays them.

    python3 checks/studio-genres-test.py --engine STUDIO SURGE --plugins PATHS [--demos FOLDER]
        With the real sound engine and no sound card (part of the "studio"
        check): a new song of each of several genres is rendered, and must
        not be silent, must not clip, and each track must be heard. With
        --demos, the first 30 seconds of more genres are kept as WAV
        files, and how loud each is (LUFS) is printed.

    python3 checks/studio-genres-test.py --measure STUDIO SURGE --plugins PATHS
        Prints how much louder or softer each General MIDI program and
        drum kit the genres use must be played to be as loud as Sona
        Studio's own sound it stands for (genres.GAINS).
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


def finish():
    print(f"\n{len(failures)} failed" if failures else "\nall passed", flush=True)
    return 1 if failures else 0


# ----- no engine -----

def model_tests(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    from sonastudio import genres, grooves, parts, song as song_mod, loops

    G = genres.GENRES
    ids = [g["id"] for g in G]
    check(len(set(ids)) == len(ids) and len(G) >= 25, f"{len(G)} genres and variants, each with its own id")
    wanted = ["pop", "rock", "metal", "blues", "jazz", "big-band", "funk", "soul", "gospel", "country", "bluegrass",
              "folk", "salsa", "bossa", "cumbia", "reggaeton", "reggae", "hip-hop", "house", "techno", "dnb",
              "ambient", "orchestral", "chamber"]
    check(all(w in genres.BY_ID for w in wanted), "every style asked for is there: " + ", ".join(wanted))
    meters = {g["meter"] for g in G}
    check({"4/4", "3/4", "6/8", "12/8"} <= meters, f"times: {sorted(meters)}")
    check(any(g["swing"] and g["swing"][0] > 0.6 for g in G) and any(g["swing"] is None for g in G),
          "some swing or shuffle, some are straight")

    # Every pattern of every player over every progression.
    written = 0
    problems = []
    for g in G:
        bb = g["bar_beats"]
        lo_t, usual, hi_t = g["tempo"]
        if not (40 <= lo_t <= usual <= hi_t <= 240):
            problems.append(f"{g['id']}: tempo {g['tempo']}")
        for mode in g["progressions"]:
            for root in (0, 7):
                for pi, prog_text in enumerate(genres.progressions_of(g, mode)):
                    prog = grooves.progression(prog_text, bb)
                    beats = grooves.form_beats(prog)
                    if abs(beats / bb - round(beats / bb)) > 1e-9:
                        problems.append(f"{g['id']} {mode} progression {pi}: {beats} beats is not whole bars")
                    for ti, spec in enumerate(g["band"]):
                        low, high = spec["range"]
                        family = genres.kit_family(spec)
                        for pat in genres.grooves_of(spec):
                            for bars in (1, 4, 8):
                                fill = pat if pat.get("fill") else None
                                use = genres.grooves_of(spec)[0] if fill else pat
                                notes = genres.write(g, spec, use, prog_text, root, mode, bars, family=family,
                                                     fill=fill, crash=bars > 1)
                                written += 1
                                end = bars * bb
                                if not notes:
                                    problems.append(f"{g['id']} {spec['name']} {pat['name']}: no notes")
                                for n in notes:
                                    if not (0 <= n["beat"] < end and n["beat"] + n["length"] <= end + 1e-6
                                            and n["length"] > 0 and 1 <= n["velocity"] <= 127):
                                        problems.append(f"{g['id']} {spec['name']} {pat['name']}: {n} outside "
                                                        f"{bars} bars")
                                        break
                                    if spec["role"] != "drums" and not low <= n["pitch"] <= high:
                                        problems.append(f"{g['id']} {spec['name']} {pat['name']}: pitch "
                                                        f"{n['pitch']} outside {low} to {high}")
                                        break
                                    if spec["role"] == "drums" and n["pitch"] not in grooves._KEY_NAME[family]:
                                        problems.append(f"{g['id']} {spec['name']}: key {n['pitch']} not in the "
                                                        f"{family} kit")
                                        break
    check(not problems, f"{written:,} patterns written, every note inside its bars and its instrument's range"
          + ("" if not problems else ": " + "; ".join(problems[:6])))

    # Every genre has drums (three grooves and a fill), bass, chords and a melody.
    kinds = {}
    for g in G:
        roles = [t["role"] for t in g["band"]]
        drum = next((t for t in g["band"] if t["role"] == "drums"), None)
        grooves_ok = drum is None or (len([p for p in drum["patterns"] if not p.get("fill")]) >= 3
                                      and genres.fill_of(drum) is not None)
        melodic = [t for t in g["band"] if t["role"] != "drums"]
        kinds[g["id"]] = (grooves_ok and "bass" in roles and ("chords" in roles or "pad" in roles or "arp" in roles)
                          and "lead" in roles and all(len(t["patterns"]) >= 1 for t in melodic)
                          and all(len(t["patterns"]) >= 3 for t in melodic if t["role"] in ("bass", "chords", "lead")))
    no_drums = [g["id"] for g in G if not any(t["role"] == "drums" for t in g["band"])]
    check(all(kinds.values()), "every genre: three drum grooves and a fill (where it has drums), three bass lines, "
          "chords, three melodies" + ("" if all(kinds.values()) else f": {[k for k, v in kinds.items() if not v]}"))
    check(set(no_drums) == {"bluegrass", "chamber", "minuet", "orchestral"},
          f"only these have no drum kit, as they have none: {no_drums} (the orchestra has timpani)")

    # A new song: every genre, every length, its own key and the other mode.
    made = 0
    problems = []
    for g in G:
        bb = g["bar_beats"]
        for bars in g["lengths"]:
            for key in genres.key_choices(g)[::7]:
                song, words = genres.new_song(g["id"], key=key, bars=bars)
                made += 1
                beats = bars * bb
                if song.end() != beats:
                    problems.append(f"{g['id']} {bars} bars {key}: ends at beat {song.end()}, not {beats}")
                if song.meter.changes != [(1, g["sig"])]:
                    problems.append(f"{g['id']}: the song is not in {g['meter']}: {song.meter.changes}")
                if any(not song.meter.on_bar_line(s["beat"]) or s["beat"] % bb for s in song.sections):
                    problems.append(f"{g['id']}: a section not at the start of a bar: {song.sections}")
                if (song.root, song.mode) != key or not song.tempo == g["tempo"][1]:
                    problems.append(f"{g['id']}: key or tempo not as asked")
                if not words.startswith(f"A new song, {g['name']}"):
                    problems.append(f"{g['id']}: said {words!r}")
                for t in song.tracks:
                    for item in t["items"]:
                        lp = item["loop"]
                        if not parts.is_part(lp) or item["start"] % bb or not song.meter.on_bar_line(item["start"]):
                            problems.append(f"{g['id']} {t['name']}: {lp['name']} at {item['start']}")
                # Saved and read back, the same.
                data = song.to_json()
                path = os.path.join(SCRATCH, "song.sona-song")
                song.save(path)
                back = song_mod.Song.load(path)
                if back.to_json() != data:
                    problems.append(f"{g['id']}: not the same after saving")
    check(not problems, f"{made} new songs: in the genre's own time signature, they end where they should, sections "
          "and parts on its bar lines, saved and read back the same" + ("" if not problems else ": " + "; ".join(problems[:5])))

    song, words = genres.new_song("rock", bars=32)
    check([s["name"] for s in song.sections] == ["Intro", "Verse", "Chorus", "Verse 2", "Outro"]
          and [s["beat"] / 4 + 1 for s in song.sections] == [1, 5, 13, 21, 29],
          f"rock, 32 bars: {[(s['name'], s['beat']) for s in song.sections]}")
    check(words == "A new song, Rock: 5 tracks (Drums, Bass, Rhythm guitar, Organ, Lead guitar), 124 beats a "
          "minute, E major, 32 bars: Intro, Verse, Chorus, Verse 2, Outro. Space plays it.", f"said: {words}")
    drums = song.tracks[0]
    check(drums["instrument"]["plugin"].endswith("RedZeppelin") and song.tracks[1]["instrument"]["midi_program"] == 34,
          "rock's drums are the Red Zeppelin kit, its bass a picked electric bass")
    intro = [t["name"] for t in song.tracks if any(i["start"] == 0 for i in t["items"])]
    check(intro == ["Rhythm guitar", "Organ"], f"calm at first: the intro has only {intro}")
    lead_at = [i["start"] / 4 + 1 for i in song.tracks[4]["items"]]
    check(lead_at == [13, 29], f"the lead plays only in the chorus, and the last chord with everyone: bars {lead_at}")
    last = [i for t in song.tracks for i in t["items"] if i["start"] == 28 * 4]
    check(all(i["loop"]["name"].endswith("the ending") for i in last) and len(last) == 5,
          f"every track ends together: {[i['loop']['name'] for i in last]}")

    song, words = genres.new_song("blues", bars=36)
    check([s["name"] for s in song.sections] == ["Verse", "Solo", "Verse 2"] and song.end() == 144,
          f"blues, 36 bars: three choruses of twelve: {[s['name'] for s in song.sections]}")
    song, words = genres.new_song("country-waltz", bars=16)
    check(song.end() == 48 and [s["beat"] for s in song.sections] == [0, 24] and song.meter.changes == [(1, (3, 4))]
          and song_mod.bars.end_bar(song) == 16 and [song.meter.bar_of(s["beat"]) for s in song.sections] == [1, 9]
          and "three-four time, 16 bars" in words,
          f"a waltz of 16 bars is in three-four time: 16 bars of three beats, the second section at bar 9; {words}")
    for gid, sig, bar_len in (("jazz-waltz", (3, 4), 3), ("minuet", (3, 4), 3), ("soul-68", (6, 8), 3),
                              ("slow-blues", (12, 8), 6), ("gospel-128", (12, 8), 6), ("pop", (4, 4), 4)):
        if gid not in genres.BY_ID:
            check(False, f"{gid} is a genre")
            continue
        song, words = genres.new_song(gid, bars=genres.BY_ID[gid]["lengths"][0])
        check(song.meter.changes == [(1, sig)] and song.meter.bar_length_at(1) == bar_len
              and all(song.meter.on_bar_line(i["start"]) and song.meter.on_bar_line(i["start"] + song_mod.loop_beats(i["loop"]))
                      for t in song.tracks for i in t["items"]),
              f"{gid}: in its real time, {sig[0]}/{sig[1]}, every part from bar line to bar line")
    blues12 = genres.BY_ID["slow-blues"]
    song, words = genres.new_song("slow-blues", bars=12)
    hat12 = sorted({n["beat"] for t in song.tracks[:1] for i in t["items"][:1] for n in i["loop"]["notes"]
                    if n["beat"] < 6})
    check(song.tempo == 90 and "the dotted quarter note at 60" in words and "twelve-eight time" in words
          and song.end() == 72 and hat12 == [i * 0.5 for i in range(12)],
          f"a slow blues in real twelve-eight: bars of six beats, a sound on each of its twelve eighths "
          f"({hat12}), 90 quarter notes a minute, the dotted quarter at 60: {words}")
    check("72 to 114 beats a minute, usually 90, the dotted quarter note at 60" in genres.describe(blues12),
          f"  and said so: {genres.describe(blues12)}")
    song, _w = genres.new_song("jazz", bars=32)
    check([s["name"] for s in song.sections] == ["Intro", "Head", "Solos", "Head 2", "Outro"],
          "jazz calls its sections Head and Solos")

    # Same choice, same notes.
    a = genres.new_song("funk", key=(4, "minor"), bars=16)[0].to_json()
    b = genres.new_song("funk", key=(4, "minor"), bars=16)[0].to_json()
    check(a == b, "the same choice always writes the same song")

    # Any key: the same rhythm in every key, and every note of a chord
    # part is a note of the chord sounding then, every note of a melody
    # one of the scale's or the chord's.
    wrong = []
    tried = 0
    for g in G:
        bb = g["bar_beats"]
        for mode in g["progressions"]:
            prog_text = genres.progressions_of(g, mode)[0]
            prog = grooves.progression(prog_text, bb)
            for spec in g["band"]:
                if spec["role"] == "drums":
                    continue
                for pat in genres.grooves_of(spec):
                    rhythms = set()
                    for root in range(12):
                        notes = genres.write(g, spec, pat, prog_text, root, mode, 4)
                        tried += 1
                        rhythms.add(tuple(sorted({n["beat"] for n in notes})))
                        if pat.get("walk") or "A:" in pat.get("line", "") or "6:" in pat.get("line", "") \
                                or "b7:" in pat.get("line", "") or "N" in pat.get("line", ""):
                            continue       # a walk, or a tumbao, leads into the next chord
                        scale = {(root + i) % 12 for i in grooves.SCALES[genres.scale_of(g, mode)]}
                        for n in notes:
                            # the chord at the note's place, the swing taken away
                            chord = None
                            for b in (n["beat"], round(n["beat"] * 4) / 4, round(n["beat"] * 2) / 2, int(n["beat"])):
                                c = grooves.chord_at(prog, b)
                                if chord is None:
                                    chord = c
                                if c[1] <= b < c[2]:
                                    chord = c
                                    break
                            pcs = set(grooves.chord_pcs(chord[0], root)[0]) | {(root + chord[0][0]) % 12}
                            pcs |= {(root + chord[0][0] + grooves.tone_interval(chord[0], "5")) % 12}
                            if "Q:" in pat.get("chords", ""):
                                pcs.add((root + chord[0][0] + 2) % 12)     # rootless chords have the ninth
                            ok = n["pitch"] % 12 in (pcs | scale if "melody" in pat else pcs)
                            if not ok:
                                wrong.append(f"{g['id']} {spec['name']} {pat['name']} in {root} {mode}: "
                                             f"{n['pitch']} at {n['beat']}")
                                break
                    if len(rhythms) != 1:
                        wrong.append(f"{g['id']} {spec['name']} {pat['name']}: another rhythm in another key")
    check(not wrong, f"{tried:,} patterns in all twelve keys: the same rhythm in each, the notes of its chords "
          "(and of its scale, for a melody)" + ("" if not wrong else ": " + "; ".join(wrong[:6])))

    # Drums on each kind of kit.
    g = genres.BY_ID["rock"]
    spec = g["band"][0]
    fill = genres.fill_of(spec)
    avl = genres.write(g, spec, spec["patterns"][0], "I", 0, "major", 2, family="avl", fill=fill)
    own = genres.write(g, spec, spec["patterns"][0], "I", 0, "major", 2, family="sona", fill=fill)
    check(41 in {n["pitch"] for n in avl} and 48 not in {n["pitch"] for n in avl} and 48 in {n["pitch"] for n in own},
          "a fill's toms: the AVL kit's floor tom (41), not its hi-hat swish (48); Sona Studio's kit's high tom (48)")
    check(grooves.remap_drums(avl, "avl", "sona") == own,
          "a drum part moved from the AVL kit's keys to Sona Studio's kit is what was written for that kit")
    sal = genres.BY_ID["salsa"]
    perc = genres.write(sal, sal["band"][0], sal["band"][0]["patterns"][0], "i", 0, "minor", 2, family="busk")
    check({48, 41, 51} <= {n["pitch"] for n in perc}, "salsa's percussion: claves (48), congas (41) and the cowbell "
          "(51) of Buskman's Holiday")
    gone = genres.instrument_for(spec, have=set())
    check(gone == ("drums", None, "sona"), "with no AVL kits on the computer, Sona Studio's own kit plays")
    no_gm = genres.instrument_for(genres.BY_ID["pop"]["band"][1], have={genres.AVL + "BlackPearl"})
    check(no_gm == ("electric-bass", None, None), "with no General MIDI Synth, Sona Studio's own bass plays")
    vsco = [{"name": "Violin section, held", "sfz": "vsco2/ViolinEnsSusVib.sfz", "pack": "vsco2", "family": "Strings"}]
    strings = genres.instrument_for(genres.BY_ID["orchestral"]["band"][2], sampled=vsco)
    check(strings[1] and strings[1].get("sfz") == "vsco2/ViolinEnsSusVib.sfz" and "gain_db" not in strings[1],
          "with VSCO 2 there, the orchestra's strings are its violin section (to be measured for loudness)")

    # Swing moves the second eighth note; a straight genre does not.
    g = genres.BY_ID["jazz"]
    spec = g["band"][2]
    comp = genres.write(g, spec, spec["patterns"][0], "I", 0, "major", 1)
    check(any(abs(n["beat"] - (1 + 0.62)) < 0.002 for n in comp),
          f"jazz swings: the and of two is played at beat {[n['beat'] for n in comp][-1]} (1.62 of 0 to 4)")
    pop = genres.BY_ID["pop"]
    eighths = genres.write(pop, pop["band"][2], pop["band"][2]["patterns"][1], "I", 0, "major", 1)
    check(sorted({n["beat"] for n in eighths}) == [i / 2 for i in range(8)], "pop's eighth notes stay straight")
    blues = genres.BY_ID["blues"]
    shuffle = genres.write(blues, blues["band"][1], blues["band"][1]["patterns"][0], "I7", 0, "major", 1)
    check([round(n["beat"], 3) for n in shuffle][:2] == [0, 0.667], f"the blues bass shuffles: "
          f"{[round(n['beat'], 3) for n in shuffle][:4]}")
    hat = [n["beat"] for n in genres.write(blues, blues["band"][0], blues["band"][0]["patterns"][0], "I7", 0, "major", 1,
                                            family="avl") if n["pitch"] == 42]
    check([round(b, 3) for b in hat] == [0, 0.667, 1, 1.667, 2, 2.667, 3, 3.667],
          f"the shuffle's hi-hat, written in triplets, is not swung again: {[round(b, 3) for b in hat]}")

    # Waltz notes stay in bars of three.
    w = genres.BY_ID["country-waltz"]
    bass = genres.write(w, w["band"][1], w["band"][1]["patterns"][0], "I IV", 0, "major", 4)
    check([n["beat"] for n in bass] == [0, 3, 6, 9], f"a waltz bass on each bar's one: {[n['beat'] for n in bass]}")

    # A melody's phrases answer: the second ends on the chord's root.
    g = genres.BY_ID["pop"]
    tune = genres.write(g, g["band"][4], g["band"][4]["patterns"][0], "I V vi IV", 0, "major", 4)
    last = max(tune, key=lambda n: n["beat"])
    check(last["pitch"] % 12 == 5, f"the pop tune's answer ends on the root of its chord, F: {last['pitch']}")
    check(all(n["pitch"] % 12 in (0, 2, 4, 5, 7, 9, 11) for n in tune), "and every note is in C major")

    # Every player has more to choose from (December 11, 2026): ten drum
    # grooves and the roll fills, eight bass lines, eight chord patterns,
    # six tunes; the genre's own first, in their places; names not doubled.
    for g in genres.GENRES:
        for spec in g["band"]:
            pats = spec["patterns"]
            grooves_n = len([p for p in pats if not p.get("fill")])
            want = {"drums": 10, "bass": 8, "chords": 8, "lead": 6}.get(spec["role"], 0)
            if grooves_n < want or len({p["name"] for p in pats}) != len(pats):
                check(False, f"{g['id']}, {spec['name']}: {grooves_n} patterns, names {len({p['name'] for p in pats})} of {len(pats)}")
                break
        else:
            continue
        break
    else:
        check(True, "every genre's players: 10 drum grooves, 8 bass lines, 8 chord patterns, 6 tunes at least, "
                    "each name once")
    trap = genres.BY_ID["trap"]["band"][0]
    roll = next(p for p in trap["patterns"] if p["name"] == "Hi-hat roll fill")
    notes = genres.write(genres.BY_ID["trap"], trap, roll, "i", 0, "minor", 1, family="gm")
    hats = [n for n in notes if n["pitch"] == 42 and n["beat"] >= 3]
    check(len(hats) == 8 and hats[0]["velocity"] < hats[-1]["velocity"],
          f"trap's hi-hat roll fill: eight thirty-seconds on the last beat, rising ({[n['velocity'] for n in hats]})")
    for g in genres.GENRES:
        for spec in g["band"]:
            for p in spec["patterns"]:
                try:
                    genres.write(g, spec, p, genres.progressions_of(g, genres.modes_of(g)[0])[0], 0,
                                 genres.modes_of(g)[0], 2, family="gm")
                except Exception as e:  # noqa: BLE001
                    check(False, f"{g['id']}, {spec['name']}, {p['name']}: {e}")

    # Grooves: a pattern as a part on its own.
    part = genres.groove_part("reggae", 0, 0, 0, 9, "minor")
    check(part["bars"] == 2 and part["_family"] == "avl" and part["sound"] == "drums"
          and part["name"] == "Reggae, Drums: One drop", f"a drum groove copied alone: {part['name']}, {part['bars']} bars")
    first_fill = next(i for i, p in enumerate(genres.grooves_of(genres.BY_ID["country-waltz"]["band"][0])) if p.get("fill"))
    part = genres.groove_part("country-waltz", 0, first_fill, 0, 2, "major")
    check(part.get("beats") == 3 and part.get("meter") == [3, 4] and len({n["beat"] for n in part["notes"]}) > 2,
          f"a waltz's fill copied alone: one bar of three-four, and it says its time: {part}")
    part = genres.groove_part("country-waltz", 0, 0, 0, 2, "major")
    four = song_mod.Song()
    _i, said = four.paste(part, 0, 0)
    check("is in three-four time and the song is in four-four time here, so its bars are not the song's" in said,
          f"  pasted into a song in four-four, that is said: {said}")
    three = song_mod.Song()
    three.meter.set([(1, (3, 4))])
    _i, said = three.paste(part, 0, 0)
    check("time" not in said, f"  into a waltz, nothing more is said: {said}")
    part = genres.groove_part("blues", 1, 0, 0, 9, "major")
    check(part["bars"] == 12 and part["_instrument"]["midi_program"] == 33,
          "a blues bass line copied alone: the twelve bars, played by a fingered bass on a new track")
    said = genres.pattern_words(genres.BY_ID["pop"], genres.BY_ID["pop"]["band"][1],
                                genres.BY_ID["pop"]["band"][1]["patterns"][0], "I V vi IV", 0, "major")
    check(said == "Following the kick: the root, with the kick. Over C, G, A minor, F", f"a line of Grooves: {said}")
    said = genres.pattern_words(genres.BY_ID["jazz"], genres.BY_ID["jazz"]["band"][1],
                                genres.BY_ID["jazz"]["band"][1]["patterns"][0], genres.JAZZ_MAJOR, 5, "major")
    check(said.endswith("Over G minor seventh, C seventh, F major seventh, G minor seventh, C seventh, "
                        "F major seventh, D seventh"), f"in F, with flats: {said}")
    check(genres.describe(genres.BY_ID["salsa"]).startswith("Latin: salsa: the clave"), "a genre described")

    # The words chosen (words.py): classical and jazz words read sensibly.
    from sonastudio import words
    said = {}
    for m in words.MODES:
        words.set_mode(m)
        _s, t = genres.new_song("jazz", bars=16)
        g = genres.BY_ID["jazz"]
        said[m] = (words.text(t), words.text(genres.pattern_words(g, g["band"][1], g["band"][1]["patterns"][0],
                                                                  genres.JAZZ_MAJOR, 5, "major")))
    # Automatic words: each genre's new song has its words, says itself in
    # them and says so once; a groove pasted on an empty song decides too.
    wrong = []
    for g in genres.GENRES:
        words.choose(words.AUTOMATIC)
        words.follow(None)
        s, t = genres.new_song(g["id"], bars=g["lengths"][0])
        fam = words.family_of_genre(g["id"])
        if s.words != fam or s.words_from != "genre" or not t.endswith(f"{words.FAMILY_NAMES[fam]} words, from the genre."):
            wrong.append(f"{g['id']}: {s.words} {t[-40:]!r}")
        with words.using(fam):
            if words.tempo(s.tempo) not in t:
                wrong.append(f"{g['id']}: not in its own words: {t!r}")
        empty = song_mod.Song()
        empty.paste(genres.groove_part(g["id"], 0, 0, 0, 0, "major"), 0, 0)
        if empty.words != fam:
            wrong.append(f"{g['id']}: a groove of it decided {empty.words}")
        words.set_mode(words.PRODUCER)
        _s, t = genres.new_song(g["id"], bars=g["lengths"][0])
        if "words, from the genre" in t:
            wrong.append(f"{g['id']}: said with producer words chosen")
    check(not wrong, f"automatic words for all {len(genres.GENRES)} genres: new songs and grooves"
          + ("" if not wrong else ": " + "; ".join(wrong[:5])))
    words.set_mode(words.PRODUCER)
    check(said["classical"][0] == "A new song, Jazz: 4 parts (Drums, Bass, Piano, Tenor saxophone), 140 beats per "
          "minute, Allegro, F major, 16 measures: Head, Solos. Space plays it.", f"classical words: {said['classical'][0]}")
    check(said["jazz"][0] == "A new song, Jazz: 4 parts (Drums, Bass, Piano, Tenor saxophone), 140 beats a minute, "
          "medium tempo, in F, 16 bars: Head, Solos. Space plays it.", f"jazz words: {said['jazz'][0]}")
    check(said["jazz"][1].endswith("Over G minor 7, C 7, F major 7, G minor 7, C 7, F major 7, D 7")
          and said["producer"][1].endswith("D seventh"), f"jazz chord symbols: {said['jazz'][1]}")

    # Song keys pasted parts use: the window does it, but the part plays.
    s = song_mod.Song()
    idx, said = s.paste(genres.groove_part("pop", 1, 0, 0, 0, "major"), 0, 0)
    check(said.startswith("Pasted Pop, Bass: Following the kick on Electric bass, a new track, bars 1 to 4")
          and not any(k.startswith("_") for k in s.tracks[0]["items"][0]["loop"]), f"pasted as a part: {said}")
    check(loops.SOUNDS.get(s.tracks[0]["sound"]) is not None, "on a track of one of Sona Studio's own sounds")


# ----- with the engine -----

def read_wav(path):
    with wave.open(path, "rb") as w:
        rate, channels, frames = w.getframerate(), w.getnchannels(), w.getnframes()
        data = w.readframes(frames)
    s = struct.unpack(f"<{len(data) // 2}h", data)
    return rate, channels, s


def rms_db(samples):
    if not samples:
        return -200.0
    r = math.sqrt(sum(x * x for x in samples) / len(samples)) / 32768
    return 20 * math.log10(r) if r > 0 else -200.0


def start_engine(studio, surge, plugins, scratch):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio.engine import Engine
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch, "TMPDIR": scratch, "XDG_RUNTIME_DIR": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"), "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "SONA_STUDIO_PLUGIN_PATH": surge + (":" + plugins if plugins else ""), "SONA_STUDIO_AUDIO": "null",
    }
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env,
                    stderr=open(os.path.join(scratch, "engine.log"), "w"))
    check(engine.ready.wait(60) and not engine.gone, "the engine starts")
    found = engine.call("scan", timeout=300)
    have = {d["key"] for d in found.get("instruments", [])}
    return engine, have


def measure_gains(studio, surge, plugins):
    from sonastudio import genres, sounds
    scratch = tempfile.mkdtemp(prefix="genres-measure-")
    engine, have = start_engine(studio, surge, plugins, scratch)
    drums_dir = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    done = set()
    for g in genres.GENRES:
        for spec in g["band"]:
            base, inst, _family = genres.instrument_for(spec, have)
            if inst is None:
                continue
            key = inst.get("midi_program", inst.get("plugin"))
            if key in done:
                continue
            done.add(key)
            notes, beats = sounds.phrase(base)
            own = engine.call("measure", timeout=120, sound=sounds.engine_sound(None, base, drums_dir, patches),
                              notes=notes, length=beats)
            new = engine.call("measure", timeout=120, sound=sounds.engine_sound(dict(inst, gain_db=0), base, drums_dir,
                                                                                  patches), notes=notes, length=beats)
            target = own["rms_db"] + sounds.gain_of(None, base)
            print(f"    {key!r}: {sounds.balance(target, new['rms_db'], new['peak_db'])},   # {inst['name']} for {base}")


def engine_tests(studio, surge, plugins, demos=None):
    from sonastudio import genres
    scratch = tempfile.mkdtemp(prefix="genres-engine-")
    engine, have = start_engine(studio, surge, plugins, scratch)
    check(genres.GM_SYNTH in have and genres.AVL + "BuskmansHoliday" in have,
          "the General MIDI Synth and the AVL kits are there")
    drums_dir = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")

    def render(song, name, start=0, end=None):
        r = engine.call("song", timeout=300, bpm=song.tempo, master_db=song.master_db(),
                        effects=song.engine_effects(), tracks=song.engine_tracks(drums_dir, patches))
        if not r.get("ok") or r.get("problems"):
            return None, r
        path = os.path.join(demos or scratch, name + ".wav")
        r2 = engine.call("render", timeout=600, path=path, start=start, end=end or song.end(), tail=1.5,
                         measure=True)
        return (path if r2.get("ok") else None), r2

    tried = ["pop", "rock", "jazz", "salsa", "reggae", "orchestral", "folk", "house", "country-waltz", "slow-blues"]
    if demos:
        os.makedirs(demos, exist_ok=True)
        tried = [g["id"] for g in genres.GENRES]
    for gid in tried:
        g = genres.BY_ID[gid]
        song, _w = genres.new_song(gid, bars=32 if g["lengths"][-1] == 32 else g["lengths"][-1], have=have)
        # 20 to 30 seconds: from the start of the verse (or the song).
        start = song.sections[1]["beat"] if len(song.sections) > 2 else 0.0
        seconds_per_beat = 60.0 / song.tempo
        end = min(song.end(), start + max(4, round(26 / seconds_per_beat / 4)) * 4)
        path, r = render(song, f"{gid}", start, end)
        if path is None:
            check(False, f"{g['name']}: rendered: {r}")
            continue
        rate, channels, s = read_wav(path)
        peak = max(abs(x) for x in s) / 32768
        level = rms_db(s)
        check(level > -30 and peak < 0.999 and not r.get("too_loud"),
              f"{g['name']}: {len(s) / channels / rate:.1f} s, RMS {level:.1f} dB, peak {peak:.2f}, "
              f"{r.get('lufs', 0):.1f} LUFS")
        if demos:
            continue
        # Each track heard on its own, where it plays.
        quiet = []
        for i, t in enumerate(song.tracks):
            if not t["items"]:
                continue
            for j, other in enumerate(song.tracks):
                other["solo"] = j == i
            first = t["items"][0]
            a = first["start"]
            b = min(song.end(), a + first["loop"]["bars"] * 4)
            p, _r = render(song, f"{gid}-{i}", a, b)
            for other in song.tracks:
                other["solo"] = False
            if p is None:
                quiet.append(f"{t['name']} (not rendered)")
                continue
            lvl = rms_db(read_wav(p)[2])
            if lvl < -45:
                quiet.append(f"{t['name']} {lvl:.0f} dB")
        check(not quiet, f"  every track of {g['name']} is heard on its own" + (f": {quiet}" if quiet else ""))
    engine.call("song", timeout=60, bpm=120, tracks=[])


SCRATCH = tempfile.mkdtemp(prefix="studio-genres-")


def main():
    args = sys.argv[1:]
    plugins = ""
    if "--plugins" in args:
        i = args.index("--plugins")
        plugins = args[i + 1]
        del args[i:i + 2]
    demos = None
    if "--demos" in args:
        i = args.index("--demos")
        demos = args[i + 1]
        del args[i:i + 2]
    if args[:1] == ["--engine"] and len(args) == 3:
        sys.path.insert(0, os.path.join(args[1], "share", "sona-studio"))
        engine_tests(args[1], args[2], plugins, demos)
        return finish()
    if args[:1] == ["--measure"] and len(args) == 3:
        sys.path.insert(0, os.path.join(args[1], "share", "sona-studio"))
        measure_gains(args[1], args[2], plugins)
        return 0
    if len(args) != 1:
        print(__doc__)
        return 2
    os.environ["XDG_CONFIG_HOME"] = os.path.join(SCRATCH, "config")
    model_tests(args[0])
    return finish()


if __name__ == "__main__":
    sys.exit(main())
