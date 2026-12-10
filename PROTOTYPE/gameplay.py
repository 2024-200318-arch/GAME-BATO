"""World simulation and the Senate Hall gameplay scene."""
import math

import pygame as pg

from assets import PAGE, PLAYABLE_MAP, ROOM_DOORS, fitted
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


class Guard(Actor):
    def __init__(self, navigation=None):
        super().__init__(data.GUARD_SPAWN)
        self.clip = "guard_idle"
        self.state = "idle"
        self.vision_heading = 90
        self.timer = .8
        self.suspicion = 0
        self.previous_state = "idle"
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

    def update(self, dt, player, solids, doors=()):
        if self.navigation is None or self.navigation.solids is not solids:
            self.navigation = NavigationGrid(data.SIZE, solids)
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


class Hall:
    def __init__(self, app, collected_ids=()):
        self.app = app
        self.player = Actor(data.SPAWN)
        self.solids = tuple(map(pg.Rect, data.WALLS + data.FURNITURE))
        self.navigation = NavigationGrid(data.SIZE, self.solids)
        self.guard = Guard(self.navigation)
        frames = {side: door_frames(app.art.load(asset)) for side, asset in ROOM_DOORS.items()}
        self.doors = [RoomDoor(door, frames[door.side]) for door in data.DOORWAYS]
        self.debug_collision = False
        self.debug_grid = None
        self.pages = set(data.PAGES).intersection(collected_ids)
        self.hud = GameplayHUD(app.hud_art, WIDTH, HEIGHT, data.PAGES, self.pages)
        self.sprint = SprintController()
        self.active_milliseconds = 0
        self.result = None
        self.message = ""
        self.message_time = 0
        self.effect = None
        self.outcome = None
        self.paused = False
        self.camera = self.camera_target()
        art = app.art
        source = art.load(PLAYABLE_MAP)
        self.map, self.foreground = hall_layers(source) if source else (None, [])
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
        return pg.Vector2(max(0, min(data.SIZE[0] - VIEW.width, x - VIEW.width / 2)),
                          max(0, min(data.SIZE[1] - VIEW.height, y - CAMERA_FOCUS_Y)))

    @property
    def near_exit(self):
        return self.player.position.distance_to(data.EXIT) <= 53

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

    def finish_attempt(self, was_caught):
        if self.result is not None:
            return
        self.result = LevelResult("senate_hall", self.elapsed, frozenset(self.pages),
                                  frozenset(data.PAGES), was_caught)
        if was_caught:
            self.outcome = "caught"
            self.guard.state = "caught"
            self.player.animate("caught", 0)
            self.guard.animate("guard_caught", 0)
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
            if self.outcome == "caught":
                self.guard.animate("guard_caught", dt)
            if self.player.age >= self.app.art.duration(self.outcome):
                self.app.show_result(self.result)
            return
        if keys is None:
            keys = pg.key.get_pressed()
        if count_time:
            self.advance_clock(round(dt * 1000))
        self.message_time -= dt
        for door in self.doors:
            door.update(dt, (self.player.position, self.guard.position))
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
        self.guard.update(dt, self.player.position, self.solids, doors)
        player_rect = body(self.player.position)
        if player_rect.colliderect(body(self.guard.position)):
            self.finish_attempt(was_caught=True)
            return
        for name, point in data.PAGES.items():
            if name not in self.pages and player_rect.colliderect(pg.Rect(point[0]-13, point[1]-13, 26, 26)):
                self.pages.add(name)
                self.effect = point, self.elapsed
                self.message = "Document recovered"
                self.message_time = 1.2
        self.hud.folder.set_collection(self.pages)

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
        for name, point in data.PAGES.items():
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
        screen.fill("#533629", VIEW)
        if self.map:
            screen.blit(self.map, self.project((0, 0)))
        else:
            for wall in self.solids:
                pg.draw.rect(screen, "#a3784f", pg.Rect(self.project(wall.topleft), wall.size))
            label(screen, "TEMPORARY MAP", (20, 103))
        if not self.outcome:
            guard = self.guard
            self.app.vision.draw(screen, self.project(guard.position), guard.position,
                                 guard.vision_heading, guard.vision_state, self.solids + self.door_blockers)
        self.draw_patrol_dots(screen)
        exit_point = self.project(data.EXIT)
        color = "#9ce4ad"
        sign = pg.Rect(0, 0, 54, 24)
        sign.midbottom = (exit_point[0], exit_point[1] - 10)
        pg.draw.rect(screen, INK, sign, border_radius=6)
        pg.draw.rect(screen, color, sign, width=2, border_radius=6)
        label(screen, "EXIT", sign.center, 19, color, True)
        for name, point in data.PAGES.items():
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
                self.page_glow.set_alpha(round(255 * (1 - age / .45)))
                screen.blit(self.page_glow, self.page_glow.get_rect(center=self.project(point)))
                self.page_glow.set_alpha(255)
        layers = [(depth, image, self.project(point)) for depth, image, point in self.foreground]
        layers.extend(layer for door in self.doors if (layer := door.draw_layer(self.project)))
        for actor, height in ((self.guard, 65), (self.player, 59)):
            foot = self.project(actor.position)
            frame = self.app.art.actor(actor.clip, actor.direction, actor.age, height, bool(self.outcome))
            layers.append((actor.position.y, frame, frame.get_rect(midbottom=foot)))
        for _, image, point in sorted(layers, key=lambda layer: layer[0]):
            screen.blit(image, point)
        if not self.outcome and self.guard.state in ("suspicious", "chase"):
            x, y = self.project(self.guard.position)
            label(screen, "?" if self.guard.state == "suspicious" else "!", (x, y - 77), 28, AMBER, True)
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
