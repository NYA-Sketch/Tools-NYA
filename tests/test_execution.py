from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from batch_renamer.core import (
    MoveOperation,
    NameRule,
    RenameTransactionError,
    RollbackError,
    execute_operations,
    execute_plan,
    plan_explicit_renames,
    plan_renames,
)

NOW = datetime(2026, 12, 29, 21, 30, 0)
WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="Windows 文件系统语义")


def make_files(folder: Path, **contents: str) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}
    for name, content in contents.items():
        path = folder / name
        path.write_text(content, encoding="utf-8")
        result[name] = path
    return result


def snapshot(folder: Path) -> dict[str, str]:
    return {
        path.name: path.read_text(encoding="utf-8") for path in folder.iterdir() if path.is_file()
    }


def test_execute_simple_plan(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_renames(
        [files["a.txt"], files["b.txt"]], NameRule(template="renamed_{n}{ext}", padding=2), now=NOW
    )
    execute_plan(plan)
    assert snapshot(tmp_path) == {"renamed_01.txt": "A", "renamed_02.txt": "B"}
    assert not (tmp_path / "a.txt").exists()
    assert not any(path.name.endswith(".tmp") for path in tmp_path.iterdir())


def test_execute_swap_preserves_contents(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "b.txt"), (files["b.txt"], "a.txt")])
    execute_plan(plan)
    assert snapshot(tmp_path) == {"a.txt": "B", "b.txt": "A"}


def test_execute_three_way_cycle(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B", "c.txt": "C"})
    plan = plan_explicit_renames(
        [(files["a.txt"], "b.txt"), (files["b.txt"], "c.txt"), (files["c.txt"], "a.txt")]
    )
    execute_plan(plan)
    assert snapshot(tmp_path) == {"a.txt": "C", "b.txt": "A", "c.txt": "B"}


def test_execute_chain(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "b.txt"), (files["b.txt"], "c.txt")])
    execute_plan(plan)
    assert snapshot(tmp_path) == {"b.txt": "A", "c.txt": "B"}


@WINDOWS_ONLY
def test_execute_case_only_rename(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"photo.txt": "P"})
    plan = plan_explicit_renames([(files["photo.txt"], "Photo.txt")])
    execute_plan(plan)
    assert sorted(os.listdir(tmp_path)) == ["Photo.txt"]
    assert (tmp_path / "Photo.txt").read_text(encoding="utf-8") == "P"


def test_execute_empty_operations_is_noop(tmp_path: Path) -> None:
    execute_operations([])
    assert list(tmp_path.iterdir()) == []


def test_execute_problem_plan_is_rejected(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "existing.txt": "E"})
    plan = plan_explicit_renames([(files["a.txt"], "existing.txt")])
    with pytest.raises(ValueError):
        execute_plan(plan)
    assert snapshot(tmp_path) == {"a.txt": "A", "existing.txt": "E"}


def test_rollback_when_second_source_cannot_move(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "x.txt"), (files["b.txt"], "y.txt")])
    calls = 0

    def flaky_rename(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("模拟第二阶段前的失败")
        os.rename(source, target)

    with pytest.raises(RenameTransactionError) as info:
        execute_operations(plan.operations, rename_func=flaky_rename)
    assert "已自动恢复" in str(info.value)
    assert isinstance(info.value.cause, OSError)
    assert snapshot(tmp_path) == {"a.txt": "A", "b.txt": "B"}
    assert not any(path.name.startswith(".batch-renamer-") for path in tmp_path.iterdir())


def test_rollback_when_phase_two_fails(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "b.txt"), (files["b.txt"], "a.txt")])
    calls: list[tuple[str, str]] = []

    def flaky_rename(source: Path, target: Path) -> None:
        calls.append((Path(source).name, Path(target).name))
        if len(calls) == 4:
            raise OSError("模拟第二阶段失败")
        os.rename(source, target)

    with pytest.raises(RenameTransactionError) as info:
        execute_operations(plan.operations, rename_func=flaky_rename)
    assert "已自动恢复" in str(info.value)
    assert snapshot(tmp_path) == {"a.txt": "A", "b.txt": "B"}
    assert len(calls) == 7
    assert not any(path.name.startswith(".batch-renamer-") for path in tmp_path.iterdir())


