"""Exercise the prototype through its normal event and simulation interfaces."""
from array import array
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import warnings
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg

from assets import MAP, PARKING, PLAYABLE_MAP, REVISED_MAP
from audio import (AudioManager, CHASE_TRACK, CUE_VOLUMES, GAMEPLAY_TRACK, LEVEL_START, MENU_TRACK,
                   MIX_PEAK_CEILING, MUSIC_DUCK, MUSIC_FADE_SECONDS, MUSIC_RESTORE_SECONDS, MusicState)
from gameplay import PATROL_RED, PATROL_WHITE, Guard, Hall
from hearing import transmission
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


def verify_audio_events(app):
    audio = app.audio
    assert audio.clips.keys() == CUE_VOLUMES.keys()
    for cue, gain in CUE_VOLUMES.items():
        assert all(clip.get_length() > 0 and abs(clip.get_volume() - gain) <= 1 / 128
                   for clip in audio.clips[cue])
    assert len(audio.clips["footstep_stealth"]) == 8 and len(audio.clips["footstep_sprint"]) == 13
    for cue, gain in (("footstep_stealth", .85), ("footstep_sprint", 1.0)):
        assert CUE_VOLUMES[cue] == gain
        samples = (array("h", clip.get_raw()) for clip in audio.clips[cue])
        peak = max(abs(sample) for clip in samples for sample in clip) / 32768
        assert 10 ** (-9 / 20) <= peak <= 10 ** (-1 / 20), (cue, peak)
    distant = audio.play("door_open", distance=230)
    assert distant.get_busy() and distant.get_volume() == .5
    assert audio.play("door_open", distance=230) is distant
    assert audio.play("door_close", distance=460) is None
    audio.stop()
    audio.captor_transition("patrol", "suspicious")
    captor = audio.channels["captor"]
    assert captor.get_sound() == audio.clips["captor_suspicious"][0]
    audio.captor_transition("suspicious", "chase")
    assert captor.get_sound() == audio.clips["captor_alert"][0]
    captor.stop()
    audio.captor_transition("chase", "chase")
    assert not captor.get_busy()
    audio.captor_transition("chase", "return")
    assert captor.get_sound() == audio.clips["captor_lost_player"][0]
    audio.stop()
    with TemporaryDirectory() as empty:
        directory = Path(empty)
        missing = AudioManager(directory, directory)
        assert not missing.clips and missing.play("door_open") is None
        with patch.object(pg.mixer.music, "load", wraps=pg.mixer.music.load) as music_load:
            missing.start_level_music()
            missing.update(.3)
            assert missing.music_track is None and not music_load.called
        missing.update_footsteps(.05, 0)
        missing.stop()
        with patch.object(pg.mixer, "get_init", return_value=None), patch.object(
            pg.mixer, "init", side_effect=pg.error("No audio device")
        ):
            disabled = AudioManager(directory, directory)
            disabled.update_footsteps(0, .05)
            disabled.play_sequence("player_caught", "result_failed")
            disabled.update(.05)
            disabled.stop()

    with patch.object(app.audio, "play", wraps=app.audio.play) as play:
        app.show("landing")
        button = app.scene.buttons[0][2].center
        motion = pg.event.Event(pg.MOUSEMOTION, pos=button)
        app.scene.handle(motion, button)
        app.scene.handle(motion, button)
        app.scene.activate(0)
        assert [entry.args for entry in play.call_args_list] == [("ui_hover",), ("ui_click",)]
        locked = app.scene.buttons[2][2].center
        app.scene.handle(pg.event.Event(pg.MOUSEMOTION, pos=locked), locked)
        app.scene.activate(2)
        assert len(play.call_args_list) == 2

    audio.stop()
    with patch.object(audio, "play", wraps=audio.play) as play:
        audio.update_footsteps(.05, 0)
        for _ in range(11):
            audio.update_footsteps(.05, 0)
        assert [entry.args for entry in play.call_args_list] == [("footstep_stealth",)] * 2
        step = audio.channels["step"]
        walking = step.get_sound()
        audio.update_footsteps(0, .05)
        assert step.get_busy() and step.get_sound() != walking
        for _ in range(5):
            audio.update_footsteps(0, .05)
        assert [entry.args for entry in play.call_args_list][-2:] == [("footstep_sprint",)] * 2
        audio.update_footsteps(0, 0)
        assert not step.get_busy()

    class SmallMission(Hall):
        documents = {"one": (640, 550), "two": (640, 470)}

    hall = SmallMission(app)
    hall.guard.position.update(640, 190)
    hall.guard.timer = 60
    hall.player.position.update(640, 550)
    with patch.object(audio, "play", wraps=audio.play) as play:
        hall.update(.03, Keys())
        hall.update(.03, Keys())
        hall.player.position.update(640, 470)
        hall.update(.03, Keys())
        hall.update(.03, Keys())
        assert [entry.args for entry in play.call_args_list] == [
            ("document_pickup",), ("all_documents_collected",),
        ]
        play.reset_mock()
        hall.solids = (pg.Rect(650, 430, 20, 90),)
        hall.update(.05, Keys((pg.K_d, pg.K_LSHIFT)))
        assert not audio.channels["step"].get_busy() and not hall.noises
        hall.solids = ()
        hall.update(.04, Keys((pg.K_w, pg.K_LSHIFT)))
        hall.update(.04, Keys())
        assert ("sprint_exhausted",) not in [entry.args for entry in play.call_args_list]
        hall.update(1, Keys())
        hall.sprint.remaining = .03
        hall.update(.05, Keys((pg.K_w, pg.K_LSHIFT)))
        hall.update(.05, Keys((pg.K_w, pg.K_LSHIFT)))
        assert [entry.args for entry in play.call_args_list].count(("sprint_exhausted",)) == 1

    hall = Hall(app)
    door = hall.doors[0]
    hall.guard.position.update(door.barrier.center)
    hall.guard.timer = 60
    hall.player.position.update(door.barrier.centerx + 200, door.barrier.centery)
    with patch.object(audio, "play", wraps=audio.play) as play:
        for _ in range(30):
            hall.update(.03, Keys())
        hall.guard.position.update(640, 650)
        for _ in range(70):
            hall.update(.03, Keys())
        motions = [event for event in play.call_args_list if event.args[0].startswith("door_")]
        assert [event.args for event in motions] == [("door_open",), ("door_close",)]
        assert all(event.kwargs["distance"] == 200 for event in motions)

    hall = Hall(app)
    with patch.object(audio, "play_sequence", wraps=audio.play_sequence) as sequence:
        hall.finish_attempt(was_caught=True)
        channel = audio.channels["sequence"]
        assert channel.get_sound() == audio.clips["player_caught"][0]
        app.show_result(hall.result)
        app.show_result(hall.result)
        assert [call.args for call in sequence.call_args_list] == [("player_caught",), ("result_failed",)]
        if channel.get_sound() == audio.clips["player_caught"][0]:
            channel.stop()
        audio.update(MUSIC_FADE_SECONDS)
        assert channel.get_sound() == audio.clips["result_failed"][0]
        app.show("landing")
        assert not channel.get_busy() and not audio.queued

        sequence.reset_mock()
        for result_cue in ("result_success", "result_perfect"):
            hall = Hall(app, collected_ids=data.PAGES if result_cue == "result_perfect" else ())
            hall.player.position.update(data.EXIT)
            hall.interact()
            app.show_result(hall.result)
            app.show("landing")
        assert [call.args for call in sequence.call_args_list] == [
            ("exit_open",), ("result_success",), ("level_unlocked",), ("exit_open",), ("result_perfect",),
        ]

    audio.set_volumes(master=.6, sfx=.7, music=.4)
    audio.toggle_mute()
    saved_audio = AudioManager(settings_path=audio.settings_path)
    assert (saved_audio.master_volume, saved_audio.sfx_volume, saved_audio.music_volume) == (.6, .7, .4)
    assert saved_audio.muted
    audio.toggle_mute()


