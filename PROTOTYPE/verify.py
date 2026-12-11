"""Exercise the prototype through its normal event and simulation interfaces."""
from array import array
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import warnings
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame as pg

from assets import MAP, PARKING, PLAYABLE_MAP, REVISED_MAP
from audio import (ALERT_MUSIC_DUCK, AudioManager, CHASE_MUSIC_GAIN, CHASE_TRACK, CUE_VOLUMES,
                   DOG_RED_ALERT, GAMEPLAY_MUSIC_GAIN, GAMEPLAY_TRACK, LEVEL_START, MENU_MUSIC_GAIN,
                   MENU_TRACK, MIX_PEAK_CEILING, MUSIC_DUCK, MUSIC_FADE_SECONDS,
                   MUSIC_RESTORE_SECONDS, MusicState, PALDO_RED_ALERT, RED_ALERT, STANDARD_CAPTOR_ALERT)
from gameplay import (DOG_CLOCKWISE_8, PATROL_RED, PATROL_WHITE, Guard, Hall,
                      heading_to_direction_8, vector_to_direction_8)
from hearing import transmission
from hud import PAUSE_CHARACTER, PAUSE_PANEL
from level_result import LevelResult, ResultType
import level_data as data
from main import App
from navigation import advance, body
from progress import LevelProgress, read_progress, write_progress
from results import CELEBRATION_START
from runtime import default_save_path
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
    for cue, gain, quietest, ceiling in (
        ("footstep_stealth", 1.0, -8, -6),
        ("footstep_sprint", 1.0, -7, -2.5),
    ):
        assert CUE_VOLUMES[cue] == gain
        for clip in audio.clips[cue]:
            samples = array("h", clip.get_raw())
            peak = max(map(abs, samples)) / 32768
            assert 10 ** (quietest / 20) <= peak <= 10 ** (ceiling / 20), (cue, peak)
            assert max(map(abs, samples[:4410])) >= .1 * 32768, (cue, "late impact")
            assert clip.get_length() < audio.step_cadence[cue].interval
    distant = audio.play("door_open", distance=230)
    assert distant.get_busy() and distant.get_volume() == .5
    assert audio.play("door_open", distance=230) is distant
    assert audio.play("door_close", distance=460) is None
    audio.stop()
    audio.captor_transition("patrol", "suspicious")
    captor = audio.channels["captor"]
    assert captor.get_sound() == audio.clips["captor_suspicious"][0]
    audio.captor_transition("suspicious", "chase")
    red_alert = audio.channels["red_alert"]
    assert captor.get_sound() == audio.clips[STANDARD_CAPTOR_ALERT][0] and not red_alert.get_busy()
    captor.stop()
    audio.captor_transition("chase", "chase")
    assert not captor.get_busy() and not red_alert.get_busy()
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
        step = audio.channels["step"]
        audio.update_footsteps(.05, 0)
        first = step.get_sound()
        for _ in range(11):
            audio.update_footsteps(.05, 0)
        assert step.get_sound() is first and audio.step_pending
        assert [entry.args for entry in play.call_args_list] == [("footstep_stealth",)]
        step.stop()  # Advance the mixer independently of the simulated frame times above.
        audio.update_footsteps(.01, 0)
        assert [entry.args for entry in play.call_args_list] == [("footstep_stealth",)] * 2
        walking = step.get_sound()
        audio.update_footsteps(0, .05)
        assert step.get_sound() is walking and audio.step_pending
        step.stop()
        audio.update_footsteps(0, .01)
        assert step.get_busy() and step.get_sound() != walking
        step.stop()
        audio.update_footsteps(0, .22)
        assert [entry.args for entry in play.call_args_list][-2:] == [("footstep_sprint",)] * 2
        sprinting = step.get_sound()
        audio.update_footsteps(0, 0)
        assert step.get_busy() and step.get_sound() is sprinting and not audio.step_pending
        assert play.call_count == 4
        audio.stop()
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
        volume(MENU_MUSIC_GAIN)

        app.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_s))
        hall = app.scene
        audio.update(.05)
        assert audio.music_track == MENU_TRACK and audio.music_fade < 1 and not load.called
        settle()
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 1
        volume(GAMEPLAY_MUSIC_GAIN * MUSIC_DUCK)
        audio.intro[0].stop()
        audio.update(.35)
        volume(GAMEPLAY_MUSIC_GAIN)
        audio.update_pursuit(("patrol", "suspicious"))
        audio.update_footsteps(.05, 0)
        audio.update(.2)
        volume(GAMEPLAY_MUSIC_GAIN * .70)
        audio.update_footsteps(0, .05)
        audio.update(.2)
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 1
        volume(GAMEPLAY_MUSIC_GAIN * .50)

        step = audio.channels["step"]
        step.stop()
        audio.update_footsteps(0, .23)
        alert = audio.play(RED_ALERT)
        assert 0 < alert.get_volume() < 1
        assert step.get_volume() == 1
        assert (audio.clip_output_peaks[alert.get_sound()] * alert.get_volume()
                + audio.clip_output_peaks[step.get_sound()] + audio.music_output_gain) <= MIX_PEAK_CEILING
        step.stop()
        audio.update_pursuit(("chase", "suspicious"))
        settle()
        assert audio.music_track == CHASE_TRACK and load.call_count == 2
        volume(CHASE_MUSIC_GAIN * (.45 if alert.get_busy() else .60))
        alert.stop()
        audio.update(.35)
        volume(CHASE_MUSIC_GAIN * .60)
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
        volume(CHASE_MUSIC_GAIN)
        audio.update_pursuit(("return", "idle"))
        settle()
        assert audio.music_track == GAMEPLAY_TRACK and load.call_count == 3

        audio.music_volume = .125
        audio.update(0)
        volume(GAMEPLAY_MUSIC_GAIN * .50)
        audio.music_volume = .25
        audio.toggle_mute()
        volume(0)
        audio.toggle_mute()
        volume(GAMEPLAY_MUSIC_GAIN)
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


