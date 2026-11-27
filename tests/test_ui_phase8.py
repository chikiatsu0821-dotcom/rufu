import subprocess

import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.effects.model import get_effects  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from tests.conftest import needs_ffmpeg  # noqa: E402


@pytest.fixture
def win(qtbot, isolated_home, media_copy):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("p8")
    with qtbot.waitSignal(w.editor.import_finished, timeout=20000):
        w.editor.import_paths([str(media_copy / "player_a.mp4")])
    w.editor.media_tree.setCurrentItem(w.editor.media_tree.topLevelItem(0))
    w.editor.add_selected_to_timeline()
    yield w
    if ctx.project:
        ctx.close_project()


@needs_ffmpeg
def test_effects_page_add_edit_undo_preview(win, qtbot):
    page = win.effects
    win.editor.preview.seek(0.5)
    page.type.setCurrentIndex(page.type.findData("zoom_in"))
    page.add_at_playhead()
    tl = win.ctx.session.timeline
    assert get_effects(tl)[0].type == "zoom_in" and get_effects(tl)[0].start == pytest.approx(0.5)
    page.table.selectRow(0)
    page.fields["zoom"].setValue(2.0)
    page.apply_params()
    assert get_effects(win.ctx.session.timeline)[0].zoom == 2.0
    with qtbot.waitSignal(page.preview_ready, timeout=60000):
        page.preview_range()
    win.editor.undo()
    win.editor.undo()
    assert get_effects(win.ctx.session.timeline) == []


@needs_ffmpeg
def test_sound_library_place(win, tmp_path):
    d = tmp_path / "se"
    d.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=880:d=0.5",
                    str(d / "びっくり.wav")], check=True)
    from editai.video.probe import probe
    win.ctx.library.add_folder(d, "se", probe_fn=probe)
    page = win.sounds
    page.refresh()
    assert page.table.rowCount() == 1
    page.table.selectRow(0)
    win.editor.preview.seek(1.0)
    page.place()
    tl = win.ctx.session.timeline
    se = [c for c in tl.clips if tl.track(c.track_id).name == "効果音"]
    assert se and se[0].start == pytest.approx(1.0)
    assert win.ctx.library.search()[0].use_count == 1
    assert "びっくり" in win.sound_names()


@needs_ffmpeg
def test_audio_check_runs(win, qtbot):
    with qtbot.waitSignal(win.editor.audio_checked, timeout=60000) as b:
        win.editor.audio_check()
    rep = b.args[0]
    assert isinstance(rep.issues, list)
