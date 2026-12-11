"""GUI tests with the real PySide6, run off-screen. Skipped when PySide6 is not
installed (the engine tests above do not need it)."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from conftest import ROOT  # noqa: E402
from gui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    w = MainWindow(tmp_path)
    yield w
    w.close()


def test_open_assemble_and_navigate(window):
    assert window.open_file(ROOT / "samples" / "SAMPLE_FULL.txt")
    assert "SAMPLE" in window.source_editor.toPlainText()
    window.assemble()
    result = window.result.assembly
    view = window.execution_view
    steps = len(result.history)
    assert view.listing.rowCount() == len(result.listing)
    view.show_step(steps - 1)
    assert view.records.rowCount() == len(result.history[-1].records)
    assert view.records.item(view.records.rowCount() - 1, 0).text() == "E"
    view.show_step(5)
    snap = result.history[5]
    assert view.symtab.rowCount() == len(snap.symbols)
    assert view.littab.rowCount() == len(snap.literals)
    assert view.step_spin.value() == 6 and view.slider.value() == 5
    view.prev_btn.click()
    assert view.current == 4
    view.next_btn.click()
    assert view.current == 5
    open_rows = [r for r in range(view.records.rowCount())
                 if view.records.item(r, 5).text() == "OPEN"]
    assert len(open_rows) == (1 if snap.open_record else 0)


def test_object_view_and_errors(window):
    window.open_file(ROOT / "samples" / "SAMPLE_ERRORS.txt")
    window.assemble()
    assert window.error_view.table.rowCount() == len(window.result.assembly.errors)
    assert window.object_view.object_text() == window.result.assembly.object_text()
    window.object_view.copy()
    assert QApplication.clipboard().text().startswith("H ERRS")


def test_invalid_input_does_not_crash(window, tmp_path):
    assert not window.open_file(tmp_path / "missing.txt")
    window.source_editor.setPlainText("??? ''' \n\t+&\n")
    window.assemble()
    assert window.result is not None and window.result.assembly.errors
