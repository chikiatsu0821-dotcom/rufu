"""Project management (non-destructive).

Layout of a project folder::

    <projects_dir>/<name>-<id>/
        project.sqlite      # all edit data (media references, state, ...)
        backups/            # rotating snapshots made by autosave
        cache/              # regenerable data (thumbnails, waveforms, ...) - later phases
        .lock               # present while open; left behind after a crash

Source media files are only *referenced* by absolute path. They are never
opened for writing, moved, or deleted by this module.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from editai import __version__
from editai.core.paths import safe_folder_name
from editai.database import project_db
from editai.video.probe import MediaInfo

PROJECT_DB = "project.sqlite"
LOCK_FILE = ".lock"


class ProjectError(RuntimeError):
    pass


class MediaStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"     # file not found at recorded path
    CHANGED = "changed"     # size or modification time differs from import


@dataclass
class MediaItem:
    id: int
    path: Path
    file_name: str
    kind: str
    size_bytes: int
    mtime_ns: int
    duration: float | None
    info: MediaInfo
    label: str
    added_at: str
    status: MediaStatus = MediaStatus.OK


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def is_project_dir(path: Path) -> bool:
    return (Path(path) / PROJECT_DB).is_file()


class Project:
    def __init__(self, root: Path, conn: sqlite3.Connection, crashed_last_time: bool):
        self.root = root
        self.conn = conn
        self.crashed_last_time = crashed_last_time
        self._state: dict[str, Any] = {
            r["key"]: json.loads(r["value_json"])
            for r in conn.execute("SELECT key, value_json FROM project_state")
        }
        self._dirty_keys: set[str] = set()
        self.last_saved_at: str | None = None
        self._last_backup_change_count = -1  # force a first snapshot

    # --- lifecycle ------------------------------------------------------
    @classmethod
    def create(cls, projects_dir: Path, name: str) -> "Project":
        name = name.strip()
        if not name:
            raise ProjectError("プロジェクト名を入力してください。")
        pid = uuid.uuid4().hex[:8]
        root = Path(projects_dir) / f"{safe_folder_name(name)}-{pid}"
        root.mkdir(parents=True, exist_ok=False)
        (root / "backups").mkdir()
        (root / "cache").mkdir()
        conn = project_db.connect(root / PROJECT_DB)
        project_db.migrate(conn)
        with conn:
            for k, v in {"id": pid, "name": name, "created_at": _now(),
                         "app_version": __version__}.items():
                conn.execute("INSERT INTO meta(key, value) VALUES(?, ?)", (k, v))
        (root / LOCK_FILE).write_text(str(os.getpid()))
        return cls(root, conn, crashed_last_time=False)

    @classmethod
    def open(cls, root: Path) -> "Project":
        root = Path(root)
        if not is_project_dir(root):
            raise ProjectError(f"Edit AI のプロジェクトフォルダではありません: {root}")
        lock = root / LOCK_FILE
        crashed = lock.exists()
        conn = project_db.connect(root / PROJECT_DB)
        if not project_db.integrity_ok(conn):
            conn.close()
            raise ProjectError("プロジェクトデータが破損しています。バックアップから復元してください。")
        project_db.migrate(conn)
        lock.write_text(str(os.getpid()))
        return cls(root, conn, crashed_last_time=crashed)

    def close(self) -> None:
        self.save()
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.DatabaseError:
            pass
        self.conn.close()
        (self.root / LOCK_FILE).unlink(missing_ok=True)

    # --- meta -----------------------------------------------------------
    def _meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    @property
    def name(self) -> str:
        return self._meta("name") or self.root.name

    @property
    def project_id(self) -> str:
        return self._meta("id") or ""

    def rename(self, new_name: str) -> None:
        new_name = new_name.strip()
        if not new_name:
            raise ProjectError("プロジェクト名を入力してください。")
        with self.conn:
            self.conn.execute("UPDATE meta SET value = ? WHERE key = 'name'", (new_name,))

    # --- media (references only) ---------------------------------------
    def add_media(self, info: MediaInfo, label: str = "") -> MediaItem:
        path = Path(info.path)
        existing = self.find_media_by_path(path)
        if existing is not None:
            return existing
        st = path.stat()
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO media(path, file_name, kind, size_bytes, mtime_ns, duration, "
                "info_json, label, added_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(path), path.name, info.kind, st.st_size, st.st_mtime_ns, info.duration,
                 info.model_dump_json(), label, _now()),
            )
        item = self.get_media(cur.lastrowid)
        assert item is not None
        return item

    def _row_to_item(self, r: sqlite3.Row) -> MediaItem:
        item = MediaItem(
            id=r["id"], path=Path(r["path"]), file_name=r["file_name"], kind=r["kind"],
            size_bytes=r["size_bytes"], mtime_ns=r["mtime_ns"], duration=r["duration"],
            info=MediaInfo.model_validate_json(r["info_json"]), label=r["label"],
            added_at=r["added_at"],
        )
        item.status = self.media_status(item)
        return item

    def get_media(self, media_id: int) -> MediaItem | None:
        r = self.conn.execute("SELECT * FROM media WHERE id = ?", (media_id,)).fetchone()
        return self._row_to_item(r) if r else None

    def find_media_by_path(self, path: Path) -> MediaItem | None:
        r = self.conn.execute("SELECT * FROM media WHERE path = ?", (str(path),)).fetchone()
        return self._row_to_item(r) if r else None

    def list_media(self) -> list[MediaItem]:
        rows = self.conn.execute("SELECT * FROM media ORDER BY id").fetchall()
        return [self._row_to_item(r) for r in rows]

    def remove_media_reference(self, media_id: int) -> None:
        """Remove the media from the project. The source file itself is untouched."""
        with self.conn:
            self.conn.execute("DELETE FROM media WHERE id = ?", (media_id,))

    def relink_media(self, media_id: int, new_info: MediaInfo) -> MediaItem:
        """Point a missing media entry at a new location (after the user picks it)."""
        new_path = Path(new_info.path)
        st = new_path.stat()
        with self.conn:
            self.conn.execute(
                "UPDATE media SET path=?, file_name=?, kind=?, size_bytes=?, mtime_ns=?, "
                "duration=?, info_json=? WHERE id=?",
                (str(new_path), new_path.name, new_info.kind, st.st_size, st.st_mtime_ns,
                 new_info.duration, new_info.model_dump_json(), media_id),
            )
        item = self.get_media(media_id)
        assert item is not None
        return item

    @staticmethod
    def media_status(item: MediaItem) -> MediaStatus:
        try:
            st = item.path.stat()
        except OSError:
            return MediaStatus.MISSING
        if st.st_size != item.size_bytes or st.st_mtime_ns != item.mtime_ns:
            return MediaStatus.CHANGED
        return MediaStatus.OK

    def check_media(self) -> dict[MediaStatus, list[MediaItem]]:
        result: dict[MediaStatus, list[MediaItem]] = {s: [] for s in MediaStatus}
        for item in self.list_media():
            result[item.status].append(item)
        return result

    # --- generic state (buffered, flushed by save/autosave) -------------
    def get_state(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def set_state(self, key: str, value: Any) -> None:
        json.dumps(value)  # validate serialisable now, not at save time
        self._state[key] = value
        self._dirty_keys.add(key)

    @property
    def dirty(self) -> bool:
        return bool(self._dirty_keys)

    def save(self) -> None:
        if self._dirty_keys:
            now = _now()
            with self.conn:
                for k in self._dirty_keys:
                    self.conn.execute(
                        "INSERT INTO project_state(key, value_json, updated_at) VALUES(?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
                        "updated_at=excluded.updated_at",
                        (k, json.dumps(self._state[k], ensure_ascii=False), now),
                    )
            self._dirty_keys.clear()
        self.last_saved_at = _now()

    # --- backups ----------------------------------------------------------
    @property
    def backups_dir(self) -> Path:
        d = self.root / "backups"
        d.mkdir(exist_ok=True)
        return d

    def backup(self, keep: int = 10) -> Path:
        """Consistent snapshot using SQLite's online backup API, then rotate."""
        self.save()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = self.backups_dir / f"project-{stamp}.sqlite"
        target = sqlite3.connect(dest)
        try:
            self.conn.backup(target)
        finally:
            target.close()
        for old in self.list_backups()[keep:]:
            old.unlink(missing_ok=True)
        return dest

    def list_backups(self) -> list[Path]:
        return sorted(self.backups_dir.glob("project-*.sqlite"), reverse=True)

    def autosave(self, keep: int = 10) -> Path | None:
        """Flush state and take a snapshot only when something changed since last backup."""
        changed = self.dirty or self._data_changed_since_backup()
        self.save()
        if changed:
            path = self.backup(keep)
            self._last_backup_change_count = self.conn.total_changes
            return path
        return None

    def _data_changed_since_backup(self) -> bool:
        return self.conn.total_changes != self._last_backup_change_count


