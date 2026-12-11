# checks/agent-windows-test.py: tests the agent windows' parts that need
# no screen: the Codex Window's backend (sona-tools/sona-codex) against a
# stand-in Codex app server (checks/codex-standin.py), the Antigravity
# Window's backend (sona-tools/sona-antigravity) against a stand-in agy
# that speaks the Agent Client Protocol (checks/agy-standin.py), the Claude Code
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
# Why it matters: what Codex (or Antigravity) says is turned into what a blind person hears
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
# And the stand-in agy, and a stand-in terminal that opens nothing (the
# Antigravity Window opens one to sign in, or for remote agents).
agy = os.path.join(BIN, "agy")
with open(agy, "w") as f:
    f.write(f"#!{sys.executable}\nimport runpy, sys\nsys.argv[0] = 'agy'\n"
            f"runpy.run_path({os.path.join(ROOT, 'checks', 'agy-standin.py')!r}, "
            "run_name='__main__')\n")
os.chmod(agy, stat.S_IRWXU)
terminal = os.path.join(BIN, "terminator")
with open(terminal, "w") as f:
    f.write(f"#!{sys.executable}\nimport json, os, sys\n"
            f"open({os.path.join(SCRATCH, 'terminal.log')!r}, 'a').write("
            "json.dumps(sys.argv[1:]) + '\\n')\n")
os.chmod(terminal, stat.S_IRWXU)
# And the stand-in claude (checks/claude-standin.py): never the real one,
# which would link the person's own account to Remote Control.
claude = os.path.join(BIN, "claude")
with open(claude, "w") as f:
    f.write(f"#!{sys.executable}\nimport runpy, sys\nsys.argv[0] = 'claude'\n"
            f"runpy.run_path({os.path.join(ROOT, 'checks', 'claude-standin.py')!r}, "
            "run_name='__main__')\n")
os.chmod(claude, stat.S_IRWXU)
os.environ.update(STANDIN_CLAUDE_LOG=os.path.join(SCRATCH, "claude.jsonl"),
                  STANDIN_CLAUDE_SCENE=os.path.join(SCRATCH, "claude-scene.json"))
os.environ.pop("CLAUDE_CONFIG_DIR", None)
os.environ["STANDIN_STATE"] = os.path.join(SCRATCH, "agy-state.json")
os.environ.pop("GEMINI_API_KEY", None)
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
ag = load("sona_antigravity", os.path.join(ROOT, "sona-tools", "sona-antigravity"))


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
        self.mode_now = self.settings["mode"]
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

# ---------- Antigravity ----------
os.environ["STANDIN_LOG"] = os.path.join(SCRATCH, "agy.jsonl")


def acp(method):
    return [e["message"] for e in standin("in") if e["message"].get("method") == method]


def wait_answer(n):
    return w.pump(lambda: len(standin("answer")) > n, 5)


print("== Antigravity: starting, and the program it runs")
scene("")
w = fresh(ag.ANTIGRAVITY)
check("it starts with no error", w.backend.start(w.folder) is None)
check("a conversation is started and its number kept",
      w.pump(lambda: w.session is not None) and w.session == "ses-new-1", str(w.session))
start = standin("start")[-1]
check("agy acp is run, with no flags when none are chosen", start["args"] == ["acp"],
      str(start["args"]))
check("with SONA_AGENT_SPEECH_OFF=1 (nothing is read twice)", start["speech_off"] == "1")
check("it works in the folder chosen", start["cwd"] == w.folder)
hello = acp("initialize")
check("it says hello first, as an ACP client, with its name", len(hello) == 1 and
      hello[0]["params"]["clientInfo"]["title"] == "Antigravity Window" and
      hello[0]["params"]["protocolVersion"] == 1, str(hello))
params = acp("session/new")[-1]["params"]
check("the new conversation is in the folder, with no more folders and no tool servers of "
      "the window's own", (params["cwd"], params["mcpServers"], params["additionalDirectories"])
      == (w.folder, [], []), str(params))
check("no permission mode is set when it is Ask first, Antigravity's own", not acp(
    "session/set_mode"))
check("Antigravity's models are listed", [m[0] for m in w.models] ==
      ["default", "gemini-3.1-pro", "gemini-3.8-flash"], str(w.models))
check("and the reasoning efforts of the model in use", w.backend.efforts() ==
      [("low", "Low"), ("high", "High")], str(w.backend.efforts()))
check("its commands and skills are known", [c[0] for c in w.backend.commands] ==
      ["goal", "compact", "plan", "grill-me"], str(w.backend.commands))

print("== Antigravity: a message and its reply")
w.send_and_wait("hello there")
check("the reply comes in pieces", "".join(a[0] for a in w.called("reply_piece")) ==
      "Hello from the stand-in. You said: hello there")
check("and whole, once", w.called("finish_reply") ==
      [("Hello from the stand-in. You said: hello there", False)], str(w.called("finish_reply")))
check("the end of the work is told, with no trouble", w.called("turn_done")[-1] == (None, False))
check("the message goes as text", acp("session/prompt")[-1]["params"]["prompt"] ==
      [{"type": "text", "text": "hello there"}])

print("== Antigravity: what it does, in words")
w.send_and_wait("use tools")
lines = [a[0] for a in w.called("tool_line")]
check("a command", "running the command: ls -la" in lines, str(lines))
check("a file it edits, by name then folder", any(
    line.startswith("editing notes.txt, in ") for line in lines), str(lines))
