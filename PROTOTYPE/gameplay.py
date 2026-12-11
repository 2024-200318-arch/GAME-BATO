"""World simulation and playable level scenes."""
from collections import deque
from functools import lru_cache
import heapq
import math

import pygame as pg

from assets import PAGE, ROOM_DOORS, fitted, opaque_surface
from audio import DOG_RED_ALERT, PALDO_RED_ALERT, RED_ALERT, STANDARD_CAPTOR_ALERT
from hall_art import hall_layers
from hearing import FootstepCadence, transmission
from hud import GameplayHUD
import level_data as data
from level_result import LevelResult
from navigation import GRID_STEP, NavigationGrid, advance, body
from room_doors import RoomDoor
from sprint import SprintController, SprintState
from vision import DIRECTIONS, can_see, heading

WIDTH, HEIGHT = 960, 640
VIEW = pg.Rect(0, 0, WIDTH, HEIGHT)
# Keep the existing vertical follow point when revealing the top of the map.
CAMERA_FOCUS_Y = 371
CREAM = "#fff0cf"
AMBER = "#ffc877"
TEAL = "#142e30"
INK = "#102023"
PATROL_WHITE = "#fff4df"
PATROL_RED = "#ff4b41"


def facing(vector):
    if vector.x:
        return "right" if vector.x > 0 else "left"
    return "down" if vector.y > 0 else "up"


def label(target, value, point, size=24, color=CREAM, center=False):
    pic = pg.font.Font(None, size).render(value, True, color)
    rect = pic.get_rect(center=point) if center else pic.get_rect(topleft=point)
    target.blit(pic, rect)


class Actor:
    alert_cue = STANDARD_CAPTOR_ALERT

    def __init__(self, point):
        self.position = pg.Vector2(point)
        self.direction = "down"
        self.clip = "idle"
        self.age = 0

    def animate(self, clip, dt, direction=None):
        if clip != self.clip:
            self.clip, self.age = clip, 0
        self.age += dt
        if direction is not None and direction.length_squared():
            self.direction = facing(direction)


class Guard(Actor):
    alert_cue = PALDO_RED_ALERT

    def __init__(self, navigation=None):
        super().__init__(data.GUARD_SPAWN)
        self.clip = "guard_idle"
        self.state = "idle"
        self.vision_heading = 90
        self.timer = .8
        self.suspicion = 0
        self.previous_state = "idle"
        self.hearing_radius = data.HEARING_RADIUS
        self.last_heard = None
        self.sound_sample = None
        self.investigation_remaining = 0.0
        self.hearing_reaction = 0.0
        self.investigating = False
        self.scan_remaining = .45
        self.lost = 0
        self.index = 0
        self.next_dot = data.PATROL_SEGMENTS[0].index(data.GUARD_SPAWN) + 1
        self.last_seen = self.position.copy()
        self.navigation = navigation
        self.route = []
        self.route_target = None

    @property
    def vision_state(self):
        return self.state if self.state in ("suspicious", "chase") else "patrol"

    @property
    def active_patrol_segment(self):
        return self.index if self.state in ("idle", "patrol") else None

    def steer(self, point, speed, dt, solids, clip, *, slide=True):
        delta = pg.Vector2(point) - self.position
        if delta.length_squared():
            travel = delta.clamp_magnitude(speed * dt)
            start = self.position.copy()
            if slide:
                advance(self.position, travel, solids)
            elif self.navigation.clear_segment(start, start + travel):
                self.position += travel
            movement = self.position - start
            if movement.length_squared() > 1e-8:
                self.vision_heading = heading(movement)
            self.animate(clip, dt, movement)
        else:
            self.animate(clip, dt)

    def follow(self, point, speed, dt, solids, clip):
        point = pg.Vector2(point)
        if (self.route_target is None or self.route_target.distance_to(point) > 12
                or (not self.route and self.route_target != point)):
            self.plan_route(point)
        if not self.route:
            self.animate(clip, dt)
            return
        waypoint = self.route[0]
        start = self.position.copy()
        self.steer(waypoint, speed, dt, solids, clip)
        if self.position.distance_to(waypoint) < .01:
            self.route.pop(0)
        elif dt and self.position == start:
            self.route_target = None

    def plan_route(self, point):
        self.route_target = pg.Vector2(point)
        self.route = self.navigation.path(self.position, point)

    def route_to_patrol(self):
        candidates = ((point, index, dot_index)
                      for index, segment in enumerate(data.PATROL_SEGMENTS)
                      for dot_index, point in enumerate(segment[:-1]))
        for point, index, dot_index in sorted(candidates,
                                              key=lambda item: self.position.distance_squared_to(item[0])):
            route = self.navigation.path(self.position, point)
            if route:
                self.index, self.route = index, route
                self.next_dot = dot_index
                self.route_target = pg.Vector2(point)
                return
        self.route_target = None

    def walk_patrol(self, dt, solids):
        segment = data.PATROL_SEGMENTS[self.index]
        while dt > 0:
            point = segment[self.next_dot]
            travel_time = min(dt, self.position.distance_to(point) / data.PATROL_SPEED)
            self.steer(point, data.PATROL_SPEED, travel_time, solids, "guard_walk", slide=False)
            if self.position.distance_squared_to(point) > 1e-10:
                return
            self.position.update(point)
            self.next_dot += 1
            if self.next_dot == len(segment):
                self.index = (self.index + 1) % len(data.PATROL_SEGMENTS)
                self.next_dot = 1
                self.state, self.timer = "idle", .42
                return
            dt -= travel_time

    def hear_noise(self, noises, walls, doors):
        for point in reversed(noises):
            distance = self.position.distance_to(point)
            if distance > self.hearing_radius:
                continue
            gain = transmission(self.position, point, walls, doors)
            self.sound_sample = point, gain
            if distance > self.hearing_radius * gain:
                continue
            if self.state != "suspicious":
                self.previous_state = self.state
                self.state = "suspicious"
            if self.investigation_remaining == 0:
                self.hearing_reaction = data.HEARING_REACTION_SECONDS
            if self.last_heard != point:
                self.route_target = None
                self.scan_remaining = .45
            self.investigating = True
            self.last_heard = pg.Vector2(point)
            self.investigation_remaining = data.INVESTIGATION_SECONDS
            direction = self.last_heard - self.position
            if direction.length_squared():
                self.vision_heading = heading(direction)
            if self.hearing_reaction > 0:
                self.animate("guard_alert", 0, direction)
            return True
        return False

    def investigate(self, dt, blockers):
        wait = min(dt, self.hearing_reaction)
        self.hearing_reaction -= wait
        if wait:
            self.animate("guard_alert", wait)
        dt -= wait
        if dt <= 0:
            return
        if self.position.distance_squared_to(self.last_heard) > .0001:
            self.follow(self.last_heard, data.INVESTIGATION_SPEED, dt, blockers, "guard_walk")
            return
        self.scan_remaining -= dt
        if self.scan_remaining <= 0:
            self.scan_remaining = .45
            self.vision_heading = (self.vision_heading + 45) % 360
        self.animate("guard_idle", dt, DIRECTIONS[self.vision_heading])

    def update(self, dt, player, solids, doors=(), *, noises=(), walls=()):
        if self.navigation is None or self.navigation.solids is not solids:
            self.navigation = NavigationGrid(data.SIZE, solids)
            self.route_target = None
        blockers = solids + doors
        visible = can_see(self.position, self.vision_heading, player, blockers)
        fresh_turn = self.investigation_remaining <= 0
        heard = (self.state in ("idle", "patrol", "return", "suspicious")
                 and self.hear_noise(noises, walls, doors))
        if visible and self.state in ("idle", "patrol", "return"):
            self.previous_state = self.state
            self.state = "suspicious"
        if self.state == "suspicious":
            if not heard:
                self.investigation_remaining = max(0.0, self.investigation_remaining - dt)
            if visible:
                if not self.suspicion:
                    self.suspicion = data.SUSPICION_SECONDS
                    self.animate("guard_alert", 0)
                else:
                    self.suspicion = max(0, self.suspicion - dt)
                    self.animate("guard_alert", dt)
                    if self.suspicion == 0:
                        self.state, self.lost = "chase", 0
                        self.investigation_remaining = 0.0
                        self.investigating = False
                        self.last_seen = player.copy()
                        self.route_target = None
                        self.animate("guard_run", 0)
                return

            self.suspicion = 0
            if self.investigation_remaining > 0:
                # The noise was emitted at the player's new feet position, at
                # the end of this movement step. Count the reaction from there.
                if heard and fresh_turn:
                    return
                self.investigate(dt, blockers)
                return
            if self.investigating:
                self.investigating = False
                self.state = "return"
                self.route_to_patrol()
            else:
                self.state = self.previous_state
        if self.state == "chase":
            if visible:
                self.last_seen = player.copy()
                self.lost = 0
            else:
                self.lost += dt
            if self.lost < data.LOST_SIGHT_SECONDS:
                self.follow(self.last_seen, data.CHASE_SPEED, dt, blockers, "guard_run")
                return
            self.state = "return"
            self.route_to_patrol()
        if self.state == "return":
            if self.route_target is None:
                self.route_to_patrol()
                if self.route_target is None:
                    self.animate("guard_idle", dt)
                    return
            point = data.PATROL_SEGMENTS[self.index][self.next_dot]
            self.follow(point, data.PATROL_SPEED, dt, blockers, "guard_walk")
            if self.position.distance_to(point) < .01:
                self.position.update(point)
                self.next_dot += 1
                self.state = "patrol"
            return
        if self.state == "idle":
            self.timer -= dt
            self.animate("guard_idle", dt)
            if self.timer <= 0:
                self.state = "patrol"
            return
        if self.state == "patrol":
            self.walk_patrol(dt, solids)


