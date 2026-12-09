"""sonaagent: the agent windows' common part.

Sona has a window made for screen readers for each coding agent: the
Claude Code Window (sona-claude), the Codex Window (sona-codex), the
Antigravity Window (sona-antigravity), and more to come. They look, sound
and are driven the same way, and this package is what they share:

    common.py   settings files, Markdown made plain, speech (Linda's
                agentSpeech add-on, else an accessibility announcement,
                else Speech Dispatcher), a command in words, links, the
                programs a window started, suggested follow-ups' text
    window.py   the window: the conversation (read with the arrow keys;
                Alt+Up and Alt+Down go by message; Enter opens a link),
                the message box (Enter sends, Shift+Enter a new line,
                Up and Down for messages sent before, queued while the
                agent works), the buttons, the dialogs (permission,
                questions, lists, long texts), F1 help, F2 status, F6,
                Escape, follow-ups on Alt+1 to 3, tests followed minute
                by minute, Resume, Save, Copy, Read aloud
    agent.py    Agent and Backend, the two classes an agent fills in
    permissions.py  the Permissions dialog's rules and extra folders, in
                each agent's own files (Claude Code's settings.json,
                Codex's rules, Antigravity's settings.json)

A new agent window is a program of its own (sona-tools/sona-AGENT) that
makes an Agent (words, files, modes, models, its own buttons and keys)
and a Backend (its program, and the language it speaks), and calls
sonaagent.window.run(agent, folder). Look at sona-claude (Claude Code's
stream-json over standard input and output), sona-codex (Codex's app
server, JSON-RPC) and sona-antigravity (the Agent Client Protocol, ACP, as
agy acp speaks it) as the three examples.

The rules every agent window keeps (Chase's, for the Claude Code Window):
- Same keys, same layout, same words where the thing is the same; an
  agent's own buttons come after the common ones, each with a key.
- Nothing is said twice: the agent's own speech hooks for the terminal
  are kept quiet (SONA_AGENT_SPEECH_OFF=1, and for Codex notify=[]).
- A dialog that came by itself takes no key for its first second, and
  the first button is always the one with focus.
- Only the window's own programs are ever stopped, by their numbers.
- Settings in ~/.config/sona/AGENT.json, the messages sent in
  AGENT-history.json, the conversations started here in
  AGENT-sessions.json (the last two readable only by their owner).

The Backend interface, in short (agent.py has every method's details):

    start(folder, resume=None) -> None or what went wrong, in words
    running() -> bool;  token() -> changes when the program is restarted
    send(text) -> bool
    interrupt()                     stop the work on this message
    end()                           end the program, quietly
    change(kind, value) -> "asked" | "done" | None
    handle_request(request);  request_id(request)
    list_conversations(done);  conversation_text(conversation, done)
    command_rows() -> [(key, line)];  command_chosen(key)

and it tells the window: session_started, reply_piece, finish_reply,
tool_line, tool_finished, turn_done, request, withdraw, mode_changed,
changed, exited, note, set_status, announce.
"""
