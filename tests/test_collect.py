from __future__ import annotations

from pathlib import Path

import pytest

from batch_renamer.core import collect_files, natural_sort_key


def touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.fixture()
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    root.mkdir()
    for name in ["a10.txt", "a2.txt", "notes.md", ".gitignore", "file1.txt"]:
        touch(root / name)
    touch(root / ".git" / "config")
    touch(root / ".git" / "objects" / "ab" / "cdef")
    touch(root / ".hidden" / "inside.txt")
    touch(root / ".venv" / "Scripts" / "python.exe")
    touch(root / "node_modules" / "pkg" / "index.js")
    touch(root / "Node_Modules" / "pkg" / "index.js")
    touch(root / "venv" / "x.py")
    touch(root / "env" / "x.py")
    touch(root / "__pycache__" / "x.pyc")
    touch(root / "sub" / "b1.txt")
    touch(root / "sub" / "nested" / "b2.txt")
    touch(root / "sub" / ".hidden-sub" / "skip.txt")
    return root


def relative_paths(files: list[Path], root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in files]


def test_natural_sort_key_orders_numbers_naturally() -> None:
    names = ["file10.txt", "file2.txt", "file1.txt", "file02.txt", "file2b.txt"]
    assert sorted(names, key=natural_sort_key) == [
        "file1.txt",
        "file2.txt",
        "file02.txt",
        "file2b.txt",
        "file10.txt",
    ]


def test_natural_sort_key_is_case_insensitive() -> None:
    assert natural_sort_key("Alpha2") == natural_sort_key("alpha2")


def test_collect_non_recursive_only_direct_files_in_natural_order(tree: Path) -> None:
    files = collect_files(tree)
    assert relative_paths(files, tree) == [
        ".gitignore",
        "a2.txt",
        "a10.txt",
        "file1.txt",
        "notes.md",
    ]
    assert all(path.is_absolute() for path in files)


def test_collect_recursive_skips_hidden_and_dependency_directories(tree: Path) -> None:
    files = collect_files(tree, recursive=True)
    paths = relative_paths(files, tree)
    assert paths == [
        ".gitignore",
        "a2.txt",
        "a10.txt",
        "file1.txt",
        "notes.md",
        "sub/b1.txt",
        "sub/nested/b2.txt",
    ]
    assert all(not path.endswith(".pyc") for path in paths)


def test_collect_non_recursive_includes_hidden_root_files(tree: Path) -> None:
    paths = relative_paths(collect_files(tree, recursive=False), tree)
    assert ".gitignore" in paths


def test_collect_missing_folder_returns_empty(tmp_path: Path) -> None:
    assert collect_files(tmp_path / "does-not-exist", recursive=True) == []


def test_collect_file_path_returns_empty(tmp_path: Path) -> None:
    file = tmp_path / "not-a-folder.txt"
    touch(file)
    assert collect_files(file, recursive=True) == []


def test_collect_folder_with_only_skipped_subdirs(tmp_path: Path) -> None:
    root = tmp_path / "root"
    touch(root / ".git" / "config")
    touch(root / "node_modules" / "a.js")
    assert collect_files(root, recursive=True) == []


def test_collect_does_not_follow_directory_symlinks(tmp_path: Path) -> None:
    root = tmp_path / "root"
    target = tmp_path / "outside"
    touch(target / "inside.txt")
    touch(root / "visible.txt")
    link = root / "linked"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境无法创建目录符号链接")
    files = collect_files(root, recursive=True)
    assert relative_paths(files, root) == ["visible.txt"]
