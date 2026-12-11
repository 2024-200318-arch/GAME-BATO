"""Exercise the prototype through its normal event and simulation interfaces."""
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import warnings

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame as pg

from assets import MAP, PARKING
from gameplay import Guard, Hall, advance
from level_result import LevelResult, ResultType
import level_data as data
from main import App
from progress import LevelProgress, read_progress
from results import CELEBRATION_START
from sprint import SprintState
from vision import DIRECTIONS, can_see


class Keys(set):
    def __getitem__(self, key):
        return key in self


def verify_vision(app):
    target = pg.Surface((440, 440), pg.SRCALPHA)
    origin = pg.Vector2(500, 400)
    for angle, direction in DIRECTIONS.items():
        guard = Guard()
        guard.position = origin.copy()
        guard.steer(origin + direction * 80, data.PATROL_SPEED, .1, (), "guard_walk")
        assert guard.vision_heading == angle
        guard.steer(guard.position, data.PATROL_SPEED, .1, (), "guard_walk")
        assert guard.vision_heading == angle
        assert can_see(origin, angle, origin + direction * 175, ())
        assert not can_see(origin, angle, origin + direction * 181, ())
        assert not can_see(origin, angle, origin + direction.rotate(34) * 80, ())
        for center in ((210, 210), (231, 199)):
            target.fill((0, 0, 0, 0))
            app.vision.draw(target, center, guard.position, angle, "patrol", ())
            sample = pg.Vector2(center) + direction * 100
            outside = pg.Vector2(center) + direction.rotate(45) * 100
            assert target.get_at((round(sample.x), round(sample.y))).g > 200
            assert target.get_at((round(outside.x), round(outside.y))).a == 0

    blocker = pg.Rect(560, 382, 25, 36)
    assert not can_see(origin, 0, origin + (100, 0), (blocker,))
    assert can_see(origin, 0, origin + (100, 45), (blocker,))
    for state, (filename, color) in data.VISION_STYLES.items():
        assert app.art.load(f"CAPTORS/VISION/{filename}").get_size() == (512, 512)
        target.fill((0, 0, 0, 0))
        app.vision.draw(target, (210, 210), origin, 0, state, (blocker,))
        assert target.get_at((250, 210)) == color
        assert target.get_at((280, 210)).a == 0  # Inside the obstacle
        assert target.get_at((310, 210)).a == 0  # Its shadow
        assert target.get_at((310, 255)) == color


def verify_document_art(app):
    hall = Hall(app)
    assert hall.page is not None and hall.page.get_at((0, 0)).a == 0
    sprite_color = hall.page.get_at(hall.page.get_rect().center)
    assert sprite_color.a >= 250
    for x, y in ((78, 102), (126, 144)):
        hall.camera.update(x, y)
        hall.advance_clock(430)
        hall.draw(app.canvas)
        for position in data.PAGES.values():
            bob = math.sin(hall.elapsed * 3 + position[0] * .03) * 4
            point = hall.project((position[0], position[1] + bob))
            actual = app.canvas.get_at(point)
            assert all(abs(a - b) <= 4 for a, b in zip(sprite_color[:3], actual[:3]))

    # Touch the lower edge of the fixed pickup box while the art floats upward.
    x, y = data.PAGES["page_01"]
    hall.advance_clock(400)
    hall.player.position.update(x, y + 24)
    hall.update(0, Keys())
    assert hall.pages == {"page_01"}


