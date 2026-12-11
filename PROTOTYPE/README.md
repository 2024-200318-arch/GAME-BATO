# GAME BA'TO Prototype Reference

For setup and contributor onboarding, see the [repository README](../README.md). The [development plan](../GAME_BATO_DEVELOPMENT_PLAN.md) defines the current scope and roadmap.

A 2D desktop stealth prototype. Escape the Senate Hall while a captor patrols the hallway. Recover all four scattered document pages for the Documents qualification.

## Install and launch

Use Python 3. The prototype was verified with Python 3.13.17 and Pygame 2.6.1. Run the commands from `PROTOTYPE`.

macOS

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

With Pygame already installed, run `python main.py`. Assets resolve from the script directory, so launching with the script's full path also works.

## Play

| Control | Action |
| --- | --- |
| Click, Enter, Space | Activate a menu choice |
| Arrow keys | Move menu focus |
| S | Skip the storyline |
| WASD or arrows | Move in eight directions |
| Either Shift while moving | Sprint for up to 4 seconds |
| E near the exit | Start the escape animation with any document count |
| Esc | Go back, pause or resume, or quit from the title screen |

Touch each floating TOP SECRET folder to pick up a page, in any order. The exit is marked at the north end of the hallway. Six automatic doors connect the side rooms to the hall. Approach from either side to open them. The upper double doorway is the exit. If the guard catches you, Retry starts a fresh attempt directly in the hall. Selecting Senate Hall from the level map always opens the story, including on replay.

Press **M** to mute audio. Click the gold play icon to pause or resume, and the bag icon to view recovered documents. The TOP SECRET folder fills with color from the bottom on every pickup. A fully colored folder means you have all four pages.

The WASD display follows the letter keys. The shoe drains counter-clockwise while you sprint and refills clockwise during cooldown. Each second spent sprinting takes one second to recharge. Releasing Shift or stopping movement ends a sprint. Walking is available during cooldown. Pausing or opening the bag freezes the timers, and retry restores full sprint.

The captor's green cone shows where he can see. The captor's feet follow the dotted loop, and the current or upcoming leg turns red. The dots turn white during suspicion, pursuit, and the return to the loop. Yellow and `?` mean he has spotted you. Break line of sight before the 0.8-second suspicion timer ends to avoid a chase. A red cone and `!` indicate pursuit. Yellow also marks a sound investigation. The captor starts returning to the nearest reachable patrol dot after three seconds without sight of you. Walls and solid furniture block the cone.

Sprinting emits a world-space footstep about every 0.20 seconds while the player moves. Walking is quiet to captor AI. Footsteps can be heard up to 150 world pixels away from any direction. Closed doors reduce that range to 35% and walls to 20%. Separate obstacles compound the reduction. Furniture can block sight while letting sound through.

A captor pauses for 0.15 seconds after hearing the first step, then investigates the last heard position for up to 3 seconds at 100 world pixels per second. A new audible step updates the target. The cone stays yellow until visual confirmation starts a chase. The captor then returns to a reachable patrol dot when the investigation expires. In `level_data.py`, `SHOW_NOISE_WAVES` controls the fading floor rings. F3 shows hearing range, current noise, the last sound gain, and the investigation timer. Sprint hearing works with muted audio or without a mixer device.

Both kinds of successful escape clear Senate Hall and unlock Parking Lot. The results screen shows **PERFECT** for a 3/3 escape, **SUCCESS** for a 1/3 or 2/3 escape, and **FAILED** after capture. Only escape results enable Next. Press Enter or Space to skip the results reveal. Menu returns to level select and Retry starts a fresh attempt.

The screen displays Guard, Time, and Documents independently, with the actual time and page count. Escaping earns the Guard point even after detection. The Time point requires under 30 seconds of active gameplay, and the Documents point requires all four pages. Pause, Bag, story, capture animation, and escape animation time are excluded.

The local `data/progress.json` save tracks completion, PERFECT, fastest successful escape, best score, and most pages collected in a finished attempt. Legacy completion saves retain their PERFECT rating. Their best time stays unknown until a new escape. A missing, unreadable, or malformed save starts with Senate Hall playable.

## Project layout

