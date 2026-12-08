# Sona Media Center

Radio, podcasts, YouTube, your music, audiobooks, films with audio description and CDs in one window.
Sona Media Center was called Sona Radio; the `sona-radio` command still
starts it, and its settings are moved over the first time. Sona Media Center is
made for blind people using a screen reader. It is laid out like Sona
Manager, so it works well with the Linda screen reader.

Sona Media Center isn't made by, or connected with, iHeartMedia, TuneIn,
Pandora, YouTube, Google or Apple.

## What it does

- iHeartRadio: search by station name, city, call letters or kind of
  music, and play live stations.
- TuneIn: search, or browse TuneIn's own lists (local radio, music,
  talk, sports, by location, by language).
- Pandora: sign in with your Pandora account and play your stations.
  You can skip songs, and like or dislike them. Pandora only works in
  the United States.
- Podcasts: search Apple Podcasts, gpodder.net and fyyd, subscribe,
  and play episodes. Each episode carries on from where you stopped.
  Skip ahead and back, change the speed, download episodes to listen
  without the internet, and read the show notes.
- OPML, like the Victor Reader Stream: import your podcast list from
  another podcast program or a Stream, and export yours to one.
- YouTube and YouTube Music: search, or paste the address of a video,
  playlist or channel. Videos play as sound only; a playlist plays
  one video after another. Download a video or a whole list as MP3,
  M4A or Opus, or as an MP4 video.
- Music Library: the music in your Music folder, by artist and album,
  with search and shuffle.
- Show Queue: run a radio show. Build the running order ahead of time
  (files, folders, or songs from the Music Library), move songs up and
  down, play one next, and play it in order. Each line says the song,
  the artist, the length and whether it has played. Save and load it as
  an M3U8 playlist. Every song that plays is written in a play log, one
  plain text file a day, for music licences.
- Crossfade: off, or 2 to 10 seconds. Songs played one after another
  (Music Library, Play a File, Show Queue) fade into each other, as on
  the radio. Books, podcasts, films, CDs and the radio never overlap.
- Audiobooks: one folder for each book in your Audiobooks folder. Each
  book carries on from where you stopped.
- LibriVox (Alt+X): free audiobooks. Search a title or author; Enter
  downloads the book into Audiobooks.
- World Radio (Alt+W): stations from radio-browser.info, by name, country
  or kind; Control+D adds to Favorites.
- Internet Archive (Alt+R): old time radio, concerts and more; Enter opens a
  recording and plays its files in order; Download saves it in Music,
  Internet Archive. For testing, SONA_LIBRIVOX_URL, SONA_RADIOBROWSER_URL
  and SONA_ARCHIVE_URL point each service elsewhere.
- Films and Videos (Alt+J): your Videos folder. Enter plays a film's sound
  from where you stopped, with the audio description track chosen when
  one is marked. Control+J changes the track; the choice is kept.
- Continue Listening (Alt+U): what you started and have not finished.
- Bookmarks (Control+M, Control+G), the keyboard's music keys, Even Out
  Loud and Quiet, and Sound Output (Now Playing menu).
- Described Movies: films and television with audio description, from
  Audio Vault (audiovault.net): the sound with the description in it,
  no picture. Search by title, download a film or a season, and play
  it from where you stopped. Downloading needs a free Audio Vault
  account of your own.
- Recording the radio: Control+R records the station that is playing
  into Music, Radio Recordings; Control+R again stops. Recordings
  (Alt+G) lists your recordings and your timed recordings. Record later
  records a favorite station at a set time, once or every week, with the
  window closed, while you are logged in (systemd user timers in
  ~/.config/systemd/user).
- Podcasts that download by themselves: "Download new episodes by
  themselves" in a podcast's Episodes checks every hour, with a
  notification. "Downloads to keep of each podcast" (in Podcasts, 5)
  says how many stay.
- Spotify (Alt+Q), with your own Spotify Premium account, through
  go-librespot, which runs only while Sona Media Center is open and
  listens on 127.0.0.1 only. Sign in once; search, or open your
  playlists, liked songs, albums and followed artists. The sign in is
  kept in ~/.config/sona-media-center/spotify, readable only by you;
  Sign out of Spotify removes it. Songs play at 320 kilobits a second,
  the best Spotify gives players other than its own apps; Control+I says
  the quality. Spotify's lossless (FLAC) sound is not possible: Spotify
  locks it with a protection (its "PlayPlay" keys) that go-librespot is
  not allowed to undo.
