"""
statement.py - look at one parsed line and decide:
    * what it is (instruction / directive / unknown)
    * its FORMAT (1 to 6) and its SIZE in bytes
    * any error we can see from the line alone (bad prefix, bad operand, ...)

Errors that need addresses (format 3 out of range, undefined symbols) are found
later by the engine. This file is used by BOTH the rearrangement (R1) and the
engine, so the two always agree on the size of every statement.

Important rule (R8): even when a line has an error we still compute its size,
because LOCCTR must move forward by the size the line WOULD have had.

How the format is chosen:
    ADDK / SUBK                 -> format 5 (no prefix allowed)
    FIX, FLOAT, ... (format 1)  -> format 1 (no prefix allowed)
    CLEAR, ADDR, ... (format 2) -> format 2 (no prefix allowed)
    memory instructions (LDA...)-> format 3,  "+LDA" -> format 4,  "&LDA" -> format 6
"""

import re
from dataclasses import dataclass

from .errors import BadStatement, ErrorKind
from .optab import DIRECTIVES, FORMAT5_REGISTERS, OPTAB, REGISTERS, UNSUPPORTED_DIRECTIVES

SIZE_OF_FORMAT = {1: 1, 2: 2, 3: 3, 4: 4, 5: 3, 6: 3}

SYMBOL = re.compile(r"[A-Za-z][A-Za-z0-9_]*$")   # a valid label / symbol name
NUMBER = re.compile(r"[0-9]+$")                   # an unsigned decimal number
SIGNED_NUMBER = re.compile(r"[+-]?[0-9]+$")


@dataclass
class Statement:
    line: object                # the parser.Line
    kind: str                   # "none" (comment/blank), "instruction", "directive", "unknown"
    size: int = 0
    fmt: int = None             # 1..6 for instructions
    label: str = None
    opcode: int = None
    operands: str = None        # operand shape from OPTAB ("M", "R1R2", "NONE", ...)
    # --- operand of a memory instruction (formats 3, 4, 6) ---
    mode: str = "simple"        # "simple", "immediate" (#) or "indirect" (@)
    indexed: bool = False       # ",X"
    target_type: str = "none"   # "none", "symbol", "number" or "literal"
    target: object = None       # the symbol name, the number, or the literal text
    literal_bytes: bytes = None
    # --- formats 2 and 5 ---
    r1: int = 0
    r2: int = 0
    constant: int = 0
    # --- directives ---
    directive: str = None
    data: bytes = None          # BYTE
    word_value: int = None      # WORD 5
    word_symbol: str = None     # WORD LABEL
    start_address: int = None   # START
    end_symbol: str = None      # END FIRST
    # --- the error found on this line (if any) ---
    error: BadStatement = None

    def is_variable(self):
        """R1: a variable is a LABELED RESW, RESB, BYTE, or WORD with a decimal number."""
        if not self.label or self.kind != "directive":
            return False
        if self.directive in ("RESW", "RESB", "BYTE"):
            return True
        return self.directive == "WORD" and self.word_value is not None


def analyze(line):
    """Return a Statement describing the line."""
    if not line.is_statement:
        return Statement(line, "none")

    st = Statement(line, "unknown")
    if line.label:
        if not SYMBOL.match(line.label):
            st.error = BadStatement(ErrorKind.SYNTAX, f"'{line.label}' is not a valid label", line.label)
            return st
        st.label = line.label.upper()

    op = line.op
    try:
        if not op:
            if line.label:
                raise BadStatement(ErrorKind.SYNTAX, "label without an operation", line.label)
            raise BadStatement(ErrorKind.SYNTAX, f"missing operation after '{line.prefix}'", line.prefix)
        if op in OPTAB:
            check_instruction(st, line)
        elif op in DIRECTIVES:
            check_directive(st, line)
        elif op in UNSUPPORTED_DIRECTIVES:
            raise BadStatement(ErrorKind.UNSUPPORTED_DIRECTIVE, f"{op} is not supported by this assembler", op)
        else:
            # Unknown instruction: guess its size (4 with '+', else 3) so LOCCTR keeps going
            st.size = 4 if "+" in line.prefix else 3
            raise BadStatement(ErrorKind.UNKNOWN_INSTRUCTION, f"'{line.op_text}' is not in the opcode table",
                               line.op_text)
    except BadStatement as error:
        st.error = error
    return st


# ======================================================================== instructions

