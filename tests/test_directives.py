import pytest

from conftest import address_of, assemble, code_of, kinds, records

from assembler.errors import ErrorKind


def test_word_byte_resw_resb_and_locctr():
    result = assemble("""
        P       START   100
        W1      WORD    5
        W2      WORD    -1
        C1      BYTE    C'EOF'
        H1      BYTE    X'F1'
        R1      RESW    2
        R2      RESB    5
        W3      WORD    16777215
                END
        """)
    assert code_of(result, 2) == "000005"
    assert code_of(result, 3) == "FFFFFF"        # 24-bit two's complement
    assert code_of(result, 4) == "454F46"
    assert code_of(result, 5) == "F1"
    assert [address_of(result, n) for n in range(2, 9)] == [
        0x100, 0x103, 0x106, 0x109, 0x10A, 0x110, 0x115]
    assert result.program_length == 0x118 - 0x100
    # RESW/RESB cut the record; data before and after are in different records
    assert records(result)[1:3] == ["T 000100 0A 000 000005 FFFFFF 454F46 F1",
                                    "T 000115 03 000 FFFFFF"]


def test_word_out_of_range_and_bad_operands():
    result = assemble("""
        P       START   0
                WORD    16777216
                WORD    BUF+3
                RESW    ABC
                BYTE    Q'12'
                END
        """)
    assert kinds(result) == [ErrorKind.BAD_OPERAND] * 4
    assert result.program_length == 6  # two WORDs still occupy 3 bytes each


def test_byte_odd_hex_digits():
    result = assemble("P       START   0\n        BYTE    X'ABC'\n        WORD    1\n        END\n")
    assert kinds(result) == [ErrorKind.ODD_HEX]
    assert address_of(result, 3) == 2  # the bad BYTE would have taken 2 bytes


@pytest.mark.parametrize("directive", ["BASE    BUF", "NOBASE", "EQU     5", "ORG     100",
                                       "USE     DATA", "CSECT"])
def test_unsupported_directives_are_reported(directive):
    result = assemble(f"P       START   0\nX       {directive}\n        END\n")
    assert kinds(result) == [ErrorKind.UNSUPPORTED_DIRECTIVE]


def test_unknown_instruction():
    result = assemble("P       START   0\n        LDZ     5\n        +FOO    5\n        LDA     #1\n        END\n")
    assert kinds(result) == [ErrorKind.UNKNOWN_INSTRUCTION] * 2
    assert address_of(result, 4) == 7  # 3 + 4 bytes assumed for the unknown statements


def test_start_end_header_and_entry():
    result = assemble("""
        COPY    START   1000
                LDA     #1
        FIRST   LDA     #2
                END     FIRST
        """)
    assert records(result)[0] == "H COPY   001000 000006"
    assert records(result)[-1] == "E 001003"


def test_end_without_operand_uses_first_executable_instruction():
    result = assemble("""
        P       START   1000
        DATA    WORD    1
                LDA     DATA
                END
        """)
    assert result.entry_address == 0x1003   # not the START address


def test_program_name_padding():
    result = assemble("AB      START   0\n        FIX\n        END\n")
    assert records(result)[0] == "H AB     000000 000001"
    assert result.object_lines(spaced=False)[0] == "HAB    000000000001"
