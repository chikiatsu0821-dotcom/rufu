import subprocess

import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from editai.timeline.ops import EditError  # noqa: E402
from tests.conftest import needs_ffmpeg  # noqa: E402


@pytest.fixture
def talk_video(tmp_path):
    f = tmp_path / "talk.mp4"
    # speech-like noise 0-4 s, silence 4-12 s, speech 12-16 s, silence 16-22 s, speech 22-26 s
    vol = "if(lt(t,4)+between(t,12,16)+between(t,22,26),1,0.002)"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=160x90:rate=30:duration=26", "-f", "lavfi", "-i",
                    "anoisesrc=d=26:c=pink:r=48000:a=0.4:seed=5", "-af", f"volume='{vol}':eval=frame",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(f)], check=True)
    return f


@needs_ffmpeg
def test_analyze_propose_apply_remap(qtbot, isolated_home, talk_video):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("analysis")
    ed = w.editor
    with qtbot.waitSignal(ed.import_finished, timeout=20000):
        ed.import_paths([str(talk_video)])
    ed.media_tree.setCurrentItem(ed.media_tree.topLevelItem(0))
    ed.add_selected_to_timeline()
    with qtbot.waitSignal(ed.analysis_finished, timeout=60000):
        ed.analyze()
    cuts = [p for p in ctx.proposals if p.action.type == "cut_range"]
    assert len(cuts) == 2
    c1, c2 = sorted(cuts, key=lambda p: p.start)
    assert c1.start == pytest.approx(4.4, abs=0.15) and c1.end == pytest.approx(11.7, abs=0.15)
    assert c2.start == pytest.approx(16.4, abs=0.15)
    assert ctx.session.timeline.duration == pytest.approx(26, abs=0.1)   # nothing auto-deleted
    assert ed.timeline_view.canvas.markers
    assert "テンポ診断" in ed.tempo_view.toHtml()
    assert ctx.project.get_state("analysis")["silences"]

    ctx.apply_proposal_ids([c1.id])
    # the second candidate was re-mapped through the first cut and is still exact
    removed = 11.7 - 4.4
    assert c2.start == pytest.approx(16.4 - removed, abs=0.2)
    ctx.apply_proposal_ids([c2.id])
    assert ctx.session.timeline.duration == pytest.approx(26 - removed - (c2.end - c2.start), abs=0.05)

    # a manual edit makes remaining old proposals stale -> refused, never misapplied
    with qtbot.waitSignal(ed.analysis_finished, timeout=60000):
        ed.analyze()
    pending = [p for p in ctx.proposals if p.status == "pending"]
    ed.preview.seek(1.0)
    ed.split()
    if pending:
        with pytest.raises(EditError, match="もう一度分析"):
            ctx.apply_proposal_ids([pending[0].id])
    ctx.close_project()
