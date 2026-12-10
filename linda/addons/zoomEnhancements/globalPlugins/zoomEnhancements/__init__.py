"""Zoom Enhancements: what happens in a Zoom meeting, spoken by the screen reader, as the Zoom
Accessibility Enhancements add-on does for NVDA on Windows.

Zoom for Linux is a Qt program that shows its windows over AT-SPI. What it says about a meeting can come
three ways, and all three are caught here, from Zoom only:
- an AT-SPI announcement, which Linda would otherwise speak as it comes, whatever it is;
- a label, alert or popup of Zoom's that changes its name, description or text without having the
  focus, such as the hidden "window_ta_label" every Zoom window has;
- an alert window.

Linda hears name, description and text changes only from the program in the foreground. So that a
meeting is heard from another window, those from Zoom are let through here too; of those, only the
sentences that are a meeting event are spoken, so a ticking meeting timer stays quiet.

Who joins, leaves or is admitted, and who mutes or starts video, Zoom for Linux never puts in words: a
participant count changes and a video tile comes or goes. zoomWatch.py, run as a process of its own so
reading Zoom never holds Linda up, watches for those and hands this add-on a sentence for each.

Each sentence is sorted into a kind (patterns.py) and, as the mode says, spoken, beeped or kept quiet.
"""

import collections
import json
import os
import re
import subprocess
import sys
import threading
import time

import api
import config
import controlTypes
import core
import globalPluginHandler
import inputCore
import keyboardHandler
import queueHandler
import scriptHandler
import speech
import textInfos
import tones
import ui
import wx
from logHandler import log
from scriptHandler import script

from . import patterns

CATEGORY = "Zoom Enhancements"
APP_NAME = "zoom"
#: The modes, in the order Linda+Alt+Shift+Z goes through them, and what each is called.
MODES = ["all", "custom", "beep", "off"]
MODE_NAMES = {
	"all": "Speak all Zoom alerts",
	"custom": "Speak only the Zoom alerts you chose",
	"beep": "Beep for Zoom alerts",
	"off": "Zoom alerts off",
}
#: The events Linda would not deliver from Zoom in the background that this add-on wants.
BACKGROUND_EVENTS = frozenset({"nameChange", "descriptionChange", "textInsert", "textChange"})
#: The same sentence within this many seconds is one event: Zoom may announce it and name a label too.
REPEAT_SECONDS = 1.5
#: Alerts kept for Linda+Alt+Z pressed twice.
HISTORY_LIMIT = 50
#: Children read at most for the text of an alert with no name.
ALERT_CHILDREN_LIMIT = 20
#: Times the watcher process is started at most in one Linda session, and the pause before a restart.
WATCHER_RESTART_LIMIT = 5
WATCHER_RESTART_SECONDS = 5
#: Longest sentence taken, so a huge text change cannot hold Linda.
TEXT_LIMIT = 2000
#: The chat's message box is named "Message everyone", or "Message NAME" in a direct chat.
CHAT_FIELD_PREFIX = "Message "
#: Beside the message box, the files picked to send go in this, each with a "delete NAME" button.
CHAT_FILES_AREA_PREFIX = "Message file input area"
CHAT_FILE_BUTTON_PREFIX = "delete "
#: After Enter in the message box: how often and for how long it is looked at, in milliseconds, for
#: Zoom to have emptied it (sent). When it has not by then, nothing is said.
SEND_LOOK_MS = 200
SEND_WAIT_MS = 4000

config.conf.spec["zoomEnhancements"] = {
	"mode": 'option("all", "custom", "beep", "off", default="all")',
	"logEvents": "boolean(default=False)",
	**{f"report_{key}": "boolean(default=True)" for key in patterns.KEYS},
}


def _settings():
	return config.conf["zoomEnhancements"]


def _logPath() -> str:
	state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
	return os.path.join(state, "linda", "zoom-events.log")


def _isZoomObject(obj) -> bool:
	try:
		return obj.appModule.appName == APP_NAME
	except Exception:
		return False


