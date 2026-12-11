#!/usr/bin/env python3
"""checks/studio-instruments-test.py: Sona Studio's packs of more
instruments and the sound sets of Real instruments
(sona-studio/instrument-packs.nix, sonastudio/instrumentpacks.py), and the
collections of sampled instruments to download (sonastudio/samples.py).

    python3 checks/studio-instruments-test.py --model SONA
    python3 checks/studio-instruments-test.py --engine SONA STUDIO SURGE GMSYNTH ID=PACK=CLOSURE...
    python3 checks/studio-instruments-test.py --samples SONA STUDIO SFIZZ SAMPLES COLLECTION...

--model (the programs check): no engine and no window. The packs named
the same in instrument-packs.nix, sona.nix, flake.nix, Sona Manager
(SONA_PROGRAMS, popular.json) and instrumentpacks.py, and Popular
Software's words made from instrumentpacks.py; whether a pack is
installed; the command that installs one; the sound sets of Real
instruments (the choice kept, a set that is not here, the Sounds window's
Real instruments from the set chosen, a song that uses a set this computer
does not have); the plain names and kinds of the packs' sounds; what is
said after installing. And every collection of sampled instruments: a
licence that lets the recordings be used in music that is shared or sold
(CC0 or CC BY), the page where it was read, a check for every file, the
size said the size of its files, and every instrument named in its list.

--engine (the "studio-instruments" check): each pack as it is built, with
Sona Studio's real engine and no display or sound card. Its closure is
about the size Sona Studio says; its instruments are found and none fails;
EVERY instrument of every pack, as it comes and with the first sound of
each kind it has, plays a held C4 that is not silent and not a number
that is not a number, without the engine stopping; they differ from each
other (the partials of the note, as checks/studio-test.py measures them);
their settings are a list with names. Each sound set plays the Real
instruments, each its own, and not the same as GeneralUser GS. Last,
installing a sound set is played out.

--samples (by hand: it needs the collections downloaded first, gigabytes
from their makers, so it is not part of a flake check): every instrument
of the collections named, as Sona Studio got them into the folder
SAMPLES, played through sfizz in the real engine on a note inside its
range; none silent, and no two the same.
"""

import json
import math
import os
import re
import shutil
import stat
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


def finish():
    if failures:
        print(f"\n{len(failures)} failed:")
        for f in failures:
            print("  " + f)
        sys.exit(1)
    print("\nall passed")