def verify_hud(app, mouse):
    previous_scene = app.scene
    app.show("gameplay")
    hall = app.scene
    hud = hall.hud
    folder = hud.folder
    pause = hud.buttons["pause"].center
    bag = hud.buttons["bag"].center
    for size in ((960, 640), (1280, 570), (580, 850)):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        mouse(pg.MOUSEMOTION, pause)
        assert hud.hovered == "pause"
        mouse(pg.MOUSEBUTTONDOWN, pause)
        assert hud.pressed == "pause" and app.scene is hall
        mouse(pg.MOUSEBUTTONUP, (pause[0] + 80, 130))
        assert hud.pressed is None and hud.hovered is None and app.scene is hall
        mouse(pg.MOUSEBUTTONDOWN, pause)
        mouse(pg.MOUSEBUTTONUP, pause)
        assert app.scene.name == "pause" and hall.paused
        mouse(pg.MOUSEBUTTONDOWN, bag)
        mouse(pg.MOUSEBUTTONUP, bag)
        assert app.scene.name == "pause"
        mouse(pg.MOUSEBUTTONDOWN, pause)
        mouse(pg.MOUSEBUTTONUP, pause)
        assert app.scene is hall and not hall.paused
        mouse(pg.MOUSEBUTTONDOWN, bag)
        mouse(pg.MOUSEBUTTONUP, bag)
        assert app.scene.name == "bag" and hall.paused
        mouse(pg.MOUSEBUTTONDOWN, bag)
        mouse(pg.MOUSEBUTTONUP, bag)
        assert app.scene is hall and not hall.paused

    rendered = pg.Surface(app.canvas.get_size(), pg.SRCALPHA)
    width, height = folder.rect.size
    for count in range(5):
        if count:
            # Use the actual mission pickup instead of a HUD-only count.
            hall.player.position.update(data.PAGES[f"page_{count:02d}"])
            hall.update(0, Keys())
            assert folder.displayed == (count - 1) / 4
            assert folder.target == count / 4
            hall.update(.15, Keys())
            assert folder.displayed == (count - .5) / 4
            if count == 1:
                mouse(pg.MOUSEBUTTONDOWN, bag)
                mouse(pg.MOUSEBUTTONUP, bag)
                assert app.scene.name == "bag" and hall.paused
                play_time = hall.elapsed
                hall.advance_clock(1000)
                hall.update(1, Keys())
                app.draw()
                assert hall.elapsed == play_time
                assert hall.pages == {"page_01"} and folder.displayed == .125
                mouse(pg.MOUSEBUTTONDOWN, bag)
                mouse(pg.MOUSEBUTTONUP, bag)
                assert app.scene is hall and not hall.paused
            if count == 2:
                app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
                play_time = hall.elapsed
                hall.advance_clock(1000)
                hall.update(1, Keys())
                assert app.scene.name == "pause" and folder.displayed == .375
                assert hall.elapsed == play_time
                app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE))
                assert app.scene is hall
            hall.update(.15, Keys())
        assert folder.displayed == count / 4
        rendered.fill((0, 0, 0, 0))
        hud.draw(rendered)
        assert rendered.get_at((0, 0)).a == 0
        assert rendered.get_at(hud.buttons["pause"].topleft).a == 0
        split = height - round(height * count / 4)
        for top, bottom, source in ((0, split, folder.grayscale), (split, height, folder.color)):
            if top != bottom:
                clip = pg.Rect(0, top, width, bottom - top)
                actual = rendered.subsurface(clip.move(folder.rect.topleft))
                assert pg.image.tobytes(actual, "RGBA") == pg.image.tobytes(source.subsurface(clip), "RGBA")

    assert pg.image.tobytes(folder.grayscale, "RGBA")[3::4] == pg.image.tobytes(folder.color, "RGBA")[3::4]
    gray = pg.image.tobytes(folder.grayscale, "RGB")
    assert gray[::3] == gray[1::3] == gray[2::3]
    hall.update(.1, Keys())
    assert len(hall.pages) == 4 and folder.displayed == 1
    folder_center = folder.rect.center
    app.draw()
    sample = app.canvas.get_at(folder_center)
    hall.camera.update(12, 0)
    app.draw()
    assert folder.rect.center == folder_center
    assert all(abs(a - b) <= 3 for a, b in zip(sample, app.canvas.get_at(folder_center)))

    restored = Hall(app, ("page_02", "page_02", "other_item"))
    folder = restored.hud.folder
    assert folder.displayed == folder.target == .25
    folder.set_collection(("page_02", "page_03"))
    folder.update(.1)
    previous_value = folder.displayed
    folder.set_collection(("page_02", "page_02", "page_03", "page_04", "other_item"))
    assert folder.displayed == previous_value and folder.target == .75
    folder.update(.1)
    assert previous_value < folder.displayed < .75
    folder.update(.25)
    assert folder.displayed == .75
    app.scene = previous_scene


