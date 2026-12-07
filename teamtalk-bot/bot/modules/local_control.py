"""Sona Media Center's way in to the bot: a private socket on this computer.

Media Center's TeamTalk Bot page runs the bot in the background and talks
to it here, one JSON object per line:

    {"cmd": "p some song"}   runs a command, as an admin of this bot, the way
                              a private message in TeamTalk would. Each reply
                              comes back as {"reply": "..."}; replies that
                              come later (a search finishing) come the same way.
    {"status": true}          answers {"status": {...}}: connected, logged in,
                              the channel, what is playing, the volume.

The socket is in a folder only you can open, so only your own programs can
use it. Nothing here listens on the network.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
from typing import TYPE_CHECKING, List, Optional

from bot.TeamTalk.structs import (
    Channel, ChannelType, Flags, Message, MessageType, User, UserAccount, UserRight,
    UserState, UserStatusMode, UserType,
)

if TYPE_CHECKING:
    from bot import Bot

# The user id the window's commands come from. TeamTalk's own ids are
# positive, so this one is never a real person's.
LOCAL_USER_ID = -1977
LOCAL_USERNAME = "sona-media-center"


def is_local(user) -> bool:
    return (user == LOCAL_USER_ID if isinstance(user, int)
            else getattr(user, "id", None) == LOCAL_USER_ID)


class LocalControl:
    def __init__(self, bot: "Bot", path: str) -> None:
        self.bot = bot
        self.path = path
        self.clients: List[socket.socket] = []
        self.lock = threading.Lock()
        self.server: Optional[socket.socket] = None

    # --- the window's user ---
    def user(self) -> User:
        try:
            channel = self.bot.ttclient.channel
        except Exception:  # not in a channel yet
            channel = Channel(0, "", "", 0, ChannelType.Default)
        account = UserAccount(LOCAL_USERNAME, "", "Sona Media Center", UserType.Admin,
                              UserRight(0), "")
        return User(LOCAL_USER_ID, "Sona Media Center", LOCAL_USERNAME, "",
                    UserStatusMode.Available, UserState.Null, channel, "Sona Media Center",
                    0, account, UserType.Admin, True, False)

    # --- sending to the window ---
    def send(self, obj: dict) -> None:
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode()
        with self.lock:
            for client in list(self.clients):
                try:
                    client.sendall(data)
                except OSError:
                    self.clients.remove(client)

    def reply(self, text: str) -> None:
        self.send({"reply": str(text)})

    def status(self) -> dict:
        bot = self.bot
        out = {"connected": False, "logged_in": False, "channel": "", "state": "Stopped",
               "track": "", "volume": 0, "nickname": bot.config.teamtalk.nickname}
        try:
            flags = bot.ttclient.flags
            out["connected"] = bool(flags & Flags.CONNECTED)
            out["logged_in"] = bool(flags & Flags.AUTHORIZED)
            if out["logged_in"]:
                out["channel"] = bot.ttclient.channel.name or "/"
        except Exception:  # noqa: BLE001  (said as not connected)
            pass
        try:
            out["state"] = bot.player.state.value
            out["volume"] = int(bot.player.volume)
            track = getattr(bot.player, "track", None)
            if out["state"] != "Stopped" and track is not None:
                out["track"] = str(getattr(track, "name", "") or getattr(track, "url", ""))
        except Exception:  # noqa: BLE001
            pass
        return out

    # --- listening ---
    def start(self) -> None:
        folder = os.path.dirname(self.path)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        os.chmod(self.path, 0o600)
        self.server.listen(4)
        threading.Thread(target=self.accept, daemon=True, name="LocalControl").start()
        logging.info("Sona Media Center's control socket is ready.")

    def accept(self) -> None:
        while self.server is not None:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            with self.lock:
                self.clients.append(client)
            threading.Thread(target=self.serve, args=(client,), daemon=True,
                             name="LocalControlClient").start()

    def serve(self, client: socket.socket) -> None:
        buffer = b""
        try:
            while True:
                chunk = client.recv(65536)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    self.handle(line)
        except OSError:
            pass
        finally:
            with self.lock:
                if client in self.clients:
                    self.clients.remove(client)
            try:
                client.close()
            except OSError:
                pass

    def handle(self, line: bytes) -> None:
        try:
            request = json.loads(line.decode() or "{}")
        except ValueError:
            return
        if not isinstance(request, dict):
            return
        if request.get("status"):
            self.send({"status": self.status()})
        text = request.get("cmd")
        if isinstance(text, str) and text.strip():
            user = self.user()
            self.bot.command_processor(Message(text.strip(), user, user.channel,
                                               MessageType.User))

    def close(self) -> None:
        server, self.server = self.server, None
        if server is not None:
            try:
                server.close()
            except OSError:
                pass
        try:
            os.unlink(self.path)
        except OSError:
            pass
