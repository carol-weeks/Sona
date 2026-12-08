#!/usr/bin/env python3
"""checks/installer-wifi-test.py SONA-FOLDER

The live disc's "Install Sona" step (installer/sona-start-installer.py),
without its window: online at once, no Wi-Fi card, Wi-Fi switched off,
a wrong password, the right one, a network without internet, network names
with colons, and work and school networks. NetworkManager is a stand-in
nmcli (written here, kept in a scratch folder) that follows a made-up
state; nothing on this computer's network is touched."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time

sona = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..")
scratch = tempfile.mkdtemp(prefix="sona-instwifi-")
state_file = os.path.join(scratch, "state.json")
calls_file = os.path.join(scratch, "calls.log")
bindir = os.path.join(scratch, "bin")
os.makedirs(bindir)

STANDIN = r'''
import json, os, sys, time
state_file, calls_file = os.environ["NMCLI_STATE"], os.environ["NMCLI_CALLS"]
st = json.load(open(state_file))
args = sys.argv[1:]
with open(calls_file, "a") as f:
    f.write(json.dumps(["nmcli"] + args) + "\n")
def save():
    json.dump(st, open(state_file, "w"))
def esc(t):
    return t.replace("\\", "\\\\").replace(":", "\\:")
# NetworkManager not answering for the first N calls.
if st.get("nm_down", 0) > 0:
    st["nm_down"] -= 1
    save()
    print("Error: NetworkManager is not running.", file=sys.stderr)
    sys.exit(8)
wait = None
if args[:1] == ["--wait"]:
    wait, args = args[1], args[2:]
profiles = st.setdefault("profiles", {})
if args == ["-t", "-f", "RUNNING", "general"]:
    print("running")
elif args[:4] == ["-t", "-f", "TYPE,STATE", "device"]:
    # A card that only shows after N questions (a USB card, a slow driver).
    if st.get("card_after", 0) > 0:
        st["card_after"] -= 1
        save()
        devices = [d for d in st["devices"] if d[0] != "wifi"]
    else:
        devices = st["devices"]
    for kind, state in devices:
        if kind == "wifi" and st.get("radio") != "on" and state == "disconnected":
            state = "unavailable"
        print(f"{kind}:{state}")
elif args == ["radio", "wifi"]:
    print("enabled" if st.get("radio") == "on" else "disabled")
elif args == ["radio", "wifi", "on"]:
    if not st.get("blocked_elsewhere"):
        st["radio"] = "on"
    save()
elif args[:4] == ["device", "wifi", "rescan", "ssid"]:
    st.setdefault("revealed", [])
    if any(h[0] == args[4] for h in st.get("hidden", [])) and args[4] not in st["revealed"]:
        st["revealed"].append(args[4])
    save()
elif args == ["device", "wifi", "rescan"]:
    st["rescans"] = st.get("rescans", 0) + 1
    save()
elif args[:4] == ["-t", "-f", "SSID,SIGNAL,SECURITY", "device"]:
    if st.get("radio") == "on" and st.get("rescans", 0) >= st.get("needs_rescans", 0):
        for ssid, signal, sec in st["networks"]:
            print(f"{esc(ssid)}:{signal}:{sec}")
        for ssid, signal, sec in st.get("hidden", []):
            print(f"{esc(ssid) if ssid in st.get('revealed', []) else ''}:{signal}:{sec}")
elif args[:5] == ["-t", "-f", "NAME", "connection", "show"]:
    for name in st.get("saved", []):
        print(esc(name))
elif args == ["-t", "networking", "connectivity", "check"]:
    print(st.get("connectivity", "none"))
elif args[:3] == ["connection", "add", "type"]:
    opts = dict(zip(args[2::2], args[3::2]))
    if st.get("add_fails"):
        print("Error: Failed to add connection: something went wrong.", file=sys.stderr)
        sys.exit(1)
    name = opts["con-name"]
    if name in st.get("saved", []):
        print("duplicate name", file=sys.stderr)
        sys.exit(99)
    profiles[name] = {"ssid": opts["ssid"], "hidden": opts.get("802-11-wireless.hidden") == "yes",
                      "kmgmt": opts.get("802-11-wireless-security.key-mgmt"), "psk": None}
    st.setdefault("saved", []).append(name)
    save()
    print(f"Connection '{name}' (abc) successfully added.")
elif args[:3] == ["connection", "edit", "id"]:
    name = args[3]
    for line in sys.stdin.read().splitlines():
        print("nmcli> " + line)       # as the real one: it repeats what it is given
        if line.startswith("set 802-11-wireless-security.psk "):
            value = line[len("set 802-11-wireless-security.psk "):]
            if st.get("edit_rejects"):
                print("Error: failed to set 'psk' property: invalid psk.")
            else:
                profiles[name]["psk"] = value
    save()
elif args[:3] == ["connection", "up", "id"]:
    name = args[3]
    p = profiles[name]
    if st.get("connect_delay"):
        time.sleep(st["connect_delay"])
    if st.get("connect_timeout"):
        print(f"Error: Timeout expired ({wait} seconds)", file=sys.stderr)
        sys.exit(3)
    visible = [n[0] for n in st["networks"]] + [h[0] for h in st.get("hidden", [])
                                                if p["hidden"]]
    if p["ssid"] not in visible:
        print("Error: Connection activation failed: The Wi-Fi network could not be found",
              file=sys.stderr)
        sys.exit(4)
    want = st.get("passwords", {}).get(p["ssid"])
    need_kmgmt = st.get("kmgmt", {}).get(p["ssid"])
    if st.get("sae_wrong_is_not_found") and want is not None and p["psk"] != want:
        print("Error: Connection activation failed: The Wi-Fi network could not be found",
              file=sys.stderr)
        sys.exit(4)
    if (want is not None and p["psk"] != want) or (need_kmgmt and p["kmgmt"] != need_kmgmt):
        print(f"Passwords or encryption keys are required to access the wireless network '{p['ssid']}'.")
        print("Warning: password for '802-11-wireless-security.psk' not given in 'passwd-file' "
              "and nmcli cannot ask without '--ask' option.")
        print("Error: Connection activation failed: Secrets were required, but not provided",
              file=sys.stderr)
        print("Hint: use 'journalctl -xe NM_CONNECTION=abc' to get more details.", file=sys.stderr)
        sys.exit(4)
    st["online"] = st.get("online_after", {}).get(p["ssid"], True)
    st["active"] = name
    save()
    print("Connection successfully activated (D-Bus active path: /x/1)")
elif args[:3] == ["connection", "delete", "id"]:
    st["saved"] = [n for n in st.get("saved", []) if n != args[3]]
    profiles.pop(args[3], None)
    if st.get("active") == args[3]:
        st["active"] = None
        st["online"] = False
    save()
else:
    print("stand-in nmcli: unknown " + repr(args), file=sys.stderr)
    sys.exit(2)
'''
RFKILL = r'''
import json, os, sys
st = json.load(open(os.environ["NMCLI_STATE"]))
with open(os.environ["NMCLI_CALLS"], "a") as f:
    f.write(json.dumps(["rfkill"] + sys.argv[1:]) + "\n")
if sys.argv[1:] == ["unblock", "wifi"]:
    st["blocked_elsewhere"] = False
    json.dump(st, open(os.environ["NMCLI_STATE"], "w"))
'''
with open(os.path.join(bindir, "nmcli"), "w") as f:
    f.write("#!" + sys.executable + "\n" + STANDIN)
os.chmod(os.path.join(bindir, "nmcli"), 0o755)
with open(os.path.join(bindir, "rfkill"), "w") as f:
    f.write("#!" + sys.executable + "\n" + RFKILL)
os.chmod(os.path.join(bindir, "rfkill"), 0o755)
SPD = r'''
import json, os, sys
with open(os.environ["NMCLI_CALLS"], "a") as f:
    f.write(json.dumps(["spd-say"] + sys.argv[1:]) + "\n")
'''
with open(os.path.join(bindir, "spd-say"), "w") as f:
    f.write("#!" + sys.executable + "\n" + SPD)
os.chmod(os.path.join(bindir, "spd-say"), 0o755)
os.environ["XDG_RUNTIME_DIR"] = scratch
os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
os.environ["NMCLI_STATE"] = state_file
os.environ["NMCLI_CALLS"] = calls_file

path = os.path.join(sona, "installer", "sona-start-installer.py")
loader = importlib.machinery.SourceFileLoader("sona_start_installer", path)
spec = importlib.util.spec_from_loader("sona_start_installer", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
m.sleep = lambda s: None


def state():
    return json.load(open(state_file))


m.online = lambda: state().get("online", False)
m.hard_blocked = lambda: state().get("hard_blocked", False)
m.firmware_missing = lambda: state().get("firmware", [])

failures = 0
count = 0


def check(what, ok, detail=""):
    global failures, count
    count += 1
    if not ok:
        failures += 1
        print(f"FAIL: {what} {detail}")


def setup(**kw):
    # The lock a main() before took is let go of (it is held until the
    # program ends, and here the program goes on).
    fd = getattr(m.only_one, "fd", None)
    if fd is not None:
        os.close(fd)
        del m.only_one.fd
    st = {"devices": [["ethernet", "unavailable"], ["wifi", "disconnected"]],
          "radio": "on", "networks": [], "saved": [], "profiles": {}, "online": False}
    st.update(kw)
    json.dump(st, open(state_file, "w"))
    open(calls_file, "w").close()


def calls():
    """What the stand-ins were asked; nmcli's without its own name."""
    return [c[1:] if c[0] == "nmcli" else c
            for c in (json.loads(line) for line in open(calls_file))]