def verify_shared_music(app):
    audio = app.audio
    assert audio.music_track == MENU_TRACK and pg.mixer.music.get_busy()

    def settle():
        for _ in range(2):
            audio.update(.35)

    def volume(expected):
        assert abs(pg.mixer.music.get_volume() - expected) <= 1 / 128

    with patch.object(pg.mixer.music, "load", wraps=pg.mixer.music.load) as load:
        app.show("select")
        app.show("story")
        settle()
        assert audio.music_track == MENU_TRACK and not load.called
        volume(.35)

        app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_s))
        hall = app.scene
        audio.update(.05)
        assert audio.music_track == MENU_TRACK and audio.music_fade < 1 and not load.called
        settle()
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 1
        volume(.10 * MUSIC_DUCK)
        audio.intro[0].stop()
        audio.update(.35)
        volume(.10)
        audio.update_pursuit(("patrol", "suspicious"))
        audio.update_footsteps(.05, 0)
        audio.update(.2)
        volume(.07)
        audio.update_footsteps(0, .05)
        audio.update(.2)
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 1
        volume(.05)

        audio.update_footsteps(0, .23)
        alert = audio.play("captor_alert")
        step = audio.channels["step"]
        assert alert.get_volume() < 1
        assert step.get_volume() == 1
        assert (audio.clip_output_peaks[alert.get_sound()] * alert.get_volume()
                + audio.clip_output_peaks[step.get_sound()] + audio.music_output_gain) <= MIX_PEAK_CEILING
        audio.update_pursuit(("chase", "suspicious"))
        settle()
        assert audio.music_track == CHASE_TRACK and load.call_count == 2
        volume(.15 * .45 if alert.get_busy() else .09)
        alert.stop()
        audio.update(.35)
        volume(.09)
        audio.update_pursuit(("chase", "chase"))
        audio.update_pursuit(("return", "chase"))
        settle()
        assert load.call_count == 2 and audio.music_track == CHASE_TRACK
        audio.update_pursuit(("return",))
        audio.update(.05)
        audio.update_pursuit(("chase",))
        settle()
        assert load.call_count == 2 and audio.music_track == CHASE_TRACK

        app.pause(hall)
        settle()
        volume(.05)
        assert not audio.channels["step"].get_busy()
        app.scene.activate(0)
        settle()
        assert app.scene is hall and audio.intro is None and audio.music_track == CHASE_TRACK
        volume(.15)
        audio.update_pursuit(("return", "idle"))
        settle()
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 3

        audio.music_volume = .125
        audio.update(0)
        volume(.05)
        audio.music_volume = .25
        audio.toggle_mute()
        volume(0)
        audio.toggle_mute()
        volume(.10)
        result = LevelResult("senate_hall", 1, frozenset(), frozenset(data.PAGES), True)
        app.show_result(result)
        assert audio.music_state is MusicState.RESULTS and pg.mixer.music.get_busy()
        assert not audio.channels["sequence"].get_busy()
        settle()
        assert not pg.mixer.music.get_busy() and audio.music_track is None
        assert audio.channels["sequence"].get_sound() == audio.clips["result_failed"][0]
        app.show("landing")
        settle()
        assert audio.music_track == MENU_TRACK and load.call_count == 4
    print("PASS: music transitions, movement and alert ducking, mix headroom, pause, and results")


