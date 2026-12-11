#!/usr/bin/env python3
"""checks/studio-mix-test.py: Sona Studio's mixing batch: automation,
buses and sends, a track's output into a bus, sidechains, export formats
and loudness, autosave and backups, renaming and moving tracks
(sona-studio/sonastudio/automation.py, mixing.py, exporting.py,
autosave.py; engine/mix.h).

    python3 checks/studio-mix-test.py SONA
        the model, with no window and no engine (the programs check)
    python3 checks/studio-mix-test.py --engine STUDIO SURGE
        the same, then the real sound engine with no sound card (the
        studio check): automation heard changing over time, a send heard
        on its bus and not when there is none, a sidechain ducking a
        track, every kind of sound file written and read back with its
        length, rate and bits, and a loudness target reached

The settings (autosave choices, words) go to a scratch XDG_CONFIG_HOME and
XDG_STATE_HOME, never the person's own. Nothing is played out loud.
"""

import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave

failures = []
RATE = 44100


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def same(got, want, what):
    check(got == want, f"{what}: {got!r}" + ("" if got == want else f" (wanted {want!r})"))


def near(a, b, by):
    return a is not None and b is not None and abs(a - b) <= by


# ----- the model -----

def tone_loop(name="Tone", beats=16, bpm=120):
    return {"kind": "audio", "source": "mine", "id": "mine:" + name + ".wav", "name": name, "file": name + ".wav",
            "sound": "audio-mine", "category": "My loops", "seconds": beats * 60 / bpm, "lufs": None, "bpm": bpm,
            "file_bpm": bpm, "beats": beats, "stretch": False, "key": None, "key_sure": False, "gain_db": 0.0}


def two_tracks(S, loops):
    song = S.Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=4)
    bass = next(lp for lp in loops.LOOPS if lp["sound"] != "drums")
    song.paste(bass, 0, 0, new_track=True, times=2)
    return song


def rename_move_tests(S, mixing, loops):
    song = two_tracks(S, loops)
    a, b = song.tracks[0]["name"], song.tracks[1]["name"]
    same(mixing.rename(song, 0, "  Beat   one "), f"{a} is called Beat one now.", "rename: spaces tidied, said")
    same(song.tracks[0]["name"], "Beat one", "  the name is kept")
    same(mixing.rename(song, 0, ""), "Beat one keeps its name: a name can't be empty.", "  an empty name is refused")
    same(mixing.rename(song, 0, b), f"There is already a track called {b}. Choose another name.",
         "  a name another track has is refused")
    same(mixing.rename(song, 0, "Beat one"), "It is called Beat one already.", "  the same name: nothing to do")
    same(song.undo(), f"Undid: rename {a} to Beat one.", "  undone in one, with words")
    same(song.tracks[0]["name"], a, "  and the old name is back")
    i, w = mixing.move(song, 0, 1)
    same((i, w), (1, f"{a} moved down, after {b}: track 2 of 2."), "move down: where it went")
    same([t["name"] for t in song.tracks], [b, a], "  the order")
    same(mixing.move(song, 1, 1)[1], f"{a} is already the last track.", "  the last can't go further")
    same(mixing.move(song, 0, -1)[1], f"{b} is already the first track.", "  nor the first up")
    song.undo()
    same([t["name"] for t in song.tracks], [a, b], "  undo puts it back")
    # Saved and read back.
    mixing.rename(song, 1, "Low end")
    mixing.move(song, 1, -1)
    again = round_trip(S, song)
    same([t["name"] for t in again.tracks], ["Low end", a], "  names and order kept in the song file")


def round_trip(S, song):
    path = os.path.join(SCRATCH, f"rt-{time.monotonic_ns()}.sona-song")
    song.save(path)
    return S.Song.load(path)


