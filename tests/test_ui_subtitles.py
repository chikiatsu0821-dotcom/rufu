import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.subtitles import ops as sops  # noqa: E402
from editai.subtitles.model import Cue, get_subs  # noqa: E402
from editai.timeline import ops  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from editai.ui.pages.subtitles import parse_time  # noqa: E402


@pytest.fixture
def win(qtbot, isolated_home):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("sub")
    ctx.edit("追加", ops.add_media, 1, "video", 30.0, 1)
    ctx.edit("字幕", sops.set_cues, [Cue(start=1, end=3, text="こんにちは", speaker="A"),
                                    Cue(start=5, end=5.4, text="短い", speaker="B")])
    yield w
    if ctx.project:
        ctx.close_project()


def test_parse_time():
    assert parse_time("01:02.5") == pytest.approx(62.5)
    assert parse_time("1:00:00") == 3600
    assert parse_time("12.25") == 12.25
    with pytest.raises(ValueError):
        parse_time("abc")


def test_table_edit_and_style(win):
    page = win.subtitles
    assert page.table.rowCount() == 2
    assert page.table.item(1, 2).toolTip()             # short cue warning
    page.table.item(0, 4).setText("こんばんは")
    assert get_subs(win.ctx.session.timeline).cues[0].text == "こんばんは"
    page.table.item(0, 0).setText("00:00.500")
    assert get_subs(win.ctx.session.timeline).cues[0].start == 0.5
    page.style_target.setCurrentIndex(page.style_target.findText("B"))
    page.size.setValue(72)
    page.apply_style()
    assert get_subs(win.ctx.session.timeline).speaker_styles["B"].font_size == 72
    win.editor.undo()
    assert "B" not in get_subs(win.ctx.session.timeline).speaker_styles


def test_caption_shown_in_editor(win):
    win.editor.preview.seek(2.0)
    assert win.editor.caption.text() == "A: こんにちは"
    win.editor.preview.seek(4.0)
    assert win.editor.caption.text() == ""


def test_srt_export_roundtrip(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    out = tmp_path / "o.srt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    win.subtitles.export_srt()
    assert "こんにちは" in out.read_text(encoding="utf-8-sig")
