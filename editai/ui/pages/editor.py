"""Edit screen: media, preview, timeline, clip properties, history."""

from __future__ import annotations

import math
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QListWidget,
                               QMenu, QMessageBox, QPushButton, QSizePolicy, QSlider, QSplitter,
                               QStackedWidget, QTabWidget, QTextBrowser, QToolBar, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from editai.core.paths import (AUDIO_EXTENSIONS, VIDEO_EXTENSIONS, PathValidationError,
                               validate_media_path)
from editai.core.project import MediaItem, MediaStatus, Project
from editai.render.ffmpeg_render import RenderSettings, render_timeline
from editai.subtitles.model import get_subs
from editai.timeline import ops
from editai.timeline.ops import EditError
from editai.ui import theme
from editai.ui.clip_inspector import ClipInspector
from editai.ui.context import AppContext
from editai.ui.pages.common import placeholder_label
from editai.ui.mix_manager import MixManager
from editai.ui.preview import PreviewController
from editai.ui.proposals import ProposalPanel
from editai.ui.quality_panel import QualityPanel
from editai.ui.timeline_widget import MIN_PPS, TimelineView
from editai.ui.waveform_store import WaveformStore
from editai.ui.workers import run_in_background, run_with_progress
from editai.video.probe import MediaInfo, format_duration, probe

STATUS_LABEL = {MediaStatus.OK: "", MediaStatus.MISSING: "見つかりません",
                MediaStatus.CHANGED: "元ファイルが変更されています"}


def media_filter() -> str:
    v = " ".join(f"*{e}" for e in sorted(VIDEO_EXTENSIONS))
    a = " ".join(f"*{e}" for e in sorted(AUDIO_EXTENSIONS))
    return f"動画・音声 ({v} {a});;動画 ({v});;音声 ({a});;すべて (*)"


