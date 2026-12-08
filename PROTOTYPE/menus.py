"""Artwork-backed menus and pause overlay."""
from functools import lru_cache

import pygame as pg

from assets import GAME_TITLE, LEVEL, MAP, PARKING, START, STORY, fitted
from gameplay import AMBER, CREAM, HEIGHT, INK, TEAL, WIDTH, label

CANVAS = pg.Rect(0, 0, WIDTH, HEIGHT)
CONFIRM = (pg.K_RETURN, pg.K_SPACE)
LEVELS = ("Senate Hall", "Parking Lot", "Records Archive", "Committee Wing", "Service Exit")


@lru_cache(maxsize=24)
def cover_image(image, width, height):
    original_width, original_height = image.get_size()
    scale = max(width / original_width, height / original_height)
    size = (round(original_width * scale), round(original_height * scale))
    return pg.transform.smoothscale(image, size)


def cover(screen, image, rect):
    if not image:
        return
    result = cover_image(image, rect.width, rect.height)
    previous = screen.get_clip()
    screen.set_clip(rect)
    screen.blit(result, result.get_rect(center=rect.center))
    screen.set_clip(previous)


def shade(screen, opacity, rect=CANVAS):
    overlay = pg.Surface(rect.size, pg.SRCALPHA)
    overlay.fill((9, 22, 24, opacity))
    screen.blit(overlay, rect)


