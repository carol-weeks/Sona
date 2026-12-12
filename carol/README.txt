Carol's programs
================

Carol, a Sona user, wrote these programs for people who use a screen
reader, and asked for them to come with Sona. They are hers; Sona only
packages them. They are under the GNU General Public License, version 3
(LICENSE in this folder).

- lifepulse-atlas: LifePulse Atlas, a life simulation game (Games).
- storyshelf: Story Shelf, to write, read aloud and publish stories,
  poems and novels (Office).
- purple-desserts: Purple Desserts, three games in one window (Games).
- ../alt-f4-closer: Alt+F4 Closer, a small window that lets Alt+F4 close
  the window in front when a desktop does not (Accessories).

Each folder holds Carol's program, her README.md, and two files Sona
added: package.nix (how Sona builds it) and a .desktop file (its Main
Menu entry). Her own flake.nix, default.nix, shell.nix and run.sh are
left out, as Sona builds the programs itself.

What Sona changed, for Carol
----------------------------

Sona's screen reader is Linda, not Orca, and Linda does not read a label
whose text changes. So the changes are mostly about being heard. Every
change in the code has a comment starting with "Sona:". The first
commit of these folders is exactly what Carol sent (apart from the
renames in Purple Desserts), so "git diff" against it shows every change.

All three:
- What the status line says is also sent to the screen reader as an
  announcement, so it is spoken (spd-say where that cannot be done).
- Status and summary lines can be reached with Tab, to hear them again.

LifePulse Atlas:
- The status line and the day's recap keep their text as their name
  (the name used to hide the figures from the screen reader); the old
  names are now descriptions.
- In the DMV tests the question gets the focus first; before, the
  focus went to the first answer and the question went unheard.
- Labels are tied to their boxes (name, city, carrier, bank, moving).
- The boxes typed in inside the city and text recipient lists have names.
- Enter in the start window starts the life.
- The text history and the life log scroll instead of making the window
  taller than the screen.
- Going on a date no longer adds the partner's name to the text
  recipients again each time.
- Its sounds (canberra-gtk-play) already follow Sona's "Event sounds"
  switch; tested, nothing changed.

Story Shelf:
- Network sharing (Control+H) hands out only the website it made:
  index.html, the work pages and works.json. Before, it handed out every
  file in the website folder and below it, with folder listings, so a
  website folder set to the home folder shared the whole home folder.
- The website folder must be empty or one Story Shelf made (it leaves a
  file .storyshelf-website there). Before, publishing overwrote any
  index.html in the chosen folder and removed files named work-*.html.
- The sharing message says that only published works are shared, how
  sharing stops, and that a firewall may keep other computers out.
- A library from the internet is checked before use: only the parts
  Story Shelf needs are kept, as text, and at most 20 MB is read. Before,
  a work of an unknown type stopped the program, and once saved to the
  shelf, stopped it at every start.
- Read Aloud goes through speech-dispatcher at "text" priority, in the
  voice chosen for the computer, so the screen reader's own speech comes
  first and the two never talk at once. Stop Reading stops only Story
  Shelf's speech. espeak-ng is used only where speech-dispatcher is
  missing.
- The reader opened from "Browse an Online Library" took no keys (the
  browse window was modal); now it does.
- Buttons have letters of their own: New Story is Alt+T, New Poem
  Alt+M, New Novel Alt+V, Publish or Unpublish Alt+U, Connect Alt+N.
  Before, several buttons shared a letter, so Alt+letter only moved
  between them.

Purple Desserts:
- The three games are renamed: Memory Match, Dress Up Shop and Cupcake
  Corner. Their old names are those of Microsoft's games in Windows
  Vista's Purble Place, and Sona must not use them. The games play
  exactly as Carol made them. The hub, once Purple Place, now has the
  new name Carol gave it, Purple Desserts. Carol is free
  to publish her original version herself.
- On the menu, 1, 2, 3 and Q work without Alt, as the menu says.
- The menu's first line is said once the window is up (said at once,
  the screen reader missed it).
- Its sounds are tones the program makes itself (no recorded sounds
  are included). They are the game's own and play whatever the
  "Event sounds" switch says.

Alt+F4 Closer:
- The status label keeps its text as its accessible name (with "Status"
  as its description), and changes are announced to the screen reader
  (spd-say where no announcement can be sent).
- The intro line can also be reached with Tab.
