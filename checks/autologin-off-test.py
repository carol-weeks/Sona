#!/usr/bin/env python3
# Turning automatic login on or off in Sona Manager also takes out the old
# sona.consoleLogin setting (sona-tools/sona: do_autologin, do_set). That
# setting is hidden, so it is not in Sona's settings list, and that used to
# stop the change with "There is no setting called sona.consoleLogin".
# Stand-ins for the settings list and the rebuild, in a scratch folder.
import atexit
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile

TOP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="autologin-off-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
HOME = os.path.join(scratch, "home")
os.makedirs(HOME)
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
                  XDG_STATE_HOME=os.path.join(HOME, ".local/state"))

loader = importlib.machinery.SourceFileLoader("sona_manager", os.path.join(TOP, "sona-tools/sona"))
spec = importlib.util.spec_from_loader("sona_manager", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

failed = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failed.append(what)


ENABLE = "services.displayManager.autoLogin.enable"
USER = "services.displayManager.autoLogin.user"
# The settings list, without the hidden sona.consoleLogin, as on a real Sona.
LISTED = [{"name": ENABLE, "kind": "bool", "loc": ENABLE.split(".")},
          {"name": USER, "kind": "str", "loc": USER.split(".")}]
saved = {}
written = []


def json_change(path, new, log, message):
    written.append(dict(new))
    saved.clear()
    saved.update(new)
    return message


m.settings_list = lambda: LISTED
m.changed_settings = lambda: dict(saved)
m.json_change = json_change
m.people = lambda: [("kevin",)]
m.finish_login_change = lambda done, log, ready: done != "Nothing to change."
m.login_change_waiting = lambda: False
log = lambda *a: None

# Nothing saved yet: turning it off must not fail.
try:
    said = m.do_autologin(None, log)
    check("off works when sona.consoleLogin was never saved",
          said.startswith("Automatic login is off"))
except RuntimeError as e:
    check(f"off works when sona.consoleLogin was never saved ({e})", False)
check("automatic login saved as off",
      saved.get(ENABLE, {}).get("value") is False)

# An old settings file that still has sona.consoleLogin: it is taken out.
saved.clear()
saved["sona.consoleLogin"] = {"loc": ["sona", "consoleLogin"], "value": True}
try:
    m.do_autologin(None, log)
    check("off works with the old sona.consoleLogin saved", True)
except RuntimeError as e:
    check(f"off works with the old sona.consoleLogin saved ({e})", False)
check("old sona.consoleLogin taken out", "sona.consoleLogin" not in saved)

# Turning it back on works too.
try:
    m.do_autologin("kevin", log)
    check("on works", saved.get(USER, {}).get("value") == "kevin"
          and saved.get(ENABLE, {}).get("value") is True)
except RuntimeError as e:
    check(f"on works ({e})", False)

# Setting a name that really does not exist is still refused.
try:
    m.do_set({"no.such.setting": True}, log)
    check("unknown setting still refused", False)
except RuntimeError:
    check("unknown setting still refused", True)

if failed:
    sys.exit(f"{len(failed)} failed")
print("all ok")