def verify_immediate_red_alert(app):
    audio = app.audio
    alert = audio.channels["red_alert"]
    clip = audio.clips[RED_ALERT][0]
    source = Path(__file__).resolve().parent / "AUDIO" / "SFX" / "official" / f"{RED_ALERT}.wav"
    if source.is_file():
        assert clip.get_raw() == pg.mixer.Sound(str(source)).get_raw()

    app.show("gameplay", "records_archive")
    with patch.object(audio, "play", wraps=audio.play) as play:
        def requests():
            return sum(call.args == (RED_ALERT,) for call in play.call_args_list)

        audio.captor_transition("idle", "patrol", alert_cue=RED_ALERT)
        assert not alert.get_busy()
        audio.captor_transition("patrol", "chase", alert_cue=RED_ALERT)
        assert alert.get_sound() is clip and requests() == 1
        assert audio.music_state is MusicState.CHASE and audio.resume_music_state is MusicState.CHASE
        audio.captor_transition("suspicious", "chase")
        assert audio.channels["captor"].get_sound() is audio.clips[STANDARD_CAPTOR_ALERT][0]
        audio.captor_transition("search", "chase", alert_cue=RED_ALERT)
        assert requests() == 1 and not audio.alerts_pending
        audio.update(0)
        audio.captor_transition("chase", "chase", alert_cue=RED_ALERT)
        assert requests() == 1
        audio.captor_transition("chase", "search", alert_cue=RED_ALERT)
        audio.captor_transition("search", "chase", alert_cue=RED_ALERT)
        assert requests() == 1 and RED_ALERT in audio.alerts_pending
        alert.stop()  # Advance past the first clip without delaying the suite.
        audio.update(0)
        assert requests() == 2 and alert.get_sound() is clip and not audio.alerts_pending

        app.show("gameplay", "records_archive")
        hall = app.scene
        archivist = hall.archivist
        archivist.position.update(data.archive_point((765, 285)))
        archivist.vision_heading = 90
        hall.player.position.update(data.archive_point((765, 357)))
        hall.update(.01, Keys())
        assert archivist.vision_state == "suspicious" and not alert.get_busy()
        hall.update(data.SUSPICION_SECONDS + .01, Keys())
        assert archivist.vision_state == "chase" and audio.music_state is MusicState.CHASE
        assert hall.result is None and alert.get_sound() is clip and requests() == 3
        hall.player.position.update(archivist.position)
        hall.update(0, Keys())
        assert hall.captor is archivist and alert.get_sound() is clip and requests() == 3
        hall.update(data.CAPTURE_EFFECT_SECONDS + .1, Keys())
        assert app.scene.name == "failed" and alert.get_sound() is clip

        app.show("gameplay", "records_archive")
        hall = app.scene
        hall.dog.state = "chase"
        hall.player.position.update(hall.archivist.position)
        hall.update(0, Keys())
        assert hall.captor is hall.archivist and alert.get_sound() is clip and requests() == 4
        app.show("gameplay", "records_archive")
        audio.toggle_mute()
        audio.captor_transition("suspicious", "chase", alert_cue=RED_ALERT)
        assert audio.music_state is MusicState.CHASE and not alert.get_busy()
        audio.toggle_mute()
    app.show("landing", "senate_hall")
    print("PASS: Archivist-only custom alert, standard guard cue, reacquisition, capture, and mute")


def verify_dog_red_alert(app):
    audio = app.audio
    bark = audio.channels["dog_alert"]
    human = audio.channels["red_alert"]
    step = audio.channels["step"]
    clip = audio.clips[DOG_RED_ALERT][0]
    source = Path(__file__).resolve().parent / "AUDIO" / "SFX" / "official" / f"{DOG_RED_ALERT}.wav"
    assert abs(clip.get_length() - .864) < .001 and clip.get_volume() == 1
    assert clip.get_raw() == pg.mixer.Sound(str(source)).get_raw()

    app.show("gameplay", "parking_lot")
    hall, dog = app.scene, app.scene.dog
    audio.intro[0].stop()
    dog.position.update(278, 420)
    dog.vision_heading = 270
    dog.state = "patrol"
    assert not bark.get_busy()
    hall.player.position.update(278, 300)
    hall.update(.02, Keys())
    assert dog.vision_state == "suspicious" and not bark.get_busy()

    with patch.object(audio, "play", wraps=audio.play) as play:
        def bark_requests():
            return sum(call.args == (DOG_RED_ALERT,) for call in play.call_args_list)

        audio.captor_transition("suspicious", "chase", alert_cue=RED_ALERT)
        audio.update_footsteps(.05, 0)
        step_clip = step.get_sound()
        hall.update(data.DOG_ALERT_SECONDS + .02, Keys())
        assert dog.vision_state == "chase" and audio.music_state is MusicState.CHASE
        assert hall.result is None and bark.get_sound() is clip and bark_requests() == 1
        assert human.get_sound() is audio.clips[RED_ALERT][0] and step.get_sound() is step_clip
        assert step.get_volume() == 1 and min(bark.get_volume(), human.get_volume()) > 0
        peak = sum(audio.clip_output_peaks[channel.get_sound()] * channel.get_volume()
                   for channel in (bark, human, step))
        assert peak + audio.music_output_gain <= MIX_PEAK_CEILING
        assert audio.music_gain <= ALERT_MUSIC_DUCK

        audio.captor_transition("search", "chase", alert_cue=DOG_RED_ALERT)
        assert bark_requests() == 1 and DOG_RED_ALERT not in audio.alerts_pending
        audio.update(0)
        audio.captor_transition("chase", "chase", alert_cue=DOG_RED_ALERT)
        assert bark_requests() == 1
        audio.captor_transition("chase", "search", alert_cue=DOG_RED_ALERT)
        audio.captor_transition("search", "chase", alert_cue=DOG_RED_ALERT)
        assert bark_requests() == 1 and DOG_RED_ALERT in audio.alerts_pending
        bark.stop()
        audio.update(0)
        assert bark.get_sound() is clip and bark_requests() == 2

        hall.player.position.update(dog.position)
        hall.update(0, Keys())
        assert hall.captor is dog and bark.get_sound() is clip and bark_requests() == 2
        app.restart_level()
        assert not bark.get_busy() and not human.get_busy() and not audio.alerts_pending

        audio.toggle_mute()
        audio.captor_transition("suspicious", "chase", alert_cue=DOG_RED_ALERT)
        assert not bark.get_busy() and audio.music_state is MusicState.CHASE
        audio.toggle_mute()
    app.show("landing", "senate_hall")
    print("PASS: dog bark on chase, separate human and footstep channels, reacquisition, capture, mute, restart")


