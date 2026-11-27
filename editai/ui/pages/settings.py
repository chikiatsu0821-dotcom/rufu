from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from editai.ai.ollama_client import OllamaError, ensure_local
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
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        inner = QWidget()
        inner.setObjectName("Page")
        scroll.setWidget(inner)
        lay = QVBoxLayout(inner)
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
        self.ollama = QLineEdit()
        self.ollama.setToolTip("このPC上の Ollama のみ指定できます（外部送信防止）")
        form.addRow("Ollama のアドレス", self.ollama)
        self.cache_limit = QDoubleSpinBox()
        self.cache_limit.setRange(0.5, 2000)
        self.cache_limit.setSuffix(" GB")
        self.cache_limit.setToolTip("プロジェクトごとのキャッシュ（音声解析など）の上限。古いものから自動削除します。")
        form.addRow("キャッシュ上限", self.cache_limit)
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
        lay.addWidget(env, 1)

        hist = QGroupBox("AI提案の採用・却下の履歴")
        hl = QVBoxLayout(hist)
        info = QLabel("提案の並び順を調整するためだけに使います（勝手に適用することはありません）。")
        info.setObjectName("Dim")
        hl.addWidget(info)
        self.history_text = QPlainTextEdit()
        self.history_text.setReadOnly(True)
        self.history_text.setMinimumHeight(140)
        hl.addWidget(self.history_text)
        hb = QHBoxLayout()
        b_show = QPushButton("履歴を表示")
        b_show.clicked.connect(self.show_history)
        b_reset = QPushButton("履歴をリセット…")
        b_reset.setObjectName("Danger")
        b_reset.clicked.connect(self.reset_history)
        hb.addWidget(b_show)
        hb.addStretch(1)
        hb.addWidget(b_reset)
        hl.addLayout(hb)
        lay.addWidget(hist)

        self.load(ctx.settings)

    def load(self, s: Settings) -> None:
        self.projects_dir.setText(s.projects_dir)
        self.autosave.setValue(s.autosave_interval_sec)
        self.backups.setValue(s.backups_keep)
        self.mode.setCurrentIndex(self.mode.findData(s.performance_mode.value))
        self.ffprobe.setText(s.ffprobe_path)
        self.ffmpeg.setText(s.ffmpeg_path)
        self.ollama.setText(s.ollama_host)
        self.cache_limit.setValue(s.cache_limit_gb)

    def save(self) -> None:
        try:
            s = self.ctx.settings.model_copy(update={})
            s = Settings(**{**s.model_dump(),
                            "projects_dir": self.projects_dir.text().strip(),
                            "autosave_interval_sec": self.autosave.value(),
                            "backups_keep": self.backups.value(),
                            "performance_mode": self.mode.currentData(),
                            "ffprobe_path": self.ffprobe.text().strip(),
                            "ffmpeg_path": self.ffmpeg.text().strip(),
                            "ollama_host": ensure_local(self.ollama.text().strip() or
                                                        "http://127.0.0.1:11434"),
                            "cache_limit_gb": self.cache_limit.value()})
            s.resolved_projects_dir()
        except (OllamaError, Exception) as exc:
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

    def show_history(self) -> None:
        rows = self.ctx.store.decision_history()
        rates = self.ctx.store.acceptance_rates()
        lines = ["種類ごとの採用率: " + ", ".join(f"{k} {a}/{t}" for k, (a, t) in rates.items())] if rates else []
        lines += [f"{r['at']}  {'採用' if r['accepted'] else '却下'}  {r['source']}/{r['action_type']}  {r['detail']}"
                  for r in rows]
        self.history_text.setPlainText("\n".join(lines) or "履歴はありません。")

    def reset_history(self) -> None:
        ans = QMessageBox.question(self, "履歴のリセット", "AI提案の採用・却下の履歴をすべて削除しますか？")
        if ans == QMessageBox.StandardButton.Yes:
            self.ctx.store.reset_decisions()
            self.show_history()
