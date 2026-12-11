"""Whole pipeline on the sample programs.

The expected object program for SAMPLE_FULL.txt was worked out by hand (address
table and every record derived in the project report, section "Worked example"),
independently of the implementation.
"""

from pathlib import Path

import pytest

from conftest import ROOT

from assembler.pipeline import run_pipeline, write_outputs
from assembler.rearrange import compute_layout
from assembler.statement import analyze
from assembler.trace import render_trace

SAMPLES = ROOT / "samples"
TESTFW = ROOT / "input" / "TESTFW.txt"

SAMPLE_FULL_OBJECT = [
    "H SAMPLE 001000 000059",
    "T 001000 03 000 000003",
    "T 00101C 1A 00F 4F4B 010000 4B100000 050000 53AFD8 F81001 A015 3B2FF5 0C1013",
    "T 001036 09 03F 032000 3F2000 001000",
    "T 00103F 03 000 454F46",
    "T 001036 03 000 032006",
    "T 001021 04 01F 4B101042",
    "T 001042 0F 01F 750010 F95002 B400 6B2000 0F101016",
    "T 001051 03 000 4F0000",
    "T 001039 03 000 3F2018",
    "T 001054 05 000 0F2FA9 C4 0A",
    "T 00104A 03 000 6B200B",
    "E 00101E",
]


def load(name: str) -> str:
    return (SAMPLES / name).read_text(encoding="utf-8")


def test_sample_full_object_program():
    result = run_pipeline(load("SAMPLE_FULL.txt"))
    assert result.assembly.errors == []
    assert result.assembly.object_lines() == SAMPLE_FULL_OBJECT


def test_sample_full_rearrangement():
    result = run_pipeline(load("SAMPLE_FULL.txt"))
    moved = [d.name for d in result.rearrangement.moved]
    assert moved == ["COUNT", "BUFFER", "RESULT", "TABLE", "MSG"]
    assert [d.name for d in result.rearrangement.not_moved] == ["PTR"]


def test_sample_blocked():
    result = run_pipeline(load("SAMPLE_BLOCKED.txt"))
    decisions = {d.name: d for d in result.rearrangement.decisions}
    assert decisions["SMALL"].moved
    assert not decisions["BIG"].moved and decisions["BIG"].blocking_instruction.target == "SMALL"
    assert not decisions["VAR"].moved and decisions["VAR"].blocking_instruction.target == "VAR"
    assert result.assembly.errors == []


def test_sample_errors_keeps_going():
    result = run_pipeline(load("SAMPLE_ERRORS.txt"))
    assert result.assembly.error_count == 15
    # no END operand: entry = first executable instruction, LDA A+1 at 9 (it has an
    # error, but it is still the first instruction statement)
    assert result.assembly.object_lines()[-1] == "E 000009"


@pytest.mark.parametrize("name", ["SAMPLE_FULL.txt", "SAMPLE_BLOCKED.txt", "SAMPLE_ERRORS.txt"])
def test_layout_simulation_matches_engine_addresses(name):
    """R1 decisions rely on compute_layout; it must agree with the engine everywhere."""
    result = run_pipeline(load(name))
    analyzed = [analyze(line) for line in result.rearrangement.rearranged_lines]
    layout = compute_layout(analyzed)
    for row in result.assembly.listing:
        if row.address is not None:
            assert layout.line_address[row.line_no] == row.address, row
    for symbol in result.assembly.symtab.values():
        if symbol.defined:
            assert layout.symbol_address[symbol.name] == symbol.address
    for literal in result.assembly.littab.values():
        assert layout.literal_address[literal.text] == literal.address


def test_history_has_one_snapshot_per_line():
    result = run_pipeline(load("SAMPLE_FULL.txt"))
    assert len(result.assembly.history) == len(result.rearrangement.rearranged_lines)


def test_outputs_and_text_trace(tmp_path: Path):
    result = run_pipeline(load("SAMPLE_FULL.txt"))
    paths = write_outputs(result, tmp_path, "SAMPLE", spaced=True, include_trace=True)
    assert paths["object"].name == "SAMPLE_student_obj.txt"
    assert paths["object"].read_text().splitlines() == SAMPLE_FULL_OBJECT
    assert paths["rearranged"].read_text() == result.rearrangement.rearranged_text
    trace = render_trace(result)
    assert "REARRANGEMENT REPORT" in trace and "<- OPEN" in trace and "E 00101E" in trace




# --------------------------------------------------------------------------------- TESTFW
INSTRUCTOR_OBJECT = ROOT / "tests" / "expected" / "TESTFW_obj.txt"


def test_testfw_matches_instructor_object_file():
    """Exact comparison with the instructor's TESTFW_obj.txt (compact layout)."""
    result = run_pipeline(TESTFW.read_text(encoding="utf-8"), "TESTFW.txt")
    assert result.assembly.errors == []
    expected = INSTRUCTOR_OBJECT.read_text(encoding="utf-8").splitlines()
    assert result.assembly.object_lines(spaced=False) == expected


def test_testfw_rearrangement_and_written_files(tmp_path: Path):
    text = TESTFW.read_text(encoding="utf-8")
    result = run_pipeline(text, "TESTFW.txt")
    decisions = {d.name: d for d in result.rearrangement.decisions}
    assert decisions["MSG"].moved and decisions["RESULT"].moved      # already after START
    assert "unchanged" in decisions["MSG"].reason
    assert not decisions["PTR"].moved and not decisions["PTR2"].moved  # WORD <label>
    assert result.rearrangement.rearranged_text == text
    paths = write_outputs(result, tmp_path, "TESTFW")
    assert paths["object"].name == "TESTFW_student_obj.txt"
    assert paths["object"].read_text() == INSTRUCTOR_OBJECT.read_text()