| Path | Purpose |
| --- | --- |
| `main.py`, `progress.py` | Desktop entry point, scene manager, window scaling, and progress |
| `assets.py` | Root-relative loading, sprite rectangles, direction mapping, and animation timing |
| `menus.py` | Title, selection, story, pause, and bag scenes |
| `gameplay.py` | Player and guard, collision, collectibles, camera, and exit |
| `hud.py` | Gameplay icons and animated document folder from `UI/FILL ANIMATION.png` |
| `controls_hud.py` | Animated WASD and Shift keycaps and radial shoe indicator |
| `sprint.py` | Sprint capacity and cooldown state shared by movement and the HUD |
| `hearing.py`, `audio.py` | Captor hearing, shared WAV playback, audio preferences, and music mixing |
| `level_result.py`, `results.py`, `results_art.py` | Frozen clear results, animated result scene, and cached artwork |
| `level_data.py` | Room bounds, floor checkpoints, door openings, wall and furniture footprints, foreground outlines, and fixed gameplay positions |
| `navigation.py` | Shared feet-level movement, footprint flood fill, and captor routing |
| `hall_art.py` | Foreground masks extracted from the revised map at runtime |
| `vision.py` | Captor detection, obstacle shadows, and cached cone artwork |
| `verify.py` | Automated playthrough and regression checks using the SDL dummy display by default |
| `MAIN CHARACTER/`, `CAPTORS/`, `ENVIRONMENT/` | Original artwork from the ZIP and the three supplied `CAPTORS/VISION/` PNGs |

The keycaps are drawn in Pygame. The shoe is extracted from `BUTTON MOCKUP.png` as the transparent `UI/sprint-shoe.png` and uses `SPRINT ANIMATION.png` as the radial timer reference.

The results screen uses the supplied Guard, Clock, and Folder PNGs in `UI/RESULTS/`, the existing victory sprites, and the logo and column artwork from `SUCCESS SCREEN.png`. The panel, buttons, rays, and check stamps are drawn in Pygame.

FAILED uses the caught character, logo, and columns from the existing artwork in `UI/RESULTS/INCOMPLETE/`. PERFECT and SUCCESS use the victory character and gold results panel. Missed qualifications use the supplied monochrome icons.

## Senate Hall layout

Six rooms connect to the main hall. The west side contains West Storage, Records Archive, and Executive Office. The east side contains Administrative Office, Conference, and Equipment Storage. The north double doorway is the exit.

In `level_data.py`, author room bounds, doorway bounds, wall and furniture rectangles, and foreground outlines against the revised 1535 × 1024 artwork. Rectangles use left, top, right, and bottom edges. Floor checkpoints identify open interior areas that the verification suite must reach. The conversion to 1279 × 853 world pixels happens in the level configuration and renderer, independently of the window size. The player spawn, pickups, and exit are expressed directly in world pixels.

The patrol segments use marked points measured on the artwork and native-pixel connectors at the north and south ends. The game converts those points to world pixels and uses them for both movement and rendering. The map loader restores the floor under the original painted marks in memory so the game can recolor each dot.

Press **F3** in gameplay to toggle the development overlay. Walls are red, furniture is orange, entrances are green, the player is blue, and the captor and the full patrol loop are purple. Green grid dots show the connected walking area, red dots show blocked positions, and yellow dots identify clear points beyond the connected area. The display includes room boundaries and the current player and mouse world coordinates. Each attempt starts with the overlay off.

Door trigger areas appear in yellow, blocked door thresholds in pink, and uncollected documents as gold circles. The navigation grid shows routes with automatic doors available. Both actors open them from either side. A door stays open near either actor and closes one second after the area clears. It opens and closes in 0.25 seconds. The blocker remains until the leaf is nearly open and controls both movement and sight.

The lower and middle passages turn through the floor-level opening beside the portrait walls. The closed state uses the narrow `Door_West_Closed.png` and `Door_East_Closed.png` wood inserts, sized to each wall jamb. `Door_West.png` and `Door_East.png` supply eight poses of the moving leaf, anchored at the lower hinge and swung into the room. See the [Windows captures of all six door cycles](../docs/level1-recessed-doors.png).

## Sprite layouts

The four-direction source order is down, left, right, up. The first and second columns of the table use the ZIP filenames. Diagonal movement uses the appropriate side-facing artwork. Frame rectangles are explicit and trimmed in memory. Actors render from a common mid-bottom anchor.

