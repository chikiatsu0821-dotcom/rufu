from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from editai import APP_NAME, __version__
from editai.core import env_check
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header, panel
from editai.ui.workers import run_in_background


class HomePage(QWidget):
    request_new_project = Signal()
    request_open_project = Signal(str)
    request_page = Signal(str)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(page_header(
            f"{APP_NAME}", f"v{__version__} ・ AIが提案し、あなたが決める動画編集アシスタント"))

        actions = QHBoxLayout()
        b_new = QPushButton("新規プロジェクト")
        b_new.setObjectName("Primary")
        b_new.clicked.connect(self.request_new_project)
        b_list = QPushButton("プロジェクト一覧")
        b_list.clicked.connect(lambda: self.request_page.emit("projects"))
        b_set = QPushButton("設定・環境チェック")
        b_set.clicked.connect(lambda: self.request_page.emit("settings"))
        for b in (b_new, b_list, b_set):
            actions.addWidget(b)
        actions.addStretch(1)
        lay.addLayout(actions)

        row = QHBoxLayout()
        self.recent = QListWidget()
        self.recent.itemActivated.connect(
            lambda it: self.request_open_project.emit(it.data(256)))
        recent_title = QLabel("最近のプロジェクト（ダブルクリックで開く）")
        recent_title.setObjectName("Dim")
        row.addWidget(panel(recent_title, self.recent), 3)

        self.env_label = QLabel("環境を確認しています…")
        self.env_label.setWordWrap(True)
        self.env_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        env_title = QLabel("環境")
        env_title.setObjectName("Dim")
        env_panel = panel(env_title, self.env_label)
        env_panel.layout().addStretch(1)
        row.addWidget(env_panel, 2)
        lay.addLayout(row, 1)

        ctx.project_opened.connect(lambda _p: self.refresh())
        ctx.project_closed.connect(self.refresh)
        self.refresh()
        self.check_environment()

    def refresh(self) -> None:
        self.recent.clear()
        for r in self.ctx.store.recent_projects()[:10]:
            suffix = "" if r["exists"] else "  （見つかりません）"
            it = QListWidgetItem(f"{r['name']}    {r['last_opened']}{suffix}")
            it.setData(256, r["path"])
            self.recent.addItem(it)

    def check_environment(self) -> None:
        s = self.ctx.settings
        run_in_background(env_check.collect, s.ffmpeg_path, s.ffprobe_path, owner=self,
                          on_done=self._show_env,
                          on_error=lambda m: self.env_label.setText(f"環境確認に失敗: {m}"))

    def _show_env(self, r: env_check.EnvReport) -> None:
        gpu = (f"{r.gpus[0].name} / VRAM {round(r.gpus[0].vram_total_mb / 1024)} GB"
               if r.gpus else "NVIDIA GPU 未検出")
        lines = [
            f"FFmpeg: {'OK' if r.ffmpeg.found and r.ffprobe.found else '未検出'}",
            f"Ollama: {'起動中' if r.ollama_server_running else ('停止中' if r.ollama.found else '未検出')}",
            f"GPU: {gpu}",
            f"RAM: {r.ram_total_gb} GB",
        ]
        if r.warnings:
            lines.append("")
            lines += [f"⚠ {w}" for w in r.warnings]
        self.env_label.setText("\n".join(lines))
