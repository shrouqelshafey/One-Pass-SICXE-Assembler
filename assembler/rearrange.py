"""
rearrange.py - requirement R1: rearrange the source BEFORE assembling it.

Goal: move the variable definitions to the top (just after START), so most
uses of a variable come AFTER its definition and fewer forward references
are needed.

Rules from the project PDF:
  1. START stays first, END stays last. Instructions and LTORG keep their order.
  2. A VARIABLE is a labeled RESW, RESB, BYTE, or WORD with a decimal number.
     Variables move to just after START, keeping their original order.
     - A WORD whose operand is a label (PTR WORD RESULT) is NOT moved.
     - Unlabeled data stays where it is.
  3. A variable is moved ONLY if no format 3 instruction breaks: an instruction
     whose PC-relative displacement was inside -2048..2047 before the move
     must still be inside it after the move. We never change an instruction
     to format 4 to make a move work.

How we check rule 3, for each variable (in the original order):
  a) make the new order: START, the variables already accepted, THIS variable,
     then everything else in the original order
  b) compute every address in that new order (compute_layout, below)
  c) check all format 3 instructions that worked before: if one no longer
     fits, the variable stays and we remember which instruction stopped it.
We check ALL format 3 instructions, not only the ones using this variable,
because moving one variable also shifts code away from variables that were
already moved to the top.
"""

from dataclasses import dataclass, field, replace

from .parser import parse_source
from .statement import analyze

DATA_DIRECTIVES = ("RESW", "RESB", "WORD", "BYTE")


# ======================================================================== addresses

@dataclass
class Reference:
    """A format 3 (or format 6) instruction that uses a label or a literal."""
    line_no: int          # original line number (identifies the instruction)
    text: str
    fmt: int
    target: str
    is_literal: bool


@dataclass
class Layout:
    """All addresses for one order of the statements."""
    line_address: dict = field(default_factory=dict)      # original line number -> address
    symbol_address: dict = field(default_factory=dict)    # label -> address
    literal_address: dict = field(default_factory=dict)   # literal text -> address
    references: list = field(default_factory=list)

    def target_address(self, ref):
        table = self.literal_address if ref.is_literal else self.symbol_address
        return table.get(ref.target)

    def displacement(self, ref):
        target = self.target_address(ref)
        if target is None:
            return None
        return target - (self.line_address[ref.line_no] + 3)   # target - PC

    def works(self, ref):
        """Can this instruction be assembled with these addresses? (None = target unknown)"""
        if ref.fmt == 3:
            disp = self.displacement(ref)
            return None if disp is None else -2048 <= disp <= 2047
        target = self.target_address(ref)
        return None if target is None else target <= 0xFFFF


def compute_layout(statements):
    """Walk the statements like LOCCTR does, without producing any code.
    It uses the same sizes as the engine (statement.py) and places literal
    pools at LTORG / END exactly like the engine."""
    layout = Layout()
    locctr = 0
    started = False
    waiting_literals = []        # literals waiting for the next pool: (text, size)

    for st in statements:
        if st.kind == "none":
            continue
        key = st.line.line_no
        if st.directive == "START" and not started:
            started = True
            locctr = st.start_address or 0
            layout.line_address[key] = locctr
            continue
        started = True
        layout.line_address[key] = locctr

        if st.label and st.directive != "END":
            if st.label in layout.symbol_address:   # duplicate label: the engine skips the line
                locctr += st.size
                continue
            layout.symbol_address[st.label] = locctr

        if st.error is None and st.kind == "instruction":
            # a literal used for the first time joins the next pool
            if st.target_type == "literal":
                known = st.target in layout.literal_address or any(t == st.target for t, _ in waiting_literals)
                if not known:
                    waiting_literals.append((st.target, len(st.literal_bytes)))
            # remember the instructions whose range we must protect
            if st.fmt in (3, 6) and st.target_type in ("symbol", "literal"):
                layout.references.append(Reference(key, st.line.short_text(), st.fmt, st.target,
                                                   st.target_type == "literal"))

        if st.error is None and st.directive in ("LTORG", "END"):
            for text, size in waiting_literals:       # place the pool
                layout.literal_address[text] = locctr
                locctr += size
            waiting_literals = []
        else:
            locctr += st.size

        if st.directive == "END" and st.error is None:
            break

    for text, size in waiting_literals:   # no END: the engine places them at the end of the file
        layout.literal_address[text] = locctr
        locctr += size
    return layout


# ======================================================================== the report

@dataclass
class Blocking:
    """The instruction that stopped a variable from moving."""
    line_no: int
    statement: str
    target: str
    format: int
    original_value: int   # displacement (format 3) or address (format 6) before the move
    new_value: int        # ... and after the move


@dataclass
class VariableDecision:
    name: str
    original_line_no: int
    statement: str
    directive: str
    original_address: int
    moved: bool
    new_address: int
    new_line_no: int
    reason: str
    blocking: list = field(default_factory=list)

    @property
    def blocking_instruction(self):
        return self.blocking[0] if self.blocking else None


