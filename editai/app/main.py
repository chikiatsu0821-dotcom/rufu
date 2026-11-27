from __future__ import annotations

import logging
import sys

from editai import APP_NAME
from editai.core.config import data_dir


def setup_logging() -> None:
    log_dir = data_dir() / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_dir / "edit-ai.log", encoding="utf-8"),
                  logging.StreamHandler()],
    )


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if "--check-env" in argv:
        from editai.core import env_check
        print(env_check.format_report(env_check.collect()))
        return 0

    setup_logging()
    from PySide6.QtWidgets import QApplication

    from editai.ui.main_window import MainWindow
    from editai.ui.theme import apply_theme

    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    apply_theme(app)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
