"""Native artwork geometry for the 1535 x 1024 Senate Hall."""
from dataclasses import dataclass

import pygame as pg

ART_SIZE = (1535, 1024)
SIZE = (1279, 853)


def world_point(point):
    return tuple(round(value * size / art) for value, size, art in zip(point, SIZE, ART_SIZE))


def world_rect(bounds):
    x, y = world_point(bounds[:2])
    right, bottom = world_point(bounds[2:])
    return x, y, right - x, bottom - y


SPAWN = world_point((766, 804))
EXIT = world_point((767, 130))
PAGES = {
    "page_01": world_point((318, 190)),
    "page_02": world_point((345, 535)),
    "page_03": world_point((1227, 218)),
    "page_04": world_point((1302, 902)),
}

_ROWS = (157, 202, 247, 292, 338, 384, 431, 477, 524, 570, 617, 663, 710, 757, 804, 851)
_COLUMNS = (659, 703, 746, 790, 833, 877)
_WEST = tuple((659, y) for y in _ROWS)
_EAST = tuple((877, y) for y in _ROWS)
PAINTED_PATROL_DOTS = _WEST + _EAST
PATROL_SEGMENTS = tuple(tuple(map(world_point, segment)) for segment in (
    _EAST[::-1], tuple((x, _ROWS[0]) for x in reversed(_COLUMNS)),
    _WEST, tuple((x, _ROWS[-1]) for x in _COLUMNS),
))
PATROL_DOTS = tuple(point for segment in PATROL_SEGMENTS for point in segment[:-1])
GUARD_SPAWN = world_point((877, 338))


@dataclass(frozen=True)
class Room:
    name: str
    bounds: tuple
    floor_points: tuple


@dataclass(frozen=True)
class Doorway:
    room: str
    bounds: tuple
    hinge: tuple
    side: int
    frame_top: int

    @property
    def barrier(self):
        _, top, _, bottom = self.bounds
        x, _ = self.hinge
        return world_rect((x - 5, top, x + 5, bottom))

    @property
    def closed_bounds(self):
        x, bottom = self.hinge
        left, right = (-22, 5) if self.side < 0 else (-5, 22)
        return x + left, self.frame_top, x + right, bottom


@dataclass(frozen=True)
class Foreground:
    outline: tuple
    front_y: int


ROOMS = (
    Room("West Storage", (36, 110, 482, 258), ((408, 218), (303, 194), (218, 225))),
    Room("Records Archive", (36, 376, 482, 627), ((435, 492), (338, 535), (152, 503), (320, 615))),
    Room("Executive Office", (36, 770, 481, 958), ((450, 841), (310, 828), (73, 902))),
    Room("Administrative Office", (1054, 110, 1500, 258), ((1095, 221), (1243, 220), (1348, 173))),
    Room("Conference", (1054, 385, 1500, 630), ((1090, 502), (1132, 565), (1438, 568))),
    Room("Equipment Storage", (1054, 771, 1500, 958), ((1076, 831), (1150, 895), (1408, 918))),
)

DOORWAYS = (
    Doorway("West Storage", (452, 161, 511, 244), (501, 244), -1, 161),
    Doorway("Records Archive", (453, 520, 563, 560), (501, 569), -1, 440),
    Doorway("Executive Office", (453, 840, 565, 880), (501, 889), -1, 758),
    Doorway("Administrative Office", (1025, 161, 1082, 244), (1034, 244), 1, 161),
    Doorway("Conference", (972, 520, 1083, 560), (1034, 569), 1, 440),
    Doorway("Equipment Storage", (972, 840, 1083, 880), (1034, 889), 1, 758),
)

WALLS = tuple(map(world_rect, (
    # Perimeter, north exit flanks and the six room back walls.
    (0, 0, 35, 1024), (1500, 0, 1535, 1024), (0, 958, 1535, 1024),
    (0, 0, 1535, 91), (35, 91, 649, 110), (886, 91, 1500, 110),
    (649, 88, 694, 126), (844, 88, 886, 126), (503, 903, 1031, 958),
    (35, 259, 482, 377), (35, 628, 482, 770),
    (1053, 259, 1500, 385), (1053, 630, 1500, 770),
    # West hallway wall broken at the three door frames.
    (480, 41, 505, 161), (481, 244, 513, 276), (481, 276, 545, 302),
    (481, 302, 562, 520), (481, 560, 542, 569), (481, 569, 564, 840),
    (481, 880, 505, 962),
    # East hallway wall.
    (1030, 41, 1055, 161), (1020, 244, 1055, 276), (991, 276, 1055, 302),
    (973, 302, 1055, 520), (992, 560, 1055, 569), (972, 569, 1055, 840),
    (1030, 880, 1055, 962),
)))

