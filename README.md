# GAME BA'TO

GAME BA'TO is a single-player 2D cartoon stealth and escape game built with Python and Pygame for collaborative academic development. It blends top-down adventure, puzzle-solving, comedy, and fictional political satire. The project is a work in progress.

Trapped in the Senate Hall at night, the protagonist can recover four TOP SECRET pages while a captor searches the corridors. Watch the vision cone, use furniture for cover, and save your sprint for a clear route. Captors can hear a nearby sprint even when facing away.

![Senate Hall gameplay](docs/gameplay.png)

## Install and run

Install Git and Python 3.13. Development uses Python 3.13.17 and the repository pins Pygame 2.6.1. The game needs a desktop display for interactive play. The automated checks can run without one.

Clone the [public GAME-BATO repository](https://github.com/2024-200318-arch/GAME-BATO). If you already have the project files, open their root directory and start with the virtual-environment step.

### Windows PowerShell

```powershell
git clone https://github.com/2024-200318-arch/GAME-BATO.git
cd GAME-BATO

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r PROTOTYPE/requirements.txt
.\.venv\Scripts\python.exe PROTOTYPE/main.py
```

### macOS

```sh
git clone https://github.com/2024-200318-arch/GAME-BATO.git
cd GAME-BATO

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r PROTOTYPE/requirements.txt
python PROTOTYPE/main.py
```

You can run the game from another working directory by passing the path to `PROTOTYPE/main.py`. Asset paths are relative to the game source.

## Play Senate Hall

| Action | Control |
| --- | --- |
| Navigate or move | WASD or arrow keys in gameplay. Arrow keys in menus |
| Move diagonally | Hold two perpendicular directions |
| Sprint | Hold either Shift while moving |
| Use the exit | E near the exit |
| Pause, resume, or go back | Escape |
| Confirm a menu choice | Enter, Space, or click |
| Skip the story | S |
| Review documents | Click the bag icon |
| Skip result reveals | Enter or Space |

Collect folders in any order. The TOP SECRET indicator fills as pages are collected. Press E once near the exit to start the escape animation at any document count. Sprint lasts up to four seconds, and cooldown matches the amount used. Green, yellow, and red vision cones indicate patrol, suspicion, and pursuit.

Six side rooms connect to the main hall through automatic wooden doors. Approach from either side and the door opens. The north double doors are the exit. The captor walks along the dotted loop. Its active leg turns red while the other dots stay white. The captor can follow you through the entrances during a chase.

The results screen scores Guard, Time, and Documents independently. Escaping earns the Guard point even after a chase. Finishing under 30 seconds of active gameplay earns the Time point, and collecting all four pages earns the Documents point. Pause and Bag freeze the active timer.

| Result | When it appears | Progression |
| --- | --- | --- |
| **PERFECT** | Escape with all three points | Next is available |
| **SUCCESS** | Escape with one or two points | Next is available |
| **FAILED** | The captor catches you | Menu and Retry are available |

Next opens Parking Lot after either kind of Senate Hall escape. Retry starts a fresh attempt in the current level.

| Level | Status |
| --- | --- |
| Senate Hall | Playable and replayable |
| Parking Lot | Playable after a Senate Hall escape |
| Records Archive | Stage 1 playable after a Parking Lot escape |
| Committee Wing | Planned |
| Service Exit | Planned |

Your local save in `PROTOTYPE/data/progress.json` tracks level completion, PERFECT, fastest successful escape, best score, and most pages collected in a finished attempt. Later runs preserve your previous records. Older saves keep their completion and PERFECT status. Their fastest time is recorded on the next successful escape.

## Project layout

| Path | Purpose |
| --- | --- |
| `PROTOTYPE/main.py`, `progress.py` | Entry point, window, scene transitions, and save handling |
| `PROTOTYPE/gameplay.py`, `level_data.py`, `navigation.py`, `hall_art.py` | Level simulation, room layout, collision and routing, and world rendering |
| `PROTOTYPE/vision.py`, `sprint.py` | Captor vision, sprint, and cooldown |
| `PROTOTYPE/assets.py` | Asset loading, sprite slicing, and animation timing |
| `PROTOTYPE/hud.py`, `controls_hud.py`, `menus.py`, `results*.py` | Interface, overlays, and result displays |
| `PROTOTYPE/MAIN CHARACTER/`, `CAPTORS/`, `ENVIRONMENT/`, `UI/` | Runtime PNG artwork |
| `PROTOTYPE/requirements.txt`, `verify.py` | Pinned dependency and automated checks |
| `.github/workflows/verify.yml` | Headless Windows and macOS verification |
| `docs/archive/` | Superseded development notes |

See the [prototype reference](PROTOTYPE/README.md) for sprite sheets and asset mappings.

## Test and contribute

With the dependency installed, run `python PROTOTYPE/verify.py` from the repository root. It uses a temporary save and SDL's dummy display by default. Test display or input changes in a desktop window too.

Press **M** to mute audio. Press **F3** in gameplay to inspect collision, navigation, hearing range, and the captor's investigation. See the [layout and debug controls](PROTOTYPE/README.md#senate-hall-layout).

See the [audio manifest and setup](PROTOTYPE/AUDIO/SFX/SOURCE.md) for the shared mission, movement, interface, and result sounds.

The [music manifest](PROTOTYPE/AUDIO/BGM/SOURCE.md) lists the menu, stealth, and chase themes and their mix settings.

Start from current `main`, work on a feature branch, and open a pull request for a teammate to review. See the [contribution guide](CONTRIBUTING.md), [development plan](GAME_BATO_DEVELOPMENT_PLAN.md), and [assistant instructions](AGENTS.md).

## Limitations and troubleshooting

- The title, level map, and comic use temporary layouts. Background warnings for the optional title, map, comic, and standalone door PNGs are expected.
- Senate Hall, Parking Lot, and Stage 1 of Records Archive are playable. The remaining level markers are placeholders.
- The mission-start cue and movement sounds lower gameplay music while active. Missing audio files leave the corresponding cues silent. Character animations use four sprite directions, including side poses for diagonal movement.
- If Pygame cannot be imported, install from the pinned requirements using the same Python interpreter you use to launch the game. On Windows, invoking `.\.venv\Scripts\python.exe` directly also avoids PowerShell activation restrictions.
- If menus work in tests but no window appears when playing, unset `SDL_VIDEODRIVER=dummy` for the interactive launch.

## Artwork and use

The runtime uses the team's supplied character, environment, vision, and UI artwork, including derived sprites and a transparent collectible. The project owner cleared the current runtime PNGs for this public repository. Keep source images intact and confirm the origin and public redistribution rights of new contributions. Permission to reuse or redistribute the game or its artwork beyond this repository requires authorization from the rights holders.
