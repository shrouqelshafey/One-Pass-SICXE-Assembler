"""The GUI's Qt-free presentation layer shows exactly what the engine produced."""

from conftest import ROOT, assemble

from assembler.pipeline import run_pipeline
from gui.view_models import (
    decision_detail, decision_rows, error_rows, listing_rows, literal_rows, record_rows,
    step_summary, symbol_rows,
)

FWD = """
P       START   1000
        LDA     FWD
        LDA     =C'A'
FWD     WORD    5
        END
"""


def test_record_rows_mark_open_and_correction():
    result = assemble(FWD)
    rows = record_rows(result.history[3].records)
    assert [(r.cells[0], r.cells[5]) for r in rows] == [
        ("H", "header"), ("T", "text"), ("T", "correction"), ("T", "OPEN")]
    assert rows[3].status == "open" and rows[2].status == "correction"
    assert rows[2].cells[1:4] == ("001000", "03", "000")


def test_symbol_and_literal_rows_show_pending_and_state():
    result = assemble(FWD)
    snap = result.history[2]
    fwd = next(r for r in symbol_rows(snap.symbols) if r.cells[0] == "FWD")
    assert fwd.cells[1:3] == ("------", "UNDEFINED") and fwd.status == "error"
    assert "line 2" in fwd.cells[3]
    lit = literal_rows(snap.literals)[0]
    assert lit.cells[:5] == ("=C'A'", "41", "1", "------", "not placed")


def test_step_summary():
    result = assemble(FWD)
    summary = step_summary(result.history[3], len(result.history))
    assert summary.title == "Step 4 of 5  -  line 4"
    assert summary.locctr == "001006  ->  001009"
    assert summary.object_code == "000005"   # the correction is listed separately
    assert summary.status == "ok"


def test_listing_and_error_rows():
    result = assemble("P       START   0\n        ADDK    A,999\n        END\n")
    rows = listing_rows(result)
    assert rows[1].status == "error" and rows[1].cells[2] == "000000"
    errors = error_rows(result.errors)
    assert errors[0].cells[:4] == ("ERROR", "2", "2", "Format 5 constant error")


def test_decision_rows_and_detail():
    result = run_pipeline((ROOT / "samples" / "SAMPLE_BLOCKED.txt").read_text())
    rows = decision_rows(result.rearrangement.decisions)
    assert [(r.cells[0], r.cells[4]) for r in rows] == [("SMALL", "YES"), ("BIG", "no"),
                                                       ("VAR", "no")]
    detail = decision_detail(result.rearrangement.decisions[2])
    assert "NOT MOVED" in detail and "format 3" in detail and "-> " in detail
