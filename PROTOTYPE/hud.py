"""Screen-fixed controls and the animated document folder."""
import math

import pygame as pg

from assets import fitted
from controls_hud import ControlArt, ControlIndicators
from results_art import blit_alpha, text

SHEET = "UI/FILL ANIMATION.png"
BUTTON_SIZE = 66
GAP = 9
MARGIN = 24
FILL_SECONDS = .30
PAUSE_PANEL = "assets/ui/pause_panel_frame.png"
PAUSE_CHARACTER = "assets/ui/pause_character_peek.png"
PAUSE_ENTRANCE_SECONDS = .15
PAUSE_ACTIONS = (("Resume", "resume"), ("Restart Level", "restart"),
                 ("Level Select", "select"), ("Quit to Main Menu", "quit_to_main_menu"))


def pause_button(size, title, highlighted):
    image = pg.Surface((size[0] + 8, size[1] + 8), pg.SRCALPHA)
    pill = pg.Rect(4, 4, *size)
    radius = pill.height // 2
    if highlighted:
        pg.draw.rect(image, (255, 175, 36, 42), pill.inflate(8, 8), border_radius=radius + 4)
        pg.draw.rect(image, (255, 198, 53, 102), pill.inflate(4, 4), border_radius=radius + 2)
        gradient = pg.Surface(size, pg.SRCALPHA)
        top, bottom = pg.Color("#fff09a"), pg.Color("#ffa914")
        for y in range(pill.height):
            gradient.fill(top.lerp(bottom, y / (pill.height - 1)), (0, y, pill.width, 1))
        mask = pg.Surface(size, pg.SRCALPHA)
        mask.fill((255, 255, 255, 0))
        pg.draw.rect(mask, "white", mask.get_rect(), border_radius=radius)
        gradient.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
        image.blit(gradient, pill)
        pg.draw.rect(image, "#c48320", pill, 2, border_radius=radius)
        pg.draw.rect(image, "#fff5d3", pill.inflate(-6, -6), 2, border_radius=radius - 3)
    else:
        pg.draw.rect(image, "#06404a", pill, border_radius=radius)
        pg.draw.rect(image, "#fff9ed", pill, 2, border_radius=radius)
    caption = text(title, 33, "#1d2629" if highlighted else "#fffaf1", italic=True)
    image.blit(caption, caption.get_rect(center=pill.center))
    return image


