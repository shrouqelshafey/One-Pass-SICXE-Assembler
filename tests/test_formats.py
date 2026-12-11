"""All six instruction formats (R3). Expected bytes are derived by hand:

format 3 : opcode(6) n i | x b p e | disp(12)
format 4 : opcode(6) n i | x b p e=1 | address(20)
format 5 : opcode(8) | reg(4) 0000 | constant(8)
format 6 : opcode(6) 00 | address(16)
"""

import pytest

from conftest import address_of, assemble, code_of, kinds, records

from assembler.errors import ErrorKind


def one(statement: str):
    """Assemble a single statement at address 000000 (line 2)."""
    result = assemble(f"P       START   0\n        {statement}\n        END\n")
    return code_of(result, 2), kinds(result), result


# ------------------------------------------------------------------------------ format 1

@pytest.mark.parametrize("stmt, expected", [("FIX", "C4"), ("FLOAT", "C0"), ("NORM", "C8")])
def test_format1(stmt, expected):
    code, errors, result = one(stmt)
    assert code == expected and errors == []
    assert result.program_length == 1


# ------------------------------------------------------------------------------ format 2

@pytest.mark.parametrize("stmt, expected", [
    ("ADDR    A,X", "9001"),     # A=0, X=1
    ("CLEAR   X", "B410"),
    ("COMPR   A,S", "A004"),     # S=4
    ("SHIFTL  T,4", "A453"),     # T=5, n-1=3
    ("SHIFTR  S,1", "A840"),
    ("SVC     5", "B050"),
    ("TIXR    T", "B850"),
    ("RMO     A,X", "AC01"),
    ("MULR    F,T", "9865"),     # F=6
])
def test_format2(stmt, expected):
    code, errors, _ = one(stmt)
    assert code == expected and errors == []


@pytest.mark.parametrize("stmt", ["ADDR    A", "CLEAR   Q", "CLEAR   X,A", "SHIFTL  T,17",
                                  "SVC     16", "RMO     A,Z"])
def test_format2_bad_operands(stmt):
    code, errors, result = one(stmt)
    assert code == "" and errors == [ErrorKind.BAD_OPERAND]
    assert result.program_length == 2  # LOCCTR still advanced by 2 (R8)


# ------------------------------------------------------------------------------ format 3

def test_format3_immediate_constant():
    # LDA=00, n=0 i=1 -> 01 ; xbpe=0000 ; disp=005
    assert one("LDA     #5")[0] == "010005"


def test_format3_rsub_has_n_and_i_set():
    assert one("RSUB")[0] == "4F0000"  # 4C + n i = 4F


def test_format3_direct_number():
    assert one("LDA     100")[0] == "030064"   # n=i=1, b=p=0, disp=100=064
    assert one("LDA     #4095")[0] == "010FFF"


def test_format3_number_too_large():
    code, errors, _ = one("LDA     #4096")
    assert code == "" and errors == [ErrorKind.BAD_OPERAND]


def test_format3_backward_negative_displacement_and_modes():
    result = assemble("""
        P       START   0
        TGT     WORD    1
                LDA     TGT
                LDA     #TGT
                J       @TGT
                STCH    TGT,X
                END
        """)
    # LDA TGT at 3: disp = 0 - 6 = -6 = FFA ; 03 (n=i=1), xbpe=0010 -> 032FFA
    assert code_of(result, 3) == "032FFA"
    # LDA #TGT at 6: n=0 i=1 -> 01 ; disp = 0 - 9 = -9 = FF7
    assert code_of(result, 4) == "012FF7"
    # J @TGT at 9: 3C + n=1 i=0 -> 3E ; disp = 0 - 12 = FF4
    assert code_of(result, 5) == "3E2FF4"
    # STCH TGT,X at C: 54+3=57 ; x=1 p=1 -> A ; disp = 0 - 15 = FF1
    assert code_of(result, 6) == "57AFF1"
    assert result.errors == []


def test_format3_positive_displacement_forward():
    result = assemble("""
        P       START   0
                LDA     TGT
                RESB    13
        TGT     WORD    7
                END
        """)
    assert code_of(result, 2) == "032000"           # dummy: p=1, disp 0
    # TGT at 3+13=16 (0x10); disp = 0x10 - 3 = 0x00D
    assert "T 000000 03 000 03200D" in records(result)


