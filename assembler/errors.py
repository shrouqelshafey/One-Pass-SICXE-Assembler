"""
errors.py - the errors our assembler can report (requirement R8).

Every error remembers the line it happened on so we can print it on the
console and show it in the GUI. Rule from the project PDF: a line with an
error produces NO object code, but LOCCTR still moves forward by the size
the line would have had, so the addresses after it stay correct.
"""

from dataclasses import dataclass


class ErrorKind:
    """The names of the error types we report (just text constants)."""
    DUPLICATE_LABEL = "Duplicate label"
    UNKNOWN_INSTRUCTION = "Unknown instruction"
    UNSUPPORTED_DIRECTIVE = "Unsupported directive"
    BAD_OPERAND = "Bad operand"
    UNDEFINED_SYMBOL = "Undefined symbol at END"
    F3_RANGE = "Format 3 displacement out of range"
    F5_CONSTANT = "Format 5 constant error"
    F5_REGISTER = "Format 5 register error"
    F6_ADDRESS = "Format 6 address above FFFF"
    F6_INDEXED = "Indexed addressing (,X) in format 6"
    F6_IMMEDIATE = "Immediate addressing (#) in format 6"
    F6_INDIRECT = "Indirect addressing (@) in format 6"
    WRONG_PREFIX = "Wrong prefix"
    PREFIX_FORMAT1 = "Prefix on a format 1 instruction"
    PREFIX_FORMAT2 = "Prefix on a format 2 instruction"
    PREFIX_FORMAT5 = "Prefix on a format 5 instruction"
    ODD_HEX = "Odd number of hex digits in X'...'"
    SYNTAX = "Syntax error"


NO_CODE = "No object code generated; LOCCTR still advances."
NO_CORRECTION = "No correction record written; the dummy zeros stay."


@dataclass
class AsmError:
    line_no: int                  # line in the rearranged source
    kind: str                     # one of the ErrorKind names
    message: str                  # what went wrong, in words
    item: str = ""                # the symbol / literal / mnemonic involved
    original_line_no: int = None  # line in the original source (before R1)
    detected_at: int = None       # set when found later (e.g. undefined symbol found at END)
    warning: bool = False         # warnings do not count as errors
    effect: str = NO_CODE         # what happened to the object code

    def text(self):
        """One line for the console, e.g. 'ERROR line 7: Bad operand [A+1]: ...'"""
        where = f"line {self.line_no}"
        if self.original_line_no and self.original_line_no != self.line_no:
            where += f" (original line {self.original_line_no})"
        label = "WARNING" if self.warning else "ERROR"
        item = f" [{self.item}]" if self.item else ""
        return f"{label} {where}: {self.kind}{item}: {self.message}"


class BadStatement(Exception):
    """Raised while checking or encoding a line; the engine turns it into an AsmError."""

    def __init__(self, kind, message, item=""):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.item = item
