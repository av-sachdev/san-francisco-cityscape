# Wanted City SF: notes for Claude sessions

Last updated 24 December 2026. Line numbers are from that day's `index.html` (1,406,537 bytes); search by name if they have moved.

## State of the folder

- Everything below was committed and pushed on 24 December 2026. Later work may be uncommitted: run `git status` before you reset, check out or stash.
- Other sessions use this same folder. Check the modified time of `index.html` before overwriting it, and make small edits to the current file. An older copy of the whole file would undo the work below.
- The game is one file, `index.html` (Three.js r160 from a CDN), plus `data/`. Opened by double-click it reads `data/bundle.js`; from a web server it reads the separate files in `data/`.
- 1 game unit = 10 m. `?touch=1` forces phone mode, `?touch=0` computer mode.

## What changed, 23-24 December 2026

### Landmarks and house (done before the speed work)
- The player's house now stands beside the start point (`HOUSEAT`, line 939). The start point itself did not move.
- The known landmarks were reworked to be closer to real life. The request named Salesforce Park, Tower and transit center, the gondola, the Transamerica Pyramid and the Coit Tower staircase.

### Faster start
Time until you can play on the owner's laptop: over 80 s before; about 11-16 s now; about 20-25 s the first time a browser opens it (empty graphics cache). Timings vary a lot with battery, sleep and free memory.

- **Saved answers, `data/fast.bin` (new).** Holds the results of `flatBridges`, `gradeStreets`, `fitStreets`, `lowerGround`, `fitMedians` and `closeStreets`. `readFast` loads it, `bakeFast` writes it. The game still has the full code for all of these and uses it when the file is missing or out of date.
- **Loops moved into functions.** Heavy loops at the top level of the module ran in the browser's slow interpreter. They are now wrapped as `;(()=>{ ... })();`. Keep new heavy loops inside functions.
- **Less work per step.** `sampleWay` reuses shared work space (`SWK`, `sortN`), building lookups test a bounding box first (`BBX`), and the big images unpack one at a time (`oneByOne`).
- **`tick()` (line 512)** no longer relies on timers alone, because browsers slow those down in background tabs.
- **City map picture** is painted in small slices after the start (`mapJob`, `paintMap`, `mapLater`). `drawBig` finishes it at once if the map is opened first.
- **Shaders** are compiled together before the first picture (just after line 9669). `updateCulling()` and `regenEnv()` must run before `renderer.compile`: the sky reflection is part of every shader, so without it they are all compiled twice.

### Lighter on other programs
- `frame()` (line 9613) skips pictures less than 10 ms apart, or 48 ms apart (about 20 a second) when the window is not focused.
- `govern()` does nothing while unfocused, so the lower rate does not reduce picture quality.

### Tools
- `tools/bake_fast.py` (new) makes `data/fast.bin`, then rebuilds `data/bundle.js`.
- `tools/build_bundle.py` now includes `fast.bin`.

## Rule to remember: refresh the saved answers

Run this after changing `height`, `bld` or `roads` data, `rail` or `ext` in `meta.json`, or the code of `sampleWay` or any of the six functions listed under "Saved answers":

    python tools/bake_fast.py

It opens the game once in a browser and waits up to 5 minutes. A fingerprint (`fastKey`) covers exactly those inputs. If they changed, the game ignores the file, starts more slowly and logs "data/fast.bin is missing or out of date" in the console.

The fingerprint does **not** cover helpers those functions call (such as `hAt`, `gridC`, `hwOf`, `swOf`, `bldAtXZ`, `posAt`), the landmark footprints (`LMBLOCK`), or other steps that run before them. If you change one of those, run the command anyway, or the game will silently use old answers.

After changing any other file in `data/`, run `python tools/build_bundle.py` so double-click opening gets it too. When the game is put online, `data/fast.bin` must go with it.

## What was checked

- Old and new versions gave identical ground heights, street shapes and widths, buildings, junctions, closed streets, signals and tree counts. The city map picture differs only by invisible rounding.
- In a hidden Edge window, opened from disk: getting in the car, driving, the city map, and phone mode starting up.

## Not checked

- Smoothness on a real, visible screen. The hidden window drew only about 9 pictures a second just after loading, which is not a reliable guide.
- Every landmark, interior and mission after the speed work.
- Memory use is still about 1 GB.

## Test file

`index.test.html` was a temporary test copy. It is deleted and the game never needed it. If it shows up again, a session is probably testing.