def write_exe(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


# ----- the catalogue -----

def model_tests(sona):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    from sonastudio import instrumentpacks as ip, sounds, samples, song as song_mod

    ids = [p["id"] for p in ip.PACKS]
    nix = open(os.path.join(sona, "sona-studio", "instrument-packs.nix")).read()
    in_nix = re.findall(r'^  ([\w-]+) = pack \{\n    id = "([\w-]+)";', nix, re.M)
    check(sorted(a for a, _b in in_nix) == sorted(ids) and all(a == b for a, b in in_nix),
          f"the packs of instrument-packs.nix are instrumentpacks.py's: {[a for a, _b in in_nix]}")
    titles = dict(re.findall(r'id = "([\w-]+)";\n    title = "([^"]+)";', nix))
    check(all(titles.get(p["id"]) == p["title"] for p in ip.PACKS), f"  with the same titles: {titles}")
    overlay = open(os.path.join(sona, "sona.nix")).read()
    m = re.search(r'instrument-packs\.nix \{ \}; in\n\s+lib\.genAttrs\' \[ ([^\]]+) \]', overlay)
    check(m is not None and m.group(1).replace('"', "").split() == ids,
          f"sona.nix names each pack sona-studio-instruments-ID: {m.group(1) if m else None}")
    flake = open(os.path.join(sona, "flake.nix")).read()
    check(all(f"{ip.package(p)} = pkgs.{ip.package(p)};" in flake for p in ip.PACKS),
          "the flake has each pack as a package of its own")
    manager = open(os.path.join(sona, "sona-tools", "sona")).read()
    m = re.search(r'sona-studio-instruments-\{pack\}": "sona-studio" for pack in\s+\(([^)]*)\)', manager)
    check(m is not None and m.group(1).replace('"', "").replace(",", " ").split() == ids,
          "Sona Manager knows them as Sona's own programs (SONA_PROGRAMS), so sona add takes them")
    popular = json.load(open(os.path.join(sona, "sona-tools", "popular.json")))
    rows = {row[1]: row for row in popular}
    for p in ip.PACKS:
        row = rows.get(ip.package(p))
        check(row is not None and row[0] == "Making audio and video" and row[2] == p["title"]
              and row[3] == ip.popular_words(p) and f"about {p['size_mb']} MB" in row[3],
              f"Popular Software, Making audio and video: {p['title']}, {ip.size_words(p)}")
    check(len(set(ids)) == len(ids) and all(p["licence"] and p["about"] and 5 <= p["size_mb"] < 1000
                                            and p["instruments"] >= 1 for p in ip.PACKS),
          f"{len(ids)} packs, each with a licence, words, a size and how many instruments")
    check([s["pack"] for s in ip.GM_SETS if s["pack"]] == [p["id"] for p in ip.PACKS if p.get("gm")]
          and all(ip.GM_BY_ID[p["gm"]]["pack"] == p["id"] for p in ip.PACKS if p.get("gm"))
          and all(s["key"].startswith(sounds.GM_SETS_PREFIX) for s in ip.GM_SETS if s["pack"]),
          "each sound set has its pack, and each sound-set pack its set")
    for s in ip.GM_SETS:
        if s["pack"]:
            uri = s["key"][len("LV2:"):]
            check(f"urn:sona-studio:gmsynth:{s['id']}" == uri and f'id = "{s["id"]}"; name = "{s["name"]}";' in nix,
                  f"  {s['name']}: the plugin instrument-packs.nix makes is {uri}")

    scratch = tempfile.mkdtemp(prefix="instruments-model-")
    home = os.path.join(scratch, "home")
    extra = os.path.join(scratch, "extra")
    env = {"HOME": home, "USER": "nobody-here", "SONA_STUDIO_PLUGIN_PATH": extra, "PATH": ""}
    check(ip.installed(env) == {}, "nothing installed in a made-up home")
    os.makedirs(os.path.dirname(ip.marker(extra, "helm")))
    with open(ip.marker(extra, "helm"), "w") as f:
        json.dump({"id": "helm", "instruments": 1}, f)
    have = ip.installed(env)
    check(list(have) == ["helm"] and have["helm"]["instruments"] == 1, f"a pack in SONA_STUDIO_PLUGIN_PATH: {have}")
    lines = ip.rows(have)
    n = len(ids)
    check(lines[0][1].startswith(f"{ip.PACKS[0]['title']}, not installed, {ip.size_words(ip.PACKS[0])}.")
          and lines[ids.index("helm")][1].startswith("Studio instruments: Helm, installed.")
          and lines[-1][1].endswith(f"{n} of {n}"), f"the lines of the window: {lines[0][1][:80]!r}")

    bin_dir = os.path.join(scratch, "bin")
    os.makedirs(bin_dir)
    write_exe(os.path.join(bin_dir, "sona"), "#!/bin/sh\nexit 0\n")
    real = os.path.realpath(os.path.join(bin_dir, "sona"))
    helm = ip.BY_ID["helm"]
    same(ip.install_command(helm, environ={"PATH": bin_dir, "HOME": home}, sudo_ok=True),
         ["sudo", "-n", real, "--percent-lines", "add", "sona-studio-instruments-helm"],
         "installing one: sudo -n sona --percent-lines add sona-studio-instruments-helm")
    same(ip.install_command(helm, "remove", environ={"PATH": bin_dir, "HOME": home}, sudo_ok=False),
         ["pkexec", real, "--password-accepted", "--percent-lines", "remove", "sona-studio-instruments-helm"],
         "  removing one, with the password window")

    # The sound sets.
    os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
    gm = {"key": sounds.GM_SYNTH, "name": "General MIDI Synth", "format": "LV2"}
    fluid = {"key": ip.GM_BY_ID["fluidr3"]["key"], "name": "General MIDI Synth, FluidR3", "format": "LV2"}
    surge = {"key": "VST3:surge", "name": sounds.SURGE, "format": "VST3"}
    same(ip.chosen_set([gm, fluid])["id"], "generaluser", "a new person's sound set is GeneralUser GS")
    words = ip.choose_set("fluidr3")
    check(words.startswith("Real instruments now come from FluidR3.") and ip.chosen_set([gm, fluid])["id"] == "fluidr3"
          and json.load(open(os.path.join(scratch, "config", "sona-studio", "instruments.json"))) == {"gm_set": "fluidr3"},
          f"choosing FluidR3 is kept: {words}")
    same(ip.chosen_set([gm])["id"], "generaluser", "  but while FluidR3 is not here, GeneralUser GS is offered")
    kinds = sounds.kinds("electric-piano", [gm, fluid, surge], "/nonexistent", sampled=[])
    piano = next(k for k in kinds if k["label"] == "Real instruments: Piano")
    first = piano["sounds"][0]["instrument"]
    same((first["plugin"], first["plugin_name"], first["midi_program"]),
         (fluid["key"], "General MIDI Synth, FluidR3", 0), "the Sounds window's Real instruments come from FluidR3")
    check(not any(k["label"].startswith("General MIDI Synth, FluidR3") for k in kinds),
          "  and FluidR3 has no kind of its own (it is the Real instruments)")
    lines = dict((s["id"], w) for s, w in ip.set_lines([gm, fluid]))
    check(lines["generaluser"].startswith("GeneralUser GS, here.") and lines["fluidr3"].startswith("FluidR3, chosen.")
          and lines["musescore"].startswith("MuseScore General, not installed: Enter opens Get more instruments (about"),
          f"the choice of sound set says which are here: {list(lines.values())}")
    ip.choose_set("generaluser")
    same(sounds.kinds("electric-piano", [gm, fluid, surge], "/nonexistent", sampled=[])[1]["sounds"][0]["instrument"]["plugin"],
         sounds.GM_SYNTH, "  GeneralUser GS chosen again: its own plugin")

    # A song with a track from FluidR3, on a computer with and without it.
    song = song_mod.Song()
    song.new_track("electric-piano")
    sounds.set_instrument(song, 0, ip.gm_instrument(56, ip.GM_BY_ID["fluidr3"]))
    env_none = {"HOME": home, "USER": "nobody-here", "SONA_STUDIO_PLUGIN_PATH": "", "PATH": ""}
    same(ip.engine_plugin(fluid["key"], env_none), sounds.GM_SYNTH, "a set that is not here plays GeneralUser GS")
    words = ip.missing_sets_words(song, env_none)
    check(words and words.startswith("This song's Real instruments use the sound set FluidR3, which is not on this "
                                     "computer, so they play GeneralUser GS."), f"  and opening the song says so: {words}")
    with_fluid = os.path.join(scratch, "with-fluid")
    os.makedirs(os.path.dirname(ip.marker(with_fluid, "gm-fluidr3")))
    open(ip.marker(with_fluid, "gm-fluidr3"), "w").write("{}")
    env_fluid = dict(env_none, SONA_STUDIO_PLUGIN_PATH=with_fluid)
    check(ip.engine_plugin(fluid["key"], env_fluid) == fluid["key"] and ip.missing_sets_words(song, env_fluid) is None,
          "  with the set here, it plays from it, and nothing is said")
    saved = os.path.join(scratch, "fluid.sona-song")
    song.save(saved)
    back = song_mod.Song.load(saved)
    same(back.tracks[0]["instrument"]["plugin"], fluid["key"], "a saved song keeps the track's sound set")
    old = dict(os.environ)
    os.environ.update(env_none)
    try:
        sound = sounds.engine_sound(back.tracks[0]["instrument"], "electric-piano", "/d", "/s")
    finally:
        os.environ.clear()
        os.environ.update(old)
    same((sound["plugin"], sound["midi_program"]), (sounds.GM_SYNTH, 56), "  and plays its trumpet from GeneralUser GS here")

    # The names of the packs' sounds.
    same(ip.plain_program("Noize Mak3r", "LD Dirty Snow AS"), ("Dirty Snow", "lead"), "TAL-NoiseMaker: LD is a lead")
    same(ip.plain_program("Noize Mak3r", "BS 7th Sense TAL"), ("7th Sense", "bass"), "  BS a bass")
    same(ip.plain_program("Noize Mak3r", "ARP Gated chord s/pb/l"), ("Gated chord s/pb/l", "arpeggio"), "  ARP an arpeggio")
    same(ip.plain_program("String machine", "004-Plain 8' 1"), ("Plain 8' 1", "strings"), "String Machine: strings")
    same(ip.plain_program("String machine", "019-Snare-ish (3-4 keys-at-once)"), ("Snare-ish (3-4 keys-at-once)", "drums"),
         "  a word in the name gives the kind")
    same(ip.plain_program("Dexed", "BRASS 1"), None, "another plugin's names are left as they are")
    kind = {"label": "Noize Mak3r", "plugin": {"key": "LV2:tal", "name": "Noize Mak3r"},
            "sounds": [{"label": "Noize Mak3r, as it comes", "instrument": {"kind": "plugin"}}]}
    sounds.with_programs(kind, [{"n": 0, "name": "FX Bubbles TAL"}, {"n": 1, "name": "LD Saw TAL"},
                                {"n": 2, "name": "BS Deep TAL"}, {"n": 3, "name": "PD Warm TAL"}])
    same([s["label"] for s in kind["sounds"]], ["Noize Mak3r, as it comes", "Deep, bass", "Saw, lead", "Warm, pad",
                                                "Bubbles, effect"],
         "TAL-NoiseMaker's sounds by kind: basses, leads, pads... effects last")
    same(kind["sounds"][1]["instrument"]["program_name"], "BS Deep TAL", "  each still loads by its own name")

    # What is said after installing.
    new = [{"key": "LV2:o", "name": "Obxd", "format": "LV2"}, {"key": "LV2:t", "name": "Noize Mak3r", "format": "LV2"}]
    same(ip.found_words(ip.BY_ID["obxd-tal"], ip.new_instruments({"LV2:x"}, new + [{"key": "LV2:x", "name": "X"}])),
         "Studio instruments: OB-Xd and TAL-NoiseMaker is installed. 2 new instruments in the Sounds window: "
         "OB-Xd, TAL-NoiseMaker.", "what is said after installing a pack, with the plugins' plain names")
    check(ip.found_words(ip.BY_ID["gm-musescore"], new[:1]).startswith(
        "Studio instruments: MuseScore General sound set is installed. To hear Real instruments from it, choose it"),
        "  and after a sound set")
    check(ip.found_words(ip.BY_ID["helm"], []).startswith("Studio instruments: Helm is installed, but Sona Studio "
                                                          "found no new instruments"), "  and when none came")
    shutil.rmtree(scratch)
    collections_tests(sona, samples)


def collections_tests(sona, samples):
    """Every collection of sampled instruments, as it is described."""
    folder = os.path.join(sona, "sona-studio", "sonastudio")
    ids = [p["id"] for c in samples.COLLECTIONS for p in c["packs"]]
    check(len(ids) == len(set(ids)) and len({c["id"] for c in samples.COLLECTIONS}) == len(samples.COLLECTIONS),
          f"{len(samples.COLLECTIONS)} collections, {len(ids)} packs, each named once")
    for c in samples.COLLECTIONS:
        for p in c["packs"]:
            what = f"{c['name']}: {p['name']}"
            check(p["license"] in ("CC0", "CC BY 3.0", "CC BY 4.0") and p["license"] in samples.LICENSE_URLS
                  and p["page"].startswith("https://") and p["by"] and p["family"] in samples.FAMILIES,
                  f"{what}: {p['license']}, read at {p['page']}")
            check(p["url"].startswith("https://"), "  from https")
            if p.get("manifest"):
                lines = [ln.rstrip("\n").split(" ", 2) for ln in open(os.path.join(folder, p["manifest"]), encoding="utf-8")]
                total = sum(int(a) for a, _b, _c in lines)
                stems = {os.path.basename(c3)[:-4] for _a, _b, c3 in lines if c3.lower().endswith(".sfz")}
                named = set(p.get("files") or {})
                check(total == p["size"] and all(re.fullmatch(r"[0-9a-f]{40}", b) for _a, b, _c in lines)
                      and all(not c3.startswith("/") and ".." not in c3.split("/") for _a, _b, c3 in lines),
                      f"  {len(lines)} files, each with git's check, {samples.size_words(total)} as said")
                check(named <= stems and named, f"  its {len(named)} instruments are in its files"
                      + (f" (missing: {sorted(named - stems)[:3]})" if named - stems else ""))
                check(re.search(r"/[0-9a-f]{40}$", p["url"]) is not None, "  at one commit of its repository")
            else:
                check(re.fullmatch(r"[0-9a-f]{64}", p.get("sha256", "")) is not None and p["size"] > 0,
                      f"  one archive with its SHA-256 check, {samples.size_words(p['size'])}")


# ----- with the engine -----

def read_signed(path):
    with wave.open(path, "rb") as w:
        rate, ch = w.getframerate(), w.getnchannels()
        data = w.readframes(w.getnframes())
    a = struct.unpack(f"<{len(data) // 2}h", data)
    mono = [(a[i] + a[i + 1]) / 65536 for i in range(0, len(a) - 1, 2)] if ch == 2 else [v / 32768 for v in a]
    return {"x": mono, "rate": rate}


def harmonics(x, rate, start, seconds, f0=261.63, count=10):
    """The level of each of the first partials of a note, in decibels under
    the strongest (as checks/studio-test.py measures them)."""
    a = int(start * rate)
    seg = x[a:a + int(seconds * rate)]
    out = []
    for k in range(1, count + 1):
        c = 2 * math.cos(2 * math.pi * f0 * k / rate)
        s1 = s2 = 0.0
        for v in seg:
            s1, s2 = v + c * s1 - s2, s1
        out.append(s1 * s1 + s2 * s2 - c * s1 * s2)
    top = max(max(out), 1e-30)
    return [max(10 * math.log10(max(p, 1e-30) / top), -60.0) for p in out]


def timbre_apart(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)) / len(a))


