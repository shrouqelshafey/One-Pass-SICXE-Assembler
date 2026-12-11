"""Colours, fonts and the application style sheet (dark IDE theme)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#1e1f22"
PANEL = "#2b2d30"
PANEL_ALT = "#313338"
BORDER = "#3c3f45"
TEXT = "#dfe1e5"
TEXT_DIM = "#8b8f97"
ACCENT = "#4f8cff"

STATUS_COLORS = {
    "ok": "#3fb950",
    "warn": "#d29922",
    "error": "#f85149",
    "info": "#58a6ff",
    "open": "#4f8cff",
    "correction": "#bc8cff",
    "muted": "#6e7681",
}
STATUS_BACKGROUNDS = {
    "error": "#3d1f22",
    "warn": "#3a3120",
    "open": "#1d2d4a",
    "correction": "#2e2440",
}

SYNTAX_COLORS = {
    "label": "#e5c07b",
    "mnemonic": "#61afef",
    "directive": "#c678dd",
    "prefix": "#ff9e64",
    "operand": "#dfe1e5",
    "literal": "#98c379",
    "comment": "#6a737d",
}


def color(name: str) -> QColor:
    return QColor(STATUS_COLORS.get(name, TEXT))


def mono_font(point_size: int = 10) -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(point_size)
    return font


STYLE_SHEET = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-size: 10pt; }}
QMainWindow::separator {{ background: {BORDER}; width: 1px; height: 1px; }}
QToolBar {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; spacing: 6px; padding: 4px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 4px;
              padding: 4px 10px; }}
QToolButton:hover {{ background: {PANEL_ALT}; border-color: {BORDER}; }}
QToolButton:pressed {{ background: {ACCENT}; }}
QPushButton {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 4px;
              padding: 5px 12px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed {{ background: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_DIM}; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: bold; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 4px; top: -1px; }}
QTabBar::tab {{ background: {PANEL}; border: 1px solid {BORDER}; padding: 6px 14px;
               border-top-left-radius: 4px; border-top-right-radius: 4px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {BG}; border-bottom-color: {BG}; color: white; }}
QTabBar::tab:!selected {{ color: {TEXT_DIM}; }}
QTableWidget, QTableView {{ background: {PANEL}; alternate-background-color: {PANEL_ALT};
                           gridline-color: {BORDER}; border: 1px solid {BORDER};
                           selection-background-color: #2f4f80; selection-color: white; }}
QHeaderView::section {{ background: {PANEL_ALT}; color: {TEXT_DIM}; border: none;
                       border-right: 1px solid {BORDER}; border-bottom: 1px solid {BORDER};
                       padding: 4px 6px; font-weight: bold; }}
QPlainTextEdit, QTextEdit, QListWidget {{ background: {PANEL}; border: 1px solid {BORDER};
                                          border-radius: 4px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 6px; margin-top: 14px; padding: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {TEXT_DIM}; }}
QLabel#cardTitle {{ font-size: 12pt; font-weight: bold; color: white; }}
QLabel#dim {{ color: {TEXT_DIM}; }}
QLabel#badge {{ border-radius: 9px; padding: 2px 10px; font-weight: bold; }}
QSpinBox, QComboBox {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 4px;
                      padding: 3px 6px; }}
QSlider::groove:horizontal {{ height: 6px; background: {PANEL_ALT}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; color: {TEXT_DIM}; }}
QSplitter::handle {{ background: {BORDER}; }}
QToolTip {{ background: {PANEL_ALT}; color: {TEXT}; border: 1px solid {BORDER}; }}
"""