check("a search", "searching the web for sona linux" in lines, str(lines))
check("its changes are kept for Show changes", "+new" in ag.diff_text(w.backend.diffs))
check("the reply after the tools", w.called("finish_reply")[-1][0] == "All done with the tools.")
w.send_and_wait("please run tests")
check("tests are named as tests", any(a[0] == "running tests: pytest -q"
                                      for a in w.called("tool_line")))
check("and their failure is told", ("t4", True) in w.called("tool_finished"),
      str(w.called("tool_finished")))
w.send_and_wait("commentary")
check("a note on the way and the answer are both replies",
      [a[0] for a in w.called("finish_reply")[-2:]] == ["I will look first.", "Here is the answer."],
      str(w.called("finish_reply")[-2:]))
check("a file it reads", any(a[0] == "reading README.txt, in /src" for a in w.called("tool_line")))
w.send_and_wait("make a plan")
plan = [a for n, a in w.calls if n == "entry" and "Antigravity's plan" in a[0]]
check("its plan is written in the conversation, each step with how far it is",
      plan and "1. Read the code (done)" in plan[-1][0] and "2. Fix it (doing now)" in plan[-1][0],
      str(plan))

print("== Antigravity: when it goes wrong")
n = len(w.called("finish_reply"))
w.send_and_wait("fail please")
check("its report of trouble is told in plain words, not read as a reply",
      w.called("turn_done")[-1] == ("The model is overloaded.", False) and
      len(w.called("finish_reply")) == n, str(w.called("turn_done")[-1]))
w.send_and_wait("unauthorized")
check("not signed in is told as such", w.called("turn_done")[-1][1] is True)
w.send_and_wait("refuse")
check("a refusal is told", w.called("turn_done")[-1][0] == "Antigravity refused to do this.")

print("== Antigravity: permission")
n = len(standin("answer"))
w.answers = [1]
w.send_and_wait("ask command")
head, details, always, command = w.called("permission_dialog")[-1]
check("it asks in words what the command does", head == "Antigravity wants to run a command.",
      head)
check("with the command", "Command: echo hi > note.txt" in details, details)
check("Allow always is there, as Antigravity offers it", bool(always), always)
check("Allow: allow once", standin("answer")[-1]["got"] == {
    "outcome": {"outcome": "selected", "optionId": "allow"}}, str(standin("answer")[-1:]))
for answer, option in ((2, "always"), (3, "deny")):
    w.answers = [answer]
    w.send_and_wait("ask command")
    check(f"{'Allow always' if answer == 2 else 'Deny'}: its option",
          standin("answer")[-1]["got"]["outcome"]["optionId"] == option)
w.answers = [4, "use printf instead"]
w.send_and_wait("ask command")
check("Deny and say why: denied, and the why goes as the next message",
      standin("answer")[-1]["got"]["outcome"]["optionId"] == "deny" and
      w.called("send")[-1] == ("I said no to that. use printf instead",), str(w.called("send")))
w.answers = [NONE]
w.send_and_wait("ask command")
check("a dialog that went away answers cancelled", standin("answer")[-1]["got"] ==
      {"outcome": {"outcome": "cancelled"}}, str(standin("answer")[-1:]))
w.answers = [1]
w.send_and_wait("ask edit")
head, details, always, command = w.called("permission_dialog")[-1]
check("a new file: what and where", head.startswith("Antigravity wants to create new.txt, in "),
      head)
check("with the change itself", "+hello" in details, details)
w.answers = ["Blue"]
n = len(w.called("ask_question"))
w.send_and_wait("ask question")
question, options, kwargs = w.called("ask_question")[-1]
check("a question with its choices, and room for an answer of one's own, in one dialog",
      len(w.called("ask_question")) == n + 1 and "Which colour?" in question and
      options == [("Red", ""), ("Blue", "")] and kwargs.get("other") is True,
      str(w.called("ask_question")[-1]))
check("the choice goes back as its value", standin("answer")[-1]["got"] ==
      {"action": "accept", "content": {"colour": "blue"}}, str(standin("answer")[-1:]))
w.answers = ["purple"]
w.send_and_wait("ask question")
check("an answer of one's own goes in its own field", standin("answer")[-1]["got"] ==
      {"action": "accept", "content": {"colour_write_in": "purple"}}, str(standin("answer")[-1:]))

print("== Antigravity: stopping, ending, resuming")
w.busy = True
w.backend.send("slow work")
w.pump(lambda: w.backend.turn is not None and w.called("reply_piece")[-1:] == [(".",)])
w.backend.interrupt()
check("Stop ends the work", w.pump(lambda: w.called("turn_done")[-1:] == [(None, False)] and
                                   not w.busy, 5))
check("by telling Antigravity to", acp("session/cancel"))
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
check("Resume lists earlier conversations, newest first",
      got and [c["id"] for c in got[0]] == ["ses-old-1", "ses-old-2"] and
      got[0][0]["title"] == "fix the build", str(got))
check("but not the requests for follow-ups", got and "ses-suggest" not in
      [c["id"] for c in got[0]])
said = []
w.backend.conversation_text({"id": "ses-old-1", "folder": None}, said.append)
w.pump(lambda: said)
check("what was said in one, as Antigravity says it again", said == [[
    ("you", "fix the build"), ("antigravity", "The build is **fixed**.")]], str(said))
n = len(acp("session/resume"))
w.backend.start(w.folder, "ses-old-1")
check("it is carried on in the conversation it opened, not opened twice",
      w.pump(lambda: w.session == "ses-old-1") and len(acp("session/resume")) == n)
