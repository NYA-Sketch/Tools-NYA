from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from batch_renamer import history as history_module
from batch_renamer.core import (
    MoveOperation,
    NameRule,
    RowStatus,
    execute_plan,
    plan_explicit_renames,
    plan_renames,
)
from batch_renamer.history import (
    HISTORY_VERSION,
    HistoryBatch,
    HistoryStore,
    default_history_candidates,
    default_history_path,
    plan_undo,
)


def make_file(path: Path, content: str = "data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_push_peek_pop_and_persist(tmp_path: Path) -> None:
    history_file = tmp_path / "state" / "history.json"
    store = HistoryStore(history_file)
    ops = [
        MoveOperation(tmp_path / "a.txt", tmp_path / "b.txt"),
        MoveOperation(tmp_path / "c.txt", tmp_path / "d.txt"),
    ]
    batch = store.push(ops, created_at=datetime(2026, 12, 29, 21, 0, 0).astimezone())
    assert len(store) == 1
    assert store.can_undo
    assert store.peek() == batch
    assert history_file.exists()
    reloaded = HistoryStore(history_file)
    assert len(reloaded) == 1
    assert reloaded.peek() is not None
    assert reloaded.peek().operations == tuple(ops)
    assert reloaded.peek().created_at == batch.created_at
    assert reloaded.pop() == batch
    assert len(reloaded) == 0
    assert not reloaded.can_undo
    assert HistoryStore(history_file).peek() is None


def test_file_format_is_versioned_json(tmp_path: Path) -> None:
    history_file = tmp_path / "history.json"
    store = HistoryStore(history_file)
    store.push([MoveOperation(tmp_path / "旧.txt", tmp_path / "新.txt")])
    data = json.loads(history_file.read_text(encoding="utf-8"))
    assert data["version"] == HISTORY_VERSION
    assert len(data["batches"]) == 1
    assert data["batches"][0]["operations"][0]["source"] == str(tmp_path / "旧.txt")
    raw = history_file.read_text(encoding="utf-8")
    assert "旧.txt" in raw
    assert not list(history_file.parent.glob(".history-*.tmp"))


def test_max_batches_trims_oldest(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json", max_batches=2)
    for index in range(4):
        store.push([MoveOperation(tmp_path / f"a{index}.txt", tmp_path / f"b{index}.txt")])
    assert len(store) == 2
    assert store.batches[0].operations[0].source.name == "a2.txt"
    assert store.batches[1].operations[0].source.name == "a3.txt"
    reloaded = HistoryStore(tmp_path / "history.json", max_batches=2)
    assert len(reloaded) == 2


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "{}",
        '{"version": 999, "batches": []}',
        '{"version": 1, "batches": "oops"}',
        '{"version": 1, "batches": [{"created_at": 1, "operations": []}]}',
        (
            '{"version": 1, "batches": [{"created_at": "x", '
            '"operations": [{"source": "rel", "target": "C:/abs"}]}]}'
        ),
    ],
)
def test_corrupt_or_incompatible_history_is_ignored(tmp_path: Path, content: str) -> None:
    history_file = tmp_path / "history.json"
    history_file.write_text(content, encoding="utf-8")
    store = HistoryStore(history_file)
    assert len(store) == 0
    assert not store.can_undo


def test_invalid_batch_is_skipped_but_valid_ones_kept(tmp_path: Path) -> None:
    history_file = tmp_path / "history.json"
    valid_op = {"source": str(tmp_path / "a.txt"), "target": str(tmp_path / "b.txt")}
    payload = {
        "version": HISTORY_VERSION,
        "batches": [
            {"created_at": "2026-12-29T21:00:00+08:00", "operations": [valid_op]},
            {"created_at": "bad", "operations": []},
            {"created_at": "2026-12-29T21:01:00+08:00", "operations": "bad"},
        ],
    }
    history_file.write_text(json.dumps(payload), encoding="utf-8")
    store = HistoryStore(history_file)
    assert len(store) == 1
    assert store.peek().operations[0].source == tmp_path / "a.txt"


