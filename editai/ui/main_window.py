from __future__ import annotations

from pathlib import Path

import psutil
from PySide6.QtCore import QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QStackedWidget, QWidget)

from editai import APP_NAME
from editai.core.project import Project, ProjectError
from editai.ui.context import AppContext
from editai.ui.pages.assistant import AssistantPage
from editai.ui.pages.common import PlaceholderPage
from editai.ui.pages.editor import EditorPage
from editai.ui.pages.effects import EffectsPage
from editai.ui.pages.home import HomePage
from editai.ui.pages.multiview import MultiViewPage
from editai.ui.pages.projects import ProjectsPage
from editai.ui.pages.subtitles import SubtitlePage
from editai.ui.pages.templates import TemplatesPage
from editai.ui.pages.settings import SettingsPage
from editai.ui.pages.sounds import SoundLibraryPage

PAGES: list[tuple[str, str]] = [
    ("home", "ホーム"),
    ("projects", "プロジェクト一覧"),
    ("editor", "動画編集"),
    ("multiview", "複数視点編集"),
    ("subtitles", "字幕スタジオ"),
    ("effects", "演出スタジオ"),
    ("sounds", "音源ライブラリ"),
    ("templates", "テンプレート"),
    ("assistant", "AIアシスタント"),
    ("settings", "設定"),
]

