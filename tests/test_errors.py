"""R8: every error is reported with its line, generates no code, and LOCCTR
still advances by the statement's size so later addresses are unaffected."""

import io

from conftest import address_of, assemble, code_of, src

from assembler.errors import ErrorKind
from assembler.pipeline import print_diagnostics, run_pipeline

PROGRAM = """
E       START   0
DUP     WORD    1
DUP     WORD    2
        LDZ     X
        LDA     A+1
        ADDK    A,300
        SUBK    PC,1
        &LDA    DUP,X
        &LDA    #1
        &LDA    @DUP
        %LDA    DUP
        BYTE    X'ABC'
        +FIX
        &CLEAR  A
        +ADDK   A,1
        LDA     NOPE
        LDA     DUP
        END
"""

EXPECTED = [  # (line, kind, address of the statement)
    (3, ErrorKind.DUPLICATE_LABEL, 0x03),
    (4, ErrorKind.UNKNOWN_INSTRUCTION, 0x06),
    (5, ErrorKind.BAD_OPERAND, 0x09),
    (6, ErrorKind.F5_CONSTANT, 0x0C),
    (7, ErrorKind.F5_REGISTER, 0x0F),
    (8, ErrorKind.F6_INDEXED, 0x12),
    (9, ErrorKind.F6_IMMEDIATE, 0x15),
    (10, ErrorKind.F6_INDIRECT, 0x18),
    (11, ErrorKind.WRONG_PREFIX, 0x1B),
    (12, ErrorKind.ODD_HEX, 0x1E),   # X'ABC' would take 2 bytes
    (13, ErrorKind.PREFIX_FORMAT1, 0x20),
    (14, ErrorKind.PREFIX_FORMAT2, 0x21),
    (15, ErrorKind.PREFIX_FORMAT5, 0x23),
    (16, ErrorKind.UNDEFINED_SYMBOL, 0x26),
]


def test_each_error_has_line_kind_and_no_code():
    result = assemble(PROGRAM)
    assert [(e.line_no, e.kind) for e in result.errors] == [(l, k) for l, k, _ in EXPECTED]
    for line_no, _, address in EXPECTED:
        assert address_of(result, line_no) == address
        if line_no != 16:  # the undefined-symbol line keeps its dummy zeros
            assert code_of(result, line_no) == ""


def test_later_addresses_are_not_affected():
    result = assemble(PROGRAM)
    assert address_of(result, 17) == 0x29
    assert code_of(result, 17) == "032FD4"   # DUP (0) - 0x2C = -0x2C
    assert result.program_length == 0x2C


def test_first_definition_of_duplicate_label_is_kept():
    result = assemble(PROGRAM)
    assert result.symtab.get("DUP").address == 0


def test_undefined_symbol_is_reported_at_end():
    result = assemble(PROGRAM)
    error = result.errors[-1]
    assert error.item == "NOPE" and error.detected_at == 18


def test_console_and_result_report_the_same_errors():
    result = run_pipeline(src(PROGRAM))
    stream = io.StringIO()
    print_diagnostics(result, stream)
    lines = stream.getvalue().splitlines()
    assert lines[:-1] == [e.text() for e in result.assembly.errors]
    assert lines[-1] == f"{len(EXPECTED)} error(s), 0 warning(s)"
    assert all("line " in line for line in lines[:-1])


def test_missing_end_is_reported_and_pool_still_placed():
    result = assemble("P       START   0\n        LDA     =C'A'\n")
    assert ErrorKind.SYNTAX in [e.kind for e in result.errors]
    assert result.object_lines()[-1] == "E 000000"
    # pool =C'A' at 3 joins the open record; correction disp = 3 - 3 = 0
    assert result.object_lines()[1:3] == ["T 000000 04 000 032000 41", "T 000000 03 000 032000"]


def test_statement_after_end_is_ignored_with_warning():
    result = assemble("P       START   0\n        FIX\n        END\n        FLOAT\n")
    assert result.errors[0].warning
    assert result.program_length == 1
