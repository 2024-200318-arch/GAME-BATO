"""Immutable qualification data recorded when an attempt ends."""
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
import math

PERFECT_TIME_LIMIT = 30.0


class ResultType(Enum):
    PERFECT = "perfect"
    SUCCESS = "success"
    FAILED = "failed"


def freeze_ids(ids):
    if isinstance(ids, (set, frozenset, list, tuple)) and all(
        isinstance(item, str) and item.strip() for item in ids
    ):
        return frozenset(ids)
    return None


@dataclass(frozen=True)
class LevelResult:
    level_id: str
    elapsed_seconds: float | None
    collected_document_ids: frozenset[str] | None
    required_document_ids: frozenset[str] | None
    player_was_caught: bool | None

    def __post_init__(self):
        elapsed = self.elapsed_seconds
        if type(elapsed) not in (int, float) or elapsed < 0 or not math.isfinite(elapsed):
            object.__setattr__(self, "elapsed_seconds", None)
        for name in ("collected_document_ids", "required_document_ids"):
            object.__setattr__(self, name, freeze_ids(getattr(self, name)))

    @property
    def documents_collected(self):
        return len((self.collected_document_ids or frozenset()) & (self.required_document_ids or frozenset()))

    @property
    def documents_required(self):
        return len(self.required_document_ids or ())

    @property
    def escaped(self):
        return self.player_was_caught is False

    @property
    def captured(self):
        return self.player_was_caught is True

    @property
    def guard_task_completed(self):
        return self.escaped

    @property
    def time_task_completed(self):
        return self.elapsed_seconds is not None and self.elapsed_seconds < PERFECT_TIME_LIMIT

    @property
    def document_task_completed(self):
        return (bool(self.required_document_ids) and self.collected_document_ids is not None
                and self.documents_collected == self.documents_required)

    @property
    def qualifications(self):
        return self.guard_task_completed, self.time_task_completed, self.document_task_completed

    @property
    def qualification_score(self):
        return sum(self.qualifications)

    @property
    def perfect_result(self):
        return all(self.qualifications)

    @property
    def result_type(self):
        if self.escaped:
            return ResultType.PERFECT if self.perfect_result else ResultType.SUCCESS
        if self.captured:
            return ResultType.FAILED
        return None

    @property
    def formatted_time(self):
        if self.elapsed_seconds is None:
            return "—"
        minutes, seconds = divmod(int(self.elapsed_seconds), 60)
        return f"{minutes:02d}:{seconds:02d}"

    @property
    def precise_time(self):
        if self.elapsed_seconds is None:
            return self.formatted_time
        hundredths = int(Decimal(str(self.elapsed_seconds)) * 100) % 100
        return f"{self.formatted_time}.{hundredths:02d}"

    @property
    def formatted_documents(self):
        if self.collected_document_ids is None or not self.required_document_ids:
            return "—"
        return f"{self.documents_collected}/{self.documents_required}"
