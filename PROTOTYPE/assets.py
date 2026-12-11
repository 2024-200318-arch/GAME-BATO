"""Artwork loading and measured sprite-sheet layouts."""
from pathlib import Path
import warnings

import pygame as pg

ROOT = Path(__file__).resolve().parent
GAME_TITLE = "GAME BA'TO"
DIRECTIONS = ("down", "left", "right", "up")
# Diagonal movement uses the left or right pose on these four-view sheets.
MAP = "ENVIRONMENT/SENATE HALLWAY/Cartoon Senate Hallway Game Map.png"
REVISED_MAP = "ENVIRONMENT/SENATE HALLWAY/Senate_Hallway_Revised.png"
PLAYABLE_MAP = "ENVIRONMENT/SENATE HALLWAY/Senate_Hallway_Playable.png"
ROOM_DOORS = {
    -1: ("ENVIRONMENT/SENATE HALLWAY/Door_West_Closed.png",
         "ENVIRONMENT/SENATE HALLWAY/Door_West.png"),
    1: ("ENVIRONMENT/SENATE HALLWAY/Door_East_Closed.png",
        "ENVIRONMENT/SENATE HALLWAY/Door_East.png"),
}
PARKING = "ENVIRONMENT/SENATE PARKING HALL/Senate Parking Garage Blueprint.png"
START = "LANDING PAGE/START OF THE GAME.png"
LEVEL = "LANDING PAGE/LEVEL.png"
STORY = "LANDING PAGE/FIRST LEVEL STORYLINE.png"
DOOR = "ENVIRONMENT/LEVEL 1/OBJECTS/2. Door.png"
PAGE = "ENVIRONMENT/LEVEL 1/OBJECTS/top_secret_document.png"
RGB_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0)


def opaque_surface(size):
    """Create a 32-bit opaque RGBX surface with zero alpha mask on macOS Cocoa and Windows."""
    return pg.Surface(size, 0, 32, RGB_MASKS)


def fitted(image, box):
    return image.get_rect().fit(box)


def grid(xs, ys):
    return [[(x, y, right - x, bottom - y) for x, right in zip(xs, xs[1:])]
            for y, bottom in zip(ys, ys[1:])]


class Art:
    def __init__(self):
        self.images = {}
        self.clips = {}
        self.scales = {}
        for name in (MAP, PARKING, START, LEVEL, STORY, PAGE):
            self.load(name)
        player = "MAIN CHARACTER"
        guard = "CAPTORS"
        self.directional("idle", f"{player}/1.png", (2172, 724),
                         [grid([0, 630, 1080, 1520, 2172], [0, 724])[0]], single=True)
        for name, number in (("walk", 2), ("run", 3)):
            self.directional(name, f"{player}/{number}.png", (1536, 1024),
                             grid([235, 445, 650, 860, 1065, 1270, 1460],
                                  [0, 258, 505, 743, 1010]))
        self.directional("caught", f"{player}/5.png", (2172, 724),
                         grid([0, 396, 730, 1097, 1485, 1815, 2172], [0, 724]))
        self.directional("victory", f"{player}/6.png", (2172, 724),
                         grid([0, 380, 730, 1075, 1440, 1810, 2172], [0, 724]))
        self.directional("alternate_run", f"{player}/4.png", (1774, 887),
                         grid([0, 288, 515, 745, 975, 1200, 1430, 1774],
                              [0, 231, 447, 666, 887]))
        self.directional("guard_idle", f"{guard}/1.png", (1448, 1086),
                         grid([0, 390, 725, 1060, 1448], [190, 802]),
                         single=True, opaque=True)
        self.directional("guard_walk", f"{guard}/2.png", (1448, 1086),
                         grid([120, 325, 535, 750, 960, 1170, 1360],
                              [0, 272, 532, 787, 1086]))
        self.directional("guard_run", f"{guard}/3.png", (1448, 1086),
                         grid([0, 198, 380, 550, 730, 910, 1090, 1265, 1448],
                              [0, 281, 546, 811, 1086]))
        self.directional("guard_alert", f"{guard}/4.png", (1916, 821),
                         [[(177, 240, 171, 385)]])
        self.directional("guard_caught", f"{guard}/4.png", (1916, 821),
                         [[(349, 240, 170, 385)]])
        # Source sheet 5 includes a frightened front view in its second pose.
        self.portrait = self.frame(f"{player}/5.png", (396, 125, 330, 255))

    def load(self, name):
        if name not in self.images:
            try:
                self.images[name] = pg.image.load(str(ROOT / name)).convert_alpha()
            except (OSError, pg.error) as exc:
                warnings.warn(f"Artwork unavailable: {name} ({exc})", stacklevel=2)
                self.images[name] = None
        return self.images[name]

    @staticmethod
    def placeholder():
        sprite = pg.Surface((64, 72), pg.SRCALPHA)
        pg.draw.ellipse(sprite, "#ffd77f", (11, 0, 42, 44))
        pg.draw.rect(sprite, "#9e555e", (9, 34, 46, 34), border_radius=8)
        sprite.blit(pg.font.Font(None, 16).render("TEMP", True, "white"), (15, 45))
        return sprite

    def frame(self, name, rect, opaque=False):
        image = self.load(name)
        if image is None or not image.get_rect().contains(rect):
            return self.placeholder()
        frame = image.subsurface(rect).copy()
        if opaque:
            # Remove the contiguous light paper around the guard idle drawings.
            paper = pg.mask.from_threshold(frame, (247, 241, 235, 255), (38, 38, 38, 255))
            background = paper.connected_component((0, 0))
            background.to_surface(frame, setcolor=(0, 0, 0, 0), unsetcolor=None)
        bounds = frame.get_bounding_rect(min_alpha=48)
        return frame.subsurface(bounds).copy() if bounds else self.placeholder()

    def directional(self, key, filename, size, rows, single=False, opaque=False):
        image = self.load(filename)
        if image is not None and image.get_size() != size:
            warnings.warn(f"Unexpected sprite-sheet size: {filename}, expected {size}")
            image = None
        poses = [[self.frame(filename, rect, opaque) if image else self.placeholder()
                  for rect in row] for row in rows]
        if single:
            poses = [[pose] for pose in poses[0]]
        self.clips[key] = dict(zip(DIRECTIONS, poses if len(poses) == 4 else poses * 4))

    def actor(self, clip, facing, age, height, once=False):
        poses = self.clips[clip][facing]
        index = int(age * RATES.get(clip, 9))
        index = min(index, len(poses) - 1) if once else index % len(poses)
        key = clip, facing, index, height
        if key not in self.scales:
            pose = poses[index]
            width = max(1, round(pose.get_width() * height / pose.get_height()))
            self.scales[key] = pg.transform.smoothscale(pose, (width, height))
        return self.scales[key]

    def duration(self, clip):
        return len(self.clips[clip]["down"]) / RATES.get(clip, 9)


RATES = {"run": 15, "alternate_run": 15, "guard_run": 13, "caught": 5, "victory": 5}
