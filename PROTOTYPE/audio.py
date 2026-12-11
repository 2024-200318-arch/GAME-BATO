"""Shared Pygame sound effects, music, and audio preferences."""
from array import array
from collections import defaultdict, deque
from enum import Enum, auto
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import warnings

import pygame as pg

from assets import ROOT
from hearing import FootstepCadence

logger = logging.getLogger(__name__)

LEVEL_START = "level_start"
STANDARD_CAPTOR_ALERT = "captor_alert"
RED_ALERT = "captor_red_alert"
DOG_RED_ALERT = "dog_red_alert"
PALDO_RED_ALERT = "paldo_red_alert"
CUSTOM_ALERT_CHANNELS = {RED_ALERT: "red_alert", DOG_RED_ALERT: "dog_alert", PALDO_RED_ALERT: "paldo_alert"}
ALERT_CUES = (STANDARD_CAPTOR_ALERT, *CUSTOM_ALERT_CHANNELS)
ALERT_MUSIC_DUCK = .45
MUSIC_DUCK = .35
MUSIC_RESTORE_SECONDS = .35
MUSIC_FADE_SECONDS = .22
MUSIC_VOLUME_DEFAULT = .25
GAMEPLAY_MUSIC_GAIN = .05
CHASE_MUSIC_GAIN = .08
MENU_MUSIC_GAIN = .35
MIX_PEAK_CEILING = 10 ** (-1 / 20)
MENU_TRACK = "bgm_main_menu.ogg"
GAMEPLAY_TRACK = "bgm_stealth_gameplay.ogg"
CHASE_TRACK = "bgm_chase.ogg"
AUDIBLE_DISTANCE = 460
CUE_VOLUMES = {
    "footstep_stealth": 1.0,
    "footstep_sprint": 1.0,
    "sprint_exhausted": .30,
    "player_caught": .80,
    "captor_suspicious": .55,
    STANDARD_CAPTOR_ALERT: .85,
    RED_ALERT: 1.0,
    DOG_RED_ALERT: 1.0,
    PALDO_RED_ALERT: 1.0,
    "captor_lost_player": .45,
    "door_open": .35,
    "door_close": .35,
    "exit_open": .50,
    "document_pickup": .50,
    "all_documents_collected": .70,
    "ui_hover": .15,
    "ui_click": .30,
    "level_unlocked": .65,
    "result_perfect": .85,
    "result_success": .75,
    "result_failed": .70,
    LEVEL_START: .75,
}

# Start and end of each complete impact, including short fades outside its transient.
STEP_RANGES = {
    "footstep_stealth": (
        (.010, .145), (.292, .465), (.640, .842), (1.004, 1.246),
        (1.360, 1.599), (1.744, 1.986), (2.175, 2.417), (2.563, 2.797),
    ),
    "footstep_sprint": (
        (0, .115), (.229, .376), (.499, .637), (.736, .889), (.965, 1.119),
        (1.195, 1.353), (1.426, 1.569), (1.650, 1.800), (1.881, 2.013),
        (2.110, 2.254), (2.365, 2.519), (2.601, 2.752), (2.872, 2.988),
    ),
}
# Leave space under the combined mix ceiling for music and other effects.
STEP_PEAK_TARGET = {"footstep_stealth": 10 ** (-6 / 20), "footstep_sprint": 10 ** (-2.5 / 20)}
MAX_STEP_BOOST = 10 ** (12 / 20)


class MusicState(Enum):
    MENU = auto()
    GAMEPLAY = auto()
    CHASE = auto()
    PAUSED = auto()
    RESULTS = auto()


def approach(current, goal, delta):
    return current + max(-delta, min(delta, goal - current))