PLACEHOLDERS = {
    "multiview": ("複数視点編集", "複数人がそれぞれの視点で録画した動画を、同じ時間軸で編集します。", "Phase 3 / 7",
                  ["1人1ファイルの読み込みと音声トラック（マイク/Discord/ゲーム音）の割り当て",
                   "音声波形などによる自動同期（確信度表示・手動修正）", "全視点の同時プレビュー",
                   "AIによる視点切り替え提案（理由表示・採用/修正/却下）"]),
    "subtitles": ("字幕スタジオ", "文字起こしと字幕・テロップの編集。", "Phase 5",
                  ["faster-whisper による文字起こし", "字幕の追加・分割・結合・一括修正",
                   "話者識別（各人のマイク音声を利用）", "SRT 入出力", "テロップデザインとテンプレート"]),
    "effects": ("演出スタジオ", "ズーム・揺れ・フラッシュなどの演出。", "Phase 8",
                ["演出ごとの強さ・速度・長さの調整", "AIによる演出提案（承認制）", "演出過多の警告"]),
    "sounds": ("音源ライブラリ", "登録済みのBGM・効果音の管理。", "Phase 8",
               ["フォルダ単位の登録", "カテゴリ・タグ・お気に入り・試聴", "ライセンス情報の記録",
                "インターネットから無断でダウンロードしません"]),
    "templates": ("テンプレート", "素材・テロップ・演出・編集スタイルのテンプレート。", "Phase 9",
                  ["5階層のテンプレート管理", "初期プリセット（エンタメ実況・シネマティック・Shorts・解説）",
                   "複製・編集・バージョン管理"]),
    "assistant": ("AIアシスタント", "自然言語で編集を相談できます。AIは提案のみ行い、適用はあなたが決めます。",
                  "Phase 4",
                  ["Ollama によるローカルAI（有料APIは不要）", "JSON編集プランの検証（Pydantic）とプレビュー",
                   "AIに任意のコードやコマンドを実行させない設計", "GPU / VRAM の監視と負荷制御"]),
}


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext | None = None):
        super().__init__()
        self.ctx = ctx or AppContext()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1100, 640)  # usable on 1366x768
        self.resize(1600, 900)

        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(170)
        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}

        self.home = HomePage(self.ctx)
        self.projects = ProjectsPage(self.ctx)
        self.editor = EditorPage(self.ctx)
        self.settings_page = SettingsPage(self.ctx)
        self.multiview = MultiViewPage(self.ctx)
        self.assistant = AssistantPage(self.ctx, focus_provider=self.editor.focus_range,
                                       sound_names=self.sound_names)
        self.subtitles = SubtitlePage(self.ctx, playhead=lambda: self.editor.preview.position)
        self.effects = EffectsPage(self.ctx, playhead=lambda: self.editor.preview.position,
                                   focus=self.editor.focus_range)
        self.sounds = SoundLibraryPage(self.ctx, playhead=lambda: self.editor.preview.position)
        self.templates = TemplatesPage(self.ctx, playhead=lambda: self.editor.preview.position)
        built = {"templates": self.templates, "home": self.home, "projects": self.projects, "editor": self.editor,
                 "multiview": self.multiview, "subtitles": self.subtitles, "effects": self.effects,
                 "sounds": self.sounds, "assistant": self.assistant, "settings": self.settings_page}
        for key, label in PAGES:
            page = built.get(key) or PlaceholderPage(*PLACEHOLDERS[key])
            self.pages[key] = page
            self.stack.addWidget(page)
            QListWidgetItem(label, self.nav).setData(256, key)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.nav)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        sb = self.statusBar()
        self.project_status = QLabel("プロジェクト未選択")
        self.autosave_status = QLabel("")
        self.resource_status = QLabel("")
        sb.addWidget(self.project_status)
        sb.addPermanentWidget(self.autosave_status)
        sb.addPermanentWidget(self.resource_status)
        self.ctx.message.connect(lambda m: sb.showMessage(m, 5000))
        self.ctx.autosaved.connect(lambda t: self.autosave_status.setText(f"自動保存 {t[-8:]}"))
        self.ctx.project_opened.connect(self._on_project_opened)
        self.ctx.project_closed.connect(lambda: self.project_status.setText("プロジェクト未選択"))

        for page in (self.home, self.projects):
            page.request_new_project.connect(self.new_project)
            page.request_open_project.connect(self.open_project)
        self.home.request_page.connect(self.go_to)

        self.ctx.seek_requested.connect(self._seek_in_editor)
        self._gpu_text = ""
        self._gpu_timer = QTimer(self)
        self._gpu_timer.timeout.connect(self._poll_gpu)
        self._gpu_timer.start(5000)
        self._poll_gpu()
        psutil.cpu_percent(None)
        self._res_timer = QTimer(self)
        self._res_timer.timeout.connect(self._update_resources)
        self._res_timer.start(2000)

    # ------------------------------------------------------------------
    def go_to(self, key: str) -> None:
        self.nav.setCurrentRow([k for k, _ in PAGES].index(key))

    def new_project(self) -> None:
        name, ok = QInputDialog.getText(self, "新規プロジェクト", "プロジェクト名:")
        if not ok:
            return
        try:
            self.ctx.new_project(name)
        except (ProjectError, OSError) as exc:
            QMessageBox.warning(self, "作成できません", str(exc))
            return
        self.go_to("editor")

    def open_project(self, path: str) -> None:
        try:
            project = self.ctx.open_project(Path(path))
        except (ProjectError, RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "開けません", str(exc))
            return
        self.go_to("editor")
        if project.crashed_last_time:
            QMessageBox.information(
                self, "前回の終了について",
                "このプロジェクトは前回正常に終了しませんでした。\n"
                "編集データは操作ごとに保存されています。問題がある場合は「プロジェクト一覧」→"
                "「バックアップから復元」で以前の状態に戻せます。")

    def _on_project_opened(self, project: Project) -> None:
        self.project_status.setText(f"プロジェクト: {project.name}   [{project.root}]")
        self.setWindowTitle(f"{project.name} - {APP_NAME}")

    def sound_names(self) -> list[str]:
        return self.ctx.library.names()

    def _seek_in_editor(self, t: float) -> None:
        self.go_to("editor")
        self.editor.preview.seek(t)

    def _poll_gpu(self) -> None:
        from editai.core.env_check import query_nvidia_gpus
        from editai.ui.workers import run_in_background

        def done(gpus):
            if not gpus:
                self._gpu_text = ""
                return
            g = gpus[0]
            free = g.vram_total_mb - g.vram_used_mb
            warn = "  ⚠GPU高負荷" if (g.utilization_pct or 0) > 90 or free < 1000 else ""
            self._gpu_text = (f"   GPU {g.utilization_pct if g.utilization_pct is not None else '-'}%  "
                              f"VRAM {g.vram_used_mb / 1024:.1f}/{g.vram_total_mb / 1024:.0f} GB{warn}")
        run_in_background(query_nvidia_gpus, owner=self, on_done=done)

    def _update_resources(self) -> None:
        vm = psutil.virtual_memory()
        self.resource_status.setText(
            f"CPU {psutil.cpu_percent(None):.0f}%   RAM {vm.used / 1024**3:.1f}/{vm.total / 1024**3:.0f} GB"
            + self._gpu_text)

    def closeEvent(self, event: QCloseEvent) -> None:
        try:
            self.ctx.shutdown()
            self.templates.close_store()
        finally:
            super().closeEvent(event)
