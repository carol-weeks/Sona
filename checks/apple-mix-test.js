// checks/apple-mix-test.js: Apple Music's smooth endings (Crossfade), the
// watcher Sona Media Center puts in Apple's page (APPLE_MIX_JS), tried
// against a pretend Apple player in a real JavaScript engine.
//
//     node checks/apple-mix-test.js FOLDER
//
// FOLDER holds mix.js (the watcher, fade 4), vol.js (volume up 0.1) and
// status.js, written by checks/apple-web-test.py, which runs this.
const fs = require("fs"), path = require("path");
const dir = process.argv[2];
const read = (name) => fs.readFileSync(path.join(dir, name), "utf8");
let tick = null, now = 1e6;
global.window = global; global.setInterval = (f) => { tick = f; };
Date.now = () => now;
const m = { volume: 0.8, playbackState: 2, nowPlayingItemIndex: 0, currentPlaybackTime: 0,
  currentPlaybackDuration: 200, queue: { length: 3 }, skips: 0,
  skipToNextItem() { this.skips++; this.playbackState = 1; } };
global.MusicKit = { getInstance: () => m };
let fails = 0;
const check = (what, ok) => { console.log((ok ? "ok   " : "FAIL ") + what); if (!ok) fails++; };
const near = (a, b) => Math.abs(a - b) < 1e-6;
eval(read("mix.js"));
check("installed with fade 4", window.__sonaMix.fade === 4 && tick);
const step = (t) => { m.currentPlaybackTime = t; tick(); };
step(100); check("middle of the song: volume left alone", near(m.volume, 0.8));
step(195); check("before the fade (left 4.0): full", near(m.volume, 0.8));
step(197); check("half way through the fade: half volume", near(m.volume, 0.4));
m.playbackState = 3; step(197.5); check("paused in the fade: stays", near(m.volume, 0.4));
m.playbackState = 2;
eval(read("vol.js"));
check("volume up during the fade goes to the next song's volume", near(window.__sonaMix.base, 0.9) && near(m.volume, 0.4));
step(198); check("fade goes on from the new volume", near(m.volume, 0.9 * 0.25));
step(199); check("a second before the end: silent, next song asked for", m.volume === 0 && m.skips === 1);
step(199.1); check("asked only once", m.skips === 1);
m.nowPlayingItemIndex = 1; m.playbackState = 2; m.currentPlaybackTime = 0; tick();
check("next song there: its volume back", near(m.volume, 0.9) && window.__sonaMix.base === null);
// Seeking back during a fade brings the volume back.
step(196); check("fading the second song", m.volume < 0.9);
step(50); check("moved back: volume back", near(m.volume, 0.9));
// Stopped in a fade.
step(197); m.playbackState = 4; tick(); check("stopped in a fade: volume back", near(m.volume, 0.9));
m.playbackState = 2;
// Control+N in the fade: the next song comes, volume back.
step(197); m.nowPlayingItemIndex = 2; m.currentPlaybackTime = 0; tick();
check("skipped by hand in a fade: volume back", near(m.volume, 0.9));
// Last song: ends as it is.
step(199.5); check("last song: no fade, no skip", near(m.volume, 0.9) && m.skips === 1);
// Crossfade off.
m.nowPlayingItemIndex = 0;
eval(read("mix.js").replace(/\(4(\.0)?\)$/, "(0.0)"));
check("turned off", window.__sonaMix.fade === 0);
step(198); check("off: no fade", near(m.volume, 0.9) && m.skips === 1);
// Short song (jingle, 9 s): fade at most a third (3 s).
eval(read("mix.js"));
m.currentPlaybackDuration = 9; step(4.5); check("jingle: no fade yet 3.5 s before the cut", near(m.volume, 0.9));
step(6.5); check("jingle: half way through its 3 s fade", near(m.volume, 0.45));
// No skip if the next song never came: volume back after 5 s anyway.
step(8.0); check("jingle: next asked", m.skips === 2);
now += 6000; tick(); check("next song never came: volume back after 5 s", near(m.volume, 0.9));
const st = JSON.parse(eval(read("status.js")));
check("status says the fade", st.mix === 4);
console.log(fails ? `${fails} failed` : "all passed"); process.exit(fails ? 1 : 0);