| Source | Dimensions | Layout and use |
| --- | --- | --- |
| `MAIN CHARACTER/1.png` | 2172 × 724 | Four horizontal idle views, one pose each |
| `MAIN CHARACTER/2.png`, `3.png` | 1536 × 1024 each | Four rows of six walking frames, with labels excluded. These two files have identical bytes |
| `MAIN CHARACTER/4.png` | 1774 × 887 | Four rows of seven running frames |
| `MAIN CHARACTER/5.png` | 2172 × 724 | Six horizontal defeat poses. The second provides the story portrait crop |
| `MAIN CHARACTER/6.png` | 2172 × 724 | Six horizontal victory poses |
| `CAPTORS/1.png` | 1448 × 1086 | Four horizontal idle views on opaque paper. The background and labels are removed in memory |
| `CAPTORS/2.png` | 1448 × 1086 | Four rows of six patrol frames |
| `CAPTORS/3.png` | 1448 × 1086 | Four rows of eight chase frames |
| `CAPTORS/4.png` | 1916 × 821 | Eight unevenly spaced poses in one strip. The second is used for alert and the third for the catch pose |

## Asset gaps and temporary visuals

Gameplay loads `ENVIRONMENT/SENATE HALLWAY/Senate_Hallway_Playable.png`, the working background derived from the approved `Senate_Hallway_Revised.png`. The approved image is byte-for-byte as supplied. `Senate_Hallway_Previous.png` backs up the preceding revision. The runtime background clears the painted leaves, shortens the shelf by the archive entrance, and gives the equipment rack more clearance. Traced masks provide occlusion at selected walls and furniture.

These requested standalone files are absent from the ZIP:

| Requested path | Prototype treatment |
| --- | --- |
| `LANDING PAGE/START OF THE GAME.png` | Temporary title screen built with the supplied hallway and protagonist |
| `LANDING PAGE/LEVEL.png` | Temporary interactive map with all five markers |
| `LANDING PAGE/FIRST LEVEL STORYLINE.png` | Temporary four-panel story made from supplied art |
| `ENVIRONMENT/LEVEL 1/PLACE/SENATE HALLWAY.png` | Revised `ENVIRONMENT/SENATE HALLWAY/Senate_Hallway_Playable.png`, derived from the approved image |
| `ENVIRONMENT/LEVEL 1/OBJECTS/1. Wall sprite.png` | Painted into the supplied map |
| `ENVIRONMENT/LEVEL 1/OBJECTS/2. Door.png` | Painted north doors with an EXIT marker |
| `ENVIRONMENT/LEVEL 1/OBJECTS/3. Desk.png` | Painted into the supplied map |
| `ENVIRONMENT/LEVEL 1/OBJECTS/4. Chair.png` | Painted into the supplied map |
| `ENVIRONMENT/LEVEL 1/OBJECTS/5. Cabinet.png` | Painted into the supplied map |
| `ENVIRONMENT/LEVEL 1/OBJECTS/6. Boxes and plant.png` | Painted into the supplied map |
| `ENVIRONMENT/LEVEL 1/OBJECTS/7. Collectible document.png` | Supplied TOP SECRET folder art in `ENVIRONMENT/LEVEL 1/OBJECTS/top_secret_document.png` |
| `MAIN CHARACTER/6. Main character face.png` | Frightened portrait cropped from `MAIN CHARACTER/5.png` |
| Separate named character and guard sheets | Numbered sheets listed above |

The artwork-based menu controls use configurable proportional regions. Those regions need visual calibration once the original painted title button and level markers are available. The shared mission start plays `level_start.wav` on a fresh run, restart, or retry. Senate Hall's music lowers during the cue and fades back up afterward. See the [19-cue manifest and sound asset setup](AUDIO/SFX/SOURCE.md).

## Verify

```sh
python verify.py
```

The check exercises mouse and keyboard scene transitions, window resizing, eight-directional movement, and wall and furniture collision. It verifies automatic movement and sight blockers on all six doors, flood-fills multiple checkpoints per room, and exercises entry and return to the exit using live door timing. It also checks exact patrol alignment and corner stops, dot colors during camera movement, pursuit through a doorway, rejoining the patrol route, obstruction of detection and the visible cone, foreground depth for both actors, F3, a full four-page escape under live patrol, restart, and progress persistence. It uses a temporary save.
