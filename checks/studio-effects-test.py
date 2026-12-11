#!/usr/bin/env python3
"""checks/studio-effects-test.py: Sona Studio's packs of more effects
(sona-studio/effect-packs.nix, sonastudio/effectpacks.py).

    python3 checks/studio-effects-test.py --model SONA
    python3 checks/studio-effects-test.py --engine SONA STUDIO SURGE ID=PACK=CLOSURE...

--model (the programs check): the catalogue with no engine and no window.
The packs named the same in effect-packs.nix, sona.nix, flake.nix, Sona
Manager (SONA_PROGRAMS, popular.json) and effectpacks.py, and Popular
Software's words made from effectpacks.py; whether a pack is installed
(made-up folders); the command that installs one (stand-ins, sudo, the
password window); progress lines; the plain names of the most useful
effects (each once, none the same as another's); the hidden ones; the
order of the effects to add; what is said after installing.

--engine (the "studio-effects" check): each pack as it is built, with
Sona Studio's real engine and no display or sound card. Its closure (from
closureInfo) is about the size Sona Studio says. Its plugins are found,
none fails; then EVERY effect of every pack is put on a drum track and
played (rendered): the song goes to the engine, the render works, the
engine does not crash, no number is not a number. One effect a pack must
plainly change the sound, and its settings must be a list with names.
Last, installing is played out: the engine looks with no pack, a pack is
put in the made-up home's .nix-profile, effectpacks says it is installed,
the engine looks again, and the new effects are the pack's.
"""

