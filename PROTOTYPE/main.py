"""GAME BA'TO desktop entry point."""
from functools import partial
import logging
import os
import sys

from runtime import configure_frozen_logging, default_save_path

if __name__ == "__main__" and getattr(sys, "frozen", False):
    configure_frozen_logging()

import pygame as pg

from assets import Art, GAME_TITLE, ROOT, opaque_surface
from audio import AudioManager, LEVEL_START, MusicState
from gameplay import Hall, HEIGHT, WIDTH
from hud import HUDArt
from menus import Menu
from progress import read_progress, write_progress
from results import ResultsScene
from results_art import ResultsArt
from vision import Vision


class App:
    def __init__(self, save_path=None):
        pg.display.init()
        pg.font.init()
        self.window = pg.display.set_mode((WIDTH, HEIGHT), pg.RESIZABLE)
        pg.display.set_caption(GAME_TITLE)
        self.canvas = opaque_surface((WIDTH, HEIGHT))
        self.art = Art()
        self.save_path = save_path if save_path is not None else default_save_path(ROOT)
        self.audio = AudioManager(settings_path=self.save_path.with_name("audio.json"))
        self.hud_art = HUDArt(self.art, self.canvas.get_size())
        self.results_art = {}
        self.vision = Vision(self.art)
        self.progress = self.saved_progress = read_progress(self.save_path)
        self.running = True
        self.result_input_until = 0
        self.active_level = None
        self.level_factory = Hall
        self.current_level = "senate_hall"
        self.unlock_pending = False
        self.show("landing")
        logging.info("Game window ready. Mixer %s; loaded %d sound cues.", pg.mixer.get_init(), len(self.audio.clips))

    def show(self, name, level_id=None):
        if level_id is not None:
            self.current_level = level_id
        if name == "gameplay":
            self.start_level(partial(Hall, level_id=self.current_level))
            return
        self.audio.stop(keep_click=True)
        self.active_level = None
        self.unlock_pending = False
        self.scene = Menu(self, name)
        self.audio.select_music(MusicState.MENU)

    def start_level(self, factory=Hall):
        """Create a fresh mission through the common start, restart, and retry path."""
        self.audio.stop(keep_click=True)
        self.unlock_pending = False
        level = factory(self)
        self.current_level = getattr(level, "level_id", self.current_level)
        self.level_factory = factory
        self.scene = self.active_level = level
        self.audio.play(LEVEL_START)
        self.audio.start_level_music(
            getattr(level, "music_track", None), getattr(level, "chase_music_track", None)
        )
        logging.info("Started level %s", self.current_level)

    def restart_level(self):
        self.start_level(self.level_factory)

    def quit_to_main_menu(self):
        self.level_factory = Hall
        self.show("select", "senate_hall")

    def pause(self, hall, name="pause"):
        self.audio.stop(keep_click=True, keep_red_alert=True)
        self.audio.select_music(MusicState.PAUSED)
        hall.paused = True
        hall.hud.pressed = None
        hall.clear_capture_particles()
        self.scene = Menu(self, name, hall)

    def resume(self, hall):
        hall.paused = False
        hall.hud.pressed = None
        hall.hud.controls.reset()
        self.scene = hall
        self.audio.select_music(self.audio.resume_music_state)

    @property
    def completed(self):
        return self.progress.completed

    def record_result(self, result):
        self.audio.select_music(MusicState.RESULTS)
        previous = self.progress
        self.progress = self.progress.record(result)
        self.unlock_pending |= (self.completed and not previous.completed or
                                self.progress.parking_completed and not previous.parking_completed)
        if self.progress != self.saved_progress and write_progress(self.save_path, self.progress):
            self.saved_progress = self.progress

    def show_result(self, result):
        if result.result_type is None:
            raise ValueError("A results screen needs an escape or capture.")
        if isinstance(self.scene, ResultsScene) and self.scene.result == result:
            return
        self.audio.select_music(MusicState.RESULTS)
        captured = result.captured
        if captured not in self.results_art:
            self.results_art[captured] = ResultsArt(self.art, self.canvas.get_size(), captured=captured)
        self.scene = ResultsScene(self, result, self.results_art[captured])
        self.active_level = None
        melody = f"result_{result.result_type.value}"
        self.audio.play_sequence(melody)
        if self.unlock_pending:
            self.audio.play_sequence("level_unlocked")
        self.unlock_pending = False

    def leave_result(self, destination, level_id=None):
        if destination == "gameplay" and level_id is None:
            self.restart_level()
        else:
            self.show(destination, level_id)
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
        if event.type == pg.KEYDOWN and event.key == pg.K_m:
            if not getattr(event, "repeat", False):
                self.audio.toggle_mute()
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
            if self.scene is self.active_level:
                self.scene.advance_clock(now - time_sample)
            time_sample = now
            for event in pg.event.get():
                previous = self.scene
                self.handle(event)
                if self.scene is not previous:
                    # Start a scene's clock after transition and asset setup.
                    time_sample = pg.time.get_ticks()
            if self.running:
                if self.scene is self.active_level:
                    self.scene.update(dt, count_time=False)
                else:
                    self.scene.update(dt)
                self.audio.update(dt)
                self.draw()
            frames += 1


if __name__ == "__main__":
    try:
        limit = os.getenv("GAME_BATO_SMOKE_FRAMES")
        App().run(int(limit) if limit else None)
    finally:
        pg.quit()
