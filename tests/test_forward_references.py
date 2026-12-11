from conftest import assemble, code_of, kinds, records

from assembler.errors import ErrorKind


def test_backward_reference_needs_no_correction():
    result = assemble("""
        P       START   0
        X       WORD    1
                LDA     X
                END
        """)
    assert records(result) == ["H P      000000 000006", "T 000000 06 000 000001 032FFA",
                               "E 000003"]


def test_multiple_references_corrected_oldest_first():
    result = assemble("""
        P       START   0
                LDA     V
                STA     V
                +LDX    V
        V       RESW    1
                END
        """)
    # V = 0x0A. LDA at 0: disp 0A-3=07 ; STA at 3: 0A-6=04 ; +LDX at 6 address 0000A
    assert records(result)[1:] == [
        "T 000000 0A 000 032000 0F2000 07100000",   # dummy zeros, one record (no cut)
        "T 000000 03 000 032007",
        "T 000003 03 000 0F2004",
        "T 000006 04 01F 0710000A",                 # LDX=04 + n i -> 07
        "E 000000",
    ]


def test_symbol_table_tracks_undefined_then_defined():
    result = assemble("""
        P       START   0
                J       NEXT
        NEXT    RSUB
                END
        """)
    before, at_definition = result.history[1], result.history[2]
    row = next(s for s in before.symbols if s.name == "NEXT")
    assert not row.defined and row.address is None and len(row.pending) == 1
    row = next(s for s in at_definition.symbols if s.name == "NEXT")
    assert row.defined and row.address == 3 and row.pending == ()


def test_several_forward_symbols_interleaved():
    result = assemble("""
        P       START   0
                LDA     A1
                LDB     B1
                LDS     A1
        B1      WORD    2
        A1      WORD    1
                END
        """)
    # B1 = 9, A1 = C
    assert records(result)[1:] == [
        "T 000000 09 000 032000 6B2000 6F2000",
        "T 000003 03 000 6B2003",            # LDB B1 at 3: disp = 9 - 6 = 3
        "T 000009 03 000 000002",
        "T 000000 03 000 032009",            # LDA A1 at 0: C-3 = 9
        "T 000006 03 000 6F2003",            # LDS A1 at 6: C-9 = 3
        "T 00000C 03 000 000001",
        "E 000000",
    ]


def test_word_forward_reference_mask_03f():
    result = assemble("""
        P       START   0
        PTR     WORD    TARGET
        TARGET  WORD    9
                END
        """)
    assert code_of(result, 2) == "000000"
    assert records(result)[1:3] == ["T 000000 03 000 000000", "T 000000 03 03F 000003"]


def test_correction_flushes_open_record_first():
    result = assemble("""
        P       START   0
                LDA     FWD
                LDA     #1
        FWD     LDA     #2
                END
        """)
    assert records(result)[1:] == ["T 000000 06 000 032000 010001",
                                   "T 000000 03 000 032003",
                                   "T 000006 03 000 010002",
                                   "E 000000"]


def test_undefined_symbols_at_end_are_errors():
    result = assemble("""
        P       START   0
                LDA     GHOST
                +STA    GHOST
                LDA     PHANTOM
                END
        """)
    assert kinds(result) == [ErrorKind.UNDEFINED_SYMBOL] * 2
    ghost = next(e for e in result.errors if e.item == "GHOST")
    assert ghost.line_no == 2 and ghost.detected_at == 5
    assert "line 3" in ghost.message
    final = result.history[-1]
    assert [s.name for s in final.symbols if not s.defined] == ["GHOST", "PHANTOM"]


def test_label_defined_before_statement_is_assembled():
    # LOOP's own instruction refers to LOOP: by then LOOP is defined (backward)
    result = assemble("P       START   0\nLOOP    J       LOOP\n        END\n")
    assert code_of(result, 2) == "3F2FFD"  # disp = 0 - 3 = -3
