#!/usr/bin/env python3
"""A stand-in for Antigravity (agy 1.5.13), for testing the Antigravity
Window (sona-tools/sona-antigravity) without an account, a network or a
real model.

    agy acp [flags]             the Agent Client Protocol server: JSON-RPC, a
                                line of JSON each way, in the shapes the real
                                one uses (initialize, session/new and the
                                rest copied from real runs of agy 1.5.13)
    agy acp --login             signing in from a terminal (does nothing)
    agy -p PROMPT ...           suggested follow-ups, as print mode's JSON
    agy mcp list|add|remove|enable|disable
    agy plugin list --json|install|uninstall|enable|disable|import
    agy agents, agy changelog, agy remote-control status|start|stop

What it does depends on words in the message it is sent (see turn()), and
on words in the file $STANDIN_SCENE_FILE. Everything it is asked and told
is written to $STANDIN_LOG, a line of JSON each. Tool servers and plugins
are kept in $STANDIN_STATE (a JSON file). It reads and writes no other
file, and runs nothing."""

import json
import os
import sys
import threading
import time

LOG = os.environ.get("STANDIN_LOG", "/dev/null")
SCENE = os.environ.get("STANDIN_SCENE_FILE", "")
STATE = os.environ.get("STANDIN_STATE", "")
args = sys.argv[1:]
lock = threading.Lock()


def log(kind, **more):
    with lock, open(LOG, "a") as f:
        f.write(json.dumps({"what": kind, "pid": os.getpid(), **more}) + "\n")


def scene():
    try:
        return open(SCENE).read().split()
    except OSError:
        return []


def state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {"mcp": {}, "plugins": {}}


def keep(data):
    if STATE:
        with open(STATE, "w") as f:
            json.dump(data, f)


def out(obj):
    with lock:
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()


log("start", args=args, cwd=os.getcwd(), speech_off=os.environ.get("SONA_AGENT_SPEECH_OFF"))

# ---------- the commands that are not the ACP server ----------

if args[:1] == ["-p"]:
    log("suggest", asked=args[1][-400:], args=args[2:], cwd=os.getcwd())
    if "nosuggest" in scene():
        sys.exit(1)
    print(json.dumps({"conversation_id": "ses-suggest", "status": "SUCCESS",
                      "response": "1. Show me the file_names\n- \"Run the tests\"\n"
                                  "Explain the last step\nA fourth one\n"}))
    sys.exit(0)

if args[:1] == ["mcp"]:
    data = state()
    servers = data.setdefault("mcp", {})
    what = args[1:2]
    if what == ["list"]:
        if not servers:
            print("No MCP servers configured.")
        else:
            print("NAME  TYPE   STATUS   COMMAND/URL")
            for name, s in servers.items():
                print(f"{name}  {s['type']}  {'enabled' if s['on'] else 'disabled'}  {s['where']}")
    elif what == ["add"]:
        rest, header = args[2:], None
        if rest[:1] == ["--header"]:
            header, rest = rest[1], rest[2:]
        name, command = rest[0], [w for w in rest[1:] if w != "--"]
        kind = "http" if command[0].startswith("http") else "stdio"
        servers[name] = {"type": kind, "on": True, "where": " ".join(command),
                         "header": header}
        print(f'Added MCP server "{name}" ({kind})')
    elif what in (["enable"], ["disable"]):
        if args[2] in servers:
            servers[args[2]]["on"] = what == ["enable"]
        print(f'{what[0].capitalize()}d MCP server "{args[2]}"')
    elif what == ["remove"]:
        servers.pop(args[2], None)
        print(f'Removed MCP server "{args[2]}"')
    keep(data)
    log("mcp", args=args[1:])
    sys.exit(0)

if args[:1] in (["plugin"], ["plugins"]):
    data = state()
    found = data.setdefault("plugins", {})
    what = args[1:2]
    if what == ["list"]:
        print(json.dumps([{"name": n, "enabled": p["on"], "source": "antigravity",
                           "path": "/plugins/" + n} for n, p in found.items()], indent=2))
    elif what == ["install"]:
        name = os.path.basename(args[2].rstrip("/")).split("@")[0]
        found[name] = {"on": True}
        print(f"  [ok]    {name}\n          Installed to /plugins/{name}")
    elif what in (["enable"], ["disable"]):
        if args[2] in found:
            found[args[2]]["on"] = what == ["enable"]
    elif what == ["uninstall"]:
        found.pop(args[2], None)
        print(f'Uninstalled plugin "{args[2]}"')
    elif what == ["import"]:
        found["from-" + args[2]] = {"on": True}
        print(f"Imported 1 plugin from {args[2]}")
    keep(data)
    log("plugin", args=args[1:])
    sys.exit(0)

