"""Reusable widgets: a read-only data table that paints view-model rows, and a
badge label."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QTableWidget, QTableWidgetItem

from . import theme
from .view_models import Row


class DataTable(QTableWidget):
    """Read-only table filled from :class:`view_models.Row` objects."""

    def __init__(self, headers: Sequence[str], stretch_column: int | None = None,
                 monospace_columns: Sequence[int] = (), parent=None) -> None:
        super().__init__(0, len(headers), parent)
        self._monospace = set(monospace_columns)
        self.setHorizontalHeaderLabels(list(headers))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(24)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        if stretch_column is not None:
            header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
        else:
            header.setStretchLastSection(True)

    def set_rows(self, rows: Sequence[Row]) -> None:
        self.setUpdatesEnabled(False)
        self.clearContents()
        self.setRowCount(len(rows))
        mono = theme.mono_font()
        for r, row in enumerate(rows):
            foreground = QBrush(theme.color(row.status)) if row.status else None
            background = theme.STATUS_BACKGROUNDS.get(row.status)
            for c, text in enumerate(row.cells):
                item = QTableWidgetItem(text)
                if c in self._monospace:
                    item.setFont(mono)
                if row.tooltip:
                    item.setToolTip(row.tooltip)
                if foreground is not None and (c == 0 or row.status in ("error", "muted")):
                    item.setForeground(foreground)
                if background:
                    item.setBackground(QBrush(QColor(background)))
                self.setItem(r, c, item)
        self.setUpdatesEnabled(True)


class Badge(QLabel):
    """Small coloured pill used for counts and states."""

    def __init__(self, text: str = "", status: str = "info", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, status)

    def set_status(self, text: str, status: str) -> None:
        self.setText(text)
        fg = theme.STATUS_COLORS.get(status, theme.TEXT)
        self.setStyleSheet(f"QLabel#badge {{ color: {fg}; border: 1px solid {fg}; "
                           f"border-radius: 9px; padding: 2px 10px; font-weight: bold; }}")
