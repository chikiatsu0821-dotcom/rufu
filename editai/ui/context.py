"""Shared application state for all screens."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from editai.core.config import AppStore, Settings
from editai.core.project import Project
from editai.timeline.session import STATE_KEY, EditSession


class AppContext(QObject):
    project_opened = Signal(object)   # Project
    project_closed = Signal()
    settings_changed = Signal(object)  # Settings
    autosaved = Signal(str)           # time string
    message = Signal(str)             # transient status-bar message
    timeline_changed = Signal()       # any edit / undo / redo

    def __init__(self, store: AppStore | None = None):
        super().__init__()
        self.store = store or AppStore()
        self.settings: Settings = self.store.load_settings()
        self.project: Project | None = None
        self.session: EditSession | None = None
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
        self.store.close()
