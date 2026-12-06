---
name: sona-codex-access
description: Help Sona users test, troubleshoot, and use the speech, conversation review, and file selection shortcuts built into their Codex terminal package.
---

The Sona package handles keyboard events before the model sees a prompt. Check that the user started the Sona-integrated `codex` command when troubleshooting a shortcut.

- Shift+1 repeats the most recent response or announces a pending response.
- Press Shift+1 twice quickly to read the current step or its latest output.
- Ctrl+Shift+1 opens model selection. Press twice quickly to open the message box and Tab to Send.
- Ctrl+Shift+2 reads the current turn’s spoken text and progress.
- Shift+2 repeats the last submitted user prompt.
- Shift+3 cycles through all activity, important prompts, and completed replies.
- Shift+4 toggles accessibility speech and shortcuts for this terminal session.
- Shift+5 opens the conversation reader. Arrow through transcript lines, then Tab to the message field and Send.
- Shift+6 opens file selection and lets the user add a message before sending. Image files are attached as images. Other files are referenced by local path for Codex to inspect with its existing permissions.

If the user's terminal sends shifted digits as punctuation, Control+] quotes the next key for literal entry. Press Shift+4 again to re-enable shortcuts after switching them off.

On a legacy terminal, Ctrl+] followed by unshifted 1 or 2 invokes the corresponding Ctrl+Shift shortcut. Repeat the full sequence quickly for the message box.