def verify_paldo_red_alert(app):
    audio = app.audio
    paldo = audio.channels["paldo_alert"]
    clip = audio.clips[PALDO_RED_ALERT][0]
    source = Path(__file__).resolve().parent / "AUDIO" / "SFX" / "official" / f"{PALDO_RED_ALERT}.wav"
    assert abs(clip.get_length() - 4.063) < .001 and clip.get_volume() == 1
    assert clip.get_raw() == pg.mixer.Sound(str(source)).get_raw()

    with patch.object(audio, "play", wraps=audio.play) as play:
        def paldo_requests():
            return sum(call.args == (PALDO_RED_ALERT,) for call in play.call_args_list)

        positions = (
            ("senate_hall", (640, 400)),
            ("parking_lot", (1070, 300)),
            ("records_archive", data.archive_point((233, 285))),
        )
        for expected, (level_id, position) in enumerate(positions, 1):
            app.show("gameplay", level_id)
            hall = app.scene
            guard = hall.guard
            guard.position.update(position)
            guard.vision_heading = 90
            hall.player.position.update(guard.position + pg.Vector2(0, 96))
            hall.update(.02, Keys())
            assert guard.vision_state == "suspicious" and not paldo.get_busy(), level_id
            hall.update(data.SUSPICION_SECONDS + .01, Keys())
            assert guard.vision_state == "chase" and audio.music_state is MusicState.CHASE, level_id
            assert hall.result is None and paldo.get_sound() is clip and paldo_requests() == expected
            hall.update(.01, Keys())
            assert paldo_requests() == expected

        audio.update(0)
        audio.captor_transition("chase", "return", alert_cue=PALDO_RED_ALERT)
        audio.captor_transition("return", "chase", alert_cue=PALDO_RED_ALERT)
        assert paldo_requests() == 3 and PALDO_RED_ALERT in audio.alerts_pending
        paldo.stop()
        audio.update(0)
        assert paldo.get_sound() is clip and paldo_requests() == 4

        # Exercise a loud track still fading into chase while all three alerts overlap.
        audio.music_profile_gain = MENU_MUSIC_GAIN
        audio.music_fade = 1.0
        audio.captor_transition("suspicious", "chase", alert_cue=RED_ALERT)
        audio.captor_transition("suspicious", "chase", alert_cue=DOG_RED_ALERT)
        audio.update_footsteps(0, .05)
        concurrent = tuple(audio.channels[key] for key in ("paldo_alert", "red_alert", "dog_alert", "step"))
        assert all(channel.get_busy() and channel.get_volume() > 0 for channel in concurrent)
        peak = sum(audio.clip_output_peaks[channel.get_sound()] * channel.get_volume() for channel in concurrent)
        assert concurrent[-1].get_volume() == 1 and peak + audio.music_output_gain <= MIX_PEAK_CEILING

        hall.player.position.update(guard.position)
        hall.update(0, Keys())
        assert hall.captor is guard and paldo.get_sound() is clip and paldo_requests() == 4
        hall.update(app.art.duration("caught") + .1, Keys())
        assert app.scene.name == "failed" and paldo.get_sound() is clip
        sequence = audio.channels["sequence"]
        sequence.stop()
        audio.update(MUSIC_FADE_SECONDS + .1)
        assert audio.music_track is None and not sequence.get_busy()
        assert audio.queued[0][0] == "result_failed"
        paldo.stop()
        audio.update(0)
        assert sequence.get_sound() is audio.clips["result_failed"][0]

        audio.play(PALDO_RED_ALERT)
        app.restart_level()
        assert not paldo.get_busy() and not audio.alerts_pending and not audio.queued
        audio.toggle_mute()
        audio.captor_transition("suspicious", "chase", alert_cue=PALDO_RED_ALERT)
        assert not paldo.get_busy()
        audio.toggle_mute()
    app.show("landing", "senate_hall")
    print("PASS: suited captor audio in all three levels, separate alerts, and FAILED melody after Paldo")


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
        normal_music_volume = app.audio.master_volume * GAMEPLAY_MUSIC_GAIN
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
    for bounds in ((525, 416, 24, 80), (989, 416, 24, 80),
                   (525, 707, 24, 80), (987, 707, 24, 80)):
        assert pg.image.tobytes(playable.subsurface(bounds), "RGB") == pg.image.tobytes(
            revised.subsurface(bounds), "RGB")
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
        assert door.blocked and len(door.open_frames) == 8
        for frame in door.open_frames:
            swing = frame.get_bounding_rect()
            assert swing.width <= 54
            if layout.side < 0:
                assert swing.right <= door.anchor[0] + 5
            else:
                assert swing.left >= door.anchor[0] - 5
        sealed_frame = door.closed_image
        assert sealed_frame is not None
        closed_bounds = sealed_frame.get_bounding_rect()
        assert closed_bounds.width <= 25, (room.name, "Closed trim extends beyond the jamb", closed_bounds)
        _, closed_image, closed_position = door.draw_layer(tuple)
        assert closed_image is sealed_frame
        assert pg.Rect(closed_position, sealed_frame.get_size()) == pg.Rect(data.world_rect(layout.closed_bounds))
        center_y = closed_bounds.centery
        assert all(sealed_frame.get_at((x, center_y)).a >= 224
                   for x in range(closed_bounds.left + 4, closed_bounds.right - 4)), room.name
        seal_x = door.closed_bounds.centerx - closed_position[0]
        assert all(sealed_frame.get_at((seal_x, y - closed_position[1])).a >= 224
                   for y in range(door.barrier.top + 2, door.barrier.bottom - 2)), room.name
        blocked = hall.solids + (door.barrier,)
        advance(origin, pg.Vector2(50, 0), blocked)
        assert origin.x < door.barrier.left and not can_see(origin, 0, target, blocked)
        guard_probe = Guard(navigation)
        guard_probe.position = target.copy()
        guard_probe.steer(origin, data.CHASE_SPEED, 1, blocked, "guard_run")
        assert guard_probe.position.x > door.barrier.right
        cone = pg.Surface((400, 400), pg.SRCALPHA)
        app.vision.draw(cone, (200, 200), origin, 0, "patrol", blocked)
        assert cone.get_at((200 + round(target.x - origin.x), 200)).a == 0
        door.update(data.DOOR_OPEN_TIME / 2, (origin,))
        assert door.blocked and 0 < door.progress < 1
        assert door.draw_layer(tuple)[1] is not sealed_frame
        door.update(data.DOOR_OPEN_TIME, (target,))
        assert not door.blocked and can_see(origin, 0, target, hall.solids)
        assert door.draw_layer(tuple)[1] is door.open_frames[-1]
        advance(origin, pg.Vector2(target.x - origin.x, 0), hall.solids)
        assert origin.distance_to(target) < .001
        door.update(5, (door.barrier.center,))
        assert not door.blocked
        door.update(data.DOOR_CLOSE_DELAY + data.DOOR_CLOSE_TIME / 2, ())
        assert door.blocked and 0 < door.progress < 1
        door.update(data.DOOR_OPEN_TIME, (origin,))
        assert not door.blocked
        door.update(data.DOOR_CLOSE_DELAY + data.DOOR_CLOSE_TIME, ())
        assert door.progress == 0 and door.blocked
        assert door.draw_layer(tuple)[1] is sealed_frame
        assert not can_see(origin, 180, pg.Vector2(door.barrier.centerx - 25, origin.y),
                           hall.solids + hall.door_blockers)

    guard = hall.guard
    guard.position.update(data.world_point((585, 542)))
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
                assert app.scene.name == "story" and app.scene.story_level_id == "parking_lot"
                pg.time.wait(185)
                key(pg.K_s)
                assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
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
            assert app.scene.name == "story" and app.scene.story_level_id == "parking_lot"
            key(pg.K_s)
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
    assert app.scene.name == "story" and app.scene.story_level_id == "parking_lot"
    pg.time.wait(185)
    key(pg.K_s)
    assert isinstance(app.scene, Hall) and app.scene.level_id == "parking_lot"
    app.save_path = normal_path
    app.progress = app.saved_progress = read_progress(normal_path)
    app.show("select")