def _isZoomForeground() -> bool:
	return _isZoomObject(api.getForegroundObject())


_ROW_RE = re.compile(r"^(.+?)\(([^()]*)\)$")
_HEADING_RE = re.compile(r"^(Participants|Waiting room|Joined) \(\d+\)")


def _personOfRow(text):
	if not isinstance(text, str) or _HEADING_RE.match(text):
		return None
	m = _ROW_RE.match(text)
	return (m.group(1).strip(), m.group(2)) if m else None


def participantDetails(obj):
	"""What Zoom's participant list shows of the person whose row obj is, or is the name label in:
	"guest, phone, audio only, muted, video off". Zoom names a row only "NAME(Guest)"; the rest is in the
	buttons and labels in it that are showing. For someone in the waiting room it is "waiting". None for
	anything that is not a person's row."""
	if obj.role != controlTypes.Role.STATICTEXT:
		return None
	row = obj
	found = _personOfRow(obj.name)
	if found is None:
		parent = obj.parent
		if parent is None or parent.role != controlTypes.Role.STATICTEXT:
			return None
		found = _personOfRow(parent.name)
		if found is None or found[0] != (obj.name or "").strip():
			return None
		row = parent
	person, roles = found
	inner = row is not obj
	buttons, notes = [], []
	hasButton = False
	for child in row.children:
		isButton = child.role == controlTypes.Role.BUTTON
		hasButton = hasButton or isButton
		if "showing" not in getattr(child, "atspiStates", ()):
			continue
		name = (child.name or "").strip()
		if not name:
			continue
		if isButton:
			buttons.append(name)
		elif child.role == controlTypes.Role.STATICTEXT and name != person:
			notes.append(name)
	if not hasButton:
		# Other text of Zoom's can end in brackets too. A person's row has its buttons in it, shown or
		# not; text with none is read as it is, with no "video off" after it.
		return None
	parts = []
	if re.fullmatch(r"[\d\s()+\-.]{7,}", person):
		parts.append("phone")
	parts.extend(n for n in notes if n.lower() in ("audio only", "joining..."))
	if "Admit" in buttons:
		# Someone in the waiting room is not in the meeting: nothing is known of their sound or video.
		parts.append("waiting")
		return ", ".join(parts), row.name, inner
	if "Mute" in buttons:
		parts.append("unmuted")
	elif "Ask to unmute" in buttons or "Unmute" in buttons:
		parts.append("muted")
	parts.append("video on" if "Stop video" in buttons else "video off")
	return ", ".join(parts), row.name, inner


def _clean(text) -> str:
	if not isinstance(text, str):
		return ""
	return " ".join(text.split())[:TEXT_LIMIT]


def isChatField(obj) -> bool:
	"""Whether obj is the box a chat message is typed in, in a meeting's chat."""
	try:
		return (
			obj.role == controlTypes.Role.EDITABLETEXT
			and (obj.name or "").startswith(CHAT_FIELD_PREFIX)
			and _isZoomObject(obj)
		)
	except Exception:
		return False


def chatRecipient(field) -> str:
	"""Who the message box sends to: "everyone", or a person's name."""
	return (field.name or "")[len(CHAT_FIELD_PREFIX) :].strip()


def chatFilesArea(field):
	"""The place beside the message box that holds the files picked to send, or None. It comes a few
	places after the box, among the chat panel's parts."""
	obj = field
	for _i in range(6):
		obj = obj.next
		if obj is None:
			return None
		if (obj.name or "").startswith(CHAT_FILES_AREA_PREFIX):
			return obj
	return None