def verify_level_start(app):
    class FutureLevel(Hall):
        music_track = "senate_sneak.ogg"

    clip, = app.audio.clips[LEVEL_START]
    assert clip.get_volume() == .75
    app.audio.master_volume = .8
    app.audio.sfx_volume = .5
    with patch.object(app.audio, "play", wraps=app.audio.play) as play:
        def starts():
            return play.call_args_list.count(((LEVEL_START,), {}))

        app.show("select")
        app.show("story")
        assert starts() == 0
        app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_s))
        assert starts() == 1 and isinstance(app.scene, Hall)
        channel, sound = app.audio.intro
        assert channel.get_busy() and sound is clip
        assert app.audio.playing_clip(app.audio.intro)
        assert abs(channel.get_volume() - .4) <= 1 / 128
        app.audio.update(MUSIC_FADE_SECONDS)
        app.audio.update(MUSIC_FADE_SECONDS)
        assert pg.mixer.music.get_busy()
        normal_music_volume = app.audio.master_volume * .10
        ducked_music_volume = pg.mixer.music.get_volume()
        assert abs(ducked_music_volume - normal_music_volume * MUSIC_DUCK) <= 1 / 128
        app.audio.update(.05)
        assert pg.mixer.music.get_volume() == ducked_music_volume
        first = app.scene
        origin = first.player.position.copy()
        first.update(.05, Keys((pg.K_w,)))
        assert first.elapsed > 0 and first.player.position != origin and starts() == 1
        first.update(.01, Keys())
        channel.stop()
        app.audio.update(MUSIC_RESTORE_SECONDS / 2)
        assert ducked_music_volume < pg.mixer.music.get_volume() < normal_music_volume
        app.audio.update(MUSIC_RESTORE_SECONDS / 2)
        assert abs(pg.mixer.music.get_volume() - normal_music_volume) <= 1 / 128
        app.pause(first)
        app.scene.activate(0)
        assert app.scene is first and starts() == 1
        app.pause(first, "bag")
        app.scene.activate(0)
        assert app.scene is first and starts() == 1
        app.pause(first)
        app.scene.activate(1)
        assert app.scene is not first and starts() == 2

        result = LevelResult("senate_hall", 1, frozenset(), frozenset(data.PAGES), True)
        app.show_result(result)
        app.scene.update(app.scene.finish)
        app.scene.activate(1)
        assert isinstance(app.scene, Hall) and app.scene.elapsed == 0 and starts() == 3
        assert app.audio.intro[1] is clip
        app.result_input_until = 0
        app.start_level(FutureLevel)
        app.audio.update(MUSIC_FADE_SECONDS)
        app.audio.update(MUSIC_FADE_SECONDS)
        assert isinstance(app.scene, FutureLevel) and starts() == 4 and pg.mixer.music.get_busy()
        assert app.audio.music_track == "senate_sneak.ogg"
        app.pause(app.scene)
        app.scene.activate(1)
        assert isinstance(app.scene, FutureLevel) and starts() == 5
        app.show("landing")
        assert starts() == 5

    app.audio.toggle_mute()
    app.show("gameplay")
    assert app.audio.intro is None and pg.mixer.music.get_volume() == 0
    app.audio.toggle_mute()
    assert app.audio.intro is None
    app.audio.sfx_volume = 0
    app.show("gameplay")
    app.audio.update(MUSIC_RESTORE_SECONDS)
    app.audio.update(MUSIC_RESTORE_SECONDS)
    assert app.audio.intro is None
    assert abs(pg.mixer.music.get_volume() - normal_music_volume) <= 1 / 128
    app.audio.set_volumes(master=1, sfx=1)
    app.show("landing")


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


