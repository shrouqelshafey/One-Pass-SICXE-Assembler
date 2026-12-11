"""R7 execution history: the state after every line, as it was at that line."""

import dataclasses

import pytest

from conftest import assemble

PROGRAM = """
P       START   1000
        LDA     FWD
        LDA     #1
FWD     WORD    5
        END
"""


def test_header_length_hidden_until_end():
    result = assemble(PROGRAM)
    headers = [snap.records[0].text for snap in result.history]
    assert headers[:-1] == ["H P      001000 000000"] * 4
    assert headers[-1] == "H P      001000 000009"


def test_open_record_marked_and_records_so_far():
    result = assemble(PROGRAM)
    after_line3 = result.history[2]
    texts = [(r.text, r.is_open) for r in after_line3.records]
    assert texts == [("H P      001000 000000", False),
                     ("T 001000 06 000 032000 010001", True)]
    after_line4 = result.history[3]
    texts = [(r.text, r.is_open, r.is_correction) for r in after_line4.records]
    assert texts == [("H P      001000 000000", False, False),
                     ("T 001000 06 000 032000 010001", False, False),
                     ("T 001000 03 000 032003", False, True),
                     ("T 001006 03 000 000005", True, False)]


def test_end_record_only_at_end():
    result = assemble(PROGRAM)
    assert all(r.kind != "E" for snap in result.history[:-1] for r in snap.records)
    assert result.history[-1].records[-1].text == "E 001000"


def test_line_locctr_and_produced_code():
    result = assemble(PROGRAM)
    snap = result.history[3]
    assert (snap.line_no, snap.address, snap.locctr_after) == (4, 0x1006, 0x1009)
    assert [(p.role, p.hex) for p in snap.produced] == [("correction", "032003"),
                                                         ("data", "000005")]
    assert any("Defined FWD = 001006" in e for e in snap.events)


def test_snapshots_are_immutable_and_historical():
    result = assemble(PROGRAM)
    snap = result.history[1]
    with pytest.raises(dataclasses.FrozenInstanceError):
        snap.line_no = 99  # type: ignore[misc]
    assert isinstance(snap.symbols, tuple)
    fwd_then = next(s for s in snap.symbols if s.name == "FWD")
    fwd_now = result.symtab.get("FWD")
    assert (fwd_then.defined, fwd_now.defined) == (False, True)