def press_key(app, value):
    app.handle(pg.event.Event(pg.KEYDOWN, key=value))
    app.draw()


def send_mouse(app, kind, point):
    x, y = point
    viewport = app.viewport()
    width, height = app.canvas.get_size()
    position = (round(viewport.x + x * viewport.width / width),
                round(viewport.y + y * viewport.height / height))
    app.handle(pg.event.Event(kind, button=1, pos=position))
    app.draw()


def verify_level_story(app, level_index, level_id, panel_count):
    def click(point):
        send_mouse(app, pg.MOUSEBUTTONDOWN, point)

    def select_level():
        app.show("select")
        select = app.scene
        assert select.is_level_unlocked(level_index)
        click(select.buttons[level_index][2].center)
        assert app.scene is select and select.crawling_to == level_index
        for _ in range(120):
            if app.scene is not select:
                break
            select.update(.05)
        story = app.scene
        assert story.name == "story" and story.story_level_id == level_id
        assert story.story_step == story.story_slide == 0
        return story

    original_size = app.window.get_size()
    try:
        story = select_level()
        app.window = pg.display.set_mode((620, 850), pg.RESIZABLE)
        click(story.buttons[1][2].center)
        assert app.scene.name == "select"
        story = select_level()
        app.window = pg.display.set_mode((1280, 570), pg.RESIZABLE)
        click(story.buttons[0][2].center)
        assert isinstance(app.scene, Hall) and app.scene.level_id == level_id
    finally:
        app.window = pg.display.set_mode(original_size, pg.RESIZABLE)

    select_level()
    verify_story_sequence(app, f"level_{level_index + 1}", panel_count, "Start Level", final_button=True)
    assert isinstance(app.scene, Hall) and app.scene.level_id == level_id
    print(f"PASS: {panel_count} {level_id} story panels, crawl, slide completion, Back, Skip Story, and Start Level")


def verify_story_sequence(app, panel_dir, panel_count, final_label, *, final_button=False):
    story = app.scene
    assert len(story.story_art["foreground_cards"]) == panel_count
    assert story.picture.width * 9 == story.picture.height * 16
    panels = [
        app.art.images[f"assets/story/{panel_dir}/panel_{number}.png"]
        for number in range(1, panel_count + 1)
    ]
    assert all(panel is not None and panel.get_masks()[3] for panel in panels)
    advance_keys = (pg.K_SPACE, pg.K_RETURN, pg.K_RIGHT, None)
    for index in range(panel_count):
        assert app.scene is story and story.story_step == index and story.story_slide == 0
        final = index == panel_count - 1
        prompt = story.story_prompt()
        assert prompt.endswith(f"({index + 1}/{panel_count})")
        assert prompt.startswith(final_label if final else "Click or press Space")
        story.update(.10)
        assert 0 < story.story_slide < 1
        app.draw()
        point = story.buttons[0][2].center if final and final_button else story.picture.center
        send_mouse(app, pg.MOUSEBUTTONDOWN, point)
        assert app.scene is story and story.story_step == index and story.story_slide == 1
        advance_key = pg.K_RETURN if final else advance_keys[index % len(advance_keys)]
        if advance_key is None:
            send_mouse(app, pg.MOUSEBUTTONDOWN, story.picture.center)
        else:
            press_key(app, advance_key)


