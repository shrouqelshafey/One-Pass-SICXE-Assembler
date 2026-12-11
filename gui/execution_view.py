"""Execution trace viewer: the GUI replacement for the R7 trace file.

Shows, for every line of the rearranged source, the snapshot the engine stored
after that line: line number, LOCCTR, statement, object code produced, what
happened (definitions, flushes, corrections), errors, the full SYMTAB and
LITTAB, and every H/T record produced so far with the open T record marked.
Moving between steps only reads stored snapshots; it never re-runs anything.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QSlider, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)


from . import theme
from .view_models import (
    LISTING_HEADERS, LITERAL_HEADERS, PRODUCED_HEADERS, RECORD_HEADERS, SYMBOL_HEADERS,
    listing_rows, literal_rows, produced_rows, record_rows, step_summary, symbol_rows,
)
from .widgets import Badge, DataTable

PLAY_SPEEDS = {"Slow (1 s)": 1000, "Normal (0.5 s)": 500, "Fast (0.2 s)": 200, "Very fast (0.05 s)": 50}


class ExecutionView(QWidget):
    stepChanged = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.result = None   # engine.AssemblyResult
        self.current = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

        layout = QVBoxLayout(self)
        layout.addLayout(self._build_navigation())
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_listing())
        splitter.addWidget(self._build_state())
        splitter.setSizes([520, 780])
        layout.addWidget(splitter, 1)
        self._set_enabled(False)

    # ================================================================= building
    def _build_navigation(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        self.first_btn = QPushButton("|<  First")
        self.prev_btn = QPushButton("<  Previous")
        self.next_btn = QPushButton("Next  >")
        self.last_btn = QPushButton("Last  >|")
        self.prev_btn.setShortcut(QKeySequence("Ctrl+Left"))
        self.next_btn.setShortcut(QKeySequence("Ctrl+Right"))
        self.first_btn.setShortcut(QKeySequence("Ctrl+Home"))
        self.last_btn.setShortcut(QKeySequence("Ctrl+End"))
        self.first_btn.clicked.connect(lambda: self.show_step(0))
        self.prev_btn.clicked.connect(lambda: self.show_step(self.current - 1))
        self.next_btn.clicked.connect(lambda: self.show_step(self.current + 1))
        self.last_btn.clicked.connect(lambda: self.show_step(self._last()))

        self.step_spin = QSpinBox()
        self.step_spin.setMinimum(1)
        self.step_spin.setPrefix("Step ")
        self.step_spin.valueChanged.connect(lambda v: self.show_step(v - 1))
        self.total_label = QLabel("of 0")
        self.total_label.setObjectName("dim")

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self.show_step)

        self.play_btn = QPushButton("Play")
        self.play_btn.setShortcut(QKeySequence("Ctrl+P"))
        self.play_btn.clicked.connect(self.toggle_play)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop)
        self.speed = QComboBox()
        self.speed.addItems(list(PLAY_SPEEDS))
        self.speed.setCurrentIndex(1)
        self.speed.currentTextChanged.connect(self._speed_changed)

        for widget in (self.first_btn, self.prev_btn, self.step_spin, self.total_label,
                       self.next_btn, self.last_btn):
            bar.addWidget(widget)
        bar.addWidget(self.slider, 1)
        for widget in (self.play_btn, self.stop_btn, self.speed):
            bar.addWidget(widget)
        return bar

    def _build_listing(self) -> QWidget:
        box = QGroupBox("Rearranged source (click a line to jump to its state)")
        layout = QVBoxLayout(box)
        self.listing = DataTable(LISTING_HEADERS, stretch_column=3, monospace_columns=(2, 3, 4))
        self.listing.cellClicked.connect(lambda row, _col: self.show_step(row))
        layout.addWidget(self.listing)
        return box

    def _build_state(self) -> QWidget:
        panel = QSplitter(Qt.Orientation.Vertical)

        card = QGroupBox("State after this line")
        form = QFormLayout(card)
        title_row = QHBoxLayout()
        self.title_label = QLabel("No program assembled")
        self.title_label.setObjectName("cardTitle")
        self.status_badge = Badge("", "muted")
        title_row.addWidget(self.title_label)
        title_row.addStretch(1)
        title_row.addWidget(self.status_badge)
        form.addRow(title_row)
        self.origin_label = QLabel("")
        self.origin_label.setObjectName("dim")
        self.locctr_label = QLabel("")
        self.statement_label = QLabel("")
        self.code_label = QLabel("")
        for label in (self.locctr_label, self.statement_label, self.code_label):
            label.setFont(theme.mono_font(11))
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Source line:", self.origin_label)
        form.addRow("LOCCTR:", self.locctr_label)
        form.addRow("Statement:", self.statement_label)
        form.addRow("Object code:", self.code_label)
        panel.addWidget(card)

        activity = QTabWidget()
        self.produced = DataTable(PRODUCED_HEADERS, stretch_column=4, monospace_columns=(0, 1, 2))
        self.events = QListWidget()
        self.events.setFont(theme.mono_font())
        self.step_errors = QListWidget()
        activity.addTab(self.produced, "Bytes produced")
        activity.addTab(self.events, "What happened")
        activity.addTab(self.step_errors, "Errors at this line")
        self.activity_tabs = activity
        panel.addWidget(activity)

        tables = QTabWidget()
        self.symtab = DataTable(SYMBOL_HEADERS, stretch_column=3, monospace_columns=(1,))
        self.littab = DataTable(LITERAL_HEADERS, stretch_column=5, monospace_columns=(1, 3))
        self.records = DataTable(RECORD_HEADERS, stretch_column=4, monospace_columns=(1, 2, 3, 4))
        tables.addTab(self.records, "H / T / E records so far")
        tables.addTab(self.symtab, "SYMTAB")
        tables.addTab(self.littab, "LITTAB")
        panel.addWidget(tables)
        panel.setSizes([170, 170, 330])
        return panel

    # ================================================================ behaviour
    def set_result(self, result) -> None:
        self.stop()
        self.result = result
        total = len(result.history)
        self.listing.set_rows(listing_rows(result))
        for control in (self.step_spin, self.slider):
            control.blockSignals(True)
        self.step_spin.setMaximum(max(1, total))
        self.slider.setRange(0, max(0, total - 1))
        for control in (self.step_spin, self.slider):
            control.blockSignals(False)
        self.total_label.setText(f"of {total}")
        self._set_enabled(total > 0)
        self.current = -1
        self.show_step(0)

    def show_step(self, index: int) -> None:
        if self.result is None or not self.result.history:
            return
        index = max(0, min(index, self._last()))
        if index == self.current:
            return
        self.current = index
        snap = self.result.history[index]
        summary = step_summary(snap, len(self.result.history))

        self.title_label.setText(summary.title)
        badge_text = {"ok": "OK", "error": "ERROR", "warn": "WARNING", "muted": "comment"}
        self.status_badge.set_status(badge_text.get(summary.status, ""), summary.status)
        self.origin_label.setText(summary.origin)
        self.locctr_label.setText(summary.locctr)
        self.statement_label.setText(summary.statement)
        self.code_label.setText(summary.object_code)

        self.produced.set_rows(produced_rows(snap))
        self.events.clear()
        self.events.addItems(list(snap.events) or ["(nothing happened on this line)"])
        self.step_errors.clear()
        for error in snap.errors:
            item = QListWidgetItem(error.text())
            status = "warn" if error.warning else "error"
            item.setForeground(QBrush(theme.color(status)))
            self.step_errors.addItem(item)
        self.activity_tabs.setTabText(2, f"Errors at this line ({len(snap.errors)})")
        if snap.errors:
            self.activity_tabs.setCurrentIndex(2)

        self.symtab.set_rows(symbol_rows(snap.symbols))
        self.littab.set_rows(literal_rows(snap.literals))
        self.records.set_rows(record_rows(snap.records))
        if self.records.rowCount():
            self.records.scrollToBottom()

        for control, value in ((self.step_spin, index + 1), (self.slider, index)):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        listing_row = min(index, self.listing.rowCount() - 1)
        if listing_row >= 0:
            self.listing.selectRow(listing_row)
            self.listing.scrollToItem(self.listing.item(listing_row, 0))
        self.prev_btn.setEnabled(index > 0)
        self.first_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(index < self._last())
        self.last_btn.setEnabled(index < self._last())
        self.stepChanged.emit(index)

    def go_to_line(self, line_no: int) -> None:
        if self.result is None:
            return
        for snap in self.result.history:
            if snap.line_no == line_no:
                self.show_step(snap.step)
                return

    # ----------------------------------------------------------------- playback
    def toggle_play(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("Play")
            return
        if self.current >= self._last():
            self.show_step(0)
        self.timer.start(PLAY_SPEEDS[self.speed.currentText()])
        self.play_btn.setText("Pause")

    def stop(self) -> None:
        self.timer.stop()
        self.play_btn.setText("Play")

    def _tick(self) -> None:
        if self.current >= self._last():
            self.stop()
        else:
            self.show_step(self.current + 1)

    def _speed_changed(self, text: str) -> None:
        if self.timer.isActive():
            self.timer.start(PLAY_SPEEDS[text])

    def _last(self) -> int:
        return len(self.result.history) - 1 if self.result else 0

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (self.first_btn, self.prev_btn, self.next_btn, self.last_btn,
                       self.step_spin, self.slider, self.play_btn, self.stop_btn):
            widget.setEnabled(enabled)
