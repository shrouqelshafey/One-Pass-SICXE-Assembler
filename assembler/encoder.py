"""
encoder.py - build the bytes of each instruction format (requirement R3).

Bit layouts (from the project PDF):

  Format 1:  opcode(8)                                   1 byte
  Format 2:  opcode(8) r1(4) r2(4)                       2 bytes
  Format 3:  opcode(6) n i x b p e  disp(12)             3 bytes
  Format 4:  opcode(6) n i x b p e=1 address(20)         4 bytes
  Format 5:  opcode(8) register(4) 0000  constant(8)     3 bytes   (ADDK, SUBK)
  Format 6:  opcode(6) 00  address(16)                   3 bytes   (&LDA ...)

Examples from TESTFW:
  LDA #5       -> 01 00 05     (opcode 00, n=0 i=1, disp 5)
  +STA RESULT  -> 0F 10 00 02  (opcode 0C + n=1 i=1, e=1, address 00002)
  ADDK X,5     -> F8 10 05
  &LDA RESULT  -> 00 00 02

Every function returns (bytes, relocation) where "relocation" is how many
hex digits at the END of the item hold an address the loader must fix:
  5 for a format 4 address, 4 for a format 6 address, 6 for a WORD address,
  0 for everything else (constants, format 1/2/3/5, dummy zeros).
"""

from .errors import BadStatement, ErrorKind

# How many hex digits of an address the loader must fix (used to build the mask)
RELOC_FORMAT4 = 5
RELOC_FORMAT6 = 4
RELOC_WORD = 6


def ni_bits(mode):
    """n and i bits. Format 3/4 never use n=i=0 (that combination means format 6)."""
    if mode == "immediate":   # #
        return 0, 1
    if mode == "indirect":    # @
        return 1, 0
    return 1, 1               # simple


def format1(opcode):
    return bytes([opcode]), 0


def format2(opcode, r1, r2):
    return bytes([opcode, (r1 << 4) | r2]), 0


def format5(opcode, register, constant):
    return bytes([opcode, register << 4, constant]), 0


def pc_relative(target_address, instruction_address):
    """Format 3 displacement: target - PC, where PC = address of the next instruction."""
    disp = target_address - (instruction_address + 3)
    if disp < -2048 or disp > 2047:
        raise BadStatement(ErrorKind.F3_RANGE, f"PC-relative displacement {disp} to "
                                               f"{target_address:06X} is outside -2048..2047",
                           f"{target_address:06X}")
    return disp


def format3(opcode, mode, indexed, address, what, value=0):
    """
    'what' says what goes in the 12-bit disp field:
      "dummy"   -> forward reference: zeros, with p = 1
      "address" -> a known label/literal address: PC-relative (p = 1)
      "number"  -> a constant (#5) or direct address: b = p = 0
      "none"    -> no operand (RSUB)
    BASE is not supported in this project, so b is always 0.
    """
    n, i = ni_bits(mode)
    x = 1 if indexed else 0
    p = 0
    disp = 0
    if what == "dummy":
        p = 1
    elif what == "address":
        p = 1
        disp = pc_relative(value, address)
    elif what == "number":
        if value > 0xFFF:
            raise BadStatement(ErrorKind.BAD_OPERAND, f"{value} does not fit 12 bits")
        disp = value
    disp = disp & 0xFFF                       # 12-bit two's complement for negative values
    byte1 = opcode | (n << 1) | i
    byte2 = (x << 7) | (p << 5) | (disp >> 8)  # x b p e  + top 4 bits of disp
    byte3 = disp & 0xFF
    return bytes([byte1, byte2, byte3]), 0


def format4(opcode, mode, indexed, what, value=0):
    """20-bit address, e = 1. Only a real label/literal address needs relocation."""
    n, i = ni_bits(mode)
    x = 1 if indexed else 0
    if what not in ("number", "address"):
        value = 0                             # dummy zeros or no operand
    if value > 0xFFFFF:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"address {value:X} does not fit 20 bits")
    byte1 = opcode | (n << 1) | i
    byte2 = (x << 7) | (1 << 4) | (value >> 16)   # x b p e=1 + top 4 bits of the address
    relocation = RELOC_FORMAT4 if what == "address" else 0
    return bytes([byte1, byte2, (value >> 8) & 0xFF, value & 0xFF]), relocation


def format6(opcode, what, value=0):
    """n = i = 0 and a 16-bit address (0000..FFFF)."""
    if what not in ("number", "address"):
        value = 0
    if value > 0xFFFF:
        raise BadStatement(ErrorKind.F6_ADDRESS, f"address {value:X} is above FFFF", f"{value:X}")
    relocation = RELOC_FORMAT6 if what == "address" else 0
    return bytes([opcode & 0xFC, value >> 8, value & 0xFF]), relocation


def memory_instruction(fmt, opcode, mode, indexed, address, what, value=0):
    """Encode a format 3, 4 or 6 instruction (used the first time AND for corrections)."""
    if fmt == 3:
        return format3(opcode, mode, indexed, address, what, value)
    if fmt == 4:
        return format4(opcode, mode, indexed, what, value)
    return format6(opcode, what, value)


def word(value):
    """WORD: 3 bytes, negative numbers in 24-bit two's complement."""
    return (value & 0xFFFFFF).to_bytes(3, "big")
