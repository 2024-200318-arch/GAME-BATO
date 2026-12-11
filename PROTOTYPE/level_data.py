"""Level definitions, collision geometry, patrol routes, and vision settings."""
from dataclasses import dataclass

import pygame as pg

# Level 1 (Senate Hall) constants preserved at module level for compatibility.
LEVEL_1_MAP = "ENVIRONMENT/SENATE HALLWAY/Cartoon Senate Hallway Game Map.png"
LEVEL_2_MAP = "assets/level_2/parking_lot_map.png"
DOG_IDLE_SHEET = "assets/level_2/dog/dog_idle_8dir.png"
DOG_WALK_SHEET = "assets/level_2/dog/dog_walk_8dir.png"
DOG_RUN_SHEET = "assets/level_2/dog/dog_run_8dir.png"
CAUGHT_EFFECT = "assets/level_2/dog/dog_caught_effect.png"
DOG_CAUGHT_EFFECT = CAUGHT_EFFECT

SIZE = (1133, 850)
SPAWN = (558, 719)
GUARD_SPAWN = (594, 330)
PATROL = ((594, 330), (624, 210), (513, 218), (528, 409), (603, 535))
STORAGE_THRESHOLD = ((352, 181), (449, 181))
PAGES = {
    "page_01": (477, 610),
    "page_02": (644, 419),
    "page_03": (321, 190),
    "page_04": (660, 178),
}
EXIT = (565, 134)
# The west storage room joins the main hall through the blue threshold.
WALLS = (
    (0, 0, 383, 144), (383, 0, 380, 132), (763, 0, 370, 850),
    (0, 0, 29, 220), (29, 215, 352, 635),
    (353, 195, 66, 500), (381, 695, 40, 155),
    (716, 195, 47, 655), (0, 752, 1133, 98),
    (370, 132, 23, 17), (370, 195, 49, 23),
)
FURNITURE = (
    (29, 144, 122, 71), (167, 144, 57, 25), (281, 144, 58, 21),
    (421, 354, 41, 55), (667, 487, 37, 52),
    (415, 271, 33, 27), (683, 271, 31, 27),
    (426, 645, 30, 31), (676, 645, 30, 29),
    (474, 132, 40, 24), (615, 132, 42, 25),
)

# Level 2 (Parking Lot) geometry in the native 1344 x 756 artwork.
PARKING_SIZE = (1344, 756)
PARKING_SPAWN = (1226, 668)
PARKING_EXIT = (674, 128)
PARKING_PAGES = {
    "parking_page_01": (1192, 468),
    "parking_page_02": (1224, 306),
    "parking_page_03": (152, 292),
    "parking_page_04": (130, 660),
}
PARKING_WALLS = (
    # Outer bounds
    (0, 0, 34, 756),
    (1310, 0, 34, 756),
    (0, 700, 1344, 56),
    # Sealed top-row decorative rooms (CCTV, Top Storage, Office, Restrooms), tollbooths, and exit barrier arm
    (0, 0, 495, 182),
    (495, 0, 121, 162),
    (616, 0, 118, 114),
    (734, 0, 126, 162),
    (860, 0, 484, 182),
    # Left enterable rooms (Generator, Caged Storage, Janitor) dividers & doorway walls
    (34, 344, 176, 26),
    (34, 522, 176, 18),
    (182, 182, 16, 80),
    (182, 326, 28, 42),
    (194, 368, 16, 40),
    (194, 472, 16, 66),
    (194, 538, 16, 44),
    (194, 644, 16, 62),
    # Right enterable rooms (Box Storage, Breakroom, Senate Entrance) dividers & doorway walls
    (1128, 338, 184, 18),
    (1128, 524, 184, 20),
    (1128, 182, 16, 68),
    (1128, 314, 16, 42),
    (1128, 356, 16, 38),
    (1128, 458, 16, 86),
    (1128, 544, 16, 38),
    (1128, 644, 16, 62),
)
PARKING_OBSTACLES = (
    # 12 concrete pillars (4 columns x 3 rows)
    (345, 246, 38, 68), (568, 246, 38, 68), (747, 246, 38, 68), (975, 246, 38, 68),
    (345, 374, 38, 68), (568, 374, 38, 68), (747, 374, 38, 68), (975, 374, 38, 68),
    (345, 504, 38, 68), (568, 504, 38, 68), (747, 504, 38, 68), (975, 504, 38, 68),
    # 11 parked cars across the 6 parking bays
    (406, 248, 134, 66),
    (402, 378, 56, 82), (486, 376, 58, 84),
    (402, 512, 56, 82), (486, 510, 58, 84),
    (816, 244, 58, 84), (900, 250, 56, 78),
    (808, 378, 64, 84), (902, 384, 56, 78),
    (816, 512, 56, 82), (900, 508, 58, 86),
)
PARKING_DOG_SPAWN = (278, 536)
PARKING_DOG_PATROL = ((278, 224), (278, 634))
PARKING_GUARD_SPAWN = (1070, 348)
PARKING_GUARD_PATROL = ((1070, 634), (1070, 224))
PARKING_LANE_DOT_YS = (
    242.5, 264.5, 286.0, 307.5, 329.5, 349.5, 370.5, 392.5, 415.5,
    437.0, 458.5, 515.5, 537.0, 558.5, 578.5, 600.0, 621.5,
)
PARKING_RETURN_HUBS = (
    # Open lane intersections and doorway thresholds for unobstructed guard return routing
    (278, 214), (278, 294), (278, 344), (278, 440), (278, 476), (278, 613), (278, 636),
    (656, 214), (656, 344), (656, 476), (656, 636),
    (692, 214), (692, 344), (692, 476), (692, 636),
    (1070, 214), (1070, 282), (1070, 344), (1070, 426), (1070, 476), (1070, 613), (1070, 636),
    # Room doorway mouths (inside & outside each of the 6 side rooms)
    (160, 294), (224, 294),
    (160, 440), (228, 440),
    (160, 613), (228, 613),
    (1168, 282), (1106, 282),
    (1168, 426), (1106, 426),
    (1168, 613), (1106, 613),
)

