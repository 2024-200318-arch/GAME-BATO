"""Exercise the prototype through its normal event and simulation interfaces."""
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import warnings

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame as pg

from assets import MAP, PARKING, PLAYABLE_MAP, REVISED_MAP
from gameplay import (
    DOG_CLOCKWISE_8,
    PATROL_RED,
    PATROL_WHITE,
    Guard,
    Hall,
    SwingingDoor,
    heading_to_direction_8,
    vector_to_direction_8,
)
from level_result import LevelResult, ResultType
import level_data as data
from main import App
from navigation import advance, body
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
        near = target.get_at((250, 210))
        far = target.get_at((310, 255))
        edge = target.get_at((352, 276))
        assert near[:3] == color[:3] and far[:3] == color[:3]
        assert near.a > far.a > edge.a > 0, (state, near.a, far.a, edge.a)
        assert target.get_at((280, 210)).a == 0  # Inside the obstacle
        assert target.get_at((310, 210)).a == 0  # Its shadow


def verify_document_art(app):
    hall = Hall(app)
    assert hall.page is not None and hall.page.get_at((0, 0)).a == 0
    sprite_color = hall.page.get_at(hall.page.get_rect().center)
    assert sprite_color.a >= 250
    for x, y in ((0, 0), (319, 0), (319, 213)):
        hall.camera.update(x, y)
        hall.advance_clock(430)
        hall.draw(app.canvas)
        for position in data.PAGES.values():
            bob = math.sin(hall.elapsed * 3 + position[0] * .03) * 4
            point = hall.project((position[0], position[1] + bob))
            if not app.canvas.get_rect().collidepoint(point):
                continue
            actual = app.canvas.get_at(point)
            assert all(abs(a - b) <= 4 for a, b in zip(sprite_color[:3], actual[:3]))

    # Touch the lower edge of the fixed pickup box while the art floats upward.
    x, y = data.PAGES["page_01"]
    hall.advance_clock(400)
    hall.player.position.update(x, y + 23)
    hall.update(0, Keys())
    assert hall.pages == {"page_01"}


def verify_patrol_route(app):
    hall = Hall(app)
    guard = hall.guard
    left, top = data.world_point((659, 157))
    right, bottom = data.world_point((877, 851))

    def on_loop(point):
        x, y = point
        return ((x in (left, right) and top <= y <= bottom)
                or (y in (top, bottom) and left <= x <= right))

    assert on_loop(guard.position), ("Patrol spawn is off the painted route", guard.position)
    assert set(data.PATROL_DOTS) == {point for segment in data.PATROL_SEGMENTS for point in segment}
    assert all(hall.navigation.clear_segment(a, b) for segment in data.PATROL_SEGMENTS
               for a, b in zip(segment, segment[1:]))
    assert all(hall.map.get_at(point).b < 190
               for point in map(data.world_point, data.PAINTED_PATROL_DOTS))

    def check_markers():
        active = guard.active_patrol_segment
        reds = set() if active is None else set(data.PATROL_SEGMENTS[active])
        for camera in ((0, 0), (131.5, 203.5)):
            hall.camera.update(camera)
            markers = pg.Surface((960, 640), pg.SRCALPHA)
            hall.draw_patrol_dots(markers)
            offset_x, offset_y = hall.project((0, 0))
            visible = [point for point in data.PATROL_DOTS
                       if markers.get_rect().inflate(-8, -8).collidepoint(hall.project(point))]
            expected = pg.Surface(markers.get_size(), pg.SRCALPHA)
            for x, y in data.PATROL_DOTS:
                pg.draw.circle(expected, "white", (x + offset_x, y + offset_y), 4)
            actual_mask, expected_mask = map(pg.mask.from_surface, (markers, expected))
            assert actual_mask.overlap_area(expected_mask, (0, 0)) == actual_mask.count() == expected_mask.count()
            for point in visible:
                color = PATROL_RED if point in reds else PATROL_WHITE
                assert markers.get_at(hall.project(point)) == pg.Color(color)
        return active

    assert check_markers() == 0
    # Keep the player out of sight and use alternating time steps to exercise
    # short frames and frames that reach a turning point with time left.
    player = pg.Vector2(data.world_point((65, 910)))
    corners = {(left, top), (right, top), (right, bottom), (left, bottom)}
    turns = set()
    active = guard.active_patrol_segment
    for frame in range(900):
        guard.update(.05 if frame % 2 else 1 / 60, player, hall.solids)
        assert on_loop(guard.position) and hall.navigation.clear(guard.position), guard.position
        if guard.active_patrol_segment != active:
            assert guard.state == "idle" and tuple(guard.position) == data.PATROL_SEGMENTS[active][-1]
            active = (active + 1) % len(data.PATROL_SEGMENTS)
            assert check_markers() == active
            turns.add(tuple(guard.position))
    assert corners <= turns, turns

    guard = hall.guard = Guard(hall.navigation)
    spotted = guard.position + pg.Vector2(24, 63)
    guard.update(.1, spotted, hall.solids)
    assert guard.state == "suspicious" and check_markers() is None
    guard.update(0, player, hall.solids)
    assert guard.state == "idle" and check_markers() == 0
    guard.update(.1, spotted, hall.solids)
    guard.update(data.SUSPICION_SECONDS, spotted, hall.solids)
    assert guard.state == "chase" and check_markers() is None
    guard.update(.2, spotted, hall.solids)
    assert not on_loop(guard.position)
    for _ in range(math.ceil(data.LOST_SIGHT_SECONDS * 60) + 1):
        guard.update(1 / 60, player, hall.solids)
        if guard.state == "return":
            break
    assert guard.state == "return" and check_markers() is None
    for _ in range(180):
        guard.update(1 / 60, player, hall.solids)
        if guard.state == "patrol":
            break
    assert tuple(guard.position) in data.PATROL_DOTS
    assert check_markers() == guard.index
    guard.update(.05, player, hall.solids)
    assert on_loop(guard.position)
    print("PASS: shared patrol dots, corner stops, active colors, camera alignment, and chase rejoin")


