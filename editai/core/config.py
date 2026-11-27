"""Application paths and persistent settings.

Data directory resolution order:
1. ``EDITAI_HOME`` environment variable (used by tests / portable installs)
2. Windows: ``%LOCALAPPDATA%\\EditAI``
3. Others: ``~/.local/share/EditAI``
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class PerformanceMode(StrEnum):
    AUTO = "auto"                    # 自動モード
    CAPCUT_PRIORITY = "capcut"       # CapCut優先モード（AI処理を抑制）
    AI_ANALYSIS = "ai_analysis"      # AI分析モード
    LIGHTWEIGHT = "lightweight"      # 軽量モード


PERFORMANCE_MODE_LABELS = {
    PerformanceMode.AUTO: "自動モード",
    PerformanceMode.CAPCUT_PRIORITY: "CapCut優先モード",
    PerformanceMode.AI_ANALYSIS: "AI分析モード",
    PerformanceMode.LIGHTWEIGHT: "軽量モード",
}


def data_dir() -> Path:
    env = os.environ.get("EDITAI_HOME")
    if env:
        base = Path(env)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "EditAI"
    else:
        base = Path.home() / ".local" / "share" / "EditAI"
    base.mkdir(parents=True, exist_ok=True)
    return base


class Settings(BaseModel):
    projects_dir: str = ""
    autosave_interval_sec: int = Field(default=60, ge=10, le=3600)
    backups_keep: int = Field(default=10, ge=1, le=100)
    performance_mode: PerformanceMode = PerformanceMode.AUTO
    detail_mode: bool = False  # 標準モード / 詳細モード
    ffmpeg_path: str = ""      # 空なら PATH から探す
    ffprobe_path: str = ""
    ollama_host: str = "http://127.0.0.1:11434"
    ai_model: str = ""          # chosen from installed Ollama models (never hard-coded)
    whisper_model: str = ""     # chosen by the user (Phase 5)
    cache_limit_gb: float = Field(default=20.0, ge=0.5, le=2000)

    def resolved_projects_dir(self) -> Path:
        p = Path(self.projects_dir) if self.projects_dir else data_dir() / "projects"
        p.mkdir(parents=True, exist_ok=True)
        return p


class AppStore:
    """App-level SQLite store: settings and the recent-projects registry."""

    SCHEMA_VERSION = 1

    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "app.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recent_projects (
                    path TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    last_opened TEXT NOT NULL
                );
                PRAGMA user_version = 1;
                """
            )
            self.conn.commit()
        if version < 2:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ai_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    accepted INTEGER NOT NULL,
                    detail TEXT NOT NULL DEFAULT ''
                );
                PRAGMA user_version = 2;
                """
            )
            self.conn.commit()

    # --- AI decision history (補助的な好みの学習) ----------------------------
    def record_decision(self, source: str, action_type: str, accepted: bool, detail: str = "") -> None:
        from datetime import datetime

        with self.conn:
            self.conn.execute(
                "INSERT INTO ai_decisions(at, source, action_type, accepted, detail) VALUES(?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), source, action_type, int(accepted),
                 detail[:500]))

    def decision_history(self, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT at, source, action_type, accepted, detail FROM ai_decisions "
            "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def acceptance_rates(self) -> dict[str, tuple[int, int]]:
        """action_type -> (accepted, total). Used only to rank suggestions, never to auto-apply."""
        rows = self.conn.execute(
            "SELECT action_type, SUM(accepted), COUNT(*) FROM ai_decisions GROUP BY action_type"
        ).fetchall()
        return {r[0]: (int(r[1] or 0), int(r[2])) for r in rows}

    def reset_decisions(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM ai_decisions")

    # --- settings -------------------------------------------------------
    def load_settings(self) -> Settings:
        rows = self.conn.execute("SELECT key, value FROM settings").fetchall()
        data: dict[str, Any] = {}
        for r in rows:
            try:
                data[r["key"]] = json.loads(r["value"])
            except json.JSONDecodeError:
                continue
        known = {k: v for k, v in data.items() if k in Settings.model_fields}
        try:
            return Settings(**known)
        except Exception:  # corrupted/invalid values -> safe defaults
            return Settings()

    def save_settings(self, settings: Settings) -> None:
        with self.conn:
            for k, v in settings.model_dump(mode="json").items():
                self.conn.execute(
                    "INSERT INTO settings(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, json.dumps(v)),
                )

    # --- recent projects ------------------------------------------------
    def touch_recent(self, path: Path, name: str) -> None:
        from datetime import datetime

        with self.conn:
            self.conn.execute(
                "INSERT INTO recent_projects(path, name, last_opened) VALUES(?, ?, ?) "
                "ON CONFLICT(path) DO UPDATE SET name=excluded.name, last_opened=excluded.last_opened",
                (str(path), name, datetime.now().isoformat(timespec="seconds")),
            )

    def recent_projects(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT path, name, last_opened FROM recent_projects ORDER BY last_opened DESC"
        ).fetchall()
        return [
            {**dict(r), "exists": (Path(r["path"]) / "project.sqlite").is_file()} for r in rows
        ]

    def forget_recent(self, path: Path) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM recent_projects WHERE path = ?", (str(path),))

    def close(self) -> None:
        self.conn.close()
