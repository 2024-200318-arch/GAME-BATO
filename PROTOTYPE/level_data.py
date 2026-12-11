"""Native artwork geometry for the 1535 x 1024 Senate Hall."""
from dataclasses import dataclass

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

    @property
    def barrier(self):
        _, top, _, bottom = self.bounds
        x, _ = self.hinge
        return world_rect((x - 5, top, x + 5, bottom))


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
    Doorway("West Storage", (452, 161, 511, 244), (494, 161), -1),
    Doorway("Records Archive", (453, 440, 563, 535), (494, 440), -1),
    Doorway("Executive Office", (453, 759, 565, 853), (494, 759), -1),
    Doorway("Administrative Office", (1025, 161, 1082, 244), (1043, 161), 1),
    Doorway("Conference", (972, 440, 1083, 535), (1043, 440), 1),
    Doorway("Equipment Storage", (972, 759, 1083, 853), (1043, 759), 1),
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
    (481, 302, 562, 440), (481, 535, 542, 564), (481, 564, 564, 759),
    (481, 853, 505, 962),
    # East hallway wall.
    (1030, 41, 1055, 161), (1020, 244, 1055, 276), (991, 276, 1055, 302),
    (973, 302, 1055, 440), (992, 535, 1055, 564), (972, 564, 1055, 759),
    (1030, 853, 1055, 962),
    # Base of the projection below the middle and lower wall faces.
    (507, 514, 563, 535), (973, 514, 1028, 535),
)))

FURNITURE = tuple(map(world_rect, (
    # Storage.
    (49, 109, 179, 198), (49, 230, 101, 258), (198, 130, 264, 173), (382, 113, 457, 166),
    # Records. The right-hand shelving was replaced by a short cupboard.
    (41, 423, 87, 604), (84, 398, 106, 483), (109, 575, 156, 604),
    (135, 340, 208, 394), (216, 435, 270, 603), (268, 400, 285, 473),
    (303, 341, 391, 394), (403, 372, 458, 408),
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
    (1115, 774, 1218, 852), (1218, 762, 1317, 804), (1334, 787, 1376, 825),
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
    (48, 61, 180, 198), (401, 335, 462, 408), (303, 311, 392, 394),
    (124, 823, 271, 910), (1115, 686, 1218, 852), (1380, 695, 1479, 829),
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
    Foreground(((481, 244), (505, 244), (562, 297), (562, 440), (481, 440)), 440),
    Foreground(((481, 535), (505, 535), (564, 561), (564, 759), (481, 759)), 759),
    Foreground(((1030, 244), (1055, 244), (1055, 440), (973, 440), (974, 297)), 440),
    Foreground(((1030, 535), (1055, 535), (1055, 759), (972, 759), (972, 561)), 759),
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
