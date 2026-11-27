"""音源ライブラリ: local BGM / sound effects with categories, tags, favourites, licences."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from editai.sounds.library import BGM_CATEGORIES, LICENSES, SE_CATEGORIES, Sound
from editai.sounds.place import place_sound, suggest_sounds
from editai.subtitles.model import get_subs
from editai.timeline.ops import EditError
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.workers import run_in_background
from editai.video.probe import format_duration, probe


class SoundLibraryPage(QWidget):
    def __init__(self, ctx: AppContext, playhead=lambda: 0.0):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.playhead = playhead
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header("音源ライブラリ", "PC内のBGM・効果音を登録して使います。インターネットから音源をダウンロードすることはありません。"
                                                    "ライブラリから外しても元のファイルは削除されません。"))
        bar = QHBoxLayout()
        for text, fn in (("BGMフォルダを追加…", lambda: self.add_folder("bgm")),
                         ("効果音フォルダを追加…", lambda: self.add_folder("se")),
                         ("再スキャン", self.rescan), ("効果音を提案", self.suggest)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("検索（名前・タグ・カテゴリ）")
        self.search.textChanged.connect(self.refresh)
        bar.addWidget(self.search)
        self.kind = QComboBox()
        for label, v in (("すべて", None), ("BGM", "bgm"), ("効果音", "se")):
            self.kind.addItem(label, v)
        self.kind.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.kind)
        self.cat = QComboBox()
        self.cat.addItem("全カテゴリ", None)
        for c in dict.fromkeys(BGM_CATEGORIES + SE_CATEGORIES):
            self.cat.addItem(c, c)
        self.cat.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.cat)
        self.fav = QCheckBox("★のみ")
        self.fav.toggled.connect(self.refresh)
        bar.addWidget(self.fav)
        lay.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["★", "名前", "種類", "カテゴリ", "タグ", "長さ", "ライセンス", "使用"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._load)
        self.table.cellDoubleClicked.connect(lambda *_: self.listen())
        split.addWidget(self.table)

        right = QWidget()
        rl = QVBoxLayout(right)
        g = QGroupBox("音源の情報")
        form = QFormLayout(g)
        self.name = QLineEdit()
        form.addRow("名前", self.name)
        self.e_kind = QComboBox()
        self.e_kind.addItem("BGM", "bgm")
        self.e_kind.addItem("効果音", "se")
        self.e_kind.currentIndexChanged.connect(self._fill_categories)
        form.addRow("種類", self.e_kind)
        self.e_cat = QComboBox()
        form.addRow("カテゴリ", self.e_cat)
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("カンマ区切り")
        form.addRow("タグ", self.tags)
        self.e_fav = QCheckBox("お気に入り")
        form.addRow(self.e_fav)
        self.lic = QComboBox()
        for k, v in LICENSES.items():
            self.lic.addItem(v, k)
        form.addRow("ライセンス", self.lic)
        self.credit = QLineEdit()
        form.addRow("クレジット表記", self.credit)
        self.vol = QDoubleSpinBox()
        self.vol.setRange(0, 400)
        self.vol.setSuffix(" %")
        form.addRow("標準の音量", self.vol)
        self.t_in = QDoubleSpinBox()
        self.t_out = QDoubleSpinBox()
        self.f_in = QDoubleSpinBox()
        self.f_out = QDoubleSpinBox()
        for sp in (self.t_in, self.t_out, self.f_in, self.f_out):
            sp.setRange(0, 36000)
            sp.setDecimals(2)
            sp.setSuffix(" 秒")
        form.addRow("使う範囲（開始）", self.t_in)
        form.addRow("使う範囲（終了・0=最後まで）", self.t_out)
        form.addRow("フェードイン", self.f_in)
        form.addRow("フェードアウト", self.f_out)
        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        self.path_label.setObjectName("Dim")
        form.addRow(self.path_label)
        rl.addWidget(g)
        btns = QHBoxLayout()
        for text, fn in (("保存", self.save), ("試聴", self.listen), ("区間を試聴", self.listen_range),
                         ("停止", lambda: self.player.stop()), ("複製", self.duplicate)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)
        rl.addLayout(btns)
        btn2 = QHBoxLayout()
        b_place = QPushButton("再生位置に配置")
        b_place.setObjectName("Primary")
        b_place.clicked.connect(self.place)
        btn2.addWidget(b_place)
        b_rm = QPushButton("ライブラリから外す")
        b_rm.setObjectName("Danger")
        b_rm.clicked.connect(self.remove)
        btn2.addWidget(b_rm)
        rl.addLayout(btn2)
        self.history = QLabel("")
        self.history.setWordWrap(True)
        self.history.setObjectName("Dim")
        rl.addWidget(self.history)
        rl.addStretch(1)
        split.addWidget(right)
        split.setSizes([800, 400])
        lay.addWidget(split, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self._stop_at: float | None = None
        self.player.positionChanged.connect(self._check_stop)
        self._fill_categories()
        self.refresh()

    @property
    def lib(self):
        return self.ctx.library

    def _fill_categories(self) -> None:
        cats = BGM_CATEGORIES if self.e_kind.currentData() == "bgm" else SE_CATEGORIES
        cur = self.e_cat.currentText()
        self.e_cat.clear()
        self.e_cat.addItems(cats)
        self.e_cat.setCurrentIndex(max(0, self.e_cat.findText(cur)))

    def refresh(self) -> None:
        items = self.lib.search(self.search.text().strip(), self.kind.currentData(), self.cat.currentData(),
                                self.fav.isChecked())
        self.table.setRowCount(len(items))
        for r, s in enumerate(items):
            vals = ["★" if s.favorite else "", s.name + ("" if s.exists else "（見つかりません）"),
                    "BGM" if s.kind == "bgm" else "効果音", s.category, ", ".join(s.tags),
                    format_duration(s.duration), LICENSES.get(s.license, s.license), str(s.use_count)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, s.id)
                self.table.setItem(r, c, it)
        hist = self.lib.history(8)
        self.history.setText("最近使った音源: " + "、".join(s.name for s in hist) if hist else "")

    def current(self) -> Sound | None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return self.lib.get(self.table.item(rows[0], 0).data(Qt.ItemDataRole.UserRole)) if rows else None

    def _load(self) -> None:
        s = self.current()
        if not s:
            return
        self.name.setText(s.name)
        self.e_kind.setCurrentIndex(self.e_kind.findData(s.kind))
        self._fill_categories()
        self.e_cat.setCurrentIndex(max(0, self.e_cat.findText(s.category)))
        self.tags.setText(", ".join(s.tags))
        self.e_fav.setChecked(s.favorite)
        self.lic.setCurrentIndex(self.lic.findData(s.license))
        self.credit.setText(s.credit)
        self.vol.setValue(s.volume * 100)
        self.t_in.setValue(s.trim_in)
        self.t_out.setValue(s.trim_out or 0)
        self.f_in.setValue(s.fade_in)
        self.f_out.setValue(s.fade_out)
        self.path_label.setText(str(s.path))

    def save(self) -> None:
        s = self.current()
        if not s:
            return
        try:
            self.lib.update(s.id, name=self.name.text().strip() or s.name, kind=self.e_kind.currentData(),
                            category=self.e_cat.currentText(), tags=self.tags.text().split(","),
                            favorite=self.e_fav.isChecked(), license=self.lic.currentData(),
                            credit=self.credit.text().strip(), volume=self.vol.value() / 100,
                            trim_in=self.t_in.value(), trim_out=self.t_out.value() or None,
                            fade_in=self.f_in.value(), fade_out=self.f_out.value())
        except ValueError as exc:
            QMessageBox.warning(self, "音源", str(exc))
            return
        self.refresh()

    def add_folder(self, kind: str) -> None:
        d = QFileDialog.getExistingDirectory(self, "音源フォルダを選択")
        if not d:
            return
        ffprobe = self.ctx.settings.ffprobe_path or None
        run_in_background(self.lib_add_folder, Path(d), kind, ffprobe, owner=self,
                          on_done=lambda n: (self.refresh(), self.ctx.message.emit(f"{n} 件の音源を登録しました")),
                          on_error=lambda m: QMessageBox.warning(self, "音源", m))

    def lib_add_folder(self, folder: Path, kind: str, ffprobe):
        from editai.sounds.library import SoundLibrary
        lib = SoundLibrary(self.lib.path)      # own connection for the worker thread
        try:
            return lib.add_folder(folder, kind, probe_fn=lambda f: probe(f, ffprobe))
        finally:
            lib.close()

    def rescan(self) -> None:
        for folder, kind in self.lib.folders():
            if folder.exists():
                self.lib.rescan(folder, kind, probe_fn=lambda f: probe(f, self.ctx.settings.ffprobe_path or None))
        self.refresh()

    def listen(self) -> None:
        s = self.current()
        if s and s.exists:
            self._stop_at = None
            self.player.setSource(QUrl.fromLocalFile(str(s.path)))
            self.audio.setVolume(min(1.0, s.volume))
            self.player.play()

    def listen_range(self) -> None:
        s = self.current()
        if s and s.exists:
            self.player.setSource(QUrl.fromLocalFile(str(s.path)))
            self.player.setPosition(int(s.trim_in * 1000))
            self._stop_at = s.trim_out
            self.player.play()

    def _check_stop(self, pos_ms: int) -> None:
        if self._stop_at and pos_ms / 1000 >= self._stop_at:
            self.player.pause()
            self._stop_at = None

    def duplicate(self) -> None:
        s = self.current()
        if s:
            self.lib.duplicate(s.id)
            self.refresh()

    def remove(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        ids = [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]
        if not ids:
            return
        if QMessageBox.question(self, "ライブラリから外す",
                                f"{len(ids)} 件をライブラリから外しますか？\n音源ファイル自体は削除されません。") \
                == QMessageBox.StandardButton.Yes:
            self.lib.remove(ids)
            self.refresh()

    def place(self) -> None:
        s = self.current()
        if not s or not self.ctx.session:
            return
        try:
            media_id, duration, kind, volume = self.ctx.resolve_sound(s.name, sound_id=s.id)
            self.ctx.edit(f"音源を配置: {s.name}", place_sound, media_id, duration, self.playhead(), kind,
                          s.trim_in, s.trim_out, volume, s.fade_in, s.fade_out, s.name)
        except (EditError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "配置できません", str(exc))
            return
        for issue in self.lib.license_issues([s.id]):
            self.ctx.message.emit(f"⚠ {issue}")
        self.refresh()

    def suggest(self) -> None:
        tl = self.ctx.session.timeline if self.ctx.session else None
        if tl is None:
            return
        cues = get_subs(tl).cues
        if not cues:
            QMessageBox.information(self, "効果音の提案", "字幕（文字起こし）があると、発言に合わせて提案できます。")
            return
        props = suggest_sounds(cues, [], self.lib, tl.fingerprint())
        if not props:
            QMessageBox.information(self, "効果音の提案", "合う効果音がライブラリに見つかりませんでした。カテゴリを設定してください。")
            return
        self.ctx.add_proposals(props)
        self.ctx.message.emit(f"効果音の提案 {len(props)} 件（動画編集画面の「提案」タブで確認できます）")