def verify_sprint(app, key):
    previous_scene = app.scene
    app.show("gameplay")
    hall = app.scene
    hall.solids = ()
    hall.guard.position.update(-1000, -1000)
    hall.guard.timer = 30
    controls = hall.hud.controls
    sprint = hall.sprint

    start = hall.player.position.copy()
    hall.update(.2, Keys((pg.K_LSHIFT, pg.K_RSHIFT)))
    assert hall.player.position == start and sprint.fill == 1 and sprint.state is SprintState.READY
    assert not any(controls.presses.values())

    hall.update(.04, Keys((pg.K_w,)))
    assert controls.presses == {"W": .5, "A": 0, "S": 0, "D": 0, "Shift": 0}
    hall.update(.04, Keys((pg.K_w, pg.K_d)))
    assert controls.presses == {"W": 1, "A": 0, "S": 0, "D": .5, "Shift": 0}
    start = hall.player.position.copy()
    hall.update(.08, Keys((pg.K_w, pg.K_a, pg.K_s, pg.K_d, pg.K_LSHIFT)))
    assert all(controls.presses[name] == 1 for name in "WASD")
    assert hall.player.position == start and sprint.fill == 1
    hall.update(.05, Keys((pg.K_UP,)))
    assert hall.player.position.y < start.y
    assert all(controls.presses[name] == .5 for name in "WASD")
    hall.update(.05, Keys((pg.K_UP,)))
    assert not any(controls.presses.values())

    start = hall.player.position.x
    hall.update(1, Keys((pg.K_d, pg.K_RSHIFT)))
    assert abs(hall.player.position.x - start - data.RUN_SPEED) < .001
    assert hall.player.clip == "alternate_run"
    assert sprint.state is SprintState.SPRINTING and sprint.fill == .75
    assert controls.presses["Shift"] == 1
    key(pg.K_ESCAPE)
    hall.update(10, Keys((pg.K_d, pg.K_RSHIFT)))
    assert sprint.fill == .75 and controls.presses["Shift"] == 1
    key(pg.K_ESCAPE)
    assert not any(controls.presses.values())
    hall.update(.1, Keys((pg.K_d,)))
    assert sprint.state is SprintState.COOLDOWN and sprint.cooldown_remaining == 1
    assert sprint.fill == .75 and hall.player.clip == "walk"
    key(pg.K_ESCAPE)
    hall.update(10, Keys())
    assert sprint.cooldown_remaining == 1
    key(pg.K_ESCAPE)
    start = hall.player.position.x
    hall.update(.25, Keys((pg.K_d, pg.K_LSHIFT)))
    assert abs(hall.player.position.x - start - data.WALK_SPEED * .25) < .001
    assert sprint.state is SprintState.COOLDOWN and sprint.fill == .8125
    hall.update(.75, Keys((pg.K_d, pg.K_LSHIFT)))
    assert sprint.state is SprintState.READY and sprint.fill == 1

    start = hall.player.position.x
    for capacity in (.75, .50, .25, 0):
        hall.update(1, Keys((pg.K_d, pg.K_LSHIFT)))
        assert sprint.fill == capacity
    assert abs(hall.player.position.x - start - 4 * data.RUN_SPEED) < .001
    assert sprint.state is SprintState.COOLDOWN and sprint.cooldown_remaining == 4
    hall.update(4, Keys())
    hall.update(.5, Keys((pg.K_d, pg.K_LSHIFT)))
    hall.update(.1, Keys((pg.K_LSHIFT,)))
    assert sprint.cooldown_remaining == .5 and sprint.fill == .875

    blocked = Hall(app)
    blocked.solids = (pg.Rect(0, data.SPAWN[1] + 2, data.SIZE[0], 30),)
    blocked.update(.1, Keys((pg.K_s, pg.K_LSHIFT)))
    assert blocked.player.position == pg.Vector2(data.SPAWN)
    assert blocked.sprint.state is SprintState.READY and blocked.sprint.fill == 1

    radial = app.hud_art.controls.radial
    full, empty = radial[-1], radial[0]
    top_left, top_right, bottom_left = (18, 19), (59, 19), (18, 59)
    assert full.get_at(top_left) != empty.get_at(top_left)
    assert radial[270].get_at(top_left) == empty.get_at(top_left)
    assert radial[270].get_at(bottom_left) == full.get_at(bottom_left)
    assert radial[90].get_at(top_right) == full.get_at(top_right)
    assert radial[90].get_at(bottom_left) == empty.get_at(bottom_left)
    assert pg.image.tobytes(radial[270], "RGBA")[3::4] == pg.image.tobytes(full, "RGBA")[3::4]
    assert full.get_at((0, 0)).a == 0
    for size in ((960, 640), (1280, 570), (580, 850)):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        app.draw()
        for point in (*controls.origins.values(), controls.icon_origin):
            assert app.canvas.get_rect().collidepoint(point)
    app.scene = previous_scene


