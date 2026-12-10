"""Permission rules and extra folders, for the Permissions dialog
(Control+Shift+U) in every agent window.

Each agent keeps its rules in its own files, in its own words, and this is
where they are read and changed. Nothing here needs GTK, so it can be
tried without a window (checks/agent-windows-test.py).

    ClaudeRules       ~/.claude/settings.json: permissions.allow, ask and
                      deny ("Bash(npm test:*)", "Edit(~/notes/**)"), and
                      permissions.additionalDirectories for more folders
    CodexRules        ~/.codex/rules/default.rules: prefix_rule(...) lines
                      (allow, prompt, forbidden), the same file Codex adds
                      to when you choose "always" in a terminal; more
                      folders are the window's own setting, given to Codex's
                      sandbox as its writable roots
    AntigravityRules  ~/.gemini/antigravity-cli/settings.json:
                      permissions.allow and deny ("command(npm test)",
                      "write_file(/home/me/notes)"); more folders are the
                      window's own "Workspace folders"

Rules in the agent's own files count in its terminal too. A file that is
there but can't be read as it should be is never written over: the change
is refused, and RulesError says why.
"""

import json
import os
import re
import shlex
import tempfile


class RulesError(Exception):
    pass


def home_short(path):
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def write_atomic(path, text):
    """path's new contents, all at once: a half-written settings file would
    stop the agent from starting. The file keeps who may read it."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = 0o600
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".sona-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Rules:
    """One agent's rules and folders. kinds: (key, the words for a rule of
    that kind). The window uses the methods below; what an agent can't do
    is None or False."""

    kinds = [("allow", "Allowed without asking"), ("deny", "Never allowed")]
    allow_kind = "allow"
    deny_kind = "deny"
    where = ""            # the file the rules are kept in, in words
    own_example = ""      # what a rule typed by hand looks like; "" when it can't be

    def rules(self):
        """[(kind, rule)]: rule is what is kept in the file."""
        return []

    def show(self, rule):
        """A rule in the words the list shows."""
        return rule

    def add(self, kind, rule):
        raise NotImplementedError

    def remove(self, kind, rule):
        raise NotImplementedError

    def command_rule(self, command):
        """The rule for a command and anything that starts with it, or
        None when the words are no command."""
        return None

    def change_rule(self, path, folder):
        """The rule that lets the agent change a file, or a folder and
        everything in it, or None when the agent has no such rule."""
        return None

    # More folders the agent may work in, besides the window's folder. By
    # default the window's own "dirs" setting; ui is the window.
    def folders(self, ui):
        return [d for d in ui.settings.get("dirs") or [] if isinstance(d, str)]

    def set_folders(self, ui, dirs):
        ui.settings["dirs"] = list(dirs)
        ui.save()


class JsonRules(Rules):
    """Rules kept as lists in a JSON settings file, under "permissions"."""

    path = None

    def read(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            raise RulesError(f"{home_short(self.path)} can't be read ({e}), so it was left "
                             "as it is. Correct it in a text editor first.") from None
        if not isinstance(data, dict) or not isinstance(data.get("permissions", {}), dict):
            raise RulesError(f"{home_short(self.path)} isn't laid out as expected, so it was "
                             "left as it is.")
        return data

    def write(self, data):
        write_atomic(self.path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    def rules(self):
        perms = self.read().get("permissions") or {}
        out = []
        for kind, _words in self.kinds:
            got = perms.get(kind)
            if isinstance(got, list):
                out += [(kind, r) for r in got if isinstance(r, str)]
        return out

    def change_list(self, key, how):
        data = self.read()
        perms = data.setdefault("permissions", {})
        now = perms.get(key)
        if now is not None and not isinstance(now, list):
            raise RulesError(f"permissions.{key} in {home_short(self.path)} isn't a list, so "
                             "it was left as it is.")
        new = how(list(now or []))
        if new:
            perms[key] = new
        else:
            perms.pop(key, None)
        self.write(data)

    def add(self, kind, rule):
        # A rule is in one list only: the newest choice counts.
        for other, _words in self.kinds:
            if other != kind and rule in [r for k, r in self.rules() if k == other]:
                self.change_list(other, lambda rs: [r for r in rs if r != rule])
        self.change_list(kind, lambda rs: rs if rule in rs else rs + [rule])

    def remove(self, kind, rule):
        self.change_list(kind, lambda rs: [r for r in rs if r != rule])


class ClaudeRules(JsonRules):
    kinds = [("allow", "Allowed without asking"), ("ask", "Always asks first"),
             ("deny", "Never allowed")]
    own_example = ("For example Bash(npm test:*) for a command, Edit(~/notes/**) for a "
                   "folder, Read(~/.ssh/**) to keep it from reading a folder, or "
                   "WebFetch(domain:github.com).")

    def __init__(self, path=None):
        self.path = path or os.path.expanduser("~/.claude/settings.json")
        self.where = home_short(self.path)

    def command_rule(self, command):
        command = " ".join(command.split())
        if not command or "(" in command or ")" in command:
            return None
        return f"Bash({command}:*)"

    def change_rule(self, path, folder):
        # Claude Code's paths: ~/ for the home folder, // for one from the
        # top (a single / would be from the settings file's own folder).
        short = home_short(path)
        where = short if short.startswith("~") else "/" + path
        return f"Edit({where}/**)" if folder else f"Edit({where})"

    def folders(self, ui):
        got = (self.read().get("permissions") or {}).get("additionalDirectories")
        return [d for d in got if isinstance(d, str)] if isinstance(got, list) else []

    def set_folders(self, ui, dirs):
        dirs = list(dirs)
        self.change_list("additionalDirectories", lambda _old: dirs)


class AntigravityRules(JsonRules):
    own_example = ("For example command(npm test) for a command, write_file(/home/me/notes) "
                   "for a folder, read_file(/home/me/.ssh) to keep it from reading a "
                   "folder, or execute_url(*).")

    def __init__(self, path=None):
        self.path = path or os.path.expanduser("~/.gemini/antigravity-cli/settings.json")
        self.where = home_short(self.path)

    def command_rule(self, command):
        command = " ".join(command.split())
        if not command or "(" in command or ")" in command:
            return None
        return f"command({command})"

    def change_rule(self, path, folder):
        return f"write_file({path})"


# Codex: one rule a line, as Codex itself writes them.
CODEX_RULE = re.compile(r'^\s*prefix_rule\(\s*pattern\s*=\s*(\[[^\]]*\])\s*,\s*'
                        r'decision\s*=\s*"(allow|prompt|forbidden)"\s*\)\s*$')


class CodexRules(Rules):
    kinds = [("allow", "Allowed without asking"), ("prompt", "Always asks first"),
             ("forbidden", "Never allowed")]
    deny_kind = "forbidden"

    def __init__(self, path=None):
        self.path = path or os.path.expanduser("~/.codex/rules/default.rules")
        self.where = home_short(self.path)

    def lines(self):
        try:
            with open(self.path) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []
        except (OSError, UnicodeDecodeError) as e:
            raise RulesError(f"{self.where} can't be read ({e}), so it was left as it is.") \
                from None

    @staticmethod
    def parse(line):
        m = CODEX_RULE.match(line)
        if not m:
            return None
        try:
            words = json.loads(m.group(1))
        except ValueError:
            return None
        if not words or not all(isinstance(w, str) for w in words):
            return None
        return m.group(2), shlex.join(words)

    @staticmethod
    def line(kind, rule):
        return (f"prefix_rule(pattern={json.dumps(shlex.split(rule))}, "
                f'decision="{kind}")')

    def rules(self):
        return [got for got in map(self.parse, self.lines()) if got]

    def show(self, rule):
        return f"commands starting with {rule}"

    def add(self, kind, rule):
        kept = [ln for ln in self.lines() if (self.parse(ln) or (None, None))[1] != rule]
        write_atomic(self.path, "\n".join(kept + [self.line(kind, rule)]) + "\n")

    def remove(self, kind, rule):
        kept = [ln for ln in self.lines() if self.parse(ln) != (kind, rule)]
        write_atomic(self.path, "\n".join(kept) + ("\n" if kept else ""))

    def command_rule(self, command):
        try:
            words = shlex.split(command)
        except ValueError:
            return None
        return shlex.join(words) if words else None
