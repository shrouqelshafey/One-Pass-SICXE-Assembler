"""
engine.py - the ONE-PASS assembler.

It reads the (rearranged) source ONE time, line by line. The hard part of a
one-pass assembler is a label that is USED before it is DEFINED (a forward
reference). We handle it like we studied in class (assemble-and-load):

  1. When an instruction uses a label that is not defined yet:
       - write the instruction with DUMMY ZEROS in the address part,
       - remember it in that label's list of forward references.
  2. When the label is finally defined:
       - close (flush) the open T record,
       - write one CORRECTION T record for every instruction in the list
         (oldest first). The loader overwrites the dummy zeros with it.

Example from TESTFW:
    000012   &STA  DONE      DONE is unknown -> write 0C0000, remember it
    000018   JEQ   DONE      DONE is unknown -> write 332000, remember it
    00001B   WORD  DONE      DONE is unknown -> write 000000, remember it
    000024   DONE  RSUB      DONE = 000024 -> corrections:
                               T 000012 03 00F 0C0024
                               T 000018 03 000 332009   (disp = 24 - 1B = 9)
                               T 00001B 03 03F 000024

Literals (=X'01') work the same way: the first use is a forward reference,
and LTORG / END places the literal pool and writes the corrections.

Tables used (R2):

    LOCCTR  - address of the current statement
    SYMTAB  - dictionary: label name -> Symbol
    LITTAB  - dictionary: literal text -> Literal  (dictionaries keep insertion
              order, which is exactly the "order of first use" of the pool)
"""

from dataclasses import dataclass, field

from . import encoder
from .errors import NO_CORRECTION, AsmError, BadStatement, ErrorKind
from .parser import Line, parse_line
from .records import ObjectProgram, TItem, end_text, header_text, mask_for
from .statement import analyze
from .trace import Produced, Snapshot, copy_littab, copy_records, copy_symtab


# ============================================================ the tables' entries

@dataclass
class ForwardRef:
    """An instruction (or WORD) waiting for a label / literal address."""
    target: str              # the label name or the literal text
    address: int             # where the instruction is (the correction starts here)
    line_no: int
    original_line_no: int
    text: str                # the statement, e.g. "JEQ DONE"
    kind: str = "instruction"   # "instruction" or "word"
    fmt: int = None          # 3, 4 or 6
    opcode: int = None
    mode: str = "simple"
    indexed: bool = False

    def describe(self):
        what = f"F{self.fmt}" if self.kind == "instruction" else "WORD"
        return f"line {self.line_no} @{self.address:06X} ({what}: {self.text})"


@dataclass
class Symbol:                # one SYMTAB entry
    name: str
    address: int = None
    defined: bool = False
    defined_at: int = None   # line where it was defined
    refs: list = field(default_factory=list)   # forward references waiting for it


@dataclass
class Literal:               # one LITTAB entry
    text: str                # e.g. "=X'01'"
    value: bytes             # e.g. b"\x01"
    first_line: int
    address: int = None
    placed: bool = False     # has the pool containing it been placed?
    refs: list = field(default_factory=list)


# ============================================================ what we give back

@dataclass
class ListingRow:            # one line of the listing: address + code produced
    line_no: int
    original_line_no: int
    address: int
    source: str
    object_code: str
    has_error: bool


@dataclass
class AssemblyResult:
    program_name: str
    start_address: int
    program_length: int
    entry_address: int
    records: list            # all T records, in the order they were produced
    symtab: dict
    littab: dict
    errors: list
    history: list            # one Snapshot per line (the trace, R7)
    listing: list
    lines: list

    def object_lines(self, spaced=True):
        return ([header_text(self.program_name, self.start_address, self.program_length, spaced)]
                + [record.text(spaced) for record in self.records]
                + [end_text(self.entry_address, spaced)])

    def object_text(self, spaced=True):
        return "\n".join(self.object_lines(spaced)) + "\n"

    @property
    def error_count(self):
        return sum(1 for e in self.errors if not e.warning)

    @property
    def warning_count(self):
        return sum(1 for e in self.errors if e.warning)


