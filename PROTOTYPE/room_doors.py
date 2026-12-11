"""Automatic room doors shared by player movement and captor sight."""
import pygame as pg

from hall_art import door_artwork
import level_data as data
from navigation import body

CLEARANCE = .88


class RoomDoor:
    def __init__(self, layout, closed, sheet, *, world_coordinates=False):
        self.hinge = layout.hinge if world_coordinates else data.world_point(layout.hinge)
        self.closed_bounds = pg.Rect(layout.closed_bounds if world_coordinates else data.world_rect(layout.closed_bounds))
        self.closed_image, self.open_frames, self.anchor = door_artwork(
            closed, sheet, self.closed_bounds.size
        )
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
        if self.progress == 0.0:
            if self.closed_image is None:
                return None
            return self.hinge[1], self.closed_image, project(self.closed_bounds.topleft)
        if not self.open_frames:
            return None
        index = max(0, round(self.progress * len(self.open_frames)) - 1)
        frame = self.open_frames[index]
        x, y = project(self.hinge)
        ax, ay = self.anchor
        return self.hinge[1], frame, (x - ax, y - ay)