FURNITURE = tuple(map(world_rect, (
    # Storage.
    (49, 109, 179, 198), (49, 230, 101, 258), (198, 130, 264, 173), (382, 113, 457, 166),
    # Records. The right-hand shelving was replaced by a short cupboard.
    (41, 423, 87, 604), (84, 398, 106, 483), (109, 575, 156, 604),
    (135, 340, 208, 394), (216, 435, 270, 603), (268, 400, 285, 473),
    (303, 341, 391, 394), (404, 380, 464, 423),
    # Executive office.
    (54, 804, 80, 833), (92, 749, 221, 787), (243, 752, 274, 782),
    (363, 777, 458, 816), (167, 800, 217, 831), (124, 860, 269, 911),
    (280, 906, 334, 942), (332, 910, 389, 950), (382, 904, 440, 942),
    # Administration.
    (1090, 107, 1123, 145), (1137, 122, 1268, 156), (1189, 138, 1230, 174),
    (1327, 114, 1396, 151), (1402, 113, 1442, 152), (1451, 105, 1487, 145),
    (1369, 206, 1483, 255),
    # Conference.
    (1093, 371, 1125, 401), (1144, 385, 1170, 404), (1362, 385, 1386, 405),
    (1396, 372, 1428, 402), (1251, 393, 1298, 419), (1191, 454, 1361, 566),
    (1211, 568, 1344, 593), (1164, 440, 1202, 474), (1152, 489, 1198, 553),
    (1171, 551, 1217, 600), (1245, 602, 1305, 630), (1347, 551, 1389, 607),
    (1356, 481, 1403, 548), (1354, 439, 1391, 474),
    # Equipment.
    (1094, 774, 1218, 852), (1218, 762, 1317, 804), (1334, 787, 1376, 825),
    (1380, 771, 1479, 829),
    # Hallway.
    (557, 150, 589, 185), (946, 150, 978, 185),
    (573, 359, 624, 432), (908, 555, 960, 629),
    (584, 754, 616, 792), (917, 752, 950, 793),
    (567, 895, 611, 907), (923, 895, 967, 907),
)))


def foreground_rect(bounds):
    left, top, right, bottom = bounds
    return Foreground(((left, top), (right, top), (right, bottom), (left, bottom)), bottom)


FOREGROUND = tuple(map(foreground_rect, (
    (48, 61, 180, 198), (404, 328, 464, 423), (303, 311, 392, 394),
    (124, 823, 271, 910), (1094, 686, 1218, 852), (1380, 695, 1479, 829),
    (12, 257, 466, 289), (12, 628, 466, 651),
    (1073, 257, 1520, 286), (1073, 630, 1520, 653),
    (565, 892, 616, 1005), (921, 892, 971, 1005),
))) + (
    Foreground(((41, 433), (53, 324), (104, 324), (109, 387), (89, 602), (41, 604)), 604),
    Foreground(((215, 435), (240, 328), (285, 330), (285, 434), (269, 601), (215, 604)), 604),
    Foreground(((382, 144), (397, 111), (408, 71), (420, 66), (449, 82),
                (440, 124), (456, 145), (455, 156), (419, 169)), 167),
    Foreground(((1190, 486), (1212, 432), (1245, 406), (1310, 406), (1343, 424),
                (1367, 479), (1362, 545), (1341, 581), (1316, 594),
                (1235, 594), (1205, 568), (1190, 539)), 594),
    Foreground(((481, 244), (505, 244), (562, 297), (562, 519), (481, 519)), 519),
    Foreground(((481, 569), (564, 561), (564, 839), (481, 839)), 839),
    Foreground(((1030, 244), (1055, 244), (1055, 519), (973, 519), (974, 297)), 519),
    Foreground(((972, 561), (1055, 569), (1055, 839), (972, 839)), 839),
)

WALK_SPEED = 154
RUN_SPEED = 252
MAX_SPRINT_DURATION = 4.0
SPRINT_COOLDOWN_PER_SECOND = 1.0
PATROL_SPEED = 82
CHASE_SPEED = 135
HEARING_RADIUS = 150
SPRINT_NOISE_INTERVAL = .20
WALK_FOOTSTEP_INTERVAL = .30
HEARING_REACTION_SECONDS = .15
INVESTIGATION_SECONDS = 3.0
INVESTIGATION_SPEED = 100
CLOSED_DOOR_SOUND_GAIN = .35
WALL_SOUND_GAIN = .20
SHOW_NOISE_WAVES = True
NOISE_WAVE_SECONDS = .45
VISION_ANGLE = 65
VISION_DISTANCE = 180
SUSPICION_SECONDS = .8
LOST_SIGHT_SECONDS = 3
DOOR_TRIGGER = 45
DOOR_OPEN_TIME = .25
DOOR_CLOSE_TIME = .25
DOOR_CLOSE_DELAY = 1.0
VISION_STYLES = {
    "patrol": ("patrol_green.png", (104, 238, 62, 78)),
    "suspicious": ("suspicious_yellow.png", (255, 212, 45, 78)),
    "chase": ("alert_red.png", (255, 65, 55, 78)),
}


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