def test_push_empty_is_rejected(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json")
    with pytest.raises(ValueError):
        store.push([])
    assert len(store) == 0


def test_pop_empty_returns_none(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.json")
    assert store.pop() is None


def test_push_save_failure_keeps_batch_in_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = HistoryStore(tmp_path / "history.json")
    ops = [MoveOperation(tmp_path / "a.txt", tmp_path / "b.txt")]
    monkeypatch.setattr(store, "_save", lambda: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        store.push(ops)
    assert len(store) == 1
    assert store.peek().operations == tuple(ops)


def test_pop_save_failure_still_removes_batch_from_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = HistoryStore(tmp_path / "history.json")
    store.push([MoveOperation(tmp_path / "a.txt", tmp_path / "b.txt")])
    monkeypatch.setattr(store, "_save", lambda: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        store.pop()
    assert len(store) == 0


def test_default_history_path_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    custom = tmp_path / "custom" / "history.json"
    monkeypatch.setenv("BATCH_RENAMER_HISTORY", str(custom))
    assert default_history_path() == custom
    store = HistoryStore()
    assert store.path == custom


def test_default_history_path_uses_local_appdata_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BATCH_RENAMER_HISTORY", raising=False)
    if os.name != "nt":
        pytest.skip("Windows 专用路径规则")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert default_history_path() == tmp_path / "BatchRenamer" / "history.json"


def test_default_history_path_falls_back_when_localappdata_unwritable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if os.name != "nt":
        pytest.skip("Windows 专用路径规则")
    blocker = tmp_path / "not-a-directory.txt"
    blocker.write_text("block", encoding="utf-8")
    fallback_root = tmp_path / "portable-app"
    monkeypatch.delenv("BATCH_RENAMER_HISTORY", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(blocker))
    monkeypatch.setattr(history_module, "_application_dir", lambda: fallback_root)
    expected = fallback_root / ".batch-renamer-data" / "history.json"
    assert expected in default_history_candidates()
    assert default_history_path() == expected
    assert expected.parent.is_dir()
    assert not list(expected.parent.glob(".history-write-test-*"))


def test_history_store_uses_writable_fallback_without_explicit_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if os.name != "nt":
        pytest.skip("Windows 专用路径规则")
    blocker = tmp_path / "blocked-file.txt"
    blocker.write_text("block", encoding="utf-8")
    fallback_root = tmp_path / "portable-app"
    monkeypatch.delenv("BATCH_RENAMER_HISTORY", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(blocker))
    monkeypatch.setattr(history_module, "_application_dir", lambda: fallback_root)
    store = HistoryStore()
    expected = fallback_root / ".batch-renamer-data" / "history.json"
    assert store.path == expected
    ops = [MoveOperation(tmp_path / "旧.txt", tmp_path / "新.txt")]
    store.push(ops)
    assert expected.is_file()
    reloaded = HistoryStore()
    assert reloaded.path == expected
    assert reloaded.peek() is not None
    assert reloaded.peek().operations == tuple(ops)


def test_plan_undo_restores_names_after_real_rename(tmp_path: Path) -> None:
    files = [make_file(tmp_path / "a.txt", "A"), make_file(tmp_path / "b.txt", "B")]
    plan = plan_renames(files, NameRule(template="new_{n}{ext}", padding=2))
    execute_plan(plan)
    store = HistoryStore(tmp_path / "history.json")
    store.push(plan.operations)
    undo_plan = plan_undo(store.peek())
    assert undo_plan.can_execute
    assert [row.target.name for row in undo_plan.rows] == ["a.txt", "b.txt"]
    execute_plan(undo_plan)
    store.pop()
    assert sorted(path.name for path in tmp_path.glob("*.txt")) == ["a.txt", "b.txt"]
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "A"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "B"
    assert len(store) == 0


def test_plan_undo_restores_swapped_names(tmp_path: Path) -> None:
    files = {
        "a.txt": make_file(tmp_path / "a.txt", "A"),
        "b.txt": make_file(tmp_path / "b.txt", "B"),
    }
    plan = plan_explicit_renames([(files["a.txt"], "b.txt"), (files["b.txt"], "a.txt")])
    execute_plan(plan)
    batch = HistoryBatch(created_at="2026-12-29T21:00:00+08:00", operations=plan.operations)
    undo_plan = plan_undo(batch)
    assert undo_plan.can_execute
    execute_plan(undo_plan)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "A"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "B"


def test_plan_undo_detects_missing_target(tmp_path: Path) -> None:
    file = make_file(tmp_path / "a.txt", "A")
    plan = plan_explicit_renames([(file, "b.txt")])
    execute_plan(plan)
    batch = HistoryBatch(created_at="x", operations=plan.operations)
    os.rename(tmp_path / "b.txt", tmp_path / "elsewhere.txt")
    undo_plan = plan_undo(batch)
    assert not undo_plan.can_execute
    assert undo_plan.rows[0].status is RowStatus.ERROR
    assert "不存在" in undo_plan.rows[0].message
    assert (tmp_path / "elsewhere.txt").exists()


def test_plan_undo_detects_occupied_original_name(tmp_path: Path) -> None:
    file = make_file(tmp_path / "a.txt", "A")
    plan = plan_explicit_renames([(file, "b.txt")])
    execute_plan(plan)
    batch = HistoryBatch(created_at="x", operations=plan.operations)
    make_file(tmp_path / "a.txt", "NEW")
    undo_plan = plan_undo(batch)
    assert not undo_plan.can_execute
    assert undo_plan.rows[0].status is RowStatus.CONFLICT
    with pytest.raises(ValueError):
        execute_plan(undo_plan)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "NEW"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "A"


def test_plan_undo_rejects_history_with_different_parents(tmp_path: Path) -> None:
    source = tmp_path / "one" / "a.txt"
    target = tmp_path / "two" / "b.txt"
    batch = HistoryBatch(created_at="x", operations=(MoveOperation(source, target),))
    undo_plan = plan_undo(batch)
    assert not undo_plan.can_execute
    assert undo_plan.rows[0].status is RowStatus.ERROR
    assert "不一致" in undo_plan.rows[0].message


def test_plan_undo_empty_batch_is_not_executable(tmp_path: Path) -> None:
    batch = HistoryBatch(created_at="x", operations=())
    undo_plan = plan_undo(batch)
    assert not undo_plan.can_execute
    assert undo_plan.rows == ()


def test_undo_failure_leaves_files_untouched_and_history_intact(tmp_path: Path) -> None:
    file = make_file(tmp_path / "a.txt", "A")
    plan = plan_explicit_renames([(file, "b.txt")])
    execute_plan(plan)
    store = HistoryStore(tmp_path / "history.json")
    store.push(plan.operations)
    make_file(tmp_path / "a.txt", "OCCUPIED")
    undo_plan = plan_undo(store.peek())
    with pytest.raises(ValueError):
        execute_plan(undo_plan)
    assert len(store) == 1
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "OCCUPIED"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "A"