if args[:1] in (["agents"], ["agent"]):
    print("Available agents:\n- code-auditor: Audits code for security problems\n"
          "- tidy: Keeps the code tidy")
    sys.exit(0)

if args[:1] == ["changelog"]:
    print("1.5.13:\n· Added the stand-in's release notes.")
    sys.exit(0)

if args[:1] == ["remote-control"]:
    print({"status": "Remote control is not running.", "start": "Remote control started.",
           "stop": "Remote control stopped."}.get(args[1], "?"))
    sys.exit(0)

if args[:1] != ["acp"]:
    sys.stderr.write("The stand-in only knows acp, -p, mcp, plugin, agents, changelog and "
                     "remote-control.\n")
    sys.exit(2)

if "--login" in args:
    print("Signed in (stand-in).")
    sys.exit(0)

# ---------- the ACP server ----------

MODELS = [("gemini-3.1-pro", "Gemini 3.1 Pro"), ("gemini-3.8-flash", "Gemini 3.8 Flash")]
LEVELS = {"gemini-3.1-pro": ["low", "high"], "gemini-3.8-flash": ["low", "medium", "high"]}
MODES = [("default", "Default", "Ask before edits and commands, per your permission settings."),
         ("accept-edits", "Accept edits", "Approve file edits in the workspace without asking."),
         ("plan", "Plan", "Plan carefully before executing a task.")]
OLD = {"ses-old-1": {"title": "fix the build", "cwd": os.path.expanduser("~"),
                     "updatedAt": "2026-12-06T10:00:00Z",
                     "said": [("user", "fix the "), ("user", "build"),
                              ("agent", "The build is **fixed**.")]},
       "ses-old-2": {"title": "write a poem", "cwd": "/", "updatedAt": "2026-12-05T10:00:00Z",
                     "said": [("user", "write a poem"), ("agent", "Roses are red.")]},
       "ses-suggest": {"title": "You suggest what a person might say next to an AI assistant",
                       "cwd": "/tmp", "updatedAt": "2026-12-07T10:00:00Z", "said": []}}
st = {"authed": "notsignedin" not in scene(), "sessions": {}, "count": 0,
      "cancel": threading.Event(), "turn": None}
answers = {}
calls = [100]


def options(session):
    s = st["sessions"][session]
    return [{"id": "model", "name": "Model", "category": "model", "type": "select",
             "currentValue": s["model"],
             "options": [{"value": v, "name": n} for v, n in MODELS]},
            {"id": "thought_level", "name": "Thinking Level", "category": "thought_level",
             "type": "select", "currentValue": s["level"],
             "options": [{"value": v, "name": v.capitalize()} for v in LEVELS[s["model"]]]},
            {"id": "mode", "name": "Mode", "category": "mode", "type": "select",
             "currentValue": s["mode"],
             "options": [{"value": i, "name": n, "description": d} for i, n, d in MODES]}]


def update(session, what, **fields):
    out({"jsonrpc": "2.0", "method": "session/update",
         "params": {"sessionId": session, "update": {"sessionUpdate": what, **fields}}})


def say(session, text):
    update(session, "agent_message_chunk", content={"type": "text", "text": text})