w.backend.start(w.folder, "ses-old-2")
check("one not opened yet is resumed by its number",
      w.pump(lambda: w.session == "ses-old-2") and
      acp("session/resume")[-1]["params"]["sessionId"] == "ses-old-2")
w.backend.start(w.folder, "ses-gone")
check("one that is gone is told as lost, after trying to load it too",
      w.pump(lambda: w.called("exited")) and w.called("exited")[-1][2] is True and
      acp("session/load")[-1]["params"]["sessionId"] == "ses-gone", str(w.called("exited")))
scene("slowload")
said = []
w.backend.conversation_text({"id": "ses-old-2", "folder": "/"}, said.append)
check("when agy is slow to answer, what was said is shown all the same",
      w.pump(lambda: said, 8) and said[0] == [("you", "write a poem"),
                                              ("antigravity", "Roses are red.")], str(said))
scene("slowresume")
ag.OPEN_LIMIT, limit = 1, ag.OPEN_LIMIT
n = len(w.called("exited"))
w.backend.start(w.folder, "ses-new-77")
check("when agy does not open an earlier conversation in time, the window goes on in a new "
      "one", w.pump(lambda: len(w.called("exited")) > n, 5) and
      w.called("exited")[-1][2] is True and not w.backend.running(), str(w.called("exited")))
ag.OPEN_LIMIT = limit
scene("")

w = fresh(ag.ANTIGRAVITY)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
w.busy = True
w.backend.send("crash now")
check("when Antigravity itself ends, it is told, with its last words",
      w.pump(lambda: w.called("exited"), 5) and w.called("exited")[-1][0] == 3 and
      "fell over" in w.called("exited")[-1][1], str(w.called("exited")))
check("and it is not running", not w.backend.running())

print("== Antigravity: settings during a conversation")
w = fresh(ag.ANTIGRAVITY)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
check("the model is changed in the conversation", w.backend.change(
    "model", "gemini-3.8-flash") == "asked" and w.pump(lambda: w.called("changed")) and
    w.called("changed")[-1][:3] == ("model", "gemini-3.8-flash", True), str(w.called("changed")))
check("and the efforts of that model are known", [e for e, _ in w.backend.efforts()] ==
      ["low", "medium", "high"])
w.backend.change("effort", "medium")
check("the reasoning effort", w.pump(lambda: w.called("changed")[-1][:3] ==
                                     ("effort", "medium", True)) and
      acp("session/set_config_option")[-1]["params"] == {
          "sessionId": w.session, "configId": "thought_level", "value": "medium"})
w.backend.change("effort", "max")
check("an effort it does not have is told, with its words", w.pump(
    lambda: w.called("changed")[-1][:3] == ("effort", "max", False)) and
    "max" in str(w.called("changed")[-1][3]), str(w.called("changed")[-1]))
w.backend.change("mode", "plan")
check("the permission mode", w.pump(lambda: w.called("changed")[-1][:3] == ("mode", "plan", True))
      and w.pump(lambda: ("plan",) in w.called("mode_changed")), str(w.called("mode_changed")))
w.backend.change("mode", "auto")
check("Auto, where it can't be had, is told why", w.pump(
    lambda: w.called("changed")[-1][:3] == ("mode", "auto", False)) and
    "not available" in str(w.called("changed")[-1][3]), str(w.called("changed")[-1]))

w = fresh(ag.ANTIGRAVITY)
w.settings.update(mode="plan", model="gemini-3.8-flash", effort="high")
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
w.send_and_wait("hello")
order = [e["message"]["method"] for e in standin("in")
         if e["pid"] == w.backend.server.proc.pid and e["message"]["method"] not in
         ("initialize", "session/update")]
check("what was chosen is set when a conversation starts, before the first message",
      order[:5] == ["session/new", "session/set_mode", "session/set_config_option",
                    "session/set_config_option", "session/prompt"], str(order))
check("the effort after the model", [m["params"]["configId"] for m in
                                     acp("session/set_config_option")[-2:]] ==
      ["model", "thought_level"])

for settings, flags in (({"mode": "full"}, ["acp", "--dangerously-skip-permissions"]),
                        ({"sandbox": True, "agent": "tidy"},
                         ["acp", "--sandbox", "--agent", "tidy"])):
    w = fresh(ag.ANTIGRAVITY)
    w.settings.update(settings)
    w.mode_now = w.settings["mode"]
    w.backend.start(w.folder)
    w.pump(lambda: w.session is not None)
    check(f"{', '.join(settings)}: agy is started with {' '.join(flags[1:])}",
          standin("start")[-1]["args"] == flags, str(standin("start")[-1]))
check("Full access sets no mode of Antigravity's", not [
    m for m in acp("session/set_mode") if m["params"]["modeId"] == "full"])
extra = os.path.join(SCRATCH, "extra")
os.makedirs(extra, exist_ok=True)
w = fresh(ag.ANTIGRAVITY)
w.settings["dirs"] = [extra, os.path.join(SCRATCH, "gone")]
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
check("more workspace folders go with the conversation (those that are there)",
      acp("session/new")[-1]["params"]["additionalDirectories"] == [extra])
server = w.backend.server
check("Full access needs agy started again", w.backend.change("mode", "full") == "done" and
      w.backend.restart)
w.settings["mode"] = w.mode_now = "full"
w.pump(lambda: w.called("begin"), 2)
check("which happens at once, in the same conversation", w.called("begin")[-1:] == [(w.session,)],
      str(w.called("begin")))