- SiriusXM (Alt+Z), with your own subscription: sign in with your
  SiriusXM email address and password; the channels are a plain list,
  with Find a channel to narrow it, and each new song is said. SiriusXM
  has no public way in for other players, so this uses what its web
  player uses, and may stop working when SiriusXM changes it. Its
  channels can't be recorded.
- Bandcamp (Alt+K): your purchases, downloaded in FLAC into your Music
  folder, as Artist, then Album. You sign in at bandcamp.com in your web
  browser, and Sona Media Center takes that sign in (its "identity"
  cookie only) from the browser.
- Apple Music: search Apple Music's catalogue for songs, albums and
  artists. Enter plays a song, and the songs after it follow, in Apple's
  own web player, in a Firefox window of Sona Media Center's own; the
  Now Playing keys (pause, next, previous, skip, volume, what's playing)
  work as for everything else. Sign in to Apple Music once, with your own
  subscription, to hear whole songs; without it Apple plays 30 seconds.
  Play preview plays the 30 seconds with mpv, without Apple's player.
  Copy link (Control+C in the list) copies the Apple Music address.
  Nothing from Apple Music is downloaded or saved. For testing,
  SONA_ITUNES_URL points the search elsewhere, and SONA_APPLE_WEB_URL
  the web player.
- TeamTalk Bot: a TeamTalk bot, made from StreamerBot (by kcrpine), that
  plays YouTube, YouTube Music, podcasts, Spotify (Premium), AudioVault,
  Apple Music, Amazon Music, Netflix, Disney+, Paramount+, Hulu, Tubi and
  web addresses into a TeamTalk channel,
  from this computer: no Docker, no server. Type the server, the bot's
  account and the channel, and press Start the bot. People in the channel
  control it with StreamerBot's text commands (h for help); the page
  controls it too: search YouTube and play a result in the channel, play
  an address, pause, skip, volume, and send any command. Its sound goes
  only to the channel unless Hear the bot here too is checked. Connect this
  account opens a service's sign-in page in the web browser (the bot's
  account portal listens on 127.0.0.1 only). The video and music sites play
  in Google Chrome (install it in Sona Manager), driven by Playwright, on a
  private Xvfb display nobody sees, with Chrome's sandbox kept on; without
  Chrome they say how to get it. Nothing copy protected can be downloaded.
  Rebroadcasting those sites to a channel is likely against their terms;
  that is the bot owner's decision. It
  needs BearWare's TeamTalk SDK (a 30-day trial unless a licence is
  entered), which each computer fetches from bearware.dk.
- Convert Music: change your own music files (FLAC, MP3, M4A, WAV and so
  on) to MP3, M4A (AAC), FLAC, Opus, Ogg Vorbis or WAV, at the quality you
  choose, next to each file or in the Converted folder in your Music
  folder. The song names and, in MP3, M4A and FLAC, the cover picture are
  kept. Files with copy protection can't be converted.
- Play an Address (Control+O): any radio stream, or a page yt-dlp can
  play the sound of. Control+Shift+C copies the address of what is
  playing. A station that drops after playing a while is connected again
  by itself, up to three times in five minutes; an episode or a video
  whose connection is lost carries on from where it stopped, once.
- CDs: play audio CDs, with the album, artist and track names from
  MusicBrainz, the free music database. Rip them to FLAC, MP3, Ogg
  Vorbis or Opus, named and tagged, into your Music folder.
- Next and previous track, skipping and speed for albums, CDs and books.
- A sleep timer that stops playing after 15 minutes to 2 hours.
- VLC plays CDs, and steps in by itself when mpv can't play something.
- Favorites: keep the iHeartRadio and TuneIn stations you like in one
  list.
- The name of each new song is read out as it starts. You can switch
  that off.

## Install

On Sona, or any NixOS computer with flakes, try it without installing:

    nix run github:chasecichorz/Sona?dir=sona-media-center

Install it for yourself:

    nix profile install github:chasecichorz/Sona?dir=sona-media-center

Or add it to your system. In /etc/nixos/flake.nix, add the input:

    sona-media-center.url = "github:chasecichorz/Sona?dir=sona-media-center";

Then add `inputs.sona-media-center.nixosModules.default` to your modules, and set:

    programs.sona-media-center.enable = true;

Sona Media Center then appears in the menu under Sound and Video.

On other Linux systems, install Python 3, PyGObject with GTK 3, mpv and
pianobar. Then run the `sona-media-center` file. Keep `sona-media-center-pandora-event`
in the same folder.

