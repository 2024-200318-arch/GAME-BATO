"""Footstep cadence and sound transmission through walls and room doors."""
import pygame as pg

import level_data as data


class FootstepCadence:
    def __init__(self, interval):
        self.interval = interval
        self.remaining = None

    def step(self, moving_time):
        if moving_time <= 0:
            self.remaining = None
            return False
        if self.remaining is None:
            self.remaining = self.interval
            return True
        self.remaining -= moving_time
        if self.remaining > 1e-9:
            return False
        self.remaining = self.interval - max(0.0, -self.remaining) % self.interval
        return True


def transmission(origin, source, walls, doors):
    """Attenuate distinct barriers once, even if their collision boxes overlap."""
    start, end = pg.Vector2(origin), pg.Vector2(source)
    direction = end - start
    if not direction.length_squared():
        return 1.0
    direction.normalize_ip()
    hits = []
    segment = tuple(map(round, start)), tuple(map(round, end))
    for barriers, gain in ((walls, data.WALL_SOUND_GAIN), (doors, data.CLOSED_DOOR_SOUND_GAIN)):
        for rect in barriers:
            clipped = rect.clipline(*segment)
            if clipped:
                first, last = clipped
                near = (pg.Vector2(first) - start).dot(direction)
                far = (pg.Vector2(last) - start).dot(direction)
                hits.append((near, far, gain))

    result = 1.0
    end_of_barrier = float("-inf")
    barrier_gain = 1.0
    for near, far, gain in sorted(hits):
        if near > end_of_barrier + 1:
            result *= barrier_gain
            end_of_barrier, barrier_gain = far, gain
        else:
            end_of_barrier = max(end_of_barrier, far)
            barrier_gain = min(barrier_gain, gain)
    return result * barrier_gain
