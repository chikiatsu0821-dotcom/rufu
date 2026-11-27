"""字幕スタジオ: transcription, cue editing, speakers, styles, SRT."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from editai.ai.resources import decide, snapshot
from editai.audio.extract import cached_decode
from editai.multicam import ops as mops
from editai.subtitles import ops as sops
from editai.subtitles import transcribe as tr
from editai.subtitles.model import CaptionStyle, Cue, get_subs
from editai.subtitles.speakers import assign_speakers, dedupe_bleed, track_envelope
from editai.subtitles.srt import read_srt, write_srt
from editai.timeline.ops import EditError
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.workers import run_with_progress
from editai.video.probe import format_duration

LANGS = [("日本語", "ja"), ("英語", "en"), ("自動判定", None)]


def parse_time(text: str) -> float:
    text = text.strip()
    m = re.fullmatch(r"(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)", text)
    if not m:
        raise ValueError(f"時間の形式が正しくありません: {text}")
    parts = [p for p in m.groups() if p is not None]
    val = 0.0
    for p in parts:
        val = val * 60 + float(p)
    return val


class TranscribeDialog(QDialog):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.setWindowTitle("文字起こし")
        self.ctx = ctx
        tl = ctx.session.timeline
        form = QFormLayout(self)
        self.tracks = QListWidget()
        audio = tl.tracks_of("audio")
        has_mic = any(t.role == "mic" for t in audio)
        for t in audio:
            it = QListWidgetItem(t.name)
            it.setData(Qt.ItemDataRole.UserRole, t.id)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            default = (t.role == "mic") if has_mic else (t is audio[0])
            it.setCheckState(Qt.CheckState.Checked if default else Qt.CheckState.Unchecked)
            self.tracks.addItem(it)
        form.addRow("文字起こしする音声", self.tracks)
        note = QLabel("複数人の場合は各人の「マイク」を選ぶと、話者を正確に分けられます（Discordは全員の声が混ざるため非推奨）。")
        note.setWordWrap(True)
        note.setObjectName("Dim")
        form.addRow(note)
        self.model = QComboBox()
        root = ctx.settings and self._model_root()
        for name in tr.available_models():
            cached = tr.model_cached(name, root)
            self.model.addItem(name + ("" if cached else "（未ダウンロード）"), name)
        i = self.model.findData(ctx.settings.whisper_model or "small")
        self.model.setCurrentIndex(max(0, i))
        form.addRow("モデル", self.model)
        self.lang = QComboBox()
        for label, code in LANGS:
            self.lang.addItem(label, code)
        form.addRow("言語", self.lang)
        self.replace = QCheckBox("今の字幕を置き換える（オフなら追加）")
        self.replace.setChecked(not get_subs(tl).cues)
        form.addRow(self.replace)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _model_root(self) -> Path:
        from editai.core.config import data_dir
        return data_dir() / "models" / "whisper"

    def selected_tracks(self) -> list[str]:
        return [self.tracks.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.tracks.count())
                if self.tracks.item(i).checkState() == Qt.CheckState.Checked]


class SubtitlePage(QWidget):
    transcribed = Signal()

    def __init__(self, ctx: AppContext, playhead=lambda: 0.0):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.playhead = playhead
        self._updating = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header("字幕スタジオ", "文字起こし・字幕の編集・話者・デザイン。字幕は編集可能なデータとして保存され、"
                                                  "カット編集に合わせて自動で移動します。"))
        bar = QHBoxLayout()
        buttons = [("文字起こし…", self.transcribe), ("再生位置に追加", self.add_at_playhead),
                   ("削除", self.delete_selected), ("再生位置で分割", self.split_selected),
                   ("結合", self.merge_selected), ("時間をずらす…", self.shift_selected),
                   ("一括修正…", self.replace_dialog), ("話者を自動判定", self.identify_speakers),
                   ("SRT読み込み…", self.import_srt), ("SRT書き出し…", self.export_srt)]
        for text, fn in buttons:
            b = QPushButton(text)
            b.clicked.connect(fn)
            if text == "文字起こし…":
                b.setObjectName("Primary")
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["開始", "終了", "長さ", "話者", "字幕"])
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.itemChanged.connect(self._cell_edited)
        self.table.cellDoubleClicked.connect(self._jump)
        split.addWidget(self.table)

        right = QWidget()
        rl = QVBoxLayout(right)
        sg = QGroupBox("テロップデザイン")
        form = QFormLayout(sg)
        self.style_target = QComboBox()
        self.style_target.currentIndexChanged.connect(self._load_style)
        form.addRow("対象", self.style_target)
        self.font = QLineEdit()
        form.addRow("フォント", self.font)
        self.size = QSpinBox()
        self.size.setRange(8, 300)
        form.addRow("サイズ", self.size)
        self.color_btn = QPushButton()
        self.color_btn.clicked.connect(lambda: self._pick("color"))
        form.addRow("文字の色", self.color_btn)
        self.outline_btn = QPushButton()
        self.outline_btn.clicked.connect(lambda: self._pick("outline_color"))
        form.addRow("縁取りの色", self.outline_btn)
        self.outline = QDoubleSpinBox()
        self.outline.setRange(0, 20)
        form.addRow("縁取りの太さ", self.outline)
        self.shadow = QDoubleSpinBox()
        self.shadow.setRange(0, 20)
        form.addRow("影", self.shadow)
        self.bg_btn = QPushButton()
        self.bg_btn.clicked.connect(lambda: self._pick("background_color"))
        form.addRow("背景の色", self.bg_btn)
        self.bg_op = QDoubleSpinBox()
        self.bg_op.setRange(0, 1)
        self.bg_op.setSingleStep(0.1)
        form.addRow("背景の濃さ", self.bg_op)
        self.anchor = QComboBox()
        for label, v in (("下", "bottom"), ("中央", "middle"), ("上", "top")):
            self.anchor.addItem(label, v)
        form.addRow("位置", self.anchor)
        self.margin = QSpinBox()
        self.margin.setRange(0, 1000)
        form.addRow("端からの距離", self.margin)
        self.line_sp = QDoubleSpinBox()
        self.line_sp.setRange(0.5, 3)
        self.line_sp.setSingleStep(0.05)
        form.addRow("行間", self.line_sp)
        self.letter_sp = QDoubleSpinBox()
        self.letter_sp.setRange(-10, 50)
        form.addRow("字間", self.letter_sp)
        self.anim = QComboBox()
        for label, v in (("なし", "none"), ("フェード", "fade"), ("ポップ", "pop"),
                         ("下から", "slide_up"), ("タイプ", "typewriter")):
            self.anim.addItem(label, v)
        form.addRow("アニメーション", self.anim)
        b = QPushButton("デザインを適用")
        b.setObjectName("Primary")
        b.clicked.connect(self.apply_style)
        form.addRow(b)
        rl.addWidget(sg)
        self.preview = QLabel("プレビュー: こんにちは！")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(70)
        rl.addWidget(self.preview)
        rl.addStretch(1)
        split.addWidget(right)
        split.setSizes([900, 380])
        lay.addWidget(split, 1)
        self._colors: dict[str, str] = {}

        ctx.project_opened.connect(lambda _p: self.refresh())
        ctx.timeline_changed.connect(self.refresh)
        ctx.project_closed.connect(lambda: self.table.setRowCount(0))

    # ---------------------------------------------------------------- data
    def _edit(self, label: str, fn, /, *args, **kwargs):
        try:
            return self.ctx.edit(label, fn, *args, **kwargs)
        except EditError as exc:
            if self.isVisible():
                QMessageBox.information(self, label, str(exc))
            self.ctx.message.emit(str(exc))
            return None

    def cues(self) -> list[Cue]:
        return get_subs(self.ctx.session.timeline).cues if self.ctx.session else []

    def refresh(self) -> None:
        if not self.ctx.session:
            return
        self._updating = True
        cues = self.cues()
        self.table.setRowCount(len(cues))
        for r, c in enumerate(cues):
            vals = [format_duration(c.start), format_duration(c.end), f"{c.duration:.2f}", c.speaker, c.text]
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, c.id)
                if col == 2:
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    if c.duration < 0.7:
                        it.setForeground(QColor("#f5b83d"))
                        it.setToolTip("表示時間が短く、読みにくい可能性があります")
                if col == 3 and c.speaker_confidence is not None and c.speaker_confidence < 0.5:
                    it.setForeground(QColor("#f5b83d"))
                    it.setToolTip("話者の判定に自信がありません。確認してください。")
                self.table.setItem(r, col, it)
        self._updating = False
        targets = ["標準"] + sorted({c.speaker for c in cues if c.speaker} |
                                    set(get_subs(self.ctx.session.timeline).speaker_styles))
        cur = self.style_target.currentText()
        self.style_target.blockSignals(True)
        self.style_target.clear()
        self.style_target.addItems(targets)
        self.style_target.setCurrentIndex(max(0, self.style_target.findText(cur)))
        self.style_target.blockSignals(False)
        self._load_style()

    def selected_ids(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]

    def _cell_edited(self, item: QTableWidgetItem) -> None:
        if self._updating:
            return
        cid = item.data(Qt.ItemDataRole.UserRole)
        col = item.column()
        try:
            if col in (0, 1):
                val = parse_time(item.text())
                self._edit("字幕の時間を変更", sops.update_cue, cid, **{"start" if col == 0 else "end": val})
            elif col == 3:
                self._edit("話者を変更", sops.update_cue, cid, speaker=item.text().strip())
            elif col == 4:
                if not item.text().strip():
                    raise EditError("空の字幕にはできません。削除してください。")
                self._edit("字幕を修正", sops.update_cue, cid, text=item.text().strip())
        except (ValueError, EditError) as exc:
            QMessageBox.information(self, "字幕", str(exc))
        self.refresh()

    def _jump(self, row: int, _col: int) -> None:
        if _col in (0, 1, 2):
            cues = self.cues()
            if row < len(cues):
                self.ctx.seek_requested.emit(cues[row].start)

    # ------------------------------------------------------------- actions
    def add_at_playhead(self) -> None:
        t = self.playhead()
        text, ok = QInputDialog.getText(self, "字幕を追加", f"{format_duration(t)} からの字幕:")
        if ok and text.strip():
            self._edit("字幕を追加", sops.add_cue, t, t + 2.0, text.strip())

    def delete_selected(self) -> None:
        ids = self.selected_ids()
        if ids:
            self._edit(f"字幕を削除（{len(ids)}件）", sops.delete_cues, ids)

    def split_selected(self) -> None:
        ids = self.selected_ids()
        if len(ids) == 1:
            self._edit("字幕を分割", sops.split_cue, ids[0], self.playhead())

    def merge_selected(self) -> None:
        ids = self.selected_ids()
        if len(ids) >= 2:
            self._edit("字幕を結合", sops.merge_cues, ids)

    def shift_selected(self) -> None:
        d, ok = QInputDialog.getDouble(self, "時間をずらす", "秒（マイナスで前へ）:", 0.0, -3600, 3600, 3)
        if ok and abs(d) > 1e-6:
            ids = self.selected_ids() or None
            self._edit("字幕の時間をずらす", sops.shift_cues, ids, d)

    def replace_dialog(self) -> None:
        find, ok = QInputDialog.getText(self, "一括修正", "探す文字:")
        if not ok or not find:
            return
        repl, ok = QInputDialog.getText(self, "一括修正", f"「{find}」を次に置き換え:")
        if ok:
            n = self._edit("一括修正", sops.replace_text, find, repl)
            if n is not None:
                self.ctx.message.emit(f"{n} 件の字幕を修正しました")

    def import_srt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "SRTを読み込む", "", "SRT (*.srt)")
        if not path:
            return
        try:
            cues = read_srt(Path(path))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "SRT", str(exc))
            return
        replace = not self.cues() or QMessageBox.question(
            self, "SRT", "今の字幕を置き換えますか？（いいえ＝追加）") == QMessageBox.StandardButton.Yes
        self._edit(f"SRT読み込み（{len(cues)}件）", sops.set_cues, cues, replace)

    def export_srt(self) -> None:
        if not self.cues():
            QMessageBox.information(self, "SRT", "字幕がありません。")
            return
        default = (self.ctx.project.root / "exports" / "subtitles.srt") if self.ctx.project else Path("subtitles.srt")
        default.parent.mkdir(exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, "SRTを書き出す", str(default), "SRT (*.srt)")
        if path:
            with_sp = QMessageBox.question(self, "SRT", "字幕の先頭に話者名を付けますか？") == QMessageBox.StandardButton.Yes
            write_srt(Path(path), self.cues(), with_sp)
            self.ctx.message.emit(f"SRTを書き出しました: {path}")

    # ----------------------------------------------------- transcription
    def _speaker_names(self) -> dict[str, str]:
        tl = self.ctx.session.timeline
        mv = mops.get_mv(tl)
        names = {}
        for t in tl.tracks_of("audio"):
            if t.member_id:
                try:
                    names[t.id] = mv.member(t.member_id).name
                except KeyError:
                    pass
        return names

    def transcribe(self) -> None:
        if not self.ctx.session or not self.ctx.session.timeline.tracks_of("audio"):
            QMessageBox.information(self, "文字起こし", "タイムラインに音声がありません。")
            return
        if not tr.whisper_available():
            QMessageBox.warning(self, "文字起こし", "faster-whisper がインストールされていません。")
            return
        dlg = TranscribeDialog(self.ctx, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        track_ids = dlg.selected_tracks()
        if not track_ids:
            return
        model = dlg.model.currentData()
        root = dlg._model_root()
        allow_download = False
        if not tr.model_cached(model, root):
            ans = QMessageBox.question(
                self, "モデルのダウンロード",
                f"文字起こしモデル「{model}」をインターネット（Hugging Face）からダウンロードします。\n"
                "モデルのサイズは数十MB〜数GBです。ダウンロードしますか？")
            if ans != QMessageBox.StandardButton.Yes:
                return
            allow_download = True
        self.ctx.update_settings(self.ctx.settings.model_copy(update={"whisper_model": model}))
        d = decide("whisper", self.ctx.settings.performance_mode, snapshot())
        if not d.allowed:
            if QMessageBox.question(self, "待機中", d.message + "\n\n今すぐ実行しますか？") \
                    != QMessageBox.StandardButton.Yes:
                return
            d = decide("whisper", self.ctx.settings.performance_mode, snapshot(), user_forced=True)
        _n, paths, _i = self._media()
        tl = self.ctx.session.timeline.model_copy(deep=True)
        jobs = tr.jobs_for_tracks(tl, track_ids, paths, self._speaker_names())
        cache = self.ctx.project.root / "cache"
        ffmpeg = self.ctx.settings.ffmpeg_path or None
        lang = dlg.lang.currentData()
        replace = dlg.replace.isChecked()

        def work(progress=None, cancel=None):
            cues, used_gpu = tr.run_jobs(jobs, model, d.use_gpu, root, allow_download, lang, ffmpeg,
                                         progress, cancel)
            if len(jobs) > 1:   # several mics: correct speakers by mic energy, drop bleed duplicates
                def dec(path, stream, sr, start, dur):
                    return cached_decode(cache, path, stream, sr, start or None, dur, ffmpeg)
                envs = {j.speaker: (track_envelope(tl, tid, paths, dec), 0.0)
                        for j, tid in zip(jobs, track_ids)}
                cues = dedupe_bleed(assign_speakers(cues, envs))
            return cues, used_gpu

        def done(result):
            cues, used_gpu = result
            self._edit(f"文字起こし（{len(cues)}件）", sops.set_cues, cues, replace)
            self.ctx.message.emit(("GPU" if used_gpu else "CPU") + f"で文字起こししました（{len(cues)}件）")
            self.transcribed.emit()

        run_with_progress(self, "文字起こし中…", work, on_done=done,
                          on_error=lambda m: QMessageBox.warning(self, "文字起こしに失敗", m))

    def identify_speakers(self) -> None:
        tl = self.ctx.session.timeline if self.ctx.session else None
        if tl is None or not self.cues():
            return
        mics = [t for t in tl.tracks_of("audio") if t.role == "mic"]
        if len(mics) < 2:
            QMessageBox.information(self, "話者を自動判定",
                                    "2人以上の「マイク」トラックが必要です（複数視点編集で割り当てます）。")
            return
        names = self._speaker_names()
        _n, paths, _i = self._media()
        cache = self.ctx.project.root / "cache"
        ffmpeg = self.ctx.settings.ffmpeg_path or None
        tlc = tl.model_copy(deep=True)
        cues = list(self.cues())

        def work(progress=None, cancel=None):
            def dec(path, stream, sr, start, dur):
                return cached_decode(cache, path, stream, sr, start or None, dur, ffmpeg)
            envs = {}
            for i, t in enumerate(mics):
                envs[names.get(t.id, t.name)] = (track_envelope(tlc, t.id, paths, dec), 0.0)
                if progress:
                    progress((i + 1) / len(mics))
            return assign_speakers(cues, envs)

        run_with_progress(self, "話者を判定しています…", work,
                          on_done=lambda res: self._edit("話者を自動判定", sops.set_cues, res, True),
                          on_error=lambda m: QMessageBox.warning(self, "話者の判定に失敗", m))

    def _media(self):
        items = {m.id: m for m in self.ctx.project.list_media()}
        return ({i: m.file_name for i, m in items.items()}, {i: m.path for i, m in items.items()}, items)

    # --------------------------------------------------------------- style
    def _target_speaker(self) -> str | None:
        t = self.style_target.currentText()
        return None if t in ("", "標準") else t

    def _load_style(self) -> None:
        if not self.ctx.session:
            return
        subs = get_subs(self.ctx.session.timeline)
        sp = self._target_speaker()
        st = subs.speaker_styles.get(sp, subs.default_style) if sp else subs.default_style
        self.font.setText(st.font_family)
        self.size.setValue(st.font_size)
        self._colors = {"color": st.color, "outline_color": st.outline_color,
                        "background_color": st.background_color}
        self.outline.setValue(st.outline_width)
        self.shadow.setValue(st.shadow)
        self.bg_op.setValue(st.background_opacity)
        self.anchor.setCurrentIndex(self.anchor.findData(st.anchor))
        self.margin.setValue(st.margin_v)
        self.line_sp.setValue(st.line_spacing)
        self.letter_sp.setValue(st.letter_spacing)
        self.anim.setCurrentIndex(self.anim.findData(st.animation))
        self._update_color_buttons()

    def _update_color_buttons(self) -> None:
        for key, btn in (("color", self.color_btn), ("outline_color", self.outline_btn),
                         ("background_color", self.bg_btn)):
            btn.setText(self._colors[key])
            btn.setStyleSheet(f"background: {self._colors[key]}; color: #888;")
        st = self.current_style()
        self.preview.setStyleSheet(
            f"color: {st.color}; font-size: {min(st.font_size, 40)}px; font-weight: {'700' if st.bold else '400'};"
            f"background: rgba(0,0,0,{st.background_opacity}); border: 1px solid #333;")

    def _pick(self, key: str) -> None:
        c = QColorDialog.getColor(QColor(self._colors[key]), self)
        if c.isValid():
            self._colors[key] = c.name().upper()
            self._update_color_buttons()

    def current_style(self) -> CaptionStyle:
        return CaptionStyle(
            font_family=self.font.text().strip() or "Noto Sans JP", font_size=self.size.value(),
            color=self._colors.get("color", "#FFFFFF"),
            outline_color=self._colors.get("outline_color", "#000000"),
            outline_width=self.outline.value(), shadow=self.shadow.value(),
            background_color=self._colors.get("background_color", "#000000"),
            background_opacity=self.bg_op.value(), anchor=self.anchor.currentData() or "bottom",
            margin_v=self.margin.value(), line_spacing=self.line_sp.value(),
            letter_spacing=self.letter_sp.value(), animation=self.anim.currentData() or "none")

    def apply_style(self) -> None:
        sp = self._target_speaker()
        self._edit(f"テロップデザイン（{sp or '標準'}）", sops.set_style, self.current_style(), sp)
