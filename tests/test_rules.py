from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from batch_renamer.core import NameRule, RowStatus, plan_renames, validate_windows_filename

NOW = datetime(2026, 12, 29, 21, 30, 0)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("photo.jpg", "photo.jpg"),
        ("my.long.name.tar.gz", "my.long.name.tar.gz"),
        (".gitignore", ".gitignore"),
        ("没有扩展名", "没有扩展名"),
    ],
)
def test_default_template_preserves_filename(source: str, expected: str) -> None:
    rule = NameRule()
    assert rule.new_name(Path("C:/files") / source, 1, NOW) == expected


def test_find_replace_only_touches_stem() -> None:
    rule = NameRule(find="old", replace="new")
    result = rule.new_name(Path("C:/files/old_old.JPG"), 1, NOW)
    assert result == "new_new.JPG"


def test_find_replace_then_template() -> None:
    rule = NameRule(find="IMG_", replace="", template="旅行_{name}_{n}{ext}", start=1, padding=3)
    assert rule.new_name(Path("C:/files/IMG_20260101.jpg"), 1, NOW) == "旅行_20260101_001.jpg"


def test_regex_replacement_with_groups() -> None:
    rule = NameRule(
        find="^(\\d{4})-(\\d{2})-(\\d{2})_(.+)$",
        replace="\\2\\3\\1_\\4",
        use_regex=True,
        template="{name}{ext}",
    )
    name = rule.new_name(Path("C:/files/2026-12-29_trip.jpg"), 1, NOW)
    assert name == "12292026_trip.jpg"


def test_regex_case_insensitive() -> None:
    rule = NameRule(find="img", replace="photo", use_regex=True, case_sensitive=False)
    assert rule.new_name(Path("C:/files/IMG_001.JPG"), 1, NOW) == "photo_001.JPG"


def test_literal_replacement_does_not_expand_backreferences() -> None:
    rule = NameRule(find="img", replace="\\1", use_regex=False, case_sensitive=False)
    assert rule.new_name(Path("C:/files/IMG.txt"), 1, NOW) == "\\1.txt"


def test_invalid_regex_is_reported_for_every_row(tmp_path: Path) -> None:
    files = [tmp_path / "a.txt", tmp_path / "b.txt"]
    for file in files:
        file.write_text("x", encoding="utf-8")
    rule = NameRule(find="(", use_regex=True)
    plan = plan_renames(files, rule)
    assert plan.operations == ()
    assert not plan.can_execute
    assert len(plan.problems) == 2
    assert all(row.status is RowStatus.ERROR for row in plan.rows)
    assert all("正则" in row.message for row in plan.rows)


