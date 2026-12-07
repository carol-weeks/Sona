#!/usr/bin/env python3
"""A stand-in for Codex (codex-cli 0.171), for testing the Codex Window
(sona-tools/sona-codex) without an account, a network or a real model.

    codex app-server [-c ...]     the app server: JSON-RPC, a line of JSON
                                  each way, in the shapes the real one uses
                                  (copied from real runs)
    codex login status            signed in, unless the scene says not
    codex exec ... -o FILE -      suggested follow-ups, written to FILE

What it does depends on words in the message it is sent (see turn()), and
on words in the file $STANDIN_SCENE_FILE. Everything it is asked and told
is written to $STANDIN_LOG, a line of JSON each. It reads and writes no
other file, and runs nothing."""

import json
import os
import sys
import threading
import time
import uuid

LOG = os.environ.get("STANDIN_LOG", "/dev/null")
SCENE = os.environ.get("STANDIN_SCENE_FILE", "")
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


def out(obj):
    with lock:
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()


log("start", args=args, cwd=os.getcwd(), speech_off=os.environ.get("SONA_AGENT_SPEECH_OFF"),
    access=os.environ.get("SONA_CODEX_ACCESS"), overlay=os.environ.get("SONA_CODEX_OVERLAY"))

if args[:2] == ["login", "status"]:
    if "notsignedin" in scene():
        print("Not logged in")
        sys.exit(1)
    print("Logged in using ChatGPT")
    sys.exit(0)

if args[:1] == ["exec"]:
    asked = sys.stdin.read()
    log("suggest", asked=asked[-400:], args=args)
    if "nosuggest" in scene():
        sys.exit(1)
    path = args[args.index("--output-last-message") + 1]
    with open(path, "w") as f:
        f.write("1. Show me the file_names\n- \"Run the tests\"\nExplain the last step\n"
                "A fourth one\n")
    sys.exit(0)

if args[:1] != ["app-server"]:
    sys.stderr.write("The stand-in only knows app-server, login status and exec.\n")
    sys.exit(2)

# ---------- the app server ----------

THREADS = {"thr-old-1": {"preview": "fix the build", "cwd": os.path.expanduser("~"),
                         "said": [("you", "fix the build"), ("codex", "The build is **fixed**.")]},
           "thr-old-2": {"preview": "write a poem", "cwd": "/",
                         "said": [("you", "write a poem"), ("codex", "Roses are red.")]}}
state = {"thread": None, "turn": None, "interrupt": threading.Event(), "count": 0,
         "turns": []}
answers = {}
answered = threading.Condition()


def now_ms():
    return int(time.time() * 1000)


def notify(method, params):
    out({"method": method, "params": params, "emittedAtMs": now_ms()})


def thread_obj(ident, cwd=None, preview=""):
    return {"id": ident, "sessionId": ident, "forkedFromId": None, "parentThreadId": None,
            "preview": preview, "ephemeral": False, "modelProvider": "openai",
            "model": "gpt-standin", "reasoningEffort": None, "createdAt": 1796000000,
            "updatedAt": 1796600000, "status": {"type": "idle"}, "path": None,
            "cwd": cwd or os.getcwd(), "cliVersion": "0.171.0", "source": "vscode",
            "name": None, "turns": []}


def ask(method, params):
    """A request of the stand-in's own; waits for the window's answer."""
    with answered:
        state["count"] += 1
        number = 1000 + state["count"]
    out({"method": method, "id": number, "params": params})
    with answered:
        answered.wait_for(lambda: number in answers or state["interrupt"].is_set(), 60)
        got = answers.pop(number, None)
    notify("serverRequest/resolved", {"threadId": state["thread"], "requestId": number})
    return got


def item(kind, **fields):
    return {"type": kind, "id": fields.pop("id", f"{kind}-{uuid.uuid4().hex[:8]}"), **fields}


def started(it):
    notify("item/started", {"item": it, "threadId": state["thread"], "turnId": state["turn"],
                            "startedAtMs": now_ms()})


def completed(it):
    notify("item/completed", {"item": it, "threadId": state["thread"], "turnId": state["turn"],
                              "completedAtMs": now_ms()})