def parking_body(position):
    x, y = position
    return pg.Rect(round(x) - 9, round(y) - 12, 18, 14)


def parking_advance(position, delta, solids):
    """Sweep each axis in small increments so even a long frame cannot tunnel."""
    for axis in (0, 1):
        steps = max(1, math.ceil(abs(delta[axis]) / 4))
        increment = delta[axis] / steps
        for _ in range(steps):
            position[axis] += increment
            if parking_body(position).collidelist(solids) >= 0:
                position[axis] -= increment
                break


DOG_CLOCKWISE_8 = (
    "UP",
    "UP_RIGHT",
    "RIGHT",
    "DOWN_RIGHT",
    "DOWN",
    "DOWN_LEFT",
    "LEFT",
    "UP_LEFT",
)
DOG_SECTOR_8 = (
    "RIGHT",
    "DOWN_RIGHT",
    "DOWN",
    "DOWN_LEFT",
    "LEFT",
    "UP_LEFT",
    "UP",
    "UP_RIGHT",
)
DOG_IDLE_GRID_8 = (
    ("UP_LEFT", "UP", "UP_RIGHT", "RIGHT"),
    ("LEFT", "DOWN_LEFT", "DOWN", "DOWN_RIGHT"),
)


def cardinal_facing(vector):
    if abs(vector.x) >= abs(vector.y):
        return "right" if vector.x > 0 else "left"
    return "down" if vector.y > 0 else "up"


def heading_to_direction(angle):
    normalized = angle % 360
    if 45 <= normalized <= 135:
        return "down"
    if 135 < normalized < 225:
        return "left"
    if 225 <= normalized <= 315:
        return "up"
    return "right"