def verify_archive_outro(app, victory):
    def continue_from_result(result, button):
        app.show_result(result)
        scene = app.scene
        scene.update(scene.finish)
        point = scene.buttons[button][2].center
        send_mouse(app, pg.MOUSEBUTTONDOWN, point)
        send_mouse(app, pg.MOUSEBUTTONUP, point)
        assert app.scene.name == "outro"
        assert app.scene.story_step == app.scene.story_slide == 0
        assert len(app.scene.story_art["stack_slots"]) == 4
        pg.time.wait(185)

    original_size = app.window.get_size()
    try:
        continue_from_result(victory, 2)
        app.window = pg.display.set_mode((1280, 570), pg.RESIZABLE)
        verify_story_sequence(app, "level_3_outro", 6, "Back to Level Select")
        assert app.scene.name == "select"
        for index in (3, 4):
            select = app.scene
            assert not select.is_level_unlocked(index)
            send_mouse(app, pg.MOUSEBUTTONDOWN, select.buttons[index][2].center)
            assert app.scene is select and "Coming Soon" in select.feedback

        success = LevelResult(victory.level_id, victory.elapsed_seconds, frozenset(),
                              victory.required_document_ids, False)
        assert success.result_type is ResultType.SUCCESS
        for result_button, story_button in ((0, 0), (2, 1)):
            continue_from_result(success, result_button)
            app.window = pg.display.set_mode((620, 850), pg.RESIZABLE)
            send_mouse(app, pg.MOUSEBUTTONDOWN, app.scene.buttons[story_button][2].center)
            assert app.scene.name == "select"
    finally:
        app.window = pg.display.set_mode(original_size, pg.RESIZABLE)
    print("PASS: Archive victory outro panels, Next and Menu, resized controls, Skip, Back, and locked future levels")


def verify_level_2(app, key, mouse):
    """Verify Level 2 (Parking Lot) map, collisions, 6-room fog, pickups, 2 guards, and flow."""
    verify_level_story(app, 1, "parking_lot", 6)
    hall = app.scene
    assert isinstance(hall, Hall) and hall.level_id == "parking_lot"
    assert app.audio.music_state is MusicState.GAMEPLAY and app.audio.intro is not None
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
    assert fresh.capture_effect_art is not None and len(fresh.capture_smoke) == 3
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
    assert app.progress.parking_completed and read_progress(app.save_path).parking_completed
    # Retry stays in Parking Lot even after Records Archive unlocks.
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
    assert lot2.paused and lot2.dog.frame_index == 0 and not lot2.capture_smoke_puffs
    app.draw()  # Paused dog renders cleanly in 8-dir idle pose
    app.scene = lot2
    lot2.paused = False

    lot2.dog.state = "chase"
    lot2.dog.position.update(450, 344)
    lot2.player.position.update(454, 346)
    lot2.update(0.02, Keys())
    assert lot2.outcome == "caught" and lot2.captor is lot2.dog
    assert lot2.capture_effect_active and 10 <= len(lot2.capture_smoke_puffs) <= 14
    frozen_player = lot2.player.position.copy()
    lot2.update(0.16, Keys((pg.K_d, pg.K_LSHIFT)))
    assert app.scene is lot2 and lot2.player.position == frozen_player
    app.draw()
    lot2.update(0.55, Keys())
    assert app.scene is lot2
    app.draw()
    lot2.update(data.CAPTURE_EFFECT_SECONDS, Keys())
    assert not lot2.capture_smoke_puffs
    failed = app.scene
    assert failed.name == "failed" and failed.result.level_id == "parking_lot"
    failed.update(failed.finish)
    retry_failed = failed.buttons[1][2].center
    mouse(pg.MOUSEBUTTONDOWN, retry_failed)
    mouse(pg.MOUSEBUTTONUP, retry_failed)
    restarted_lot = app.scene
    assert isinstance(restarted_lot, Hall) and restarted_lot.level_id == "parking_lot"
    assert not restarted_lot.capture_effect_active and not restarted_lot.capture_smoke_puffs
    assert restarted_lot.dog.position == pg.Vector2(data.PARKING_DOG_SPAWN)
    assert restarted_lot.dog.state == "idle" and restarted_lot.dog.anim_state == "idle"
    assert restarted_lot.dog.direction == "UP" and restarted_lot.dog.vision_heading == 270
    assert restarted_lot.dog.frame_index == 0 and restarted_lot.dog.anim_age == 0.0
    assert restarted_lot.dog.search_timer == 0.0 and not restarted_lot.dog.chase_path

    # Explicit in-place reset_dog_state also clears active smoke particles and resets dog timers/animations.
    restarted_lot.start_capture_effect((450, 344))
    restarted_lot.dog.state = "chase"
    restarted_lot.dog.sync_animation(0.16)
    restarted_lot.reset_dog_state()
    assert not restarted_lot.capture_effect_active and not restarted_lot.capture_smoke_puffs
    assert restarted_lot.dog.state == "idle" and restarted_lot.dog.anim_state == "idle" and restarted_lot.dog.frame_index == 0

    app.show_result(res.result)
    app.scene.update(app.scene.finish)
    app.scene.activate(2)
    assert app.scene.name == "story" and app.scene.story_level_id == "records_archive"
    pg.time.wait(185)
    key(pg.K_s)
    assert isinstance(app.scene, Hall) and app.scene.level_id == "records_archive"
    app.show("select")
    pg.time.wait(185)


