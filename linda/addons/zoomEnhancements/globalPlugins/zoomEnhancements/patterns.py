"""What kind of meeting event a sentence from Zoom is.

The wording is Zoom's on Windows, as the Zoom Enhancements add-on for NVDA (josephsl/zoom-enhancements,
its regexs.py) matches it, and Zoom 7.2's for Linux as heard in real meetings. With "Log Zoom events for
tuning" on, every sentence Zoom sends is written to ~/.local/state/linda/zoom-events.log, and a sentence
that lands in "other" there belongs in this table.

The first category in MATCH_ORDER whose pattern matches wins.
"""

import re

#: (key, name shown in settings, patterns), in the order they are tried.
CATEGORIES = [
	(
		"waitingRoom",
		"Joined or left the waiting room",
		[
			r"\b(entered|joined|is in|has entered|has joined|left|has left)\b.*\bwaiting room\b",
			r"\bwaiting room\b.*\b(joined|entered|left)\b",
			r"\bwaiting to be admitted\b",
		],
	),
	(
		"hostChange",
		"Host and co-host changes",
		[
			r"\b(is now|are now|has been made|made you|assigned you as|became|is no longer|are no longer)\b.*\b(co-?host|host)\b",
			r"\b(co-?host|host)\b.*\b(privileges?|role)\b.*\b(given|granted|assigned|removed|revoked|taken)\b",
			r"\b(host|co-?host) (role|privileges?) (has been |was )?(transferred|reclaimed|removed|revoked)\b",
			r"\breclaimed host\b",
			r"\b(is|are) (the|a|now (the|a)) (co-?)?host( now)?\b",
			r"\b(been )?assigned (you )?as (the |a )?(co-?)?host\b",
		],
	),
	(
		"audio",
		"Muted, or asked or allowed to unmute",
		[
			r"\bmuted (you|everyone|all participants)\b",
			r"\b(you|you've|you have) (been|are) muted\b",
			r"\b(muted|unmuted) by the host\b",
			r"\basked you to unmute\b|\bwould like you to unmute\b|\bask(s|ed)? (everyone|you|all) to unmute\b",
			r"\b(can|cannot|can't|are not allowed to|are allowed to) unmute\b",
			r"\ballow(ed)? (participants|you) to unmute\b",
			r"\bunmute (yourself|themselves)\b",
		],
	),
	(
		"video",
		"Video stopped, or asked to start video",
		[
			r"\b(stopped|turned off) your video\b",
			r"\byour video (has been|was) (stopped|turned off)\b",
			r"\basked you to (start|turn on) (your )?video\b|\bwould like you to start (your )?video\b",
			r"\b(can|cannot|can't) start (your )?video\b",
		],
	),
	(
		"recording",
		"Recording and recording permission",
		[
			r"\b(recording|transcript)\b.*\b(started|stopped|paused|resumed|in progress)\b",
			r"\bis (being )?record(ed|ing)\b",
			r"\b(started|stopped|paused|resumed) (the )?(cloud )?recording\b",
			r"\b(permission|allow(ed)?|able|request(ed)?)\b.{0,30}\bto (locally )?record\b",
			r"\brecording permission\b",
			r"\b(dis)?allows? you to (locally )?record\b",
		],
	),
	(
		"screenShare",
		"Screen sharing started or stopped",
		[
			r"\b(started|stopped|is|are|has stopped|has started) (screen )?sharing\b",
			r"\bshar(ed|ing) (their|his|her|a|the) screen\b",
			r"\bscreen shar(e|ing) (has )?(started|stopped|ended)\b",
			r"\bcan(not|'t)? share (your )?screen\b",
			r"\b(started|stopped|ended) (the )?screen share\b",
		],
	),
	(
		"hand",
		"Hand raised or lowered",
		[
			# Not "raise" or "lower": "Raise hand" and "Lower hand" are what Zoom's own button is called,
			# and the button changing its name is not somebody raising a hand.
			r"\b(raised|lowered)( (their|your|his|her|all))? hands?\b",
			r"\bhand (is )?(raised|lowered|down|up)\b",
		],
	),
	(
		"chatFile",
		"File sent in chat",
		[
			r"\b(sent|shared|uploaded) (a |the )?file\b",
			r"\bfile (sent|shared|uploaded)\b",
			r"^\s*file \(.*\) sent successfully",
		],
	),
	(
		"privateChat",
		"Direct (private) chat messages",
		[
			r"\b(direct message|privately|\(direct message\)|\(privately\))\b",
			r"\bto (me|you) \(?direct",
			r"^\s*(from )?.{1,80}? to me\s*:",
		],
	),
	(
		"publicChat",
		"Chat messages to everyone",
		[
			r"^\s*(from )?.{1,80}? to (everyone|all panelists|everyone \(in waiting room\))\s*:",
			r"\bnew (chat )?message\b",
			r"^\s*(message|chat) from\b",
		],
	),
	(
		"joinLeave",
		"Participant joined or left the meeting",
		[
			r"\b(joined|left|has joined|has left|is joining|was removed from|has been removed from|rejoined)\b.*\b(the )?(meeting|webinar|call|room|session)\b",
			# "Bob has left", but not any text that ends in "left" or "joined": "9:59 left", or the video
			# tile of someone whose last name is Left.
			r"\bhas (joined|left)\s*$",
		],
	),
	(
		"remoteControl",
		"Remote control of a screen given or taken back",
		[
			r"^\s*you can (now )?control .+'s screen",
			r"\b(gave|given|giving|stopped|took back|revoked|requested|requests|is requesting)\b.{0,40}\b(remote )?control\b",
			r"\bremote control\b",
		],
	),
	(
		"imChat",
		"Team Chat messages (unread)",
		[
			r"^.+, \d+ unread messages?\s*$",
		],
	),
	(
		"breakoutRooms",
		"Breakout rooms opened, closed or assigned",
		[
			r"\b(opened|closed|closing|will close|assigned you to|invited you to( join)?|moved you to)\b.{0,40}\bbreakout rooms?\b",
			r"\bbreakout rooms? (is |are |will |will be |have been |has been )?(open(ed)?|clos(ed|ing)|clos(e|es) in)\b",
			# Not Zoom's long note that the host "will not be able to ... unless they join the breakout room".
			r"^(?!.*\bunless\b).*\bjoin(ed)? (the )?breakout room\b",
		],
	),
	(
		"meetingLock",
		"Meeting locked or unlocked",
		[
			r"\bmeeting (has been |is |was )?(locked|unlocked)\b",
			r"\b(locked|unlocked) the meeting\b",
		],
	),
]