class EditorPage(QWidget):
    import_finished = Signal(int, int)   # (added, failed) - also used by tests
    analysis_finished = Signal()
    audio_checked = Signal(object)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self._pending = 0
        self._batch_added = 0
        self._batch_errors: list[str] = []
        self._batch_results: dict[int, MediaInfo] = {}
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_toolbar())

        # left: assets / sounds / templates
        self.media_tree = QTreeWidget()
        self.media_tree.setHeaderLabels(["名前", "種類", "長さ", "音声"])
        self.media_tree.setRootIsDecorated(False)
        self.media_tree.setAlternatingRowColors(True)
        self.media_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.media_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.media_tree.customContextMenuRequested.connect(self._media_menu)
        self.media_tree.currentItemChanged.connect(lambda *_: self._show_details())
        self.media_tree.itemDoubleClicked.connect(lambda *_: self.add_selected_to_timeline())
        self.media_tree.setColumnWidth(0, 150)
        self.media_tree.setColumnWidth(1, 44)
        self.media_tree.setColumnWidth(2, 80)
        media_box = QWidget()
        ml = QVBoxLayout(media_box)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(self.media_tree)
        b_add_tl = QPushButton("タイムラインに追加 ↓")
        b_add_tl.setToolTip("選択した素材をタイムラインの最後に追加（ダブルクリックでも可）")
        b_add_tl.clicked.connect(self.add_selected_to_timeline)
        ml.addWidget(b_add_tl)
        self.left_tabs = QTabWidget()
        self.left_tabs.addTab(media_box, "素材")
        self.left_tabs.setMinimumWidth(220)

        # center: preview
        self.video = QVideoWidget()
        self.video.setMinimumSize(320, 180)
        self.video.setStyleSheet("background: black;")
        self.preview = PreviewController(self.video)
        self.preview.position_changed.connect(self._on_position)
        self.preview.playing_changed.connect(
            lambda on: self.b_play.setText("⏸ 停止" if on else "▶ 再生"))
        transport = QHBoxLayout()
        self.b_start = QPushButton("⏮")
        self.b_start.setToolTip("先頭へ (Home)")
        self.b_start.clicked.connect(lambda: self.preview.seek(0))
        self.b_back = QPushButton("◀1")
        self.b_back.setToolTip("1フレーム戻る (←)")
        self.b_back.clicked.connect(lambda: self.preview.step_frames(-1))
        self.b_play = QPushButton("▶ 再生")
        self.b_play.setToolTip("再生 / 停止 (Space)")
        self.b_play.clicked.connect(self.preview.toggle)
        self.b_fwd = QPushButton("1▶")
        self.b_fwd.setToolTip("1フレーム進む (→)")
        self.b_fwd.clicked.connect(lambda: self.preview.step_frames(1))
        self.b_in = QPushButton("IN")
        self.b_in.setToolTip("範囲の開始を再生位置に (I)")
        self.b_in.clicked.connect(self.mark_in)
        self.b_out = QPushButton("OUT")
        self.b_out.setToolTip("範囲の終了を再生位置に (O)")
        self.b_out.clicked.connect(self.mark_out)
        for b in (self.b_start, self.b_back, self.b_play, self.b_fwd, self.b_in, self.b_out):
            transport.addWidget(b)
        transport.addStretch(1)
        self.time_label = QLabel("00:00.000 / 00:00.000")
        transport.addWidget(self.time_label)
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.video, 1)
        self.caption = QLabel("")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setWordWrap(True)
        self.caption.setMinimumHeight(24)
        self.caption.setStyleSheet("font-size: 15px; font-weight: 600; color: white;")
        cl.addWidget(self.caption)
        cl.addLayout(transport)
        self.mix_note = QLabel("")
        self.mix_note.setObjectName("Dim")
        self.mix_note.setWordWrap(True)
        cl.addWidget(self.mix_note)
        # mixed preview sound of all audio tracks (D-022)
        self._syncing_slider = False
        self.mixer = MixManager(self)
        self.mixer.ready.connect(self._on_mix_ready)
        self.mixer.failed.connect(self._on_mix_failed)
        self._mix_key = ""
        self.solo_track_id: str | None = None

        # right: details / clip / AI / history
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.inspector = ClipInspector()
        self.inspector.apply_requested.connect(self._apply_clip_props)
        self.detail_stack = QStackedWidget()
        self.detail_stack.addWidget(self.details)
        self.detail_stack.addWidget(self.inspector)
        self.history = QListWidget()
        self.right_tabs = QTabWidget()
        self.right_tabs.addTab(self.detail_stack, "詳細")
        self.proposal_panel = ProposalPanel(ctx, title="AI・分析・品質チェックの提案。チェックして適用、または却下できます。")
        self.ai_tab_index = self.right_tabs.addTab(self.proposal_panel, "提案")
        self.right_tabs.addTab(self.history, "編集履歴")
        self.tempo_view = QTextBrowser()
        self.tempo_view.setPlaceholderText("「動画を分析」を実行すると、テンポの診断が表示されます。")
        self.right_tabs.addTab(self.tempo_view, "テンポ")
        self.quality = QualityPanel(ctx)
        self.quality_tab = self.right_tabs.addTab(self.quality, "品質")
        self.right_tabs.setMinimumWidth(250)

        # bottom: timeline
        self.timeline_view = TimelineView()
        cv = self.timeline_view.canvas
        cv.seek_requested.connect(self.preview.seek)
        cv.move_requested.connect(self._on_move)
        cv.trim_requested.connect(self._on_trim)
        cv.selection_changed.connect(self._on_selection)
        cv.track_toggle_requested.connect(self._on_track_toggle)
        self.waveforms = WaveformStore(self)
        self.waveforms.updated.connect(cv.update)
        cv.waveforms = self.waveforms
        # zoom bar right above the timeline
        zbar = QHBoxLayout()
        zbar.setContentsMargins(0, 2, 0, 2)
        b_zout = QPushButton("－")
        b_zout.setToolTip("縮小 (Ctrl+-)")
        b_zout.setFixedWidth(30)
        b_zout.clicked.connect(lambda: self._zoom(1 / 1.5))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(0, 1000)
        self.zoom_slider.setFixedWidth(220)
        self.zoom_slider.setToolTip("タイムラインのズーム（左: 全体 / 右: 1コマ単位）")
        self.zoom_slider.valueChanged.connect(self._zoom_from_slider)
        b_zin = QPushButton("＋")
        b_zin.setToolTip("拡大 (Ctrl+=)")
        b_zin.setFixedWidth(30)
        b_zin.clicked.connect(lambda: self._zoom(1.5))
        b_fit = QPushButton("全体を表示")
        b_fit.setToolTip("タイムライン全体を画面に収める (Ctrl+0)")
        b_fit.clicked.connect(self.timeline_view.fit_all)
        hint = QLabel("ホイール: 左右に移動　Shift+ホイール: 上下　Ctrl+ホイール: マウスの位置でズーム"
                      "　S: 分割　I/O: 範囲　Shift+Delete: 範囲を詰めて削除")
        hint.setObjectName("Dim")
        for w in (QLabel("ズーム"), b_zout, self.zoom_slider, b_zin, b_fit):
            zbar.addWidget(w)
        zbar.addSpacing(12)
        zbar.addWidget(hint, 1)
        cv.zoom_changed.connect(self._sync_zoom_slider)
        tl_box = QWidget()
        tlb = QVBoxLayout(tl_box)
        tlb.setContentsMargins(0, 0, 0, 0)
        tlb.setSpacing(0)
        tlb.addLayout(zbar)
        tlb.addWidget(self.timeline_view, 1)

        top = QSplitter(Qt.Orientation.Horizontal)
        top.addWidget(self.left_tabs)
        top.addWidget(center)
        top.addWidget(self.right_tabs)
        top.setStretchFactor(1, 1)
        top.setSizes([280, 800, 320])
        vsplit = QSplitter(Qt.Orientation.Vertical)
        vsplit.addWidget(top)
        vsplit.addWidget(tl_box)
        vsplit.setStretchFactor(0, 3)
        vsplit.setStretchFactor(1, 2)
        vsplit.setSizes([520, 300])
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(8, 8, 8, 8)
        bl.addWidget(vsplit)
        root.addWidget(body, 1)

        self.no_project = placeholder_label(
            "プロジェクトが開かれていません。\nホームまたはプロジェクト一覧から作成・選択してください。")
        root.addWidget(self.no_project, 1)
        self._body = body
        self._install_shortcuts()

        ctx.project_opened.connect(self._on_project_opened)
        ctx.project_closed.connect(self._on_project_closed)
        ctx.settings_changed.connect(lambda _s: self._show_details())
        ctx.timeline_changed.connect(self.refresh_timeline)
        ctx.proposals_changed.connect(self._refresh_markers)
        self._on_project_closed()

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self) -> QToolBar:
        tb = QToolBar()
        tb.setMovable(False)

        def act(text, slot, shortcut=None, tip=""):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
                a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            a.setToolTip(f"{tip or text}" + (f" ({QKeySequence(shortcut).toString()})" if shortcut else ""))
            a.triggered.connect(slot)
            return a

        self.act_import = act("＋ 素材", self.choose_files, "Ctrl+I", "素材を追加")
        self.act_save = act("保存", self._save, QKeySequence.StandardKey.Save)
        self.act_check = act("素材チェック", lambda: self.check_media(always_report=True))
        self.act_undo = act("元に戻す", self.undo, QKeySequence.StandardKey.Undo)
        self.act_redo = act("やり直し", self.redo, "Ctrl+Y")
        self.act_split = act("分割", self.split, "S", "再生位置で分割")
        self.act_delete = act("削除", self.delete_selected, QKeySequence.StandardKey.Delete,
                              "選択クリップを削除（隙間は残る）")
        self.act_ripple = act("範囲を詰めて削除", self.ripple_delete_range, "Shift+Delete",
                              "IN〜OUTの範囲を全トラックから削除して詰める")
        self.act_join = act("結合", self.join_selected, "J", "連続した2つのクリップを結合")
        self.act_unlink = act("リンク解除", self.unlink_selected, "", "映像と音声のリンクを解除")
        self.act_zoom_in = act("拡大", lambda: self._zoom(1.5), "Ctrl+=")
        self.act_zoom_out = act("縮小", lambda: self._zoom(1 / 1.5), "Ctrl+-")
        self.act_fit = act("全体を表示", lambda: self.timeline_view.fit_all(), "Ctrl+0",
                           "タイムライン全体を画面に収める")
        self.act_analyze = act("動画を分析", self.analyze, "Ctrl+Shift+A",
                               "無音・言い直し・待ち時間・見どころ・テンポを分析して提案します（自動では削除しません）")
        self.act_audio = act("音声チェック", self.audio_check, "",
                             "声の重複（マイクとDiscord）・ゲーム音の重複・音割れ・音量差・BGMの大きさを確認します")
        self.act_capcut = act("CapCut用に書き出し", self.export_capcut, "",
                              "動画・個別の音声・字幕・編集点をまとめて書き出します（CapCutのファイルは変更しません）")
        self.act_export = act("書き出し", self.export_render, "Ctrl+E",
                              "タイムラインを動画として書き出し（元ファイルは変更しません）")
        self.act_detail = QAction("詳細モード", self)
        self.act_detail.setCheckable(True)
        self.act_detail.setChecked(self.ctx.settings.detail_mode)
        self.act_detail.toggled.connect(self._toggle_detail)
        self.project_actions = [self.act_import, self.act_save, self.act_check, self.act_split,
                                self.act_delete, self.act_ripple, self.act_join, self.act_unlink,
                                self.act_zoom_in, self.act_zoom_out, self.act_fit, self.act_export,
                                self.act_analyze, self.act_audio, self.act_capcut]
        for a in (self.act_import, self.act_save, self.act_check):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.act_undo, self.act_redo):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.act_split, self.act_delete, self.act_ripple, self.act_join, self.act_unlink):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.act_zoom_out, self.act_zoom_in, self.act_fit):
            tb.addAction(a)
        # second row: analysis, AI helpers and export (always visible, also on 1366x768)
        tb2 = QToolBar()
        tb2.setMovable(False)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("長尺", "long")
        self.mode_combo.addItem("Shorts", "shorts")
        self.mode_combo.setToolTip("分析の基準（Shortsはテンポ重視でより細かく提案します）")
        tb2.addWidget(QLabel(" 分析: "))
        tb2.addWidget(self.mode_combo)
        tb2.addAction(self.act_analyze)
        tb2.addAction(self.act_audio)
        tb2.addSeparator()
        tb2.addAction(self.act_export)
        tb2.addAction(self.act_capcut)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb2.addWidget(spacer)
        self.project_label = QLabel("")
        self.project_label.setObjectName("Dim")
        tb2.addWidget(self.project_label)
        tb2.addSeparator()
        tb2.addAction(self.act_detail)
        for a in tb.actions() + tb2.actions():
            self.addAction(a)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        bl.addWidget(tb)
        bl.addWidget(tb2)
        self._toolbar = tb
        return box

    def _install_shortcuts(self) -> None:
        ctxs = Qt.ShortcutContext.WidgetWithChildrenShortcut
        for key, fn in (("Space", lambda: self.preview.toggle()),
                        ("Left", lambda: self.preview.step_frames(-1)),
                        ("Right", lambda: self.preview.step_frames(1)),
                        ("Shift+Left", lambda: self.preview.seek(self.preview.position - 1)),
                        ("Shift+Right", lambda: self.preview.seek(self.preview.position + 1)),
                        ("Home", lambda: self.preview.seek(0)),
                        ("End", lambda: self.preview.seek(self._tl().duration if self._tl() else 0)),
                        ("I", self.mark_in), ("O", self.mark_out),
                        ("Ctrl+Shift+Z", self.redo)):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(ctxs)
            sc.activated.connect(fn)

    def _toggle_detail(self, on: bool) -> None:
        s = self.ctx.settings.model_copy(update={"detail_mode": on})
        self.ctx.update_settings(s)

    @property
    def project(self) -> Project | None:
        return self.ctx.project

    def _tl(self):
        return self.ctx.session.timeline if self.ctx.session else None

    def _on_project_opened(self, project: Project) -> None:
        self._body.show()
        self.no_project.hide()
        for a in self.project_actions:
            a.setEnabled(True)
        self.project_label.setText(f"プロジェクト: {project.name}")
        self.timeline_view.canvas.mark_in = self.timeline_view.canvas.mark_out = None
        self.waveforms.reset(project.root / "cache", {})
        self.waveforms.ffmpeg = self.ctx.settings.ffmpeg_path or None
        self.refresh_media()
        self.refresh_timeline()
        self.timeline_view.fit_all()
        # once more after the layout has settled (the width is final only then)
        QTimer.singleShot(150, self.timeline_view.fit_all)
        self.check_media(always_report=False)

    def _on_project_closed(self) -> None:
        self.preview.pause()
        self.preview.player.setSource("")
        self.preview._source = None
        self.preview.set_mix(None)
        self._mix_key = ""
        self.solo_track_id = self.timeline_view.canvas.solo_track_id = None
        self._body.hide()
        self.no_project.show()
        for a in self.project_actions + [self.act_undo, self.act_redo]:
            a.setEnabled(False)
        self.project_label.setText("")
        self.media_tree.clear()
        self.details.clear()
        self.history.clear()

    def _save(self) -> None:
        if self.project:
            self.ctx.autosave_now()
            self.ctx.message.emit("保存しました")

    # ------------------------------------------------------------ timeline
    def media_maps(self) -> tuple[dict[int, str], dict[int, Path], dict[int, MediaItem]]:
        items = {m.id: m for m in self.project.list_media()} if self.project else {}
        return ({i: (m.label or m.file_name) for i, m in items.items()},
                {i: m.path for i, m in items.items()}, items)

    def refresh_timeline(self) -> None:
        tl = self._tl()
        if tl is None:
            return
        names, paths, _items = self.media_maps()
        self.waveforms.set_paths(paths)
        self.timeline_view.canvas.set_timeline(tl, names)
        self.preview.set_timeline(tl, paths)
        self._request_mix()
        self._refresh_markers()
        s = self.ctx.session
        self.act_undo.setEnabled(s.can_undo)
        self.act_redo.setEnabled(s.can_redo)
        self.act_undo.setToolTip(f"元に戻す: {s.undo_stack[-1].label}" if s.can_undo else "元に戻す")
        self.act_redo.setToolTip(f"やり直し: {s.redo_stack[-1].label}" if s.can_redo else "やり直し")
        self.history.clear()
        for at, label in reversed(s.log[-300:]):
            self.history.addItem(f"{at[11:]}  {label}")
        self._on_selection(self.timeline_view.canvas.selected)
        self._update_time_label()

    def _refresh_markers(self) -> None:
        cv = self.timeline_view.canvas
        tl = self._tl()
        fp = tl.fingerprint() if tl else ""
        marks = []
        for p in self.ctx.proposals:
            if p.status != "pending" or p.start is None or p.end is None:
                continue
            if p.basis and p.basis != fp:
                continue
            if p.action.type == "cut_range":
                marks.append((p.start, p.end, "#55f5523d"))
            elif p.action.type == "highlight":
                marks.append((p.start, p.end, "#40f5b83d"))
        cv.markers = marks
        cv.update()

    def analyze(self) -> None:
        tl = self._tl()
        if not self.project or tl is None or tl.duration <= 0:
            QMessageBox.information(self, "分析", "タイムラインが空です。")
            return
        from editai.analysis.runner import run_analysis, to_proposals

        _n, paths, _i = self.media_maps()
        mode = self.mode_combo.currentData()

        def done(res):
            self.ctx.add_proposals(to_proposals(res), replace_source="analysis")
            self.project.set_state("analysis", res.summary_state())
            self.project.save()
            self._show_tempo(res)
            n_cut = len(res.cuts)
            saving = sum(c.saving for c in res.cuts if c.naturalness >= 0.6)
            self.right_tabs.setCurrentIndex(self.ai_tab_index)
            self.ctx.message.emit(f"分析完了: カット候補 {n_cut} 件（自然なものだけで約{saving:.0f}秒短縮）"
                                  f"・見どころ {len(res.highlights)} 件")
            self.analysis_finished.emit()

        run_with_progress(self, "動画を分析しています…", run_analysis, tl.model_copy(deep=True), paths,
                          self.project.root / "cache", self.ctx.settings.ffmpeg_path or None, mode,
                          on_done=done, on_error=lambda m: QMessageBox.warning(self, "分析に失敗", m))

    def audio_check(self) -> None:
        tl = self._tl()
        if not self.project or tl is None or not tl.tracks_of("audio"):
            QMessageBox.information(self, "音声チェック", "タイムラインに音声がありません。")
            return
        from editai.audio.checks import run_audio_check

        _n, paths, _i = self.media_maps()

        def done(rep):
            self.ctx.add_proposals(rep.proposals, replace_source="audio")
            msg = "\n".join(f"・{i}" for i in rep.issues) or "大きな問題は見つかりませんでした。"
            if self.isVisible():
                QMessageBox.information(self, "音声チェック", msg + ("\n\n修正案は「提案」タブにあります（自動では変更しません）。"
                                                                    if rep.proposals else ""))
            self.audio_checked.emit(rep)

        run_with_progress(self, "音声を確認しています…", run_audio_check, tl.model_copy(deep=True), paths,
                          self.project.root / "cache", self.ctx.settings.ffmpeg_path or None,
                          on_done=done, on_error=lambda m: QMessageBox.warning(self, "音声チェックに失敗", m))

    def _show_tempo(self, res) -> None:
        t = res.tempo
        rows = "".join(f"<tr><td>{i}分</td><td>{'█' * int(r * 20)} {r * 100:.0f}%</td></tr>"
                       for i, r in enumerate(t.per_minute))
        notes = "".join(f"<li>{escape(n)}</li>" for n in t.notes) or "<li>大きな問題はありません。</li>"
        good = [c for c in res.cuts if c.naturalness >= 0.6]
        self.tempo_view.setHtml(
            f"<h3>テンポ診断（{'Shorts' if res.mode == 'shorts' else '長尺'}）</h3>"
            f"<p>長さ {format_duration(t.duration)} / 会話の割合 {t.speech_ratio * 100:.0f}%</p>"
            f"<p>自然なカット候補をすべて採用すると: {format_duration(t.after_cuts(good))}</p>"
            f"<ul>{notes}</ul><h4>1分ごとの会話量</h4><table>{rows}</table>"
            "<p style='color:#8a93a3'>テンポと自然さが衝突する場合は自然さを優先しています。"
            "カット数を増やすこと自体は目的にしていません。</p>")

    def _edit(self, label: str, fn, /, *args, **kwargs) -> bool:
        try:
            self.ctx.edit(label, fn, *args, **kwargs)
        except EditError as exc:
            self.ctx.message.emit(str(exc))
            if self.isVisible():
                QMessageBox.information(self, label, str(exc))
            return False
        self.ctx.message.emit(label)
        return True

    def add_selected_to_timeline(self) -> None:
        if not self.project or not self.ctx.session:
            return
        ids = self._selected_ids()
        if not ids and self.media_tree.currentItem():
            ids = [self.media_tree.currentItem().data(0, Qt.ItemDataRole.UserRole)]
        for mid in ids:
            m = self.project.get_media(mid)
            if m is None:
                continue
            if m.status == MediaStatus.MISSING:
                self.ctx.message.emit(f"{m.file_name} が見つからないため追加できません")
                continue
            self._edit(f"タイムラインに追加: {m.file_name}", ops.add_media, m.id, m.kind,
                       m.duration, m.info.audio_track_count)

    def split(self) -> None:
        sel = self.timeline_view.canvas.selected or None
        self._edit("分割", ops.split_at, self.preview.position, sel)

    def delete_selected(self) -> None:
        sel = self.timeline_view.canvas.selected
        if sel:
            self._edit(f"クリップ削除（{len(sel)}件）", ops.delete_clips, sel)

    def ripple_delete_range(self) -> None:
        cv = self.timeline_view.canvas
        if cv.mark_in is None or cv.mark_out is None or cv.mark_out <= cv.mark_in:
            QMessageBox.information(self, "範囲を詰めて削除",
                                    "IN（I キー）と OUT（O キー）で削除する範囲を指定してください。")
            return
        t0, t1 = cv.mark_in, cv.mark_out
        if self._edit(f"範囲を詰めて削除 {format_duration(t0)}〜{format_duration(t1)}",
                      ops.delete_range, t0, t1, True):
            cv.mark_in = cv.mark_out = None
            self.preview.seek(t0)

    def join_selected(self) -> None:
        sel = self.timeline_view.canvas.selected
        tl = self._tl()
        if tl is None or len(sel) != 2:
            QMessageBox.information(self, "結合", "結合する2つのクリップを選択してください（Ctrl+クリック）。")
            return
        self._edit("結合", ops.join_clips, sel[0], sel[1])

    def unlink_selected(self) -> None:
        sel = self.timeline_view.canvas.selected
        if sel:
            self._edit("リンク解除", ops.unlink, sel)

    def undo(self) -> None:
        if self.ctx.session and (label := self.ctx.session.undo()):
            self.ctx.message.emit(f"元に戻しました: {label}")

    def redo(self) -> None:
        if self.ctx.session and (label := self.ctx.session.redo()):
            self.ctx.message.emit(f"やり直しました: {label}")

    def focus_range(self) -> tuple[float, float] | None:
        cv = self.timeline_view.canvas
        if cv.mark_in is not None and cv.mark_out is not None and cv.mark_out > cv.mark_in:
            return (cv.mark_in, cv.mark_out)
        return None

    def mark_in(self) -> None:
        self.timeline_view.canvas.mark_in = self.preview.position
        self.timeline_view.canvas.update()

    def mark_out(self) -> None:
        self.timeline_view.canvas.mark_out = self.preview.position
        self.timeline_view.canvas.update()

    def _zoom(self, factor: float) -> None:
        self.timeline_view.zoom_at(factor)

    # slider position <-> pixels per second (logarithmic: whole video ... single frames)
    def _slider_to_pps(self, v: int) -> float:
        lo, hi = math.log(MIN_PPS), math.log(self.timeline_view.canvas.max_pps())
        return math.exp(lo + (hi - lo) * v / 1000)

    def _zoom_from_slider(self, v: int) -> None:
        if self._syncing_slider:
            return
        target = self._slider_to_pps(v)
        self.timeline_view.zoom_at(target / self.timeline_view.canvas.pps)

    def _sync_zoom_slider(self, pps: float) -> None:
        lo, hi = math.log(MIN_PPS), math.log(self.timeline_view.canvas.max_pps())
        self._syncing_slider = True
        self.zoom_slider.setValue(int(round((math.log(pps) - lo) / max(hi - lo, 1e-9) * 1000)))
        self._syncing_slider = False

    def _on_move(self, ids: list, delta: float, target) -> None:
        if abs(delta) < 1e-6 and target is None:
            return
        self._edit("クリップ移動", ops.move_clips, ids, delta, target)

    def _on_trim(self, clip_id: str, edge: str, t: float) -> None:
        tl = self._tl()
        if tl is None:
            return
        c = tl.clip(clip_id)
        _n, _p, items = self.media_maps()
        m = items.get(c.media_id)
        self._edit("トリミング", ops.trim_clip, clip_id, edge, t, m.duration if m else None)

    def _on_track_toggle(self, track_id: str, key: str) -> None:
        tl = self._tl()
        if tl is None:
            return
        tr = tl.track(track_id)
        if key == "solo":
            self.solo_track_id = None if self.solo_track_id == track_id else track_id
            self.timeline_view.canvas.solo_track_id = self.solo_track_id
            self.timeline_view.canvas.update()
            self._request_mix()
            return
        if key == "volume":
            v, ok = QInputDialog.getInt(self, "トラックの音量", f"{tr.name} の音量（%）",
                                        round(tr.volume * 100), 0, 400, 5)
            if ok and v != round(tr.volume * 100):
                self._edit(f"{tr.name} 音量 {v}%", ops.set_track_props, track_id, volume=v / 100)
            return
        new = not getattr(tr, key)
        label = {"muted": ("ミュート" if new else "ミュート解除") if tr.kind == "audio"
                 else ("非表示" if new else "表示"),
                 "locked": "ロック" if new else "ロック解除"}[key]
        self._edit(f"{tr.name} {label}", ops.set_track_props, track_id, **{key: new})

    # ------------------------------------------------------------ mixed preview sound
    def _request_mix(self) -> None:
        tl = self._tl()
        if tl is None:
            return
        if self.solo_track_id and not any(t.id == self.solo_track_id and t.kind == "audio"
                                          for t in tl.tracks):
            self.solo_track_id = self.timeline_view.canvas.solo_track_id = None
        if tl.duration <= 0 or not any(t.kind == "audio" for t in tl.tracks):
            self.preview.set_mix(None)
            self._mix_key = ""
            self.mix_note.setText("")
            return
        self.mixer.ffmpeg = self.ctx.settings.ffmpeg_path or "ffmpeg"
        _n, paths, _i = self.media_maps()
        # a cached mix arrives synchronously through _on_mix_ready and sets _mix_key
        key = self.mixer.request(tl, paths, self.solo_track_id)
        if key != self._mix_key:
            # the old mix no longer matches what you would hear: don't play it
            self.preview.set_mix(None, silent_until_mix=self.solo_track_id is not None)
            self._mix_key = ""
            self.mix_note.setText(self._mix_text(preparing=True))

    def _on_mix_ready(self, key: str, path) -> None:
        if key != self.mixer.latest:
            return
        self._mix_key = key
        self.preview.set_mix(path)
        self.mix_note.setText(self._mix_text(preparing=False))

    def _on_mix_failed(self, msg: str) -> None:
        self.preview.set_mix(None)
        self._mix_key = ""
        self.mix_note.setText("全トラックの音声を用意できませんでした（クリップ自身の音声を再生中）: " + msg[:120])

    def _mix_text(self, preparing: bool) -> str:
        tl = self._tl()
        solo = next((t.name for t in tl.tracks if t.id == self.solo_track_id), None) if tl else None
        if preparing:
            return (f"ソロ「{solo}」の音声を準備中…" if solo else
                    "全トラックの音声を準備中…（それまではクリップ自身の音声）")
        return (f"プレビュー音声: ソロ「{solo}」のみ（トラックの S で解除）" if solo else
                "プレビュー音声: 全トラックのミックス（M でミュート / S でソロ / % をクリックで音量）")

    def _on_selection(self, ids: list) -> None:
        tl = self._tl()
        if tl is not None and ids:
            names, _p, _i = self.media_maps()
            self.inspector.show_clips(tl, ids, names)
            if self.inspector.ids:
                self.detail_stack.setCurrentWidget(self.inspector)
                return
        self.detail_stack.setCurrentWidget(self.details)

    def _apply_clip_props(self, ids: list, props: dict) -> None:
        self._edit("クリップの設定を変更", ops.set_clip_props, ids, **props)

    def _on_position(self, t: float) -> None:
        self.timeline_view.canvas.set_playhead(t)
        if self.preview.playing:
            self.timeline_view.ensure_playhead_visible()
        self._update_time_label()

    def _update_caption(self) -> None:
        tl = self._tl()
        if tl is None:
            self.caption.setText("")
            return
        subs = get_subs(tl)
        cur = subs.at(self.preview.position)
        if not cur:
            self.caption.setText("")
            return
        st = subs.style_for(cur[0])
        self.caption.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {st.color};")
        self.caption.setText("\n".join((f"{c.speaker}: " if c.speaker else "") + c.text for c in cur))

    def _update_time_label(self) -> None:
        self._update_caption()
        tl = self._tl()
        dur = tl.duration if tl else 0.0
        self.time_label.setText(f"{format_duration(self.preview.position)} / {format_duration(dur)}")

    def render_settings(self) -> RenderSettings:
        tl = self._tl()
        _n, _paths, items = self.media_maps()
        s = RenderSettings()
        first = next((items[c.media_id] for c in tl.clips if c.media_id in items and items[c.media_id].info.video),
                     None) if tl else None
        if first and first.info.video:
            s.width = first.info.video.width - first.info.video.width % 2
            s.height = first.info.video.height - first.info.video.height % 2
            s.fps = first.info.video.fps or 30.0
        return s

    def export_capcut(self) -> None:
        tl = self._tl()
        if not self.project or tl is None or tl.duration <= 0:
            QMessageBox.information(self, "CapCut用に書き出し", "タイムラインが空です。")
            return
        from editai.ui.capcut_dialog import run_capcut_export
        _n, paths, _i = self.media_maps()
        run_capcut_export(self, self.ctx, self.render_settings(), paths)

    def export_render(self) -> None:
        tl = self._tl()
        if not self.project or tl is None or tl.duration <= 0:
            QMessageBox.information(self, "書き出し", "タイムラインが空です。")
            return
        default = self.project.root / "exports" / "timeline.mp4"
        default.parent.mkdir(exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, "書き出し先", str(default), "MP4 (*.mp4)")
        if not path:
            return
        _n, paths, items = self.media_maps()
        first_video = next((items[c.media_id] for c in tl.clips
                            if c.media_id in items and items[c.media_id].info.video), None)
        s = RenderSettings()
        if first_video and first_video.info.video:
            s.width = first_video.info.video.width - first_video.info.video.width % 2
            s.height = first_video.info.video.height - first_video.info.video.height % 2
            s.fps = first_video.info.video.fps or 30.0
        if get_subs(tl).cues:
            s.burn_subtitles = QMessageBox.question(
                self, "書き出し", "字幕を映像に焼き込みますか？\n（CapCutで字幕を編集する場合は「いいえ」を選び、SRTを別に書き出してください）"
            ) == QMessageBox.StandardButton.Yes
        ffmpeg = self.ctx.settings.ffmpeg_path or None
        run_with_progress(self, "書き出し中…", render_timeline, tl.model_copy(deep=True), paths,
                          Path(path), s, ffmpeg,
                          on_done=lambda out: QMessageBox.information(self, "書き出し", f"書き出しました:\n{out}"),
                          on_error=lambda m: QMessageBox.warning(self, "書き出しに失敗", m))

    # --------------------------------------------------------------- media
    def refresh_media(self) -> None:
        sel = self._selected_ids()
        self.media_tree.clear()
        if not self.project:
            return
        for m in self.project.list_media():
            kind = "動画" if m.kind == "video" else "音声"
            tracks = f"{m.info.audio_track_count}本" if m.info.audio_streams else "なし"
            name = m.label or m.file_name
            it = QTreeWidgetItem([name, kind, format_duration(m.duration), tracks])
            it.setData(0, Qt.ItemDataRole.UserRole, m.id)
            it.setToolTip(0, str(m.path))
            if m.status != MediaStatus.OK:
                color = QColor(theme.DANGER if m.status == MediaStatus.MISSING else theme.WARN)
                for c in range(4):
                    it.setForeground(c, color)
                it.setText(0, f"⚠ {name}")
                it.setToolTip(0, f"{STATUS_LABEL[m.status]}: {m.path}")
            self.media_tree.addTopLevelItem(it)
            if m.id in sel:
                it.setSelected(True)
        self._show_details()

    def _selected_ids(self) -> list[int]:
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in self.media_tree.selectedItems()]

    def choose_files(self) -> None:
        if not self.project:
            return
        files, _ = QFileDialog.getOpenFileNames(self, "素材を追加", "", media_filter())
        if files:
            self.import_paths(files)

    def import_paths(self, paths: list[str]) -> None:
        """Validate quickly on the UI thread, probe in the background, add on the UI thread.

        Files are added in the order the user selected them, regardless of which
        probe finishes first (important for player A/B/C/D ordering).
        """
        if not self.project:
            return
        self._batch_added, self._batch_errors = 0, []
        self._batch_results = {}
        valid: list[Path] = []
        for raw in paths:
            try:
                valid.append(validate_media_path(raw))
            except PathValidationError as exc:
                self._batch_errors.append(str(exc))
        self._pending = len(valid)
        if not valid:
            self._finish_batch()
            return
        self.ctx.message.emit(f"{len(valid)} 件の素材を解析しています…")
        ffprobe = self.ctx.settings.ffprobe_path or None
        for order, p in enumerate(valid):
            run_in_background(probe, p, ffprobe, owner=self,
                              on_done=lambda info, o=order: self._on_probed(o, info),
                              on_error=lambda msg, p=p: self._on_probe_failed(p, msg))

    def _on_probed(self, order: int, info: MediaInfo) -> None:
        self._batch_results[order] = info
        self._one_done()

    def _on_probe_failed(self, path: Path, msg: str) -> None:
        self._batch_errors.append(f"{path.name}: {msg}")
        self._one_done()

    def _one_done(self) -> None:
        self._pending -= 1
        if self._pending <= 0:
            self._finish_batch()

    def _finish_batch(self) -> None:
        if self.project is not None:
            for _order, info in sorted(self._batch_results.items()):
                try:
                    self.project.add_media(info)
                    self._batch_added += 1
                except Exception as exc:
                    self._batch_errors.append(f"{Path(info.path).name}: {exc}")
        self._batch_results = {}
        self.refresh_media()
        if self._batch_added:
            self.ctx.message.emit(f"{self._batch_added} 件の素材を追加しました")
        if self._batch_errors and self.isVisible():
            QMessageBox.warning(self, "追加できなかった素材", "\n".join(self._batch_errors[:20]))
        self.import_finished.emit(self._batch_added, len(self._batch_errors))

    def check_media(self, always_report: bool) -> None:
        if not self.project:
            return
        result = self.project.check_media()
        missing, changed = result[MediaStatus.MISSING], result[MediaStatus.CHANGED]
        self.refresh_media()
        if not (missing or changed):
            if always_report:
                QMessageBox.information(self, "素材チェック", "すべての素材が見つかりました。")
            return
        lines = [f"見つからない素材: {m.path}" for m in missing]
        lines += [f"変更された素材: {m.path}" for m in changed]
        if self.isVisible() or always_report:
            QMessageBox.warning(
                self, "素材チェック",
                "\n".join(lines[:20]) + "\n\n見つからない素材は右クリック →「場所を指定し直す」で再リンクできます。")
        self.ctx.message.emit(f"素材の問題: 欠落 {len(missing)} 件 / 変更 {len(changed)} 件")

    def _media_menu(self, pos) -> None:
        it = self.media_tree.itemAt(pos)
        if not it or not self.project:
            return
        item = self.project.get_media(it.data(0, Qt.ItemDataRole.UserRole))
        if item is None:
            return
        menu = QMenu(self)
        a_relink = menu.addAction("場所を指定し直す…")
        a_remove = menu.addAction("プロジェクトから外す")
        chosen = menu.exec(self.media_tree.viewport().mapToGlobal(pos))
        if chosen is a_relink:
            self._relink(item)
        elif chosen is a_remove:
            self._remove([m for m in (self.project.get_media(i) for i in self._selected_ids()) if m]
                         or [item])

    def _remove(self, items: list[MediaItem]) -> None:
        names = "\n".join(i.file_name for i in items[:10])
        ans = QMessageBox.question(
            self, "プロジェクトから外す",
            f"{len(items)} 件の素材をプロジェクトから外しますか？\n\n{names}\n\n"
            "元のファイルは削除されません。")
        if ans != QMessageBox.StandardButton.Yes:
            return
        tl = self._tl()
        used = {c.media_id for c in tl.clips} if tl else set()
        blocked = [i.file_name for i in items if i.id in used]
        if blocked:
            QMessageBox.information(self, "プロジェクトから外す",
                                    "タイムラインで使用中の素材は外せません。先にクリップを削除してください:\n"
                                    + "\n".join(blocked[:10]))
            items = [i for i in items if i.id not in used]
        for i in items:
            self.project.remove_media_reference(i.id)
        self.refresh_media()

    def _relink(self, item: MediaItem) -> None:
        f, _ = QFileDialog.getOpenFileName(self, f"{item.file_name} の場所を指定",
                                           str(item.path.parent), media_filter())
        if not f:
            return
        ffprobe = self.ctx.settings.ffprobe_path or None

        def done(info: MediaInfo):
            if self.project is None:
                return
            if info.kind != item.kind or info.audio_track_count != item.info.audio_track_count:
                ans = QMessageBox.question(
                    self, "確認", "選択したファイルは元の素材と種類または音声トラック数が異なります。再リンクしますか？")
                if ans != QMessageBox.StandardButton.Yes:
                    return
            self.project.relink_media(item.id, info)
            self.refresh_media()
            self.refresh_timeline()

        run_in_background(probe, f, ffprobe, owner=self, on_done=done,
                          on_error=lambda m: QMessageBox.warning(self, "再リンクできません", m))

    # ------------------------------------------------------------- details
    def _show_details(self) -> None:
        if not self.project:
            return
        it = self.media_tree.currentItem()
        if it is None:
            n = self.media_tree.topLevelItemCount()
            self.details.setHtml(f"<p>素材 {n} 件</p><p style='color:{theme.TEXT_DIM}'>"
                                 "素材を選択すると詳細が表示されます。ダブルクリックでタイムラインに追加します。</p>")
            return
        m = self.project.get_media(it.data(0, Qt.ItemDataRole.UserRole))
        if m is not None:
            self.details.setHtml(media_details_html(m, self.ctx.settings.detail_mode))
            self.detail_stack.setCurrentWidget(self.details)

    # --------------------------------------------------------- drag & drop
    def dragEnterEvent(self, e) -> None:
        if self.project and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.import_paths(paths)


