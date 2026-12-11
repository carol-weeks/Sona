#!/usr/bin/env python3
"""Sona Bluetooth Pairing (Carol Weeks's sona-bt-pair, bt-pair.nix): its
pairing helper against a made-up Bluetooth service, on a message bus of the
test's own. No Bluetooth, no window, no sound.

    python3 checks/bt-pair-test.py SONA-FOLDER SONA-BT-PAIR-PACKAGE

A private dbus-daemon stands in for the system bus (DBUS_SYSTEM_BUS_ADDRESS
points at it), this file is a made-up BlueZ on it (org.bluez: the agent
manager, devices and their properties), and the helper runs in a second
process as it does at login, with its question windows replaced by
answers written in this test. Then the questions Bluetooth asks are put to
it and the test checks what it says aloud, what it answers, and that a
device said yes to is trusted once paired.

The helper's own source is Carol's; what is checked is how Sona uses it:
that it registers as the one pairing agent, asks before anything pairs,
says the code digit by digit, refuses on no, and trusts on yes.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

AGENT = "/org/sona/btpair"


def agent_main(package):
    """The helper, as at login, with scripted answers instead of windows."""
    import importlib.machinery
    import importlib.util
    sys.path.insert(0, os.path.join(package, "lib", "sona-bt-pair"))
    path = os.path.join(package, "bin", ".sona-bt-pair-wrapped")
    loader = importlib.machinery.SourceFileLoader("sona_bt_pair", path)
    spec = importlib.util.spec_from_loader("sona_bt_pair", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    from gi.repository import Gio, GLib

    answers = json.loads(os.environ["BT_TEST_ANSWERS"])

    def out(kind, **kw):
        print(json.dumps(dict(kind=kind, **kw)), flush=True)

    mod.say = lambda text: out("said", text=text)

    class Asker:
        def close(self):
            out("closed")

        def yes_no(self, title, text, spoken, on_answer):
            mod.say(spoken)
            out("asked", title=title, text=text)
            a = answers.pop(0)
            GLib.idle_add(lambda: on_answer(a == "yes") and False)

        def ask_text(self, title, text, spoken, default, digits_only, on_answer):
            mod.say(spoken)
            out("asked", title=title, text=text, default=default)
            a = answers.pop(0)
            GLib.idle_add(lambda: on_answer(default if a == "default" else a) and False)

        def info(self, title, text, spoken):
            mod.say(spoken)
            out("shown", title=title, text=text)

    mod.Asker = Asker
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    agent = mod.Agent(bus)
    agent.start()
    out("ready")
    GLib.MainLoop().run()


BLUEZ_XML = """
<node>
  <interface name="org.bluez.AgentManager1">
    <method name="RegisterAgent"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
    <method name="RequestDefaultAgent"><arg type="o" direction="in"/></method>
    <method name="UnregisterAgent"><arg type="o" direction="in"/></method>
  </interface>
  <interface name="org.freedesktop.DBus.Properties">
    <method name="Get"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
    <method name="GetAll"><arg type="s" direction="in"/><arg type="a{sv}" direction="out"/></method>
    <method name="Set"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/></method>
  </interface>
</node>
"""


def main():
    if sys.argv[1] == "--agent":
        agent_main(sys.argv[2])
        return
    package = sys.argv[2]
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    failures = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            failures.append(what)

    tmp = tempfile.mkdtemp(prefix="bt")
    conf = os.path.join(tmp, "bus.conf")
    with open(conf, "w") as f:
        f.write(f"""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path={tmp}/bus</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/>