def test_invalid_regex_replacement_group_is_reported(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    rule = NameRule(find="(a)", replace="\\2", use_regex=True)
    plan = plan_renames([file], rule)
    assert not plan.can_execute
    assert "正则" in plan.rows[0].message


def test_all_placeholders() -> None:
    rule = NameRule(template="{parent}_{name}_{n}_{date}{ext}", start=7, step=2, padding=3)
    source = Path("C:/files/旅行/alpha.TXT")
    assert rule.new_name(source, 7, NOW) == "旅行_alpha_007_2026-12-29.TXT"


def test_sequence_uses_start_step_and_padding(tmp_path: Path) -> None:
    files = [tmp_path / "a.txt", tmp_path / "b.txt", tmp_path / "c.txt"]
    for file in files:
        file.write_text("x", encoding="utf-8")
    rule = NameRule(template="item_{n}{ext}", start=10, step=5, padding=4)
    plan = plan_renames(files, rule, now=NOW)
    assert [row.new_name for row in plan.rows] == [
        "item_0010.txt",
        "item_0015.txt",
        "item_0020.txt",
    ]


def test_sequence_format_spec_overrides_padding() -> None:
    rule = NameRule(template="{name}_{n:04d}_{n:02d}{ext}", padding=2)
    name = rule.new_name(Path("C:/files/a.txt"), 7, NOW)
    assert name == "a_0007_07.txt"


def test_negative_step_and_negative_number() -> None:
    rule = NameRule(template="{name}_{n}{ext}", start=3, step=-2, padding=3)
    assert rule.new_name(Path("C:/files/a.txt"), 3, NOW) == "a_003.txt"
    assert rule.new_name(Path("C:/files/a.txt"), 1, NOW) == "a_001.txt"
    assert rule.new_name(Path("C:/files/a.txt"), -1, NOW) == "a_-01.txt"


def test_escaped_braces_are_literal() -> None:
    rule = NameRule(template="{{batch}}_{name}{ext}")
    assert rule.new_name(Path("C:/files/a.txt"), 1, NOW) == "{batch}_a.txt"


def test_template_without_extension_drops_it() -> None:
    rule = NameRule(template="{name}_{n}")
    assert rule.new_name(Path("C:/files/photo.jpg"), 1, NOW) == "photo_001"


def test_multi_suffix_uses_last_suffix_as_extension() -> None:
    rule = NameRule(template="{name}_{n}{ext}", padding=3)
    assert rule.new_name(Path("C:/files/archive.tar.gz"), 1, NOW) == "archive.tar_001.gz"


def test_dotfile_keeps_leading_dot_in_stem() -> None:
    rule = NameRule(template="{name}_{n}{ext}", padding=3)
    assert rule.new_name(Path("C:/files/.env"), 1, NOW) == ".env_001"
    assert rule.new_name(Path("C:/files/.env.local"), 1, NOW) == ".env_001.local"


def test_unknown_placeholder_produces_error_rows(tmp_path: Path) -> None:
    files = [tmp_path / "a.txt", tmp_path / "b.txt"]
    for file in files:
        file.write_text("x", encoding="utf-8")
    plan = plan_renames(files, NameRule(template="{who}{ext}"))
    assert not plan.can_execute
    assert len(plan.problems) == 2
    assert all("未知占位符" in row.message for row in plan.rows)


@pytest.mark.parametrize("template", ["{name", "name}", "{name.__class__}", "{name!r}"])
def test_malformed_or_unsafe_template_is_rejected(template: str, tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template=template))
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.ERROR


def test_empty_template_is_rejected(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template=""))
    assert not plan.can_execute
    assert "模板不能为空" in plan.rows[0].message


def test_nested_format_spec_is_rejected(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template="{n:{name}}"))
    assert not plan.can_execute
    assert "嵌套" in plan.rows[0].message


def test_zero_step_is_rejected(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(step=0))
    assert not plan.can_execute
    assert "步长" in plan.rows[0].message


@pytest.mark.parametrize("padding", [0, 13, -1])
def test_invalid_padding_is_rejected(padding: int, tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(padding=padding))
    assert not plan.can_execute
    assert "位数" in plan.rows[0].message


def test_invalid_generated_filename_is_error_row(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template="bad?name{ext}"))
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.ERROR
    assert "不能包含" in plan.rows[0].message


def test_template_with_separator_is_error_row(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template="sub/{name}{ext}"))
    assert not plan.can_execute
    assert plan.rows[0].status is RowStatus.ERROR


def test_reserved_device_name_is_error_row(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    plan = plan_renames([file], NameRule(template="CON{ext}"))
    assert not plan.can_execute
    assert "保留设备名" in plan.rows[0].message


@pytest.mark.parametrize(
    ("name", "valid"),
    [
        ("normal.txt", True),
        ("带空格 的文件.txt", True),
        (".gitignore", True),
        ("a" * 255, True),
        ("a" * 256, False),
        ("", False),
        (".", False),
        ("..", False),
        ("CON", False),
        ("con.txt", False),
        ("COM1.log", False),
        ("LPT9", False),
        ("NUL.txt", False),
        ("COM¹.txt", False),
        ("CONIN$.txt", False),
        ("trailing.", False),
        ("trailing ", False),
        ('bad"name.txt', False),
        ("bad*name.txt", False),
        ("bad<name.txt", False),
        ("bad>name.txt", False),
        ("bad?name.txt", False),
        ("bad|name.txt", False),
        ("bad:name.txt", False),
        ("bad\\name.txt", False),
        ("bad/name.txt", False),
        ("bad\nname.txt", False),
        ("bad\x00name.txt", False),
    ],
)
def test_validate_windows_filename(name: str, valid: bool) -> None:
    assert (validate_windows_filename(name) is None) is valid
