"""テンプレートライブラリ: 5 tiers, edit (JSON), versions, presets, apply."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from editai.subtitles.model import get_subs
from editai.templates import apply as tapply
from editai.templates.store import MODELS, TIER_JA, TemplateStore
from editai.timeline.ops import EditError
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header


class TemplatesPage(QWidget):
    def __init__(self, ctx: AppContext, playhead=lambda: 0.0):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.playhead = playhead
        self.store = TemplateStore(ctx.store.path.parent / "templates.sqlite")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header("テンプレート", "素材・テロップ・演出・演出セット・編集スタイルの5種類。"
                                                  "初期プリセットも自由に変更・複製・削除できます（「初期プリセットを復元」で戻せます）。"))
        bar = QHBoxLayout()
        self.tier = QComboBox()
        self.tier.addItem("すべて", None)
        for k, v in TIER_JA.items():
            self.tier.addItem(v, k)
        self.tier.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.tier)
        self.search = QLineEdit()
        self.search.setPlaceholderText("検索")
        self.search.textChanged.connect(self.refresh)
        bar.addWidget(self.search)
        for text, fn in (("現在のテロップから作成", self.from_caption),
                         ("現在の編集スタイルを保存", self.from_style),
                         ("JSON読み込み…", self.import_json), ("初期プリセットを復元", self.restore)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["種類", "名前", "版", "プリセット", "更新"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._load)
        split.addWidget(self.table)
        right = QWidget()
        rl = QVBoxLayout(right)
        self.title = QLabel("")
        rl.addWidget(self.title)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("テンプレートの内容（JSON）。保存時に内容を検証します。")
        rl.addWidget(self.editor, 1)
        row = QHBoxLayout()
        for text, fn, obj in (("適用", self.apply, "Primary"), ("保存", self.save, ""), ("複製", self.duplicate, ""),
                              ("名前変更", self.rename, ""), ("履歴…", self.history, ""),
                              ("JSON書き出し…", self.export_json, ""), ("削除", self.delete, "Danger")):
            b = QPushButton(text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            row.addWidget(b)
        rl.addLayout(row)
        split.addWidget(right)
        split.setSizes([520, 600])
        lay.addWidget(split, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = self.store.list(self.tier.currentData(), self.search.text().strip())
        self.table.setRowCount(len(rows))
        for r, t in enumerate(rows):
            for c, v in enumerate([TIER_JA[t["tier"]], t["name"], str(t["version"]),
                                   "●" if t["preset"] else "", t["updated"][:16]]):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, (t["tier"], t["name"], t["id"]))
                self.table.setItem(r, c, it)

    def current(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return self.table.item(rows[0], 0).data(Qt.ItemDataRole.UserRole) if rows else None

    def _load(self) -> None:
        cur = self.current()
        if not cur:
            return
        tier, name, _ = cur
        data = self.store.get(tier, name)
        self.title.setText(f"{TIER_JA[tier]}: {name}")
        self.editor.setPlainText(json.dumps(json.loads(data.model_dump_json()), ensure_ascii=False, indent=2))

    def save(self) -> None:
        cur = self.current()
        if not cur:
            return
        try:
            self.store.save(cur[0], cur[1], json.loads(self.editor.toPlainText()))
        except Exception as exc:
            QMessageBox.warning(self, "保存できません", str(exc))
            return
        self.refresh()

    def duplicate(self) -> None:
        cur = self.current()
        if not cur:
            return
        name, ok = QInputDialog.getText(self, "複製", "新しい名前:", text=f"{cur[1]} のコピー")
        if ok and name.strip():
            try:
                self.store.duplicate(cur[0], cur[1], name.strip())
            except ValueError as exc:
                QMessageBox.warning(self, "複製", str(exc))
            self.refresh()

    def rename(self) -> None:
        cur = self.current()
        if not cur:
            return
        name, ok = QInputDialog.getText(self, "名前変更", "新しい名前:", text=cur[1])
        if ok and name.strip() and name.strip() != cur[1]:
            try:
                self.store.rename(cur[0], cur[1], name.strip())
            except ValueError as exc:
                QMessageBox.warning(self, "名前変更", str(exc))
            self.refresh()

    def delete(self) -> None:
        cur = self.current()
        if cur and QMessageBox.question(self, "削除", f"「{cur[1]}」を削除しますか？") == QMessageBox.StandardButton.Yes:
            self.store.delete(cur[0], cur[1])
            self.refresh()

    def history(self) -> None:
        cur = self.current()
        if not cur:
            return
        vers = self.store.versions(cur[2])
        items = [f"版 {v['version']}  {v['at']}" for v in vers]
        choice, ok = QInputDialog.getItem(self, "バージョン履歴", "この版に戻す:", items, 0, False)
        if ok:
            self.store.revert(cur[2], vers[items.index(choice)]["version"])
            self.refresh()

    def restore(self) -> None:
        n = self.store.restore_presets()
        self.refresh()
        self.ctx.message.emit(f"初期プリセット {n} 件を復元しました")

    def export_json(self) -> None:
        cur = self.current()
        if not cur:
            return
        path, _ = QFileDialog.getSaveFileName(self, "書き出し", f"{cur[1]}.json", "JSON (*.json)")
        if path:
            self.store.export_json(cur[0], cur[1], Path(path))

    def import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "読み込み", "", "JSON (*.json)")
        if path:
            try:
                self.store.import_json(Path(path))
            except Exception as exc:
                QMessageBox.warning(self, "読み込めません", str(exc))
            self.refresh()

    def from_caption(self) -> None:
        if not self.ctx.session:
            return
        name, ok = QInputDialog.getText(self, "テロップテンプレート", "名前:")
        if ok and name.strip():
            self.store.save("caption", name, get_subs(self.ctx.session.timeline).default_style)
            self.refresh()

    def from_style(self) -> None:
        st = tapply.current_style(self.ctx.session.timeline) if self.ctx.session else None
        if st is None:
            QMessageBox.information(self, "編集スタイル", "プロジェクトに編集スタイルがまだ適用されていません。")
            return
        name, ok = QInputDialog.getText(self, "編集スタイル", "名前:")
        if ok and name.strip():
            self.store.save("style", name, st)
            self.refresh()

    def apply(self) -> None:
        cur = self.current()
        if not cur or not self.ctx.session:
            return
        tier, name, _ = cur
        data = self.store.get(tier, name)
        try:
            if tier == "style":
                cap = self.store.get("caption", data.caption_template) if data.caption_template else None
                self.ctx.edit(f"編集スタイル「{name}」を適用", tapply.apply_style, data, name, cap)
            elif tier == "caption":
                self.ctx.edit(f"テロップ「{name}」を適用", tapply.apply_caption, data)
            elif tier == "effect":
                self.ctx.edit(f"演出「{name}」を追加", tapply.apply_effect, data, self.playhead())
            elif tier == "effect_set":
                self.ctx.edit(f"演出セット「{name}」を追加", tapply.apply_effect_set, data, self.playhead())
            elif tier == "material":
                QMessageBox.information(self, "素材テンプレート", "素材のファイル:\n" + "\n".join(data.files) +
                                        "\n\n「動画編集」の素材追加から読み込んでください（元ファイルは変更しません）。")
                return
        except EditError as exc:
            QMessageBox.warning(self, "適用できません", str(exc))
            return
        self.ctx.message.emit(f"「{name}」を適用しました（元に戻すで取り消せます）")

    def close_store(self) -> None:
        self.store.close()


assert set(MODELS) == set(TIER_JA)