def verify_hearing(app):
    hall = Hall(app)
    guard = hall.guard
    guard.position.update(640, 400)
    guard.vision_heading = 270
    guard.timer = 10
    hall.player.position.update(640, 507)
    app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_m))
    assert app.audio.muted
    with patch.object(app.audio, "play", wraps=app.audio.play) as play:
        hall.update(.05, Keys((pg.K_w,)))
        assert guard.state == "idle" and not hall.noises
        assert [call.args for call in play.call_args_list] == [("footstep_stealth",)]
        hall.update(.05, Keys((pg.K_w, pg.K_LSHIFT)))
        assert guard.state == guard.vision_state == "suspicious"
        assert guard.active_patrol_segment is None and guard.vision_heading == 90
        assert guard.suspicion == 0 and not pg.mixer.get_busy()
        assert [call.args for call in play.call_args_list[-2:]] == [
            ("footstep_sprint",), ("captor_suspicious",),
        ]

        target = guard.last_heard.copy()
        start = guard.position.copy()
        assert tuple(target) == hall.noises[0]
        hall.player.position.update(350, 462)
        hall.update(.07, Keys())
        assert guard.position == start and not hall.noises
        assert hall.noise_waves
        before = (guard.investigation_remaining, guard.hearing_reaction, hall.noise_waves[:])
        hall.paused = True
        hall.update(1, Keys())
        assert before == (guard.investigation_remaining, guard.hearing_reaction, hall.noise_waves)
        hall.paused = False
        hall.update(.07, Keys())
        assert guard.position == start
        hall.update(.03, Keys())
        assert guard.state == "suspicious" and guard.position.y > start.y
        for _ in range(60):
            hall.update(1 / 60, Keys())
        assert guard.position.distance_to(target) < 1
        assert guard.last_heard == target and guard.last_seen != hall.player.position
        assert not hall.noises and not hall.noise_waves
        for _ in range(280):
            hall.update(1 / 60, Keys())
            if guard.state == "patrol":
                break
        assert guard.state == "patrol" and tuple(guard.position) in data.PATROL_DOTS
        assert guard.active_patrol_segment is not None
        assert [call.args for call in play.call_args_list].count(("captor_suspicious",)) == 1
    app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_m))
    assert not app.audio.muted

    fresh = Hall(app)
    fresh.player.position.update(640, 500)
    fresh.guard.position.update(640, 730)
    fresh.guard.vision_heading = 90
    fresh.guard.timer = 10
    assert fresh.guard.last_heard is None and not fresh.noises and not fresh.noise_waves
    fresh.update(.05, Keys((pg.K_LSHIFT,)))
    assert not fresh.noises
    fresh.solids = (pg.Rect(650, 470, 20, 60),)
    fresh.update(.05, Keys((pg.K_d, pg.K_LSHIFT)))
    assert not fresh.noises and fresh.player.position == (640, 500)
    fresh.solids = ()
    steps = 0
    for _ in range(13):
        fresh.update(.05, Keys((pg.K_w, pg.K_LSHIFT)))
        steps += bool(fresh.noises)
    assert steps == 4 and fresh.guard.state == "idle"
    fresh.update(.05, Keys())
    assert not fresh.noises

    source, listener = (100, 0), (0, 0)
    wall = pg.Rect(32, -8, 12, 16)
    joined = pg.Rect(44, -8, 10, 16)
    second_wall = pg.Rect(75, -8, 12, 16)
    assert transmission(listener, source, (), ()) == 1
    assert transmission(listener, source, (), (wall,)) == data.CLOSED_DOOR_SOUND_GAIN
    assert transmission(listener, source, (wall, joined), ()) == data.WALL_SOUND_GAIN
    assert transmission(listener, source, (wall, second_wall), ()) == data.WALL_SOUND_GAIN ** 2

    hall = Hall(app)
    door = hall.doors[0]
    for y in range(door.barrier.top + 15, door.barrier.bottom - 5):
        outside = pg.Vector2(door.barrier.centerx + 32, y)
        inside = pg.Vector2(door.barrier.centerx - 32, y)
        if hall.navigation.clear_segment(outside, inside):
            break
    else:
        raise AssertionError("No clear sound path through the storage entrance")
    guard = hall.guard
    guard.position.update(outside)
    player = pg.Vector2(data.SPAWN)
    pulse = (tuple(inside),)
    guard.update(0, player, hall.solids, hall.door_blockers, noises=pulse, walls=hall.walls)
    assert guard.state == "idle"
    assert guard.sound_sample == (tuple(inside), data.CLOSED_DOOR_SOUND_GAIN)
    door.update(data.DOOR_OPEN_TIME, (door.barrier.center,))
    guard.update(0, player, hall.solids, hall.door_blockers, noises=pulse, walls=hall.walls)
    assert guard.state == "suspicious" and guard.last_heard == inside
    door.update(data.DOOR_CLOSE_DELAY + data.DOOR_CLOSE_TIME, ())
    assert door.blocked
    for _ in range(100):
        hall.update(1 / 60, Keys())
        if guard.position.distance_to(inside) < 1:
            break
    assert guard.position.distance_to(inside) < 1 and not door.blocked

    # The same event can alert a second nearby listener without broadcasting
    # it to distant listeners or disrupting a captor already chasing.
    pulse = ((640, 505),)
    far_player = pg.Vector2(1020, 450)
    listeners = [Guard(hall.navigation) for _ in range(4)]
    for listener, point in zip(listeners, ((640, 405), (620, 416), (640, 690), (651, 405))):
        listener.position.update(point)
    listeners[-1].state = "chase"
    for listener in listeners:
        listener.update(0, far_player, hall.solids, noises=pulse, walls=hall.walls)
    assert [listener.state for listener in listeners] == ["suspicious", "suspicious", "idle", "chase"]
    assert listeners[0].last_heard is not listeners[1].last_heard

    guard = listeners[0]
    newer_pulse = ((659, 502),)
    guard.update(.21, far_player, hall.solids, noises=newer_pulse, walls=hall.walls)
    assert guard.state == "suspicious" and guard.last_heard == newer_pulse[0]
    assert guard.investigation_remaining == data.INVESTIGATION_SECONDS
    guard.update(0, pg.Vector2(pulse[0]), hall.solids)
    assert guard.state == "suspicious" and guard.suspicion == data.SUSPICION_SECONDS
    guard.update(data.SUSPICION_SECONDS - .01, pg.Vector2(pulse[0]), hall.solids)
    assert guard.state == "suspicious"
    guard.update(.02, pg.Vector2(pulse[0]), hall.solids)
    assert guard.state == "chase" and guard.investigation_remaining == 0
    print("PASS: sprint cadence, hearing radius, occlusion, muted audio, investigation, doors, and vision")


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
    verify_audio_events(App(save.parent / "audio-tests" / "progress.json"))
    verify_shared_music(app)
    verify_level_start(app)
    verify_vision(app)
    verify_document_art(app)
    verify_patrol_route(app)
    verify_level_layout(app)
    verify_hearing(app)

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
    click(1)
    assert app.scene.feedback == "Coming Soon."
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
    print("PASS: 19 shared audio cues, mission lifecycle, results, qualifications, best records, HUD, sprint, and vision")


if __name__ == "__main__":
    with TemporaryDirectory() as temporary:
        try:
            verify(Path(temporary) / "progress.json")
        finally:
            pg.quit()
