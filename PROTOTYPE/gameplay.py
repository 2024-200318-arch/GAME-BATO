"""World simulation and the Senate Hall gameplay scene."""
import math

import pygame as pg

from assets import DOOR, MAP, PAGE, fitted
from hud import GameplayHUD
import level_data as data
from level_result import LevelResult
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


def body(position):
    x, y = position
    return pg.Rect(round(x) - 9, round(y) - 12, 18, 14)


def advance(position, delta, solids):
    """Sweep each axis in small increments so even a long frame cannot tunnel."""
    for axis in (0, 1):
        steps = max(1, math.ceil(abs(delta[axis]) / 4))
        increment = delta[axis] / steps
        for _ in range(steps):
            position[axis] += increment
            if body(position).collidelist(solids) >= 0:
                position[axis] -= increment
                break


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
    def __init__(self):
        super().__init__(data.GUARD_SPAWN)
        self.clip = "guard_idle"
        self.state = "idle"
        self.vision_heading = 90
        self.timer = .8
        self.suspicion = 0
        self.previous_state = "idle"
        self.lost = 0
        self.index = 1
        self.last_seen = self.position.copy()
        self.return_path = []

    @property
    def vision_state(self):
        return self.state if self.state in ("suspicious", "chase") else "patrol"

    def steer(self, point, speed, dt, solids, clip):
        delta = pg.Vector2(point) - self.position
        if delta.length_squared():
            travel = delta.clamp_magnitude(speed * dt)
            start = self.position.copy()
            advance(self.position, travel, solids)
            movement = self.position - start
            if movement.length_squared() > 1e-8:
                self.vision_heading = heading(movement)
            self.animate(clip, dt, movement)
        else:
            self.animate(clip, dt)

    def route_to_patrol(self, solids):
        start = self.position
        path = []
        inner, outer = data.STORAGE_THRESHOLD
        if start.x < outer[0] - 28 and start.y < 198:
            if start.x < inner[0]:
                path.append(inner)
            path.append(outer)
            start = pg.Vector2(outer)
        candidates = [i for i, point in enumerate(data.PATROL)
                      if not any(wall.inflate(20, 22).clipline(start, point)
                                 for wall in solids)]
        if not candidates:
            path.append((565, start.y))
            candidates = range(len(data.PATROL))
        self.index = min(candidates, key=lambda i: start.distance_to(data.PATROL[i]))
        return path + [data.PATROL[self.index]]

    def update(self, dt, player, solids):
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
        point = data.PATROL[self.index]
        self.steer(point, data.PATROL_SPEED, dt, solids, "guard_walk")
        if self.position.distance_to(point) < 3:
            self.index = (self.index + 1) % len(data.PATROL)
            self.state, self.timer = "idle", .42


class Hall:
    def __init__(self, app, collected_ids=()):
        self.app = app
        self.player = Actor(data.SPAWN)
        self.guard = Guard()
        self.solids = tuple(map(pg.Rect, data.WALLS + data.FURNITURE))
        self.pages = set(data.PAGES).intersection(collected_ids)
        self.hud = GameplayHUD(app.hud_art, WIDTH, HEIGHT, data.PAGES, self.pages)
        self.sprint = SprintController()
        self.active_milliseconds = 0
        self.result = None
        self.message = ""
        self.message_time = 0
        self.exit_confirmation_until = 0
        self.effect = None
        self.outcome = None
        self.paused = False
        self.camera = self.camera_target()
        art = app.art
        source = art.load(MAP)
        self.map = pg.transform.smoothscale(source, data.SIZE) if source else None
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
        source = art.load(DOOR)
        self.door = pg.transform.smoothscale(source, fitted(source, (0, 0, 46, 65)).size) if source else None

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
        remaining = len(data.PAGES) - len(self.pages)
        if remaining and self.elapsed >= self.exit_confirmation_until:
            noun = "page" if remaining == 1 else "pages"
            self.message = (f"{remaining} {noun} remaining. Keep searching,\n"
                            "or press E again to end the attempt.")
            self.message_time = 4
            self.exit_confirmation_until = self.elapsed + self.message_time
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
        elif self.result.perfect_result:
            self.outcome = "victory"
            self.player.animate("victory", 0)
            self.app.complete(self.result)
        else:
            self.outcome = "incomplete"
            self.app.show_result(self.result)

    def handle(self, event, point):
        if self.outcome:
            return
        overlay = self.hud.handle_mouse(event, point)
        if overlay:
            self.app.pause(self, overlay)
        elif event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            self.app.pause(self)
        elif event.type == pg.KEYDOWN and event.key == pg.K_e and not getattr(event, "repeat", False):
            self.interact()

    def update(self, dt, keys=None, *, count_time=True):
        if self.paused or self.outcome == "incomplete":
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
                advance(self.player.position, direction * data.RUN_SPEED * sprint_time, self.solids)
                if self.player.position == before:
                    sprint_time = 0.0
            walking_time = dt - sprint_time
            if walking_time:
                advance(self.player.position, direction * data.WALK_SPEED * walking_time, self.solids)
        self.sprint.update(dt, sprint_time)
        self.hud.controls.update(dt, keys, self.sprint.state)
        if vector.length_squared():
            running = self.sprint.state is SprintState.SPRINTING
            self.player.animate("alternate_run" if running else "walk", dt, vector)
        else:
            self.player.animate("idle", dt)
        if not self.near_exit:
            self.exit_confirmation_until = 0
        self.camera = self.camera.lerp(self.camera_target(), 1 - math.exp(-8 * dt))
        self.guard.update(dt, self.player.position, self.solids)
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
        return round(point[0] - self.camera.x), round(point[1] - self.camera.y)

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
                                 guard.vision_heading, guard.vision_state, self.solids)
        exit_point = self.project(data.EXIT)
        if self.door:
            screen.blit(self.door, self.door.get_rect(midbottom=exit_point))
        color = "#9ce4ad" if len(self.pages) == len(data.PAGES) else AMBER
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
        actors = [(self.guard, 65), (self.player, 59)]
        for actor, height in sorted(actors, key=lambda item: item[0].position.y):
            foot = self.project(actor.position)
            frame = self.app.art.actor(actor.clip, actor.direction, actor.age, height, bool(self.outcome))
            screen.blit(frame, frame.get_rect(midbottom=foot))
            if actor is self.guard and not self.outcome and actor.state in ("suspicious", "chase"):
                label(screen, "?" if actor.state == "suspicious" else "!", (foot[0], foot[1]-77), 28, AMBER, True)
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