def verify_archive(app):
    from collections import deque

    app.show("select")
    assert not app.scene.is_level_unlocked(2)
    lot = Hall(app, level_id="parking_lot")
    lot.player.position.update(lot.config.exit)
    lot.interact()
    app.show("select")
    select = app.scene
    assert select.is_level_unlocked(2) and read_progress(app.save_path).parking_completed
    verify_level_story(app, 2, "records_archive", 8)
    hall = app.scene
    assert isinstance(hall, Hall) and hall.level_id == "records_archive"
    assert hall.map.get_size() == data.ARCHIVE_SIZE and hall.player.position == data.ARCHIVE_SPAWN
    assert len(hall.documents) == 8 and len(hall.rooms) == len(hall.doors) == 6
    assert hall.room_alphas == [255.0] * 6
    assert hall.dog_anims is not None and all(len(poses) == 8 for poses in hall.dog_anims.values())
    assert hall.capture_effect_art is not None and len(hall.capture_smoke) == 3
    assert hall.archivist in hall.guards and len(hall.guards) == 3
    assert all(len(directions) == 8 for directions in hall.archivist_animation.values())
    for mode, count in (("idle", 1), ("walk", 4), ("run", 4)):
        for poses in hall.archivist_animation[mode]:
            assert len(poses) == count
            assert all(pose.get_height() == 65 and pose.get_masks()[3] for pose in poses)
    assert pg.image.tobytes(hall.archivist_animation["idle"][6][0], "RGBA") == pg.image.tobytes(
        hall.archivist_animation["walk"][6][0], "RGBA"
    )

    # Flood the level with open doors using the actual actor footprint.
    start = data.ARCHIVE_SPAWN
    assert hall.footprint(start).collidelist(hall.solids) < 0
    pending, reachable = deque([start]), {start}
    while pending:
        x, y = pending.popleft()
        for point in ((x + 4, y), (x - 4, y), (x, y + 4), (x, y - 4)):
            if point not in reachable and hall.footprint(point).collidelist(hall.solids) < 0:
                reachable.add(point)
                pending.append(point)
    for point in (*hall.documents.values(), hall.config.exit):
        assert hall.footprint(point).collidelist(hall.solids) < 0
        assert any((point[0] + dx, point[1] + dy) in reachable
                   for dx in range(-3, 4) for dy in range(-3, 4)), point
    for point in ((80, 65), (300, 70), (680, 65), (935, 68), (291, 227), (448, 225), (500, 415)):
        assert hall.footprint(data.archive_point(point)).collidelist(hall.solids) >= 0
    for door in hall.doors:
        x, y = door.barrier.center
        assert door.blocked and not can_see(pg.Vector2(x - 28, y), 0, pg.Vector2(x + 28, y), (door.barrier,))
        door.update(data.DOOR_OPEN_TIME, ((x, y),))
        assert not door.blocked
        door.update(data.DOOR_CLOSE_DELAY + data.DOOR_CLOSE_TIME, ())
        assert door.blocked
    assert not can_see(pg.Vector2(data.archive_point((233, 233))), 0,
                       pg.Vector2(data.archive_point((328, 233))), hall.solids)
    start_lane, center_lane = map(data.archive_point, ((233, 315), (500, 330)))
    route = hall.nav_grid.find_path(start_lane, center_lane)
    assert len(route) > 2 and all(hall.footprint(point).collidelist(hall.solids) < 0 for point in route)

    for captor in hall.guards:
        assert len(captor.forward_lane_dots()) == 4
        for _ in range(230):
            captor.update(.05, pg.Vector2(start), hall.solids, hall.nav_grid)
            assert abs(captor.position.x - captor.lane_x) < 1
            if captor.position.distance_to(captor.patrol[1]) < 3 and captor.state == "idle":
                break
        else:
            raise AssertionError("Captor did not reach the other end of its Archive lane")

    folder = hall.hud.folder
    assert folder.count == 0
    for count, point in enumerate(hall.documents.values(), 1):
        hall.player.position.update(point)
        hall.update(.01, Keys())
        assert folder.count == count and folder.target == count / 8
    hall.update(.01, Keys())
    assert hall.pages == set(data.ARCHIVE_PAGES)
    app.pause(hall, "bag")
    slots = app.scene.bag_slots()
    assert len(slots) == 8 and len({slot.topleft for _, slot in slots}) == 8
    assert all(slot.bottom < app.scene.buttons[0][2].top for _, slot in slots)
    app.draw()
    app.resume(hall)

    hall.player.position.update(hall.config.exit)
    for state in ("idle", "patrol", "chase"):
        hall.dog.position.update(hall.dog.patrol[0])
        hall.dog.state = state
        hall.interact()
        assert hall.exit_guarded and hall.result is None
    hall.dog.position.update(hall.dog.patrol[1])
    assert not hall.exit_guarded
    assert LevelResult(hall.level_id, 1, tuple(hall.pages)[:-1], tuple(hall.pages), False).result_type is ResultType.SUCCESS
    hall.interact()
    assert hall.result.perfect_result and hall.result.formatted_documents == "8/8"
    hall.update(app.art.duration("victory") + .1, Keys())
    assert app.scene.name == "perfect" and app.scene.passed[2]
    assert read_progress(app.save_path).archive_highest_document_count == 8
    verify_archive_outro(app, hall.result)
    app.show_result(hall.result)
    app.scene.update(app.scene.finish)
    app.scene.activate(1)
    retry = app.scene
    assert retry.level_id == "records_archive" and retry.elapsed == 0 and not retry.pages
    assert retry.hud.folder.count == 0 and retry.player.position == data.ARCHIVE_SPAWN
    assert retry.dog.position == retry.dog.patrol[0] and all(door.blocked for door in retry.doors)
    archivist = retry.archivist
    assert archivist.position == archivist.patrol[0] and archivist.state == "idle"
    assert archivist.vision_heading == 90 and archivist.anim_age == 0 and not archivist.chase_path
    archivist.position.update(data.archive_point((765, 285)))
    retry.player.position.update(data.archive_point((765, 357)))
    retry.update(.01, Keys())
    assert archivist.state == "suspicious"
    retry.update(data.SUSPICION_SECONDS + .01, Keys())
    assert archivist.state == "chase"
    retry.update(.05, Keys())
    assert archivist.is_moving and archivist.anim_age > 0
    hidden = pg.Vector2(data.archive_point((500, 330)))
    route = archivist.plan_path(hidden, retry.solids, retry.nav_grid)
    assert len(route) > 2 and all(retry.footprint(point).collidelist(retry.solids) < 0 for point in route)
    shelf_ray_start, shelf_ray_end = (pg.Vector2(data.archive_point(point)) for point in ((765, 275), (685, 275)))
    assert not can_see(shelf_ray_start, 180, shelf_ray_end, retry.solids)
    states = set()
    for _ in range(250):
        archivist.update(.05, hidden, retry.solids, retry.nav_grid)
        states.add(archivist.state)
        if "return" in states and archivist.state == "idle":
            break
    assert {"search", "return", "idle"} <= states and abs(archivist.position.x - archivist.lane_x) < 1
    retry.player.position.update(archivist.position)
    retry.update(0, Keys())
    assert app.scene is retry and retry.outcome == "caught" and retry.captor is archivist
    app.draw()
    assert retry.capture_effect_active and retry.capture_smoke_puffs
    retry.update(data.CAPTURE_EFFECT_SECONDS + .1, Keys())
    assert app.scene.name == "failed" and app.scene.result.level_id == "records_archive"
    app.scene.update(app.scene.finish)
    app.scene.activate(1)
    assert app.scene.archivist.position == archivist.patrol[0] and app.scene.archivist.state == "idle"
    print("PASS: Records Archive navigation, six doors, three patrols, Archivist chase and capture, guarded exit, save, and retry")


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

    dog_lot = Hall(app, level_id="parking_lot")
    assert_clean_srcalpha(dog_lot.capture_effect_art[0], "dog.caught_effect")
    for idx, puff in enumerate(dog_lot.capture_smoke):
        assert_clean_srcalpha(puff, f"dog.smoke_template[{idx}]")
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


