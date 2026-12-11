"""Artwork-backed menus and pause overlay."""
from bisect import bisect_right
from functools import lru_cache
import math

import pygame as pg

from assets import fitted, opaque_surface
from gameplay import AMBER, CREAM, HEIGHT, INK, TEAL, WIDTH, label
from results_art import blit_alpha

CANVAS = pg.Rect(0, 0, WIDTH, HEIGHT)
CONFIRM = (pg.K_RETURN, pg.K_SPACE, pg.K_KP_ENTER)
LEVELS = ("Senate Hall", "Parking Lot", "Records Archive", "Committee Wing", "Service Exit")
TITLE_BG = "assets/title_bg.png"
PLAY_BUTTON = "assets/play_button.png"
SCARED_SHEET = "assets/player_scared_sheet.png"
MAP_BG = "assets/level_select/map_bg.png"
LEVEL_BACK_BUTTON = "assets/level_select/back_button.png"
LEVEL_NODE_ICONS = "assets/level_select/node_icons.png"
LEVEL_NODE_STAR = "assets/level_select/node_star.png"
LEVEL_NODE_LOCK = "assets/level_select/node_lock.png"
LEVEL_CRAWL_SHEET = "assets/level_select/character_crawl_sheet.png"
STORY_PANELS = {
    "senate_hall": tuple(f"assets/story/level_1/panel_{index}.png" for index in range(1, 5)),
    "parking_lot": tuple(f"assets/story/level_2/panel_{index}.png" for index in range(1, 7)),
    "records_archive": tuple(f"assets/story/level_3/panel_{index}.png" for index in range(1, 9)),
    "records_archive_outro": tuple(f"assets/story/level_3_outro/panel_{index}.png" for index in range(1, 7)),
}
LETTERBOX_FILL = "#080d0e"
SCARED_FRAME_COUNT = 4
SCARED_FRAME_SECONDS = 0.10
CRAWL_FRAME_COUNT = 4
CRAWL_FRAME_SECONDS = 0.09
CRAWL_SPEED = 185.0
LOCKED_SHAKE_SECONDS = 0.42
STORY_SLIDE_SECONDS = 0.38
STORY_FG_ANGLES = (-1.8, 1.6, -1.5, 1.7)
STORY_STACK_SLOTS = (
    ((238, 194), 2.1, 0.74, 214),
    ((212, 178), -2.2, 0.70, 196),
    ((188, 162), 1.7, 0.66, 178),
    ((174, 151), -1.9, 0.62, 164),
    ((165, 142), 1.8, 0.58, 152),
)
# Proportions measured from the 16:9 title layout reference (1024x576).
PLAY_ART_BOX = (105 / 1024, 388 / 576, 418 / 1024, 140 / 576)
PLAY_HIT_INSET = (0.0752, 0.0978, 0.8362, 0.8857)
SCARED_CHAR_BOX = (616 / 1024, 152 / 576, 255 / 1024, 340 / 576)
# Proportions measured from the 16:9 level-select map artwork (1672x941).
SELECT_BACK_BOX = (19 / 1672, 17 / 941, 108 / 1672, 80 / 941)
SELECT_NODE_CENTERS = (
    (295 / 1672, 501 / 941),
    (365 / 1672, 683 / 941),
    (757 / 1672, 453 / 941),
    (1043 / 1672, 613 / 941),
    (1430 / 1672, 606 / 941),
)
SELECT_PILL_BOXES = (
    (348 / 1672, 476 / 941, 252 / 1672, 54 / 941),
    (264 / 1672, 728 / 941, 265 / 1672, 54 / 941),
    (587 / 1672, 494 / 941, 307 / 1672, 48 / 941),
    (918 / 1672, 659 / 941, 264 / 1672, 46 / 941),
    (1337 / 1672, 649 / 941, 226 / 1672, 50 / 941),
)
# Golden pathway control points connecting Node 1 -> Node 2 -> Node 3 -> Node 4 -> Node 5.
SELECT_PATH_WAYPOINTS = (
    (0.1764, 0.5324),
    (0.1915, 0.5950),
    (0.1810, 0.6620),
    (0.1765, 0.6920),
    (0.1860, 0.7200),
    (0.2183, 0.7258),
    (0.2580, 0.7250),
    (0.2880, 0.7030),
    (0.3250, 0.6520),
    (0.3620, 0.5574),
    (0.4157, 0.4879),
    (0.4528, 0.4814),
    (0.4964, 0.4890),
    (0.5502, 0.5330),
    (0.5772, 0.6306),
    (0.6238, 0.6514),
    (0.6650, 0.6780),
    (0.7250, 0.6985),
    (0.7790, 0.6580),
    (0.8194, 0.6377),
    (0.8553, 0.6440),
)
# Per-node resting waypoint index along the golden pathway adjacent to each node badge.
SELECT_NODE_PERCHES = (2, 7, 10, 14, 19)


def proportional_rect(bounds, proportions):
    x, y, width, height = proportions
    return pg.Rect(
        round(bounds.x + bounds.width * x),
        round(bounds.y + bounds.height * y),
        max(1, round(bounds.width * width)),
        max(1, round(bounds.height * height)),
    )


