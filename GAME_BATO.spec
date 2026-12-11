# -*- mode: python ; coding: utf-8 -*-
"""Bundle the Windows game with only the assets used by the runtime."""
from importlib.metadata import distribution
from io import BytesIO
from pathlib import Path
import struct
import sys

import pygame as pg

project = Path(SPECPATH)
prototype = project / "PROTOTYPE"
sys.path.insert(0, str(prototype))

import assets
from audio import CHASE_TRACK, CUE_VOLUMES, GAMEPLAY_TRACK, LEVEL_START, MENU_TRACK
from level_data import (ARCHIVIST_SHEETS, CAPTURE_EFFECT_ART, DOG_IDLE_SHEET,
                        DOG_RUN_SHEET, DOG_WALK_SHEET, LEVEL_CONFIGS)
from menus import (LEVEL_BACK_BUTTON, LEVEL_CRAWL_SHEET, LEVEL_NODE_ICONS, MAP_BG, PLAY_BUTTON,
                   SCARED_SHEET, STORY_PANELS, TITLE_BG)
from results_art import REFERENCE, logo_art

names = {
    assets.MAP, assets.PARKING, assets.PAGE, TITLE_BG, PLAY_BUTTON, SCARED_SHEET,
    MAP_BG, LEVEL_BACK_BUTTON, LEVEL_CRAWL_SHEET, LEVEL_NODE_ICONS,
    DOG_IDLE_SHEET, DOG_WALK_SHEET, DOG_RUN_SHEET, CAPTURE_EFFECT_ART, *ARCHIVIST_SHEETS,
    *(config.map_path for config in LEVEL_CONFIGS.values()),
    *(name for pair in assets.ROOM_DOORS.values() for name in pair),
    *(panel for panels in STORY_PANELS.values() for panel in panels),
    *(f"AUDIO/BGM/{track}" for track in (MENU_TRACK, GAMEPLAY_TRACK, CHASE_TRACK)),
    *(f"AUDIO/SFX/official/{cue}.wav" for cue in CUE_VOLUMES if cue != LEVEL_START),
    f"AUDIO/SFX/{LEVEL_START}.wav",
}
for directory in ("CAPTORS", "MAIN CHARACTER", "UI", "assets/ui"):
    names.update(path.relative_to(prototype).as_posix() for path in (prototype / directory).rglob("*.png"))
missing = sorted(name for name in names if not (prototype / name).is_file())
if missing:
    raise SystemExit("Missing required release assets:\n" + "\n".join(missing))

datas = [(str(prototype / name), str(Path(name).parent)) for name in sorted(names)]
pygame_home = Path(pg.__file__).parent
installer = distribution("pyinstaller")
installer_license = next(path for path in installer.files if path.name == "COPYING.txt")
datas += [
    (str(pygame_home / "freesansbold.ttf"), "pygame"),
    (str(pygame_home / "docs" / "generated" / "LGPL.txt"), "licenses"),
    (str(Path(sys.base_prefix) / "LICENSE.txt"), "licenses"),
    (str(installer.locate_file(installer_license)), "licenses"),
    (str(project / "docs" / "windows-release.md"), "licenses"),
]


def write_game_icon(filename):
    pg.font.init()
    logo = logo_art(pg.image.load(str(prototype / REFERENCE)))
    logo = logo.subsurface(logo.get_bounding_rect())
    sizes = (16, 32, 48, 64, 128, 256)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    directory = []
    images = []
    for size in sizes:
        background = pg.Surface((size, size), pg.SRCALPHA)
        target = logo.get_rect().fit(background.get_rect().inflate(-2, -2))
        target.center = background.get_rect().center
        background.blit(pg.transform.smoothscale(logo, target.size), target)
        png = BytesIO()
        pg.image.save(background, png, "icon.png")
        image = png.getvalue()
        directory.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset))
        images.append(image)
        offset += len(image)
    filename.write_bytes(b"".join((header, *directory, *images)))
    pg.font.quit()


icon_path = Path(workpath) / "game-bato.ico"
write_game_icon(icon_path)

analysis = Analysis([str(prototype / "main.py")], pathex=[str(prototype)], datas=datas)
archive = PYZ(analysis.pure)
exe = EXE(
    archive, analysis.scripts, analysis.binaries, analysis.datas, [],
    name=assets.GAME_TITLE, console=False, uac_admin=False, upx=False, icon=str(icon_path),
)
