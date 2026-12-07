# Sona's TeamTalk Bot

The TeamTalk streaming bot that runs inside Sona Media Center (its
**TeamTalk Bot** page). It plays YouTube, YouTube Music and web addresses
into a TeamTalk channel, and people in the channel control it with the same
text commands as StreamerBot (`h` for help).

It is [StreamerBot](https://github.com/kcrpine/StreamerBot) 2.4.5 by kcrpine
(MIT licence, a fork of TTMediaBot by Gumerov Amir Eduardovich; see LICENSE),
made to run on a Sona computer with no Docker and no server. Media Center
starts it in the background, writes its settings, gives it a sound outlet of
its own, and talks to it through a private socket. Changes in StreamerBot
aren't copied here by themselves, and changes here aren't sent back.

## What is different from StreamerBot

- **No Docker, no server scripts.** The installer, the manager
  (`streamerbot.sh`), the auto-updater and the Dockerfile are left out. Sona
  updates the bot with the rest of Sona.
- **YouTube through yt-dlp.** StreamerBot reaches YouTube through a separate
  Node.js service (the YouTube.js bridge), made for servers YouTube distrusts.
  `bot/services/youtube_bridge.py` here keeps the same methods and answers,
  and does the work with yt-dlp. There is no Google sign-in to keep alive
  (the YouTube session keeper doesn't start when `SONA_TEAMTALK_BOT` is set);
  a cookie file can be given in `SONA_TTBOT_YOUTUBE_COOKIES`.
- **No Apple Music downloads, and no downloads of anything copy
  protected.** gamdl and the Apple Music downloader are removed, with the
  `dla` command and its questions. `dl` and `dlp` refuse Apple Music,
  Amazon Music, Netflix, Disney+, Paramount+, Hulu, Tubi and Spotify
  (`PROTECTED_SERVICES` in `bot/player/track.py`); so do the uploaders
  themselves.
- **Media Center's control socket** (`bot/modules/local_control.py`): one
  JSON object per line on a Unix socket in a folder only you can open
  (`SONA_TTBOT_CONTROL`). `{"cmd": "..."}` runs a command as an admin of the
  bot; replies come back as `{"reply": "..."}`. `{"status": true}` answers
  with the connection, channel, what is playing and the volume.
- **TeamTalkPy** (BearWare's Python wrapper for the SDK) isn't kept here: it
  is part of the SDK and under its licence, so the package takes it from
  the SDK each computer downloads (`teamtalk-sdk.nix`). StreamerBot's copy
  differed only in a fix for Windows.
- **libmpv** is found through `SONA_LIBMPV`; link shortening works only if
  pyshorteners is installed (it isn't packaged for NixOS).

## What it plays

Phase 1: YouTube, YouTube Music, web addresses, and the channel commands.
Phase 2: podcasts, Spotify (with go-librespot, from the PATH or
`SONA_GO_LIBRESPOT`; its sound goes to the bot's outlet and it leaves the
keyboard's music keys alone) and AudioVault. Their sign-ins use the bot's
account portal, which Media Center runs on 127.0.0.1 only, with links
pointing there (no "only works from this machine" warning on Sona). 
Phase 3: the browser services (Netflix, Disney+, Paramount+, Hulu, Tubi,
Amazon Music and Apple Music, played into the channel; never downloaded).
They need Google Chrome, which Sona Manager installs; the browser engine
finds it on the PATH (or `SONA_CHROME`) instead of reading StreamerBot's
Docker marker, launches it by path instead of `channel="chrome"`, keeps
Chrome's sandbox (no `--no-sandbox` on a desktop), and starts a private
Xvfb display of its own (`-displayfd`, ended with the bot) so Chrome's
windows never reach the desktop. Without Chrome, each of these services
says to install it from Sona Manager. The Apple Music service's `cookies`
(for gamdl) and the engine's `cookies` are removed.

Rebroadcasting these services into a channel is likely against their terms
of service (StreamerBot's README says so too); that is the bot owner's
decision.

## The TeamTalk SDK

The bot needs BearWare's TeamTalk 5 SDK (`teamtalk-sdk.nix`). It isn't free
software: without a licence key it runs as BearWare's trial, which BearWare
says "will disable themselves after 30 days of use". A licence name and key
can be entered on the TeamTalk Bot page. Only a licence owner may pass the
SDK on, so Sona doesn't: each computer downloads it from bearware.dk
itself, and it is never in Sona's ready-built store.
