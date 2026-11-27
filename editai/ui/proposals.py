"""Proposal list: preview / edit / apply / reject (shared by AI, analysis, quality)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from editai.ai.plan import ACTION_LABEL, Proposal
from editai.timeline.ops import EditError
from editai.ui import theme
from editai.ui.context import AppContext
from editai.video.probe import format_duration

STATUS_JA = {"pending": "未確認", "applied": "適用済み", "rejected": "却下", "invalid": "使えない"}
SOURCE_JA = {"ai": "AI", "analysis": "分析", "quality": "品質", "multiview": "視点", "audio": "音声"}


def describe_target(p: Proposal) -> str:
    a = p.action
    if a.type == "cut_range":
        return f"−{a.end - a.start:.1f}秒"
    if a.type == "switch_view":
        return a.member
    if a.type in ("set_track_volume", "mute_track"):
        return a.track + (f" → {a.volume:.0%}" if a.type == "set_track_volume" else "")
    if a.type == "add_effect":
        return a.effect
    if a.type == "add_sound":
        return a.sound
    if a.type == "highlight":
        return a.title
    if a.type == "note":
        return a.text[:40]
    return ""


def time_text(p: Proposal) -> str:
    s, e = p.start, p.end
    if s is None:
        return "-"
    return format_duration(s) + (f" 〜 {format_duration(e)}" if e is not None else "")


class EditProposalDialog(QDialog):
    def __init__(self, p: Proposal, parent=None):
        super().__init__(parent)
        self.setWindowTitle("提案を修正")
        self.p = p
        form = QFormLayout(self)
        form.addRow("種類", QLabel(ACTION_LABEL.get(p.action.type, p.action.type)))
        self.fields: dict[str, QDoubleSpinBox] = {}
        for name, label, lo, hi in (("start", "開始（秒）", 0, 1e6), ("end", "終了（秒）", 0, 1e6),
                                    ("at", "位置（秒）", 0, 1e6), ("volume", "音量（倍）", 0, 4),
                                    ("strength", "強さ", 0, 1)):
            if hasattr(p.action, name):
                sp = QDoubleSpinBox()
                sp.setRange(lo, hi)
                sp.setDecimals(3)
                sp.setSingleStep(0.1)
                sp.setValue(getattr(p.action, name))
                self.fields[name] = sp
                form.addRow(label, sp)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def result_action(self):
        data = self.p.action.model_dump()
        data.update({k: sp.value() for k, sp in self.fields.items()})
        return type(self.p.action).model_validate(data)


class ProposalPanel(QWidget):
    def __init__(self, ctx: AppContext, sources: set[str] | None = None, title: str = ""):
        super().__init__()
        self.ctx = ctx
        self.sources = sources
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if title:
            t = QLabel(title)
            t.setObjectName("Dim")
            t.setWordWrap(True)
            lay.addWidget(t)
        top = QHBoxLayout()
        self.only_pending = QCheckBox("未確認のみ")
        self.only_pending.setChecked(True)
        self.only_pending.toggled.connect(self.refresh)
        top.addWidget(self.only_pending)
        top.addStretch(1)
        self.count = QLabel("")
        self.count.setObjectName("Dim")
        top.addWidget(self.count)
        lay.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["", "種類", "時間", "対象", "推奨度", "自然さ", "理由", "状態"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._preview(it))
        self.tree.setColumnWidth(0, 26)
        self.tree.setColumnWidth(1, 70)
        self.tree.setColumnWidth(2, 150)
        self.tree.setColumnWidth(6, 260)
        lay.addWidget(self.tree, 1)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setObjectName("Dim")
        self.tree.currentItemChanged.connect(lambda *_: self._show_detail())
        lay.addWidget(self.detail)
        btns = QHBoxLayout()
        self.b_all = QPushButton("全て選択")
        self.b_all.clicked.connect(self._check_all)
        self.b_preview = QPushButton("プレビュー")
        self.b_preview.setToolTip("提案の少し前から確認します（ダブルクリックでも可）")
        self.b_preview.clicked.connect(lambda: self._preview(self.tree.currentItem()))
        self.b_edit = QPushButton("修正…")
        self.b_edit.clicked.connect(self._edit)
        self.b_apply = QPushButton("チェックした提案を適用")
        self.b_apply.setObjectName("Primary")
        self.b_apply.clicked.connect(self.apply_checked)
        self.b_reject = QPushButton("却下")
        self.b_reject.clicked.connect(self.reject_checked)
        for b in (self.b_all, self.b_preview, self.b_edit):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(self.b_reject)
        btns.addWidget(self.b_apply)
        lay.addLayout(btns)
        ctx.proposals_changed.connect(self.refresh)
        ctx.project_opened.connect(lambda _p: self.refresh())
        ctx.project_closed.connect(self.refresh)
        self.refresh()

    def visible_proposals(self) -> list[Proposal]:
        out = []
        for p in self.ctx.proposals:
            if self.sources and p.source not in self.sources:
                continue
            if self.only_pending.isChecked() and p.status not in ("pending", "invalid"):
                continue
            out.append(p)
        return out

    def refresh(self) -> None:
        self.tree.clear()
        props = self.visible_proposals()
        for p in props:
            nat = "-" if p.naturalness is None else f"{p.naturalness * 100:.0f}%"
            it = QTreeWidgetItem(["", f"{SOURCE_JA.get(p.source, '')}・{ACTION_LABEL.get(p.action.type, '')}",
                                  time_text(p), describe_target(p), f"{p.action.confidence * 100:.0f}%",
                                  nat, p.action.reason or "", STATUS_JA[p.status]])
            it.setData(0, Qt.ItemDataRole.UserRole, p.id)
            if p.status == "pending":
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(0, Qt.CheckState.Unchecked)
            color = None
            if p.status == "invalid":
                color = theme.DANGER
            elif p.warnings or p.problems or (p.naturalness is not None and p.naturalness < 0.5):
                color = theme.WARN
            elif p.status != "pending":
                color = theme.TEXT_DIM
            if color:
                for c in range(8):
                    it.setForeground(c, QColor(color))
            it.setToolTip(6, p.action.reason)
            self.tree.addTopLevelItem(it)
        pending = sum(1 for p in props if p.status == "pending")
        self.count.setText(f"未確認 {pending} 件")

    def checked_ids(self) -> list[str]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.checkState(0) == Qt.CheckState.Checked:
                out.append(it.data(0, Qt.ItemDataRole.UserRole))
        if not out:
            out = [it.data(0, Qt.ItemDataRole.UserRole) for it in self.tree.selectedItems()]
        return out

    def _check_all(self) -> None:
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                it.setCheckState(0, Qt.CheckState.Checked)

    def _current(self) -> Proposal | None:
        it = self.tree.currentItem()
        return self.ctx.proposal(it.data(0, Qt.ItemDataRole.UserRole)) if it else None

    def _show_detail(self) -> None:
        p = self._current()
        if not p:
            self.detail.setText("")
            return
        lines = [p.action.reason]
        if p.context:
            lines.append(f"前後: {p.context}")
        lines += [f"✖ {x}" for x in p.problems]
        lines += [f"⚠ {x}" for x in p.warnings]
        self.detail.setText("\n".join(x for x in lines if x))

    def _preview(self, it) -> None:
        if not it:
            return
        p = self.ctx.proposal(it.data(0, Qt.ItemDataRole.UserRole))
        if p and p.start is not None:
            self.ctx.seek_requested.emit(max(0.0, p.start - 2.0))

    def _edit(self) -> None:
        p = self._current()
        if not p or p.status not in ("pending", "invalid"):
            return
        dlg = EditProposalDialog(p, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.ctx.replace_proposal_action(p.id, dlg.result_action())
            except Exception as exc:
                QMessageBox.warning(self, "修正", str(exc))

    def apply_checked(self) -> int:
        ids = self.checked_ids()
        if not ids:
            return 0
        try:
            n = self.ctx.apply_proposal_ids(ids)
        except (EditError, KeyError) as exc:
            QMessageBox.warning(self, "適用できません", str(exc))
            return 0
        self.ctx.message.emit(f"{n} 件の提案を適用しました（元に戻すで取り消せます）")
        return n

    def reject_checked(self) -> None:
        ids = self.checked_ids()
        if ids:
            self.ctx.reject_proposal_ids(ids)
