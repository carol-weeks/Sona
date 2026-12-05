#!/usr/bin/env python3
"""ready-built.py: fills Sona's store of ready-built parts.

What the store is for is in ready-built.nix. This program takes a built
package (the sona-ready-built one, flake.nix) and puts on the server every
part of it that NixOS's own store (cache.nixos.org) does not have and that
Sona's store does not have yet, signed with Sona's key. GitHub runs it after
each change to Sona (.github/workflows/ready-built.yml). It can be run by
hand as well:

    nix build .#sona-ready-built
    ./ready-built.py --built result --key SECRET-KEY-FILE \\
        --to chase@paralleledition.xyz:/var/www/sona-cache --port 4141

    --built PATH      the built package, or any path in the Nix store
    --key FILE        the secret half of the signing key
    --to WHERE        where rsync puts the files (left out: nothing is
                      uploaded, the files stay in the work folder)
    --port N          the server's SSH port (22)
    --ssh-key FILE    an SSH key to upload with (your own, if left out)
    --store URL       where the store is read from
    --work DIR        a folder to work in (a new temporary one)
    --dry-run         say what would be uploaded, and stop

How it works. Nix's own "nix copy" writes a store like this one, but will
not put a part in whose needs are not in the same store, and nearly every
part needs things only NixOS's store has (glibc, Python and so on). Copying
all of those too would be gigabytes at every change. So this program first
fetches the small description files (narinfo) of what a new part needs,
from where those already are, into its work folder. To "nix copy" the needs
are then there, and it packs only the new parts. Only the new parts' files
are uploaded: the packed parts first, their descriptions last, so that a
computer never finds a description whose part has not arrived yet.

Never uploaded, whatever the list says: see NEVER below.
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

NIXOS = "https://cache.nixos.org"
SONA = "http://paralleledition.xyz/sona-cache"

# Programs that are not ours to pass on. The list of what goes into the
# store (sona.readyBuilt) holds free software only; this is the second
# lock on that door. A part with one of these words in its name is left
# out, and so is every part that needs it.
NEVER = ("nvidia", "vmware", "spotify", "steam", "claude", "codex", "teamtalk",
         "rsgames", "windows-xp", "xp-theme", "unrar", "mbrola", "zoom", "discord",
         "brave", "chrome", "antigravity")


def say(text):
    print(text, flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def hash_of(path):
    """The 32 letters that name a part: /nix/store/HASH-name -> HASH."""
    return os.path.basename(path).split("-", 1)[0]


def name_of(path):
    return os.path.basename(path).split("-", 1)[-1]


def fetch(url, head=False):
    """What is at the address, as bytes (b"" for a head request that was
    answered); None if nothing is there. Anything else that goes wrong is
    an error: a store that can't be asked must not be taken for an empty
    one, or everything would be uploaded again, or left out."""
    last = None
    for _ in range(4):
        try:
            request = urllib.request.Request(url, method="HEAD" if head else "GET")
            with urllib.request.urlopen(request, timeout=30) as reply:
                return b"" if head else reply.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            last = e
        except OSError as e:
            last = e
    raise SystemExit(f"Couldn't ask {url}: {last}")


def many(function, items):
    """function(item) for each item, twenty at a time: {item: result}."""
    items = list(items)
    with concurrent.futures.ThreadPoolExecutor(20) as pool:
        return dict(zip(items, pool.map(function, items)))


def closure(built):
    """Every part the built package is made of: {path: [what it needs]}."""
    out = run(["nix", "--extra-experimental-features", "nix-command", "path-info", "-r",
               "--json", built], capture_output=True, text=True).stdout
    data = json.loads(out)
    # Newer Nix answers with {path: {...}}, older with [{path: ..., ...}].
    items = data.items() if isinstance(data, dict) else [(d["path"], d) for d in data]
    parts = {}
    for path, info in items:
        refs = info.get("references") or []
        # (Some versions give the needs as bare names, without /nix/store/.)
        store = os.path.dirname(path)
        parts[path] = [r if r.startswith("/") else os.path.join(store, r) for r in refs
                       if os.path.basename(r) != os.path.basename(path)]
    return parts


def choose(parts, at_nixos, at_sona):
    """Which parts to upload, and why the others are not: (new, kept_out).
    new is in an order that never puts a part before something it needs."""
    kept_out = {}
    for path in parts:
        if path not in at_nixos and any(word in name_of(path).lower() for word in NEVER):
            kept_out[path] = "it is not ours to pass on"
    # Whatever needs a part that is left out can't be fetched ready-built
    # anyway: a computer has to have everything a part needs.
    grew = True
    while grew:
        grew = False
        for path, needs in parts.items():
            if path in at_nixos or path in kept_out:
                continue
            blocked = [n for n in needs if n in kept_out]
            if blocked:
                kept_out[path] = "it needs " + name_of(blocked[0])
                grew = True
    new = [p for p in parts if p not in at_nixos and p not in at_sona and p not in kept_out]
    ordered, seen = [], set()

    def visit(path):
        if path in seen:
            return
        seen.add(path)
        for need in parts[path]:
            if need in new_set:
                visit(need)
        ordered.append(path)
    new_set = set(new)
    for path in sorted(new):
        visit(path)
    return ordered, kept_out


def main():
    ap = argparse.ArgumentParser(description="Fill Sona's store of ready-built parts.")
    ap.add_argument("--built", required=True)
    ap.add_argument("--key")
    ap.add_argument("--to")
    ap.add_argument("--port", default="22")
    ap.add_argument("--ssh-key")
    ap.add_argument("--store", default=SONA)
    ap.add_argument("--work")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.dry_run and not args.key:
        raise SystemExit("Give the secret key with --key, or use --dry-run.")

    built = os.path.realpath(args.built)
    parts = closure(built)
    say(f"{name_of(built)} is made of {len(parts)} parts.")

    asked = many(lambda p: fetch(f"{NIXOS}/{hash_of(p)}.narinfo", head=True) is not None, parts)
    at_nixos = {p for p, there in asked.items() if there}
    ours = [p for p in parts if p not in at_nixos]
    asked = many(lambda p: fetch(f"{args.store}/{hash_of(p)}.narinfo", head=True) is not None,
                 ours)
    at_sona = {p for p, there in asked.items() if there}
    say(f"NixOS's store has {len(at_nixos)} of them. Of the other {len(ours)}, "
        f"Sona's store has {len(at_sona)}.")

    new, kept_out = choose(parts, at_nixos, at_sona)
    for path, why in sorted(kept_out.items()):
        say(f"Left out: {name_of(path)}, because {why}.")
    if not new:
        say("Nothing new to upload.")
        return 0
    size = 0
    for path in new:
        say(f"New: {name_of(path)}")
    if args.dry_run:
        say(f"{len(new)} parts would be uploaded.")
        return 0

    work = args.work or tempfile.mkdtemp(prefix="sona-ready-built-")
    cache = os.path.join(work, "cache")
    upload = os.path.join(work, "upload")
    for folder in (cache, upload):
        shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(cache, "nar"))
    os.makedirs(os.path.join(upload, "nar"))

    # The descriptions of what the new parts need, from where they are.
    needed = {n for p in new for n in parts[p] if n not in new}
    missing = [n for n in needed if n not in at_nixos and n not in at_sona]
    if missing:
        raise SystemExit("These are needed, and are in neither store: "
                         + ", ".join(name_of(m) for m in missing))

    def description(path):
        base = NIXOS if path in at_nixos else args.store
        text = fetch(f"{base}/{hash_of(path)}.narinfo")
        if text is None:
            raise SystemExit(f"The description of {name_of(path)} has gone from {base}.")
        return text
    for path, text in many(description, needed).items():
        with open(os.path.join(cache, hash_of(path) + ".narinfo"), "wb") as f:
            f.write(text)

    key = os.path.realpath(args.key)
    run(["nix", "--extra-experimental-features", "nix-command", "copy", "--no-recursive",
         "--to", f"file://{cache}?compression=zstd&secret-key={key}"] + new)

    for path in new:
        info = os.path.join(cache, hash_of(path) + ".narinfo")
        text = open(info).read()
        if not re.search(r"^Sig: sona-cache-", text, re.M):
            raise SystemExit(f"{name_of(path)} came out unsigned. Nothing was uploaded.")
        packed = re.search(r"^URL: (nar/\S+)$", text, re.M).group(1)
        size += os.path.getsize(os.path.join(cache, packed))
        shutil.copy2(os.path.join(cache, packed), os.path.join(upload, packed))
        shutil.copy2(info, os.path.join(upload, os.path.basename(info)))
    shutil.copy2(os.path.join(cache, "nix-cache-info"), os.path.join(upload, "nix-cache-info"))
    say(f"Packed and signed {len(new)} part{'' if len(new) == 1 else 's'}, "
        f"{size / 1e6:.1f} MB.")

    if not args.to:
        say(f"Not uploaded (no --to). The files are in {upload}.")
        return 0
    ssh = ["ssh", "-p", str(args.port), "-o", "BatchMode=yes"]
    if args.ssh_key:
        ssh += ["-i", os.path.realpath(args.ssh_key), "-o", "IdentitiesOnly=yes"]
    rsync = ["rsync", "-rt", "--chmod=F644,D755", "-e", " ".join(ssh)]
    where = args.to.rstrip("/")
    # The packed parts first, their descriptions after: see the top.
    run(rsync + [os.path.join(upload, "nar") + "/", f"{where}/nar/"])
    run(rsync + ["--exclude=/nar/", upload + "/", f"{where}/"])

    # Is it really there, and signed?
    last = hash_of(new[-1])
    text = fetch(f"{args.store}/{last}.narinfo")
    if text is None or b"Sig: sona-cache-" not in text:
        raise SystemExit(f"Uploaded, but {args.store}/{last}.narinfo does not answer as it "
                         "should.")
    say(f"Uploaded. {args.store} now has {len(at_sona) + len(new)} of Sona's own parts "
        "for this version.")
    if not args.work:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