def verify_shared_capture_effect(app):
    for level_id in data.LEVEL_CONFIGS:
        app.show("gameplay", level_id)
        for guard_index in range(len(app.scene.guards)):
            hall = app.scene
            guard = hall.guards[guard_index]
            hall.player.position.update(guard.position)
            hall.advance_clock(2500)
            hall.update(0, Keys())

            assert hall.captor is guard and hall.outcome == "caught"
            assert hall.capture_effect_active and hall.capture_effect_art is not None
            assert app.audio.channels["red_alert"].get_busy() == (guard is hall.archivist)
            assert hall.capture_smoke_puffs and hall.capture_effect_point == hall.player.position
            hall.update(.25, Keys((pg.K_d,)))
            assert app.scene is hall and hall.capture_effect_age == .25
            assert hall.player.position == hall.capture_effect_point and hall.elapsed == 2.5
            with patch.object(hall, "draw_capture_effect", wraps=hall.draw_capture_effect) as draw_effect:
                app.draw()
                draw_effect.assert_called_once()

            hall.update(max(app.art.duration("caught"), data.CAPTURE_EFFECT_SECONDS), Keys())
            assert app.scene.name == "failed" and app.scene.result is hall.result
            assert not hall.capture_effect_active and not hall.capture_smoke_puffs
            app.scene.update(app.scene.finish)
            app.scene.activate(1)
            retry = app.scene
            assert retry.level_id == level_id and retry.result is None
            assert not retry.capture_effect_active and not retry.capture_smoke_puffs
    print("PASS: every captor triggers the shared capture effect, frozen mission, FAILED, and clean Retry")


def verify_pause_overlay(app):
    art = app.hud_art.pause
    for path in (PAUSE_PANEL, PAUSE_CHARACTER):
        source = app.art.load(path)
        assert source is not None and source.get_masks()[3] and source.get_colorkey() is None
    assert art.character is not None
    start, start_alpha = art.entrance(0)
    middle, middle_alpha = art.entrance(.06)
    settled, settled_alpha = art.entrance(.15)
    assert start.width < middle.width < settled.width and start_alpha < middle_alpha < settled_alpha == 255

    saved_progress = LevelProgress(completed=True, best_score=2, best_completion_time=19.5,
                                   highest_document_count=3, parking_completed=True,
                                   parking_highest_document_count=2, archive_highest_document_count=4)
    assert write_progress(app.save_path, saved_progress)
    app.progress = app.saved_progress = saved_progress
    audio = app.audio
    audio.set_volumes(master=.8, sfx=.7, music=.2)
    progress_bytes = app.save_path.read_bytes()
    settings_bytes = audio.settings_path.read_bytes()

    original_size = app.window.get_size()
    try:
        for level, size in zip(("senate_hall", "parking_lot", "records_archive"),
                               ((960, 640), (1280, 570), (620, 850))):
            app.window = pg.display.set_mode(size, pg.RESIZABLE)
            app.show("gameplay", level)
            hall = app.scene
            actor_state = [(actor.position.xy, actor.vision_heading, actor.vision_state) for actor in hall.guards]
            player_position, mission_time = hall.player.position.xy, hall.elapsed
            press_key(app, pg.K_ESCAPE)
            pause = app.scene
            assert pause.name == "pause" and hall.paused and pause.index == 0 and pause.keyboard_focused
            pause.update(.06)
            app.draw()
            hall.update(.5, Keys((pg.K_d,)))
            assert hall.player.position == player_position and hall.elapsed == mission_time
            assert actor_state == [(actor.position.xy, actor.vision_heading, actor.vision_state) for actor in hall.guards]
            press_key(app, pg.K_s)
            assert pause.index == 1
            press_key(app, pg.K_w)
            assert pause.index == 0
            press_key(app, pg.K_SPACE)
            assert app.scene is hall and not hall.paused

            press_key(app, pg.K_ESCAPE)
            press_key(app, pg.K_DOWN)
            press_key(app, pg.K_RETURN)
            assert app.scene is not hall and app.scene.level_id == level and app.scene.elapsed == 0
            hall = app.scene

            press_key(app, pg.K_ESCAPE)
            app.scene.update(.15)
            point = app.scene.buttons[2][2].center
            send_mouse(app, pg.MOUSEMOTION, point)
            assert app.scene.hovered == 2 and not app.scene.keyboard_focused
            send_mouse(app, pg.MOUSEBUTTONDOWN, point)
            assert app.scene.name == "select"

            app.show("gameplay", level)
            hall = app.scene
            hall.advance_clock(6500)
            hall.pages.add(next(iter(hall.documents)))
            audio.update_pursuit(("chase",))
            for _ in range(2):
                audio.update(MUSIC_FADE_SECONDS)
            assert audio.music_track == CHASE_TRACK
            alert = audio.play(PALDO_RED_ALERT)
            audio.update_footsteps(.05, 0)
            assert alert.get_busy() and audio.channels["step"].get_busy()
            press_key(app, pg.K_ESCAPE)
            assert alert.get_busy()
            app.scene.update(.15)
            title, _, quit_rect = app.scene.buttons[3]
            assert title == "Quit to Main Menu"
            send_mouse(app, pg.MOUSEMOTION, quit_rect.center)
            assert app.scene.hovered == 3 and not app.scene.keyboard_focused
            with patch.object(app, "record_result", wraps=app.record_result) as record:
                send_mouse(app, pg.MOUSEBUTTONDOWN, quit_rect.center)
                record.assert_not_called()
            assert app.scene.name == "select" and app.scene.hall is None and app.running
            assert app.active_level is None and app.level_factory is Hall and hall.result is None
            assert not alert.get_busy() and not audio.channels["step"].get_busy()
            assert audio.intro is None and not audio.queued and set(audio.playing) <= {"ui_click"}
            assert app.progress == app.saved_progress == saved_progress
            assert app.save_path.read_bytes() == progress_bytes and audio.settings_path.read_bytes() == settings_bytes
            assert audio.music_state is MusicState.MENU and audio.music_track == CHASE_TRACK
            audio.update(MUSIC_FADE_SECONDS / 2)
            assert audio.music_track == CHASE_TRACK and 0 < audio.music_fade < 1
            audio.update(MUSIC_FADE_SECONDS)
            assert audio.music_track == MENU_TRACK and audio.music_output_gain == 0
            audio.update(MUSIC_FADE_SECONDS)
            assert pg.mixer.music.get_busy() and audio.music_output_gain > 0
    finally:
        app.window = pg.display.set_mode(original_size, pg.RESIZABLE)
    print("PASS: Pause artwork, pop-in, frozen gameplay, and all four controls across three levels and window sizes")


