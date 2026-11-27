import subprocess

import pytest

pytest.importorskip("PySide6")

from editai.core.config import AppStore  # noqa: E402
from editai.multicam import ops as mops  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from tests.conftest import HAS_FFMPEG, needs_ffmpeg  # noqa: E402


@pytest.fixture(scope="module")
def two_players(tmp_path_factory):
    if not HAS_FFMPEG:
        pytest.skip("FFmpeg not installed")
    d = tmp_path_factory.mktemp("players")
    common = d / "common.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anoisesrc=d=40:c=pink:r=48000:a=0.3:seed=3", "-af",
                    "volume='if(lt(mod(t,1.7),0.9),1,0.05)':eval=frame", str(common)], check=True)
    out = []
    for name, start, title, seed in (("Aさん", 0.0, "Mic", 9), ("Bさん", 2.5, "Discord", 21)):
        f = d / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=30:duration=30", "-ss", str(start), "-i", str(common),
                        "-f", "lavfi", "-i", f"anoisesrc=d=30:r=48000:a=0.05:seed={seed}",
                        "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-pix_fmt",
                        "yuv420p", "-c:a", "aac", "-t", "30",
                        "-metadata:s:a:0", f"handler_name={title}",
                        "-metadata:s:a:1", "handler_name=Game", str(f)], check=True)
        out.append(f)
    return out


@needs_ffmpeg
def test_multiview_flow(qtbot, isolated_home, two_players):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("4人実況")
    with qtbot.waitSignal(w.editor.import_finished, timeout=20000):
        w.editor.import_paths([str(p) for p in two_players])
    page = w.multiview
    page.add_members([m.id for m in ctx.project.list_media()])
    mv = mops.get_mv(ctx.session.timeline)
    assert [m.name for m in mv.members] == ["Aさん", "Bさん"]
    a, b = mv.members
    assert a.tracks[0].role == "mic" and a.tracks[0].confirmed           # from track title
    assert b.tracks[0].role == "discord" and b.tracks[1].role == "game"
    assert mv.reference_id == a.id

    with qtbot.waitSignal(page.sync_finished, timeout=60000):
        page.auto_sync()
    mv = mops.get_mv(ctx.session.timeline)
    b = mv.member(b.id)
    assert b.offset == pytest.approx(2.5, abs=0.02)   # B started recording 2.5 s after A
    assert b.sync_confidence > 0.6 and not b.sync_confirmed

    page.members.selectRow(1)
    page.confirm_sync()
    assert mops.get_mv(ctx.session.timeline).member(b.id).sync_confirmed

    durations = {m.id: m.duration for m in ctx.project.list_media()}
    assert page.do_build(durations)
    tl = ctx.session.timeline
    assert tl.tracks[0].name == "メイン映像" and len(tl.tracks_of("audio")) == 4
    mv = mops.get_mv(tl)
    assert min(m.offset for m in mv.members) == 0      # normalized
    page.seek(10.0)
    page.switch_to(b.id)
    assert mops.angle_at(ctx.session.timeline, 12.0) == b.id
    w.editor.undo()
    assert mops.angle_at(ctx.session.timeline, 12.0) == a.id
    assert page.strip.switches
    page.play()
    qtbot.wait(200)
    page.pause()
    ctx.close_project()
