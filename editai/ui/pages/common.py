from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


def page_header(title: str, subtitle: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 8)
    t = QLabel(title)
    t.setObjectName("Title")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("Subtitle")
        s.setWordWrap(True)
        lay.addWidget(s)
    return w


def panel(*widgets: QWidget, margins: int = 10) -> QFrame:
    f = QFrame()
    f.setObjectName("Panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(margins, margins, margins, margins)
    for w in widgets:
        lay.addWidget(w)
    return f


def placeholder_label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Placeholder")
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setWordWrap(True)
    return lab


class PlaceholderPage(QWidget):
    """Screen that exists in navigation but whose features are not implemented yet."""

    def __init__(self, title: str, description: str, phase: str, features: list[str]):
        super().__init__()
        self.setObjectName("Page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(page_header(title, description))
        body = "\n".join(f"・{f}" for f in features)
        info = placeholder_label(f"この画面は {phase} で実装予定です（未実装）。\n\n予定している機能:\n{body}")
        info.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(panel(info), 1)
