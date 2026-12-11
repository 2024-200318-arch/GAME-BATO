"""Cached artwork and drawn ornaments for the Senate Hall results scene."""
import math

import pygame as pg

from assets import GAME_TITLE, fitted, opaque_surface
from level_result import ResultType

ART_DIR = "UI/RESULTS"
REFERENCE = f"{ART_DIR}/SUCCESS SCREEN.png"
ACHIEVEMENT_ICONS = ("GUARD ICON.png", "CLOCK ICON.png", "FOLDER ICON.png")
FAILURE_DIR = f"{ART_DIR}/INCOMPLETE"
FAILURE_REFERENCE = f"{FAILURE_DIR}/INCOMPLETE SCREEN.png"
FAILURE_CHARACTER = f"{FAILURE_DIR}/caught character artwork.png"
FAILURE_ICONS = ("Grayscale GUARD game icon-2.png", "Monochrome clock game icon-1.png",
                 "Monochrome folder game icon-3.png")
BUTTON_LABELS = ("Menu", "Retry", "Next")
PANEL = pg.Rect(235, 218, 685, 280)
CENTER_X = PANEL.centerx
GOLD_TITLE = ("#fff5a7", "#f9af24", "#f4bd4f", "#3b210f")
RED_TITLE = ("#ffd0c4", "#b5182d", "#f66667", "#410a17")


def text(value, size, color="#fff0cb", italic=False):
    font = pg.font.Font(None, size)
    font.set_bold(True)
    font.set_italic(italic)
    return font.render(value, True, color)


def place(target, image, center):
    target.blit(image, image.get_rect(center=center))


def blit_alpha(target, image, dest, alpha):
    """Blit a per-pixel SRCALPHA surface modulated by alpha without surface.set_alpha()."""
    clamped = max(0, min(255, round(alpha)))
    if clamped <= 0:
        return
    if clamped >= 255:
        target.blit(image, dest)
        return
    modulated = image.copy()
    modulated.fill((255, 255, 255, clamped), special_flags=pg.BLEND_RGBA_MULT)
    target.blit(modulated, dest)


def place_alpha(target, image, center, alpha):
    blit_alpha(target, image, image.get_rect(center=center), alpha)


def plate(target, rect, color, cut):
    x, y, w, h = rect
    pg.draw.polygon(target, color, (
        (x + cut, y), (x + w - cut, y), (x + w, y + cut), (x + w, y + h - cut),
        (x + w - cut, y + h), (x + cut, y + h), (x, y + h - cut), (x, y + cut),
    ))


def glow(radius, color):
    image = pg.Surface((radius * 2 + 1,) * 2, pg.SRCALPHA)
    for r in range(radius, 0, -3):
        alpha = round(140 * (1 - r / radius) ** 1.5)
        pg.draw.circle(image, (*color, alpha), (radius, radius), r)
    return image