def bus_tests(S, mixing, loops, sounds):
    song = two_tracks(S, loops)
    drums, bass = song.tracks[0], song.tracks[1]
    i, w = mixing.new_bus(song)
    same((i, w.split(".")[0]), (2, "Added Reverb bus, a bus, track 3 of 3"), "a new bus, named, placed last")
    bus = song.tracks[2]
    check(mixing.is_bus(bus) and bus["bus"] == 0 and bus["items"] == [] and sounds.family(bus["sound"]) == "bus",
          "  it is a bus, number 0, with no loops; its family is 'bus'")
    same(song.row_words(bus), "Reverb bus, bus, nothing sent here yet", "  its line in Song says it is a bus")
    _i, w2 = mixing.new_bus(song, at=0)
    same((song.tracks[1]["name"], song.tracks[1]["bus"]), ("Echo bus", 1), "  a second bus after the track you are on")
    same(mixing.new_bus(song, "Echo bus")[1], "There is already a track called Echo bus. Choose another name.",
         "  names are not taken twice")
    song.undo()
    # A bus plays no loops.
    check(not song.takes(bus, loops.BY_ID["drums-basic"]), "a bus can't take a loop")
    k, w = song.paste(loops.BY_ID["drums-basic"], 0, 2)
    check(k != 2 and "a bus" in w, f"  pasting on a bus goes to another track, and says why: {w}")
    song.undo()
    drums, bass, bus = song.tracks       # (undo gives the song back as copies)
    # Sends.
    k, w = mixing.add_send(song, 0, bus["id"])
    same((k, w), (0, f"{drums['name']} sends to Reverb bus, minus 10 decibels. Send 1 of 1."), "a send, said")
    same(mixing.add_send(song, 0, bus["id"])[1], f"{drums['name']} sends to Reverb bus already.", "  not twice")
    same(mixing.add_send(song, 2, bus["id"])[1], "A bus can't send to itself.", "  a bus not to itself")
    same(mixing.step_send(song, 0, 0, 1), "Send to Reverb bus: minus 9 decibels.", "  a step louder")
    mixing.step_send(song, 0, 0, 1)
    same(song.undo_stack[-1][0], f"send of {drums['name']} to Reverb bus, minus 10 decibels to minus 8 decibels",
         "  steps one after another are one thing to undo")
    same(mixing.set_send(song, 0, 0, pre=True).split(":")[0], "The send to Reverb bus is taken before the track's volume now",
         "  before the volume (pre-fader)")
    same(mixing.send_words(song, drums["sends"][0]), "Send to Reverb bus, minus 8 decibels, before the volume (pre-fader)",
         "  its words")
    same(mixing.set_send(song, 0, 0, db="-75"), "Send to Reverb bus: minus 60 decibels.", "  typed, kept in its limits")
    same(mixing.set_send(song, 0, 0, db="loud"), "loud is not a number of decibels.", "  nonsense refused")
    same(song.row_words(bus), "Reverb bus, bus, 1 track sends here", "  the bus counts who sends to it")
    # Output into a bus.
    same(mixing.set_output(song, 1, bus["id"]), f"{bass['name']} goes into Reverb bus now, not straight to the whole song.",
         "a track's output into a bus")
    check(song.row_words(bass).endswith("into Reverb bus"), f"  said on its line: {song.row_words(bass)}")
    _i, _w = mixing.new_bus(song, "Group")
    group = song.tracks[-1]
    mixing.set_output(song, 2, group["id"])
    same(mixing.set_output(song, 3, bus["id"]),
         "Group can't go into Reverb bus: Reverb bus goes into Group already.", "  no circles of buses")
    same(mixing.add_send(song, 3, bus["id"])[1], "Reverb bus goes into Group, so Group can't send to it.",
         "  nor a circle through a send")
    # Solo-safe.
    drums["solo"] = True
    check(song.audible(drums) and not song.audible(bass) and song.audible(bus) and song.audible(group),
          "solo: the soloed track and every bus are heard (solo-safe), the others not")
    drums["solo"], group["solo"] = False, True
    check(song.audible(bus) and song.audible(bass) and not song.audible(drums),
          "  a soloed bus brings the tracks that go into it (through another bus too)")
    group["solo"] = False
    bus["mute"] = True
    check(not song.audible(bus), "  a muted bus is not heard")
    bus["mute"] = False
    # The engine is given it all.
    et = song.engine_tracks("/d", "/p")
    same(et[0].get("sends"), [{"bus": 0, "db": -60.0, "pre": True}], "the engine: a send by bus number")
    same((et[1].get("output"), et[2].get("bus"), et[2]["sound"]), (bus["id"], 0, {"kind": "bus"}),
         "  an output by track id, a bus by its number")
    # Saved: references by place; read back with new ids.
    again = round_trip(S, song)
    t0, t1, b2, g3 = again.tracks
    check(mixing.is_bus(b2) and mixing.is_bus(g3) and t0["sends"][0]["to"] == b2["id"] and t1["output"] == b2["id"]
          and b2["output"] == g3["id"] and t0["sends"][0]["pre"] and t0["sends"][0]["db"] == -60.0,
          "the song file keeps buses, sends and outputs")
    with open(again.path, encoding="utf-8") as f:
        raw = json.load(f)
    same((raw["tracks"][0]["sends"][0]["to"], raw["tracks"][1]["output"]), (2, 2), "  named by place in the file")
    # Deleting a bus forgets what pointed to it.
    w = again.delete_track(2)
    check(w == "Deleted the bus Reverb bus." and not again.tracks[0].get("sends") and not again.tracks[1].get("output"),
          f"deleting a bus takes away its sends and outputs: {w}")
    again.undo()
    check(again.tracks[0].get("sends") and again.tracks[1].get("output"), "  undo brings them back")
    # Damaged links are left out.
    raw["tracks"][0]["sends"] = [{"to": 0, "db": -5}, {"to": 99}, {"to": 2, "db": "x"}, "nonsense"]
    raw["tracks"][1]["output"] = 1
    path = os.path.join(SCRATCH, "damaged-links.sona-song")
    with open(path, "w") as f:
        json.dump(raw, f)
    d = S.Song.load(path)
    check(not d.tracks[0].get("sends") and not d.tracks[1].get("output"), "  damaged sends and outputs are left out")
    # An old song without any of this is written as it was.
    old = two_tracks(S, loops)
    data = old.to_json()
    check(all(k not in json.dumps(data) for k in ("\"sends\"", "\"output\"", "\"automation\"", "\"export\"", "\"kind\": \"bus\"")),
          "a song without buses, sends or automation is written as before")
    # Sidechain.
    _uid, _w = sounds.add_effect(song, 1, {"kind": "builtin", "type": "compressor", "name": "Compressor"})
    uid = song.tracks[1]["effects"][-1]["uid"]
    w = mixing.set_sidechain(song, 1, uid, drums["id"])
    check(w.startswith(f"Compressor on {bass['name']} listens to {drums['name']} now"), f"a sidechain: {w}")
    same(mixing.set_sidechain(song, 1, uid, bass["id"]),
         f"Compressor listens to {bass['name']} itself already. Choose another track.", "  not to its own track")
    spec = song.engine_tracks("/d", "/p")[1]["effects"][-1]
    same(spec.get("sidechain"), drums["id"], "  the engine is told what it listens to")
    again = round_trip(S, song)
    same(again.tracks[1]["effects"][-1].get("sidechain"), again.tracks[0]["id"], "  kept in the song file")
    same(mixing.set_sidechain(song, 1, uid, None), f"Compressor listens to {bass['name']}'s own sound again.",
         "  and back to its own sound")
    song.undo()
    song.delete_track(0)
    check(not song.tracks[0]["effects"][-1].get("sidechain"), "  deleting the track it listened to forgets it")
    # The effects that need a sidechain are offered now.
    found = [{"name": "Calf Sidechain Compressor", "key": "LV2:scc", "format": "LV2", "maker": "Calf Studio Gear"}]
    same([p["key"] for p in sounds.effects_to_offer(found)], ["LV2:scc"], "the Calf sidechain effects are offered")


