"""R1 source rearrangement."""

from collections import Counter

from conftest import src

from assembler.parser import parse_source
from assembler.pipeline import run_pipeline
from assembler.rearrange import rearrange

BASIC = """
R       START   0
FIRST   LDA     ALPHA
        J       FIRST
        LTORG
        RESB    5
ALPHA   WORD    7
PTR     WORD    ALPHA
        LDA     =C'Q'
        LTORG
MSG     BYTE    C'HI'
        LDA     MSG
        END     FIRST
"""


def order(result):
    return [line.origin_line_no for line in result.rearranged_lines]


def decision(result, name):
    return next(d for d in result.decisions if d.name == name)


def test_basic_order_rules():
    result = rearrange(src(BASIC))
    # START first; moved ALPHA (6), MSG (10) in original order; the rest in original
    # order (instructions, both LTORGs, unlabeled RESB, WORD with label); END last
    assert order(result) == [1, 6, 10, 2, 3, 4, 5, 7, 8, 9, 11, 12]
    assert result.rearranged_lines[-1].raw.split() == ["END", "FIRST"]  # operand unchanged


def test_report_addresses():
    result = rearrange(src(BASIC))
    alpha, msg = decision(result, "ALPHA"), decision(result, "MSG")
    # original: FIRST 0, J 3, RESB 6..A, ALPHA B, PTR E, LDA 11, pool 14, MSG 15
    assert (alpha.original_address, alpha.moved, alpha.new_address) == (0x0B, True, 0x00)
    assert (msg.original_address, msg.moved, msg.new_address) == (0x15, True, 0x03)
    ptr = decision(result, "PTR")
    assert not ptr.moved and "operand is a label" in ptr.reason
    assert [d.name for d in result.decisions] == ["ALPHA", "PTR", "MSG"]  # unlabeled RESB not listed


def test_entry_point_after_rearrangement():
    result = run_pipeline(src(BASIC))
    assert result.assembly.entry_address == 0x05   # FIRST, after ALPHA(3) and MSG(2)
    assert result.assembly.errors == []


def test_variable_stays_when_move_breaks_format3_range():
    result = rearrange(src("""
        R       START   0
                RESB    3000
        FIRST   LDA     VAR
        VAR     WORD    5
                END     FIRST
        """))
    var = decision(result, "VAR")
    assert not var.moved
    block = var.blocking_instruction
    assert block.line_no == 3 and block.target == "VAR"
    assert (block.original_value, block.new_value) == (0, -3006)
    assert "line 3" in var.reason
    assert order(result) == [1, 2, 3, 4, 5]


def test_move_that_breaks_an_already_moved_variable_is_refused():
    result = rearrange(src("""
        R       START   0
        FIRST   STA     SMALL
                J       FIRST
        SMALL   RESW    1
        BIG     RESB    3000
                END     FIRST
        """))
    assert decision(result, "SMALL").moved
    big = decision(result, "BIG")
    assert not big.moved
    assert big.blocking_instruction.line_no == 2 and big.blocking_instruction.target == "SMALL"
    assert order(result) == [1, 4, 2, 3, 5, 6]


def test_reference_out_of_range_originally_does_not_block():
    result = rearrange(src("""
        R       START   0
        FIRST   LDA     FAR
        PAD     RESB    3000
        FAR     WORD    1
                END     FIRST
        """))
    assert decision(result, "PAD").moved and decision(result, "FAR").moved


def test_formats_and_instruction_order_are_unchanged():
    text = src(BASIC)
    result = rearrange(text)
    def ops(lines):
        return [(l.prefix, l.op) for l in lines if l.op and
                l.op not in ("WORD", "BYTE", "RESW", "RESB")]
    assert ops(result.rearranged_lines) == ops(parse_source(text))


def test_duplicate_labels_are_not_moved():
    result = rearrange(src("""
        R       START   0
                LDA     X
        X       WORD    1
        X       WORD    2
                END
        """))
    assert not any(d.moved for d in result.decisions)
    assert "more than once" in decision(result, "X").reason


def test_comments_and_text_are_preserved():
    text = src("""
        . header comment
        R       START   0
                LDA     V       load it
        . about V
        V       WORD    3       the value
                END
        """)
    result = rearrange(text)
    assert result.rearranged_text.splitlines() == [
        ". header comment", "R       START   0", "V       WORD    3       the value",
        "        LDA     V       load it", ". about V", "        END"]
    assert Counter(result.rearranged_text.splitlines()) == Counter(text.splitlines())


def test_rearrangement_removes_forward_references():
    text = src("""
        R       START   0
        FIRST   LDA     A1
                ADD     B1
                STA     C1
        A1      WORD    1
        B1      WORD    2
        C1      RESW    1
                END     FIRST
        """)
    result = run_pipeline(text)
    corrections = [r for r in result.assembly.records if r.is_correction]
    assert corrections == []
    assert result.assembly.object_lines() == [
        "H R      000000 000012",
        "T 000000 06 000 000001 000002",
        # LDA A1 at 9: 0-C=-C ; ADD B1 at C: 3-F=-C ; STA C1 at F: 6-12=-C
        "T 000009 09 000 032FF4 1B2FF4 0F2FF4",
        "E 000009",
    ]