def verify_failed(app, save, key, mouse):
    previous = app.scene
    required = list(data.PAGES)
    for elapsed, documents, passed in (
        (15_000, required[:2], (False, True, False)),
        (24_580, required, (False, True, True)),
        (45_000, required[:2], (False, False, False)),
    ):
        app.show("gameplay")
        hall = app.scene
        hall.pages.update(documents)
        hall.advance_clock(elapsed)
        hall.guard.position.update(hall.player.position)
        hall.update(0, Keys())
        capture = hall.result
        assert capture.elapsed_seconds == elapsed / 1000
        assert capture.documents_collected == len(documents) and capture.player_was_caught
        hall.pages.clear()
        hall.advance_clock(999)
        hall.update(.1, Keys((pg.K_d,)))
        assert app.scene is hall and hall.player.position == pg.Vector2(data.SPAWN)
        assert hall.result is capture and hall.elapsed == elapsed / 1000
        hall.update(2, Keys())
        scene = app.scene
        assert scene.name == "failed" and scene.passed == passed and scene.index == 1
        assert tuple(scene.revealed(i) for i in range(3)) == (False, False, False)
        scene.update(.74)
        assert scene.revealed(1) is passed[1] and not scene.revealed(2)
        app.draw()
        retry_point = scene.buttons[1][2].center
        mouse(pg.MOUSEBUTTONDOWN, retry_point)
        mouse(pg.MOUSEBUTTONUP, retry_point)
        assert app.scene is scene and scene.ready and not scene.next_enabled
        assert tuple(scene.revealed(i) for i in range(3)) == passed
        for size in ((960, 640), (1280, 570), (580, 850)):
            app.window = pg.display.set_mode(size, pg.RESIZABLE)
            for index, (_, _, button) in enumerate(scene.buttons):
                mouse(pg.MOUSEMOTION, button.center)
                assert scene.hovered == (index if index < 2 else None)
            next_point = scene.buttons[2][2].center
            mouse(pg.MOUSEBUTTONDOWN, next_point)
            mouse(pg.MOUSEBUTTONUP, next_point)
            assert app.scene is scene and not scene.feedback_until
        app.handle(pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_A, instance_id=0))
        assert app.scene is scene
        key(pg.K_RIGHT)
        assert scene.index == 0
        key(pg.K_LEFT)
        assert scene.index == 1
        key(pg.K_RETURN)
        retry = app.scene
        assert isinstance(retry, Hall) and not retry.pages and retry.result is None
        assert retry.elapsed == 0 and retry.sprint.state is SprintState.READY
        pg.time.wait(185)
    assert read_progress(save) == LevelProgress(best_score=2, highest_document_count=4)
    assert not app.completed
    app.scene = previous


def verify_successful_exits(app, save, key, mouse):
    required = list(data.PAGES)
    for count, elapsed, passed in (
        (1, 5_190, (True, True, False)),
        (0, 15_000, (True, True, False)),
        (2, 40_000, (True, False, False)),
        (3, 20_000, (True, True, False)),
        (4, 35_000, (True, False, True)),
    ):
        app.show("gameplay")
        hall = app.scene
        key(pg.K_e)
        assert hall.result is None  # The exit still has an interaction radius.
        hall.advance_clock(elapsed)
        hall.pages.update(required[:count])
        hall.player.position.update(data.EXIT)
        if count == 1:
            hall.guard.state = "chase"
        key(pg.K_e)
        assert app.scene is hall and hall.outcome == "victory", (count, "one E must start the escape")
        assert hall.player.clip == "victory" and hall.player.age == 0
        app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_e, repeat=True))
        half_clip = app.art.duration("victory") / 2
        hall.guard.position.update(hall.player.position)
        frozen_at = hall.player.position.copy()
        hall.update(half_clip, Keys((pg.K_d,)))
        assert app.scene is hall and hall.player.age == half_clip
        assert hall.elapsed == elapsed / 1000 and hall.pages == set(required[:count])
        assert hall.player.position == hall.guard.position == frozen_at
        hall.update(half_clip, Keys())
        scene = app.scene
        assert scene.name == "success" and scene.passed == passed
        assert scene.result.formatted_documents == f"{count}/4" and scene.next_enabled
        assert scene.result.qualification_score == sum(passed) and scene.art.caught_character is None
        assert not scene.revealed(2)
        key(pg.K_ESCAPE)
        assert app.scene is scene and scene.ready
        assert scene.revealed(2) == (count == 4)
        app.handle(pg.event.Event(pg.KEYUP, key=pg.K_ESCAPE))
        if count == 3:
            key(pg.K_LEFT)
            key(pg.K_RETURN)
            retry = app.scene
            assert isinstance(retry, Hall) and retry.player.position == pg.Vector2(data.SPAWN)
            assert not retry.pages and retry.result is None and retry.elapsed == 0
        else:
            if count == 1:
                assert scene.result.precise_time == "00:05.19" and scene.result.qualification_score == 2
                key(pg.K_RETURN)
                assert scene.feedback_until > scene.elapsed and app.scene is scene
                next_point = scene.buttons[2][2].center
                scene.feedback_until = 0
                mouse(pg.MOUSEBUTTONDOWN, next_point)
                mouse(pg.MOUSEBUTTONUP, next_point)
                assert scene.feedback_until > scene.elapsed
            key(pg.K_ESCAPE)
            assert app.scene.name == "select"
        assert app.completed and read_progress(save).completed
        pg.time.wait(185)
        if count == 1:
            mouse(pg.MOUSEBUTTONDOWN, app.scene.buttons[1][2].center)
            assert app.scene.feedback == "Coming Soon."
    assert read_progress(save) == LevelProgress(True, False, 2, 5.19, 4)


