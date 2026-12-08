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
import json, os, sys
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
ask = False
if args[:1] == ["--ask"]:
    ask, args = True, args[1:]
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
    # A directed look: a hidden network that answers to that name shows.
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
elif args[:3] == ["device", "wifi", "connect"]:
    name = args[3]
    hidden = args[4:] == ["hidden", "yes"]
    if len(args) > 4 and not hidden:
        print("password on the command line", file=sys.stderr)
        sys.exit(99)
    if ask:
        # What the real nmcli prints when it asks, on its output.
        print(f"Passwords or encryption keys are required to access the wireless network '{name}'.")
        print("Password (802-11-wireless-security.psk): ", end="", flush=True)
    password = sys.stdin.readline().rstrip("\n") if ask else None
    if st.get("connect_delay"):
        import time
        time.sleep(st["connect_delay"])
    if st.get("connect_timeout"):
        print(f"Error: Timeout {wait} sec expired.")
        sys.exit(3)
    st.setdefault("saved", [])
    if name not in st["saved"]:
        st["saved"].append(name)
    # As the real nmcli: a hidden network only once a directed look found it.
    names = [n[0] for n in st["networks"]] + [n for n in st.get("revealed", [])]
    if name not in names:
        save()
        print(f"Error: No network with SSID '{name}' found.", file=sys.stderr)
        sys.exit(10)
    want = st.get("passwords", {}).get(name)
    if want is not None and password != want and st.get("asks_again"):
        # What the real nmcli does with a wrong password and --ask: asks
        # again (reading nothing more), until its time is up.
        save()
        import time
        for _ in range(int(wait or 45)):
            print(f"Passwords or encryption keys are required to access the wireless network '{name}'.",
                  flush=True)
            print("Password (802-11-wireless-security.psk): ", flush=True)
            time.sleep(0.2)
        print(f"Error: Timeout {wait} sec expired.", file=sys.stderr)
        sys.exit(3)
    if want is not None and password != want:
        save()
        print("Error: Connection activation failed: Secrets were required, but not provided.",
              file=sys.stderr)
        sys.exit(4)
    st["online"] = st.get("online_after", {}).get(name, True)
    save()
    print("Device 'wlan0' successfully activated with 'abc'.")
elif args[:3] == ["connection", "delete", "id"]:
    st["saved"] = [n for n in st.get("saved", []) if n != args[3]]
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
    st = {"devices": [["ethernet", "unavailable"], ["wifi", "disconnected"]],
          "radio": "on", "networks": [], "saved": [], "online": False}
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

# 7. A work or school network: not tried, and said why.
setup(networks=[["Work", 70, "WPA2 802.1X"]])
ok, said = m.connect("Work", "WPA2 802.1X", "x")
check("802.1X: not joined", not ok and "user name" in said, said)
check("802.1X: nmcli not asked to connect",
      not any(c[:1] == ["--wait"] for c in calls()), repr(calls()))

# 8. A wrong password: said so, the half-made connection forgotten, and the
#    password never on a command line.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"})
ok, said = m.connect("Home", "WPA2", "wrong")
check("wrong password: not joined", not ok)
check("wrong password: said as such", "password was not accepted" in said, said)
check("wrong password: connection forgotten", "Home" not in state()["saved"], repr(state()))
check("password never on a command line",
      not any("wrong" in a for c in calls() for a in c), repr(calls()))

# 8b. The way the real nmcli answers a wrong password with --ask: it asks
#     again and again until its time is up. Stopped at the second question.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"}, asks_again=True)
began = time.monotonic()
ok, said = m.connect("Home", "WPA2", "wrong")
check("asked again: wrong password said", not ok and "password was not accepted" in said, said)
check("asked again: stopped at once, not after the whole wait", time.monotonic() - began < 10,
      str(time.monotonic() - began))
check("asked again: connection forgotten", "Home" not in state()["saved"], repr(state()))