def split_steps(sound, ranges, peak_target):
    rate, sample_size, channels = pg.mixer.get_init()
    frame_size = channels * abs(sample_size) // 8
    pcm = sound.get_raw()
    fade_frames = max(1, round(rate * .003))
    clips = []
    for first, last in ranges:
        start, end = (round(second * rate) * frame_size for second in (first, last))
        if start >= len(pcm):
            break
        step = pcm[start:end]
        if sample_size == -16:
            samples = array("h", step)
            peak = max(map(abs, samples), default=0)
            if peak:
                gain = min(MAX_STEP_BOOST, peak_target * 32767 / peak)
                last_frame = len(samples) // channels - 1
                gains = [gain * min(1, frame / fade_frames, (last_frame - frame) / fade_frames)
                         for frame in range(last_frame + 1)]
                step = array("h", (round(sample * gains[index // channels])
                                   for index, sample in enumerate(samples))).tobytes()
        clips.append(pg.mixer.Sound(buffer=step))
    return clips


class AudioManager:
    def __init__(self, directory=ROOT / "AUDIO" / "SFX", music_directory=ROOT / "AUDIO" / "BGM",
                 settings_path=None):
        self.settings_path = settings_path
        self.muted = False
        self.master_volume = 1.0
        self.sfx_volume = 1.0
        self.music_volume = MUSIC_VOLUME_DEFAULT
        self.load_settings()
        self.music_directory = music_directory
        self.music_track = None
        self.requested_track = None
        self.music_state = MusicState.RESULTS
        self.resume_music_state = MusicState.GAMEPLAY
        self.gameplay_track = GAMEPLAY_TRACK
        self.chase_track = CHASE_TRACK
        self.music_profile_gain = 0.0
        self.music_fade = 0.0
        self.music_output_gain = 0.0
        self.music_gain = 1.0
        self.intro = None
        self.clips = {}
        self.clip_output_peaks = {}
        self.next_variant = defaultdict(int)
        self.playing = {}
        self.queued = deque()
        self.channels = {}
        self.last_hover = None
        self.step_cadence = {
            "footstep_stealth": FootstepCadence(.55),
            "footstep_sprint": FootstepCadence(.23),
        }
        self.step_cue = None
        self.step_pending = False
        self.alerts_requested = set()
        self.alerts_pending = set()
        self.footstep_debug = os.getenv("GAME_BATO_FOOTSTEP_DEBUG") == "1"
        if self.footstep_debug:
            self.step_sources = {}
            self.step_trigger_count = 0
            self.step_log = logger.info if getattr(sys, "frozen", False) else print
        try:
            if pg.mixer.get_init() is None:
                pg.mixer.init(size=-16)
            private = ("step", "intro", "sequence", "captor", *CUSTOM_ALERT_CHANNELS.values())
            minimum_channels = len(private) + 4
            if pg.mixer.get_num_channels() < minimum_channels:
                pg.mixer.set_num_channels(minimum_channels)
            pg.mixer.set_reserved(len(private))
            self.channels = {name: pg.mixer.Channel(index) for index, name in enumerate(private)}
        except pg.error as error:
            if getattr(sys, "frozen", False):
                logger.warning("Could not open the audio mixer: %s", error)
            return
        fallback = directory / "official" / f"{STANDARD_CAPTOR_ALERT}.wav"
        for cue, gain in CUE_VOLUMES.items():
            source = directory / f"{cue}.wav" if cue == LEVEL_START else directory / "official" / f"{cue}.wav"
            if cue in CUSTOM_ALERT_CHANNELS and not source.is_file():
                source = fallback
            try:
                sound = pg.mixer.Sound(str(source))
            except (OSError, pg.error) as exc:
                if getattr(sys, "frozen", False):
                    logger.warning("Could not load sound %s: %s", cue, exc)
                if cue not in CUSTOM_ALERT_CHANNELS or source == fallback:
                    continue
                warnings.warn(f"Could not load {source}: {exc}. Using the standard captor alert.", stacklevel=2)
                try:
                    sound = pg.mixer.Sound(str(fallback))
                except (OSError, pg.error):
                    continue
            clips = split_steps(sound, STEP_RANGES[cue], STEP_PEAK_TARGET[cue]) if cue in STEP_RANGES else [sound]
            for clip in clips:
                clip.set_volume(gain)
                source_peak = (max(map(abs, array("h", clip.get_raw())), default=0) / 32768
                               if pg.mixer.get_init()[1] == -16 else 1.0)
                self.clip_output_peaks[clip] = source_peak * clip.get_volume()
            if clips:
                self.clips[cue] = clips
                if self.footstep_debug and cue in STEP_RANGES:
                    self.step_sources[cue] = source

    def load_settings(self):
        if self.settings_path is None:
            return
        try:
            settings = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(settings, dict):
            return
        for name in ("master_volume", "sfx_volume", "music_volume"):
            value = settings.get(name)
            if type(value) in (int, float) and 0 <= value <= 1:
                setattr(self, name, value)
        self.muted = settings.get("muted") is True

    def save_settings(self):
        if self.settings_path is None:
            return
        data = {name: getattr(self, name) for name in ("master_volume", "sfx_volume", "music_volume", "muted")}
        temporary = None
        try:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.settings_path.parent,
                                    delete=False) as output:
                temporary = Path(output.name)
                json.dump(data, output)
            temporary.replace(self.settings_path)
        except OSError:
            pass
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def set_volumes(self, *, master=None, sfx=None, music=None):
        for name, value in (("master_volume", master), ("sfx_volume", sfx), ("music_volume", music)):
            if type(value) in (int, float) and 0 <= value <= 1:
                setattr(self, name, value)
        self.update(0)
        self.save_settings()

    @staticmethod
    def playing_clip(playback):
        return (playback is not None and pg.mixer.get_init() is not None
                and playback[0].get_busy() and playback[0].get_sound() == playback[1])

    def play(self, cue, *, distance=0, group=None):
        clips = self.clips.get(cue)
        attenuation = max(0.0, 1 - max(0.0, distance) / AUDIBLE_DISTANCE)
        volume = self.master_volume * self.sfx_volume * attenuation
        if not clips or self.muted or volume <= 0 or pg.mixer.get_init() is None:
            return None

        if cue == "ui_hover":
            now = pg.time.get_ticks()
            if self.last_hover is not None and now - self.last_hover < 120:
                return None

        if cue == LEVEL_START:
            group = "intro"
        elif cue in CUSTOM_ALERT_CHANNELS:
            group = CUSTOM_ALERT_CHANNELS[cue]
        elif cue.startswith("captor_"):
            group = "captor"

        current = self.playing.get(cue)
        if self.playing_clip(current) and group != "step" and cue not in ("ui_click", "ui_hover"):
            return current[0]

        channel = self.channels.get(group)
        if channel is not None and channel.get_busy():
            if cue in CUSTOM_ALERT_CHANNELS or (group == "captor" and cue != STANDARD_CAPTOR_ALERT):
                return None
        index = self.next_variant[cue]
        sound = clips[index]
        if channel is None and self.playing_clip(current):
            channel = current[0]
        if channel is None:
            channel = sound.play(loops=0)
            if channel is None:
                return None
        else:
            if group == "step":
                if channel.get_busy():
                    return None
                reserve = self.clip_output_peaks[sound] * volume
                self.apply_music_volume(step_peak=reserve)
                self.mix_effects(step_peak=reserve)
                channel.set_volume(volume)
            elif cue in CUSTOM_ALERT_CHANNELS:
                self.music_gain = min(self.music_gain, ALERT_MUSIC_DUCK)
                self.apply_music_volume(upcoming_alert=True)
                self.mix_effects(upcoming_alert=(channel, sound, attenuation))
            else:
                channel.set_volume(0)
            channel.play(sound, loops=0)
        self.next_variant[cue] = (index + 1) % len(clips)
        self.playing[cue] = channel, sound, attenuation
        if self.footstep_debug and cue in ALERT_CUES:
            self.step_log(f"[alert] Playing {cue}")
        if cue == "ui_hover":
            self.last_hover = now
        if cue == LEVEL_START:
            self.intro = channel, sound
            self.music_gain = MUSIC_DUCK
        if self.music_track is not None:
            self.apply_music_volume()
        self.mix_effects()
        return channel

    def update_footsteps(self, walking_time, sprint_time, *, displacement=None, sprint_state=None):
        cue = "footstep_sprint" if sprint_time else "footstep_stealth" if walking_time else None
        previous = self.step_cue
        if cue != self.step_cue:
            if previous is not None:
                self.step_cadence[previous].step(0)
            self.step_cue = cue
            self.step_pending = False
            if self.footstep_debug and cue is None:
                self.step_log(f"[footsteps] movement=stopped displacement={displacement} sprint={sprint_state}")
        if cue is not None and self.step_cadence[cue].step(sprint_time or walking_time):
            self.step_pending = True
        if not self.step_pending:
            return
        channel = self.channels.get("step")
        if channel is not None and pg.mixer.get_init() is not None and channel.get_busy():
            return
        self.step_pending = False
        sample = self.next_variant[cue] + 1
        played = self.play(cue, group="step")
        if played is not None and self.footstep_debug:
            self.step_trigger_count += 1
            movement = "sprint" if sprint_time else "walk"
            busy = played.get_busy()
            gain = played.get_volume() * self.clips[cue][sample - 1].get_volume()
            self.step_log(f"[footsteps] movement={movement} displacement={displacement} sprint={sprint_state} "
                          f"trigger={self.step_trigger_count} clip={cue}_{sample:02} channel=step/0 busy={busy} "
                          f"gain={gain:.3f} bgm={self.music_output_gain:.3f} source={self.step_sources[cue]}")

    def stop_footsteps(self):
        channel = self.channels.get("step")
        if channel is not None and pg.mixer.get_init() is not None:
            channel.stop()
        if self.step_cue is not None:
            self.step_cadence[self.step_cue].step(0)
        self.step_cue = None
        self.step_pending = False

    def captor_transition(self, previous, current, *, alert_cue=STANDARD_CAPTOR_ALERT):
        if previous == current:
            return
        if current == "suspicious":
            self.play("captor_suspicious")
        elif current == "chase":
            self.update_pursuit(("chase",))
            if alert_cue not in CUSTOM_ALERT_CHANNELS:
                self.play(STANDARD_CAPTOR_ALERT)
                return
            # Several captors may confirm detection within the same gameplay update.
            if alert_cue not in self.alerts_requested:
                self.alerts_requested.add(alert_cue)
                if self.playing_clip(self.playing.get(alert_cue)):
                    self.alerts_pending.add(alert_cue)
                else:
                    self.alerts_pending.discard(alert_cue)
                    self.play(alert_cue)
        elif previous == "chase":
            self.play("captor_lost_player")

    def captor_caught(self, *, alert_cue, red_detected):
        self.stop(keep_red_alert=True)
        if alert_cue == RED_ALERT and not red_detected:
            self.play(RED_ALERT)
        self.play_sequence("player_caught")

    def play_sequence(self, *cues, distance=0):
        """Play outcome and progression cues in order on a single channel."""
        if self.muted or self.sfx_volume <= 0 or self.master_volume <= 0:
            return
        self.queued.extend((cue, distance) for cue in cues)
        self.update_sequence()

    def update_sequence(self):
        channel = self.channels.get("sequence")
        if channel is None or pg.mixer.get_init() is None:
            self.queued.clear()
            return
        while self.queued and not channel.get_busy():
            next_cue = self.queued[0][0]
            if next_cue == "result_failed" and self.playing_clip(self.playing.get(PALDO_RED_ALERT)):
                return
            if self.music_track is not None and (next_cue.startswith("result_") or next_cue == "level_unlocked"):
                return
            cue, distance = self.queued.popleft()
            self.play(cue, group="sequence", distance=distance)

    def select_music(self, state):
        self.music_state = state
        self.update_music(0)

    def start_level_music(self, gameplay_track=None, chase_track=None):
        self.gameplay_track = gameplay_track or GAMEPLAY_TRACK
        self.chase_track = chase_track or CHASE_TRACK
        self.resume_music_state = MusicState.GAMEPLAY
        self.select_music(MusicState.GAMEPLAY)

    def update_pursuit(self, captor_states):
        if self.music_state in (MusicState.GAMEPLAY, MusicState.CHASE):
            target = MusicState.CHASE if "chase" in captor_states else MusicState.GAMEPLAY
            if target is not self.music_state:
                self.resume_music_state = target
                self.select_music(target)

    def music_target(self):
        state = self.music_state
        if state is MusicState.MENU:
            return MENU_TRACK, MENU_MUSIC_GAIN
        if state is MusicState.RESULTS:
            return None, 0.0
        if state is MusicState.PAUSED:
            if self.music_track in (self.gameplay_track, self.chase_track):
                return self.music_track, .05
            track = self.chase_track if self.resume_music_state is MusicState.CHASE else self.gameplay_track
            return track, .05
        if state is MusicState.CHASE:
            return self.chase_track, CHASE_MUSIC_GAIN
        return self.gameplay_track, GAMEPLAY_MUSIC_GAIN

    def alert_playing(self):
        return any(self.playing_clip(self.playing.get(cue)) for cue in ALERT_CUES)

    def apply_music_volume(self, *, step_peak=None, upcoming_alert=False):
        if pg.mixer.get_init() is not None:
            profile = min(1.0, self.music_profile_gain * self.music_volume / MUSIC_VOLUME_DEFAULT)
            volume = 0 if self.muted else self.master_volume * profile * self.music_gain * self.music_fade
            reserved = self.step_peak() if step_peak is None else step_peak
            available = max(0.0, MIX_PEAK_CEILING - reserved)
            # A louder track may still be fading when an alert and footsteps start together.
            if upcoming_alert or self.alert_playing():
                available *= .5
            self.music_output_gain = min(volume, available)
            pg.mixer.music.set_volume(self.music_output_gain)

    def load_music(self, track, target_gain):
        if self.music_track is not None:
            pg.mixer.music.stop()
        self.music_track = None
        self.requested_track = track
        self.music_fade = 0.0
        self.music_output_gain = 0.0
        self.music_profile_gain = target_gain
        if track is None:
            return
        path = self.music_directory / track
        if not path.is_file():
            return
        try:
            pg.mixer.music.load(str(path))
            self.apply_music_volume()
            pg.mixer.music.play(loops=-1)
        except (OSError, pg.error) as error:
            if getattr(sys, "frozen", False):
                logger.warning("Could not play music %s: %s", track, error)
            return
        self.music_track = track
        logger.info("Playing music %s", track)

    def update_music(self, dt):
        if pg.mixer.get_init() is None:
            return
        track, target_gain = self.music_target()
        fade_step = dt / MUSIC_FADE_SECONDS
        if track != self.requested_track:
            self.music_fade = max(0.0, self.music_fade - fade_step)
            if self.music_track is None or self.music_fade == 0:
                self.load_music(track, target_gain)
        elif self.music_track is not None:
            self.music_fade = min(1.0, self.music_fade + fade_step)
            self.music_profile_gain = approach(self.music_profile_gain, target_gain, .45 * dt)
        if self.music_track is not None:
            self.apply_music_volume()

    def music_duck_target(self):
        if self.muted or self.sfx_volume <= 0:
            return 1.0
        gain = MUSIC_DUCK if self.intro is not None else 1.0
        if self.music_state not in (MusicState.GAMEPLAY, MusicState.CHASE):
            return gain
        if self.alert_playing():
            gain = min(gain, ALERT_MUSIC_DUCK)
        if self.step_cue in self.clips:
            if self.step_cue == "footstep_sprint":
                gain = min(gain, .60 if self.music_state is MusicState.CHASE else .50)
            elif self.step_cue == "footstep_stealth":
                gain = min(gain, .70)
        return gain

    def step_peak(self):
        volume = self.master_volume * self.sfx_volume
        peak = 0.0
        for cue in STEP_RANGES:
            playback = self.playing.get(cue)
            if self.playing_clip(playback):
                _, clip, attenuation = playback
                peak += self.clip_output_peaks[clip] * volume * attenuation
        return peak

    def mix_effects(self, *, step_peak=None, upcoming_alert=None):
        volume = self.master_volume * self.sfx_volume
        alerts = []
        shared = []
        for cue, playback in self.playing.items():
            if not self.playing_clip(playback):
                continue
            channel, clip, attenuation = playback
            gain = volume * attenuation
            if cue in STEP_RANGES:
                channel.set_volume(gain)
            else:
                group = alerts if cue in ALERT_CUES else shared
                group.append((channel, gain, self.clip_output_peaks[clip] * gain))
        if upcoming_alert is not None:
            channel, clip, attenuation = upcoming_alert
            gain = volume * attenuation
            alerts.append((channel, gain, self.clip_output_peaks[clip] * gain))
        # Reserve headroom for the full-scale music bus and the current step.
        reserved = self.step_peak() if step_peak is None else step_peak
        available = max(0.0, MIX_PEAK_CEILING - self.music_output_gain - reserved)
        for group in (alerts, shared):
            demand = sum(peak for _, _, peak in group)
            scale = available / demand if demand > available else 1.0
            for channel, gain, _ in group:
                channel.set_volume(gain * scale)
            available -= min(demand, available)

    def update(self, dt):
        self.alerts_requested.clear()
        for cue, playback in tuple(self.playing.items()):
            if not self.playing_clip(playback):
                del self.playing[cue]
        if not self.playing_clip(self.intro):
            self.intro = None
        for cue in CUSTOM_ALERT_CHANNELS:
            if cue in self.alerts_pending and cue not in self.playing:
                self.alerts_pending.remove(cue)
                self.play(cue)
        target = self.music_duck_target()
        seconds = .15 if target < self.music_gain else MUSIC_RESTORE_SECONDS
        self.music_gain = approach(self.music_gain, target, dt * (1 - MUSIC_DUCK) / seconds)
        self.update_music(dt)
        self.mix_effects()
        self.update_sequence()

    def stop(self, *, keep_click=False, keep_red_alert=False):
        self.stop_footsteps()
        for cue, playback in tuple(self.playing.items()):
            if (keep_click and cue == "ui_click") or (keep_red_alert and cue in CUSTOM_ALERT_CHANNELS):
                continue
            if self.playing_clip(playback):
                playback[0].stop()
            del self.playing[cue]
        self.queued.clear()
        self.intro = None
        self.last_hover = None
        self.alerts_requested.clear()
        self.alerts_pending.clear()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted:
            self.stop()
        self.apply_music_volume()
        self.save_settings()


def diagnose_footsteps():
    """Play each cached impact at full volume with music and all other cues silent."""
    audio = AudioManager()
    for cue in STEP_RANGES:
        clips = audio.clips.get(cue)
        if not clips:
            raise RuntimeError(f"The mixer could not load {cue}.wav")
        for index, clip in enumerate(clips, 1):
            channel = audio.play(cue, group="step")
            if channel is None or not channel.get_busy():
                raise RuntimeError(f"The mixer did not start {cue}_{index:02}")
            peak = audio.clip_output_peaks[clip]
            print(f"{cue}_{index:02} duration={clip.get_length():.3f}s channel=step/0 "
                  f"busy=True gain={channel.get_volume():.3f} peak={peak:.3f} bgm=0")
            pg.time.wait(round(clip.get_length() * 1000) + 120)


if __name__ == "__main__":
    try:
        diagnose_footsteps()
    finally:
        pg.mixer.quit()