def test_format3_minimum_displacement():
    result = assemble("""
        P       START   0
        TGT     WORD    1
                RESB    2042
                LDA     TGT
                END
        """)
    assert address_of(result, 4) == 0x7FD
    assert code_of(result, 4) == "032800"   # disp = 0 - 0x800 = -2048 -> 800
    assert result.errors == []


def test_format3_below_minimum_is_error_without_code():
    result = assemble("""
        P       START   0
        TGT     WORD    1
                RESB    2043
                LDA     TGT
                END
        """)
    assert code_of(result, 4) == ""
    assert kinds(result) == [ErrorKind.F3_RANGE]
    assert result.errors[0].line_no == 4
    assert result.program_length == 3 + 2043 + 3


def test_format3_maximum_displacement_via_correction():
    result = assemble("""
        P       START   0
                LDA     TGT
                RESB    2047
        TGT     WORD    1
                END
        """)
    # TGT = 3 + 2047 = 0x802 ; disp = 0x802 - 3 = 0x7FF
    assert "T 000000 03 000 0327FF" in records(result)
    assert result.errors == []


def test_format3_correction_out_of_range():
    result = assemble("""
        P       START   0
                LDA     TGT
                RESB    2048
        TGT     WORD    1
                END
        """)
    assert kinds(result) == [ErrorKind.F3_RANGE]
    error = result.errors[0]
    assert error.line_no == 2 and error.detected_at == 4
    # only the original dummy-zero record exists; no correction was written
    assert [r for r in records(result) if r.startswith("T 000000")] == ["T 000000 03 000 032000"]


# ------------------------------------------------------------------------------ format 4

def test_format4_backward_symbol_has_final_address():
    result = assemble("""
        P       START   1000
        SUB     RSUB
                +JSUB   SUB
                END
        """)
    # 48+3=4B ; xbpe=0001 ; address 01000 -> 4B101000, mask 01F
    assert code_of(result, 3) == "4B101000"
    assert "T 001000 07 01F 4F0000 4B101000" in records(result)


def test_format4_immediate_constant_is_not_relocated():
    result = assemble("""
        P       START   0
                +LDT    #1000
                END
        """)
    # LDT=74 + i -> 75 ; 1 ; 1000 = 003E8
    assert records(result)[1] == "T 000000 04 000 751003E8"


def test_format4_indexed_and_immediate_label():
    result = assemble("""
        P       START   2000
        BUF     RESB    4
                +LDA    BUF,X
                +LDA    #BUF
                END
        """)
    # x=1 e=1 -> 9 ; 03 9 02000
    assert code_of(result, 3) == "03902000"
    # n=0 i=1 -> 01 ; e=1 ; address 02000, final address -> mask 01F
    assert code_of(result, 4) == "01102000"
    assert records(result)[1:3] == ["T 002004 04 01F 03902000", "T 002008 04 01F 01102000"]


def test_format4_forward_reference_dummy_then_correction():
    result = assemble("""
        P       START   0
                +STA    FWD
        FWD     RESW    1
                END
        """)
    assert code_of(result, 2) == "0F100000"
    assert records(result)[1:3] == ["T 000000 04 000 0F100000", "T 000000 04 01F 0F100004"]


# ------------------------------------------------------------------------------ format 5

@pytest.mark.parametrize("register, nibble", [("A", "0"), ("X", "1"), ("L", "2"),
                                              ("B", "3"), ("S", "4"), ("T", "5")])
def test_format5_every_register(register, nibble):
    assert one(f"ADDK    {register},7")[0] == f"F8{nibble}007"


def test_format5_specification_example():
    assert one("ADDK    X,5")[0] == "F81005"


def test_format5_constant_limits():
    assert one("SUBK    A,0")[0] == "F90000"
    assert one("SUBK    T,255")[0] == "F950FF"