@dataclass
class RearrangementResult:
    original_lines: list
    rearranged_lines: list     # line_no = new number, origin_line_no = original number
    decisions: list

    @property
    def rearranged_text(self):
        return "\n".join(line.raw for line in self.rearranged_lines) + "\n"

    @property
    def origin_line_numbers(self):
        return [line.origin_line_no for line in self.rearranged_lines]

    @property
    def moved(self):
        return [d for d in self.decisions if d.moved]

    @property
    def not_moved(self):
        return [d for d in self.decisions if not d.moved]

    def report_lines(self):
        out = ["REARRANGEMENT REPORT (R1)", ""]
        if not self.decisions:
            out.append("No labeled data definitions found.")
        for d in self.decisions:
            old = f"{d.original_address:06X}" if d.original_address is not None else "------"
            if d.moved:
                out.append(f"{d.name:<8} line {d.original_line_no:>3}  {old} -> {d.new_address:06X}  "
                           f"MOVED ({d.reason})")
            else:
                out.append(f"{d.name:<8} line {d.original_line_no:>3}  {old}            NOT MOVED: {d.reason}")
        return out


# ======================================================================== R1 itself

def rearrange(source_text):
    lines = parse_source(source_text)
    statements = [analyze(line) for line in lines]

    start = index_of_start(statements)
    end = index_of_end(statements)
    original = compute_layout(statements)
    worked_before = [ref for ref in original.references if original.works(ref)]
    label_count = {}
    for st in statements:
        if st.label and st.directive not in ("START", "END"):
            label_count[st.label] = label_count.get(st.label, 0) + 1

    accepted = []        # indexes of the variables we move
    results = []         # (statement, moved?, reason, blocking list)
    for index, st in enumerate(statements):
        # only labeled data between START and END is considered
        if not st.label or st.directive not in DATA_DIRECTIVES or index <= start or index >= end:
            continue

        # Rule 2: is it a variable at all?
        if st.directive == "WORD" and st.word_symbol is not None:
            results.append((st, False, "WORD whose operand is a label is never moved (moving it could "
                                       "turn a backward reference into a forward one)", []))
            continue
        if not st.is_variable():
            results.append((st, False, "WORD operand is not a decimal constant, so it is not a "
                                       "variable definition", []))
            continue
        if label_count[st.label] > 1:
            results.append((st, False, "label is defined more than once; moving it would change which "
                                       "definition is the duplicate", []))
            continue

        # Rule 3: try the move and check every format 3 instruction that worked before
        trial = new_order(statements, start, accepted + [index])
        after = compute_layout(trial)
        broken = []
        for ref in worked_before:
            if not after.works(ref):
                broken.append(Blocking(ref.line_no, ref.text, ref.target, ref.fmt,
                                       value_of(original, ref), value_of(after, ref)))
        if broken:
            broken.sort(key=lambda b: (b.target != st.label, b.line_no))   # its own uses first
            results.append((st, False, blocking_reason(st.label, broken[0]), broken))
        else:
            accepted.append(index)
            reason = "moved to just after START"
            if already_at_top(statements, start, accepted):
                reason = "already directly after START, position unchanged"
            results.append((st, True, reason, []))

    # Build the final order and number the new lines
    final = new_order(statements, start, accepted)
    final_layout = compute_layout(final)
    new_lines = []
    new_number = {}
    for n, st in enumerate(final, start=1):
        line = st.line
        new_lines.append(replace(line, line_no=n, origin_line_no=line.line_no))   # a renumbered copy
        new_number[line.line_no] = n

    decisions = []
    for st, moved, reason, blocking in results:
        key = st.line.line_no
        decisions.append(VariableDecision(
            st.label, key, st.line.short_text(), st.directive, original.line_address.get(key), moved,
            final_layout.line_address.get(key) if moved else None, new_number.get(key), reason, blocking))
    return RearrangementResult(lines, new_lines, decisions)


def index_of_start(statements):
    """Index of the START line (or just before the first statement if there is no START)."""
    for i, st in enumerate(statements):
        if st.kind != "none":
            return i if st.directive == "START" else i - 1
    return -1


def index_of_end(statements):
    for i, st in enumerate(statements):
        if st.directive == "END":
            return i
    return len(statements)


def new_order(statements, start, moved):
    """START (and anything before it), then the moved variables, then the rest in order."""
    head = statements[:start + 1]
    block = [statements[i] for i in moved]
    rest = [st for i, st in enumerate(statements) if i > start and i not in moved]
    return head + block + rest


def already_at_top(statements, start, accepted):
    """True if the moved variables are already the first statements after START."""
    after_start = [i for i in range(start + 1, len(statements)) if statements[i].kind != "none"]
    return after_start[:len(accepted)] == accepted


def value_of(layout, ref):
    return layout.displacement(ref) if ref.fmt == 3 else layout.target_address(ref)


def blocking_reason(name, block):
    if block.format == 3:
        detail = (f"PC-relative displacement to {block.target} would become {block.new_value} "
                  f"(was {block.original_value}; range -2048..2047)")
    else:
        detail = f"address of {block.target} would become {block.new_value:X} (above FFFF)"
    who = "it" if block.target == name else block.target
    return f"prevented by line {block.line_no} '{block.statement}': moving {name} would put {who} " \
           f"out of range - {detail}"
