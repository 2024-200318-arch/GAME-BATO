"""Sprint capacity shared by player movement and HUD."""
from enum import Enum, auto

from level_data import MAX_SPRINT_DURATION, SPRINT_COOLDOWN_PER_SECOND


class SprintState(Enum):
    READY = auto()
    SPRINTING = auto()
    COOLDOWN = auto()


class SprintController:
    def __init__(self):
        self.state = SprintState.READY
        self.remaining = MAX_SPRINT_DURATION
        self.cooldown_remaining = 0.0

    @property
    def fill(self):
        if self.state is SprintState.COOLDOWN:
            # Retrace the amount spent at one sprint second per cooldown second.
            return 1 - self.cooldown_remaining / (MAX_SPRINT_DURATION * SPRINT_COOLDOWN_PER_SECOND)
        return self.remaining / MAX_SPRINT_DURATION

    def budget(self, dt, requested):
        if requested and self.state is not SprintState.COOLDOWN:
            return min(dt, self.remaining)
        return 0.0

    def recover(self, dt):
        self.cooldown_remaining = max(0.0, self.cooldown_remaining - dt)
        if self.cooldown_remaining <= 1e-9:
            self.cooldown_remaining = 0.0
            self.remaining = MAX_SPRINT_DURATION
            self.state = SprintState.READY

    def update(self, dt, time_sprinted):
        if dt <= 0:
            return
        if self.state is SprintState.COOLDOWN:
            self.recover(dt)
            return
        if time_sprinted:
            self.state = SprintState.SPRINTING
            self.remaining = max(0.0, self.remaining - time_sprinted)
            if self.remaining > 1e-9:
                return
            self.remaining = 0.0
        if self.state is SprintState.SPRINTING:
            self.state = SprintState.COOLDOWN
            self.cooldown_remaining = (MAX_SPRINT_DURATION - self.remaining) * SPRINT_COOLDOWN_PER_SECOND
            if time_sprinted:
                self.recover(dt - time_sprinted)