class PauseArt:
    def __init__(self, art, canvas_size):
        frame = art.load(PAUSE_PANEL)
        character = art.load(PAUSE_CHARACTER)
        self.frame = self.trim_and_scale(frame, (450, 494))
        self.character = self.trim_and_scale(character, (220, 106))
        if self.frame is None:
            self.frame = pg.Surface((450, 494), pg.SRCALPHA)
            pg.draw.rect(self.frame, "#06323b", self.frame.get_rect(), border_radius=24)
            pg.draw.rect(self.frame, "#ffc450", self.frame.get_rect(), 3, border_radius=24)
            title = text("PAUSED", 64, italic=True)
            self.frame.blit(title, title.get_rect(midtop=(225, 28)))
            pg.draw.line(self.frame, "#ffc450", (22, 188), (428, 188), 4)

        self.rect = self.frame.get_rect(center=(canvas_size[0] // 2, canvas_size[1] // 2))
        size = (round(self.rect.width * .77), round(self.rect.height * .096))
        self.buttons = []
        for index, (title, action) in enumerate(PAUSE_ACTIONS):
            button = pg.Rect(0, 0, *size)
            button.midtop = (self.rect.centerx, self.rect.top + round(self.rect.height * (.445 + .123 * index)))
            self.buttons.append((title, action, button))
        self.button_art = tuple((pause_button(size, title, False), pause_button(size, title, True))
                                for title, _ in PAUSE_ACTIONS)

    @staticmethod
    def trim_and_scale(image, size):
        if image is None:
            return None
        bounds = image.get_bounding_rect(min_alpha=12)
        if not bounds:
            return None
        trimmed = image.subsurface(bounds)
        return pg.transform.smoothscale(trimmed, fitted(trimmed, (0, 0, *size)).size)

    def entrance(self, elapsed):
        progress = 1 - (1 - min(elapsed / PAUSE_ENTRANCE_SECONDS, 1)) ** 3
        scale = .94 + .06 * progress
        rect = pg.Rect(0, 0, round(self.rect.width * scale), round(self.rect.height * scale))
        rect.center = self.rect.center
        return rect, round(255 * progress)

    def draw(self, target, elapsed, selected):
        overlay = self.frame.copy()
        if self.character is not None:
            shiver = round(1.35 * math.sin(elapsed * 40) + .65 * math.sin(elapsed * 67))
            # Put the rail painted under the hands directly over the frame's divider.
            divider = round(overlay.get_height() * .38)
            character = self.character.get_rect(
                midbottom=(overlay.get_width() // 2 + shiver, divider + 5))
            overlay.blit(self.character, character)
        for index, (_, _, rect) in enumerate(self.buttons):
            button = self.button_art[index][index == selected]
            center = (rect.centerx - self.rect.x, rect.centery - self.rect.y)
            overlay.blit(button, button.get_rect(center=center))
        rect, alpha = self.entrance(elapsed)
        if rect.size != overlay.get_size():
            overlay = pg.transform.smoothscale(overlay, rect.size)
        blit_alpha(target, overlay, rect, alpha)


class HUDArt:
    def __init__(self, art, canvas_size):
        source = art.load(SHEET)

        def icon(region, size):
            if source is not None and source.get_rect().contains(region):
                image = source.subsurface(region)
                bounds = image.get_bounding_rect(16)
                if bounds:
                    image = image.subsurface(bounds.inflate(2, 2).clip(image.get_rect()))
                else:
                    image = art.placeholder()
            else:
                image = art.placeholder()
            return pg.transform.smoothscale(image, fitted(image, (0, 0, *size)).size)

        # The first row supplies both buttons. The bottom right holds the
        # fully colored folder, including the papers and stamp.
        self.buttons = {}
        for action, region in (("pause", (50, 10, 229, 235)), ("bag", (279, 10, 231, 235))):
            normal = icon(region, (BUTTON_SIZE, BUTTON_SIZE))
            highlight = normal.copy()
            highlight.fill((18, 13, 8), special_flags=pg.BLEND_RGB_ADD)
            pressed = pg.transform.smoothscale(highlight, (normal.get_width() - 4, normal.get_height() - 4))
            self.buttons[action] = normal, highlight, pressed
        self.folder = icon((1745, 480, 355, 244), (96, 75)).convert_alpha()
        self.grayscale_folder = pg.transform.grayscale(self.folder).convert_alpha()
        self.controls = ControlArt(art)
        self.pause = PauseArt(art, canvas_size)


class DocumentFolderIndicator:
    def __init__(self, color, grayscale, position, required_ids, collected_ids):
        self.color = color
        self.grayscale = grayscale
        self.rect = color.get_rect(topright=position)
        self.required_ids = frozenset(required_ids)
        self.font = pg.font.Font(None, 21)
        self.count = 0
        self.displayed = self.target = self.progress(collected_ids)
        self.start = self.displayed
        self.elapsed = FILL_SECONDS

    def progress(self, collected_ids):
        self.count = len(self.required_ids.intersection(collected_ids))
        return self.count / max(1, len(self.required_ids))

    def set_collection(self, collected_ids):
        target = self.progress(collected_ids)
        if target != self.target:
            self.start = self.displayed
            self.target = target
            self.elapsed = 0

    def update(self, dt):
        if self.elapsed >= FILL_SECONDS:
            return
        self.elapsed = min(self.elapsed + dt, FILL_SECONDS)
        fraction = self.elapsed / FILL_SECONDS
        eased = fraction * fraction * (3 - 2 * fraction)
        self.displayed = self.start + (self.target - self.start) * eased

    def draw(self, screen):
        width, height = self.rect.size
        color_height = round(height * self.displayed)
        split = height - color_height
        # Draw disjoint strips so the same transparent edge is never blended twice.
        if split:
            screen.blit(self.grayscale, self.rect, (0, 0, width, split))
        if color_height:
            screen.blit(self.color, (self.rect.x, self.rect.y + split), (0, split, width, color_height))
        counter = self.font.render(f"{self.count}/{len(self.required_ids)}", True, "#fff0cf")
        box = counter.get_rect(midtop=(self.rect.centerx, self.rect.bottom + 2)).inflate(12, 4)
        pg.draw.rect(screen, "#102023", box, border_radius=7)
        screen.blit(counter, counter.get_rect(center=box.center))


class GameplayHUD:
    def __init__(self, art, width, height, required_ids, collected_ids):
        self.art = art
        self.buttons = {
            action: pg.Rect(MARGIN + i * (BUTTON_SIZE + GAP), MARGIN, BUTTON_SIZE, BUTTON_SIZE)
            for i, action in enumerate(art.buttons)
        }
        self.folder = DocumentFolderIndicator(art.folder, art.grayscale_folder,
                                              (width - MARGIN, MARGIN), required_ids, collected_ids)
        self.controls = ControlIndicators(art.controls, width, height)
        self.hovered = None
        self.pressed = None

    def handle_mouse(self, event, point, only=None):
        if event.type in (pg.WINDOWLEAVE, pg.WINDOWFOCUSLOST):
            self.hovered = self.pressed = None
            return None
        if event.type not in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            return None
        self.hovered = None
        if point is not None:
            for action, rect in self.buttons.items():
                if only is not None and action != only:
                    continue
                dx, dy = point[0] - rect.centerx, point[1] - rect.centery
                if dx * dx + dy * dy <= (BUTTON_SIZE / 2) ** 2:
                    self.hovered = action
                    break
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            self.pressed = self.hovered
        elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
            pressed, self.pressed = self.pressed, None
            if pressed == self.hovered:
                return pressed
        return None

    def draw(self, screen, sprint=None):
        for action, rect in self.buttons.items():
            frame = 0
            if action == self.hovered:
                frame = 2 if action == self.pressed else 1
            image = self.art.buttons[action][frame]
            screen.blit(image, image.get_rect(center=rect.center))
        self.folder.draw(screen)
        if sprint is not None:
            self.controls.draw(screen, sprint)