import copy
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
    from sonastudio import effectpacks as ep, sounds

    ids = [p["id"] for p in ep.PACKS]
    nix = open(os.path.join(sona, "sona-studio", "effect-packs.nix")).read()
    in_nix = re.findall(r'^  (\w+) = pack \{\n    id = "(\w+)";', nix, re.M)
    check([a for a, _b in in_nix] == ids and all(a == b for a, b in in_nix),
          f"the packs of effect-packs.nix are effectpacks.py's, in order: {in_nix}")
    titles = dict(re.findall(r'id = "(\w+)";\n    title = "([^"]+)";', nix))
    check(all(titles.get(p["id"]) == p["title"] for p in ep.PACKS), f"  with the same titles: {titles}")
    overlay = open(os.path.join(sona, "sona.nix")).read()
    m = re.search(r'genAttrs\' \[ ([^\]]+) \]', overlay)
    check(m is not None and m.group(1).replace('"', "").split() == ids,
          f"sona.nix names each pack sona-studio-effects-ID: {m.group(1) if m else None}")
    flake = open(os.path.join(sona, "flake.nix")).read()
    check(all(f"{ep.package(p)} = pkgs.{ep.package(p)};" in flake for p in ep.PACKS),
          "the flake has each pack as a package of its own")
    manager = open(os.path.join(sona, "sona-tools", "sona")).read()
    m = re.search(r'for pack in\s+\(([^)]*)\)', manager)
    check(m is not None and m.group(1).replace('"', "").replace(",", " ").split() == ids,
          "Sona Manager knows them as Sona's own programs (SONA_PROGRAMS), so sona add takes them")
    popular = json.load(open(os.path.join(sona, "sona-tools", "popular.json")))
    rows = {row[1]: row for row in popular}
    for p in ep.PACKS:
        row = rows.get(ep.package(p))
        check(row is not None and row[0] == "Making audio and video" and row[2] == p["title"]
              and row[3] == ep.popular_words(p) and f"about {p['size_mb']} MB" in row[3],
              f"Popular Software, Making audio and video: {p['title']}, {ep.size_words(p)}")
    check(len(set(ids)) == len(ids) and all(p["licence"] and p["about"] and 10 < p["size_mb"] < 500 for p in ep.PACKS),
          f"{len(ids)} packs, each with a licence, words and a size")

    # Installed or not: the marker file in one of the engine's places.
    scratch = tempfile.mkdtemp(prefix="effects-model-")
    home = os.path.join(scratch, "home")
    extra = os.path.join(scratch, "extra")
    env = {"HOME": home, "USER": "nobody-here", "SONA_STUDIO_PLUGIN_PATH": extra, "PATH": ""}
    check(ep.installed(env) == {}, "nothing installed in a made-up home")
    os.makedirs(os.path.dirname(ep.marker(extra, "zam")))
    with open(ep.marker(extra, "zam"), "w") as f:
        json.dump({"id": "zam", "plugins": 18}, f)
    os.makedirs(os.path.dirname(ep.marker(os.path.join(home, ".nix-profile"), "lsp")))
    with open(ep.marker(os.path.join(home, ".nix-profile"), "lsp"), "w") as f:
        f.write("not json")
    have = ep.installed(env)
    check(sorted(have) == ["lsp", "zam"] and have["zam"]["plugins"] == 18 and have["lsp"] == {},
          f"a pack in SONA_STUDIO_PLUGIN_PATH and one in ~/.nix-profile (its file unreadable) are installed: {have}")
    lines = ep.rows(have)
    check(lines[0] == ("lsp", f"Studio effects: LSP, installed. {ep.BY_ID['lsp']['about']}. 1 of {len(ids)}")
          and lines[1][1].startswith("Studio effects: Calf, not installed, about 150 MB. Calf Studio Gear")
          and lines[-1][1].endswith(f"{len(ids)} of {len(ids)}"),
          f"the lines of the window: {lines[0][1]!r}; {lines[1][1][:70]!r}")

    # The command that installs one.
    bin_dir = os.path.join(scratch, "bin")
    os.makedirs(bin_dir)
    write_exe(os.path.join(bin_dir, "sona"), "#!/bin/sh\nexit 0\n")
    calf = ep.BY_ID["calf"]
    env = {"PATH": bin_dir, "HOME": home}
    real = os.path.realpath(os.path.join(bin_dir, "sona"))
    same(ep.install_command(calf, environ=env, sudo_ok=True), ["sudo", "-n", real, "--percent-lines", "add",
                                                                 "sona-studio-effects-calf"],
         "with no password needed: sudo -n sona --percent-lines add sona-studio-effects-calf")
    same(ep.install_command(calf, "remove", environ=env, sudo_ok=False),
         ["pkexec", real, "--password-accepted", "--percent-lines", "remove", "sona-studio-effects-calf"],
         "else the password window (pkexec), with the full path, as Sona Manager runs it")
    stand_in = os.path.join(bin_dir, "stand-in")
    write_exe(stand_in, "#!/bin/sh\nexit 0\n")
    same(ep.install_command(calf, environ=dict(env, SONA_STUDIO_SONA=stand_in)),
         [stand_in, "--percent-lines", "add", "sona-studio-effects-calf"], "a stand-in is run as it is")
    same(ep.install_command(calf, environ={"PATH": scratch, "HOME": home}), [], "no sona command: nothing")
    same([ep.progress_words(x) for x in ("Progress: Downloading 3 of 9", "Percent: 40", "building '/nix/store/x'",
                                         "Progress:")],
         ["Downloading 3 of 9", None, None, None], "Progress lines are said, other lines are not")
    same([ep.percent(x) for x in ("Percent: 40", "Percent: 140", "Percent: x", "Progress: 4")], [40, 100, None, None],
         "Percent lines are shown")

    # Plain names.
    plain = [v[0] for v in sounds.PACK_EFFECTS.values()]
    others = {v[0] for v in sounds.PLAIN_EFFECTS.values()} | set(sounds.BUILTIN_NAMES.values())
    check(len(set(plain)) == len(plain) and not set(plain) & others
          and not set(sounds.PACK_EFFECTS) & set(sounds.PLAIN_EFFECTS),
          f"{len(plain)} plain names for the packs' most useful effects, each once, none like Sona Studio's own")
    check(all(name and purpose and not purpose[0].isupper() and not purpose.endswith(".")
              for name, purpose in sounds.PACK_EFFECTS.values()),
          "  each with what it does, said the same way as the others")
    found = [
        {"name": "Calf Analyzer", "key": "LV2:a", "format": "LV2", "maker": "Calf Studio Gear"},
        {"name": "ZamVerb", "key": "LV2:zv", "format": "LV2", "maker": "Damien Zammit"},
        {"name": "ZamVerb", "key": "VST3:zv", "format": "VST3", "maker": "Damien Zammit"},
        {"name": "Wolfbot", "key": "LV2:w", "format": "LV2", "maker": "Hannes Braun"},
        {"name": "Calf Reverb", "key": "LV2:cr", "format": "LV2", "maker": "Calf Studio Gear"},
        {"name": "ADClip7", "key": "LV2:ad", "format": "LV2", "maker": "Hannes Braun"},
        {"name": "Calf Analyzer", "key": "VST3:win", "format": "VST3", "maker": "x", "windows": True},
    ]
    offered = sounds.effects_to_offer(found)
    same([p["key"] for p in offered], ["LV2:cr", "VST3:zv", "LV2:ad", "VST3:win", "LV2:w"],
         "effects to add: hidden ones out (not a Windows plugin of the same name), plain names first, one format")
    same(sounds.effect_offer(found[2]), ("ZamVerb, convolution reverb",
                                         "ZamVerb, convolution reverb (the sound of a real room, recorded; the plugin "
                                         "ZamVerb, by Damien Zammit)"), "an effect with a plain name")
    same(sounds.effect_offer(found[6]), ("Calf Analyzer", "Calf Analyzer (a Windows plugin, by x)"),
         "a Windows plugin keeps its own name")
    new = ep.new_effects({"LV2:cr", "LV2:a"}, found)
    same([p["key"] for p in new], ["VST3:zv", "LV2:ad", "VST3:win", "LV2:w"], "the new effects after installing")
    same(ep.found_words(ep.BY_ID["zam"], new[:2]),
         "Studio effects: ZamAudio is installed. 2 new effects in the list of effects to add: "
         "ZamVerb, convolution reverb, ADClip7.", "what is said then")
    check(ep.found_words(ep.BY_ID["zam"], []).startswith("Studio effects: ZamAudio is installed, but Sona Studio "
                                                         "found no new effects"), "  and when none came")
    many = [{"name": f"E{i}", "key": f"k{i}", "format": "LV2"} for i in range(9)]
    check(ep.found_words(ep.BY_ID["lsp"], many).endswith("E0, E1, E2, E3, E4, E5, and more."),
          "  many: six names, and more")
    shutil.rmtree(scratch)


