"""CapCut hand-off export dialog and read-only project inspection."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton)

from editai.capcut.export import ExportOptions, export_package
from editai.capcut.project_reader import CapCutReadError, read_project
from editai.multicam import ops as mops
from editai.render.ffmpeg_render import RenderSettings


def open_folder(path: Path) -> None:
    """Show a folder in the file manager (no other GUI automation is performed)."""
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - user-requested, local folder only
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class CapCutExportDialog(QDialog):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("CapCut用に書き出し")
        form = QFormLayout(self)
        form.addRow(QLabel("CapCut で続きを編集するためのファイル一式を、新しいフォルダに作ります。\n"
                           "元の素材や CapCut のプロジェクトは変更しません。"))
        self.video = QCheckBox("編集済みの動画（音声ミックス込み）")
        self.video.setChecked(True)
        self.noaudio = QCheckBox("音声なしの動画（音声を個別に調整する場合）")
        self.noaudio.setChecked(True)
        self.stems = QCheckBox("音声を個別のファイルで（タイミングをそろえたWAV）")
        self.stems.setChecked(True)
        self.stem_mode = QComboBox()
        self.stem_mode.addItem("種類ごと（声・ゲーム音・BGM・効果音）", "role")
        self.stem_mode.addItem("トラックごと（全トラック）", "track")
        self.subs = QCheckBox("字幕（SRT）")
        self.subs.setChecked(True)
        self.burn = QCheckBox("字幕を映像に焼き込む（CapCutで字幕を編集するならオフ）")
        self.markers = QCheckBox("編集点・視点切り替えの一覧（CSV）")
        self.markers.setChecked(True)
        for w in (self.video, self.noaudio, self.stems):
            form.addRow(w)
        form.addRow("音声の分け方", self.stem_mode)
        for w in (self.subs, self.burn, self.markers):
            form.addRow(w)
        row = QHBoxLayout()
        default = ctx.project.root / "exports" / "capcut"
        n = 1
        while (default.parent / f"capcut_{n:02d}").exists():
            n += 1
        self.folder = QLineEdit(str(default.parent / f"capcut_{n:02d}"))
        b = QPushButton("参照…")
        b.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(b)
        form.addRow("書き出し先（新しいフォルダ）", row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "書き出し先の親フォルダ")
        if d:
            self.folder.setText(str(Path(d) / "capcut_export"))

    def options(self, settings: RenderSettings) -> ExportOptions:
        return ExportOptions(video=self.video.isChecked(), video_without_audio=self.noaudio.isChecked(),
                             stems=self.stems.isChecked(), stem_mode=self.stem_mode.currentData(),
                             subtitles=self.subs.isChecked(), burn_subtitles=self.burn.isChecked(),
                             markers=self.markers.isChecked(), settings=settings)


def run_capcut_export(parent, ctx, settings: RenderSettings, paths: dict, on_done=None) -> None:
    from editai.ui.workers import run_with_progress

    dlg = CapCutExportDialog(ctx, parent)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    out = Path(dlg.folder.text().strip())
    opts = dlg.options(settings)
    tl = ctx.session.timeline.model_copy(deep=True)
    names = {m.id: m.name for m in mops.get_mv(tl).members}
    used = {c.media_id for c in tl.clips}
    paths = {k: v for k, v in paths.items() if k in used}
    lib_ids = [s.id for s in ctx.library.search() if any(str(s.path.resolve()) == str(Path(p).resolve())
                                                       for p in paths.values())]
    lic = ctx.library.license_issues(lib_ids)

    def done(files):
        msg = f"{len(files)} 個のファイルを書き出しました:\n{out}"
        if lic:
            msg += "\n\n音源の利用条件:\n" + "\n".join(f"・{i}" for i in lic)
        ans = QMessageBox.question(parent, "CapCut用に書き出し", msg + "\n\nフォルダを開きますか？")
        if ans == QMessageBox.StandardButton.Yes:
            open_folder(out)
        if on_done:
            on_done(files)

    run_with_progress(parent, "CapCut用に書き出し中…", export_package, tl, paths, out, opts,
                      ctx.settings.ffmpeg_path or None, names=names, on_done=done,
                      on_error=lambda m: QMessageBox.warning(parent, "書き出しに失敗", m))


def inspect_capcut_project(parent) -> None:
    d = QFileDialog.getExistingDirectory(parent, "CapCut のプロジェクトフォルダを選択（読み取りのみ）")
    if not d:
        return
    try:
        p = read_project(Path(d))
    except (CapCutReadError, OSError) as exc:
        QMessageBox.warning(parent, "CapCut プロジェクト", str(exc))
        return
    QMessageBox.information(parent, "CapCut プロジェクト（読み取りのみ）", p.summary())