spoken = []


def heard(part):
    return any(part in t for t in spoken)


# 1. Online already: the installer starts at once, and no window.
setup(online=True)
started = []
m.start = lambda argv: started.append(argv) or 0
m.window_main = lambda installer: started.append(["window"]) or 0
m.main([])
setup(online=True)
check("online: installer started at once", started == [["pkexec", "calamares"]], repr(started))
started.clear()
m.main(["stand-in-installer", "--x"])
check("online: the installer command given is used", started == [["stand-in-installer", "--x"]],
      repr(started))

# 2. Offline: the window comes.
setup(online=False)
started.clear()
m.main([])
check("offline: the window opens", started == [["window"]], repr(started))

# 3. No Wi-Fi card.
setup(devices=[["ethernet", "unavailable"]])
nets = m.scan()
check("no card: nothing found", nets == [])
why = m.trouble()
check("no card: said", "no Wi-Fi card" in why, why)

# 4. Wi-Fi switched off (flight mode): switched on, then found.
setup(radio="off", networks=[["Home", 80, "WPA2"]])
spoken.clear()
nets = m.scan(spoken.append)
check("flight mode: said", heard("Wi-Fi was switched off. Switching it on."), repr(spoken))
check("flight mode: switched on", ["radio", "wifi", "on"] in calls())
check("flight mode: found after switching on", [n[0] for n in nets] == ["Home"], repr(nets))