def verify_level_layout(app):
    hall = Hall(app)
    revised = app.art.load(REVISED_MAP)
    assert revised and revised.get_size() == data.ART_SIZE
    playable = app.art.load(PLAYABLE_MAP)
    assert playable.get_size() == data.ART_SIZE
    assert playable.get_at((767, 446)) == revised.get_at((767, 446))
    assert playable.get_at((480, 500)) != revised.get_at((480, 500))
    navigation = hall.navigation
    reachable = navigation.reachable(data.SPAWN)
    assert reachable and all(body(point).collidelist(hall.solids) == -1 for point in reachable)
    assert all(navigation.connection(point) in reachable
               for point in (*data.PAGES.values(), data.EXIT, data.GUARD_SPAWN, *data.PATROL_DOTS))
    doors = {door.room: pg.Rect(data.world_rect(door.bounds)) for door in data.DOORWAYS}

    def traverse(start, end, speed, doorway):
        position = pg.Vector2(start)
        crossed = False
        route = navigation.path(start, end)
        assert route, (start, end)
        for point in route:
            for _ in range(900):
                travel = pg.Vector2(point) - position
                if travel.length_squared() < .0001:
                    break
                for door in hall.doors:
                    door.update(1 / 60, (position,))
                advance(position, travel.clamp_magnitude(speed / 60),
                        hall.solids + hall.door_blockers)
                assert navigation.clear(position), position
                crossed |= doorway.collidepoint(position)
            else:
                raise AssertionError(f"Movement stuck at {position} approaching {point}")
        assert crossed, (start, end, doorway)

    for room, layout, door in zip(data.ROOMS, data.DOORWAYS, hall.doors):
        assert room.name == layout.room
        points = tuple(map(data.world_point, room.floor_points))
        assert all(navigation.connection(point) in reachable for point in points), room.name
        traverse(data.SPAWN, points[-1], data.WALK_SPEED, doors[room.name])
        traverse(points[-1], data.EXIT, data.RUN_SPEED, doors[room.name])

        # Find a horizontal sightline inside the opening, then test both
        # physical blocking and the shared visibility mask.
        for y in range(door.barrier.top + 12, door.barrier.bottom - 2):
            origin = pg.Vector2(door.barrier.centerx - 25, y)
            target = pg.Vector2(door.barrier.centerx + 25, y)
            if navigation.clear_segment(origin, target):
                break
        else:
            raise AssertionError(room.name)
        door.update(2, ())
        assert door.blocked and len(door.frames) == 9
        blocked = hall.solids + (door.barrier,)
        advance(origin, pg.Vector2(50, 0), blocked)
        assert origin.x < door.barrier.left and not can_see(origin, 0, target, blocked)
        cone = pg.Surface((400, 400), pg.SRCALPHA)
        app.vision.draw(cone, (200, 200), origin, 0, "patrol", blocked)
        assert cone.get_at((200 + round(target.x - origin.x), 200)).a == 0
        door.update(data.DOOR_OPEN_TIME / 2, (origin,))
        assert door.blocked and 0 < door.progress < 1
        door.update(data.DOOR_OPEN_TIME, (target,))
        assert not door.blocked and can_see(origin, 0, target, hall.solids)
        advance(origin, pg.Vector2(target.x - origin.x, 0), hall.solids)
        assert origin.distance_to(target) < .001
        door.update(5, (door.barrier.center,))
        assert not door.blocked
        door.update(data.DOOR_CLOSE_DELAY + data.DOOR_CLOSE_TIME / 2, ())
        assert door.blocked and 0 < door.progress < 1
        door.update(data.DOOR_OPEN_TIME, (origin,))
        assert not door.blocked
        door.update(2, ())
        assert door.progress == 0

    guard = hall.guard
    guard.position.update(data.world_point((565, 471)))
    target = pg.Vector2(data.PAGES["page_02"])
    hall.player.position.update(data.SPAWN)
    guard.state, guard.last_seen = "chase", target.copy()
    archive = hall.doors[1]
    for _ in range(170):
        hall.update(1 / 60, Keys())
        assert navigation.clear(guard.position)
        if guard.position.distance_to(target) < 2:
            break
    assert guard.position.distance_to(target) < 2 and archive.progress > 0

    hall.paused = True
    progress = archive.progress
    hall.update(2, Keys())
    assert archive.progress == progress
    hall.paused = False
    assert all(door.blocked for door in Hall(app).doors)

    # Each of these approaches is blocked by a solid wall or piece of furniture.
    for start, vector, limit in (((766, 804), (0, 1300), 90),
                                  ((316, 880), (-data.RUN_SPEED, 0), 42),
                                  ((580, 653), (-120, 120), 145)):
        position = pg.Vector2(data.world_point(start))
        initial = position.copy()
        advance(position, pg.Vector2(vector), hall.solids)
        assert navigation.clear(position) and position.distance_to(initial) < limit
    assert not hall.debug_collision
    hall.player.position.update(data.SPAWN)
    logical = (480, 320)
    for size, camera in (((960, 640), (0, 30)), ((1280, 540), (120, 180))):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        hall.camera.update(camera)
        viewport = app.viewport()
        assert app.logical(viewport.center) == logical
        hall.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_F3), None)
        hall.draw(app.canvas)
        point = hall.project(body(hall.player.position).topleft)
        assert app.canvas.get_at(point) == pg.Color("#3fbfff")
        assert hall.debug_grid.get_at((640, 672)).g == 255
        assert hall.debug_grid.get_at((24, 704)).r == 247
        hall.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_F3, repeat=True), None)
        assert hall.debug_collision
        hall.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_F3), None)
        assert not hall.debug_collision
        assert navigation.connection(hall.player.position) in reachable
    app.window = pg.display.set_mode((960, 640), pg.RESIZABLE)

    hall.camera.update(0, 213)
    hall.pages.update(data.PAGES)
    hall.outcome = "victory"
    desk_depth = data.world_point((0, 910))[1]
    desk = [layer for layer in hall.foreground if layer[0] == desk_depth]
    assert len(desk) == 1
    for actor, other in ((hall.player, hall.guard), (hall.guard, hall.player)):
        other.position.update(data.SPAWN)
        for y, behind in ((846, True), (937, False)):
            actor.position.update(data.world_point((230, y)))
            assert navigation.clear(actor.position)
            left, top, width, height = data.world_rect((124, 823, 271, 910))
            region = pg.Rect(hall.project((left, top)), (width, height))
            hall.foreground = []
            hall.draw(app.canvas)
            before = pg.image.tobytes(app.canvas.subsurface(region), "RGB")
            hall.foreground = desk
            hall.draw(app.canvas)
            after = pg.image.tobytes(app.canvas.subsurface(region), "RGB")
            assert (before != after) == behind, (actor, y)
    print(f"PASS: {len(doors)} Senate Hall entrances, {len(reachable):,} connected footprint nodes, collision, pursuit, depth, and F3")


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
    hall.doors.clear()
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
        assert hall.caught_art is not None and len(hall.caught_smoke) == 3
        hall.pages.update(documents)
        hall.advance_clock(elapsed)
        hall.guard.position.update(hall.player.position)
        hall.update(0, Keys())
        capture = hall.result
        assert hall.caught_active and hall.captor is hall.guard and 10 <= len(hall.smoke_puffs) <= 14
        assert capture.elapsed_seconds == elapsed / 1000
        assert capture.documents_collected == len(documents) and capture.player_was_caught
        hall.pages.clear()
        hall.advance_clock(999)
        hall.update(.1, Keys((pg.K_d,)))
        assert app.scene is hall and hall.player.position == pg.Vector2(data.SPAWN)
        assert hall.result is capture and hall.elapsed == elapsed / 1000 and abs(hall.caught_age - .1) < 1e-6
        app.draw()
        hall.update(2, Keys())
        assert not hall.smoke_puffs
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
        assert not retry.caught_active and retry.caught_age == 0.0 and not retry.smoke_puffs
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
        app.show("gameplay", "senate_hall")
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
                assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
                pg.time.wait(185)
                app.show("select")
            else:
                key(pg.K_ESCAPE)
            assert app.scene.name == "select"
        assert app.completed and read_progress(save).completed
        pg.time.wait(185)
        if count == 1:
            mouse(pg.MOUSEBUTTONDOWN, app.scene.buttons[1][2].center)
            while getattr(app.scene, "name", None) == "select" and app.scene.crawling_to is not None:
                app.scene.update(0.05)
            assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
            app.show("select")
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

    for size in ((960, 640), (1280, 570), (580, 850)):
        app.window = pg.display.set_mode(size, pg.RESIZABLE)
        for index, (_, _, button) in enumerate(scene.buttons):
            mouse(pg.MOUSEMOTION, button.center)
            assert scene.hovered == index
    key(pg.K_LEFT)
    assert scene.index == 1
    key(pg.K_SPACE)
    retry = app.scene
    assert isinstance(retry, Hall) and retry.level_id == "senate_hall" and retry.result is None and retry.elapsed == 0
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
    assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
    pg.time.wait(185)
    app.save_path = normal_path
    app.progress = app.saved_progress = read_progress(normal_path)
    app.show("select")


