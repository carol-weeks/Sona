"""AI helper speech: Claude Code's and Codex's alerts and replies, spoken by
the screen reader itself.

Sona's sona-agent-speech, which those programs run when they need you or
have finished, hands its text to this add-on over a socket only this user
can reach. Before, it spoke through speech-dispatcher, a second voice the
screen reader knew nothing about: a reply was read as it appeared in the
terminal and then read again, and the Control key could not stop it.

A reply whose end is on the screen of the terminal that has the focus has
already been read there, so it is kept quiet here. Being in the same
program is not enough: Terminator runs every window, tab and split in one
program, and only the terminal with the focus is read. Alerts ("Action
required.") are always spoken. The last reply can be heard again, or
opened in a window.

What comes over the socket, one line of JSON, then the answer "ok":
    {"kind": "alert" or "reply", "text": "...", "source": "Claude",
     "pids": [the sender's parent processes]}
"""

import json
import os
import socket
import struct
import threading

import api
import braille
import config
import controlTypes
import globalPluginHandler
import queueHandler
import re
import scriptHandler
import speech
import speech.extensions
import textInfos
import ui
from logHandler import log
from scriptHandler import script

SOCKET_NAME = "sona-agent-speech.sock"
MAX_REQUEST = 1 << 20
CATEGORY = "AI helper speech"

config.conf.spec["agentSpeech"] = {
	"readFocusedReplies": "boolean(default=False)",
	"silenceSpinner": "boolean(default=True)",
}

# The circles Claude Code turns while it is thinking. Each new one would be
# read out ("circle left half filled", "circle right half filled", ...).
SPINNER = frozenset("◐◑◒◓◔◕◖◗")
# What a terminal's title starts with while Claude Code works (a circle) and
# when it has finished (✳), followed by the session name.
TITLE_MARKS = SPINNER | {"✳"}
# A reply was read as it appeared only if its end is on the screen of the
# terminal with the focus. This many of its last words are looked for
# there, from a line with at least this many letters and digits in them:
# shorter than that ("Done.") could be other text, and then the reply is
# spoken.
END_WORDS = 8
END_LENGTH = 12


def letters(text):
	"""Only the letters and digits of a text, in order. A terminal shows a
	reply differently from how it was written: it breaks a long line where
	it likes, in the middle of a web address or a file's path too, leaves
	out the stars of "*really*", and draws a list or a table with signs of
	its own. The letters and digits are the same in both."""
	return "".join(re.findall(r"\w+", text))


def replyEnd(text):
	"""The letters and digits of a reply's last words, to look for on a
	terminal's screen (see letters). None when its last lines are too short
	to tell from other text."""
	lines = [line.split() for line in text.splitlines() if line.strip()]
	for words in reversed(lines[-3:]):
		end = letters(" ".join(words[-END_WORDS:]))
		if len(end) >= END_LENGTH:
			return end
	return None


