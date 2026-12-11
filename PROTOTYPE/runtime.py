"""Writable Windows storage and startup logging for the packaged game."""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import warnings


def windows_data_directory():
    local_app_data = os.getenv("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "GAME BATO"


def default_save_path(source_root):
    original = source_root / "data"
    if sys.platform != "win32":
        return original / "progress.json"

    destination = windows_data_directory()
    if getattr(sys, "frozen", False):
        executable_folder = Path(sys.executable).resolve().parent
        if executable_folder.name.casefold() == "dist":
            original = executable_folder.parent / "PROTOTYPE" / "data"
    for name in ("progress.json", "audio.json"):
        migrate_save(original / name, destination / name)
    return destination / "progress.json"


def migrate_save(original, destination):
    if destination.exists() or not original.is_file():
        return
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
            temporary = Path(output.name)
            output.write(original.read_bytes())
        # Windows rename is atomic and leaves a concurrently created save intact.
        temporary.rename(destination)
    except FileExistsError:
        pass
    except OSError as error:
        warnings.warn(f"Could not migrate {original.name}: {error}", stacklevel=2)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def configure_frozen_logging():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = sys.stdout

    folder = windows_data_directory()
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "game-bato.log", maxBytes=512_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(handlers=[handler], level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    logging.captureWarnings(True)

    def log_error(error_type, error, traceback):
        logging.critical("Unhandled game error", exc_info=(error_type, error, traceback))

    sys.excepthook = log_error
    logging.info("Launching GAME BA'TO")