## Keys

The window has a list of categories on the left and a page for each.

- Tab and Shift+Tab: move around the page you are on.
- Control+Page Down and Control+Page Up: next and previous category.
- Alt+F Favorites, Alt+I iHeartRadio, Alt+T TuneIn search, Alt+B Browse
  TuneIn, Alt+P Pandora, Alt+O Podcasts, Alt+E Episodes, Alt+S Podcast
  Search, Alt+Y YouTube, Alt+M Music Library, Alt+A Audiobooks, Alt+V Described
  Movies, Alt+J Films and Videos, Alt+U Continue Listening, Alt+X
  LibriVox, Alt+W World Radio, Alt+R Internet Archive, Alt+G Recordings,
  Alt+Q Spotify, Alt+Z SiriusXM, Alt+K Bandcamp, Alt+C CD, Alt+L Log.
  Apple Music, Convert Music and TeamTalk Bot have no Alt key (every
  letter is taken): choose them in the list of categories.
- Show Queue (in the list of categories; no Alt key): Enter plays from
  the selected song, Delete removes it, Alt+Up and Alt+Down move it,
  Insert adds files, Control+Shift+N plays the selected song next,
  Control+Shift+S saves, Control+Shift+L loads. Control+E adds the
  Music Library's selection from anywhere. The Menu key, Shift+F10 or a
  right click lists everything; so do the Show Queue menu and the
  buttons on the page.
- Crossfade: in the Media menu and the Show Queue menu. With it on,
  Control+N and Control+B fade quickly into the next or previous song.
- Control+O: play an address. Control+Shift+O: play a file (one or
  more, from anywhere). Control+Shift+C: copy the address of what is
  playing.
- Control+R: record the station that is playing, or stop.
- Enter on a station: play it. Control+D: add it to Favorites.
- Browse TuneIn: Enter opens a folder, Backspace goes back up.
- Favorites: Delete removes a station. Alt+Up and Alt+Down move it.
- Control+P: pause and resume. Control+S: stop.
- Control+I: say what is playing.
- Control+Up and Control+Down: volume.
- Pandora only: Control+N next song, Control+L like, Control+K dislike.
- Control+N: next song (Pandora), or next track or part. Control+B:
  back a track or part. Control+T: the sleep timer.
- Podcasts, music, CDs and books: Alt+Right skips ahead 30 seconds, Alt+Left goes back 15.
  Control+Shift+Up and Control+Shift+Down change the speed.
- Podcasts: Delete unsubscribes. Episodes: Backspace goes back.
- YouTube: Enter plays a video or opens a playlist. Backspace goes back.
- F1: keyboard help. F10: the menus. Control+Q: quit.

Everything Sona Media Center says is also written in the Log category.

## Where things are kept

- Favorites: `~/.config/sona-media-center/favorites.json`
- Settings: `~/.config/sona-media-center/settings.json`
- Podcasts, and where you stopped in each episode:
  `~/.config/sona-media-center/podcasts.json`
- Downloaded episodes: the `Podcasts` folder in your home folder, one
  folder for each podcast.
- Ripped CDs: the Music folder, as Artist, then Album. The tracks of a
  disc that is one of a set start with the disc's number, as in
  `2-01`, so the discs stay in order and apart. A file that is already
  there is only replaced if you say so.
- YouTube downloads: sound in the `YouTube` folder in your Music folder,
  videos in the `YouTube` folder in your Videos folder. A playlist gets
  a folder of its own.
- Where you stopped in each audiobook: `~/.config/sona-media-center/audiobooks.json`
  (described films keep their place there too)
- Described films and seasons: the `Described Movies` folder in your home
  folder. A film is one file; a season is a folder.
- The Audio Vault sign in: `~/.config/sona-media-center/audiovault.json`
  (your email address and password) and `audiovault-cookies.txt`, both
  readable only by you. Sign out of Audio Vault deletes them.
- The Show Queue as it is now (so it is there next time):
  `~/.config/sona-media-center/show.json`. Saved running orders: the
  `Shows` folder in your Music folder at first (M3U8 playlists, which
  other players read too). Play logs: `Shows/Play logs` in your Music
  folder, one file a day named by the date, such as `2026-12-07.txt`:
  a heading, then one line for each song that started playing from the
  Show Queue, with the time, title, artist, album, length and file,
  separated by tabs (a spreadsheet opens it as a table).