def verify_level_2(app, key, mouse):
    """Verify Level 2 (Parking Lot) map, collisions, 6-room fog, pickups, 2 guards, and flow."""
    app.show("select")
    assert app.completed and app.scene.is_level_unlocked(1)
    mouse(pg.MOUSEBUTTONDOWN, app.scene.buttons[1][2].center)
    assert app.scene.crawling_to == 1
    while getattr(app.scene, "name", None) == "select" and app.scene.crawling_to is not None:
        app.scene.update(0.05)
    hall = app.scene
    assert isinstance(hall, Hall) and hall.level_id == "parking_lot"
    assert hall.map is not None and hall.map.get_size() == data.PARKING_SIZE
    assert hall.player.position == pg.Vector2(data.PARKING_SPAWN)
    assert len(hall.guards) == 2 and len(hall.rooms) == 6
    assert len(hall.config.pages) == 4

    # 1. 6-Room Fog-of-War: spawn room (senate_entrance) starts revealed, other 5 rooms start opaque.
    room_index = {room.name: i for i, room in enumerate(hall.rooms)}
    spawn_idx = room_index["senate_entrance"]
    assert hall.room_alphas[spawn_idx] == 0.0
    for name, idx in room_index.items():
        if name != "senate_entrance":
            assert hall.room_alphas[idx] == 255.0

    # Walk out of spawn room through its doorway into the right driving lane -> spawn room fades to 255.
    hall.guards[0].position.update(278, 214)
    hall.guards[1].position.update(278, 636)
    hall.player.position.update(1140, 613)
    hall.update(0.02, Keys((pg.K_a,)))
    assert hall.player.position.x < 1140, "Spawn room doorway must be cleanly walkable"
    hall.player.position.update(1070, 613)
    hall.update(data.ROOM_FADE_SECONDS / 2, Keys())
    assert 0.0 < hall.room_alphas[spawn_idx] < 255.0
    hall.update(data.ROOM_FADE_SECONDS, Keys())
    assert hall.room_alphas[spawn_idx] == 255.0

    # Enter Breakroom doorway -> smoothly fades from 255 to 0, frozen when paused.
    break_idx = room_index["breakroom"]
    hall.player.position.update(1130, 426)
    hall.update(data.ROOM_FADE_SECONDS / 2, Keys())
    mid_alpha = hall.room_alphas[break_idx]
    assert 0.0 < mid_alpha < 255.0
    key(pg.K_ESCAPE)
    hall.update(1.0, Keys())
    assert hall.room_alphas[break_idx] == mid_alpha
    key(pg.K_ESCAPE)
    hall.update(data.ROOM_FADE_SECONDS, Keys())
    assert hall.room_alphas[break_idx] == 0.0
    app.draw()

    # 2. Sealed top-row decorative rooms, pillars, and parked cars block movement; aisles stay navigable.
    top_test = pg.Vector2(278, 200)
    advance(top_test, pg.Vector2(0, -120), hall.solids)
    assert top_test.y >= 190, "Decorative top-row rooms must be sealed as solid walls"

    pillar_test = pg.Vector2(320, 280)
    advance(pillar_test, pg.Vector2(80, 0), hall.solids)
    assert pillar_test.x < 345, "Concrete pillars must block feet-level movement"

    car_test = pg.Vector2(470, 224)
    advance(car_test, pg.Vector2(0, 80), hall.solids)
    assert car_test.y < 248, "Parked cars must block feet-level movement"

    aisle_test = pg.Vector2(278, 344)
    advance(aisle_test, pg.Vector2(792, 0), hall.solids)
    assert abs(aisle_test.x - 1070) < 1.0, "Horizontal aisle between car rows must be smoothly navigable"

    # Walk cleanly through every one of the 6 room doorways.
    for door_start, step in (
        ((220, 294), (-80, 0)),   # Generator
        ((225, 440), (-80, 0)),   # Caged Storage
        ((225, 613), (-80, 0)),   # Janitor
        ((1106, 282), (80, 0)),   # Box Storage
        ((1106, 426), (80, 0)),   # Breakroom
        ((1106, 613), (80, 0)),   # Senate Entrance
    ):
        probe = pg.Vector2(door_start)
        advance(probe, pg.Vector2(step), hall.solids)
        assert abs(probe.x - (door_start[0] + step[0])) < 1.0, (door_start, probe)

    # 3. Vision obstruction by room walls, pillars, and parked cars.
    assert not can_see(pg.Vector2(278, 280), 0, pg.Vector2(450, 280), hall.solids), "Pillar must block vision"
    assert not can_see(pg.Vector2(470, 220), 90, pg.Vector2(470, 340), hall.solids), "Parked car must block vision"
    assert not can_see(pg.Vector2(1070, 665), 0, pg.Vector2(1210, 665), hall.solids), "Room wall must block vision"
    assert can_see(pg.Vector2(278, 214), 90, pg.Vector2(278, 350), hall.solids), "Driving lane must allow sight"

    # 4. Guard Dog (left lane) & Guard (right lane): 8-dir idle/walk/run animations, 4 red dots, patrol, chase, A*, caught smoke, Retry.
    expected_dirs = set(DOG_CLOCKWISE_8)
    for vec, expected_dir in (
        (pg.Vector2(0, -1), "UP"),
        (pg.Vector2(1, -1), "UP_RIGHT"),
        (pg.Vector2(1, 0), "RIGHT"),
        (pg.Vector2(1, 1), "DOWN_RIGHT"),
        (pg.Vector2(0, 1), "DOWN"),
        (pg.Vector2(-1, 1), "DOWN_LEFT"),
        (pg.Vector2(-1, 0), "LEFT"),
        (pg.Vector2(-1, -1), "UP_LEFT"),
    ):
        assert vector_to_direction_8(vec) == expected_dir
    assert heading_to_direction_8(270) == "UP" and heading_to_direction_8(315) == "UP_RIGHT"

    fresh = Hall(app, level_id="parking_lot")
    assert fresh.dog is not None and fresh.dog.is_dog and fresh.dog is fresh.guards[1]
    assert not hasattr(fresh.dog, "bob_offset"), "Synthetic vertical trot bob must be removed"
    assert fresh.dog_anims is not None and set(fresh.dog_anims) == {"idle", "walk", "run"}
    assert fresh.dog_caught_art is not None and len(fresh.dog_smoke) == 3
    for clip_name, expected_frames in (("idle", 1), ("walk", 4), ("run", 4)):
        clip_map = fresh.dog_anims[clip_name]
        assert set(clip_map) == expected_dirs
        for dir_key, frames in clip_map.items():
            assert len(frames) == expected_frames, (clip_name, dir_key, len(frames))
            for surf, (ax, ay) in frames:
                assert bool(surf.get_flags() & pg.SRCALPHA) and surf.get_alpha() in (None, 255)
                assert surf.get_at((0, 0)).a == 0
                assert 0 <= ax <= surf.get_width() and 0 < ay <= surf.get_height()
    # Verify run RIGHT and DOWN_RIGHT are exact horizontal mirrors of LEFT and DOWN_LEFT.
    for src_dir, dst_dir in (("LEFT", "RIGHT"), ("DOWN_LEFT", "DOWN_RIGHT")):
        for (src_surf, (sax, say)), (dst_surf, (dax, day)) in zip(
            fresh.dog_anims["run"][src_dir], fresh.dog_anims["run"][dst_dir]
        ):
            flipped_bytes = pg.image.tobytes(pg.transform.flip(src_surf, True, False), "RGBA")
            assert pg.image.tobytes(dst_surf, "RGBA") == flipped_bytes
            assert dax == src_surf.get_width() - sax and day == say

    assert data.WALK_SPEED < data.DOG_CHASE_SPEED < data.RUN_SPEED
    assert len(fresh.dog.forward_lane_dots()) == 4
    assert len(fresh.guard.forward_lane_dots()) == 4
    assert fresh.dog.anim_state == "idle" and fresh.dog.direction == "UP"

    # Linear vertical patrol along left & right driving lanes looping all 4 walk frames.
    fresh.player.position.update(1226, 668)
    starts = [g.position.copy() for g in fresh.guards]
    seen_walk_frames = set()
    for _ in range(180):
        fresh.update(1 / 60, Keys())
        if fresh.dog.anim_state == "walk":
            seen_walk_frames.add(fresh.dog.frame_index)
    assert seen_walk_frames == {0, 1, 2, 3}, f"Dog patrol walk cycle must loop all 4 frames, saw {seen_walk_frames}"
    assert abs(fresh.dog.position.x - 278) < 1.0 and fresh.dog.position.distance_to(starts[1]) > 40
    assert abs(fresh.guard.position.x - 1070) < 1.0 and fresh.guard.position.distance_to(starts[0]) > 40

    # Right-lane guard return routing from inside a side room back to patrol.
    fresh.guard.position.update(1200, 426)
    fresh.guard.state = "chase"
    fresh.guard.last_seen = fresh.guard.position.copy()
    fresh.update(data.LOST_SIGHT_SECONDS + 0.05, Keys())
    assert fresh.guard.state == "return"
    for _ in range(300):
        fresh.update(1 / 60, Keys())
    assert fresh.guard.position.x < 1120 and fresh.guard.state in ("idle", "patrol")

    # Guard Dog fast alert -> CHASE with A* around parked cars -> SEARCH/sniff -> RETURN to left lane.
    chase_lot = Hall(app, level_id="parking_lot")
    dog = chase_lot.dog
    chase_lot.guard.position.update(1070, 224)
    dog.position.update(278, 420)
    dog.vision_heading = 270
    dog.state = "patrol"
    chase_lot.player.position.update(278, 300)
    chase_lot.update(0.02, Keys())
    assert dog.state == "suspicious" and dog.vision_state == "suspicious" and dog.anim_state == "idle"
    chase_lot.update(data.DOG_ALERT_SECONDS + 0.02, Keys())
    assert dog.state == "chase" and dog.vision_state == "chase" and dog.anim_state == "run"
    # Verify A* path navigates cleanly around parked cars/pillars between left lane and center lane.
    astar = chase_lot.nav_grid.find_path((278, 280), (656, 280))
    assert len(astar) >= 3 and all(body(pt).collidelist(chase_lot.solids) < 0 for pt in astar)
    # Player ducks out of sight into Generator Room -> dog sprints (looping 4 run frames), searches in 8-dir idle, returns in walk.
    chase_lot.player.position.update(120, 292)
    saw_search = saw_return = False
    seen_run_frames = set()
    seen_search_dirs = set()
    for _ in range(540):
        chase_lot.update(1 / 60, Keys())
        if dog.state == "chase" and dog.anim_state == "run":
            seen_run_frames.add(dog.frame_index)
        elif dog.state == "search":
            saw_search = True
            assert dog.anim_state == "idle"
            seen_search_dirs.add(dog.direction)
        elif dog.state == "return":
            saw_return = True
            assert dog.anim_state == "walk"
        elif saw_return and dog.state in ("idle", "patrol") and abs(dog.position.x - 278) < 2:
            break
    assert len(seen_run_frames) >= 3, f"Dog chase run cycle must advance rapidly across frames, saw {seen_run_frames}"
    assert saw_search and len(seen_search_dirs) >= 2, "Guard Dog must sweep 8-dir idle poses while searching"
    assert saw_return, "Guard Dog must navigate back to left-lane patrol after search"
    assert abs(dog.position.x - 278) < 2 and dog.state in ("idle", "patrol")

    # 5. Collect all 4 TOP SECRET pickups across left & right rooms and escape at the top-center barrier gate.
    app.show("gameplay", "parking_lot")
    lot = app.scene
    for idx, (pid, point) in enumerate(data.PARKING_PAGES.items(), start=1):
        lot.player.position.update(point)
        lot.update(0.02, Keys())
        assert pid in lot.pages
        assert lot.hud.folder.target == idx / 4
    lot.player.position.update(data.PARKING_EXIT)
    assert lot.near_exit
    key(pg.K_e)
    assert lot.outcome == "victory"
    lot.update(app.art.duration("victory") + 0.1, Keys())
    res = app.scene
    assert res.name == "perfect" and res.result.level_id == "parking_lot"
    res.update(res.finish)
    # Next on Level 2 displays Coming Soon (Level 3 not yet built), and Retry restarts Level 2.
    next_pt = res.buttons[2][2].center
    mouse(pg.MOUSEBUTTONDOWN, next_pt)
    mouse(pg.MOUSEBUTTONUP, next_pt)
    assert app.scene is res and res.feedback_until > res.elapsed
    retry_pt = res.buttons[1][2].center
    mouse(pg.MOUSEBUTTONDOWN, retry_pt)
    mouse(pg.MOUSEBUTTONUP, retry_pt)
    assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
    pg.time.wait(185)

    # 6. Captor contact with Guard Dog plays caught cloud + 360-deg smoke burst (~1.05 s), then FAILED; Pause/Retry/Reset clean up.
    lot2 = app.scene
    lot2.dog.state = "chase"
    lot2.dog.sync_animation(0.0)
    lot2.dog.sync_animation(0.24)
    assert lot2.dog.anim_state == "run" and lot2.dog.frame_index == 3
    app.pause(lot2)
    assert lot2.paused and lot2.dog.frame_index == 0 and not lot2.dog_smoke_puffs
    app.draw()  # Paused dog renders cleanly in 8-dir idle pose
    app.scene = lot2
    lot2.paused = False

    lot2.dog.state = "chase"
    lot2.dog.position.update(450, 344)
    lot2.player.position.update(454, 346)
    lot2.update(0.02, Keys())
    assert lot2.outcome == "caught" and lot2.captor is lot2.dog
    assert lot2.dog_caught_active and 10 <= len(lot2.dog_smoke_puffs) <= 14
    frozen_player = lot2.player.position.copy()
    lot2.update(0.16, Keys((pg.K_d, pg.K_LSHIFT)))
    assert app.scene is lot2 and lot2.player.position == frozen_player
    app.draw()
    lot2.update(0.55, Keys())
    assert app.scene is lot2
    app.draw()
    lot2.update(data.DOG_CAUGHT_SECONDS, Keys())
    assert not lot2.dog_smoke_puffs
    failed = app.scene
    assert failed.name == "failed" and failed.result.level_id == "parking_lot"
    failed.update(failed.finish)
    retry_failed = failed.buttons[1][2].center
    mouse(pg.MOUSEBUTTONDOWN, retry_failed)
    mouse(pg.MOUSEBUTTONUP, retry_failed)
    restarted_lot = app.scene
    assert isinstance(restarted_lot, Hall) and restarted_lot.level_id == "parking_lot"
    pg.time.wait(185)
    assert not restarted_lot.dog_caught_active and not restarted_lot.dog_smoke_puffs
    assert restarted_lot.dog.position == pg.Vector2(data.PARKING_DOG_SPAWN)
    assert restarted_lot.dog.state == "idle" and restarted_lot.dog.anim_state == "idle"
    assert restarted_lot.dog.direction == "UP" and restarted_lot.dog.vision_heading == 270
    assert restarted_lot.dog.frame_index == 0 and restarted_lot.dog.anim_age == 0.0
    assert restarted_lot.dog.search_timer == 0.0 and not restarted_lot.dog.chase_path

    # Explicit in-place reset_caught_state clears active smoke particles and resets player, patrol guard, and dog.
    restarted_lot.start_caught_effect((450, 344))
    restarted_lot.guard.position.update(900, 344)
    restarted_lot.guard.state = "chase"
    restarted_lot.dog.state = "chase"
    restarted_lot.dog.sync_animation(0.0)
    restarted_lot.dog.sync_animation(0.16)
    restarted_lot.reset_caught_state()
    assert not restarted_lot.caught_active and restarted_lot.caught_age == 0.0 and not restarted_lot.smoke_puffs
    assert restarted_lot.guard.position == pg.Vector2(data.PARKING_GUARD_SPAWN) and restarted_lot.guard.state == "idle"
    assert restarted_lot.dog.state == "idle" and restarted_lot.dog.anim_state == "idle" and restarted_lot.dog.frame_index == 0

    # 7. Standard right-lane patrol guard in Level 2 also triggers the shared comic caught cloud + smoke burst -> FAILED.
    restarted_lot.guard.state = "chase"
    restarted_lot.guard.position.update(1070, 460)
    restarted_lot.player.position.update(1072, 462)
    restarted_lot.update(0.02, Keys())
    assert restarted_lot.outcome == "caught" and restarted_lot.captor is restarted_lot.guard
    assert not restarted_lot.captor.is_dog
    assert restarted_lot.caught_active and 10 <= len(restarted_lot.smoke_puffs) <= 14
    frozen_l2_player = restarted_lot.player.position.copy()
    restarted_lot.update(0.24, Keys((pg.K_w, pg.K_LSHIFT)))
    assert app.scene is restarted_lot and restarted_lot.player.position == frozen_l2_player
    app.draw()
    restarted_lot.update(data.CAUGHT_SECONDS, Keys())
    assert not restarted_lot.smoke_puffs
    guard_failed = app.scene
    assert guard_failed.name == "failed" and guard_failed.result.level_id == "parking_lot"
    guard_failed.update(guard_failed.finish)
    retry_guard_failed = guard_failed.buttons[1][2].center
    mouse(pg.MOUSEBUTTONDOWN, retry_guard_failed)
    mouse(pg.MOUSEBUTTONUP, retry_guard_failed)
    clean_lot = app.scene
    assert isinstance(clean_lot, Hall) and clean_lot.level_id == "parking_lot"
    assert not clean_lot.caught_active and not clean_lot.smoke_puffs
    assert clean_lot.guard.position == pg.Vector2(data.PARKING_GUARD_SPAWN) and clean_lot.guard.state == "idle"
    assert clean_lot.dog.position == pg.Vector2(data.PARKING_DOG_SPAWN) and clean_lot.dog.state == "idle"
    app.show("select")
    pg.time.wait(185)