# 5. Networks appear only after a second look (slow card): still found.
setup(networks=[["Slow", 50, "WPA2"]], needs_rescans=2)
nets = m.scan()
check("slow card: found after looking again", [n[0] for n in nets] == ["Slow"], repr(nets))

# 6. Names with colons and backslashes, the same network twice, open ones.
setup(networks=[["Cafe: guest", 30, ""], ["Home\\Net", 40, "WPA2"], ["Home\\Net", 90, "WPA2"],
                ["Work", 70, "WPA2 802.1X"], ["Dash", 20, "--"]])
nets = m.read_networks()
check("colon in a name read whole", ("Cafe: guest", 30, "") in nets, repr(nets))
check("backslash in a name read whole, strongest kept", ("Home\\Net", 90, "WPA2") in nets
      and len([n for n in nets if n[0] == "Home\\Net"]) == 1, repr(nets))
check("strongest first", nets[0][0] == "Home\\Net", repr(nets))
check("-- means open", ("Dash", 20, "") in nets, repr(nets))
check("described: strong, secured", m.describe(("A", 90, "WPA2")) == "A, strong signal, secured")
check("described: open", m.describe(("B", 40, "")) == "B, fair signal, open, no password")
check("described: weak", m.describe(("C", 10, "WPA3")) == "C, weak signal, secured")
check("described: work network", "user name" in m.describe(("W", 70, "WPA2 802.1X")))

# 7. A work or school network, and WEP: not tried, and said why.
setup(networks=[["Work", 70, "WPA2 802.1X"]])
r = m.connect("Work", "WPA2 802.1X", "x")
check("802.1X: not joined", not r.ok and "user name" in r.text, r.text)
check("802.1X: nothing noted down", not any(c[:2] == ["connection", "add"] for c in calls()),
      repr(calls()))
r = m.connect("Old", "WEP", "12345678")
check("WEP: said", not r.ok and "WEP" in r.text, r.text)


