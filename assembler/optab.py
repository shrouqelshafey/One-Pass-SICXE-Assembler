"""
It reads the instructions from opcodes.txt and stores them in a Python dictionary called OPTAB, 
so that other parts of the assembler can easily access each instruction's opcode, format, and operand type.

The instructions are listed in opcodes.txt so we can change
the table without touching the code. 

After loading, OPTAB looks like this:
    OPTAB["LDA"]  = {"opcode": 0x00, "format": "34", "operands": "M"}
    OPTAB["ADDK"] = {"opcode": 0xF8, "format": "5",  "operands": "RK"}

"""
import os
# SIC/XE register numbers (that are used in format 2 and format 5)
REGISTERS = {"A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6, "PC": 8, "SW": 9}

# Format 5 only accepts these registers
FORMAT5_REGISTERS = ["A", "X", "L", "B", "S", "T"]

# Directives this assembler supports, and the ones our project does NOT support
DIRECTIVES = ["START", "END", "LTORG", "RESW", "RESB", "WORD", "BYTE"]
UNSUPPORTED_DIRECTIVES = ["BASE", "NOBASE", "EQU", "ORG", "USE", "CSECT", "EXTDEF", "EXTREF"]


#finds the location of opcodes.txt and puts it in the same folder as optab.py
OPCODE_FILE = os.path.join(os.path.dirname(__file__), "opcodes.txt")

# Read opcodes.txt and convert its contents into a dictionary.
def load_optab(path=OPCODE_FILE):
    """Read opcodes.txt into a dictionary (lines starting with # are comments)."""
    table = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#")[0].strip() #remove comments and whitespace
            if not line: #skip empty lines
                continue
            mnemonic, opcode, fmt, operands = line.split() #split the line into its components
            table[mnemonic.upper()] = {"opcode": int(opcode, 16), "format": fmt, "operands": operands}
    return table


OPTAB = load_optab()


def is_keyword(word):# check if a word is an instruction or a directive
    word = word.upper()
    return word in OPTAB or word in DIRECTIVES or word in UNSUPPORTED_DIRECTIVES