w.backend.start(w.folder, w.session)
w.pump(lambda: w.backend.server is not server and w.session)
check("with the new flag", standin("start")[-1]["args"] == ["acp", "--dangerously-skip-permissions"]
      and server.proc.poll() is not None or w.pump(lambda: server.proc.poll() is not None, 5))

print("== Antigravity: its own buttons")
w = fresh(ag.ANTIGRAVITY)
w.backend.start(w.folder)
w.pump(lambda: w.session is not None)
w.backend.compact()
w.busy = True
w.pump(lambda: w.called("turn_done"), 5)
check("Shorten conversation sends /compact", acp("session/prompt")[-1]["params"]["prompt"] ==
      [{"type": "text", "text": "/compact"}] and w.called("work"))
shown = []
w.show_text = lambda title, text, name, buttons=(): shown.append((title, text))
w.backend.usage_and_account()
check("Usage and account says how full its memory is, and what is chosen", shown and
      "0 percent full" in shown[-1][1] and "Model: Default." in shown[-1][1], str(shown))
w.backend.diffs = []
git_work = os.path.join(SCRATCH, "gitwork")
os.makedirs(git_work, exist_ok=True)
w.folder = git_work
w.tell = lambda text: shown.append(("tell", text))
w.backend.show_changes()
w.pump(lambda: len(shown) > 1, 25)
check("Show changes with none from Antigravity says so, or shows Git's",
      len(shown) > 1 and (shown[-1][0] == "tell" or "diff" in shown[-1][1]), str(shown[-1:]))
w.folder = os.path.join(SCRATCH, "work")
picture = os.path.join(SCRATCH, "work", "a.png")
open(picture, "wb").write(b"\x89PNG fake")
paper = os.path.join(SCRATCH, "work", "notes.txt")
open(paper, "w").write("notes")
w.backend.add_files([picture, paper])
w.send_and_wait("look at these")
blocks = acp("session/prompt")[-1]["params"]["prompt"]
check("attached pictures go as pictures, other files as links to them", blocks[1:] == [
    {"type": "image", "mimeType": "image/png", "data": "iVBORyBmYWtl", "uri": "file://" + picture},
    {"type": "resource_link", "uri": "file://" + paper, "name": "notes.txt"}], str(blocks))
w.choose = lambda *a, **k: w.answer()
w.answers = ["goal"]
w.backend.skills()
check("Commands and skills puts one in the message box", w.called("put_command")[-1][0] ==
      "/goal ", str(w.called("put_command")))
rows = w.backend.command_rows()
check("Commands lists every one of Antigravity's own things, with its key, then its slash "
      "commands", len(rows) == len(ag.ACTIONS) + 4 and rows[0][1].endswith("(Control+Shift+D)")
      and rows[-4][0] == "/goal", str(rows[:2]))
w.backend.command_chosen("/plan")
check("a slash command chosen there goes in the box", w.called("put_command")[-1][0] == "/plan ")
keys = [k for _a, _n, _w, k, _f in ag.ACTIONS if k]
check("no two have the same key", len(keys) == len(set(keys)), str(keys))
codex_keys = {name: k for _a, name, _w, k, _f in cx.ACTIONS}
check("the same key as in the Codex Window where the thing is the same", all(
    codex_keys.get(name) in (None, k) for _a, name, _w, k, _f in ag.ACTIONS), str(keys))
check("Antigravity's help names every key", all(k in ag.HELP for k in keys))

w.answers = [("add",), "fs", "npx -y server /tmp"]
w.ask_text = lambda *a, **k: w.answer()
w.backend.tool_servers()
w.pump(lambda: [n for n, a in w.calls if n == "note" and "MCP server" in a[0]], 10)
check("Tool servers: one is added with agy mcp add", standin("mcp")[-1]["args"] ==
      ["add", "fs", "--", "npx", "-y", "server", "/tmp"], str(standin("mcp")[-1:]))
check("and that is said", any('Added MCP server "fs"' in a[0] for n, a in w.calls
                              if n == "note"))
w.answers = [("server", "fs", True), "toggle"]
w.backend.tool_servers()
w.pump(lambda: standin("mcp")[-1]["args"][:1] == ["disable"], 10)
check("and switched off", standin("mcp")[-1]["args"] == ["disable", "fs"])
listed = ag.mcp_servers(ag.run_agy(["mcp", "list"])[1])
check("agy mcp list is read", listed == [("fs", "stdio", False, "npx -y server /tmp")], str(listed))
w.answers = [("install",), "/somewhere/demo"]
w.backend.plugins()
w.pump(lambda: standin("plugin")[-1:] and standin("plugin")[-1]["args"][0] == "install", 10)
check("Plugins: one is installed with agy plugin install", standin("plugin")[-1]["args"] ==
      ["install", "/somewhere/demo"])
check("agy plugin list is read", ag.plugins(ag.run_agy(["plugin", "list", "--json"])[1]) ==
      [("demo", True, "antigravity")])
offered = []
w.choose = lambda title, rows, *a, **k: offered.append(rows) or "tidy"
w.backend.choose_agent()
w.pump(lambda: w.called("change"), 10)
check("Agent lists Antigravity's own and yours", offered and [r[0] for r in offered[-1]] ==
      ["", "code-auditor", "tidy"], str(offered))
check("and the one chosen is set", w.called("change")[-1] == ("agent", "tidy"))
w.backend.whats_new()
w.pump(lambda: shown[-1][0] == "What's new in Antigravity", 10)
check("What's new in Antigravity shows its release notes", "stand-in's release notes" in
      shown[-1][1])
