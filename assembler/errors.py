from dataclasses import dataclass


class ErrorKind: ## Stores the names of all possible errors the assembler can report.
# It does not detect errors; it only identifies their types.

    """The names of the error types we report """
    DUPLICATE_LABEL = "Duplicate label"  #A label must be unique.
    UNKNOWN_INSTRUCTION = "Unknown instruction" #not a recognized instruction
    UNSUPPORTED_DIRECTIVE = "Unsupported directive" #not one of the supported directives
    BAD_OPERAND = "Bad operand" # for example CLEAR result not register
    UNDEFINED_SYMBOL = "Undefined symbol at END" #An instruction uses a label that was never defined anywhere
    F3_RANGE = "Format 3 displacement out of range" #The target is too far away from the instruction
    F5_CONSTANT = "Format 5 constant error" # more than 255 or less than 0 for format 5 constant
    F5_REGISTER = "Format 5 register error" #he register written in a Format 5 instruction is invalid
    F6_ADDRESS = "Format 6 address above FFFF" #Format 6 supports addresses up to FFFF
    F6_INDEXED = "Indexed addressing (,X) in format 6" #Format 6 does not allow indexed addressing using ,X
    F6_IMMEDIATE = "Immediate addressing (#) in format 6" #Format 6 does not allow the immediate addressing prefix #
    F6_INDIRECT = "Indirect addressing (@) in format 6" #Format 6 does not allow the indirect addressing prefix @
    WRONG_PREFIX = "Wrong prefix" #The instruction has a prefix that does not match the format or instruction rules
    PREFIX_FORMAT1 = "Prefix on a format 1 instruction" #A Format 1 instruction cannot have a format prefix
    PREFIX_FORMAT2 = "Prefix on a format 2 instruction" #A Format 2 instruction cannot have a format prefix
    PREFIX_FORMAT5 = "Prefix on a format 5 instruction" #A Format 5 instruction cannot have a format prefix
    ODD_HEX = "Odd number of hex digits in X'...'" # maslan dy ghalat lazem even VALUE   BYTE X'123'
        
    SYNTAX = "Syntax error"


NO_CODE = "No object code generated; LOCCTR still advances."
NO_CORRECTION = "No correction record written; the dummy zeros stay."


@dataclass
class AsmError: #Stores all the information about one error
    line_no: int                  # line in the rearranged source
    kind: str                     # one of the ErrorKind names
    message: str                  # explanation 3n eh hasal ghalat
    item: str = ""                # the symbol / literal / instruction involved
    original_line_no: int = None  # Original line number before rearrangement
    detected_at: int = None       #  Line where the error was discovered
    warning: bool = False         # warnings do not count as errors
    effect: str = NO_CODE         # what happened to the object code,it says no object code is generated, but LOCCTR still advances.

    def text(self):
        """Converts the error information into one readable line for the console, ex 'ERROR line 7: Bad operand [A+1]: ...'"""
        where = f"line {self.line_no}"
        if self.original_line_no and self.original_line_no != self.line_no:
            where += f" (original line {self.original_line_no})"
        label = "WARNING" if self.warning else "ERROR"
        item = f" [{self.item}]" if self.item else ""
        return f"{label} {where}: {self.kind}{item}: {self.message}"


class BadStatement(Exception): #it allows the assembler to raise an error when a statement is incorrect
    """Raised while checking or encoding a line; the engine turns it into an AsmError."""

    def __init__(self, kind, message, item=""):
        super().__init__(message)
        self.kind = kind #Error type
        self.message = message #Explanation.
        self.item = item #The item causing the error

"""overall flow:
1. ErrorKind identifies the error type.
2. BadStatement raises the exception when an error is detected.
3. The engine catches it and creates an AsmError.
4. AsmError stores all the error information.
5. text() formats that information into a readable message. """