<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>
""")
    daemon = subprocess.Popen(["dbus-daemon", "--nofork", "--config-file", conf])
    address = f"unix:path={tmp}/bus"
    for _ in range(100):
        if os.path.exists(f"{tmp}/bus"):
            break
        time.sleep(0.05)
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = address
    agent = None
    try:
        bus = Gio.DBusConnection.new_for_address_sync(
            address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        node = Gio.DBusNodeInfo.new_for_xml(BLUEZ_XML)
        ifaces = {i.name: i for i in node.interfaces}
        registered = []
        devices = {
            "/org/bluez/hci0/dev_1": {"Alias": "Test Phone", "Paired": False, "Trusted": False},
            "/org/bluez/hci0/dev_2": {"Alias": "Stranger", "Paired": False, "Trusted": False},
            "/org/bluez/hci0/dev_3": {"Alias": "Unknown Speaker", "Paired": False,
                                      "Trusted": False},
            "/org/bluez/hci0/dev_4": {"Alias": "Old Headset", "Paired": False, "Trusted": False},
        }
        sets = []

        def variant(v):
            return GLib.Variant("b", v) if isinstance(v, bool) else GLib.Variant("s", v)

        def on_manager(_c, _s, _p, _i, method, params, inv):
            registered.append((method, params.unpack()))
            inv.return_value(None)

        def on_props(_c, _s, path, _i, method, params, inv):
            props = devices[path]
            if method == "GetAll":
                inv.return_value(GLib.Variant("(a{sv})", ({k: variant(v)
                                                           for k, v in props.items()},)))
            elif method == "Get":
                inv.return_value(GLib.Variant("(v)", (variant(props[params[1]]),)))
            else:
                _iface, name, value = params.unpack()
                props[name] = value
                sets.append((path, name, value))
                inv.return_value(None)

        bus.register_object("/org/bluez", ifaces["org.bluez.AgentManager1"],
                            on_manager, None, None)
        for path in devices:
            bus.register_object(path, ifaces["org.freedesktop.DBus.Properties"],
                                on_props, None, None)

        answers = ["yes", "no", "no", "default", "123"]
        env = dict(os.environ, BT_TEST_ANSWERS=json.dumps(answers),
                   SONA_BT_TEST="1", DISPLAY="", WAYLAND_DISPLAY="")
        agent = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--agent", package],
                                 stdout=subprocess.PIPE, env=env)
        events = []

        pending = [b""]

        def on_line(fd, _cond):
            # Read what is there, not a line: a buffered reader keeps the
            # lines after the first, and the watch is not called again.
            chunk = os.read(fd, 65536)
            if not chunk:
                return False
            pending[0] += chunk
            *lines, pending[0] = pending[0].split(b"\n")
            for line in lines:
                try:
                    events.append(json.loads(line))
                except ValueError:
                    pass
            return True
        GLib.io_add_watch(agent.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP, on_line)
        # Only now: the helper waits for org.bluez to appear, then registers.
        Gio.bus_own_name_on_connection(bus, "org.bluez", Gio.BusNameOwnerFlags.NONE,
                                       None, None)
        ctx = GLib.MainContext.default()

        def pump(until, seconds=10):
            end = time.time() + seconds
            while time.time() < end and not until():
                ctx.iteration(False)
                time.sleep(0.01)
            return until()

        pump(lambda: len(registered) >= 2)
        check(("RegisterAgent", (AGENT, "KeyboardDisplay")) in registered,
              "registers as a KeyboardDisplay pairing agent")
        check(("RequestDefaultAgent", (AGENT,)) in registered,
              "asks to be the default agent, so pairing from Sona Manager comes to it")

        def ask(method, sig, args):
            result = {}

            def done(c, res):
                try:
                    result["value"] = c.call_finish(res).unpack()
                except GLib.Error as e:
                    result["error"] = e.message
            bus.call(agent_name[0], AGENT, "org.bluez.Agent1", method,
                     GLib.Variant(sig, args), None, Gio.DBusCallFlags.NONE, 10000, None, done)
            pump(lambda: result)
            # What it said comes on its own pipe; give it a moment.
            pump(lambda: False, 0.3)
            return result

        # The helper's own name on the bus, to call it.
        agent_name = [None]

        def find_agent():
            names = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                  "org.freedesktop.DBus", "ListNames", None, None,
                                  Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
            mine = bus.get_unique_name()
            others = [n for n in names if n.startswith(":") and n != mine]
            agent_name[0] = others[0] if others else None
            return agent_name[0]
        pump(find_agent)

        def said(after):
            return " ".join(e["text"] for e in events[after:] if e["kind"] == "said")

        n = len(events)
        r = ask("RequestConfirmation", "(ou)", ("/org/bluez/hci0/dev_1", 123456))
        check("error" not in r, "yes to a code: the pairing goes on")
        check("Test Phone" in said(n) and "1 2 3 4 5 6" in said(n),
              "the device's name and its code, digit by digit, are said aloud")
        check(any(e["kind"] == "asked" and "Code: 123456" in e["text"] for e in events[n:]),
              "the code is in the question window too")
        check(not any(s[1] == "Trusted" for s in sets), "not trusted before it is paired")
        n = len(events)
        bus.emit_signal(None, "/org/bluez/hci0/dev_1", "org.freedesktop.DBus.Properties",
                        "PropertiesChanged",
                        GLib.Variant("(sa{sv}as)", ("org.bluez.Device1",
                                                    {"Paired": GLib.Variant("b", True)}, [])))
        pump(lambda: any(s[:2] == ("/org/bluez/hci0/dev_1", "Trusted") for s in sets))
        check(("/org/bluez/hci0/dev_1", "Trusted", True) in sets,
              "once paired, a device said yes to is trusted, so it reconnects by itself")
        pump(lambda: "Paired with Test Phone" in said(n), 3)
        check("Paired with Test Phone" in said(n), "says that it is paired")

        n = len(events)
        r = ask("RequestConfirmation", "(ou)", ("/org/bluez/hci0/dev_2", 42))
        check("Rejected" in r.get("error", ""), "no to a code: Bluetooth is told it is refused")
        check("0 0 0 0 4 2" in said(n), "a short code is said with its six digits")
        check(not any(s[0] == "/org/bluez/hci0/dev_2" for s in sets),
              "a refused device is not trusted")

        n = len(events)
        r = ask("AuthorizeService", "(os)", ("/org/bluez/hci0/dev_1",
                                             "0000110b-0000-1000-8000-00805f9b34fb"))
        check("error" not in r and not any(e["kind"] == "asked" for e in events[n:]),
              "a trusted device connects without a question")
        n = len(events)
        r = ask("AuthorizeService", "(os)", ("/org/bluez/hci0/dev_3",
                                             "0000110b-0000-1000-8000-00805f9b34fb"))
        check(any(e["kind"] == "asked" for e in events[n:]),
              "an unknown device asks before it connects")
        check("Rejected" in r.get("error", ""), "and is refused on no")

        n = len(events)
        r = ask("RequestPinCode", "(o)", ("/org/bluez/hci0/dev_4",))
        check(r.get("value") == ("0000",), "a headset that needs a code gets 0000 on Enter")
        check("0 0 0 0" in said(n), "the 0000 offered is said aloud")
        r = ask("RequestPasskey", "(o)", ("/org/bluez/hci0/dev_4",))
        check(r.get("value") == (123,), "a typed number code is passed on as a number")

        n = len(events)
        r = ask("Cancel", "()", ())
        pump(lambda: "cancelled" in said(n), 3)
        check("cancelled" in said(n), "a pairing cancelled by the device is said aloud")
    finally:
        if agent is not None:
            agent.terminate()
            agent.wait(5)
        daemon.terminate()
        daemon.wait(5)

    if failures:
        print(f"{len(failures)} failed.")
        sys.exit(1)
    print("Sona Bluetooth Pairing: all passed.")


if __name__ == "__main__":
    main()
