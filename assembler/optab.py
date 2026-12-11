"""
optab.py - the opcode table (OPTAB) and the register numbers.

The instructions are listed in opcodes.txt (one per line) so we can change
the table without touching the code. We keep the standard SIC/XE
instructions without SIO, HIO and TIO, and add ADDK and SUBK (format 5).

After loading, OPTAB looks like this:
    OPTAB["LDA"]  = {"opcode": 0x00, "format": "34", "operands": "M"}
    OPTAB["ADDK"] = {"opcode": 0xF8, "format": "5",  "operands": "RK"}

"format" means:
    "1"  -> format 1 only
    "2"  -> format 2 only
    "34" -> a memory instruction: format 3, or format 4 with '+', or format 6 with '&'
    "5"  -> format 5 (ADDK / SUBK)
"""

import os

# SIC/XE register numbers (used in format 2 and format 5)
REGISTERS = {"A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6, "PC": 8, "SW": 9}

# Format 5 only accepts these registers
FORMAT5_REGISTERS = ["A", "X", "L", "B", "S", "T"]

# Directives this assembler supports, and the ones the project says NOT to support
DIRECTIVES = ["START", "END", "LTORG", "RESW", "RESB", "WORD", "BYTE"]
UNSUPPORTED_DIRECTIVES = ["BASE", "NOBASE", "EQU", "ORG", "USE", "CSECT", "EXTDEF", "EXTREF"]

OPCODE_FILE = os.path.join(os.path.dirname(__file__), "opcodes.txt")


def load_optab(path=OPCODE_FILE):
    """Read opcodes.txt into a dictionary (lines starting with # are comments)."""
    table = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#")[0].strip()
            if not line:
                continue
            mnemonic, opcode, fmt, operands = line.split()
            table[mnemonic.upper()] = {"opcode": int(opcode, 16), "format": fmt, "operands": operands}
    return table


OPTAB = load_optab()


def is_keyword(word):
    """True if the word is an instruction or a directive (used by the parser)."""
    word = word.upper()
    return word in OPTAB or word in DIRECTIVES or word in UNSUPPORTED_DIRECTIVES