def check_instruction(st, line):
    info = OPTAB[line.op]
    st.kind = "instruction"
    st.opcode = info["opcode"]
    st.operands = info["operands"]
    family = info["format"]

    # Formats 1, 2 and 5 have a fixed format: any prefix is an error
    if family in ("1", "2", "5"):
        st.fmt = int(family)
        st.size = SIZE_OF_FORMAT[st.fmt]
        if line.prefix:
            kinds = {"1": ErrorKind.PREFIX_FORMAT1, "2": ErrorKind.PREFIX_FORMAT2, "5": ErrorKind.PREFIX_FORMAT5}
            raise BadStatement(kinds[family], f"format {family} instruction {line.op} cannot have "
                                              f"the prefix '{line.prefix}'", line.op_text)
        if st.fmt == 2:
            check_format2(st, line)
        elif st.fmt == 5:
            check_format5(st, line)
        return

    # Memory instruction: the prefix decides the format
    if line.prefix == "":
        st.fmt = 3
    elif line.prefix == "+":
        st.fmt = 4
    elif line.prefix == "&":
        st.fmt = 6
    else:
        st.fmt, st.size = 3, 3
        raise BadStatement(ErrorKind.WRONG_PREFIX, f"'{line.prefix}' is not a valid prefix "
                                                   f"(use + for format 4 or & for format 6)", line.op_text)
    st.size = SIZE_OF_FORMAT[st.fmt]
    check_memory_operand(st, line)


def register(name):
    if name.upper() not in REGISTERS:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"'{name}' is not a register", name)
    return REGISTERS[name.upper()]


def decimal(text, what, kind=ErrorKind.BAD_OPERAND):
    if not SIGNED_NUMBER.match(text.strip()):
        raise BadStatement(kind, f"{what} '{text}' is not a decimal number", text)
    return int(text)


def operand_list(text):
    """'A,X' -> ['A', 'X']"""
    if not text or not text.strip():
        return []
    return [part.strip() for part in text.split(",")]


def check_format2(st, line):
    """Format 2: opcode (8) | r1 (4) | r2 (4).  Examples: CLEAR X, ADDR A,S, SHIFTL T,4, SVC 5"""
    parts = operand_list(line.operand)
    shape = st.operands
    needed = 2 if shape in ("R1R2", "R1N") else 1
    if len(parts) != needed:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"{line.op} needs {needed} operand(s), "
                                                  f"got '{line.operand or ''}'", line.op)
    if shape == "R1R2":                       # ADDR A,X
        st.r1, st.r2 = register(parts[0]), register(parts[1])
    elif shape == "R1":                       # CLEAR X
        st.r1 = register(parts[0])
    elif shape == "R1N":                      # SHIFTL T,4  (n is stored as n-1)
        count = decimal(parts[1], "shift count")
        if not 1 <= count <= 16:
            raise BadStatement(ErrorKind.BAD_OPERAND, f"shift count {count} not in 1..16", parts[1])
        st.r1, st.r2 = register(parts[0]), count - 1
    else:                                     # SVC n  (n in 0..15)
        n = decimal(parts[0], "SVC number")
        if not 0 <= n <= 15:
            raise BadStatement(ErrorKind.BAD_OPERAND, f"SVC number {n} not in 0..15", parts[0])
        st.r1 = n


def check_format5(st, line):
    """Format 5 (ADDK / SUBK): register must be A,X,L,B,S,T and the constant 0..255."""
    parts = operand_list(line.operand)
    if len(parts) != 2:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"format 5 needs 'register,constant', "
                                                  f"got '{line.operand or ''}'", line.operand or "")
    reg = parts[0].upper()
    if reg not in FORMAT5_REGISTERS:
        raise BadStatement(ErrorKind.F5_REGISTER, f"register '{parts[0]}' is not allowed in format 5 "
                                                  f"(allowed: A, X, L, B, S, T)", parts[0])
    value = decimal(parts[1], "format 5 constant", ErrorKind.F5_CONSTANT)
    if not 0 <= value <= 255:
        raise BadStatement(ErrorKind.F5_CONSTANT, f"constant {value} is outside 0..255", parts[1])
    st.r1 = REGISTERS[reg]
    st.constant = value


def check_memory_operand(st, line):
    """Read the operand of a format 3/4/6 instruction: #, @, ,X, symbol, number or literal."""
    if st.operands == "NONE":        # RSUB has no operand
        return
    text = line.operand
    if not text:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"{line.op} needs an operand", line.op)

    # 1) addressing mode: #  (immediate)  or  @  (indirect)
    body = text
    if body.startswith("#"):
        st.mode, body = "immediate", body[1:]
    elif body.startswith("@"):
        st.mode, body = "indirect", body[1:]

    # 2) indexed: ends with ",X" (but not inside a quoted literal)
    if body.upper().endswith(",X") and body[:-2].count("'") % 2 == 0:
        st.indexed, body = True, body[:-2]
    if not body:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"missing address in operand '{text}'", text)

    # 3) what does it point to?
    if body.startswith("="):                       # a literal  =C'EOF'  or  =X'05'
        if st.mode != "simple":
            raise BadStatement(ErrorKind.BAD_OPERAND, f"a literal cannot be combined with {text[0]}", text)
        st.target_type, st.target = "literal", body
        st.literal_bytes = constant_bytes(body[1:])
    elif NUMBER.match(body):                       # a number   #5  or  100
        st.target_type, st.target = "number", int(body)
    elif SYMBOL.match(body):                       # a label    RESULT
        st.target_type, st.target = "symbol", body.upper()
    elif any(sign in body for sign in "+-*/"):
        raise BadStatement(ErrorKind.BAD_OPERAND, f"expressions are not supported ('{body}')", text)
    else:
        raise BadStatement(ErrorKind.BAD_OPERAND, f"'{body}' is not a valid symbol or number", text)

    # 4) rules for each format
    if st.fmt == 6:
        # format 6 has no x bit and n = i = 0, so ,X  #  @  are all errors
        if st.mode == "immediate":
            raise BadStatement(ErrorKind.F6_IMMEDIATE, "format 6 has no immediate addressing (#)", text)
        if st.mode == "indirect":
            raise BadStatement(ErrorKind.F6_INDIRECT, "format 6 has no indirect addressing (@)", text)
        if st.indexed:
            raise BadStatement(ErrorKind.F6_INDEXED, "format 6 has no x bit, so ,X is not allowed", text)
        if st.target_type == "number" and st.target > 0xFFFF:
            raise BadStatement(ErrorKind.F6_ADDRESS, f"address {st.target:X} is above FFFF", text)
        return
    if st.indexed and st.mode != "simple":
        raise BadStatement(ErrorKind.BAD_OPERAND, "indexed addressing cannot be combined with # or @", text)
    if st.target_type == "number":
        limit = 0xFFF if st.fmt == 3 else 0xFFFFF   # 12-bit disp field / 20-bit address field
        if st.target > limit:
            raise BadStatement(ErrorKind.BAD_OPERAND, f"value {st.target} does not fit the format {st.fmt} "
                                                      f"{'12-bit' if st.fmt == 3 else '20-bit'} field", text)


