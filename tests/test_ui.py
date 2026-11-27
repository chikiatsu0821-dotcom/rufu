import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.core.project import LOCK_FILE  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import PAGES, MainWindow  # noqa: E402
from editai.ui.pages.editor import media_details_html  # noqa: E402
from tests.conftest import needs_ffmpeg  # noqa: E402


@pytest.fixture
def window(qtbot, isolated_home):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    yield w
    if ctx.project is not None:
        ctx.close_project()


def test_all_screens_present(window):
    assert window.nav.count() == len(PAGES) == 10
    assert window.stack.count() == 10
    for key, _ in PAGES:
        window.go_to(key)
        assert window.stack.currentWidget() is window.pages[key]


def test_fits_small_screen(window):
    window.resize(1366, 768)
    assert window.minimumWidth() <= 1366 and window.minimumHeight() <= 768


def test_editor_without_project(window):
    ed = window.editor
    assert not ed.act_import.isEnabled()
    ed.import_paths(["whatever.mp4"])  # no project -> no-op, no crash


def test_project_lifecycle_through_context(window, isolated_home):
    ctx = window.ctx
    p = ctx.new_project("テスト")
    assert window.editor.act_import.isEnabled()
    assert "テスト" in window.windowTitle()
    assert window.projects.table.rowCount() == 1
    root = p.root
    with_signal = []
    ctx.autosaved.connect(with_signal.append)
    ctx.autosave_now()
    assert with_signal and p.list_backups()
    ctx.close_project()
    assert not (root / LOCK_FILE).exists()
    assert not window.editor.act_import.isEnabled()
    ctx.open_project(root)
    assert ctx.project.name == "テスト"


def test_settings_page_updates_autosave(window):
    sp = window.settings_page
    sp.autosave.setValue(15)
    sp.backups.setValue(3)
    sp.save()
    assert window.ctx.autosave_timer.interval() == 15000
    assert window.ctx.store.load_settings().backups_keep == 3


def test_detail_mode_toggle_persists(window):
    window.editor.act_detail.setChecked(True)
    assert window.ctx.store.load_settings().detail_mode is True


@needs_ffmpeg
def test_import_media_in_background(window, qtbot, media_copy):
    window.ctx.new_project("import")
    ed = window.editor
    files = [str(media_copy / n) for n in ("player_a.mp4", "notes.txt", "broken.mp4", "tone.wav")]
    with qtbot.waitSignal(ed.import_finished, timeout=20000) as blocker:
        ed.import_paths(files)
    added, failed = blocker.args
    assert (added, failed) == (2, 2)
    assert ed.media_tree.topLevelItemCount() == 2
    # selection order is preserved even though probes run in parallel
    assert [ed.media_tree.topLevelItem(i).text(0) for i in range(2)] == ["player_a.mp4", "tone.wav"]
    first = ed.media_tree.topLevelItem(0)
    assert first.text(0) == "player_a.mp4" and first.text(3) == "3本"
    ed.media_tree.setCurrentItem(first)
    html = ed.details.toHtml()
    assert "320x180" in html and "Discord" in html

    # missing media is flagged after the file disappears
    (media_copy / "tone.wav").unlink()
    ed.check_media(always_report=False)
    names = [ed.media_tree.topLevelItem(i).text(0) for i in range(2)]
    assert names[1].startswith("⚠")


@needs_ffmpeg
def test_details_html_modes(tmp_path, media_dir):
    from editai.core.project import Project
    from editai.video.probe import probe
    p = Project.create(tmp_path, "d")
    m = p.add_media(probe(media_dir / "player_a.mp4"))
    simple, detail = media_details_html(m, False), media_details_html(m, True)
    assert "h264" not in simple and "h264" in detail
    assert "Phase 3" in simple  # multi-track role assignment is clearly marked as not yet done
    p.close()