def automation_tests(S, A, mixing, loops, words):
    song = two_tracks(S, loops)
    drums = song.tracks[0]
    V = {"what": "volume"}
    k, w = A.add_point(song, drums, V, 0, 0)
    same((k, w), (0, "Added a point, 1 of 1: Bar 1: normal volume, the last point: it holds to the end."),
         "a volume point, said in the song's words")
    k, w = A.add_point(song, drums, V, 16, -12)
    same(w, "Added a point, 2 of 2: Bar 5: 12 decibels quieter, the last point: it holds to the end.", "  a second")
    same(A.point_words(song, drums, A.find(song, drums, V), 0), "Bar 1: normal volume, straight line to the next point",
         "  the first now goes on in a straight line")
    same(A.add_point(song, drums, V, 16, -6)[1], "Changed the point: Bar 5: 6 decibels quieter, the last point: it holds to the end.",
         "  a point where one is: changed")
    lane = A.find(song, drums, V)
    same(A.value_at(lane, 8), -3.0, "  halfway along a straight line, halfway between")
    same(A.set_shape(song, drums, V, 0), "Bar 1: normal volume, smooth curve to the next point.", "  the shape: smooth")
    check(near(A.value_at(lane, 4), -6 * (1 - math.cos(math.pi * 0.25)) / 2, 1e-9), "  a smooth curve is slow at first")
    same(A.set_shape(song, drums, V, 0), "Bar 1: normal volume, holds, and jumps at the next point.", "  then jump")
    same(A.value_at(lane, 15.9), 0.0, "  a jump holds until the next point")
    A.set_shape(song, drums, V, 0, "line")
    same(A.step_value(song, drums, V, 1, 1), "Bar 5: 5 decibels quieter, the last point: it holds to the end.",
         "  Right: a decibel up")
    k, w = A.move_point(song, drums, V, 1, 4)
    same(w, "Bar 6: 5 decibels quieter, the last point: it holds to the end.", "  Shift+Right: a bar later")
    same(A.move_point(song, drums, V, 1, -24)[1], "It can't go past the point before it.", "  not past its neighbour")
    same(A.set_value(song, drums, V, 1, "100"), "Bar 6: 12 decibels louder, the last point: it holds to the end.",
         "  typed: kept in its limits")
    same(A.set_value(song, drums, V, 1, "abc"), "That is not a value.", "  nonsense refused")
    # Classical words for a volume ramp.
    words.set_mode("classical")
    w = A.point_words(song, drums, lane, 0)
    check("crescendo to the next point" in w, f"classical words: a rising volume is a crescendo: {w}")
    A.set_value(song, drums, V, 1, -12)
    check("diminuendo" in A.point_words(song, drums, lane, 0), "  and a falling one a diminuendo")
    words.set_mode("jazz")
    check("straight line to the next point" in A.point_words(song, drums, lane, 0), "  jazz words: plain")
    words.set_mode("producer")
    same(song.row_words(drums), f"{drums['name']}, volume automated", "the track's line says it is automated")
    # Undo: steps on one point are one undo.
    A.add_point(song, drums, V, 4, -1)
    A.remove_point(song, drums, V, 1)
    n = len(song.undo_stack)
    A.step_value(song, drums, V, 1, 1)
    A.step_value(song, drums, V, 1, 1)
    same(len(song.undo_stack), n + 1, "steps on a point one after another: one thing to undo")
    # Copy and paste points.
    copied = A.copy_points(lane, 0, 32)
    same(len(copied["points"]), 2, "copy the points of bars 1 to 8")
    same(A.paste_points(song, drums, V, copied, 32), "Pasted 2 points at bar 9.", "  pasted at bar 9")
    same([p["beat"] for p in lane["points"]], [0.0, 20.0, 32.0, 52.0], "  where they went")
    same(A.paste_points(song, drums, {"what": "pan"}, copied, 0)[:40], "The copied points are of volume, and thi",
         "  not into another kind of lane")
    # Pan, mute, a send, a plugin's setting.
    P, M = {"what": "pan"}, {"what": "mute"}
    A.add_point(song, drums, P, 0, -100)
    A.add_point(song, drums, P, 16, 100)
    same(A.value_words(P, 30), "a little right", "pan values in pan's words")
    A.add_point(song, drums, M, 8, 1)
    same(A.set_shape(song, drums, M, 0), "Mute always jumps: it is on or off.", "mute always jumps")
    same(A.step_value(song, drums, M, 0, 1), "Bar 3: heard, the last point: it holds to the end.", "  Left or Right switches it")
    _i, _w = mixing.new_bus(song)
    bus = song.tracks[-1]
    mixing.add_send(song, 0, bus["id"])
    Sd = {"what": "send", "to": bus["id"]}
    A.add_point(song, drums, Sd, 0, -60)
    A.add_point(song, drums, Sd, 8, 0)
    Pp = {"what": "param", "effect": None, "param": "cutoff", "name": "Cutoff", "owner": "Surge XT"}
    A.add_point(song, song.tracks[1], Pp, 0, 0.25)
    same(A.lane_words(song, song.tracks[1], A.find(song, song.tracks[1], Pp)), "Cutoff of Surge XT, 1 point",
         "a plugin's setting is a lane too")
    same(A.value_words(Pp, 0.5, texts={0.5: "1.2 kHz"}), "1.2 kHz", "  said in the plugin's words when it gave them")
    offered = [A.lane_name(song, drums, x) for x in A.lanes_offered(song, drums)]
    same(offered, ["Volume", "Pan", "Mute", "Send to Reverb bus"], "the lanes a track offers, those it has first")
    w = A.at_words(song, drums, 8)
    check(w.startswith("volume ") and "pan centre, mute heard, send to reverb bus 0 decibels" in w,
          f"T: what is automated at the playhead: {w}")
    # The whole song's volume.
    A.add_point(song, None, V, 0, 0)
    A.add_point(song, None, V, 8, -30)
    same(A.lane_name(song, None, V), "Volume of the whole song", "the whole song's volume can be automated")
    # The engine.
    et = song.engine_tracks("/d", "/p")[0]["automation"]
    names = [x["param"] for x in et]
    same(names, ["volume", "pan", "mute", "send:0"], "the engine is given each lane")
    gain = song.engine_tracks("/d", "/p")[0]["gain_db"] - int(drums.get("volume", 0))
    vol = et[0]["points"]
    check(vol[0] == [0.0, gain + 0.0] and vol[A.SMOOTH_PIECES] == [20.0, gain + lane["points"][1]["value"]]
          and near(vol[A.SMOOTH_PIECES // 2][1], gain + lane["points"][1]["value"] / 2, 1e-9),
          f"  volume in the engine's decibels (the sound's level added), a line as short lines: {vol[:3]}")
    mute = et[2]["points"]
    same(mute, [[8.0, 1.0]], "  mute: 1 is heard for the engine (the point was switched to heard)")
    pan = et[1]["points"]
    same((pan[0], pan[-1]), ([0.0, -1.0], [16.0, 1.0]), "  pan from -1 to 1")
    A.set_shape(song, drums, P, 0, "smooth")
    pts = song.engine_tracks("/d", "/p")[0]["automation"][1]["points"]
    same(len(pts), A.SMOOTH_PIECES + 1, "  a smooth curve is given as short straight lines")
    A.set_shape(song, drums, P, 0, "jump")
    pts = song.engine_tracks("/d", "/p")[0]["automation"][1]["points"]
    same(pts, [[0.0, -1.0], [16.0 - A.JUMP_GAP, -1.0], [16.0, 1.0]], "  a jump as two points close together")
    same(song.engine_automation()[0]["points"][0], [0.0, S.MASTER_DB], "  the whole song's volume, from its level")
    held = song.engine_tracks("/d", "/p", overrides={A.lane_key(drums, V): -20})[0]["automation"][0]["points"]
    same(held, [[0.0, gain - 20]], "  a setting held while recording: one value")
    # The file.
    again = round_trip(S, song)
    a0 = again.tracks[0]
    same([x["what"] for x in a0["automation"]], ["volume", "pan", "mute", "send"], "the song file keeps the lanes")
    same(a0["automation"][3]["to"], again.tracks[-1]["id"], "  a send's lane names its bus anew")
    same(A.find(again, again.tracks[1], Pp)["points"], [{"beat": 0.0, "value": 0.25, "shape": "line"}],
         "  a plugin's setting kept")
    same(again.automation[0]["points"][-1]["value"], -30.0, "  the whole song's")
    raw = again.to_json()
    raw["tracks"][0]["automation"] += [{"what": "volume", "points": "x"}, {"what": "nonsense"},
                                       {"what": "pan", "points": [{"beat": "a", "value": 1}, {"beat": 2, "value": 900}]}]
    raw["tracks"][1]["automation"][0]["effect"] = 7
    path = os.path.join(SCRATCH, "damaged-auto.sona-song")
    with open(path, "w") as f:
        json.dump(raw, f)
    d = S.Song.load(path)
    same(len(d.tracks[0]["automation"]), 4, "  damaged lanes left out, the good ones kept")
    check(not d.tracks[1].get("automation"), "  a lane of an effect that is not there is left out")
    # Undo of the whole lot.
    s2 = two_tracks(S, loops)
    A.add_point(s2, s2.tracks[0], V, 0, -3)
    same(s2.undo(), "Undid: add a point to Volume of " + s2.tracks[0]["name"] + ".", "undo of a point, with words")
    check(not s2.tracks[0].get("automation"), "  and it is gone")
    s2.redo()
    same(A.remove_point(s2, s2.tracks[0], V, 0), "Removed the point at bar 1. 0 points left.", "a point removed")
    check(not s2.tracks[0].get("automation"), "  an empty lane is not kept")
    # Bars inserted and deleted move the points.
    s3 = two_tracks(S, loops)
    A.add_point(s3, s3.tracks[0], V, 8, -3)
    A.add_point(s3, s3.tracks[0], V, 16, -6)
    from sonastudio import bars
    bars.insert(s3, 4, 2)
    same([p["beat"] for p in A.find(s3, s3.tracks[0], V)["points"]], [16.0, 24.0], "inserted bars move the points after")
    bars.delete(s3, 16, 1)
    same([p["beat"] for p in A.find(s3, s3.tracks[0], V)["points"]], [20.0], "  deleted bars take theirs away")
    recorder_tests(S, A, loops)


def recorder_tests(S, A, loops):
    V = {"what": "volume"}
    # Touch: written while moved, back to what was there when let go.
    song = two_tracks(S, loops)
    t = song.tracks[0]
    A.add_point(song, t, V, 0, -6)
    r = A.Recorder("touch")
    r.armed = True
    r.start(0)
    r.touch(song, t, V, 4, -3, 10.0)
    r.touch(song, t, V, 5, 0, 10.2)
    same(r.overrides(), {A.lane_key(t, V): 0}, "touch: the setting is held while it is moved")
    check(not r.tick(6, 10.5) and r.tick(7, 11.3), "  a moment after the last move it is let go")
    same(r.overrides(), {}, "  and then nothing is held")
    w = r.stop(song, 12)
    same(w, f"Recorded automation: Volume of {t['name']}.", "  stopping puts the moves in the song")
    pts = [(p["beat"], p["value"]) for p in A.find(song, t, V)["points"]]
    check(pts[0] == (0.0, -6.0) and (4.0, -3.0) in pts and (5.0, 0.0) in pts and pts[-1][1] == -6.0,
          f"  the moves, and back to minus 6 after: {pts}")
    same(song.undo(), "Undid: record automation.", "  one thing to undo")
    # Latch: the last value holds until the stop.
    song = two_tracks(S, loops)
    t = song.tracks[0]
    A.add_point(song, t, V, 0, -6)
    A.add_point(song, t, V, 40, -6)
    r = A.Recorder("latch")
    r.armed = True
    r.start(0)
    r.touch(song, t, V, 4, -2, 1.0)
    r.tick(20, 50.0)
    same(r.overrides(), {A.lane_key(t, V): -2}, "latch: held after the moves, until the stop")
    r.stop(song, 16)
    lane = A.find(song, t, V)
    same((A.value_at(lane, 10), A.value_at(lane, 16), A.value_at(lane, 40)), (-2.0, -2.0, -6.0),
         "  the last value to the stop, then the lane as it was")
    # Write: everything from the start of playing.
    song = two_tracks(S, loops)
    t = song.tracks[0]
    A.add_point(song, t, V, 6, -20)
    r = A.Recorder("write")
    r.armed = True
    r.start(4)
    r.touch(song, t, V, 8, -1, 1.0)
    r.stop(song, 12)
    lane = A.find(song, t, V)
    check(not any(p["beat"] == 6 for p in lane["points"]) and A.value_at(lane, 4) == -20 and A.value_at(lane, 10) == -1.0,
          f"write: the points where it played are written anew: {lane['points']}")
    # Not armed: nothing.
    r = A.Recorder()
    check(not r.touch(song, t, V, 1, 0, 0) and r.stop(song, 4) == "", "not armed: nothing is recorded")
    # A knob turned slowly leaves few points.
    song = two_tracks(S, loops)
    t = song.tracks[0]
    r = A.Recorder("latch")
    r.armed = True
    r.start(0)
    for i in range(100):
        r.touch(song, t, V, i * 0.1, -i * 0.1, i * 0.01)
    r.stop(song, 12)
    n = len(A.find(song, t, V)["points"])
    check(n <= 4, f"  a steady move is kept as a few points, not a hundred: {n}")


def export_tests(S, E, loops):
    song = two_tracks(S, loops)
    same(E.of(song), E.DEFAULT, "a song that never chose exports as always")
    same(E.words(E.of(song)), "WAV, 16-bit, 44.1 kHz", "  said")
    same(E.engine_render(E.of(song), "/x.wav"), {"path": "/x.wav", "rate": 44100, "tail": 2.0, "format": "wav",
                                                 "bits": 16, "dither": False}, "  the engine is asked as before")
    o = E.tidy({"format": "flac", "bits": 32, "rate": 96000, "loudness": -14, "dither": True})
    same((o["bits"], E.words(o)), (24, "FLAC, 24-bit, 96 kHz, brought to minus 14 LUFS"), "FLAC has no 32 bits")
    r = E.engine_render(o, "/x.flac")
    same((r["format"], r["bits"], r["dither"], r["loudness"]), ("flac", 24, True, -14.0), "  the engine: FLAC, dither, loudness")
    o = E.tidy({"format": "opus", "rate": 44100, "quality": "small"})
    same((o["rate"], E.extension(o)), (48000, ".opus"), "Opus is always 48 kHz")
    r = E.engine_render(o, "/x.wav")
    same((r["format"], r["bits"]), ("wav", 32), "  the engine writes a 32-bit WAV for ffmpeg")
    cmd = E.ffmpeg_args(o, "/x.wav", "/x.opus", "My song")
    check(cmd[0] == "ffmpeg" and "libopus" in cmd and "64k" in cmd and "title=My song" in cmd, f"  ffmpeg makes the Opus file: {cmd}")
    cmd = E.ffmpeg_args(E.tidy({"format": "mp3", "rate": 96000}), "/x.wav", "/x.mp3")
    check("libmp3lame" in cmd and "48000" in cmd, "MP3: at most 48 kHz, through ffmpeg")
    same(E.ffmpeg_args(E.tidy({"format": "ogg"}), "a", "b"), None, "Ogg: the engine writes it itself")
    same(E.engine_render(E.tidy({"format": "ogg", "quality": "medium"}), "/x.ogg")["quality"], 6, "  at its quality")
    same(E.read({"format": "aiff", "rate": 7, "bits": 3, "loudness": 4}), E.DEFAULT, "damaged choices: as always")
    same(E.read("x"), None, "  not choices at all: none")
    song.export = E.tidy({"format": "mp3", "quality": "medium", "loudness": -16})
    again = round_trip(S, song)
    same(again.export, song.export, "the choices are kept with the song")
    song.markers = [{"beat": 4.0, "name": "Verse"}, {"beat": 8.0, "name": "Chorus"}]
    rs = E.ranges(song, (4.0, 12.0))
    same([r[1] for r in rs], ["The whole song", "The marked bars, bars 2 to 3", "From the start to Verse, bar 1",
                              "From Verse to Chorus, bar 2", f"From Chorus to the end, bars 3 to {song.meter.bar_of(song.end() - 0.001)}"],
         "what part of the song can be exported")
    same(E.file_name("A/B", E.tidy({"format": "flac"}), "bars 3 to 6"), "A-B, bars 3 to 6.flac", "the file's name")
    # A template keeps buses and sends, not automation (its places are that song's).
    from sonastudio import automation as A, mixing, templates
    t = two_tracks(S, loops)
    mixing.new_bus(t)
    mixing.add_send(t, 0, t.tracks[2]["id"])
    A.add_point(t, t.tracks[0], {"what": "volume"}, 4, -3)
    A.add_point(t, None, {"what": "volume"}, 4, -3)
    studio = os.path.join(SCRATCH, "templates-studio")
    templates.save(t, studio, "With a bus")
    new, _w = templates.new_song(studio, "With a bus")
    check(mixing.is_bus(new.tracks[2]) and new.tracks[0].get("sends") and not new.tracks[0].get("automation")
          and not new.automation, "a template keeps buses and sends, and no automation")
    same(E.loudness_words(-14, -14.3), " Its loudness is minus 14.3 LUFS, as chosen.", "the loudness reached, said")
    check("could not be made louder" in E.loudness_words(-9, -11), "  and when it could not get there")


def autosave_tests(S, AS, loops):
    state = os.path.join(SCRATCH, "state")
    os.environ["XDG_STATE_HOME"] = state
    same(AS.load_settings(), AS.DEFAULT, "autosave: every 2 minutes and 5 backups, unless chosen")
    AS.save_settings({"minutes": 5, "backups": 3})
    same(AS.load_settings(), {"minutes": 5, "backups": 3}, "  the person's choice is kept")
    with open(AS.settings_path(), "w") as f:
        f.write("{damaged")
    same(AS.load_settings(), AS.DEFAULT, "  a damaged choice: as at first")
    song = two_tracks(S, loops)
    song.name = "Night drive"
    own = os.path.join(SCRATCH, "Night drive.sona-song")
    song.save(own)
    with open(own) as f:
        saved = f.read()
    song.paste(loops.BY_ID["drums-basic"], 32, 0)
    AS.write(song, now=time.time())
    with open(own) as f:
        check(f.read() == saved, "the autosave never writes the person's own song file")
    check(song.changed and song.path == own, "  and leaves the song as it was: unsaved, its own file")
    folder = AS.state_folder()
    same(sorted(os.listdir(folder)), sorted([f"{os.getpid()}.json", f"{os.getpid()}.sona-song"]),
         "  it is in a file of its own, by this window's number")
    same(AS.left_behind(), [], "this window's own autosave is not offered back while it runs")
    # A Sona Studio that is gone: its autosave is offered.
    dead = 2 ** 22 + 12345
    while True:
        try:
            os.kill(dead, 0)
            dead += 1
        except ProcessLookupError:
            break
        except PermissionError:
            dead += 1
    for src, dst in zip(AS.files(), AS.files(dead)):
        shutil.copy(src, dst)
    left = AS.left_behind()
    same([i["pid"] for i in left], [dead], "the autosave of a Sona Studio that is gone is found")
    back, w = AS.recover(left[0])
    check(back is not None and back.changed and back.path == own and back.name == "Night drive"
          and len(back.tracks[0]["items"]) == len(song.tracks[0]["items"]),
          f"  brought back as it was, unsaved, with its own file: {w}")
    check(w.startswith("Brought back Night drive as it was autosaved at ") and "Control+S" in w, "  said plainly")
    AS.throw_away(left[0])
    same(AS.left_behind(), [], "  thrown away: offered no more")
    AS.remove()
    same(os.listdir(folder), [], "saved or closed: this window's autosave goes")
    with open(os.path.join(folder, "77.json"), "w") as f:
        f.write("nonsense")
    same(AS.left_behind(), [], "  a damaged one is not offered")
    # Backups.
    studio = os.path.join(SCRATCH, "studio")
    os.makedirs(studio, exist_ok=True)
    path = os.path.join(studio, "Night drive.sona-song")
    same(AS.keep_backup(path, studio, "Night drive", 3), None, "backups: none for a song not saved before")
    made = []
    for i in range(5):
        with open(path, "w") as f:
            f.write(f"version {i}")
        os.utime(path, (1000 + i, 1000 + i))
        made.append(AS.keep_backup(path, studio, "Night drive", 3, now=2000 + i))
    kept = AS.backups(studio, "Night drive")
    same(len(kept), 3, "  only the newest 3 are kept")
    with open(kept[0]) as f:
        same(f.read(), "version 4", "  the newest first")
    check(os.path.basename(kept[0]).startswith("Night drive ") and kept[0].endswith(".sona-song"),
          f"  named with the date and time: {os.path.basename(kept[0])}")
    same(AS.keep_backup(path, studio, "Night drive", 0), None, "  0: no backups")
    os.environ.pop("XDG_STATE_HOME", None)


def model(root):
    """root: the folder that holds sonastudio."""
    global SCRATCH
    sys.path.insert(0, root)
    SCRATCH = tempfile.mkdtemp(prefix="studio-mix-")
    os.environ["XDG_CONFIG_HOME"] = os.path.join(SCRATCH, "config")
    os.environ["XDG_STATE_HOME"] = os.path.join(SCRATCH, "state")
    from sonastudio import automation, autosave, exporting, loops, mixing, sounds
    from sonastudio import song as S
    from sonastudio import words
    words.set_mode("producer")
    rename_move_tests(S, mixing, loops)
    bus_tests(S, mixing, loops, sounds)
    automation_tests(S, automation, mixing, loops, words)
    export_tests(S, exporting, loops)
    autosave_tests(S, autosave, loops)


# ----- the engine -----

def tone_wav(path, seconds, freq=440.0, level=0.25, bursts=None):
    """A stereo 16-bit WAV: a steady sine, or bursts=(on, off) seconds."""
    n = int(round(seconds * RATE))
    data = bytearray(n * 4)
    for i in range(n):
        t = i / RATE
        on = bursts is None or (t % (bursts[0] + bursts[1])) < bursts[0]
        v = int(32767 * level * math.sin(2 * math.pi * freq * t)) if on else 0
        struct.pack_into("<hh", data, i * 4, v, v)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(data))


def read_pcm(path):
    """(left, right, rate) of a 16 or 24-bit WAV."""
    with wave.open(path, "rb") as w:
        rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        data = w.readframes(n)
    if width == 2:
        s = struct.unpack(f"<{len(data) // 2}h", data)
        full = 32768.0
    else:
        s = [int.from_bytes(data[i:i + 3], "little", signed=True) for i in range(0, len(data), 3)]
        full = 8388608.0
    s = [x / full for x in s]
    if ch == 1:
        return s, s, rate
    return s[0::2], s[1::2], rate


def db_rms(x, a, b, rate):
    part = x[int(a * rate):int(b * rate)]
    if not part:
        return -200.0
    r = math.sqrt(sum(v * v for v in part) / len(part))
    return 20 * math.log10(r) if r > 0 else -200.0


def flac_info(path):
    with open(path, "rb") as f:
        head = f.read(42)
    if head[:4] != b"fLaC":
        return None
    si = head[8:42]
    rate = (si[10] << 12) | (si[11] << 4) | (si[12] >> 4)
    bits = (((si[12] & 1) << 4) | (si[13] >> 4)) + 1
    total = ((si[13] & 0xF) << 32) | int.from_bytes(si[14:18], "big")
    return {"rate": rate, "bits": bits, "seconds": total / rate}


def float_wav_info(path):
    """A WAV file's header: format (1 PCM, 3 float), channels, rate, bits,
    seconds."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    i, fmt, out = 12, None, {}
    while i + 8 <= len(data):
        cid, size = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        body = data[i + 8:i + 8 + size]
        if cid == b"fmt ":
            fmt, ch, rate, _br, block, bits = struct.unpack("<HHIIHH", body[:16])
            if fmt == 0xFFFE and len(body) >= 26:
                fmt = struct.unpack("<H", body[24:26])[0]
            out.update(format=fmt, channels=ch, rate=rate, bits=bits, block=block)
        elif cid == b"data":
            out["seconds"] = size / out["block"] / out["rate"]
        i += 8 + size + (size & 1)
    return out


def probe(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                           capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout)
        st = data["streams"][0]
        return {"codec": st.get("codec_name"), "rate": int(st.get("sample_rate", 0)),
                "seconds": float(data["format"].get("duration", 0))}
    except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
        return None


def engine(studio, surge):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio import automation as A, exporting as E, mixing, sounds
    from sonastudio import song as S
    from sonastudio.engine import Engine
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="studio-mix-engine-")
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": scratch, "TMPDIR": scratch, "XDG_RUNTIME_DIR": scratch,
        "XDG_CONFIG_HOME": os.path.join(scratch, "config"), "XDG_DATA_HOME": os.path.join(scratch, "data"),
        "SONA_STUDIO_PLUGIN_PATH": surge, "SONA_STUDIO_AUDIO": "null",
        "SONA_STUDIO_TEST_MIDI": "1",       # a made-up MIDI controller, for the knob below
    }
    log = open(os.path.join(scratch, "engine.log"), "w")
    events = []
    eng = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=log, on_event=events.append)
    check(eng.ready.wait(60) and not eng.gone, "the engine starts")
    tone = os.path.join(scratch, "Tone.wav")
    tone_wav(tone, 8.0)
    pulse = os.path.join(scratch, "Pulse.wav")
    tone_wav(pulse, 8.0, freq=110.0, level=0.5, bursts=(0.5, 0.5))
    files = {"Tone.wav": tone, "Pulse.wav": pulse}

    def resolve(loop):
        return files.get(loop["file"])

    def send(song, **more):
        return eng.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(),
                        master_db=song.master_db(), effects=song.engine_effects(),
                        automation=song.engine_automation(),
                        tracks=song.engine_tracks(drums, patches, resolve), meter=song.meter.engine(), **more)

    def render(song, name, start=0, end=16, alone=None, **more):
        """alone: (index heard, [indexes only feeding]) for one track or bus."""
        tracks = song.engine_tracks(drums, patches, resolve)
        feeding = []
        if alone is not None:
            heard, feeds = alone
            for i, t in enumerate(tracks):
                t["audible"] = i == heard
            feeding = [tracks[i]["id"] for i in feeds]
        r = eng.call("song", timeout=120, bpm=song.tempo, tempos=song.engine_tempos(), master_db=song.master_db(),
                     effects=song.engine_effects(), automation=song.engine_automation(), tracks=tracks,
                     meter=song.meter.engine())
        if not r.get("ok"):
            return r, None
        path = os.path.join(scratch, name)
        args = {"path": path, "start": start, "end": end, "tail": more.pop("tail", 0.5)}
        if feeding:
            args["process_muted"] = feeding
        args.update(more)
        return eng.call("render", timeout=300, **args), path

    def tone_song(*names):
        song = S.Song()
        song.tempo = 120
        for n in names:
            song.paste(tone_loop(n), 0, len(song.tracks), new_track=True)
        return song

    # 0. A plain tone: what the rest is measured against.
    song = tone_song("Tone")
    r, path = render(song, "plain.wav")
    L, R, rate = read_pcm(path)
    base = db_rms(L, 1.0, 3.0, rate)
    check(r.get("ok") and -30 < base < -10, f"a steady tone, rendered: {base:.1f} dB")

    # 1. Volume automation: 0 dB at bar 1 down a straight line to -20 at bar 3.
    V = {"what": "volume"}
    A.add_point(song, song.tracks[0], V, 0, 0)
    A.add_point(song, song.tracks[0], V, 8, -20)
    r, path = render(song, "ramp.wav")
    L, R, rate = read_pcm(path)
    at = [db_rms(L, t - 0.1, t + 0.1, rate) - base for t in (0.2, 2.0, 3.8, 6.0)]
    check(near(at[0], -0.4, 1.0) and near(at[1], -10, 1.5) and near(at[2], -19.6, 1.5) and near(at[3], -20, 1.0),
          f"volume automation is heard falling over time: {[round(x, 1) for x in at]} dB at 0.2, 2, 3.8 and 6 s")
    A.set_shape(song, song.tracks[0], V, 0, "jump")
    r, path = render(song, "jump.wav")
    L, R, rate = read_pcm(path)
    at = [db_rms(L, t - 0.1, t + 0.1, rate) - base for t in (3.7, 4.3)]
    check(near(at[0], 0, 1.0) and near(at[1], -20, 1.0), f"  a jump holds, then jumps at the next point: {[round(x, 1) for x in at]}")
    song.tracks[0].pop("automation")
    r, path = render(song, "unautomated.wav")
    L, R, rate = read_pcm(path)
    check(near(db_rms(L, 3.5, 3.9, rate), base, 0.5), "  automation taken away: the track is as it was set")

    # 2. A plugin's setting automated: a low-pass filter opening.
    uid, _w = sounds.add_effect(song, 0, {"kind": "builtin", "type": "lowpass", "name": "Low-pass filter"})
    send(song)
    ps = eng.call("params", track=song.tracks[0]["id"], effect=uid)
    freq = next((p for p in ps.get("params", []) if "freq" in p["name"].lower() or "cut" in p["name"].lower()), None)
    check(freq is not None, f"the filter's settings: {[p['name'] for p in ps.get('params', [])]}")
    if freq:
        Pf = {"what": "param", "effect": uid, "param": freq["id"], "name": freq["name"], "owner": "Low-pass filter"}
        A.add_point(song, song.tracks[0], Pf, 0, 0.0, "jump")
        A.add_point(song, song.tracks[0], Pf, 8, 1.0)
        r, path = render(song, "filter.wav")
        L, R, rate = read_pcm(path)
        closed, opened = db_rms(L, 0.0, 0.3, rate), db_rms(L, 5.0, 6.0, rate)
        check(opened - closed > 6 and near(opened, base, 1.5),
              f"a filter's setting automated: closed at the start, open later: {closed:.1f} then {opened:.1f} dB")
        words = eng.call("param_words", track=song.tracks[0]["id"], effect=uid, param=freq["id"], values=[0.0, 1.0])
        check(words.get("ok") and len(words.get("texts", [])) == 2 and words["texts"][0] != words["texts"][1],
              f"  the plugin says its values in its own words: {words.get('texts')}")
    song.tracks[0]["effects"] = []
    song.tracks[0].pop("automation", None)

    # 3. Mute automation, and pan automation.
    M = {"what": "mute"}
    A.add_point(song, song.tracks[0], M, 0, 0)
    A.add_point(song, song.tracks[0], M, 4, 1)
    A.add_point(song, song.tracks[0], M, 8, 0)
    r, path = render(song, "mute.wav")
    L, R, rate = read_pcm(path)
    at = [db_rms(L, a, b, rate) for a, b in ((1.0, 1.8), (2.3, 3.7), (4.3, 5.0))]
    check(near(at[0], base, 0.5) and at[1] < base - 60 and near(at[2], base, 0.5),
          f"mute automated: heard, silent from bar 2, heard from bar 3: {[round(x, 1) for x in at]}")
    song.tracks[0].pop("automation")
    P = {"what": "pan"}
    A.add_point(song, song.tracks[0], P, 0, -100)
    A.add_point(song, song.tracks[0], P, 2, -100)
    A.add_point(song, song.tracks[0], P, 8, 100)
    r, path = render(song, "pan.wav")
    L, R, rate = read_pcm(path)
    first, last = db_rms(L, 0.1, 0.3, rate) - db_rms(R, 0.1, 0.3, rate), db_rms(L, 4.5, 5.0, rate) - db_rms(R, 4.5, 5.0, rate)
    check(first > 30 and last < -30, f"pan automated: left at the start, right at the end ({first:.0f}, {last:.0f} dB left over right)")
    song.tracks[0].pop("automation")
    send(song)

    # 4. The whole song's volume automated.
    A.add_point(song, None, V, 0, 0)
    A.add_point(song, None, V, 8, -12)
    r, path = render(song, "song-volume.wav")
    L, R, rate = read_pcm(path)
    check(near(db_rms(L, 5.0, 6.0, rate) - base, -12, 1.0), "the whole song's volume automated: 12 decibels down by bar 3")
    song.automation = []

    # 5. A send to a bus: heard on the bus, and not when there is none.
    _i, _w = mixing.new_bus(song)
    bus = song.tracks[1]
    mixing.add_send(song, 0, bus["id"], db=-6)
    r, path = render(song, "bus-stem.wav", alone=(1, [0]))
    L, R, rate = read_pcm(path)
    check(r.get("ok") and near(db_rms(L, 1.0, 3.0, rate) - base, -6, 0.6),
          f"a send at minus 6: heard on the bus, 6 decibels down: {db_rms(L, 1.0, 3.0, rate) - base:.1f}")
    r, path = render(song, "mix-with-send.wav")
    L, R, rate = read_pcm(path)
    check(near(db_rms(L, 1.0, 3.0, rate) - base, 20 * math.log10(1 + 10 ** (-6 / 20)), 0.6),
          f"  in the whole song, the track and its send together: {db_rms(L, 1.0, 3.0, rate) - base:.1f} dB")
    song.tracks[0]["volume"] = -10
    r, path = render(song, "post.wav", alone=(1, [0]))
    L, R, rate = read_pcm(path)
    post = db_rms(L, 1.0, 3.0, rate) - base
    mixing.set_send(song, 0, 0, pre=True)
    r, path = render(song, "pre.wav", alone=(1, [0]))
    L, R, rate = read_pcm(path)
    pre = db_rms(L, 1.0, 3.0, rate) - base
    check(near(post, -16, 0.8) and near(pre, -6, 0.8),
          f"  after the volume the send follows it ({post:.1f}), before the volume it does not ({pre:.1f})")
    song.tracks[0]["volume"] = 0
    Sd = {"what": "send", "to": bus["id"]}
    A.add_point(song, song.tracks[0], Sd, 0, -40)
    A.add_point(song, song.tracks[0], Sd, 8, 0)
    r, path = render(song, "send-auto.wav", alone=(1, [0]))
    L, R, rate = read_pcm(path)
    check(db_rms(L, 4.5, 5.0, rate) - db_rms(L, 0.1, 0.3, rate) > 25, "  a send's level automated: the bus grows louder")
    song.tracks[0].pop("automation")
    mixing.remove_send(song, 0, 0)
    r, path = render(song, "no-send.wav", alone=(1, [0]))
    L, R, rate = read_pcm(path)
    check(db_rms(L, 1.0, 3.0, rate) < -80, f"  with no send, nothing on the bus: {db_rms(L, 1.0, 3.0, rate):.1f} dB")
    # With a reverb on the bus, the reverb rings on after the tone.
    mixing.add_send(song, 0, bus["id"], db=0)
    sounds.add_effect(song, 1, {"kind": "builtin", "type": "reverb", "name": "Reverb"})
    r, path = render(song, "reverb-bus.wav", alone=(1, [0]), end=20, tail=2)
    L, R, rate = read_pcm(path)
    check(db_rms(L, 8.1, 8.6, rate) > -70, f"  a reverb on the bus rings on after the tone: {db_rms(L, 8.1, 8.6, rate):.1f} dB")
    song.tracks[1]["effects"] = []
    mixing.remove_send(song, 0, 0)

    # 6. A track's output into a bus: the bus's volume and mute.
    mixing.set_output(song, 0, bus["id"])
    song.tracks[1]["volume"] = -10
    r, path = render(song, "into-bus.wav")
    L, R, rate = read_pcm(path)
    check(near(db_rms(L, 1.0, 3.0, rate) - base, -10, 0.6),
          f"a track into a bus is heard through it, once: {db_rms(L, 1.0, 3.0, rate) - base:.1f} dB")
    song.tracks[1]["mute"] = True
    r, path = render(song, "bus-muted.wav")
    ok_muted = (not r.get("ok")) or db_rms(read_pcm(path)[0], 1.0, 3.0, RATE) < -80
    check(ok_muted, f"  the bus muted: nothing is heard ({r.get('error', 'silent')})")
    song.tracks[1]["mute"] = False
    mixing.set_output(song, 0, None)
    song.tracks[1]["volume"] = 0
    r, path = render(song, "back-out.wav")
    L, R, rate = read_pcm(path)
    check(near(db_rms(L, 1.0, 3.0, rate), base, 0.5), "  back to the whole song: as before")
    song.delete_track(1)

    # 7. A sidechain: the tone is turned down while the pulse plays.
    song.paste(tone_loop("Pulse"), 0, 1, new_track=True)
    uid, _w = sounds.add_effect(song, 0, {"kind": "builtin", "type": "compressor", "name": "Compressor"})
    send(song)
    ps = eng.call("params", track=song.tracks[0]["id"], effect=uid)
    names = {p["name"].lower(): p for p in ps.get("params", [])}
    thr = next((p for n, p in names.items() if "thresh" in n), None)
    rat = next((p for n, p in names.items() if "ratio" in n), None)
    if thr and rat:
        eng.call("param", track=song.tracks[0]["id"], effect=uid, n=thr["n"], value=0.0)
        eng.call("param", track=song.tracks[0]["id"], effect=uid, n=rat["n"], value=0.0)     # (infinity to 1)
    st = eng.call("plugin_state", track=song.tracks[0]["id"], effect=uid)
    if st.get("state"):
        sounds.keep_state(song, ("effect", 0, uid), st["state"])
    r, path = render(song, "no-sidechain.wav", alone=(0, [1]))
    L, R, rate = read_pcm(path)
    plain_on, plain_off = db_rms(L, 0.1, 0.4, rate), db_rms(L, 0.6, 0.9, rate)
    mixing.set_sidechain(song, 0, uid, song.tracks[1]["id"])
    r, path = render(song, "sidechain.wav", alone=(0, [1]))
    L, R, rate = read_pcm(path)
    on, off = db_rms(L, 2.1, 2.4, rate), db_rms(L, 2.6, 2.9, rate)
    check(r.get("ok") and abs(plain_on - plain_off) < 1.0 and off - on > 6,
          f"a sidechain: the compressor ducks the tone while the pulse plays ({on:.1f} dB) and not between ({off:.1f}); "
          f"without it the tone is steady ({plain_on:.1f}, {plain_off:.1f})")
    song.tracks[0]["effects"] = []

    # 8. Every kind of sound file, read back.
    song = tone_song("Tone")
    seconds = 4.0 + 0.5      # 8 beats at 120, and the tail
    for o, kind in ((E.tidy({}), "wav"), (E.tidy({"bits": 24, "rate": 48000, "dither": True}), "wav"),
                    (E.tidy({"bits": 32, "rate": 96000}), "wav"), (E.tidy({"format": "flac"}), "flac"),
                    (E.tidy({"format": "flac", "bits": 24, "rate": 96000}), "flac"),
                    (E.tidy({"format": "ogg", "quality": "medium", "rate": 48000}), "ogg")):
        name = f"export-{kind}-{o['bits']}-{o['rate']}{E.extension(o)}"
        args = E.engine_render(o, os.path.join(scratch, name))
        args.pop("path")
        args["tail"] = 0.5
        r, path = render(song, name, end=8, **args)
        if kind == "wav":
            info = float_wav_info(path) or {}
            ok = (info.get("rate") == o["rate"] and info.get("bits") == o["bits"]
                  and info.get("format") == (3 if o["bits"] == 32 else 1) and near(info.get("seconds"), seconds, 0.05))
        elif kind == "flac":
            info = flac_info(path) or {}
            ok = info.get("rate") == o["rate"] and info.get("bits") == o["bits"] and near(info.get("seconds"), seconds, 0.05)
        else:
            info = probe(path) or {}
            if not info:
                with open(path, "rb") as f:
                    head = f.read(64)
                info = {"head": head[:4], "rate": struct.unpack("<I", head[40:44])[0] if len(head) >= 44 else 0}
                ok = head[:4] == b"OggS" and b"vorbis" in head and info["rate"] == o["rate"]
            else:
                ok = info.get("codec") == "vorbis" and info.get("rate") == o["rate"] and near(info.get("seconds"), seconds, 0.1)
        check(r.get("ok") and ok, f"exported {E.words(o)}: read back {info}")
    # Dither changes the lowest bits, nothing else.
    r1, p1 = render(song, "nodither.wav", end=8)
    r2, p2 = render(song, "dither.wav", end=8, dither=True, bits=16)
    a, b = read_pcm(p1)[0], read_pcm(p2)[0]
    diff = max(abs(x - y) for x, y in zip(a, b))
    check(0 < diff <= 3 / 32768, f"  dither changes the lowest bits only: at most {round(diff * 32768)} steps")
    # MP3 and Opus through ffmpeg.
    have_ffmpeg = shutil.which("ffmpeg") is not None
    for o in (E.tidy({"format": "mp3", "quality": "medium"}), E.tidy({"format": "opus"})):
        if not have_ffmpeg:
            print(f"skip {E.words(o)}: no ffmpeg here")
            continue
        wav = os.path.join(scratch, f"for-{o['format']}.wav")
        args = E.engine_render(o, wav)
        args.pop("path")
        args["tail"] = 0.5
        r, _p = render(song, f"for-{o['format']}.wav", end=8, **args)
        dest = os.path.join(scratch, "export" + E.extension(o))
        done = subprocess.run(E.ffmpeg_args(o, wav, dest, "Tone"), capture_output=True, text=True)
        info = probe(dest) or {}
        check(r.get("ok") and done.returncode == 0 and info.get("codec") == ("mp3" if o["format"] == "mp3" else "opus")
              and near(info.get("seconds"), seconds, 0.15), f"exported {E.words(o)} through ffmpeg: {info} {done.stderr[:200]}")
    # 9. A loudness target.
    for target in (-14, -23):
        r, path = render(song, f"loud{target}.wav", end=8, loudness=target, bits=24)
        lufs = r.get("lufs")
        check(r.get("ok") and near(lufs, target, 0.5), f"brought to minus {abs(target)} LUFS: it is {lufs}")
    r, path = render(song, "plain-lufs.wav", end=8, measure=True)
    check(r.get("ok") and r.get("lufs") is not None and not near(r.get("lufs"), -14, 2),
          f"  without a target it stays as it is: {r.get('lufs')}")
    # 11. A knob tied to a setting tells each move while automation is
    # recorded, and only where it stopped otherwise.
    song = tone_song("Tone")
    uid, _w = sounds.add_effect(song, 0, {"kind": "builtin", "type": "lowpass", "name": "Low-pass filter"})
    send(song)
    eng.call("midi_test", connect="Made-up knobs")
    binding = {"id": "knob", "kind": "cc", "channel": 1, "number": 74, "track": song.tracks[0]["id"],
               "effect": uid, "param": "frequency"}
    eng.call("controls", bindings=[binding], moves=True)
    events.clear()
    for v in (10, 40, 70, 100):
        eng.call("midi_test", message=[0xB0, 74, v])
        time.sleep(0.08)
    time.sleep(0.6)
    moves = [e for e in events if e.get("event") == "control_move"]
    check(len(moves) >= 3 and moves[0].get("param") == "frequency" and moves[0].get("effect") == uid
          and moves[-1]["value"] > moves[0]["value"],
          f"recording automation: a knob's every move is told, with its setting and value ({len(moves)} moves)")
    eng.call("controls", bindings=[binding], moves=False)
    events.clear()
    for v in (20, 50):
        eng.call("midi_test", message=[0xB0, 74, v])
        time.sleep(0.08)
    time.sleep(0.8)
    check(not [e for e in events if e.get("event") == "control_move"]
          and [e for e in events if e.get("event") == "control"],
          "  not recording: only where it stopped is told, as before")

    # 10. A bus stem and a track stem of one song.
    song = tone_song("Tone", "Pulse")
    _i, _w = mixing.new_bus(song, "Group")
    mixing.set_output(song, 1, song.tracks[2]["id"])
    r, path = render(song, "stem-track.wav", alone=(0, []))
    L, _R, rate = read_pcm(path)
    check(near(db_rms(L, 1.0, 3.0, rate), base, 0.5), "a track's stem is the track alone")
    eng.close(timeout=10)
    log.close()


def main():
    args = sys.argv[1:]
    if args[:1] == ["--engine"] and len(args) == 3:
        model(os.path.join(args[1], "share", "sona-studio"))
        engine(args[1], args[2])
    elif len(args) == 1:
        model(os.path.join(args[0], "sona-studio"))
    else:
        print(__doc__)
        return 2
    print(f"\n{len(failures)} failed" if failures else "\nall passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
