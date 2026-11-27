"""Edit session: applies operations with snapshot-based Undo/Redo and records history.

Snapshot undo (store the timeline JSON before each edit) is simple and cannot get
out of sync with the operations - timelines are small (KB to a few hundred KB).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from editai.timeline.model import Timeline
from editai.timeline.ops import EditError

STATE_KEY = "timeline"


@dataclass
class HistoryEntry:
    label: str
    at: str
    before: str  # timeline JSON before the edit


class EditSession:
    def __init__(self, timeline: Timeline | None = None, max_undo: int = 300,
                 on_change: Callable[[], None] | None = None):
        self.timeline = timeline or Timeline()
        self.max_undo = max_undo
        self.undo_stack: list[HistoryEntry] = []
        self.redo_stack: list[HistoryEntry] = []
        self.log: list[tuple[str, str]] = []  # (time, label) - 編集履歴
        self.on_change = on_change

    # ------------------------------------------------------------------
    def apply(self, label: str, fn: Callable[..., Any], /, *args, **kwargs) -> Any:
        """Run fn(timeline, *args) atomically. On error the timeline is unchanged."""
        before = self.timeline.model_dump_json()
        try:
            result = fn(self.timeline, *args, **kwargs)
            Timeline.model_validate_json(self.timeline.model_dump_json())  # still valid?
        except Exception:
            self.timeline = Timeline.model_validate_json(before)
            raise
        if self.timeline.model_dump_json() == before:
            return result  # no-op: do not pollute history
        now = datetime.now().isoformat(timespec="seconds")
        self.undo_stack.append(HistoryEntry(label, now, before))
        del self.undo_stack[:-self.max_undo]
        self.redo_stack.clear()
        self.log.append((now, label))
        self._changed()
        return result

    def undo(self) -> str | None:
        if not self.undo_stack:
            return None
        e = self.undo_stack.pop()
        self.redo_stack.append(HistoryEntry(e.label, e.at, self.timeline.model_dump_json()))
        self.timeline = Timeline.model_validate_json(e.before)
        self.log.append((datetime.now().isoformat(timespec="seconds"), f"元に戻す: {e.label}"))
        self._changed()
        return e.label

    def redo(self) -> str | None:
        if not self.redo_stack:
            return None
        e = self.redo_stack.pop()
        self.undo_stack.append(HistoryEntry(e.label, e.at, self.timeline.model_dump_json()))
        self.timeline = Timeline.model_validate_json(e.before)
        self.log.append((datetime.now().isoformat(timespec="seconds"), f"やり直し: {e.label}"))
        self._changed()
        return e.label

    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self.redo_stack)

    def _changed(self) -> None:
        if self.on_change:
            self.on_change()

    # --- persistence ------------------------------------------------------
    def to_state(self) -> dict:
        return {"timeline": json.loads(self.timeline.model_dump_json()),
                "log": self.log[-1000:]}

    @classmethod
    def from_state(cls, data: dict | None, **kw) -> "EditSession":
        if not data:
            return cls(**kw)
        s = cls(Timeline.model_validate(data.get("timeline", {})), **kw)
        s.log = [tuple(x) for x in data.get("log", [])]
        return s


__all__ = ["EditSession", "EditError", "STATE_KEY"]