def title_art(value, size, palette=GOLD_TITLE):
    highlight, base, edge, shadow = palette
    stencil = text(value, size, "white", True)
    ink = pg.Surface(stencil.get_size(), pg.SRCALPHA)
    height = stencil.get_height()
    for y in range(height):
        color = pg.Color(highlight).lerp(pg.Color(base), y / height)
        pg.draw.line(ink, color, (0, y), (ink.get_width(), y))
    ink.blit(stencil, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    outline = stencil.copy()
    outline.fill(shadow, special_flags=pg.BLEND_RGB_MULT)
    rim = stencil.copy()
    rim.fill(edge, special_flags=pg.BLEND_RGB_MULT)
    canvas = pg.Surface((ink.get_width() + 34, height + 28), pg.SRCALPHA)
    for x, y in ((-4, 3), (4, 3), (0, 7), (0, -4), (-2, 1), (2, 1)):
        canvas.blit(outline, (17 + x, 10 + y))
    for x, y in ((-1, 0), (1, 0), (0, -1)):
        canvas.blit(rim, (17 + x, 10 + y))
    canvas.blit(ink, (17, 10))
    return canvas


def has_reference_art(reference):
    return reference is not None and reference.get_size() in ((1671, 941), (1672, 941))


def logo_art(reference):
    name = title_art(GAME_TITLE, 35)
    if not has_reference_art(reference):
        return name
    # Retain the mascot from the reference and render the official wordmark.
    mascot = reference.subsurface((40, 38, 98, 108)).copy()
    mask = pg.Surface(mascot.get_size(), pg.SRCALPHA)
    outline = (
        (1, 68), (8, 46), (5, 34), (8, 23), (16, 15), (28, 7), (43, 1),
        (65, 2), (83, 10), (92, 24), (93, 44), (94, 61), (73, 70), (63, 103),
        (51, 105), (36, 99), (25, 94), (16, 92), (6, 85),
    )
    pg.draw.polygon(mask, "white", outline)
    mascot.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    mascot = pg.transform.smoothscale(mascot, (58, 64))
    logo = pg.Surface((mascot.get_width() + name.get_width() - 12, 64), pg.SRCALPHA)
    logo.blit(mascot, (0, 0))
    logo.blit(name, (mascot.get_width() - 12, 8))
    return logo


def background(reference, size):
    width, height = size
    canvas = opaque_surface(size)
    for y in range(height):
        floor = max(0, (y - 480) / (height - 480))
        color = pg.Color("#103638").lerp(pg.Color("#031719"), y / height)
        color = color.lerp(pg.Color("#155154"), floor * .68)
        pg.draw.line(canvas, color, (0, y), (width, y))
    for x in range(-650, 1600, 165):
        pg.draw.line(canvas, "#214749", (CENTER_X + (x - CENTER_X) * .42, 470), (x, height))
    for y in (499, 521, 550, 587, 635):
        pg.draw.line(canvas, "#1c4345", (0, y), (width, y))
    if has_reference_art(reference):
        # Reuse an unobstructed architectural strip from the reference, with
        # the panel, character, buttons and statistics built separately.
        column = reference.subsurface((reference.get_width() - 198, 0, 198, 941))
        column = pg.transform.smoothscale(column, (round(198 * height / 941), height))
        fade = pg.Surface(column.get_size(), pg.SRCALPHA)
        for x in range(column.get_width()):
            pg.draw.line(fade, (215, 225, 227, round(255 * min(x / 48, 1))),
                         (x, 0), (x, height))
        column.blit(fade, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        canvas.blit(column, (width - column.get_width(), 0))
        canvas.blit(pg.transform.flip(column, True, False), (0, 0))
    return canvas


def rays_art(size, captured):
    rays = pg.Surface(size, pg.SRCALPHA)
    origin = pg.Vector2(CENTER_X, 221)
    tint = (246, 45, 68) if captured else (251, 186, 67)
    for i, angle in enumerate(range(-163, -12, 14)):
        outer = origin + pg.Vector2(700, 0).rotate(angle)
        edge = origin + pg.Vector2(700, 0).rotate(angle + 5 + i % 3 * 2)
        pg.draw.polygon(rays, (*tint, 24 + i % 3 * 8), (origin, outer, edge))
    tint = (231, 27, 56) if captured else (255, 194, 58)
    place(rays, glow(210 if captured else 192, tint), (CENTER_X, 151))
    return rays


def panel_art():
    panel = pg.Surface(PANEL.inflate(24, 24).size, pg.SRCALPHA)
    base = pg.Rect(12, 4, PANEL.w, PANEL.h)
    plate(panel, base.move(0, 8), (0, 14, 16, 188), 32)
    for inset, color, corner in (
        (0, "#744110", 32), (3, "#ffd97b", 30), (7, "#bd761f", 27),
        (11, "#ffe19a", 23), (14, "#06272b", 20), (20, "#0b373b", 15),
    ):
        plate(panel, base.inflate(-2 * inset, -2 * inset), color, corner)
    inner = base.inflate(-42, -42)
    for y in range(inner.top + 15, inner.bottom - 15):
        mix = (y - inner.top) / inner.h
        pg.draw.line(panel, pg.Color("#0b373b").lerp(pg.Color("#07292c"), mix),
                     (inner.left + 10, y), (inner.right - 10, y))
    for x in (base.x + base.w // 3, base.x + base.w * 2 // 3):
        pg.draw.line(panel, "#bc8733", (x, 51), (x, 245), 1)
        pg.draw.circle(panel, "#f5c86b", (x, 52), 3)
        pg.draw.circle(panel, "#f5c86b", (x, 245), 3)
    return panel


def laurel_art(captured):
    image = pg.Surface((76, 111), pg.SRCALPHA)
    stem = [(67, 103), (47, 101), (28, 86), (17, 65), (15, 43), (22, 20)]
    outline, branch, leaf_color, highlight = (("#461321", "#c94855", "#f46567", "#ffc0b1")
                                              if captured else
                                              ("#4c2a0e", "#f1b842", "#ffc94e", "#fff0a4"))
    pg.draw.lines(image, outline, False, stem, 7)
    pg.draw.lines(image, branch, False, stem, 3)
    for x, y, angle in ((40, 97, 24), (25, 83, 41), (15, 66, 63), (15, 46, 80),
                        (24, 27, -49), (32, 58, -65), (43, 81, -40), (47, 97, -25)):
        center = pg.Vector2(x, y)
        leaf = [center + pg.Vector2(u, v).rotate(angle)
                for u, v in ((-18, 0), (-8, -6), (3, -7), (17, 0), (6, 7), (-6, 7))]
        pg.draw.polygon(image, outline, leaf)
        pg.draw.polygon(image, leaf_color, [center.lerp(p, .82) for p in leaf])
        pg.draw.line(image, highlight, center, center + pg.Vector2(11, 0).rotate(angle), 2)
    return image


def button_art(name):
    image = pg.Surface((112, 108), pg.SRCALPHA)
    for radius, color, y in ((43, (0, 10, 12, 160), 47), (42, "#42220f", 43), (39, "#ffe9af", 43),
                             (36, "#bc6820", 43), (33, "#ffb537", 43), (30, "#e38b21", 45),
                             (29, "#ffcb51", 40)):
        pg.draw.circle(image, color, (56, y), radius)
    pg.draw.arc(image, "#fff4ba", (23, 11, 65, 65), math.pi * .55, math.pi * .95, 3)
    if name == "Menu":
        lines = (((42, 29), (70, 57)), ((70, 29), (42, 57)))
    elif name == "Retry":
        arc = [pg.Vector2(56, 44) + pg.Vector2(16, 0).rotate(a) for a in range(-165, 126, 12)]
        lines = (arc, ((39, 29), (38, 40), (48, 40)))
    else:
        lines = (((37, 43), (73, 43)), ((58, 28), (73, 43), (58, 58)))
    for color, weight in (("#572c0e", 12), ("#fff1ae", 6)):
        for line in lines:
            pg.draw.lines(image, color, False, line, weight)
            for point in line:
                pg.draw.circle(image, color, point, weight // 2)
    for rect, color in (((1, 75, 110, 32), "#3d210f"), ((4, 77, 104, 27), "#d88a25"),
                        ((6, 79, 100, 23), "#ffcf63")):
        pg.draw.rect(image, color, rect, border_radius=15)
    place(image, text(name, 27, "#302313"), (56, 90))
    return image


def stamp_art():
    image = pg.Surface((59, 54), pg.SRCALPHA)
    points = ((11, 28), (24, 40), (47, 12))
    for color, thickness in (("#fff8dd", 20), ("#502d11", 14), ("#ffd25c", 8)):
        pg.draw.lines(image, color, False, points, thickness)
        for point in points:
            pg.draw.circle(image, color, point, thickness // 2)
    frames = []
    for i in range(25):
        t = i / 24
        scale = 1.6 - .72 * t / .66 if t < .66 else .88 + .12 * (t - .66) / .34
        frames.append(pg.transform.rotozoom(image, 24 - 14 * t, scale))
    return frames


def scaled_art(art, filename, size, fallback=None):
    image = art.load(filename)
    if image is None or not image.get_bounding_rect(16):
        return fallback if fallback is not None else art.placeholder()
    trimmed = image.subsurface(image.get_bounding_rect(16))
    return pg.transform.smoothscale(trimmed, fitted(trimmed, (0, 0, *size)).size)


class ResultsArt:
    def __init__(self, art, size, *, captured):
        reference = art.load(FAILURE_REFERENCE if captured else REFERENCE)
        self.background = background(reference, size)
        self.logo = logo_art(reference)
        self.panel = panel_art()
        self.rays = rays_art(size, captured)
        headings = ((ResultType.FAILED, "MISSION FAILED"),) if captured else (
            (ResultType.PERFECT, "MISSION SUCCESSFUL"), (ResultType.SUCCESS, "MISSION COMPLETED"))
        self.titles = {}
        self.banners = {}
        for kind, subtitle in headings:
            self.titles[kind] = title_art(kind.name, 101 if captured else 125, RED_TITLE if captured else GOLD_TITLE)
            banner = pg.Surface((565, 49), pg.SRCALPHA)
            rect = banner.get_rect()
            plate(banner, rect, "#a76019", 21)
            plate(banner, rect.inflate(-4, -4), "#ffe39c", 19)
            plate(banner, rect.inflate(-10, -10), "#55101c" if captured else "#0a3032", 16)
            place(banner, text(subtitle, 46, "#fff2c0", True), rect.center)
            self.banners[kind] = banner
        self.clear_title = title_art("MISSION SUCCESSFUL", 62)
        laurel = laurel_art(captured)
        self.laurels = laurel, pg.transform.flip(laurel, True, False)
        self.icons = []
        for i, filename in enumerate(ACHIEVEMENT_ICONS):
            color = scaled_art(art, f"{ART_DIR}/{filename}", (126, 113))
            gray = scaled_art(art, f"{FAILURE_DIR}/{FAILURE_ICONS[i]}", (126, 113), pg.transform.grayscale(color))
            self.icons.append((gray, color))
        self.caught_character = scaled_art(art, FAILURE_CHARACTER, (251, 365)) if captured else None
        self.buttons = [button_art(name) for name in BUTTON_LABELS]
        self.hover_buttons = []
        self.pressed_buttons = []
        for button in self.buttons:
            bright = button.copy()
            bright.fill((15, 11, 5), special_flags=pg.BLEND_RGB_ADD)
            self.hover_buttons.append(pg.transform.rotozoom(bright, 0, 1.05))
            self.pressed_buttons.append(pg.transform.rotozoom(bright, 0, .96))
        self.disabled_next = pg.transform.grayscale(self.buttons[2]).convert_alpha()
        self.disabled_next.fill((255, 255, 255, 155), special_flags=pg.BLEND_RGBA_MULT)
        self.stamps = stamp_art()
        self.button_glow = glow(69, (255, 182, 54))
        self.retry_glow = glow(84, (255, 60, 77)) if captured else self.button_glow
        self.achievement_glow = glow(87, (255, 210, 94))
        self.character_glow = glow(135, (255, 186, 63))