w.choose = lambda *a, **k: "remote"
w.backend.open_terminal()
TERM_LOG = os.path.join(SCRATCH, "terminal.log")


def terminal_lines(n=1):
    w.pump(lambda: os.path.exists(TERM_LOG) and len(open(TERM_LOG).readlines()) >= n, 5)
    return [json.loads(line) for line in open(TERM_LOG)] if os.path.exists(TERM_LOG) else []


term = terminal_lines()
check("Open in a terminal, with remote agents", term and "agy --remote-agent" in term[-1][-1],
      str(term))
w.backend.continue_last()
w.pump(lambda: w.called("carry_on"), 10)
check("Continue last conversation carries on the newest", w.called("carry_on") and
      w.called("carry_on")[-1][0]["id"] == "ses-old-1", str(w.called("carry_on")))
w.confirm = lambda text: True
w.backend.sign_out()
w.pump(lambda: w.called("sign_in_known"), 5)
check("Sign out signs out in agy", acp("logout") and w.called("sign_in_known")[-1] == (False,))

print("== Antigravity: signing in, and follow-ups")
check("signed in", ag.sign_in_state() is True)
scene("notsignedin")
check("not signed in", ag.sign_in_state() is False)
w = fresh(ag.ANTIGRAVITY)
w.backend.start(w.folder)
check("a window that opens signed out says so", w.pump(lambda: w.called("sign_in_known"), 5) and
      w.called("sign_in_known")[-1] == (False,))
w.choose = lambda title, rows, *a, **k: offered.append(rows) or "oauth-personal"
check("Sign in offers the ways Antigravity has, the API key only when there is one",
      ag.ANTIGRAVITY.sign_in(w) is False and [r[0] for r in offered[-1]] ==
      ["oauth-personal", "terminal-login"], str(offered[-1]))
check("and signs in through agy itself, in the web browser",
      w.pump(lambda: w.called("sign_in_known")[-1:] == [(True,)], 5) and
      acp("authenticate")[-1]["params"] == {"methodId": "oauth-personal"})
w.choose = lambda *a, **k: "terminal-login"
check("or in a terminal, and then looks every few seconds", ag.ANTIGRAVITY.sign_in(w) is True
      and terminal_lines(2)[-1][-1].startswith("agy acp --login"))
w = fresh(ag.ANTIGRAVITY)
w.backend.start(w.folder)
w.pump(lambda: w.called("sign_in_known"), 5)
check("and is not running then", not w.backend.running())
w.backend.start(w.folder)       # as the window does when a message is sent then
w.send_and_wait("hello")
check("a message while signed out says so", w.called("turn_done")[-1:] and
      w.called("turn_done")[-1][1] is True, str(w.called("turn_done")))
scene("")
holder = [None]
check("follow-ups are made by agy -p", ag.suggestions_for(
    "what now", "Do this.", holder) == ["Show me the file_names", "Run the tests",
                                        "Explain the last step"])
args = standin("suggest")[-1]["args"]
check("as JSON, with low effort, away from the folder", "json" in args and "low" in args and
      standin("suggest")[-1]["cwd"] == tempfile.gettempdir(), str(standin("suggest")[-1]))
check("and are off until switched on", ag.ANTIGRAVITY.load_settings({})["suggest"] is False
      and ag.ANTIGRAVITY.load_settings({"suggest": True})["suggest"] is True)
check("the files it keeps", [os.path.basename(p) for p in (ag.SETTINGS, ag.HISTORY, ag.SESSIONS)]
      == ["antigravity.json", "antigravity-history.json", "antigravity-sessions.json"])

# ---------- Claude ----------
print("== Claude Code Window: unchanged by the move to sonaagent")
# The help as it was before the move (its SHA-256), with Remote Control's
# lines added since. When the help is changed on purpose, put the new
# one's here.
check("its help is word for word as before", hashlib.sha256(cl.HELP.encode()).hexdigest() ==
      "b7928cbb18fab291615079e18c73290df5d0c5bea16bf0806f693781927885fc",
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
      == ["compact", "remote-control"], str(b.command_rows()))


# ---------- Claude Code: Remote Control ----------
print("== Claude Code Window: Remote Control")
check("the claude found is the stand-in, never the real one", cl.claude_program() == claude,
      str(cl.claude_program()))


def claude_scene(**given):
    with open(os.environ["STANDIN_CLAUDE_SCENE"], "w") as f:
        json.dump(given, f)


def claude_in(subtype=None):
    out = []
    try:
        for line in open(os.environ["STANDIN_CLAUDE_LOG"]):
            entry = json.loads(line)
            if entry.get("what") != "in":
                continue
            m = entry["message"]
            if subtype is None or (m.get("request") or {}).get("subtype") == subtype:
                out.append(m)
    except OSError:
        pass
    return out


def said(w):
    """Everything the window said or wrote, in one text."""
    return " | ".join(str(a[0]) for n, a in w.calls
                      if n in ("note", "announce", "entry", "say_sent", "work") and a)


def started_claude(w, scene_given):
    claude_scene(**scene_given)
    open(os.environ["STANDIN_CLAUDE_LOG"], "w").close()
    check("it starts with no error", w.backend.start(w.folder) is None)
    w.pump(lambda: "hello" not in [k for k, _ in w.backend.waiting.values()])


class FakeGdk:
    class ModifierType:
        CONTROL_MASK, SHIFT_MASK, MOD1_MASK = 4, 1, 8