DOG_PATROL_SPEED = 96
DOG_CHASE_SPEED = 212
DOG_ALERT_SECONDS = .25
DOG_SEARCH_SECONDS = 1.75
DOG_REPATH_SECONDS = .22
DOG_TURN_PAUSE = .75
DOG_WALK_FRAME_SECONDS = .12
DOG_RUN_FRAME_SECONDS = .08
CAPTURE_EFFECT_SECONDS = 1.05
ROOM_FADE_SECONDS = .28
LEVEL_2_MAP = "assets/level_2/parking_lot_map.png"
DOG_IDLE_SHEET = "assets/level_2/dog/dog_idle_8dir.png"
DOG_WALK_SHEET = "assets/level_2/dog/dog_walk_8dir.png"
DOG_RUN_SHEET = "assets/level_2/dog/dog_run_8dir.png"
CAPTURE_EFFECT_ART = "assets/level_2/dog/dog_caught_effect.png"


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
    doors: tuple = ()
    dog_exit_zone: pg.Rect | None = None


PARKING_ROOMS = (
    RoomZone("generator", pg.Rect(33, 180, 151, 166), pg.Rect(33, 180, 178, 166)),
    RoomZone("caged_storage", pg.Rect(33, 369, 162, 154), pg.Rect(33, 369, 188, 154)),
    RoomZone("janitor", pg.Rect(33, 539, 162, 162), pg.Rect(33, 539, 188, 162)),
    RoomZone("box_storage", pg.Rect(1143, 180, 168, 159), pg.Rect(1118, 180, 193, 159)),
    RoomZone("breakroom", pg.Rect(1143, 355, 168, 170), pg.Rect(1118, 355, 193, 170)),
    RoomZone("senate_entrance", pg.Rect(1143, 543, 168, 158), pg.Rect(1118, 543, 193, 158)),
)


# Archive geometry is measured on the 1000 x 563 map preview, then scaled to world pixels.
ARCHIVE_SIZE = (1600, 900)
ARCHIVE_SPAWN = (800, 718)
ARCHIVE_EXIT = (800, 192)
ARCHIVIST_SHEETS = tuple(f"assets/level_3/archivist/archivist_{clip}_8dir.png"
                         for clip in ("idle", "walk", "run"))


def archive_point(point):
    return tuple(round(value * 1.6) for value in point)


def archive_rect(bounds):
    left, top, right, bottom = archive_point(bounds)
    return left, top, right - left, bottom - top


@dataclass(frozen=True)
class ArchiveDoor:
    side: int
    x: int
    top: int
    bottom: int

    @property
    def barrier(self):
        return archive_rect((self.x - 6, self.top, self.x + 6, self.bottom))

    @property
    def hinge(self):
        return archive_point((self.x, self.bottom))

    @property
    def closed_bounds(self):
        return self.barrier


