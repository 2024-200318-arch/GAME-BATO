# GAME BA'TO background music

The project owner cleared the three supplied ElevenLabs Music v2 recordings and their gameplay conversions for public distribution in GAME-BATO. The original 48 kHz stereo MP3s are under `originals/`. Pygame streams the Ogg Vorbis files from this directory. The earlier `senate_sneak.ogg` remains available for a level that explicitly selects it.

| Gameplay file | Original title | Music state | Default gain | Loop length |
| --- | --- | --- | ---: | ---: |
| `bgm_main_menu.ogg` | GAME BA'TO Main Theme | Landing, select, and other pre-game screens | 35% | 59.78 s |
| `bgm_stealth_gameplay.ogg` | Sneaky Business | Exploration, walking, sprinting, suspicion, and investigation | 10% | 59.78 s |
| `bgm_chase.ogg` | Takbo! | At least one captor actively chasing | 15% | 29.43 s |

The original tracks run 60, 60, and 30 seconds. The bundled executable from `imageio_ffmpeg.get_ffmpeg_exe()` encoded the playable Oggs and blended the last 220 ms with the first 220 ms to form each loop. The chase conversion also trims 350 ms of leading silence. Full decoding and wrap sample checks verified the prepared loops. Gameplay uses Pygame directly.

## Music transitions

- Compatible menu screens keep one music stream. A track change fades the old track out over up to 220 ms and fades the new one in over 220 ms. Movement and the mission clock begin as soon as the level initializes.
- The level-start cue plays once per attempt at 75% and ducks the music to 35% of the current profile. Walking reduces stealth music to 7%, sprinting to 5%, and sprinting during a chase to 9% at the default settings. Captor alerts can duck the current gameplay music further. During simultaneous ducking, the strongest reduction takes precedence. Gain returns gradually when a reason ends.
- Pause and inventory keep the current gameplay track around 5%. Resuming restores the appropriate profile. Suspicion alone keeps the stealth track. Multiple chasing captors share one chase track, and brief reversals during a fade can restore the original stream without reloading it.
- Mission results fade the music out before the result melody. The capture or exit effect can play immediately. Returning to the pre-game menus restores the main theme.

The music preference retains its saved value. The old 25% default acts as the reference for these profiles. For example, a saved music preference of 12.5% halves each default track gain. Master volume and mute still apply to the whole mix, and SFX volume remains independent.

## Footstep priority

Walking uses 85% cue gain and sprinting uses 100%. The earlier footstep processing is retained. Original recordings averaged −39.0 and −43.7 dBFS RMS respectively, and the processed WAVs peak at −7.2 and −4.2 dBFS. At default settings, median 25 ms footstep impacts were 17–24 dB above the corresponding 95th-percentile 25 ms music level during movement. The mixer reserves peak headroom for music and the active footstep, then adjusts other effects when their peaks could exceed the remaining headroom. Footstep cadence and captor hearing are independent.

New levels use the same defaults through `App.start_level()`. To use different music, set `music_track` and optionally `chase_music_track` to filenames in this directory. A level with multiple captors passes the current states together to `AudioManager.update_pursuit()` after updating them. A missing or unreadable track leaves that state silent.

Run `python PROTOTYPE/verify.py` from the repository root for the mixer, lifecycle, and hearing checks. Launch `python PROTOTYPE/main.py` for the game.
