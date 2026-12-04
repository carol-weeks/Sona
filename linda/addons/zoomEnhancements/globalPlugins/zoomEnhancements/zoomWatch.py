"""Watches Zoom's meeting window for who joins, leaves, is admitted or leaves the waiting room, mutes,
starts or stops video and becomes host, which Zoom for Linux never says in words, and prints each as one
line of JSON for the add-on:
    {"category": "joinLeave", "text": "Bob joined the meeting, unmuted, video off"}

It runs in a process of its own, with its own connection to the accessibility bus, so that reading
Zoom's participant list never holds up Linda. Lines it reads on stdin are commands:
    focus-admit     moves the focus to an Admit button Zoom shows, for someone in the waiting room

What Zoom shows, as heard on Zoom 7.2 for Linux:
- the participant count, in the name of a "Participants (N)" label and window;
- one "video item NAME ..." button for each person in the meeting window;
- with the Participants panel open, a list of rows in order: a "Waiting room (N)" row and the people
  waiting, then a "Joined (N)" row and the people in the meeting. A person's row is a label named
  "NAME(Host, me)" or "NAME(Guest)"; the buttons in it that are showing tell their state: "Mute" (they
  are unmuted), "Ask to unmute" or "Unmute" (muted), "Stop video" (video on); labels in it say such
  things as "Audio only" or "Joining...".
- when a muted person's audio button is renamed "Ask to unmute" for a moment, then to nothing.

With the panel open, the list is read every second, and what changed between two readings that agree is
told. With it closed, only the count and video tiles are there: a join or leave is told with the name a
tile gives, or as "Someone".
"""

import json
import re
import sys
import threading
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib

APP_NAME = "zoom"
COUNT_RE = re.compile(r"^Participants \((\d+)\)$")
WAITING_RE = re.compile(r"^Waiting room \((\d+)\)")
JOINED_RE = re.compile(r"^Joined \((\d+)\)")
TILE_RE = re.compile(r"^video item (.+?)(?: Active Speaker)?(?:,.*)?$")
ENTERED_RE = re.compile(r"^(.+?) entered the waiting room$")
ROW_RE = re.compile(r"^(.+?)\(([^()]*)\)$")
#: Zoom windows never looked in: the main window, file choosers and the invitation window are large.
SKIPPED_FRAMES = re.compile(r"^(Zoom Workplace - |Save as|Open File|Choose a |Invite people)")
#: Milliseconds between readings of the participant list.
POLL_MS = 1000
#: Milliseconds after the panel's rows show or hide that it is looked at, twice, to tell it opened or closed.
PANEL_LOOK_MS = 120
#: Seconds a joining or leaving person's tile is waited for, with the panel closed.
NAME_WAIT = 3.0
#: Seconds after the list changes in which an audio button's rename is the redraw, not a mute.
REDRAW_QUIET = 3.0
NODE_LIMIT = 4000

_out_lock = threading.Lock()


def emit(category, text):
	with _out_lock:
		sys.stdout.write(json.dumps({"category": category, "text": text}) + "\n")
		sys.stdout.flush()


def safe(f, *args, default=None):
	try:
		return f(*args)
	except Exception:
		return default


def name(node):
	return safe(node.get_name, default="") or ""


def role(node):
	return safe(node.get_role_name, default="") or ""


def showing(node):
	states = safe(node.get_state_set)
	return bool(states and states.contains(Atspi.StateType.SHOWING))


def children(node, limit=200):
	count = safe(node.get_child_count, default=0) or 0
	for i in range(min(count, limit)):
		child = safe(node.get_child_at_index, i)
		if child is not None:
			yield child


def personOfRow(text):
	"""The person a participant row named text is for, or None when it is a heading such as
	"Participants (2)", "Waiting room (1)" or "Joined (2)"."""
	if COUNT_RE.match(text) or WAITING_RE.match(text) or JOINED_RE.match(text):
		return None
	m = ROW_RE.match(text)
	return m.group(1).strip() if m else None


def isPhoneName(person):
	return bool(re.fullmatch(r"[\d\s()+\-.]{7,}", person))


def roleOf(roles):
	words = [w.strip().lower() for w in roles.split(",")]
	if "co-host" in words or "cohost" in words:
		return "co-host"
	if "host" in words:
		return "host"
	return "participant"