# Told by zoomWatch.py rather than matched in what Zoom says.
CATEGORIES.append(("panels", "Participants and Chat panels opened or closed", []))
# Told by the add-on itself when Enter in the chat's message box has sent something.
CATEGORIES.append(("chatSent", "Your own chat messages and files, when sent", []))

#: The category for sentences from Zoom that match none of the above.
OTHER = "other"
OTHER_NAME = "Anything else Zoom announces"

KEYS = [key for key, _name, _patterns in CATEGORIES] + [OTHER]
NAMES = {key: name for key, name, _patterns in CATEGORIES}
NAMES[OTHER] = OTHER_NAME

#: The order categories are tried in, which is not the order they are shown in: a chat message may say
#: anything, so chat comes first, and "You are now muted by the host" is about being muted, not the host.
MATCH_ORDER = [
	"chatFile",
	"privateChat",
	"publicChat",
	"imChat",
	"waitingRoom",
	"audio",
	"video",
	"recording",
	"hostChange",
	"screenShare",
	"hand",
	"remoteControl",
	"breakoutRooms",
	"meetingLock",
	"joinLeave",
]

_byKey = {key: patterns for key, _name, patterns in CATEGORIES}
_compiled = [(key, [re.compile(p, re.IGNORECASE) for p in _byKey[key]]) for key in MATCH_ORDER]


def classify(text: str) -> str | None:
	"""The key of the category text belongs to, or None when it is none of them."""
	for key, patterns in _compiled:
		for pattern in patterns:
			if pattern.search(text):
				return key
	return None
