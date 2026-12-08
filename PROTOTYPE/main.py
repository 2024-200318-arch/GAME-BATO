"""GAME BA'TO desktop entry point."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import warnings

import pygame as pg

from assets import Art, GAME_TITLE, ROOT
from gameplay import Hall, HEIGHT, WIDTH
from hud import HUDArt
from menus import Menu
from results import ResultsScene
from results_art import ResultsArt
from vision import Vision


def read_progress(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return isinstance(value, dict) and value.get("senate_hall_completed") is True
    except (OSError, ValueError):
        return False


def write_progress(path):
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump({"senate_hall_completed": True, "parking_lot": "coming_soon"}, file)
        temporary.replace(path)
        return True
    except OSError as exc:
        warnings.warn(f"Could not save progress: {exc}")
        return False
    finally:
        if temporary:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                warnings.warn(f"Could not remove temporary save: {exc}")


class App:
    def __init__(self, save_path=None):
        pg.display.init()
        pg.font.init()
        self.window = pg.display.set_mode((WIDTH, HEIGHT), pg.RESIZABLE)
        pg.display.set_caption(GAME_TITLE)
        self.canvas = pg.Surface((WIDTH, HEIGHT)).convert()
        self.art = Art()
        self.hud_art = HUDArt(self.art)
        self.results_art = {}
        self.vision = Vision(self.art)
        self.save_path = save_path if save_path is not None else ROOT / "data" / "progress.json"
        self.completed = read_progress(self.save_path)
        self.running = True
        self.result_input_until = 0
        self.show("landing")

    def show(self, name):
        self.scene = Hall(self) if name == "gameplay" else Menu(self, name)

    def pause(self, hall, name="pause"):
        hall.paused = True
        hall.hud.pressed = None
        self.scene = Menu(self, name, hall)

    def complete(self, result):
        if result.perfect_result and not self.completed:
            self.completed = write_progress(self.save_path)

    def show_result(self, result):
        perfect = result.perfect_result
        if perfect not in self.results_art:
            self.results_art[perfect] = ResultsArt(self.art, self.canvas.get_size(), incomplete=not perfect)
        self.scene = ResultsScene(self, result, self.results_art[perfect])

    def leave_result(self, destination):
        self.show(destination)
        self.result_input_until = pg.time.get_ticks() + 180

    def viewport(self):
        rect = self.canvas.get_rect().fit(self.window.get_rect())
        rect.width, rect.height = max(1, rect.width), max(1, rect.height)
        rect.center = self.window.get_rect().center
        return rect

    def logical(self, point):
        rect = self.viewport()
        if not rect.collidepoint(point):
            return None
        return ((point[0] - rect.x) * WIDTH / rect.width,
                (point[1] - rect.y) * HEIGHT / rect.height)

    def handle(self, event):
        if event.type == pg.QUIT:
            self.running = False
            return
        if event.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            if pg.time.get_ticks() < self.result_input_until:
                return
        position = self.logical(event.pos) if hasattr(event, "pos") else None
        self.scene.handle(event, position)

    def draw(self):
        self.scene.draw(self.canvas)
        self.window.fill("#080d0e")
        rect = self.viewport()
        self.window.blit(pg.transform.smoothscale(self.canvas, rect.size), rect)
        pg.display.flip()

    def run(self, frame_limit=None):
        clock = pg.time.Clock()
        time_sample = pg.time.get_ticks()
        frames = 0
        while self.running and (frame_limit is None or frames < frame_limit):
            dt = min(clock.tick(60) / 1000, .05)
            now = pg.time.get_ticks()
            if isinstance(self.scene, Hall):
                self.scene.advance_clock(now - time_sample)
            time_sample = now
            for event in pg.event.get():
                previous = self.scene
                self.handle(event)
                if self.scene is not previous:
                    # Start a scene's clock after transition and asset setup.
                    time_sample = pg.time.get_ticks()
            if self.running:
                if isinstance(self.scene, Hall):
                    self.scene.update(dt, count_time=False)
                else:
                    self.scene.update(dt)
                self.draw()
            frames += 1


if __name__ == "__main__":
    try:
        limit = os.getenv("GAME_BATO_SMOKE_FRAMES")
        App().run(int(limit) if limit else None)
    finally:
        pg.quit()
