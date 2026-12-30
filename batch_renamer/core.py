from __future__ import annotations

import os
import re
import string
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from pathlib import Path

__all__ = [
    "MoveOperation",
    "NameRule",
    "PreviewRow",
    "RenamePlan",
    "RenameTransactionError",
    "RollbackError",
    "RowStatus",
    "RuleError",
    "collect_files",
    "error_plan",
    "execute_operations",
    "execute_plan",
    "natural_sort_key",
    "path_identity",
    "plan_explicit_renames",
    "plan_renames",
    "validate_windows_filename",
]
INVALID_FILENAME_CHARS = frozenset('<>:"/\\|?*')
PROTECTED_DIR_NAMES = frozenset({"__pycache__", "node_modules", "venv", "env"})
_RESERVED_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
    | {"COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³"}
)
_TEMPLATE_FIELDS = frozenset({"name", "ext", "n", "date", "parent"})
_FORMATTER = string.Formatter()
_NATURAL_NUMBER_RE = re.compile("(\\d+)")
_MAX_NAME_UTF16_UNITS = 255


class RuleError(ValueError):
    pass


class RenameTransactionError(RuntimeError):
    def __init__(self, message: str, cause: BaseException | None = None) -> None:
        super().__init__(message)
        self.cause = cause


class RollbackError(RenameTransactionError):
    def __init__(self, cause: BaseException, failures: Sequence[str]) -> None:
        self.failures = tuple(failures)
        lines = [
            "重命名失败，且部分文件未能自动恢复到原文件名。",
            f"失败原因：{_error_text(cause)}",
            "请手动检查以下文件：",
            *(f"  - {item}" for item in self.failures),
        ]
        super().__init__("\n".join(lines), cause=cause)


def _error_text(exc: BaseException) -> str:
    return str(exc) or exc.__class__.__name__


class RowStatus(str, Enum):
    RENAME = "rename"
    UNCHANGED = "unchanged"
    CONFLICT = "conflict"
    ERROR = "error"

    @property
    def is_problem(self) -> bool:
        return self in (RowStatus.CONFLICT, RowStatus.ERROR)


@dataclass(frozen=True, slots=True)
class MoveOperation:
    source: Path
    target: Path


@dataclass(frozen=True, slots=True)
class PreviewRow:
    source: Path
    target: Path | None
    new_name: str
    status: RowStatus
    message: str = ""

    @property
    def old_name(self) -> str:
        return self.source.name


@dataclass(frozen=True, slots=True)
class RenamePlan:
    rows: tuple[PreviewRow, ...]
    operations: tuple[MoveOperation, ...]

    @property
    def problems(self) -> tuple[PreviewRow, ...]:
        return tuple(row for row in self.rows if row.status.is_problem)

    @property
    def has_problems(self) -> bool:
        return any(row.status.is_problem for row in self.rows)

    @property
    def can_execute(self) -> bool:
        return bool(self.operations) and (not self.has_problems)

    def count(self, status: RowStatus) -> int:
        return sum(1 for row in self.rows if row.status is status)


def _absolute_path(path: Path | str) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def path_identity(path: Path | str) -> str:
    text = os.path.abspath(os.fspath(path))
    return text.casefold() if os.name == "nt" else text


def _path_key(path: Path, case_insensitive: bool) -> str:
    text = os.path.abspath(os.fspath(path))
    return text.casefold() if case_insensitive else text


def validate_windows_filename(name: str) -> str | None:
    if not name:
        return "文件名不能为空"
    if name in {".", ".."}:
        return "文件名不能是 . 或 .."
    if any(char in INVALID_FILENAME_CHARS or ord(char) < 32 for char in name):
        return '文件名不能包含 < > : " / \\ | ? * 或控制字符'
    if name.endswith((" ", ".")):
        return "文件名不能以空格或句点结尾"
    device = name.split(".", 1)[0].rstrip(" ").upper()
    if device in _RESERVED_DEVICE_NAMES:
        return "不能使用 Windows 保留设备名（如 CON、NUL、COM1）"
    units = len(name.encode("utf-16-le", errors="surrogatepass")) // 2
    if units > _MAX_NAME_UTF16_UNITS:
        return "文件名过长（最多 255 个字符）"
    return None


class _SequenceNumber:
    __slots__ = ("value", "width")

    def __init__(self, value: int, width: int) -> None:
        self.value = value
        self.width = width

    def __format__(self, format_spec: str) -> str:
        if not format_spec:
            return f"{self.value:0{self.width}d}"
        return format(self.value, format_spec)


