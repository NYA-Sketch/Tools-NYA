from __future__ import annotations

import os
import sys
import tkinter as tk
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .core import (
    NameRule,
    RenamePlan,
    RenameTransactionError,
    RollbackError,
    RowStatus,
    RuleError,
    collect_files,
    error_plan,
    execute_plan,
    natural_sort_key,
    path_identity,
    plan_renames,
)
from .history import HistoryStore, plan_undo

APP_TITLE = "批量重命名助手"
DEFAULT_DETAIL = "提示：先核对预览；点击某一行可查看完整路径和状态说明。"
DEFAULT_HINT = "Ctrl+O 添加文件 · F5 刷新预览 · Delete 移除选中"
COLORS = {
    "bg": "#EEF2F7",
    "card": "#FFFFFF",
    "border": "#D8E1EC",
    "header": "#102A43",
    "header_badge": "#1D4468",
    "text": "#1B2638",
    "muted": "#64748B",
    "subtle": "#F8FAFC",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_pressed": "#1E40AF",
    "accent_disabled": "#A5B8EA",
    "input_border": "#CBD5E1",
    "success": "#15803D",
    "warning": "#B45309",
    "danger": "#B42318",
}


def resource_path(relative: str) -> Path:
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        return Path(bundle_root) / relative
    return Path(__file__).resolve().parent.parent / relative


def enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _font_family() -> str:
    if os.name == "nt":
        return "Microsoft YaHei UI"
    if sys.platform == "darwin":
        return "PingFang SC"
    return "Noto Sans CJK SC"


def ui_font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    return (_font_family(), size, weight)


def _ellipsize(text: str, limit: int = 130) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