def verify_qualifications():
    required = tuple(data.PAGES)
    for captured in (True, False):
        for elapsed in (15, 30):
            for count in range(len(required) + 1):
                result = LevelResult("senate_hall", elapsed, required[:count], required, captured)
                passed = (not captured, elapsed < 30, count == 4)
                assert result.qualifications == passed and result.qualification_score == sum(passed)
                assert result.escaped == (not captured)
                expected = ResultType.FAILED if captured else ResultType.PERFECT if all(passed) else ResultType.SUCCESS
                assert result.result_type is expected
    invalid = LevelResult("senate_hall", float("nan"), None, (), None)
    assert invalid.result_type is None and invalid.qualification_score == 0
    assert invalid.precise_time == invalid.formatted_documents == "—"


def verify_results(app, save, result, key, mouse):
    scene = app.scene
    assert scene.name == "perfect" and scene.result is result and scene.perfect
    assert scene.index == 2 and not scene.ready
    assert tuple(scene.revealed(i) for i in range(3)) == (False, False, False)
    menu_point = scene.buttons[0][2].center
    mouse(pg.MOUSEBUTTONDOWN, menu_point)
    mouse(pg.MOUSEBUTTONUP, menu_point)
    assert app.scene is scene and not scene.ready
    for time, revealed in ((.60, (True, False, False)),
                           (1.0, (True, True, False)),
                           (1.45, (True, True, True))):
        scene.update(time - scene.elapsed)
        app.draw()
        assert tuple(scene.revealed(i) for i in range(3)) == revealed
    assert scene.elapsed < CELEBRATION_START
    scene.update(.32)
    app.draw()
    assert CELEBRATION_START < scene.elapsed < scene.finish
    key(pg.K_RETURN)
    assert scene.ready and app.scene is scene and not scene.feedback_until
    key(pg.K_RETURN)  # A held confirm key can skip once.
    assert not scene.feedback_until
    app.handle(pg.event.Event(pg.KEYUP, key=pg.K_RETURN))
    key(pg.K_SPACE)
    assert app.scene is scene and scene.feedback_until > scene.elapsed

    for size in ((960, 640), (1280, 570), (580, 850)):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        for index, (_, _, button) in enumerate(scene.buttons):
            mouse(pg.MOUSEMOTION, button.center)
            assert scene.hovered == index
        point = scene.buttons[2][2].center
        mouse(pg.MOUSEBUTTONDOWN, point)
        mouse(pg.MOUSEBUTTONUP, point)
        assert app.scene is scene and scene.feedback_until > scene.elapsed
    key(pg.K_LEFT)
    assert scene.index == 1
    key(pg.K_SPACE)
    retry = app.scene
    assert isinstance(retry, Hall) and retry.result is None and retry.elapsed == 0
    assert retry.player.position == pg.Vector2(data.SPAWN)
    assert retry.guard.position == pg.Vector2(data.GUARD_SPAWN) and retry.guard.state == "idle"
    assert not retry.pages and retry.sprint.state == SprintState.READY and retry.sprint.fill == 1
    assert not retry.message and retry.camera == retry.camera_target() and read_progress(save).perfect
    pg.time.wait(185)

    # A slow escape still succeeds and preserves every best record from the prior PERFECT run.
    first_write = save.stat().st_mtime_ns
    retry.advance_clock(30_000)
    retry.pages.update(data.PAGES)
    retry.player.position.update(data.EXIT)
    key(pg.K_e)
    assert app.scene is retry and retry.player.clip == "victory"
    retry.update(app.art.duration("victory"), Keys())
    slow = app.scene
    assert slow.name == "success" and not slow.perfect and slow.next_enabled
    assert slow.result.precise_time == "00:30.00" and slow.passed == (True, False, True)
    mouse(pg.MOUSEBUTTONDOWN, (480, 46))
    mouse(pg.MOUSEBUTTONUP, (480, 46))
    assert slow.ready and app.scene is slow and not slow.revealed(1)
    key(pg.K_ESCAPE)
    assert app.scene.name == "select"
    key(pg.K_RETURN)
    assert app.scene.name == "select"  # Swallow a queued confirm after leaving results.
    assert save.stat().st_mtime_ns == first_write and read_progress(save).perfect
    pg.time.wait(185)

    required = frozenset(data.PAGES)
    almost = LevelResult("senate_hall", 29.999, required | {"unrelated"}, required, False)
    assert almost.perfect_result and almost.documents_collected == 4 and almost.formatted_time == "00:29"
    caught = LevelResult("senate_hall", 18, required - {"page_01"}, required, True)
    assert caught.documents_collected == 3 and not caught.perfect_result
    assert not caught.guard_task_completed and not caught.document_task_completed
    app.show_result(almost)
    app.scene.update(app.scene.finish)
    menu_point = app.scene.buttons[0][2].center
    mouse(pg.MOUSEBUTTONDOWN, menu_point)
    mouse(pg.MOUSEBUTTONUP, menu_point)
    assert app.scene.name == "select"
    pg.time.wait(185)

    normal_path = app.save_path
    app.save_path = save / "progress.json"  # The existing save is a file, so this write must fail.
    app.progress = app.saved_progress = LevelProgress()
    app.show("gameplay")
    unsaved = app.scene
    unsaved.pages.update(data.PAGES)
    unsaved.player.position.update(data.EXIT)
    with warnings.catch_warnings(record=True) as logged:
        warnings.simplefilter("always")
        unsaved.interact()
    assert any("Could not save progress" in str(item.message) for item in logged)
    unsaved.update(2, Keys())
    disabled = app.scene
    assert disabled.name == "perfect" and disabled.next_enabled
    assert app.progress.perfect and not app.saved_progress.completed
    disabled.update(disabled.finish)
    point = disabled.buttons[2][2].center
    mouse(pg.MOUSEBUTTONDOWN, point)
    mouse(pg.MOUSEBUTTONUP, point)
    assert app.scene is disabled and disabled.feedback_until > disabled.elapsed
    app.save_path = normal_path
    app.progress = app.saved_progress = read_progress(normal_path)
    app.show("select")