def _replace_stem(stem: str, rule: NameRule) -> str:
    if not rule.find:
        return stem
    if rule.use_regex:
        flags = 0 if rule.case_sensitive else re.IGNORECASE
        try:
            return re.sub(rule.find, rule.replace, stem, flags=flags)
        except re.error as exc:
            raise RuleError(f"正则表达式或替换内容无效：{exc}") from exc
    if rule.case_sensitive:
        return stem.replace(rule.find, rule.replace)
    return re.sub(re.escape(rule.find), lambda _match: rule.replace, stem, flags=re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class NameRule:
    find: str = ""
    replace: str = ""
    use_regex: bool = False
    case_sensitive: bool = True
    template: str = "{name}{ext}"
    start: int = 1
    step: int = 1
    padding: int = 3

    def validate(self) -> None:
        for attribute in ("find", "replace", "template"):
            if not isinstance(getattr(self, attribute), str):
                raise RuleError("查找、替换和命名模板必须是文本")
        if isinstance(self.start, bool) or not isinstance(self.start, int):
            raise RuleError("起始序号必须是整数")
        if isinstance(self.step, bool) or not isinstance(self.step, int):
            raise RuleError("步长必须是整数")
        if self.step == 0:
            raise RuleError("步长不能为 0")
        if (
            isinstance(self.padding, bool)
            or not isinstance(self.padding, int)
            or (not 1 <= self.padding <= 12)
        ):
            raise RuleError("位数必须是 1 到 12 之间的整数")
        if not self.template:
            raise RuleError("命名模板不能为空")
        try:
            tokens = list(_FORMATTER.parse(self.template))
        except ValueError as exc:
            raise RuleError(f"命名模板格式错误：{exc}") from exc
        for _literal, field_name, format_spec, conversion in tokens:
            if field_name is None:
                continue
            if field_name not in _TEMPLATE_FIELDS:
                raise RuleError(f"命名模板包含未知占位符 {{{field_name}}}")
            if conversion:
                raise RuleError("命名模板不支持 !r、!s 等转换")
            if format_spec and ("{" in format_spec or "}" in format_spec):
                raise RuleError("命名模板的格式说明不能包含嵌套占位符")

    def new_name(self, source: Path, number: int, now: datetime) -> str:
        self.validate()
        return self._new_name_unchecked(source, number, now)

    def _new_name_unchecked(self, source: Path, number: int, now: datetime) -> str:
        stem = _replace_stem(source.stem, self)
        values: dict[str, object] = {
            "name": stem,
            "ext": source.suffix,
            "n": _SequenceNumber(number, self.padding),
            "date": now.strftime("%Y-%m-%d"),
            "parent": source.parent.name,
        }
        try:
            new_name = self.template.format_map(values)
        except (KeyError, IndexError, ValueError, AttributeError) as exc:
            raise RuleError(f"无法应用命名模板：{_error_text(exc)}") from exc
        if not new_name:
            raise RuleError("生成的文件名为空")
        return new_name


def error_plan(sources: Iterable[Path | str], message: str) -> RenamePlan:
    rows = tuple(
        PreviewRow(
            source=_absolute_path(source),
            target=None,
            new_name="",
            status=RowStatus.ERROR,
            message=message,
        )
        for source in sources
    )
    return RenamePlan(rows=rows, operations=())


def _finalize_plan(rows: Sequence[PreviewRow], *, case_insensitive: bool | None) -> RenamePlan:
    insensitive = os.name == "nt" if case_insensitive is None else case_insensitive
    finalized: list[PreviewRow] = []
    for row in rows:
        if row.status is RowStatus.ERROR:
            finalized.append(row)
            continue
        source = row.source
        if not os.path.isfile(source):
            finalized.append(
                replace(
                    row, target=None, status=RowStatus.ERROR, message="源文件不存在或不是普通文件"
                )
            )
            continue
        name_error = validate_windows_filename(row.new_name)
        if name_error:
            finalized.append(replace(row, status=RowStatus.ERROR, message=name_error))
            continue
        if row.target is None:
            finalized.append(
                replace(row, target=None, status=RowStatus.ERROR, message="无法生成目标路径")
            )
            continue
        if _path_key(row.target.parent, insensitive) != _path_key(source.parent, insensitive):
            finalized.append(
                replace(
                    row, target=None, status=RowStatus.ERROR, message="仅支持在同一文件夹内重命名"
                )
            )
            continue
        if row.target.name == source.name:
            finalized.append(replace(row, status=RowStatus.UNCHANGED, message="保持不变"))
        else:
            finalized.append(replace(row, status=RowStatus.RENAME, message=""))
    source_counts: dict[str, int] = {}
    for row in finalized:
        if row.target is not None:
            key = _path_key(row.source, insensitive)
            source_counts[key] = source_counts.get(key, 0) + 1
    finalized = [
        replace(row, target=None, status=RowStatus.ERROR, message="列表中存在重复文件")
        if row.target is not None and source_counts[_path_key(row.source, insensitive)] > 1
        else row
        for row in finalized
    ]
    moving_source_keys = {
        _path_key(row.source, insensitive) for row in finalized if row.status is RowStatus.RENAME
    }
    target_groups: dict[str, list[int]] = {}
    for index, row in enumerate(finalized):
        if row.status is RowStatus.RENAME and row.target is not None:
            target_groups.setdefault(_path_key(row.target, insensitive), []).append(index)
    for indexes in target_groups.values():
        if len(indexes) > 1:
            for index in indexes:
                finalized[index] = replace(
                    finalized[index],
                    status=RowStatus.CONFLICT,
                    message="多个文件将被重命名为同一名称",
                )
    for index, row in enumerate(finalized):
        if row.status is not RowStatus.RENAME or row.target is None:
            continue
        if (
            os.path.lexists(row.target)
            and _path_key(row.target, insensitive) not in moving_source_keys
        ):
            finalized[index] = replace(
                row, status=RowStatus.CONFLICT, message="目标名称已存在，不能覆盖"
            )
    has_problems = any(row.status.is_problem for row in finalized)
    operations: tuple[MoveOperation, ...] = ()
    if not has_problems:
        operations = tuple(
            MoveOperation(source=row.source, target=row.target)
            for row in finalized
            if row.status is RowStatus.RENAME and row.target is not None
        )
    return RenamePlan(rows=tuple(finalized), operations=operations)


def plan_renames(
    files: Sequence[Path | str],
    rule: NameRule,
    *,
    now: datetime | None = None,
    case_insensitive: bool | None = None,
) -> RenamePlan:
    moment = now or datetime.now()
    absolute_files = [_absolute_path(item) for item in files]
    try:
        rule.validate()
    except RuleError as exc:
        return error_plan(absolute_files, str(exc))
    rows: list[PreviewRow] = []
    for index, source in enumerate(absolute_files):
        number = rule.start + index * rule.step
        try:
            new_name = rule._new_name_unchecked(source, number, moment)
        except RuleError as exc:
            rows.append(
                PreviewRow(
                    source=source,
                    target=None,
                    new_name="",
                    status=RowStatus.ERROR,
                    message=str(exc),
                )
            )
            continue
        rows.append(
            PreviewRow(
                source=source,
                target=source.parent / new_name,
                new_name=new_name,
                status=RowStatus.RENAME,
                message="",
            )
        )
    return _finalize_plan(rows, case_insensitive=case_insensitive)


def plan_explicit_renames(
    renames: Iterable[tuple[Path | str, str]], *, case_insensitive: bool | None = None
) -> RenamePlan:
    rows: list[PreviewRow] = []
    for source_item, new_name in renames:
        source = _absolute_path(source_item)
        rows.append(
            PreviewRow(
                source=source,
                target=source.parent / new_name,
                new_name=new_name,
                status=RowStatus.RENAME,
                message="",
            )
        )
    return _finalize_plan(rows, case_insensitive=case_insensitive)


def _default_temp_path(directory: Path) -> Path:
    while True:
        candidate = directory / f".batch-renamer-{uuid.uuid4().hex}.tmp"
        if not os.path.lexists(candidate):
            return candidate


def _validate_operations(operations: Sequence[MoveOperation]) -> None:
    source_keys = [path_identity(op.source) for op in operations]
    target_keys = [path_identity(op.target) for op in operations]
    if len(set(source_keys)) != len(source_keys):
        raise ValueError("重命名操作包含重复的源文件")
    if len(set(target_keys)) != len(target_keys):
        raise ValueError("重命名操作包含重复的目标文件")
    for operation in operations:
        if path_identity(operation.source.parent) != path_identity(operation.target.parent):
            raise ValueError("重命名操作必须在同一文件夹内进行")
        if not os.path.isfile(operation.source):
            raise ValueError(f"源文件不存在：{operation.source}")
        if operation.source.name == operation.target.name:
            raise ValueError("源文件名与目标文件名相同，无需重命名")


def execute_operations(
    operations: Sequence[MoveOperation],
    *,
    rename_func: Callable[[Path, Path], None] = os.rename,
    temp_name_factory: Callable[[Path], Path] | None = None,
) -> None:
    ops = tuple(operations)
    if not ops:
        return
    _validate_operations(ops)
    make_temp = temp_name_factory or _default_temp_path
    temps: list[Path | None] = [None] * len(ops)
    states = ["source"] * len(ops)
    try:
        for index, operation in enumerate(ops):
            temp = make_temp(operation.source.parent)
            rename_func(operation.source, temp)
            temps[index] = temp
            states[index] = "temp"
        for operation in ops:
            if os.path.lexists(operation.target):
                raise FileExistsError(f"目标位置已被占用：{operation.target}")
        for index, operation in enumerate(ops):
            temp = temps[index]
            assert temp is not None
            rename_func(temp, operation.target)
            states[index] = "target"
    except Exception as exc:
        rollback_errors: list[tuple[int, Exception]] = []
        for index in range(len(ops) - 1, -1, -1):
            if states[index] != "target":
                continue
            temp = temps[index]
            assert temp is not None
            try:
                rename_func(ops[index].target, temp)
                states[index] = "temp"
            except Exception as rollback_exc:
                rollback_errors.append((index, rollback_exc))
        for index in range(len(ops) - 1, -1, -1):
            if states[index] != "temp":
                continue
            temp = temps[index]
            assert temp is not None
            try:
                rename_func(temp, ops[index].source)
                states[index] = "source"
            except Exception as rollback_exc:
                rollback_errors.append((index, rollback_exc))
        if rollback_errors:
            locations: list[str] = []
            reported: set[int] = set()
            for index, rollback_exc in rollback_errors:
                if index in reported:
                    continue
                reported.add(index)
                operation = ops[index]
                if states[index] == "target":
                    location = f"文件仍在目标路径：{operation.target}"
                elif states[index] == "temp":
                    location = f"文件位于临时路径：{temps[index]}（原路径：{operation.source}）"
                else:
                    continue
                locations.append(f"{location}；恢复失败原因：{_error_text(rollback_exc)}")
            raise RollbackError(exc, locations) from exc
        raise RenameTransactionError(
            f"重命名失败，已自动恢复所有原文件名。\n失败原因：{_error_text(exc)}", cause=exc
        ) from exc


def execute_plan(
    plan: RenamePlan,
    *,
    rename_func: Callable[[Path, Path], None] = os.rename,
    temp_name_factory: Callable[[Path], Path] | None = None,
) -> None:
    if plan.has_problems:
        raise ValueError("重命名计划存在冲突或错误，不能执行")
    if not plan.operations:
        raise ValueError("没有需要执行的重命名操作")
    execute_operations(
        plan.operations, rename_func=rename_func, temp_name_factory=temp_name_factory
    )


def natural_sort_key(text: str) -> tuple[tuple[object, ...], ...]:
    result: list[tuple[object, ...]] = []
    for part in _NATURAL_NUMBER_RE.split(text.casefold()):
        if not part:
            continue
        if part.isdigit():
            result.append((0, int(part)))
        else:
            result.append((1, part))
    return tuple(result)


def _skip_directory(name: str) -> bool:
    return name.startswith(".") or name.casefold() in PROTECTED_DIR_NAMES


def collect_files(folder: Path | str, *, recursive: bool = False) -> list[Path]:
    root = _absolute_path(folder)
    if not root.is_dir():
        return []
    if not recursive:
        entries: list[Path] = []
        with os.scandir(root) as iterator:
            for entry in iterator:
                if entry.is_file():
                    entries.append(root / entry.name)
        return sorted(
            entries, key=lambda path: (natural_sort_key(path.name), natural_sort_key(str(path)))
        )
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            (name for name in dirnames if not _skip_directory(name)), key=natural_sort_key
        )
        for name in sorted(filenames, key=natural_sort_key):
            candidate = Path(dirpath) / name
            if candidate.is_file():
                files.append(candidate)
    return files
