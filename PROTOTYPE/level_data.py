"""Senate Hall coordinates in the 1133 × 850 scaled artwork."""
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
WALK_SPEED = 154
RUN_SPEED = 252
MAX_SPRINT_DURATION = 4.0
SPRINT_COOLDOWN_PER_SECOND = 1.0
PATROL_SPEED = 82
CHASE_SPEED = 135
VISION_ANGLE = 65
VISION_DISTANCE = 180
SUSPICION_SECONDS = .8
LOST_SIGHT_SECONDS = 3
VISION_STYLES = {
    "patrol": ("patrol_green.png", (104, 238, 62, 78)),
    "suspicious": ("suspicious_yellow.png", (255, 212, 45, 78)),
    "chase": ("alert_red.png", (255, 65, 55, 78)),
}
