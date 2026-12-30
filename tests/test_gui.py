from __future__ import annotations

import gc
import time
import tkinter as tk
from pathlib import Path

import pytest

from batch_renamer import app as app_module
from batch_renamer.app import BatchRenamerApp
from batch_renamer.core import RenameTransactionError, RowStatus


def make_files(folder: Path, *names: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for name in names:
        path = folder / name
        path.write_text(f"content:{name}", encoding="utf-8")
        files.append(path)
    return files


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    state: dict[str, object] = {
        "answer": True,
        "askyesno": [],
        "showerror": [],
        "showwarning": [],
        "showinfo": [],
    }

    def askyesno(title: str, message: str, **_options: object) -> bool:
        state["askyesno"].append((title, message))
        return bool(state["answer"])

    def make_recorder(name: str):

        def record(title: str, message: str, **_options: object) -> str:
            state[name].append((title, message))
            return "ok"

        return record

    monkeypatch.setattr(app_module.messagebox, "askyesno", askyesno)
    for name in ("showerror", "showwarning", "showinfo"):
        monkeypatch.setattr(app_module.messagebox, name, make_recorder(name))
    return state


def create_app(history_path: Path) -> BatchRenamerApp:
    gc.collect()
    try:
        application = BatchRenamerApp(history_path=history_path)
    except tk.TclError as exc:
        pytest.skip(f"当前环境无法创建 Tk 窗口：{exc}")
    application.withdraw()
    application.update_idletasks()
    return application


@pytest.fixture
def app(tmp_path: Path, dialogs: dict[str, object]) -> BatchRenamerApp:
    application = create_app(tmp_path / "state" / "history.json")
    yield application
    try:
        application._on_close()
    except tk.TclError:
        pass
    gc.collect()


def test_initial_state(app: BatchRenamerApp) -> None:
    assert app.summary_var.get() == "请先添加要重命名的文件。"
    assert app.tree.get_children() == ()
    assert app.rename_btn.instate(["disabled"])
    assert app.undo_btn.instate(["disabled"])
    assert app.remove_btn.instate(["disabled"])
    assert app.clear_btn.instate(["disabled"])
    assert app.count_var.get() == "已选择 0 个文件"
    assert app.detail_var.get() == app_module.DEFAULT_DETAIL


def test_add_files_shows_preview_and_enables_rename(app: BatchRenamerApp, tmp_path: Path) -> None:
    files = make_files(tmp_path / "files", "alpha.txt", "beta.txt", "gamma.txt")
    app._append_paths(files)
    app.update_idletasks()
    assert app.count_var.get() == "已选择 3 个文件"
    assert len(app.tree.get_children()) == 3
    assert app._preview is not None
    assert all(row.status is RowStatus.UNCHANGED for row in app._preview.rows)
    assert app.rename_btn.instate(["disabled"])
    assert not app.clear_btn.instate(["disabled"])
    assert "名称均保持不变" in app.summary_var.get()
    assert not app._empty_overlay.winfo_manager()
    app.template_var.set("renamed_{n}{ext}")
    app._refresh_preview()
    assert app._preview is not None and app._preview.can_execute
    assert [row.new_name for row in app._preview.rows] == [
        "renamed_001.txt",
        "renamed_002.txt",
        "renamed_003.txt",
    ]
    assert not app.rename_btn.instate(["disabled"])
    assert "将重命名 3 个" in app.summary_var.get()
    first_row = app.tree.item("0", "values")
    assert first_row[0] == "待重命名"
    assert first_row[1] == "alpha.txt"
    assert first_row[2] == "renamed_001.txt"


def test_rule_change_auto_refreshes_preview_after_debounce(
    app: BatchRenamerApp, tmp_path: Path
) -> None:
    files = make_files(tmp_path / "files", "one.txt", "two.txt")
    app._append_paths(files)
    app.template_var.set("auto_{n}{ext}")
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        app.update()
        if (
            app._preview is not None
            and app._preview.can_execute
            and (app._preview.rows[0].new_name == "auto_001.txt")
        ):
            break
        time.sleep(0.03)
    assert app._preview is not None
    assert app._preview.can_execute
    assert app.tree.item("0", "values")[2] == "auto_001.txt"
    assert not app.rename_btn.instate(["disabled"])


def test_conflict_preview_is_highlighted_and_disables_rename(
    app: BatchRenamerApp, tmp_path: Path
) -> None:
    files = make_files(tmp_path / "files", "a.txt", "b.txt")
    app._append_paths(files)
    app.template_var.set("same.txt")
    app._refresh_preview()
    assert app._preview is not None
    assert not app._preview.can_execute
    assert app.rename_btn.instate(["disabled"])
    assert "2 个冲突" in app.summary_var.get()
    assert app.tree.item("0", "values")[0].startswith("冲突：")
    assert app.tree.item("0", "tags")[0] == "conflict"
    assert "存在冲突或错误" in app.detail_var.get()
    app.tree.selection_set("0")
    app._on_tree_select()
    assert "目标" in app.detail_var.get() or "同一名称" in app.detail_var.get()
    assert not app.remove_btn.instate(["disabled"])


def test_invalid_template_and_spin_value_are_handled_without_crashing(
    app: BatchRenamerApp, tmp_path: Path
) -> None:
    files = make_files(tmp_path / "files", "a.txt", "b.txt")
    app._append_paths(files)
    app.template_var.set("{who}{ext}")
    app._refresh_preview()
    assert app._preview is not None and (not app._preview.can_execute)
    assert app.rename_btn.instate(["disabled"])
    assert "2 个错误" in app.summary_var.get()
    assert "未知占位符" in app.tree.item("0", "values")[0]
    app.template_var.set("new_{n}{ext}")
    app.start_var.set("abc")
    app._refresh_preview()
    assert "起始序号必须是整数" in app.summary_var.get()
    assert app.rename_btn.instate(["disabled"])
    assert app.tree.item("0", "values")[0].startswith("错误：")
    app.start_var.set("1")
    app._refresh_preview()
    assert app._preview is not None and app._preview.can_execute
    assert not app.rename_btn.instate(["disabled"])


def test_rename_cancel_keeps_everything(
    app: BatchRenamerApp, tmp_path: Path, dialogs: dict[str, object]
) -> None:
    files = make_files(tmp_path / "files", "a.txt", "b.txt")
    app._append_paths(files)
    app.template_var.set("new_{n}{ext}")
    app._refresh_preview()
    dialogs["answer"] = False
    app._apply_rename()
    assert [path.name for path in files] == ["a.txt", "b.txt"]
    assert all(path.exists() for path in files)
    assert not (tmp_path / "files" / "new_1.txt").exists()
    assert len(app._files) == 2
    assert len(app._history) == 0
    assert dialogs["askyesno"][-1][0] == "确认重命名"
    assert dialogs["showerror"] == []


def test_rename_then_undo_end_to_end(
    app: BatchRenamerApp, tmp_path: Path, dialogs: dict[str, object]
) -> None:
    files = make_files(tmp_path / "files", "a.txt", "b.txt")
    folder = files[0].parent
    app._append_paths(files)
    app.template_var.set("new_{n}{ext}")
    app._refresh_preview()
    app._apply_rename()
    assert sorted(path.name for path in folder.iterdir()) == ["new_001.txt", "new_002.txt"]
    assert (folder / "new_001.txt").read_text(encoding="utf-8") == "content:a.txt"
    assert (folder / "new_002.txt").read_text(encoding="utf-8") == "content:b.txt"
    assert app._files == []
    assert app.tree.get_children() == ()
    assert len(app._history) == 1
    assert not app.undo_btn.instate(["disabled"])
    assert app.rename_btn.instate(["disabled"])
    assert "已成功重命名 2 个文件" in app.summary_var.get()
    assert "可撤销 1 次" in app.hint_var.get()
    assert dialogs["showerror"] == []
    assert dialogs["showwarning"] == []
    app._undo_last()
    assert sorted(path.name for path in folder.iterdir()) == ["a.txt", "b.txt"]
    assert (folder / "a.txt").read_text(encoding="utf-8") == "content:a.txt"
    assert (folder / "b.txt").read_text(encoding="utf-8") == "content:b.txt"
    assert len(app._history) == 0
    assert app.undo_btn.instate(["disabled"])
    assert "已撤销上次重命名，恢复了 2 个文件" in app.summary_var.get()
    assert dialogs["showerror"] == []
    assert dialogs["showwarning"] == []


def test_failed_rename_shows_error_and_keeps_list(
    app: BatchRenamerApp,
    tmp_path: Path,
    dialogs: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files = make_files(tmp_path / "files", "a.txt")
    app._append_paths(files)
    app.template_var.set("new_{n}{ext}")
    app._refresh_preview()

    def fail(_plan: object, **_kwargs: object) -> None:
        raise RenameTransactionError("重命名失败，已自动恢复所有原文件名。\n失败原因：模拟占用")

    monkeypatch.setattr(app_module, "execute_plan", fail)
    app._apply_rename()
    assert files[0].exists()
    assert len(app._files) == 1
    assert len(app._history) == 0
    assert dialogs["showerror"]
    title, message = dialogs["showerror"][0]
    assert title == "重命名失败"
    assert "已自动恢复" in message
    assert app._preview is not None and app._preview.can_execute
    assert not app.rename_btn.instate(["disabled"])


def test_undo_survives_restart(tmp_path: Path, dialogs: dict[str, object]) -> None:
    history_path = tmp_path / "state" / "history.json"
    folder = tmp_path / "files"
    files = make_files(folder, "a.txt", "b.txt")
    first = create_app(history_path)
    try:
        first._append_paths(files)
        first.template_var.set("new_{n}{ext}")
        first._refresh_preview()
        first._apply_rename()
        assert len(first._history) == 1
    finally:
        first._on_close()
        gc.collect()
    second = create_app(history_path)
    try:
        assert len(second._history) == 1
        assert not second.undo_btn.instate(["disabled"])
        assert "可撤销 1 次" in second.hint_var.get()
        second._undo_last()
        assert sorted(path.name for path in folder.iterdir()) == ["a.txt", "b.txt"]
        assert len(second._history) == 0
        assert second.undo_btn.instate(["disabled"])
        assert dialogs["showerror"] == []
    finally:
        second._on_close()
        gc.collect()


def test_remove_selected_and_clear_list(
    app: BatchRenamerApp, tmp_path: Path, dialogs: dict[str, object]
) -> None:
    files = make_files(tmp_path / "files", "a.txt", "b.txt", "c.txt")
    app._append_paths(files)
    app.tree.selection_set("1")
    app._on_tree_select()
    assert not app.remove_btn.instate(["disabled"])
    app._remove_selected()
    assert [path.name for path in app._files] == ["a.txt", "c.txt"]
    assert len(app.tree.get_children()) == 2
    assert "已从列表移除 1 个文件" in app.summary_var.get()
    assert app.remove_btn.instate(["disabled"])
    assert all(path.exists() for path in files)
    app._clear_files()
    assert app._files == []
    assert app.tree.get_children() == ()
    assert "已清空列表" in app.summary_var.get()
    assert app.undo_btn.instate(["disabled"])
    assert app.clear_btn.instate(["disabled"])
    assert all(path.exists() for path in files)
    assert dialogs["showerror"] == []


def test_add_files_dialog_naturally_sorts_and_deduplicates(
    app: BatchRenamerApp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "files"
    created = make_files(folder, "file10.txt", "file2.txt", "file1.txt")
    selected = tuple(str(created[index]) for index in (0, 1, 2))
    monkeypatch.setattr(app_module.filedialog, "askopenfilenames", lambda **_kwargs: selected)
    app._add_files()
    assert [path.name for path in app._files] == ["file1.txt", "file2.txt", "file10.txt"]
    assert app.count_var.get() == "已选择 3 个文件"
    app._add_files()
    assert len(app._files) == 3
    assert "已忽略 3 个重复项" in app.summary_var.get()


def test_add_folder_dialog_respects_recursive_and_skips_protected_dirs(
    app: BatchRenamerApp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "folder"
    make_files(root, "a.txt", "b.txt")
    make_files(root / "sub", "c.txt")
    make_files(root / ".git", "config")
    make_files(root / "node_modules" / "pkg", "index.js")
    monkeypatch.setattr(app_module.filedialog, "askdirectory", lambda **_kwargs: str(root))
    app._add_folder()
    assert [path.name for path in app._files] == ["a.txt", "b.txt"]
    app.recursive_var.set(True)
    app._add_folder()
    assert [path.name for path in app._files] == ["a.txt", "b.txt", "c.txt"]
    assert "已忽略 2 个重复项" in app.summary_var.get()
    assert all(".git" not in path.parts for path in app._files)
    assert all("node_modules" not in path.parts for path in app._files)


def test_empty_folder_shows_info_dialog(
    app: BatchRenamerApp,
    tmp_path: Path,
    dialogs: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "empty"
    root.mkdir()
    monkeypatch.setattr(app_module.filedialog, "askdirectory", lambda **_kwargs: str(root))
    app._add_folder()
    assert dialogs["showinfo"]
    assert "没有找到文件" == dialogs["showinfo"][0][0]
    assert app._files == []


def test_invalid_undo_record_can_be_discarded_without_touching_files(
    app: BatchRenamerApp, tmp_path: Path, dialogs: dict[str, object]
) -> None:
    folder = tmp_path / "files"
    files = make_files(folder, "a.txt")
    app._append_paths(files)
    app.template_var.set("b{ext}")
    app._refresh_preview()
    app._apply_rename()
    assert (folder / "b.txt").exists()
    (folder / "a.txt").write_text("OCCUPIED", encoding="utf-8")
    dialogs["answer"] = False
    app._undo_last()
    assert dialogs["askyesno"][-1][0] == "无法撤销上次重命名"
    assert len(app._history) == 1
    assert (folder / "a.txt").read_text(encoding="utf-8") == "OCCUPIED"
    assert (folder / "b.txt").read_text(encoding="utf-8") == "content:a.txt"
    assert "无法撤销" not in app.summary_var.get()
    dialogs["answer"] = True
    app._undo_last()
    assert len(app._history) == 0
    assert (folder / "a.txt").read_text(encoding="utf-8") == "OCCUPIED"
    assert (folder / "b.txt").exists()
    assert "已移除失效的撤销记录" in app.summary_var.get()
    assert dialogs["showerror"] == []
