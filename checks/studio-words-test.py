#!/usr/bin/env python3
"""checks/studio-words-test.py: Sona Studio's word modes, producer,
classical, jazz and band, and automatic words (sona-studio/sonastudio/words.py), with no window and
no engine.

    python3 checks/studio-words-test.py SONA

SONA is the Sona folder. It checks the tempo markings at their edges,
dynamics both ways, note names with sharps, flats and octaves, note
values with dots and triplets, places counted "1 e and a", the words
changed in any text (and the names kept), and that with musicians' words
off everything says exactly what it said before. Then the jazz words:
tempo words at their edges, levels both ways, chord symbols (and when it
is not sure), places as counted, pushes, takes and laying out; the old
saved choice read as classical; and that producer and classical words
are as they were. Then the band words (tempo words and levels at their
edges, plain chord names, take, sitting out, the mix too loud), and
automatic words: every genre and every loop style has its words; a song
decides from its genre or its first loops and then stays; a fixed choice
wins; the song file keeps them, and an old song without them is read
from its loops; an old choice stays fixed. The choice is kept in a scratch XDG_CONFIG_HOME, never
the person's own.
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


def producer_words(words, notes, song_mod):
    """Producer words for many things at once, as they always were."""
    same(words.mode(), "producer", "producer words")
    want = {
        "text": "Deleted the track Piano. Tidied the timing of Part 1. Drum kit muted. Drum kit plays again.",
        "tempo": "240 beats a minute", "key": "B flat minor", "major key": "F major",
        "volume": "4 decibels louder", "chord": "C major seventh", "chord over": "C major seventh",
        "minor 7 played": "D minor seventh", "shell": "C 3, E 3, A sharp 3",
        "note": "C sharp 4, bar 1 beat 4 and a half, a quarter note, loud",
        "struck": "medium", "section examples": "Verse or Chorus",
        "whole loop": "the whole song", "pushed": "",
    }
    got = {
        "text": words.text(want["text"]),
        "tempo": words.tempo(240), "key": words.key("B flat minor"), "major key": words.key("F major"),
        "volume": song_mod.volume_words(4), "chord": notes.played_words([48, 52, 55, 59]),
        "chord over": notes.played_words([52, 55, 59, 60]),
        "minor 7 played": notes.played_words([62, 65, 69, 72]), "shell": notes.played_words([48, 52, 58]),
        "note": notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
        "struck": notes.loudness_words(90), "section examples": words.section_examples(),
        "whole loop": words.whole_song_loop(), "pushed": words.pushed(3.5, 1.0),
    }
    for k in want:
        same(got[k], want[k], f"producer: {k}")
    return got


def classical_words(words, notes, song_mod):
    """Classical words for many things at once, as PR 233 made them."""
    same(words.mode(), "classical", "classical words")
    want = {
        "text": "Deleted the part Piano. Tidied the rhythm of Passage 1. Drum kit muted. Drum kit plays again.",
        "tempo": "240 beats per minute, Prestissimo", "key": "B flat minor", "volume": "forte",
        "chord": "C major seventh", "note": "C sharp 4, quarter note, measure 1, the and of beat 4, forte",
        "struck": "forte", "change": "Bass: louder, now forte.",
        "too loud": "The music is too loud at measure 9 and will distort. Turn it down about 3 steps: "
                    "Control+Shift+Down softens the whole song; Control+Down in Song, one part.",
        "still": "Still too loud at measure 9: turn it down about 1 step more.",
        "export": " Careful: the music is too loud in places, and the sound file distorts there. "
                  "Turn the whole song down with Control+Shift+Down, then export it again.",
        "section examples": "Verse or Chorus", "whole loop": "the whole song", "place": "Measure 9, beat 3",
        "span": "measures 9 to 16", "pushed": "",
    }
    got = {
        "text": words.text("Deleted the track Piano. Tidied the timing of Part 1. Drum kit muted. "
                           "Drum kit plays again."),
        "tempo": words.tempo(240), "key": words.key("B flat minor"), "volume": song_mod.volume_words(4),
        "chord": notes.played_words([48, 52, 55, 59]),
        "note": notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
        "struck": notes.loudness_words(110), "change": words.change("Bass", 3, 4),
        "too loud": words.too_loud(9, 3, False, False), "still": words.too_loud(9, 1, True, True),
        "export": words.export_too_loud(), "section examples": words.section_examples(),
        "whole loop": words.whole_song_loop(), "place": song_mod.place_words(34),
        "span": song_mod.bars_words(32, 64), "pushed": words.pushed(3.5, 1.0),
    }
    for k in want:
        same(got[k], want[k], f"classical: {k}")
    return got


def jazz_checks(words, notes, song_mod, scratch):
    import json
    cfg = os.path.join(scratch, "config", "sona-studio", "words.json")

    # ----- the choice: three modes, and the first version's choice -----
    for kept, mode in [({"musicians_words": True}, "classical"), ({"musicians_words": False}, "producer"),
                       ({"words": "jazz"}, "jazz"), ({"words": "classical"}, "classical"),
                       ({"words": "producer"}, "producer"), ({"words": "bebop"}, "producer"),
                       ({"words": "bebop", "musicians_words": True}, "classical"), ([], "producer")]:
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump(kept, f)
        words.load()
        same(words.mode(), mode, f"kept as {json.dumps(kept)}: {mode}")
    with open(cfg, "w", encoding="utf-8") as f:
        f.write("not json")
    words.load()
    same(words.mode(), "producer", "a damaged file: producer words")
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"musicians_words": True}, f)
    words.load()
    words.save()
    same(json.load(open(cfg, encoding="utf-8")), {"words": "classical"}, "the old choice is saved anew as classical")
    words.set_mode("jazz")
    words.save()
    words.set_mode("producer")
    same(words.load(), True, "jazz kept, and read again")
    same(words.mode(), "jazz", "jazz read again")
    same(json.load(open(cfg, encoding="utf-8")), {"words": "jazz"}, "kept as {\"words\": \"jazz\"}")
    same(words.on(), True, "jazz words differ from the producer's")
    same(words.classical(), False, "jazz is not classical")
    for m in ("producer", "classical", "jazz"):
        check(m in words.MENU_LABELS, f"a line in F10, Words, for {m}: {words.MENU_LABELS.get(m)!r}")
    same(words.text(words.MENU_LABELS["producer"]), "Producer words (bars, decibels, parts)",
         "(the menu lines are kept from words_menu: this is why)")
    check(words.switched_words().startswith("Jazz words: bars and beats as counted"),
          f"switching to jazz says so: {words.switched_words()!r}")

    # ----- tempo words, at their edges -----
    for bpm, want in [(40, "ballad tempo"), (79, "ballad tempo"), (80, "medium-slow tempo"),
                      (99, "medium-slow tempo"), (100, "medium tempo"), (149, "medium tempo"),
                      (150, "medium-up tempo"), (179, "medium-up tempo"), (180, "up-tempo"), (239, "up-tempo"),
                      (240, "burning tempo"), (300, "burning tempo")]:
        same(words.jazz_tempo(bpm), want, f"jazz: {bpm} beats a minute")
    same(words.tempo(132), "132 beats a minute, medium tempo", "jazz: tempo said")
    same(words.tempo(60), "60 beats a minute, ballad tempo", "jazz: a ballad")
    check("swing" not in words.tempo(132) and "straight" not in words.tempo(132), "no feel is claimed")
    same(words.key("F major"), "in F", "jazz: a major key")
    same(words.key("B flat minor"), "in B flat minor", "jazz: a minor key")
    same(words.key("F sharp major"), "in F sharp", "jazz: F sharp")

    # ----- levels, both ways -----
    for db, want in [(-16, "a whisper"), (-12, "very soft"), (-8, "soft"), (-4, "medium soft"), (0, "medium"),
                     (4, "medium loud"), (8, "loud"), (12, "shouting"), (1, "a little over medium"),
                     (2, "between medium and medium loud"), (3, "a little under medium loud"),
                     (-1, "a little under medium"), (-6, "between soft and medium soft"),
                     (-15, "a little over a whisper"), (-17, "softer than a whisper"), (-22, "softer than a whisper"),
                     (-23, "nearly silent"), (-30, "nearly silent"), (13, "louder than shouting")]:
        same(words.dynamics(db), want, f"jazz: {db} decibels from normal")
        same(song_mod.volume_words(db), want, f"jazz: song.py says {db} the same way")
    same(words.change("Bass", 3, 4), "Bass: up a step, now medium loud.", "jazz: up onto a level")
    same(words.change("Bass", 0, -1), "Bass: down a step, a little under medium.", "jazz: down a step")
    same(words.change("Bass", 0, 4), "Bass: up, now medium loud.", "jazz: up by more than a step")
    same(words.change("Bass", 4, 0), "Bass: down, now medium.", "jazz: down by more than a step")
    s = song_mod.Song()
    s.tracks.append({"id": 1, "name": "Bass", "sound": "electric-bass", "items": []})
    for _ in range(3):
        s.step_volume(0, 1)
    same(s.step_volume(0, 1), "Bass: up a step, now medium loud.", "jazz: the fourth press is medium loud")
    same(s.row_words(s.tracks[0]), "Bass, medium loud", "jazz: the part's line")
    same(s.step_song_volume(-1), "The whole song: down a step, a little under medium.", "jazz: the whole song")
    for _ in range(40):
        last = s.step_volume(0, -1)
    same(last, "Bass is as quiet as it goes: nearly silent. M mutes it.", "jazz: as quiet as it goes")
    same(words.text(last, ["Bass"]), "Bass is as quiet as it goes: nearly silent. M lays it out.",
         "jazz: ... said with M lays it out")
    same(s.undo(), "Undid: volume of Bass, medium loud to nearly silent.", "jazz: undo says levels")
    s.tracks[0]["mute"] = True
    same(words.text(s.row_words(s.tracks[0]), ["Bass"]), "Bass, laying out, medium loud", "jazz: muted is laying out")
    same(notes.loudness_words(20), "very soft", "jazz: a note struck very soft")
    same(notes.loudness_words(110), "loud", "jazz: a note struck loud")
    same(words.too_loud(9, 3, False, False),
         "The band is too loud at bar 9 and will distort. Bring it down about 3 steps: Control+Shift+Down brings "
         "the whole song down; Control+Down in Song, one part.", "jazz: too loud, the first time")
    same(words.too_loud(9, 1, False, True), "The band is too loud at bar 9 and will distort. Bring it down about "
         "1 step.", "jazz: too loud again")
    same(words.too_loud(12, 2, True, True), "Still too loud at bar 12: bring it down about 2 steps more.",
         "jazz: still too loud")
    check("band is too loud" in words.export_too_loud(), f"jazz: the export warning: {words.export_too_loud()!r}")

    # ----- places, as counted -----
    same(song_mod.place_words(0), "Bar 1", "jazz: the start")
    same(song_mod.place_words(34), "Bar 9, beat 3", "jazz: bar 9, beat 3")
    same(song_mod.place_words(34, False), "bar 9, beat 3", "jazz: in a sentence")
    same(song_mod.bars_words(32, 36), "bar 9", "jazz: one bar")
    same(song_mod.bars_words(32, 64), "bars 9 to 16", "jazz: an 8-bar phrase")
    for beat, want in [(4.0, "bar 2, on the one"), (5.0, "bar 2, beat two"), (6.0, "bar 2, beat three"),
                       (7.0, "bar 2, beat four"), (4.5, "bar 2, the and of one"), (5.5, "bar 2, the and of two"),
                       (6.5, "bar 2, the and of three"), (7.5, "bar 2, the and of four"),
                       (6.25, "bar 2, the e of three"), (7.75, "bar 2, the a of four"),
                       (5.1, "a little after bar 2, beat two"), (3.92, "a little before bar 2, on the one"),
                       (35.0, "bar 9, beat four")]:
        same(notes.place_words(beat), want, f"jazz: a note at {beat}")
    same(notes.place_words(4.0, True), "Bar 2, on the one", "jazz: with a capital")
    same(words.pushed(3.5, 1.0), "pushed into bar 2", "jazz: the and of four, over the bar line")
    same(words.pushed(15.5, 2.0), "pushed into bar 5", "jazz: a pickup into bar 5")
    same(words.pushed(3.5, 0.5), "", "jazz: the and of four, ending at the bar line: not pushed")
    same(words.pushed(2.5, 2.0), "", "jazz: the and of three: not pushed")
    same(words.pushed(3.6, 1.0), "", "jazz: not quite on the and of four: not pushed")
    same(notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
         "C sharp 4, quarter note, bar 1, the and of four, pushed into bar 2, loud", "jazz: a pushed note")
    same(notes.describe({"pitch": 70, "beat": 0.5, "length": 0.5, "velocity": 90}, part_start=8.0, flats=True),
         "B flat 4, eighth note, bar 3, the and of one, medium", "jazz: an eighth note in a take")
    same(notes.describe({"pitch": 38, "beat": 1.0, "length": 0.25, "velocity": 100}, drum_track=True),
         "snare, bar 1, beat two, loud", "jazz: a drum")
    same(notes.length_words(1 / 3), "triplet eighth note", "jazz: a triplet")
    same(notes.length_words(16.0), "4 bars", "jazz: a long note in bars")

    # ----- words in any text -----
    for before, want in [
            ("Deleted the track Piano.", "Deleted the part Piano."),
            ("Recorded a part on the track Piano.", "Recorded a take on the part Piano."),
            ("Tidied the timing of Part 1 to sixteenth notes.", "Tightened the time of Take 1 to sixteenth notes."),
            ("The timing of Part 1 is tidy already.", "The time of Take 1 is tight already."),
            ("Tidy the timing (Q)", "Tighten the time (Q)"),
            ("Nothing on Bass here to tidy.", "Nothing on Bass here to tighten."),
            ("Drum kit muted.", "Drum kit is laying out."),
            ("Drum kit plays again.", "Drum kit comes back in."),
            ("Every track is muted.", "Every part is laying out."),
            ("Is it switched on, plugged in and not muted?", "Is it switched on, plugged in and not muted?"),
            ("Bar 9: Drum kit, Basic beat; 4 bars.", "Bar 9: Drum kit, Basic beat; 4 bars."),
            ("Tracks: 3. The track's sound.", "Parts: 3. The part's sound."),
            ("Funk loop, 96 beats a minute, 2 bars", "Funk loop, 96 beats a minute, 2 bars"),
            ("Next clip (Page Down)", "Next clip (Page Down)"),
            ("Track 3, Part 2", "Part 3, Take 2"),
            ("barely, trackpad, partial, timings", "barely, trackpad, partial, timings")]:
        same(words.text(before), want, f"jazz: {before!r}")
    same(words.text("The Bass part track is muted.", ["The Bass part track"]), "The Bass part track is laying out.",
         "jazz: a name is kept")

    # ----- form -----
    same(words.section_examples(), "Intro, Head, A section, Bridge, Solos, Out chorus or Tag", "jazz: section names")
    same(words.whole_song_loop(), "the whole form", "jazz: the loop round the whole song")
    same(words.chorus(2), "Chorus 2.", "jazz: the second time round")

    # ----- chord symbols -----
    C, D, E, F, G, A, B = 48, 50, 52, 53, 55, 57, 59
    for pitches, flats, want in [
            ([C, E, G], False, "C major"), ([A, C + 12, E + 12], False, "A minor"),
            ([B, D + 12, F + 12], False, "B diminished"), ([C, E, G + 1], False, "C augmented"),
            ([C, F, G], False, "C sus 4"), ([C, D, G], False, "C sus 2"),
            ([D, F, A, C + 12], False, "D minor 7"), ([G, B, D + 12, F + 12], False, "G 7"),
            ([C, E, G, B], False, "C major 7"), ([C, E, G, A], False, "C 6"), ([C, E - 1, G, A], True, "C minor 6"),
            ([B, D + 12, F + 12, A + 12], False, "B half-diminished"), ([B, D + 12, F + 12, A - 1 + 12], True,
                                                                         "B diminished 7"),
            ([C, E - 1, G, B], True, "C minor major 7"), ([F, A, C + 12, E - 1 + 12, G + 1 + 12], True,
                                                          "F 7 sharp 9"),
            ([G, B, F + 12, A - 1 + 12], True, "G 7 flat 9"), ([C, E, B - 1, D + 12], True, "C 9"),
            ([D, F, C + 12, E + 12], False, "D minor 9"), ([F, A, E + 12, G + 12], False, "F major 9"),
            ([C, E, A, D + 12], False, "C 6 9"), ([G, B, F + 12, E + 12], False, "G 13"),
            ([C, F, G, B - 1], True, "C 7 sus 4"), ([C, E, G + 1, B - 1], True, "C 7 sharp 5"),
            ([C, E, G, B - 1, F + 1 + 12], True, "C 7 sharp 11"), ([F, A, E + 12, B + 12], False,
                                                                   "F major 7 sharp 11"),
            ([C, E, G, D + 12], False, "C add 9"), ([D, F, C + 12, G + 12], False, "D minor 11"),
            # shells: root, third, seventh, no fifth
            ([C, E, B - 1], True, "C 7"), ([C, E - 1, B - 1], True, "C minor 7"), ([C, E, B], False, "C major 7"),
            # inversions and slash chords
            ([E, G, C + 12], False, "C major over E"), ([G, C + 12, E + 12], False, "C major over G"),
            ([E, G, B, C + 12], False, "C major 7 over E"), ([A - 12, C, E, G], False, "A minor 7"),
            ([F - 12, G, B, D + 12], False, "G 7 over F"), ([B - 1 - 12, C, E], True, "C 7 over B flat"),
            ([E - 1, G, B - 1, D + 12], True, "E flat major 7"), ([D - 1, F, A - 1, B + 12], True,
                                                                  "D flat 7"),
            # not sure: the notes are said by name instead
            ([C, C + 1, D], False, None), ([C, D, E, F + 1, G + 1, B - 1], False, None),
            ([C, G], False, None), ([C, C + 12, C + 24], False, None),
            ([C, C + 1, D, D + 1, E, F, F + 1], False, None), ([C, D - 1, G], True, None)]:
        same(words.jazz_chord(pitches, flats), want, f"chord {pitches}")
    same(notes.played_words([D, F, A, C + 12]), "D minor 7", "jazz: a chord played is said as a symbol")
    same(notes.played_words([C, C + 1, D]), "C 3, C sharp 3, D 3", "jazz: not sure, so the notes by name")
    same(notes.played_words([C, G]), "C 3, G 3", "jazz: two notes by name")
    from sonastudio import parts
    song = song_mod.Song()
    song.tracks.append({"id": 1, "name": "Keys", "sound": "electric-piano", "items": []})
    take = {"id": "part", "kind": "part", "name": "Part 1", "category": "Keys", "sound": "electric-piano",
            "bars": 1, "notes": [{"pitch": p, "beat": 0.0, "length": 4.0, "velocity": 90} for p in (D, F, A, C + 12)]
            + [{"pitch": G + 12, "beat": 2.0, "length": 1.0, "velocity": 90}]}
    item = {"start": 4.0, "loop": take}
    song.tracks[0]["items"].append(item)
    edit = parts.Notes(song, 0, item)
    lines = edit.lines()
    same(lines[0], "D 3, whole note, bar 2, on the one, medium, chord: D minor 7", "jazz: the Notes list names the chord")
    same(lines[-1], "G 4, quarter note, bar 2, beat three, medium", "jazz: a note alone has no chord")


def jazz_snapshot(words, notes, song_mod):
    """Jazz words for many things at once, to compare before and after the
    band words and automatic words were added and used."""
    return {
        "text": words.text("Deleted the track Piano. Tidied the timing of Part 1. Drum kit muted. Drum kit plays again."),
        "tempo": words.tempo(132), "key": words.key("F major"), "volume": song_mod.volume_words(2),
        "change": words.change("Bass", 3, 4), "chord": notes.played_words([50, 53, 57, 60]),
        "note": notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
        "place": song_mod.place_words(34), "too loud": words.too_loud(9, 3, False, False),
        "section examples": words.section_examples(), "whole loop": words.whole_song_loop(),
        "export": words.export_too_loud(),
    }


def band_snapshot(words, notes, song_mod):
    return {
        "text": words.text("Deleted the track Piano. Tidied the timing of Part 1. Drum kit muted. Drum kit plays again."),
        "tempo": words.tempo(120), "key": words.key("G major"), "volume": song_mod.volume_words(4),
        "change": words.change("Bass", 0, 1), "chord": notes.played_words([52, 55, 59]),
        "note": notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
        "place": song_mod.place_words(34), "too loud": words.too_loud(9, 3, False, False),
        "section examples": words.section_examples(), "whole loop": words.whole_song_loop(),
        "export": words.export_too_loud(),
    }


def band_checks(words, notes, song_mod):
    """Band words (bars, verse and chorus, plain levels, plain chords)."""
    words.set_mode("band")
    same(words.mode(), "band", "band words")
    same(words.on(), True, "band words differ from the producer's")
    same((words.classical(), words.jazz(), words.band(), words.symbols()), (False, False, True, True),
         "band is neither classical nor jazz, and says keys and chords as symbols")
    check(words.switched_words().startswith("Band words: bars, parts and takes"),
          f"switching to band says so: {words.switched_words()!r}")
    check("band" in words.MENU_LABELS and words.MENU_LABELS["band"] == "Band words (bars, verse, chorus)",
          f"a line in F10, Words, for band: {words.MENU_LABELS.get('band')!r}")

    # ----- tempo words, at their edges -----
    for bpm, want in [(40, "slow"), (79, "slow"), (80, "mid-tempo"), (109, "mid-tempo"), (110, "upbeat"),
                      (139, "upbeat"), (140, "fast"), (240, "fast")]:
        same(words.band_tempo(bpm), want, f"band: {bpm} beats a minute")
    same(words.tempo(120), "120 beats a minute, upbeat", "band: tempo said")
    same(words.key("G major"), "in G", "band: a major key")
    same(words.key("E minor"), "in E minor", "band: a minor key")

    # ----- levels, both ways -----
    for db, want in [(-16, "barely there"), (-12, "very quiet"), (-8, "quiet"), (-4, "soft"), (0, "medium"),
                     (4, "loud"), (8, "very loud"), (12, "full blast"), (1, "a little over medium"),
                     (2, "between medium and loud"), (3, "a little under loud"), (-1, "a little under medium"),
                     (-6, "between quiet and soft"), (-17, "softer than barely there"), (-23, "nearly silent"),
                     (13, "louder than full blast")]:
        same(words.dynamics(db), want, f"band: {db} decibels from normal")
        same(song_mod.volume_words(db), want, f"band: song.py says {db} the same way")
    same(words.change("Bass", 3, 4), "Bass: turned up, now loud.", "band: turned up onto a level")
    same(words.change("Bass", 0, -1), "Bass: turned down, a little under medium.", "band: turned down")
    s = song_mod.Song()
    s.tracks.append({"id": 1, "name": "Bass", "sound": "electric-bass", "items": []})
    for _ in range(3):
        s.step_volume(0, 1)
    same(s.step_volume(0, 1), "Bass: turned up, now loud.", "band: the fourth press is loud")
    same(s.row_words(s.tracks[0]), "Bass, loud", "band: the part's line")
    same(s.step_song_volume(-1), "The whole song: turned down, a little under medium.", "band: the whole song")
    for _ in range(40):
        last = s.step_volume(0, -1)
    same(words.text(last, ["Bass"]), "Bass is as quiet as it goes: nearly silent. M sits it out.",
         "band: as quiet as it goes")
    s.tracks[0]["mute"] = True
    same(words.text(s.row_words(s.tracks[0]), ["Bass"]), "Bass, sitting out, nearly silent", "band: muted is sitting out")
    same(notes.loudness_words(110), "loud", "band: a note struck loud is plainly loud")
    same(words.struck(3), None, "band: notes struck as Sona Studio always says it")
    same(words.too_loud(9, 3, False, False),
         "The mix is too loud at bar 9 and will distort. Turn it down about 3 steps: Control+Shift+Down turns "
         "the whole song down; Control+Down in Song, one part.", "band: too loud, the first time")
    same(words.too_loud(9, 1, False, True), "The mix is too loud at bar 9 and will distort. Turn it down about "
         "1 step.", "band: too loud again")
    same(words.too_loud(12, 2, True, True), "Still too loud at bar 12: turn it down about 2 steps more.",
         "band: still too loud")
    check("the mix is too loud" in words.export_too_loud(), f"band: the export warning: {words.export_too_loud()!r}")

    # ----- places -----
    same(song_mod.place_words(0), "Bar 1", "band: the start")
    same(song_mod.place_words(34), "Bar 9, beat 3", "band: bar 9, beat 3")
    same(song_mod.bars_words(32, 36), "bar 9", "band: one bar")
    same(song_mod.bars_words(32, 64), "bars 9 to 16", "band: bars 9 to 16")
    for beat, want in [(4.0, "bar 2, beat 1"), (5.0, "bar 2, beat 2"), (5.25, "bar 2, the e of beat 2"),
                       (5.5, "bar 2, the and of beat 2"), (5.75, "bar 2, the a of beat 2"),
                       (5.1, "a little after bar 2, beat 2")]:
        same(notes.place_words(beat), want, f"band: a note at {beat}")
    same(words.pushed(3.5, 1.0), "", "band: no pushes (a jazz word)")
    same(notes.describe({"pitch": 61, "beat": 3.5, "length": 1.0, "velocity": 100}),
         "C sharp 4, quarter note, bar 1, the and of beat 4, loud", "band: a note in the Notes list")
    same(notes.length_words(16.0), "4 bars", "band: a long note in bars")

    # ----- words in any text -----
    for before, want in [
            ("Deleted the track Piano.", "Deleted the part Piano."),
            ("Recorded a part on the track Piano.", "Recorded a take on the part Piano."),
            ("Tidied the timing of Part 1 to sixteenth notes.", "Tightened up the timing of Take 1 to sixteenth notes."),
            ("The timing of Part 1 is tidy already.", "The timing of Take 1 is tight already."),
            ("Tidy the timing (Q)", "Tighten up the timing (Q)"),
            ("Drum kit muted.", "Drum kit is sitting out."),
            ("Drum kit plays again.", "Drum kit comes back in."),
            ("Every track is muted.", "Every part is sitting out."),
            ("Is it switched on, plugged in and not muted?", "Is it switched on, plugged in and not muted?"),
            ("Bar 9: Drum kit, Basic beat; 4 bars.", "Bar 9: Drum kit, Basic beat; 4 bars."),
            ("Track 3, Part 2", "Part 3, Take 2"),
            ("barely, trackpad, partial, timings", "barely, trackpad, partial, timings")]:
        same(words.text(before), want, f"band: {before!r}")
    same(words.text("Rhythm guitar track muted.", ["Rhythm guitar track"]), "Rhythm guitar track is sitting out.",
         "band: a name is kept")

    # ----- form -----
    same(words.section_examples(), "Intro, Verse, Pre-chorus, Chorus, Bridge, Solo, Breakdown or Outro",
         "band: section names")
    same(words.whole_song_loop(), "the whole song", "band: the loop round the whole song")

    # ----- chords, plainly -----
    C, D, E, F, G, A, B = 48, 50, 52, 53, 55, 57, 59
    for pitches, flats, want in [
            ([G, B, D + 12], False, "G"), ([E, G, B], False, "E minor"), ([D, F + 1, A, C + 12], False, "D 7"),
            ([C, E, G, D + 12], False, "C add 9"), ([C, E, G, B], False, "C major 7"),
            ([A, C + 12, E + 12, G + 12], False, "A minor 7"), ([B, D + 12, F + 12], False, "B diminished"),
            ([B, D + 12, F + 12, A + 12], False, "B minor 7 flat 5"), ([C, F, G], False, "C sus 4"),
            ([C, E, G + 1], False, "C augmented"), ([F + 1, A, C + 13], False, "F sharp minor"),
            ([B - 1, D + 12, F + 12], True, "B flat"), ([E - 1, G, B - 1], True, "E flat"),
            ([B - 12, D, G], False, "G over B"), ([E, G, B, C + 12], False, "C major 7 over E"),
            ([C, E, A, D + 12], False, "C 6 9"), ([C, E, B - 1, D + 12], True, "C 9"),
            ([C, C + 1, D], False, None), ([C, G], False, None)]:
        same(words.band_chord(pitches, flats), want, f"band chord {pitches}")
        same(words.chord(pitches, flats), want, f"band: words.chord {pitches}")
    same(notes.played_words([E, G, B]), "E minor", "band: a chord played is said plainly")
    same(notes.played_words([G, B, D + 12]), "G", "band: a major chord is its letter")
    from sonastudio import genres, grooves, parts
    g = genres.BY_ID["pop"]
    said = genres.pattern_words(g, g["band"][1], g["band"][1]["patterns"][0], "I V vi IV", 7, "major")
    check(said.endswith("Over G, D, E minor, C"), f"band: a groove's chords: {said}")
    same(grooves.chord_words((0, "m7b5"), 11), "B minor 7 flat 5", "band: a groove's half-diminished")
    same(grooves.chord_words((0, "7"), 2), "D 7", "band: a groove's seventh")
    song = song_mod.Song()
    song.tracks.append({"id": 1, "name": "Keys", "sound": "electric-piano", "items": []})
    take = {"id": "part", "kind": "part", "name": "Part 1", "category": "Keys", "sound": "electric-piano",
            "bars": 1, "notes": [{"pitch": p, "beat": 0.0, "length": 4.0, "velocity": 90} for p in (E, G, B)]}
    item = {"start": 4.0, "loop": take}
    song.tracks[0]["items"].append(item)
    same(parts.Notes(song, 0, item).lines()[0], "E 3, whole note, bar 2, beat 1, medium, chord: E minor",
         "band: the Notes list names the chord")
    words.set_mode("producer")
    same(notes.played_words([E, G, B]), "E minor", "producer: the same chord as always")


def a_loop(loops, styles=None, genre=None, name="Test loop"):
    """A library loop of notes with these styles (or a groove of a genre)."""
    base = next(lp for lp in loops.LOOPS if lp["sound"] == "electric-piano")
    loop = dict(base, name=name)
    if styles is not None:
        loop["styles"] = list(styles)
    if genre is not None:
        loop["_genre"] = genre
    return loop


def automatic_checks(words, notes, song_mod, scratch):
    """Automatic words: the song's style decides, early, and stays; a fixed
    choice wins; old songs and old choices."""
    import json
    from sonastudio import genres, library, loops
    cfg = os.path.join(scratch, "config", "sona-studio", "words.json")

    # ----- the tables: every genre and every style -----
    want = {"producer": ["hip-hop", "trap", "house", "techno", "dnb", "ambient"],
            "classical": ["orchestral", "chamber", "minuet"],
            "jazz": ["jazz", "jazz-waltz", "big-band", "blues", "slow-blues", "funk", "soul", "soul-68", "gospel",
                     "gospel-128"],
            "band": ["pop", "rock", "metal", "country", "country-waltz", "bluegrass", "folk", "salsa", "bossa",
                     "cumbia", "reggaeton", "reggae"]}
    ids = [g["id"] for g in genres.GENRES]
    same(len(ids), 31, "31 genres")
    same(sorted(words.GENRE_FAMILIES), sorted(ids), "every genre has its words, and no others")
    for fam, gids in want.items():
        for gid in gids:
            same(words.family_of_genre(gid), fam, f"genre {gid}: {fam} words")
    same(words.family_of_genre("polka"), "producer", "a genre it does not know: producer words")
    styles = {"Electronic": "producer", "House and techno": "producer", "Bass music": "producer",
              "Dance": "producer", "Hip hop": "producer", "Cinematic": "classical", "Live sounds": "band",
              "World": "band"}
    same(sorted(styles), sorted(library.STYLES), "every style of the loop library")
    for st, fam in styles.items():
        same(words.STYLE_FAMILIES.get(st), fam, f"style {st}: {fam} words")
        same(words.loop_vote({"styles": [st]}), {fam: 1.0}, f"a loop of {st} tells {fam}")
    same(words.loop_vote({"styles": ["Electronic", "World"]}), {"producer": 0.5, "band": 0.5},
         "a loop of two styles tells both, by halves")
    same(words.loop_vote({"styles": ["Electronic", "Dance"]}), {"producer": 1.0}, "two styles, one family")
    same(words.loop_vote({"styles": ["Polka"]}), None, "a style it does not know tells nothing")
    same(words.loop_vote({"name": "Basic beat"}), None, "Sona Studio's own loops tell nothing")
    same(words.loop_vote({"_genre": "jazz", "styles": ["Electronic"]}), {"jazz": 1.0}, "a groove tells its genre")

    # ----- deciding -----
    P, J, Bd = {"producer": 1.0}, {"jazz": 1.0}, {"band": 1.0}
    half = {"producer": 0.5, "band": 0.5}
    same(words.decide([]), None, "nothing added: not decided")
    same(words.decide([J]), "jazz", "one loop of one style decides at once")
    same(words.decide([half]), None, "one loop of two styles: too early")
    same(words.decide([J, J]), "jazz", "two that agree")
    same(words.decide([J, Bd]), None, "two that disagree: too early")
    same(words.decide([half, Bd]), "band", "two, band has most (1.5 of 2)")
    same(words.decide([half, half]), None, "two split loops: too early")
    same(words.decide([J, Bd, Bd]), "band", "the third decides: most")
    same(words.decide([P, J, Bd], 174), "producer", "a three-way tie: the tempo (174, drum and bass) breaks it")
    same(words.decide([J, P, Bd], 60), "jazz", "a tie the tempo can't break (60 fits jazz's and ambient's "
         "genres): the first loop's")
    same(words.decide([half, half, {"classical": 1.0}], 100), "producer",
         "a tie between producer and band at 100 (both genres hold it): the first loop's, producer first")
    same(words.tempo_hint(200, ["producer", "classical"]), None, "no genre of either holds 200: no hint")
    same(words.tempo_hint(174, ["producer", "jazz", "band"]), None, "174 is held by jazz, band and producer: no hint")
    same(words.tempo_hint(62, ["jazz", "band"]), "jazz", "62 is held by jazz (the six-eight soul ballad), not band: "
         "jazz (tempos count quarter notes, so the twelve-eight slow blues is 72 to 114 now)")

    # ----- a song decides early, then stays -----
    words.choose("automatic")
    same(words.automatic(), True, "automatic chosen")
    s = song_mod.Song()
    _i, said = s.paste(a_loop(loops, ["Electronic"], name="Synth one"), 0, 0)
    same(s.words, "producer", "one electronic loop: producer words")
    check(said.endswith("Producer words, from your loops."), f"said once: {said}")
    _i, said = s.paste(a_loop(loops, ["Live sounds"], name="Guitar"), 0, 0)
    _i, said2 = s.paste(a_loop(loops, ["World"], name="Tabla"), 0, 0)
    same(s.words, "producer", "later loops of another style: it stays producer")
    check("words, from" not in said + said2, "nothing said again")
    s = song_mod.Song()
    for n in range(2):
        _i, said = s.paste(a_loop(loops, ["Electronic", "Dance"], name=f"Club {n}"), n * 8, 0)
    same(s.words, "producer", "two electronic loops: producer words")
    s = song_mod.Song()
    s.paste(a_loop(loops, ["Electronic", "Live sounds"], name="Mixed"), 0, 0)
    same(s.words, None, "a loop of two styles: not yet")
    _i, said = s.paste(a_loop(loops, ["Live sounds"], name="Drums live"), 8, 0)
    same((s.words, s.words_from), ("band", "loops"), "then a live loop: band words (most)")
    check(said.endswith("Band words, from your loops."), f"band, said: {said}")
    s.paste(a_loop(loops, None, name="Own loop"), 16, 0)
    same(s.words, "band", "Sona Studio's own loop changes nothing")
    s.undo()
    s.undo()
    same(s.words, "band", "undo leaves the words as they were decided")
    s = song_mod.Song()
    s.paste(a_loop(loops, None, name="Own loop"), 0, 0)
    same((s.words, s.word_votes), (None, []), "a loop that tells nothing: not counted")
    _i, said = s.paste(genres.groove_part("jazz", 1, 0, 0, 5, "major"), 0, 0)
    same(s.words, "jazz", "a jazz groove: jazz words")
    check(said.endswith("Jazz words, from your loops."), f"a groove, said: {said}")
    s = song_mod.Song()
    _i, said = s.paste(genres.groove_part("country", 0, 0, 0, 7, "major"), 0, 0)
    same(s.words, "band", "a country groove: band words")
    s = song_mod.Song()
    s.paste(a_loop(loops, ["Electronic"]), 0, 0, new_track=True)
    s.paste(a_loop(loops, ["Electronic"]), 0, 0, new_track=True)
    same(s.words, "producer", "two new tracks of electronic loops: producer")
    s = song_mod.Song()
    s.paste(a_loop(loops, ["Cinematic"]), 99999, 0)
    same(s.words, None, "a paste past the end changes nothing")

    # ----- the follow: what the window does -----
    for fam in ("producer", "classical", "jazz", "band"):
        words.set_mode(fam)
        fixed = (jazz_snapshot if fam == "jazz" else band_snapshot)(words, notes, song_mod)
        fixed_c = (producer_words if fam == "producer" else classical_words) if fam in ("producer", "classical") \
            else None
        words.choose("automatic")
        words.follow(fam)
        same(words.mode(), fam, f"automatic, a {fam} song: {fam} words")
        same((jazz_snapshot if fam == "jazz" else band_snapshot)(words, notes, song_mod), fixed,
             f"automatic, a {fam} song: exactly the words of {fam} chosen by hand")
        if fixed_c:
            fixed_c(words, notes, song_mod)
    words.choose("automatic")
    same(words.follow(None), True, "a song with no words yet: back to producer (changed)")
    same((words.mode(), words.follow(None)), ("producer", False), "producer, and no change the second time")
    words.choose("jazz")
    same(words.follow("band"), False, "a fixed choice: the song's words change nothing")
    same(words.mode(), "jazz", "jazz, chosen, wins over a band song")
    with words.using("classical"):
        same(words.mode(), "jazz", "using() leaves a fixed choice alone")
    words.choose("automatic")
    same(words.mode(), "band", "automatic again: the band song's words")
    with words.using("classical"):
        same(words.mode(), "classical", "using(): a new song's words for a moment")
    same(words.mode(), "band", "and back")
    with words.producer_for_now():
        same(words.mode(), "producer", "producer_for_now()")
    same((words.mode(), words.choice()), ("band", "automatic"), "the choice is left as it was")
    same(notes.length_words(0.9), "quarter note", "length_words leaves an automatic choice automatic")
    same(words.choice(), "automatic", "still automatic")
    same(words.switched_words().startswith("Automatic words: each song uses the words of its style"), True,
         "switching to automatic says so")
    check("This song uses band words." in words.switched_words(), f"... and the song's: {words.switched_words()!r}")

    # ----- a new song from a genre -----
    words.follow(None)
    song, said = genres.new_song("jazz", bars=16)
    same((song.words, song.words_from), ("jazz", "genre"), "a new jazz song has jazz words")
    same(said, "A new song, Jazz: 4 tracks (Drums, Bass, Piano, Tenor saxophone), 140 beats a minute, medium tempo, "
         "in F, 16 bars: Head, Solos. Space plays it. Jazz words, from the genre.", "said in jazz words, and so")
    same(words.mode(), "producer", "the open song's words until the window opens the new one")
    song, said = genres.new_song("country", bars=16)
    check("upbeat, in G" in said and said.endswith("Band words, from the genre."), f"country: band words: {said}")
    _i, more = song.paste(a_loop(loops, ["Electronic"]), 0, 0)
    same(song.words, "band", "a genre's song stays band when an electronic loop comes")
    words.choose("producer")
    song, said = genres.new_song("jazz", bars=16)
    same(said, "A new song, Jazz: 4 tracks (Drums, Bass, Piano, Tenor saxophone), 140 beats a minute, F major, "
         "16 bars: Head, Solos. Space plays it.", "producer chosen: as always, nothing more said")
    same(song.words, "jazz", "... but the song still knows it is jazz")
    s = song_mod.Song()
    _i, said = s.paste(a_loop(loops, ["Electronic"]), 0, 0)
    check("words, from" not in said, f"producer chosen: a decision is not said: {said}")
    same(s.words, "producer", "... and made all the same")

    # ----- the song file -----
    folder = os.path.join(scratch, "songs")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "a.sona-song")
    song, _w = genres.new_song("blues", bars=12)
    song.save(path)
    data = json.load(open(path, encoding="utf-8"))
    same(data.get("words"), {"family": "jazz", "from": "genre"}, "kept in the song file")
    back = song_mod.Song.load(path)
    same((back.words, back.words_from), ("jazz", "genre"), "read back")
    same(back.to_json(), data, "read back the same")
    for kept, got in [({"family": "band", "from": "chosen"}, ("band", "chosen")),
                      ({"family": "band", "from": "?"}, ("band", "loops")),
                      ({"family": "bebop"}, (None, None)), ("jazz", (None, None)), (None, (None, None))]:
        d = dict(data)
        d["tracks"] = []
        if kept is None:
            d.pop("words", None)
        else:
            d["words"] = kept
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        same((song_mod.Song.load(path).words, song_mod.Song.load(path).words_from), got, f"song file words {kept!r}")
    # An old song, without the field: its loops tell it.
    old = song_mod.Song()
    old.paste(a_loop(loops, None, name="Own"), 0, 0)
    old.paste(a_loop(loops, ["Live sounds"], name="Live 1"), 8, 0, new_track=True)
    old.paste(a_loop(loops, ["Live sounds", "World"], name="Live 2"), 16, 0, new_track=True)
    d = old.to_json()
    d.pop("words", None)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    back = song_mod.Song.load(path)
    same((back.words, back.words_from), ("band", "song"), "an old song of live loops: band, from its loops")
    d["tracks"] = d["tracks"][:1]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    back = song_mod.Song.load(path)
    same(back.words, None, "an old song whose loops tell nothing: none yet (producer words)")
    _i, said = back.paste(a_loop(loops, ["Cinematic"]), 0, 0)
    same(back.words, "classical", "... until a cinematic loop comes: classical")
    same(back.guess_words(), "classical", "decide again: from its loops")
    back.set_words("band", "chosen")
    same((back.words, back.words_from), ("band", "chosen"), "the song's words, chosen by hand")
    back.set_words(None, "song")
    same((back.words, back.words_from), (None, None), "none")

    # ----- the person's choice: kept, and old ones kept fixed -----
    os.remove(cfg) if os.path.exists(cfg) else None
    words.follow(None)
    words.load()
    same(words.choice(), "automatic", "nothing chosen yet: automatic")
    for kept, choice in [({"words": "automatic"}, "automatic"), ({"words": "jazz"}, "jazz"),
                         ({"words": "band"}, "band"), ({"words": "producer"}, "producer"),
                         ({"musicians_words": True}, "classical"), ({"musicians_words": False}, "producer"),
                         ({"words": "bebop"}, "automatic"), ({}, "automatic"), ([], "automatic")]:
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump(kept, f)
        words.load()
        same(words.choice(), choice, f"kept as {json.dumps(kept)}: {choice}")
        words.follow("band")
        same(words.mode(), "band" if choice == "automatic" else choice,
             f"kept as {json.dumps(kept)}, a band song: {'band' if choice == 'automatic' else choice} words")
        words.follow(None)
    with open(cfg, "w", encoding="utf-8") as f:
        f.write("not json")
    words.load()
    same(words.choice(), "automatic", "a damaged file: automatic")
    words.choose("automatic")
    words.save()
    same(json.load(open(cfg, encoding="utf-8")), {"words": "automatic"}, "automatic kept as {\"words\": \"automatic\"}")
    words.choose("band")
    words.save()
    words.choose("automatic")
    words.load()
    same(words.choice(), "band", "band kept, and read again")
    words.set_mode("producer")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    scratch = tempfile.mkdtemp(prefix="studio-words-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    sys.path.insert(0, os.path.join(sys.argv[1], "sona-studio"))
    from sonastudio import notes, song as song_mod, words

    # ----- off, as it comes: nothing changes -----
    same(words.load(), False, "off when nothing was chosen")
    same(words.text("Bar 9: Drum kit, Basic beat; track 2."), "Bar 9: Drum kit, Basic beat; track 2.",
         "off: text as it was")
    same(words.tempo(120), "120 beats a minute", "off: tempo")
    same(song_mod.volume_words(0), "normal volume", "off: normal volume")
    same(song_mod.volume_words(-3), "3 decibels quieter", "off: decibels")
    same(song_mod.place_words(34), "Bar 9 beat 3", "off: place")
    same(song_mod.bars_words(32, 48), "bars 9 to 12", "off: bars")
    same(notes.place_words(5.5), "bar 2 beat 2 and a half", "off: a note's place")
    same(notes.length_words(1.0), "a quarter note", "off: a quarter note")
    same(notes.length_words(1 / 3), "an eighth note of a triplet", "off: a triplet")
    same(notes.loudness_words(100), "loud", "off: how hard a note is struck")
    same(notes.describe({"pitch": 61, "beat": 1.0, "length": 1.0, "velocity": 100}),
         "C sharp 4, bar 1 beat 2, a quarter note, loud", "off: a note in the Notes list")
    s = song_mod.Song()
    s.tracks.append({"id": 1, "name": "Drum kit", "sound": "drums", "items": []})
    same(s.step_volume(0, 1), "Drum kit: 1 decibel louder.", "off: a track louder")
    same(s.step_song_volume(-1), "The whole song: 1 decibel quieter.", "off: the whole song quieter")
    same(words.mode(), "producer", "producer words when nothing was chosen")
    producer_said = producer_words(words, notes, song_mod)

    # ----- the choice is kept -----
    words.set_on(True)
    words.save()
    words.set_on(False)
    same(words.load(), True, "the choice is kept and read again")
    check(os.path.isfile(os.path.join(scratch, "config", "sona-studio", "words.json")),
          "kept in XDG_CONFIG_HOME/sona-studio/words.json")

    # ----- tempo markings, at their edges -----
    for bpm, want in [(40, "Grave"), (44, "Grave"), (45, "Largo"), (59, "Largo"), (60, "Larghetto"),
                      (65, "Larghetto"), (66, "Adagio"), (75, "Adagio"), (76, "Andante"), (99, "Andante"),
                      (100, "Moderato"), (110, "Moderato"), (111, "Moderato"), (112, "Allegretto"),
                      (119, "Allegretto"), (120, "Allegro"), (155, "Allegro"), (156, "Vivace"),
                      (167, "Vivace"), (168, "Presto"), (199, "Presto"), (200, "Prestissimo"),
                      (240, "Prestissimo")]:
        same(words.tempo_marking(bpm), want, f"{bpm} beats per minute")
    same(words.tempo(120), "120 beats per minute, Allegro", "tempo said")

    # ----- dynamics, both ways -----
    for db, want in [(0, "mezzo forte"), (4, "forte"), (8, "fortissimo"), (12, "fortississimo"),
                     (-4, "mezzo piano"), (-8, "piano"), (-12, "pianissimo"), (-16, "pianississimo"),
                     (1, "a little over mezzo forte"), (2, "between mezzo forte and forte"),
                     (3, "a little under forte"), (-5, "a little under mezzo piano"),
                     (-6, "between piano and mezzo piano"), (6, "between forte and fortissimo"),
                     (-17, "softer than pianississimo"), (-22, "softer than pianississimo"),
                     (-23, "nearly silent"), (-30, "nearly silent")]:
        same(words.dynamics(db), want, f"{db} decibels from normal")
    for short, name, db in [("ppp", "pianississimo", -16), ("pp", "pianissimo", -12), ("p", "piano", -8),
                            ("mp", "mezzo piano", -4), ("mf", "mezzo forte", 0), ("f", "forte", 4),
                            ("ff", "fortissimo", 8), ("fff", "fortississimo", 12)]:
        same(words.marking_db(short), db, f"{short} is {db} decibels")
        same(words.marking_db(name.upper()), db, f"{name} is {db} decibels")
        same(words.dynamics(words.marking_db(short)), name, f"{short} back to its name")
        same(words.nearest_marking(db + 1), short, f"{db + 1} decibels is nearest {short}")
    same(words.marking_db("sforzando"), None, "a marking it does not know")
    same(words.change("Drum kit", 3, 4), "Drum kit: louder, now forte.", "louder onto a marking")
    same(words.change("Drum kit", 0, -1), "Drum kit: softer, a little under mezzo forte.", "softer")
    same(song_mod.volume_words(0), "mezzo forte", "normal is mezzo forte")
    s = song_mod.Song()
    s.tracks.append({"id": 1, "name": "Drum kit", "sound": "drums", "items": []})
    for _ in range(3):
        s.step_volume(0, 1)
    same(s.step_volume(0, 1), "Drum kit: louder, now forte.", "the fourth press is forte")
    same(s.row_words(s.tracks[0]), "Drum kit, forte", "the track's line")
    same(s.step_song_volume(-1), "The whole song: softer, a little under mezzo forte.", "the whole song")
    for _ in range(40):
        last = s.step_volume(0, 1)
    same(last, "Drum kit is as loud as it goes: fortississimo.", "as loud as it goes")
    same(s.undo(), "Undid: volume of Drum kit, forte to fortississimo.", "undo says dynamics")

    # ----- notes -----
    for pitch, flats, want in [(60, False, "C 4"), (61, False, "C sharp 4"), (61, True, "D flat 4"),
                               (70, True, "B flat 4"), (70, False, "A sharp 4"), (59, False, "B 3"),
                               (21, False, "A 0"), (108, False, "C 8"), (66, False, "F sharp 4")]:
        same(words.note_name(pitch, flats), want, f"note {pitch}")
        same(words.note_name(pitch, flats), notes.note_name(pitch, flats), f"note {pitch} as notes.py says it")
    for beats, want in [(1.0, "quarter note"), (0.5, "eighth note"), (0.25, "sixteenth note"),
                        (2.0, "half note"), (4.0, "whole note"), (1.5, "dotted quarter note"),
                        (0.75, "dotted eighth note"), (3.0, "dotted half note"), (6.0, "dotted whole note"),
                        (0.375, "dotted sixteenth note"), (1 / 3, "triplet eighth note"),
                        (2 / 3, "triplet quarter note"), (4 / 3, "triplet half note"),
                        (1 / 6, "triplet sixteenth note"), (0.99, "quarter note"), (0.9, None), (0, None)]:
        same(words.note_value(beats), want, f"{beats:.3f} beats")
    same(words.rest_value(1.0), "quarter rest", "a quarter rest")
    same(words.rest_value(3.0), "dotted half rest", "a dotted half rest")
    same(words.note(61, 1.0), "C sharp 4, quarter note", "a note and its value")
    same(words.note(70, 2 / 3, flats=True), "B flat 4, triplet quarter note", "a flat on a triplet")
    same(notes.length_words(0.9), "quarter note", "near enough: the nearest value")
    same(notes.length_words(16.0), "4 bars", "a long note: in bars, made measures where it is said")
    same(notes.loudness_words(100), "forte", "a note struck loud is forte")
    same(notes.loudness_words(20), "pianissimo", "a note struck very soft")
    same(notes.describe({"pitch": 61, "beat": 5.0, "length": 1.0, "velocity": 100}),
         "C sharp 4, quarter note, measure 2, beat 2, forte", "a note in the Notes list")

    # ----- places -----
    same(words.place(0), "Measure 1", "the start")
    same(words.place(34, False), "measure 9, beat 3", "a beat within a measure")
    same(song_mod.place_words(34), "Measure 9, beat 3", "song.py's place")
    same(words.span(32, 36), "measure 9", "one measure")
    same(words.span(32, 64), "measures 9 to 16", "measures 9 to 16")
    same(notes.place_words(5.0), "measure 2, beat 2", "on the beat")
    same(notes.place_words(5.25), "measure 2, the e of beat 2", "the e")
    same(notes.place_words(5.5), "measure 2, the and of beat 2", "the and")
    same(notes.place_words(5.75), "measure 2, the a of beat 2", "the a")
    same(notes.place_words(5.1, True), "A little after measure 2, beat 2", "a little after")
    same(words.time_signature(), "four-four time", "the time signature")

    # ----- words in any text -----
    same(words.text("Bar 9: Drum kit, Basic beat."), "Measure 9: Drum kit, Basic beat.", "bar")
    same(words.text("Deleted the track Piano. 4 bars."), "Deleted the part Piano. 4 measures.", "track, bars")
    same(words.text("Recorded a part on the track Piano."), "Recorded a passage on the part Piano.",
         "a recorded part is a passage, not a track")
    same(words.text("Tidied the timing of Part 1."), "Tidied the rhythm of Passage 1.", "timing, Part 1")
    same(words.text("Next clip (Page Down)"), "Next passage (Page Down)", "clip")
    same(words.text("Tracks: 3. The track's sound."), "Parts: 3. The part's sound.", "capitals, track's")
    same(words.text("Funk loop, 96 beats a minute, 2 bars"), "Funk loop, 96 beats per minute, 2 measures",
         "a loop's line")
    same(words.text("Bar band on track 2, bar 3", names=["Bar band"]), "Bar band on part 2, measure 3",
         "a name is kept")
    same(words.text("Copied Drum track loop from Track 3.", names=["Drum track loop", "Track 3"]),
         "Copied Drum track loop from Part 3.", "a loop's name kept, a made-up track name not")
    same(words.text("barely, trackpad, partial, clipboard"), "barely, trackpad, partial, clipboard",
         "only whole words")
    same(words.text(""), "", "nothing stays nothing")

    classical_said = classical_words(words, notes, song_mod)
    words.set_on(False)
    same(song_mod.place_words(34), "Bar 9 beat 3", "off again: as before")

    jazz_checks(words, notes, song_mod, scratch)
    words.set_mode("jazz")
    jazz_said = jazz_snapshot(words, notes, song_mod)

    band_checks(words, notes, song_mod)
    automatic_checks(words, notes, song_mod, scratch)

    # ----- producer and classical words are as they were, after jazz -----
    words.set_mode("producer")
    same(producer_words(words, notes, song_mod), producer_said, "producer words after jazz: the same")
    words.set_mode("classical")
    same(classical_words(words, notes, song_mod), classical_said, "classical words after jazz: the same")
    words.set_mode("jazz")
    same(jazz_snapshot(words, notes, song_mod), jazz_said, "jazz words after band and automatic: the same")
    words.set_mode("producer")

    print(f"{len(failures)} failure(s)" if failures else "all passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