def heading_to_direction_8(angle):
    """Convert a heading angle in degrees (0=RIGHT, 90=DOWN, 180=LEFT, 270=UP) into 8 sectors."""
    sector = int(((angle % 360.0) + 22.5) // 45.0) % 8
    return DOG_SECTOR_8[sector]


def vector_to_direction_8(vector):
    """Convert a 2D velocity/facing vector into the nearest 8-direction key."""
    if vector.length_squared() <= 1e-9:
        return "DOWN"
    angle = math.degrees(math.atan2(vector.y, vector.x)) % 360.0
    return heading_to_direction_8(angle)


class NavGrid:
    """Lightweight 16 px grid A* pathfinder for obstacle-aware dog pursuit and return."""
    NEIGHBORS = (
        (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
    )

    def __init__(self, size, solids, cell_size=16):
        self.cell = cell_size
        self.cols = max(1, size[0] // cell_size)
        self.rows = max(1, size[1] // cell_size)
        half = cell_size // 2
        self.walkable = tuple(
            tuple(parking_body((gx * cell_size + half, gy * cell_size + half)).collidelist(solids) < 0
                  for gx in range(self.cols))
            for gy in range(self.rows)
        )

    def cell_center(self, cell):
        half = self.cell // 2
        return (cell[0] * self.cell + half, cell[1] * self.cell + half)

    def to_cell(self, point):
        gx = max(0, min(self.cols - 1, int(point[0]) // self.cell))
        gy = max(0, min(self.rows - 1, int(point[1]) // self.cell))
        if self.walkable[gy][gx]:
            return (gx, gy)
        for radius in range(1, 5):
            best = None
            best_dist = float("inf")
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if max(abs(dx), abs(dy)) != radius:
                        continue
                    nx, ny = gx + dx, gy + dy
                    if 0 <= nx < self.cols and 0 <= ny < self.rows and self.walkable[ny][nx]:
                        cx, cy = self.cell_center((nx, ny))
                        dist = (cx - point[0]) ** 2 + (cy - point[1]) ** 2
                        if dist < best_dist:
                            best_dist = dist
                            best = (nx, ny)
            if best is not None:
                return best
        return None

    def find_path(self, start, goal):
        start_cell = self.to_cell(start)
        goal_cell = self.to_cell(goal)
        if start_cell is None or goal_cell is None:
            return [tuple(goal)]
        if start_cell == goal_cell:
            return [tuple(goal)]

        gx_goal, gy_goal = goal_cell
        open_heap = [(0.0, start_cell)]
        came_from = {}
        g_score = {start_cell: 0.0}
        walkable = self.walkable
        cols, rows = self.cols, self.rows

        while open_heap:
            _, current = heapq.heappop(open_heap)
            if current == goal_cell:
                cells = []
                while current in came_from:
                    cells.append(current)
                    current = came_from[current]
                cells.reverse()
                points = [self.cell_center(cell) for cell in cells]
                if not points or math.hypot(points[-1][0] - goal[0], points[-1][1] - goal[1]) > 4:
                    points.append(tuple(goal))
                return points
            cx, cy = current
            cur_g = g_score[current]
            for dx, dy, step_cost in self.NEIGHBORS:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < cols and 0 <= ny < rows and walkable[ny][nx]):
                    continue
                if dx and dy and not (walkable[cy][nx] and walkable[ny][cx]):
                    continue
                nxt = (nx, ny)
                tentative = cur_g + step_cost
                if tentative < g_score.get(nxt, float("inf")):
                    came_from[nxt] = current
                    g_score[nxt] = tentative
                    adx, ady = abs(gx_goal - nx), abs(gy_goal - ny)
                    heuristic = max(adx, ady) + 0.4142 * min(adx, ady)
                    heapq.heappush(open_heap, (tentative + heuristic, nxt))
        return [tuple(goal)]


def _grid_axis_splits(sheet, count, horizontal, tolerance=22):
    """Compute equal-cell grid splits, nudging into the nearest transparent gap if an edge overlaps art."""
    width, height = sheet.get_size()
    total = width if horizontal else height
    def line_clear(pos):
        rect = (pos, 0, 1, height) if horizontal else (0, pos, width, 1)
        return sheet.subsurface(rect).get_bounding_rect(min_alpha=12).width == 0

    splits = [0]
    for index in range(1, count):
        nominal = round(index * total / count)
        if line_clear(nominal):
            splits.append(nominal)
            continue
        low = max(1, nominal - tolerance)
        high = min(total - 1, nominal + tolerance)
        zeros = [pos for pos in range(low, high + 1) if line_clear(pos)]
        if not zeros:
            splits.append(nominal)
            continue
        nearest = min(zeros, key=lambda pos: abs(pos - nominal))
        left = right = nearest
        while left > low and (left - 1) in zeros:
            left -= 1
        while right < high and (right + 1) in zeros:
            right += 1
        splits.append((left + right) // 2)
    splits.append(total)
    return splits


def _slice_grid_cells(sheet, rows, cols):
    xs = _grid_axis_splits(sheet, cols, horizontal=True)
    ys = _grid_axis_splits(sheet, rows, horizontal=False)
    return [
        [sheet.subsurface((xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r])) for c in range(cols)]
        for r in range(rows)
    ]


def _scale_dog_row(cells, scale, trailing_smoke=False):
    bounds = [cell.get_bounding_rect(min_alpha=20) for cell in cells]
    valid = [rect for rect in bounds if rect.width and rect.height]
    if not valid:
        fallback = pg.Surface((32, 32), pg.SRCALPHA)
        return tuple((fallback, (16, 31)) for _ in cells)
    union = valid[0].copy()
    for rect in valid[1:]:
        union.union_ip(rect)
    first = bounds[0] if bounds[0].width and bounds[0].height else union
    foot_x = (first.centerx - 8) if trailing_smoke else union.centerx
    foot_y = union.bottom
    scaled_w = max(1, round(union.width * scale))
    scaled_h = max(1, round(union.height * scale))
    anchor = (
        1 + round((foot_x - union.x) * scale),
        1 + round((foot_y - union.y) * scale),
    )
    frames = []
    for cell in cells:
        cropped = cell.subsurface(union).copy()
        resized = pg.transform.smoothscale(cropped, (scaled_w, scaled_h))
        padded = pg.Surface((scaled_w + 2, scaled_h + 2), pg.SRCALPHA)
        padded.blit(resized, (1, 1))
        frames.append((padded.convert_alpha(), anchor))
    return tuple(frames)


def _flip_dog_row(frames):
    flipped = []
    for surface, (ax, ay) in frames:
        mirrored = pg.transform.flip(surface, True, False).convert_alpha()
        flipped.append((mirrored, (mirrored.get_width() - ax, ay)))
    return tuple(flipped)


@lru_cache(maxsize=4)
def build_dog_animations(idle_sheet, walk_sheet, run_sheet, target_height=56):
    """Slice 8-direction idle (2x4), walk (8x4), and run (8x4, with RIGHT/DOWN_RIGHT flip fixes) sheets."""
    if idle_sheet is None or walk_sheet is None or run_sheet is None:
        return None
    idle_cells = _slice_grid_cells(idle_sheet, 2, 4)
    walk_cells = _slice_grid_cells(walk_sheet, 8, 4)
    run_cells = _slice_grid_cells(run_sheet, 8, 4)

    idle_up_h = max(1, idle_cells[0][1].get_bounding_rect(min_alpha=20).height)
    walk_up_h = max(1, max(c.get_bounding_rect(min_alpha=20).height for c in walk_cells[0]))
    run_up_h = max(1, max(c.get_bounding_rect(min_alpha=20).height for c in run_cells[0]))

    idle_scale = target_height / idle_up_h
    walk_scale = target_height / walk_up_h
    run_scale = target_height / run_up_h

    idle_anims = {}
    for row_idx, row_dirs in enumerate(DOG_IDLE_GRID_8):
        for col_idx, direction in enumerate(row_dirs):
            idle_anims[direction] = _scale_dog_row([idle_cells[row_idx][col_idx]], idle_scale)

    walk_anims = {
        direction: _scale_dog_row(walk_cells[row_idx], walk_scale)
        for row_idx, direction in enumerate(DOG_CLOCKWISE_8)
    }

    run_anims = {}
    for row_idx, direction in enumerate(DOG_CLOCKWISE_8):
        if direction in ("RIGHT", "DOWN_RIGHT"):
            continue
        run_anims[direction] = _scale_dog_row(run_cells[row_idx], run_scale, trailing_smoke=True)
    # Row 2 (RIGHT) and Row 3 (DOWN_RIGHT) face left in the source run sheet; mirror LEFT and DOWN_LEFT.
    run_anims["RIGHT"] = _flip_dog_row(run_anims["LEFT"])
    run_anims["DOWN_RIGHT"] = _flip_dog_row(run_anims["DOWN_LEFT"])

    return {
        "idle": idle_anims,
        "walk": walk_anims,
        "run": run_anims,
    }


@lru_cache(maxsize=4)
def build_capture_effect_art(effect_sheet, base_width=176):
    """Crop and scale the capture artwork, retaining its alpha and cloud-center anchor."""
    if effect_sheet is None:
        return None
    bounds = effect_sheet.get_bounding_rect(min_alpha=16)
    cropped = effect_sheet.subsurface(bounds).copy() if bounds.width and bounds.height else effect_sheet.copy()
    base_height = max(1, round(cropped.get_height() * base_width / cropped.get_width()))
    scaled = pg.transform.smoothscale(cropped, (base_width, base_height))
    padded = pg.Surface((base_width + 4, base_height + 4), pg.SRCALPHA)
    padded.blit(scaled, (2, 2))
    return padded.convert_alpha(), (0.393, 0.571)


@lru_cache(maxsize=1)
def capture_smoke_templates():
    """Pre-rendered warm off-white / light-tan cartoon dust puff surfaces (SRCALPHA, no set_alpha)."""
    templates = []
    specs = (
        (46, ((23, 25, 14, (186, 171, 152, 130)), (17, 23, 12, (226, 213, 196, 220)),
              (28, 22, 11, (226, 213, 196, 215)), (22, 18, 11, (245, 238, 226, 235)))),
        (40, ((20, 22, 12, (186, 171, 152, 125)), (15, 20, 10, (224, 210, 192, 215)),
              (25, 19, 10, (232, 220, 204, 220)), (20, 16, 9, (246, 239, 228, 235)))),
        (34, ((17, 18, 10, (190, 175, 156, 120)), (14, 17, 8, (228, 215, 198, 215)),
              (21, 16, 8, (236, 225, 210, 220)), (17, 14, 7, (247, 240, 230, 232)))),
    )
    for size, lobes in specs:
        puff = pg.Surface((size, size), pg.SRCALPHA)
        for cx, cy, radius, color in lobes:
            pg.draw.circle(puff, color, (cx, cy), radius)
        templates.append(puff.convert_alpha())
    return tuple(templates)


@lru_cache(maxsize=2)
def red_indicator_dot():
    """Pre-rendered glowing red lane indicator dot with soft red halo."""
    surface = pg.Surface((28, 28), pg.SRCALPHA)
    center = (14, 14)
    for radius, alpha in ((13, 36), (10, 72), (8, 128)):
        pg.draw.circle(surface, (255, 36, 28, alpha), center, radius)
    pg.draw.circle(surface, (255, 42, 34, 245), center, 5)
    pg.draw.circle(surface, (255, 206, 172, 235), (13, 13), 2)
    return surface


@lru_cache(maxsize=4)
def directional_animation(idle, walk, run, height, *, rear_walk_idle=False, mirror_run=False):
    if any(sheet is None for sheet in (idle, walk, run)):
        return None

    def frame(sheet, column, row, rows, mirror=False):
        w, h = sheet.get_size()
        left, right = column * w // 4, (column + 1) * w // 4
        top, bottom = row * h // rows, (row + 1) * h // rows
        pose = sheet.subsurface((left, top, right - left, bottom - top))
        bounds = pose.get_bounding_rect(min_alpha=48)
        if bounds.width and bounds.height:
            pose = pose.subsurface(bounds)
        size = max(1, round(pose.get_width() * height / pose.get_height())), height
        scaled = pg.transform.smoothscale(pose, size)
        return pg.transform.flip(scaled, True, False) if mirror else scaled

    idle_order = (3, 7, 6, 5, 4, 0, 1, 2)
    return {
        "idle": tuple((frame(walk, 0, 0, 8) if rear_walk_idle and angle == 6 else
                       frame(idle, order % 4, order // 4, 2),) for angle, order in enumerate(idle_order)),
        "walk": tuple(tuple(frame(walk, column, (angle + 2) % 8, 8) for column in range(4))
                      for angle in range(8)),
        "run": tuple(tuple(frame(run, column, (angle + 2) % 8, 8, mirror_run and angle in (0, 1)) for column in range(4))
                     for angle in range(8)),
    }


class ParkingGuard(Actor):
    alert_cue = PALDO_RED_ALERT
    is_dog = False

    def __init__(self, spawn=None, patrol=None, initial_heading=90, threshold=None,
                 return_hubs=(), lane_x=None, lane_dot_ys=()):
        super().__init__(data.GUARD_SPAWN if spawn is None else spawn)
        self.patrol = data.PATROL if patrol is None else tuple(patrol)
        self.threshold = data.STORAGE_THRESHOLD if (spawn is None and patrol is None and threshold is None) else threshold
        self.return_hubs = tuple(return_hubs)
        self.lane_x = lane_x
        self.lane_dot_ys = tuple(lane_dot_ys)
        self.clip = "guard_idle"
        self.state = "idle"
        self.vision_heading = initial_heading
        self.direction = heading_to_direction(initial_heading)
        self.timer = .8
        self.suspicion = 0
        self.previous_state = "idle"
        self.lost = 0
        self.index = (1 % len(self.patrol)) if self.position.distance_to(self.patrol[0]) < 4 else 0
        self.last_seen = self.position.copy()
        self.return_path = []

    @property
    def vision_state(self):
        return self.state if self.state in ("suspicious", "chase") else "patrol"

    def forward_lane_dots(self):
        if self.lane_x is None or not self.lane_dot_ys:
            return ()
        if self.state not in ("patrol", "idle", "suspicious") or abs(self.position.x - self.lane_x) > 24:
            return ()
        heading_deg = self.vision_heading % 360
        if heading_deg in (225, 270, 315):
            clearance = 52 if self.is_dog else 60
            ahead = [y for y in reversed(self.lane_dot_ys) if y < self.position.y - clearance]
            return tuple((self.lane_x, y) for y in ahead[:4])
        if heading_deg in (45, 90, 135):
            ahead = [y for y in self.lane_dot_ys if y > self.position.y + 10]
            return tuple((self.lane_x, y) for y in ahead[:4])
        return ()

    def steer(self, point, speed, dt, solids, clip):
        delta = pg.Vector2(point) - self.position
        if delta.length_squared():
            travel = delta.clamp_magnitude(speed * dt)
            start = self.position.copy()
            parking_advance(self.position, travel, solids)
            movement = self.position - start
            if movement.length_squared() > 1e-8:
                self.vision_heading = heading(movement)
            self.animate(clip, dt, movement)
        else:
            self.animate(clip, dt)

    @staticmethod
    def segment_clear(start, end, solids):
        return not any(wall.inflate(20, 22).clipline(start, end) for wall in solids)

    def route_to_patrol(self, solids):
        start = self.position
        path = []
        if self.threshold is not None:
            inner, outer = self.threshold
            if start.x < outer[0] - 28 and start.y < 198:
                if start.x < inner[0]:
                    path.append(inner)
                path.append(outer)
                start = pg.Vector2(outer)
        candidates = [i for i, point in enumerate(self.patrol)
                      if self.segment_clear(start, point, solids)]
        if candidates:
            self.index = min(candidates, key=lambda i: start.distance_to(self.patrol[i]))
            return path + [self.patrol[self.index]]
        if self.return_hubs:
            nodes = list(dict.fromkeys((*self.return_hubs, *self.patrol)))
            patrol_set = {point: idx for idx, point in enumerate(self.patrol)}
            queue = deque()
            visited = set()
            for node in sorted(nodes, key=lambda p: start.distance_to(p)):
                if self.segment_clear(start, node, solids):
                    queue.append((node, [node]))
                    visited.add(node)
            while queue:
                current, route = queue.popleft()
                if current in patrol_set:
                    self.index = patrol_set[current]
                    return path + route
                for nxt in nodes:
                    if nxt not in visited and self.segment_clear(current, nxt, solids):
                        visited.add(nxt)
                        queue.append((nxt, route + [nxt]))
        if self.threshold is not None:
            path.append((565, start.y))
        self.index = min(range(len(self.patrol)), key=lambda i: start.distance_to(self.patrol[i]))
        return path + [self.patrol[self.index]]

    def update(self, dt, player, solids, nav_grid=None):
        visible = can_see(self.position, self.vision_heading, player, solids)
        if visible and self.state in ("idle", "patrol", "return"):
            self.previous_state = self.state
            self.state = "suspicious"
            self.suspicion = data.SUSPICION_SECONDS
            self.animate("guard_alert", 0)
            return
        if self.state == "suspicious":
            if visible:
                self.suspicion = max(0, self.suspicion - dt)
                self.animate("guard_alert", dt)
                if self.suspicion == 0:
                    self.state, self.lost = "chase", 0
                    self.last_seen = player.copy()
                    self.animate("guard_run", 0)
                return
            self.state = self.previous_state
            self.suspicion = 0
        if self.state == "chase":
            if visible:
                self.last_seen = player.copy()
                self.lost = 0
            else:
                self.lost += dt
            if self.lost < data.LOST_SIGHT_SECONDS:
                self.steer(self.last_seen, data.CHASE_SPEED, dt, solids, "guard_run")
                return
            self.state = "return"
            self.return_path = self.route_to_patrol(solids)
        if self.state == "return":
            point = self.return_path[0]
            self.steer(point, data.PATROL_SPEED, dt, solids, "guard_walk")
            if self.position.distance_to(point) < 3:
                self.return_path.pop(0)
            if not self.return_path:
                self.state = "patrol"
            return
        if self.state == "idle":
            self.timer -= dt
            self.animate("guard_idle", dt)
            if self.timer <= 0:
                self.state = "patrol"
            return
        point = self.patrol[self.index]
        self.steer(point, data.PATROL_SPEED, dt, solids, "guard_walk")
        if self.position.distance_to(point) < 3:
            self.index = (self.index + 1) % len(self.patrol)
            self.state, self.timer = "idle", .42


class RoutedGuard(ParkingGuard):
    """Patrol a lane and use the navigation grid for pursuit, search, and return."""
    alert_seconds = data.DOG_ALERT_SECONDS
    chase_speed = data.DOG_CHASE_SPEED
    patrol_speed = data.DOG_PATROL_SPEED
    turn_pause = data.DOG_TURN_PAUSE
    walk_frame_seconds = data.DOG_WALK_FRAME_SECONDS
    run_frame_seconds = data.DOG_RUN_FRAME_SECONDS

    def __init__(self, spawn, patrol, initial_heading=270, return_hubs=(), lane_x=None, lane_dot_ys=()):
        super().__init__(spawn, patrol, initial_heading, None, return_hubs, lane_x, lane_dot_ys)
        self.initial_spawn = pg.Vector2(spawn)
        self.initial_heading = initial_heading
        self.direction = heading_to_direction_8(initial_heading)
        self.timer = .45
        self.is_moving = False
        self.anim_state = "idle"
        self.anim_age = 0.0
        self.frame_index = 0
        self.repath_timer = 0.0
        self.search_timer = 0.0
        self.search_phase = 0.0
        self.base_search_heading = initial_heading
        self.chase_path = []
        self.stuck_timer = 0.0

    def reset(self):
        self.position.update(self.initial_spawn)
        self.state = "idle"
        self.previous_state = "idle"
        self.vision_heading = self.initial_heading
        self.direction = heading_to_direction_8(self.initial_heading)
        self.timer = .45
        self.suspicion = 0.0
        self.lost = 0.0
        self.index = (1 % len(self.patrol)) if self.position.distance_to(self.patrol[0]) < 4 else 0
        self.last_seen = self.position.copy()
        self.is_moving = False
        self.anim_state = "idle"
        self.anim_age = 0.0
        self.frame_index = 0
        self.repath_timer = 0.0
        self.search_timer = 0.0
        self.search_phase = 0.0
        self.base_search_heading = self.initial_heading
        self.chase_path.clear()
        self.return_path.clear()
        self.stuck_timer = 0.0

    @property
    def vision_state(self):
        if self.state == "chase":
            return "chase"
        if self.state in ("suspicious", "search"):
            return "suspicious"
        return "patrol"

    def sync_animation(self, dt):
        if self.state == "chase":
            target = "run"
            frame_seconds = self.run_frame_seconds
        elif self.state in ("patrol", "return"):
            target = "walk"
            frame_seconds = self.walk_frame_seconds
        else:
            target = "idle"
            frame_seconds = None

        if target != self.anim_state:
            self.anim_state = target
            self.anim_age = 0.0
        elif frame_seconds is not None:
            self.anim_age += dt

        if frame_seconds is None:
            self.frame_index = 0
        else:
            self.frame_index = int((self.anim_age + 1e-9) / frame_seconds) % 4

    def steer_route(self, point, speed, dt, solids):
        delta = pg.Vector2(point) - self.position
        if delta.length_squared() <= 1e-6:
            self.is_moving = False
            return 0.0
        travel = delta.clamp_magnitude(speed * dt)
        start = self.position.copy()
        parking_advance(self.position, travel, solids)
        movement = self.position - start
        moved = movement.length()
        if moved > 1e-4:
            self.vision_heading = heading(movement)
            self.direction = vector_to_direction_8(movement)
            self.is_moving = True
        else:
            self.is_moving = False
        return moved

    def plan_path(self, target, solids, nav_grid):
        if self.segment_clear(self.position, target, solids):
            return [tuple(target)]
        if nav_grid is not None:
            return nav_grid.find_path(self.position, target)
        return [tuple(target)]

    def update(self, dt, player, solids, nav_grid=None):
        visible = can_see(self.position, self.vision_heading, player, solids)
        if visible and self.state in ("idle", "patrol", "return"):
            self.previous_state = self.state
            self.state = "suspicious"
            self.suspicion = self.alert_seconds
            self.is_moving = False
            to_player = player - self.position
            if to_player.length_squared() > 1e-6:
                self.vision_heading = heading(to_player)
                self.direction = vector_to_direction_8(to_player)
            self.sync_animation(0.0)
            return
        if self.state == "suspicious":
            self.is_moving = False
            if visible:
                self.suspicion = max(0.0, self.suspicion - dt)
                if self.suspicion == 0.0:
                    self.state = "chase"
                    self.last_seen = player.copy()
                    self.repath_timer = 0.0
                    self.stuck_timer = 0.0
                    self.chase_path = self.plan_path(self.last_seen, solids, nav_grid)
                self.sync_animation(dt)
                return
            self.state = self.previous_state
            self.suspicion = 0.0
            self.sync_animation(0.0)
            return
        if self.state == "chase":
            if visible:
                self.last_seen = player.copy()
                self.stuck_timer = 0.0
            self.repath_timer -= dt
            if self.repath_timer <= 0.0 or not self.chase_path:
                self.repath_timer = data.DOG_REPATH_SECONDS
                self.chase_path = self.plan_path(self.last_seen, solids, nav_grid)
            moved = 0.0
            if self.chase_path:
                waypoint = self.chase_path[0]
                moved = self.steer_route(waypoint, self.chase_speed, dt, solids)
                if self.position.distance_to(waypoint) < 10:
                    self.chase_path.pop(0)
            if not visible:
                if moved < 0.25 and dt > 0:
                    self.stuck_timer += dt
                else:
                    self.stuck_timer = 0.0
                if self.position.distance_to(self.last_seen) < 14 or not self.chase_path or self.stuck_timer > 0.6:
                    self.state = "search"
                    self.search_timer = data.DOG_SEARCH_SECONDS
                    self.search_phase = 0.0
                    self.base_search_heading = self.vision_heading
                    self.is_moving = False
            self.sync_animation(dt)
            return
        if self.state == "search":
            self.is_moving = False
            if visible:
                self.state = "chase"
                self.last_seen = player.copy()
                self.repath_timer = 0.0
                self.stuck_timer = 0.0
                self.chase_path = self.plan_path(self.last_seen, solids, nav_grid)
                self.sync_animation(0.0)
                return
            self.search_timer -= dt
            self.search_phase += dt
            sweep = (-45, 45, 0)[int(self.search_phase / 0.55) % 3]
            self.vision_heading = (self.base_search_heading + sweep) % 360
            self.direction = heading_to_direction_8(self.vision_heading)
            if self.search_timer <= 0.0:
                self.state = "return"
                self.index = min(range(len(self.patrol)), key=lambda i: self.position.distance_to(self.patrol[i]))
                self.return_path = self.plan_path(self.patrol[self.index], solids, nav_grid)
            self.sync_animation(dt)
            return
        if self.state == "return":
            if self.return_path:
                waypoint = self.return_path[0]
                self.steer_route(waypoint, self.patrol_speed, dt, solids)
                if self.position.distance_to(waypoint) < 10:
                    self.return_path.pop(0)
            if not self.return_path:
                self.position.update(self.patrol[self.index])
                self.index = (self.index + 1) % len(self.patrol)
                self.state = "idle"
                self.timer = self.turn_pause
                self.is_moving = False
                next_vec = pg.Vector2(self.patrol[self.index]) - self.position
                if next_vec.length_squared() > 1e-6:
                    self.vision_heading = heading(next_vec)
                    self.direction = vector_to_direction_8(next_vec)
            self.sync_animation(dt)
            return
        if self.state == "idle":
            self.is_moving = False
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = "patrol"
            self.sync_animation(dt)
            return
        point = self.patrol[self.index]
        self.steer_route(point, self.patrol_speed, dt, solids)
        if self.position.distance_to(point) < 3:
            self.position.update(point)
            self.index = (self.index + 1) % len(self.patrol)
            self.state = "idle"
            self.timer = self.turn_pause
            self.is_moving = False
            next_vec = pg.Vector2(self.patrol[self.index]) - self.position
            if next_vec.length_squared() > 1e-6:
                self.vision_heading = heading(next_vec)
                self.direction = vector_to_direction_8(next_vec)
        self.sync_animation(dt)


class GuardDog(RoutedGuard):
    alert_cue = DOG_RED_ALERT
    is_dog = True


class ArchivistGuard(RoutedGuard):
    alert_cue = RED_ALERT
    alert_seconds = data.SUSPICION_SECONDS
    chase_speed = data.CHASE_SPEED
    patrol_speed = data.PATROL_SPEED
    turn_pause = .42
    walk_frame_seconds = .12
    run_frame_seconds = .08


def alpha_scaled(image, alpha):
    """Return a copy of a per-pixel-alpha image with its alpha multiplied (no set_alpha)."""
    alpha = max(0, min(255, round(alpha)))
    if alpha >= 255:
        return image
    copy = image.copy()
    copy.fill((255, 255, 255, alpha), special_flags=pg.BLEND_RGBA_MULT)
    return copy


def room_fog_surface(size):
    """Dark opaque roof overlay rendered over unentered side rooms."""
    # Plain opaque surface (no per-pixel alpha), so surface-level set_alpha fades it safely.
    surface = opaque_surface(size)
    surface.fill((12, 16, 20))
    pg.draw.rect(surface, (28, 34, 42), surface.get_rect(), 2)
    return surface


class Hall:
    documents = data.PAGES

    def __init__(self, app, collected_ids=(), level_id="senate_hall"):
        self.app = app
        self.config = data.get_level(level_id)
        self.level_id = self.config.level_id
        self.in_senate = self.level_id == "senate_hall"
        self.player = Actor(self.config.spawn)
        self.walls = tuple(map(pg.Rect, self.config.walls))
        self.solids = self.walls + tuple(map(pg.Rect, self.config.furniture))
        self.footprint = body if self.in_senate else parking_body
        self.advance_player = advance if self.in_senate else parking_advance
        self.captor = None
        self.dog = None
        self.archivist = None
        self.doors = []
        self.nav_grid = None
        if self.in_senate:
            self.navigation = NavigationGrid(self.config.size, self.solids)
            self.guards = [Guard(self.navigation)]
            door_art = {side: tuple(map(app.art.load, paths)) for side, paths in ROOM_DOORS.items()}
            self.doors = [RoomDoor(door, *door_art[door.side]) for door in data.DOORWAYS]
        else:
            self.documents = self.config.pages
            self.guards = []
            for plan in self.config.guards:
                if plan.kind == "dog":
                    guard = GuardDog(plan.spawn, plan.patrol, plan.initial_heading,
                                     self.config.return_hubs, plan.lane_x, plan.lane_dot_ys)
                    self.dog = guard
                elif plan.kind == "archivist":
                    guard = ArchivistGuard(plan.spawn, plan.patrol, plan.initial_heading,
                                           self.config.return_hubs, plan.lane_x, plan.lane_dot_ys)
                    self.archivist = guard
                else:
                    guard = ParkingGuard(plan.spawn, plan.patrol, plan.initial_heading, plan.threshold,
                                         self.config.return_hubs, plan.lane_x, plan.lane_dot_ys)
                self.guards.append(guard)
            if any(isinstance(guard, RoutedGuard) for guard in self.guards):
                self.nav_grid = NavGrid(self.config.size, self.solids)
            if self.config.doors:
                door_art = {side: tuple(map(app.art.load, paths)) for side, paths in ROOM_DOORS.items()}
                self.doors = [RoomDoor(door, *door_art[door.side], world_coordinates=True)
                              for door in self.config.doors]
        self.guard = self.guards[0]
        art = app.art
        if self.dog is not None:
            self.dog_anims = build_dog_animations(
                art.load(data.DOG_IDLE_SHEET),
                art.load(data.DOG_WALK_SHEET),
                art.load(data.DOG_RUN_SHEET),
                56,
            )
        else:
            self.dog_anims = None
        self.capture_effect_art = build_capture_effect_art(art.load(data.CAPTURE_EFFECT_ART))
        self.capture_smoke = capture_smoke_templates()
        if self.archivist is not None:
            self.archivist_animation = directional_animation(
                *(app.art.load(path) for path in data.ARCHIVIST_SHEETS), 65, rear_walk_idle=True
            )
        else:
            self.archivist_animation = None
        self.capture_effect_active = False
        self.capture_effect_age = 0.0
        self.capture_effect_point = pg.Vector2()
        self.capture_smoke_puffs = []
        self.red_dot = red_indicator_dot() if not self.in_senate else None
        self.rooms = self.config.rooms
        spawn_rect = self.footprint(self.player.position)
        self.room_alphas = [0.0 if room.trigger_rect.colliderect(spawn_rect) else 255.0 for room in self.rooms]
        self.room_surfaces = tuple(room_fog_surface(room.fog_rect.size) for room in self.rooms)
        self.debug_collision = False
        self.debug_grid = None
        self.pages = set(self.documents).intersection(collected_ids)
        self.hud = GameplayHUD(app.hud_art, WIDTH, HEIGHT, self.documents, self.pages)
        self.sprint = SprintController()
        self.sprint_steps = FootstepCadence(data.SPRINT_NOISE_INTERVAL)
        self.noises = ()
        self.noise_waves = []
        self.noise_surface = None
        self.active_milliseconds = 0
        self.result = None
        self.message = ""
        self.message_time = 0
        self.effect = None
        self.outcome = None
        self.paused = False
        self.camera = self.camera_target()
        source = art.load(self.config.map_path)
        self.map, self.foreground = None, []
        if source and self.in_senate:
            self.map, self.foreground = hall_layers(source)
        elif source:
            self.map = opaque_surface(self.config.size)
            self.map.blit(pg.transform.smoothscale(source, self.config.size), (0, 0))
        source = art.load(PAGE)
        bounds = source.get_bounding_rect(16) if source else None
        self.page = None
        if bounds:
            artwork = source.subsurface(bounds)
            self.page = pg.transform.smoothscale(artwork, fitted(artwork, (0, 0, 42, 35)).size)
        self.page_glow = pg.Surface((60, 51), pg.SRCALPHA)
        for inset in range(17):
            alpha = round(112 * (inset / 16) ** 2)
            halo = self.page_glow.get_rect().inflate(-2 * inset, -2 * inset)
            pg.draw.ellipse(self.page_glow, (255, 191, 58, alpha), halo)

    @property
    def door_blockers(self):
        return tuple(door.barrier for door in self.doors if door.blocked)

    def camera_target(self):
        x, y = self.player.position
        width, height = self.config.size
        return pg.Vector2(max(0, min(width - VIEW.width, x - VIEW.width / 2)),
                          max(0, min(height - VIEW.height, y - CAMERA_FOCUS_Y)))

    @property
    def near_exit(self):
        return self.player.position.distance_to(self.config.exit) <= self.config.exit_radius

    @property
    def exit_guarded(self):
        zone = self.config.dog_exit_zone
        return zone is not None and self.dog is not None and zone.colliderect(self.footprint(self.dog.position))

    @property
    def elapsed(self):
        return self.active_milliseconds / 1000

    def advance_clock(self, milliseconds):
        if not self.paused and not self.outcome:
            self.active_milliseconds += milliseconds

    def interact(self):
        if not self.near_exit or self.paused or self.outcome:
            return
        if self.exit_guarded:
            return
        self.finish_attempt(was_caught=False)

    def clear_capture_particles(self):
        """Clear capture smoke and return the dog's pause animation to its first frame."""
        self.capture_smoke_puffs.clear()
        if self.dog is not None and not self.outcome:
            self.dog.anim_age = 0.0
            self.dog.frame_index = 0

    def reset_dog_state(self):
        """Clear the capture sequence and reset the dog's AI and animation."""
        self.capture_effect_active = False
        self.capture_effect_age = 0.0
        self.capture_smoke_puffs.clear()
        if self.dog is not None:
            self.dog.reset()

    def start_capture_effect(self, capture_point):
        self.capture_effect_active = True
        self.capture_effect_age = 0.0
        self.capture_effect_point = pg.Vector2(capture_point)
        self.capture_smoke_puffs = []
        puff_count = 12
        for idx in range(puff_count):
            base_angle = (2.0 * math.pi * idx) / puff_count
            jitter = ((idx % 3) - 1) * 0.09
            angle = base_angle + jitter
            in_bubble_quadrant = math.cos(angle) > 0.15 and math.sin(angle) < -0.15
            self.capture_smoke_puffs.append({
                "angle": angle,
                "start_radius": 28.0 + (idx % 3) * 6.0,
                "travel": 46.0 + (idx % 4) * 10.0,
                "delay": (idx % 3) * 0.025,
                "duration": 0.88 + (idx % 3) * 0.07,
                "start_scale": 0.56 + (idx % 2) * 0.08,
                "end_scale": 1.38 + (idx % 3) * 0.12,
                "peak_alpha": 196 - (idx % 3) * 16,
                "variant": idx % 3,
                "foreground": (idx % 3 == 0) and not in_bubble_quadrant,
            })

    def finish_attempt(self, was_caught, captor=None):
        if self.result is not None:
            return
        self.result = LevelResult(self.level_id, self.elapsed, frozenset(self.pages),
                                  frozenset(self.documents), was_caught)
        if was_caught:
            self.captor = captor or self.guard
            self.app.audio.captor_caught(
                alert_cue=self.captor.alert_cue, red_detected=self.captor.state == "chase"
            )
            self.outcome = "caught"
            self.captor.state = "caught"
            self.player.animate("caught", 0)
            if isinstance(self.captor, RoutedGuard):
                self.captor.sync_animation(0.0)
            else:
                self.captor.animate("guard_caught", 0)
            self.start_capture_effect((self.player.position + self.captor.position) * 0.5)
        else:
            self.app.audio.stop(keep_red_alert=True)
            self.app.audio.play_sequence("exit_open", distance=self.player.position.distance_to(self.config.exit))
            self.outcome = "victory"
            self.player.animate("victory", 0)
        self.app.record_result(self.result)

    def handle(self, event, point):
        if self.outcome:
            return
        previous_hover = self.hud.hovered
        overlay = self.hud.handle_mouse(event, point)
        if event.type == pg.MOUSEMOTION and self.hud.hovered and previous_hover != self.hud.hovered:
            self.app.audio.play("ui_hover")
        if overlay:
            self.app.audio.play("ui_click")
            self.app.pause(self, overlay)
        elif event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            self.app.pause(self)
        elif event.type == pg.KEYDOWN and event.key == pg.K_F3 and not getattr(event, "repeat", False):
            self.debug_collision = not self.debug_collision
        elif event.type == pg.KEYDOWN and event.key == pg.K_e and not getattr(event, "repeat", False):
            self.interact()

    def update(self, dt, keys=None, *, count_time=True):
        if self.paused:
            return
        self.hud.folder.update(dt)
        if self.outcome == "caught":
            if not self.capture_effect_active:
                return
            self.capture_effect_age += dt
            self.capture_smoke_puffs = [
                puff for puff in self.capture_smoke_puffs
                if self.capture_effect_age < puff["delay"] + puff["duration"]
            ]
            self.player.animate("caught", dt)
            duration = data.CAPTURE_EFFECT_SECONDS
            if not isinstance(self.captor, RoutedGuard):
                self.captor.animate("guard_caught", dt)
                duration = max(duration, self.app.art.duration("caught"))
            if self.capture_effect_age >= duration:
                self.capture_effect_active = False
                self.capture_smoke_puffs.clear()
                self.app.show_result(self.result)
            return
        if self.outcome == "victory":
            self.player.animate(self.outcome, dt)
            if self.player.age >= self.app.art.duration(self.outcome):
                self.app.show_result(self.result)
            return
        if keys is None:
            keys = pg.key.get_pressed()
        if count_time:
            self.advance_clock(round(dt * 1000))
        self.message_time -= dt
        occupants = (self.player.position, *(guard.position for guard in self.guards))
        for door in self.doors:
            cue = door.update(dt, occupants)
            if cue:
                distance = self.player.position.distance_to(door.barrier.center)
                self.app.audio.play(cue, distance=distance)
        doors = self.door_blockers
        solids = self.solids + doors
        vector = pg.Vector2(
            int(keys[pg.K_d] or keys[pg.K_RIGHT]) - int(keys[pg.K_a] or keys[pg.K_LEFT]),
            int(keys[pg.K_s] or keys[pg.K_DOWN]) - int(keys[pg.K_w] or keys[pg.K_UP]),
        )
        sprint_time = walking_time_moved = 0.0
        sprint_position = None
        audio = self.app.audio
        step_origin = self.player.position.copy() if audio.footstep_debug else None
        if vector.length_squared():
            direction = vector.normalize()
            requested = keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]
            sprint_time = self.sprint.budget(dt, requested)
            if sprint_time:
                before = self.player.position.copy()
                self.advance_player(self.player.position, direction * data.RUN_SPEED * sprint_time, solids)
                if self.player.position == before:
                    sprint_time = 0.0
                else:
                    sprint_position = tuple(self.player.position)
            walking_time = dt - sprint_time
            if walking_time:
                before = self.player.position.copy()
                self.advance_player(self.player.position, direction * data.WALK_SPEED * walking_time, solids)
                if self.player.position != before:
                    walking_time_moved = walking_time
        if self.in_senate:
            self.update_sprint_noise(dt, sprint_time, sprint_position)
        sprint_remaining = self.sprint.remaining
        self.sprint.update(dt, sprint_time)
        audio.update_footsteps(
            walking_time_moved, sprint_time,
            displacement=round(self.player.position.distance_to(step_origin), 2) if step_origin is not None else None,
            sprint_state=self.sprint.state.name if audio.footstep_debug else None,
        )
        if sprint_time and sprint_remaining > 0 and self.sprint.state is SprintState.COOLDOWN:
            self.app.audio.play("sprint_exhausted")
        self.hud.controls.update(dt, keys, self.sprint.state)
        if vector.length_squared():
            running = self.sprint.state is SprintState.SPRINTING
            self.player.animate("alternate_run" if running else "walk", dt, vector)
        else:
            self.player.animate("idle", dt)
        self.camera = self.camera.lerp(self.camera_target(), 1 - math.exp(-8 * dt))
        player_rect = self.footprint(self.player.position)
        if self.rooms and dt > 0:
            fade_step = (255.0 / data.ROOM_FADE_SECONDS) * dt
            for index, room in enumerate(self.rooms):
                alpha = self.room_alphas[index]
                if room.trigger_rect.colliderect(player_rect):
                    self.room_alphas[index] = max(0.0, alpha - fade_step)
                else:
                    self.room_alphas[index] = min(255.0, alpha + fade_step)
        for guard in self.guards:
            previous_state = guard.state
            if self.in_senate:
                guard.update(dt, self.player.position, self.solids, doors, noises=self.noises, walls=self.walls)
            else:
                guard.update(dt, self.player.position, solids, self.nav_grid)
            self.app.audio.captor_transition(previous_state, guard.state, alert_cue=guard.alert_cue)
            if player_rect.colliderect(self.footprint(guard.position)):
                self.finish_attempt(was_caught=True, captor=guard)
                return
        self.app.audio.update_pursuit(guard.state for guard in self.guards)
        for name, point in self.documents.items():
            if name not in self.pages and player_rect.colliderect(pg.Rect(point[0]-13, point[1]-13, 26, 26)):
                self.pages.add(name)
                cue = "all_documents_collected" if len(self.pages) == len(self.documents) else "document_pickup"
                self.app.audio.play(cue)
                self.effect = point, self.elapsed
                self.message = "Document recovered"
                self.message_time = 1.2
        self.hud.folder.set_collection(self.pages)

    def update_sprint_noise(self, dt, sprint_time, sprint_position):
        self.noises = ()
        if self.sprint_steps.step(sprint_time):
            self.noises = (sprint_position,)
        self.noise_waves = [(point, age + dt) for point, age in self.noise_waves
                            if age + dt < data.NOISE_WAVE_SECONDS]
        if data.SHOW_NOISE_WAVES:
            self.noise_waves.extend((point, 0.0) for point in self.noises)

    def draw_noise_waves(self, screen):
        if not self.noise_waves or not data.SHOW_NOISE_WAVES:
            return
        maximum = data.HEARING_RADIUS
        if self.noise_surface is None:
            self.noise_surface = pg.Surface((2 * maximum + 1,) * 2, pg.SRCALPHA)
        wave = self.noise_surface
        for point, age in self.noise_waves:
            fraction = age / data.NOISE_WAVE_SECONDS
            radius = max(4, round(maximum * fraction))
            wave.fill((0, 0, 0, 0))
            pg.draw.circle(wave, (255, 234, 172, round(105 * (1 - fraction))),
                           (maximum, maximum), radius, 2)
            screen.blit(wave, wave.get_rect(center=self.project(point)))

    def draw_hearing_debug(self, screen):
        guard = self.guard
        center = self.project(guard.position)
        pg.draw.circle(screen, "#ffe8a5", center, guard.hearing_radius, 1)
        for point in self.noises:
            pg.draw.circle(screen, "#ffc36b", self.project(point), 8, 2)
        if guard.last_heard is not None:
            target = self.project(guard.last_heard)
            pg.draw.circle(screen, "#ffd662", target, 5, 1)
            if guard.investigating:
                pg.draw.line(screen, "#ffd662", center, target, 1)
        sample = guard.sound_sample
        if sample is not None and sample[1] < 1:
            pg.draw.line(screen, "#eab47f", center, self.project(sample[0]), 1)
        text = f"{guard.state.title()}  |  Investigate {guard.investigation_remaining:.1f}s"
        if sample is not None:
            text += f"  |  Sound {sample[1]:.0%}"
        pg.draw.rect(screen, INK, (315, 80, 330, 26), border_radius=6)
        label(screen, text, (325, 86), 18)

    def project(self, point):
        return round(point[0]) - round(self.camera.x), round(point[1]) - round(self.camera.y)

    def draw_patrol_dots(self, screen):
        active = self.guard.active_patrol_segment
        active_dots = () if active is None else data.PATROL_SEGMENTS[active]
        for point in data.PATROL_DOTS:
            color = PATROL_RED if point in active_dots else PATROL_WHITE
            pg.draw.circle(screen, color, self.project(point), 4)

    def draw_collision_debug(self, screen):
        if self.debug_grid is None:
            connected = self.navigation.reachable(data.SPAWN)
            self.debug_grid = pg.Surface(data.SIZE, pg.SRCALPHA)
            for y in range(0, data.SIZE[1], GRID_STEP * 2):
                for x in range(0, data.SIZE[0], GRID_STEP * 2):
                    point = (x, y)
                    if point in connected:
                        color = (128, 255, 164, 130)
                    elif self.navigation.open_node(point):
                        color = (255, 208, 55, 160)
                    else:
                        color = (247, 65, 84, 155)
                    pg.draw.rect(self.debug_grid, color, (x, y, 2, 2))
        screen.blit(self.debug_grid, self.project((0, 0)))
        for room in data.ROOMS:
            box = pg.Rect(data.world_rect(room.bounds))
            rect = pg.Rect(self.project(box.topleft), box.size)
            pg.draw.rect(screen, "#ded7ff", rect, 1)
            if -8 <= rect.top < VIEW.bottom and rect.colliderect(VIEW):
                label(screen, room.name, (max(rect.left, 0) + 6, max(rect.top, 0) + 7), 17, "#ded7ff")
        groups = (
            (data.WALLS, "#ff4949"),
            (data.FURNITURE, "#ff9b35"),
            ([data.world_rect(door.bounds) for door in data.DOORWAYS], "#4fff8d"),
            ([door.trigger for door in self.doors], "#ffdb72"),
            (self.door_blockers, "#ff66c2"),
            ([body(self.player.position)], "#3fbfff"),
            ([body(self.guard.position)], "#d482ff"),
        )
        for boxes, color in groups:
            for box in map(pg.Rect, boxes):
                pg.draw.rect(screen, color, pg.Rect(self.project(box.topleft), box.size), 2)
        patrol = [self.project(segment[0]) for segment in data.PATROL_SEGMENTS]
        pg.draw.lines(screen, "#b888ff", True, patrol, 1)
        for index, point in enumerate(patrol, 1):
            pg.draw.circle(screen, "#d482ff", point, 7, 2)
            label(screen, str(index), (point[0], point[1] - 12), 17, "#d482ff", True)
        for name, point in self.documents.items():
            if name not in self.pages:
                pg.draw.circle(screen, "#ffe76b", self.project(point), 13, 1)
        mouse = self.app.logical(pg.mouse.get_pos())
        mouse_text = "outside view"
        if mouse is not None:
            x, y = pg.Vector2(mouse) + self.camera
            mouse_text = f"{x:.1f}, {y:.1f}"
        x, y = self.player.position
        pg.draw.rect(screen, INK, (329, 8, 302, 69), border_radius=6)
        label(screen, f"Player {x:.1f}, {y:.1f}", (356, 14), 20, "#3fbfff")
        label(screen, f"Mouse  {mouse_text}", (356, 35), 20)
        label(screen, "Green grid: Walkable   Red grid: Blocked", (343, 57), 17)

    def draw(self, screen):
        screen.set_clip(VIEW)
        screen.fill(self.config.background_color, VIEW)
        if self.map:
            screen.blit(self.map, self.project((0, 0)))
        else:
            for wall in self.solids:
                pg.draw.rect(screen, "#a3784f", pg.Rect(self.project(wall.topleft), wall.size))
            label(screen, "TEMPORARY MAP", (20, 103))
        if self.in_senate:
            self.draw_patrol_dots(screen)
        if not self.outcome:
            blockers = self.solids + self.door_blockers
            for guard in self.guards:
                self.app.vision.draw(screen, self.project(guard.position), guard.position,
                                     guard.vision_heading, guard.vision_state, blockers)
            if self.red_dot is not None:
                pulse = round(215 + 40 * (0.5 + 0.5 * math.sin(self.elapsed * 7.5)))
                dot_image = alpha_scaled(self.red_dot, pulse)
                for guard in self.guards:
                    for dot in guard.forward_lane_dots():
                        screen.blit(dot_image, dot_image.get_rect(center=self.project(dot)))
        if self.in_senate and not self.outcome:
            self.draw_noise_waves(screen)
        exit_point = self.project(self.config.exit)
        color = "#9ce4ad"
        sign = pg.Rect(0, 0, 54, 24)
        sign.midbottom = (exit_point[0], exit_point[1] - 10)
        pg.draw.rect(screen, INK, sign, border_radius=6)
        pg.draw.rect(screen, color, sign, width=2, border_radius=6)
        label(screen, "EXIT", sign.center, 19, color, True)
        for name, point in self.documents.items():
            if name not in self.pages:
                bob = math.sin(self.elapsed * 3 + point[0] * .03) * 4
                x, y = self.project((point[0], point[1] + bob))
                screen.blit(self.page_glow, self.page_glow.get_rect(center=(x, y)))
                if self.page:
                    screen.blit(self.page, self.page.get_rect(center=(x, y)))
                else:
                    pg.draw.rect(screen, CREAM, (x-8, y-11, 16, 21), border_radius=2)
                    for offset in (-4, 0, 4):
                        pg.draw.line(screen, "#805839", (x-5, y+offset), (x+5, y+offset))
        if self.effect:
            point, start = self.effect
            age = self.elapsed - start
            if age < .45:
                fading = alpha_scaled(self.page_glow, round(255 * (1 - age / .45)))
                screen.blit(fading, fading.get_rect(center=self.project(point)))
        layers = [(depth, image, self.project(point)) for depth, image, point in self.foreground]
        layers.extend(layer for door in self.doors if (layer := door.draw_layer(self.project)))
        actors = [(guard, 65) for guard in self.guards] + [(self.player, 59)]
        replace_caught_sprites = (self.capture_effect_active and self.capture_effect_art is not None
                                  and isinstance(self.captor, RoutedGuard))
        for actor, height in actors:
            if replace_caught_sprites and actor in (self.player, self.captor):
                continue
            foot = self.project(actor.position)
            if actor is self.dog and self.dog_anims is not None:
                clip = "idle" if self.paused or self.outcome else actor.anim_state
                frames = self.dog_anims[clip].get(actor.direction) or self.dog_anims["idle"]["DOWN"]
                index = 0 if clip == "idle" else actor.frame_index % len(frames)
                frame, (ax, ay) = frames[index]
                layers.append((actor.position.y, frame, (foot[0] - ax, foot[1] - ay)))
                continue
            if actor is self.dog:
                frame = self.app.art.placeholder()
            elif actor is self.archivist and self.archivist_animation:
                clip = "idle" if self.paused or self.outcome else actor.anim_state
                poses = self.archivist_animation[clip][actor.vision_heading // 45 % 8]
                frame = poses[0 if clip == "idle" else actor.frame_index % len(poses)]
            else:
                direction = heading_to_direction(actor.vision_heading) if actor is self.archivist else actor.direction
                frame = self.app.art.actor(actor.clip, direction, actor.age, height, bool(self.outcome))
            layers.append((actor.position.y, frame, frame.get_rect(midbottom=foot)))
        for _, image, point in sorted(layers, key=lambda layer: layer[0]):
            screen.blit(image, point)
        if not self.outcome:
            for guard in self.guards:
                if guard.vision_state not in ("suspicious", "chase"):
                    continue
                x, y = self.project(guard.position)
                height = 66 if guard is self.dog else 77
                alert = guard.vision_state == "chase"
                color = PATROL_RED if alert else "#ffdb67"
                label(screen, "!" if alert else "?", (x, y - height), 28, color, True)
        for room, alpha, surface in zip(self.rooms, self.room_alphas, self.room_surfaces):
            rounded = round(alpha)
            if rounded > 0:
                surface.set_alpha(rounded)
                screen.blit(surface, self.project(room.fog_rect.topleft))
        if self.capture_effect_active:
            self.draw_capture_effect(screen)
        if self.debug_collision and self.in_senate:
            self.draw_collision_debug(screen)
            self.draw_hearing_debug(screen)
        screen.set_clip(None)

        message = self.message if self.message_time > 0 else ""
        if self.near_exit and self.exit_guarded:
            message = "Exit guarded! Wait for the dog to move down the aisle."
        elif not message and self.near_exit:
            message = "Press E to open the exit."
        if self.outcome:
            message = "Caught! The documents were taken back." if self.outcome == "caught" else "Exit open!"
        if message:
            lines = message.splitlines()
            height = 16 + 20 * len(lines)
            banner = pg.Rect((WIDTH - 510) // 2, HEIGHT - 24 - height, 510, height)
            pg.draw.rect(screen, INK, banner, border_radius=10)
            for i, line in enumerate(lines):
                label(screen, line, (banner.centerx, banner.y + 18 + i * 20), 23, center=True)
        self.hud.draw(screen, None if self.outcome else self.sprint)

    def _draw_smoke_ring(self, screen, center_x, center_y, foreground):
        if not self.capture_smoke:
            return
        age = self.capture_effect_age
        for puff in self.capture_smoke_puffs:
            if puff.get("foreground", False) != foreground:
                continue
            local_age = age - puff["delay"]
            if local_age <= 0.0 or local_age >= puff["duration"]:
                continue
            progress = local_age / puff["duration"]
            ease = 1.0 - (1.0 - progress) ** 2.3
            radius = puff["start_radius"] + puff["travel"] * ease
            px = center_x + math.cos(puff["angle"]) * radius
            py = center_y + math.sin(puff["angle"]) * radius * 0.84
            scale = puff["start_scale"] + (puff["end_scale"] - puff["start_scale"]) * ease
            fade_in = min(1.0, progress / 0.12)
            fade_out = (1.0 - progress) ** 1.45
            alpha = round(puff["peak_alpha"] * fade_in * fade_out)
            if alpha <= 2:
                continue
            template = self.capture_smoke[puff["variant"] % len(self.capture_smoke)]
            pw = max(2, round(template.get_width() * scale))
            ph = max(2, round(template.get_height() * scale))
            scaled_puff = pg.transform.smoothscale(template, (pw, ph))
            faded_puff = alpha_scaled(scaled_puff, alpha)
            screen.blit(faded_puff, faded_puff.get_rect(center=(round(px), round(py))))

    def draw_capture_effect(self, screen):
        """Draw the alert bubble and expanding ring of smoke around the capture point."""
        center_x, center_y = self.project((self.capture_effect_point.x, self.capture_effect_point.y - 24))
        age = self.capture_effect_age
        self._draw_smoke_ring(screen, center_x, center_y, foreground=False)

        if self.capture_effect_art is not None:
            base_surface, (anchor_rx, anchor_ry) = self.capture_effect_art
            if age < 0.20:
                t = max(0.0, age / 0.20)
                ease_out = 1.0 - (1.0 - t) ** 3
                scale = 0.50 + 0.50 * ease_out + 0.06 * math.sin(t * math.pi)
            else:
                scale = 1.0 + 0.018 * math.sin((age - 0.20) * 16.0)
            shake_x = round(math.sin(age * 62.0) * 2.6)
            shake_y = round(math.cos(age * 79.0) * 2.2)
            ew = max(4, round(base_surface.get_width() * scale))
            eh = max(4, round(base_surface.get_height() * scale))
            cloud = pg.transform.smoothscale(base_surface, (ew, eh))
            draw_rect = pg.Rect(
                center_x + shake_x - round(ew * anchor_rx),
                center_y + shake_y - round(eh * anchor_ry),
                ew,
                eh,
            )
            draw_rect.clamp_ip(VIEW.inflate(-8, -8))
            screen.blit(cloud, draw_rect)

        self._draw_smoke_ring(screen, center_x, center_y, foreground=True)
