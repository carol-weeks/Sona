# checks/agent-windows-test.py: tests the agent windows' parts that need
# no screen: the Codex Window's backend (sona-tools/sona-codex) against a
# stand-in Codex app server (checks/codex-standin.py), the Claude Code
# Window's backend (sona-tools/sona-claude) with lines in Claude Code's
# stream-json, and that the Claude Code Window's help and words did not
# change when its common part moved to sona-tools/sonaagent.
#
#     python3 checks/agent-windows-test.py [FOLDER]
#
# FOLDER is the Sona folder (this one if left out). It needs Python only:
# no screen, no sound, no network and no account. The window itself is
# replaced by a stand-in that writes down what it is told and answers
# dialogs as told. Nothing outside a scratch folder is read or written,
# and nothing is spoken.
#
# Why it matters: what Codex says is turned into what a blind person hears
# and the buttons they press. A permission answered wrong lets Codex do
# what the person refused, and a reply lost or read twice is a reply not
# heard.

import atexit
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import queue
import shutil
import stat
import sys
import tempfile
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else os.path.join(os.path.dirname(__file__), ".."))
SCRATCH = tempfile.mkdtemp(prefix="sona-agent-windows-test-")
atexit.register(shutil.rmtree, SCRATCH, ignore_errors=True)
HOME = os.path.join(SCRATCH, "home")
BIN = os.path.join(SCRATCH, "bin")
os.makedirs(HOME)
os.makedirs(BIN)
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=os.path.join(HOME, ".config"),
                  XDG_RUNTIME_DIR=os.path.join(SCRATCH, "run"),
                  STANDIN_LOG=os.path.join(SCRATCH, "codex.jsonl"),
                  STANDIN_SCENE_FILE=os.path.join(SCRATCH, "scene"))
os.makedirs(os.environ["XDG_RUNTIME_DIR"])
# The stand-in is the only codex there is.
codex = os.path.join(BIN, "codex")
with open(codex, "w") as f:
    f.write(f"#!{sys.executable}\nimport runpy, sys\nsys.argv[0] = 'codex'\n"
            f"runpy.run_path({os.path.join(ROOT, 'checks', 'codex-standin.py')!r}, "
            "run_name='__main__')\n")
os.chmod(codex, stat.S_IRWXU)
os.environ["PATH"] = BIN + os.pathsep + os.environ.get("PATH", "")
sys.dont_write_bytecode = True

failures = []
passed = [0]


def check(what, ok, more=""):
    if ok:
        passed[0] += 1
    else:
        failures.append(what)
        print(f"FAIL: {what} {more}")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def scene(words=""):
    with open(os.environ["STANDIN_SCENE_FILE"], "w") as f:
        f.write(words)


def standin(what=None):
    out = []
    try:
        for line in open(os.environ["STANDIN_LOG"]):
            entry = json.loads(line)
            if what is None or entry.get("what") == what:
                out.append(entry)
    except OSError:
        pass
    return out


def sent(method):
    return [e["message"] for e in standin("in") if e["message"].get("method") == method]


cx = load("sona_codex", os.path.join(ROOT, "sona-tools", "sona-codex"))
cl = load("sona_claude", os.path.join(ROOT, "sona-tools", "sona-claude"))


class NONE:
    pass


class FakeGtk:
    class ResponseType:
        NONE = NONE


class FakeWidget:
    def grab_focus(self):
        pass


