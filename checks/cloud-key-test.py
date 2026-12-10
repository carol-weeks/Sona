# checks/cloud-key-test.py: tests Google Drive with your own Google key, in
# Sona Manager's Cloud Storage (sona-tools/sona), against a stand-in rclone.
#
#     python3 checks/cloud-key-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only.
# Everything happens in a scratch folder that is its own home folder: the
# real rclone, the real rclone settings and the real Cloud folder are never
# used. rclone and systemctl are stand-ins, written below, that keep a
# settings file the way rclone does and write down how they were called.
# A real Google sign in can't be tested here; the stand-in pretends one and
# notes which key it was made with.
#
# What it proves: an account with your own key signs in with that key; one
# without signs in as before; a key that isn't one is refused before
# anything is made; an account can change to your key and back; when the
# sign in fails, nothing is added or changed; the secret is never on a
# command line; accounts you didn't change are left alone.

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import stat
import sys
import tempfile

TOP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="cloud-key-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
HOME = os.path.join(scratch, "home")
BIN = os.path.join(scratch, "bin")
LOG = os.path.join(scratch, "calls.log")
os.makedirs(HOME)
os.makedirs(BIN)
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
                  XDG_STATE_HOME=os.path.join(HOME, ".local/state"),
                  STANDIN_LOG=LOG, PATH=BIN + os.pathsep + os.environ.get("PATH", ""))
os.environ.pop("RCLONE_CONFIG", None)

RCLONE = r'''#!PYTHON
# A stand-in for rclone: keeps its settings in a file the way rclone does.
import configparser, json, os, sys
home = os.environ["HOME"]
path = os.path.join(home, ".config", "rclone", "rclone.conf")
with open(os.environ["STANDIN_LOG"], "a") as f:
    f.write(json.dumps(["rclone"] + sys.argv[1:]) + "\n")
def load():
    c = configparser.RawConfigParser(delimiters=("=",))
    c.optionxform = str
    c.read(path)
    return c
def save(c):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        c.write(f)
    os.chmod(path, 0o600)
def sign_in(c, name):
    if os.environ.get("STANDIN_SIGNIN") == "fail":
        sys.stderr.write("Error: failed to get token: user cancelled\n")
        sys.exit(1)
    s = c[name]
    used = s.get("client_id") or "RCLONE-SHARED"
    with open(os.environ["STANDIN_LOG"], "a") as f:
        f.write(json.dumps(["signed-in", name, used, s.get("client_secret", "")]) + "\n")
    s["token"] = json.dumps({"made_with": used})
a = sys.argv[1:]
if a[:2] == ["listremotes", "--long"]:
    c = load()
    for n in c.sections():
        print(f"{n}: {c[n]['type']}")
elif a[:2] == ["config", "dump"]:
    c = load()
    print(json.dumps({n: dict(c[n]) for n in c.sections()}))
elif a[:2] == ["config", "file"]:
    print("Configuration file is stored at:")
    print(path)
elif a[:2] == ["config", "create"]:
    c = load()
    name, kind = a[2], a[3]
    c[name] = {"type": kind}
    for kv in a[4:]:
        if "=" in kv:
            k, v = kv.split("=", 1)
            c[name][k] = v
    if kind == "drive" and "--non-interactive" not in a:
        sign_in(c, name)
    save(c)
elif a[:2] == ["config", "update"]:
    c = load()
    name = a[2]
    for kv in a[3:]:
        k, v = kv.split("=", 1)
        if k != "config_refresh_token":
            c[name][k] = v
    if "config_refresh_token=true" in a:
        sign_in(c, name)
    save(c)
elif a[:2] == ["config", "delete"]:
    c = load()
    c.remove_section(a[2])
    save(c)
elif a[:2] == ["obscure", "-"]:
    print("obscured-" + sys.stdin.read().strip())
else:
    sys.exit(f"stand-in rclone: not expected: {a}")
'''.replace("PYTHON", sys.executable)

SYSTEMCTL = r'''#!/bin/sh
printf '["systemctl"' >> "$STANDIN_LOG"
for a in "$@"; do printf ', "%s"' "$a" >> "$STANDIN_LOG"; done
printf ']\n' >> "$STANDIN_LOG"
exit 0
'''
for name, text in (("rclone", RCLONE), ("systemctl", SYSTEMCTL)):
    p = os.path.join(BIN, name)
    with open(p, "w") as f:
        f.write(text)
    os.chmod(p, stat.S_IRWXU)
