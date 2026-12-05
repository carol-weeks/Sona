Talking Maps

Weather, maps, places nearby, turn-by-turn directions and alerts, in one
GTK 3 window made for screen readers.

What it does
- Save places by address, city and state, or zip code, or by Use My Location.
- Weather now, a rain outlook, the next 12 hours and 7 days.
- Alerts for every saved place, as desktop notifications and spoken:
  severe weather, rain or snow starting or coming soon, nice sunny days,
  and traffic on routes you watch.
- A map you can explore with the arrow keys; it says where you moved to.
- Places nearby, nearest first, with distance and direction. Type a name
  such as Dunkin or Krispy Kreme to find the nearest ones.
- Turn-by-turn directions for driving, walking and bicycling; bus and
  train with a Google key; and a flying estimate with nearby airports for
  far-away cities.

Where the data comes from
With a Google API key (Settings page): Google Geocoding, Places (New),
Routes, Maps Static, Weather and Geolocation. Google charges past its
free monthly amount.
Without a key: OpenStreetMap (Nominatim, Overpass, routing.openstreetmap.de
and map tiles), Open-Meteo weather, and US National Weather Service alerts.
Traffic alerts and bus and train directions need the Google key.

Flight times are estimates from the distance, not real flight schedules.

Run it
  nix run .
  talking-maps --background   (only watch for alerts, no window)

Getting around
- Up and Down arrows pick a section from the list on the left.
- Right arrow or Enter goes into it; Escape comes back to the list.
- Inside a section, Up and Down (and Left and Right on buttons) move
  between controls. Tab and Shift+Tab work everywhere.
- Press Alt by itself (or F10) for the settings menu.
- The help shows the first time Talking Maps starts. F1 opens it again.

License: GPL-3.0-or-later.