class FakeWindow:
    """Stands in for sonaagent.window's Window: writes down what the
    backend tells it, and answers its dialogs from self.answers."""

    Gtk = FakeGtk

    def __init__(self, agent, folder):
        self.agent = agent
        self.folder = folder
        self.settings = {"folder": folder, "model": "default", "mode": agent.default_mode or
                         agent.modes[0][0], "speak": None, "suggest": False,
                         **agent.load_settings({})}
        self.own, self.session, self.busy, self.stream = [], None, False, None
        self.tests, self.last_reply, self.last_prompt, self.loading = {}, "", "", False
        self.models, self.signed_in, self.stopping = list(agent.models), None, False
        self.box = FakeWidget()
        self.calls = []
        self.answers = []          # what the dialogs answer, in turn
        self.queue = queue.Queue()
        self.backend = agent.backend(self)

    def post(self, function, *args):
        self.queue.put((function, args))

    def pump(self, until, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            if until():
                return True
            try:
                function, args = self.queue.get(timeout=0.05)
            except queue.Empty:
                continue
            function(*args)
        return until()

    def called(self, name):
        return [args for n, args in self.calls if n == name]

    def __getattr__(self, name):
        # Every other method of the window: written down, and nothing done.
        if name.startswith("__"):
            raise AttributeError(name)

        def record(*args, **kwargs):
            self.calls.append((name, args + tuple(kwargs.items())))
        return record

    # The ones the backend needs an answer from, or that change state.
    def session_started(self, ident):
        self.session = ident
        self.calls.append(("session_started", (ident,)))

    def reply_piece(self, text):
        self.stream = self.stream or [None, ""]
        self.stream[1] += text
        self.calls.append(("reply_piece", (text,)))

    def finish_reply(self, text, aborted):
        self.stream = None
        self.last_reply = text
        self.calls.append(("finish_reply", (text, aborted)))

    def turn_done(self, problem=None, signed_out=False):
        self.busy = False
        self.calls.append(("turn_done", (problem, signed_out)))

    def tool_line(self, words, ident=None, background=False):
        if words and words.startswith("running tests"):
            self.tests[ident] = words
        self.calls.append(("tool_line", (words, ident, background)))

    def tool_finished(self, ident, failed):
        self.calls.append(("tool_finished", (ident, failed)))

    def request(self, m):
        self.calls.append(("request", (m,)))
        self.backend.handle_request(m)

    def speaking(self):
        return "replies"

    def model_name(self):
        return "Default"

    def mode_name(self):
        return "Auto"

    def answer(self):
        return self.answers.pop(0) if self.answers else NONE

    def permission_dialog(self, number, head, details, yes, no, other, title, always, command):
        self.calls.append(("permission_dialog", (head, details, always, command)))
        return self.answer()

    def ask_command_start(self, command, start):
        self.calls.append(("ask_command_start", (command, start)))
        return self.answer()

    def ask_text(self, *args, **kwargs):
        self.calls.append(("ask_text", args))
        return self.answer()

    def ask_question(self, number, question, options, many, n, total, **kwargs):
        self.calls.append(("ask_question", (question, options, kwargs)))
        return self.answer()

    def send_and_wait(self, text, seconds=10):
        self.busy = True
        n = len(self.called("turn_done"))
        ok = self.backend.send(text)
        self.pump(lambda: len(self.called("turn_done")) > n, seconds)
        return ok


def fresh(agent, folder=None):
    folder = folder or os.path.join(SCRATCH, "work")
    os.makedirs(folder, exist_ok=True)
    return FakeWindow(agent, folder)


# ---------- Codex ----------
print("== Codex: starting, and the program it runs")
scene("")
w = fresh(cx.CODEX)
check("it starts with no error", w.backend.start(w.folder) is None)
check("a conversation is started and its number kept",
      w.pump(lambda: w.session is not None) and w.session.startswith("thr-new"))
start = standin("start")[-1]
check("codex app-server is run with notify=[] (the terminal's speech hook keeps quiet)",
      start["args"] == ["app-server", "-c", "notify=[]"], str(start["args"]))
check("with SONA_AGENT_SPEECH_OFF=1, and the terminal overlay kept out",
      (start["speech_off"], start["access"], start["overlay"]) == ("1", "0", "0"), str(start))
check("it works in the folder chosen", start["cwd"] == w.folder)
hello = sent("initialize")
check("it says hello first, as a client of the app server", len(hello) == 1 and
      hello[0]["params"]["clientInfo"]["title"] == "Codex Window")
check("and then that it is ready", len(sent("initialized")) == 1)
params = sent("thread/start")[-1]["params"]
check("the new conversation gets the permission mode Auto (on-request, workspace-write)",
      (params["approvalPolicy"], params["sandbox"], params["cwd"]) ==
      ("on-request", "workspace-write", w.folder), str(params))
check("Codex's models are listed, the hidden one left out",
      w.pump(lambda: len(w.models) == 3) and [m[0] for m in w.models] ==
      ["default", "gpt-standin", "gpt-standin-max"], str(w.models))
check("and their reasoning efforts known", [e for e, _ in w.backend.efforts["gpt-standin-max"]]
      == ["medium", "high"])

print("== Codex: a message and its reply")
w.send_and_wait("hello there")
check("the reply comes in pieces", "".join(a[0] for a in w.called("reply_piece")) ==
      "Hello from the stand-in. You said: hello there")
check("and whole, once", w.called("finish_reply") ==
      [("Hello from the stand-in. You said: hello there", False)], str(w.called("finish_reply")))
check("the end of the work is told, with no trouble", w.called("turn_done")[-1] == (None, False))
turn = sent("turn/start")[-1]["params"]
check("the message goes as text", turn["input"] == [
    {"type": "text", "text": "hello there", "text_elements": []}], str(turn))

print("== Codex: what it does, in words")
w.send_and_wait("use tools")
lines = [a[0] for a in w.called("tool_line")]
check("a command", "running the command: ls -la" in lines, str(lines))
check("a file it edits, by name then folder", any(
    line.startswith("editing notes.txt, in ") for line in lines), str(lines))
check("a web search", "searching the web for sona linux" in lines, str(lines))
check("its changes are kept for Show changes", "+new" in w.backend.diff)
check("the reply after the tools", w.called("finish_reply")[-1][0] == "All done with the tools.")
w.send_and_wait("please run tests")
check("tests are named as tests", any(a[0] == "running tests: pytest -q"
                                      for a in w.called("tool_line")))
check("and their failure is told", any(a[1] is True for a in w.called("tool_finished")),
      str(w.called("tool_finished")))
w.send_and_wait("commentary")
check("a note on the way and the answer are both replies",
      [a[0] for a in w.called("finish_reply")[-2:]] == ["I will look first.", "Here is the answer."])
w.send_and_wait("make a plan")
plan = [a for n, a in w.calls if n == "entry" and "Codex's plan" in a[0]]
check("its plan is written in the conversation, each step with how far it is",
      plan and "1. Read the code (done)" in plan[-1][0] and "2. Fix it (doing now)" in plan[-1][0],
      str(plan))

print("== Codex: when it goes wrong")
w.send_and_wait("fail please")
check("an error is told in its words", w.called("turn_done")[-1] ==
      ("The model is overloaded.", False), str(w.called("turn_done")[-1]))
w.send_and_wait("unauthorized")
check("not signed in is told as such", w.called("turn_done")[-1][1] is True)
w.send_and_wait("over the limit")
check("a used-up limit says so, and when it starts again",
      w.called("turn_done")[-1][0].startswith("You have used up your Codex limit for now."),
      str(w.called("turn_done")[-1]))

print("== Codex: permission")
w.answers = [1]
w.send_and_wait("ask command")
head, details, always, command = w.called("permission_dialog")[-1]
check("it asks in words what the command does", head == "Codex wants to run a command.", head)
check("the command as typed, not bash -lc", "Command: echo hi > note.txt" in details, details)
check("and why", "Why you are asked: Allow this command to write note.txt?" in details)
check("Allow always says what it covers", always ==
      "allow this command for the rest of this conversation", always)
check("Allow commands starting with is offered", command == "echo hi > note.txt")
check("Allow: accept", standin("answer")[-1]["got"] == {"decision": "accept"},
      str(standin("answer")[-1]))
w.answers = [2]
w.send_and_wait("ask command")
check("Allow always: for the rest of the conversation",
      standin("answer")[-1]["got"] == {"decision": "acceptForSession"})
w.answers = [5, "echo hi"]
w.send_and_wait("ask command")
check("Allow commands starting with: a rule for every command that starts so",
      standin("answer")[-1]["got"] == {"decision": {"acceptWithExecpolicyAmendment": {
          "execpolicy_amendment": ["echo", "hi"]}}}, str(standin("answer")[-1]))
check("the start offered is the program and its first word",
      w.called("ask_command_start")[-1] == ("echo hi > note.txt", "echo hi"))
w.answers = [3]
w.send_and_wait("ask command")
check("Deny: decline", standin("answer")[-1]["got"] == {"decision": "decline"})
w.answers = [4, "use printf instead"]
w.send_and_wait("ask command")
steer = sent("turn/steer")
check("Deny and say why: declined, and the why goes to Codex at once", standin("answer")[-1][
    "got"] == {"decision": "decline"} and steer and "use printf instead" in
    steer[-1]["params"]["input"][0]["text"], str(steer))
w.answers = [NONE]
w.send_and_wait("ask command", seconds=3)
check("a dialog that went away answers nothing", sent("turn/start") and
      standin("answer")[-1]["got"] == {"decision": "decline"})
w.backend.interrupt()
w.pump(lambda: w.backend.turn is None, 5)

w = fresh(cx.CODEX)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
w.answers = [1]
w.send_and_wait("ask edit")
head, details, always, command = w.called("permission_dialog")[-1]
check("a new file: what and where", head.startswith("Codex wants to create new.txt, in "), head)
check("with the change itself", "+hello" in details, details)
check("no Allow commands starting with for files", command is None)
check("Allow: accept", standin("answer")[-1]["got"] == {"decision": "accept"})
w.answers = [1]
w.send_and_wait("ask access")
head, details, always, command = w.called("permission_dialog")[-1]
check("more access: in words", head == "Codex asks for more access." and
      "To use the internet." in details, details)
check("given for this piece of work", standin("answer")[-1]["got"] == {
    "permissions": {"network": {"enabled": True}}, "scope": "turn"}, str(standin("answer")[-1]))
w.answers = ["Blue"]
w.send_and_wait("ask question")
question, options, kwargs = w.called("ask_question")[-1]
check("a question with its choices", question == "Which colour?" and
      options == [("Red", "warm"), ("Blue", "cool")], str(w.called("ask_question")[-1]))
check("its answer goes back by the question's id", standin("answer")[-1]["got"] ==
      {"answers": {"colour": {"answers": ["Blue"]}}}, str(standin("answer")[-1]))

print("== Codex: stopping, ending, resuming")
w.busy = True
w.backend.send("slow work")
w.pump(lambda: w.backend.turn is not None)
w.backend.interrupt()
check("Stop ends the work", w.pump(lambda: w.called("turn_done")[-1:] == [(None, False)] and
                                   not w.busy, 5))
check("by asking Codex to", sent("turn/interrupt")[-1]["params"]["turnId"])
w.busy = True
w.backend.send("slow again")
w.pump(lambda: w.backend.turn is not None)
server = w.backend.server
w.backend.end()
check("ending while it works ends its program", w.pump(lambda: server.proc.poll() is not None, 5))
n = len(w.calls)
w.pump(lambda: False, 1)
check("and nothing more comes from it", not [c for c in w.calls[n:] if c[0] in (
    "exited", "turn_done", "finish_reply")], str(w.calls[n:]))
got = []
w.backend.list_conversations(got.append)
w.pump(lambda: got)
check("Resume lists earlier conversations", got and {c["id"] for c in got[0]} >=
      {"thr-old-1", "thr-old-2"} and any(c["title"] == "fix the build" for c in got[0]),
      str(got))
said = []
w.backend.conversation_text({"id": "thr-old-1"}, said.append)
w.pump(lambda: said)
check("and what was said in one", said == [[("you", "fix the build"),
                                            ("codex", "The build is **fixed**.")]], str(said))
w.backend.start(w.folder, "thr-old-1")
w.pump(lambda: w.session == "thr-old-1")
check("resumed by its number", sent("thread/resume")[-1]["params"]["threadId"] == "thr-old-1")
w.backend.start(w.folder, "thr-gone")
check("one that is gone is told as lost", w.pump(lambda: w.called("exited")) and
      w.called("exited")[-1][2] is True, str(w.called("exited")))

w = fresh(cx.CODEX)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
w.busy = True
w.backend.send("crash now")
check("when Codex itself ends, it is told, with its last words",
      w.pump(lambda: w.called("exited"), 5) and w.called("exited")[-1][0] == 3 and
      "panicked" in w.called("exited")[-1][1], str(w.called("exited")))
check("and it is not running", not w.backend.running())

print("== Codex: settings during a conversation")
w = fresh(cx.CODEX)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
check("the model is taken now", w.backend.change("model", "gpt-standin-max") == "done")
w.backend.change("effort", "high")
w.backend.change("mode", "read-only")
w.backend.change("fast", True)
w.send_and_wait("hello")
turn = sent("turn/start")[-1]["params"]
check("and goes with the next message, with the effort, mode and fast mode",
      (turn.get("model"), turn.get("effort"), turn.get("approvalPolicy"),
       turn.get("sandboxPolicy", {}).get("type"), turn.get("serviceTier")) ==
      ("gpt-standin-max", "high", "on-request", "readOnly", "priority"), str(turn))
w.send_and_wait("hello again")
check("only once", "model" not in sent("turn/start")[-1]["params"])

print("== Codex: its own buttons")
w.settings["mode"] = "auto"
n = len(sent("review/start"))
w.answers = ["uncommittedChanges"]
w.choose = lambda *a, **k: w.answer()
w.busy = False
w.backend.review()
w.busy = True
w.pump(lambda: len(w.called("turn_done")) and not w.busy and len(sent("review/start")) > n, 5)
check("Review asks Codex for a review of what is not committed",
      sent("review/start")[-1]["params"]["target"] == {"type": "uncommittedChanges"})
check("and its findings are a reply, once", [a[0] for a in w.called("finish_reply")].count(
    "No problems found in the review.") == 1, str(w.called("finish_reply")))
w.busy = False
w.backend.compact()
w.busy = True
w.pump(lambda: not w.busy, 5)
check("Shorten conversation asks Codex to", sent("thread/compact/start"))
check("and says so when it is done", any("shortened to a summary" in a[0]
                                         for a in w.called("note")))
shown = []
w.show_text = lambda title, text, name, buttons=(): shown.append((title, text))
w.backend.diff = ""
w.backend.show_changes()
w.pump(lambda: shown)
check("Show changes with none from Codex shows Git's", shown and "+git line" in shown[-1][1],
      str(shown))
w.backend.usage_and_limits()
w.pump(lambda: len(shown) > 1)
check("Usage and limits says the account and the limits in words",
      "someone@example.org" in shown[-1][1] and "The 5-hour limit: 12 percent used" in shown[-1][1]
      and "The weekly limit: 40 percent used" in shown[-1][1], shown[-1][1])
w.backend.tool_servers()
w.pump(lambda: len(shown) > 2)
check("Tool servers lists each with its tools", "nixos, working" in shown[-1][1] and
      "nix_versions" in shown[-1][1], shown[-1][1])
w.answers = [("tidy", "/skills/tidy/SKILL.md")]
w.backend.skills()
w.pump(lambda: w.backend.attachments)
w.send_and_wait("tidy it")
check("a skill goes with the next message", {"type": "skill", "name": "tidy",
                                            "path": "/skills/tidy/SKILL.md"} in
      sent("turn/start")[-1]["params"]["input"], str(sent("turn/start")[-1]))
old = w.session
w.backend.fork()
w.pump(lambda: w.session != old)
check("Copy conversation goes on in a copy", sent("thread/fork")[-1]["params"]["threadId"] == old
      and w.session != old)
w.last_prompt = "tidy it"
w.confirm = lambda text: True
w.backend.take_back()
w.pump(lambda: w.called("put_command"))
check("Take back forgets the last piece of work, and puts the message back",
      sent("thread/revert") and w.called("put_command")[-1][0] == "tidy it")
w.answers = ["echo hi"]
w.backend.run_command()
w.pump(lambda: any("Your command" in a[0] for n, a in w.calls if n == "entry"), 5)
check("Run a command: its output goes in the conversation", any(
    "shell output here" in a[0] for n, a in w.calls if n == "entry"))
rows = w.backend.command_rows()
check("Commands lists every one of Codex's own things, with its key",
      len(rows) == len(cx.ACTIONS) and rows[0][1].endswith("(Control+Shift+R)"), str(rows[:2]))
keys = [k for _a, _n, _w, k, _f in cx.ACTIONS if k]
check("and no two have the same key", len(keys) == len(set(keys)), str(keys))

print("== Codex: signing in, and follow-ups")
check("signed in", cx.sign_in_state() is True)
scene("notsignedin")
check("not signed in", cx.sign_in_state() is False)
scene("")
holder = [None]
check("follow-ups are made by codex exec and cleaned up", cx.suggestions_for(
    "what now", "Do this.", holder) == ["Show me the file_names", "Run the tests",
                                        "Explain the last step"])
args = standin("suggest")[-1]["args"]
check("read only, nothing saved, no web", "--ephemeral" in args and "read-only" in args and
      'web_search="disabled"' in args, str(args))
check("Codex's help names every key", all(k in cx.HELP for k in keys if not k.endswith("Enter")))

# ---------- Claude ----------
print("== Claude Code Window: unchanged by the move to sonaagent")
# The help as it was before the move (its SHA-256). When the help is
# changed on purpose, put the new one's here.
check("its help is word for word as before", hashlib.sha256(cl.HELP.encode()).hexdigest() ==
      "fca4093174a295ea9d74bf8c5493b777c0086cd08f10a1efca49a69c4f4926e7",
      hashlib.sha256(cl.HELP.encode()).hexdigest())
check("the files it keeps are where they were", [os.path.basename(p) for p in (
    cl.SETTINGS, cl.HISTORY, cl.SESSIONS)] == ["claude.json", "claude-history.json",
                                               "claude-sessions.json"])
w = fresh(cl.CLAUDE)
fake = object()
w.backend.claude = fake
b = w.backend
b.on_line(fake, {"type": "system", "subtype": "init", "session_id": "s-1",
                 "permissionMode": "plan", "slash_commands": ["compact", "color"],
                 "terminal_slash_commands": ["color"]})
check("its conversation number is kept", w.session == "s-1")
check("and its permission mode told", w.called("mode_changed") == [("plan",)])
for piece in ("Hello ", "there"):
    b.on_line(fake, {"type": "stream_event", "parent_tool_use_id": None, "event": {
        "type": "content_block_delta", "delta": {"type": "text_delta", "text": piece}}})
b.on_line(fake, {"type": "stream_event", "parent_tool_use_id": "helper", "event": {
    "type": "content_block_delta", "delta": {"type": "text_delta", "text": "not mine"}}})
check("the reply in pieces, not a helper's", [a[0] for a in w.called("reply_piece")] ==
      ["Hello ", "there"])
b.on_line(fake, {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
    {"type": "text", "text": "Hello there"},
    {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "pytest"}}]}})
