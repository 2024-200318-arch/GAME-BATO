"""Automatic room doors shared by player movement and captor sight."""
import pygame as pg

import level_data as data
from navigation import body

FRAME_SIZE = (144, 174)
FRAME_COUNT = 9
ANCHOR = (72, 77)
CLEARANCE = .88


def door_frames(sheet):
    if sheet is None:
        return ()
    size = data.world_point(FRAME_SIZE)
    return tuple(pg.transform.smoothscale(sheet.subsurface((index * FRAME_SIZE[0], 0, *FRAME_SIZE)), size)
                 for index in range(FRAME_COUNT))


class RoomDoor:
    def __init__(self, layout, frames):
        self.hinge = data.world_point(layout.hinge)
        self.frames = frames
        self.barrier = pg.Rect(layout.barrier)
        self.trigger = self.barrier.inflate(2 * data.DOOR_TRIGGER, 2 * data.DOOR_TRIGGER)
        self.progress = 0.0
        self.close_delay = 0.0
        self.motion = 0

    @property
    def blocked(self):
        return self.progress < CLEARANCE

    def update(self, dt, occupants):
        before = self.progress
        if any(self.trigger.colliderect(body(feet)) for feet in occupants):
            self.close_delay = data.DOOR_CLOSE_DELAY
            self.progress = min(1.0, self.progress + dt / data.DOOR_OPEN_TIME)
        else:
            closing_time = max(0.0, dt - self.close_delay)
            self.close_delay = max(0.0, self.close_delay - dt)
            self.progress = max(0.0, self.progress - closing_time / data.DOOR_CLOSE_TIME)
        if dt <= 0:
            return None
        motion = int(self.progress > before) - int(self.progress < before)
        if motion != self.motion:
            self.motion = motion
            if motion:
                return "door_open" if motion > 0 else "door_close"

    def draw_layer(self, project):
        if not self.frames:
            return None
        frame = self.frames[round(self.progress * (FRAME_COUNT - 1))]
        x, y = project(self.hinge)
        ax, ay = data.world_point(ANCHOR)
        depth = self.hinge[1] + round((1 - self.progress) * self.barrier.height)
        return depth, frame, (x - ax, y - ay)
