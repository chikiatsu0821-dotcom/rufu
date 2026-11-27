import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.subtitles import ops as sops  # noqa: E402
from editai.subtitles.model import Cue, get_subs  # noqa: E402
from editai.templates import apply as tapply  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from tests.conftest import needs_ffmpeg  # noqa: E402


@needs_ffmpeg
def test_templates_and_quality_ui(qtbot, isolated_home, media_copy, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("p9")
    with qtbot.waitSignal(w.editor.import_finished, timeout=20000):
        w.editor.import_paths([str(media_copy / "player_a.mp4")])
    w.editor.media_tree.setCurrentItem(w.editor.media_tree.topLevelItem(0))
    w.editor.add_selected_to_timeline()
    page = w.templates
    page.tier.setCurrentIndex(page.tier.findData("style"))
    row = next(r for r in range(page.table.rowCount()) if page.table.item(r, 1).text() == "エンタメ実況")
    page.table.selectRow(row)
    assert "keep_before" in page.editor.toPlainText()
    page.apply()
    assert tapply.current_style(ctx.session.timeline).effect_set == "大きなリアクション"
    assert get_subs(ctx.session.timeline).default_style.font_size == 64

    ctx.edit("字幕", sops.set_cues, [Cue(start=0.2, end=0.4, text="とても長い字幕の文章です、読めません")])
    with qtbot.waitSignal(w.editor.quality.checked, timeout=60000) as b:
        w.editor.quality.run()
    rep = b.args[0]
    short = next(i for i in rep.issues if "表示時間" in i.message)
    qp = w.editor.quality
    qp.tree.setCurrentItem(qp.tree.topLevelItem(rep.issues.index(short)))
    qp.fix_selected()
    assert get_subs(ctx.session.timeline).cues[0].duration > 0.2
    ctx.close_project()