def adds():
    return [c for c in calls() if c[:2] == ["connection", "add"]]


# 8. A wrong password: said once, at once, the noted-down network forgotten,
#    and the password on no command line.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"})
r = m.connect("Home", "WPA2", "wrong pass")
check("wrong password: not joined", not r.ok)
check("wrong password: kind is password", r.kind == "password", r.kind)
check("wrong password: said as such", "password was not accepted" in r.text, r.text)
check("wrong password: noted-down network forgotten", state()["saved"] == []
      and state()["profiles"] == {}, repr(state()))
check("password never on a command line",
      not any("wrong pass" in a for c in calls() for a in c), repr(calls()))
check("password given through the editor, then saved",
      ["connection", "edit", "id", "Home"] in calls(), repr(calls()))
check("switched on with no one to ask for another password",
      ["--wait", str(m.CONNECT_WAIT), "connection", "up", "id", "Home"] in calls(), repr(calls()))

# 8b. Too short for WPA: said before trying.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"})
r = m.connect("Home", "WPA2", "short")
check("too short: said, nothing tried", r.kind == "password" and "8 to 63" in r.text
      and adds() == [], r.text)
setup(networks=[["Home", 80, "WPA2"]], edit_rejects=True)
r = m.connect("Home", "WPA2", "x" * 10)
check("editor turns it down: said, forgotten", r.kind == "password"
      and state()["saved"] == [], r.text)

# 9. A network saved before is kept; this try gets a name of its own.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"}, saved=["Home"])
r = m.connect("Home", "WPA2", "wrong pass")
check("a network saved before is kept", state()["saved"] == ["Home"], repr(state()))
check("this try had its own name", adds() and adds()[0][adds()[0].index("con-name") + 1]
      == "Home (2)", repr(adds()))

# 10. The right password: joined, and the internet works; it is kept.
setup(networks=[["Home: 5G", 80, "WPA2"]], passwords={"Home: 5G": "right one"})
r = m.connect("Home: 5G", "WPA2", "right one")
check("right password: joined", r.ok and r.kind == "ok", r.text)
check("right password: said", r.text == "Connected to Home: 5G. The internet works.", r.text)
check("right password: kept, password and all, for the new computer",
      state()["profiles"].get("Home: 5G", {}).get("psk") == "right one", repr(state()))
check("WPA2: wpa-psk", "wpa-psk" in adds()[0], repr(adds()))

# 10b. WPA3 only: SAE. Mixed WPA2/WPA3: wpa-psk. Enhanced open: owe.
setup(networks=[["New", 80, "WPA3"]], passwords={"New": "pw3 secret"}, kmgmt={"New": "sae"})
r = m.connect("New", "WPA3", "pw3 secret")
check("WPA3 only: joined with sae", r.ok and "sae" in adds()[0], repr(adds()))
# What the real NetworkManager says of a wrong WPA3 password: "could not be
# found", though the network is right there.
setup(networks=[["New", 80, "WPA3"]], passwords={"New": "pw3 secret"}, kmgmt={"New": "sae"},
      sae_wrong_is_not_found=True)
r = m.connect("New", "WPA3", "wrong pw3")
check("WPA3, wrong password: said as a password, not as gone", r.kind == "password"
      and "password was not accepted" in r.text, r.text)
setup(networks=[["Mixed", 80, "WPA2 WPA3"]], passwords={"Mixed": "pw3 secret"})
m.connect("Mixed", "WPA2 WPA3", "pw3 secret")
check("WPA2/WPA3 mixed: wpa-psk", "wpa-psk" in adds()[0], repr(adds()))
setup(networks=[["Lib", 80, "OWE"]])
r = m.connect("Lib", "OWE", None)
check("enhanced open: no password asked, owe", r.ok and "owe" in adds()[0], repr(adds()))
check("enhanced open: described as open", "open, no password" in m.describe(("Lib", 80, "OWE")))

# 11. An open network: no security at all.
setup(networks=[["Library", 60, ""]])
r = m.connect("Library", "", None)
check("open network: joined", r.ok, r.text)
check("open network: no key management", not any("802-11-wireless-security.key-mgmt" in c
                                                  for c in adds()), repr(adds()))
check("open network: no editor", not any(c[:2] == ["connection", "edit"] for c in calls()))

