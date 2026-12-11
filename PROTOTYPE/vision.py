"""Shared captor sight geometry and pre-rendered cone artwork."""
import math
import warnings

import pygame as pg

from level_data import VISION_ANGLE, VISION_DISTANCE, VISION_STYLES

ANGLES = tuple(range(0, 360, 45))
DIRECTIONS = {angle: pg.Vector2(1, 0).rotate(angle) for angle in ANGLES}
HALF_ANGLE = VISION_ANGLE / 2
COS_LIMIT = math.cos(math.radians(HALF_ANGLE))
# The PNGs point right, with their tips at the middle of the 512px canvas.
SOURCE_PIVOT = (255, 255.5)
SOURCE_RADIUS = 226
SOURCE_HALF_ANGLE = 32.5


def heading(movement):
    return (round(math.degrees(math.atan2(movement.y, movement.x)) / 45) * 45) % 360


def ray_limit(origin, direction, distance, blockers):
    """Find the distance to the first rectangle along a unit ray."""
    for rect in blockers:
        near, far = 0, distance
        for value, step, lower, upper in (
            (origin.x, direction.x, rect.left, rect.right),
            (origin.y, direction.y, rect.top, rect.bottom),
        ):
            if abs(step) < 1e-9:
                if not lower <= value <= upper:
                    break
                continue
            entry, exit_ = sorted(((lower - value) / step, (upper - value) / step))
            near, far = max(near, entry), min(far, exit_)
            if near > far:
                break
        else:
            distance = near
    return distance


def can_see(origin, angle, target, blockers):
    offset = target - origin
    squared = offset.length_squared()
    if squared > VISION_DISTANCE ** 2:
        return False
    if squared == 0:
        return True
    distance = math.sqrt(squared)
    direction = offset / distance
    return (direction.dot(DIRECTIONS[angle]) >= COS_LIMIT
            and ray_limit(origin, direction, VISION_DISTANCE, blockers) >= distance)


def visibility_polygon(origin, angle, blockers):
    # Arc samples keep the curve smooth. Rays on either side of obstacle
    # corners capture the sharp edges of shadows, including narrow gaps.
    steps = math.ceil(VISION_ANGLE / 2)
    offsets = {-HALF_ANGLE + VISION_ANGLE * i / steps for i in range(steps + 1)}
    for rect in blockers:
        for x, y in (rect.topleft, rect.topright, rect.bottomleft, rect.bottomright):
            relative = (math.degrees(math.atan2(y - origin.y, x - origin.x)) - angle + 180) % 360 - 180
            if abs(relative) <= HALF_ANGLE:
                for delta in (-.02, 0, .02):
                    offsets.add(max(-HALF_ANGLE, min(HALF_ANGLE, relative + delta)))
    points = [(0, 0)]
    for offset in sorted(offsets):
        direction = pg.Vector2(1, 0).rotate(angle + offset)
        end = direction * ray_limit(origin, direction, VISION_DISTANCE, blockers)
        points.append((end.x, end.y))
    return points


def scale_art(source, fallback, radius):
    """Resample the source in polar coordinates with a smooth radial alpha fade."""
    surface = pg.Surface((2 * radius + 1,) * 2, pg.SRCALPHA)
    for x in range(radius + 1):
        for y in range(-radius, radius + 1):
            distance = math.hypot(x, y)
            angle = math.degrees(math.atan2(y, x))
            if distance > VISION_DISTANCE or abs(angle) > HALF_ANGLE:
                continue
            color = fallback
            if source is not None:
                original_angle = math.radians(angle * SOURCE_HALF_ANGLE / HALF_ANGLE)
                original_distance = distance * SOURCE_RADIUS / VISION_DISTANCE
                sx = round(SOURCE_PIVOT[0] + original_distance * math.cos(original_angle))
                sy = round(SOURCE_PIVOT[1] + original_distance * math.sin(original_angle))
                color = source.get_at((sx, sy))
            radial_t = distance / VISION_DISTANCE
            radial_fade = (1.0 - radial_t) ** 1.45
            edge_t = abs(angle) / HALF_ANGLE
            edge_fade = 1.0 if edge_t < 0.88 else max(0.0, (1.0 - edge_t) / 0.12)
            base_alpha = color[3] if len(color) > 3 else 78
            peak_alpha = min(210, max(168, round(base_alpha * 2.25)))
            alpha = max(0, min(255, round(peak_alpha * radial_fade * edge_fade)))
            surface.set_at((radius + x, radius + y), (color[0], color[1], color[2], alpha))
    return surface


class Vision:
    def __init__(self, art):
        self.radius = math.ceil(VISION_DISTANCE)
        self.diameter = 2 * self.radius + 1
        self.cones = {}
        for state, (name, fallback) in VISION_STYLES.items():
            image = art.load(f"CAPTORS/VISION/{name}")
            if image is not None and image.get_size() != (512, 512):
                warnings.warn(f"Expected a 512 × 512 vision PNG for {name}; using a flat color.")
                image = None
            base = scale_art(image, fallback, self.radius)
            for angle in ANGLES:
                self.cones[state, angle] = pg.transform.rotate(base, -angle) if angle else base
        size = (self.diameter, self.diameter)
        self.mask = pg.Surface(size, pg.SRCALPHA)
        self.layer = pg.Surface(size, pg.SRCALPHA)

    def draw(self, target, center, origin, angle, state, solids):
        sprite = self.cones[state, angle]
        bounds = self.layer.get_rect(center=center)
        if not target.get_clip().colliderect(bounds):
            return
        world_bounds = self.layer.get_rect(center=(round(origin.x), round(origin.y)))
        blockers = [rect for rect in solids if world_bounds.colliderect(rect)]
        if not blockers:
            target.blit(sprite, sprite.get_rect(center=center))
            return
        polygon = [(round(self.radius + x), round(self.radius + y))
                   for x, y in visibility_polygon(origin, angle, blockers)]
        self.mask.fill((0, 0, 0, 0))
        pg.draw.polygon(self.mask, (255, 255, 255, 255), polygon)
        self.layer.fill((0, 0, 0, 0))
        self.layer.blit(sprite, sprite.get_rect(center=(self.radius, self.radius)))
        self.layer.blit(self.mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        target.blit(self.layer, bounds)