# 9. A network saved before is not forgotten after a failed try.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "right one"}, saved=["Home"])
m.connect("Home", "WPA2", "wrong")
check("a network saved before is kept", "Home" in state()["saved"])

# 10. The right password: joined, and the internet works.
setup(networks=[["Home: 5G", 80, "WPA2"]], passwords={"Home: 5G": "right one"})
ok, said = m.connect("Home: 5G", "WPA2", "right one")
check("right password: joined", ok, said)
check("right password: said", said == "Connected to Home: 5G. The internet works.", said)
check("right password: through nmcli's question",
      ["--wait", str(m.CONNECT_WAIT), "--ask", "device", "wifi", "connect", "Home: 5G"] in calls(),
      repr(calls()))

# 11. An open network.
setup(networks=[["Library", 60, ""]])
ok, said = m.connect("Library", "", None)
check("open network: joined", ok, said)

# 12. Joined, but no internet through it (a sign-in page, say).
setup(networks=[["Hotel", 60, ""]], online_after={"Hotel": False})
ok, said = m.connect("Hotel", "", None)
check("no internet: not taken as done", not ok)
check("no internet: said apart from a wrong password",
      "can't be reached" in said and "password" not in said, said)

# 13. A network gone out of range meanwhile.
setup(networks=[])
ok, said = m.connect("Gone", "WPA2", "pw")
check("gone: said", not ok and "can't be found any more" in said, said)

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
ok, text = m.connect("Home", "WPA2", "pw")
check("NetworkManager down while joining: said", not ok and "isn't answering" in text, text)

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

# 20. A hidden network: found by its name, with "hidden yes".
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "pw1"})
check("hidden networks are not listed by an empty name", m.read_networks() == [])
ok, text = m.connect("Secret", "hidden", "pw1")
check("hidden: joined", ok, text)
check("hidden: looked for by its name first", ["device", "wifi", "rescan", "ssid", "Secret"]
      in calls(), repr(calls()))
check("hidden: asked for with hidden yes",
      ["--wait", str(m.CONNECT_WAIT), "--ask", "device", "wifi", "connect", "Secret", "hidden",
       "yes"] in calls(), repr(calls()))
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "pw1"})
ok, text = m.connect("Secrit", "hidden", "pw1")
check("hidden, wrong name: said", not ok and "No network called Secrit" in text, text)
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "pw1"})
ok, text = m.connect("Secret", "hidden", None)
check("hidden, no password: asked for", not ok and "needs a password" in text, text)
setup(hidden=[["Secret", 60, "WPA2"]], passwords={"Secret": "pw1"})
ok, text = m.connect("Secret", "hidden", "nope")
check("hidden, wrong password: said", not ok and "password was not accepted" in text, text)

# 21. A join that takes too long.
setup(networks=[["Far", 10, "WPA2"]], connect_timeout=True)
ok, text = m.connect("Far", "WPA2", "pw")
check("too long: said, not as a wrong password",
      not ok and "took too long" in text and "not accepted" not in text, text)
check("too long: the half-made connection forgotten or never made", "Far" not in state()["saved"])

# 22. A sign-in page (captive portal).
setup(networks=[["Hotel", 60, ""]], online_after={"Hotel": False}, connectivity="portal")
ok, text = m.connect("Hotel", "", None)
check("portal: said", not ok and "sign in on a web page" in text, text)

# 23. Every wait while joining is said, with how long.
setup(networks=[["Home", 80, "WPA2"]], passwords={"Home": "pw"})
spoken.clear()
m.connect("Home", "WPA2", "pw", spoken.append)
check("joining: said with how long", heard(f"Joining Home. This can take up to {m.CONNECT_WAIT} "
                                           "seconds."), repr(spoken))
check("waiting for the internet: said with how long",
      heard(f"Waiting for the internet, up to {m.ONLINE_TURNS * 2} seconds."), repr(spoken))

print(f"installer Wi-Fi: {count - failures} of {count} checks passed")
sys.exit(1 if failures else 0)
