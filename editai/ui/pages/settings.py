from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from editai.core import env_check
from editai.core.config import PERFORMANCE_MODE_LABELS, PerformanceMode, Settings, data_dir
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.workers import run_in_background


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(page_header("設定", f"データフォルダ: {data_dir()}"))

        g = QGroupBox("保存・動作")
        form = QFormLayout(g)
        self.projects_dir = QLineEdit()
        self.projects_dir.setPlaceholderText(str(ctx.settings.resolved_projects_dir()))
        browse = QPushButton("参照…")
        browse.clicked.connect(self._browse_projects)
        row = QHBoxLayout()
        row.addWidget(self.projects_dir, 1)
        row.addWidget(browse)
        form.addRow("プロジェクトの保存先", row)
        self.autosave = QSpinBox()
        self.autosave.setRange(10, 3600)
        self.autosave.setSuffix(" 秒")
        form.addRow("自動保存の間隔", self.autosave)
        self.backups = QSpinBox()
        self.backups.setRange(1, 100)
        self.backups.setSuffix(" 件")
        form.addRow("バックアップ保持数", self.backups)
        self.mode = QComboBox()
        for m in PerformanceMode:
            self.mode.addItem(PERFORMANCE_MODE_LABELS[m], m.value)
        self.mode.setToolTip("AI処理の負荷制御は Phase 4 で有効になります（現在は設定の保存のみ）。")
        form.addRow("動作モード", self.mode)
        self.ffprobe = QLineEdit()
        self.ffprobe.setPlaceholderText("空欄ならPATHから自動検出")
        form.addRow("ffprobe の場所", self.ffprobe)
        self.ffmpeg = QLineEdit()
        self.ffmpeg.setPlaceholderText("空欄ならPATHから自動検出")
        form.addRow("ffmpeg の場所", self.ffmpeg)
        save = QPushButton("設定を保存")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        form.addRow("", save)
        lay.addWidget(g)

        env = QGroupBox("環境チェック")
        el = QVBoxLayout(env)
        self.env_text = QPlainTextEdit()
        self.env_text.setReadOnly(True)
        self.env_text.setPlaceholderText("「環境を確認」を押すと、Python・GPU・FFmpeg・Ollama の状態を表示します。")
        b = QPushButton("環境を確認")
        b.clicked.connect(self.run_env_check)
        el.addWidget(b)
        el.addWidget(self.env_text)
        note = QLabel("AI提案の採用・却下履歴の確認とリセットは Phase 4 で追加予定です。")
        note.setObjectName("Dim")
        el.addWidget(note)
        lay.addWidget(env, 1)

        self.load(ctx.settings)

    def load(self, s: Settings) -> None:
        self.projects_dir.setText(s.projects_dir)
        self.autosave.setValue(s.autosave_interval_sec)
        self.backups.setValue(s.backups_keep)
        self.mode.setCurrentIndex(self.mode.findData(s.performance_mode.value))
        self.ffprobe.setText(s.ffprobe_path)
        self.ffmpeg.setText(s.ffmpeg_path)

    def save(self) -> None:
        try:
            s = self.ctx.settings.model_copy(update={})
            s = Settings(**{**s.model_dump(),
                            "projects_dir": self.projects_dir.text().strip(),
                            "autosave_interval_sec": self.autosave.value(),
                            "backups_keep": self.backups.value(),
                            "performance_mode": self.mode.currentData(),
                            "ffprobe_path": self.ffprobe.text().strip(),
                            "ffmpeg_path": self.ffmpeg.text().strip()})
            s.resolved_projects_dir()
        except Exception as exc:
            QMessageBox.warning(self, "設定エラー", str(exc))
            return
        self.ctx.update_settings(s)
        self.ctx.message.emit("設定を保存しました")

    def _browse_projects(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "プロジェクトの保存先",
                                             str(self.ctx.settings.resolved_projects_dir()))
        if d:
            self.projects_dir.setText(d)

    def run_env_check(self) -> None:
        self.env_text.setPlainText("確認中…")
        s = self.ctx.settings
        run_in_background(env_check.collect, s.ffmpeg_path, s.ffprobe_path, owner=self,
                          on_done=lambda r: self.env_text.setPlainText(env_check.format_report(r)),
                          on_error=lambda m: self.env_text.setPlainText(f"失敗: {m}"))
