import hashlib
import os
import sqlite3

import pytest

from editai.core.project import (LOCK_FILE, MediaStatus, Project, ProjectError,
                                 delete_project_folder, restore_backup)
from editai.video.probe import probe
from tests.conftest import needs_ffmpeg


def test_create_and_reopen(tmp_path):
    p = Project.create(tmp_path, "マイクラ実況 第1回")
    root = p.root
    assert p.name == "マイクラ実況 第1回" and len(p.project_id) == 8
    assert (root / LOCK_FILE).exists() and (root / "backups").is_dir()
    p.set_state("ui", {"zoom": 2})
    assert p.dirty
    p.close()
    assert not (root / LOCK_FILE).exists()
    p2 = Project.open(root)
    assert not p2.crashed_last_time
    assert p2.get_state("ui") == {"zoom": 2}
    p2.close()


def test_create_rejects_blank_name(tmp_path):
    with pytest.raises(ProjectError):
        Project.create(tmp_path, "  ")


def test_crash_detection(tmp_path):
    p = Project.create(tmp_path, "crash")
    root = p.root
    p.conn.close()  # simulate a crash: lock file left behind
    p2 = Project.open(root)
    assert p2.crashed_last_time
    p2.close()


def test_open_non_project(tmp_path):
    with pytest.raises(ProjectError):
        Project.open(tmp_path)


def test_newer_schema_refused(tmp_path):
    p = Project.create(tmp_path, "x")
    p.conn.execute("PRAGMA user_version = 999")
    p.conn.commit()
    p.close()
    with pytest.raises(RuntimeError, match="新しいバージョン"):
        Project.open(p.root)


def test_set_state_rejects_unserialisable(tmp_path):
    p = Project.create(tmp_path, "x")
    with pytest.raises(TypeError):
        p.set_state("bad", object())
    p.close()


@needs_ffmpeg
def test_media_import_is_reference_only(tmp_path, media_copy):
    src = media_copy / "player_a.mp4"
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    mtime = src.stat().st_mtime_ns
    p = Project.create(tmp_path / "projects", "multi")
    item = p.add_media(probe(src))
    assert item.kind == "video" and item.info.audio_track_count == 3
    assert item.status == MediaStatus.OK
    # duplicate import returns the same entry
    assert p.add_media(probe(src)).id == item.id
    assert len(p.list_media()) == 1
    p.remove_media_reference(item.id)
    assert p.list_media() == []
    p.close()
    assert src.exists()
    assert hashlib.sha256(src.read_bytes()).hexdigest() == digest
    assert src.stat().st_mtime_ns == mtime


@needs_ffmpeg
def test_missing_and_changed_media_detection(tmp_path, media_copy):
    p = Project.create(tmp_path / "projects", "check")
    a = p.add_media(probe(media_copy / "player_a.mp4"))
    w = p.add_media(probe(media_copy / "tone.wav"))
    moved = media_copy / "moved" / "player_a.mp4"
    moved.parent.mkdir()
    (media_copy / "player_a.mp4").rename(moved)
    st = (media_copy / "tone.wav").stat()
    os.utime(media_copy / "tone.wav", ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    result = p.check_media()
    assert [i.id for i in result[MediaStatus.MISSING]] == [a.id]
    assert [i.id for i in result[MediaStatus.CHANGED]] == [w.id]
    relinked = p.relink_media(a.id, probe(moved))
    assert relinked.status == MediaStatus.OK and relinked.path == moved.resolve()
    p.close()


def test_autosave_backup_rotation_and_restore(tmp_path):
    p = Project.create(tmp_path, "bk")
    assert p.autosave(keep=3) is not None      # first snapshot
    assert p.autosave(keep=3) is None          # nothing changed -> no new snapshot
    for i in range(5):
        p.set_state("n", i)
        assert p.autosave(keep=3) is not None
    backups = p.list_backups()
    assert len(backups) == 3
    oldest_kept = backups[-1]
    p.set_state("n", 100)
    p.close()

    snap = sqlite3.connect(oldest_kept)
    assert snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    snap.close()

    restore_backup(p.root, oldest_kept)
    p2 = Project.open(p.root)
    assert p2.get_state("n") == 2
    p2.close()
    assert list(p.root.glob("project.before-restore-*.sqlite"))


def test_restore_rejects_foreign_backup(tmp_path):
    p = Project.create(tmp_path, "a")
    p.close()
    foreign = tmp_path / "other.sqlite"
    foreign.write_bytes(b"")
    with pytest.raises(ProjectError):
        restore_backup(p.root, foreign)


def test_delete_project_folder_safety(tmp_path):
    p = Project.create(tmp_path, "del")
    p.close()
    (p.root / "my_precious.mp4").write_bytes(b"x")
    with pytest.raises(ProjectError, match="想定外"):
        delete_project_folder(p.root)
    assert p.root.exists()
    (p.root / "my_precious.mp4").unlink()
    delete_project_folder(p.root)
    assert not p.root.exists()
    with pytest.raises(ProjectError):
        delete_project_folder(tmp_path)
