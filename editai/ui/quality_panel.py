"""Quality check panel (editor tab): list issues, jump to them, apply offered fixes."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from editai.quality.check import apply_fix, run_quality
from editai.timeline.ops import EditError
from editai.ui import theme
from editai.ui.context import AppContext
from editai.ui.workers import run_with_progress
from editai.video.probe import format_duration

SEV = {"error": ("問題", theme.DANGER), "warning": ("注意", theme.WARN), "info": ("確認", theme.TEXT_DIM)}


class QualityPanel(QWidget):
    checked = Signal(object)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.report = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        b = QPushButton("品質チェック")
        b.setObjectName("Primary")
        b.clicked.connect(self.run)
        row.addWidget(b)
        self.summary = QLabel("")
        self.summary.setObjectName("Dim")
        row.addWidget(self.summary, 1)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["", "時間", "分類", "内容"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 40)
        self.tree.setColumnWidth(1, 80)
        self.tree.itemDoubleClicked.connect(self._jump)
        lay.addWidget(self.tree, 1)
        self.b_fix = QPushButton("選んだ問題を修正")
        self.b_fix.clicked.connect(self.fix_selected)
        lay.addWidget(self.b_fix)
        hint = QLabel("修正は1件ずつ、確認してから適用します（元に戻すで取り消せます）。")
        hint.setObjectName("Dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)

    def run(self) -> None:
        if not self.ctx.project or not self.ctx.session:
            return
        tl = self.ctx.session.timeline.model_copy(deep=True)
        paths = {m.id: m.path for m in self.ctx.project.list_media()}
        project = self.ctx.project
        library = self.ctx.library
        # project / library objects are used on the UI thread only: audio part in the worker
        def work(progress=None, cancel=None):
            return run_quality(tl, None, None, paths, project.root / "cache",
                               self.ctx.settings.ffmpeg_path or None, True, progress, cancel)

        def done(rep):
            extra = run_quality(tl, project, library, with_audio=False)
            seen = {i.message for i in rep.issues}
            rep.issues += [i for i in extra.issues if i.message not in seen]
            self.show_report(rep)

        run_with_progress(self, "品質チェック中…", work, on_done=done,
                          on_error=lambda m: QMessageBox.warning(self, "品質チェック", m))

    def show_report(self, rep) -> None:
        self.report = rep
        self.tree.clear()
        for i, issue in enumerate(rep.issues):
            label, color = SEV[issue.severity]
            it = QTreeWidgetItem([label, format_duration(issue.time) if issue.time is not None else "-",
                                  issue.category, issue.message + ("  [修正案あり]" if issue.fix else "")])
            it.setForeground(0, QColor(color))
            it.setData(0, Qt.ItemDataRole.UserRole, i)
            it.setToolTip(3, issue.message)
            self.tree.addTopLevelItem(it)
        c = rep.counts
        self.summary.setText(f"問題 {c['error']} / 注意 {c['warning']} / 確認 {c['info']}"
                             if rep.issues else "問題は見つかりませんでした。")
        self.checked.emit(rep)

    def _issue(self, it):
        return self.report.issues[it.data(0, Qt.ItemDataRole.UserRole)] if it and self.report else None

    def _jump(self, it, _col=0) -> None:
        issue = self._issue(it)
        if issue and issue.time is not None:
            self.ctx.seek_requested.emit(max(0.0, issue.time - 1.0))

    def fix_selected(self) -> None:
        issue = self._issue(self.tree.currentItem())
        if issue is None:
            return
        if issue.fix is None:
            QMessageBox.information(self, "修正", "この問題には自動の修正案がありません。手動で調整してください。")
            return
        label, op, kwargs = issue.fix
        if QMessageBox.question(self, "修正の確認", f"{issue.message}\n\n→ {label}\n\n適用しますか？") \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            self.ctx.edit(f"品質修正: {label}", apply_fix, op, kwargs)
        except EditError as exc:
            QMessageBox.warning(self, "修正できません", str(exc))
            return
        self.ctx.store.record_decision("quality", op, True, issue.message)
        self.tree.currentItem().setText(3, issue.message + "  [修正済み]")
        issue.fix = None