def test_external_target_created_before_phase_two_is_not_overwritten(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A"})
    plan = plan_explicit_renames([(files["a.txt"], "x.txt")])
    external = tmp_path / "x.txt"
    calls = 0

    def racing_rename(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            external.write_text("EXTERNAL", encoding="utf-8")
        os.rename(source, target)

    with pytest.raises(RenameTransactionError) as info:
        execute_operations(plan.operations, rename_func=racing_rename)
    assert "已自动恢复" in str(info.value)
    assert snapshot(tmp_path) == {"a.txt": "A", "x.txt": "EXTERNAL"}
    assert external.read_text(encoding="utf-8") == "EXTERNAL"


def test_rollback_failure_is_reported_with_locations(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "b.txt"), (files["b.txt"], "a.txt")])
    calls = 0

    def doubly_flaky_rename(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls in (3, 5):
            raise OSError(f"模拟失败 #{calls}")
        os.rename(source, target)

    with pytest.raises(RollbackError) as info:
        execute_operations(plan.operations, rename_func=doubly_flaky_rename)
    assert isinstance(info.value, RenameTransactionError)
    assert info.value.cause is not None
    assert len(info.value.failures) == 1
    assert "a.txt" in info.value.failures[0]
    assert "临时路径" in info.value.failures[0]
    assert ".batch-renamer-" in info.value.failures[0]
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "B"
    assert not (tmp_path / "a.txt").exists()
    leftover = [
        path
        for path in tmp_path.iterdir()
        if path.name.startswith(".batch-renamer-") and path.name.endswith(".tmp")
    ]
    assert len(leftover) == 1
    assert leftover[0].read_text(encoding="utf-8") == "A"


def test_custom_temp_names_are_used(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A"})
    plan = plan_explicit_renames([(files["a.txt"], "b.txt")])
    counter = 0

    def temp_factory(directory: Path) -> Path:
        nonlocal counter
        counter += 1
        return directory / f"custom-{counter}.tmp"

    execute_operations(plan.operations, temp_name_factory=temp_factory)
    assert counter == 1
    assert snapshot(tmp_path) == {"b.txt": "A"}


def test_duplicate_operation_validation_fails_before_changes(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A"})
    bad_ops = [
        MoveOperation(files["a.txt"], tmp_path / "x.txt"),
        MoveOperation(files["a.txt"], tmp_path / "y.txt"),
    ]
    with pytest.raises(ValueError):
        execute_operations(bad_ops)
    assert snapshot(tmp_path) == {"a.txt": "A"}


def test_validate_source_exists_before_changes(tmp_path: Path) -> None:
    missing = tmp_path / "missing.txt"
    ops = [MoveOperation(missing, tmp_path / "x.txt")]
    with pytest.raises(ValueError):
        execute_operations(ops)
    assert list(tmp_path.iterdir()) == []


def test_injected_temp_factory_failure_rolls_back(tmp_path: Path) -> None:
    files = make_files(tmp_path, **{"a.txt": "A", "b.txt": "B"})
    plan = plan_explicit_renames([(files["a.txt"], "x.txt"), (files["b.txt"], "y.txt")])
    counter = 0

    def failing_temp_factory(directory: Path) -> Path:
        nonlocal counter
        counter += 1
        if counter == 2:
            raise OSError("模拟临时文件分配失败")
        return directory / f".batch-renamer-test-{counter}.tmp"

    with pytest.raises(RenameTransactionError):
        execute_operations(plan.operations, temp_name_factory=failing_temp_factory)
    assert snapshot(tmp_path) == {"a.txt": "A", "b.txt": "B"}


def test_execute_with_default_temp_names_for_unicode_files(tmp_path: Path) -> None:
    folder = tmp_path / "旅行 照片"
    files = make_files(folder, **{"旧 文件.txt": "内容"})
    plan = plan_renames([files["旧 文件.txt"]], NameRule(template="新_{name}{ext}"), now=NOW)
    execute_plan(plan)
    assert (folder / "新_旧 文件.txt").read_text(encoding="utf-8") == "内容"
    assert not (folder / "旧 文件.txt").exists()