def verify(save):
    verify_qualifications()
    legacy = save.with_name("legacy.json")
    legacy.write_text('{"senate_hall_completed": true, "parking_lot": "coming_soon"}', encoding="utf-8")
    assert read_progress(legacy) == LevelProgress(completed=True, perfect=True, best_score=3, highest_document_count=4)
    app = App(save)
    verify_vision(app)
    verify_document_art(app)

    def key(value):
        app.handle(pg.event.Event(pg.KEYDOWN, key=value))
        app.draw()

    def mouse(kind, point):
        x, y = point
        viewport = app.viewport()
        position = (round(viewport.x + x * viewport.width / 960),
                    round(viewport.y + y * viewport.height / 640))
        app.handle(pg.event.Event(kind, button=1, pos=position))
        app.draw()

    def click(index):
        mouse(pg.MOUSEBUTTONDOWN, app.scene.buttons[index][2].center)

    verify_hud(app, mouse)
    verify_sprint(app, key)
    verify_failed(app, save, key, mouse)
    assert app.scene.name == "landing" and not app.completed
    assert all(app.art.load(name) for name in (MAP, PARKING))
    assert all(len(poses) > 0 for clip in app.art.clips.values() for poses in clip.values())
    for size in ((960, 640), (1280, 570), (580, 850)):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        click(0)
        assert app.scene.name == "select"
        for index in range(1, 5):
            click(index)
            assert app.scene.feedback == "Complete the previous level first."
        click(5)
        assert app.scene.name == "landing"
    key(pg.K_SPACE)
    key(pg.K_RETURN)
    assert app.scene.name == "story"
    key(pg.K_ESCAPE)
    assert app.scene.name == "select"
    click(0)
    click(0)
    assert isinstance(app.scene, Hall)
    hall = app.scene
    world_x = 480
    app.draw()
    map_x, map_y = hall.project((0, 0))
    expected = pg.Surface((1, 1))
    expected.fill("#533629")
    expected.blit(hall.map, (0, 0), (world_x - map_x, 10 - map_y, 1, 1))
    assert app.canvas.get_at((world_x, 10)) == expected.get_at((0, 0)), (
        "The map should show through the space formerly occupied by the HUD header"
    )
    hall.guard.update(.02, hall.guard.position + pg.Vector2(0, -65), hall.solids)
    assert hall.guard.state == "idle", "A player behind the captor must stay undetected"
    key(pg.K_ESCAPE)
    frozen = app.scene.hall.player.position.copy(), app.scene.hall.guard.position.copy()
    app.scene.update(1)
    assert frozen == (app.scene.hall.player.position, app.scene.hall.guard.position)
    key(pg.K_ESCAPE)
    hall = app.scene

    spawn = hall.player.position.copy()
    for x, y in ((1,0), (-1,0), (0,1), (0,-1), (1,1), (-1,1), (-1,-1), (1,-1)):
        hall.player.position = spawn.copy()
        controls = Keys()
        if x:
            controls.add(pg.K_d if x > 0 else pg.K_a)
        if y:
            controls.add(pg.K_s if y > 0 else pg.K_w)
        hall.update(.06, controls)
        delta = hall.player.position - spawn
        assert abs(delta.length() - .06 * data.WALK_SPEED) < .001
        assert delta.x * x >= 0 and delta.y * y >= 0
        assert hall.player.clip == "walk"
    hall.update(.03, Keys())
    assert hall.player.clip == "idle"
    before = hall.player.position.copy()
    hall.update(.04, Keys((pg.K_UP, pg.K_LSHIFT)))
    assert hall.player.clip == "alternate_run"
    assert abs(before.distance_to(hall.player.position) - .04 * data.RUN_SPEED) < .001
    hall.update(.04, Keys((pg.K_UP,)))
    assert abs(hall.sprint.cooldown_remaining - .04) < .001
    wall_test = pg.Vector2(550, 718)
    advance(wall_test, pg.Vector2(0, 300), hall.solids)
    assert 740 < wall_test.y < 752
    chair_test = pg.Vector2(491, 399)
    advance(chair_test, pg.Vector2(-100, 0), hall.solids)
    assert 465 < chair_test.x < 480
    for _ in range(180):
        hall.update(1/60, Keys())
    assert hall.guard.position.distance_to(data.GUARD_SPAWN) > 30
    guard = hall.guard
    spotted = guard.position + DIRECTIONS[guard.vision_heading] * 65
    hall.player.position = spotted.copy()
    hall.update(.02, Keys())
    assert guard.vision_state == "suspicious"
    hall.update(.25, Keys())
    assert 0 < guard.suspicion < data.SUSPICION_SECONDS
    key(pg.K_ESCAPE)
    timer = guard.suspicion
    hall.update(1, Keys())
    assert guard.suspicion == timer
    key(pg.K_ESCAPE)
    hall.player.position = guard.position - DIRECTIONS[guard.vision_heading] * 65
    hall.update(0, Keys())
    assert guard.vision_state == "patrol" and guard.suspicion == 0
    hall.player.position = spotted
    hall.update(0, Keys())
    hall.update(data.SUSPICION_SECONDS, Keys())
    assert guard.vision_state == "chase" and guard.clip == "guard_run"
    for _ in range(150):
        hall.update(1/60, Keys())
        if hall.outcome:
            break
    assert hall.outcome == "caught" and hall.guard.state == "caught"
    assert hall.result is not None and hall.result.player_was_caught, "Capture must freeze the attempt statistics"
    assert hall.player.age == 0
    hall.update(.1, Keys())
    assert hall.player.age == .1
    hall.update(1.5, Keys())
    assert app.scene.name == "failed" and app.scene.result is hall.result
    key(pg.K_SPACE)
    app.handle(pg.event.Event(pg.KEYUP, key=pg.K_SPACE))
    key(pg.K_RETURN)
    pg.time.wait(185)
    hall = app.scene
    assert not hall.pages and not hall.outcome and hall.player.position == spawn
    assert hall.hud.folder.displayed == hall.hud.folder.target == 0
    assert hall.sprint.state is SprintState.READY and hall.sprint.fill == 1
    assert not any(hall.hud.controls.presses.values())
    assert hall.guard.vision_state == "patrol" and hall.guard.suspicion == hall.guard.lost == 0

    # Traverse actual collision geometry using movement keys and run speed.
    # The guard remains active throughout the route.
    route = (
        (477, 610), (484, 445), (475, 300), (454, 180), (398, 179),
        (320, 184), (398, 179), (541, 179), (650, 180), (650, 333),
        (644, 419), (643, 575), (480, 573), (480, 275), (565, 155),
    )
    for index, (x, y) in enumerate(route):
        for _ in range(500):
            delta = pg.Vector2(x, y) - hall.player.position
            if delta.length() < 5:
                break
            controls = Keys()
            # Walk the first two legs to save the first burst for the guard.
            if index >= 2:
                controls.add(pg.K_LSHIFT)
            if abs(delta.x) > 3:
                controls.add(pg.K_d if delta.x > 0 else pg.K_a)
            if abs(delta.y) > 3:
                controls.add(pg.K_s if delta.y > 0 else pg.K_w)
            hall.update(1/90, controls)
            assert not hall.outcome, (x, y, hall.player.position, hall.guard.position)
        else:
            raise AssertionError((x, y, hall.player.position))
    assert hall.pages == set(data.PAGES)
    key(pg.K_ESCAPE)
    key(pg.K_ESCAPE)
    assert app.scene is hall and len(hall.pages) == 4
    key(pg.K_e)
    assert hall.outcome == "victory" and hall.player.clip == "victory"
    result = hall.result
    assert result is not None and result.documents_collected == 4, "The exit must freeze the run results"
    assert result.elapsed_seconds == hall.elapsed and result.guard_task_completed
    sprint_fill = hall.sprint.fill
    hall.update(1.5, Keys())
    assert hall.sprint.fill == sprint_fill
    assert hall.hud.folder.displayed == 1
    assert app.scene.name == "perfect"
    hall.pages.clear()
    hall.advance_clock(45_000)
    assert result.documents_collected == 4 and result.elapsed_seconds == hall.elapsed
    verify_results(app, save, result, key, mouse)
    assert app.completed and app.scene.name == "select"
    click(1)
    assert app.scene.feedback == "Coming Soon."
    assert read_progress(save).perfect
    restarted = App(save)
    assert restarted.completed
    pursuit = Hall(restarted)
    pursuit.guard.position.update(321, 183)
    pursuit.guard.state = "chase"
    pursuit.guard.last_seen = pursuit.guard.position.copy()
    pursuit.update(data.LOST_SIGHT_SECONDS - .01, Keys())
    assert pursuit.guard.vision_state == "chase"
    pursuit.update(.02, Keys())
    assert pursuit.guard.state == "return" and pursuit.guard.vision_state == "patrol"
    for _ in range(360):
        pursuit.update(1/60, Keys())
    assert pursuit.guard.state in ("idle", "patrol") and pursuit.guard.position.x > 449
    for payload in ("oops", "[]", '{"senate_hall_completed":"false"}'):
        save.write_text(payload, encoding="utf-8")
        assert read_progress(save) == LevelProgress()

    click(0)
    key(pg.K_s)
    hall = app.scene
    assert isinstance(hall, Hall)
    hall.player.position.update(565, 156)
    key(pg.K_ESCAPE)
    click(1)
    assert isinstance(app.scene, Hall) and app.scene is not hall
    assert app.scene.player.position == spawn and not app.scene.pages
    assert app.scene.hud.folder.displayed == 0
    rating_save = save.with_name("ratings.json")
    app = App(rating_save)
    verify_successful_exits(app, rating_save, key, mouse)
    print("PASS: perfect, success and failed results, qualifications, best records, navigation, HUD, sprint, and vision")


if __name__ == "__main__":
    with TemporaryDirectory() as temporary:
        try:
            verify(Path(temporary) / "progress.json")
        finally:
            pg.quit()
