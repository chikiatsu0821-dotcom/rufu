"""Dark, minimal, high-contrast theme."""

BG = "#0d0f12"
PANEL = "#15181d"
PANEL_ALT = "#1b1f26"
BORDER = "#262b33"
TEXT = "#e6e9ef"
TEXT_DIM = "#8a93a3"
ACCENT = "#3dd6f5"
WARN = "#f5b83d"
DANGER = "#f5523d"
OK = "#4ade80"

STYLESHEET = f"""
* {{ font-family: "Yu Gothic UI", "Meiryo UI", "Noto Sans CJK JP", "Segoe UI", sans-serif;
     font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#Page, QStackedWidget {{ background: {BG}; }}
QDialog, QMessageBox, QMenu, QToolTip {{ background: {PANEL}; }}
QFrame#Panel, QGroupBox {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 6px; }}
QGroupBox {{ margin-top: 14px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {TEXT_DIM}; }}
QLabel#Title {{ font-size: 18pt; font-weight: 600; }}
QLabel#Subtitle, QLabel#Dim {{ color: {TEXT_DIM}; }}
QLabel#Placeholder {{ color: {TEXT_DIM}; font-size: 11pt; }}
QListWidget#Nav {{ background: {PANEL}; border: none; border-right: 1px solid {BORDER};
                   padding-top: 8px; outline: 0; }}
QListWidget#Nav::item {{ padding: 10px 14px; border-left: 3px solid transparent; }}
QListWidget#Nav::item:selected {{ background: {PANEL_ALT}; border-left: 3px solid {ACCENT};
                                  color: {ACCENT}; }}
QListWidget#Nav::item:hover {{ background: {PANEL_ALT}; }}
QPushButton, QToolButton {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 4px;
                            padding: 6px 12px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #4b5260; border-color: {PANEL_ALT}; }}
QPushButton#Primary {{ background: {ACCENT}; color: #001218; border: none; font-weight: 600; }}
QPushButton#Danger {{ border-color: {DANGER}; color: {DANGER}; }}
QToolBar {{ background: {PANEL}; border: none; border-bottom: 1px solid {BORDER}; spacing: 6px;
            padding: 4px; }}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextBrowser {{
    background: {BG}; border: 1px solid {BORDER}; border-radius: 4px; padding: 4px;
    selection-background-color: {ACCENT}; selection-color: #001218; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QTreeWidget, QTableWidget, QListWidget {{ background: {BG}; border: 1px solid {BORDER};
    alternate-background-color: {PANEL}; outline: 0; }}
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected {{
    background: #12343d; color: {TEXT}; }}
QHeaderView::section {{ background: {PANEL}; color: {TEXT_DIM}; border: none;
    border-bottom: 1px solid {BORDER}; padding: 4px 6px; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; }}
QTabBar::tab {{ background: {PANEL}; padding: 6px 12px; border: 1px solid {BORDER};
                border-bottom: none; color: {TEXT_DIM}; }}
QTabBar::tab:selected {{ color: {ACCENT}; background: {PANEL_ALT}; }}
QSplitter::handle {{ background: {BORDER}; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; color: {TEXT_DIM}; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {BG}; width: 10px; height: 10px; }}
QScrollBar::handle {{ background: {BORDER}; border-radius: 4px; min-height: 20px; min-width: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
"""


def apply_theme(app) -> None:
    """Fusion style + dark palette (so unpainted areas are dark too) + stylesheet."""
    from PySide6.QtGui import QColor, QPalette

    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: BG, QPalette.ColorRole.Base: BG,
        QPalette.ColorRole.AlternateBase: PANEL, QPalette.ColorRole.Button: PANEL_ALT,
        QPalette.ColorRole.WindowText: TEXT, QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.ButtonText: TEXT, QPalette.ColorRole.ToolTipBase: PANEL,
        QPalette.ColorRole.ToolTipText: TEXT, QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: "#001218", QPalette.ColorRole.PlaceholderText: TEXT_DIM,
    }.items():
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(STYLESHEET)