- What the Music Library found (so it starts quickly):
  `~/.cache/sona-media-center/library.json`
- SiriusXM sign in: `~/.config/sona-media-center/siriusxm.json` (your
  email address, password and session), readable only by you. Sign out of
  SiriusXM deletes it.
- Bandcamp sign in: `~/.config/sona-media-center/bandcamp.json` (the
  "identity" cookie from your web browser), readable only by you. Sign
  out of Bandcamp deletes it; your browser stays signed in.
- Bandcamp purchases: the Music folder, as Artist, then Album; a song
  bought on its own goes in the artist's `Singles` folder.
- TeamTalk Bot: the page's settings in
  `~/.config/sona-media-center/teamtalk-bot/settings.json` and the bot's own
  in `config.json` beside it (both readable only by you, as they hold its
  password), and its log in `bot.log`.
- Pandora sign in: `~/.config/sona-media-center/pianobar/config`. Only you can
  read it. The password is kept there in plain text, as pianobar needs
  it. Sign out on the Pandora page to delete it.

## How it works

iHeartRadio and TuneIn stations are found through their public station
lists and played with mpv. Pandora is played with pianobar. Sona Media Center
types pianobar's keys for you, and pianobar tells Sona Media Center about each
new song through the small `sona-media-center-pandora-event` program.

CDs are read with libdiscid and looked up on MusicBrainz, ripped with
cdparanoia (which corrects for scratches) and saved with ffmpeg. VLC plays
them. Music files' names are read with mutagen.

Podcasts are searched in the public directories of Apple Podcasts,
gpodder.net and fyyd, and played from their RSS feeds with mpv.
Stitcher closed in 2023. Most podcasts on Spotify are also in Apple
Podcasts.

YouTube is searched and downloaded with yt-dlp, and played with mpv,
which asks yt-dlp for each video's sound. The YouTube page follows
[StreamerBot](https://github.com/kcrpine/StreamerBot), the TeamTalk
streaming bot, which does the same in a TeamTalk channel. On other Linux
systems, install yt-dlp as well.

Play an Address, Copy Its Address and connecting again by itself are
ideas from StreamerBot too (by kcrpine; MIT licence). No code of it is
copied.

SiriusXM is reached the way its own web player reaches it
(api.edge-gateway.siriusxm.com): this computer signs in as a web player,
asks for a channel's stream, and plays it with mpv through a small
go-between on 127.0.0.1 that fetches the stream's pieces and asks
SiriusXM for the key that unlocks them, with your session. The steps
were learnt from sxm-player by yob15662 (Apache 2.0) and stream-providers
by profullstack (MIT); no code of theirs is copied.

Apple Music is searched with Apple's public search (the iTunes Search
API, itunes.apple.com/search and /lookup), in the store of the country
in LANG. Previews play with mpv. Whole songs are copy protected, so they
play in Apple's own web player (music.apple.com), in Firefox, which
plays protected media with Widevine. Sona Media Center starts Firefox
with a profile of its own (`~/.config/sona-media-center/apple-music-firefox`,
readable only by you, where your Apple Music sign in is kept) and its
remote control (WebDriver BiDi) on 127.0.0.1, and asks the page's
MusicKit player to play, pause, skip and so on, and what is playing. The
window closes when Sona Media Center does. Firefox must be installed. Convert Music uses ffprobe to look at a
file and ffmpeg to convert it, writing a hidden part file that is only
renamed once it is whole.

The TeamTalk Bot page runs the sona-teamtalk-bot package (Sona's
teamtalk-bot folder: StreamerBot 2.4.5, MIT, made to run on Sona; its
README says what was changed). Media Center makes the bot a sound outlet
of its own with pactl (a null sink, `sona_ttbot_main`), writes its
config.json, starts it in the background, and talks to it through a Unix
socket in a folder only you can open: commands go in, its replies and
its status (every two seconds) come back. The bot's mpv plays into the
outlet, and the bot sends the outlet's sound to the channel; Hear the bot
here too adds a loopback to your speakers. Everything is ended and
unloaded when the bot stops or the window closes.

Bandcamp purchases are listed with the requests bandcamp.com's own pages
make (collection_summary and fancollection), and fetched from each
purchase's download page in FLAC (or the best MP3 when there is no
FLAC). bandcampsync by meeb (BSD) was the guide; no code of it is copied.
The sign in is read from the web browser with yt-dlp's cookie reader.

## License

Sona Media Center is free software under the GNU General Public License,
version 3 or any later version. See the LICENSE file.
