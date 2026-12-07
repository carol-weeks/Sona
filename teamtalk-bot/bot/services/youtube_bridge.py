"""YouTube for Sona's built-in TeamTalk bot, through yt-dlp.

StreamerBot (which this bot comes from) talks to YouTube through a separate
Node.js service, the YouTube.js bridge, made for servers that YouTube
distrusts. On a Sona computer, at home, yt-dlp does the same job with
nothing else running, so this class keeps the bridge's methods and answers
(the YouTube and YouTube Music services call them unchanged) and does the
work with yt-dlp instead.
"""
from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from typing import Any, Callable, Optional

from bot import errors
from bot.services.stream_proxy import is_live_url

logger = logging.getLogger(__name__)

# How long a download may receive nothing before ffmpeg gives up on it.
_STALL_TIMEOUT_MICROSECONDS = 60_000_000
# How long a resolved stream address is used again: YouTube's addresses
# last about six hours; this stays well inside that.
_RESOLVE_KEEP_SECONDS = 60 * 60


def _yt_dlp():
    import yt_dlp  # imported when first needed: it takes a moment to load
    return yt_dlp


YOUTUBE_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
                 "youtu.be", "www.youtube-nocookie.com", "youtube-nocookie.com")


def _youtube_only(target: str) -> None:
    """yt-dlp would take almost any address (its "generic" reader), but the
    bridge only ever answered for YouTube, and the bot counts on that: an
    address YouTube refuses is then played as it is, by mpv."""
    from urllib.parse import urlparse
    if target.startswith(("ytsearch", "https://music.youtube.com/search")):
        return
    host = (urlparse(target).hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        raise errors.ServiceError("Invalid YouTube URL")


def _watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _entry(e: dict[str, Any]) -> dict[str, Any]:
    """One video as the bridge described it."""
    vid = e.get("id") or ""
    url = e.get("webpage_url") or e.get("url") or ""
    if vid and (not url or not url.startswith("http") or "googlevideo" in url):
        url = _watch_url(vid)
    return {
        "id": vid,
        "videoId": vid,
        "title": e.get("title") or "",
        "uploader": e.get("uploader") or e.get("channel") or e.get("artist") or "",
        "webpage_url": url,
        "duration": e.get("duration"),
        "is_live": bool(e.get("is_live") or e.get("live_status") == "is_live"),
        "album": e.get("album") or "",
        "artist": e.get("artist") or "",
    }


class YouTubeBridge:
    def __init__(self, client: str = "WEB") -> None:
        self.client = client
        self.cookiefile = os.getenv("SONA_TTBOT_YOUTUBE_COOKIES") or None
        self._resolve_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._resolve_cache_lock = threading.Lock()

    def _options(self, **more: Any) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
        }
        if self.cookiefile and os.path.isfile(self.cookiefile):
            opts["cookiefile"] = self.cookiefile
        opts.update(more)
        return opts

    def _extract(self, target: str, **more: Any) -> dict[str, Any]:
        _youtube_only(target)
        yt_dlp = _yt_dlp()
        try:
            with yt_dlp.YoutubeDL(self._options(**more)) as ydl:
                info = ydl.extract_info(target, download=False)
        except yt_dlp.utils.DownloadError as exc:
            text = str(exc).replace("ERROR: ", "").strip()
            if "Unsupported URL" in text or "is not a valid URL" in text:
                raise errors.ServiceError("Invalid YouTube URL") from exc
            raise errors.ServiceError(text or "YouTube refused that") from exc
        if not isinstance(info, dict):
            raise errors.ServiceError("YouTube gave nothing for that")
        return info

    # -- what the bridge offered ---------------------------------------------
    def health(self) -> bool:
        try:
            _yt_dlp()
            return True
        except ImportError:
            return False

    def wait_ready(self, timeout: float = 5.0) -> bool:
        return self.health()

    def auth_status(self, fresh: bool = False) -> dict[str, Any]:
        # There is no sign-in to keep: yt-dlp plays as a visitor, which a
        # home internet connection is allowed to. A cookie file, if one is
        # set, is used as it is.
        return {"state": "signed_in" if self.cookiefile else "no_session"}

    def is_signed_in(self) -> bool:
        return self.auth_status().get("state") == "signed_in"

    def resolve(self, url: str = "", video_id: str = "") -> dict[str, Any]:
        key = video_id or url
        if not key:
            raise errors.ServiceError("No YouTube video given")
        now = time.time()
        with self._resolve_cache_lock:
            cached = self._resolve_cache.get(key)
            if cached and cached[0] > now:
                return cached[1]
        info = self._extract(_watch_url(video_id) if video_id else url,
                             format="bestaudio/best")
        stream = info.get("url") or ""
        if not stream:
            for f in info.get("requested_formats") or []:
                if f.get("acodec") not in (None, "none"):
                    stream = f.get("url") or ""
                    break
        if not stream:
            raise errors.ServiceError("YouTube gave no sound for that video")
        resolved = dict(_entry(info))
        resolved.update({
            "url": stream,
            "http_headers": info.get("http_headers") or {},
            "cache_expires_at_ms": (now + _RESOLVE_KEEP_SECONDS) * 1000,
        })
        if not resolved["is_live"]:
            with self._resolve_cache_lock:
                self._resolve_cache[key] = (now + _RESOLVE_KEEP_SECONDS, resolved)
        return resolved

    def invalidate(self, url: str = "", video_id: str = "") -> None:
        with self._resolve_cache_lock:
            self._resolve_cache.pop(video_id or url, None)

    def info(self, url: str = "", video_id: str = "") -> dict[str, Any]:
        return _entry(self._extract(_watch_url(video_id) if video_id else url,
                                    extract_flat="in_playlist"))

    def playlist(self, url: str) -> dict[str, Any]:
        info = self._extract(url, extract_flat="in_playlist", noplaylist=False,
                             playlistend=500)
        entries = [_entry(e) for e in info.get("entries") or [] if isinstance(e, dict)]
        return {"title": info.get("title") or "", "uploader": info.get("uploader") or "",
                "entries": [e for e in entries if e["id"]]}

    def search(self, query: str, limit: int, mode: str = "video") -> dict[str, Any]:
        limit = max(1, min(int(limit or 1), 50))
        entries: list[dict[str, Any]] = []
        words = query.strip()
        if words.startswith(("http://", "https://")) and " " not in words:
            # A YouTube link "searched" for (qa LINK) is that very video.
            try:
                found = self.info(url=words)
                if found.get("id"):
                    return {"entries": [found]}
            except errors.ServiceError:
                pass
        if mode == "music":
            # YouTube Music's own search, songs first; plain YouTube if
            # that finds nothing.
            try:
                from urllib.parse import quote
                info = self._extract(f"https://music.youtube.com/search?q={quote(query)}#songs",
                                     extract_flat="in_playlist", noplaylist=False,
                                     playlistend=limit)
                entries = [_entry(e) for e in info.get("entries") or [] if isinstance(e, dict)]
            except errors.ServiceError as exc:
                logger.info(f"YouTube Music search failed, trying YouTube: {exc}")
        if not entries:
            info = self._extract(f"ytsearch{limit}:{query}", extract_flat="in_playlist",
                                 noplaylist=False)
            entries = [_entry(e) for e in info.get("entries") or [] if isinstance(e, dict)]
        return {"entries": [e for e in entries if e["id"]][:limit]}

    def recommendations(self, video_id: str, limit: int = 20) -> dict[str, Any]:
        # yt-dlp has no "up next" list; the YouTube service then reads it
        # from the watch page itself (its _get_recommendations).
        return {"entries": []}

    def download(
        self,
        url: str,
        file_path: str,
        video: bool = False,
        relay: Optional[Callable[[str, dict[str, str]], str]] = None,
    ) -> None:
        """Save url to file_path: the sound as MP3, or with video as MP4."""
        info = self._extract(url, format="bestvideo[ext=mp4]+bestaudio[ext=m4a]/best"
                             if video else "bestaudio/best")
        if info.get("is_live") or info.get("live_status") == "is_live":
            raise errors.LiveBroadcastError("The video is a live broadcast still on air")
        headers = info.get("http_headers") or {}
        formats = info.get("requested_formats") or [info]
        audio = next((f.get("url") for f in formats if f.get("acodec") not in (None, "none")), "")
        picture = next((f.get("url") for f in formats if f.get("vcodec") not in (None, "none")), "")
        if any(u and is_live_url(u) for u in (audio, picture)):
            raise errors.LiveBroadcastError("The video is a live broadcast still on air")

        def through(u: str) -> str:
            return relay(u, headers) if u and relay else u

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-rw_timeout", str(_STALL_TIMEOUT_MICROSECONDS)]
        if headers.get("User-Agent"):
            cmd += ["-user_agent", headers["User-Agent"]]
        if not video:
            if not audio:
                raise errors.ServiceError("YouTube gave no sound for that video")
            cmd += ["-i", through(audio), "-vn", "-codec:a", "libmp3lame", "-b:a", "320k", file_path]
        else:
            if not picture or not audio:
                raise errors.ServiceError("YouTube gave no video for that")
            if picture == audio:
                cmd += ["-i", through(picture), "-c", "copy", "-movflags", "+faststart", file_path]
            else:
                cmd += ["-i", through(picture), "-i", through(audio), "-map", "0:v:0",
                        "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                        "-movflags", "+faststart", file_path]
        logger.info("yt-dlp download: starting ffmpeg")
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            raise errors.ServiceError(f"FFmpeg failed with exit code {exc.returncode}") from exc