# ============================================================ the assembler

class Assembler:

    def __init__(self, keep_trace=True):
        self.keep_trace = keep_trace   # the GUI and trace file need it; R1 tests do not

    def assemble(self, source_text, original_line_numbers=None):
        # --- reset everything for a new program ---
        self.locctr = 0
        self.start_address = 0
        self.program_name = ""
        self.symtab = {}
        self.littab = {}
        self.program = ObjectProgram()
        self.errors = []
        self.history = []
        self.listing = []
        self.lines = []
        self.started = False
        self.ended = False
        self.first_instruction = None   # address of the first executable instruction
        self.entry_address = None
        self.origins = original_line_numbers or []

        # --- THE one pass: read the source line by line ---
        for line_no, text in enumerate(source_text.splitlines(), start=1):
            line = parse_line(line_no, text)
            line.origin_line_no = self.original_line(line_no)
            self.lines.append(line)
            self.process_line(line)

        if not self.ended:
            self.finish_without_end()

        return AssemblyResult(self.program_name, self.start_address, self.locctr - self.start_address,
                              self.entry_address, self.program.records, self.symtab, self.littab,
                              self.errors, self.history, self.listing, self.lines)

    def original_line(self, line_no):
        """Line number in the original file (before rearrangement)."""
        if not self.origins:
            return line_no
        return self.origins[line_no - 1] if line_no <= len(self.origins) else None

    # ---------------------------------------------------------------- one line
    def process_line(self, line):
        self.current_line = line
        self.produced = []      # bytes written while processing this line (for the trace)
        self.events = []        # what happened, in words (for the trace)
        self.line_errors = []
        address = self.locctr if line.is_statement else None

        if line.is_statement:
            st = analyze(line)
            if self.ended:
                self.error(ErrorKind.SYNTAX, "statement after END is ignored", line.op_text,
                           warning=True, effect="Ignored.")
            else:
                self.process_statement(st)
                if st.directive == "START":
                    address = self.locctr   # START's address is its own operand

        self.save_snapshot(line, address)

    def process_statement(self, st):
        if st.directive == "START":
            self.do_start(st)
            return
        if not self.started:    # no START line: assume address 0
            self.started = True
            self.error(ErrorKind.SYNTAX, "no START statement: program assembled at address 000000",
                       "START", warning=True, effect="Start address 000000 assumed.")

        if st.kind == "instruction" and self.first_instruction is None:
            self.first_instruction = self.locctr

        # STEP 1: if the line has a label, define it BEFORE assembling the line
        if st.label and st.directive != "END":
            if st.label in self.symtab and self.symtab[st.label].defined:
                old = self.symtab[st.label]
                self.error(ErrorKind.DUPLICATE_LABEL, f"'{st.label}' is already defined at "
                                                      f"{old.address:06X} (line {old.defined_at})", st.label)
                self.locctr += st.size
                return
            self.define_label(st.label)

        # STEP 2: a line with an error makes no code, but LOCCTR still moves (R8)
        if st.error:
            self.error(st.error.kind, st.error.message, st.error.item or st.line.op_text)
            self.locctr += st.size
            return

        # STEP 3: assemble the statement
        if st.kind == "instruction":
            self.do_instruction(st)
        elif st.directive == "WORD":
            self.do_word(st)
        elif st.directive == "BYTE":
            self.write(self.locctr, st.data, 0, "data", "BYTE")
            self.locctr += st.size
        elif st.directive in ("RESW", "RESB"):
            self.events += self.program.flush(f"{st.directive} reserves {st.size} bytes")
            self.locctr += st.size
        elif st.directive == "LTORG":
            self.place_literal_pool("LTORG")
        elif st.directive == "END":
            self.do_end(st)
        self.events.append(f"LOCCTR = {self.locctr:06X}")

    # ---------------------------------------------------------------- START / END
    def do_start(self, st):
        if self.started:
            self.error(ErrorKind.SYNTAX, "START must be the first statement", "START")
            return
        self.started = True
        if st.error:
            self.error(st.error.kind, st.error.message, st.error.item)
        self.start_address = st.start_address or 0
        self.locctr = self.start_address
        name = st.line.label or ""
        if len(name) > 6:
            self.error(ErrorKind.SYNTAX, f"program name '{name}' is longer than 6 characters; truncated",
                       name, warning=True, effect="Name truncated in the H record.")
        self.program_name = name[:6].upper()
        self.events.append(f"Program '{self.program_name}' starts at {self.start_address:06X}")

    def do_end(self, st):
        # 1) place the literals that are still waiting, 2) close the last T record
        self.place_literal_pool("END")
        self.events += self.program.flush("END")
        # 3) every label that is still undefined is an error (R4.5)
        self.report_undefined_symbols()
        # 4) entry point (R1.4): the END operand, or else the first executable instruction
        self.entry_address = self.find_entry_point(st)
        self.ended = True
        self.events.append(f"Program length = {self.locctr - self.start_address:06X}; "
                           f"E record entry = {self.entry_address:06X}")

    def find_entry_point(self, st):
        if st.end_symbol:
            symbol = self.symtab.get(st.end_symbol)
            if symbol and symbol.defined:
                return symbol.address
            if st.end_symbol == self.program_name:
                return self.start_address
            self.error(ErrorKind.UNDEFINED_SYMBOL, f"END operand '{st.end_symbol}' is not defined; entry "
                                                   f"point set to the first executable instruction",
                       st.end_symbol, effect="E record uses the first executable instruction.")
        if self.first_instruction is not None:
            return self.first_instruction
        return self.start_address

    def finish_without_end(self):
        """The file ended without END: report it, but still finish the program."""
        line = self.lines[-1] if self.lines else Line(0, "")
        self.current_line, self.produced, self.events, self.line_errors = line, [], [], []
        self.error(ErrorKind.SYNTAX, "missing END statement", "END")
        self.place_literal_pool("end of file")
        self.events += self.program.flush("end of file")
        self.report_undefined_symbols()
        self.entry_address = self.first_instruction if self.first_instruction is not None \
            else self.start_address
        self.ended = True
        self.save_snapshot(line, None, source="(end of file)", in_listing=False)

    def report_undefined_symbols(self):
        end_line = self.current_line.line_no
        for symbol in self.symtab.values():
            if symbol.defined:
                continue
            places = ", ".join(ref.describe() for ref in symbol.refs)
            first = symbol.refs[0]
            self.error(ErrorKind.UNDEFINED_SYMBOL, f"'{symbol.name}' is never defined; referenced at "
                                                   f"{places}", symbol.name,
                       effect="References keep their dummy zeros; no correction record.",
                       line_no=first.line_no, original_line_no=first.original_line_no,
                       detected_at=end_line)

    # ------------------------------------------------- labels and forward references
    def define_label(self, name):
        """Give the label its address. If instructions were waiting for it, correct them."""
        symbol = self.symtab.setdefault(name, Symbol(name))
        symbol.address = self.locctr
        symbol.defined = True
        symbol.defined_at = self.current_line.line_no
        self.events.append(f"Defined {name} = {self.locctr:06X}")
        if symbol.refs:
            waiting, symbol.refs = symbol.refs, []
            self.events += self.program.flush(f"{name} resolves {len(waiting)} forward reference(s)")
            self.write_corrections(name, symbol.address, waiting)

    def remember_forward_ref(self, name, ref):
        """Add a forward reference to the label's list (creating the label as undefined)."""
        if name not in self.symtab:
            self.symtab[name] = Symbol(name)
            self.events.append(f"{name} added to SYMTAB as undefined")
        self.symtab[name].refs.append(ref)

    def write_corrections(self, name, address, refs):
        """One correction T record per waiting reference, oldest first (R4.3)."""
        for ref in refs:
            try:
                if ref.kind == "word":
                    data, relocation = encoder.word(address), encoder.RELOC_WORD
                else:
                    data, relocation = encoder.memory_instruction(ref.fmt, ref.opcode, ref.mode, ref.indexed,
                                                                  ref.address, "address", address)
            except BadStatement as problem:
                # e.g. format 3 out of range or format 6 above FFFF: no correction is written
                self.error(problem.kind, f"correction of '{ref.text}' for {name} ({address:06X}) "
                                         f"impossible: {problem.message}", name, effect=NO_CORRECTION,
                           line_no=ref.line_no, original_line_no=ref.original_line_no)
                continue
            note = f"correction for line {ref.line_no} ({name})"
            record = self.program.add_correction(TItem(ref.address, data, relocation, ref.line_no, note), note)
            self.produced.append(Produced(ref.address, data.hex().upper(), "correction", note,
                                          f"{record.mask:03X}"))
            self.events.append(f"Correction T record: {record.text()}")

    # ------------------------------------------------------------- instructions
    def do_instruction(self, st):
        address = self.locctr
        try:
            if st.fmt == 1:
                data, relocation = encoder.format1(st.opcode)
            elif st.fmt == 2:
                data, relocation = encoder.format2(st.opcode, st.r1, st.r2)
            elif st.fmt == 5:
                data, relocation = encoder.format5(st.opcode, st.r1, st.constant)
            else:
                data, relocation = self.memory_instruction(st, address)
        except BadStatement as problem:      # e.g. format 3 displacement out of range
            self.error(problem.kind, problem.message, problem.item or st.line.op_text)
            self.locctr += st.size
            return
        self.write(address, data, relocation, "code", f"format {st.fmt} {st.line.op}")
        self.locctr += st.size

    def memory_instruction(self, st, address):
        """Formats 3, 4 and 6: decide what goes in the address field."""
        if st.target_type == "none":         # RSUB
            return encoder.memory_instruction(st.fmt, st.opcode, "simple", False, address, "none")
        if st.target_type == "number":       # #5, +LDT #1000, &LDA 4096 (constants, no relocation)
            return encoder.memory_instruction(st.fmt, st.opcode, st.mode, st.indexed, address,
                                              "number", st.target)

        if st.target_type == "symbol":
            symbol = self.symtab.get(st.target)
            if symbol and symbol.defined:    # backward reference: the address is known
                return encoder.memory_instruction(st.fmt, st.opcode, st.mode, st.indexed, address,
                                                  "address", symbol.address)
            # forward reference: dummy zeros + remember it
            self.remember_forward_ref(st.target, self.make_ref(st, st.target, address))
            self.events.append(f"Forward reference to {st.target}: dummy zeros written")
            return encoder.memory_instruction(st.fmt, st.opcode, st.mode, st.indexed, address, "dummy")

        # a literal: same literal text = same LITTAB entry
        literal = self.littab.get(st.target)
        if literal is None:
            literal = Literal(st.target, st.literal_bytes, self.current_line.line_no)
            self.littab[st.target] = literal
            self.events.append(f"Literal {st.target} added to LITTAB")
        if literal.placed:                   # its pool is already placed: backward reference
            self.events.append(f"Literal {literal.text} already placed at {literal.address:06X}")
            return encoder.memory_instruction(st.fmt, st.opcode, st.mode, st.indexed, address,
                                              "address", literal.address)
        literal.refs.append(self.make_ref(st, literal.text, address))
        self.events.append(f"Literal {literal.text}: forward reference, dummy zeros written")
        return encoder.memory_instruction(st.fmt, st.opcode, st.mode, st.indexed, address, "dummy")

    def make_ref(self, st, target, address, kind="instruction"):
        line = st.line
        return ForwardRef(target, address, line.line_no, line.origin_line_no, line.short_text(), kind,
                          st.fmt if kind == "instruction" else None, st.opcode, st.mode, st.indexed)

    # ----------------------------------------------------------------- WORD
    def do_word(self, st):
        address = self.locctr
        if st.word_symbol is None:                         # WORD 5
            self.write(address, encoder.word(st.word_value), 0, "data", "WORD constant")
        else:
            symbol = self.symtab.get(st.word_symbol)
            if symbol and symbol.defined:                  # WORD RESULT (known): a final address
                self.write(address, encoder.word(symbol.address), encoder.RELOC_WORD, "data",
                           f"WORD {st.word_symbol} (address)")
            else:                                          # WORD DONE (unknown yet): 000000
                self.remember_forward_ref(st.word_symbol, self.make_ref(st, st.word_symbol, address, "word"))
                self.events.append(f"Forward reference to {st.word_symbol}: WORD written as 000000")
                self.write(address, encoder.word(0), 0, "data", f"WORD {st.word_symbol} (dummy zeros)")
        self.locctr += st.size

    # ----------------------------------------------------------- literal pool
    def place_literal_pool(self, where):
        """LTORG / END: put the waiting literals here (order of first use), then correct."""
        pool = [lit for lit in self.littab.values() if not lit.placed]
        if not pool:
            self.events.append(f"{where}: no literals waiting for a pool")
            return
        # 1) write the literal bytes like ordinary data (relocation bit 0)
        for literal in pool:
            literal.address = self.locctr
            literal.placed = True
            self.write(self.locctr, literal.value, 0, "literal", f"literal {literal.text}")
            self.events.append(f"{where}: {literal.text} placed at {literal.address:06X}")
            self.locctr += len(literal.value)
        # 2) close the T record, 3) corrections: literal by literal, reference by reference
        self.events += self.program.flush(f"{where}: literal pool placed, corrections follow")
        for literal in pool:
            waiting, literal.refs = literal.refs, []
            self.write_corrections(literal.text, literal.address, waiting)

    # ----------------------------------------------------------------- helpers
    def write(self, address, data, relocation, role, description):
        """Put bytes into the current T record (records.py decides when to cut it)."""
        item = TItem(address, data, relocation, self.current_line.line_no, description)
        self.produced.append(Produced(address, item.hex, role, description, f"{mask_for(relocation):03X}"))
        self.events += self.program.add(item)

    def error(self, kind, message, item="", warning=False, effect=None, line_no=None,
              original_line_no=None, detected_at=None):
        line = self.current_line
        if line_no is None:
            line_no, original_line_no = line.line_no, line.origin_line_no
        elif detected_at is None and line_no != line.line_no:
            detected_at = line.line_no
        error = AsmError(line_no, kind, message, item, original_line_no, detected_at, warning)
        if effect:
            error.effect = effect
        self.errors.append(error)
        self.line_errors.append(error)

    def save_snapshot(self, line, address, source=None, in_listing=True):
        """Save the state after this line (R7)."""
        if in_listing:
            code = " ".join(p.hex for p in self.produced if p.role != "correction")
            has_error = any(not e.warning for e in self.line_errors)
            self.listing.append(ListingRow(line.line_no, line.origin_line_no, address, line.raw, code, has_error))
        if not self.keep_trace:
            return
        self.history.append(Snapshot(
            step=len(self.history), line_no=line.line_no, original_line_no=line.origin_line_no,
            source=source or line.raw, is_statement=line.is_statement, address=address,
            locctr_after=self.locctr if self.started else None,
            produced=tuple(self.produced), events=tuple(self.events), errors=tuple(self.line_errors),
            symbols=copy_symtab(self.symtab), literals=copy_littab(self.littab),
            records=copy_records(self, finished=self.ended)))
