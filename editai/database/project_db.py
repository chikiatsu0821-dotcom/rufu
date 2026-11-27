"""Per-project SQLite schema and migrations."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

_MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL UNIQUE,      -- absolute path to the read-only source
        file_name TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('video', 'audio')),
        size_bytes INTEGER NOT NULL,
        mtime_ns INTEGER NOT NULL,      -- to detect changed/replaced sources
        duration REAL,
        info_json TEXT NOT NULL,        -- MediaInfo (pydantic) as JSON
        label TEXT NOT NULL DEFAULT '',
        added_at TEXT NOT NULL
    );
    CREATE TABLE project_state (
        key TEXT PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
}


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"このプロジェクトは新しいバージョンのEdit AIで作成されています (schema {current})。"
        )
    for v in range(current + 1, SCHEMA_VERSION + 1):
        with conn:
            conn.executescript(_MIGRATIONS[v])
            conn.execute(f"PRAGMA user_version = {v}")
    return SCHEMA_VERSION


def integrity_ok(conn: sqlite3.Connection) -> bool:
    try:
        return conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.DatabaseError:
        return False
