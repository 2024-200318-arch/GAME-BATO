"""Keyboard feedback and radial sprint art in logical screen coordinates."""
import pygame as pg

from sprint import SprintState

SPRINT_ICON = "UI/sprint-shoe.png"
MOVEMENT_KEYS = ((pg.K_w, "W"), (pg.K_a, "A"), (pg.K_s, "S"), (pg.K_d, "D"))
KEY_SIZE = 46
SHIFT_WIDTH = 105
ICON_SIZE = 78
MARGIN = 24
GAP = 5
PRESS_TIME = .08
RELEASE_TIME = .10
KEY_STEPS = 12
RADIAL_STEPS = 360


def key_art(text, width, progress, font):
    """Draw one key frame at twice the logical size for rounded edges."""
    surface = pg.Surface(((width + 8) * 2, (KEY_SIZE + 8) * 2), pg.SRCALPHA)
    face = pg.Rect(9, 8 + round(7 * progress), width * 2 - 2, 76)
    depth = round(10 - 6 * progress)
    cream = pg.Color("#faf2e3").lerp(pg.Color("#ffc458"), progress)
    bevel = pg.Color("#c7bca9").lerp(pg.Color("#ae6422"), progress)
    outline = pg.Color("#34261f")
    if progress:
        pg.draw.rect(surface, (255, 189, 73, round(65 * progress)),
                     face.inflate(10, 10), border_radius=22)
    pg.draw.rect(surface, (39, 26, 19, 110), face.move(2, depth + 3), border_radius=17)
    pg.draw.rect(surface, outline, face.move(0, depth), border_radius=17)
    pg.draw.rect(surface, bevel, face.move(0, depth).inflate(-6, -6), border_radius=14)
    pg.draw.rect(surface, outline, face, border_radius=17)
    pg.draw.rect(surface, cream, face.inflate(-6, -6), border_radius=13)
    pg.draw.line(surface, (255, 249, 232), (face.x + 17, face.y + 7), (face.right - 17, face.y + 7), 2)
    image = font.render(text, True, "#2b211b")
    surface.blit(image, image.get_rect(center=face.center))
    surface = pg.transform.smoothscale(surface, (width + 8, KEY_SIZE + 8)).convert_alpha()
    key_alpha = round(209 + 46 * progress)
    if key_alpha < 255:
        surface.fill((255, 255, 255, key_alpha), special_flags=pg.BLEND_RGBA_MULT)
    return surface


def radial_frames(color):
    dark = pg.transform.grayscale(color)
    dark.fill((177, 177, 177), special_flags=pg.BLEND_RGB_MULT)
    frames = [dark]
    sector = pg.Surface(color.get_size(), pg.SRCALPHA)
    center = pg.Vector2(sector.get_rect().center)
    # Extend the mask past the rim. The shoe image defines the actual circle.
    rim = [center + pg.Vector2(0, -sector.get_width()).rotate(degree)
           for degree in range(RADIAL_STEPS)]
    for degree in range(1, RADIAL_STEPS):
        sector.fill((0, 0, 0, 0))
        # The colored sector runs clockwise from noon. Shrinking it moves
        # the depleted edge counter-clockwise, and growing it reverses that.
        pg.draw.polygon(sector, "white", [center, *rim[:degree + 1:4], rim[degree]])
        mask = pg.mask.from_surface(sector)
        frame = dark.copy()
        mask.to_surface(surface=frame, setsurface=color, unsetcolor=None)
        frames.append(frame)
    frames.append(color)
    return frames


class ControlArt:
    def __init__(self, art):
        font = pg.font.Font(None, 51)
        font.set_bold(True)
        widths = {name: KEY_SIZE for _, name in MOVEMENT_KEYS}
        widths["Shift"] = SHIFT_WIDTH
        self.keys = {
            name: [key_art(name, width, i / KEY_STEPS, font) for i in range(KEY_STEPS + 1)]
            for name, width in widths.items()
        }
        self.cooldown_keys = [pg.transform.grayscale(frame).convert_alpha() for frame in self.keys["Shift"]]
        for frame in self.cooldown_keys:
            frame.fill((255, 255, 255, 161), special_flags=pg.BLEND_RGBA_MULT)
        shoe = art.load(SPRINT_ICON)
        if shoe is None:
            shoe = art.placeholder()
        self.radial = radial_frames(pg.transform.smoothscale(shoe, (ICON_SIZE, ICON_SIZE)))


class ControlIndicators:
    def __init__(self, art, width, height):
        self.art = art
        stride = KEY_SIZE + GAP
        bottom = height - MARGIN - KEY_SIZE
        self.origins = {
            "W": (MARGIN + stride, bottom - stride),
            "A": (MARGIN, bottom),
            "S": (MARGIN + stride, bottom),
            "D": (MARGIN + 2 * stride, bottom),
            "Shift": (width - MARGIN - SHIFT_WIDTH, height - MARGIN - (KEY_SIZE + ICON_SIZE) // 2),
        }
        self.icon_origin = (self.origins["Shift"][0] - GAP - ICON_SIZE, height - MARGIN - ICON_SIZE)
        self.reset()

    def reset(self):
        self.presses = dict.fromkeys(self.origins, 0.0)

    def update(self, dt, keys, sprint_state):
        for code, name in MOVEMENT_KEYS:
            self.animate_key(name, keys[code], dt)
        self.animate_key("Shift", sprint_state is SprintState.SPRINTING, dt)

    def animate_key(self, name, held, dt):
        value = self.presses[name]
        self.presses[name] = min(value + dt / PRESS_TIME, 1.0) if held else max(value - dt / RELEASE_TIME, 0.0)

    def draw(self, screen, sprint):
        for name, (x, y) in self.origins.items():
            progress = self.presses[name]
            frame = round(KEY_STEPS * progress * progress * (3 - 2 * progress))
            variants = self.art.keys[name]
            if name == "Shift" and sprint.state is SprintState.COOLDOWN:
                variants = self.art.cooldown_keys
            screen.blit(variants[frame], (x - 4, y - 4))
        fill = max(0.0, min(1.0, sprint.fill))
        screen.blit(self.art.radial[round(fill * RADIAL_STEPS)], self.icon_origin)
