from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .core import (
    MoveOperation,
    PreviewRow,
    RenamePlan,
    RowStatus,
    path_identity,
    plan_explicit_renames,
)

__all__ = [
    "HISTORY_VERSION",
    "HistoryBatch",
    "HistoryStore",
    "default_history_candidates",
    "default_history_path",
    "plan_undo",
]
HISTORY_VERSION = 1
DEFAULT_MAX_BATCHES = 20


def _application_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _dedupe_paths(paths: Sequence[Path]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = os.path.normcase(os.path.abspath(os.fspath(path)))
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def default_history_candidates() -> list[Path]:
    override = os.environ.get("BATCH_RENAMER_HISTORY")
    if override:
        return [Path(override)]
    candidates: list[Path] = []
    if os.name == "nt":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            candidates.append(Path(local_appdata) / "BatchRenamer" / "history.json")
        else:
            candidates.append(Path.home() / "AppData" / "Local" / "BatchRenamer" / "history.json")
        candidates.append(_application_dir() / ".batch-renamer-data" / "history.json")
        candidates.append(Path.home() / "Documents" / "BatchRenamer" / "history.json")
        roaming = os.environ.get("APPDATA")
        if roaming:
            candidates.append(Path(roaming) / "BatchRenamer" / "history.json")
        candidates.append(Path.home() / ".batch-renamer" / "history.json")
    else:
        state_home = os.environ.get("XDG_STATE_HOME")
        state_root = Path(state_home) if state_home else Path.home() / ".local" / "state"
        candidates.append(state_root / "batch-renamer" / "history.json")
        candidates.append(_application_dir() / ".batch-renamer-data" / "history.json")
        candidates.append(Path.home() / ".batch-renamer" / "history.json")
    return _dedupe_paths(candidates)


def _history_location_writable(candidate: Path) -> bool:
    directory = candidate.parent
    probe = directory / f".history-write-test-{os.getpid()}-{uuid.uuid4().hex}.tmp"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with probe.open("wb") as handle:
            handle.write(b"")
        return True
    except OSError:
        return False
    finally:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass


def default_history_path() -> Path:
    override = os.environ.get("BATCH_RENAMER_HISTORY")
    if override:
        return Path(override)
    candidates = default_history_candidates()
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    for candidate in candidates:
        if _history_location_writable(candidate):
            return candidate
    return candidates[0]


@dataclass(frozen=True, slots=True)
class HistoryBatch:
    created_at: str
    operations: tuple[MoveOperation, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "created_at": self.created_at,
            "operations": [
                {"source": str(operation.source), "target": str(operation.target)}
                for operation in self.operations
            ],
        }


def _parse_batch(raw: object) -> HistoryBatch | None:
    if not isinstance(raw, dict):
        return None
    created_at = raw.get("created_at")
    raw_operations = raw.get("operations")
    if not isinstance(created_at, str) or not isinstance(raw_operations, list):
        return None
    if not raw_operations:
        return None
    operations: list[MoveOperation] = []
    for item in raw_operations:
        if not isinstance(item, dict):
            return None
        source_text = item.get("source")
        target_text = item.get("target")
        if not isinstance(source_text, str) or not isinstance(target_text, str):
            return None
        source = Path(source_text)
        target = Path(target_text)
        if not source.is_absolute() or not target.is_absolute():
            return None
        if source.name == target.name:
            return None
        if path_identity(source.parent) != path_identity(target.parent):
            return None
        operations.append(MoveOperation(source=source, target=target))
    return HistoryBatch(created_at=created_at, operations=tuple(operations))


class HistoryStore:
    def __init__(
        self, path: Path | str | None = None, *, max_batches: int = DEFAULT_MAX_BATCHES
    ) -> None:
        if max_batches < 1:
            raise ValueError("max_batches 必须大于 0")
        self.path = Path(path) if path is not None else default_history_path()
        self.max_batches = max_batches
        self._batches: list[HistoryBatch] = self._load()

    @property
    def batches(self) -> tuple[HistoryBatch, ...]:
        return tuple(self._batches)

    def __len__(self) -> int:
        return len(self._batches)

    @property
    def can_undo(self) -> bool:
        return bool(self._batches)

    def peek(self) -> HistoryBatch | None:
        return self._batches[-1] if self._batches else None

    def push(
        self, operations: Sequence[MoveOperation], *, created_at: datetime | None = None
    ) -> HistoryBatch:
        ops = tuple(operations)
        if not ops:
            raise ValueError("没有可记录的重命名操作")
        timestamp = created_at or datetime.now().astimezone()
        batch = HistoryBatch(created_at=timestamp.isoformat(timespec="seconds"), operations=ops)
        self._batches.append(batch)
        if len(self._batches) > self.max_batches:
            self._batches = self._batches[-self.max_batches :]
        self._save()
        return batch

    def pop(self) -> HistoryBatch | None:
        if not self._batches:
            return None
        batch = self._batches.pop()
        self._save()
        return batch

    def _load(self) -> list[HistoryBatch]:
        try:
            raw_text = self.path.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            return []
        try:
            data = json.loads(raw_text)
        except (json.JSONDecodeError, ValueError):
            return []
        if not isinstance(data, dict) or data.get("version") != HISTORY_VERSION:
            return []
        raw_batches = data.get("batches")
        if not isinstance(raw_batches, list):
            return []
        batches: list[HistoryBatch] = []
        for item in raw_batches:
            batch = _parse_batch(item)
            if batch is not None:
                batches.append(batch)
        return batches[-self.max_batches :]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": HISTORY_VERSION,
            "batches": [batch.to_dict() for batch in self._batches],
        }
        fd, temp_name = tempfile.mkstemp(
            prefix=".history-", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise


def plan_undo(batch: HistoryBatch, *, case_insensitive: bool | None = None) -> RenamePlan:
    operations = batch.operations
    if not operations:
        return RenamePlan(rows=(), operations=())
    if any(
        path_identity(operation.source.parent) != path_identity(operation.target.parent)
        for operation in operations
    ):
        rows = tuple(
            PreviewRow(
                source=operation.target,
                target=None,
                new_name="",
                status=RowStatus.ERROR,
                message="撤销记录与当前路径不一致",
            )
            for operation in operations
        )
        return RenamePlan(rows=rows, operations=())
    pairs = [(operation.target, operation.source.name) for operation in operations]
    return plan_explicit_renames(pairs, case_insensitive=case_insensitive)
