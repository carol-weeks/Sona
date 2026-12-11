#!/usr/bin/env python3
# After an update, Sona says "log out and back in" only when the desktop
# really changed (sona-tools/sona: changed_since_login, content_of). Sona's
# own tools are one package, so any change to any of them moves the
# desktop's files to a new store path although they are the same: that
# alone must not count. Made-up old and new systems in a scratch folder.
import atexit
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile

TOP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="logout-advice-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
HOME = os.path.join(scratch, "home")
os.makedirs(HOME)
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
                  XDG_STATE_HOME=os.path.join(HOME, ".local/state"))

loader = importlib.machinery.SourceFileLoader("sona_manager", os.path.join(TOP, "sona-tools/sona"))
spec = importlib.util.spec_from_loader("sona_manager", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
assert m.SESSION_SYSTEM.startswith(HOME), "session file is not the scratch one"

failed = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failed.append(what)


H1, H2 = "a" * 32, "b" * 32
GTK1, GTK2 = "c" * 32, "d" * 32


def package(hash_, script, gtk=GTK1, gtk_name="gtk+3-3.24.52"):
    """A made-up sona-manager package: bin/sona-session is a launcher that
    names its own store path and starts .sona-session-wrapped."""
    pkg = os.path.join(scratch, "store", f"{hash_}-sona-manager-2026.11.29")
    os.makedirs(os.path.join(pkg, "bin"), exist_ok=True)
    real = f"/nix/store/{hash_}-sona-manager-2026.11.29"
    with open(os.path.join(pkg, "bin", "sona-session"), "w") as f:
        f.write(f"#!/bin/sh\nexport GI=/nix/store/{gtk}-{gtk_name}/lib\nexec {real}/bin/.sona-session-wrapped\n")
    with open(os.path.join(pkg, "bin", ".sona-session-wrapped"), "w") as f:
        f.write(f"#!/nix/store/{H1}-python3/bin/python3\n# uses {real}/lib/sona-agent\n{script}\n")
    return pkg


def system(name, pkg):
    s = os.path.join(scratch, name)
    os.makedirs(os.path.join(s, "sw", "bin"), exist_ok=True)
    os.symlink(os.path.join(pkg, "bin", "sona-session"), os.path.join(s, "sw", "bin", "sona-session"))
    return s


def changed(old, new):
    os.makedirs(os.path.dirname(m.SESSION_SYSTEM), exist_ok=True)
    with open(m.SESSION_SYSTEM, "w") as f:
        f.write(old + "\n")
    real = os.path.realpath
    m.os.path.realpath = lambda p: real(new) if p == "/run/current-system" else real(p)
    try:
        return m.changed_since_login("sw/bin/sona-session")
    finally:
        m.os.path.realpath = real


old = system("old", package(H1, "print('desktop')"))
same = system("same", package(H2, "print('desktop')"))
check("the same desktop in a new store path is no change", not changed(old, same))
edited = system("edited", package("e" * 32, "print('desktop, now better')"))
check("a changed desktop program is a change", changed(old, edited))
newgtk = system("newgtk", package("f" * 32, "print('desktop')", gtk=GTK2, gtk_name="gtk+3-3.24.53"))
check("a new version of a program it uses is a change", changed(old, newgtk))
rebuilt = system("rebuilt", package("9" * 32, "print('desktop')", gtk=GTK2))
check("only a new hash of a program it uses is no change", not changed(old, rebuilt))
check("the same system is no change", not changed(old, old))
gone = os.path.join(scratch, "gone")
os.makedirs(os.path.join(gone, "sw", "bin"))
check("a desktop program that is gone is a change", changed(old, gone))

if failed:
    print(f"{len(failed)} failed")
    sys.exit(1)
print("all passed")
