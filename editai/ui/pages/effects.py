"""演出スタジオ: zoom / shake / flash / fade / freeze / transition / highlight box."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from editai.ai.plan import AddEffect, Proposal
from editai.effects import model as fx
from editai.render.ffmpeg_render import RenderSettings, render_timeline
from editai.timeline.ops import EditError
from editai.ui import theme
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.proposals import ProposalPanel
from editai.ui.workers import run_with_progress
from editai.video.probe import format_duration

DEFAULT_LEN = {"zoom_in": 1.0, "zoom_out": 1.0, "scale": 2.0, "shake": 0.6, "flash": 0.3,
               "fade_in": 1.0, "fade_out": 1.0, "freeze": 1.0, "transition": 0.6, "highlight_box": 2.0}
PARAMS = [("start", "開始（秒）", 0, 1e6, 0.1), ("end", "終了（秒）", 0, 1e6, 0.1),
          ("strength", "強さ", 0, 1, 0.05), ("speed", "速度", 0.1, 10, 0.1),
          ("zoom", "拡大率", 1, 4, 0.05), ("amplitude", "揺れ幅（px）", 0, 200, 1),
          ("opacity", "透明度", 0, 1, 0.05), ("cx", "中心X", 0, 1, 0.05), ("cy", "中心Y", 0, 1, 0.05),
          ("w", "枠の幅", 0.01, 1, 0.05), ("h", "枠の高さ", 0.01, 1, 0.05)]


def suggest_effects(analysis: dict, basis: str, duration: float) -> list[Proposal]:
    """Few, meaningful effects at highlights (zoom on reactions, flash on big events)."""
    out = []
    for h in (analysis.get("highlights") or [])[:8]:
        t = h["start"] + min(2.0, (h["end"] - h["start"]) / 3)
        out.append(Proposal(source="analysis", basis=basis, action=AddEffect(
            effect="zoom_in", start=t, end=min(duration, t + 0.8), strength=0.5,
            reason=f"見どころ「{h.get('label', '')[:15]}」でリアクションを強調", confidence=0.45)))
    for ev in (analysis.get("events") or [])[:4]:
        out.append(Proposal(source="analysis", basis=basis, action=AddEffect(
            effect="flash", start=ev["start"], end=min(duration, ev["start"] + 0.3), strength=0.4,
            reason="画面に大きな変化がある瞬間（ゲーム内の出来事）", confidence=0.3)))
    return out


class EffectsPage(QWidget):
    preview_ready = Signal(str)

    def __init__(self, ctx: AppContext, playhead=lambda: 0.0, focus=lambda: None):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.playhead = playhead
        self.focus = focus
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header("演出スタジオ", "演出はAIが提案しても、あなたが承認するまで適用されません。"
                                                  "書き出し時にFFmpegで正確に描画されます。"))
        bar = QHBoxLayout()
        self.type = QComboBox()
        for k, v in fx.EFFECT_JA.items():
            self.type.addItem(v, k)
        bar.addWidget(self.type)
        for text, fn in (("再生位置に追加", self.add_at_playhead), ("IN〜OUTに追加", self.add_in_range),
                         ("削除", self.delete_selected), ("AIで演出を提案", self.suggest),
                         ("この部分をプレビュー", self.preview_range)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(f"color: {theme.WARN};")
        lay.addWidget(self.warn)

        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["種類", "開始", "終了", "強さ", "提案元"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._load_params)
        self.table.cellDoubleClicked.connect(lambda r, _c: self._jump(r))
        ll.addWidget(self.table, 2)
        self.panel = ProposalPanel(ctx, title="演出の提案")
        self.panel.sources = {"analysis", "ai"}
        ll.addWidget(self.panel, 1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        g = QGroupBox("選択中の演出")
        form = QFormLayout(g)
        self.fields: dict[str, QDoubleSpinBox] = {}
        for key, label, lo, hi, step in PARAMS:
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setDecimals(3 if key in ("start", "end") else 2)
            self.fields[key] = sp
            form.addRow(label, sp)
        b = QPushButton("変更を適用")
        b.setObjectName("Primary")
        b.clicked.connect(self.apply_params)
        form.addRow(b)
        rl.addWidget(g)
        defaults = fx.Effect(type="zoom_in", start=0, end=1)
        for k, sp in self.fields.items():
            sp.setValue(getattr(defaults, k))
        self.video = QVideoWidget()
        self.video.setMinimumSize(320, 180)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(QAudioOutput(self))
        self.player.setVideoOutput(self.video)
        rl.addWidget(self.video, 1)
        split.addWidget(right)
        split.setSizes([700, 420])
        lay.addWidget(split, 1)
        self._tmp = Path(tempfile.mkdtemp(prefix="editai_fxprev_"))
        ctx.timeline_changed.connect(self.refresh)
        ctx.project_opened.connect(lambda _p: self.refresh())

    def _tl(self):
        return self.ctx.session.timeline if self.ctx.session else None

    def _edit(self, label: str, fn, /, *args, **kwargs):
        try:
            return self.ctx.edit(label, fn, *args, **kwargs)
        except EditError as exc:
            if self.isVisible():
                QMessageBox.information(self, label, str(exc))
            self.ctx.message.emit(str(exc))

    def refresh(self) -> None:
        tl = self._tl()
        if tl is None:
            return
        effs = fx.get_effects(tl)
        self.table.setRowCount(len(effs))
        for r, e in enumerate(effs):
            for c, v in enumerate([fx.EFFECT_JA[e.type], format_duration(e.start), format_duration(e.end),
                                   f"{e.strength:.2f}", {"user": "手動", "ai": "AI", "analysis": "分析"}.get(e.source, e.source)]):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, e.id)
                self.table.setItem(r, c, it)
        self.warn.setText("\n".join(f"⚠ {w}" for w in fx.overuse_warnings(effs, tl.duration)))

    def selected_ids(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]

    def _jump(self, row: int) -> None:
        effs = fx.get_effects(self._tl())
        if row < len(effs):
            self.ctx.seek_requested.emit(max(0.0, effs[row].start - 1.0))

    def add_at_playhead(self) -> None:
        t = self.playhead()
        k = self.type.currentData()
        self._edit(f"演出を追加: {fx.EFFECT_JA[k]}", fx.add_effect, k, t, t + DEFAULT_LEN[k])

    def add_in_range(self) -> None:
        r = self.focus()
        if not r:
            QMessageBox.information(self, "演出", "動画編集画面で IN と OUT を指定してください。")
            return
        k = self.type.currentData()
        self._edit(f"演出を追加: {fx.EFFECT_JA[k]}", fx.add_effect, k, r[0], r[1])

    def delete_selected(self) -> None:
        ids = self.selected_ids()
        if ids:
            self._edit(f"演出を削除（{len(ids)}件）", fx.delete_effects, ids)

    def _load_params(self) -> None:
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        e = next((x for x in fx.get_effects(self._tl()) if x.id == ids[0]), None)
        if e:
            for k, sp in self.fields.items():
                sp.setValue(getattr(e, k))

    def apply_params(self) -> None:
        ids = self.selected_ids()
        if len(ids) == 1:
            self._edit("演出の設定を変更", fx.update_effect, ids[0],
                       **{k: sp.value() for k, sp in self.fields.items()})

    def suggest(self) -> None:
        tl = self._tl()
        if tl is None or not self.ctx.project:
            return
        analysis = self.ctx.project.get_state("analysis", {}) or {}
        if not analysis.get("highlights") and not analysis.get("events"):
            QMessageBox.information(self, "演出の提案", "先に動画編集画面で「動画を分析」を実行してください。")
            return
        props = suggest_effects(analysis, tl.fingerprint(), tl.duration)
        self.ctx.add_proposals(props)
        self.ctx.message.emit(f"演出の提案 {len(props)} 件（承認するまで適用されません）")

    def preview_range(self) -> None:
        tl = self._tl()
        if tl is None or tl.duration <= 0:
            return
        r = self.focus() or (max(0.0, self.playhead() - 2.0), min(tl.duration, self.playhead() + 3.0))
        a, b = r
        part = tl.model_copy(deep=True)
        from editai.timeline import ops
        if b < part.duration - 0.05:
            ops.delete_range(part, b, part.duration)
        if a > 0.05:
            ops.delete_range(part, 0.0, a)
        paths = {m.id: m.path for m in self.ctx.project.list_media()}
        out = self._tmp / "preview.mp4"
        run_with_progress(self, "プレビューを作成中…", render_timeline, part, paths, out,
                          RenderSettings.preview(), self.ctx.settings.ffmpeg_path or None,
                          on_done=self._play_preview,
                          on_error=lambda m: QMessageBox.warning(self, "プレビュー", m))

    def _play_preview(self, path) -> None:
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()
        self.preview_ready.emit(str(path))
