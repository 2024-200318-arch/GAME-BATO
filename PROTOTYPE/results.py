"""Senate Hall result screens with sequential achievement reveals."""
import math

import pygame as pg

from assets import opaque_surface
from gameplay import HEIGHT, WIDTH
from level_result import ResultType
from results_art import BUTTON_LABELS, CENTER_X, PANEL, blit_alpha, place, place_alpha, text

ENTRANCE_SECONDS = .30
STAMP_STARTS = (.45, .85, 1.25)
STAMP_SECONDS = .38
CELEBRATION_START = 1.66
PERFECT_FINISH = 2.89
RESULT_REVEALS = (.42, .55, .68)
RESULT_STAMP_DELAY = .08
RESULT_STAMP_SECONDS = .29
RESULT_FINISH = 1.14
CONFIRM = (pg.K_RETURN, pg.K_SPACE, pg.K_KP_ENTER)


class ResultsScene:
    def __init__(self, app, result, art):
        self.app = app
        self.result = result
        self.art = art
        self.kind = result.result_type
        self.perfect = self.kind is ResultType.PERFECT
        self.name = self.kind.value
        self.finish = PERFECT_FINISH if self.perfect else RESULT_FINISH
        self.stamp_starts = STAMP_STARTS if self.perfect else tuple(
            reveal + RESULT_STAMP_DELAY for reveal in RESULT_REVEALS)
        self.stamp_duration = STAMP_SECONDS if self.perfect else RESULT_STAMP_SECONDS
        self.elapsed = 0.0
        self.next_enabled = result.escaped
        self.index = 2 if self.next_enabled else 1
        self.hovered = self.pressed = None
        self.skipped_with = None
        self.leaving = False
        self.feedback_until = 0
        self.feedback = text("COMING SOON  •  COMMITTEE WING", 24)
        self.unsaved = text("Progress could not be saved.", 23)
        self.fade = opaque_surface((WIDTH, HEIGHT))
        self.fade.fill("#071f21")
        self.buttons = tuple(
            (label, action, pg.Rect(CENTER_X - 56 + (i - 1) * 157, 501, 112, 108))
            for i, (label, action) in enumerate(zip(BUTTON_LABELS, ("select", "gameplay", "next")))
        )
        self.passed = result.qualifications
        values = ("Escaped" if result.escaped else "Caught", result.precise_time, result.formatted_documents)
        self.labels = tuple(text(value, 27, "#192a23") for value in ("Guard", "Time", "Documents"))
        self.values = tuple(text(value, 38, "#fff0cb" if passed else "#d4d7d6")
                            for value, passed in zip(values, self.passed))
        self.score = text(f"Score {result.qualification_score}/{len(self.passed)}", 23)

    @property
    def ready(self):
        return self.elapsed >= self.finish

    def update(self, dt):
        self.elapsed += dt

    def hit(self, point):
        if point is not None:
            for index, (_, _, rect) in enumerate(self.buttons):
                if index == 2 and not self.next_enabled:
                    continue
                center_x, center_y = rect.x + 56, rect.y + 43
                if ((point[0] - center_x) ** 2 + (point[1] - center_y) ** 2 <= 43 ** 2
                        or pg.Rect(rect.x + 1, rect.y + 75, 110, 32).collidepoint(point)):
                    return index
        return None

    def activate(self, index):
        if self.leaving or not self.ready or (index == 2 and not self.next_enabled):
            return
        self.app.audio.play("ui_click")
        action = self.buttons[index][1]
        if self.result.level_id == "records_archive" and self.result.escaped and action in ("select", "next"):
            self.leaving = True
            self.app.leave_result("outro")
            return
        if action == "next":
            if self.next_enabled:
                if self.result.level_id == "senate_hall":
                    self.leaving = True
                    self.app.leave_result("story", "parking_lot")
                elif self.result.level_id == "parking_lot":
                    self.leaving = True
                    self.app.leave_result("story", "records_archive")
                else:
                    self.feedback_until = self.elapsed + 3
            return
        self.leaving = True
        self.app.leave_result(action)

    def handle(self, event, point):
        if self.leaving:
            return
        if event.type in (pg.WINDOWLEAVE, pg.WINDOWFOCUSLOST):
            self.hovered = self.pressed = self.skipped_with = None
        elif event.type == pg.MOUSEMOTION:
            hovered = self.hit(point)
            if self.ready and hovered is not None and hovered != self.hovered:
                self.app.audio.play("ui_hover")
            self.hovered = hovered
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            self.hovered = self.hit(point)
            if self.ready:
                self.pressed = self.hovered
            elif point is not None and (not self.perfect or self.hovered is None):
                self.elapsed = self.finish
        elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
            index = self.hit(point)
            pressed, self.pressed = self.pressed, None
            if pressed is not None and pressed == index:
                self.activate(index)
        elif event.type == pg.KEYUP and event.key == self.skipped_with:
            self.skipped_with = None
        elif event.type == pg.KEYDOWN:
            key = event.key
            if key == self.skipped_with or getattr(event, "repeat", False):
                return
            if not self.ready:
                if key in CONFIRM or (not self.perfect and key == pg.K_ESCAPE):
                    self.elapsed = self.finish
                    self.skipped_with = key
            elif key in (pg.K_LEFT, pg.K_RIGHT):
                step = 1 if key == pg.K_RIGHT else -1
                self.index = (self.index + step) % (3 if self.next_enabled else 2)
            elif key == pg.K_ESCAPE:
                self.activate(0)
            elif key in CONFIRM:
                self.activate(self.index)

    def revealed(self, index):
        return self.passed[index] and self.elapsed >= self.stamp_starts[index] + .09

    def draw(self, screen):
        art = self.art
        celebrating = self.perfect and self.elapsed >= CELEBRATION_START
        celebration_age = max(0.0, self.elapsed - CELEBRATION_START)
        screen.blit(art.background, (0, 0))
        light_age = celebration_age if self.perfect else self.elapsed
        rays_alpha = 125 + round(130 * min(1.0, light_age / .35))
        blit_alpha(screen, art.rays, (0, 0), rays_alpha)
        screen.blit(art.logo, (23, 22))
        shake = 0
        for i, start in enumerate(self.stamp_starts):
            age = self.elapsed - start
            if self.passed[i] and .12 < age < .28:
                shake = round(math.sin((age - .12) * 88) * 4 * (1 - (age - .12) / .16))
        panel_offset = 0 if self.perfect else self.entrance_offset(.28, 22)
        screen.blit(art.panel, (PANEL.x - 12 + shake, PANEL.y - 4 + panel_offset))
        self.draw_title(screen, celebrating, celebration_age)
        self.draw_character(screen, celebration_age)
        self.draw_achievements(screen, shake)
        if self.perfect or self.elapsed >= RESULT_REVEALS[-1]:
            place(screen, self.score, (CENTER_X + shake, PANEL.top + 40))
        self.draw_buttons(screen)
        if self.elapsed < ENTRANCE_SECONDS:
            self.fade.set_alpha(round(200 * (1 - self.elapsed / ENTRANCE_SECONDS)))
            screen.blit(self.fade, (0, 0))

    def draw_title(self, screen, celebrating, age):
        if not self.perfect:
            impact = min(1.0, self.elapsed / .40)
            title = self.art.titles[self.kind]
            if impact < 1:
                scale = 1.0 + .17 * (1 - impact) ** 2 - .028 * math.sin(math.pi * impact)
                title = pg.transform.rotozoom(title, 0, scale)
            place(screen, title, (CENTER_X, 135 - self.entrance_offset(.33, 22)))
            place(screen, self.art.laurels[0], (CENTER_X - 284, 142))
            place(screen, self.art.laurels[1], (CENTER_X + 284, 142))
            if self.elapsed >= .16:
                place(screen, self.art.banners[self.kind], (CENTER_X, 220 + self.entrance_offset(.32, 18)))
            return
        if not celebrating:
            place(screen, self.art.clear_title, (CENTER_X, 162))
            pg.draw.line(screen, "#d5993c", (CENTER_X - 161, 197), (CENTER_X + 161, 197), 2)
            return
        enter = min(1.0, age / .40)
        scale = 1 + .4 * (1 - enter) ** 2 - .055 * math.sin(math.pi * enter)
        title = self.art.titles[self.kind]
        if enter < 1:
            title = pg.transform.rotozoom(title, 0, scale)
        place(screen, title, (CENTER_X, 133 + round(6 * math.sin(math.pi * enter))))
        inset = round(29 * (1 - enter))
        place(screen, self.art.laurels[0], (CENTER_X - 277 - inset, 139))
        place(screen, self.art.laurels[1], (CENTER_X + 277 + inset, 139))
        place(screen, self.art.banners[self.kind], (CENTER_X, 220))

    def draw_character(self, screen, celebration_age):
        if self.result.captured:
            character = self.art.caught_character
            center = 138 - self.entrance_offset(.34, 30)
            pg.draw.ellipse(screen, "#071e20", (center - 125, 574, 246, 25))
            screen.blit(character, character.get_rect(midbottom=(center, 588)))
            return
        age = celebration_age if self.perfect else self.elapsed
        character = self.app.art.actor("victory", "down", age, 389, True)
        place(screen, self.art.character_glow, (133, 418))
        pg.draw.ellipse(screen, "#071e20", (21, 578, 216, 26))
        screen.blit(character, character.get_rect(midbottom=(132, 594)))
        if self.perfect and self.elapsed >= CELEBRATION_START:
            self.sparkles(screen, (135, 307), min(.8, celebration_age) / .8, spread=72)
            self.sparkles(screen, (CENTER_X, 101), min(.8, celebration_age) / .8, spread=240)

    def draw_achievements(self, screen, shake):
        for i, start in enumerate(self.stamp_starts):
            if not self.perfect and self.elapsed < RESULT_REVEALS[i]:
                continue
            cx = PANEL.x + (2 * i + 1) * PANEL.w // 6 + shake
            age = self.elapsed - start
            completed = self.revealed(i)
            if self.passed[i] and 0 <= age <= self.stamp_duration:
                glow_alpha = round(255 * (1 - age / self.stamp_duration))
                place_alpha(screen, self.art.achievement_glow, (cx, 327), glow_alpha)
            gold = self.passed[i] if self.kind is ResultType.SUCCESS else completed
            place(screen, self.art.icons[i][gold], (cx, 326))
            border, rim, fill = ("#f5cb68", "#7f4a1d", "#ffcc62") if self.passed[i] else (
                "#a2aeae", "#536060", "#b7bdbb")
            pg.draw.rect(screen, border, (cx - 88, 417, 176, 55), width=2, border_radius=12)
            pg.draw.rect(screen, rim, (cx - 70, 402, 140, 29), border_radius=13)
            pg.draw.rect(screen, fill, (cx - 68, 400, 136, 26), border_radius=12)
            place(screen, self.labels[i], (cx, 413))
            place(screen, self.values[i], (cx, 448))
            if completed:
                t = min(1.0, max(0.0, (age - .09) / (self.stamp_duration - .09)))
                place(screen, self.art.stamps[round(t * 24)], (cx + 47, 361 - round(19 * (1 - t))))
                self.sparkles(screen, (cx + 46, 354), t, spread=26)

    def entrance_offset(self, duration, distance):
        return round(distance * (1 - min(1.0, self.elapsed / duration)) ** 2)

    @staticmethod
    def sparkles(screen, center, phase, spread):
        if not 0 < phase < 1:
            return
        for i, (dx, dy) in enumerate(((-1, -.55), (-.7, .7), (.37, -1), (.88, -.47), (1, .37))):
            distance = spread * (.65 + phase * .55)
            x, y = round(center[0] + dx * distance), round(center[1] + dy * distance)
            size = max(1, round((6 + i % 2 * 3) * math.sin(phase * math.pi)))
            pg.draw.polygon(screen, "#ffc353", ((x, y - size), (x + size // 2, y),
                                               (x, y + size), (x - size // 2, y)))
            if size >= 3:
                pg.draw.circle(screen, "#fff6bb", (x, y), 1)

    def draw_buttons(self, screen):
        for i, (_, _, rect) in enumerate(self.buttons):
            enabled = self.ready and (i != 2 or self.next_enabled)
            focused = enabled and i == self.index
            hovered = enabled and i == self.hovered
            pressed = hovered and i == self.pressed
            featured = enabled and i == (1 if self.result.captured else 2)
            if focused or hovered or featured:
                pulse = (1 + math.sin(self.elapsed * 6)) / 2
                failure_focus = featured and self.result.captured
                glow = self.art.retry_glow if failure_focus else self.art.button_glow
                glow_alpha = round(155 + 100 * pulse) if featured else 138
                place_alpha(screen, glow, (rect.centerx, rect.y + 49), glow_alpha)
                if failure_focus:
                    pg.draw.circle(screen, "#963745", (rect.centerx, rect.y + 43), 46, 5)
                if focused:
                    outline = "#ffc3b8" if failure_focus else "#ffe390"
                    pg.draw.circle(screen, outline, (rect.centerx, rect.y + 43), 45 + round(pulse * 2), 2)
            if pressed:
                image = self.art.pressed_buttons[i]
            elif hovered:
                image = self.art.hover_buttons[i]
            elif i == 2 and not self.next_enabled:
                image = self.art.disabled_next
            else:
                image = self.art.buttons[i]
            place(screen, image, (rect.centerx, rect.centery + (3 if pressed else 0)))
        if self.elapsed < self.feedback_until:
            place(screen, self.feedback, (CENTER_X, 624))
        elif self.app.progress != self.app.saved_progress:
            place(screen, self.unsaved, (CENTER_X, 624))