check("/rc, /remote-control, on, off and a name are Remote Control",
      [cl.rc_command(t) for t in ("/rc", " /remote-control ", "/rc off", "/rc On",
                                  "/rc Sona work", "/rcx", "please /rc", "/compact")]
      == [("toggle", None), ("toggle", None), ("off", None), ("on", None),
          ("on", "Sona work"), None, None, None])

w = fresh(cl.CLAUDE)
started_claude(w, {"auto": False})
args = json.loads(open(os.environ["STANDIN_CLAUDE_LOG"]).readline())["args"]
check("Claude Code is asked to give back the messages it takes in",
      "--replay-user-messages" in args and "stream-json" in args, str(args))
check("with Claude Code's answer off, it is off", w.backend.rc == "off"
      and not claude_in("remote_control"))
w.relabel = lambda: cl.CLAUDE.relabel(w)


class FakeButton:
    label = ""

    def set_label(self, text):
        self.label = text


w.rc_button = FakeButton()
w.relabel()
check("the button says it is off", w.rc_button.label == "Remote contro_l: off", w.rc_button.label)
check("F2 says it is off", "Remote Control: off." in cl.CLAUDE.status_extra(w))
check("a message from here is shown once, not as from the phone",
      w.send_and_wait("Hello Claude") and w.called("finish_reply")[-1][0] ==
      "You said: Hello Claude" and not w.called("work") and "From your phone" not in said(w),
      said(w))
sent_user = [m for m in claude_in() if m.get("type") == "user"]
check("it went with a number of its own", sent_user and len(sent_user[-1].get("uuid", "")) == 36,
      str(sent_user))
n = len(w.calls)
check("/rc in the message box is done by the window, not sent",
      cl.CLAUDE.own_command(w, "/rc") is True and not [
          m for m in claude_in() if m.get("type") == "user" and "/rc" in str(m)])
w.pump(lambda: w.backend.rc == "on")
asked = claude_in("remote_control")
check("it asks Claude Code to turn Remote Control on", asked and asked[-1]["request"] ==
      {"subtype": "remote_control", "enabled": True}, str(asked))
check("and it is on", w.backend.rc == "on" and w.backend.rc_link ==
      "https://claude.ai/code/session_standin")
words = " | ".join(str(a[0]) for name, a in w.calls[n:] if name == "announce")
check("it is said where to go on, and how to copy the link",
      "Remote Control is on. Open the Claude app on your phone, or claude.ai/code in a web "
      "browser, and choose this conversation. Control+Shift+L copies its link." in words, words)
check("the link is in the conversation, not read aloud",
      any("Its link: https://claude.ai/code/session_standin" in str(a[0])
          for a in w.called("entry")) and "https://" not in words)
check("the button and F2 say it is on", w.rc_button.label == "Remote contro_l: on"
      and "Remote Control: on." in cl.CLAUDE.status_extra(w)
      and "Remote Control: on." in cl.CLAUDE.working_extra(w))
cl.CLAUDE.copy_link(w)
check("Copy Remote Control link copies it",
      w.called("copy")[-1] == ("https://claude.ai/code/session_standin",
                               "Remote Control link copied."))
check("Commands lists Remote Control, with its state, once",
      [k for k, _ in w.backend.command_rows()].count("remote-control") == 1 and
      "(now on;" in dict(w.backend.command_rows())["remote-control"])
n = len(w.calls)
w.backend.claude.ask({"subtype": "standin_event", "event": "phone"})
w.pump(lambda: len(w.called("turn_done")) >= 2)
check("a message typed on the phone is shown as one, and Claude works on it",
      ("From your phone or the web: Hello from my phone",) in w.called("work"), said(w))
check("and said", ("Message from Remote Control: ", "Hello from my phone") in w.called("say_sent"))
check("that the phone is connected is said", "your phone or web browser is connected"
      in said(w))
check("and the reply to it is shown as any reply",
      w.called("finish_reply")[-1][0] == "You said: Hello from my phone")
n = len(w.calls)
w.backend.claude.ask({"subtype": "standin_event", "event": "drop"})
w.pump(lambda: "connected again" in said(w))
check("a lost connection is said, and when it is back",
      "Remote Control lost its connection" in said(w) and "connected again" in said(w)
      and w.backend.rc == "on")
w.Gdk = FakeGdk
check("Control+Shift+R turns it off", cl.CLAUDE.window_key(w, "R", 5) is True)
w.pump(lambda: w.backend.rc == "off")
check("and Claude Code is asked so", claude_in("remote_control")[-1]["request"] ==
      {"subtype": "remote_control", "enabled": False})
check("that it is off is said, and the button says so",
      "Remote Control is off." in said(w) and w.rc_button.label == "Remote contro_l: off")
check("Control+Shift+L with it off says why there is no link",
      cl.CLAUDE.window_key(w, "l", 5) and "There is no Remote Control link" in said(w))
check("other keys are left to the window", cl.CLAUDE.window_key(w, "R", 4) is False)
cl.CLAUDE.own_command(w, "/remote-control off")
check("off when off says so, and asks Claude Code nothing",
      "already off" in said(w) and claude_in("remote_control")[-1]["request"]["enabled"] is False
      and len(claude_in("remote_control")) == 2)
cl.CLAUDE.own_command(w, "/rc Kitchen laptop")
w.pump(lambda: w.backend.rc == "on")
check("/rc NAME turns it on with that name", claude_in("remote_control")[-1]["request"] ==
      {"subtype": "remote_control", "enabled": True, "name": "Kitchen laptop"}
      and 'choose "Kitchen laptop"' in said(w))
