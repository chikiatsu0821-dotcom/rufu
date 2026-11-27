"""Properties of the selected clips (volume, fades, enabled, label)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from editai.timeline.model import Clip, Timeline
from editai.video.probe import format_duration


class ClipInspector(QWidget):
    apply_requested = Signal(list, dict)   # clip ids, props

    def __init__(self):
        super().__init__()
        self.ids: list[str] = []
        lay = QVBoxLayout(self)
        self.title = QLabel("クリップ")
        self.title.setObjectName("Dim")
        lay.addWidget(self.title)
        form = QFormLayout()
        self.label = QLineEdit()
        self.enabled = QCheckBox("有効")
        self.volume = QSpinBox()
        self.volume.setRange(0, 400)
        self.volume.setSuffix(" %")
        self.fade_in = QDoubleSpinBox()
        self.fade_out = QDoubleSpinBox()
        for f in (self.fade_in, self.fade_out):
            f.setRange(0, 60)
            f.setDecimals(2)
            f.setSingleStep(0.1)
            f.setSuffix(" 秒")
        self.position = QLabel("-")
        self.source = QLabel("-")
        self.source.setWordWrap(True)
        form.addRow("名前", self.label)
        form.addRow("", self.enabled)
        form.addRow("音量", self.volume)
        form.addRow("フェードイン", self.fade_in)
        form.addRow("フェードアウト", self.fade_out)
        form.addRow("位置 / 長さ", self.position)
        form.addRow("元素材の範囲", self.source)
        lay.addLayout(form)
        b = QPushButton("適用")
        b.setObjectName("Primary")
        b.clicked.connect(self._apply)
        lay.addWidget(b)
        lay.addStretch(1)

    def show_clips(self, tl: Timeline, ids: list[str], names: dict[int, str]) -> None:
        self.ids = [i for i in ids if any(c.id == i for c in tl.clips)]
        if not self.ids:
            return
        c: Clip = tl.clip(self.ids[0])
        multi = len(self.ids) > 1
        self.title.setText(f"{len(self.ids)} 件のクリップ（先頭の値を表示）" if multi
                           else names.get(c.media_id, ""))
        self.label.setText(c.label)
        self.label.setEnabled(not multi)
        self.enabled.setChecked(c.enabled)
        self.volume.setValue(int(round(c.volume * 100)))
        self.fade_in.setValue(c.fade_in)
        self.fade_out.setValue(c.fade_out)
        self.position.setText(f"{format_duration(c.start)} / {format_duration(c.duration)}")
        self.source.setText(f"{format_duration(c.in_point)} 〜 {format_duration(c.out_point)}"
                            + (f"（音声{c.audio_stream + 1}）" if c.audio_stream is not None else ""))

    def _apply(self) -> None:
        if not self.ids:
            return
        props = {"enabled": self.enabled.isChecked(), "volume": self.volume.value() / 100,
                 "fade_in": self.fade_in.value(), "fade_out": self.fade_out.value()}
        if len(self.ids) == 1:
            props["label"] = self.label.text().strip()
        self.apply_requested.emit(list(self.ids), props)
