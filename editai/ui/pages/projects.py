from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from editai.core.project import ProjectError, delete_project_folder, restore_backup
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header


class ProjectsPage(QWidget):
    request_new_project = Signal()
    request_open_project = Signal(str)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(page_header(
            "プロジェクト一覧",
            "編集データは元動画とは別に保存されます。元の動画・音声ファイルは変更されません。"))

        bar = QHBoxLayout()
        self.b_new = QPushButton("新規作成")
        self.b_new.setObjectName("Primary")
        self.b_open = QPushButton("開く")
        self.b_browse = QPushButton("フォルダから開く…")
        self.b_restore = QPushButton("バックアップから復元…")
        self.b_capcut = QPushButton("CapCutプロジェクトを確認…")
        self.b_capcut.setToolTip("CapCutのプロジェクトを読み取りのみで確認します（書き込みはしません）")
        self.b_forget = QPushButton("一覧から外す")
        self.b_delete = QPushButton("プロジェクトを削除…")
        self.b_delete.setObjectName("Danger")
        for b in (self.b_new, self.b_open, self.b_browse, self.b_restore, self.b_capcut):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(self.b_forget)
        bar.addWidget(self.b_delete)
        lay.addLayout(bar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["名前", "最終使用", "場所"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(lambda *_: self._open_selected())
        lay.addWidget(self.table, 1)

        self.b_new.clicked.connect(self.request_new_project)
        self.b_open.clicked.connect(self._open_selected)
        self.b_browse.clicked.connect(self._browse)
        self.b_restore.clicked.connect(self._restore)
        self.b_capcut.clicked.connect(self._capcut)
        self.b_forget.clicked.connect(self._forget)
        self.b_delete.clicked.connect(self._delete)
        ctx.project_opened.connect(lambda _p: self.refresh())
        ctx.project_closed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        rows = self.ctx.store.recent_projects()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            name = r["name"] + ("" if r["exists"] else "（見つかりません）")
            for col, text in enumerate([name, r["last_opened"], r["path"]]):
                it = QTableWidgetItem(text)
                it.setData(Qt.ItemDataRole.UserRole, r["path"])
                self.table.setItem(i, col, it)

    def selected_path(self) -> Path | None:
        items = self.table.selectedItems()
        return Path(items[0].data(Qt.ItemDataRole.UserRole)) if items else None

    def _open_selected(self) -> None:
        p = self.selected_path()
        if p:
            self.request_open_project.emit(str(p))

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "プロジェクトフォルダを選択",
                                             str(self.ctx.settings.resolved_projects_dir()))
        if d:
            self.request_open_project.emit(d)

    def _is_open(self, p: Path) -> bool:
        return self.ctx.project is not None and self.ctx.project.root.resolve() == p.resolve()

    def _forget(self) -> None:
        p = self.selected_path()
        if p:
            self.ctx.store.forget_recent(p)
            self.refresh()

    def _restore(self) -> None:
        p = self.selected_path()
        if not p:
            return
        if self._is_open(p):
            QMessageBox.information(self, "復元", "開いているプロジェクトは復元できません。先に閉じてください。")
            return
        backups = sorted((p / "backups").glob("project-*.sqlite"), reverse=True)
        if not backups:
            QMessageBox.information(self, "復元", "このプロジェクトにはバックアップがありません。")
            return
        names = [b.name for b in backups]
        choice, ok = QInputDialog.getItem(self, "バックアップから復元",
                                          "復元するバックアップ（新しい順）:", names, 0, False)
        if not ok:
            return
        ans = QMessageBox.question(
            self, "復元の確認",
            f"{choice} の状態に戻しますか？\n現在のデータは別名で残されます。")
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            restore_backup(p, p / "backups" / choice)
        except (ProjectError, OSError) as exc:
            QMessageBox.warning(self, "復元に失敗", str(exc))
            return
        QMessageBox.information(self, "復元", "復元しました。")

    def _delete(self) -> None:
        p = self.selected_path()
        if not p:
            return
        if self._is_open(p):
            QMessageBox.information(self, "削除", "開いているプロジェクトは削除できません。先に閉じてください。")
            return
        ans = QMessageBox.warning(
            self, "プロジェクトの削除",
            f"次のプロジェクトの編集データとバックアップを完全に削除します。\n\n{p}\n\n"
            "元の動画・音声ファイルは削除されません。\nこの操作は取り消せません。削除しますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_project_folder(p)
        except (ProjectError, OSError) as exc:
            QMessageBox.warning(self, "削除できません", str(exc))
            return
        self.ctx.store.forget_recent(p)
        self.refresh()

    def _capcut(self) -> None:
        from editai.ui.capcut_dialog import inspect_capcut_project
        inspect_capcut_project(self)