def call(method, params):
    """A request of the stand-in's own, to the window; waits for the answer."""
    calls[0] += 1
    number = calls[0]
    event = threading.Event()
    answers[number] = [event, None]
    out({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
    while not event.wait(0.1):
        if st["cancel"].is_set():
            return None
    return answers.pop(number)[1]


def opened(session, cwd):
    st["sessions"][session] = {"model": "gemini-3.1-pro", "level": "low", "mode": "default",
                               "cwd": cwd}
    update(session, "available_commands_update", availableCommands=[
        {"name": "goal", "description": "Run until the specified goal is completely finished."},
        {"name": "compact", "description": "Compact the conversation now (summarize history "
                                           "to free up the context window)."},
        {"name": "plan", "description": "Plan carefully before executing a task."},
        {"name": "grill-me", "description": "Interview me to align on a plan."}])
    update(session, "usage_update", used=0, size=1048576)


def turn(number, session, prompt):
    text = " ".join(b.get("text", "") for b in prompt if b.get("type") == "text")
    words = text.lower()
    st["cancel"].clear()

    def done(stop="end_turn"):
        out({"jsonrpc": "2.0", "id": number, "result": {"stopReason": stop}})

    if "unauthorized" in words:
        out({"jsonrpc": "2.0", "id": number,
             "error": {"code": -32000, "message": "Authentication required"}})
        return
    if "crash now" in words:
        sys.stderr.write("panic: the stand-in fell over\n")
        sys.stderr.flush()
        os._exit(3)
    if "use tools" in words:
        update(session, "tool_call", toolCallId="t1", title="Run ls -la", kind="execute",
               status="pending", rawInput={"command": "ls -la"})
        update(session, "tool_call_update", toolCallId="t1", status="completed")
        update(session, "tool_call", toolCallId="t2", title="Edit notes.txt", kind="edit",
               status="pending", locations=[{"path": os.path.join(os.getcwd(), "notes.txt")}],
               content=[{"type": "diff", "path": os.path.join(os.getcwd(), "notes.txt"),
                         "oldText": "old\n", "newText": "new\n"}])
        update(session, "tool_call_update", toolCallId="t2", status="completed")
        update(session, "tool_call", toolCallId="t3", title="Search the web for sona linux",
               kind="search", status="pending")
        update(session, "tool_call_update", toolCallId="t3", status="completed")
        say(session, "All done with the tools.")
        done()
        return
    if "run tests" in words:
        update(session, "tool_call", toolCallId="t4", title="pytest -q", kind="execute",
               status="pending", rawInput={"command": "pytest -q"})
        time.sleep(0.2)
        update(session, "tool_call_update", toolCallId="t4", status="failed")
        say(session, "One test failed.")
        done()
        return
    if "commentary" in words:
        say(session, "I will look first.")
        update(session, "tool_call", toolCallId="t5", title="Read README.txt", kind="read",
               status="completed", locations=[{"path": "/src/README.txt"}])
        say(session, "Here is the answer.")
        done()
        return
    if "make a plan" in words:
        update(session, "plan", entries=[
            {"content": "Read the code", "priority": "high", "status": "completed"},
            {"content": "Fix it", "priority": "high", "status": "in_progress"}])
        say(session, "Working on the plan.")
        done()
        return
    if "fail please" in words:
        say(session, "\n⚠ agent executor error: generating and executing: Error 503, "
                     "Message: The model is overloaded., Status: UNAVAILABLE, Details: []\n")
        done()
        return
    if "refuse" in words:
        done("refusal")
        return
    if "ask command" in words or "ask edit" in words:
        if "ask command" in words:
            tool = {"toolCallId": "p1", "title": "echo hi > note.txt", "kind": "execute",
                    "status": "pending", "rawInput": {"command": "echo hi > note.txt"}}
        else:
            tool = {"toolCallId": "p2", "title": "Write new.txt", "kind": "edit",
                    "status": "pending",
                    "content": [{"type": "diff", "path": os.path.join(os.getcwd(), "new.txt"),
                                 "oldText": None, "newText": "hello\n"}]}
        update(session, "tool_call", **tool)
        got = call("session/request_permission", {
            "sessionId": session, "toolCall": tool,
            "options": [{"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                        {"optionId": "always", "name": "Always allow", "kind": "allow_always"},
                        {"optionId": "deny", "name": "Deny", "kind": "reject_once"}]})
        log("answer", got=got)
        if got is None:
            done("cancelled")
            return
        say(session, f"The answer was {got.get('outcome', {}).get('optionId', 'cancelled')}.")
        done()
        return
    if "ask question" in words:
        got = call("elicitation/create", {
            "sessionId": session, "mode": "form", "message": "The agent has a question.",
            "requestedSchema": {"type": "object", "properties": {
                "colour": {"type": "string", "title": "Which colour?",
                           "oneOf": [{"const": "red", "title": "Red"},
                                     {"const": "blue", "title": "Blue"}]},
                "colour_write_in": {"type": "string", "title": "Something else"}}}})
        log("answer", got=got)
        say(session, "Thanks.")
        done()
        return
    if "slow" in words:
        for _ in range(100):
            if st["cancel"].wait(0.1):
                done("cancelled")
                return
            say(session, ".")
        done()
        return
    if text.startswith("/compact"):
        say(session, "The conversation was compacted.")
        done()
        return
    pictures = [b for b in prompt if b.get("type") in ("image", "resource_link")]
    for piece in ("Hello from the stand-in. ", "You said: ", text):
        say(session, piece)
    if pictures:
        say(session, f" With {len(pictures)} attachments.")
    done()


def handle(m):
    method, number = m.get("method"), m.get("id")
    p = m.get("params") or {}
    if "method" not in m:
        if number in answers:
            answers[number][1] = m.get("result")
            answers[number][0].set()
        return
    log("in", message=m)
    if method == "session/cancel":
        st["cancel"].set()
        return
    if method == "$/cancel_request":
        return
    if number is None:
        return

    def reply(result):
        out({"jsonrpc": "2.0", "id": number, "result": result})

    def error(code, message):
        out({"jsonrpc": "2.0", "id": number, "error": {"code": code, "message": message}})

    if method == "initialize":
        reply({"protocolVersion": 1, "agentCapabilities": {
            "loadSession": True, "promptCapabilities": {"image": True, "audio": False,
                                                        "embeddedContext": True},
            "sessionCapabilities": {"resume": {}, "close": {}, "load": {}, "list": {},
                                    "additionalDirectories": {}},
            "auth": {"logout": {}}, "_meta": {"antigravity": {"tier": True}}},
            "agentInfo": {"name": "Antigravity ACP Server", "version": "1.5.13"},
            "authMethods": [
                {"id": "oauth-personal", "name": "Log in with Google",
                 "description": "Log in with your Google account"},
                {"id": "gemini-api-key", "name": "Gemini API key",
                 "description": "Use an API key with Gemini Developer API"},
                {"id": "terminal-login", "name": "Log in from the terminal",
                 "description": "Log in with your Google account by pasting a code in a "
                                "terminal; works over SSH", "type": "terminal",
                 "args": ["--login"]}]})
    elif method == "authenticate":
        if "authfail" in scene():
            error(-32603, "No browser is available here.")
            return
        st["authed"] = True
        reply({})
    elif method == "logout":
        st["authed"] = False
        reply({})
    elif not st["authed"]:
        error(-32000, "Authentication required")
    elif method == "session/new":
        st["count"] += 1
        session = f"ses-new-{st['count']}"
        opened(session, p.get("cwd"))
        reply({"sessionId": session, "modes": {"currentModeId": "default", "availableModes": [
            {"id": i, "name": n, "description": d} for i, n, d in MODES]},
            "configOptions": options(session)})
    elif method == "session/list":
        reply({"sessions": [{"sessionId": k, "cwd": v["cwd"], "title": v["title"],
                             "updatedAt": v["updatedAt"]} for k, v in OLD.items()]})
    elif method == "session/load":
        old = OLD.get(p.get("sessionId"))
        if old is None:
            error(-32603, f"Failed to load session {p.get('sessionId')}")
            return
        for who, text in old["said"]:
            update(p["sessionId"], f"{who}_message_chunk", content={"type": "text", "text": text})
        opened(p["sessionId"], p.get("cwd"))
        if "slowload" in scene():
            return      # as the real one may: it never answers
        reply({"configOptions": options(p["sessionId"])})
    elif method == "session/resume":
        # Conversations are kept on disk by the real one: one this stand-in
        # (or another run of it) started can be resumed; others can't.
        if p.get("sessionId") not in OLD and not str(p.get("sessionId")).startswith("ses-new-"):
            error(-32603, f"Failed to read session {p.get('sessionId')}; retry, or load it "
                          "with session/load")
            return
        if "slowresume" in scene():
            return      # as the real one was seen to: it never answers
        opened(p["sessionId"], p.get("cwd"))
        reply({"configOptions": options(p["sessionId"])})
    elif method == "session/close":
        reply({})
    elif method == "session/set_mode":
        if p.get("modeId") == "auto" and "auto" not in scene():
            error(-32602, "Auto mode is not available: it needs the OS terminal sandbox and "
                          "may not be rolled out to you yet")
            return
        st["sessions"][p["sessionId"]]["mode"] = p["modeId"]
        reply({})
        update(p["sessionId"], "current_mode_update", currentModeId=p["modeId"])
    elif method == "session/set_config_option":
        s = st["sessions"][p["sessionId"]]
        if p["configId"] == "model":
            s["model"] = p["value"]
            s["level"] = "low"
        elif p["configId"] == "thought_level":
            if p["value"] not in LEVELS[s["model"]]:
                error(-32602, f"Unknown thinking level: {p['value']}")
                return
            s["level"] = p["value"]
        reply({"configOptions": options(p["sessionId"])})
    elif method == "session/prompt":
        st["turn"] = threading.Thread(target=turn, args=(number, p["sessionId"], p["prompt"]),
                                      daemon=True)
        st["turn"].start()
    else:
        error(-32601, f"Method not found: {method}")


for raw in sys.stdin:
    try:
        message = json.loads(raw)
    except ValueError:
        continue
    handle(message)
