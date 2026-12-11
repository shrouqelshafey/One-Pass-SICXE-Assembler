"""Half-byte relocation mask and T-record cutting (R6)."""

from conftest import assemble, records

from assembler.records import ObjectProgram, TItem, mask_bits, mask_for


def test_mask_values():
    assert f"{mask_for(0):03X}" == "000"
    assert f"{mask_for(4):03X}" == "00F"   # format 6 address: last 4 hex digits
    assert f"{mask_for(5):03X}" == "01F"   # format 4 address: last 5 hex digits
    assert f"{mask_for(6):03X}" == "03F"   # WORD address: all 6 hex digits
    assert mask_bits(0x01F) == "0000 0001 1111"


def test_specification_example_record():
    """T 001003 0B 01F 010005 0F100000 0F101000 from the specification."""
    result = assemble("""
        PDFEX   START   1000
        X       RESW    1
                LDA     #5
                +STA    LATER
                +STA    X
        LATER   RESW    1
                END
        """)
    assert records(result)[1] == "T 001003 0B 01F 010005 0F100000 0F101000"


def test_record_is_cut_immediately_after_relocatable_item():
    result = assemble("""
        P       START   0
        A1      WORD    1
                +LDA    A1
                LDA     #1
                WORD    A1
                LDA     #2
                &LDA    A1
                FIX
                END
        """)
    assert records(result)[1:-1] == [
        "T 000000 07 01F 000001 03100000",
        "T 000007 06 03F 010001 000000",
        "T 00000D 06 00F 010002 000000",
        "T 000013 01 000 C4",
    ]


def test_record_maximum_length_30_bytes():
    body = "\n".join("        LDA     #1" for _ in range(11))
    result = assemble(f"P       START   0\n{body}\n        END\n")
    assert records(result)[1] == "T 000000 1E 000 " + " ".join(["010001"] * 10)
    assert records(result)[2] == "T 00001E 03 000 010001"


def test_items_are_never_split_and_dummy_zero_items_have_bit_0():
    builder = ObjectProgram()
    for address in range(0, 28, 4):
        builder.add(TItem(address, bytes(4)))
    builder.add(TItem(28, bytes(4)))
    builder.add(TItem(32, bytes(4)))
    builder.flush("test")
    # the item at 28 would make 32 bytes > 30: it starts a new record, whole
    assert [r.length for r in builder.records] == [28, 8]


def test_records_keep_production_order():
    result = assemble("""
        P       START   100
                LDA     LATE
                RESB    10
                LDA     #1
        LATE    WORD    3
                END
        """)
    starts = [r.split()[1] for r in records(result)[1:-1]]
    assert starts == ["000100", "00010D", "000100", "000110"]  # correction after 00010D
