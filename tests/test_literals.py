from conftest import address_of, assemble, code_of, kinds, records

from assembler.errors import ErrorKind

PROGRAM = """
P       START   0
        LDA     =C'EOF'
        LDB     =X'05'
        LDS     =C'EOF'
        LTORG
        LDA     =C'EOF'
        +LDT    =X'05'
        &LDA    =C'Z'
        END
"""


def test_literal_pool_records_and_correction_order():
    result = assemble(PROGRAM)
    assert records(result) == [
        "H P      000000 000018",
        # dummy zeros, then the LTORG pool (=C'EOF' at 9, =X'05' at C), then flush
        "T 000000 0D 000 032000 6B2000 6F2000 454F46 05",
        # corrections: literal by literal (pool order), reference by reference
        "T 000000 03 000 032006",      # LDA at 0: 9 - 3 = 6
        "T 000006 03 000 6F2000",      # LDS at 6: 9 - 9 = 0
        "T 000003 03 000 6B2006",      # LDB at 3: C - 6 = 6
        # backward references to placed literals
        "T 00000D 07 01F 032FF9 7710000C",  # LDA at D: 9 - 10 = -7 ; +LDT 0000C (final)
        # format 6 forward reference, END pool (=C'Z' at 17), correction mask 00F
        "T 000014 04 000 000000 5A",
        "T 000014 03 00F 000017",
        "E 000000",
    ]
    assert result.errors == []


def test_literal_table_contents():
    result = assemble(PROGRAM)
    table = result.littab
    assert list(table) == ["=C'EOF'", "=X'05'", "=C'Z'"]   # identical text = one entry
    assert (len(table["=C'EOF'"].value), table["=C'EOF'"].address) == (3, 0x9)
    assert (len(table["=X'05'"].value), table["=X'05'"].address) == (1, 0xC)
    assert (len(table["=C'Z'"].value), table["=C'Z'"].address) == (1, 0x17)
    assert all(lit.placed and not lit.refs for lit in table.values())


def test_literal_state_before_and_after_pool():
    result = assemble(PROGRAM)
    after_line4 = result.history[3]
    eof = next(l for l in after_line4.literals if l.text == "=C'EOF'")
    assert not eof.placed and eof.address is None and len(eof.pending) == 2
    after_ltorg = result.history[4]
    eof = next(l for l in after_ltorg.literals if l.text == "=C'EOF'")
    assert eof.placed and eof.address == 0x9 and eof.pending == ()
    assert code_of(result, 5) == "454F46 05"
    assert address_of(result, 6) == 0xD


def test_format4_literal_correction_mask_01f():
    result = assemble("P       START   0\n        +LDA    =C'A'\n        END\n")
    assert records(result)[1:3] == ["T 000000 05 000 03100000 41", "T 000000 04 01F 03100004"]


def test_odd_hex_literal_is_an_error():
    result = assemble("P       START   0\n        LDA     =X'F'\n        END\n")
    assert kinds(result) == [ErrorKind.ODD_HEX]
    assert len(result.littab) == 0 and code_of(result, 2) == ""
    assert result.program_length == 3


def test_literal_with_immediate_is_bad_operand():
    result = assemble("P       START   0\n        LDA     #=C'A'\n        END\n")
    assert kinds(result) == [ErrorKind.BAD_OPERAND]


def test_empty_ltorg_produces_nothing():
    result = assemble("P       START   0\n        LTORG\n        FIX\n        END\n")
    assert records(result)[1] == "T 000000 01 000 C4"
