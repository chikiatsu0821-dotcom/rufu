"""Template library: 5 tiers, JSON data, SQLite search, versions, presets.

Tiers:
  material    素材テンプレート   (intro/outro clips, default sounds)
  caption     テロップテンプレート (CaptionStyle)
  effect      演出テンプレート    (one effect's parameters)
  effect_set  演出セット         (several effects with relative timing)
  style       編集スタイル       (cut/switch tempo, caption + effect set references)
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from editai.core.config import data_dir
from editai.effects.model import Effect, EffectType
from editai.subtitles.model import CaptionStyle

Tier = Literal["material", "caption", "effect", "effect_set", "style"]
TIER_JA = {"material": "素材", "caption": "テロップ", "effect": "演出", "effect_set": "演出セット",
           "style": "編集スタイル"}


class MaterialTemplate(BaseModel):
    files: list[str] = Field(default_factory=list)       # paths (read-only references)
    sounds: list[str] = Field(default_factory=list)      # library sound names
    note: str = ""


class EffectTemplate(BaseModel):
    type: EffectType
    length: float = Field(default=1.0, gt=0, le=60)
    params: dict[str, float] = Field(default_factory=dict)

    def to_effect(self, at: float) -> Effect:
        return Effect(type=self.type, start=at, end=at + self.length, **self.params)


class EffectSetItem(BaseModel):
    offset: float = 0.0          # seconds from the anchor time
    effect: EffectTemplate


class EffectSetTemplate(BaseModel):
    items: list[EffectSetItem] = Field(default_factory=list)


class EditStyle(BaseModel):
    description: str = ""
    cut_mode: Literal["long", "shorts"] = "long"
    keep_before: float = Field(default=0.40, ge=0, le=2)
    keep_after: float = Field(default=0.30, ge=0, le=2)
    min_silence: float = Field(default=1.6, ge=0.2, le=10)
    switch_min_hold: float = Field(default=3.0, ge=0.5, le=20)
    switch_cost: float = Field(default=1.6, ge=0, le=10)
    caption_template: str = ""          # name of a caption template
    effect_set: str = ""                # name of an effect set
    effects_per_minute: float = Field(default=3.0, ge=0, le=30)
    bgm_category: str = ""
    target_length: float | None = None  # seconds (e.g. 60 for Shorts)


MODELS: dict[str, type[BaseModel]] = {"material": MaterialTemplate, "caption": CaptionStyle,
                                      "effect": EffectTemplate, "effect_set": EffectSetTemplate,
                                      "style": EditStyle}


def presets() -> list[tuple[str, str, BaseModel]]:
    big = CaptionStyle(font_size=64, color="#FFFFFF", outline_color="#000000", outline_width=5,
                       animation="pop")
    calm = CaptionStyle(font_size=44, bold=False, outline_width=2, background_opacity=0.35,
                        animation="fade")
    cine = CaptionStyle(font_family="Noto Serif JP", font_size=40, bold=False, outline_width=0,
                        shadow=2, animation="fade", margin_v=90)
    shorts = CaptionStyle(font_size=80, anchor="middle", outline_width=6, color="#FFF35C",
                          animation="pop")
    react = EffectSetTemplate(items=[
        EffectSetItem(offset=0.0, effect=EffectTemplate(type="zoom_in", length=0.6, params={"zoom": 1.35})),
        EffectSetItem(offset=0.0, effect=EffectTemplate(type="flash", length=0.25, params={"strength": 0.5})),
    ])
    soft = EffectSetTemplate(items=[EffectSetItem(offset=0.0, effect=EffectTemplate(
        type="zoom_in", length=2.0, params={"zoom": 1.12, "strength": 0.3}))])
    return [
        ("caption", "実況・大きめ", big), ("caption", "解説・落ち着き", calm),
        ("caption", "シネマ", cine), ("caption", "Shorts・中央", shorts),
        ("effect", "リアクションズーム", EffectTemplate(type="zoom_in", length=0.6, params={"zoom": 1.35})),
        ("effect", "驚きの揺れ", EffectTemplate(type="shake", length=0.5, params={"amplitude": 14})),
        ("effect_set", "大きなリアクション", react), ("effect_set", "ゆっくり寄る", soft),
        ("style", "エンタメ実況", EditStyle(description="テンポ良く、リアクションを強調。会話の流れは残す。",
                                          keep_before=0.35, keep_after=0.25, min_silence=1.4,
                                          caption_template="実況・大きめ", effect_set="大きなリアクション",
                                          effects_per_minute=4)),
        ("style", "シネマティック", EditStyle(description="間を大切にした落ち着いた編集。演出は控えめ。",
                                            keep_before=0.7, keep_after=0.5, min_silence=3.0,
                                            switch_min_hold=5.0, switch_cost=2.5, caption_template="シネマ",
                                            effect_set="ゆっくり寄る", effects_per_minute=1)),
        ("style", "Shorts特化", EditStyle(description="冒頭の引きと速い展開。無駄な間を詰める。", cut_mode="shorts",
                                          keep_before=0.15, keep_after=0.12, min_silence=0.7,
                                          switch_min_hold=1.5, switch_cost=1.0,
                                          caption_template="Shorts・中央", effect_set="大きなリアクション",
                                          effects_per_minute=8, target_length=60)),
        ("style", "解説・ナチュラル", EditStyle(description="聞き取りやすさ優先。自然な間を残す。",
                                              keep_before=0.5, keep_after=0.4, min_silence=2.0,
                                              caption_template="解説・落ち着き", effects_per_minute=1)),
    ]


class TemplateStore:
    def __init__(self, path: Path | None = None, seed: bool = True):
        self.path = path or (data_dir() / "templates.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tier TEXT NOT NULL, name TEXT NOT NULL,
                data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, preset INTEGER NOT NULL DEFAULT 0,
                created TEXT NOT NULL, updated TEXT NOT NULL, UNIQUE(tier, name));
            CREATE TABLE IF NOT EXISTS template_versions (
                template_id INTEGER NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL,
                at TEXT NOT NULL, PRIMARY KEY(template_id, version));
            """)
        if seed and not self.conn.execute("SELECT 1 FROM templates LIMIT 1").fetchone():
            self.restore_presets()

    def close(self) -> None:
        self.conn.close()

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def validate(tier: str, data: Any) -> BaseModel:
        if tier not in MODELS:
            raise ValueError(f"不明なテンプレートの種類: {tier}")
        return MODELS[tier].model_validate(data if not isinstance(data, BaseModel) else data.model_dump())

    def save(self, tier: str, name: str, data: Any, preset: bool = False) -> int:
        name = name.strip()
        if not name:
            raise ValueError("名前を入力してください。")
        model = self.validate(tier, data)
        js = model.model_dump_json()
        now = self._now()
        row = self.conn.execute("SELECT * FROM templates WHERE tier=? AND name=?", (tier, name)).fetchone()
        with self.conn:
            if row is None:
                cur = self.conn.execute(
                    "INSERT INTO templates(tier, name, data, preset, created, updated) VALUES(?,?,?,?,?,?)",
                    (tier, name, js, int(preset), now, now))
                tid = cur.lastrowid
                self.conn.execute("INSERT INTO template_versions VALUES(?,?,?,?)", (tid, 1, js, now))
                return tid
            if row["data"] == js:
                return row["id"]
            ver = row["version"] + 1
            self.conn.execute("UPDATE templates SET data=?, version=?, updated=? WHERE id=?",
                              (js, ver, now, row["id"]))
            self.conn.execute("INSERT INTO template_versions VALUES(?,?,?,?)", (row["id"], ver, js, now))
            return row["id"]

    def get(self, tier: str, name: str) -> BaseModel | None:
        row = self.conn.execute("SELECT data FROM templates WHERE tier=? AND name=?", (tier, name)).fetchone()
        return self.validate(tier, json.loads(row["data"])) if row else None

    def list(self, tier: str | None = None, text: str = "") -> list[dict]:
        q, args = "SELECT id, tier, name, version, preset, updated FROM templates WHERE 1=1", []
        if tier:
            q += " AND tier = ?"
            args.append(tier)
        if text:
            q += " AND (name LIKE ? OR data LIKE ?)"
            args += [f"%{text}%"] * 2
        return [dict(r) for r in self.conn.execute(q + " ORDER BY tier, name", args)]

    def versions(self, tid: int) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT version, at FROM template_versions WHERE template_id=? ORDER BY version DESC", (tid,))]

    def revert(self, tid: int, version: int) -> None:
        r = self.conn.execute("SELECT data FROM template_versions WHERE template_id=? AND version=?",
                              (tid, version)).fetchone()
        t = self.conn.execute("SELECT tier, name FROM templates WHERE id=?", (tid,)).fetchone()
        if not r or not t:
            raise ValueError("そのバージョンはありません。")
        self.save(t["tier"], t["name"], json.loads(r["data"]))

    def duplicate(self, tier: str, name: str, new_name: str) -> int:
        data = self.get(tier, name)
        if data is None:
            raise ValueError("テンプレートが見つかりません。")
        if self.get(tier, new_name) is not None:
            raise ValueError("同じ名前のテンプレートがあります。")
        return self.save(tier, new_name, data)

    def rename(self, tier: str, name: str, new_name: str) -> None:
        if self.get(tier, new_name) is not None:
            raise ValueError("同じ名前のテンプレートがあります。")
        with self.conn:
            self.conn.execute("UPDATE templates SET name=?, updated=? WHERE tier=? AND name=?",
                              (new_name.strip(), self._now(), tier, name))

    def delete(self, tier: str, name: str) -> None:
        row = self.conn.execute("SELECT id FROM templates WHERE tier=? AND name=?", (tier, name)).fetchone()
        if row:
            with self.conn:
                self.conn.execute("DELETE FROM template_versions WHERE template_id=?", (row["id"],))
                self.conn.execute("DELETE FROM templates WHERE id=?", (row["id"],))

    def restore_presets(self) -> int:
        n = 0
        for tier, name, data in presets():
            self.save(tier, name, data, preset=True)
            n += 1
        return n

    def export_json(self, tier: str, name: str, path: Path) -> Path:
        data = self.get(tier, name)
        if data is None:
            raise ValueError("テンプレートが見つかりません。")
        Path(path).write_text(json.dumps({"editai_template": 1, "tier": tier, "name": name,
                                          "data": json.loads(data.model_dump_json())},
                                         ensure_ascii=False, indent=2), encoding="utf-8")
        return Path(path)

    def import_json(self, path: Path) -> tuple[str, str]:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(obj, dict) or obj.get("editai_template") != 1:
            raise ValueError("Edit AI のテンプレートファイルではありません。")
        tier, name = obj.get("tier"), str(obj.get("name", "")).strip()
        self.save(tier, name, obj.get("data"))
        return tier, name