WALK_SPEED = 154
RUN_SPEED = 252
MAX_SPRINT_DURATION = 4.0
SPRINT_COOLDOWN_PER_SECOND = 1.0
PATROL_SPEED = 82
CHASE_SPEED = 135
DOG_PATROL_SPEED = 96
DOG_CHASE_SPEED = 212
DOG_ALERT_SECONDS = .25
DOG_SEARCH_SECONDS = 1.75
DOG_REPATH_SECONDS = .22
DOG_TURN_PAUSE = .75
DOG_WALK_FRAME_SECONDS = .12
DOG_RUN_FRAME_SECONDS = .08
CAUGHT_SECONDS = 1.05
DOG_CAUGHT_SECONDS = CAUGHT_SECONDS
VISION_ANGLE = 65
VISION_DISTANCE = 180
SUSPICION_SECONDS = .8
LOST_SIGHT_SECONDS = 3
ROOM_FADE_SECONDS = .28
VISION_STYLES = {
    "patrol": ("patrol_green.png", (104, 238, 62, 78)),
    "suspicious": ("suspicious_yellow.png", (255, 212, 45, 78)),
    "chase": ("alert_red.png", (255, 65, 55, 78)),
}


@dataclass(frozen=True)
class RoomZone:
    name: str
    fog_rect: pg.Rect
    trigger_rect: pg.Rect


@dataclass(frozen=True)
class GuardPlan:
    spawn: tuple[int, int]
    patrol: tuple[tuple[int, int], ...]
    initial_heading: int = 90
    threshold: tuple[tuple[int, int], tuple[int, int]] | None = None
    kind: str = "guard"
    lane_x: int | None = None
    lane_dot_ys: tuple[float, ...] = ()


@dataclass(frozen=True)
class LevelConfig:
    level_id: str
    title: str
    map_path: str
    size: tuple[int, int]
    spawn: tuple[int, int]
    exit: tuple[int, int]
    exit_radius: int
    show_door_art: bool
    pages: dict[str, tuple[int, int]]
    walls: tuple[tuple[int, int, int, int], ...]
    furniture: tuple[tuple[int, int, int, int], ...]
    guards: tuple[GuardPlan, ...]
    rooms: tuple[RoomZone, ...] = ()
    return_hubs: tuple[tuple[int, int], ...] = ()
    background_color: str = "#533629"


PARKING_ROOMS = (
    RoomZone("generator", pg.Rect(33, 180, 151, 166), pg.Rect(33, 180, 178, 166)),
    RoomZone("caged_storage", pg.Rect(33, 369, 162, 154), pg.Rect(33, 369, 188, 154)),
    RoomZone("janitor", pg.Rect(33, 539, 162, 162), pg.Rect(33, 539, 188, 162)),
    RoomZone("box_storage", pg.Rect(1143, 180, 168, 159), pg.Rect(1118, 180, 193, 159)),
    RoomZone("breakroom", pg.Rect(1143, 355, 168, 170), pg.Rect(1118, 355, 193, 170)),
    RoomZone("senate_entrance", pg.Rect(1143, 543, 168, 158), pg.Rect(1118, 543, 193, 158)),
)

LEVEL_CONFIGS = {
    "senate_hall": LevelConfig(
        level_id="senate_hall",
        title="Senate Hall",
        map_path=LEVEL_1_MAP,
        size=SIZE,
        spawn=SPAWN,
        exit=EXIT,
        exit_radius=53,
        show_door_art=True,
        pages=PAGES,
        walls=WALLS,
        furniture=FURNITURE,
        guards=(GuardPlan(GUARD_SPAWN, PATROL, 90, STORAGE_THRESHOLD),),
        background_color="#533629",
    ),
    "parking_lot": LevelConfig(
        level_id="parking_lot",
        title="Parking Lot",
        map_path=LEVEL_2_MAP,
        size=PARKING_SIZE,
        spawn=PARKING_SPAWN,
        exit=PARKING_EXIT,
        exit_radius=58,
        show_door_art=False,
        pages=PARKING_PAGES,
        walls=PARKING_WALLS,
        furniture=PARKING_OBSTACLES,
        guards=(
            GuardPlan(
                PARKING_GUARD_SPAWN, PARKING_GUARD_PATROL, 90,
                kind="guard", lane_x=1070, lane_dot_ys=PARKING_LANE_DOT_YS,
            ),
            GuardPlan(
                PARKING_DOG_SPAWN, PARKING_DOG_PATROL, 270,
                kind="dog", lane_x=278, lane_dot_ys=PARKING_LANE_DOT_YS,
            ),
        ),
        rooms=PARKING_ROOMS,
        return_hubs=PARKING_RETURN_HUBS,
        background_color="#23201e",
    ),
}


def get_level(level_id="senate_hall"):
    return LEVEL_CONFIGS[level_id]
