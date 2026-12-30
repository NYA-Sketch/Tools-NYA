from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from batch_renamer.core import NameRule, RowStatus, plan_explicit_renames, plan_renames

NOW = datetime(2026, 12, 29, 21, 30, 0)
WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="Windows 文件系统语义")


def make_files(folder: Path, *names: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for name in names:
        path = folder / name
        path.write_text(f"content of {name}", encoding="utf-8")
        files.append(path)
    return files


def test_plan_simple_rename_and_does_not_touch_disk(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    before = {path.name: path.read_text(encoding="utf-8") for path in files}
    plan = plan_renames(files, NameRule(template="new_{n}{ext}", padding=2), now=NOW)
    assert plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.RENAME, RowStatus.RENAME]
    assert [row.new_name for row in plan.rows] == ["new_01.txt", "new_02.txt"]
    assert [op.source for op in plan.operations] == files
    assert [op.target.name for op in plan.operations] == ["new_01.txt", "new_02.txt"]
    assert {path.name: path.read_text(encoding="utf-8") for path in files} == before


def test_plan_unchanged_only_is_not_executable(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_renames(files, NameRule(), now=NOW)
    assert not plan.can_execute
    assert plan.operations == ()
    assert [row.status for row in plan.rows] == [RowStatus.UNCHANGED, RowStatus.UNCHANGED]
    assert not plan.has_problems


def test_unchanged_and_rename_can_coexist(tmp_path: Path) -> None:
    files = make_files(tmp_path, "keep.txt", "change.txt")
    plan = plan_renames(files, NameRule(find="change", replace="changed"), now=NOW)
    assert plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.UNCHANGED, RowStatus.RENAME]
    assert len(plan.operations) == 1
    assert plan.operations[0].target.name == "changed.txt"


def test_sequence_numbers_follow_row_order_even_for_unchanged_rows(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a_001.txt", "b.txt")
    rule = NameRule(find="_001", replace="", template="{name}_{n}{ext}", padding=3)
    plan = plan_renames(files, rule, now=NOW)
    assert plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.UNCHANGED, RowStatus.RENAME]
    assert plan.rows[1].new_name == "b_002.txt"


def test_sequence_uses_input_order_not_sorted_order(tmp_path: Path) -> None:
    files = make_files(tmp_path, "z.txt", "a.txt")
    plan = plan_renames(files, NameRule(template="{name}_{n}{ext}", padding=2), now=NOW)
    assert [row.new_name for row in plan.rows] == ["z_01.txt", "a_02.txt"]


def test_duplicate_targets_are_all_conflicts(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_renames(files, NameRule(template="same.txt"), now=NOW)
    assert not plan.can_execute
    assert plan.operations == ()
    assert [row.status for row in plan.rows] == [RowStatus.CONFLICT, RowStatus.CONFLICT]
    assert all("同一名称" in row.message for row in plan.rows)


def test_existing_target_is_conflict(tmp_path: Path) -> None:
    make_files(tmp_path, "existing.txt")
    files = make_files(tmp_path, "a.txt")
    plan = plan_renames(files, NameRule(template="existing.txt"), now=NOW)
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.CONFLICT
    assert "已存在" in plan.rows[0].message
    assert files[0].read_text(encoding="utf-8") == "content of a.txt"
    assert (tmp_path / "existing.txt").read_text(encoding="utf-8") == "content of existing.txt"


def test_existing_directory_as_target_is_conflict(tmp_path: Path) -> None:
    (tmp_path / "folder.txt").mkdir()
    files = make_files(tmp_path, "a.txt")
    plan = plan_renames(files, NameRule(template="folder.txt"), now=NOW)
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.CONFLICT


def test_non_adjacent_existing_target_conflict(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt")
    make_files(tmp_path, "taken.txt")
    plan = plan_renames(files, NameRule(template="taken{ext}"), now=NOW)
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.CONFLICT


def test_chain_rename_is_allowed(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_explicit_renames([(files[0], "b.txt"), (files[1], "c.txt")])
    assert plan.can_execute
    assert len(plan.operations) == 2
    assert [row.status for row in plan.rows] == [RowStatus.RENAME, RowStatus.RENAME]


def test_swap_is_allowed(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_explicit_renames([(files[0], "b.txt"), (files[1], "a.txt")])
    assert plan.can_execute
    assert [op.target.name for op in plan.operations] == ["b.txt", "a.txt"]


def test_three_way_cycle_is_allowed(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt", "c.txt")
    plan = plan_explicit_renames([(files[0], "b.txt"), (files[1], "c.txt"), (files[2], "a.txt")])
    assert plan.can_execute
    assert len(plan.operations) == 3


def test_unchanged_source_blocks_another_files_target(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_explicit_renames([(files[0], "a.txt"), (files[1], "a.txt")])
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.UNCHANGED
    assert plan.rows[1].status is RowStatus.CONFLICT
    assert "已存在" in plan.rows[1].message


def test_duplicate_sources_are_errors(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt")
    plan = plan_explicit_renames([(files[0], "x.txt"), (files[0], "y.txt")])
    assert not plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.ERROR, RowStatus.ERROR]
    assert all("重复文件" in row.message for row in plan.rows)


def test_missing_source_is_error_but_other_rows_still_shown(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt")
    missing = tmp_path / "gone.txt"
    plan = plan_renames([missing, *files], NameRule(template="new_{n}{ext}"), now=NOW)
    assert not plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.ERROR, RowStatus.RENAME]
    assert "不存在" in plan.rows[0].message


def test_directory_as_source_is_error(tmp_path: Path) -> None:
    folder = tmp_path / "dir.txt"
    folder.mkdir()
    plan = plan_renames([folder], NameRule(template="new{ext}"), now=NOW)
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.ERROR
    assert "不是普通文件" in plan.rows[0].message


def test_rule_error_produces_error_rows_for_existing_files(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_renames(files, NameRule(step=0), now=NOW)
    assert not plan.can_execute
    assert len(plan.rows) == 2
    assert all(row.status is RowStatus.ERROR for row in plan.rows)


def test_error_plan_with_no_files_is_empty(tmp_path: Path) -> None:
    plan = plan_renames([], NameRule(step=0), now=NOW)
    assert plan.rows == ()
    assert plan.operations == ()
    assert not plan.can_execute


@WINDOWS_ONLY
def test_case_only_rename_is_allowed(tmp_path: Path) -> None:
    files = make_files(tmp_path, "photo.txt")
    plan = plan_explicit_renames([(files[0], "Photo.txt")])
    assert plan.can_execute
    assert plan.rows[0].status is RowStatus.RENAME
    assert plan.operations[0].target.name == "Photo.txt"


@WINDOWS_ONLY
def test_case_insensitive_duplicate_targets_conflict(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt", "b.txt")
    plan = plan_explicit_renames(
        [(files[0], "Same.txt"), (files[1], "same.txt")], case_insensitive=True
    )
    assert not plan.can_execute
    assert [row.status for row in plan.rows] == [RowStatus.CONFLICT, RowStatus.CONFLICT]


@WINDOWS_ONLY
def test_case_insensitive_existing_target_conflict(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.txt")
    make_files(tmp_path, "Existing.txt")
    plan = plan_explicit_renames([(files[0], "existing.txt")], case_insensitive=True)
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.CONFLICT


@WINDOWS_ONLY
def test_unchanged_source_blocks_case_variant_target(tmp_path: Path) -> None:
    files = make_files(tmp_path, "Keep.txt", "b.txt")
    plan = plan_explicit_renames([(files[0], "Keep.txt"), (files[1], "keep.txt")])
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.UNCHANGED
    assert plan.rows[1].status is RowStatus.CONFLICT


@WINDOWS_ONLY
def test_case_only_rename_does_not_count_as_unchanged(tmp_path: Path) -> None:
    files = make_files(tmp_path, "a.TXT")
    plan = plan_explicit_renames([(files[0], "A.txt")])
    assert plan.can_execute
    assert plan.rows[0].status is RowStatus.RENAME


def test_plan_rejects_relative_paths_by_absolutizing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    make_files(tmp_path, "a.txt")
    plan = plan_explicit_renames([(Path("a.txt"), "b.txt")])
    assert plan.operations[0].source.is_absolute()
    assert plan.operations[0].target.is_absolute()
    assert plan.operations[0].target.name == "b.txt"