w.backend.claude.ask({"subtype": "standin_event", "event": "ended"})
w.pump(lambda: w.backend.rc == "off")
check("turned off on the phone: it is said, and it is off",
      "Remote Control is off: it was turned off on your phone" in said(w)
      and w.rc_button.label == "Remote contro_l: off", said(w))
w.backend.end()

print("== Claude Code Window: Remote Control at the start, and errors")
w = fresh(cl.CLAUDE)
w.relabel = lambda: None
started_claude(w, {"auto": True})
w.pump(lambda: w.backend.rc == "on")
check("Claude Code says it would be on at the start (remoteControlAtStartup): it is turned on",
      w.backend.rc == "on" and "as your Claude Code settings ask" in said(w), said(w))
check("Claude Code itself did not do it: the window asked, once",
      len(claude_in("remote_control")) == 1)
w.backend.end()
check("the window keeps the person's choice for the next start", w.backend.rc_wanted is True)
started_claude(w, {"auto": False})
w.pump(lambda: w.backend.rc == "on")
check("so a new conversation has it on again", w.backend.rc == "on")
w.backend.remote_control(False)
w.pump(lambda: w.backend.rc == "off")
w.backend.end()
started_claude(w, {"auto": True})
w.pump(lambda: False, 1)
check("and turned off in the window, it stays off for this window", w.backend.rc == "off"
      and not claude_in("remote_control"))
w.backend.end()

os.makedirs(os.path.join(HOME, ".claude"), exist_ok=True)
with open(os.path.join(HOME, ".claude", "settings.json"), "w") as f:
    json.dump({"remoteControlAtStartup": True}, f)
check("the setting is read from the scratch home's own settings", cl.remote_control_at_startup())
w = fresh(cl.CLAUDE)
w.relabel = lambda: None
started_claude(w, {})
w.pump(lambda: w.backend.rc == "on")
check("an older Claude Code that doesn't say: the person's own setting counts",
      w.backend.rc == "on")
w.backend.end()
os.remove(os.path.join(HOME, ".claude", "settings.json"))

w = fresh(cl.CLAUDE)
w.relabel = lambda: None
started_claude(w, {"auto": False, "available": False})
cl.CLAUDE.own_command(w, "/rc")
check("where Claude Code says it can't be offered, nothing is asked, and that is said",
      not claude_in("remote_control") and "Remote Control can't be used here" in said(w))
w.backend.end()

w = fresh(cl.CLAUDE)
w.relabel = lambda: None
started_claude(w, {"auto": False, "rc": "error"})
cl.CLAUDE.own_command(w, "/rc")
w.pump(lambda: "could not be turned on" in said(w))
check("Claude Code's reason is said in plain words",
      "Remote Control could not be turned on: Remote Control requires a claude.ai "
      "subscription. Run claude auth login to sign in with your claude.ai account." in said(w),
      said(w))
check("and it stays off", w.backend.rc == "off" and w.backend.rc_wanted is False)
w.backend.end()

w = fresh(cl.CLAUDE)
w.relabel = lambda: None
started_claude(w, {"auto": False, "rc": "nolink"})
cl.CLAUDE.own_command(w, "/rc on")
w.pump(lambda: w.backend.rc == "on")
cl.CLAUDE.copy_link(w)
check("on with no link: no link is made up", w.backend.rc_link is None
      and not w.called("copy") and "gave no link" in said(w))
w.backend.claude.ask({"subtype": "standin_event", "event": "policy"})
w.pump(lambda: w.backend.rc == "off")
check("the organisation's policy turning it off is said", "organisation's policy" in said(w))
w.backend.end()

w = fresh(cl.CLAUDE)
w.relabel = lambda: None
cl.CLAUDE.own_command(w, "/rc")
check("with Claude Code not running, it is kept for when it starts",
      w.backend.rc_wanted is True and "not running now" in said(w))
fake = object()
w.backend.claude = fake
w.backend.on_line(fake, {"type": "user", "isReplay": True, "uuid": "x",
                         "message": {"content": "an old message, on Resume"}})
check("messages given back while Remote Control is off are not taken for the phone's",
      not w.called("work") and "From your phone" not in said(w))
w.backend.rc = "on"
w.backend.on_line(fake, {"type": "user", "isReplay": True, "uuid": "y", "isSynthetic": True,
                         "message": {"content": "Claude Code's own note"}})
w.backend.on_line(fake, {"type": "user", "isReplay": True, "uuid": "z",
                         "message": {"content": "<local-command-stdout>x</local-command-stdout>"}})
check("nor Claude Code's own notes", not w.called("work"))
w.busy = True
w.backend.on_line(fake, {"type": "user", "isReplay": True, "uuid": "p",
                         "message": {"content": [{"type": "text", "text": "Also this"}]}})
check("one from the phone while Claude works is shown, and waits its turn",
      any("From your phone or the web: Also this" in str(a[0]) for a in w.called("entry"))
      and not w.called("work"))
w.backend.claude = None

# ---------- Permissions (Control+Shift+U), in every window ----------
print("== Permissions: rules and folders, in each agent's own files")
from sonaagent import permissions as perms  # noqa: E402  (loaded with the windows above)
check("each window has its rules", isinstance(cl.CLAUDE.permissions, perms.ClaudeRules)
      and isinstance(cx.CODEX.permissions, perms.CodexRules)
      and isinstance(ag.ANTIGRAVITY.permissions, perms.AntigravityRules))
