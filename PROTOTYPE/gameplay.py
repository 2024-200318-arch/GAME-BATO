"""World simulation and playable level scenes."""
from collections import deque
from functools import lru_cache
import heapq
import math

import pygame as pg

from assets import DOOR, PAGE, ROOM_DOORS, fitted, opaque_surface
from hall_art import hall_layers
from hud import GameplayHUD
import level_data as data
from level_result import LevelResult
from navigation import GRID_STEP, NavigationGrid, advance, body
from room_doors import RoomDoor, door_frames
from sprint import SprintController, SprintState
from vision import can_see, heading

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
            tuple(body((gx * cell_size + half, gy * cell_size + half)).collidelist(solids) < 0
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
def build_caught_art(effect_sheet, base_width=176):
    """Crop and scale dog_caught_effect.png with transparent padding and cloud-center anchor ratios."""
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
def caught_smoke_templates():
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


build_dog_caught_art = build_caught_art
dog_smoke_templates = caught_smoke_templates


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


class Guard(Actor):
    is_dog = False

    def __init__(self, spawn=None, patrol=None, initial_heading=90, threshold=None,
                 return_hubs=(), lane_x=None, lane_dot_ys=(), *,
                 navigation=None, patrol_segments=None, level_size=None):
        if isinstance(spawn, NavigationGrid):
            navigation = spawn
            spawn = None
        resolved_spawn = data.GUARD_SPAWN if spawn is None else tuple(spawn)
        super().__init__(resolved_spawn)
        self.initial_spawn = pg.Vector2(resolved_spawn)
        self.initial_heading = initial_heading
        if patrol_segments is None and spawn is None and patrol is None:
            patrol_segments = data.PATROL_SEGMENTS
        self.patrol_segments = patrol_segments
        self.patrol = data.PATROL_DOTS if patrol is None else tuple(patrol)
        self.threshold = threshold
        self.return_hubs = tuple(return_hubs)
        self.lane_x = lane_x
        self.lane_dot_ys = tuple(lane_dot_ys)
        self.level_size = data.SIZE if level_size is None else level_size
        self.clip = "guard_idle"
        self.state = "idle"
        self.vision_heading = initial_heading
        self.direction = heading_to_direction(initial_heading)
        self.timer = .8
        self.suspicion = 0
        self.previous_state = "idle"
        self.lost = 0
        if self.patrol_segments:
            self.index = 0
            first_seg = self.patrol_segments[0]
            self.next_dot = (first_seg.index(resolved_spawn) + 1) if resolved_spawn in first_seg else 1
        else:
            self.index = (1 % len(self.patrol)) if self.position.distance_to(self.patrol[0]) < 4 else 0
            self.next_dot = 0
        self.last_seen = self.position.copy()
        self.navigation = navigation
        self.route = []
        self.route_target = None
        self.return_path = []

    def reset(self):
        self.position.update(self.initial_spawn)
        self.clip = "guard_idle"
        self.age = 0
        self.state = "idle"
        self.previous_state = "idle"
        self.vision_heading = self.initial_heading
        self.direction = heading_to_direction(self.initial_heading)
        self.timer = .8
        self.suspicion = 0
        self.lost = 0
        if self.patrol_segments:
            self.index = 0
            first_seg = self.patrol_segments[0]
            spawn_tuple = (round(self.initial_spawn.x), round(self.initial_spawn.y))
            self.next_dot = (first_seg.index(spawn_tuple) + 1) if spawn_tuple in first_seg else 1
        else:
            self.index = (1 % len(self.patrol)) if self.position.distance_to(self.patrol[0]) < 4 else 0
            self.next_dot = 0
        self.last_seen = self.position.copy()
        self.route.clear()
        self.route_target = None
        self.return_path.clear()

    @property
    def vision_state(self):
        return self.state if self.state in ("suspicious", "chase") else "patrol"

    @property
    def active_patrol_segment(self):
        return self.index if (self.patrol_segments and self.state in ("idle", "patrol")) else None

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

    @staticmethod
    def segment_clear(start, end, solids):
        return not any(wall.inflate(20, 22).clipline(start, end) for wall in solids)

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
        if self.patrol_segments:
            candidates = ((point, index, dot_index)
                          for index, segment in enumerate(self.patrol_segments)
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
            return

        ranked = sorted(range(len(self.patrol)),
                        key=lambda i: self.position.distance_squared_to(self.patrol[i]))
        for index in ranked:
            point = self.patrol[index]
            route = self.navigation.path(self.position, point)
            if route:
                self.index, self.route = index, route
                self.route_target = pg.Vector2(point)
                return
        self.route_target = None

    def walk_patrol(self, dt, solids):
        segment = self.patrol_segments[self.index]
        while dt > 0:
            point = segment[self.next_dot]
            travel_time = min(dt, self.position.distance_to(point) / data.PATROL_SPEED)
            self.steer(point, data.PATROL_SPEED, travel_time, solids, "guard_walk", slide=False)
            if self.position.distance_squared_to(point) > 1e-10:
                return
            self.position.update(point)
            self.next_dot += 1
            if self.next_dot == len(segment):
                self.index = (self.index + 1) % len(self.patrol_segments)
                self.next_dot = 1
                self.state, self.timer = "idle", .42
                return
            dt -= travel_time

    def update(self, dt, player, solids, doors=(), nav_grid=None):
        if self.navigation is None or self.navigation.solids is not solids:
            self.navigation = NavigationGrid(self.level_size, solids)
            self.route_target = None
        blockers = solids + doors
        visible = can_see(self.position, self.vision_heading, player, blockers)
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
                    self.route_target = None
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
            if self.patrol_segments:
                point = self.patrol_segments[self.index][self.next_dot]
                self.follow(point, data.PATROL_SPEED, dt, blockers, "guard_walk")
                if self.position.distance_to(point) < .01:
                    self.position.update(point)
                    self.next_dot += 1
                    self.state = "patrol"
            else:
                point = self.patrol[self.index]
                self.follow(point, data.PATROL_SPEED, dt, blockers, "guard_walk")
                if self.position.distance_to(point) < 3:
                    self.state = "patrol"
            return
        if self.state == "idle":
            self.timer -= dt
            self.animate("guard_idle", dt)
            if self.timer <= 0:
                self.state = "patrol"
            return
        if self.state == "patrol":
            if self.patrol_segments:
                self.walk_patrol(dt, solids)
            else:
                point = self.patrol[self.index]
                self.steer(point, data.PATROL_SPEED, dt, blockers, "guard_walk")
                if self.position.distance_to(point) < 3:
                    self.index = (self.index + 1) % len(self.patrol)
                    self.state, self.timer = "idle", .42


class GuardDog(Guard):
    """Parking Lot guard dog with 8-direction idle/walk/run animations, A* pursuit, and search/sniff."""
    is_dog = True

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
            frame_seconds = data.DOG_RUN_FRAME_SECONDS
        elif self.state in ("patrol", "return"):
            target = "walk"
            frame_seconds = data.DOG_WALK_FRAME_SECONDS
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

    def steer_dog(self, point, speed, dt, solids):
        delta = pg.Vector2(point) - self.position
        if delta.length_squared() <= 1e-6:
            self.is_moving = False
            return 0.0
        travel = delta.clamp_magnitude(speed * dt)
        start = self.position.copy()
        advance(self.position, travel, solids)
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

    def update(self, dt, player, solids, doors=(), nav_grid=None):
        blockers = solids + doors
        visible = can_see(self.position, self.vision_heading, player, blockers)
        if visible and self.state in ("idle", "patrol", "return"):
            self.previous_state = self.state
            self.state = "suspicious"
            self.suspicion = data.DOG_ALERT_SECONDS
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
                    self.chase_path = self.plan_path(self.last_seen, blockers, nav_grid)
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
                self.chase_path = self.plan_path(self.last_seen, blockers, nav_grid)
            moved = 0.0
            if self.chase_path:
                waypoint = self.chase_path[0]
                moved = self.steer_dog(waypoint, data.DOG_CHASE_SPEED, dt, blockers)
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
                self.steer_dog(waypoint, data.DOG_PATROL_SPEED, dt, solids)
                if self.position.distance_to(waypoint) < 10:
                    self.return_path.pop(0)
            if not self.return_path:
                self.position.update(self.patrol[self.index])
                self.index = (self.index + 1) % len(self.patrol)
                self.state = "idle"
                self.timer = data.DOG_TURN_PAUSE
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
        self.steer_dog(point, data.DOG_PATROL_SPEED, dt, solids)
        if self.position.distance_to(point) < 3:
            self.position.update(point)
            self.index = (self.index + 1) % len(self.patrol)
            self.state = "idle"
            self.timer = data.DOG_TURN_PAUSE
            self.is_moving = False
            next_vec = pg.Vector2(self.patrol[self.index]) - self.position
            if next_vec.length_squared() > 1e-6:
                self.vision_heading = heading(next_vec)
                self.direction = vector_to_direction_8(next_vec)
        self.sync_animation(dt)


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


@lru_cache(maxsize=512)
def _render_swinging_door_leaf(
    length,
    thickness,
    quantized_angle,
    highlight_step,
    swing_sign,
    wood_color,
    wood_highlight,
    outline_color,
):
    """Pre-render a 2x-supersampled cartoon wooden door leaf anchored at its hinge pivot."""
    pad = max(16, math.ceil(length + thickness + 8))
    hi_pad = pad * 2
    hi = pg.Surface((hi_pad * 2, hi_pad * 2), pg.SRCALPHA)

    rad = math.radians(quantized_angle)
    ux, uy = math.cos(rad), math.sin(rad)
    nx, ny = -uy, ux
    leaf_len = length * 2.0
    half_thick = max(4.0, float(thickness))

    def pt(along, across, dx=0.0, dy=0.0):
        return (
            round(hi_pad + ux * along + nx * across + dx),
            round(hi_pad + uy * along + ny * across + dy),
        )

    # 1. Grounded cartoon drop shadow
    shadow_quad = (
        pt(-2, -half_thick - 2, 3, 5),
        pt(leaf_len + 2, -half_thick - 2, 3, 5),
        pt(leaf_len + 2, half_thick + 2, 3, 5),
        pt(-2, half_thick + 2, 3, 5),
    )
    pg.draw.polygon(hi, (14, 10, 8, 76), shadow_quad)

    # 2. Crisp dark cartoon ink outline
    outer_quad = (
        pt(-4, -half_thick - 4),
        pt(leaf_len + 4, -half_thick - 4),
        pt(leaf_len + 4, half_thick + 4),
        pt(-4, half_thick + 4),
    )
    pg.draw.polygon(hi, (*outline_color, 255), outer_quad)

    # 3. Warm brown wooden door body
    body_quad = (
        pt(0, -half_thick),
        pt(leaf_len, -half_thick),
        pt(leaf_len, half_thick),
        pt(0, half_thick),
    )
    pg.draw.polygon(hi, (*wood_color, 255), body_quad)

    # 4. Recessed cartoon wood highlight bevel & mid-panel divider
    if leaf_len > 28 and half_thick >= 6:
        bevel_quad = (
            pt(7, -half_thick + 3),
            pt(leaf_len - 13, -half_thick + 3),
            pt(leaf_len - 13, 1),
            pt(7, 1),
        )
        pg.draw.polygon(hi, (*wood_highlight, 255), bevel_quad)
        mid_along = leaf_len * 0.48
        pg.draw.line(
            hi,
            (*outline_color, 135),
            pt(mid_along, -half_thick + 2),
            pt(mid_along, half_thick - 2),
            2,
        )

    # 5. Subtle warm highlight along the swinging leading edge and latch tip when opening
    if highlight_step > 0:
        hl_frac = min(1.0, highlight_step / 10.0)
        hl_alpha = max(1, min(255, round(195 * hl_frac)))
        edge_side = half_thick if swing_sign >= 0 else -half_thick
        pg.draw.line(
            hi,
            (255, 238, 174, hl_alpha),
            pt(2, edge_side),
            pt(leaf_len, edge_side),
            3,
        )
        pg.draw.line(
            hi,
            (255, 238, 174, hl_alpha),
            pt(leaf_len, -half_thick + 1),
            pt(leaf_len, half_thick - 1),
            3,
        )

    # 6. Hinge pivot pin and brass doorknob
    hinge_pt = pt(3, 0)
    pg.draw.circle(hi, (*outline_color, 255), hinge_pt, 5)
    pg.draw.circle(hi, (172, 132, 78, 255), hinge_pt, 2)
    knob_side = half_thick * 0.42 if swing_sign >= 0 else -half_thick * 0.42
    knob_pt = pt(max(8.0, leaf_len - 10.0), knob_side)
    pg.draw.circle(hi, (*outline_color, 255), knob_pt, 6)
    pg.draw.circle(hi, (248, 206, 88, 255), knob_pt, 3)

    scaled = pg.transform.smoothscale(hi, (pad * 2, pad * 2)).convert_alpha()
    return scaled, pad


class SwingingDoor:
    """Data-driven proximity-activated physical swinging door leaf with threshold mask and light indicator."""

    def __init__(self, spec):
        self.spec = spec
        self.name = spec.name
        self.hinge = pg.Vector2(spec.hinge)
        closed_rad = math.radians(spec.closed_angle)
        self.closed_dir = pg.Vector2(math.cos(closed_rad), math.sin(closed_rad))
        self.pos_normal = pg.Vector2(-self.closed_dir.y, self.closed_dir.x)
        self.midpoint = self.hinge + self.closed_dir * (0.5 * spec.length)
        self.threshold_rect = pg.Rect(spec.threshold_rect)
        in_norm = pg.Vector2(spec.interior_normal)
        self.interior_normal = in_norm.normalize() if in_norm.length_squared() > 1e-8 else pg.Vector2(-1.0, 0.0)
        self.swing_offset = 0.0
        self.angular_velocity = 0.0
        self.target_offset = 0.0
        self.active_sign = 0

    def reset(self):
        self.swing_offset = 0.0
        self.angular_velocity = 0.0
        self.target_offset = 0.0
        self.active_sign = 0

    @property
    def current_angle(self):
        return self.spec.closed_angle + self.swing_offset

    @property
    def open_fraction(self):
        return min(1.0, abs(self.swing_offset) / max(1.0, self.spec.max_swing))

    @property
    def is_open(self):
        return abs(self.swing_offset) > 2.0

    def distance_to_doorway(self, point):
        rel = pg.Vector2(point) - self.hinge
        proj = max(0.0, min(self.spec.length, rel.dot(self.closed_dir)))
        closest = self.hinge + self.closed_dir * proj
        return pg.Vector2(point).distance_to(closest)

    def update(self, dt, actor_positions):
        if dt <= 0:
            return
        nearest_pos = None
        nearest_dist = self.spec.proximity_radius
        for pos in actor_positions:
            dist = self.distance_to_doorway(pos)
            if dist <= nearest_dist:
                nearest_dist = dist
                nearest_pos = pg.Vector2(pos)

        if nearest_pos is not None:
            side_dot = (nearest_pos - self.midpoint).dot(self.pos_normal)
            if self.active_sign == 0 or (abs(self.swing_offset) < 8.0 and abs(side_dot) > 4.0):
                if side_dot < -1e-4:
                    self.active_sign = 1
                elif side_dot > 1e-4:
                    self.active_sign = -1
                else:
                    self.active_sign = 1 if self.interior_normal.dot(self.pos_normal) >= 0 else -1
            self.target_offset = self.active_sign * self.spec.max_swing
            omega = data.SWING_DOOR_OPEN_OMEGA
        else:
            self.active_sign = 0
            self.target_offset = 0.0
            omega = data.SWING_DOOR_CLOSE_OMEGA

        disp = self.swing_offset - self.target_offset
        vel = self.angular_velocity
        decay = math.exp(-omega * dt)
        c2 = vel + omega * disp
        new_disp = (disp + c2 * dt) * decay
        new_vel = (vel - omega * c2 * dt) * decay
        self.swing_offset = max(-self.spec.max_swing, min(self.spec.max_swing, self.target_offset + new_disp))
        self.angular_velocity = new_vel
        if abs(self.swing_offset - self.target_offset) < 0.12 and abs(self.angular_velocity) < 2.0:
            self.swing_offset = self.target_offset
            self.angular_velocity = 0.0

    def draw_threshold(self, screen, project):
        if self.threshold_rect.width <= 0 or self.threshold_rect.height <= 0:
            return
        dest = pg.Rect(project(self.threshold_rect.topleft), self.threshold_rect.size)
        pg.draw.rect(screen, self.spec.threshold_color, dest)
        pg.draw.rect(screen, self.spec.threshold_trim_color, dest, 1)
        cap_h = min(3, max(1, dest.height // 18))
        pg.draw.rect(screen, self.spec.threshold_trim_color, (dest.x, dest.y, dest.width, cap_h))
        pg.draw.rect(screen, self.spec.threshold_trim_color, (dest.x, dest.bottom - cap_h, dest.width, cap_h))

    def build_open_indicator_surface(self):
        frac = self.open_fraction
        if frac <= 0.015:
            return None, 0
        radius = max(24, math.ceil(self.spec.length + 24))
        size = radius * 2 + 2
        indicator = pg.Surface((size, size), pg.SRCALPHA)
        cx = cy = radius + 1

        outward = -self.interior_normal
        perp = self.closed_dir
        jamb_a = (cx + round(self.interior_normal.x * 2), cy + round(self.interior_normal.y * 2))
        jamb_b = (
            cx + round(perp.x * self.spec.length + self.interior_normal.x * 2),
            cy + round(perp.y * self.spec.length + self.interior_normal.y * 2),
        )
        lr, lg, lb = self.spec.light_color
        for reach_scale, spread, peak_alpha in ((1.05, 16.0, 32), (0.74, 11.0, 58), (0.44, 6.0, 88)):
            reach = (22.0 + 28.0 * frac) * reach_scale
            far_a = (
                jamb_a[0] + round(outward.x * reach - perp.x * spread * frac),
                jamb_a[1] + round(outward.y * reach - perp.y * spread * frac),
            )
            far_b = (
                jamb_b[0] + round(outward.x * reach + perp.x * spread * frac),
                jamb_b[1] + round(outward.y * reach + perp.y * spread * frac),
            )
            alpha = max(1, min(255, round(peak_alpha * frac)))
            pg.draw.polygon(indicator, (lr, lg, lb, alpha), (jamb_a, jamb_b, far_b, far_a))

        if abs(self.swing_offset) >= 3.0:
            steps = max(4, round(abs(self.swing_offset) / 10.0))
            arc_pts = [(cx, cy)]
            arc_r = self.spec.length * 0.96
            for idx in range(steps + 1):
                ang = math.radians(self.spec.closed_angle + self.swing_offset * (idx / steps))
                arc_pts.append((cx + round(math.cos(ang) * arc_r), cy + round(math.sin(ang) * arc_r)))
            if len(arc_pts) >= 3:
                pg.draw.polygon(indicator, (lr, lg, lb, max(1, round(36 * frac))), arc_pts)
                pg.draw.lines(indicator, (255, 236, 172, max(1, round(98 * frac))), False, arc_pts[1:], 2)

        return indicator, cx

    def draw_open_indicator(self, screen, project):
        indicator, center_offset = self.build_open_indicator_surface()
        if indicator is None:
            return None
        hx, hy = project(self.hinge)
        screen.blit(indicator, (hx - center_offset, hy - center_offset))
        return indicator

    def draw_layer(self, project):
        quantized_angle = round(self.current_angle * 2.0) / 2.0
        highlight_step = round(self.open_fraction * 10.0)
        swing_sign = 1 if self.swing_offset >= 0.0 else -1
        surface, pad = _render_swinging_door_leaf(
            round(self.spec.length, 2),
            round(self.spec.thickness, 2),
            quantized_angle,
            highlight_step,
            swing_sign,
            self.spec.wood_color,
            self.spec.wood_highlight,
            self.spec.outline_color,
        )
        hx, hy = project(self.hinge)
        tip_y = self.hinge.y + math.sin(math.radians(self.current_angle)) * self.spec.length
        depth_y = max(self.hinge.y, tip_y)
        return depth_y, surface, (hx - pad, hy - pad)


class Hall:
    def __init__(self, app, collected_ids=(), level_id="senate_hall"):
        self.app = app
        self.config = data.get_level(level_id)
        self.level_id = self.config.level_id
        self.player = Actor(self.config.spawn)
        self.solids = tuple(map(pg.Rect, self.config.walls + self.config.furniture))
        self.navigation = NavigationGrid(self.config.size, self.solids)
        self.guards = []
        self.dog = None
        for plan in self.config.guards:
            if plan.kind == "dog":
                guard = GuardDog(plan.spawn, plan.patrol, plan.initial_heading,
                                 self.config.return_hubs, plan.lane_x, plan.lane_dot_ys)
                self.dog = guard
            else:
                guard = Guard(
                    plan.spawn,
                    plan.patrol,
                    plan.initial_heading,
                    plan.threshold,
                    self.config.return_hubs,
                    plan.lane_x,
                    plan.lane_dot_ys,
                    navigation=self.navigation,
                    patrol_segments=plan.patrol_segments,
                    level_size=self.config.size,
                )
            self.guards.append(guard)
        self.guard = self.guards[0]
        self.captor = None
        self.nav_grid = NavGrid(self.config.size, self.solids) if self.dog is not None else None
        art = app.art
        if self.config.doorways:
            frames = {side: door_frames(art.load(asset)) for side, asset in ROOM_DOORS.items()}
            self.doors = [RoomDoor(door, frames[door.side]) for door in self.config.doorways]
        else:
            self.doors = []
        self.swinging_doors = [SwingingDoor(spec) for spec in self.config.swinging_doors]
        self.debug_collision = False
        self.debug_grid = None
        self.caught_art = build_caught_art(art.load(data.CAUGHT_EFFECT))
        self.caught_smoke = caught_smoke_templates()
        if self.dog is not None:
            self.dog_anims = build_dog_animations(
                art.load(data.DOG_IDLE_SHEET),
                art.load(data.DOG_WALK_SHEET),
                art.load(data.DOG_RUN_SHEET),
                56,
            )
        else:
            self.dog_anims = None
        self.caught_active = False
        self.caught_age = 0.0
        self.caught_point = pg.Vector2()
        self.smoke_puffs = []
        self.red_dot = red_indicator_dot() if any(g.lane_dot_ys for g in self.guards) else None
        self.rooms = self.config.rooms
        spawn_rect = body(self.player.position)
        self.room_alphas = [
            0.0 if room.trigger_rect.colliderect(spawn_rect) else 255.0
            for room in self.rooms
        ]
        self.room_surfaces = tuple(room_fog_surface(room.fog_rect.size) for room in self.rooms)
        self.pages = set(self.config.pages).intersection(collected_ids)
        self.hud = GameplayHUD(app.hud_art, WIDTH, HEIGHT, self.config.pages, self.pages)
        self.sprint = SprintController()
        self.active_milliseconds = 0
        self.result = None
        self.message = ""
        self.message_time = 0
        self.effect = None
        self.outcome = None
        self.paused = False
        self.camera = self.camera_target()
        source = art.load(self.config.map_path)
        if source and self.config.use_hall_layers:
            floor, self.foreground = hall_layers(source)
            self.map = opaque_surface(self.config.size)
            self.map.blit(floor, (0, 0))
        elif source:
            self.foreground = []
            self.map = opaque_surface(self.config.size)
            self.map.blit(pg.transform.smoothscale(source, self.config.size), (0, 0))
        else:
            self.map, self.foreground = None, []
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
        source = art.load(DOOR) if self.config.show_door_art else None
        self.door = pg.transform.smoothscale(source, fitted(source, (0, 0, 46, 65)).size) if source else None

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
    def elapsed(self):
        return self.active_milliseconds / 1000

    def advance_clock(self, milliseconds):
        if not self.paused and not self.outcome:
            self.active_milliseconds += milliseconds

    def interact(self):
        if not self.near_exit or self.paused or self.outcome:
            return
        self.finish_attempt(was_caught=False)

    @property
    def dog_caught_art(self):
        return self.caught_art

    @property
    def dog_smoke(self):
        return self.caught_smoke

    @property
    def dog_caught_active(self):
        return self.caught_active

    @property
    def dog_caught_age(self):
        return self.caught_age

    @property
    def dog_caught_point(self):
        return self.caught_point

    @property
    def dog_smoke_puffs(self):
        return self.smoke_puffs

    def clear_caught_effects(self):
        """Clear active caught-effect timers/smoke particles when pausing or resetting."""
        self.smoke_puffs.clear()
        if not self.outcome:
            self.caught_active = False
            self.caught_age = 0.0
            if self.dog is not None:
                self.dog.anim_age = 0.0
                self.dog.frame_index = 0

    clear_dog_particles = clear_caught_effects

    def reset_doors(self):
        """Reset all swinging and room doors to their closed resting states."""
        for door in self.swinging_doors:
            door.reset()
        for door in self.doors:
            door.progress = 0.0
            door.close_delay = 0.0

    def reset_caught_state(self):
        """Clear caught-effect timers/smoke particles and reset player and all captors to start states."""
        self.caught_active = False
        self.caught_age = 0.0
        self.smoke_puffs.clear()
        self.outcome = None
        self.result = None
        self.captor = None
        self.player.position.update(self.config.spawn)
        self.player.direction = "down"
        self.player.clip = "idle"
        self.player.age = 0
        for guard in self.guards:
            guard.reset()
        self.reset_doors()

    reset_dog_state = reset_caught_state

    def start_caught_effect(self, capture_point):
        self.caught_active = True
        self.caught_age = 0.0
        self.caught_point = pg.Vector2(capture_point)
        self.smoke_puffs.clear()
        puff_count = 12
        for idx in range(puff_count):
            base_angle = (2.0 * math.pi * idx) / puff_count
            jitter = ((idx % 3) - 1) * 0.09
            angle = base_angle + jitter
            in_bubble_quadrant = math.cos(angle) > 0.15 and math.sin(angle) < -0.15
            self.smoke_puffs.append({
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

    start_dog_caught_effect = start_caught_effect

    def finish_attempt(self, was_caught, captor=None):
        if self.result is not None:
            return
        self.result = LevelResult(self.level_id, self.elapsed, frozenset(self.pages),
                                  frozenset(self.config.pages), was_caught)
        if was_caught:
            self.outcome = "caught"
            self.captor = captor or self.guard
            self.captor.state = "caught"
            self.player.animate("caught", 0)
            if getattr(self.captor, "is_dog", False):
                self.captor.sync_animation(0.0)
            else:
                self.captor.animate("guard_caught", 0)
            self.start_caught_effect((self.player.position + self.captor.position) * 0.5)
        else:
            self.outcome = "victory"
            self.player.animate("victory", 0)
        self.app.record_result(self.result)

    def handle(self, event, point):
        if self.outcome:
            return
        overlay = self.hud.handle_mouse(event, point)
        if overlay:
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
        if self.outcome:
            self.player.animate(self.outcome, dt)
            if self.caught_active:
                self.caught_age += dt
                self.smoke_puffs = [
                    puff for puff in self.smoke_puffs
                    if self.caught_age < puff["delay"] + puff["duration"]
                ]
                if self.caught_age >= data.CAUGHT_SECONDS:
                    self.smoke_puffs.clear()
                    self.app.show_result(self.result)
                return
            if self.outcome == "caught" and self.captor is not None:
                self.captor.animate("guard_caught", dt)
            if self.player.age >= self.app.art.duration(self.outcome):
                self.app.show_result(self.result)
            return
        if keys is None:
            keys = pg.key.get_pressed()
        if count_time:
            self.advance_clock(round(dt * 1000))
        self.message_time -= dt
        occupants = (self.player.position, *(g.position for g in self.guards))
        for door in self.doors:
            door.update(dt, occupants)
        doors = self.door_blockers
        solids = self.solids + doors
        vector = pg.Vector2(
            int(keys[pg.K_d] or keys[pg.K_RIGHT]) - int(keys[pg.K_a] or keys[pg.K_LEFT]),
            int(keys[pg.K_s] or keys[pg.K_DOWN]) - int(keys[pg.K_w] or keys[pg.K_UP]),
        )
        sprint_time = 0.0
        if vector.length_squared():
            direction = vector.normalize()
            requested = keys[pg.K_LSHIFT] or keys[pg.K_RSHIFT]
            sprint_time = self.sprint.budget(dt, requested)
            if sprint_time:
                before = self.player.position.copy()
                advance(self.player.position, direction * data.RUN_SPEED * sprint_time, solids)
                if self.player.position == before:
                    sprint_time = 0.0
            walking_time = dt - sprint_time
            if walking_time:
                advance(self.player.position, direction * data.WALK_SPEED * walking_time, solids)
        self.sprint.update(dt, sprint_time)
        self.hud.controls.update(dt, keys, self.sprint.state)
        if vector.length_squared():
            running = self.sprint.state is SprintState.SPRINTING
            self.player.animate("alternate_run" if running else "walk", dt, vector)
        else:
            self.player.animate("idle", dt)
        self.camera = self.camera.lerp(self.camera_target(), 1 - math.exp(-8 * dt))
        player_rect = body(self.player.position)
        if self.rooms and dt > 0:
            fade_step = (255.0 / data.ROOM_FADE_SECONDS) * dt
            for idx, room in enumerate(self.rooms):
                if room.trigger_rect.colliderect(player_rect):
                    self.room_alphas[idx] = max(0.0, self.room_alphas[idx] - fade_step)
                else:
                    self.room_alphas[idx] = min(255.0, self.room_alphas[idx] + fade_step)
        for guard in self.guards:
            guard.update(dt, self.player.position, self.solids, doors, self.nav_grid)
            if player_rect.colliderect(body(guard.position)):
                self.finish_attempt(was_caught=True, captor=guard)
                return
        if self.swinging_doors:
            door_actors = (self.player.position, *(g.position for g in self.guards))
            for door in self.swinging_doors:
                door.update(dt, door_actors)
        for name, point in self.config.pages.items():
            if name not in self.pages and player_rect.colliderect(pg.Rect(point[0]-13, point[1]-13, 26, 26)):
                self.pages.add(name)
                self.effect = point, self.elapsed
                self.message = "Document recovered"
                self.message_time = 1.2
        self.hud.folder.set_collection(self.pages)

    def project(self, point):
        return round(point[0]) - round(self.camera.x), round(point[1]) - round(self.camera.y)

    def draw_patrol_dots(self, screen):
        if not self.config.patrol_dots:
            return
        active = self.guard.active_patrol_segment
        segments = self.guard.patrol_segments or ()
        active_dots = () if (active is None or active >= len(segments)) else segments[active]
        for point in self.config.patrol_dots:
            color = PATROL_RED if point in active_dots else PATROL_WHITE
            pg.draw.circle(screen, color, self.project(point), 4)

    def draw_collision_debug(self, screen):
        if self.debug_grid is None:
            connected = self.navigation.reachable(self.config.spawn)
            self.debug_grid = pg.Surface(self.config.size, pg.SRCALPHA)
            for y in range(0, self.config.size[1], GRID_STEP * 2):
                for x in range(0, self.config.size[0], GRID_STEP * 2):
                    point = (x, y)
                    if point in connected:
                        color = (128, 255, 164, 130)
                    elif self.navigation.open_node(point):
                        color = (255, 208, 55, 160)
                    else:
                        color = (247, 65, 84, 155)
                    pg.draw.rect(self.debug_grid, color, (x, y, 2, 2))
        screen.blit(self.debug_grid, self.project((0, 0)))
        if self.level_id == "senate_hall":
            for room in data.ROOMS:
                box = pg.Rect(data.world_rect(room.bounds))
                rect = pg.Rect(self.project(box.topleft), box.size)
                pg.draw.rect(screen, "#ded7ff", rect, 1)
                if -8 <= rect.top < VIEW.bottom and rect.colliderect(VIEW):
                    label(screen, room.name, (max(rect.left, 0) + 6, max(rect.top, 0) + 7), 17, "#ded7ff")
        groups = (
            (self.config.walls, "#ff4949"),
            (self.config.furniture, "#ff9b35"),
            ([data.world_rect(door.bounds) for door in self.config.doorways], "#4fff8d"),
            ([door.trigger for door in self.doors], "#ffdb72"),
            (self.door_blockers, "#ff66c2"),
            ([body(self.player.position)], "#3fbfff"),
            ([body(g.position) for g in self.guards], "#d482ff"),
        )
        for boxes, color in groups:
            for box in map(pg.Rect, boxes):
                pg.draw.rect(screen, color, pg.Rect(self.project(box.topleft), box.size), 2)
        if self.guard.patrol_segments:
            patrol = [self.project(segment[0]) for segment in self.guard.patrol_segments]
            pg.draw.lines(screen, "#b888ff", True, patrol, 1)
            for index, point in enumerate(patrol, 1):
                pg.draw.circle(screen, "#d482ff", point, 7, 2)
                label(screen, str(index), (point[0], point[1] - 12), 17, "#d482ff", True)
        for name, point in self.config.pages.items():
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
        for door in self.swinging_doors:
            door.draw_threshold(screen, self.project)
        vision_blockers = self.solids + self.door_blockers
        if not self.outcome:
            for guard in self.guards:
                self.app.vision.draw(screen, self.project(guard.position), guard.position,
                                     guard.vision_heading, guard.vision_state, vision_blockers)
            if self.red_dot is not None:
                pulse = round(215 + 40 * (0.5 + 0.5 * math.sin(self.elapsed * 7.5)))
                dot_image = alpha_scaled(self.red_dot, pulse)
                for guard in self.guards:
                    for dot in guard.forward_lane_dots():
                        screen.blit(dot_image, dot_image.get_rect(center=self.project(dot)))
        if self.config.patrol_dots:
            self.draw_patrol_dots(screen)
        exit_point = self.project(self.config.exit)
        if self.door:
            screen.blit(self.door, self.door.get_rect(midbottom=exit_point))
        color = "#9ce4ad"
        sign = pg.Rect(0, 0, 54, 24)
        sign.midbottom = (exit_point[0], exit_point[1] - 10)
        pg.draw.rect(screen, INK, sign, border_radius=6)
        pg.draw.rect(screen, color, sign, width=2, border_radius=6)
        label(screen, "EXIT", sign.center, 19, color, True)
        for name, point in self.config.pages.items():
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
        for room, alpha, surface in zip(self.rooms, self.room_alphas, self.room_surfaces):
            rounded = round(alpha)
            if rounded > 0:
                surface.set_alpha(rounded)
                screen.blit(surface, self.project(room.fog_rect.topleft))
        for door in self.swinging_doors:
            door.draw_open_indicator(screen, self.project)
        layers = [(depth, image, self.project(point)) for depth, image, point in self.foreground]
        layers.extend(layer for door in self.doors if (layer := door.draw_layer(self.project)))
        layers.extend(door.draw_layer(self.project) for door in self.swinging_doors)
        actors = [(guard, 56 if guard.is_dog else 65) for guard in self.guards] + [(self.player, 59)]
        for actor, height in actors:
            if self.caught_active and actor in (self.player, self.captor):
                continue
            foot = self.project(actor.position)
            if getattr(actor, "is_dog", False):
                if self.dog_anims is not None:
                    clip_key = "idle" if (self.paused or self.outcome) else actor.anim_state
                    frames = self.dog_anims[clip_key].get(actor.direction) or self.dog_anims["idle"]["DOWN"]
                    frame_idx = 0 if clip_key == "idle" else (actor.frame_index % len(frames))
                    sprite, (ax, ay) = frames[frame_idx]
                    layers.append((actor.position.y, sprite, (foot[0] - ax, foot[1] - ay)))
                else:
                    placeholder = self.app.art.placeholder()
                    layers.append((actor.position.y, placeholder, placeholder.get_rect(midbottom=foot)))
            else:
                frame = self.app.art.actor(actor.clip, actor.direction, actor.age, height, bool(self.outcome))
                layers.append((actor.position.y, frame, frame.get_rect(midbottom=foot)))
        for _, image, dest in sorted(layers, key=lambda layer: layer[0]):
            screen.blit(image, dest)
        if not self.outcome:
            for guard in self.guards:
                if getattr(guard, "is_dog", False) and guard.state in ("suspicious", "search", "chase"):
                    foot = self.project(guard.position)
                    cue = "!" if guard.state == "chase" else "?"
                    label(screen, cue, (foot[0], foot[1] - 66), 28, AMBER, True)
                elif not getattr(guard, "is_dog", False) and guard.state in ("suspicious", "chase"):
                    foot = self.project(guard.position)
                    label(screen, "?" if guard.state == "suspicious" else "!", (foot[0], foot[1] - 77), 28, AMBER, True)
        if self.caught_active:
            self.draw_caught_effect(screen)
        if self.debug_collision:
            self.draw_collision_debug(screen)
        screen.set_clip(None)

        message = self.message if self.message_time > 0 else ""
        if not message and self.near_exit:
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
        if not self.caught_smoke:
            return
        age = self.caught_age
        for puff in self.smoke_puffs:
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
            template = self.caught_smoke[puff["variant"] % len(self.caught_smoke)]
            pw = max(2, round(template.get_width() * scale))
            ph = max(2, round(template.get_height() * scale))
            scaled_puff = pg.transform.smoothscale(template, (pw, ph))
            faded_puff = alpha_scaled(scaled_puff, alpha)
            screen.blit(faded_puff, faded_puff.get_rect(center=(round(px), round(py))))

    def draw_caught_effect(self, screen):
        """Render the shared 360-degree cartoon smoke ring and popping/rumbling caught cloud."""
        center_x, center_y = self.project((self.caught_point.x, self.caught_point.y - 24))
        age = self.caught_age
        self._draw_smoke_ring(screen, center_x, center_y, foreground=False)

        if self.caught_art is not None:
            base_surface, (anchor_rx, anchor_ry) = self.caught_art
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
            base_rect = pg.Rect(
                center_x - round(ew * anchor_rx),
                center_y - round(eh * anchor_ry),
                ew,
                eh,
            )
            base_rect.clamp_ip(VIEW.inflate(-12, -12))
            draw_rect = base_rect.move(shake_x, shake_y)
            screen.blit(cloud, draw_rect)

        self._draw_smoke_ring(screen, center_x, center_y, foreground=True)

    draw_dog_caught_effect = draw_caught_effect