# ========================================================================= directives

def check_directive(st, line):
    name = line.op
    text = (line.operand or "").strip()
    st.kind = "directive"
    st.directive = name

    # size first (needed even if the operand is wrong)
    if name == "WORD":
        st.size = 3
    elif name == "BYTE":
        st.size = constant_size(text)
    elif name in ("RESW", "RESB") and NUMBER.match(text):
        st.size = int(text) * (3 if name == "RESW" else 1)

    if line.prefix:
        raise BadStatement(ErrorKind.WRONG_PREFIX, f"directive {name} cannot have the prefix "
                                                   f"'{line.prefix}'", line.op_text)
    if name == "START":
        try:
            st.start_address = int(text, 16) if text else 0
        except ValueError:
            raise BadStatement(ErrorKind.BAD_OPERAND, f"START operand '{text}' is not a hexadecimal "
                                                      f"address", text)
    elif name == "END":
        if text:
            if not SYMBOL.match(text):
                raise BadStatement(ErrorKind.BAD_OPERAND, f"END operand '{text}' is not a symbol", text)
            st.end_symbol = text.upper()
    elif name in ("RESW", "RESB"):
        if not NUMBER.match(text):
            raise BadStatement(ErrorKind.BAD_OPERAND, f"{name} needs a non-negative decimal count, "
                                                      f"got '{text}'", text)
    elif name == "WORD":
        if not text:
            raise BadStatement(ErrorKind.BAD_OPERAND, "WORD needs an operand", name)
        if SYMBOL.match(text):
            st.word_symbol = text.upper()          # WORD RESULT (an address)
        else:
            value = decimal(text, "WORD operand")  # WORD 5
            if not -(1 << 23) <= value <= (1 << 24) - 1:
                raise BadStatement(ErrorKind.BAD_OPERAND, f"WORD value {value} does not fit 24 bits", text)
            st.word_value = value
    elif name == "BYTE":
        if not text:
            raise BadStatement(ErrorKind.BAD_OPERAND, "BYTE needs a C'...' or X'...' operand", name)
        st.data = constant_bytes(text)
    # LTORG has no operand


# ========================================================================== constants

def split_constant(text):
    """C'EOF' -> ('C', 'EOF')    X'F1' -> ('X', 'F1')"""
    if len(text) < 3 or text[1] != "'" or not text.endswith("'") or text[0].upper() not in "CX":
        raise BadStatement(ErrorKind.BAD_OPERAND, f"'{text}' is not a C'...' or X'...' constant", text)
    return text[0].upper(), text[2:-1]


def constant_bytes(text):
    """The bytes of a BYTE operand or a literal: C'EOF' -> 45 4F 46,  X'F1' -> F1."""
    kind, body = split_constant(text)
    if kind == "C":
        if not body:
            raise BadStatement(ErrorKind.BAD_OPERAND, "empty character constant", text)
        if not body.isascii():
            raise BadStatement(ErrorKind.BAD_OPERAND, "character constant must be ASCII", text)
        return body.encode("ascii")
    if not body or any(ch not in "0123456789abcdefABCDEF" for ch in body):
        raise BadStatement(ErrorKind.BAD_OPERAND, f"'{body}' is not a valid hexadecimal constant", text)
    if len(body) % 2 == 1:
        raise BadStatement(ErrorKind.ODD_HEX, f"X'{body}' has {len(body)} hex digits (must be even)", text)
    return bytes.fromhex(body)


def constant_size(text):
    """Size in bytes, even for a wrong constant (X'ABC' would take 2 bytes)."""
    try:
        kind, body = split_constant(text)
    except BadStatement:
        return 0
    return len(body) if kind == "C" else (len(body) + 1) // 2