class BatchRenamerApp(tk.Tk):
    def __init__(self, history_path: Path | str | None = None) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.configure(bg=COLORS["bg"])
        self._history = HistoryStore(history_path)
        self._files: list[Path] = []
        self._preview: RenamePlan | None = None
        self._refresh_job: str | None = None
        self._scrollbar_job: str | None = None
        self._closing = False
        self._notice: str | None = None
        self._notice_kind = "info"
        self._rule_error: str | None = None
        self._logo_image: tk.PhotoImage | None = None
        self._set_window_icon()
        self._init_vars()
        self._setup_styles()
        self._build_ui()
        self._bind_events()
        self._position_window()
        self._refresh_preview()

    def _set_window_icon(self) -> None:
        icon = resource_path("assets/app.ico")
        if icon.exists():
            try:
                self.iconbitmap(default=str(icon))
            except tk.TclError:
                pass

    def _init_vars(self) -> None:
        self.find_var = tk.StringVar(value="")
        self.replace_var = tk.StringVar(value="")
        self.regex_var = tk.BooleanVar(value=False)
        self.case_var = tk.BooleanVar(value=True)
        self.template_var = tk.StringVar(value="{name}{ext}")
        self.start_var = tk.StringVar(value="1")
        self.step_var = tk.StringVar(value="1")
        self.padding_var = tk.StringVar(value="3")
        self.recursive_var = tk.BooleanVar(value=False)
        self.count_var = tk.StringVar(value="已选择 0 个文件")
        self.summary_var = tk.StringVar(value="")
        self.detail_var = tk.StringVar(value=DEFAULT_DETAIL)
        self.hint_var = tk.StringVar(value=DEFAULT_HINT)

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        bg = COLORS["bg"]
        card = COLORS["card"]
        border = COLORS["border"]
        text = COLORS["text"]
        muted = COLORS["muted"]
        accent = COLORS["accent"]
        style.configure(".", font=ui_font(10), background=bg, foreground=text)
        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=text, font=ui_font(10))
        style.configure("Card.TLabel", background=card, foreground=text, font=ui_font(10))
        style.configure("CardMuted.TLabel", background=card, foreground=muted, font=ui_font(9))
        style.configure("Muted.TLabel", background=bg, foreground=muted, font=ui_font(9))
        style.configure(
            "TButton",
            background=card,
            foreground=text,
            bordercolor=border,
            lightcolor=card,
            darkcolor=card,
            focuscolor=border,
            borderwidth=1,
            relief="flat",
            padding=(13, 7),
            font=ui_font(10),
        )
        style.map(
            "TButton",
            background=[("disabled", "#F8FAFC"), ("pressed", "#E2E8F0"), ("active", "#F1F5F9")],
            foreground=[("disabled", "#94A3B8")],
            bordercolor=[("disabled", "#E2E8F0")],
        )
        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#FFFFFF",
            bordercolor=accent,
            lightcolor=accent,
            darkcolor=accent,
            focuscolor=accent,
            borderwidth=1,
            relief="flat",
            padding=(20, 9),
            font=ui_font(10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[
                ("disabled", COLORS["accent_disabled"]),
                ("pressed", COLORS["accent_pressed"]),
                ("active", COLORS["accent_hover"]),
            ],
            foreground=[("disabled", "#F3F6FF")],
            bordercolor=[
                ("disabled", COLORS["accent_disabled"]),
                ("pressed", COLORS["accent_pressed"]),
                ("active", COLORS["accent_hover"]),
            ],
            lightcolor=[
                ("disabled", COLORS["accent_disabled"]),
                ("active", COLORS["accent_hover"]),
            ],
            darkcolor=[("disabled", COLORS["accent_disabled"]), ("active", COLORS["accent_hover"])],
        )
        style.configure(
            "Quiet.TButton",
            background=card,
            foreground=accent,
            bordercolor=card,
            lightcolor=card,
            darkcolor=card,
            focuscolor=card,
            borderwidth=0,
            relief="flat",
            padding=(8, 3),
            font=ui_font(9),
        )
        style.map(
            "Quiet.TButton",
            background=[("active", "#EFF6FF"), ("pressed", "#DBEAFE")],
            foreground=[("active", COLORS["accent_hover"])],
        )
        style.configure(
            "TCheckbutton",
            background=bg,
            foreground=text,
            focuscolor=bg,
            font=ui_font(10),
            padding=(0, 2),
        )
        style.map("TCheckbutton", background=[("active", bg)])
        style.configure(
            "Card.TCheckbutton",
            background=card,
            foreground=text,
            focuscolor=card,
            font=ui_font(10),
            padding=(0, 2),
        )
        style.map("Card.TCheckbutton", background=[("active", card)])
        style.configure(
            "Card.TEntry",
            fieldbackground="#FFFFFF",
            foreground=text,
            bordercolor=COLORS["input_border"],
            lightcolor=COLORS["input_border"],
            darkcolor=COLORS["input_border"],
            insertcolor=text,
            padding=(9, 7),
            font=ui_font(10),
        )
        style.map(
            "Card.TEntry",
            bordercolor=[("focus", "#60A5FA"), ("disabled", border)],
            lightcolor=[("focus", "#60A5FA"), ("disabled", border)],
            darkcolor=[("focus", "#60A5FA"), ("disabled", border)],
            fieldbackground=[("disabled", "#F8FAFC"), ("readonly", "#F8FAFC")],
        )
        style.configure(
            "Template.TEntry",
            fieldbackground="#FFFFFF",
            foreground=text,
            bordercolor=COLORS["input_border"],
            lightcolor=COLORS["input_border"],
            darkcolor=COLORS["input_border"],
            insertcolor=text,
            padding=(9, 7),
            font=("Consolas", 11),
        )
        style.map(
            "Template.TEntry",
            bordercolor=[("focus", "#60A5FA")],
            lightcolor=[("focus", "#60A5FA")],
            darkcolor=[("focus", "#60A5FA")],
        )
        style.configure(
            "Card.TSpinbox",
            fieldbackground="#FFFFFF",
            foreground=text,
            bordercolor=COLORS["input_border"],
            lightcolor=COLORS["input_border"],
            darkcolor=COLORS["input_border"],
            arrowcolor=muted,
            insertcolor=text,
            padding=(6, 6),
            arrowsize=12,
            font=ui_font(10),
        )
        style.map(
            "Card.TSpinbox",
            bordercolor=[("focus", "#60A5FA")],
            lightcolor=[("focus", "#60A5FA")],
            darkcolor=[("focus", "#60A5FA")],
            fieldbackground=[("disabled", "#F8FAFC")],
        )
        style.configure(
            "Treeview",
            background=card,
            fieldbackground=card,
            foreground=text,
            borderwidth=0,
            relief="flat",
            rowheight=32,
            font=ui_font(10),
        )
        style.map(
            "Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", "#102A43")]
        )
        style.configure(
            "Treeview.Heading",
            background=COLORS["subtle"],
            foreground="#475569",
            relief="flat",
            borderwidth=0,
            padding=(10, 9),
            font=ui_font(9, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", "#EEF2F7")])
        style.configure(
            "TScrollbar",
            background="#CBD5E1",
            troughcolor="#F8FAFC",
            bordercolor=card,
            lightcolor=card,
            darkcolor=card,
            arrowcolor=muted,
            relief="flat",
            borderwidth=0,
            arrowsize=13,
        )
        style.map("TScrollbar", background=[("active", "#94A3B8"), ("pressed", "#64748B")])
        for name, color in (
            ("Summary.TLabel", COLORS["text"]),
            ("SummaryMuted.TLabel", muted),
            ("SummaryWarn.TLabel", COLORS["warning"]),
            ("SummaryError.TLabel", COLORS["danger"]),
            ("SummarySuccess.TLabel", COLORS["success"]),
        ):
            style.configure(name, background=bg, foreground=color, font=ui_font(10))

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        main = tk.Frame(self, bg=COLORS["bg"])
        main.grid(row=1, column=0, sticky="nsew", padx=16, pady=(12, 12))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)
        self._build_toolbar(main)
        self._build_rule_card(main)
        self._build_preview_card(main)
        self._build_footer(main)

    def _build_header(self) -> None:
        header_bg = COLORS["header"]
        header = tk.Frame(self, bg=header_bg, height=76)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        logo = resource_path("assets/logo.png")
        if logo.exists():
            try:
                self._logo_image = tk.PhotoImage(file=str(logo))
                tk.Label(header, image=self._logo_image, bg=header_bg).pack(
                    side="left", padx=(22, 12), pady=12
                )
            except tk.TclError:
                self._logo_image = None
        brand = tk.Frame(header, bg=header_bg)
        brand.pack(side="left", padx=(0, 0) if self._logo_image else (22, 0), pady=(12, 10))
        tk.Label(brand, text=APP_TITLE, bg=header_bg, fg="#FFFFFF", font=ui_font(19, "bold")).pack(
            anchor="w"
        )
        tk.Label(
            brand,
            text="安全预览 · 冲突检测 · 一键撤销",
            bg=header_bg,
            fg="#B8CCE0",
            font=ui_font(9),
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            header,
            text=f"v{__version__}  ·  Windows",
            bg=COLORS["header_badge"],
            fg="#E2E8F0",
            font=ui_font(9),
            padx=10,
            pady=4,
        ).pack(side="right", padx=22)

    def _build_toolbar(self, parent: tk.Frame) -> None:
        toolbar = tk.Frame(parent, bg=COLORS["bg"])
        toolbar.grid(row=0, column=0, sticky="ew")
        self.add_files_btn = ttk.Button(
            toolbar, text="＋ 添加文件", command=self._add_files, cursor="hand2"
        )
        self.add_files_btn.pack(side="left", padx=(0, 8))
        self.add_folder_btn = ttk.Button(
            toolbar, text="＋ 添加文件夹", command=self._add_folder, cursor="hand2"
        )
        self.add_folder_btn.pack(side="left", padx=(0, 8))
        self.remove_btn = ttk.Button(
            toolbar, text="移除选中", command=self._remove_selected, cursor="hand2"
        )
        self.remove_btn.pack(side="left", padx=(0, 8))
        self.clear_btn = ttk.Button(
            toolbar, text="清空列表", command=self._clear_files, cursor="hand2"
        )
        self.clear_btn.pack(side="left")
        self.recursive_check = ttk.Checkbutton(
            toolbar,
            text="包含子文件夹（跳过隐藏/依赖目录）",
            variable=self.recursive_var,
            cursor="hand2",
        )
        self.recursive_check.pack(side="left", padx=(18, 0))
        ttk.Label(toolbar, textvariable=self.count_var, style="Muted.TLabel").pack(
            side="right", padx=(8, 2)
        )

    def _make_card(self, parent: tk.Widget) -> tk.Frame:
        border = tk.Frame(parent, bg=COLORS["border"])
        inner = tk.Frame(border, bg=COLORS["card"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        return inner

    def _build_rule_card(self, parent: tk.Frame) -> None:
        border = tk.Frame(parent, bg=COLORS["border"])
        border.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        card = tk.Frame(border, bg=COLORS["card"])
        card.pack(fill="both", expand=True, padx=1, pady=1)
        heading = tk.Frame(card, bg=COLORS["card"])
        heading.pack(fill="x", padx=14, pady=(11, 0))
        tk.Label(
            heading, text="命名规则", bg=COLORS["card"], fg=COLORS["text"], font=ui_font(11, "bold")
        ).pack(side="left")
        tk.Label(
            heading,
            text="规则变更后自动刷新预览",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=ui_font(9),
        ).pack(side="right")
        body = tk.Frame(card, bg=COLORS["card"])
        body.pack(fill="x", padx=14, pady=(10, 12))
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(3, weight=1)
        ttk.Label(body, text="查找", style="Card.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 8)
        )
        self.find_entry = ttk.Entry(body, textvariable=self.find_var, style="Card.TEntry")
        self.find_entry.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(0, 8))
        ttk.Label(body, text="替换为", style="Card.TLabel").grid(
            row=0, column=2, sticky="w", padx=(0, 8), pady=(0, 8)
        )
        self.replace_entry = ttk.Entry(body, textvariable=self.replace_var, style="Card.TEntry")
        self.replace_entry.grid(row=0, column=3, sticky="ew", padx=(0, 14), pady=(0, 8))
        self.regex_check = ttk.Checkbutton(
            body, text="正则", variable=self.regex_var, style="Card.TCheckbutton", cursor="hand2"
        )
        self.regex_check.grid(row=0, column=4, sticky="w", padx=(0, 10), pady=(0, 8))
        self.case_check = ttk.Checkbutton(
            body,
            text="区分大小写",
            variable=self.case_var,
            style="Card.TCheckbutton",
            cursor="hand2",
        )
        self.case_check.grid(row=0, column=5, sticky="w", pady=(0, 8))
        ttk.Label(body, text="命名模板", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 8), pady=(0, 4)
        )
        self.template_entry = ttk.Entry(
            body, textvariable=self.template_var, style="Template.TEntry"
        )
        self.template_entry.grid(row=1, column=1, columnspan=5, sticky="ew", pady=(0, 4))
        ttk.Label(
            body,
            text=(
                "占位符：{name} 原名主体 · {ext} 扩展名 · {n} 序号 · {date} 日期 · "
                "{parent} 所在文件夹；查找仅作用于原名主体。"
            ),
            style="CardMuted.TLabel",
        ).grid(row=2, column=1, columnspan=5, sticky="w", pady=(0, 9))
        seq = tk.Frame(body, bg=COLORS["card"])
        seq.grid(row=3, column=0, columnspan=6, sticky="ew")
        ttk.Label(seq, text="起始序号", style="Card.TLabel").pack(side="left")
        self.start_spin = ttk.Spinbox(
            seq,
            from_=-999999,
            to=999999,
            textvariable=self.start_var,
            width=7,
            justify="center",
            style="Card.TSpinbox",
        )
        self.start_spin.pack(side="left", padx=(6, 16))
        ttk.Label(seq, text="步长", style="Card.TLabel").pack(side="left")
        self.step_spin = ttk.Spinbox(
            seq,
            from_=-9999,
            to=9999,
            textvariable=self.step_var,
            width=6,
            justify="center",
            style="Card.TSpinbox",
        )
        self.step_spin.pack(side="left", padx=(6, 16))
        ttk.Label(seq, text="位数", style="Card.TLabel").pack(side="left")
        self.padding_spin = ttk.Spinbox(
            seq,
            from_=1,
            to=12,
            textvariable=self.padding_var,
            width=5,
            justify="center",
            style="Card.TSpinbox",
        )
        self.padding_spin.pack(side="left", padx=(6, 16))
        ttk.Label(
            seq, text="序号按列表顺序分配；{n} 自动补零，也可写成 {n:04d}", style="CardMuted.TLabel"
        ).pack(side="left")

    def _build_preview_card(self, parent: tk.Frame) -> None:
        border = tk.Frame(parent, bg=COLORS["border"])
        border.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        border.grid_rowconfigure(0, weight=1)
        border.grid_columnconfigure(0, weight=1)
        card = tk.Frame(border, bg=COLORS["card"])
        card.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        heading = tk.Frame(card, bg=COLORS["card"])
        heading.grid(row=0, column=0, sticky="ew", padx=14, pady=(11, 8))
        tk.Label(
            heading,
            text="重命名预览",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=ui_font(11, "bold"),
        ).pack(side="left")
        tk.Label(
            heading,
            text="点击某一行可查看完整路径与状态说明",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=ui_font(9),
        ).pack(side="left", padx=(12, 0))
        ttk.Button(
            heading,
            text="刷新预览",
            command=self._manual_refresh,
            style="Quiet.TButton",
            cursor="hand2",
        ).pack(side="right")
        tree_wrap = tk.Frame(card, bg=COLORS["card"])
        tree_wrap.grid(row=1, column=0, sticky="nsew", padx=14)
        tree_wrap.grid_rowconfigure(0, weight=1)
        tree_wrap.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            tree_wrap,
            columns=("status", "old", "new", "folder"),
            show="headings",
            selectmode="extended",
            height=9,
        )
        self.tree.heading("status", text="状态", anchor="w")
        self.tree.heading("old", text="原文件名", anchor="w")
        self.tree.heading("new", text="新文件名", anchor="w")
        self.tree.heading("folder", text="所在文件夹", anchor="w")
        self.tree.column("status", width=280, minwidth=180, stretch=False, anchor="w")
        self.tree.column("old", width=250, minwidth=130, stretch=False, anchor="w")
        self.tree.column("new", width=225, minwidth=130, stretch=False, anchor="w")
        self.tree.column("folder", width=300, minwidth=160, stretch=True, anchor="w")
        self.tree.tag_configure(RowStatus.RENAME.value, background="#F0FDF4", foreground="#14532D")
        self.tree.tag_configure(
            RowStatus.UNCHANGED.value, background="#F8FAFC", foreground="#64748B"
        )
        self.tree.tag_configure(
            RowStatus.CONFLICT.value, background="#FFF7ED", foreground="#9A3412"
        )
        self.tree.tag_configure(RowStatus.ERROR.value, background="#FEF2F2", foreground="#B42318")
        self._y_scroll = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self._x_scroll = ttk.Scrollbar(tree_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=self._y_scroll.set, xscrollcommand=self._x_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self._y_scroll.grid(row=0, column=1, sticky="ns")
        self._x_scroll.grid(row=1, column=0, sticky="ew")
        self._empty_overlay = tk.Frame(tree_wrap, bg=COLORS["card"])
        tk.Label(
            self._empty_overlay,
            text="＋",
            bg=COLORS["card"],
            fg=COLORS["accent"],
            font=ui_font(24, "bold"),
        ).pack()
        tk.Label(
            self._empty_overlay,
            text="尚未添加文件",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=ui_font(11, "bold"),
        ).pack(pady=(2, 4))
        tk.Label(
            self._empty_overlay,
            text="点击上方“添加文件”或“添加文件夹”开始",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=ui_font(9),
        ).pack()
        detail = ttk.Label(card, textvariable=self.detail_var, style="CardMuted.TLabel", anchor="w")
        detail.grid(row=2, column=0, sticky="ew", padx=14, pady=(8, 10))

    def _build_footer(self, parent: tk.Frame) -> None:
        footer = tk.Frame(parent, bg=COLORS["bg"])
        footer.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        footer.grid_columnconfigure(0, weight=1)
        self.summary_label = ttk.Label(
            footer,
            textvariable=self.summary_var,
            style="Summary.TLabel",
            justify="left",
            wraplength=700,
        )
        self.summary_label.grid(row=0, column=0, sticky="w")
        ttk.Label(footer, textvariable=self.hint_var, style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(3, 0)
        )
        self.undo_btn = ttk.Button(
            footer, text="撤销上次重命名", command=self._undo_last, cursor="hand2"
        )
        self.undo_btn.grid(row=0, column=1, rowspan=2, padx=(12, 8), sticky="e")
        self.rename_btn = ttk.Button(
            footer,
            text="开始重命名",
            command=self._apply_rename,
            style="Accent.TButton",
            cursor="hand2",
        )
        self.rename_btn.grid(row=0, column=2, rowspan=2, sticky="e")

    def _bind_events(self) -> None:
        for variable in (
            self.find_var,
            self.replace_var,
            self.regex_var,
            self.case_var,
            self.template_var,
            self.start_var,
            self.step_var,
            self.padding_var,
        ):
            variable.trace_add("write", self._on_rule_changed)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Configure>", self._on_tree_configure, add="+")
        self.tree.bind("<Delete>", self._on_delete_key)
        self.bind("<Control-o>", self._on_ctrl_o)
        self.bind("<F5>", self._on_f5)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _position_window(self) -> None:
        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        width = min(1180, max(1000, screen_w - 80))
        height = min(860, max(700, screen_h - 110))
        width = min(width, screen_w - 20)
        height = min(height, screen_h - 70)
        self.minsize(min(1000, width), min(680, height))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    @staticmethod
    def _parse_int(variable: tk.StringVar, label: str) -> int:
        text = variable.get().strip()
        try:
            return int(text)
        except ValueError as exc:
            raise RuleError(f"{label}必须是整数") from exc

    def _build_rule(self) -> NameRule:
        return NameRule(
            find=self.find_var.get(),
            replace=self.replace_var.get(),
            use_regex=bool(self.regex_var.get()),
            case_sensitive=bool(self.case_var.get()),
            template=self.template_var.get(),
            start=self._parse_int(self.start_var, "起始序号"),
            step=self._parse_int(self.step_var, "步长"),
            padding=self._parse_int(self.padding_var, "位数"),
        )

    def _cancel_scheduled_refresh(self) -> None:
        if self._refresh_job is None:
            return
        try:
            self.after_cancel(self._refresh_job)
        except tk.TclError:
            pass
        self._refresh_job = None

    def _on_rule_changed(self, *_args: object) -> None:
        if self._closing:
            return
        self._cancel_scheduled_refresh()
        try:
            self._refresh_job = self.after(180, self._run_scheduled_refresh)
        except tk.TclError:
            self._refresh_job = None

    def _run_scheduled_refresh(self) -> None:
        self._refresh_job = None
        self._refresh_preview()

    def _manual_refresh(self) -> None:
        self._refresh_preview()

    def _refresh_preview(self, *, notice: str | None = None, notice_kind: str = "info") -> None:
        self._cancel_scheduled_refresh()
        self._notice = notice
        self._notice_kind = notice_kind
        self._rule_error = None
        try:
            rule = self._build_rule()
        except RuleError as exc:
            self._rule_error = str(exc)
            plan = error_plan(self._files, self._rule_error)
        else:
            plan = plan_renames(self._files, rule, now=datetime.now())
        self._preview = plan
        self._populate_tree(plan)
        self.count_var.set(f"已选择 {len(self._files)} 个文件")
        self._update_detail_default()
        self._update_summary()
        self._update_action_states()

    def _populate_tree(self, plan: RenamePlan) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(plan.rows):
            if row.status is RowStatus.RENAME:
                status_text = "待重命名"
            elif row.status is RowStatus.UNCHANGED:
                status_text = "保持不变"
            elif row.status is RowStatus.CONFLICT:
                status_text = f"冲突：{row.message}"
            else:
                status_text = f"错误：{row.message}"
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(status_text, row.source.name, row.new_name or "—", str(row.source.parent)),
                tags=(row.status.value,),
            )
        if plan.rows:
            self._empty_overlay.place_forget()
        else:
            self._empty_overlay.place(relx=0.5, rely=0.5, anchor="center")
        self._schedule_scrollbars_update()

    def _on_tree_configure(self, _event: tk.Event | None = None) -> None:
        self._schedule_scrollbars_update()

    def _schedule_scrollbars_update(self) -> None:
        if self._closing or self._scrollbar_job is not None:
            return
        try:
            self._scrollbar_job = self.after_idle(self._run_scrollbars_update)
        except tk.TclError:
            self._scrollbar_job = None

    def _run_scrollbars_update(self) -> None:
        self._scrollbar_job = None
        if self._closing:
            return
        self._update_scrollbars()

    def _cancel_scheduled_scrollbar_update(self) -> None:
        if self._scrollbar_job is None:
            return
        try:
            self.after_cancel(self._scrollbar_job)
        except tk.TclError:
            pass
        self._scrollbar_job = None

    def _update_scrollbars(self) -> None:
        try:
            if not self.winfo_exists():
                return
            x_first, x_last = self.tree.xview()
            y_first, y_last = self.tree.yview()
        except tk.TclError:
            return
        if x_first <= 0.0 and x_last >= 0.999:
            self._x_scroll.grid_remove()
        else:
            self._x_scroll.grid()
        if y_first <= 0.0 and y_last >= 0.999:
            self._y_scroll.grid_remove()
        else:
            self._y_scroll.grid()

    def _update_detail_default(self) -> None:
        if self._preview is not None and self._preview.has_problems:
            text = "存在冲突或错误：选中对应行可查看详细原因，修正后才能执行重命名。"
        elif self._preview is not None and self._preview.rows:
            text = "提示：点击某一行可查看完整路径与状态；确认无误后点击“开始重命名”。"
        else:
            text = DEFAULT_DETAIL
        self.detail_var.set(text)

    def _update_summary(self) -> None:
        plan = self._preview
        count = len(self._files)
        style_name = "Summary.TLabel"
        if count == 0:
            if self._rule_error:
                text = f"规则有误：{self._rule_error}"
                style_name = "SummaryError.TLabel"
            elif self._notice:
                text = self._notice
                style_name = (
                    "SummarySuccess.TLabel"
                    if self._notice_kind == "success"
                    else "SummaryMuted.TLabel"
                )
            else:
                text = "请先添加要重命名的文件。"
                style_name = "SummaryMuted.TLabel"
        else:
            if self._rule_error:
                base = f"规则有误：{self._rule_error}"
                style_name = "SummaryError.TLabel"
            elif plan is None:
                base = "预览尚未生成。"
                style_name = "SummaryMuted.TLabel"
            elif plan.has_problems:
                conflicts = plan.count(RowStatus.CONFLICT)
                errors = plan.count(RowStatus.ERROR)
                parts: list[str] = []
                if conflicts:
                    parts.append(f"{conflicts} 个冲突")
                if errors:
                    parts.append(f"{errors} 个错误")
                base = (
                    f"共 {count} 个文件："
                    + "、".join(parts)
                    + "，暂时无法重命名。请修正规则或移除冲突文件。"
                )
                style_name = "SummaryError.TLabel" if errors else "SummaryWarn.TLabel"
            elif plan.can_execute:
                base = (
                    f"共 {count} 个文件：将重命名 {plan.count(RowStatus.RENAME)} 个 · "
                    f"保持不变 {plan.count(RowStatus.UNCHANGED)} 个。"
                    "确认预览后点击“开始重命名”。"
                )
                style_name = "Summary.TLabel"
            else:
                base = f"共 {count} 个文件：名称均保持不变，无需重命名。"
                style_name = "SummaryMuted.TLabel"
            if self._notice:
                text = f"{self._notice} {base}"
                if self._notice_kind == "success":
                    style_name = "SummarySuccess.TLabel"
                elif self._notice_kind == "error":
                    style_name = "SummaryError.TLabel"
            else:
                text = base
        self.summary_var.set(text)
        self.summary_label.configure(style=style_name)

    def _update_action_states(self) -> None:
        can_rename = self._preview is not None and self._preview.can_execute
        self._set_enabled(self.rename_btn, can_rename)
        self._set_enabled(self.undo_btn, self._history.can_undo)
        self._set_enabled(self.remove_btn, bool(self.tree.selection()))
        self._set_enabled(self.clear_btn, bool(self._files))
        history_count = len(self._history)
        if history_count:
            self.hint_var.set(f"可撤销 {history_count} 次 · {DEFAULT_HINT}")
        else:
            self.hint_var.set(DEFAULT_HINT)

    @staticmethod
    def _set_enabled(widget: ttk.Widget, enabled: bool) -> None:
        widget.state(["!disabled"] if enabled else ["disabled"])

    def _on_tree_select(self, _event: tk.Event | None = None) -> None:
        self._update_action_states()
        selection = self.tree.selection()
        if not selection or self._preview is None:
            self._update_detail_default()
            return
        try:
            index = int(selection[0])
            row = self._preview.rows[index]
        except (ValueError, IndexError):
            self._update_detail_default()
            return
        if row.status is RowStatus.UNCHANGED:
            text = f"{row.source}  |  名称保持不变"
        elif row.target is not None:
            text = f"{row.source}  →  {row.target}"
        else:
            text = f"{row.source}  →  （无法生成新名称）"
        if row.status.is_problem and row.message:
            text = f"{row.message}  |  {text}"
        self.detail_var.set(_ellipsize(text))

    def _add_files(self) -> None:
        selected = filedialog.askopenfilenames(
            parent=self, title="选择要重命名的文件", filetypes=[("所有文件", "*.*")]
        )
        if not selected:
            return
        paths = [Path(item) for item in selected]
        paths.sort(
            key=lambda path: (
                natural_sort_key(path.name),
                natural_sort_key(os.fspath(path).casefold()),
            )
        )
        self._append_paths(paths)

    def _add_folder(self) -> None:
        folder = filedialog.askdirectory(parent=self, title="选择文件夹", mustexist=True)
        if not folder:
            return
        recursive = bool(self.recursive_var.get())
        try:
            files = collect_files(folder, recursive=recursive)
        except OSError as exc:
            messagebox.showerror("无法读取文件夹", f"读取文件夹失败：\n{exc}", parent=self)
            return
        if not files:
            if recursive:
                hint = (
                    "该文件夹及其子文件夹中没有可添加的文件。\n"
                    "递归添加会跳过隐藏目录、node_modules、venv、env、__pycache__ 等目录。"
                )
            else:
                hint = (
                    "该文件夹中没有可直接添加的文件。\n"
                    "如需包含子文件夹，请先勾选“包含子文件夹”后再添加。"
                )
            messagebox.showinfo("没有找到文件", hint, parent=self)
            return
        self._append_paths(files)

    def _append_paths(self, candidates: Sequence[Path]) -> None:
        seen = {path_identity(path) for path in self._files}
        added: list[Path] = []
        duplicates = 0
        invalid = 0
        for candidate in candidates:
            path = Path(os.path.abspath(os.fspath(candidate)))
            if not path.is_file():
                invalid += 1
                continue
            key = path_identity(path)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            added.append(path)
        self._files.extend(added)
        parts: list[str] = []
        if added:
            parts.append(f"已添加 {len(added)} 个文件。")
        if duplicates:
            parts.append(f"已忽略 {duplicates} 个重复项。")
        if invalid:
            parts.append(f"已跳过 {invalid} 个不可用项。")
        notice = " ".join(parts) if parts else None
        self._refresh_preview(notice=notice, notice_kind="info")

    def _remove_selected(self) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        selected = {int(iid) for iid in selection if iid.isdigit()}
        if not selected:
            return
        self._files = [path for index, path in enumerate(self._files) if index not in selected]
        self._refresh_preview(
            notice=f"已从列表移除 {len(selected)} 个文件（磁盘文件未改动）。", notice_kind="info"
        )

    def _clear_files(self) -> None:
        if not self._files:
            return
        self._files.clear()
        self._refresh_preview(notice="已清空列表（磁盘文件未改动）。", notice_kind="info")

    def _execute_transaction(
        self, plan: RenamePlan, *, rollback_title: str, failure_title: str
    ) -> bool:
        try:
            execute_plan(plan)
        except RollbackError as exc:
            self._refresh_preview()
            messagebox.showerror(rollback_title, str(exc), parent=self)
            return False
        except RenameTransactionError as exc:
            self._refresh_preview()
            messagebox.showerror(failure_title, str(exc), parent=self)
            return False
        except Exception as exc:
            self._refresh_preview()
            messagebox.showerror(
                failure_title, f"发生未预期的错误：\n{exc}\n\n请检查文件当前状态。", parent=self
            )
            return False
        return True

    def _apply_rename(self) -> None:
        plan = self._preview
        if plan is None or not plan.can_execute:
            return
        count = len(plan.operations)
        confirmed = messagebox.askyesno(
            "确认重命名",
            f"即将重命名 {count} 个文件。\n\n"
            "程序会先改为临时名称，再写入最终名称；"
            "如果遇到占用、权限错误或冲突，会自动回滚。\n\n"
            "重命名完成后，可在本窗口撤销。是否继续？",
            parent=self,
            icon="question",
            default="no",
        )
        if not confirmed:
            return
        if not self._execute_transaction(
            plan, rollback_title="重命名未完全成功", failure_title="重命名失败"
        ):
            return
        history_warning: str | None = None
        try:
            self._history.push(plan.operations)
        except Exception as exc:
            history_warning = str(exc)
        self._files.clear()
        self._refresh_preview(notice=f"已成功重命名 {count} 个文件。", notice_kind="success")
        if history_warning is not None:
            messagebox.showwarning(
                "撤销记录未保存",
                f"文件已成功重命名，但撤销记录写入磁盘失败：\n{history_warning}\n\n当前窗口仍可撤销；关闭程序后该记录可能丢失。",
                parent=self,
            )

    def _undo_last(self) -> None:
        batch = self._history.peek()
        if batch is None:
            return
        undo_plan = plan_undo(batch)
        if not undo_plan.can_execute:
            problems = undo_plan.problems
            lines: list[str] = []
            for row in problems[:5]:
                lines.append(f"• {row.source.name}：{row.message}")
            if len(problems) > 5:
                lines.append(f"… 另有 {len(problems) - 5} 个问题")
            if not lines:
                lines.append("• 历史记录中没有可撤销的操作")
            discard = messagebox.askyesno(
                "无法撤销上次重命名",
                "文件状态已发生变化，无法安全地自动撤销。\n\n"
                + "\n".join(lines)
                + (
                    "\n\n未修改任何文件。是否移除这条失效的撤销记录？\n"
                    "选择“否”可保留记录，稍后重试。"
                ),
                parent=self,
                icon="warning",
                default="no",
            )
            if discard:
                try:
                    self._history.pop()
                except Exception as exc:
                    self._refresh_preview()
                    messagebox.showerror(
                        "无法更新撤销记录", f"移除失效的撤销记录失败：\n{exc}", parent=self
                    )
                    return
                self._refresh_preview(
                    notice="已移除失效的撤销记录（磁盘文件未改动）。", notice_kind="info"
                )
            else:
                self._update_action_states()
            return
        count = len(undo_plan.operations)
        confirmed = messagebox.askyesno(
            "确认撤销",
            f"将撤销上一次重命名，恢复 {count} 个文件的原名称。\n\n是否继续？",
            parent=self,
            icon="question",
            default="no",
        )
        if not confirmed:
            return
        if not self._execute_transaction(
            undo_plan, rollback_title="撤销未完全成功", failure_title="撤销失败"
        ):
            return
        history_warning: str | None = None
        try:
            self._history.pop()
        except Exception as exc:
            history_warning = str(exc)
        self._files.clear()
        self._refresh_preview(
            notice=f"已撤销上次重命名，恢复了 {count} 个文件的原名称。", notice_kind="success"
        )
        if history_warning is not None:
            messagebox.showwarning(
                "撤销记录未更新",
                f"文件已恢复原名称，但撤销记录更新失败：\n{history_warning}",
                parent=self,
            )

    def _on_delete_key(self, _event: tk.Event) -> str:
        self._remove_selected()
        return "break"

    def _on_ctrl_o(self, _event: tk.Event) -> str:
        self._add_files()
        return "break"

    def _on_f5(self, _event: tk.Event) -> str:
        self._refresh_preview()
        return "break"

    def _on_close(self) -> None:
        self._closing = True
        self._cancel_scheduled_refresh()
        self._cancel_scheduled_scrollbar_update()
        self.destroy()


def main() -> int:
    enable_dpi_awareness()
    app = BatchRenamerApp()
    app.mainloop()
    return 0
