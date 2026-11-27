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


@needs_ffmpeg
def test_preview_plays_the_mix_with_solo_and_track_volume(editor, qtbot, monkeypatch):
    # D-022: the preview plays the mix of all audio tracks, rebuilt after edits;
    # S = solo (preview only), clicking the % sets the track volume (undoable).
    from editai.ui.pages import editor as editor_mod
    ed, ctx = editor, editor.ctx
    ed.mixer._timer.setInterval(10)
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    with qtbot.waitSignal(ed.mixer.ready, timeout=30000):
        ed.add_selected_to_timeline()
    qtbot.waitUntil(lambda: ed.preview.mix_active, timeout=5000)
    assert ed.preview.audio.isMuted()                    # clip's own sound is replaced by the mix
    assert "全トラックのミックス" in ed.mix_note.text()
    full = ed.preview.mix_path

    a2 = [t for t in ctx.session.timeline.tracks if t.kind == "audio"][1]
    with qtbot.waitSignal(ed.mixer.ready, timeout=30000):
        ed._on_track_toggle(a2.id, "solo")
    qtbot.waitUntil(lambda: ed.preview.mix_active and ed.preview.mix_path != full, timeout=5000)
    assert ed.timeline_view.canvas.solo_track_id == a2.id
    assert a2.name in ed.mix_note.text()
    assert not ctx.session.can_undo or ctx.session.undo_stack[-1].label != "solo"  # not an edit

    ed._on_track_toggle(a2.id, "solo")                  # back to the full mix: cached, instant
    assert ed.timeline_view.canvas.solo_track_id is None
    assert ed.preview.mix_path == full

    monkeypatch.setattr(editor_mod.QInputDialog, "getInt", lambda *a, **k: (150, True))
    ed._on_track_toggle(a2.id, "volume")
    assert ctx.session.timeline.track(a2.id).volume == pytest.approx(1.5)
    assert not ed.preview.mix_active                     # old mix no longer matches
    assert "準備中" in ed.mix_note.text()
    qtbot.waitUntil(lambda: ed.preview.mix_active, timeout=30000)
    ed.undo()
    assert ctx.session.timeline.track(a2.id).volume == pytest.approx(1.0)
    qtbot.waitUntil(lambda: ed.preview.mix_path == full, timeout=5000)   # cached again


@needs_ffmpeg
def test_zoom_fit_and_waveforms(editor, qtbot):
    ed, ctx = editor, editor.ctx
    ed.resize(1400, 900)
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    view, cv = ed.timeline_view, ed.timeline_view.canvas
    view.fit_all()
    from editai.ui.timeline_widget import HEADER_W
    assert cv.x_of(ctx.session.timeline.duration) <= view.viewport().width()   # all visible

    # zooming keeps the time under the mouse in place
    view.zoom_at(8.0, 400)
    t_under = cv.t_of(view.horizontalScrollBar().value() + 300)
    view.zoom_at(1.5, 300)
    assert cv.t_of(view.horizontalScrollBar().value() + 300) == pytest.approx(t_under, abs=0.05)
    # slider follows, and moving it zooms
    v = ed.zoom_slider.value()
    ed.zoom_slider.setValue(max(0, v - 300))
    assert cv.pps < 8.0 * 1.5 * (view.viewport().width() - HEADER_W) / 2
    # can zoom out much further than before (whole multi-hour videos)
    cv.set_zoom(0.0001)
    assert cv.pps == pytest.approx(0.01)

    # waveforms are loaded in the background for every audio clip and drawn
    streams = {(c.media_id, c.audio_stream) for c in ctx.session.timeline.clips if c.audio_stream is not None}
    for key in streams:
        ed.waveforms.get(*key)
    qtbot.waitUntil(lambda: all(ed.waveforms.get(*k) is not None for k in streams), timeout=20000)
    assert list((ctx.project.root / "cache" / "waveforms").glob("*.npy"))
    view.fit_all()
    cv.repaint()                                       # drawing with peaks must not fail


@needs_ffmpeg
def test_mouse_wheel_scrolls_and_ctrl_wheel_zooms(editor, qtbot):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    ed = editor
    ed.window().resize(1000, 700)
    ed.window().show()
    ed.window().go_to("editor")
    qtbot.waitExposed(ed.window())
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    view, cv = ed.timeline_view, ed.timeline_view.canvas
    cv.set_zoom(600)
    qtbot.waitUntil(lambda: view.horizontalScrollBar().maximum() > 300)
    vp = view.viewport()

    def wheel(dy, mods):
        pos = QPointF(300, 40)
        ev = QWheelEvent(pos, QPointF(vp.mapToGlobal(QPoint(300, 40))), QPoint(), QPoint(0, dy),
                         Qt.MouseButton.NoButton, mods, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(vp, ev)

    sb = view.horizontalScrollBar()
    sb.setValue(200)
    wheel(-120, Qt.KeyboardModifier.NoModifier)      # wheel down -> later in time
    assert sb.value() > 200
    pps = cv.pps
    wheel(120, Qt.KeyboardModifier.ControlModifier)  # Ctrl + wheel up -> zoom in
    assert cv.pps == pytest.approx(pps * 1.25)
    wheel(-120, Qt.KeyboardModifier.ControlModifier)
    assert cv.pps == pytest.approx(pps)
