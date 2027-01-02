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

## Multiplayer: one shared city
The block "one shared city" (object `SH`, functions `sh*`) lets everyone in a game see the same people, cars, gangs, police, trains, clock and weather. Streets near a player are run by the player who joined first there (`shZone`); others show copies (`p.net` / `c.net`).
- Random looks or positions that all players must agree on need `seeded(seed, f)`; anything timed needs `simT+SIMO`.
- New code that hits, kills or moves a person or car must handle copies: see `shTake`, `shHit`, `shTakeCar`.
- Messages have size limits (`MP.net.cap`; on claude.ai the whole record must stay under 4096 bytes). If the format changes, raise the `sfx-city-v3` topic names and the version `st.u`.

## Bay Bridge onramps and trains
- `RAMPX` lists short road pieces that count as bridge at the Bay Bridge onramps. Changing it means running `bake_fast.py`. `smoothDecks()` evens out the slopes after loading and is not saved, so changes there need no bake.
- Muni trains and streetcars can be driven: `v.drv` = this player drives, `v.by` = another player drives, `v.nd` = seconds until a relief operator takes over. Driven trains are shared in the world message as `H.t`; `shRailsIn` skips them.
- Anything that takes the player off a train must call `cabLeave()` first if `PL.cab.drv` is set.
- Registers: `tillCash`, `tillLock`, `tillSet`, `tillAdd`. Part of the cash is always locked away.

## Tracks and tunnels

- `trackWalks()` (after `smoothDecks()`) narrows or removes pavement strips that a track runs along in. Not baked, safe to run again.
- `chains` / `chainY` give every rail line its points and heights: flag 1 tunnel, 2 bridge. Tunnels dip under the street, bridges ride on the road deck with a ramp up to it. The drawn tracks work their own bridge heights out the same way, so change both together.
- `TRKC` / `nearTrack(x,z)`: cells along every track where no tree, lamp, bush or grass may stand.
- Muni and Caltrain tunnels: the block after `tunPortal()`. `TUNS.in` and `TUNS.bart` are only shown when the camera is underground. Portals are left out where they would stand in a traffic lane.
- BART (`MET`): the two tracks are eased 0.72 apart; the height profile has fixed station heights and a slope limit `M`. The Transbay Tube stays under the lowest bay floor nearby.
- None of this needs `bake_fast.py`.

## People coming and going

- Never switch a person off in plain sight. Check `unseen(x,z,y)` first; otherwise let them walk off (`state:'leave'`), go through a door, or board something. `joinWalk` puts somebody back on a pavement.

## Ballpark (`BP`, functions `bp*`, landmark `oracle`)

- One cycle is `BPER` seconds: gates open at `BPGATE`, then about five innings, then the crowd leaves, then it stands empty. The time comes from the shared city clock, so all players see the same game.
- Team, league and player names are invented. Keep it that way.
- The crowd in the seats is instanced; the `NBALL` extra people (role `ball`) are players and walking fans.

## SFO (`SFO`, `sfoBuild`, `sfoGarage`, `jb*`)

- Local frame: `sfL` (world to local) and `sfW` (back). The hall is one level up (height `H`), the gates are at `SFF2`, level with the jet bridges. A real road runs under the hall.
- Each jet bridge ends at a parked jet's door (`j.jet`). Boarding from the gate or bridge pushes the jet back before it can taxi.
- `sfGar` keeps grass out from under the terminal and garages.

## Planes, cars and cameras

- `flyTick` moves the flown plane, `airWall` / `airCollide` handle what it hits. `planeLights` draws nav lights as soft round points, never squares.
- `SMASHK` lists the street objects a car knocks over with little damage. Cyclists and bicycles go through `bikeHit`.
- An open door cuts a hole in the body (`doorCut`, `DOPEN`). While a car is in `DOPEN`, its first-person hands and arms must stay hidden.
- `camSegs` / `camWall` stop the chase camera at landmark walls; covered parts of a landmark use first person (`L.inF`).
- Gang turf radius is `G.r`.
- None of this needs `bake_fast.py`.

## Street lamp light and cars on slopes

- The glow on the road is painted by the road shaders. What stands under a lamp is lit by `lampOn` (GLSL), which reads `LAMPF`, a map of the lamp heads round the camera (`t.lampP` per tile, refilled by `lampField`). Give a new material the light with `lampMat(m)`; `detSh` already has it.
- Vehicles stand on their wheels: `restOn` takes the height under each wheel (`wbase(type)`) and returns height, pitch and bank. Use `roadH` on a street and `wheelY` anywhere (kerbs, decks, ramps). Do not use `hAt` for cars: the drawn road is not the raw ground.
- Your car has `pitch` and `bank`; any car you do not drive is settled by `carRest` inside `poseCar`. People in cars lean with `leanIn`.
- None of this needs `bake_fast.py`.