def reply(words, phase="final_answer", pieces=5, pause=0.03):
    it = item("agentMessage", text="", phase=phase, id="msg_" + uuid.uuid4().hex[:10])
    started(it)
    step = max(1, len(words) // pieces)
    for i in range(0, len(words), step):
        if state["interrupt"].is_set():
            return False
        notify("item/agentMessage/delta", {"threadId": state["thread"], "turnId": state["turn"],
                                           "itemId": it["id"], "delta": words[i:i + step]})
        time.sleep(pause)
    it["text"] = words
    completed(it)
    return True


def command(cmd, exit_code=0, output="", status="completed"):
    it = item("commandExecution", command=f"/run/current-system/sw/bin/bash -lc '{cmd}'",
              cwd=os.getcwd(), source="agent", status="inProgress",
              commandActions=[{"type": "unknown", "command": cmd}], aggregatedOutput=None,
              exitCode=None, processId=None)
    started(it)
    time.sleep(0.05)
    it.update(status=status, exitCode=exit_code, aggregatedOutput=output)
    completed(it)
    return it


def finish(status="completed", error=None):
    turn = {"id": state["turn"], "items": [], "status": status, "error": error,
            "startedAt": 1796600000, "completedAt": 1796600001}
    notify("turn/completed", {"threadId": state["thread"], "turn": turn})
    state["turn"] = None


def turn(text):
    """One piece of work; what it does depends on words in the message."""
    words = text.lower()
    notify("turn/started", {"threadId": state["thread"], "turn": {
        "id": state["turn"], "items": [], "status": "inProgress", "error": None}})
    started(item("userMessage", content=[{"type": "text", "text": text, "text_elements": []}]))
    if "crash" in words:
        sys.stderr.write("thread 'main' panicked: the stand-in crashed on purpose\n")
        sys.stderr.flush()
        os._exit(3)
    if "fail" in words:
        finish("failed", {"message": "The model is overloaded.", "codexErrorInfo": "serverOverloaded"})
        return
    if "unauthorized" in words:
        finish("failed", {"message": "Your access token could not be refreshed. Please log in "
                          "again.", "codexErrorInfo": "unauthorized"})
        return
    if "limit" in words:
        finish("failed", {"message": "You've hit your usage limit.",
                          "codexErrorInfo": "usageLimitExceeded"})
        return
    if "use tools" in words:
        command("ls -la", 0, "total 0")
        edit = item("fileChange", status="inProgress", changes=[
            {"path": os.path.join(os.getcwd(), "notes.txt"), "kind": {"type": "update",
                                                                    "move_path": None},
             "diff": "@@ -1 +1 @@\n-old\n+new\n"}])
        started(edit)
        edit["status"] = "completed"
        completed(edit)
        search = item("webSearch", query="sona linux", action={"type": "search"})
        started(search)
        completed(search)
        notify("turn/diff/updated", {"threadId": state["thread"], "turnId": state["turn"],
                                     "diff": "--- a/notes.txt\n+++ b/notes.txt\n@@ -1 +1 @@\n-old\n+new\n"})
        reply("All done with the tools.")
        finish()
        return
    if "run tests" in words:
        command("pytest -q", 1, "1 failed")
        reply("One test failed.")
        finish()
        return
    if "plan" in words:
        for steps in ([("Read the code", "inProgress"), ("Fix it", "pending")],
                      [("Read the code", "completed"), ("Fix it", "inProgress")]):
            notify("turn/plan/updated", {"threadId": state["thread"], "turnId": state["turn"],
                                         "explanation": None,
                                         "plan": [{"step": s, "status": st} for s, st in steps]})
            time.sleep(0.1)
        reply("Planned and done.")
        finish()
        return
    if "commentary" in words:
        reply("I will look first.", phase="commentary")
        reply("Here is the answer.")
        finish()
        return
    if "ask command" in words:
        it = item("commandExecution", command="/run/current-system/sw/bin/bash -lc 'echo hi > note.txt'",
                  cwd=os.getcwd(), source="agent", status="inProgress",
                  commandActions=[{"type": "unknown", "command": "echo hi > note.txt"}])
        got = ask("item/commandExecution/requestApproval", {
            "kind": "command", "threadId": state["thread"], "turnId": state["turn"],
            "itemId": it["id"], "startedAtMs": now_ms(), "environmentId": "local",
            "reason": "Allow this command to write note.txt?", "command": it["command"],
            "cwd": os.getcwd(), "commandActions": it["commandActions"],
            "proposedExecpolicyAmendment": ["echo", "hi"],
            "availableDecisions": ["accept", "acceptForSession", {
                "acceptWithExecpolicyAmendment": {"execpolicy_amendment": ["echo", "hi"]}},
                "cancel"]})
        log("answer", to="command", got=got)
        started(it)
        it["status"] = "completed" if got and "accept" in json.dumps(got) else "declined"
        completed(it)
        reply(f"The answer was {json.dumps((got or {}).get('decision'))}.")
        finish()
        return
    if "ask edit" in words:
        it = item("fileChange", status="inProgress", changes=[
            {"path": os.path.join(os.getcwd(), "new.txt"), "kind": {"type": "add"},
             "diff": "+hello\n"}])
        started(it)
        got = ask("item/fileChange/requestApproval", {
            "threadId": state["thread"], "turnId": state["turn"], "itemId": it["id"],
            "startedAtMs": now_ms(), "reason": None, "grantRoot": None})
        log("answer", to="edit", got=got)
        it["status"] = "completed" if got and got.get("decision", "").startswith("accept") \
            else "declined"
        completed(it)
        reply(f"The answer was {json.dumps((got or {}).get('decision'))}.")
        finish()
        return
    if "ask access" in words:
        got = ask("item/permissions/requestApproval", {
            "threadId": state["thread"], "turnId": state["turn"], "itemId": "perm-1",
            "environmentId": None, "startedAtMs": now_ms(), "cwd": os.getcwd(),
            "reason": "To download the package list.",
            "permissions": {"network": {"enabled": True}, "fileSystem": None}})
        log("answer", to="access", got=got)
        reply(f"The answer was {json.dumps(got)}.")
        finish()
        return
    if "ask question" in words:
        got = ask("item/tool/requestUserInput", {
            "threadId": state["thread"], "turnId": state["turn"], "itemId": "q-1",
            "isBlocking": True, "autoResolutionMs": None, "questions": [
                {"id": "colour", "header": "Colour", "question": "Which colour?",
                 "isOther": True, "isSecret": False,
                 "options": [{"label": "Red", "description": "warm"},
                             {"label": "Blue", "description": "cool"}]}]})
        log("answer", to="question", got=got)
        reply(f"The answer was {json.dumps(got)}.")
        finish()
        return
    if "slow" in words:
        for n in range(100):
            if state["interrupt"].is_set():
                finish("interrupted")
                return
            if n == 0:
                command("sleep 30", 0, "")
            time.sleep(0.1)
        reply("Slow but done.")
        finish()
        return
    if not reply(f"Hello from the stand-in. You said: {text}"):
        finish("interrupted")
        return
    finish()


def run_turn(text):
    try:
        turn(text)
    finally:
        state["interrupt"].clear()


def handle(m):
    method, number = m.get("method"), m.get("id")
    p = m.get("params") or {}

    def result(r):
        out({"id": number, "result": r})

    def error(why):
        out({"id": number, "error": {"code": -32600, "message": why}})
    if method == "initialize":
        result({"userAgent": "sona_codex_window/0.171.0", "codexHome": os.path.expanduser("~/.codex"),
                "platformFamily": "unix", "platformOs": "linux"})
    elif method == "initialized":
        pass
    elif method == "model/list":
        efforts = [{"reasoningEffort": e, "description": d} for e, d in (
            ("low", "Fast responses"), ("medium", "Balanced"), ("high", "Deeper"))]
        result({"data": [
            {"id": "gpt-standin", "model": "gpt-standin", "displayName": "GPT-Standin",
             "description": "The everyday stand-in.", "hidden": False, "isDefault": True,
             "supportedReasoningEfforts": efforts, "defaultReasoningEffort": "low"},
            {"id": "gpt-standin-max", "model": "gpt-standin-max", "displayName": "GPT-Standin-Max",
             "description": "The careful stand-in.", "hidden": False, "isDefault": False,
             "supportedReasoningEfforts": efforts[1:], "defaultReasoningEffort": "high"},
            {"id": "gpt-hidden", "model": "gpt-hidden", "displayName": "Hidden",
             "description": "", "hidden": True, "isDefault": False,
             "supportedReasoningEfforts": [], "defaultReasoningEffort": "low"}],
            "nextCursor": None})
    elif method in ("thread/start", "thread/resume", "thread/fork"):
        if method == "thread/resume" and p.get("threadId") not in THREADS and \
                not str(p.get("threadId", "")).startswith("thr-new"):
            error(f"no rollout found for thread id {p.get('threadId')}")
            return
        ident = p.get("threadId") if method == "thread/resume" else f"thr-new-{uuid.uuid4().hex[:8]}"
        state["thread"] = ident
        THREADS.setdefault(ident, {"preview": "", "cwd": p.get("cwd") or os.getcwd(), "said": []})
        result({"thread": thread_obj(ident, p.get("cwd")), "model": p.get("model") or "gpt-standin",
                "modelProvider": "openai", "cwd": p.get("cwd") or os.getcwd(),
                "approvalPolicy": p.get("approvalPolicy") or "on-request",
                "sandbox": {"type": "workspaceWrite"}, "reasoningEffort": None})
        notify("thread/started", {"thread": thread_obj(ident, p.get("cwd"))})
    elif method == "turn/start":
        if p.get("threadId") != state["thread"]:
            error("thread not found")
            return
        state["turn"] = f"turn-{uuid.uuid4().hex[:8]}"
        state["turns"].append(state["turn"])
        text = " ".join(i.get("text", "") for i in p.get("input") or [] if i.get("type") == "text")
        result({"turn": {"id": state["turn"], "items": [], "status": "inProgress", "error": None}})
        threading.Thread(target=run_turn, args=(text,), daemon=True).start()
    elif method == "turn/interrupt":
        state["interrupt"].set()
        with answered:
            answered.notify_all()
        result({})
    elif method == "turn/steer":
        result({"turnId": p.get("expectedTurnId")})
    elif method == "review/start":
        state["turn"] = f"turn-{uuid.uuid4().hex[:8]}"
        result({"turn": {"id": state["turn"], "items": [], "status": "inProgress", "error": None},
                "reviewThreadId": state["thread"]})

        def review():
            notify("turn/started", {"threadId": state["thread"], "turn": {"id": state["turn"]}})
            target = p.get("target") or {}
            it = item("enteredReviewMode", review=f"review of {target.get('type')}")
            started(it)
            completed(it)
            reply("No problems found in the review.")
            out_ = item("exitedReviewMode", review="No problems found in the review.")
            started(out_)
            completed(out_)
            finish()
        threading.Thread(target=review, daemon=True).start()
    elif method == "thread/compact/start":
        state["turn"] = f"turn-{uuid.uuid4().hex[:8]}"
        result({})

        def compact():
            notify("turn/started", {"threadId": state["thread"], "turn": {"id": state["turn"]}})
            it = item("contextCompaction")
            started(it)
            completed(it)
            finish()
        threading.Thread(target=compact, daemon=True).start()
    elif method == "thread/list":
        result({"data": [thread_obj(k, v["cwd"], v["preview"]) for k, v in THREADS.items()
                         if v["preview"]], "nextCursor": None})
    elif method == "thread/read":
        t = THREADS.get(p.get("threadId"))
        if t is None:
            error("thread not found")
            return
        items = []
        for who, words in t["said"]:
            items.append({"type": "userMessage", "id": "u", "content": [
                {"type": "text", "text": words, "text_elements": []}]} if who == "you" else
                {"type": "agentMessage", "id": "a", "text": words, "phase": "final_answer"})
        thread = thread_obj(p["threadId"], t["cwd"], t["preview"])
        thread["turns"] = [{"id": "t1", "items": items, "status": "completed"}]
        result({"thread": thread})
    elif method == "account/read":
        result({"account": {"type": "chatgpt", "email": "someone@example.org",
                            "planType": "plus"}, "requiresOpenaiAuth": True})
    elif method == "account/rateLimits/read":
        result({"ordinaryUsageAllowed": True, "rateLimits": {
            "limitId": "codex", "primary": {"usedPercent": 12, "windowDurationMins": 300,
                                            "resetsAt": time.time() + 3600},
            "secondary": {"usedPercent": 40, "windowDurationMins": 10080,
                          "resetsAt": time.time() + 86400 * 3}},
            "rateLimitResetCredits": {"availableCount": 1}})
    elif method == "mcpServerStatus/list":
        result({"data": [{"name": "nixos", "runtimeStatus": "connected", "authStatus": "unsupported",
                          "tools": {"nix": {}, "nix_versions": {}}, "toolsError": None}],
                "nextCursor": None})
    elif method == "skills/list":
        result({"data": [{"cwd": os.getcwd(), "errors": [], "skills": [
            {"name": "tidy", "description": "Tidies code", "path": "/skills/tidy/SKILL.md",
             "scope": "user", "enabled": True}]}]})
    elif method == "gitDiffToRemote":
        result({"sha": "abc", "diff": "" if "nodiff" in scene() else "--- a/x\n+++ b/x\n+git line\n"})
    elif method == "thread/revert":
        result({})
    elif method == "thread/shellCommand":
        result({})

        def shell():
            it = item("commandExecution", command=p.get("command"), cwd=os.getcwd(),
                      source="userShell", status="completed", exitCode=0,
                      aggregatedOutput="shell output here", commandActions=[])
            started(it)
            completed(it)
        threading.Thread(target=shell, daemon=True).start()
    elif method in ("thread/name/set", "thread/archive", "thread/unsubscribe", "account/logout"):
        result({})
    elif method == "account/login/start":
        result({"type": "chatgpt", "loginId": "login-1",
                "authUrl": "https://auth.example.org/sign-in"})
    elif number is not None:
        error(f"unknown method {method}")


for raw in sys.stdin:
    try:
        m = json.loads(raw)
    except ValueError:
        log("bad", line=raw[:200])
        continue
    log("in", message=m)
    if "method" not in m and "id" in m:
        with answered:
            answers[m["id"]] = m.get("result") if "result" in m else {"error": m.get("error")}
            answered.notify_all()
        continue
    if "garbage" in scene() and m.get("method") == "turn/start":
        out({"nonsense": True})
        sys.stdout.write("not json at all\n")
        out({"method": "made/up", "params": {"threadId": state["thread"]}})
        out({"method": "made/up/request", "id": 999, "params": {}})
    handle(m)
log("end")