def verify_ui_transparency(app):
    """Ensure no per-pixel SRCALPHA UI surface uses surface-level set_alpha() (macOS black-box bug)."""
    from menus import Menu
    from results_art import ResultsArt

    def assert_clean_srcalpha(surface, name):
        assert surface is not None, name
        assert bool(surface.get_flags() & pg.SRCALPHA), f"{name} missing SRCALPHA"
        assert surface.get_alpha() in (None, 255), f"{name} has surface alpha {surface.get_alpha()} with SRCALPHA"
        assert surface.get_at((0, 0)).a == 0, f"{name} corner not transparent: {surface.get_at((0, 0))}"

    assert app.canvas.get_masks()[3] == 0, "Main logical canvas must be pure opaque RGB (zero alpha mask)"

    for action, variants in app.hud_art.buttons.items():
        for idx, surf in enumerate(variants):
            assert_clean_srcalpha(surf, f"hud.{action}[{idx}]")
    assert_clean_srcalpha(app.hud_art.folder, "hud.folder")
    assert_clean_srcalpha(app.hud_art.grayscale_folder, "hud.grayscale_folder")
    for key_name, frames in app.hud_art.controls.keys.items():
        for idx, surf in enumerate(frames):
            assert_clean_srcalpha(surf, f"controls.{key_name}[{idx}]")
    for idx, surf in enumerate(app.hud_art.controls.cooldown_keys):
        assert_clean_srcalpha(surf, f"controls.cooldown_Shift[{idx}]")

    senate_lot = Hall(app, level_id="senate_hall")
    assert_clean_srcalpha(senate_lot.caught_art[0], "senate.caught_effect")
    for idx, puff in enumerate(senate_lot.caught_smoke):
        assert_clean_srcalpha(puff, f"senate.smoke_template[{idx}]")

    dog_lot = Hall(app, level_id="parking_lot")
    assert_clean_srcalpha(dog_lot.caught_art[0], "parking.caught_effect")
    for idx, puff in enumerate(dog_lot.dog_smoke):
        assert_clean_srcalpha(puff, f"dog.smoke_template[{idx}]")
    for idx, sdoor in enumerate(dog_lot.swinging_doors):
        _, closed_leaf, _ = sdoor.draw_layer(tuple)
        assert_clean_srcalpha(closed_leaf, f"door.closed_leaf[{idx}]")
        sdoor.update(0.25, ((sdoor.midpoint.x + 20, sdoor.midpoint.y),))
        _, open_leaf, _ = sdoor.draw_layer(tuple)
        assert_clean_srcalpha(open_leaf, f"door.open_leaf[{idx}]")
        indicator, _ = sdoor.build_open_indicator_surface()
        assert_clean_srcalpha(indicator, f"door.open_indicator[{idx}]")
        sdoor.reset()
    for clip_name, dir_map in dog_lot.dog_anims.items():
        for dir_name, frames in dir_map.items():
            for idx, (surf, _) in enumerate(frames):
                assert_clean_srcalpha(surf, f"dog.{clip_name}.{dir_name}[{idx}]")

    for captured in (False, True):
        r_art = ResultsArt(app.art, app.canvas.get_size(), captured=captured)
        for surf_name, surf in (
            ("button_glow", r_art.button_glow),
            ("retry_glow", r_art.retry_glow),
            ("achievement_glow", r_art.achievement_glow),
            ("character_glow", r_art.character_glow),
            ("disabled_next", r_art.disabled_next),
            ("panel", r_art.panel),
        ):
            assert_clean_srcalpha(surf, f"results({captured}).{surf_name}")
        for idx, surf in enumerate((*r_art.buttons, *r_art.hover_buttons, *r_art.pressed_buttons)):
            assert_clean_srcalpha(surf, f"results({captured}).button_variant[{idx}]")

    # Render PERFECT results with Retry hovered and Next featured; ensure glow corners never turn black!
    previous = app.scene
    res = LevelResult("senate_hall", 20.67, frozenset(data.PAGES), frozenset(data.PAGES), False)
    app.show_result(res)
    scene = app.scene
    scene.update(scene.finish + 0.15)
    scene.hovered = 1
    scene.draw(app.canvas)
    for btn_idx in (1, 2):
        rect = scene.buttons[btn_idx][2]
        corner = app.canvas.get_at((rect.centerx - 64, rect.y + 49 - 64))
        assert corner.g > 35 and corner.b > 35, f"Black rectangular glow artifact behind button {btn_idx}: {corner}"

    for menu_name in ("landing", "select", "story"):
        m = Menu(app, menu_name)
        m.update(0.25)
        m.draw(app.canvas)
    app.scene = previous


