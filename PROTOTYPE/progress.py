"""Read and update locally saved mission records and unlocks."""
from dataclasses import dataclass, replace
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import warnings

from level_data import ARCHIVE_PAGES, PARKING_PAGES, PAGES


@dataclass(frozen=True)
class LevelProgress:
    completed: bool = False
    perfect: bool = False
    best_score: int = 0
    best_completion_time: float | None = None
    highest_document_count: int = 0
    parking_completed: bool = False
    parking_highest_document_count: int = 0
    archive_completed: bool = False
    archive_highest_document_count: int = 0

    def record(self, result):
        if result.result_type is None:
            return self
        if result.level_id == "parking_lot":
            return replace(self, parking_completed=self.parking_completed or result.escaped,
                           parking_highest_document_count=max(self.parking_highest_document_count,
                                                              min(len(PARKING_PAGES), result.documents_collected)))
        if result.level_id == "records_archive":
            return replace(self, archive_completed=self.archive_completed or result.escaped,
                           archive_highest_document_count=max(self.archive_highest_document_count,
                                                              min(len(ARCHIVE_PAGES), result.documents_collected)))
        if result.level_id != "senate_hall":
            return self
        best_time = self.best_completion_time
        if result.escaped and result.elapsed_seconds is not None:
            best_time = result.elapsed_seconds if best_time is None else min(best_time, result.elapsed_seconds)
        return replace(self,
            completed=self.completed or result.escaped,
            perfect=self.perfect or result.perfect_result,
            best_score=max(self.best_score, result.qualification_score),
            best_completion_time=best_time,
            highest_document_count=max(self.highest_document_count, result.documents_collected),
        )


def read_progress(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return LevelProgress()
    if not isinstance(data, dict):
        return LevelProgress()

    completed = data.get("senate_hall_completed") is True
    # Older saves only recorded clears when all three qualifications passed.
    perfect = completed and data.get("senate_hall_perfect", True) is True
    score = valid_count(data.get("senate_hall_best_score"), 3)
    documents = valid_count(data.get("senate_hall_highest_document_count"), len(PAGES))
    time = data.get("senate_hall_best_completion_time")
    if not completed or type(time) not in (int, float) or not 0 <= time < float("inf"):
        time = None
    return LevelProgress(
        completed=completed,
        perfect=perfect,
        best_score=3 if perfect else score,
        best_completion_time=time,
        highest_document_count=len(PAGES) if perfect else documents,
        parking_completed=data.get("parking_lot_completed") is True,
        parking_highest_document_count=valid_count(data.get("parking_lot_highest_document_count"), len(PARKING_PAGES)),
        archive_completed=data.get("records_archive_completed") is True,
        archive_highest_document_count=valid_count(data.get("records_archive_highest_document_count"), len(ARCHIVE_PAGES)),
    )


def valid_count(value, maximum):
    return value if type(value) is int and 0 <= value <= maximum else 0


def write_progress(path, progress):
    saved = {
        "senate_hall_completed": progress.completed,
        "senate_hall_perfect": progress.perfect,
        "senate_hall_best_score": progress.best_score,
        "senate_hall_best_completion_time": progress.best_completion_time,
        "senate_hall_highest_document_count": progress.highest_document_count,
        "parking_lot": "unlocked" if progress.completed else "locked",
        "parking_lot_completed": progress.parking_completed,
        "parking_lot_highest_document_count": progress.parking_highest_document_count,
        "records_archive_completed": progress.archive_completed,
        "records_archive_highest_document_count": progress.archive_highest_document_count,
    }
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(saved, file)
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
