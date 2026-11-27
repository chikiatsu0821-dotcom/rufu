"""Shared application state for all screens."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from editai.core.config import AppStore, Settings
from editai.core.project import Project


class AppContext(QObject):
    project_opened = Signal(object)   # Project
    project_closed = Signal()
    settings_changed = Signal(object)  # Settings
    autosaved = Signal(str)           # time string
    message = Signal(str)             # transient status-bar message

    def __init__(self, store: AppStore | None = None):
        super().__init__()
        self.store = store or AppStore()
        self.settings: Settings = self.store.load_settings()
        self.project: Project | None = None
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
            self.project_closed.emit()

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