def verify_swinging_doors(app):
    """Verify the data-driven SwingingDoor schema, masking, light indicator, proximity physics, freeze, and reset."""
    from dataclasses import replace

    # 1. Standardized swinging_doors schema across all levels (empty on Level 1, 6 side-room doors on Level 2).
    for level_id, cfg in data.LEVEL_CONFIGS.items():
        assert isinstance(cfg.swinging_doors, tuple), level_id
        for spec in cfg.swinging_doors:
            assert isinstance(spec, data.SwingingDoorSpec)
            assert 85.0 <= spec.max_swing <= 95.0 and spec.length > 0 and spec.thickness > 0

    senate = Hall(app, level_id="senate_hall")
    assert senate.config.swinging_doors == () and senate.swinging_doors == []
    senate.update(1 / 60, Keys())
    senate.draw(app.canvas)

    lot = Hall(app, level_id="parking_lot")
    assert len(lot.swinging_doors) == 6 and all(isinstance(d, SwingingDoor) for d in lot.swinging_doors)
    left_doors = [d for d in lot.swinging_doors if d.hinge.x < 400]
    right_doors = [d for d in lot.swinging_doors if d.hinge.x > 900]
    assert len(left_doors) == 3 and len(right_doors) == 3
    for d in lot.swinging_doors:
        assert d.swing_offset == 0.0 and d.current_angle == d.spec.closed_angle
        assert not d.is_open and d.build_open_indicator_surface()[0] is None

    # 2. Threshold patch masks baked-in static door art on the map floor cleanly.
    gen_door = next(d for d in lot.swinging_doors if d.name == "generator")
    sample_world = gen_door.threshold_rect.center
    raw_color = lot.map.get_at(sample_world)[:3]
    assert raw_color != gen_door.spec.threshold_color
    probe_surface = pg.Surface(lot.config.size)
    probe_surface.blit(lot.map, (0, 0))
    gen_door.draw_threshold(probe_surface, lambda pt: (round(pt[0]), round(pt[1])))
    assert probe_surface.get_at(sample_world)[:3] == gen_door.spec.threshold_color

    # 3. Proximity physics: player approaching from lane swings door inward (~90 deg away from player),
    #    crossing doorway never snags movement or slams mid-crossing, and leaving closes smoothly to 0.
    lot.guard.position.update(1070, 224)
    lot.dog.position.update(278, 634)
    lot.player.position.update(228, 294)
    for _ in range(24):
        lot.update(1 / 60, Keys())
    assert gen_door.swing_offset > 78.0 and gen_door.is_open, gen_door.swing_offset
    indicator, _ = gen_door.build_open_indicator_surface()
    assert indicator is not None and indicator.get_bounding_rect(min_alpha=8).width > 20
    # Depth order: top-hinged swung-open door sits at y~262, above floor and behind character feet at y=294.
    door_depth, _, _ = gen_door.draw_layer(lot.project)
    assert door_depth < lot.player.position.y
    lot.draw(app.canvas)

    # Walk straight through the open doorway into Generator Room without any collision snag or sign flip.
    start_x = lot.player.position.x
    for _ in range(28):
        lot.update(1 / 60, Keys((pg.K_a,)))
    assert lot.player.position.x < 165.0 < start_x
    assert gen_door.swing_offset > 0.0, "Door must stay swung open in the same direction while crossing"

    # Move player clear of the doorway -> smoothly returns to 0 deg resting state.
    lot.player.position.update(110, 294)
    for _ in range(45):
        lot.update(1 / 60, Keys())
    assert gen_door.swing_offset == 0.0 and not gen_door.is_open
    assert gen_door.build_open_indicator_surface()[0] is None

    # Approaching from inside the room swings outward into the lane (negative offset, away from player).
    lot.player.position.update(166, 294)
    for _ in range(24):
        lot.update(1 / 60, Keys())
    assert gen_door.swing_offset < -78.0, gen_door.swing_offset

    # 4. Pause & Bag freeze: door angle and velocity stay frozen while paused.
    lot.player.position.update(110, 294)
    lot.update(0.08, Keys())
    mid_offset = gen_door.swing_offset
    mid_vel = gen_door.angular_velocity
    assert -78.0 < mid_offset < -5.0
    previous_scene = app.scene
    previous_level = app.current_level
    for overlay in ("pause", "bag"):
        app.pause(lot, overlay)
        assert app.scene.name == overlay and lot.paused
        lot.update(1.0, Keys())
        assert gen_door.swing_offset == mid_offset and gen_door.angular_velocity == mid_vel
        app.scene.activate(0)
        assert app.scene is lot and not lot.paused
    app.scene = previous_scene

    # 5. Nearby patrol guard AND chasing guard dog also open doors away from themselves.
    lot.reset_caught_state()
    assert all(d.swing_offset == 0.0 and d.angular_velocity == 0.0 for d in lot.swinging_doors)
    break_door = next(d for d in lot.swinging_doors if d.name == "breakroom")
    caged_door = next(d for d in lot.swinging_doors if d.name == "caged_storage")
    lot.player.position.update(674, 344)
    lot.guard.position.update(1102, 426)
    lot.dog.state = "chase"
    lot.dog.last_seen = pg.Vector2(150, 440)
    lot.dog.position.update(232, 440)
    for _ in range(18):
        lot.update(1 / 60, Keys())
    assert break_door.swing_offset < -60.0, f"Patrol guard near Breakroom must swing door inward (right), got {break_door.swing_offset}"
    assert caged_door.swing_offset > 60.0, f"Chasing dog near Caged Storage must swing door inward (left), got {caged_door.swing_offset}"

    # Retry from Pause menu reloads all doors in their closed resting state.
    app.show("gameplay", "parking_lot")
    app.scene.player.position.update(228, 294)
    app.scene.update(0.25, Keys())
    assert any(d.is_open for d in app.scene.swinging_doors)
    app.pause(app.scene, "pause")
    app.scene.activate(1)
    assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
    assert all(d.swing_offset == 0.0 and not d.is_open for d in app.scene.swinging_doors)

    # 6. Future-level data-driven generality (no level_id hardcoding).
    synthetic_spec = data.SwingingDoorSpec(
        "archive_test_door",
        hinge=(600.0, 320.0),
        length=58.0,
        thickness=10.0,
        closed_angle=0.0,
        max_swing=88.0,
        threshold_rect=(598, 314, 62, 12),
        interior_normal=(0.0, -1.0),
    )
    data.LEVEL_CONFIGS["_synthetic_future_level"] = replace(
        data.LEVEL_CONFIGS["parking_lot"],
        level_id="_synthetic_future_level",
        swinging_doors=(synthetic_spec,),
    )
    try:
        future_hall = Hall(app, level_id="_synthetic_future_level")
        assert len(future_hall.swinging_doors) == 1
        fdoor = future_hall.swinging_doors[0]
        future_hall.player.position.update(629, 348)
        for _ in range(20):
            future_hall.update(1 / 60, Keys())
        assert fdoor.swing_offset < -70.0 and fdoor.build_open_indicator_surface()[0] is not None
        future_hall.draw(app.canvas)
    finally:
        del data.LEVEL_CONFIGS["_synthetic_future_level"]
    app.current_level = previous_level
    app.scene = previous_scene
    print("PASS: data-driven swinging doors, threshold masks, warm light indicators, proximity physics, freeze, and reset")