def media_details_html(m: MediaItem, detail: bool) -> str:
    i = m.info
    rows = [("ファイル", escape(m.file_name)), ("種類", "動画" if m.kind == "video" else "音声"),
            ("長さ", format_duration(i.duration))]
    if i.video:
        fps = f"{i.video.fps:g} fps" if i.video.fps else "-"
        rows += [("解像度", i.resolution), ("フレームレート", fps)]
        if detail:
            rows += [("映像コーデック", escape(i.video.codec)), ("画素形式", escape(i.video.pix_fmt or "-"))]
    rows.append(("音声トラック数", str(i.audio_track_count)))
    if m.status != MediaStatus.OK:
        rows.append(("状態", f"<span style='color:{theme.DANGER}'>{STATUS_LABEL[m.status]}</span>"))
    if detail:
        rows += [("コンテナ", escape(i.format_name)), ("サイズ", f"{m.size_bytes / 1024**2:.1f} MB"),
                 ("場所", escape(str(m.path)))]
    html = "<table cellspacing=4>" + "".join(
        f"<tr><td style='color:{theme.TEXT_DIM}'>{k}</td><td>{v}</td></tr>" for k, v in rows) + "</table>"
    if i.audio_streams:
        html += "<h4>音声トラック</h4><table cellspacing=4>"
        html += (f"<tr style='color:{theme.TEXT_DIM}'><td>#</td><td>名前</td><td>ch</td>"
                 f"<td>Hz</td>{'<td>コーデック</td>' if detail else ''}</tr>")
        for a in i.audio_streams:
            html += (f"<tr><td>{a.audio_index + 1}</td><td>{escape(a.title or '-')}</td>"
                     f"<td>{a.channels or '-'}</td><td>{a.sample_rate or '-'}</td>"
                     f"{f'<td>{escape(a.codec)}</td>' if detail else ''}</tr>")
        html += "</table>"
        if len(i.audio_streams) >= 2:
            html += (f"<p style='color:{theme.TEXT_DIM}'>各トラックの役割（マイク / Discord / ゲーム音）の"
                     "割り当ては Phase 3 で実装予定です。トラック順だけで自動判定はしません。</p>")
    return html