def socketPath():
	folder = os.environ.get("XDG_RUNTIME_DIR")
	if not folder or not os.path.isdir(folder):
		return None
	return os.path.join(folder, SOCKET_NAME)


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORY

	def __init__(self):
		super().__init__()
		self.lastReply = None
		self.lastSource = None
		self.listener = None
		speech.extensions.filter_speechSequence.register(self.dropSpinner)
		self.path = socketPath()
		if self.path is None:
			log.warning("agentSpeech: no XDG_RUNTIME_DIR, so not listening")
			return
		try:
			if os.path.lexists(self.path):
				os.unlink(self.path)
			self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
			old = os.umask(0o177)
			try:
				self.listener.bind(self.path)
			finally:
				os.umask(old)
			self.listener.listen(8)
			# The screen reader gives every socket a time limit; this one waits
			# for as long as it takes for a helper to have something to say.
			self.listener.settimeout(None)
		except OSError:
			log.error("agentSpeech: could not listen", exc_info=True)
			self.listener = None
			return
		threading.Thread(target=self.serve, name="agentSpeech", daemon=True).start()

	def terminate(self):
		speech.extensions.filter_speechSequence.unregister(self.dropSpinner)
		listener, self.listener = self.listener, None
		if listener is not None:
			try:
				# Wakes the thread waiting in accept().
				listener.shutdown(socket.SHUT_RDWR)
			except OSError:
				pass
			listener.close()
			try:
				os.unlink(self.path)
			except OSError:
				pass
		super().terminate()

	def dropSpinner(self, sequence):
		"""Leaves the spinning circles out of what is said in a terminal."""
		try:
			if not config.conf["agentSpeech"]["silenceSpinner"]:
				return sequence
			if not any(isinstance(item, str) and not SPINNER.isdisjoint(item) for item in sequence):
				return sequence
			if api.getFocusObject().role != controlTypes.Role.TERMINAL:
				return sequence
			kept = []
			anyText = False
			for item in sequence:
				if isinstance(item, str):
					item = "".join(c for c in item if c not in SPINNER)
					if not item.strip():
						continue
					anyText = True
				kept.append(item)
			return kept if anyText else []
		except Exception:
			log.debugWarning("agentSpeech: spinner filter failed", exc_info=True)
			return sequence

	def event_nameChange(self, obj, nextHandler):
		"""Keeps quiet when a terminal's title is only the spinner turning.

		While Claude Code thinks, it sets the terminal's title to a circle and
		the session name ("◐ my-session"), and changes the circle many times a
		second; when it finishes, the title becomes "✳ my-session". Each change
		would read the session name again. Moving to the window still reads it.
		"""
		try:
			if config.conf["agentSpeech"]["silenceSpinner"] and (obj.name or "").lstrip()[:1] in TITLE_MARKS:
				braille.handler.handleUpdate(obj)
				return
		except Exception:
			log.debugWarning("agentSpeech: title check failed", exc_info=True)
		nextHandler()

	def event_descriptionChange(self, obj, nextHandler):
		"""The same title, as a terminal gives it again: VTE, the terminal in
		Terminator, MATE Terminal and others, makes the window's title its own
		description, so each turn of the spinner is a description change too.
		"""
		try:
			if config.conf["agentSpeech"]["silenceSpinner"] and (obj.description or "").lstrip()[:1] in TITLE_MARKS:
				braille.handler.handleUpdate(obj)
				return
		except Exception:
			log.debugWarning("agentSpeech: description check failed", exc_info=True)
		nextHandler()

	def serve(self):
		while True:
			listener = self.listener
			if listener is None:
				return
			try:
				connection, _address = listener.accept()
			except OSError:
				return
			try:
				self.answer(connection)
			except Exception:
				log.debugWarning("agentSpeech: bad request", exc_info=True)
			finally:
				connection.close()

	def answer(self, connection):
		connection.settimeout(2.0)
		credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("iII"))
		_pid, uid, _gid = struct.unpack("iII", credentials)
		if uid != os.getuid():
			return
		data = b""
		while not data.endswith(b"\n") and len(data) <= MAX_REQUEST:
			chunk = connection.recv(65536)
			if not chunk:
				break
			data += chunk
		if len(data) > MAX_REQUEST:
			return
		request = json.loads(data.decode("utf-8"))
		kind = request.get("kind")
		text = request.get("text")
		if kind not in ("alert", "reply") or not isinstance(text, str) or not text.strip():
			return
		source = request.get("source")
		pids = request.get("pids")
		pids = {p for p in pids if isinstance(p, int)} if isinstance(pids, list) else set()
		queueHandler.queueFunction(
			queueHandler.eventQueue,
			self.present,
			kind,
			text,
			source if isinstance(source, str) else None,
			pids,
		)
		connection.sendall(b"ok\n")

	def present(self, kind, text, source, pids):
		if kind == "alert":
			# Cuts in on whatever is being read, which then carries on.
			log.info(f"agentSpeech: {source or 'helper'}'s alert spoken")
			ui.message(text, speechPriority=speech.Spri.NOW)
			return
		self.lastReply = text
		self.lastSource = source
		if (
			self.focusIsIn(pids)
			and self.endIsOnScreen(text)
			and not config.conf["agentSpeech"]["readFocusedReplies"]
		):
			# The words themselves are never logged.
			log.info(f"agentSpeech: {source or 'helper'}'s reply kept quiet, it was read in the window with the focus")
			return
		log.info(f"agentSpeech: {source or 'helper'}'s reply spoken")
		ui.message(text)

	def focusIsIn(self, pids):
		"""Whether the focus is in the program, a terminal as a rule, that the helper runs in."""
		try:
			return api.getFocusObject().processID in pids
		except Exception:
			return False

	def endIsOnScreen(self, text):
		"""Whether the end of the reply is on the screen of the terminal that
		has the focus: only then was it read there as it appeared. The helper
		may be in another tab, split or window of the same terminal program,
		which nothing reads. In any doubt (not a terminal, a screen that cannot
		be read, a reply that ends too shortly) this is False and the reply is
		spoken: hearing a reply twice is better than never hearing it."""
		try:
			focus = api.getFocusObject()
			if focus.role != controlTypes.Role.TERMINAL:
				return False
			end = replyEnd(text)
			if not end:
				return False
			screen = focus.makeTextInfo(textInfos.POSITION_ALL).text
			return end in letters(screen)
		except Exception:
			log.debugWarning("agentSpeech: could not look at the terminal's screen", exc_info=True)
			return False

	@script(
		description="Repeats the AI helper's last reply. Pressed twice, opens it in a window to read with the arrow keys.",
		gesture="kb:NVDA+alt+a",
	)
	def script_repeatReply(self, gesture):
		if not self.lastReply:
			ui.message("No reply yet")
			return
		if scriptHandler.getLastScriptRepeatCount() == 0:
			ui.message(self.lastReply)
		else:
			title = f"{self.lastSource}'s last reply" if self.lastSource else "Last reply"
			ui.browseableMessage(self.lastReply, title, closeButton=True, copyButton=True)

	@script(
		description="Switches whether an AI helper's reply is also read at the end when it appeared in the window you are in.",
	)
	def script_toggleFocusedReplies(self, gesture):
		now = not config.conf["agentSpeech"]["readFocusedReplies"]
		config.conf["agentSpeech"]["readFocusedReplies"] = now
		if now:
			ui.message("Replies in this window read again at the end")
		else:
			ui.message("Replies in this window not read again")

	@script(
		description="Switches whether the spinning circles AI helpers show while they work, and the session name in the title next to them and when they finish, are read.",
	)
	def script_toggleSpinner(self, gesture):
		now = not config.conf["agentSpeech"]["silenceSpinner"]
		config.conf["agentSpeech"]["silenceSpinner"] = now
		if now:
			ui.message("Spinner circles silenced")
		else:
			ui.message("Spinner circles read")