def verify(save):
    verify_qualifications()
    legacy = save.with_name("legacy.json")
    legacy.write_text('{"senate_hall_completed": true, "parking_lot": "coming_soon"}', encoding="utf-8")
    assert read_progress(legacy) == LevelProgress(completed=True, perfect=True, best_score=3, highest_document_count=4)
    app = App(save)
    verify_vision(app)
    verify_document_art(app)
    verify_patrol_route(app)
    verify_level_layout(app)
    verify_ui_transparency(app)
    verify_swinging_doors(app)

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
    wall_test = pg.Vector2(data.SPAWN)
    advance(wall_test, pg.Vector2(0, 300), hall.solids)
    assert abs(wall_test.y - data.world_point((0, 903))[1]) < 4
    chair_test = pg.Vector2(data.world_point((650, 405)))
    advance(chair_test, pg.Vector2(-100, 0), hall.solids)
    assert abs(chair_test.x - data.world_point((624, 0))[0] - 10) < 5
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
    assert hall.outcome == "caught" and hall.guard.state == "caught" and hall.caught_active
    assert 10 <= len(hall.smoke_puffs) <= 14
    assert hall.result is not None and hall.result.player_was_caught, "Capture must freeze the attempt statistics"
    assert hall.player.age == 0 and hall.caught_age == 0
    hall.update(.1, Keys())
    assert hall.player.age == .1 and abs(hall.caught_age - .1) < 1e-6
    app.draw()
    hall.update(1.5, Keys())
    assert not hall.smoke_puffs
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
    route = tuple(map(data.world_point, (
        (901, 829), (1082, 829), (1082, 900), (1302, 902),
        (1082, 900), (1082, 829), (767, 829), (767, 500),
        (590, 480), (350, 480), (345, 535), (350, 480), (590, 480),
        (643, 480), (643, 210), (318, 210), (318, 190), (318, 210), (978, 215), (1227, 218),
        (980, 215), (768, 190), (767, 145),
    )))
    for x, y in route:
        for _ in range(500):
            delta = pg.Vector2(x, y) - hall.player.position
            if delta.length() < 5:
                break
            controls = Keys((pg.K_LSHIFT,))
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
    verify_level_2(app, key, mouse)
    assert read_progress(save).perfect
    restarted = App(save)
    assert restarted.completed
    pursuit = Hall(restarted)
    pursuit.guard.position.update(data.PAGES["page_01"])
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
    hall.player.position.update(data.EXIT)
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