def chatFiles(area, limit=200) -> list:
	"""The names of the files in the files area, from their "delete NAME" buttons, in order."""
	names = []
	seen = [0]

	def walk(obj, depth):
		for child in obj.children:
			seen[0] += 1
			if seen[0] > limit:
				return
			label = child.name or ""
			if child.role == controlTypes.Role.BUTTON and label.startswith(CHAT_FILE_BUTTON_PREFIX):
				if "showing" in getattr(child, "atspiStates", ("showing",)):
					name = label[len(CHAT_FILE_BUTTON_PREFIX) :].strip()
					if name and name not in names:
						names.append(name)
			elif depth < 6:
				walk(child, depth + 1)

	if area is not None:
		walk(area, 0)
	return names


def fieldText(obj) -> str:
	try:
		return obj.makeTextInfo(textInfos.POSITION_ALL).text
	except Exception:
		return ""


def sentWords(recipient, text, files) -> str:
	"""What is said when the chat has sent a message, files, or both."""
	to = f" to {recipient}" if recipient else ""
	text = _clean(text)
	listed = ", ".join(files)
	if text and files:
		return f"Message and {'file' if len(files) == 1 else 'files'} sent{to}: {text}. {'File' if len(files) == 1 else 'Files'}: {listed}"
	if files:
		return f"{'File' if len(files) == 1 else f'{len(files)} files'} sent{to}: {listed}"
	return f"Message sent{to}: {text}"


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORY

	def __init__(self):
		super().__init__()
		self.history = collections.deque(maxlen=HISTORY_LIMIT)
		self.lastText = None
		self.lastTime = 0.0
		self.handler = None
		self.originalShouldAccept = None
		self.originalSpeakAnnouncement = None
		self.watcher = None
		self.watcherStarts = 0
		self.lastPanelClosed = 0.0
		self.lastDetails = None
		self.lastDetailsTime = 0.0
		# The chat's message box while it has the focus, and what is in it and picked to send with it: kept
		# up to date as it changes, because Enter can reach Zoom, and empty the box, before the add-on can
		# look (see enterPressed).
		self.chatField = None
		self.chatArea = None
		self.chatDraft = ("", [])
		self.sendCheck = None
		self.hookLinda()
		self.startWatcher()
		inputCore.decide_executeGesture.register(self.enterPressed)
		from gui import settingsDialogs

		settingsDialogs.NVDASettingsDialog.categoryClasses.append(ZoomSettingsPanel)

	def terminate(self):
		try:
			inputCore.decide_executeGesture.unregister(self.enterPressed)
		except Exception:
			pass
		if self.sendCheck is not None:
			self.sendCheck.Stop()
			self.sendCheck = None
		watcher, self.watcher = self.watcher, None
		if watcher is not None:
			try:
				watcher.stdin.close()
				watcher.terminate()
				watcher.wait(timeout=2)
			except Exception:
				pass
		handler = self.handler
		if handler is not None:
			# "==", not "is": each look at self.shouldAccept makes a new method object, so "is" was never true
			# and Linda's own functions were never put back.
			if handler._shouldAccept == self.shouldAccept:
				handler._shouldAccept = self.originalShouldAccept
			if handler._speakAnnouncement == self.speakAnnouncement:
				handler._speakAnnouncement = self.originalSpeakAnnouncement
			self.handler = None
		try:
			from gui import settingsDialogs

			settingsDialogs.NVDASettingsDialog.categoryClasses.remove(ZoomSettingsPanel)
		except (ImportError, ValueError):
			pass
		super().terminate()

	# --- The watcher process ---

	def startWatcher(self):
		if self.watcherStarts >= WATCHER_RESTART_LIMIT:
			log.warning("zoomEnhancements: the Zoom watcher keeps stopping; not starting it again")
			return
		self.watcherStarts += 1
		script = os.path.join(os.path.dirname(__file__), "zoomWatch.py")
		try:
			self.watcher = subprocess.Popen(
				[sys.executable, "-I", "-B", script],
				stdin=subprocess.PIPE,
				stdout=subprocess.PIPE,
				stderr=subprocess.DEVNULL,
				text=True,
				bufsize=1,
			)
		except OSError:
			log.error("zoomEnhancements: could not start the Zoom watcher", exc_info=True)
			self.watcher = None
			return
		threading.Thread(target=self.readWatcher, args=(self.watcher,), name="zoomWatch", daemon=True).start()

	def readWatcher(self, process):
		for line in process.stdout:
			try:
				message = json.loads(line)
			except ValueError:
				continue
			category = message.get("category")
			text = message.get("text")
			if isinstance(text, str) and text.strip():
				queueHandler.queueFunction(queueHandler.eventQueue, self.fromWatcher, category, text.strip())
		if self.watcher is process:
			# Stopped by itself, not by terminate: started again after a pause.
			log.warning("zoomEnhancements: the Zoom watcher stopped; starting it again")
			self.watcher = None
			time.sleep(WATCHER_RESTART_SECONDS)
			queueHandler.queueFunction(queueHandler.eventQueue, self.startWatcher)

	def fromWatcher(self, category, text):
		if category == "status":
			ui.message(text)
			return
		if category == "admitFocused":
			# The watcher put the focus on Zoom's Admit button. From a window of Zoom's, Linda reads the
			# button as the focus lands on it. From another program's window Zoom stays behind and nothing
			# would be heard, so there what to do next is said.
			if not _isZoomForeground():
				ui.message(text)
			return
		if category == "panels" and text.endswith("closed"):
			self.lastPanelClosed = time.monotonic()
		if category not in patterns.KEYS:
			category = None
		self.handle(text, "watcher", None, sure=True, category=category)

	def tellWatcher(self, command) -> bool:
		watcher = self.watcher
		if watcher is None:
			return False
		try:
			watcher.stdin.write(command + "\n")
			watcher.stdin.flush()
			return True
		except (OSError, ValueError):
			return False

	# --- Hooks into Linda's AT-SPI event handling ---

	def hookLinda(self):
		try:
			from linuxPlatform.atspi import handler
		except ImportError:
			log.warning("zoomEnhancements: no AT-SPI event handler, so Zoom is heard only in the foreground")
			return
		if not hasattr(handler, "_shouldAccept") or not hasattr(handler, "_speakAnnouncement"):
			log.warning("zoomEnhancements: this Linda's event handler has changed; not hooked")
			return
		self.handler = handler
		self.originalShouldAccept = handler._shouldAccept
		self.originalSpeakAnnouncement = handler._speakAnnouncement
		handler._shouldAccept = self.shouldAccept
		handler._speakAnnouncement = self.speakAnnouncement

	def isZoomBus(self, busName) -> bool:
		try:
			return self.handler._applicationName(busName) == APP_NAME
		except Exception:
			return False

	# These two stand in for functions of Linda's own, and shouldAccept runs inside Linda's event pump,
	# where an error loses that moment's events and key presses. So each takes whatever arguments Linda
	# gives (a later Linda may give more), hands them to Linda's function unchanged, and nothing this
	# add-on does on top can raise: when it cannot do its part, Linda's own answer stands.

	def shouldAccept(self, *args, **kwargs):
		accepted = self.originalShouldAccept(*args, **kwargs)
		if accepted:
			return accepted
		try:
			nvdaEvent, node = args[0], args[1]
			return (
				nvdaEvent in BACKGROUND_EVENTS
				and _settings()["mode"] != "off"
				and self.isZoomBus(node.busName)
			)
		except Exception:
			return accepted

	def speakAnnouncement(self, *args, **kwargs):
		try:
			text, node = args[0], args[1]
			fromZoom = self.isZoomBus(node.busName)
		except Exception:
			fromZoom = False
		if not fromZoom:
			return self.originalSpeakAnnouncement(*args, **kwargs)
		try:
			if self.handler._isWithheldWhileLocked(node):
				return
		except Exception:
			pass
		try:
			self.handle(_clean(text), "announcement", None, sure=True)
		except Exception:
			log.debugWarning("zoomEnhancements: could not present an announcement", exc_info=True)
			return self.originalSpeakAnnouncement(*args, **kwargs)

	# --- Events from Zoom's objects ---

	def event_nameChange(self, obj, nextHandler):
		self.fromObject(obj, nextHandler, "nameChange", lambda: obj.name)

	def event_descriptionChange(self, obj, nextHandler):
		self.fromObject(obj, nextHandler, "descriptionChange", lambda: obj.description)

	def event_textChange(self, obj, nextHandler):
		if self.chatField is not None and obj == self.chatField:
			try:
				self.readChatDraft()
			except Exception:
				log.debugWarning("zoomEnhancements: could not read the chat's message box", exc_info=True)
		self.fromObject(obj, nextHandler, "textChange", lambda: self.objectText(obj))

	def event_gainFocus(self, obj, nextHandler):
		try:
			self.noteChatFocus(obj)
		except Exception:
			log.debugWarning("zoomEnhancements: could not read the chat's message box", exc_info=True)
		if not _isZoomObject(obj):
			nextHandler()
			return
		if self.isLeftBehind(obj):
			# A panel that closed, such as Chat, leaves the focus on its own control, now hidden and
			# unavailable: the panel closing is told instead of that.
			api.setFocusObject(obj)
			return
		try:
			found = participantDetails(obj)
		except Exception:
			log.debugWarning("zoomEnhancements: could not read a participant", exc_info=True)
			found = None
		if not found:
			nextHandler()
			return
		details, rowName, inner = found
		now = time.monotonic()
		if inner and rowName == self.lastDetails and now - self.lastDetailsTime < 2.0:
			# Zoom moves the focus from a person's row to the name inside it at once: the name was just
			# read with the row, so the focus moves without it being said again.
			api.setFocusObject(obj)
			return
		nextHandler()
		self.lastDetails, self.lastDetailsTime = rowName, now
		ui.message(details)

	def event_caret(self, obj, nextHandler):
		if self.chatField is not None and obj == self.chatField:
			try:
				self.readChatDraft()
			except Exception:
				log.debugWarning("zoomEnhancements: could not read the chat's message box", exc_info=True)
		nextHandler()

	# --- Saying what the chat sent ---
	# Enter in the chat's message box sends what is in it, and the files picked to send with it, and Zoom
	# says nothing. Enter is not taken from Zoom here: Linda does not always hold a key back from the
	# program, so by the time the add-on could look, the box may already be empty. What is in the box is
	# kept instead, as it changes; Enter takes a copy of that, and once Zoom has emptied the box, the copy
	# is what is said to have been sent.

	def noteChatFocus(self, obj):
		if isChatField(obj):
			if obj != self.chatField:
				self.chatField = obj
				self.chatArea = chatFilesArea(obj)
			self.readChatDraft()
		else:
			self.chatField = None
			self.chatArea = None
			self.chatDraft = ("", [])

	def readChatDraft(self):
		field = self.chatField
		if field is None:
			return
		self.chatDraft = (fieldText(field), chatFiles(self.chatArea))

	def enterPressed(self, gesture=None, **kwargs):
		"""inputCore's decide_executeGesture: called for every key, perhaps outside Linda's main thread, so
		it only takes a copy and hands the rest on. It never stops a key."""
		try:
			if (
				self.chatField is not None
				and isinstance(gesture, keyboardHandler.KeyboardInputGesture)
				and not gesture.modifiers
				and gesture.mainKeyName in ("enter", "numpadEnter")
			):
				field, draft = self.chatField, self.chatDraft
				queueHandler.queueFunction(queueHandler.eventQueue, self.watchSend, field, draft)
		except Exception:
			pass
		return True

	def watchSend(self, field, draft):
		text, files = draft
		if not text.strip() and not files:
			return  # nothing to send: Zoom sends nothing
		if self.sendCheck is not None:
			self.sendCheck.Stop()
		self.sendCheck = core.callLater(SEND_LOOK_MS, self.lookForSent, field, draft, SEND_WAIT_MS)

	def lookForSent(self, field, draft, left):
		self.sendCheck = None
		text, files = draft
		try:
			nowText = fieldText(field)
			nowFiles = chatFiles(self.chatArea) if field == self.chatField else []
		except Exception:
			return
		textGone = not text.strip() or not nowText.strip()
		filesGone = not any(name in nowFiles for name in files)
		if textGone and filesGone:
			self.handle(sentWords(chatRecipient(field), text, files), "chatSent", None, sure=True, category="chatSent")
			if field == self.chatField:
				self.chatDraft = (nowText, nowFiles)
			return
		if left > SEND_LOOK_MS:
			self.sendCheck = core.callLater(SEND_LOOK_MS, self.lookForSent, field, draft, left - SEND_LOOK_MS)

	def isLeftBehind(self, obj) -> bool:
		try:
			if controlTypes.State.UNAVAILABLE not in obj.states:
				return False
			hidden = "showing" not in getattr(obj, "atspiStates", ())
		except Exception:
			return False
		return hidden or time.monotonic() - self.lastPanelClosed < 2.0

	def event_alert(self, obj, nextHandler):
		if not _isZoomObject(obj):
			nextHandler()
			return
		text = _clean(obj.name) or _clean(obj.description) or self.childrenText(obj)
		if not text:
			self.logEvent("alert", obj, "", None)
			nextHandler()
			return
		self.handle(text, "alert", obj, sure=True)

	def fromObject(self, obj, nextHandler, eventName, getText):
		"""A name, description or text change of a Zoom object: a meeting event is presented here, and
		anything else goes on as Linda would have it, or not at all from Zoom in the background."""
		if not _isZoomObject(obj) or obj == api.getFocusObject():
			nextHandler()
			return
		try:
			text = _clean(getText())
		except Exception:
			text = ""
		if text and self.handle(text, eventName, obj, sure=False):
			return
		if _isZoomForeground():
			nextHandler()

	def objectText(self, obj) -> str:
		try:
			return obj.makeTextInfo(textInfos.POSITION_ALL).text
		except Exception:
			return obj.name or ""

	def childrenText(self, obj) -> str:
		parts = []
		try:
			child = obj.firstChild
			while child is not None and len(parts) < ALERT_CHILDREN_LIMIT:
				for part in (child.name, child.description):
					part = _clean(part)
					if part and part not in parts:
						parts.append(part)
				child = child.next
		except Exception:
			pass
		return _clean(" ".join(parts))

	# --- Presenting ---

	def handle(self, text, eventName, obj, sure, category=None) -> bool:
		"""Presents text from Zoom as the mode says. sure is whether Zoom meant it to be heard, as an
		announcement or alert is; other text is taken only when it is a known meeting event. Returns
		whether the text was taken (presented or deliberately kept quiet)."""
		if category is None and text:
			category = patterns.classify(text)
		self.logEvent(eventName, obj, text, category)
		if not text or (category is None and not sure):
			return False
		key = category or patterns.OTHER
		now = time.monotonic()
		if text == self.lastText and now - self.lastTime < REPEAT_SECONDS:
			return True
		self.lastText = text
		self.lastTime = now
		self.history.append(text)
		settings = _settings()
		mode = settings["mode"]
		if mode == "off":
			return True
		if mode == "custom" and not settings[f"report_{key}"]:
			return True
		if mode == "beep":
			tones.beep(880, 60)
			return True
		if eventName == "watcher" and key != "panels":
			# Who comes and goes is said at once, cutting in on what is being read, which then carries on:
			# queued behind other speech, it was lost when that speech was stopped.
			ui.message(text, speechPriority=speech.Spri.NOW)
		else:
			ui.message(text)
		return True

	def logEvent(self, eventName, obj, text, category):
		if not _settings()["logEvents"]:
			return
		try:
			role = obj.role.name if obj is not None else ""
			name = _clean(obj.name) if obj is not None else ""
		except Exception:
			role = name = ""
		line = "\t".join(
			(
				time.strftime("%Y-%m-%d %H:%M:%S"),
				eventName,
				role,
				name,
				text,
				category or ("other" if text else ""),
			)
		)
		path = _logPath()
		try:
			os.makedirs(os.path.dirname(path), exist_ok=True)
			with open(path, "a", encoding="utf-8") as f:
				f.write(line + "\n")
		except OSError:
			log.debugWarning("zoomEnhancements: could not write the event log", exc_info=True)

	# --- Keys ---
	# An add-on's key is found before Linda's own command on the same key, in every program. So none of
	# these may be a key Linda uses in either keyboard layout: Linda+Shift+Z and Linda+Shift+A, which these
	# first had, are sleep mode and "say all from the review cursor" in the laptop layout, the one Sona
	# starts Linda with.

	@script(
		description="Switches what is done with Zoom meeting alerts: speak all, speak the kinds you chose, beep, or off.",
		gesture="kb:NVDA+alt+shift+z",
	)
	def script_cycleMode(self, gesture):
		settings = _settings()
		mode = MODES[(MODES.index(settings["mode"]) + 1) % len(MODES)]
		settings["mode"] = mode
		ui.message(MODE_NAMES[mode])

	@script(
		description="Repeats the last Zoom meeting alert. Pressed twice, lists the recent ones in a window to read with the arrow keys.",
		gesture="kb:NVDA+alt+z",
	)
	def script_lastAlert(self, gesture):
		if not self.history:
			ui.message("No Zoom alerts yet")
			return
		if scriptHandler.getLastScriptRepeatCount() == 0:
			ui.message(self.history[-1])
		else:
			ui.browseableMessage(
				"\n".join(reversed(self.history)),
				"Recent Zoom alerts, newest first",
				closeButton=True,
				copyButton=True,
			)

	@script(
		description="Moves to Zoom's Admit button for someone in the waiting room.",
		gesture="kb:NVDA+alt+shift+a",
	)
	def script_focusPopup(self, gesture):
		if not self.tellWatcher("focus-admit"):
			ui.message("Zoom watcher not running")

	@script(
		description="Opens the Zoom Enhancements settings.",
		gesture="kb:NVDA+control+shift+z",
	)
	def script_openSettings(self, gesture):
		import gui
		from gui import settingsDialogs

		wx.CallAfter(gui.mainFrame.popupSettingsDialog, settingsDialogs.NVDASettingsDialog, ZoomSettingsPanel)


