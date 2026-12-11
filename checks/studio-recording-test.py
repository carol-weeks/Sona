#!/usr/bin/env python3
"""checks/studio-recording-test.py: Sona Studio's recording on several
tracks at once, input monitoring, punch in and out, loop recording with
takes, comping, and the ways notes are recorded (sona-studio/sonastudio/
recsetup.py, takes.py, ui_rec.py; the engine's side in engine/audioin.h).

    python3 checks/studio-recording-test.py SONA
        the model, no engine and no window (part of the programs check):
        arming, inputs, channels, monitoring, punch points, the plan of a
        recording, takes, comps and their sections, crossfades, notes in
        takes, merge and replace, undo, the song file both ways
    python3 checks/studio-recording-test.py --engine SONA STUDIO SURGE
        with the real engine and its stand-in sound device, recording from
        its made-up inputs (no sound input of the computer is opened): two
        tracks from two inputs at once, landing together within the
        latency each input states; channels of a four-channel interface;
        a punch that changes only the bars between its points; loop
        recording making a take of each time round, of the right length,
        on the beats; a comp heard with the right take in each section and
        crossfades at the joins; a comp made into one sound file; input
        monitoring through the track (its volume) and how late it is; notes
        recorded round a loop; pre-roll (part of the "studio" check)
"""

import copy
import json
import math
import os
import sys
import tempfile
import time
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


# ----- sound files -----

def read_wav(path):
    """{"rate", "channels", "sides": [[float]], "mono": [abs]} of a 16, 24 or
    32-bit WAV."""
    with wave.open(path, "rb") as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(frames)
    full = float(1 << (8 * width - 1))
    step = width * channels
    sides = [[int.from_bytes(data[i + c * width:i + (c + 1) * width], "little", signed=True) / full
              for i in range(0, len(data), step)] for c in range(channels)]
    mono = [max(abs(side[i]) for side in sides) for i in range(frames)]
    return {"rate": rate, "channels": channels, "sides": sides, "mono": mono, "seconds": frames / rate}


def onsets(w, high=0.1, quiet=0.02, gap=0.05):
    """Where sounds begin (seconds): above "high" after "gap" of quiet."""
    out, still = [], int(gap * w["rate"])
    quiet_for = still
    for i, s in enumerate(w["mono"]):
        if s < quiet:
            quiet_for += 1
        elif s > high and quiet_for >= still:
            out.append(i / w["rate"])
            quiet_for = 0
        else:
            quiet_for = 0 if s >= quiet else quiet_for
    return out


def level_db(w, a, b):
    """RMS of the first side from a to b seconds, in decibels."""
    side = w["sides"][0][int(a * w["rate"]):int(b * w["rate"])]
    if not side:
        return -200.0
    rms = math.sqrt(sum(x * x for x in side) / len(side))
    return 20 * math.log10(rms) if rms > 0 else -200.0


def pitch(w, a, b):
    """Hz, by counting the times the first side crosses zero from a to b."""
    side = w["sides"][0][int(a * w["rate"]):int(b * w["rate"])]
    crossings = sum(1 for x, y in zip(side, side[1:]) if (x < 0) != (y < 0))
    return crossings / 2 / max(1e-9, b - a)


# ----- the model -----