# ----- with the engine -----

# One effect a pack that plainly changes a drum loop as it comes.
CHANGES = {"lsp": "LSP Compressor Stereo", "calf": "Calf Reverb", "x42": "x42-dpl - Digital Peak Limiter Stereo",
           "airwindows": "ToTape6", "chow": "CHOWTapeModel", "zam": "ZamVerb", "guitar": "GxTubeScreamer"}


def read_wav(path):
    with wave.open(path, "rb") as w:
        data = w.readframes(w.getnframes())
    return [s / 32768 for s in struct.unpack(f"<{len(data) // 2}h", data)]


def rms(a):
    return math.sqrt(sum(v * v for v in a) / max(1, len(a)))


def db(x):
    return 20 * math.log10(max(x, 1e-9))


def engine_tests(sona, studio, surge, packs):
    sys.path.insert(0, os.path.join(studio, "share", "sona-studio"))
    from sonastudio.engine import Engine
    from sonastudio import effectpacks as ep, loops, sounds, song as song_mod
    drums = os.path.join(studio, "share", "sona-studio", "drums")
    patches = os.path.join(surge, "share", "surge-xt", "patches_factory")
    scratch = tempfile.mkdtemp(prefix="effects-engine-")
    by_id = {}
    for spec in packs:
        pid, path, closure = spec.split("=", 2)
        by_id[pid] = (path, closure)
    check(sorted(by_id) == sorted(p["id"] for p in ep.PACKS), f"every pack is here: {sorted(by_id)}")

    def env_for(home, plugin_path):
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "TMPDIR": home,
                "XDG_RUNTIME_DIR": home, "XDG_CONFIG_HOME": os.path.join(home, "config"),
                "XDG_DATA_HOME": os.path.join(home, "data"), "USER": "nobody-here",
                "SONA_STUDIO_PLUGIN_PATH": plugin_path, "SONA_STUDIO_AUDIO": "null"}

    def start(env, log):
        e = Engine(os.path.join(studio, "bin", "sona-studio-engine"), env=env, stderr=open(log, "a"))
        e.ready.wait(60)
        return e

    Song = song_mod.Song
    song = Song()
    song.tempo = 120
    song.paste(loops.BY_ID["drums-basic"], 0, 0, times=2)
    total = 0
    for pack in ep.PACKS:
        pid = pack["id"]
        path, closure = by_id[pid]
        # The size Sona Studio and Sona Manager say.
        with open(os.path.join(closure, "total-nar-size")) as f:
            mb = int(f.read()) / 1e6
        check(abs(mb - pack["size_mb"]) <= max(8, 0.1 * mb),
              f"{pack['title']}: {mb:.0f} MB with all it needs; said: {ep.size_words(pack)}")
        with open(ep.marker(path, pid)) as f:
            said = json.load(f)
        check(said.get("id") == pid and said.get("title") == pack["title"] and said.get("plugins", 0) > 0,
              f"  its file says it is installed: {said}")
        home = os.path.join(scratch, pid)
        os.makedirs(home)
        env = env_for(home, path)
        check(ep.installed(env).keys() == {pid}, "  effectpacks finds it there")
        log = os.path.join(home, "engine.log")
        engine = start(env, log)
        found = engine.call("scan", timeout=900)
        effects = found.get("effects", [])
        check(found.get("ok") and effects and not found.get("failed")
              and all(p.get("format") in ("LV2", "VST3") for p in effects),
              f"  the engine finds {len(effects)} effects in it, none failed {found.get('failed') or ''}")
        offered = sounds.effects_to_offer(effects)
        plain = [p["name"] for p in offered if sounds.plain_effect(p)]
        check(len(plain) >= 3 or pid == "chow" and len(plain) == 3,
              f"  {len(offered)} offered; plain names for {len(plain)}: {', '.join(plain[:5])}")

        def send(s):
            return engine.call("song", timeout=240, bpm=s.tempo, master_db=s.master_db(), effects=s.engine_effects(),
                               tracks=s.engine_tracks(drums, patches))

        def render(name):
            out = os.path.join(home, name + ".wav")
            r = engine.call("render", timeout=300, path=out, start=0, end=4, tail=0.5)
            return r, (read_wav(out) if r.get("ok") and os.path.exists(out) else None)
        send(song)
        _r, dry = render("dry")
        bad = []
        started = time.monotonic()
        for p in offered:
            s = copy.deepcopy(song)
            uid, _w = sounds.add_effect(s, 0, {"kind": "plugin", "plugin": p["key"], "name": p["name"]})
            r = send(s)
            r2, wet = render("wet")
            why = None
            if engine.gone:
                why = "the engine stopped"
            elif not r.get("ok") or r.get("problems"):
                why = f"song: {r.get('error') or r.get('problems')}"
            elif wet is None:
                why = f"render: {r2.get('error')}"
            elif any(v != v for v in wet):
                why = "not a number in the sound"
            if why:
                bad.append(f"{p['name']} ({why})")
                if engine.gone:
                    engine = start(env, log)
                    engine.call("scan", timeout=900)
                continue
            if p["name"] == CHANGES[pid]:
                n = min(len(wet), len(dry))
                change = db(rms([wet[i] - dry[i] for i in range(n)])) - db(rms(dry))
                params = engine.call("params", track=s.tracks[0]["id"], effect=uid).get("params", [])
                named = [q for q in params if q.get("name") and q.get("text") is not None]
                check(change > -40 and rms(wet) > 0.001,
                      f"  {p['name']} changes the sound: the difference is {change:.1f} dB of it")
                check(len(named) >= 3 and len(named) == len(params),
                      f"  and its settings are a list with names: {[(q['name'], q['text']) for q in named[:4]]}")
        total += len(offered)
        check(not bad and CHANGES[pid] in [p["name"] for p in offered],
              f"  every one of the {len(offered)} effects loads and plays without a crash "
              f"({time.monotonic() - started:.0f} s) {bad}")
        engine.proc.terminate()
        engine.proc.wait(10)
    print(f"     ({total} effects played in all)")

    # Installing, played out: a pack appears where an installed program is
    # (here the made-up home's .nix-profile), and the engine, asked to look
    # again, finds the new effects.
    pack = ep.BY_ID["zam"]
    home = os.path.join(scratch, "install")
    os.makedirs(home)
    env = env_for(home, surge)
    engine = start(env, os.path.join(home, "engine.log"))
    first = engine.call("scan", timeout=600)
    before = ep.effect_keys(first.get("effects", []))
    check(ep.installed(env) == {}, "before: ZamAudio is not installed")
    profile = os.path.join(home, ".nix-profile")
    os.makedirs(profile)
    for part in ("lib", "share"):
        os.symlink(os.path.join(by_id["zam"][0], part), os.path.join(profile, part))
    check(list(ep.installed(env)) == ["zam"], "after: it is")
    again = engine.call("scan", timeout=600)
    new = ep.new_effects(before, again.get("effects", []))
    words = ep.found_words(pack, new)
    check(len(new) == 18 and words.startswith("Studio effects: ZamAudio is installed. 18 new effects in the list "
                                              "of effects to add: Zam Auto saturation, "),
          f"looking again finds them: {words}")
    engine.proc.terminate()
    engine.proc.wait(10)
    shutil.rmtree(scratch, ignore_errors=True)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--model"]:
        model_tests(args[1])
    elif args[:1] == ["--engine"]:
        model_tests(args[1])
        engine_tests(args[1], args[2], args[3], args[4:])
    else:
        sys.exit(__doc__)
    finish()


if __name__ == "__main__":
    main()