# 11b. A secured network without a password: asked for, nothing tried.
setup(networks=[["Home", 80, "WPA2"]])
r = m.connect("Home", "WPA2", None)
check("no password: asked for", r.kind == "password" and "needs a password" in r.text, r.text)

# 12. Joined, but no internet through it.
setup(networks=[["Hotel", 60, ""]], online_after={"Hotel": False})
r = m.connect("Hotel", "", None)
check("no internet: not taken as done", not r.ok and r.kind == "other")
check("no internet: said apart from a wrong password",
      "can't be reached" in r.text and "password" not in r.text, r.text)
check("no internet: forgotten again", state()["saved"] == [], repr(state()))

# 13. A network gone out of range meanwhile.
setup(networks=[])
r = m.connect("Gone", "WPA2", "password1")
check("gone: said", not r.ok and "can't be found any more" in r.text, r.text)
check("gone: forgotten", state()["saved"] == [], repr(state()))

# 13b. A network whose name has the words the window looks out for: the
#      window goes by the kind, not the words.
setup(networks=[["password called", 60, ""]], online_after={"password called": False})
r = m.connect("password called", "", None)
check("a name with 'password' in it: kind still other", r.kind == "other", r.kind)

# 13c. Called off while joining: nmcli stopped, the network forgotten.
setup(networks=[["Slow", 60, "WPA2"]], passwords={"Slow": "password1"}, connect_delay=3)
job = m.Job()
box = []
import threading
t = threading.Thread(target=lambda: box.append(m.connect("Slow", "WPA2", "password1", job=job)))
t.start()
for _ in range(50):
    if job.proc is not None:
        break
    time.sleep(0.1)
time.sleep(0.5)
began = time.monotonic()
job.cancel()
t.join(10)
check("called off: stops at once", time.monotonic() - began < 3, str(time.monotonic() - began))
check("called off: not joined", box and not box[0].ok, repr(box))
check("called off: the network forgotten", state()["saved"] == [], repr(state()))

# 14. Why a card finds nothing.
setup(devices=[["wifi", "unavailable"]], hard_blocked=True)
check("switched off by a key: said", "switch on its side" in m.trouble(), m.trouble())
setup(devices=[["wifi", "unavailable"]], firmware=["rtw89/rtw8922a_fw.bin"])
check("missing firmware: named", "rtw89/rtw8922a_fw.bin" in m.trouble(), m.trouble())
setup(devices=[["wifi", "unavailable"]])
check("unusable card: said", "can't be used" in m.trouble(), m.trouble())
setup(devices=[["wifi", "disconnected"]])
check("no networks in range: said", "No Wi-Fi networks found" in m.trouble(), m.trouble())

# 15. NetworkManager not answering for a moment: waited for, and said.
setup(nm_down=3, networks=[["Home", 80, "WPA2"]])
spoken.clear()
nets = m.scan(spoken.append)
check("NetworkManager slow: still found", [n[0] for n in nets] == ["Home"], repr(nets))
check("NetworkManager slow: the wait is said, with how long",
      heard("isn't answering yet. Waiting for it, up to 10 seconds"), repr(spoken))

# 16. NetworkManager not answering at all: said as such, not as "no card".
setup(nm_down=1000, networks=[["Home", 80, "WPA2"]])
nets = m.scan()
why = m.trouble()
check("NetworkManager down: nothing found", nets == [])
check("NetworkManager down: said, not taken for no card",
      "isn't answering" in why and "no Wi-Fi card" not in why, why)
setup(nm_down=1000, networks=[["Home", 80, "WPA2"]])
r = m.connect("Home", "WPA2", "password1")
check("NetworkManager down while joining: said", not r.ok and "isn't answering" in r.text, r.text)

# 17. A card that shows only after some seconds (USB, a slow driver).
setup(card_after=3, networks=[["Home", 80, "WPA2"]])
spoken.clear()
nets = m.scan(spoken.append)
check("slow card: found", [n[0] for n in nets] == ["Home"], repr(nets))
check("slow card: the wait is said", heard("Waiting for a Wi-Fi card, up to 10 seconds"),
      repr(spoken))

# 18. Wi-Fi soft-blocked by another program: rfkill unblocks it.
setup(radio="off", blocked_elsewhere=True, networks=[["Home", 80, "WPA2"]])
nets = m.scan()
check("soft block: rfkill asked", ["rfkill", "unblock", "wifi"] in calls(), repr(calls()))
check("soft block: found after", [n[0] for n in nets] == ["Home"], repr(nets))

