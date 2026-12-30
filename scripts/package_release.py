from __future__ import annotations

import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from batch_renamer import __version__

DIST_DIR = ROOT / "dist" / "BatchRenamer"
DIST_EXE = DIST_DIR / "BatchRenamer.exe"
RELEASE_DIR = ROOT / "release"
PORTABLE_FOLDER_NAME = f"BatchRenamer-v{__version__}-windows-x64"
SOURCE_ZIP_EXCLUDE_DIRS = {
    ".batch-renamer-data",
    ".build-tmp",
    ".git",
    ".idea",
    ".mypy_cache",
    ".pytest_cache",
    ".pytest-tmp",
    ".ruff_cache",
    ".run-tmp",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "env",
    "htmlcov",
    "release",
    "venv",
}
SOURCE_ZIP_EXCLUDE_FILES = {".coverage", ".DS_Store", "Thumbs.db"}
SOURCE_ZIP_EXCLUDE_SUFFIXES = {".log", ".pyc", ".pyo", ".tmp"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_portable_folder(folder: Path) -> None:
    if not DIST_EXE.exists():
        raise FileNotFoundError(f"缺少构建产物：{DIST_EXE}")
    usage = ROOT / "docs" / "使用说明.txt"
    license_file = ROOT / "LICENSE"
    for required in (usage, license_file):
        if not required.exists():
            raise FileNotFoundError(f"缺少发布所需文件：{required}")
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(DIST_DIR, folder)
    shutil.copy2(usage, folder / usage.name)
    shutil.copy2(license_file, folder / license_file.name)


def build_portable_zip(target: Path, folder: Path | None = None) -> None:
    if folder is None:
        folder = RELEASE_DIR / PORTABLE_FOLDER_NAME
    required_files = (
        folder / "BatchRenamer.exe",
        folder / "_internal",
        folder / "使用说明.txt",
        folder / "LICENSE",
    )
    for required in required_files:
        if not required.exists():
            raise FileNotFoundError(f"缺少发布所需文件：{required}")
    prefix = folder.name
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            archive.write(path, f"{prefix}/{path.relative_to(folder).as_posix()}")


def _is_source_file(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(
        part in SOURCE_ZIP_EXCLUDE_DIRS or part.startswith("pytest-of-")
        for part in relative.parts[:-1]
    ):
        return False
    if path.name in SOURCE_ZIP_EXCLUDE_FILES:
        return False
    if path.suffix.lower() in SOURCE_ZIP_EXCLUDE_SUFFIXES:
        return False
    return True


def build_source_zip(target: Path) -> None:
    prefix = f"batch-renamer-v{__version__}"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file() or not _is_source_file(path):
                continue
            archive.write(path, f"{prefix}/{path.relative_to(ROOT).as_posix()}")


def main() -> int:
    if not DIST_EXE.exists():
        print(f"找不到构建产物：{DIST_EXE}。请先运行 scripts/build.ps1。", file=sys.stderr)
        return 1
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    portable_folder = RELEASE_DIR / PORTABLE_FOLDER_NAME
    prepare_portable_folder(portable_folder)
    portable_zip = RELEASE_DIR / f"{PORTABLE_FOLDER_NAME}.zip"
    source_zip = RELEASE_DIR / f"batch-renamer-v{__version__}-source.zip"
    build_portable_zip(portable_zip, portable_folder)
    build_source_zip(source_zip)
    release_notes = ROOT / "docs" / f"GITHUB_RELEASE_v{__version__}.md"
    if release_notes.exists():
        shutil.copy2(release_notes, RELEASE_DIR / "GITHUB_RELEASE.md")
    hash_targets = [portable_zip, source_zip]
    checksum_lines = [f"{sha256_file(path)}  {path.name}" for path in hash_targets]
    (RELEASE_DIR / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    print("发布文件已生成：")
    for path in [portable_folder, portable_zip, source_zip, RELEASE_DIR / "SHA256SUMS.txt"]:
        if path.is_dir():
            print(f"  {path.name}/")
        else:
            print(f"  {path.name}  ({path.stat().st_size / 1024 / 1024:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
