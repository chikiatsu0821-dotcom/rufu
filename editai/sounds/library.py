"""BGM / sound-effect library (local files only; nothing is ever downloaded).

Entries reference files on disk (read-only). Removing an entry never deletes the file.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from editai.core.config import data_dir
from editai.core.paths import AUDIO_EXTENSIONS

BGM_CATEGORIES = ["日常", "感動", "緊張", "ホラー", "コメディ", "盛り上がり", "戦闘", "その他"]
SE_CATEGORIES = ["驚き", "ツッコミ", "決定音", "失敗", "成功", "爆発", "打撃", "通知", "その他"]
LICENSES = {"commercial": "商用利用可能", "personal": "個人利用のみ", "credit": "クレジット表記必要",
            "unknown": "利用条件未確認"}

# keyword hints used to guess a category from a file / folder name (user can change it)
CATEGORY_HINTS = {
    "驚き": ["surprise", "odoroki", "驚", "びっくり", "えっ"], "ツッコミ": ["tsukkomi", "ツッコミ", "hit_light", "パシ"],
    "決定音": ["decide", "決定", "select", "ok", "confirm"], "失敗": ["fail", "失敗", "boo", "残念", "wrong"],
    "成功": ["success", "成功", "clear", "win", "正解", "fanfare"], "爆発": ["explo", "爆発", "bomb", "boom"],
    "打撃": ["punch", "hit", "打撃", "殴", "kick"], "通知": ["notify", "通知", "pop", "ding", "chime"],
    "ホラー": ["horror", "ホラー", "怖"], "緊張": ["tension", "緊張", "suspense"], "感動": ["emotional", "感動", "sad"],
    "戦闘": ["battle", "戦闘", "boss", "fight"], "コメディ": ["comedy", "コメディ", "funny", "ギャグ"],
    "盛り上がり": ["hype", "盛り上", "exciting", "epic"], "日常": ["daily", "日常", "casual", "chill"],
}


@dataclass
class Sound:
    id: int
    path: Path
    name: str
    kind: str                 # bgm | se
    category: str
    tags: list[str] = field(default_factory=list)
    favorite: bool = False
    license: str = "unknown"
    credit: str = ""
    duration: float | None = None
    trim_in: float = 0.0
    trim_out: float | None = None
    volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    use_count: int = 0
    last_used: str | None = None

    @property
    def exists(self) -> bool:
        return self.path.exists()


def guess_category(name: str, kind: str) -> str:
    low = name.lower()
    cats = BGM_CATEGORIES if kind == "bgm" else SE_CATEGORIES
    for cat, words in CATEGORY_HINTS.items():
        if cat in cats and any(w.lower() in low for w in words):
            return cat
    return "その他"


class SoundLibrary:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "library.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS folders (path TEXT PRIMARY KEY, kind TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, name TEXT NOT NULL,
                kind TEXT NOT NULL, category TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
                favorite INTEGER NOT NULL DEFAULT 0, license TEXT NOT NULL DEFAULT 'unknown',
                credit TEXT NOT NULL DEFAULT '', duration REAL, trim_in REAL NOT NULL DEFAULT 0,
                trim_out REAL, volume REAL NOT NULL DEFAULT 1, fade_in REAL NOT NULL DEFAULT 0,
                fade_out REAL NOT NULL DEFAULT 0, use_count INTEGER NOT NULL DEFAULT 0,
                last_used TEXT, added_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS sounds_path ON sounds(path);
            """)

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------ folders
    def add_folder(self, folder: Path, kind: str, probe_fn=None, recursive: bool = True) -> int:
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise ValueError(f"フォルダが見つかりません: {folder}")
        if kind not in ("bgm", "se"):
            raise ValueError("種類は bgm か se です。")
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO folders(path, kind) VALUES(?, ?)", (str(folder), kind))
        return self.rescan(folder, kind, probe_fn, recursive)

    def folders(self) -> list[tuple[Path, str]]:
        return [(Path(r["path"]), r["kind"]) for r in self.conn.execute("SELECT * FROM folders")]

    def remove_folder(self, folder: Path) -> None:
        """Forget the folder and its entries (files are NOT deleted)."""
        folder = Path(folder).resolve()
        with self.conn:
            self.conn.execute("DELETE FROM folders WHERE path = ?", (str(folder),))
            self.conn.execute("DELETE FROM sounds WHERE path LIKE ?", (str(folder) + "%",))

    def rescan(self, folder: Path, kind: str, probe_fn=None, recursive: bool = True) -> int:
        it = folder.rglob("*") if recursive else folder.glob("*")
        known = {r["path"] for r in self.conn.execute("SELECT path FROM sounds")}
        added = 0
        now = datetime.now().isoformat(timespec="seconds")
        with self.conn:
            for f in sorted(it):
                if not f.is_file() or f.suffix.lower() not in AUDIO_EXTENSIONS or str(f) in known:
                    continue
                dur = None
                if probe_fn is not None:
                    try:
                        dur = probe_fn(f).duration
                    except Exception:
                        continue    # unreadable file: skip
                name = f.stem
                hint = f"{f.parent.name} {name}"
                self.conn.execute(
                    "INSERT INTO sounds(path, name, kind, category, duration, added_at) VALUES(?,?,?,?,?,?)",
                    (str(f), name, kind, guess_category(hint, kind), dur, now))
                added += 1
        return added

    # ------------------------------------------------------------- entries
    def _row(self, r) -> Sound:
        return Sound(id=r["id"], path=Path(r["path"]), name=r["name"], kind=r["kind"],
                     category=r["category"], tags=json.loads(r["tags"] or "[]"),
                     favorite=bool(r["favorite"]), license=r["license"], credit=r["credit"],
                     duration=r["duration"], trim_in=r["trim_in"], trim_out=r["trim_out"],
                     volume=r["volume"], fade_in=r["fade_in"], fade_out=r["fade_out"],
                     use_count=r["use_count"], last_used=r["last_used"])

    def get(self, sid: int) -> Sound | None:
        r = self.conn.execute("SELECT * FROM sounds WHERE id = ?", (sid,)).fetchone()
        return self._row(r) if r else None

    def by_name(self, name: str) -> Sound | None:
        r = self.conn.execute("SELECT * FROM sounds WHERE name = ? ORDER BY favorite DESC, use_count DESC",
                              (name,)).fetchone()
        return self._row(r) if r else None

    def search(self, text: str = "", kind: str | None = None, category: str | None = None,
               favorite_only: bool = False, tag: str | None = None) -> list[Sound]:
        q = "SELECT * FROM sounds WHERE 1=1"
        args: list = []
        if text:
            q += " AND (name LIKE ? OR tags LIKE ? OR category LIKE ?)"
            args += [f"%{text}%"] * 3
        if kind:
            q += " AND kind = ?"
            args.append(kind)
        if category:
            q += " AND category = ?"
            args.append(category)
        if favorite_only:
            q += " AND favorite = 1"
        q += " ORDER BY favorite DESC, use_count DESC, name"
        out = [self._row(r) for r in self.conn.execute(q, args)]
        if tag:
            out = [s for s in out if tag in s.tags]
        return out

    def names(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT name FROM sounds ORDER BY name")]

    def update(self, sid: int, **changes) -> None:
        allowed = {"name", "kind", "category", "tags", "favorite", "license", "credit", "trim_in",
                   "trim_out", "volume", "fade_in", "fade_out"}
        bad = set(changes) - allowed
        if bad:
            raise ValueError(f"変更できない項目: {bad}")
        if "license" in changes and changes["license"] not in LICENSES:
            raise ValueError("ライセンスの種類が正しくありません。")
        if "volume" in changes and not (0 <= changes["volume"] <= 4):
            raise ValueError("音量は0〜400%です。")
        if "tags" in changes:
            changes["tags"] = json.dumps(sorted({t.strip() for t in changes["tags"] if t.strip()}),
                                         ensure_ascii=False)
        if "favorite" in changes:
            changes["favorite"] = int(bool(changes["favorite"]))
        sets = ", ".join(f"{k} = ?" for k in changes)
        with self.conn:
            self.conn.execute(f"UPDATE sounds SET {sets} WHERE id = ?", (*changes.values(), sid))

    def duplicate(self, sid: int, new_name: str | None = None) -> int:
        s = self.get(sid)
        if s is None:
            raise ValueError("音源が見つかりません。")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO sounds(path, name, kind, category, tags, favorite, license, credit, duration, "
                "trim_in, trim_out, volume, fade_in, fade_out, added_at) "
                "SELECT path, ?, kind, category, tags, favorite, license, credit, duration, trim_in, "
                "trim_out, volume, fade_in, fade_out, ? FROM sounds WHERE id = ?",
                (new_name or f"{s.name} (コピー)", datetime.now().isoformat(timespec="seconds"), sid))
        return cur.lastrowid

    def remove(self, ids: list[int]) -> None:
        """Remove library entries only. The audio files are not touched."""
        with self.conn:
            self.conn.executemany("DELETE FROM sounds WHERE id = ?", [(i,) for i in ids])

    def mark_used(self, sid: int) -> None:
        with self.conn:
            self.conn.execute("UPDATE sounds SET use_count = use_count + 1, last_used = ? WHERE id = ?",
                              (datetime.now().isoformat(timespec="seconds"), sid))

    def history(self, limit: int = 30) -> list[Sound]:
        return [self._row(r) for r in self.conn.execute(
            "SELECT * FROM sounds WHERE last_used IS NOT NULL ORDER BY last_used DESC LIMIT ?", (limit,))]

    def license_issues(self, ids: list[int]) -> list[str]:
        out = []
        for i in ids:
            s = self.get(i)
            if s is None:
                continue
            if s.license == "unknown":
                out.append(f"「{s.name}」の利用条件が未確認です")
            elif s.license == "personal":
                out.append(f"「{s.name}」は個人利用のみです（収益化する動画では使えない可能性）")
            elif s.license == "credit":
                out.append(f"「{s.name}」はクレジット表記が必要です: {s.credit or '（表記内容未入力）'}")
        return out