def level_db(x):
    return 20 * math.log10(max(1e-9, math.sqrt(sum(v * v for v in x) / max(1, len(x)))))


def engine_tests(sona, studio, surge, gmsynth, packs):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio.engine import Engine
    from sonastudio import instrumentpacks as ip, parts, sounds, song as song_mod
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="instruments-engine-")
    by_id = {}
    for spec in packs:
        pid, path, closure = spec.split("=", 2)
        by_id[pid] = (path, closure)
    check(sorted(by_id) == sorted(p["id"] for p in ip.PACKS), f"every pack is here: {sorted(by_id)}")

    def env_for(home, plugin_path):
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "TMPDIR": home,
                "XDG_RUNTIME_DIR": home, "XDG_CONFIG_HOME": os.path.join(home, "config"),
                "XDG_DATA_HOME": os.path.join(home, "data"), "USER": "nobody-here",
                "SONA_STUDIO_PLUGIN_PATH": plugin_path, "SONA_STUDIO_AUDIO": "null"}

    def start(env, log):
        e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=open(log, "a"))
        e.ready.wait(60)
        return e

    note = [{"pitch": 60, "beat": 0.0, "length": 3.0, "velocity": 100}]

    def played(engine, home, inst, name):
        """A held C4 through an instrument, rendered: (why not, sound)."""
        song = song_mod.Song()
        song.tempo = 120
        song.new_track("electric-piano")
        sounds.set_instrument(song, 0, dict(inst, gain_db=0.0))
        parts.from_recording(song, 0, 0, note)
        r = engine.call("song", timeout=240, bpm=120, master_db=song.master_db(), effects=[],
                        tracks=song.engine_tracks(drums, patches))
        out = os.path.join(home, "note.wav")
        if os.path.exists(out):
            os.remove(out)
        r2 = engine.call("render", timeout=300, path=out, start=0, end=4, tail=0.2)
        if engine.gone:
            return "the engine stopped", None
        if not r.get("ok") or r.get("problems"):
            return f"song: {r.get('error') or r.get('problems')}", None
        if not (r2.get("ok") and os.path.exists(out)):
            return f"render: {r2.get('error')}", None
        w = read_signed(out)
        if any(v != v for v in w["x"]):
            return "not a number in the sound", None
        if level_db(w["x"]) < -60:
            return f"silent ({level_db(w['x']):.0f} dB)", None
        return None, w

    heard = {}          # name: partials of its C4
    total_played = 0
    for pack in [p for p in ip.PACKS if not p.get("gm")]:
        pid = pack["id"]
        path, closure = by_id[pid]
        with open(os.path.join(closure, "total-nar-size")) as f:
            mb = int(f.read()) / 1e6
        check(abs(mb - pack["size_mb"]) <= max(8, 0.1 * mb),
              f"{pack['title']}: {mb:.0f} MB with all it needs; said: {ip.size_words(pack)}")
        with open(ip.marker(path, pid)) as f:
            said = json.load(f)
        check(said.get("id") == pid and said.get("title") == pack["title"] and said.get("instruments") == pack["instruments"],
              f"  its file says it is installed: {said}")
        home = os.path.join(scratch, pid)
        os.makedirs(home)
        env = env_for(home, path)
        check(ip.installed(env).keys() == {pid}, "  instrumentpacks finds it there")
        log = os.path.join(home, "engine.log")
        engine = start(env, log)
        found = engine.call("scan", timeout=900)
        insts = sounds.usable(found.get("instruments", []))
        check(found.get("ok") and len(insts) == pack["instruments"] and not found.get("failed"),
              f"  the engine finds its {len(insts)} instruments ({', '.join(p['name'] for p in insts)}), none failed "
              f"{found.get('failed') or ''}")
        bad = []
        started = time.monotonic()
        for p in insts:
            inst = {"kind": "plugin", "plugin": p["key"], "name": p["name"], "plugin_name": p["name"]}
            tries = [(f"{p['name']}, as it comes", inst)]
            progs = engine.call("programs", timeout=120, sound={"kind": "plugin", "plugin": p["key"],
                                                                 "name": p["name"]}).get("programs", [])
            kind = {"label": p["name"], "plugin": p, "sounds": [{"label": "as it comes", "instrument": inst}]}
            sounds.with_programs(kind, progs)
            patches = os.path.join(path, "share", "helm", "patches")
            if p["key"] == ip.HELM:
                # Helm's own sounds, handed to it as its state.
                os.environ["SONA_STUDIO_HELM_PATCHES"] = patches
                helm = ip.helm_sounds(p, p["name"], patches)
                kinds_of = sorted({s["instrument"]["group"] for s in helm})
                check(len(helm) == 274 and set(kinds_of) <= set(ip.KIND_ORDER) and helm[0]["label"].endswith(", bass"),
                      f"  Helm's {len(helm)} sounds, by kind ({', '.join(kinds_of)}): {helm[0]['label']!r}")
                kind["sounds"] += helm
                progs = helm
            seen = set()
            for s in kind["sounds"][1:]:
                g = s["instrument"].get("group", "")
                if g not in seen:       # the first sound of each kind
                    seen.add(g)
                    tries.append((f"{p['name']}: {s['label']}", s["instrument"]))
            if progs:
                print(f"     {p['name']}: {len(progs)} sounds, kinds {sorted(seen)}")
            for name, i in tries:
                why, w = played(engine, home, i, name)
                total_played += 1
                if why:
                    bad.append(f"{name} ({why})")
                    if engine.gone:
                        engine = start(env, log)
                        engine.call("scan", timeout=900)
                    continue
                if progs and i is inst:
                    continue    # (as it comes, a plugin plays its first sound, which is compared)
                heard[name] = harmonics(w["x"], w["rate"], 0.3, 1.0)
            # Its settings, as the Settings window reads them.
            song = song_mod.Song()
            song.new_track("electric-piano")
            sounds.set_instrument(song, 0, dict(inst, gain_db=0.0))
            engine.call("song", timeout=240, bpm=120, master_db=0, effects=[], tracks=song.engine_tracks(drums, patches))
            params = engine.call("params", track=song.tracks[0]["id"]).get("params", [])
            named = [q for q in params if q.get("name") and q.get("text") is not None]
            check(len(named) >= 5 and len(named) == len(params),
                  f"  {p['name']}: {len(params)} settings, each with a name: {[(q['name'], q['text']) for q in named[:4]]}")
        check(not bad, f"  every instrument and the first sound of each of its kinds plays a note "
                       f"({time.monotonic() - started:.0f} s) {bad}")
        engine.proc.terminate()
        engine.proc.wait(10)
    names = sorted(heard)
    nearest = min(((timbre_apart(heard[a], heard[b]), a, b) for i, a in enumerate(names) for b in names[i + 1:]),
                  default=(0.0, "", ""))
    print(f"     ({total_played} sounds played; {len(names)} compared)")
    check(len(names) >= 10 and nearest[0] > MIN_APART,
          f"they differ from each other: the closest two, {nearest[1]} and {nearest[2]}, differ by "
          f"{nearest[0]:.1f} dB in the partials of one note (more than {MIN_APART})")

    # The sound sets.
    chosen = {"piano": 0, "organ": 19, "violin": 40, "trumpet": 56, "flute": 73}
    sets = {}
    home = os.path.join(scratch, "sets")
    os.makedirs(home)
    all_sets = ":".join([gmsynth] + [by_id[p["id"]][0] for p in ip.PACKS if p.get("gm")])
    env = env_for(home, all_sets)
    engine = start(env, os.path.join(home, "engine.log"))
    found = engine.call("scan", timeout=600).get("instruments", [])
    check(all(sounds.has_plugin(found, s["key"]) for s in ip.GM_SETS) and not sounds.other_instruments(found, "notes"),
          f"the engine finds every sound set, and none has a kind of its own: {[p['name'] for p in found]}")
    old = dict(os.environ)
    os.environ.update(env)       # (engine_sound asks whether a set is here)
    try:
        for s in ip.GM_SETS:
            if s["pack"]:
                path, closure = by_id[s["pack"]]
                with open(os.path.join(closure, "total-nar-size")) as f:
                    mb = int(f.read()) / 1e6
                pack = ip.BY_ID[s["pack"]]
                check(abs(mb - pack["size_mb"]) <= max(8, 0.1 * mb),
                      f"{pack['title']}: {mb:.0f} MB with all it needs; said: {ip.size_words(pack)}")
            sets[s["id"]] = {}
            for what, n in chosen.items():
                why, w = played(engine, home, ip.gm_instrument(n, s), f"{s['name']} {what}")
                check(why is None, f"{s['name']}: the {what} plays" + (f" ({why})" if why else ""))
                if w:
                    sets[s["id"]][what] = harmonics(w["x"], w["rate"], 0.3, 1.0)
    finally:
        os.environ.clear()
        os.environ.update(old)
    for s in ip.GM_SETS:
        h = sets[s["id"]]
        apart = min((timbre_apart(h[a], h[b]) for a in h for b in h if a < b), default=0)
        check(len(h) == len(chosen) and apart > 4, f"  {s['name']}: its instruments differ ({apart:.1f} dB the closest)")
        if s["id"] != "generaluser":
            other = sum(timbre_apart(h[k], sets["generaluser"][k]) for k in h) / max(1, len(h))
            check(other > MIN_SET_APART, f"  {s['name']} is not GeneralUser GS: {other:.1f} dB apart on average")
    engine.proc.terminate()
    engine.proc.wait(10)

    # Installing a sound set, played out.
    pack = ip.BY_ID["gm-fluidr3"]
    home = os.path.join(scratch, "install")
    os.makedirs(home)
    env = env_for(home, gmsynth)
    engine = start(env, os.path.join(home, "engine.log"))
    before = ip.instrument_keys(engine.call("scan", timeout=600).get("instruments", []))
    profile = os.path.join(home, ".nix-profile")
    os.makedirs(profile)
    for part in ("lib", "share"):
        os.symlink(os.path.join(by_id["gm-fluidr3"][0], part), os.path.join(profile, part))
    check(list(ip.installed(env)) == ["gm-fluidr3"], "a sound set put where installed programs are is installed")
    again = engine.call("scan", timeout=600).get("instruments", [])
    new = ip.new_instruments(before, again)
    words = ip.found_words(pack, new)
    check([p["key"] for p in new] == [ip.GM_BY_ID["fluidr3"]["key"]] and "choose it in the Sounds window" in words,
          f"  looking again finds it: {words}")
    engine.proc.terminate()
    engine.proc.wait(10)
    shutil.rmtree(scratch, ignore_errors=True)


