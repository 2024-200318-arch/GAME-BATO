"""Screen-fixed controls and the animated document folder."""
import pygame as pg

from assets import fitted
from controls_hud import ControlArt, ControlIndicators

SHEET = "UI/FILL ANIMATION.png"
BUTTON_SIZE = 66
GAP = 9
MARGIN = 24
FILL_SECONDS = .30


class HUDArt:
    def __init__(self, art):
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


class DocumentFolderIndicator:
    def __init__(self, color, grayscale, position, required_ids, collected_ids):
        self.color = color
        self.grayscale = grayscale
        self.rect = color.get_rect(topright=position)
        self.required_ids = frozenset(required_ids)
        self.displayed = self.target = self.progress(collected_ids)
        self.start = self.displayed
        self.elapsed = FILL_SECONDS

    def progress(self, collected_ids):
        return len(self.required_ids.intersection(collected_ids)) / max(1, len(self.required_ids))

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