check("then whole", w.called("finish_reply") == [("Hello there", False)])
check("and what it does, in words", w.called("tool_line") == [("running tests: pytest", "t1",
                                                               False)], str(w.called("tool_line")))
b.on_line(fake, {"type": "user", "message": {"content": [
    {"type": "tool_result", "tool_use_id": "t1", "is_error": True}]}})
check("tests that failed", w.called("tool_finished") == [("t1", True)])
b.on_line(fake, {"type": "result", "is_error": False})
check("the end of the work", w.called("turn_done") == [(None, False)])
b.on_line(fake, {"type": "assistant", "error": "authentication_failed", "message": {
    "content": [{"type": "text", "text": "Not logged in · Please run /login"}]}})
b.on_line(fake, {"type": "result", "is_error": True, "result": "Not logged in"})
check("not signed in, from its words", w.called("turn_done")[-1] ==
      ("Not logged in · Please run /login", True), str(w.called("turn_done")))
b.on_line(object(), {"type": "result"})
check("lines from a claude program that was ended are left alone",
      len(w.called("turn_done")) == 2)
check("Commands: its own, and not the ones for a terminal", [k for k, _ in b.command_rows()]
      == ["compact"], str(b.command_rows()))

print()
print(f"{passed[0]} checks passed, {len(failures)} failed.")
sys.exit(1 if failures else 0)
