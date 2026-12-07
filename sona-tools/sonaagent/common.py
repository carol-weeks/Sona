"""Parts of the agent windows that are the same for every coding agent:
settings files, plain text from Markdown, speech, words for commands, and
the programs a window started. (sonaagent/__init__.py says how the parts
fit together.)"""

import datetime
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import threading
import time


# ---------- settings ----------

def load_json(path, kind):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return kind()
    return data if isinstance(data, kind) else kind()


def save_json(path, data, private=False):
    """Written under another name and given its own when it is whole, so a
    write that is cut short never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def names(choices):
    """{key: the short name} of SPEAK or MODES."""
    return {choice[0]: choice[1] for choice in choices}


def lines_of(choices):
    """[(key, the line for a list)] of SPEAK or MODES."""
    return [(choice[0], choice[2]) for choice in choices]


def short_path(path):
    """A folder as it is said: ~ for the home folder."""
    home = os.path.expanduser("~")
    if path == home:
        return "your home folder"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def one_line(text, limit=120):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."



# ---------- speech ----------

def to_reader(text, kind, source):
    """Hands the text to the screen reader to speak with its own voice
    (Linda's agentSpeech add-on), the way sona-agent-speech does; keep the
    two alike. False if no screen reader took it. No parent processes are
    named: they are for telling whether a reply was already read in a
    terminal, and this is no terminal."""
    folder = os.environ.get("XDG_RUNTIME_DIR")
    if not folder:
        return False
    request = json.dumps({"kind": kind, "text": text, "source": source,
                          "pids": []}).encode() + b"\n"
    # The add-on takes a megabyte at most. A longer reply is in the window
    # to read; cutting it off here would send half a line of JSON.
    if len(request) > 1000000:
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(os.path.join(folder, "sona-agent-speech.sock"))
            s.sendall(request)
            return s.recv(16) == b"ok\n"
    except OSError:
        return False


def spd_say(text):
    """Speech Dispatcher, when no screen reader can be handed the text.
    "--": a text that starts with a dash is text, not an option."""
    spd = shutil.which("spd-say")
    if not spd:
        return False
    try:
        subprocess.Popen([spd, "-P", "important", "--", text], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


class Plain:
    """Claude writes Markdown. This turns it into plain text to read, one
    line at a time as the reply comes in: no stars, hashes or backticks,
    which a screen reader says aloud. Code keeps every character, between
    a line "Code:" and a line "End of code.".

    spoken: for reading aloud, not for showing. Code is left out, as
    sona-agent-speech leaves it out of replies in the terminal (it is in
    the conversation to read), a link is only its words, and list lines
    have no dash."""

    def __init__(self, spoken=False):
        self.spoken = spoken
        self.code = False
        self.rest = ""
        self.blank = True      # the line before was empty (or none yet)

    def feed(self, text, last=False):
        """The whole lines in what has come so far, made plain. The last
        piece of a line waits for its end, unless this is the end."""
        self.rest += text
        out = []
        while "\n" in self.rest:
            line, self.rest = self.rest.split("\n", 1)
            out.append(self.line(line))
        if last and self.rest:
            out.append(self.line(self.rest))
            self.rest = ""
        return "".join(line + "\n" for line in out if line is not None)

    def line(self, line):
        line = line.rstrip()
        bare = line.strip()
        if bare.startswith("```"):
            self.code = not self.code
            if self.spoken:
                return None
            self.blank = False
            if self.code:
                kind = bare[3:].strip()
                return f"Code, {kind}:" if kind else "Code:"
            return "End of code."
        if self.code:
            return None if self.spoken else line
        # A table: the line of dashes under its heading says nothing, and
        # the bars between the cells become commas.
        if "|" in bare and re.fullmatch(r"[\s|:-]+", bare) and "-" in bare:
            return None
        if len(bare) > 1 and bare.startswith("|") and bare.endswith("|"):
            line = ", ".join(cell.strip() for cell in bare.strip("|").split("|"))
        # A rule (---) is only a break.
        if re.fullmatch(r"([-*_])(\s*\1){2,}", bare):
            line = ""
        line = re.sub(r"^(\s*)#{1,6}\s+", r"\1", line)
        line = re.sub(r"^(\s*)(>\s?)+", r"\1", line)      # a quoted line
        line = re.sub(r"^(\s*)[-*+]\s+", r"\1" if self.spoken else r"\1- ", line)
        # Inside `backticks` every character stays: __init__ is a name,
        # not bold. Outside them the marks for bold and italic go.
        parts = re.split(r"(`[^`]+`)", line)
        for i, part in enumerate(parts):
            if len(part) > 2 and part.startswith("`") and part.endswith("`"):
                parts[i] = part[1:-1]
                continue
            part = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                          lambda m: m.group(1) if self.spoken or m.group(1) == m.group(2)
                          else f"{m.group(1)} ({m.group(2)})", part)
            part = re.sub(r"\*\*(.+?)\*\*", r"\1", part)
            part = re.sub(r"(?<!\w)__(.+?)__(?!\w)", r"\1", part)
            part = re.sub(r"(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*(?![\w*])", r"\1", part)
            parts[i] = part
        line = "".join(parts)
        # One empty line between paragraphs is enough.
        if not line.strip():
            if self.blank:
                return None
            self.blank = True
            return ""
        self.blank = False
        return line


def plain(text):
    return Plain().feed(text, last=True).rstrip("\n")


def for_speech(text):
    """A reply as it is read aloud (see Plain)."""
    return Plain(spoken=True).feed(text, last=True).strip()



# ---------- what an agent does, in words ----------

# A web address in the conversation: one that starts with http://, https://
# or www. It ends at a space, or at a sign that can't be part of it.
LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"'`]+", re.IGNORECASE)


def links_in(text):
    """The web addresses in a text, as (start, end, address). A full stop,
    comma or the like right after an address is the sentence's, not the
    address's, and so is a closing bracket that has no opening one in it."""
    found = []
    for m in LINK.finditer(text):
        url = m.group(0)
        while url:
            if url[-1] in ".,;:!?":
                url = url[:-1]
            elif url[-1] in ")]}" and url.count(url[-1]) > url.count("([{"[")]}".index(url[-1])]):
                url = url[:-1]
            else:
                break
        if len(url) > len("www."):
            found.append((m.start(), m.start() + len(url), url))
    return found


def full_link(url):
    return url if "://" in url else "https://" + url


def clip(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:limit].rstrip() + " ... (more)"


def file_words(path):
    """A file as it is said: its name, then the folder it is in."""
    path = str(path or "").rstrip("/") or str(path or "")
    name, folder = os.path.basename(path) or path, os.path.dirname(path)
    return f"{name}, in {short_path(folder)}" if folder else name


def several(names):
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    if len(names) <= 4:
        return "; ".join(names[:-1]) + "; and " + names[-1]
    return f"{len(names)} files: " + "; ".join(names[:4]) + f"; and {len(names) - 4} more"


# A command that runs tests or waits on checks: Claude is "running tests",
# and the window says how they are going until they finish (see
# Window.watch_tests).
TESTS = re.compile(
    r"\b(pytest|unittest|tox|nox|jest|vitest|mocha|rspec|phpunit|ctest|bats)\b"
    r"|\b(npm|yarn|pnpm|bun)\s+(run\s+)?test"
    r"|\b(cargo|go|mvn|gradle|dotnet|mix|deno|zig)\s+test\b"
    r"|\bmake\s+(test|check)\b"
    r"|\bnix\s+flake\s+check\b"
    r"|\bnix(-build|\s+build)\b[^|;&]*\b(checks?|tests?)\b"
    r"|\bgh\s+(pr\s+checks|run\s+watch)\b"
    r"|[\w./-]*\btests?[\w-]*\.(sh|py)\b")


TEST_UPDATE = 60       # seconds between "the tests are still running"


def is_test_command(command):
    return bool(TESTS.search(str(command or "")))


def command_words(given):
    """A command in words, to follow "Claude is ": what it does, for the
    things whose words are plainer than the command (deleting, moving,
    copying, making a folder, running tests), else the command itself."""
    command = str(given.get("command", ""))
    what = str(given.get("description") or "").strip()
    if is_test_command(command):
        checks = re.search(r"\bgh\s+(pr\s+checks|run\s+watch)\b", command)
        head = "waiting on GitHub's checks" if checks else "running tests"
        return f"{head}: " + one_line(what or command, 300)
    first = re.split(r"&&|\|\||;|\|", command, maxsplit=1)[0]
    try:
        words = shlex.split(first)
    except ValueError:
        words = first.split()
    while words and (words[0] in ("sudo", "command", "env") or "=" in words[0]):
        words = words[1:]
    if words:
        verb = os.path.basename(words[0])
        names = [w for w in words[1:] if not w.startswith("-")]
        files = [file_words(n) for n in names]
        if verb in ("rm", "rmdir", "trash", "trash-put", "gio") and files:
            if verb == "gio" and (not names or names[0] != "trash"):
                pass
            else:
                files = files[1:] if verb == "gio" else files
                if files:
                    return "deleting " + several(files)
        if verb == "mv" and len(files) >= 2:
            return f"moving {several(files[:-1])} to {files[-1]}"
        if verb == "cp" and len(files) >= 2:
            return f"copying {several(files[:-1])} to {files[-1]}"
        if verb == "mkdir" and files:
            return "making the folder " + several(files)
    return "running the command: " + one_line(command, 300)


def wanted(doing):
    """command_words' words after "Claude wants to ": deleting X, delete X."""
    if doing.startswith("running the command"):
        return "run a command"
    for ing, to in (("running tests", "run tests"), ("waiting on", "wait on"),
                    ("deleting", "delete"), ("moving", "move"), ("copying", "copy"),
                    ("making", "make")):
        if doing.startswith(ing):
            return to + doing[len(ing):]
    return doing


def command_start(command):
    """A start to offer for "Allow commands starting with": the program,
    and the next word too when it is a plain word, such as "git status"
    or "ssh root@example.net". The person can change it."""
    words = command.strip().split()
    if not words:
        return ""
    start = [words[0]]
    if len(words) > 1 and not words[1].startswith("-") and \
            not any(c in words[1] for c in "|;&<>'\"`$()\\*?"):
        start.append(words[1])
    return " ".join(start)


def when_words(stamp):
    then, now = datetime.datetime.fromtimestamp(stamp), datetime.datetime.now()
    clock = f"{then.hour % 12 or 12}:{then.minute:02d} {'AM' if then.hour < 12 else 'PM'}"
    days = (now.date() - then.date()).days
    if days == 0:
        return f"Today {clock}"
    if days == 1:
        return f"Yesterday {clock}"
    return f"{then:%B} {then.day}{'' if then.year == now.year else f', {then.year}'}, {clock}"


# ---------- the programs a window started ----------

# Every claude program this window started, to make sure none is left
# running when the window closes.
STARTED = []
STARTED_LOCK = threading.Lock()


def started(proc):
    # (Called from more than one thread: the follow-ups have their own.)
    with STARTED_LOCK:
        STARTED[:] = [p for p in STARTED if p.poll() is None] + [proc]


def end_all():
    """Ends what is still running of this window's own programs, by their
    numbers: asked first, and made to after three seconds."""
    for proc in STARTED:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass
    limit = time.monotonic() + 3
    for proc in STARTED:
        try:
            proc.wait(max(0, limit - time.monotonic()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass


def reap(proc, patience=4):
    """Waits for a program that was asked to end, and makes it end when
    it has not after patience seconds. Only its own process group, by its
    number."""
    try:
        proc.wait(patience)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass


# ---------- suggested follow-ups ----------

# What the small request for follow-ups is told. It is given the last
# message and the reply, and is not part of the conversation.
SUGGEST = ("You suggest what a person might say next to an AI assistant that helps with "
           "their computer and their code. You are given the person's last message and "
           "the assistant's reply. Write three short messages the person could send "
           "next. Each must ask the assistant to do, check or explain one concrete thing "
           "that fits this conversation, and the three must differ. If the assistant "
           "asked a question, write three likely answers instead. Write them as the "
           "person would type them: plain text, one per line, twelve words at most. No "
           "thanks, no small talk, no numbering, no quotes, nothing else.")


def suggest_request(prompt, reply):
    """What the small request for follow-ups is asked."""
    return (f"The person's last message:\n{clip(prompt, 2000)}\n\n"
            f"The assistant's reply:\n{reply[-6000:]}\n")


def suggestions_in(text):
    """The follow-ups in the answer to that request: up to three lines."""
    found = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line).strip()
        if len(line) > 1 and line[0] == line[-1] == '"':
            line = line[1:-1].strip()       # quotes round all of it, not inside it
        # Short enough to stand on its button whole: what is sent is
        # exactly what the button says, never more.
        if 3 <= len(line) <= 100 and line not in found:
            found.append(line)
    return found[:3]
