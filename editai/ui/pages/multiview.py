"""複数視点編集: members, track roles, sync, simultaneous preview, view switching, mixer."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QSlider, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from editai.audio.extract import cached_decode
from editai.audio.roles import guess_roles
from editai.multicam import ops as mops
from editai.multicam.model import MEMBER_COLORS, ROLE_JA, Member, MultiView, TrackAssignment
from editai.multicam.sync import SR, sync_pair
from editai.timeline import ops
from editai.timeline.ops import EditError
from editai.ui import theme
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.proposals import ProposalPanel
from editai.ui.workers import run_with_progress
from editai.video.probe import format_duration

ROLES = ["mic", "discord", "game", "other", "unknown"]


def run_sync(jobs: list[dict], cache_dir: Path | None, ffmpeg: str | None,
             progress=None, cancel=None) -> dict[str, object]:
    """Background: sync every member against the reference. jobs[0] is the reference."""
    ref = jobs[0]
    results = {}
    for i, job in enumerate(jobs[1:], start=1):
        if cancel is not None and cancel.is_set():
            raise RuntimeError("同期を中止しました。")

        def dec(member, stream, start, dur, job=job):
            j = ref if member == 0 else job
            return cached_decode(cache_dir, j["path"], stream, SR, start or None, dur, ffmpeg)

        res = sync_pair(dec, ref["streams"], job["streams"],
                        ref_duration=ref["duration"], other_duration=job["duration"])
        results[job["member_id"]] = res
        if progress:
            progress(i / max(1, len(jobs) - 1))
    return results


class SwitchStrip(QWidget):
    """Coloured bar showing which view the program track shows over time."""
    seek_requested = Signal(float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(28)
        self.switches: list[tuple[float, float, str | None]] = []
        self.colors: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.duration = 0.0
        self.position = 0.0

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.PANEL))
        if self.duration > 0:
            k = self.width() / self.duration
            for t0, t1, mid in self.switches:
                r = QRectF(t0 * k, 2, max(1.0, (t1 - t0) * k), self.height() - 4)
                p.fillRect(r, QColor(self.colors.get(mid or "", "#444")))
                if r.width() > 30:
                    p.setPen(QColor("#001218"))
                    p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.names.get(mid or "", ""))
            p.setPen(QColor(theme.DANGER))
            x = self.position * k
            p.drawLine(int(x), 0, int(x), self.height())
        p.end()

    def mousePressEvent(self, e) -> None:
        if self.duration > 0:
            self.seek_requested.emit(e.position().x() / self.width() * self.duration)


class MultiViewPage(QWidget):
    sync_finished = Signal()
    views_suggested = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.position = 0.0
        self.playing = False
        self._last = 0.0
        self.players: dict[str, tuple[QMediaPlayer, QAudioOutput, QVideoWidget, QLabel]] = {}
        self.listen_member: str | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(page_header(
            "複数視点編集",
            "1人1ファイルの録画を読み込み、同じ時間軸にそろえます。AIや自動処理の結果は「要確認」と表示され、"
            "あなたが確定するまで確定扱いになりません。"))

        split = QSplitter(Qt.Orientation.Vertical)
        lay.addWidget(split, 1)

        # ---- top: members + track roles + mixer
        top = QWidget()
        tl_ = QHBoxLayout(top)
        tl_.setContentsMargins(0, 0, 0, 0)

        mg = QGroupBox("メンバーと同期")
        ml = QVBoxLayout(mg)
        self.members = QTableWidget(0, 5)
        self.members.setHorizontalHeaderLabels(["名前", "素材", "開始位置", "同期の確信度", "状態"])
        self.members.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.members.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.members.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.members.verticalHeader().setVisible(False)
        self.members.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.members.itemSelectionChanged.connect(self._show_tracks)
        self.members.itemChanged.connect(self._on_member_renamed)
        ml.addWidget(self.members)
        row = QHBoxLayout()
        self.b_add = QPushButton("素材からメンバーを追加…")
        self.b_add.clicked.connect(self.add_members_dialog)
        self.b_remove = QPushButton("メンバーを外す")
        self.b_remove.clicked.connect(self.remove_member)
        self.b_ref = QPushButton("基準にする")
        self.b_ref.setToolTip("この人の録画を時間の基準（開始位置 0）にします")
        self.b_ref.clicked.connect(self.set_reference)
        self.b_sync = QPushButton("自動で同期")
        self.b_sync.setObjectName("Primary")
        self.b_sync.clicked.connect(self.auto_sync)
        for b in (self.b_add, self.b_remove, self.b_ref, self.b_sync):
            row.addWidget(b)
        ml.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("開始位置を調整"))
        self.offset_delta = QDoubleSpinBox()
        self.offset_delta.setRange(-600, 600)
        self.offset_delta.setDecimals(3)
        self.offset_delta.setSingleStep(0.01)
        self.offset_delta.setSuffix(" 秒")
        row2.addWidget(self.offset_delta)
        b_adj = QPushButton("ずらす")
        b_adj.clicked.connect(self.adjust_offset)
        row2.addWidget(b_adj)
        self.b_confirm_sync = QPushButton("同期を確定")
        self.b_confirm_sync.clicked.connect(self.confirm_sync)
        row2.addWidget(self.b_confirm_sync)
        row2.addStretch(1)
        self.b_build = QPushButton("複数視点タイムラインを作成")
        self.b_build.setObjectName("Primary")
        self.b_build.clicked.connect(self.build_timeline)
        row2.addWidget(self.b_build)
        ml.addLayout(row2)
        self.sync_info = QLabel("")
        self.sync_info.setObjectName("Dim")
        self.sync_info.setWordWrap(True)
        ml.addWidget(self.sync_info)
        tl_.addWidget(mg, 3)

        tg = QGroupBox("音声トラックの割り当て（選択中のメンバー）")
        tgl = QVBoxLayout(tg)
        self.tracks_box = QWidget()
        self.tracks_grid = QGridLayout(self.tracks_box)
        tgl.addWidget(self.tracks_box)
        self.b_confirm_tracks = QPushButton("割り当てを確定")
        self.b_confirm_tracks.clicked.connect(self.confirm_tracks)
        tgl.addWidget(self.b_confirm_tracks)
        self.track_warn = QLabel("")
        self.track_warn.setWordWrap(True)
        self.track_warn.setStyleSheet(f"color: {theme.WARN};")
        tgl.addWidget(self.track_warn)
        tgl.addStretch(1)
        tl_.addWidget(tg, 2)

        xg = QGroupBox("音声ミキサー（全トラック）")
        xl = QVBoxLayout(xg)
        self.mixer = QTableWidget(0, 3)
        self.mixer.setHorizontalHeaderLabels(["トラック", "ミュート", "音量"])
        self.mixer.verticalHeader().setVisible(False)
        self.mixer.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        xl.addWidget(self.mixer)
        tl_.addWidget(xg, 2)
        split.addWidget(top)

        # ---- bottom: simultaneous preview + switching
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        self.grid_box = QWidget()
        self.grid = QGridLayout(self.grid_box)
        self.grid.setSpacing(6)
        bl.addWidget(self.grid_box, 1)
        self.strip = SwitchStrip()
        self.strip.seek_requested.connect(self.seek)
        bl.addWidget(self.strip)
        ctl = QHBoxLayout()
        self.b_play = QPushButton("▶ 再生")
        self.b_play.clicked.connect(self.toggle)
        ctl.addWidget(self.b_play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.sliderMoved.connect(lambda v: self.seek(v / 1000 * self._duration()))
        ctl.addWidget(self.slider, 1)
        self.pos_label = QLabel("00:00.000")
        ctl.addWidget(self.pos_label)
        bl.addLayout(ctl)
        hint = QLabel("各視点の「この視点にする」または数字キー 1〜9 で、再生位置から次の切り替え点までを切り替えます。"
                      "切り替えは「元に戻す」で取り消せます。")
        hint.setObjectName("Dim")
        hint.setWordWrap(True)
        bl.addWidget(hint)
        tabs = QTabWidget()
        tabs.addTab(bottom, "同時プレビュー")
        sugg = QWidget()
        sl = QVBoxLayout(sugg)
        srow = QHBoxLayout()
        self.b_suggest = QPushButton("AIで視点を提案")
        self.b_suggest.setObjectName("Primary")
        self.b_suggest.setToolTip("話している人・リアクション・各画面の出来事から、視点の切り替えを提案します（このPC内で処理）")
        self.b_suggest.clicked.connect(self.suggest_views)
        srow.addWidget(self.b_suggest)
        self.shorts = QCheckBox("Shorts向け（切り替えを速めに）")
        srow.addWidget(self.shorts)
        b_check = QPushButton("切り替えをチェック")
        b_check.clicked.connect(self.check_now)
        srow.addWidget(b_check)
        srow.addStretch(1)
        sl.addLayout(srow)
        self.issue_label = QLabel("")
        self.issue_label.setWordWrap(True)
        self.issue_label.setStyleSheet(f"color: {theme.WARN};")
        sl.addWidget(self.issue_label)
        self.view_panel = ProposalPanel(ctx, sources={"multiview"},
                                        title="提案の理由を確認し、採用・修正・却下してください。発言者に必ず切り替える必要はありません。")
        sl.addWidget(self.view_panel, 1)
        self.view_tab = tabs.addTab(sugg, "視点の提案")
        self.tabs = tabs
        split.addWidget(tabs)
        split.setSizes([330, 470])

        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)
        for i in range(9):
            sc = QShortcut(QKeySequence(str(i + 1)), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(lambda i=i: self.switch_by_index(i))
        sc = QShortcut(QKeySequence("Space"), self)
        sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc.activated.connect(self.toggle)

        ctx.project_opened.connect(lambda _p: self.refresh())
        ctx.project_closed.connect(self._clear)
        ctx.timeline_changed.connect(self.refresh)
        self._clear()

    # ------------------------------------------------------------- helpers
    def mv(self) -> MultiView:
        return mops.get_mv(self.ctx.session.timeline) if self.ctx.session else MultiView()

    def _edit(self, label: str, fn, /, *args, **kwargs) -> bool:
        try:
            self.ctx.edit(label, fn, *args, **kwargs)
        except (EditError, KeyError) as exc:
            if self.isVisible():
                QMessageBox.information(self, label, str(exc))
            self.ctx.message.emit(str(exc))
            return False
        return True

    def _selected_member(self) -> Member | None:
        rows = self.members.selectionModel().selectedRows() if self.members.selectionModel() else []
        mv = self.mv()
        if not rows or rows[0].row() >= len(mv.members):
            return None
        return mv.members[rows[0].row()]

    def _has_program(self) -> bool:
        try:
            mops.program_track(self.ctx.session.timeline)
            return True
        except (EditError, AttributeError):
            return False

    def _duration(self) -> float:
        return self.ctx.session.timeline.duration if self.ctx.session else 0.0

    def _clear(self) -> None:
        self.pause()
        self.members.setRowCount(0)
        self.mixer.setRowCount(0)
        self._rebuild_players([])
        self.setEnabled(False)

    # -------------------------------------------------------------- refresh
    def refresh(self) -> None:
        if not self.ctx.project or not self.ctx.session:
            return
        self.setEnabled(True)
        mv = self.mv()
        sel = self._selected_member()
        self.members.blockSignals(True)
        self.members.setRowCount(len(mv.members))
        media = {m.id: m for m in self.ctx.project.list_media()}
        for r, m in enumerate(mv.members):
            conf = ("基準" if m.id == mv.reference_id else
                    "-" if m.sync_confidence is None else f"{m.sync_confidence * 100:.0f}%")
            state = []
            if m.id != mv.reference_id:
                state.append("同期確定" if m.sync_confirmed else "同期 要確認")
            unconf = sum(1 for t in m.tracks if not t.confirmed)
            state.append("割り当て 要確認" if unconf else "割り当て確定")
            if m.drift_ms_per_hour is not None and abs(m.drift_ms_per_hour) > 40:
                state.append(f"ズレ {m.drift_ms_per_hour:.0f}ms/時")
            vals = [m.name, media[m.media_id].file_name if m.media_id in media else "（見つかりません）",
                    format_duration(m.offset), conf, " / ".join(state)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c != 0:
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if c == 0:
                    it.setForeground(QColor(m.color))
                self.members.setItem(r, c, it)
            if sel and sel.id == m.id:
                self.members.selectRow(r)
        self.members.blockSignals(False)
        self._show_tracks()
        self._refresh_mixer()
        self._rebuild_players(mv.members)
        self._refresh_strip()
        self.b_build.setText("複数視点タイムラインを作り直す" if self._has_program()
                             else "複数視点タイムラインを作成")

    def _refresh_strip(self) -> None:
        mv = self.mv()
        self.strip.switches = mops.program_switches(self.ctx.session.timeline) if self.ctx.session else []
        self.strip.colors = {m.id: m.color for m in mv.members}
        self.strip.names = {m.id: m.name for m in mv.members}
        self.strip.duration = self._duration()
        self.strip.position = self.position
        self.strip.update()

    def _refresh_mixer(self) -> None:
        tl = self.ctx.session.timeline
        tracks = tl.tracks_of("audio")
        self.mixer.setRowCount(len(tracks))
        for r, tr in enumerate(tracks):
            self.mixer.setItem(r, 0, QTableWidgetItem(tr.name))
            cb = QCheckBox()
            cb.setChecked(tr.muted)
            cb.toggled.connect(lambda on, tid=tr.id, n=tr.name: self._edit(
                f"{n} {'ミュート' if on else 'ミュート解除'}", ops.set_track_props, tid, muted=on))
            self.mixer.setCellWidget(r, 1, cb)
            sp = QDoubleSpinBox()
            sp.setRange(0, 400)
            sp.setSuffix(" %")
            sp.setDecimals(0)
            sp.setValue(tr.volume * 100)
            sp.editingFinished.connect(lambda sp=sp, tid=tr.id, n=tr.name: self._edit(
                f"{n} 音量 {sp.value():.0f}%", ops.set_track_props, tid, volume=sp.value() / 100)
                if abs(self.ctx.session.timeline.track(tid).volume * 100 - sp.value()) > 0.5 else None)
            self.mixer.setCellWidget(r, 2, sp)

    def _show_tracks(self) -> None:
        while self.tracks_grid.count():
            w = self.tracks_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._role_boxes: list[QComboBox] = []
        m = self._selected_member()
        if m is None:
            self.tracks_grid.addWidget(QLabel("メンバーを選択してください。"), 0, 0)
            self.track_warn.setText("")
            return
        media = self.ctx.project.get_media(m.media_id)
        streams = media.info.audio_streams if media else []
        for r, ta in enumerate(m.tracks):
            s = streams[ta.stream] if ta.stream < len(streams) else None
            name = f"音声{ta.stream + 1}" + (f"（{s.title}）" if s and s.title else "")
            self.tracks_grid.addWidget(QLabel(name), r, 0)
            cb = QComboBox()
            for role in ROLES:
                cb.addItem(ROLE_JA[role], role)
            cb.setCurrentIndex(ROLES.index(ta.role))
            self._role_boxes.append(cb)
            self.tracks_grid.addWidget(cb, r, 1)
            st = QLabel("確定" if ta.confirmed else "要確認")
            st.setStyleSheet(f"color: {theme.OK if ta.confirmed else theme.WARN};")
            st.setToolTip(ta.guess_reason)
            self.tracks_grid.addWidget(st, r, 2)
        warn = []
        if len(m.tracks) == 0:
            warn.append("この動画には音声トラックがありません。")
        elif len(m.tracks) == 1:
            warn.append("音声が1本だけです。マイク・Discord・ゲーム音が混ざっている可能性があります。")
        roles = [t.role for t in m.tracks]
        if "mic" in roles and "discord" in roles:
            warn.append("マイクとDiscordを両方使うと、本人の声が二重になる場合があります（音声チェックで確認できます）。")
        self.track_warn.setText("\n".join(warn))

    # -------------------------------------------------------------- members
    def add_members_dialog(self) -> None:
        if not self.ctx.project:
            return
        mv = self.mv()
        used = {m.media_id for m in mv.members}
        videos = [m for m in self.ctx.project.list_media() if m.kind == "video" and m.id not in used]
        if not videos:
            QMessageBox.information(self, "メンバーを追加",
                                    "追加できる動画がありません。「動画編集」画面で各メンバーの録画を素材に追加してください。")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("メンバーを追加")
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel("各メンバーの録画を選んでください（1人1ファイル）。"))
        lst = QListWidget()
        for m in videos:
            it = QListWidgetItem(f"{m.file_name}   音声{m.info.audio_track_count}本  {format_duration(m.duration)}")
            it.setData(Qt.ItemDataRole.UserRole, m.id)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            lst.addItem(it)
        v.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        ids = [lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())
               if lst.item(i).checkState() == Qt.CheckState.Checked]
        self.add_members(ids)

    def add_members(self, media_ids: list[int]) -> None:
        mv = self.mv()
        for mid in media_ids:
            media = self.ctx.project.get_media(mid)
            if media is None or media.kind != "video":
                continue
            guesses = guess_roles(media.info.audio_streams)
            name = Path(media.file_name).stem
            tracks = [TrackAssignment(stream=i, role=g.role, confirmed=not g.needs_confirmation,
                                      guess_reason=g.reason) for i, g in enumerate(guesses)]
            mv.members.append(Member(name=name, media_id=mid, tracks=tracks,
                                     color=MEMBER_COLORS[len(mv.members) % len(MEMBER_COLORS)]))
        if mv.reference_id is None and mv.members:
            mv.reference_id = mv.members[0].id
            mv.members[0].sync_confirmed = True
        self._edit(f"メンバー追加（{len(media_ids)}人）", mops.set_mv, mv)

    def remove_member(self) -> None:
        m = self._selected_member()
        if m is None:
            return
        if self._has_program():
            QMessageBox.information(self, "メンバーを外す",
                                    "タイムライン作成後は外せません。外す場合はタイムラインを作り直してください。")
            return
        mv = self.mv()
        mv.members = [x for x in mv.members if x.id != m.id]
        if mv.reference_id == m.id:
            mv.reference_id = mv.members[0].id if mv.members else None
        self._edit(f"メンバーを外す: {m.name}", mops.set_mv, mv)

    def _on_member_renamed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        mv = self.mv()
        if item.row() < len(mv.members) and item.text().strip():
            self._edit("名前を変更", mops.update_member, mv.members[item.row()].id, name=item.text().strip())

    def set_reference(self) -> None:
        m = self._selected_member()
        if m is None:
            return
        mv = self.mv()
        mv.reference_id = m.id
        base = m.offset
        for x in mv.members:
            x.offset -= base
        mv.member(m.id).sync_confirmed = True
        if self._has_program():
            QMessageBox.information(self, "基準", "タイムライン作成後は基準を変えられません。")
            return
        self._edit(f"基準を {m.name} に変更", mops.set_mv, mv)

    def confirm_tracks(self) -> None:
        m = self._selected_member()
        if m is None:
            return
        tracks = [TrackAssignment(stream=ta.stream, role=cb.currentData(), confirmed=True,
                                  guess_reason=ta.guess_reason)
                  for ta, cb in zip(m.tracks, self._role_boxes)]
        self._edit(f"{m.name} の音声割り当てを確定", mops.update_member, m.id, tracks=tracks)

    def confirm_sync(self) -> None:
        m = self._selected_member()
        if m is not None:
            self._edit(f"{m.name} の同期を確定", mops.update_member, m.id, sync_confirmed=True)

    def adjust_offset(self) -> None:
        m = self._selected_member()
        d = self.offset_delta.value()
        if m is None or abs(d) < 1e-6:
            return
        self._edit(f"{m.name} の開始位置を {d:+.3f} 秒調整", mops.adjust_member_offset, m.id, d)

    # ----------------------------------------------------------------- sync
    def auto_sync(self) -> None:
        mv = self.mv()
        if len(mv.members) < 2:
            QMessageBox.information(self, "同期", "2人以上のメンバーを追加してください。")
            return
        if self._has_program():
            QMessageBox.information(self, "同期", "タイムライン作成後は「開始位置を調整」で修正してください。")
            return
        ref = mv.member(mv.reference_id) if mv.reference_id else mv.members[0]
        jobs = []
        for m in [ref] + [x for x in mv.members if x.id != ref.id]:
            media = self.ctx.project.get_media(m.media_id)
            if media is None or not media.path.exists():
                QMessageBox.warning(self, "同期", f"{m.name} の録画が見つかりません。")
                return
            if not media.info.audio_streams:
                QMessageBox.warning(self, "同期", f"{m.name} の録画に音声がないため自動同期できません。手動で調整してください。")
                return
            jobs.append({"member_id": m.id, "path": media.path, "duration": media.duration or 0,
                         "streams": list(range(media.info.audio_track_count))})
        run_with_progress(self, "音声を照合して同期しています…", run_sync, jobs,
                          self.ctx.project.root / "cache", self.ctx.settings.ffmpeg_path or None,
                          on_done=self._apply_sync,
                          on_error=lambda msg: QMessageBox.warning(self, "同期に失敗", msg))

    def _apply_sync(self, results: dict) -> None:
        mv = self.mv()
        lines = []
        for m in mv.members:
            r = results.get(m.id)
            if r is None:
                continue
            m.offset = r.offset
            m.sync_confidence = r.confidence
            m.sync_method = r.method
            m.drift_ms_per_hour = r.drift_ms_per_hour
            m.sync_confirmed = False
            lines.append(f"{m.name}: {r.offset:+.3f}秒（確信度 {r.confidence * 100:.0f}%・{r.method}）"
                         + "".join(f"\n  ⚠ {w}" for w in r.warnings))
        self._edit("自動同期", mops.set_mv, mv)
        self.sync_info.setText("\n".join(lines) + "\n結果を再生して確認し、「同期を確定」を押してください。")
        self.sync_finished.emit()

    # -------------------------------------------------------------- timeline
    def build_timeline(self) -> None:
        mv = self.mv()
        if not mv.members:
            QMessageBox.information(self, "タイムライン作成", "メンバーを追加してください。")
            return
        issues = mv.unconfirmed()
        tl = self.ctx.session.timeline
        msg = ""
        if tl.clips:
            msg += "現在のタイムラインを複数視点用に置き換えます（「元に戻す」で戻せます）。\n\n"
        if issues:
            msg += "次の項目が未確認です:\n" + "\n".join(issues[:12]) + "\n\n"
        if msg:
            ans = QMessageBox.question(self, "タイムライン作成", msg + "続けますか？")
            if ans != QMessageBox.StandardButton.Yes:
                return
        durations = {m.media_id: (self.ctx.project.get_media(m.media_id).duration or 0)
                     for m in mv.members if self.ctx.project.get_media(m.media_id)}
        self.do_build(durations)

    def do_build(self, durations: dict[int, float]) -> bool:
        mv = self.mv()
        return self._edit("複数視点タイムラインを作成", mops.build_multiview_timeline, mv, durations)

    def switch_by_index(self, i: int) -> None:
        mv = self.mv()
        if i < len(mv.members):
            self.switch_to(mv.members[i].id)

    def switch_to(self, member_id: str) -> None:
        if not self._has_program():
            self.ctx.message.emit("先に「複数視点タイムラインを作成」してください")
            return
        name = self.mv().member(member_id).name
        self._edit(f"視点切り替え: {name}（{format_duration(self.position)}〜）",
                   mops.switch_at, member_id, self.position)

    # -------------------------------------------------------------- preview
    def _rebuild_players(self, members: list[Member]) -> None:
        if set(self.players) == {m.id for m in members}:
            for m in members:
                self.players[m.id][3].setText(f"{m.name}")
            return
        for pl, ao, vw, lab in self.players.values():
            pl.stop()
            pl.setSource(QUrl())
            pl.deleteLater()
            ao.deleteLater()
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.players = {}
        cols = 2 if len(members) <= 4 else 3
        for i, m in enumerate(members):
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            head = QHBoxLayout()
            lab = QLabel(m.name)
            lab.setStyleSheet(f"color: {m.color}; font-weight: 600;")
            head.addWidget(lab)
            head.addStretch(1)
            b_listen = QPushButton("音声")
            b_listen.setCheckable(True)
            b_listen.setToolTip("プレビューでこの人の音声を聞く")
            b_listen.toggled.connect(lambda on, mid=m.id: self._listen(mid if on else None))
            head.addWidget(b_listen)
            b = QPushButton(f"この視点にする ({i + 1})")
            b.clicked.connect(lambda _=False, mid=m.id: self.switch_to(mid))
            head.addWidget(b)
            v.addLayout(head)
            vw = QVideoWidget()
            vw.setMinimumSize(160, 90)
            vw.setStyleSheet(f"background: black; border: 2px solid {m.color};")
            v.addWidget(vw, 1)
            pl = QMediaPlayer(self)
            ao = QAudioOutput(self)
            ao.setMuted(True)
            pl.setAudioOutput(ao)
            pl.setVideoOutput(vw)
            media = self.ctx.project.get_media(m.media_id) if self.ctx.project else None
            if media and media.path.exists():
                pl.setSource(QUrl.fromLocalFile(str(media.path)))
            self.players[m.id] = (pl, ao, vw, lab)
            self.grid.addWidget(box, i // cols, i % cols)

    def _listen(self, member_id: str | None) -> None:
        self.listen_member = member_id
        for mid, (_pl, ao, _vw, _lab) in self.players.items():
            ao.setMuted(mid != member_id)

    def _local_time(self, m: Member, t: float) -> float | None:
        tl = self.ctx.session.timeline
        try:
            vt = mops.member_video_track(tl, m.id)
            c = tl.clip_at(vt.id, t)
            return c.source_time(t) if c else None
        except EditError:
            media = self.ctx.project.get_media(m.media_id)
            local = t - m.offset
            return local if media and 0 <= local < (media.duration or 0) else None

    @staticmethod
    def _set_label(lab, m: Member, local: float | None, current: str | None) -> None:
        if local is None:
            text = f"{m.name}（録画なし）"
        else:
            text = m.name + ("  ● 表示中" if m.id == current else "")
        if lab.text() != text:
            lab.setText(text)

    def seek(self, t: float) -> None:
        dur = self._duration() or max((m.offset + (self.ctx.project.get_media(m.media_id).duration or 0)
                                       for m in self.mv().members), default=0.0)
        self.position = max(0.0, min(t, dur))
        mv = self.mv()
        current = mops.angle_at(self.ctx.session.timeline, self.position) if self._has_program() else None
        for m in mv.members:
            if m.id not in self.players:
                continue
            pl, _ao, vw, lab = self.players[m.id]
            local = self._local_time(m, self.position)
            self._set_label(lab, m, local, current)
            if local is None:
                pl.pause()
            else:
                pl.setPosition(int(local * 1000))
                if self.playing:
                    pl.play()
        self.slider.blockSignals(True)
        self.slider.setValue(int(self.position / dur * 1000) if dur else 0)
        self.slider.blockSignals(False)
        self.pos_label.setText(format_duration(self.position))
        self.strip.position = self.position
        self.strip.update()

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    def play(self) -> None:
        if not self.players:
            return
        self.playing = True
        self._last = time.monotonic()
        self.seek(self.position)
        self.timer.start()
        self.b_play.setText("⏸ 停止")

    def pause(self) -> None:
        self.playing = False
        self.timer.stop()
        for pl, *_ in self.players.values():
            pl.pause()
        self.b_play.setText("▶ 再生")

    def _tick(self) -> None:
        now = time.monotonic()
        self.position += now - self._last
        self._last = now
        if self.position >= self._duration() > 0:
            self.pause()
        # resync players that drifted (> 150 ms) and update labels
        mv = self.mv()
        current = mops.angle_at(self.ctx.session.timeline, self.position) if self._has_program() else None
        for m in mv.members:
            if m.id not in self.players:
                continue
            pl, _ao, _vw, lab = self.players[m.id]
            local = self._local_time(m, self.position)
            # recordings that start later must lose "（録画なし）" once they begin
            self._set_label(lab, m, local, current)
            if local is None:
                pl.pause()
            elif abs(pl.position() / 1000 - local) > 0.15:
                pl.setPosition(int(local * 1000))
                pl.play()
        self.pos_label.setText(format_duration(self.position))
        d = self._duration()
        self.slider.blockSignals(True)
        self.slider.setValue(int(self.position / d * 1000) if d else 0)
        self.slider.blockSignals(False)
        self.strip.position = self.position
        self.strip.update()

    # ------------------------------------------------------------ AI views
    def _profile(self):
        from editai.multicam import director as vd
        from editai.templates.apply import switch_profile_for
        if self.shorts.isChecked():
            return vd.SHORTS
        return switch_profile_for(self.ctx.session.timeline) or vd.LONG_FORM

    def suggest_views(self) -> None:
        from editai.multicam import director as vd

        if not self._has_program():
            QMessageBox.information(self, "視点の提案", "先に「複数視点タイムラインを作成」してください。")
            return
        tl = self.ctx.session.timeline.model_copy(deep=True)
        paths = {m.id: m.path for m in self.ctx.project.list_media()}

        def done(result):
            segs, issues = result
            props = vd.to_proposals(self.ctx.session.timeline, segs)
            self.ctx.add_proposals(props, replace_source="multiview")
            self._show_issues(issues)
            self.tabs.setCurrentIndex(self.view_tab)
            self.ctx.message.emit(f"視点の提案 {len(props)} 件")
            self.views_suggested.emit()

        run_with_progress(self, "各視点を分析しています…", vd.run_view_analysis, tl, paths,
                          self.ctx.project.root / "cache", self.ctx.settings.ffmpeg_path or None,
                          self._profile(), on_done=done,
                          on_error=lambda m: QMessageBox.warning(self, "視点の提案に失敗", m))

    def check_now(self) -> None:
        from editai.multicam import director as vd

        if not self._has_program():
            return
        mv = self.mv()
        issues = vd.check_switches(mops.program_switches(self.ctx.session.timeline),
                                   {m.id: m.name for m in mv.members}, self._profile())
        self._show_issues(issues)

    def _show_issues(self, issues) -> None:
        if not issues:
            self.issue_label.setStyleSheet(f"color: {theme.OK};")
            self.issue_label.setText("現在の視点切り替えに大きな問題は見つかりませんでした。")
            return
        self.issue_label.setStyleSheet(f"color: {theme.WARN};")
        self.issue_label.setText("\n".join(f"⚠ {format_duration(i.time)} {i.message}" for i in issues[:8]))