assert shutil.which("rclone") == os.path.join(BIN, "rclone"), "stand-in rclone not first"
assert shutil.which("systemctl") == os.path.join(BIN, "systemctl"), \
    "stand-in systemctl not first"

loader = importlib.machinery.SourceFileLoader("sona_manager",
                                              os.path.join(TOP, "sona-tools/sona"))
spec = importlib.util.spec_from_loader("sona_manager", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
assert m.CLOUD_DIR.startswith(HOME), "Cloud folder is not the scratch one"

failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def calls():
    try:
        with open(LOG) as f:
            return [json.loads(line) for line in f]
    except FileNotFoundError:
        return []


def fresh_log():
    open(LOG, "w").close()


def settings(name):
    return m.cloud_settings().get(name, {})


def raises(fn):
    try:
        fn()
    except RuntimeError as e:
        return str(e)
    return None


MY_ID = "123456789012-abcdefghijklmnop.apps.googleusercontent.com"
MY_SECRET = "GOCSPX-not-a-real-secret_0123"
OTHER_ID = "999999999999-zyxwvu.apps.googleusercontent.com"
OTHER_SECRET = "GOCSPX-another-made-up-one"

# 1. The shape of a key.
check(m.google_key_problem(MY_ID, MY_SECRET) is None, "a good key is accepted")
check(m.google_key_problem("  " + MY_ID + " ", " " + MY_SECRET + "\n") is None,
      "spaces around a pasted key don't matter")
for bad_id, why in (("", "empty"), ("123-abc.apps.googleusercontent.co", "wrong ending"),
                    ("123 abc.apps.googleusercontent.com", "a space inside"),
                    ("https://123-abc.apps.googleusercontent.com", "a web address"),
                    (".apps.googleusercontent.com", "nothing before the ending")):
    check(m.google_key_problem(bad_id, MY_SECRET) is not None, f"a Client ID that is {why} is refused")
p = m.google_key_problem(MY_SECRET, MY_ID)
check(p is not None and "Client secret" in p, "the two swapped round is noticed and said")
check("Client secret" in (m.google_key_problem(MY_ID, "") or ""), "an empty secret is refused")
check(m.google_key_problem(MY_ID, "two words") is not None, "a secret with a space is refused")

# 2. Adding with a key that isn't one: refused before anything is made.
fresh_log()
e = raises(lambda: m.cloud_add("Bad", "drive", {}, google_key=("not-an-id", MY_SECRET)))
check(e is not None and "apps.googleusercontent.com" in e, "a malformed ID is refused with why")
check(not any(c[0] == "rclone" and c[1:3] == ["config", "create"] for c in calls()),
      "nothing is made for a malformed ID")
check("Bad" not in m.cloud_settings(), "no account appears for a malformed ID")

# 3. Adding Google Drive without a key: as before, rclone's shared one.
fresh_log()
done = m.cloud_add("Google-Drive", "drive", {})
check("Cloud folder" in done and "slow" in done.lower(), "added the old way, slow is still said")
s = settings("Google-Drive")
check(s.get("type") == "drive" and not s.get("client_id"), "no key of its own is set")
check(["signed-in", "Google-Drive", "RCLONE-SHARED", ""] in calls(),
      "it signed in with rclone's shared key")
check(["systemctl", "--user", "start", "sona-cloud@Google-Drive.service"] in calls(),
      "its folder was started")
check(os.path.exists(m.GOOGLE_NOTE), "the note about the wait is in the Cloud folder")

# 4. Adding with my own key.
fresh_log()
done = m.cloud_add("Mine", "drive", {}, google_key=(MY_ID, MY_SECRET))
s = settings("Mine")
check(s.get("client_id") == MY_ID and s.get("client_secret") == MY_SECRET,
      "the key is kept in the account's settings")
check(["signed-in", "Mine", MY_ID, MY_SECRET] in calls(), "it signed in with my own key")
check("own Google key" in done, "the answer says it uses my own key")
check(not any(MY_SECRET in " ".join(c) for c in calls() if c[0] != "signed-in"),
      "the secret was never on a command line")
check(["systemctl", "--user", "start", "sona-cloud@Mine.service"] in calls(),
      "its folder was started")
check(m.cloud_own_keys() == {"Mine"}, "the list knows which account uses its own key")
mode = stat.S_IMODE(os.stat(os.path.join(HOME, ".config/rclone/rclone.conf")).st_mode)
check(mode == 0o600, "rclone's settings file can be read by its owner only")

# 5. Adding with my own key, and the sign in fails: nothing is added.
fresh_log()
os.environ["STANDIN_SIGNIN"] = "fail"
e = raises(lambda: m.cloud_add("Fails", "drive", {}, google_key=(MY_ID, MY_SECRET)))
os.environ.pop("STANDIN_SIGNIN")
check(e is not None and "Nothing was added" in e, "a failed sign in says nothing was added")
check("Fails" not in m.cloud_settings(), "and nothing was added")

# 6. Switching an existing account to my own key.
before_old = settings("Google-Drive")
fresh_log()
done = m.cloud_use_google_key("Google-Drive", OTHER_ID, OTHER_SECRET)
s = settings("Google-Drive")
check(s.get("client_id") == OTHER_ID and s.get("client_secret") == OTHER_SECRET,
      "the existing account now has my key")
check(["signed-in", "Google-Drive", OTHER_ID, OTHER_SECRET] in calls(),
      "it signed in again with my key")
c = calls()
stop = c.index(["systemctl", "--user", "stop", "sona-cloud@Google-Drive.service"]) \
    if ["systemctl", "--user", "stop", "sona-cloud@Google-Drive.service"] in c else -1
signed = c.index(["signed-in", "Google-Drive", OTHER_ID, OTHER_SECRET])
start = max((i for i, x in enumerate(c)
             if x == ["systemctl", "--user", "start", "sona-cloud@Google-Drive.service"]),
            default=-1)
check(0 <= stop < signed < start, "its folder stopped before, and started after, signing in")
check(not any(OTHER_SECRET in " ".join(x) for x in c if x[0] != "signed-in"),
      "the secret was never on a command line")
check("own Google key" in done, "the answer says so")
check(settings("Mine").get("client_id") == MY_ID, "the other account was left alone")
check(not os.path.exists(m.GOOGLE_NOTE),
      "the note about the wait goes once no account uses the shared key")

# 7. A failed sign in while switching: the account stays as it was.
before = settings("Google-Drive")
fresh_log()
os.environ["STANDIN_SIGNIN"] = "fail"
e = raises(lambda: m.cloud_use_google_key("Google-Drive", MY_ID, MY_SECRET))
os.environ.pop("STANDIN_SIGNIN")
check(e is not None and "Nothing was changed" in e, "a failed switch says nothing changed")
check(settings("Google-Drive") == before, "the account's key and sign in are as before")
check(["systemctl", "--user", "start", "sona-cloud@Google-Drive.service"] in calls(),
      "its folder was started again")

# 8. A malformed key while switching: refused, nothing touched.
fresh_log()
e = raises(lambda: m.cloud_use_google_key("Google-Drive", "nonsense", MY_SECRET))
touched = calls()
check(e is not None and settings("Google-Drive") == before and not touched,
      "a malformed ID is refused before anything is touched")

# 9. Back to rclone's shared key.
fresh_log()
done = m.cloud_use_google_key("Google-Drive", "", "")
s = settings("Google-Drive")
check(not s.get("client_id") and not s.get("client_secret"), "the key is taken out again")
check(["signed-in", "Google-Drive", "RCLONE-SHARED", ""] in calls(),
      "it signed in again with rclone's shared key")
check("shared key" in done, "the answer says so")
check(os.path.exists(m.GOOGLE_NOTE), "the note about the wait is back")

# 10. Only Google Drive takes a key.
m.cloud_add("Box", "box", {})
e = raises(lambda: m.cloud_use_google_key("Box", MY_ID, MY_SECRET))
check(e is not None and "not a Google Drive" in e and not settings("Box").get("client_id"),
      "a Box account is not given a Google key")
e = raises(lambda: m.cloud_use_google_key("Nobody", MY_ID, MY_SECRET))
check(e is not None, "an account that isn't there is refused")

# 11. The steps say what was asked for.
steps = m.GOOGLE_KEY_STEPS
for words in ("Enable", "External", "Test users", "Publish app", "7 days",
              "Desktop app", "Create client", "Client ID", "Client secret",
              "hasn't verified", "Advanced"):
    check(words in steps, f"the steps mention {words}")
readme = open(os.path.join(TOP, "README.txt")).read()
check("Faster Google Drive with your own Google key" in readme
      and all(line.strip() in readme for line in steps.splitlines()[2:] if line.strip()),
      "README.txt has the same steps")

print()
if failures:
    print(f"{len(failures)} FAILED:")
    for f in failures:
        print("  " + f)
    sys.exit(1)
print("All Google key checks passed.")