def restore_backup(root: Path, backup: Path) -> None:
    """Replace project.sqlite with a backup. The current DB is kept as *.before-restore."""
    root = Path(root)
    if backup.parent.resolve() != (root / "backups").resolve():
        raise ProjectError("このプロジェクトのバックアップではありません。")
    db = root / PROJECT_DB
    if db.exists():
        shutil.copy2(db, root / f"project.before-restore-{datetime.now():%Y%m%d-%H%M%S}.sqlite")
    for suffix in ("-wal", "-shm"):
        (root / f"{PROJECT_DB}{suffix}").unlink(missing_ok=True)
    shutil.copy2(backup, db)


def delete_project_folder(root: Path) -> None:
    """Delete a project folder (edit data only). Caller MUST confirm with the user first.

    Only folders that look like an Edit AI project are removed; referenced
    source media live elsewhere and are never touched.
    """
    root = Path(root).resolve()
    if not is_project_dir(root):
        raise ProjectError("Edit AI のプロジェクトフォルダではないため削除しません。")
    allowed = {PROJECT_DB, f"{PROJECT_DB}-wal", f"{PROJECT_DB}-shm", LOCK_FILE, "backups", "cache"}
    unexpected = [p.name for p in root.iterdir()
                  if p.name not in allowed and not p.name.startswith("project.before-restore-")]
    if unexpected:
        raise ProjectError(
            "プロジェクトフォルダに想定外のファイルがあるため、安全のため削除を中止しました: "
            + ", ".join(unexpected[:5])
        )
    shutil.rmtree(root)
