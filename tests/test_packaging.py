from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent


def load_packaging_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "batch_renamer_package_release", ROOT / "scripts" / "package_release.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 scripts/package_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_source_zip_contains_project_and_excludes_local_artifacts(tmp_path: Path) -> None:
    module = load_packaging_module()
    target = tmp_path / "source.zip"
    module.build_source_zip(target)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
    prefix = f"batch-renamer-v{module.__version__}/"
    assert names
    assert all(name.startswith(prefix) for name in names)
    relative_names = {name[len(prefix) :] for name in names}
    for required in (
        "README.md",
        "LICENSE",
        "main.py",
        "build.bat",
        "BatchRenamer.spec",
        "requirements-dev.txt",
        ".github/workflows/ci.yml",
        "batch_renamer/app.py",
        "docs/使用说明.txt",
        f"docs/GITHUB_RELEASE_v{module.__version__}.md",
        "docs/screenshots/preview.png",
        "tests/test_gui.py",
    ):
        assert required in relative_names, required
    excluded_dirs = {
        ".git",
        ".idea",
        ".venv",
        ".batch-renamer-data",
        ".build-tmp",
        ".pytest-tmp",
        ".pytest_cache",
        ".ruff_cache",
        ".run-tmp",
        "build",
        "dist",
        "release",
        "__pycache__",
    }
    for relative in relative_names:
        parts = relative.split("/")
        assert not any(part in excluded_dirs or part.startswith("pytest-of-") for part in parts), (
            relative
        )
        assert not relative.endswith((".pyc", ".pyo", ".tmp", ".exe", ".zip")), relative
        assert "history.json" not in relative


def test_portable_zip_contains_complete_onedir_layout(tmp_path: Path) -> None:
    module = load_packaging_module()
    folder_name = f"BatchRenamer-v{module.__version__}-windows-x64"
    folder = tmp_path / folder_name
    (folder / "_internal" / "assets").mkdir(parents=True)
    (folder / "BatchRenamer.exe").write_bytes(b"fake-exe-bytes")
    (folder / "_internal" / "base_library.zip").write_bytes(b"fake-library")
    (folder / "_internal" / "assets" / "logo.png").write_bytes(b"fake-logo")
    (folder / "使用说明.txt").write_text("批量重命名助手 使用说明", encoding="utf-8")
    (folder / "LICENSE").write_text("MIT License", encoding="utf-8")
    target = tmp_path / "portable.zip"
    module.build_portable_zip(target, folder)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        names = set(archive.namelist())
        assert names == {
            f"{folder_name}/BatchRenamer.exe",
            f"{folder_name}/LICENSE",
            f"{folder_name}/使用说明.txt",
            f"{folder_name}/_internal/base_library.zip",
            f"{folder_name}/_internal/assets/logo.png",
        }
        assert archive.read(f"{folder_name}/BatchRenamer.exe") == b"fake-exe-bytes"
        assert archive.read(f"{folder_name}/_internal/base_library.zip") == b"fake-library"
        assert "批量重命名助手" in archive.read(f"{folder_name}/使用说明.txt").decode("utf-8")


def test_portable_zip_requires_complete_folder(tmp_path: Path) -> None:
    module = load_packaging_module()
    folder = tmp_path / "incomplete"
    folder.mkdir()
    (folder / "BatchRenamer.exe").write_bytes(b"fake")
    try:
        module.build_portable_zip(tmp_path / "out.zip", folder)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("缺少 _internal/说明/License 时应拒绝打包")