ARCHIVE_DOORS = (
    ArchiveDoor(-1, 195, 181, 237), ArchiveDoor(-1, 208, 290, 340), ArchiveDoor(-1, 196, 419, 475),
    ArchiveDoor(1, 802, 181, 237), ArchiveDoor(1, 788, 290, 340), ArchiveDoor(1, 801, 419, 475),
)
ARCHIVE_ROOMS = tuple(
    RoomZone(name, pg.Rect(archive_rect(bounds)), pg.Rect(archive_rect(bounds)).union(door.barrier))
    for (name, bounds), door in zip((
        ("Conference Room", (22, 135, 189, 249)), ("Globe Study", (22, 263, 202, 371)),
        ("File Storage", (22, 385, 190, 513)), ("Lounge", (809, 135, 979, 249)),
        ("Kids Reading Corner", (794, 263, 979, 371)), ("Archive Stacks", (808, 385, 979, 513)),
    ), ARCHIVE_DOORS)
)
ARCHIVE_WALLS = tuple(map(archive_rect, (
    (0, 0, 1000, 109), (0, 109, 365, 134), (632, 109, 1000, 134),
    (0, 134, 22, 563), (979, 134, 1000, 563), (22, 515, 979, 563),
    (22, 249, 211, 263), (22, 371, 211, 385), (789, 249, 979, 263), (789, 371, 979, 385),
    (189, 134, 201, 181), (189, 237, 201, 249), (202, 263, 214, 290), (202, 340, 214, 371),
    (190, 385, 202, 419), (190, 475, 202, 515), (796, 134, 808, 181), (796, 237, 808, 249),
    (782, 263, 794, 290), (782, 340, 794, 371), (795, 385, 807, 419), (795, 475, 807, 515),
    (376, 469, 456, 515), (543, 469, 625, 515), (456, 465, 543, 515),
)))
ARCHIVE_FURNITURE = tuple(map(archive_rect, (
    # Shelf fronts, cart wheels, and the wall-height aisle dividers.
    *((265, y, 376, y + 27) for y in (177, 219, 263, 311)),
    *((624, y, 734, y + 27) for y in (177, 219, 263, 311)),
    (311, 362, 363, 385), (635, 362, 688, 385),
    (397, 175, 414, 385), (586, 175, 604, 385),
    (429, 139, 455, 171), (546, 139, 571, 171),
    (387, 373, 413, 400), (587, 373, 613, 400),
    (425, 200, 479, 268), (520, 200, 575, 268),
    (422, 300, 479, 376), (521, 300, 577, 376), (455, 403, 544, 435),
    (234, 443, 269, 489), (279, 443, 350, 489), (361, 443, 395, 479),
    (609, 443, 643, 479), (653, 443, 724, 489), (735, 443, 768, 489),
    (294, 485, 334, 511), (672, 485, 709, 511),
    # Furniture inside the six side rooms.
    (42, 205, 159, 234), (150, 154, 175, 205),
    (30, 298, 82, 336), (88, 323, 140, 363), (142, 295, 189, 332), (28, 344, 62, 366),
    (25, 439, 147, 501), (150, 437, 170, 493),
    (817, 151, 851, 201), (849, 196, 963, 234),
    (810, 295, 914, 320), (846, 346, 923, 369), (941, 278, 971, 335),
    (832, 415, 864, 483), (884, 415, 917, 483), (939, 415, 969, 483), (865, 478, 905, 504),
)))
ARCHIVE_PAGES = {f"page_{index:02d}": archive_point(point) for index, point in enumerate((
    (116, 177), (153, 348), (104, 510), (900, 173), (949, 352), (922, 497), (251, 247), (748, 296),
), 1)}

LEVEL_CONFIGS = {
    "senate_hall": LevelConfig(
        level_id="senate_hall",
        title="Senate Hall",
        map_path="ENVIRONMENT/SENATE HALLWAY/Senate_Hallway_Playable.png",
        size=SIZE,
        spawn=SPAWN,
        exit=EXIT,
        exit_radius=53,
        show_door_art=False,
        pages=PAGES,
        walls=WALLS,
        furniture=FURNITURE,
        guards=(),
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
    "records_archive": LevelConfig(
        level_id="records_archive", title="Records Archive",
        map_path="assets/level_3/records_archive_map.png", size=ARCHIVE_SIZE,
        spawn=ARCHIVE_SPAWN, exit=ARCHIVE_EXIT, exit_radius=55, show_door_art=False,
        pages=ARCHIVE_PAGES, walls=ARCHIVE_WALLS, furniture=ARCHIVE_FURNITURE,
        guards=(
            GuardPlan(archive_point((233, 171)), tuple(map(archive_point, ((233, 171), (233, 394)))),
                      lane_x=373, lane_dot_ys=tuple(round(y * 1.6) for y in range(170, 395, 17))),
            GuardPlan(archive_point((500, 163)), tuple(map(archive_point, ((500, 163), (500, 374)))),
                      kind="dog", lane_x=800, lane_dot_ys=tuple(round(y * 1.6) for y in range(166, 380, 17))),
            GuardPlan(archive_point((765, 171)), tuple(map(archive_point, ((765, 171), (765, 394)))),
                      kind="archivist", lane_x=1224, lane_dot_ys=tuple(round(y * 1.6) for y in range(170, 395, 17))),
        ),
        rooms=ARCHIVE_ROOMS, doors=ARCHIVE_DOORS,
        return_hubs=tuple(map(archive_point, (
            (233, 147), (233, 410), (500, 148), (500, 389), (765, 147), (765, 410),
            *((door.x + offset, (door.top + door.bottom) // 2)
              for door in ARCHIVE_DOORS for offset in (-18, 18)),
        ))),
        dog_exit_zone=pg.Rect(archive_rect((457, 108, 543, 190))), background_color="#25201b",
    ),
}


def get_level(level_id="senate_hall"):
    return LEVEL_CONFIGS[level_id]
