"""Extract foreground layers from the revised Senate Hall artwork."""
import pygame as pg

import level_data as data

DOOR_CELL = (144, 174)
DOOR_PIVOT = (72, 155)
DOOR_LEAF_HEIGHT = 112


def door_artwork(closed, sheet, size):
    """Scale both poses to the measured jamb and register the leaf at its hinge."""
    width, height = size
    closed = pg.transform.smoothscale(closed, (width, height)) if closed else None
    cell_width, cell_height = DOOR_CELL
    leaf_scale = height / DOOR_LEAF_HEIGHT
    frame_size = (data.world_point((cell_width, 0))[0], round(cell_height * leaf_scale))
    anchor = (data.world_point((DOOR_PIVOT[0], 0))[0], round(DOOR_PIVOT[1] * leaf_scale))
    frames = () if sheet is None else tuple(
        pg.transform.smoothscale(sheet.subsurface((x, 0, cell_width, cell_height)), frame_size)
        for x in range(0, sheet.get_width(), cell_width)
    )
    return closed, frames, anchor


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
    layers = []
    for foreground in data.FOREGROUND:
        outline = [data.world_point(point) for point in foreground.outline]
        x, y = (min(values) for values in zip(*outline))
        right, bottom = (max(values) for values in zip(*outline))
        bounds = pg.Rect(x, y, right - x + 1, bottom - y + 1)
        mask = pg.Surface(bounds.size, pg.SRCALPHA)
        pg.draw.polygon(mask, "white", [(px - x, py - y) for px, py in outline])
        layer = floor.subsurface(bounds).convert_alpha()
        layer.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        layers.append((data.world_point((0, foreground.front_y))[1], layer, bounds.topleft))
    return floor, layers
