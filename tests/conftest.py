import os
import threading
from http.server import HTTPServer
import shutil
import subprocess

import pytest

from tests.fakes import DEFAULT_REPLY, FakeOllama

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "editai_home"
    monkeypatch.setenv("EDITAI_HOME", str(home))
    return home


@pytest.fixture(autouse=True)
def ui_messages(monkeypatch):
    """Never let a modal QMessageBox block a test.

    Under the offscreen platform nobody can close a modal box, so a failure that shows one
    (e.g. a preview error) would hang the whole run instead of failing. Messages are
    recorded here (and printed, so they show up in the failure report). Tests that need a
    specific answer still monkeypatch QMessageBox themselves.
    """
    shown: list[tuple[str, str, str]] = []
    try:
        from PySide6.QtWidgets import QMessageBox
    except ImportError:
        yield shown
        return

    def record(kind):
        def _show(_parent, title, text, *a, **k):
            shown.append((kind, str(title), str(text)))
            print(f"[QMessageBox.{kind}] {title}: {text}")
            return QMessageBox.StandardButton.Ok
        return _show

    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(QMessageBox, kind, record(kind))
    yield shown


def _ffmpeg(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory):
    """Small synthetic media files generated once per test session."""
    if not HAS_FFMPEG:
        pytest.skip("FFmpeg not installed")
    d = tmp_path_factory.mktemp("media")
    # 1 video + 3 audio tracks (mic / discord / game), like a multi-track OBS recording
    _ffmpeg([
        "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000",
        "-f", "lavfi", "-i", "sine=frequency=660:duration=2:sample_rate=48000",
        "-f", "lavfi", "-i", "anoisesrc=duration=2:sample_rate=44100:amplitude=0.1",
        "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
        "-metadata:s:a:0", "handler_name=Mic", "-metadata:s:a:1", "handler_name=Discord",
        "-metadata:s:a:2", "handler_name=Game",
        str(d / "player_a.mp4"),
    ])
    _ffmpeg(["-f", "lavfi", "-i", "testsrc=size=160x120:rate=25:duration=1",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(d / "video_only.mkv")])
    _ffmpeg(["-f", "lavfi", "-i", "sine=frequency=300:duration=1:sample_rate=44100",
             "-ac", "1", str(d / "tone.wav")])
    (d / "notes.txt").write_text("not media")
    (d / "broken.mp4").write_bytes(b"\x00not a real video" * 10)
    return d


@pytest.fixture
def media_copy(media_dir, tmp_path):
    """Per-test copies so tests may rename/delete them."""
    dst = tmp_path / "src_media"
    shutil.copytree(media_dir, dst)
    return dst


@pytest.fixture
def fake_ollama():
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    FakeOllama.seen = []
    FakeOllama.reply = dict(DEFAULT_REPLY)
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


