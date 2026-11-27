"""Edit screen (Phase 1: layout + media import. Preview/timeline editing come in Phase 2)."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QLabel, QMenu,
                               QMessageBox, QPushButton, QSizePolicy, QSplitter, QTabWidget, QTextBrowser,
                               QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from editai.core.paths import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS, PathValidationError, \
    validate_media_path
from editai.core.project import MediaItem, MediaStatus, Project
from editai.ui import theme
from editai.ui.context import AppContext
from editai.ui.pages.common import panel, placeholder_label
from editai.ui.workers import run_in_background
from editai.video.probe import MediaInfo, format_duration, probe

STATUS_LABEL = {MediaStatus.OK: "", MediaStatus.MISSING: "見つかりません",
                MediaStatus.CHANGED: "元ファイルが変更されています"}


def media_filter() -> str:
    v = " ".join(f"*{e}" for e in sorted(VIDEO_EXTENSIONS))
    a = " ".join(f"*{e}" for e in sorted(AUDIO_EXTENSIONS))
    return f"動画・音声 ({v} {a});;動画 ({v});;音声 ({a});;すべて (*)"


class EditorPage(QWidget):
    import_finished = Signal(int, int)   # (added, failed) - also used by tests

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
        self.media_tree.setColumnWidth(0, 150)
        self.media_tree.setColumnWidth(1, 44)
        self.media_tree.setColumnWidth(2, 80)
        left_tabs = QTabWidget()
        left_tabs.addTab(self.media_tree, "素材")
        left_tabs.addTab(placeholder_label("音源ライブラリ（Phase 8）"), "音源")
        left_tabs.addTab(placeholder_label("テンプレート（Phase 9）"), "テンプレート")
        left_tabs.setMinimumWidth(220)

        # center: preview
        self.preview = placeholder_label(
            "プレビュー\n\n動画の再生・再生位置移動は Phase 2 で実装予定です。\n"
            "左の「素材」に動画をドラッグ＆ドロップできます。")
        transport = QHBoxLayout()
        for text in ("⏮", "▶ 再生", "⏭"):
            b = QPushButton(text)
            b.setEnabled(False)
            b.setToolTip("Phase 2 で実装予定")
            transport.addWidget(b)
        transport.addStretch(1)
        self.time_label = QLabel("00:00.000 / 00:00.000")
        self.time_label.setObjectName("Dim")
        transport.addWidget(self.time_label)
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(panel(self.preview), 1)
        cl.addLayout(transport)

        # right: AI proposals / details
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        right_tabs = QTabWidget()
        right_tabs.addTab(self.details, "詳細")
        right_tabs.addTab(placeholder_label(
            "AI提案（Phase 4以降）\n\nAIの提案はここに表示され、\n採用・修正・却下を選べます。"), "AI提案")
        right_tabs.setMinimumWidth(240)

        # bottom: timeline
        self.timeline = placeholder_label(
            "タイムライン\n\nクリップ移動・分割・削除・トリミング・Undo/Redo は Phase 2 で実装予定です。")
        timeline_panel = panel(self.timeline)
        timeline_panel.setMinimumHeight(120)

        top = QSplitter(Qt.Orientation.Horizontal)
        top.addWidget(left_tabs)
        top.addWidget(center)
        top.addWidget(right_tabs)
        top.setStretchFactor(0, 0)
        top.setStretchFactor(1, 1)
        top.setStretchFactor(2, 0)
        top.setSizes([280, 800, 320])
        vsplit = QSplitter(Qt.Orientation.Vertical)
        vsplit.addWidget(top)
        vsplit.addWidget(timeline_panel)
        vsplit.setStretchFactor(0, 3)
        vsplit.setStretchFactor(1, 1)
        vsplit.setSizes([600, 220])
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(8, 8, 8, 8)
        bl.addWidget(vsplit)
        root.addWidget(body, 1)

        self.no_project = placeholder_label(
            "プロジェクトが開かれていません。\nホームまたはプロジェクト一覧から作成・選択してください。")
        root.addWidget(self.no_project, 1)
        self._body = body

        ctx.project_opened.connect(self._on_project_opened)
        ctx.project_closed.connect(self._on_project_closed)
        ctx.settings_changed.connect(lambda _s: self._show_details())
        self._on_project_closed()

    # ------------------------------------------------------------------ UI
    def _build_toolbar(self) -> QToolBar:
        tb = QToolBar()
        tb.setMovable(False)
        self.act_import = QAction("＋ 素材を追加", self)
        self.act_import.setShortcut(QKeySequence("Ctrl+I"))
        self.act_import.triggered.connect(self.choose_files)
        self.act_save = QAction("保存", self)
        self.act_save.setShortcut(QKeySequence.StandardKey.Save)
        self.act_save.triggered.connect(self._save)
        self.act_check = QAction("素材チェック", self)
        self.act_check.triggered.connect(lambda: self.check_media(always_report=True))
        self.act_undo = QAction("元に戻す", self)
        self.act_redo = QAction("やり直し", self)
        for a in (self.act_undo, self.act_redo):
            a.setEnabled(False)
            a.setToolTip("Phase 2 で実装予定")
        self.act_detail = QAction("詳細モード", self)
        self.act_detail.setCheckable(True)
        self.act_detail.setChecked(self.ctx.settings.detail_mode)
        self.act_detail.toggled.connect(self._toggle_detail)
        for a in (self.act_import, self.act_save, self.act_check):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.act_undo)
        tb.addAction(self.act_redo)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)
        self.project_label = QLabel("")
        self.project_label.setObjectName("Dim")
        tb.addWidget(self.project_label)
        tb.addSeparator()
        tb.addAction(self.act_detail)
        self._toolbar = tb
        return tb

    def _toggle_detail(self, on: bool) -> None:
        s = self.ctx.settings.model_copy(update={"detail_mode": on})
        self.ctx.update_settings(s)

    @property
    def project(self) -> Project | None:
        return self.ctx.project

    def _on_project_opened(self, project: Project) -> None:
        self._body.show()
        self.no_project.hide()
        for a in (self.act_import, self.act_save, self.act_check):
            a.setEnabled(True)
        self.project_label.setText(f"プロジェクト: {project.name}")
        self.refresh_media()
        self.check_media(always_report=False)

    def _on_project_closed(self) -> None:
        self._body.hide()
        self.no_project.show()
        for a in (self.act_import, self.act_save, self.act_check):
            a.setEnabled(False)
        self.project_label.setText("")
        self.media_tree.clear()
        self.details.clear()

    def _save(self) -> None:
        if self.project:
            self.ctx.autosave_now()
            self.ctx.message.emit("保存しました")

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
        if ans == QMessageBox.StandardButton.Yes:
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
                                 "素材を選択すると詳細が表示されます。</p>")
            return
        m = self.project.get_media(it.data(0, Qt.ItemDataRole.UserRole))
        if m is not None:
            self.details.setHtml(media_details_html(m, self.ctx.settings.detail_mode))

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