def _makePanelClass():
	from gui import guiHelper, settingsDialogs

	class ZoomSettingsPanel(settingsDialogs.SettingsPanel):
		title = CATEGORY

		def makeSettings(self, settingsSizer):
			helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
			settings = _settings()
			self.modeChoice = helper.addLabeledControl(
				"What to do with Zoom meeting alerts:",
				wx.Choice,
				choices=[MODE_NAMES[m] for m in MODES],
			)
			self.modeChoice.SetSelection(MODES.index(settings["mode"]))
			helper.addItem(wx.StaticText(self, label="Kinds of alert spoken when only chosen ones are spoken:"))
			self.checkBoxes = {}
			for key in patterns.KEYS:
				box = helper.addItem(wx.CheckBox(self, label=patterns.NAMES[key]))
				box.SetValue(settings[f"report_{key}"])
				self.checkBoxes[key] = box
			self.logBox = helper.addItem(
				wx.CheckBox(self, label="Log Zoom events for tuning (to ~/.local/state/linda/zoom-events.log)")
			)
			self.logBox.SetValue(settings["logEvents"])

		def onSave(self):
			settings = _settings()
			settings["mode"] = MODES[self.modeChoice.GetSelection()]
			for key, box in self.checkBoxes.items():
				settings[f"report_{key}"] = box.GetValue()
			settings["logEvents"] = self.logBox.GetValue()

	return ZoomSettingsPanel


ZoomSettingsPanel = _makePanelClass()
