# GAME BA'TO Development Plan

This is the primary development reference. GAME BA'TO is a fictional, single-player stealth adventure and escape puzzle with political satire and comedy. The game uses smooth 2D cartoon art, a top-down perspective, and normalized eight-directional movement. Robbery Bob is a gameplay inspiration. Build and verify the prototype in Python and Pygame on Windows and macOS.

The public GitHub project is `GAME-BATO`, with `main` as its primary branch. See [CONTRIBUTING.md](CONTRIBUTING.md) for the branch, review, and testing workflow. The earlier prototype plan is preserved in [docs/archive](docs/archive/Senate_Escape_Python_Development_Plan.md).

## Level flow

Start → Level Select → Senate Hall story → Gameplay → Use the exit → Escape animation → PERFECT or SUCCESS → Next, Retry, or Level Select. Players can collect up to four documents before using the exit. Captor contact freezes the run, plays the caught animation, and opens FAILED.

| Level | Scope |
| --- | --- |
| Senate Hall | Playable first-level prototype |
| Parking Lot | Next playable level. The blueprint is present and the level is marked Coming Soon after any successful escape |
| Records Archive | Reserved |
| Committee Wing | Reserved |
| Service Exit | Reserved |

## Verified prototype checklist

- [x] The normal entry point launches a resizable Pygame window with letterboxing and logical mouse coordinates. The title, level select, and story support mouse and keyboard.
- [x] The player can walk and sprint in eight directions. Diagonal movement is normalized and feet-level collision blocks walls and furniture.
- [x] Idle, walking, running, caught, and victory sprites are loaded and animated. Existing cardinal views supply the diagonal fallback poses.
- [x] The player-following camera keeps world objects, collectibles, and guard vision aligned.
- [x] The captor idles, patrols, grows suspicious, chases, catches, and returns to patrol. Green, yellow, and red cones use configurable angle, distance, and timers. Collision geometry obstructs sight.
- [x] Four unique TOP SECRET pickups use stable IDs and positions. Pickup feedback, the bottom-up HUD fill, and the Bag view reflect the current document set. The file is ready when all four pages are held.
- [x] One E press near the exit starts the escape animation with any document count from 0/4 to 4/4. Results evaluate Guard, Time, and Documents independently. An escape with all three points earns PERFECT. Other escapes earn SUCCESS. Capture earns FAILED.
- [x] Pause and Bag freeze gameplay. Retry resets player, guard, timer, sprint, and documents. Any escape clears Senate Hall and opens progression. The local save preserves PERFECT, the fastest successful escape, best score, and most pages collected.
- [x] The automated suite exercises movement, collision, vision, sprint, pickup and camera alignment, pause, resize, all three results, save behavior, and a complete route under active patrol.

## Partial and planned work

- [ ] Final landing, level-map, and storyline artwork is missing. Temporary layouts are functional.
- [ ] Manual review of animation alignment, camera feel, and UI readability across supported desktops remains.
- [ ] Verify graphical play on macOS, including a clean install and a full keyboard and mouse pass.
- [ ] Build and verify Parking Lot gameplay, then develop the three reserved levels.
- [ ] Add music and sound effects once cleared assets and audio requirements are available.

## Team backlog

Use one issue per deliverable, search existing issues first, and put acceptance checks in the issue body. Suggested labels include `feature`, `bug`, `assets`, `documentation`, `testing`, `priority-high`, `priority-medium`, and `priority-low`.

| Priority | Area | Proposed issue and acceptance checks |
| --- | --- | --- |
| High | Level design | **Build Parking Lot from the approved blueprint.** Add playable bounds, collision, a spawn, navigable guard and escape routes, and progression checks. |
| High | QA | **Verify a clean macOS installation.** Launch from a clean checkout, collect all four pages, confirm input and resizing, and record the tested OS and Python versions. |
| Medium | UI and assets | **Replace temporary title, level-map, and story layouts.** Integrate approved art and verify click hitboxes, keyboard navigation, and readability across supported sizes. |
| Medium | Player and captor | **Review directional animation alignment.** Verify cardinal and diagonal fallbacks, world-depth sorting, frame anchors, and pause and retry transitions. |
| Medium | Mission system | **Exercise edge cases for level objectives.** Verify duplicate pickups, failed replays, save fallback, and progression from the next level once it exists. Extend automated coverage for newly introduced behavior. |
| Low | Audio | **Design a first audio pass.** Source cleared sound effects and music, and make a build usable with or without an audio device. |
| Low | Project integration | **Plan Records Archive, Committee Wing, and Service Exit.** Define an approved map and objective for each before starting implementation. |

## Asset and release practice

Keep original artwork and exact case-sensitive filenames. Use root-relative asset paths, and scale and slice sprites through the loader. Refer to the [prototype reference](PROTOTYPE/README.md) for the current source layouts. The folder used in the level is `PROTOTYPE/ENVIRONMENT/LEVEL 1/OBJECTS/top_secret_document.png`.

Before a public push, review staged paths, commit metadata and history, asset provenance, and the local save exclusions. Maintain the expected Windows and macOS checks. Give direct GitHub write access only to authorized contributors.
