"""
parser.py - split one source line into its fields.

A SIC/XE line looks like this (fields separated by spaces or tabs):

    LABEL   OPERATION   OPERAND     comment
    FIRST   LDA         #5
            +STA        RESULT      (no label: the line starts with a space)
    . a full comment line starts with a dot

Rules we follow:
  - a label starts in column 1, so a line that starts with a blank has no label
  - text inside quotes stays together:  C'HELLO WORLD'  is one operand
  - "BUFFER, X" is joined into "BUFFER,X"
  - RSUB, LTORG and format 1 instructions take no operand, so anything after
    them is a comment
"""

from dataclasses import dataclass

from .optab import OPTAB, is_keyword

PREFIXES = "+&#@$*%!^~"   # characters that can appear before an operation


@dataclass
class Line:
    line_no: int              # line number in the file being read
    raw: str                  # the line exactly as written
    label: str = None
    prefix: str = ""          # "+" for format 4, "&" for format 6 (anything else is an error)
    op: str = None            # operation in upper case, without the prefix
    operand: str = None
    comment: str = ""
    is_comment: bool = False  # the whole line is a comment
    is_blank: bool = False
    origin_line_no: int = None  # line number in the ORIGINAL source (set after R1)

    @property
    def is_statement(self):
        return not (self.is_comment or self.is_blank)

    @property
    def op_text(self):
        """The operation as written, with its prefix, e.g. '+STA'."""
        return self.prefix + (self.op or "")

    def short_text(self):
        """The statement with single spaces, e.g. 'FIRST LDA #5' (used in messages)."""
        if not self.is_statement:
            return self.raw.strip()
        parts = [self.label, self.op_text, self.operand]
        return " ".join(p for p in parts if p)


def split_words(text):
    """Split on spaces/tabs but keep quoted text together. Returns (word, start_column) pairs."""
    words = []
    i = 0
    while i < len(text):
        if text[i] in " \t":
            i += 1
            continue
        start = i
        in_quotes = False
        while i < len(text) and (in_quotes or text[i] not in " \t"):
            if text[i] == "'":
                in_quotes = not in_quotes
            i += 1
        words.append((text[start:i], start))
    return words


def split_prefix(word):
    """'+LDA' -> ('+', 'LDA')"""
    i = 0
    while i < len(word) and word[i] in PREFIXES:
        i += 1
    return word[:i], word[i:]


def takes_operand(op):
    """Does this operation have an operand? (END's operand is optional.)"""
    if op in OPTAB:
        return OPTAB[op]["operands"] != "NONE"
    return op != "LTORG"


def parse_line(line_no, text):
    text = text.rstrip("\r\n")
    stripped = text.strip()

    # Empty line or comment line
    if not stripped:
        return Line(line_no, text, is_blank=True)
    if stripped.startswith("."):
        return Line(line_no, text, comment=stripped, is_comment=True)

    words = split_words(text)

    # Does the line have a label? Yes if it starts in column 1 ...
    has_label = text[0] not in " \t"
    # ... unless the first word is clearly the operation (e.g. "RSUB" typed in column 1).
    if has_label and is_keyword(split_prefix(words[0][0])[1]):
        if len(words) == 1 or not is_keyword(split_prefix(words[1][0])[1]):
            has_label = False

    label = words[0][0] if has_label else None
    rest = words[1:] if has_label else words
    if not rest:
        return Line(line_no, text, label=label)   # a label alone: reported later

    prefix, op = split_prefix(rest[0][0])
    op = op.upper()

    # The operand is the next word (if the operation takes one)
    operand = None
    next_word = 1
    if len(rest) > 1 and not rest[1][0].startswith(".") and takes_operand(op):
        operand = rest[1][0]
        next_word = 2
        # join "BUFFER, X" or "BUFFER ,X" into one operand
        while next_word < len(rest) and (operand.endswith(",") or rest[next_word][0].startswith(",")):
            operand += rest[next_word][0]
            next_word += 1

    # Whatever is left is the comment
    comment = text[rest[next_word][1]:].strip() if next_word < len(rest) else ""
    return Line(line_no, text, label=label, prefix=prefix, op=op, operand=operand, comment=comment)


def parse_source(text):
    return [parse_line(n, t) for n, t in enumerate(text.splitlines(), start=1)]
