"""Short local sound effects. Gameplay hearing is independent of playback."""
from array import array
from collections import defaultdict
from math import exp, sin, tau
from random import Random

import pygame as pg

from assets import ROOT

CUES = {
    "footstep_wood": (108, 124, 143),
    "footstep_sprint": (82, 95, 109),
    "captor_suspicious": (392, 523),
    "captor_alert": (523, 784),
    "captor_lost_player": (392, 294),
}


def fallback_sound(pitch, following_pitch=None):
    """Generate a short cue for checkouts without the optional WAV bundle."""
    rate, _, channels = pg.mixer.get_init()
    samples = array("h")
    grit = Random(pitch)
    footstep = following_pitch is None
    duration = .15 if footstep else .30
    noise = 0.0
    for index in range(round(rate * duration)):
        t = index / rate
        if footstep:
            noise = .75 * noise + .25 * grit.uniform(-1, 1)
            impact = min(t / .004, 1) * exp(-27 * t)
            value = impact * (.55 * noise + .30 * sin(tau * pitch * t))
        else:
            second = t >= .13
            age = t - .13 if second else t
            frequency = following_pitch if second else pitch
            envelope = min(age / .012, 1) * exp(-16 * age)
            value = .45 * envelope * sin(tau * frequency * age)
        samples.extend([round(24000 * value)] * channels)
    return pg.mixer.Sound(buffer=samples.tobytes())


class SoundEffects:
    def __init__(self, directory=ROOT / "AUDIO" / "SFX"):
        self.muted = False
        self.clips = defaultdict(list)
        self.next_variant = defaultdict(int)
        try:
            if pg.mixer.get_init() is None:
                pg.mixer.init(size=-16)
        except pg.error:
            return
        for path in sorted(directory.glob("*.wav")):
            try:
                sound = pg.mixer.Sound(str(path))
            except (OSError, pg.error):
                continue
            cue = path.stem.rsplit("_", 1)[0] if path.stem.startswith("footstep_") else path.stem
            sound.set_volume(.36 if cue.startswith("footstep_") else .50)
            self.clips[cue].append(sound)
        if pg.mixer.get_init()[1] == -16:
            for cue, pitches in CUES.items():
                if not self.clips[cue]:
                    notes = ((pitch,) for pitch in pitches) if cue.startswith("footstep_") else (pitches,)
                    self.clips[cue] = [fallback_sound(*pair) for pair in notes]
                    for sound in self.clips[cue]:
                        sound.set_volume(.36 if cue.startswith("footstep_") else .50)

    def play(self, cue):
        clips = self.clips.get(cue)
        if clips and not self.muted:
            index = self.next_variant[cue]
            clips[index].play()
            self.next_variant[cue] = (index + 1) % len(clips)

    def stop(self):
        if pg.mixer.get_init() is not None:
            pg.mixer.stop()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted:
            self.stop()
