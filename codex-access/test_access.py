"""Run with python3 -m unittest -v test_access."""

import asyncio
import unittest

from access import Access, Keys, PASTE_END, PASTE_START


class KeyboardTests(unittest.TestCase):
    def test_six_shift_keys_in_legacy_and_extended_terminals(self):
        self.assertEqual(list(Keys().feed(b"!@#$%^", True)), list(range(1, 7)))
        for digit in range(1, 7):
            data = f"\033[{48 + digit};2u".encode()
            self.assertEqual(list(Keys().feed(data, False)), [digit])

    def test_control_shift_digits_and_legacy_fallback(self):
        for sequence, expected in ((b"\x1b[49;6u", 7), (b"\x1b[64;6:1u", 8),
                                   (b"\x1b[27;6;33~", 7), (b"\x1b[27;6;64~", 8)):
            keys = Keys()
            self.assertEqual(list(keys.feed(sequence[:3], True)), [])
            self.assertEqual(list(keys.feed(sequence[3:], True)), [expected])
        self.assertEqual(list(Keys().feed(b"\x1b[49;6:2u", False)), [])
        self.assertEqual(list(Keys().feed(b"\x1d1\x1d2", True)), [7, 8])
        self.assertEqual(list(Keys().feed(b"\x1d1", True, enabled=False)), [b"1"])
        self.assertEqual(list(Keys().feed(b"\x1b[27;5;93~!", True)), [b"!"])
        self.assertEqual(list(Keys().feed(b"\x1b[27;5;114~", True)), [b"\x12"])

    def test_quoted_punctuation_and_split_paste_pass_through(self):
        keys = Keys()
        self.assertEqual(list(keys.feed(b"\x1d!", True)), [b"!"])
        parts = [PASTE_START[:3], PASTE_START[3:] + b"$5", b"!", PASTE_END[:4], PASTE_END[4:]]
        self.assertEqual(b"".join(part for data in parts for part in keys.feed(data, True)),
                         PASTE_START + b"$5!" + PASTE_END)

    def test_normal_escape_and_enter_pass_through(self):
        keys = Keys()
        self.assertEqual(list(keys.feed(b"\x1b[A\r", True)), [b"\x1b[A", b"\r"])
        self.assertEqual(list(keys.feed(b"\x1b", True)), [])
        self.assertEqual(list(keys.feed(b"", True, True)), [b"\x1b"])


class AccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.access = Access("/test/codex")
        self.spoken = []
        self.access.speak = lambda text, interrupt=False: self.spoken.append(text)
        self.access.thread = "main"

    def event(self, method, **params):
        self.access.from_server({"method": method, "params": {"threadId": "main", **params}})

    async def test_pending_reply_last_input_and_completion(self):
        self.access.from_client({"id": 7, "method": "turn/start",
            "params": {"input": [{"type": "text", "text": "Find a pizza recipe."}]}})
        self.event("turn/started", turn={"id": "turn"})
        self.access.shortcut(1)
        self.access.shortcut(2)
        self.event("item/completed", item={"type": "agentMessage", "text": "Roll out pizza dough."})
        self.event("turn/completed", turn={"status": "completed"})
        self.access.shortcut(1)
        self.assertEqual(self.spoken, ["Thinking.", "Codex is working, response pending.",
            "Last input. Find a pizza recipe.", "Roll out pizza dough.", "Roll out pizza dough."])

    async def test_speech_announces_thinking_and_reads_the_answer_once_in_every_mode(self):
        for mode in range(3):
            with self.subTest(mode=mode):
                self.access.mode = mode
                self.spoken.clear()
                self.event("turn/started", turn={"id": "turn"})
                self.event("item/completed", item={"id": "answer", "type": "agentMessage",
                                                  "phase": "final_answer", "text": "It is 2:33."})
                self.assertEqual(self.spoken, ["Thinking."])
                self.event("turn/completed", turn={"status": "completed"})
                self.assertEqual(self.spoken, ["Thinking.", "It is 2:33."])

    async def test_overlay_progress_pauses_while_reading_the_transcript(self):
        self.access.overlay_task = asyncio.get_running_loop().create_future()
        self.event("turn/started", turn={"id": "turn"})
        self.event("item/completed", item={"type": "agentMessage", "phase": "commentary",
                                          "text": "Checking the project directory."})
        command = {"type": "commandExecution", "id": "ls", "command": "ls"}
        self.event("item/started", item=command)
        self.event("item/commandExecution/outputDelta", itemId="ls", delta="Unfiltered output")
        await self.access.overlay_action({"action": "transcript_focus", "reading": True}, None)
        self.event("item/started", item={**command, "id": "second"})
        await self.access.overlay_action({"action": "transcript_focus", "reading": False}, None)
        self.event("item/completed", item={"type": "agentMessage", "phase": "final_answer",
                                          "text": "The configuration file is missing."})
        self.event("turn/completed", turn={"status": "completed"})
        self.assertEqual(self.spoken, ["Thinking.", "Checking the project directory.", "Running command.",
                                       "The configuration file is missing."])

    async def test_title_generation_keeps_the_selected_chat_and_turn(self):
        self.event("turn/started", turn={"id": "real-turn"})
        self.access.from_client({"id": 10, "method": "thread/start",
                                 "params": {"ephemeral": True, "model": "title-model"}})
        self.access.from_server({"id": 10, "result": {"thread": {"id": "title"}}})
        self.access.from_client({"id": 11, "method": "turn/start", "params": {
            "threadId": "title", "input": [{"type": "text", "text": "Generate a title"}],
        }})
        self.access.from_server({"id": 11, "error": {"message": "thread not found"}})
        self.event("item/completed", threadId="title",
                   item={"id": "other", "type": "agentMessage", "text": "Temporary title"})
        self.assertEqual(self.access.thread, "main")
        self.assertEqual(self.access.active_turn, "real-turn")
        self.assertEqual(self.access.last_prompt, "")
        self.assertEqual(self.access.launch_thread_options, {})
        self.assertEqual(self.access.overlay_snapshot()["rows"][0][1], "Thinking")

    async def test_overlay_shows_message_and_streaming_reply(self):
        self.event("turn/started", turn={"id": "real-turn"})
        self.event("item/started", item={"id": "prompt", "type": "userMessage",
                                        "content": [{"type": "text", "text": "Hello"}]})
        self.assertEqual([row[1] for row in self.access.overlay_snapshot()["rows"]],
                         ["You said", "Thinking"])
        self.event("item/started", item={"id": "reply", "type": "agentMessage", "text": ""})
        self.event("item/agentMessage/delta", itemId="reply", delta="Hi")
        self.event("item/completed", item={"id": "reply", "type": "agentMessage", "text": "Hi there"})
        self.event("turn/completed", turn={"status": "completed"})
        self.assertEqual([row[1:3] for row in self.access.overlay_snapshot()["rows"]],
                         [("You said", "Hello"), ("ChatGPT said", "Hi there")])

    async def test_modes_permission_speech_and_toggle(self):
        self.access.shortcut(3)
        self.event("item/commandExecution/outputDelta", delta="Step one.")
        self.access.shortcut(3)
        request = {"method": "item/commandExecution/requestApproval", "id": 4,
                   "params": {"threadId": "main", "reason": "May I continue?"}}
        self.assertTrue(self.access.from_server(request))
        self.assertIn(4, self.access.approvals)
        self.access.from_client({"id": 4, "result": {"decision": "decline"}})
        self.assertNotIn(4, self.access.approvals)
        self.access.shortcut(4)
        self.access.shortcut(1)
        self.access.shortcut(4)
        self.access.shortcut(3)
        self.assertEqual(self.spoken, ["Speak all", "Step one.", "Important prompts only",
            "Codex needs your input. May I continue?", "Response sent to the Codex prompt.",
            "Codex accessibility off.", "Codex accessibility on.", "Completed replies only"])

    async def test_shift_one_reads_pending_approval_without_answering(self):
        self.event("turn/started", turn={"id": "turn"})
        self.access.shortcut(1)
        request = {"method": "item/commandExecution/requestApproval", "id": 4,
                   "params": {"threadId": "main", "reason": "Read the directory.",
                              "command": "ls", "availableDecisions": ["accept", "decline", "cancel"]}}
        self.assertTrue(self.access.from_server(request))
        self.access.shortcut(1)
        self.access.shortcut(1)
        prompt = (
            "Codex needs your input. Read the directory. Command. ls Press Y for yes. "
            "Press N for no and give Codex new instructions. "
            "Press D for no and continue without running the command."
        )
        self.assertEqual(self.spoken, ["Thinking.", "Codex is working, response pending.", prompt, prompt])
        self.assertIn(4, self.access.approvals)
        self.assertEqual(self.access.active_turn, "turn")
        self.access.from_client({"id": 4, "result": {"decision": "decline"}})
        self.access.shortcut(1)
        self.assertEqual(self.spoken[-1], "Codex is working, response pending.")

    async def test_shift_one_reads_additional_permission_choices(self):
        self.access.from_server({"method": "item/permissions/requestApproval", "id": 5,
                                 "params": {"threadId": "main", "reason": "Network access requested."}})
        self.access.shortcut(1)
        self.assertEqual(self.spoken, [
            "Codex needs your input. Network access requested. "
            "Press Y to grant permissions for this turn or D to deny."
        ])
        self.assertIn(5, self.access.approvals)

    async def test_history_accepts_new_and_legacy_shapes(self):
        async def request(method, params):
            if method == "thread/items/list":
                return {"data": [{"item": {"id": "new"}}, {"item": {"id": "old"}}]}
            self.fail(method)

        self.access.request = request
        self.assertEqual(await self.access.history("main", True), [{"id": "old"}, {"id": "new"}])

        async def legacy(method, params):
            if method == "thread/items/list":
                raise RuntimeError("thread/items/list is not supported yet")
            self.assertEqual((method, params), ("thread/read", {"threadId": "main", "includeTurns": True}))
            return {"thread": {"turns": [{"items": [{"id": "old"}, {"id": "new"}]}]}}

        self.access.request = legacy
        self.assertEqual(await self.access.history("main", True), [{"id": "old"}, {"id": "new"}])

    async def test_progress_and_output_are_scoped_to_current_turn(self):
        self.event("turn/started", turn={"id": "weather"})
        self.event("item/agentMessage/delta", itemId="intro", delta="I am looking for weather information.")
        self.event("item/started", item={"id": "search", "type": "webSearch", "query": "weather"})
        self.access.keypress(1)
        self.access.keypress(1)
        self.access.keypress(8)
        self.assertEqual(self.spoken, [
            "Thinking.", "Searching the web. weather",
            "I am looking for weather information.\nSearching the web. weather",
        ])
        self.event("item/completed", item={"id": "search", "type": "webSearch", "query": "weather"})
        self.event("item/started", item={"id": "cmd", "type": "commandExecution", "command": "date"})
        self.event("item/commandExecution/outputDelta", itemId="cmd", delta="Today's date")
        self.assertEqual(self.access.current_step(), "Today's date")
        self.event("turn/started", turn={"id": "next"})
        self.access.keypress(8)
        self.assertEqual(self.spoken[-1], "Codex is working, response pending.")

    async def test_modifier_one_single_and_double_open_different_dialogs(self):
        opened = []

        async def show(kind):
            opened.append(kind)

        self.access.show = show
        self.access.keypress(7)
        self.access.finish_shortcut()
        self.access.keypress(7)
        self.access.keypress(7)
        await asyncio.sleep(0)
        self.assertEqual(opened, ["model", "compose"])

    async def test_dialog_defers_to_correct_window(self):
        opened = []

        async def show(kind):
            opened.append(kind)

        self.access.show = show
        self.access.shortcut(5)
        self.access.shortcut(6)
        await asyncio.sleep(0)
        self.assertEqual(opened, ["conversation", "files"])


if __name__ == "__main__":
    unittest.main()
