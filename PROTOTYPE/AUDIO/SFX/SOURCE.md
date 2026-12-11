# GAME BA'TO sound effects

The project owner cleared the 18 previously generated ElevenLabs recordings, the separately supplied official level-start recording, and the existing Senate Hall music loop for public distribution in GAME-BATO. The start cue was supplied as `level_start.mp3`, the official recording called `dogs.mp3` in the integration brief. The conversion matched the PCM data of the earlier `level_start.wav`.

| WAV filename | Category | Source | Event | Volume |
| --- | --- | --- | --- | ---: |
| `footstep_stealth.wav` | Player | ElevenLabs | Actual walking displacement | 100% |
| `footstep_sprint.wav` | Player | ElevenLabs | Actual sprint displacement | 100% |
| `sprint_exhausted.wav` | Player | ElevenLabs | Sprint stamina reaches zero | 30% |
| `player_caught.wav` | Player | ElevenLabs | Captor contact ends the attempt | 80% |
| `captor_suspicious.wav` | Captor | ElevenLabs | Enters suspicion or hearing investigation | 55% |
| `captor_alert.wav` | Captor | ElevenLabs | Default alert and fallback for missing custom recordings | 85% |
| `captor_red_alert.wav` | Archivist | Supplied excerpt from `malupiton.mp4` | The Records Archive Archivist enters chase or makes contact before confirmed detection | 100% |
| `dog_red_alert.wav` | Guard dog | Supplied recording cleared by the project owner for public distribution | A guard dog enters chase | 100% |
| `paldo_red_alert.wav` | Suited captor | Supplied Paldo Sarap recording cleared by the project owner for public distribution | A suited captor enters chase | 100% |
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

Install the archive's `SFX/` folder under `PROTOTYPE/AUDIO/`. The 18 playable ElevenLabs effects live under `SFX/official/` and `level_start.wav` lives directly under `SFX/`. The earlier procedural bundle is distinct from the official effects and its files may be kept separately. See the [music manifest](../BGM/SOURCE.md) for the active tracks and their sources.

Convert authorized MP3 sources with `python -m pip install imageio-ffmpeg`, then resolve the program with `imageio_ffmpeg.get_ffmpeg_exe()`. Pass it `-nostdin -v error -xerror -i <input.mp3> -map 0:a:0 -c:a pcm_s16le -ar 44100 <output.wav>`. The WAVs preserve the original stereo layout and full recordings. Check their frame counts, encoding, and Pygame mixer loading. FFmpeg is only used to prepare the assets.

## Integration

`PROTOTYPE/audio.py` caches eight walking and thirteen sprint impacts sliced from the official recordings at launch. Each slice starts just before contact and ends after the impact decays. A dedicated mixer channel schedules a step immediately on movement, then every 0.55 seconds of walking or 0.23 seconds of sprinting. Stops and mode changes reset scheduling while the current sample finishes. Pause, restart and mute stop the channel immediately. Captor hearing independently uses the existing 0.20-second sprint noise cadence and the same wall and door attenuation. Environmental playback drops with distance from the player.

The original footstep WAVs are backed up in `SFX/originals/`. The gameplay copies in `SFX/official/` use 12 dB of linear gain for walking and 17 dB for sprinting, applied with the bundled FFmpeg `volume` filter. Their peaks are −7.2 and −4.2 dBFS respectively. Runtime slices use short edge fades and bounded peak normalization to keep walking softer than sprinting. The mixed output reserves headroom under −1 dBFS. Default music gains are 35% in the menu, 5% in gameplay and 8% in a chase, with additional ducking during movement.

`App.start_level()` is the common entry point for new attempts. Call it with the level factory. The mission cue ducks the music during playback, and pause and inventory stop movement effects. A new attempt clears any queued outcome audio. Capture, exit, result, and unlock cues use one sequence channel. Result and unlock audio wait for background music to fade out.

Confirmed detection starts the captor's alert and the chase music transition in the same update. The Archivist, guard dogs, and suited captors each have a dedicated alert channel. Alerts can play together and finish through capture. Multiple captors using the same cue share its channel. The mixer ducks music under any alert and keeps the footstep channel playing. The FAILED melody waits for an active Paldo Sarap clip while the result screen appears on schedule.

Register a shared cue in `CUE_VOLUMES`, install its WAV under `SFX/official/`, and invoke the manager when the corresponding event occurs. Future missions can reuse `Hall`'s camera and drawing hooks or publish the same events with their own scene. Pass actual movement time to `update_footsteps`, use `captor_transition` on each guard update, and supply the level's required document mapping. Door movement returns its cue only when the motion changes. Extend the existing progression model when more levels become playable.

Master, SFX, and music gains are independent. `AudioManager.set_volumes()` and **M** persist preferences in the local `data/audio.json` sidecar. The current menus expose mute via **M**. Missing WAVs, optional music, or an unavailable mixer leave gameplay running.

Run `python PROTOTYPE/verify.py` for automatic coverage and `python PROTOTYPE/main.py` for interactive play. Senate Hall and Parking Lot share the same audio hooks. The suite exercises future-level audio through a second scene factory and a different document count.

Run `python PROTOTYPE/audio.py` to audition each footstep at full gain with music and other effects silent. Set `GAME_BATO_FOOTSTEP_DEBUG=1` before launching the game to log step triggers, displacement, sprint state, mixer channel, effective gains and source file. The log is disabled by default.
