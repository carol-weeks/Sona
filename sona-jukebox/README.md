# Sona Jukebox

A shared listening room for the computers in your home. One computer
hosts a room; the others join it with the room's code. Every computer in
the room plays the same music, podcast or radio station at the same
moment, from one shared queue.

Anyone in the room can:

- add songs and other sound files (they are sent to the room, so the
  other computers don't need a copy), whole folders, web addresses,
  radio stations (found with radio-browser.info) and podcast episodes
  (found with Apple Podcasts, or from a feed address);
- move tracks up and down the queue, play one next, or take one out;
- pause, resume, skip, or move 15 seconds ahead or back, for everyone;
- play a sound from the sound board on every computer at once.

Volume is set on each computer by itself.

## Using it

Start it from the Main Menu, or type `sona-jukebox`.

1. On one computer, press Control+H to host a room. Give it a name and
   a code (four numbers are made up for you).
2. On each other computer, press Control+Shift+J to join. Rooms on your
   network are listed; pick one, type its code, and press Enter. If a
   room isn't found (some networks don't allow looking), type the host
   computer's name or IP address.
3. Tick "each time Sona Jukebox starts" in either window, and that
   computer hosts or joins on its own from then on. A computer set to
   join keeps trying every 20 seconds until the room is open.

F1 in the window lists every key. The main ones:

- Control+O add songs, Control+Shift+O add songs to play next,
  Control+D a folder, Control+L a web address, Control+R a radio
  station, Control+E a podcast episode.
- Control+P pause or resume, Control+J skip, Control+] and Control+[
  15 seconds ahead or back.
- Control+Up and Control+Down: louder and quieter, on this computer.
- Control+I what's playing, Control+U who's listening.
- Control+1 to Control+0: the sound board's first ten sounds.
- Tab moves between the queue, the sound board, the people listening
  and the history.

## Keys that work in any program

While the window is open, these commands talk to it, so they can be put
on keyboard shortcuts (MATE's Keyboard Shortcuts):

    sona-jukebox --react 1        (or --react applause)
    sona-jukebox --skip
    sona-jukebox --pause
    sona-jukebox --say-playing
    sona-jukebox SONG.mp3         (adds it; --next SONG.mp3 to play it next)

## The sound board

Ten sounds are built in: applause, an air horn, a rimshot, a drum roll,
ta-da, a sad trombone, a ding, a cheer, a boo and a whoosh. Sona Jukebox
makes them itself from tones and noise, so they belong to no one else.

To add your own, put sound files in `~/.config/sona-jukebox/sounds` on
the computer that hosts the room. They come after the built-in ones,
the next time the room is hosted.

## How it keeps in step

The host keeps the queue and says when each track started, by its own
clock. Each computer measures how far its clock is from the host's,
starts the track at the same moment, and every two seconds checks it is
still within about a third of a second, catching up if not. Live radio
can't be lined up exactly: each computer gets the station from the
internet itself, so they may be a second or two apart.

## The network

Rooms use ports 47830 to 47832 on your home network. Sona opens them in
its firewall. Nothing listens on them until a room is hosted, and joining
a room or sending it a song needs the room's code. Songs sent to a room
are kept only while the room is open.

## Licence

GPL version 3 or later. See LICENSE.