@pytest.mark.parametrize("stmt, kind", [
    ("ADDK    A,256", ErrorKind.F5_CONSTANT),
    ("ADDK    A,-1", ErrorKind.F5_CONSTANT),
    ("ADDK    A,ABC", ErrorKind.F5_CONSTANT),
    ("ADDK    F,1", ErrorKind.F5_REGISTER),
    ("ADDK    PC,1", ErrorKind.F5_REGISTER),
    ("ADDK    SW,1", ErrorKind.F5_REGISTER),
    ("ADDK    Q,1", ErrorKind.F5_REGISTER),
    ("ADDK    A", ErrorKind.BAD_OPERAND),
    ("ADDK    A,1,2", ErrorKind.BAD_OPERAND),
    ("+ADDK   A,1", ErrorKind.PREFIX_FORMAT5),
    ("&SUBK   A,1", ErrorKind.PREFIX_FORMAT5),
])
def test_format5_errors_generate_no_code(stmt, kind):
    code, errors, result = one(stmt)
    assert code == "" and errors == [kind]
    assert result.program_length == 3


def test_format5_is_not_relocated():
    result = assemble("P       START   0\n        ADDK    X,5\n        ADDK    A,1\n        END\n")
    assert records(result)[1] == "T 000000 06 000 F81005 F80001"


# ------------------------------------------------------------------------------ format 6

def test_format6_specification_example():
    result = assemble("""
        P       START   1000
        RESULT  RESW    1
                &LDA    RESULT
                END
        """)
    assert code_of(result, 3) == "001000"
    assert records(result)[1] == "T 001003 03 00F 001000"


def test_format6_address_zero_and_ffff():
    result = assemble("""
        P       START   0
        ZERO    WORD    1
                &STA    ZERO
                END
        """)
    assert code_of(result, 3) == "0C0000"
    result = assemble("""
        P       START   FFFC
                RESB    3
        TOP     RESB    1
                &LDA    TOP
                END
        """)
    assert code_of(result, 4) == "00FFFF"
    assert records(result)[1] == "T 010000 03 00F 00FFFF"


def test_format6_numeric_address_is_constant():
    assert one("&LDA    65535")[0] == "00FFFF"
    code, errors, _ = one("&LDA    65536")
    assert code == "" and errors == [ErrorKind.F6_ADDRESS]


def test_format6_symbol_above_ffff():
    result = assemble("""
        P       START   FFFC
                RESB    4
        HIGH    RESB    1
                &LDA    HIGH
                END
        """)
    assert code_of(result, 4) == "" and kinds(result) == [ErrorKind.F6_ADDRESS]


@pytest.mark.parametrize("stmt, kind", [
    ("&LDA    BUF,X", ErrorKind.F6_INDEXED),
    ("&LDA    #5", ErrorKind.F6_IMMEDIATE),
    ("&LDA    #BUF", ErrorKind.F6_IMMEDIATE),
    ("&LDA    @BUF", ErrorKind.F6_INDIRECT),
    ("$LDA    BUF", ErrorKind.WRONG_PREFIX),
    ("&+LDA   BUF", ErrorKind.WRONG_PREFIX),
    ("&FIX", ErrorKind.PREFIX_FORMAT1),
    ("+FIX", ErrorKind.PREFIX_FORMAT1),
    ("&CLEAR  X", ErrorKind.PREFIX_FORMAT2),
    ("+ADDR   A,X", ErrorKind.PREFIX_FORMAT2),
])
def test_format6_and_prefix_errors(stmt, kind):
    result = assemble(f"P       START   0\nBUF     RESW    1\n        {stmt}\n        END\n")
    assert code_of(result, 3) == "" and kinds(result) == [kind]


def test_format6_forward_reference_and_correction_mask_00f():
    result = assemble("""
        P       START   0
                &LDA    FWD
                RESB    13
        FWD     WORD    0
                END
        """)
    assert code_of(result, 2) == "000000"
    assert "T 000000 03 00F 000010" in records(result)


def test_format6_correction_above_ffff_is_error():
    result = assemble("""
        P       START   FFF0
                &LDA    FAR
                RESB    20
        FAR     WORD    0
                END
        """)
    assert kinds(result) == [ErrorKind.F6_ADDRESS]
    assert result.errors[0].line_no == 2
    assert not any(r.startswith("T 00FFF0 03 00F") for r in records(result))


def test_formats_3_and_4_never_use_n_i_00():
    result = assemble("""
        P       START   0
        A1      WORD    1
                LDA     A1
                +LDA    A1
                LDA     #A1
                +LDA    @A1
                LDA     FWD
                +LDA    FWD
        FWD     WORD    2
                END
        """)
    for line_no in (3, 4, 5, 6, 7, 8):
        first_byte = int(code_of(result, line_no)[:2], 16)
        assert first_byte & 0b11 != 0
