# checks/claude-standin.py: a stand-in for Claude Code ("claude -p" with
# --input-format and --output-format stream-json), for
# checks/agent-windows-test.py. It speaks just enough of Claude Code's
# stream-json for the Claude Code Window's Remote Control: "initialize",
# messages (written back out, as --replay-user-messages does, then a
# reply), and the "remote_control" control request, with the answers and
# the bridge_state lines Claude Code 2.1.331 gives (see "Remote Control"
# in sona-tools/sona-claude).
#
# It never reaches the network and has no account. What it is to do is in
# the JSON file named by STANDIN_CLAUDE_SCENE:
#     auto      what "initialize" answers for remote_control_auto_enable
#               (left out of the answer when not given, as an older
#               Claude Code does)
#     available what it answers for remote_control_available (true)
#     rc        "ok" (the default), "error" (the words of a person
#               without a claude.ai plan), or "nolink"
# Everything it is given is written to STANDIN_CLAUDE_LOG, a JSON line
# each. A control request of its own, {"subtype": "standin_event",
# "event": ...}, makes it say what the phone side would make Claude Code
# say: "phone" (a message typed on the phone, and the reply), "drop" (the
# connection lost and back), "ended" (turned off on the phone), "policy".

import json
import os
import sys
import uuid

SESSION = "11111111-2222-3333-4444-555555555555"


def scene():
    try:
        with open(os.environ["STANDIN_CLAUDE_SCENE"]) as f:
            return json.load(f)
    except (OSError, ValueError, KeyError):
        return {}


def log(entry):
    path = os.environ.get("STANDIN_CLAUDE_LOG")
    if path:
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def out(message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def answer(number, response=None, error=None):
    if error is not None:
        out({"type": "control_response", "response": {
            "subtype": "error", "request_id": number, "error": error}})
    else:
        out({"type": "control_response", "response": {
            "subtype": "success", "request_id": number, "response": response or {}}})


def bridge(state, **more):
    out({"type": "system", "subtype": "bridge_state", "state": state, "bridge_epoch": 1,
         "uuid": str(uuid.uuid4()), "session_id": SESSION, **more})


def turn(text, ident, initialised=[False]):
    out({"type": "user", "message": {"role": "user", "content": text}, "session_id": SESSION,
         "parent_tool_use_id": None, "uuid": ident, "isReplay": True})
    if not initialised[0]:
        initialised[0] = True
        out({"type": "system", "subtype": "init", "session_id": SESSION,
             "permissionMode": "default", "slash_commands": ["compact", "remote-control"],
             "terminal_slash_commands": []})
    out({"type": "assistant", "parent_tool_use_id": None, "session_id": SESSION,
         "message": {"content": [{"type": "text", "text": "You said: " + text}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "session_id": SESSION})


def main():
    log({"what": "args", "args": sys.argv[1:], "cwd": os.getcwd()})
    rc_on = False
    for raw in sys.stdin:
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        log({"what": "in", "message": m})
        if m.get("type") == "user":
            content = m.get("message", {}).get("content")
            turn(content if isinstance(content, str) else "", m.get("uuid") or str(uuid.uuid4()))
            continue
        if m.get("type") != "control_request":
            continue
        number, request = m.get("request_id"), m.get("request") or {}
        sub = request.get("subtype")
        if sub == "initialize":
            s = scene()
            body = {"models": [], "commands": [], "account": {},
                    "remote_control_available": s.get("available", True)}
            if "auto" in s:
                body["remote_control_auto_enable"] = s["auto"]
            answer(number, body)
        elif sub == "remote_control":
            s = scene()
            if not request.get("enabled"):
                rc_on = False
                answer(number)
            elif s.get("rc") == "error":
                answer(number, error="Remote Control requires a claude.ai subscription. Run "
                       "`claude auth login` to sign in with your claude.ai account.")
            else:
                rc_on = True
                body = {"environment_id": "env_standin", "bridge_epoch": 1,
                        "bridge_session_id": "session_standin"}
                if s.get("rc") != "nolink":
                    body["session_url"] = "https://claude.ai/code/session_standin"
                    body["connect_url"] = "https://claude.ai/code?environment=env_standin"
                answer(number, body)
                bridge("ready")
        elif sub == "standin_event":
            event = request.get("event")
            if event == "phone" and rc_on:
                bridge("connected")
                turn("Hello from my phone", str(uuid.uuid4()))
            elif event == "drop":
                bridge("reconnecting")
                bridge("connected", recovered=True)
            elif event == "ended":
                rc_on = False
                bridge("failed", detail="Remote Control session ended elsewhere",
                       failure_kind="ended_elsewhere")
            elif event == "policy":
                rc_on = False
                bridge("policy_disabled", detail="Remote Control is disabled by your "
                       "organization's policy.")
        elif sub == "interrupt":
            answer(number)
        else:
            answer(number, error="The stand-in can't do that.")


if __name__ == "__main__":
    main()
