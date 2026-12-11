#!/usr/bin/env python3
"""checks/studio-words-test.py: Sona Studio's musicians' words
(sona-studio/sonastudio/words.py), with no window and no engine.

    python3 checks/studio-words-test.py SONA

SONA is the Sona folder. It checks the tempo markings at their edges,
dynamics both ways, note names with sharps, flats and octaves, note
values with dots and triplets, places counted "1 e and a", the words
changed in any text (and the names kept), and that with musicians' words
off everything says exactly what it said before. The choice is kept in a
scratch XDG_CONFIG_HOME, never the person's own.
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

    words.set_on(False)
    same(song_mod.place_words(34), "Bar 9 beat 3", "off again: as before")

    print(f"{len(failures)} failure(s)" if failures else "all passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
