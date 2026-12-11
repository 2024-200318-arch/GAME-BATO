"""Extract foreground layers from the revised Senate Hall artwork."""
import pygame as pg

import level_data as data


def restore_floor_under_patrol_dots(floor):
    # The marks are baked into the source PNG. Reconstruct just the pixels
    # under each mark from the plank immediately above and below it.
    radius = 7
    for x, y in data.PAINTED_PATROL_DOTS:
        for dx in range(-radius, radius + 1):
            column = x + dx
            top = floor.get_at((column, y - radius - 1))
            bottom = floor.get_at((column, y + radius + 1))
            for dy in range(-radius, radius + 1):
                opacity = min(1, max(0, radius + 1 - (dx * dx + dy * dy) ** .5))
                point = column, y + dy
                plank = top.lerp(bottom, (dy + radius + 1) / (2 * radius + 2))
                floor.set_at(point, floor.get_at(point).lerp(plank, opacity))


def hall_layers(source):
    floor = source.convert()
    restore_floor_under_patrol_dots(floor)
    floor = pg.transform.smoothscale(floor, data.SIZE)
    openings = [pg.Rect(data.world_rect(door.bounds)) for door in data.DOORWAYS]
    layers = []
    for foreground in data.FOREGROUND:
        outline = [data.world_point(point) for point in foreground.outline]
        x, y = (min(values) for values in zip(*outline))
        right, bottom = (max(values) for values in zip(*outline))
        bounds = pg.Rect(x, y, right - x + 1, bottom - y + 1)
        mask = pg.Surface(bounds.size, pg.SRCALPHA)
        pg.draw.polygon(mask, "white", [(px - x, py - y) for px, py in outline])
        for opening in openings:
            mask.fill((0, 0, 0, 0), opening.move(-x, -y))
        layer = floor.subsurface(bounds).convert_alpha()
        layer.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        layers.append((data.world_point((0, foreground.front_y))[1], layer, bounds.topleft))
    return floor, layers
