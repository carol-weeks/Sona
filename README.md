# Sona Radio

Listen to iHeartRadio, TuneIn, Pandora and podcasts in one window. Sona Radio is
made for blind people using a screen reader. It is laid out like Sona
Manager, so it works well with the Linda screen reader. It also works
with Orca.

Sona Radio isn't made by, or connected with, iHeartMedia, TuneIn or
Pandora.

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
- Favorites: keep the iHeartRadio and TuneIn stations you like in one
  list.
- The name of each new song is read out as it starts. You can switch
  that off.

## Install

On Sona, or any NixOS computer with flakes, try it without installing:

    nix run github:jhdrummer3/sona-radio

Install it for yourself:

    nix profile install github:jhdrummer3/sona-radio

Or add it to your system. In /etc/nixos/flake.nix, add the input:

    sona-radio.url = "github:jhdrummer3/sona-radio";

Then add `inputs.sona-radio.nixosModules.default` to your modules, and set:

    programs.sona-radio.enable = true;

Sona Radio then appears in the menu under Sound and Video.

On other Linux systems, install Python 3, PyGObject with GTK 3, mpv and
pianobar. Then run the `sona-radio` file. Keep `sona-radio-pandora-event`
in the same folder.

## Keys

The window has a list of categories on the left and a page for each.

- Tab and Shift+Tab: move around the page you are on.
- Control+Page Down and Control+Page Up: next and previous category.
- Alt+F Favorites, Alt+I iHeartRadio, Alt+T TuneIn search, Alt+B Browse
  TuneIn, Alt+P Pandora, Alt+O Podcasts, Alt+E Episodes, Alt+S Podcast
  Search, Alt+L Log.
- Enter on a station: play it. Control+D: add it to Favorites.
- Browse TuneIn: Enter opens a folder, Backspace goes back up.
- Favorites: Delete removes a station. Alt+Up and Alt+Down move it.
- Control+P: pause and resume. Control+S: stop.
- Control+I: say what is playing.
- Control+Up and Control+Down: volume.
- Pandora only: Control+N next song, Control+L like, Control+K dislike.
- Podcasts only: Alt+Right skips ahead 30 seconds, Alt+Left goes back 15.
  Control+Shift+Up and Control+Shift+Down change the speed.
- Podcasts: Delete unsubscribes. Episodes: Backspace goes back.
- F1: keyboard help. F10: the menus. Control+Q: quit.

Everything Sona Radio says is also written in the Log category.

## Where things are kept

- Favorites: `~/.config/sona-radio/favorites.json`
- Settings: `~/.config/sona-radio/settings.json`
- Podcasts, and where you stopped in each episode:
  `~/.config/sona-radio/podcasts.json`
- Downloaded episodes: the `Podcasts` folder in your home folder, one
  folder for each podcast.
- Pandora sign in: `~/.config/sona-radio/pianobar/config`. Only you can
  read it. The password is kept there in plain text, as pianobar needs
  it. Sign out on the Pandora page to delete it.

## How it works

iHeartRadio and TuneIn stations are found through their public station
lists and played with mpv. Pandora is played with pianobar. Sona Radio
types pianobar's keys for you, and pianobar tells Sona Radio about each
new song through the small `sona-radio-pandora-event` program.

Podcasts are searched in the public directories of Apple Podcasts,
gpodder.net and fyyd, and played from their RSS feeds with mpv.
Spotify can't be searched without a Spotify developer key, and most of
its shows only play inside Spotify. Stitcher closed in 2023. Most
podcasts on Spotify are also in Apple Podcasts.

## License

Sona Radio is free software under the GNU General Public License,
version 3 or any later version. See the LICENSE file.
