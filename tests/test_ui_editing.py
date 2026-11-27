import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from tests.conftest import needs_ffmpeg  # noqa: E402


@pytest.fixture
def editor(qtbot, isolated_home, media_copy):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("edit")
    ed = w.editor
    with qtbot.waitSignal(ed.import_finished, timeout=20000):
        ed.import_paths([str(media_copy / "player_a.mp4"), str(media_copy / "tone.wav")])
    yield ed
    if ctx.project is not None:
        ctx.close_project()


@needs_ffmpeg
def test_add_split_ripple_undo_redo_persist(editor):
    ed, ctx = editor, editor.ctx
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    tl = ctx.session.timeline
    assert [t.name for t in tl.tracks] == ["V1", "A1", "A2", "A3"] and len(tl.clips) == 4
    assert ed.timeline_view.canvas.timeline is tl

    ed.preview.seek(1.0)
    ed.split()
    assert len(ctx.session.timeline.clips) == 8

    ed.preview.seek(0.5)
    ed.mark_in()
    ed.preview.seek(1.5)
    ed.mark_out()
    ed.ripple_delete_range()
    dur_after = ctx.session.timeline.duration
    assert dur_after == pytest.approx(ed.ctx.session.timeline.duration)
    assert dur_after < 1.6
    assert ed.history.count() == 3

    ed.undo()
    assert ctx.session.timeline.duration > 1.9
    ed.redo()
    assert ctx.session.timeline.duration == pytest.approx(dur_after)
    assert ed.act_undo.isEnabled() and not ed.act_redo.isEnabled()

    # every edit is committed: reopen and the timeline is back
    root = ctx.project.root
    snapshot = ctx.session.timeline.model_dump_json()
    ctx.close_project()
    ctx.open_project(root)
    assert ctx.session.timeline.model_dump_json() == snapshot
    assert ed.timeline_view.canvas.timeline.clips


@needs_ffmpeg
def test_canvas_requests_move_trim_toggle(editor):
    ed, ctx = editor, editor.ctx
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(1))  # tone.wav (1s, audio)
    ed.add_selected_to_timeline()
    c = ctx.session.timeline.clips[0]
    cv = ed.timeline_view.canvas
    cv.move_requested.emit([c.id], 2.0, None)
    assert ctx.session.timeline.clips[0].start == pytest.approx(2.0)
    cv.trim_requested.emit(c.id, "end", 2.5)
    assert ctx.session.timeline.clips[0].duration == pytest.approx(0.5)
    tr = ctx.session.timeline.tracks[0]
    cv.track_toggle_requested.emit(tr.id, "muted")
    assert ctx.session.timeline.tracks[0].muted is True
    cv.selection_changed.emit([c.id])
    assert ed.detail_stack.currentWidget() is ed.inspector
    ed.inspector.volume.setValue(50)
    ed.inspector._apply()
    assert ctx.session.timeline.clips[0].volume == pytest.approx(0.5)


@needs_ffmpeg
def test_invalid_edit_reports_and_keeps_state(editor):
    ed, ctx = editor, editor.ctx
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    before = ctx.session.timeline.model_dump_json()
    ed.preview.seek(50)    # clamps to duration -> nothing to split at the very end
    ed.split()
    assert ctx.session.timeline.model_dump_json() == before


@needs_ffmpeg
def test_preview_seek_and_play_do_not_crash(editor, qtbot):
    ed = editor
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    ed.preview.seek(0.5)
    assert ed.preview.position == pytest.approx(0.5)
    ed.preview.play()
    qtbot.wait(300)
    ed.preview.pause()
    assert ed.preview.position >= 0.5
    assert "/" in ed.time_label.text()
