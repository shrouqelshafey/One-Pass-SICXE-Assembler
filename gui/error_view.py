#It does not detect errors. It only displays them
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


from .view_models import ERROR_HEADERS, error_rows
from .widgets import Badge, DataTable


class ErrorView(QWidget):
    lineActivated = Signal(int)  # rearranged-source line to show in the trace

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.errors = []
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.error_badge = Badge("0 errors", "ok")
        self.warning_badge = Badge("0 warnings", "ok")
        hint = QLabel("Double-click a row to open that line in the execution trace.") #Displays a small instruction
        hint.setObjectName("dim")
        bar.addWidget(self.error_badge)
        bar.addWidget(self.warning_badge)
        bar.addStretch(1)
        bar.addWidget(hint)
        layout.addLayout(bar)
        self.table = DataTable(ERROR_HEADERS, stretch_column=5)
        self.table.cellDoubleClicked.connect(self._activated)
        layout.addWidget(self.table, 1)

    def set_errors(self, errors) -> None: #This function receives the errors and warnings and displays them
        self.errors = list(errors)
        self.table.set_rows(error_rows(self.errors))
        n_errors = sum(1 for e in errors if not e.warning) #calc the no. of errors and warnings
        n_warnings = len(errors) - n_errors
        self.error_badge.set_status(f"{n_errors} error{'s' * (n_errors != 1)}", #Updating the badges
                                    "error" if n_errors else "ok")
        self.warning_badge.set_status(f"{n_warnings} warning{'s' * (n_warnings != 1)}",
                                      "warn" if n_warnings else "ok")

    def _activated(self, row: int, _column: int) -> None:
        if 0 <= row < len(self.errors):
            error = self.errors[row]
            self.lineActivated.emit(error.detected_at or error.line_no)