def readRow(row, person):
	"""What a person's row says of them: role, audio, video and other notes."""
	buttons, notes = [], []
	for child in children(row):
		if not showing(child):
			continue
		n = name(child).strip()
		r = role(child)
		if r == "button" and n:
			buttons.append(n)
		elif r == "label" and n and n != person:
			notes.append(n)
	if "Mute" in buttons:
		audio = "unmuted"
	elif "Ask to unmute" in buttons or "Unmute" in buttons:
		audio = "muted"
	else:
		audio = None
	m = ROW_RE.match(name(row))
	return {
		"role": roleOf(m.group(2)) if m else "participant",
		"roles": m.group(2) if m else "",
		"audio": audio,
		"video": "video on" if "Stop video" in buttons else "video off",
		"notes": notes,
	}


def describe(person, info):
	"""The words said of a person after their name: phone, audio only, muted, video off and so on."""
	parts = []
	if isPhoneName(person):
		parts.append("phone")
	for note in info.get("notes", []):
		if note.lower() in ("audio only",):
			parts.append(note.lower())
	if info.get("audio"):
		parts.append(info["audio"])
	if info.get("video"):
		parts.append(info["video"])
	return parts


class Snapshot:
	def __init__(self):
		self.panelOpen = False
		self.chatOpen = False
		self.participantList = None  # the list node, to put the focus in
		self.joined = {}  # person -> readRow
		self.waiting = {}
		self.count = None

	def sameAs(self, other):
		if other is None or self.panelOpen != other.panelOpen or self.chatOpen != other.chatOpen:
			return False
		if set(self.joined) != set(other.joined) or set(self.waiting) != set(other.waiting):
			return False
		for person, info in self.joined.items():
			o = other.joined[person]
			if (info["audio"], info["video"], info["role"]) != (o["audio"], o["video"], o["role"]):
				return False
		return True