def slice_scared_frames(sheet, target_size):
    """Slice the horizontal 4-frame sheet and keep the character's feet planted."""
    sheet_width, sheet_height = sheet.get_size()
    frame_width = max(1, sheet_width // SCARED_FRAME_COUNT)
    foot_top = round(sheet_height * 0.85)
    foot_band_height = max(1, sheet_height - foot_top)
    frames = []
    for index in range(SCARED_FRAME_COUNT):
        raw = sheet.subsurface((index * frame_width, 0, frame_width, sheet_height)).copy()
        if index > 0:
            # Clear any 1-2 px motion-line bleed across the left slice boundary.
            raw.fill((0, 0, 0, 0), (0, 0, 2, sheet_height))
        foot_bounds = raw.subsurface((0, foot_top, frame_width, foot_band_height)).get_bounding_rect(min_alpha=180)
        shift_x = (frame_width // 2 - foot_bounds.centerx) if foot_bounds.width else 0
        aligned = pg.Surface((frame_width, sheet_height), pg.SRCALPHA)
        aligned.blit(raw, (shift_x, 0))
        frames.append(pg.transform.smoothscale(aligned, target_size).convert_alpha())
    return tuple(frames)


def opaque_scaled(image, size):
    surface = opaque_surface(size)
    surface.blit(pg.transform.smoothscale(image, size), (0, 0))
    return surface


@lru_cache(maxsize=4)
def build_landing_art(bg_image, button_image, scared_sheet, canvas_size):
    canvas_rect = pg.Rect((0, 0), canvas_size)
    picture = fitted(bg_image, canvas_rect) if bg_image is not None else canvas_rect.copy()
    picture.center = canvas_rect.center
    background = opaque_scaled(bg_image, picture.size) if bg_image is not None else None

    play_box = proportional_rect(picture, PLAY_ART_BOX)
    if button_image is not None:
        button_height = play_box.height
        button_width = max(1, round(button_image.get_width() * button_height / button_image.get_height()))
        play_box.width = button_width
        play_idle = pg.transform.smoothscale(button_image, play_box.size).convert_alpha()
        play_active = play_idle.copy()
        play_active.fill((18, 14, 8), special_flags=pg.BLEND_RGB_ADD)
    else:
        play_idle = play_active = None

    hitbox = proportional_rect(play_box, PLAY_HIT_INSET)

    char_box = proportional_rect(picture, SCARED_CHAR_BOX)
    if scared_sheet is not None:
        frame_width = max(1, scared_sheet.get_width() // SCARED_FRAME_COUNT)
        char_height = char_box.height
        char_width = max(1, round(frame_width * char_height / scared_sheet.get_height()))
        char_center_x = char_box.centerx
        char_box.width = char_width
        char_box.centerx = char_center_x
        scared_frames = slice_scared_frames(scared_sheet, char_box.size)
    else:
        scared_frames = ()

    return picture, background, play_box, hitbox, play_idle, play_active, char_box, scared_frames


def radial_halo(radius, color, peak_alpha=110):
    surface = pg.Surface((radius * 2 + 1, radius * 2 + 1), pg.SRCALPHA)
    for r in range(radius, 0, -2):
        alpha = round(peak_alpha * (1.0 - r / radius) ** 1.45)
        pg.draw.circle(surface, (*color, alpha), (radius, radius), r)
    return surface


def tint_unlocked_padlock(lock_icon):
    """Create the warm golden unlocked/active-target padlock matching the map mockup."""
    width, height = lock_icon.get_size()
    golden = pg.Surface((width, height), pg.SRCALPHA)
    for y in range(height):
        for x in range(width):
            color = lock_icon.get_at((x, y))
            if color.a == 0:
                continue
            lum = (0.299 * color.r + 0.587 * color.g + 0.114 * color.b) / 255.0
            if lum < 0.08:
                mapped = (min(255, int(color.r + 42)), min(255, int(color.g + 20)), 4, color.a)
            elif lum < 0.35:
                t = (lum - 0.08) / 0.27
                mapped = (int(158 + 48 * t), int(95 + 38 * t), int(12 + 12 * t), color.a)
            elif lum < 0.80:
                t = (lum - 0.35) / 0.45
                mapped = (int(245 + 10 * t), int(212 + 34 * t), int(108 + 75 * t), color.a)
            else:
                t = (lum - 0.80) / 0.20
                mapped = (255, int(202 + 42 * t), int(62 + 80 * t), color.a)
            golden.set_at((x, y), mapped)
    return golden


def slice_crawl_frames(sheet, target_height):
    """Extract the 4 crawl poses, head-centered horizontally and floor-aligned vertically."""
    sheet_width, sheet_height = sheet.get_size()
    non_empty = [
        any(sheet.get_at((x, y)).a > 16 for y in range(0, sheet_height, 2))
        for x in range(sheet_width)
    ]
    spans = []
    in_span = False
    span_start = 0
    for x, occupied in enumerate(non_empty):
        if occupied and not in_span:
            in_span, span_start = True, x
        elif not occupied and in_span:
            in_span = False
            spans.append((span_start, x - span_start))
    if in_span:
        spans.append((span_start, sheet_width - span_start))
    if len(spans) != CRAWL_FRAME_COUNT:
        step = max(1, sheet_width // CRAWL_FRAME_COUNT)
        spans = [(i * step, step) for i in range(CRAWL_FRAME_COUNT)]

    trimmed = []
    max_left = max_right = max_height = 1
    for sx, sw in spans:
        sub = sheet.subsurface((sx, 0, sw, sheet_height))
        bounds = sub.get_bounding_rect(min_alpha=16)
        pose = sub.subsurface(bounds).copy() if bounds.width and bounds.height else sub.copy()
        head_band = pose.subsurface((0, 0, pose.get_width(), max(1, round(pose.get_height() * 0.38))))
        head_bounds = head_band.get_bounding_rect(min_alpha=180)
        head_x = head_bounds.centerx if head_bounds.width else pose.get_width() // 2
        trimmed.append((pose, head_x))
        max_left = max(max_left, head_x)
        max_right = max(max_right, pose.get_width() - head_x)
        max_height = max(max_height, pose.get_height())

    half_width = max(max_left, max_right)
    frame_width, frame_height = half_width * 2, max_height
    target_width = max(1, round(frame_width * target_height / frame_height))
    right_frames = []
    left_frames = []
    for pose, head_x in trimmed:
        aligned = pg.Surface((frame_width, frame_height), pg.SRCALPHA)
        aligned.blit(pose, (half_width - head_x, frame_height - pose.get_height()))
        scaled_right = pg.transform.smoothscale(aligned, (target_width, target_height)).convert_alpha()
        scaled_left = pg.transform.flip(scaled_right, True, False).convert_alpha()
        right_frames.append(scaled_right)
        left_frames.append(scaled_left)
    return tuple(right_frames), tuple(left_frames)


def build_pathway_spline(picture, steps_per_span=20):
    """Evaluate a Catmull-Rom cubic spline with arc-length parameterization along the golden pathway."""
    points = [(picture.x + picture.width * x, picture.y + picture.height * y) for x, y in SELECT_PATH_WAYPOINTS]
    extended = [points[0], *points, points[-1]]
    samples = []
    waypoint_indices = {}
    for index in range(len(points) - 1):
        waypoint_indices[index] = len(samples)
        p0, p1, p2, p3 = extended[index], extended[index + 1], extended[index + 2], extended[index + 3]
        for step in range(steps_per_span):
            t = step / steps_per_span
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2.0 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2.0 * p0[0] - 5.0 * p1[0] + 4.0 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3.0 * p1[0] - 3.0 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2.0 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2.0 * p0[1] - 5.0 * p1[1] + 4.0 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3.0 * p1[1] - 3.0 * p2[1] + p3[1]) * t3
            )
            samples.append((x, y))
    waypoint_indices[len(points) - 1] = len(samples)
    samples.append(points[-1])

    distances = [0.0]
    for (x0, y0), (x1, y1) in zip(samples, samples[1:]):
        distances.append(distances[-1] + math.hypot(x1 - x0, y1 - y0))
    perch_distances = tuple(distances[waypoint_indices[wp]] for wp in SELECT_NODE_PERCHES)
    return tuple(samples), tuple(distances), perch_distances


def sample_pathway(samples, distances, arc_s):
    if not samples:
        return (0.0, 0.0), (1.0, 0.0)
    clamped = max(0.0, min(distances[-1], arc_s))
    hi = min(len(distances) - 1, max(1, bisect_right(distances, clamped)))
    lo = hi - 1
    d0, d1 = distances[lo], distances[hi]
    span = d1 - d0
    t = (clamped - d0) / span if span > 1e-6 else 0.0
    x0, y0 = samples[lo]
    x1, y1 = samples[hi]
    position = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    tangent = (dx / length, dy / length) if length > 1e-6 else (1.0, 0.0)
    return position, tangent


def trim_icon(surface):
    if surface is None:
        return None
    bounds = surface.get_bounding_rect(min_alpha=16)
    return surface.subsurface(bounds).copy() if bounds.width and bounds.height else surface.copy()


@lru_cache(maxsize=4)
def build_select_art(map_image, back_image, node_icons, star_fallback, lock_fallback, crawl_sheet, canvas_size):
    canvas_rect = pg.Rect((0, 0), canvas_size)
    picture = fitted(map_image, canvas_rect) if map_image is not None else canvas_rect.copy()
    picture.center = canvas_rect.center
    background = opaque_scaled(map_image, picture.size) if map_image is not None else None

    back_rect = proportional_rect(picture, SELECT_BACK_BOX)
    back_trimmed = trim_icon(back_image)
    if back_trimmed is not None:
        back_idle = pg.transform.smoothscale(back_trimmed, back_rect.size).convert_alpha()
        bright = back_idle.copy()
        bright.fill((22, 18, 10), special_flags=pg.BLEND_RGB_ADD)
        back_hover = pg.transform.smoothscale(
            bright,
            (round(back_rect.width * 1.07), round(back_rect.height * 1.07)),
        ).convert_alpha()
    else:
        back_idle = back_hover = None

    node_diameter = max(24, round(picture.height * (112 / 941)))
    if node_icons is not None:
        nw, nh = node_icons.get_size()
        star_source = trim_icon(node_icons.subsurface((0, 0, nw // 2, nh)))
        lock_source = trim_icon(node_icons.subsurface((nw // 2, 0, nw - nw // 2, nh)))
    else:
        star_source = trim_icon(star_fallback)
        lock_source = trim_icon(lock_fallback)

    def make_node_pair(source):
        if source is None:
            return None, None
        normal = pg.transform.smoothscale(source, (node_diameter, node_diameter)).convert_alpha()
        bright = normal.copy()
        bright.fill((22, 17, 8), special_flags=pg.BLEND_RGB_ADD)
        hover_size = round(node_diameter * 1.08)
        hovered = pg.transform.smoothscale(bright, (hover_size, hover_size)).convert_alpha()
        return normal, hovered

    star_pair = make_node_pair(star_source)
    lock_pair = make_node_pair(lock_source)
    if lock_pair[0] is not None:
        gold_normal = tint_unlocked_padlock(lock_pair[0])
        gold_bright = gold_normal.copy()
        gold_bright.fill((22, 17, 8), special_flags=pg.BLEND_RGB_ADD)
        hover_size = round(node_diameter * 1.08)
        gold_hover = pg.transform.smoothscale(gold_bright, (hover_size, hover_size)).convert_alpha()
        unlocked_lock_pair = (gold_normal, gold_hover)
    else:
        unlocked_lock_pair = (None, None)

    hit_size = node_diameter + 6
    node_rects = tuple(
        pg.Rect(
            round(picture.x + picture.width * cx - hit_size / 2),
            round(picture.y + picture.height * cy - hit_size / 2),
            hit_size,
            hit_size,
        )
        for cx, cy in SELECT_NODE_CENTERS
    )
    pill_rects = tuple(proportional_rect(picture, box) for box in SELECT_PILL_BOXES)

    crawl_height = max(24, round(picture.height * (94 / 941)))
    if crawl_sheet is not None:
        crawl_right, crawl_left = slice_crawl_frames(crawl_sheet, crawl_height)
        shadow_width = max(16, crawl_right[0].get_width() - 14)
    else:
        crawl_right = crawl_left = ()
        shadow_width = 44

    char_shadow = pg.Surface((shadow_width, 12), pg.SRCALPHA)
    pg.draw.ellipse(char_shadow, (22, 14, 5, 115), char_shadow.get_rect())

    unlocked_glow = radial_halo(round(node_diameter * 0.78), (255, 198, 58), 115)
    hover_glow = radial_halo(round(node_diameter * 0.94), (255, 218, 98), 155)
    back_glow = radial_halo(round(max(back_rect.width, back_rect.height) * 0.72), (255, 210, 92), 130)
    spline = build_pathway_spline(picture)

    return {
        "picture": picture,
        "background": background,
        "back_rect": back_rect,
        "back_idle": back_idle,
        "back_hover": back_hover,
        "back_glow": back_glow,
        "node_rects": node_rects,
        "pill_rects": pill_rects,
        "star_pair": star_pair,
        "lock_pair": lock_pair,
        "unlocked_lock_pair": unlocked_lock_pair,
        "unlocked_glow": unlocked_glow,
        "hover_glow": hover_glow,
        "crawl_right": crawl_right,
        "crawl_left": crawl_left,
        "char_shadow": char_shadow,
        "spline": spline,
    }


def make_polka_backdrop(size):
    """Procedurally render the vibrant lime-green comic polka-dot background."""
    width, height = size
    hi_w, hi_h = width * 2, height * 2
    hi = opaque_surface((hi_w, hi_h))
    hi.fill((120, 170, 2))
    cx, cy = hi_w // 2, hi_h // 2
    max_radius = max(1, int(math.hypot(cx, cy)))
    for radius in range(max_radius, 0, -24):
        t = 1.0 - radius / max_radius
        shade_color = (
            round(116 + 22 * (t ** 1.3)),
            round(166 + 24 * (t ** 1.3)),
            round(2 + 4 * t),
        )
        pg.draw.circle(hi, shade_color, (cx, cy), radius)

    pitch_x, pitch_y, dot_radius = 52, 46, 13
    dots = pg.Surface((hi_w, hi_h), pg.SRCALPHA)
    row = 0
    for y in range(-pitch_y, hi_h + pitch_y, pitch_y):
        offset = (pitch_x // 2) if (row % 2) else 0
        for x in range(-pitch_x + offset, hi_w + pitch_x, pitch_x):
            pg.draw.circle(dots, (154, 208, 12, 152), (x, y), dot_radius)
        row += 1
    hi.blit(dots, (0, 0))
    return opaque_scaled(hi, size)


def make_polaroid_card(panel_image, inner_size):
    """Wrap a 4:3 story panel in a crisp 2x polaroid border, dark ink outline, and drop shadow."""
    inner_w, inner_h = inner_size
    border = 13
    outline = 3
    shadow_pad = 16
    card_w = inner_w + 2 * (border + outline)
    card_h = inner_h + 2 * (border + outline)
    total_w = card_w + shadow_pad
    total_h = card_h + shadow_pad

    hi = pg.Surface((total_w * 2, total_h * 2), pg.SRCALPHA)
    for expand, alpha in ((10, 26), (6, 44), (2, 68)):
        shadow_rect = pg.Rect(
            (12 - expand) * 2,
            (14 - expand) * 2,
            (card_w + expand * 2) * 2,
            (card_h + expand * 2) * 2,
        )
        pg.draw.rect(hi, (18, 30, 8, alpha), shadow_rect, border_radius=8)

    frame_rect = pg.Rect(4, 4, card_w * 2, card_h * 2)
    pg.draw.rect(hi, (16, 20, 16), frame_rect, border_radius=5)
    white_rect = frame_rect.inflate(-outline * 4, -outline * 4)
    pg.draw.rect(hi, (252, 252, 249), white_rect, border_radius=3)

    art_rect = white_rect.inflate(-border * 4, -border * 4)
    if panel_image is not None:
        scaled = pg.transform.smoothscale(panel_image, art_rect.size)
        hi.blit(scaled, art_rect)
    else:
        pg.draw.rect(hi, (26, 44, 46), art_rect)
    pg.draw.rect(hi, (24, 28, 24), art_rect.inflate(2, 2), 2)
    return hi


def dim_card_surface(surface, rgb_factor):
    if rgb_factor >= 255:
        return surface
    dimmed = surface.copy()
    dimmed.fill((rgb_factor, rgb_factor, rgb_factor, 255), special_flags=pg.BLEND_RGBA_MULT)
    return dimmed


def story_panel_angle(index):
    return STORY_FG_ANGLES[index % len(STORY_FG_ANGLES)]


@lru_cache(maxsize=len(STORY_PANELS))
def build_story_art(panel_images, canvas_size, *, stack_limit=len(STORY_STACK_SLOTS)):
    canvas_rect = pg.Rect((0, 0), canvas_size)
    picture = pg.Rect(0, 0, 1920, 1080).fit(canvas_rect)
    picture.center = canvas_rect.center
    backdrop = make_polka_backdrop(picture.size)

    inner_h = max(120, round(picture.height * (388 / 540)))
    inner_w = max(160, round(inner_h * 4 / 3))
    cards_2x = tuple(make_polaroid_card(image, (inner_w, inner_h)) for image in panel_images)
    foreground_cards = tuple(
        pg.transform.rotozoom(card, story_panel_angle(idx), 0.5).convert_alpha()
        for idx, card in enumerate(cards_2x)
    )
    stack_slots = STORY_STACK_SLOTS[:min(len(cards_2x) - 1, stack_limit)]
    stacked_cards = []
    for idx, card in enumerate(cards_2x):
        per_depth = []
        for (_, base_angle, scale, rgb_mult) in stack_slots:
            angle = base_angle if (idx % 2 == 0) else -base_angle
            rotated = pg.transform.rotozoom(card, angle, 0.5 * scale).convert_alpha()
            per_depth.append(dim_card_surface(rotated, rgb_mult))
        stacked_cards.append(tuple(per_depth))

    skip_rect = pg.Rect(picture.right - 168, picture.bottom - 42, 148, 34)
    back_rect = pg.Rect(picture.x + 20, picture.bottom - 42, 98, 34)
    return {
        "picture": picture,
        "backdrop": backdrop,
        "cards_2x": cards_2x,
        "foreground_cards": foreground_cards,
        "stacked_cards": tuple(stacked_cards),
        "stack_slots": stack_slots,
        "skip_rect": skip_rect,
        "back_rect": back_rect,
    }


def shade(screen, opacity, rect=CANVAS):
    overlay = pg.Surface(rect.size, pg.SRCALPHA)
    overlay.fill((9, 22, 24, opacity))
    screen.blit(overlay, rect)


class Menu:
    def __init__(self, app, name, hall=None):
        self.app, self.name, self.hall = app, name, hall
        self.is_story = name in ("story", "outro")
        self.index = 0
        self.hovered = None
        self.keyboard_focused = name == "pause"
        self.elapsed = 0.0
        self.button_phase = 0.0
        self.feedback = ""
        self.feedback_time = 0
        self.landing_art = None
        self.select_art = None
        self.story_art = None
        self.story_step = 0
        self.story_slide = 0.0
        self.story_focus = None
        self.current_node = 0
        self.char_s = 0.0
        self.crawling_to = None
        self.crawl_start_s = 0.0
        self.crawl_target_s = 0.0
        self.crawl_elapsed = 0.0
        self.crawl_duration = 0.0
        self.crawl_open_on_arrival = False
        self.crawl_facing_left = False
        self.node_shakes = [0.0] * len(LEVELS)

        if name == "landing":
            self.landing_art = build_landing_art(
                app.art.load(TITLE_BG),
                app.art.load(PLAY_BUTTON),
                app.art.load(SCARED_SHEET),
                CANVAS.size,
            )
            self.picture = self.landing_art[0]
            self.art = None
        elif name == "select":
            node_icons = app.art.load(LEVEL_NODE_ICONS)
            star_fallback = app.art.load(LEVEL_NODE_STAR) if node_icons is None else None
            lock_fallback = app.art.load(LEVEL_NODE_LOCK) if node_icons is None else None
            self.select_art = build_select_art(
                app.art.load(MAP_BG),
                app.art.load(LEVEL_BACK_BUTTON),
                node_icons,
                star_fallback,
                lock_fallback,
                app.art.load(LEVEL_CRAWL_SHEET),
                CANVAS.size,
            )
            self.picture = self.select_art["picture"]
            self.char_s = self.select_art["spline"][2][self.current_node]
            self.art = None
        elif self.is_story:
            self.story_level_id = app.current_level
            self.story_destination = "select" if name == "outro" else "gameplay"
            story_id = "records_archive_outro" if name == "outro" else self.story_level_id
            self.story_art = build_story_art(
                tuple(app.art.load(path) for path in STORY_PANELS[story_id]),
                CANVAS.size,
                stack_limit=4 if self.story_level_id == "records_archive" else len(STORY_STACK_SLOTS),
            )
            self.picture = self.story_art["picture"]
            self.art = None
        else:
            self.art = None
            self.picture = None
        self.buttons = self.layout()

    @property
    def play_button_active(self):
        return self.hovered == 0 or self.keyboard_focused

    @property
    def traversing(self):
        return self.crawling_to is not None and self.crawl_elapsed > 0.0

    def is_level_unlocked(self, level_index):
        return (level_index == 0 or (level_index == 1 and self.app.completed)
                or (level_index == 2 and self.app.progress.parking_completed))

    def artwork_rect(self, proportions):
        x, y, width, height = proportions
        p = self.picture
        return pg.Rect(round(p.x + p.width * x), round(p.y + p.height * y),
                       round(p.width * width), round(p.height * height))

    def layout(self):
        if self.name == "landing":
            return [("Play", "select", self.landing_art[3].copy())]
        if self.name == "select":
            node_rects = self.select_art["node_rects"]
            back_rect = self.select_art["back_rect"]
            return [(name, i, rect.copy()) for i, (name, rect) in enumerate(zip(LEVELS, node_rects))] + [
                ("Back", "landing", back_rect.copy())
            ]
        if self.is_story:
            return [
                ("Skip Story", self.story_destination, self.story_art["skip_rect"].copy()),
                ("Back", "select", self.story_art["back_rect"].copy()),
            ]
        if self.name == "pause":
            return self.app.hud_art.pause.buttons
        return [("Close Bag", "resume", pg.Rect(300, 464, 360, 44))]

    def trigger_locked_feedback(self, level_index):
        if 0 <= level_index < len(self.node_shakes):
            self.node_shakes[level_index] = LOCKED_SHAKE_SECONDS
        self.feedback = (f"{LEVELS[level_index]}: Coming Soon" if level_index >= 3
                         else "Complete the previous level first.")
        self.feedback_time = 2.8

    def start_crawl(self, target_node, *, open_on_arrival):
        perch_distances = self.select_art["spline"][2]
        target_s = perch_distances[target_node]
        distance = abs(target_s - self.char_s)
        if distance < 1.5:
            self.current_node = target_node
            self.char_s = target_s
            self.crawling_to = None
            self.crawl_elapsed = 0.0
            self.crawl_open_on_arrival = False
            self.crawl_facing_left = False
            if open_on_arrival:
                self.open_unlocked_level(target_node)
            return
        self.crawling_to = target_node
        self.crawl_start_s = self.char_s
        self.crawl_target_s = target_s
        self.crawl_elapsed = 0.0
        self.crawl_duration = max(0.18, distance / CRAWL_SPEED)
        self.crawl_open_on_arrival = open_on_arrival
        self.crawl_facing_left = target_s < self.char_s

    def open_unlocked_level(self, level_index):
        if level_index == 0:
            self.app.show("story", "senate_hall")
        elif level_index == 1 and self.app.completed:
            self.app.show("story", "parking_lot")
        elif level_index == 2 and self.app.progress.parking_completed:
            self.app.show("story", "records_archive")

    def activate_select_node(self, level_index):
        if not self.is_level_unlocked(level_index):
            self.trigger_locked_feedback(level_index)
            return
        self.index = level_index
        perch_s = self.select_art["spline"][2][level_index]
        if abs(self.char_s - perch_s) < 1.5 and not self.traversing:
            self.crawling_to = None
            self.crawl_elapsed = 0.0
            self.current_node = level_index
            self.open_unlocked_level(level_index)
        else:
            self.start_crawl(level_index, open_on_arrival=True)

    def activate(self, index):
        action = self.buttons[index][1]
        if self.button_enabled(index):
            self.app.audio.play("ui_click")
        if action == "resume":
            self.app.resume(self.hall)
        elif action == "restart":
            self.app.restart_level()
        elif action == "quit_to_main_menu":
            self.app.quit_to_main_menu()
        elif self.name == "select" and isinstance(action, int):
            self.activate_select_node(action)
        elif self.is_story and action == "gameplay":
            if self.on_final_story_panel:
                self.advance_story()
            else:
                self.app.show("gameplay", self.story_level_id)
        elif action == 0:
            self.open_unlocked_level(action)
        elif isinstance(action, int):
            if action == 1 and self.app.completed:
                self.open_unlocked_level(action)
            else:
                self.feedback = "Complete the previous level first."
                self.feedback_time = 2.8
        else:
            self.app.show(action)

    def button_enabled(self, index):
        return (self.name != "select" or index == len(LEVELS)
                or self.is_level_unlocked(index))

    def hit_index(self, point):
        if point is None:
            return None
        if self.name == "pause":
            art = self.app.hud_art.pause
            rect, _ = art.entrance(self.elapsed)
            point = (art.rect.x + (point[0] - rect.x) * art.rect.width / rect.width,
                     art.rect.y + (point[1] - rect.y) * art.rect.height / rect.height)
        for index, (_, _, rect) in enumerate(self.buttons):
            if rect.collidepoint(point):
                return index
        if self.name == "select":
            for index, pill in enumerate(self.select_art["pill_rects"]):
                if pill.collidepoint(point):
                    return index
        return None

    def handle_select_key(self, key):
        if key in (pg.K_ESCAPE, pg.K_b):
            self.activate(len(LEVELS))
            return
        if key in CONFIRM:
            self.activate(self.index)
            return
        if key in (pg.K_LEFT, pg.K_RIGHT):
            base = self.current_node if self.index == len(LEVELS) else self.index
            candidate = base + (-1 if key == pg.K_LEFT else 1)
            if 0 <= candidate < len(LEVELS):
                if self.is_level_unlocked(candidate):
                    self.keyboard_focused = True
                    self.index = candidate
                    self.start_crawl(candidate, open_on_arrival=False)
                else:
                    self.trigger_locked_feedback(candidate)
            return
        if key in (pg.K_UP, pg.K_DOWN, pg.K_TAB):
            self.keyboard_focused = True
            back_index = len(LEVELS)
            if key == pg.K_UP or (key == pg.K_TAB and self.index != back_index):
                self.index = back_index
            else:
                self.index = self.current_node

    @property
    def on_final_story_panel(self):
        return self.story_step + 1 == len(self.story_art["foreground_cards"])

    def story_prompt(self):
        progress = f"({self.story_step + 1}/{len(self.story_art['foreground_cards'])})"
        if self.on_final_story_panel:
            if self.name == "outro":
                return f"Back to Level Select — Click or press Space {progress}"
            return f"Start Level — Click or press Space {progress}"
        return f"Click or press Space to continue {progress}"

    def advance_story(self):
        if self.story_slide < 1.0:
            self.story_slide = 1.0
            return
        if not self.on_final_story_panel:
            self.story_step += 1
            self.story_slide = 0.0
        else:
            self.app.show(self.story_destination, self.story_level_id)

    def handle_story_key(self, key):
        if key == pg.K_ESCAPE:
            self.activate(1)
            return
        if key == pg.K_s:
            self.activate(0)
            return
        if key == pg.K_RIGHT:
            self.story_focus = None
            self.keyboard_focused = False
            self.advance_story()
            return
        if key in CONFIRM:
            if self.keyboard_focused and self.story_focus is not None:
                self.activate(self.story_focus)
            else:
                self.advance_story()
            return
        if key in (pg.K_TAB, pg.K_LEFT, pg.K_UP, pg.K_DOWN):
            self.keyboard_focused = True
            if key == pg.K_TAB:
                order = (None, 0, 1)
                pos = order.index(self.story_focus) if self.story_focus in order else 0
                step = -1 if pg.key.get_mods() & pg.KMOD_SHIFT else 1
                self.story_focus = order[(pos + step) % len(order)]
            elif key == pg.K_UP:
                self.story_focus = None
            elif key == pg.K_DOWN:
                self.story_focus = 0 if self.story_focus is None else self.story_focus
            elif key == pg.K_LEFT:
                self.story_focus = 1 if self.story_focus != 1 else 0
            if self.story_focus is not None:
                self.index = self.story_focus
            else:
                self.keyboard_focused = False

    def handle(self, event, point):
        if self.hall is not None:
            previous_hover = self.hall.hud.hovered
            if self.hall.hud.handle_mouse(event, point, only=self.name):
                self.activate(0)
                return
            if event.type == pg.MOUSEMOTION and self.hall.hud.hovered and previous_hover != self.hall.hud.hovered:
                self.app.audio.play("ui_hover")
        if event.type in (pg.WINDOWLEAVE, pg.WINDOWFOCUSLOST):
            self.hovered = None
            return
        if self.name == "select" and self.traversing:
            if event.type == pg.MOUSEMOTION:
                self.hovered = self.hit_index(point)
            return
        if event.type == pg.MOUSEMOTION:
            hovered = self.hit_index(point)
            if hovered is not None:
                if hovered != self.hovered and self.button_enabled(hovered):
                    self.app.audio.play("ui_hover")
                if self.is_story:
                    self.index = hovered
                    self.story_focus = None
                elif self.name != "select" or hovered == len(LEVELS) or self.is_level_unlocked(hovered):
                    self.index = hovered
                self.keyboard_focused = False
            self.hovered = hovered
            return
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and point is not None:
            hit = self.hit_index(point)
            if hit is not None:
                self.activate(hit)
            elif self.is_story:
                self.story_focus = None
                self.keyboard_focused = False
                self.advance_story()
            return
        if event.type != pg.KEYDOWN:
            return
        key = event.key
        if self.name == "select":
            self.handle_select_key(key)
            return
        if self.is_story:
            self.handle_story_key(key)
            return
        if key in CONFIRM:
            self.activate(self.index)
        elif key == pg.K_ESCAPE:
            if self.name == "landing":
                self.app.running = False
            elif self.hall is not None:
                self.activate(0)
        elif (key in (pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT, pg.K_TAB)
              or self.name == "pause" and key in (pg.K_w, pg.K_s)):
            self.keyboard_focused = True
            self.hovered = None
            if key == pg.K_TAB:
                delta = -1 if pg.key.get_mods() & pg.KMOD_SHIFT else 1
            else:
                delta = -1 if key in (pg.K_UP, pg.K_LEFT, pg.K_w) else 1
            self.index = (self.index + delta) % len(self.buttons)

    def update(self, dt):
        self.feedback_time -= dt
        self.elapsed += dt
        self.button_phase += dt * (1.35 if self.play_button_active else 1.0)
        if self.is_story:
            if self.story_slide < 1.0 and dt > 0.0:
                self.story_slide = min(1.0, self.story_slide + dt / STORY_SLIDE_SECONDS)
            return
        if self.name != "select":
            return
        for idx in range(len(self.node_shakes)):
            if self.node_shakes[idx] > 0.0:
                self.node_shakes[idx] = max(0.0, self.node_shakes[idx] - dt)
        if self.crawling_to is not None and dt > 0.0:
            self.crawl_elapsed += dt
            samples, distances, _ = self.select_art["spline"]
            if self.crawl_elapsed >= self.crawl_duration:
                target = self.crawling_to
                open_after = self.crawl_open_on_arrival
                self.current_node = target
                self.char_s = self.crawl_target_s
                self.crawling_to = None
                self.crawl_elapsed = 0.0
                self.crawl_open_on_arrival = False
                self.crawl_facing_left = False
                if open_after:
                    self.open_unlocked_level(target)
            else:
                fraction = self.crawl_elapsed / self.crawl_duration
                eased = fraction * fraction * (3.0 - 2.0 * fraction)
                self.char_s = self.crawl_start_s + (self.crawl_target_s - self.crawl_start_s) * eased
                _, tangent = sample_pathway(samples, distances, self.char_s)
                travel_dir = 1.0 if self.crawl_target_s >= self.crawl_start_s else -1.0
                heading_x = tangent[0] * travel_dir
                if heading_x < -0.35:
                    self.crawl_facing_left = True
                elif heading_x > 0.35:
                    self.crawl_facing_left = False

    def draw(self, screen):
        if self.name == "landing":
            self.draw_landing(screen)
            return
        if self.name == "select":
            self.draw_levels(screen)
            return
        if self.is_story:
            self.draw_story(screen)
            return
        screen.fill(INK)
        if self.hall is not None:
            self.hall.draw(screen)
            shade(screen, 160)
            if self.name == "pause":
                selected = self.hovered
                if self.keyboard_focused:
                    selected = self.index
                self.app.hud_art.pause.draw(screen, self.elapsed, selected)
                return
            self.draw_bag(screen)
        for index, (title, action, rect) in enumerate(self.buttons):
            selected = index == self.index
            pg.draw.rect(screen, AMBER if selected else "#27484a", rect, border_radius=10)
            label(screen, title, rect.center, 27, INK if selected else CREAM, True)
        if self.feedback_time > 0:
            pg.draw.rect(screen, "#283a38", (176, 545, 608, 48), border_radius=12)
            label(screen, self.feedback, (480, 569), 26, AMBER, True)

    def draw_bag(self, screen):
        pg.draw.rect(screen, TEAL, (252, 152, 456, 382), border_radius=18)
        label(screen, "Bag", (480, 203), 50, center=True)
        for page_id, row in self.bag_slots():
            collected = page_id in self.hall.pages
            pg.draw.rect(screen, "#27484a" if collected else "#1d3538", row, border_radius=8)
            number = page_id.rsplit("_", 1)[-1]
            label(screen, f"Document {number}" if collected else f"Slot {number} — Empty",
                  row.center, 23, CREAM if collected else "#a7b9b7", True)

    def bag_slots(self):
        pages = sorted(self.hall.documents)
        columns = max(1, math.ceil(len(pages) / 4))
        width = (360 - (columns - 1) * 12) // columns
        return [(page, pg.Rect(300 + (index % columns) * (width + 12),
                               242 + index // columns * 48, width, 40))
                for index, page in enumerate(pages)]

    def draw_landing(self, screen):
        screen.fill(LETTERBOX_FILL)
        picture, background, play_box, hitbox, play_idle, play_active, char_box, scared_frames = self.landing_art
        if background is not None:
            screen.blit(background, picture)

        if scared_frames:
            frame_index = int(self.elapsed / SCARED_FRAME_SECONDS) % len(scared_frames)
            char_dx = round(2.0 * (0.65 * math.sin(self.elapsed * 37.0) + 0.35 * math.sin(self.elapsed * 61.0)))
            char_dy = round(1.0 * (0.65 * math.sin(self.elapsed * 43.0 + 1.1) + 0.35 * math.sin(self.elapsed * 71.0)))
            screen.blit(scared_frames[frame_index], (char_box.x + char_dx, char_box.y + char_dy))

        active = self.play_button_active
        amp_x, amp_y = (2.8, 1.8) if active else (1.6, 1.0)
        phase = self.button_phase
        btn_dx = round(amp_x * (0.65 * math.sin(phase * 47.0) + 0.35 * math.cos(phase * 79.0)))
        btn_dy = round(amp_y * (0.65 * math.sin(phase * 53.0 + 0.9) + 0.35 * math.cos(phase * 83.0)))
        button_surface = play_active if active else play_idle
        if button_surface is not None:
            screen.blit(button_surface, (play_box.x + btn_dx, play_box.y + btn_dy))
        else:
            fallback = hitbox.move(btn_dx, btn_dy)
            pg.draw.rect(screen, AMBER if active else "#27484a", fallback, border_radius=10)
            label(screen, "PLAY", fallback.center, 27, INK if active else CREAM, True)

    def draw_levels(self, screen):
        screen.fill(LETTERBOX_FILL)
        art = self.select_art
        picture = art["picture"]
        if art["background"] is not None:
            screen.blit(art["background"], picture)

        # Top-left Back button
        back_rect = self.buttons[len(LEVELS)][2]
        back_active = self.hovered == len(LEVELS) or (self.keyboard_focused and self.index == len(LEVELS))
        if back_active:
            screen.blit(art["back_glow"], art["back_glow"].get_rect(center=back_rect.center))
        pg.draw.rect(screen, (10, 14, 15), back_rect.inflate(-4, -4), border_radius=12)
        back_icon = art["back_hover"] if back_active else art["back_idle"]
        if back_icon is not None:
            screen.blit(back_icon, back_icon.get_rect(center=back_rect.center))
        else:
            pg.draw.rect(screen, AMBER if back_active else "#182426", back_rect, border_radius=12)
            label(screen, "<-", back_rect.center, 28, INK if back_active else CREAM, True)

        # Warm golden tint on Parking Lot pill when unlocked as active target
        if self.app.completed:
            pill = art["pill_rects"][1]
            tint = pg.Surface(pill.size, pg.SRCALPHA)
            pulse = 0.5 + 0.5 * math.sin(self.elapsed * 4.0)
            pg.draw.rect(tint, (255, 192, 48, round(42 + 26 * pulse)), tint.get_rect(), border_radius=13)
            pg.draw.rect(tint, (255, 210, 88, round(130 + 60 * pulse)), tint.get_rect(), 2, border_radius=13)
            screen.blit(tint, pill)

        # Five level nodes along the golden pathway
        for idx in range(len(LEVELS)):
            rect = self.buttons[idx][2]
            unlocked = self.is_level_unlocked(idx)
            hovered = self.hovered == idx
            focused = not self.traversing and self.index == idx and unlocked
            shake_rem = self.node_shakes[idx]
            shake_dx = 0
            if shake_rem > 0.0:
                decay = shake_rem / LOCKED_SHAKE_SECONDS
                shake_dx = round(math.sin((LOCKED_SHAKE_SECONDS - shake_rem) * 62.0) * 6.0 * decay)
            center = (rect.centerx + shake_dx, rect.centery)

            if unlocked:
                pulse = 0.5 + 0.5 * math.sin(self.elapsed * 3.8 + idx * 1.4)
                halo = art["hover_glow"] if (hovered or focused) else art["unlocked_glow"]
                halo_alpha = round(185 + 70 * pulse) if (hovered or focused) else round(115 + 75 * pulse)
                blit_alpha(screen, halo, halo.get_rect(center=center), halo_alpha)
                if focused or hovered:
                    ring_radius = rect.width // 2 + 1 + round(pulse * 2)
                    pg.draw.circle(screen, "#ffe494", center, ring_radius, 2)

            if unlocked:
                pair = art["star_pair"]
            else:
                pair = art["lock_pair"]

            icon = pair[1] if (unlocked and (hovered or focused)) else pair[0]
            if icon is not None:
                screen.blit(icon, icon.get_rect(center=center))
            else:
                pg.draw.circle(screen, AMBER if unlocked else "#4a5455", center, rect.width // 2 - 3)
            if shake_rem > 0.0:
                pg.draw.circle(screen, (245, 96, 82), center, rect.width // 2 - 2, 2)

        # Crawling / resting character along the golden pathway curve
        samples, distances, _ = art["spline"]
        pos, _ = sample_pathway(samples, distances, self.char_s)
        frames = art["crawl_left"] if self.crawl_facing_left else art["crawl_right"]
        if frames:
            if self.traversing:
                frame_idx = int(self.crawl_elapsed / CRAWL_FRAME_SECONDS) % len(frames)
                shiver_x = shiver_y = 0
            else:
                frame_idx = 0
                shiver_x = round(1.0 * math.sin(self.elapsed * 31.0))
                shiver_y = round(1.0 * math.sin(self.elapsed * 43.0 + 0.9))
            cx = round(pos[0]) + shiver_x
            cy = round(pos[1]) + shiver_y
            shadow = art["char_shadow"]
            screen.blit(shadow, shadow.get_rect(center=(cx, cy + 3)))
            sprite = frames[frame_idx]
            screen.blit(sprite, sprite.get_rect(midbottom=(cx, cy + 5)))

        # Feedback toast for locked levels / Coming Soon
        if self.feedback_time > 0:
            toast = pg.Rect(210, picture.bottom - 52, 540, 42)
            toast_surf = pg.Surface(toast.size, pg.SRCALPHA)
            pg.draw.rect(toast_surf, (15, 22, 24, 226), toast_surf.get_rect(), border_radius=12)
            pg.draw.rect(toast_surf, (248, 200, 102, 210), toast_surf.get_rect(), 2, border_radius=12)
            screen.blit(toast_surf, toast)
            label(screen, self.feedback, toast.center, 25, AMBER, True)

    def story_slot_state(self, panel_index, depth):
        if depth <= 0:
            fg_x = 486 if panel_index == 0 else 544
            return (fg_x, 246), story_panel_angle(panel_index), 1.0, 255
        slot_pos, base_angle, scale, rgb_mult = self.story_art["stack_slots"][depth - 1]
        angle = base_angle if (panel_index % 2 == 0) else -base_angle
        return slot_pos, angle, scale, rgb_mult

    def draw_story(self, screen):
        screen.fill(LETTERBOX_FILL)
        art = self.story_art
        picture = art["picture"]
        previous_clip = screen.get_clip()
        screen.set_clip(picture)
        screen.blit(art["backdrop"], picture)

        t = self.story_slide
        eased = 1.0 - (1.0 - t) ** 3
        step = self.story_step

        # Draw the visible stack from oldest to newest.
        for prev in range(max(0, step - len(art["stack_slots"])), step):
            new_depth = step - prev
            if t >= 1.0:
                slot_pos, _, _, _ = self.story_slot_state(prev, new_depth)
                card_surf = art["stacked_cards"][prev][new_depth - 1]
                center = (picture.x + slot_pos[0], picture.y + slot_pos[1])
            else:
                (x0, y0), a0, s0, m0 = self.story_slot_state(prev, new_depth - 1)
                (x1, y1), a1, s1, m1 = self.story_slot_state(prev, new_depth)
                cx = round(picture.x + x0 + (x1 - x0) * eased)
                cy = round(picture.y + y0 + (y1 - y0) * eased)
                angle = a0 + (a1 - a0) * eased
                scale = s0 + (s1 - s0) * eased
                rgb_mult = round(m0 + (m1 - m0) * eased)
                rotated = pg.transform.rotozoom(art["cards_2x"][prev], angle, 0.5 * scale)
                card_surf = dim_card_surface(rotated, rgb_mult)
                center = (cx, cy)
            screen.blit(card_surf, card_surf.get_rect(center=center))

        # Draw active panel (sliding in smoothly from the right / bottom-right)
        (end_x, end_y), end_angle, _, _ = self.story_slot_state(step, 0)
        if t >= 1.0:
            fg_surf = art["foreground_cards"][step]
            fg_center = (picture.x + end_x, picture.y + end_y)
        else:
            start_x, start_y = end_x + 430, end_y + 175
            start_angle = end_angle + (5.5 if end_angle >= 0 else -5.5)
            cur_x = round(picture.x + start_x + (end_x - start_x) * eased)
            cur_y = round(picture.y + start_y + (end_y - start_y) * eased)
            cur_angle = start_angle + (end_angle - start_angle) * eased
            fg_surf = pg.transform.rotozoom(art["cards_2x"][step], cur_angle, 0.5)
            fg_center = (cur_x, cur_y)
        screen.blit(fg_surf, fg_surf.get_rect(center=fg_center))
        screen.set_clip(previous_clip)

        # Unobtrusive bottom controls and progress prompt
        on_final_panel = self.on_final_story_panel
        final_panel_ready = on_final_panel and t >= 1.0
        font = pg.font.Font(None, 23)

        # Bottom-left Back button (buttons[1])
        back_rect = self.buttons[1][2]
        back_active = self.hovered == 1 or (self.keyboard_focused and self.story_focus == 1)
        back_pill = pg.Surface(back_rect.size, pg.SRCALPHA)
        pg.draw.rect(
            back_pill,
            (255, 204, 74, 240) if back_active else (16, 26, 15, 212),
            back_pill.get_rect(),
            border_radius=17,
        )
        pg.draw.rect(
            back_pill,
            (24, 24, 14, 240) if back_active else (246, 240, 214, 195),
            back_pill.get_rect(),
            2,
            border_radius=17,
        )
        screen.blit(back_pill, back_rect)
        back_label = font.render("< Back", True, "#181d12" if back_active else "#fff4d2")
        screen.blit(back_label, back_label.get_rect(center=back_rect.center))

        # Bottom-center prompt
        prompt_text = font.render(self.story_prompt(), True, "#fff6d6")
        prompt_rect = pg.Rect(0, 0, prompt_text.get_width() + 28, 30)
        prompt_rect.center = (picture.centerx, back_rect.centery)
        prompt_pill = pg.Surface(prompt_rect.size, pg.SRCALPHA)
        pg.draw.rect(prompt_pill, (16, 26, 15, 196), prompt_pill.get_rect(), border_radius=15)
        pg.draw.rect(
            prompt_pill,
            (255, 214, 96, 210) if final_panel_ready else (246, 236, 188, 150),
            prompt_pill.get_rect(),
            1,
            border_radius=15,
        )
        screen.blit(prompt_pill, prompt_rect)
        screen.blit(prompt_text, prompt_text.get_rect(center=prompt_rect.center))

        # Bottom-right Skip Story / Start Level button (buttons[0])
        skip_rect = self.buttons[0][2]
        skip_active = self.hovered == 0 or (self.keyboard_focused and self.story_focus == 0)
        skip_pill = pg.Surface(skip_rect.size, pg.SRCALPHA)
        if on_final_panel and self.name == "story":
            pulse = 0.5 + 0.5 * math.sin(self.elapsed * 5.0)
            fill = (255, 218, 98, 250) if skip_active else (255, round(196 + 18 * pulse), 58, 244)
            border_col = (24, 24, 12, 245)
            text_col = "#161b10"
            action_str = "Start Level  >"
        else:
            fill = (255, 204, 74, 240) if skip_active else (16, 26, 15, 212)
            border_col = (24, 24, 14, 240) if skip_active else (246, 240, 214, 195)
            text_col = "#181d12" if skip_active else "#fff4d2"
            action_str = "Skip Story  >>"
        pg.draw.rect(skip_pill, fill, skip_pill.get_rect(), border_radius=17)
        pg.draw.rect(skip_pill, border_col, skip_pill.get_rect(), 2, border_radius=17)
        screen.blit(skip_pill, skip_rect)
        skip_label = font.render(action_str, True, text_col)
        screen.blit(skip_label, skip_label.get_rect(center=skip_rect.center))