def verify_release_storage(directory):
    if sys.platform != "win32":
        return
    source_root = directory / "PROTOTYPE"
    legacy = source_root / "data"
    legacy.mkdir(parents=True)
    (legacy / "progress.json").write_text('{"senate_hall_completed": true}', encoding="utf-8")
    (legacy / "audio.json").write_text('{"music_volume": 0.4}', encoding="utf-8")
    local_data = directory / "local"
    destination = local_data / "GAME BATO" / "progress.json"
    with patch.dict(os.environ, {"LOCALAPPDATA": str(local_data)}):
        assert default_save_path(source_root) == destination
        assert read_progress(destination).completed
        settings = destination.with_name("audio.json")
        assert settings.read_bytes() == (legacy / "audio.json").read_bytes()
        settings.write_text('{"music_volume": 0.2}', encoding="utf-8")
        assert default_save_path(source_root) == destination
        assert settings.read_text(encoding="utf-8") == '{"music_volume": 0.2}'

        extraction = directory / "_MEI12345"
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(directory / "relocated" / "GAME BA'TO.exe")
        ):
            assert default_save_path(extraction) == destination
            assert read_progress(destination).completed
        assert not extraction.exists()
    print("PASS: Windows saves migrate once and persist outside the unpacked executable")


def verify(save):
    verify_qualifications()
    verify_release_storage(save.parent / "release-storage")
    legacy = save.with_name("legacy.json")
    legacy.write_text('{"senate_hall_completed": true, "parking_lot": "coming_soon"}', encoding="utf-8")
    assert read_progress(legacy) == LevelProgress(completed=True, perfect=True, best_score=3, highest_document_count=4)
    app = App(save)
    verify_audio_events(App(save.parent / "audio-tests" / "progress.json"))
    verify_shared_music(app)
    verify_immediate_red_alert(app)
    verify_dog_red_alert(app)
    verify_paldo_red_alert(app)
    verify_level_start(app)
    verify_vision(app)
    verify_document_art(app)
    verify_patrol_route(app)
    verify_level_layout(app)
    verify_hearing(app)
    verify_ui_transparency(app)

    def key(value):
        press_key(app, value)

    def mouse(kind, point):
        send_mouse(app, kind, point)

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
            if index < 3:
                assert app.scene.feedback == "Complete the previous level first."
            else:
                assert "Coming Soon" in app.scene.feedback
        click(5)
        assert app.scene.name == "landing"
    key(pg.K_SPACE)
    key(pg.K_RETURN)
    assert app.scene.name == "story"
    assert app.scene.story_level_id == "senate_hall" and len(app.scene.story_art["foreground_cards"]) == 4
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
        (901, 862), (1082, 862), (1082, 900), (1302, 902),
        (1082, 900), (1082, 862), (767, 862), (767, 545),
        (590, 545), (350, 545), (345, 535), (350, 545), (590, 545),
        (732, 545), (732, 210), (318, 210), (318, 190), (318, 210), (978, 215), (1227, 218),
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
    archive_save = save.with_name("archive.json")
    verify_archive(App(archive_save))
    verify_pause_overlay(App(save.with_name("pause.json")))
    verify_shared_capture_effect(App(save.with_name("capture.json")))
    print("PASS: shared audio cues, mission lifecycle, results, qualifications, best records, HUD, sprint, and vision")


if __name__ == "__main__":
    with TemporaryDirectory() as temporary:
        try:
            verify(Path(temporary) / "progress.json")
        finally:
            pg.quit()