class Watcher:
	def __init__(self):
		self.previous = None  # the last reading
		self.confirmed = None  # the last reading that the one after it agreed with
		self.panelTold = None
		self.count = None
		self.waitingNames = []  # from "X entered the waiting room", oldest first
		self.audio = {}  # person -> "muted" or "unmuted", as last told
		self.lastRosterChange = 0.0
		self.recentlyCome = []  # (time, person) from tiles
		self.recentlyGone = []
		self.pendingCounts = []  # [deadline, change], with the panel closed
		self.members = set()  # everyone known to be in the meeting, but you
		self.panelCheck = None  # the GLib source of a quick look at the panel
		self.panelSeen = None

	def findApp(self):
		desktop = Atspi.get_desktop(0)
		for app in children(desktop, 100):
			if name(app) == APP_NAME:
				return app
		return None

	def isZoom(self, node):
		app = safe(node.get_application)
		return app is not None and name(app) == APP_NAME

	# --- Reading the list ---

	def read(self):
		snapshot = Snapshot()
		app = self.findApp()
		if app is None:
			return None
		seen = [0]
		section = ["joined"]

		def walk(node, depth):
			if depth > 20 or seen[0] > NODE_LIMIT:
				return
			seen[0] += 1
			r = role(node)
			n = name(node)
			if r == "list" and n == "chat history":
				if showing(node):
					snapshot.chatOpen = True
				return
			if r == "label":
				if WAITING_RE.match(n):
					section[0] = "waiting"
					return
				if JOINED_RE.match(n):
					section[0] = "joined"
					return
				m = COUNT_RE.match(n)
				if m:
					snapshot.count = int(m.group(1))
					return
				person = personOfRow(n)
				if person:
					if showing(node):
						snapshot.panelOpen = True
						if snapshot.participantList is None:
							filler = safe(node.get_parent)
							parent = safe(filler.get_parent) if filler is not None else None
							if parent is not None and role(parent) == "list":
								snapshot.participantList = parent
						target = snapshot.waiting if section[0] == "waiting" else snapshot.joined
						target[person] = readRow(node, person)
					return
			for child in children(node):
				walk(child, depth + 1)

		for frame in children(app, 60):
			n = name(frame)
			m = COUNT_RE.match(n)
			if m:
				snapshot.count = int(m.group(1))
			if SKIPPED_FRAMES.match(n):
				continue
			section[0] = "joined"
			walk(frame, 0)
		return snapshot

	# --- Every second ---

	def poll(self):
		try:
			self.step()
		except Exception as e:
			sys.stderr.write(f"zoomWatch: {e!r}\n")
		return True

	def step(self):
		snapshot = self.read()
		if snapshot is None:
			self.previous = self.confirmed = None
			self.panelTold = None
			return
		if snapshot.count is not None:
			if self.count is not None and snapshot.count != self.count and not snapshot.panelOpen:
				self.pendingCounts.append([time.monotonic() + NAME_WAIT, snapshot.count - self.count])
			self.count = snapshot.count
		agreed = snapshot.sameAs(self.previous)
		self.previous = snapshot
		self.tellCounts()
		if not agreed:
			return
		self.tellPanels(snapshot)
		old, self.confirmed = self.confirmed, snapshot
		if not snapshot.panelOpen:
			return
		self.members = {p for p, info in snapshot.joined.items() if "me" not in info["roles"].replace(" ", "").split(",")}
		if old is None or not old.panelOpen:
			# The panel has just opened: what is in it now is where things start from.
			for person, info in snapshot.joined.items():
				if info["audio"]:
					self.audio[person] = info["audio"]
			return
		self.compare(old, snapshot)

	def compare(self, old, new):
		changed = False
		for person, info in new.joined.items():
			if person in old.joined:
				continue
			changed = True
			admitted = person in old.waiting or person in self.waitingNames
			if person in self.waitingNames:
				self.waitingNames.remove(person)
			verb = "was admitted to the meeting" if admitted else "joined the meeting"
			if info["audio"]:
				self.audio[person] = info["audio"]
			emit("joinLeave", ", ".join([f"{person} {verb}"] + describe(person, info)))
		for person in old.joined:
			if person not in new.joined:
				changed = True
				self.audio.pop(person, None)
				emit("joinLeave", f"{person} left the meeting")
		for person in old.waiting:
			if person not in new.waiting and person not in new.joined:
				changed = True
				if person in self.waitingNames:
					self.waitingNames.remove(person)
				emit("waitingRoom", f"{person} left the waiting room")
		for person in new.waiting:
			if person not in old.waiting and person not in self.waitingNames:
				# Zoom's own notice says this too, and is spoken from Zoom; this is for when it did not.
				self.waitingNames.append(person)
		if changed:
			self.lastRosterChange = time.monotonic()
		for person, info in new.joined.items():
			before = old.joined.get(person)
			if before is None:
				continue
			if info["audio"] and info["audio"] != self.audio.get(person):
				self.audio[person] = info["audio"]
				emit("audio", f"{person} {info['audio']}")
			if info["video"] != before["video"]:
				emit("video", f"{person} {'started' if info['video'] == 'video on' else 'stopped'} video")
			if info["role"] != before["role"]:
				if info["role"] == "participant":
					emit("hostChange", f"{person} is no longer {before['role']}")
				else:
					emit("hostChange", f"{person} is now {info['role']}")

	def tellCounts(self):
		"""Joins and leaves with the panel closed, named by a video tile when one came or went."""
		now = time.monotonic()
		for pending in list(self.pendingCounts):
			deadline, change = pending
			recent = self.recentlyCome if change > 0 else self.recentlyGone
			person = None
			for i in range(len(recent) - 1, -1, -1):
				if recent[i][0] >= deadline - NAME_WAIT - 3:
					person = recent.pop(i)[1]
					break
			if person is None and now < deadline:
				continue
			self.pendingCounts.remove(pending)
			if change > 0:
				admitted = person in self.waitingNames
				if admitted:
					self.waitingNames.remove(person)
				if person is None and len(self.waitingNames) == 1:
					person, admitted = self.waitingNames.pop(), True
				verb = "was admitted to the meeting" if admitted else "joined the meeting"
				text = f"{person} {verb}" if person else "Someone joined"
				if person:
					self.members.add(person)
			else:
				if person is None and len(self.members) == -change:
					# Only so many others were known to be here: they are who left.
					person = ", ".join(sorted(self.members))
				self.members.discard(person)
				self.audio.pop(person, None)
				text = f"{person} left the meeting" if person else "Someone left"
			emit("joinLeave", text)
		self.recentlyCome = [(w, p) for w, p in self.recentlyCome if now - w < 15]
		self.recentlyGone = [(w, p) for w, p in self.recentlyGone if now - w < 15]

	# --- Events ---

	def onEvent(self, event):
		try:
			self.handle(event)
		except Exception as e:
			sys.stderr.write(f"zoomWatch: {e!r}\n")

	def handle(self, event):
		source = event.source
		kind = event.type
		if kind.startswith("object:property-change:accessible-name"):
			text = event.any_data if isinstance(event.any_data, str) else ""
			m = ENTERED_RE.match(text)
			if m and self.isZoom(source):
				person = m.group(1).strip()
				if person not in self.waitingNames:
					self.waitingNames.append(person)
				return
			if text == "Ask to unmute":
				# A muted person's button says so only for a moment, then has no name at all.
				parent = safe(source.get_parent)
				person = personOfRow(name(parent)) if parent is not None else None
				if (
					person
					and self.confirmed is not None
					and person in self.confirmed.joined
					and time.monotonic() - self.lastRosterChange > REDRAW_QUIET
					and self.audio.get(person) != "muted"
					and self.isZoom(source)
				):
					self.audio[person] = "muted"
					emit("audio", f"{person} muted")
		elif kind.startswith("object:state-changed:showing"):
			n = name(source)
			if (
				COUNT_RE.match(n)
				or JOINED_RE.match(n)
				or WAITING_RE.match(n)
				or personOfRow(n)
				or n in ("chat history", "Chat")
			):
				# The Participants panel opening or closing: looked at straight away, not at the next poll.
				self.lookAtPanelSoon()
			m = TILE_RE.match(n)
			if m and self.isZoom(source):
				recent = self.recentlyCome if event.detail1 else self.recentlyGone
				recent.append((time.monotonic(), m.group(1).strip()))

	def tellPanels(self, snapshot):
		"""Tells the Participants and Chat panels opening or closing, and puts the focus in the participant
		list when it opens, as Zoom leaves it where it was."""
		now = (snapshot.panelOpen, snapshot.chatOpen)
		told = self.panelTold
		self.panelTold = now
		if told is None:
			return
		# Zoom shows one panel at a time beside the meeting: opening Chat closes Participants. Then only the
		# panel that opened is told.
		bothChanged = now[0] != told[0] and now[1] != told[1]
		if now[0] != told[0] and not (bothChanged and not now[0]):
			emit("panels", "Participants panel open" if now[0] else "Participants panel closed")
			if now[0] and snapshot.participantList is not None:
				component = safe(snapshot.participantList.get_component_iface)
				if component is not None:
					safe(component.grab_focus)
		if now[1] != told[1] and not (bothChanged and not now[1]):
			emit("panels", "Chat panel open" if now[1] else "Chat panel closed")

	def lookAtPanelSoon(self):
		if self.panelCheck is None:
			self.panelCheck = GLib.timeout_add(PANEL_LOOK_MS, self.lookAtPanel)

	def lookAtPanel(self):
		"""Tells the panel opening or closing once two quick readings agree on it, as Zoom hides and shows
		the panel's heading again as it redraws."""
		try:
			snapshot = self.read()
			open_ = (snapshot.panelOpen, snapshot.chatOpen) if snapshot is not None else None
			if open_ is None or open_ == self.panelTold or self.panelTold is None:
				self.panelSeen = None
				self.panelCheck = None
				return False
			if self.panelSeen != open_:
				self.panelSeen = open_
				return True  # once more, PANEL_LOOK_MS from now
			self.panelSeen = None
			self.tellPanels(snapshot)
		except Exception as e:
			sys.stderr.write(f"zoomWatch: {e!r}\n")
		self.panelCheck = None
		return False

	# --- Commands ---

	def admitButton(self):
		"""A showing Admit button anywhere in Zoom: the waiting room notice in the meeting window, its popup,
		or a row of the participant list. The notice comes first, being the newest."""
		app = self.findApp()
		if app is None:
			return None
		found = []
		seen = [0]

		def walk(node, depth, inRow):
			if depth > 20 or seen[0] > NODE_LIMIT:
				return
			seen[0] += 1
			r = role(node)
			n = name(node)
			if r == "button" and n == "Admit" and showing(node):
				found.append((1 if inRow else 0, node))
				return
			row = inRow or (r == "label" and personOfRow(n) is not None)
			for child in children(node):
				walk(child, depth + 1, row)

		# Zoom's popup windows are not marked showing themselves, only what is in them.
		for frame in children(app, 60):
			if not SKIPPED_FRAMES.match(name(frame)):
				walk(frame, 0, False)
		found.sort(key=lambda f: f[0])
		return found[0][1] if found else None

	def focusAdmit(self):
		button = self.admitButton()
		if button is not None:
			component = safe(button.get_component_iface)
			if component is not None and safe(component.grab_focus, default=False):
				return
		if self.waitingNames:
			emit("status", "No Admit button showing. Open Participants with Alt+U")
		else:
			emit("status", "Nobody is waiting to be admitted")


def readCommands(watcher, loop):
	for line in sys.stdin:
		if line.strip() in ("focus-admit", "focus-popup"):
			GLib.idle_add(lambda: (watcher.focusAdmit(), False)[1])
	GLib.idle_add(lambda: (loop.quit(), False)[1])


def main():
	Atspi.init()
	watcher = Watcher()
	listener = Atspi.EventListener.new(watcher.onEvent)
	listener.register("object:property-change:accessible-name")
	listener.register("object:state-changed:showing")
	GLib.timeout_add(POLL_MS, watcher.poll)
	loop = GLib.MainLoop()
	threading.Thread(target=readCommands, args=(watcher, loop), daemon=True).start()
	loop.run()


if __name__ == "__main__":
	main()