def model_tests(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    sys.dont_write_bytecode = True
    scratch = tempfile.mkdtemp(prefix="studio-rec-model-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    from sonastudio import loops, parts, recordings, recsetup, takes
    from sonastudio import song as song_mod
    Song = song_mod.Song

    # ----- arming -----
    song = Song()
    song.tempo = 120
    song.new_track("audio-mine")["name"] = "Vocals"
    song.new_track("audio-mine")["name"] = "Guitar"
    song.new_track("electric-piano")
    song.new_track("drums")
    words = recsetup.toggle_arm(song, 0)
    check(recsetup.rec_of(song.tracks[0])["arm"] and words.startswith("Armed: Vocals, from the computer's microphone,")
          and "1 track armed." in words and "Control+R records" in words,
          f"Shift+R arms a track of sound and says it: {words!r}")
    recsetup.set_rec(song.tracks[1], input="test:multi", input_name="Test sound interface", channels=[3, 4])
    words = recsetup.toggle_arm(song, 1)
    check("Guitar, from Test sound interface, channels 3 and 4, stereo" in words and "2 tracks armed" in words,
          f"  a second, with its own input and channels: {words!r}")
    words = recsetup.toggle_arm(song, 2)
    check("Electric piano, notes from any MIDI keyboard and the computer's keys, new takes" in words,
          f"  a track of notes is armed for MIDI: {words!r}")
    check([t["name"] for t in recsetup.armed_audio(song)] == ["Vocals", "Guitar"]
          and [t["name"] for t in recsetup.armed_notes(song)] == ["Electric piano"],
          "the armed tracks of sound and of notes are told apart")
    words = recsetup.toggle_arm(song, 0)
    check(words == "Vocals not armed. 2 tracks armed." and not recsetup.rec_of(song.tracks[0])["arm"],
          f"  Shift+R again: not armed ({words!r})")
    recsetup.toggle_arm(song, 0)
    check(not song.undo_stack, "arming is not a change to undo (as mute and solo)")
    bus_song = Song()
    from sonastudio import mixing
    if hasattr(mixing, "new_bus"):
        pass
    check(recsetup.channels_words([]) == "both sides as they come" and recsetup.channels_words([2]) == "channel 2, mono",
          "channels in words")
    choices = recsetup.channel_choices(4)
    check([c for c, _w in choices] == [[], [1], [2], [3], [4], [1, 2], [3, 4]]
          and choices[6][1] == "Channels 3 and 4, stereo",
          f"the channel choices of a four-channel input: {[w for _c, w in choices]}")

    # ----- monitoring -----
    words = recsetup.cycle_monitor(song, 0)
    check(words.startswith("Vocals: monitoring on: its input is heard all the time") and "headphones" in words,
          f"Shift+M: monitoring on, with the warning about speakers ({words[:60]!r}...)")
    words = recsetup.cycle_monitor(song, 0)
    check(words.startswith("Vocals: monitoring automatic"), f"  then automatic: {words[:45]!r}")
    recsetup.set_rec(song.tracks[1], monitor="on")
    mon = lambda p, r: [t["name"] for t in recsetup.monitored(song, p, r)]      # noqa: E731
    check(mon(False, False) == ["Vocals", "Guitar"] and mon(True, False) == ["Guitar"] and mon(True, True) == ["Vocals", "Guitar"],
          "automatic monitoring: heard while stopped and while recording, not while the song plays back; on: always")
    recsetup.toggle_arm(song, 0)
    check(mon(False, False) == ["Guitar"], "  automatic and not armed: not heard")
    recsetup.toggle_arm(song, 0)
    eng = recsetup.engine_monitors(song, {"input": "test:tone"}, False, False)
    check(eng == [{"track": "t1", "input": "test:tone"}, {"track": "t2", "input": "test:multi", "channels": [3, 4]}],
          f"what the engine is told to hear: {eng}")
    words = recsetup.cycle_monitor(song, 2)
    check(words.startswith("Electric piano plays notes"), "  a track of notes has no input to hear")
    check(recsetup.latency_words(21.4) == "heard about 21 milliseconds late", "how late, in words")

    # ----- the song file -----
    path = os.path.join(scratch, "armed.sona-song")
    recsetup.set_options(song, punch=True, punch_in=16, punch_out=24, preroll=2, postroll=1, count_in=2)
    song.save(path)
    again = Song.load(path)
    check([recsetup.rec_of(t) for t in again.tracks] == [recsetup.rec_of(t) for t in song.tracks]
          and recsetup.options(again) == recsetup.options(song),
          "armed tracks, their inputs and monitoring, and the punch, pre-roll and count-in are kept in the song file")
    with open(path) as f:
        raw = json.load(f)
    check("rec" not in raw["tracks"][3] and raw["tracks"][1]["rec"]["channels"] == [3, 4],
          "  only what is not as it comes is written")
    raw["tracks"][0]["rec"] = {"arm": "yes", "channels": [0, 99], "monitor": "loud"}
    raw["recording"] = {"punch_in": 24, "punch_out": 16, "count_in": 7, "preroll": -3}
    with open(path, "w") as f:
        json.dump(raw, f)
    again = Song.load(path)
    check(recsetup.rec_of(again.tracks[0]) == recsetup.DEFAULT_REC and recsetup.options(again) == recsetup.DEFAULT_OPTIONS,
          "  damaged settings are left out, the song still opens")

    # ----- punch and the plan of a recording -----
    song = Song()
    song.tempo = 120
    song.meter.set([(1, (4, 4)), (5, (3, 4))])      # bars 1-4 in 4/4 (beats 0-16), then 3/4
    words = recsetup.toggle_punch(song)
    check(words.startswith("Punch needs two points"), f"Shift+P with nothing marked says what is needed: {words[:40]!r}")
    words = recsetup.toggle_punch(song, (4.0, 12.0))
    check(recsetup.options(song)["punch"] and recsetup.punch_range(song) == (4.0, 12.0)
          and words.startswith("Punch on: Control+R records only from bar 2 to bar 4"),
          f"Shift+P takes the marked bars as the punch points: {words!r}")
    recsetup.set_options(song, preroll=2, postroll=1, count_in=1, punch_in=19.0, punch_out=25.0)
    p = recsetup.plan(song, 0.0)
    check(p["kind"] == "punch" and p["from"] == 19.0 and p["to"] == 25.0 and p["count_in"] == 3.0
          and abs(p["preroll"] - 7.0) < 1e-9 and abs(p["stop_at"] - 28.0) < 1e-9,
          f"punch in a 3/4 bar: pre-roll of 2 bars from the bar it is in, count-in a 3/4 bar, "
          f"post-roll to the end of the bar after: {p}")
    recsetup.set_options(song, punch=False)
    p = recsetup.plan(song, 9.5)
    check(p["kind"] == "plain" and p["from"] == 8.0 and p["count_in"] == 4.0 and p["stop_at"] is None,
          f"no punch: from the bar of the playhead, a bar of count-in: {p}")
    recsetup.set_options(song, count_in=0, preroll=0)
    p = recsetup.plan(song, 9.5, loop_on=True, loop_bars=(4.0, 12.0))
    check(p["kind"] == "loop" and p["loop"] == (4.0, 12.0) and p["count_in"] == 0 and p["preroll"] == 0,
          f"with Loop on: loop recording round the marked bars: {p}")
    recsetup.set_options(song, loop_takes=False)
    check(recsetup.plan(song, 9.5, loop_on=True, loop_bars=(4.0, 12.0))["kind"] == "plain",
          "  unless loop recording is turned off in Recording options")
    song.markers = [{"beat": 4, "name": "A"}, {"beat": 10, "name": "B"}]
    check(recsetup.punch_from_markers(song, 6) == (4, 10) and recsetup.punch_from_markers(song, 11) is None,
          "the markers around the playhead as punch points")

    # ----- takes of recorded sound -----
    song = Song()
    song.tempo = 120
    tr = song.new_track("audio-mine")
    tr["name"] = "Vocals"
    first = {"seconds": 4.0, "lead": 0.15}
    idx, words = takes.land_audio(song, 0, [(1, "S/take 1.wav", first)], 0.0, 0.0, 8.0)
    item = song.tracks[0]["items"][0]
    check(idx == 0 and len(song.tracks[0]["items"]) == 1 and not takes.has_takes(item["loop"]) is False,
          f"a first recording on an armed track: one clip ({words!r})")
    loop = item["loop"]
    check(takes.has_takes(loop) and len(loop["takes"]) == 1 and loop["file"] == "S/take 1.wav" and loop["beats"] == 8,
          "  it holds its take")
    secs = takes.engine_clips(song, item, lambda lp: "/x/" + lp["file"])
    check(len(secs) == 1 and abs(secs[0]["start"] + 0.3) < 1e-6 or (secs and secs[0]["start"] == 0
          and abs(secs[0]["audio"].get("offset", 0) - 0.15) < 1e-6),
          f"  the engine is given it from a moment before its bar, as a single recording: {secs and secs[0]}")
    # Recorded again over the whole clip: take 2, heard.
    idx, words = takes.land_audio(song, 0, [(2, "S/take 2.wav", first)], 0.0, 0.0, 8.0)
    loop = song.tracks[0]["items"][0]["loop"]
    check(len(song.tracks) == 1 and len(song.tracks[0]["items"]) == 1 and len(loop["takes"]) == 2
          and takes.active(loop) == 1 and loop["file"] == "S/take 2.wav"
          and words == "Recorded take 2 of 2 on Vocals, bars 1 to 2, heard.",
          f"recording again over the same bars makes take 2 of the clip, not another track: {words!r}")
    check(song.undo()[:6] == "Undid:" and not takes.has_takes(song.tracks[0]["items"][0]["loop"]) is False
          and len(song.tracks[0]["items"][0]["loop"]["takes"]) == 1, "  undo takes it back out")
    song.redo()
    item = song.tracks[0]["items"][0]
    # Recorded again from the clip's start, a little longer: take 3, the clip grows.
    longer = {"seconds": 4.4, "lead": 0.15}
    idx, words = takes.land_audio(song, 0, [(9, "S/take 9.wav", longer)], 0.0, 0.0, 8.8)
    item = song.tracks[0]["items"][0]
    check(len(song.tracks[0]["items"]) == 1 and len(item["loop"]["takes"]) == 3 and abs(item["loop"]["beats"] - 8.8) < 1e-6,
          f"recorded again from the clip's start for longer: a take, and the clip grows ({words!r})")
    song.undo()
    item = song.tracks[0]["items"][0]
    check(item["loop"]["beats"] == 8 and len(item["loop"]["takes"]) == 2, "  undone: as it was")
    # A punch over bar 2 (beats 4 to 8).
    punch = {"seconds": 2.5, "lead": 0.15}
    idx, words = takes.land_audio(song, 0, [(3, "S/take 3.wav", punch)], 4.0, 4.0, 8.0)
    loop = item["loop"]
    secs = takes.sections(song, item)
    check(len(loop["takes"]) == 3 and [(round(a, 3), round(b, 3), k) for a, b, k in secs] == [(0, 2, 1), (2, 4, 2)]
          and words == "Recorded take 3 of 3 on Vocals, bar 2, heard in bar 2, the rest as before.",
          f"a punch over bar 2: a comp, take 2 before it and take 3 in it ({words!r}; {secs})")
    clips = takes.engine_clips(song, item, lambda lp: "/x/" + lp["file"])
    check(len(clips) == 2 and clips[0]["audio"]["file"] == "/x/S/take 2.wav" and clips[1]["audio"]["file"] == "/x/S/take 3.wav"
          and abs(clips[1]["start"] - (4 - 0.005 * 2)) < 1e-6 and abs(clips[1]["audio"]["offset"] - 0.145) < 1e-6
          and clips[1]["audio"]["fade_in"] == 0.01 and clips[0]["audio"]["fade_out"] == 0.01
          and abs(clips[0]["start"] + clips[0]["length"] - (4 + 0.005 * 2)) < 1e-6,
          f"  the engine plays each section from its take, meeting with 10 ms crossfades: "
          f"{[(round(c['start'], 4), round(c['length'], 4), c['audio'].get('offset')) for c in clips]}")
    check(takes.section_words(song, item, 1) == "Bar 2: take 3." and takes.take_words(song, item, 2)
          .startswith("Take 3 of 3, recorded at "),
          f"sections and takes in words: {takes.section_words(song, item, 0)!r} {takes.take_words(song, item, 2)!r}")
    words = takes.choose_for_section(song, 0, item, 1, direction=1)
    check(takes.sections(song, item)[1][2] == 0 and words == "Bar 2: take 1.",
          f"Right in the comp list: the next take for the section ({words!r})")
    song.undo()
    item = song.tracks[0]["items"][0]
    check(takes.sections(song, item)[1][2] == 2, "  undone")
    words = takes.split_every(song, 0, item, "bar")
    check(len(takes.sections(song, item)) == 2, f"sections every bar: {words!r}")
    words = takes.set_xfade(song, 0, item, 50)
    clips = takes.engine_clips(song, item, lambda lp: "/x/" + lp["file"])
    check(takes.xfade_ms(item["loop"]) == 50 and clips[1]["audio"]["fade_in"] == 0.05 and words == "Crossfades: 50 milliseconds.",
          f"the crossfade can be changed: {words!r}")
    words = takes.join_section(song, 0, item, 0)
    check(len(takes.sections(song, item)) == 1 and takes.comp_of(item["loop"]) is None and "take 2" in words,
          f"J joins two sections (one left: no comp, take 2 heard): {words!r}")
    song.undo()
    item = song.tracks[0]["items"][0]
    words = takes.split_section(song, 0, item, 0)
    check([round(takes.to_beat(song, item, a), 3) for a, _b, _k in takes.sections(song, item)] == [0.0, 2.0, 4.0],
          f"K cuts a section of one bar at its middle beat: {words!r}")
    song.undo()
    item = song.tracks[0]["items"][0]
    words = takes.step(song, 0, item, 1)
    check(takes.comp_of(item["loop"]) is None and takes.active(item["loop"]) == 2 and words.startswith("Take 3 of 3"),
          f"Y: the next take, heard over the whole clip (the comp goes; undo brings it back): {words!r}")
    song.undo()
    item = song.tracks[0]["items"][0]
    words = takes.delete(song, 0, item, 2)
    check(len(item["loop"]["takes"]) == 2 and takes.comp_of(item["loop"]) is None and "file stays" in words,
          f"deleting the take a section used: that section goes back to the active take ({words!r})")
    song.undo()
    item = song.tracks[0]["items"][0]
    # Moved a bar later: the comp moves with it.
    item["start"] = 4.0
    check([round(takes.to_beat(song, item, a), 3) for a, _b, _k in takes.sections(song, item)] == [4.0, 8.0],
          "a clip with takes that is moved keeps its comp in place within it")
    item["start"] = 0.0
    # Split in two (clips.split): both halves keep what they had.
    from sonastudio import clips as clipmod
    clipmod.split(song, 0, 4.0)
    a_item, b_item = song.tracks[0]["items"]
    ca = takes.engine_clips(song, a_item, lambda lp: "/x/" + lp["file"])
    cb = takes.engine_clips(song, b_item, lambda lp: "/x/" + lp["file"])
    check(len(ca) == 1 and ca[0]["audio"]["file"].endswith("take 2.wav") and len(cb) == 1
          and cb[0]["audio"]["file"].endswith("take 3.wav") and abs(cb[0]["start"] - 4.0) < 1e-6,
          f"a comp split at its join: each half plays its own take "
          f"({[(c['start'], c['audio']['file'][-10:]) for c in ca + cb]})")
    song.undo()
    # The song file.
    path = os.path.join(scratch, "takes.sona-song")
    song.save(path)
    again = Song.load(path)
    a, b = again.tracks[0]["items"][0], song.tracks[0]["items"][0]
    check(a["loop"]["takes"] == b["loop"]["takes"] and takes.sections(again, a) == takes.sections(song, b),
          "the takes and the comp are kept in the song file")
    with open(path) as f:
        raw = json.load(f)
    raw["tracks"][0]["items"][0]["loop"]["takes"].append({"name": 3})
    raw["tracks"][0]["items"][0]["loop"]["comp"]["sections"].append({"at": 1, "take": 9})
    with open(path, "w") as f:
        json.dump(raw, f)
    again = Song.load(path)
    check(len(again.tracks[0]["items"][0]["loop"]["takes"]) == 3
          and len(takes.sections(again, again.tracks[0]["items"][0])) == 2,
          "  a damaged take or section is left out")
    # Flatten.
    item = song.tracks[0]["items"][0]
    pieces, total, lead = takes.flatten_pieces(song, item, lambda lp: "/x/" + lp["file"])
    xf = takes.xfade_ms(item["loop"]) / 1000
    check(len(pieces) == 2 and abs(total - 4.0) < 1e-6 and lead == 0 and pieces[0]["at"] == 0
          and abs(pieces[0]["offset"] - 0.15) < 1e-6 and abs(pieces[1]["at"] - (2 - xf / 2)) < 1e-6
          and abs(pieces[1]["offset"] - (0.15 - xf / 2)) < 1e-6 and pieces[1]["fade_in"] == xf
          and abs(pieces[0]["length"] - (2 + xf / 2)) < 1e-6,
          f"flatten: the pieces to join (at the very start of the song, without the moment before it): {pieces}")
    words = takes.flattened(song, 0, item, "S/comp 1.wav", total, lead)
    loop = song.tracks[0]["items"][0]["loop"]
    check("takes" not in loop and loop["file"] == "S/comp 1.wav" and abs(loop["seconds"] - 4.0) < 1e-6 and loop["lead"] == 0
          and recordings.is_recording(loop) and "Control+Z" in words, f"  the clip becomes one recording: {words!r}")
    song.undo()
    check(takes.has_takes(song.tracks[0]["items"][0]["loop"]), "  undo brings the takes back")

    # Loop recording: one take for each time round.
    song = Song()
    song.tempo = 120
    song.new_track("audio-mine")
    passes = [(4 + k, f"S/take {4 + k}.wav", {"seconds": 4.0 if k < 2 else 2.5, "lead": 0.15, "pass": k,
                                               "partial": k == 2}) for k in range(3)]
    idx, words = takes.land_audio(song, 0, passes, 8.0, 8.0, 16.0)
    item = song.tracks[0]["items"][0]
    check(item["start"] == 8.0 and item["loop"]["beats"] == 8 and len(item["loop"]["takes"]) == 3
          and takes.active(item["loop"]) == 2 and words.startswith("Recorded 3 takes on My loops, bars 3 to 4"),
          f"loop recording: a clip of the loop's bars with a take for each time round: {words!r}")
    check("stopped part way" in takes.take_words(song, item, 2), "  a last pass stopped part way says so")
    # Notes.
    song = Song()
    song.tempo = 120
    song.new_track("electric-piano")
    played = [{"pitch": 60, "beat": 0.0, "length": 1.0, "velocity": 100, "device": "Keys A"},
              {"pitch": 62, "beat": 8.1, "length": 1.0, "velocity": 100, "device": "Keys B"}]
    by_pass = takes.note_passes(played, 0.0, 8.0)
    check(len(by_pass) == 2 and abs(by_pass[1][0]["beat"] - 0.1) < 1e-9, "notes recorded round a loop, split by pass")
    idx, words = takes.land_notes(song, 0, played, 0.0, 8.0, "takes", passes=by_pass)
    item = song.tracks[0]["items"][0]
    check(len(item["loop"]["takes"]) == 2 and [n["pitch"] for n in item["loop"]["notes"]] == [62],
          f"  as two takes of a part, the last heard: {words!r}")
    takes.step(song, 0, item, -1)
    check([n["pitch"] for n in item["loop"]["notes"]] == [60], "  Shift+Y: the take before")
    item["loop"]["notes"][0]["velocity"] = 50       # (changed in the Notes list)
    takes.step(song, 0, item, 1)
    takes.step(song, 0, item, -1)
    check(item["loop"]["notes"][0]["velocity"] == 50, "  a change to the notes of the take heard is kept when another is chosen")
    more = [{"pitch": 67, "beat": 4.0, "length": 0.5, "velocity": 90}]
    idx, words = takes.land_notes(song, 0, more, 4.0, 8.0, "merge")
    check(sorted(n["pitch"] for n in item["loop"]["notes"]) == [60, 67] and "with what was there" in words,
          f"merge: added to the part: {words!r}")
    idx, words = takes.land_notes(song, 0, [{"pitch": 72, "beat": 4.5, "length": 0.5, "velocity": 90}], 4.0, 8.0, "replace")
    check(sorted(n["pitch"] for n in item["loop"]["notes"]) == [60, 72] and "in place of" in words,
          f"replace: the notes in those bars replaced, the rest kept: {words!r}")
    idx, words = takes.land_notes(song, 0, [{"pitch": 64, "beat": 4.5, "length": 0.5, "velocity": 90}], 4.0, 8.0, "takes")
    secs = takes.sections(song, item)
    check(len(item["loop"]["takes"]) == 3 and sorted(n["pitch"] for n in item["loop"]["notes"]) == [60, 64]
          and [(a, b, k) for a, b, k in secs] == [(0, 4.0, 0), (4.0, 8.0, 2)],
          f"takes over bar 2 of the part: a comp, the new notes there ({words!r})")
    # A device filter.
    check(recsetup.keyboard_of(played[0], "Keys A") and not recsetup.keyboard_of(played[1], "Keys A")
          and recsetup.keyboard_of(played[1], ""), "a track that records one keyboard takes only its notes")
    # parts.from_recording as before when nothing is there.
    song = Song()
    song.new_track("electric-piano")
    idx, words = takes.land_notes(song, 0, [{"pitch": 60, "beat": 4.2, "length": 1, "velocity": 100}], 4.0, 8.0, "takes")
    check(words.startswith("Recorded 1 note on Electric piano"), f"with nothing there, a new part as R always made: {words!r}")
    _ = loops, parts, copy, bus_song


# ----- with the engine -----

def engine_tests(sona, studio, surge):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    sys.dont_write_bytecode = True
    from sonastudio import library, loops, recordings as rec, takes
    from sonastudio import song as song_mod
    from sonastudio.engine import Engine
    Song = song_mod.Song
    scratch = tempfile.mkdtemp(prefix="studio-rec-engine-")
    folder = os.path.join(scratch, "Recordings")
    os.makedirs(folder)
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    resolve = rec.resolver(library.resolver(os.path.join(scratch, "no-library"), None), folder)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": scratch, "TMPDIR": scratch,
           "XDG_RUNTIME_DIR": scratch, "XDG_CONFIG_HOME": scratch + "/config", "XDG_DATA_HOME": scratch + "/data",
           "SONA_STUDIO_PLUGIN_PATH": surge, "SONA_STUDIO_AUDIO": "null", "SONA_STUDIO_TEST_INPUT": "1",
           "SONA_STUDIO_TEST_MIDI": "1"}
    events = []
    log = open(os.path.join(scratch, "engine.log"), "a")
    e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log, on_event=events.append)
    check(e.ready.wait(60) and not e.gone, "the engine starts, with made-up inputs")

    def send(song):
        return e.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), master_db=song.master_db(),
                      tracks=song.engine_tracks(drums, patches, resolve), meter=song.meter.engine())

    def clicks_song(tempo):
        s = Song()
        s.tempo = tempo
        s.paste(loops.BY_ID["drums-basic"], 0, 0)
        s.toggle(0, "mute")
        for name in ("Vocals", "Guitar"):
            s.new_track("audio-mine")["name"] = name
        return s

    inputs = e.call("inputs")
    by_id = {i["id"]: i for i in inputs.get("inputs", [])}
    check(by_id.get("test:multi", {}).get("channels") == 4 and by_id.get("test:tone", {}).get("channels") == 2,
          "each input says how many channels it has")

    # ----- two tracks from two inputs at once -----
    tempo = 120
    song = clicks_song(tempo)
    send(song)
    e.call("click", on=True)
    a_path, b_path = os.path.join(folder, "take 1.wav"), os.path.join(folder, "take 2.wav")
    r = e.call("record_audio", lanes=[{"track": "t2", "input": "test:clicks", "path": a_path},
                                      {"track": "t3", "input": "test:clicks-late", "path": b_path}],
               **{"from": 4, "count_in": 4})
    st = r
    check(r.get("ok") and len(r.get("lanes") or []) == 2 and r.get("recording_audio"),
          f"two inputs are recorded at once, one for each armed track ({len(r.get('lanes') or [])} lanes)")
    time.sleep((4.5 + 8.6) * 60 / tempo)
    st = e.call("state")
    r = e.call("record_audio_stop")
    e.call("click", on=False)
    lanes = r.get("lanes") or []
    check(r.get("ok") and [x.get("track") for x in lanes] == ["t2", "t3"] and all(x.get("take") for x in lanes)
          and st.get("monitors") and all("ms" in m for m in st["monitors"]),
          "  each input's take comes back with its track")
    offs = []
    for x in lanes:
        take = x.get("take") or {}
        hits = onsets(read_wav(take["path"]))[:8] if take.get("path") else []
        offs.append([(h - take["lead"] - k * 60 / tempo) * 1000 for k, h in enumerate(hits)] if len(hits) == 8 else [99.0])
    late = [x.get("timing", {}).get("input_ms", 0) for x in lanes]
    together = [abs(p - q) for p, q in zip(*offs)]
    check(all(max(abs(v) for v in o) < 2.0 for o in offs) and max(together) < 1.0 and late[1] - late[0] > 20,
          f"  both land on the beats ({min(min(o) for o in offs):.2f} to {max(max(o) for o in offs):.2f} ms) and "
          f"together (at most {max(together):.2f} ms apart), though the second input is {late[1] - late[0]:.0f} ms later "
          f"and says so")
    # Placed in the song, both are heard in the exported file on the beats.
    for x in lanes:
        idx = 1 if x["track"] == "t2" else 2
        rel = os.path.relpath(x["take"]["path"], folder)
        takes.land_audio(song, idx, [(1, rel, x["take"])], 4.0, 4.0, 4.0 + rec.beats_for(x["take"]["seconds"], tempo, 4.0))
    check(len(song.tracks) == 3 and all(len(t["items"]) == 1 for t in song.tracks[1:]),
          "  each on its own armed track")

    # ----- channels of a sound interface -----
    def one(kind, channels, name):
        path = os.path.join(folder, "Channels", name)
        spec = {"track": "t2", "input": "test:" + kind, "path": path}
        if channels is not None:
            spec["channels"] = channels
        r = e.call("record_audio", lanes=[spec], **{"from": 0, "count_in": 0})
        if not r.get("ok"):
            return r, None
        time.sleep(1.2)
        r = e.call("record_audio_stop")
        take = r.get("take") or {}
        return r, (read_wav(take["path"]) if take.get("path") else None)

    e.call("click", on=False)
    send(clicks_song(120))
    r, w = one("multi", [2], "two.wav")
    check(w is not None and w["channels"] == 1 and abs(pitch(w, 0.3, 0.8) - 440) < 10 and abs(level_db(w, 0.3, 0.8) + 15.05) < 0.5,
          f"channel 2 of a four-channel interface, alone: its 440 Hz tone, one channel ({w and round(pitch(w, 0.3, 0.8))} Hz)")
    r, w = one("multi", [3], "three.wav")
    check(w is not None and w["channels"] == 1 and abs(pitch(w, 0.3, 0.8) - 660) < 10,
          f"channel 3: its 660 Hz tone ({w and round(pitch(w, 0.3, 0.8))} Hz)")
    r, w = one("multi", [2, 3], "two-three.wav")
    check(w is not None and w["channels"] == 2 and abs(pitch(w, 0.3, 0.8) - 440) < 10
          and abs(level_db({"rate": w["rate"], "sides": [w["sides"][1]]}, 0.3, 0.8) + 21.07) < 0.5,
          "channels 2 and 3 as a stereo pair: left 440 Hz, right 660 Hz, quieter")
    r, w = one("multi", [5], "five.wav")
    check(not r.get("ok") and r.get("error") == "That sound input has 4 channels, so it has no channel 5."
          and r.get("track") == "t2", f"a channel the input does not have: {r.get('error')!r}")
    r = e.call("record_audio", lanes=[{"track": "t2", "input": "test:tone", "path": os.path.join(folder, "Channels", "ok.wav")},
                                      {"track": "t3", "input": "test:missing", "path": os.path.join(folder, "Channels", "no.wav")}],
               **{"from": 0, "count_in": 0})
    st = e.call("state")
    check(not r.get("ok") and r.get("track") == "t3" and not st.get("playing") and not st.get("input_open")
          and not os.path.exists(os.path.join(folder, "Channels", "ok.wav")),
          f"one input of two missing: nothing starts, the track is named ({r.get('error')!r})")

    # ----- punch in and out -----
    tempo = 120
    song = clicks_song(tempo)
    send(song)

    def record(kind, frm, seconds, name, **more):
        path = os.path.join(folder, "Punch", name)
        r = e.call("record_audio", lanes=[{"track": "t2", "input": "test:" + kind, "path": path}],
                   **{"from": frm, "count_in": 0}, **more)
        began = r.get("beat")
        time.sleep(seconds)
        r = e.call("record_audio_stop")
        r["began"] = began
        return r

    r = record("tone", 0, 4.3, "take 1.wav")      # 8 beats at 120 and a little more
    take = r.get("take") or {}
    takes.land_audio(song, 1, [(1, os.path.relpath(take["path"], folder), take)], 0.0, 0.0, 8.0)
    r = record("quiet", 4, 3.2, "take 2.wav", preroll=4)     # punch bar 2 (beats 4 to 8), a bar of pre-roll
    take = r.get("take") or {}
    check(r.get("ok") and r.get("began") is not None and r["began"] < 0.1 - 0 and r["began"] > -0.6,
          f"a punch with a bar of pre-roll starts the song a bar before the punch point (beat {r.get('began')})")
    takes.land_audio(song, 1, [(2, os.path.relpath(take["path"], folder), take)], 4.0, 4.0, 8.0)
    item = song.tracks[1]["items"][0]
    check(len(takes.sections(song, item)) == 2, "  the punch made take 2 heard in bar 2 only")
    send(song)
    out = os.path.join(scratch, "punch.wav")
    rr = e.call("render", timeout=300, path=out, start=0, end=12, tail=0)
    w = read_wav(out) if rr.get("ok") else None
    if w:
        before, inside, after = level_db(w, 0.3, 1.9), level_db(w, 2.1, 3.9), level_db(w, 4.1, 5.5)
        silent_after = level_db(w, 4.3, 5.8)
    check(w is not None and abs(before - inside) > 25 and inside > -80 and before > -30 and after < -80,
          f"exported: only the punched bar changed (bar 1 {w and round(before, 1)} dB, bar 2 {w and round(inside, 1)} dB "
          f"from the punch), and nothing was added after it ({w and round(after, 1)} dB)")
    _ = silent_after if w else None

    # ----- loop recording, two inputs, takes -----
    tempo = 120
    song = clicks_song(tempo)
    send(song)
    e.call("click", on=True)
    paths_a = [os.path.join(folder, "Loop", f"take {n}.wav") for n in range(1, 11)]
    paths_b = [os.path.join(folder, "Loop", f"take {n}.wav") for n in range(11, 21)]
    r = e.call("record_audio", lanes=[{"track": "t2", "input": "test:clicks", "path": paths_a[0], "paths": paths_a},
                                      {"track": "t3", "input": "test:rising", "path": paths_b[0], "paths": paths_b}],
               loop=[4, 12], **{"from": 4, "count_in": 4})
    beats = []
    t_end = time.monotonic() + 4 * 0.5 + 0.25 + 3.6 * 4.0
    while time.monotonic() < t_end:
        beats.append(e.call("state").get("beat", 0))
        time.sleep(0.1)
    r = e.call("record_audio_stop")
    e.call("click", on=False)
    lanes = r.get("lanes") or []
    ta = (lanes[0].get("takes") if lanes else None) or []
    tb = (lanes[1].get("takes") if len(lanes) > 1 else None) or []
    check(min(beats) < 0.5 and max(beats) < 12.05 and sum(1 for x, y in zip(beats, beats[1:]) if y < x - 2) >= 3,
          f"loop recording: the count-in before the loop is played, then the song goes round bars 2 to 3 "
          f"({sum(1 for x, y in zip(beats, beats[1:]) if y < x - 2)} times back to its start)")
    check(len(ta) == 4 and len(tb) == 4 and [t.get("pass") for t in ta] == [0, 1, 2, 3]
          and all(abs(t["seconds"] - 4.0) < 0.002 for t in ta[:3]) and ta[3].get("partial") and not ta[2].get("partial"),
          f"each time round is a take of its own, 4 seconds long (the last, stopped part way, too): "
          f"{[round(t.get('seconds', 0), 3) for t in ta]}")
    offs = []
    for t in ta[:3]:
        hits = onsets(read_wav(t["path"]))[:8]
        offs += [(h - t["lead"] - k * 0.5) * 1000 for k, h in enumerate(hits)] if len(hits) == 8 else [99.0]
    check(max(abs(x) for x in offs) < 2.0, f"  every take's claps are on the beats of the loop ({min(offs):.2f} to {max(offs):.2f} ms)")
    pitches = [pitch(read_wav(t["path"]), t["lead"] + 0.05, t["lead"] + 0.25) for t in tb[:3]]
    steps = [q - p for p, q in zip(pitches, pitches[1:])]
    check(len(pitches) == 3 and all(abs(s - 160) < 15 for s in steps),
          f"  each is the next time round, not the same one again: the rising tone is 160 Hz higher in each "
          f"({[round(p) for p in pitches]} Hz)")
    for t in tb:
        t["path_rel"] = os.path.relpath(t["path"], folder)
    idx, said = takes.land_audio(song, 2, [(11 + k, t["path_rel"], t) for k, t in enumerate(tb)], 4.0, 4.0, 12.0)
    item = song.tracks[2]["items"][0]
    check(len(item["loop"]["takes"]) == 4 and takes.active(item["loop"]) == 3, f"  in the song: {said!r}")
    # A comp: bar 2 from take 1, bar 3 from take 3.
    takes.split_every(song, 2, item, "bar")
    takes.choose_for_section(song, 2, item, 0, k=0)
    takes.choose_for_section(song, 2, item, 1, k=2)
    song.tracks[1]["items"] = []
    send(song)
    out = os.path.join(scratch, "comp.wav")
    rr = e.call("render", timeout=300, path=out, start=0, end=12, tail=0)
    w = read_wav(out) if rr.get("ok") else None
    p1 = pitch(w, 2.3, 2.6) if w else 0
    p2 = pitch(w, 4.3, 4.6) if w else 0
    expect1 = pitches[0] + 40 * 0.25 if pitches else 0
    expect2 = pitches[2] + 40 * 2.25 if len(pitches) > 2 else 0
    join = [max(w["mono"][int(t * w["rate"]):int((t + 0.001) * w["rate"])]) for t in (3.995, 4.0, 4.005)] if w else [0]
    check(w is not None and abs(p1 - expect1) < 15 and abs(p2 - expect2) < 15,
          f"the comp is heard with take 1 in bar 2 ({p1:.0f} Hz, {expect1:.0f} expected) and take 3 in bar 3 "
          f"({p2:.0f} Hz, {expect2:.0f} expected)")
    check(w is not None and min(join) > 0.05, f"  and no gap where they meet: the crossfade keeps the sound "
          f"({', '.join(f'{x:.3f}' for x in join)})")
    # Made into one sound file.
    pieces, total, lead = takes.flatten_pieces(song, item, resolve)
    flat = os.path.join(folder, "Loop", "comp 1.wav")
    rj = e.call("join_audio", path=flat, pieces=pieces, seconds=total)
    wf = read_wav(flat) if rj.get("ok") else None
    check(wf is not None and abs(wf["seconds"] - total) < 0.001 and abs(pitch(wf, lead + 0.3, lead + 0.6) - expect1) < 15
          and abs(pitch(wf, lead + 2.3, lead + 2.6) - expect2) < 15,
          f"the comp made into one sound file sounds the same ({rj.get('seconds', 0):.3f} s)")
    takes.flattened(song, 2, item, os.path.relpath(flat, folder), total, lead)
    send(song)
    out2 = os.path.join(scratch, "comp-flat.wav")
    e.call("render", timeout=300, path=out2, start=0, end=12, tail=0)
    w2 = read_wav(out2)
    check(abs(pitch(w2, 2.3, 2.6) - p1) < 5 and abs(pitch(w2, 4.3, 4.6) - p2) < 5,
          "  and in the song, as the comp was")

    # ----- input monitoring -----
    song = clicks_song(120)
    send(song)
    r = e.call("monitor", tracks=[{"track": "t2", "input": "test:tone"}])
    time.sleep(0.6)
    st = e.call("state")
    time.sleep(0.5)
    heard = e.call("state").get("null_peak", 0)
    mon = (st.get("monitors") or [{}])[0]
    check(r.get("ok") and r["monitoring"][0].get("ok") and heard > 0.1 and mon.get("track") == "t2" and "ms" in mon,
          f"monitoring a track's input with the song stopped: heard ({heard:.3f}), about {mon.get('ms', 0):.0f} ms late")
    song.tracks[1]["volume"] = -20
    send(song)
    time.sleep(0.3)
    e.call("state")
    time.sleep(0.5)
    quieter = e.call("state").get("null_peak", 0)
    check(0.05 * heard < quieter < 0.2 * heard, f"  through the track: its volume turned down 20 dB, the input is "
          f"heard 20 dB quieter ({quieter:.4f})")
    e.call("monitor", tracks=[])
    time.sleep(0.3)
    e.call("state")
    time.sleep(0.5)
    off = e.call("state")
    check(off.get("null_peak", 1) < 0.001 and not off.get("monitors"), "monitoring off: nothing heard, the input closed")
    out = os.path.join(scratch, "monitor-export.wav")
    e.call("monitor", tracks=[{"track": "t2", "input": "test:tone"}])
    rr = e.call("render", timeout=300, path=out, start=0, end=4, tail=0)
    check(rr.get("ok") and read_wav(out)["seconds"] > 1 and max(read_wav(out)["mono"]) < 0.001,
          "  an input being heard is never in an exported file")
    e.call("monitor", tracks=[])

    # ----- notes round a loop -----
    song = Song()
    song.tempo = 120
    song.new_track("electric-piano")
    send(song)
    e.call("midi_test", connect="Test keyboard")
    e.call("live", track="t1")
    e.call("click", on=True)
    r = e.call("record", loop=[0, 4], **{"from": 0, "count_in": 4})
    e.call("midi_test", play_on_clicks=67, count=14, ms=150)
    time.sleep(2.25 + 2 * 2.0 + 1.2)
    r = e.call("record_stop")
    e.call("click", on=False)
    notes = r.get("notes") or []
    by_pass = takes.note_passes(notes, 0.0, 4.0)
    check(len(by_pass) >= 2 and all(n.get("device") == "Test keyboard" for n in notes)
          and max(n["beat"] for n in notes) > 4,
          f"notes recorded round a loop are counted on and on, with the keyboard they came from "
          f"({len(notes)} notes in {len(by_pass)} times round)")
    e.call("midi_test", disconnect="Test keyboard")

    code = e.close(timeout=30)
    check(code == 0, f"the engine quits cleanly ({code})")
    log.close()


def main():
    args = sys.argv[1:]
    if args and args[0] == "--engine":
        engine_tests(args[1], args[2], args[3])
    else:
        model_tests(args[0])
    sys.exit(finish())


if __name__ == "__main__":
    main()
