"""
encoder.py - build the bytes of each instruction format 

Bit layouts 

  Format 1:  opcode(8)                                   1 byte
  Format 2:  opcode(8) r1(4) r2(4)                       2 bytes
  Format 3:  opcode(6) n i x b p e  disp(12)             3 bytes
  Format 4:  opcode(6) n i x b p e=1 address(20)         4 bytes
  Format 5:  opcode(8) register(4) 0000  constant(8)     3 bytes   (ADDK, SUBK)
  Format 6:  opcode(6) 00  address(16)                   3 bytes   (&LDA ...)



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

# Determines the n and i bits based on the addressing mode.
def ni_bits(mode):
    """n and i bits. Format 3/4 never use n=i=0 (that combination means format 6)."""
    if mode == "immediate":   # #
        return 0, 1
    if mode == "indirect":    # @
        return 1, 0
    return 1, 1               # simple

# Encodes a Format 1 instruction into 1 byte.
def format1(opcode):
    return bytes([opcode]), 0

# Encodes a Format 2 instruction using the opcode and two register numbers.
def format2(opcode, r1, r2):
    return bytes([opcode, (r1 << 4) | r2]), 0

# Encodes a Format 5 instruction using the opcode, register, and constant.
def format5(opcode, register, constant):
    return bytes([opcode, register << 4, constant]), 0

# Calculates the PC-relative displacement and checks if it fits the allowed range
def pc_relative(target_address, instruction_address):
    disp = target_address - (instruction_address + 3)
    if disp < -2048 or disp > 2047:
        raise BadStatement(ErrorKind.F3_RANGE, f"PC-relative displacement {disp} to "
                                               f"{target_address:06X} is outside -2048..2047",
                           f"{target_address:06X}")
    return disp

# Encodes a Format 3 instruction by setting the addressing bits and 12-bit displacement.
def format3(opcode, mode, indexed, address, what, value=0):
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

# Encodes a Format 4 instruction using a 20-bit address and determines if relocation is needed.
def format4(opcode, mode, indexed, what, value=0):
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

# Encodes a Format 6 instruction using a 16-bit address and determines if relocation is needed.
def format6(opcode, what, value=0):
    """n = i = 0 and a 16-bit address (0000..FFFF)."""
    if what not in ("number", "address"):
        value = 0
    if value > 0xFFFF:
        raise BadStatement(ErrorKind.F6_ADDRESS, f"address {value:X} is above FFFF", f"{value:X}")
    relocation = RELOC_FORMAT6 if what == "address" else 0
    return bytes([opcode & 0xFC, value >> 8, value & 0xFF]), relocation

# Selects the correct encoding function for Format 3, 4, or 6.
def memory_instruction(fmt, opcode, mode, indexed, address, what, value=0):
    """Encode a format 3, 4 or 6 instruction (used the first time AND for corrections)."""
    if fmt == 3:
        return format3(opcode, mode, indexed, address, what, value)
    if fmt == 4:
        return format4(opcode, mode, indexed, what, value)
    return format6(opcode, what, value)

# Converts a WORD value into 3 bytes using 24-bit representation.
def word(value):
    return (value & 0xFFFFFF).to_bytes(3, "big")