class Menu:
    def __init__(self, app, name, hall=None):
        self.app, self.name, self.hall = app, name, hall
        self.index = 0
        self.feedback = ""
        self.feedback_time = 0
        source = {"landing": START, "select": LEVEL, "story": STORY}.get(name)
        self.art = app.art.load(source) if source else None
        self.picture = None
        if self.art:
            self.picture = fitted(self.art, CANVAS if name != "story" else (0, 0, WIDTH - 56, 412))
            self.picture.center = (WIDTH // 2, HEIGHT // 2 if name != "story" else 222)
            self.art = pg.transform.smoothscale(self.art, self.picture.size)
        self.buttons = self.layout()

    def artwork_rect(self, proportions):
        x, y, width, height = proportions
        p = self.picture
        return pg.Rect(round(p.x + p.width * x), round(p.y + p.height * y),
                       round(p.width * width), round(p.height * height))

    def layout(self):
        if self.name == "landing":
            rect = self.artwork_rect((.39, .72, .22, .15)) if self.art else (62, 458, 235, 58)
            return [("Play", "select", pg.Rect(rect))]
        if self.name == "select":
            artwork_regions = ((.12, .28, .22, .22), (.39, .28, .22, .22), (.66, .28, .22, .22),
                               (.25, .60, .22, .22), (.53, .60, .22, .22))
            boxes = [(40, 182, 277, 142), (341, 182, 277, 142), (642, 182, 277, 142),
                     (190, 349, 277, 142), (493, 349, 277, 142)]
            if self.art:
                boxes = [self.artwork_rect(region) for region in artwork_regions]
            back = self.artwork_rect((0, 0, .13, .14)) if self.art else (40, 35, 98, 44)
            return [(name, i, pg.Rect(box)) for i, (name, box) in enumerate(zip(LEVELS, boxes))] + [
                ("Back", "landing", pg.Rect(back))]
        if self.name == "story":
            return [(title, key, pg.Rect(x, 577, width, 42)) for title, key, x, width in (
                ("Start Level", "gameplay", 612, 146), ("Skip Story", "gameplay", 767, 153),
                ("Back", "select", 40, 105))]
        definitions = {
            "pause": [("Resume", "resume"), ("Restart Level", "gameplay"),
                      ("Level Select", "select"), ("Quit to Landing Page", "landing")],
            "bag": [("Close Bag", "resume")],
        }
        start_y = {"pause": 305, "bag": 464}.get(self.name, 382)
        return [(title, key, pg.Rect(300, start_y + i * 53, 360, 44))
                for i, (title, key) in enumerate(definitions[self.name])]

    def activate(self, index):
        action = self.buttons[index][1]
        if action == "resume":
            self.hall.paused = False
            self.hall.hud.pressed = None
            self.hall.hud.controls.reset()
            self.app.scene = self.hall
        elif action == 0:
            self.app.show("story")
        elif isinstance(action, int):
            self.feedback = ("Coming Soon." if action == 1 and self.app.completed
                             else "Complete the previous level first.")
            self.feedback_time = 2.8
        else:
            self.app.show(action)

    def handle(self, event, point):
        if self.hall is not None and self.hall.hud.handle_mouse(event, point, only=self.name):
            self.activate(0)
            return
        if event.type == pg.MOUSEMOTION and point is not None:
            for index, (_, _, rect) in enumerate(self.buttons):
                if rect.collidepoint(point):
                    self.index = index
                    break
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and point is not None:
            for index, (_, _, rect) in enumerate(self.buttons):
                if rect.collidepoint(point):
                    self.activate(index)
                    return
        if event.type != pg.KEYDOWN:
            return
        key = event.key
        if key in CONFIRM:
            self.activate(self.index)
        elif key == pg.K_s and self.name == "story":
            self.app.show("gameplay")
        elif key == pg.K_ESCAPE:
            if self.name == "landing":
                self.app.running = False
            elif self.hall is not None:
                self.activate(0)
            else:
                self.app.show("landing" if self.name == "select" else "select")
        elif key in (pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT):
            delta = -1 if key in (pg.K_UP, pg.K_LEFT) else 1
            if self.name == "select" and key in (pg.K_UP, pg.K_DOWN):
                delta *= 3
            self.index = (self.index + delta) % len(self.buttons)

    def update(self, dt):
        self.feedback_time -= dt

    def draw(self, screen):
        screen.fill(INK)
        if self.art:
            screen.blit(self.art, self.picture)
        if self.name == "landing" and not self.art:
            self.draw_landing(screen)
        elif self.name == "select":
            self.draw_levels(screen)
        elif self.name == "story":
            self.draw_story(screen)
        elif self.hall is not None:
            self.hall.draw(screen)
            shade(screen, 160)
            if self.name == "bag":
                self.draw_bag(screen)
            else:
                pg.draw.rect(screen, TEAL, (252, 190, 456, 332), border_radius=18)
                label(screen, "PAUSED", (480, 247), 50, center=True)
        for index, (title, action, rect) in enumerate(self.buttons):
            selected = index == self.index
            if self.art and self.name in ("landing", "select"):
                if selected:
                    glow = pg.Surface(rect.size, pg.SRCALPHA)
                    pg.draw.rect(glow, (255, 224, 148, 32), glow.get_rect(), border_radius=12)
                    pg.draw.rect(glow, (255, 224, 148, 155), glow.get_rect(), 2, border_radius=12)
                    screen.blit(glow, rect)
                continue
            if self.name == "select" and isinstance(action, int):
                if selected:
                    pg.draw.rect(screen, AMBER, rect, 3, border_radius=12)
                continue
            pg.draw.rect(screen, AMBER if selected else "#27484a", rect, border_radius=10)
            label(screen, title, rect.center, 27, INK if selected else CREAM, True)
        if self.feedback_time > 0:
            pg.draw.rect(screen, "#283a38", (176, 545, 608, 48), border_radius=12)
            label(screen, self.feedback, (480, 569), 26, AMBER, True)

    def draw_bag(self, screen):
        pg.draw.rect(screen, TEAL, (252, 152, 456, 382), border_radius=18)
        label(screen, "Bag", (480, 203), 50, center=True)
        if not self.hall.pages:
            label(screen, "No documents collected.", (480, 322), 25, center=True)
            return
        for index, page_id in enumerate(sorted(self.hall.pages)):
            row = pg.Rect(300, 242 + index * 48, 360, 40)
            pg.draw.rect(screen, "#27484a", row, border_radius=8)
            label(screen, f"Document {page_id.rsplit('_', 1)[-1]}", row.center, 25, CREAM, True)

    def draw_landing(self, screen):
        cover(screen, self.app.art.load(MAP), CANVAS)
        shade(screen, 166)
        art = self.app.art.actor("idle", "down", 0, 430)
        screen.blit(art, art.get_rect(midbottom=(715, 595)))
        label(screen, GAME_TITLE, (60, 197), 87)
        label(screen, "SENATE HALL", (65, 282), 28, AMBER)
        label(screen, "Recover four pages and find the exit.", (65, 337), 27)
        label(screen, "Temporary title artwork", (65, 590), 17)

    def draw_levels(self, screen):
        if not self.art:
            label(screen, "Select a level", (44, 105), 56)
            label(screen, "Temporary level map", (737, 55), 18)
        for name, index, rect in self.buttons[:5]:
            state = ("Completed" if self.app.completed else "Unlocked") if index == 0 else (
                "Coming Soon" if index == 1 and self.app.completed else "Locked")
            if not self.art:
                pg.draw.rect(screen, "#213a3b", rect, border_radius=12)
                if index < 2:
                    thumbnail = rect.inflate(-16, -63)
                    thumbnail.y = rect.y + 8
                    cover(screen, self.app.art.load(MAP if index == 0 else PARKING), thumbnail)
                    if state == "Locked":
                        shade(screen, 155, thumbnail)
                label(screen, name, (rect.x + 15, rect.bottom - 51), 28)
            label(screen, state, (rect.x + 15, rect.bottom - 25), 22,
                  "#a6e0b1" if state == "Completed" else AMBER)

    def draw_story(self, screen):
        if not self.art:
            captions = ("The Senate Hall doors click shut.", "A captor begins searching the hall.",
                        "From behind a column, he spots an exit.", "Four scattered pages stand between him and escape.")
            for i, caption in enumerate(captions):
                tile = pg.Rect(40 + i % 2 * 447, 28 + i // 2 * 199, 432, 187)
                cover(screen, self.app.art.load(MAP), tile)
                shade(screen, 125, tile)
                poses = ("idle", "guard_alert", "walk", "victory")
                art = self.app.art.actor(poses[i], "right", 0, 126)
                screen.blit(art, art.get_rect(midbottom=(tile.centerx, tile.bottom - 29)))
                pg.draw.rect(screen, TEAL, (tile.x, tile.bottom - 29, tile.width, 29))
                pg.draw.rect(screen, "#a3764a", tile, 2)
                label(screen, caption, (tile.x + 10, tile.bottom - 22), 20)
            label(screen, "Temporary story panels", (41, 423), 17)
        box = pg.Rect(40, 447, 880, 113)
        pg.draw.rect(screen, TEAL, box, border_radius=12)
        portrait = self.app.art.portrait
        rect = fitted(portrait, (0, 0, 82, 85))
        rect.center = (94, 502)
        screen.blit(pg.transform.smoothscale(portrait, rect.size), rect)
        label(screen, "LEVEL 1 — SENATE HALL", (151, 461), 30)
        label(screen, "Recover the four missing document pages and escape before your pursuers catch you.", (151, 495), 22)
        label(screen, "OBJECTIVE  Collect all 4 document pages, then reach the exit.", (151, 525), 23, AMBER)