def samples_tests(sona, studio, sfizz, folder, wanted):
    sys.path.insert(0, os.path.join(sona, "sona-studio"))
    os.environ["SONA_STUDIO_SAMPLES"] = folder
    from sonastudio.engine import Engine
    from sonastudio import samples, sounds, parts, song as song_mod
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    home = tempfile.mkdtemp(prefix="instruments-samples-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "XDG_RUNTIME_DIR": home,
           "XDG_CONFIG_HOME": os.path.join(home, "config"), "USER": "nobody-here",
           "SONA_STUDIO_PLUGIN_PATH": sfizz, "SONA_STUDIO_AUDIO": "null", "SONA_STUDIO_SAMPLES": folder}
    engine = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env,
                    stderr=open(os.path.join(home, "engine.log"), "a"))
    engine.ready.wait(60)
    engine.call("scan", timeout=600)
    offered = {(p["id"], name if isinstance(name, str) else name[0])
               for c in samples.COLLECTIONS if c["id"] in wanted for p in c["packs"]
               for name in (p.get("files") or {}).values() if name}
    here = [s for s in samples.installed() if s["collection"] in wanted and (s["pack"], s["name"]) in offered]
    check(len(here) == len(offered), f"{len(here)} instruments of {', '.join(wanted)} are here, as offered "
                                     f"({len(offered)})")
    heard, bad = {}, []
    for s in here:
        got = None
        for pitch in (60, 72, 48, 84, 36, 96, 24):       # a note inside its range
            song = song_mod.Song()
            song.new_track("electric-piano")
            sounds.set_instrument(song, 0, dict(samples.instrument(s), gain_db=0.0))
            parts.from_recording(song, 0, 0, [{"pitch": pitch, "beat": 0.0, "length": 3.0, "velocity": 100}])
            r = engine.call("song", timeout=240, bpm=120, master_db=0, effects=[],
                            tracks=song.engine_tracks(drums, ""))
            out = os.path.join(home, "note.wav")
            if os.path.exists(out):
                os.remove(out)
            r2 = engine.call("render", timeout=300, path=out, start=0, end=4, tail=0.2)
            if engine.gone or r.get("problems") or not r2.get("ok"):
                break
            w = read_signed(out)
            if level_db(w["x"]) > -60 and not any(v != v for v in w["x"]):
                f0 = 440 * 2 ** ((pitch - 69) / 12)
                got = (pitch, level_db(w["x"]), harmonics(w["x"], w["rate"], 0.3, 1.0, f0=f0))
                break
        if got is None:
            bad.append(s["name"])
        else:
            heard[s["name"]] = got
            print(f"     {s['name']}: {got[1]:.0f} dB at note {got[0]}")
    check(not bad and not engine.gone, f"every one plays a note {bad}")
    names = sorted(heard)
    nearest = min(((timbre_apart(heard[a][2], heard[b][2]), a, b) for i, a in enumerate(names) for b in names[i + 1:]
                   if heard[a][0] == heard[b][0]), default=(99.0, "", ""))
    check(nearest[0] > 1.0, f"no two are the same: the closest two on one note, {nearest[1]} and {nearest[2]}, "
                            f"differ by {nearest[0]:.1f} dB in its partials")
    engine.proc.terminate()
    shutil.rmtree(home, ignore_errors=True)


# Measured on December 11, 2026, in the build sandbox: the closest two
# sounds of the packs 6.4 dB apart (the same sound twice: under 2), the
# sound sets 13.1 and 13.9 dB from GeneralUser GS on average.
MIN_APART = 3.0
MIN_SET_APART = 5.0


def main():
    args = sys.argv[1:]
    if args[:1] == ["--model"]:
        model_tests(args[1])
    elif args[:1] == ["--engine"]:
        model_tests(args[1])
        engine_tests(args[1], args[2], args[3], args[4], args[5:])
    elif args[:1] == ["--samples"]:
        samples_tests(args[1], args[2], args[3], args[4], args[5:])
    else:
        sys.exit(__doc__)
    finish()


if __name__ == "__main__":
    main()