# 19. No networks after the first look: looked again, and said.
setup(networks=[["Late", 50, "WPA2"]], needs_rescans=2)
spoken.clear()
nets = m.scan(spoken.append)
check("none at first: the second look is said",
      heard("No networks yet. Looking again, up to ten seconds more."), repr(spoken))
setup(networks=[])
check("none at all: nothing", m.scan() == [])
check("none at all: said, with Other network", "Other network" in m.trouble(), m.trouble())

# 20. A hidden network: noted down as hidden, looked for by its name.
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "password1"})
check("hidden networks are not listed by an empty name", m.read_networks() == [])
r = m.connect("Secret", "hidden", "password1")
check("hidden: joined", r.ok, r.text)
check("hidden: looked for by its name first", ["device", "wifi", "rescan", "ssid", "Secret"]
      in calls(), repr(calls()))
check("hidden: noted down as hidden", "802-11-wireless.hidden" in adds()[0], repr(adds()))
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "password1"})
r = m.connect("Secrit", "hidden", "password1")
check("hidden, wrong name: said, kind name", not r.ok and r.kind == "name"
      and "No network called Secrit" in r.text, r.text)
setup(hidden=[["Open Secret", 60, ""]])
r = m.connect("Open Secret", "hidden", None)
check("hidden, open: joined without a password", r.ok, r.text)
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "password1"})
r = m.connect("Secret", "hidden", "nopenope")
check("hidden, wrong password: said", not r.ok and r.kind == "password", r.text)

# 21. A join that takes too long.
setup(networks=[["Far", 10, "WPA2"]], connect_timeout=True)
r = m.connect("Far", "WPA2", "password1")
check("too long: said", not r.ok and "took too long" in r.text, r.text)
check("too long: forgotten", state()["saved"] == [])

# 22. A sign-in page (captive portal).
setup(networks=[["Hotel", 60, ""]], online_after={"Hotel": False}, connectivity="portal")
r = m.connect("Hotel", "", None)
check("portal: said", not r.ok and "sign in on a web page" in r.text, r.text)

# 23. Every wait while joining is said, with how long.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "password1"})
spoken.clear()
m.connect("Home", "WPA2", "password1", spoken.append)
check("joining: said with how long", heard(f"Joining Home. This can take up to {m.CONNECT_WAIT} "
                                           "seconds."), repr(spoken))
check("waiting for the internet: said with how long",
      heard(f"Waiting for the internet, up to {m.ONLINE_TURNS * 2} seconds."), repr(spoken))

# 24. More than one Wi-Fi card: the one that works counts.
setup(devices=[["wifi", "unavailable"], ["wifi", "disconnected"]], networks=[["Home", 80, "WPA2"]])
check("two cards: the usable one counts", m.wifi_state() == "disconnected", m.wifi_state())

# 25. Only one copy at a time.
import subprocess as sp
holder = sp.Popen([sys.executable, "-c", (
    "import fcntl, os, sys, time; fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600); "
    "fcntl.flock(fd, fcntl.LOCK_EX); print('held', flush=True); time.sleep(30)"),
    os.path.join(scratch, f"sona-start-installer-{os.getuid()}.lock")], stdout=sp.PIPE, text=True)
holder.stdout.readline()
setup(online=False)
started.clear()
code = m.main([])
check("second copy: no window, no installer", started == [] and code == 0, repr(started))
check("second copy: says it is already open",
      any("already open" in " ".join(c) for c in calls()), repr(calls()))
holder.kill()
holder.wait()

# 26. The internet check itself: a real web request with the certificate
#     checked, never longer than its deadline (here against addresses that
#     go nowhere, so nothing leaves this computer).
fresh = importlib.util.module_from_spec(spec)
loader.exec_module(fresh)
fresh.CHECK_URLS = ("https://127.0.0.1:9/", "https://[::1]:9/")
fresh.ONLINE_DEADLINE = 3
began = time.monotonic()
check("online check: nothing there, no", fresh.online() is False)
check("online check: within its deadline", time.monotonic() - began < 4,
      str(time.monotonic() - began))

print(f"installer Wi-Fi: {count - failures} of {count} checks passed")
sys.exit(1 if failures else 0)