check("in the agents' own files, in this home folder", [r.path for r in (
    cl.CLAUDE.permissions, cx.CODEX.permissions, ag.ANTIGRAVITY.permissions)] == [
    os.path.join(HOME, ".claude", "settings.json"),
    os.path.join(HOME, ".codex", "rules", "default.rules"),
    os.path.join(HOME, ".gemini", "antigravity-cli", "settings.json")])

c = perms.ClaudeRules(os.path.join(SCRATCH, "claude-settings.json"))
with open(c.path, "w") as f:
    json.dump({"theme": "dark", "permissions": {"defaultMode": "plan"}}, f)
os.chmod(c.path, 0o640)
c.add("allow", c.command_rule("npm   test"))
c.add("allow", c.change_rule(os.path.join(HOME, "notes"), True))
c.add("deny", c.change_rule("/etc/hosts", False))
with open(c.path) as f:
    data = json.load(f)
check("Claude Code: Bash(...:*), Edit(~/...) and Edit(//...), the rest left as it was",
      data == {"theme": "dark", "permissions": {
          "defaultMode": "plan", "allow": ["Bash(npm test:*)", "Edit(~/notes/**)"],
          "deny": ["Edit(//etc/hosts)"]}}, str(data))
check("the file keeps who may read it", stat.S_IMODE(os.stat(c.path).st_mode) == 0o640)
c.add("ask", "Bash(npm test:*)")
check("a rule is in one list only: the newest choice",
      ("ask", "Bash(npm test:*)") in c.rules() and ("allow", "Bash(npm test:*)") not in c.rules())
c.remove("ask", "Bash(npm test:*)")
check("and it can be removed", all(r != "Bash(npm test:*)" for _k, r in c.rules()))
w = fresh(cl.CLAUDE)
c.set_folders(w, [os.path.join(HOME, "more")])
check("Claude Code's more folders are its additionalDirectories",
      c.folders(w) == [os.path.join(HOME, "more")])
c.set_folders(w, [])
with open(c.path) as f:
    check("none left: the setting goes", "additionalDirectories" not in json.load(f)["permissions"])
with open(c.path, "w") as f:
    f.write("{not json")
try:
    c.add("allow", "Bash(ls:*)")
    refused = False
except perms.RulesError as e:
    refused = "can't be read" in str(e)
with open(c.path) as f:
    check("a settings file that can't be read is refused, and left as it was",
          refused and f.read() == "{not json")
check("words that are no command make no rule",
      c.command_rule("  ") is None and c.command_rule("echo (hi)") is None)

x = perms.CodexRules(os.path.join(SCRATCH, "codex-rules", "default.rules"))
os.makedirs(os.path.dirname(x.path))
with open(x.path, "w") as f:
    f.write('# mine\nprefix_rule(pattern=["git", "push"], decision="allow")\nother()\n')
check("Codex: the rules it wrote itself are listed", x.rules() == [("allow", "git push")])
x.add("forbidden", x.command_rule("rm -rf 'my dir'"))
with open(x.path) as f:
    check("a new one is written as Codex writes them",
          'prefix_rule(pattern=["rm", "-rf", "my dir"], decision="forbidden")' in f.read())
x.add("prompt", "git push")
check("one rule a command", x.rules().count(("prompt", "git push")) == 1
      and ("allow", "git push") not in x.rules())
x.remove("prompt", "git push")
with open(x.path) as f:
    text = f.read()
check("removing one keeps every other line", "# mine" in text and "other()" in text
      and "git push" not in text)
check("Codex has no rules for files: its more folders do that",
      x.change_rule("/srv", True) is None)

a = perms.AntigravityRules(os.path.join(SCRATCH, "agy", "settings.json"))
a.add("allow", a.command_rule("npm test"))
a.add("deny", a.change_rule("/srv", True))
with open(a.path) as f:
    check("Antigravity: command(...) and write_file(...) in its settings.json",
          json.load(f) == {"permissions": {"allow": ["command(npm test)"],
                                           "deny": ["write_file(/srv)"]}})

print("== Permissions: more folders reach Codex, and changes start the agent again")
extra = os.path.join(HOME, "extra")
os.makedirs(extra)
check("Codex keeps its more folders", cx.CODEX.load_settings({"dirs": [extra, 5]})["dirs"]
      == [extra])
w = fresh(cx.CODEX)
w.settings["dirs"] = [extra, os.path.join(HOME, "gone")]
check("it starts with no error", w.backend.start(w.folder) is None)
w.pump(lambda: w.session is not None)
params = sent("thread/start")[-1]["params"]
check("the folders that are there are Codex's writable roots",
      params.get("config", {}).get("sandbox_workspace_write.writable_roots") == [extra],
      str(params))
w.backend.change("mode", "untrusted")
check("and stay so when the permission mode is changed",
      w.backend.pending["sandboxPolicy"]["writableRoots"] == [extra]
      and cx.SANDBOX["workspace-write"]["writableRoots"] == [], str(w.backend.pending))
w.backend.permissions_changed()
check("a change in Permissions starts Codex again, carrying on",
      w.backend.restart and w.called("reload_agent") == [()])
w.backend.end()
w = fresh(ag.ANTIGRAVITY)
w.backend.permissions_changed()
check("and Antigravity", w.backend.restart and w.called("reload_agent") == [()])
w = fresh(cl.CLAUDE)
w.backend.permissions_changed()
check("and Claude Code", w.called("reload_agent") == [()])

print()
print(f"{passed[0]} checks passed, {len(failures)} failed.")
sys.exit(1 if failures else 0)
