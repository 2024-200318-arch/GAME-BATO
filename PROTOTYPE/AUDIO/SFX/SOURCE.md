# GAME BA'TO sound effects

The project owner cleared the 18 previously generated ElevenLabs recordings, the separately supplied official level-start recording, and the existing Senate Hall music loop for public distribution in GAME-BATO. The start cue was supplied as `level_start.mp3`, the official recording called `dogs.mp3` in the integration brief. The conversion matched the PCM data of the earlier `level_start.wav`.

| WAV filename | Category | Source | Event | Volume |
| --- | --- | --- | --- | ---: |
| `footstep_stealth.wav` | Player | ElevenLabs | Actual walking displacement | 65% |
| `footstep_sprint.wav` | Player | ElevenLabs | Actual sprint displacement | 100% |
| `sprint_exhausted.wav` | Player | ElevenLabs | Sprint stamina reaches zero | 30% |
| `player_caught.wav` | Player | ElevenLabs | Captor contact ends the attempt | 80% |
| `captor_suspicious.wav` | Captor | ElevenLabs | Enters suspicion or hearing investigation | 55% |
| `captor_alert.wav` | Captor | ElevenLabs | Enters chase after visual confirmation | 85% |
| `captor_lost_player.wav` | Captor | ElevenLabs | Leaves chase after losing the player | 45% |
| `door_open.wav` | Environment | ElevenLabs | Automatic side door starts opening for either actor | 35% |
| `door_close.wav` | Environment | ElevenLabs | Automatic side door starts closing | 35% |
| `exit_open.wav` | Environment | ElevenLabs | Successful interaction with the main exit | 50% |
| `document_pickup.wav` | Collectible | ElevenLabs | Collects a new required document before the last | 50% |
| `all_documents_collected.wav` | Collectible | ElevenLabs | Collects the last required document | 70% |
| `ui_hover.wav` | Interface | ElevenLabs | Cursor enters an enabled control | 15% |
| `ui_click.wav` | Interface | ElevenLabs | Activates an enabled control | 30% |
| `level_unlocked.wav` | Progression | ElevenLabs | First unlock of the next level | 65% |
| `result_perfect.wav` | Results | ElevenLabs | PERFECT result | 85% |
| `result_success.wav` | Results | ElevenLabs | SUCCESS result | 75% |
| `result_failed.wav` | Results | ElevenLabs | FAILED result | 70% |
| `level_start.wav` | Level | Supplied official recording | Fresh start, restart, retry, or start of the next playable level | 75% |

## Installation and conversion

Install the archive's `SFX/` folder under `PROTOTYPE/AUDIO/`. The 18 playable ElevenLabs effects live under `SFX/official/` and `level_start.wav` lives directly under `SFX/`. The earlier procedural bundle is distinct from the official effects and its files may be kept separately. The Senate Hall loop lives in `AUDIO/BGM/senate_sneak.ogg` and is from the GAME BA'TO Enhanced Audio pack.

Convert authorized MP3 sources with `python -m pip install imageio-ffmpeg`, then resolve the program with `imageio_ffmpeg.get_ffmpeg_exe()`. Pass it `-nostdin -v error -xerror -i <input.mp3> -map 0:a:0 -c:a pcm_s16le -ar 44100 <output.wav>`. The WAVs preserve the original stereo layout and full recordings. Check their frame counts, encoding, and Pygame mixer loading. FFmpeg is only used to prepare the assets.

## Integration

`PROTOTYPE/audio.py` caches WAVs at launch. It slices the walk and sprint recordings at measured quiet boundaries into in-memory samples. A single movement channel advances every 0.55 seconds of walking or 0.23 seconds of sprinting and stops when actual movement ends or changes mode. Captor hearing independently uses the existing 0.20-second sprint noise cadence and the same wall and door attenuation. Environmental playback drops with distance from the player.

The original footstep WAVs are backed up in `SFX/originals/`. The gameplay copies in `SFX/official/` use 12 dB of linear gain for walking and 17 dB for sprinting, applied with the bundled FFmpeg `volume` filter. Their peaks are −7.2 and −4.2 dBFS respectively. The conversion preserves timing and dynamics. The gameplay music default is 25%, and the mix continues to use each player's saved settings.

`App.start_level()` is the common entry point for new attempts. Call it with the level factory. A scene may provide a `music_track` relative to `AUDIO/BGM/`. The mission cue ducks the current music to 35% of its configured level and restores it over roughly 0.35 seconds. Pause and inventory stop gameplay effects. A new attempt also clears any queued outcome audio. Capture, exit, result, and unlock cues use one sequence channel.

Register a shared cue in `CUE_VOLUMES`, install its WAV under `SFX/official/`, and invoke the manager when the corresponding event occurs. Future missions can reuse `Hall`'s camera and drawing hooks or publish the same events with their own scene. Pass actual movement time to `update_footsteps`, use `captor_transition` on each guard update, and supply the level's required document mapping. Door movement returns its cue only when the motion changes. Extend the existing progression model when more levels become playable.

Master, SFX, and music gains are independent. `AudioManager.set_volumes()` and **M** persist preferences in the local `data/audio.json` sidecar. The current menus expose mute via **M**. Missing WAVs, optional music, or an unavailable mixer leave gameplay running.

Run `python PROTOTYPE/verify.py` for automatic coverage and `python PROTOTYPE/main.py` for interactive play. Levels 2–5 are still planned. Future-level audio is tested through a second scene factory and a different document count.
