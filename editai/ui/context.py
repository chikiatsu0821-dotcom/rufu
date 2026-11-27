"""Shared application state for all screens."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from editai.core.config import AppStore, Settings
import editai.ai.apply as ai_apply
from editai.ai.apply import apply_proposals
from editai.ai.plan import ACTION_LABEL, Proposal
from editai.core.project import Project
from editai.timeline.ops import EditError, remap_interval
from editai.timeline.session import STATE_KEY, EditSession


class AppContext(QObject):
    project_opened = Signal(object)   # Project
    project_closed = Signal()
    settings_changed = Signal(object)  # Settings
    autosaved = Signal(str)           # time string
    message = Signal(str)             # transient status-bar message
    timeline_changed = Signal()       # any edit / undo / redo
    proposals_changed = Signal()
    seek_requested = Signal(float)    # e.g. "preview this proposal"

    def __init__(self, store: AppStore | None = None):
        super().__init__()
        self.store = store or AppStore()
        self.settings: Settings = self.store.load_settings()
        self.project: Project | None = None
        self.session: EditSession | None = None
        self.proposals: list[Proposal] = []
        from editai.sounds.library import SoundLibrary
        self.library = SoundLibrary(self.store.path.parent / "library.sqlite")
        ai_apply.SOUND_RESOLVER = self.resolve_sound
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self.autosave_now)
        self._apply_autosave_interval()

    # --- settings ---------------------------------------------------------
    def update_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.store.save_settings(settings)
        self._apply_autosave_interval()
        self.settings_changed.emit(settings)

    def _apply_autosave_interval(self) -> None:
        self.autosave_timer.setInterval(self.settings.autosave_interval_sec * 1000)

    # --- projects -----------------------------------------------------------
    def new_project(self, name: str) -> Project:
        project = Project.create(self.settings.resolved_projects_dir(), name)
        self._set_project(project)
        return project

    def open_project(self, root: Path) -> Project:
        if self.project is not None and self.project.root.resolve() == Path(root).resolve():
            return self.project
        project = Project.open(Path(root))
        self._set_project(project)
        return project

    def _set_project(self, project: Project) -> None:
        self.close_project()
        self.project = project
        try:
            self.session = EditSession.from_state(project.get_state(STATE_KEY),
                                                  on_change=self._on_timeline_change)
        except Exception as exc:  # corrupted timeline state: keep project usable, start empty
            self.message.emit(f"タイムラインを読み込めませんでした（空で開始）: {exc}")
            self.session = EditSession(on_change=self._on_timeline_change)
        try:
            self.proposals = [Proposal.model_validate(x) for x in project.get_state("proposals", [])]
        except Exception:
            self.proposals = []
        self.store.touch_recent(project.root, project.name)
        self.autosave_timer.start()
        self.project_opened.emit(project)

    def close_project(self) -> None:
        if self.project is None:
            return
        self.autosave_timer.stop()
        try:
            self.project.autosave(self.settings.backups_keep)
        finally:
            self.project.close()
            self.project = None
            self.session = None
            self.proposals = []
            self.project_closed.emit()

    def _on_timeline_change(self) -> None:
        # every edit is committed immediately (D-003): nothing is lost on a crash
        if self.project is not None and self.session is not None:
            self.project.set_state(STATE_KEY, self.session.to_state())
            self.project.save()
        self.timeline_changed.emit()

    def edit(self, label: str, fn, /, *args, **kwargs):
        """Apply an undoable edit. Raises EditError (caller shows it)."""
        if self.session is None:
            raise RuntimeError("プロジェクトが開かれていません。")
        return self.session.apply(label, fn, *args, **kwargs)

    # --- proposals (AI / analysis / quality) ------------------------------
    def _save_proposals(self) -> None:
        if self.project is not None:
            self.project.set_state("proposals", [p.model_dump(mode="json") for p in self.proposals[-500:]])
            self.project.save()
        self.proposals_changed.emit()

    def add_proposals(self, props: list[Proposal], replace_source: str | None = None) -> None:
        if replace_source:
            self.proposals = [p for p in self.proposals
                              if not (p.source == replace_source and p.status == "pending")]
        self.proposals.extend(props)
        self._save_proposals()

    def proposal(self, pid: str) -> Proposal | None:
        return next((p for p in self.proposals if p.id == pid), None)

    def apply_proposal_ids(self, ids: list[str]) -> int:
        """User approved these proposals: apply as ONE undoable step."""
        props = [p for p in (self.proposal(i) for i in ids) if p and p.status == "pending"]
        if not props or self.session is None:
            return 0
        before = self.session.timeline.fingerprint()
        if any(p.basis and p.basis != before for p in props):
            raise EditError("提案を作った後にタイムラインが編集されたため、時間がずれている可能性があります。"
                            "もう一度分析（または相談）してください。")
        kinds = sorted({ACTION_LABEL.get(p.action.type, p.action.type) for p in props})
        self.edit(f"提案を適用（{'・'.join(kinds)} {len(props)}件）", apply_proposals, props)
        for p in props:
            p.status = "applied"
            self.store.record_decision(p.source, p.action.type, True, p.action.reason)
        self._remap_pending(before, [p for p in props if p.action.type == "cut_range"])
        self._save_proposals()
        return len(props)

    def _remap_pending(self, basis: str, applied_cuts: list[Proposal]) -> None:
        """Keep other proposals made for the same timeline valid after cuts were applied."""
        after = self.session.timeline.fingerprint()
        cuts = sorted(((p.action.start, p.action.end) for p in applied_cuts), reverse=True)
        for q in self.proposals:
            if q.status not in ("pending", "invalid") or q.basis != basis:
                continue
            a = q.action
            if hasattr(a, "start") and hasattr(a, "end"):
                span: tuple[float, float] | None = (a.start, a.end)
                for t0, t1 in cuts:
                    span = remap_interval(span[0], span[1], t0, t1, True) if span else None
                if span is None:
                    q.status = "invalid"
                    q.problems = ["適用したカットで削除された部分です"]
                else:
                    a.start, a.end = span
            elif hasattr(a, "at"):
                t = a.at
                for t0, t1 in cuts:
                    if t >= t1:
                        t -= t1 - t0
                    elif t > t0:
                        t = t0
                a.at = t
            q.basis = after

    def reject_proposal_ids(self, ids: list[str]) -> None:
        for p in (self.proposal(i) for i in ids):
            if p and p.status in ("pending", "invalid"):
                p.status = "rejected"
                self.store.record_decision(p.source, p.action.type, False, p.action.reason)
        self._save_proposals()

    def replace_proposal_action(self, pid: str, action) -> None:
        p = self.proposal(pid)
        if p:
            p.action = action
            p.problems = []
            p.status = "pending"
            self._save_proposals()

    def clear_finished_proposals(self) -> None:
        self.proposals = [p for p in self.proposals if p.status in ("pending", "invalid")]
        self._save_proposals()

    def resolve_sound(self, name: str, sound_id: int | None = None) -> tuple[int, float, str, float]:
        """Library sound -> project media (imported by reference if needed)."""
        from editai.video.probe import probe

        if self.project is None:
            raise EditError("プロジェクトが開かれていません。")
        snd = self.library.get(sound_id) if sound_id else self.library.by_name(name)
        if snd is None:
            raise EditError(f"「{name}」は音源ライブラリに登録されていません。")
        if not snd.exists:
            raise EditError(f"音源ファイルが見つかりません: {snd.path}")
        item = self.project.find_media_by_path(snd.path.resolve())
        if item is None:
            item = self.project.add_media(probe(snd.path, self.settings.ffprobe_path or None))
        self.library.mark_used(snd.id)
        return item.id, item.duration or 0.0, snd.kind, snd.volume

    def autosave_now(self) -> None:
        if self.project is None:
            return
        try:
            self.project.autosave(self.settings.backups_keep)
        except Exception as exc:  # never lose the session because a snapshot failed
            self.message.emit(f"自動保存に失敗しました: {exc}")
            return
        self.autosaved.emit(self.project.last_saved_at or "")

    def shutdown(self) -> None:
        self.close_project()
        self.library.close()
        self.store.close()
