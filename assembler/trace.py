"""
trace.py - the trace (requirement R7).

After EVERY line the engine saves a "snapshot": a copy of everything at that
moment (LOCCTR, the code produced, SYMTAB, LITTAB and all records so far).
The GUI shows these snapshots one by one, and render_trace() writes the same
information as a text file.

We save copies (not the live tables), so going back to an old line in the GUI
shows the tables exactly as they were then. The classes are "frozen", which
means a snapshot cannot be changed after it is saved.
"""

from dataclasses import dataclass

from .records import header_text, end_text


@dataclass(frozen=True)
class SymbolRow:            # one SYMTAB entry, as it was at that line
    name: str
    address: int
    defined: bool
    pending: tuple          # descriptions of the forward references still waiting


@dataclass(frozen=True)
class LiteralRow:           # one LITTAB entry
    text: str
    length: int
    value_hex: str
    address: int
    placed: bool
    pending: tuple


@dataclass(frozen=True)
class RecordRow:            # one H / T / E record
    kind: str               # "H", "T" or "E"
    text: str
    start: int = None
    length: int = None
    mask: str = ""
    object_code: str = ""
    is_correction: bool = False
    is_open: bool = False   # the T record still being filled
    note: str = ""


@dataclass(frozen=True)
class Produced:             # bytes written while processing a line
    address: int
    hex: str
    role: str               # "code", "data", "literal" or "correction"
    description: str
    mask: str = "000"


@dataclass(frozen=True)
class Snapshot:
    step: int
    line_no: int
    original_line_no: int
    source: str
    is_statement: bool
    address: int            # LOCCTR when the line was read
    locctr_after: int       # LOCCTR after the line
    produced: tuple
    events: tuple           # what happened, in words ("Defined DONE = 000024", ...)
    errors: tuple
    symbols: tuple
    literals: tuple
    records: tuple

    @property
    def open_record(self):
        for record in self.records:
            if record.is_open:
                return record
        return None


def t_row(record, is_open=False):
    return RecordRow("T", record.text(), record.start, record.length, f"{record.mask:03X}",
                     " ".join(item.hex for item in record.items), record.is_correction, is_open,
                     record.note)


def copy_records(asm, finished):
    """All records produced so far. Before END the H length is shown as 000000 (allowed by R7)."""
    length = asm.locctr - asm.start_address if finished else 0
    rows = [RecordRow("H", header_text(asm.program_name, asm.start_address, length),
                      asm.start_address, length)]
    rows += [t_row(record) for record in asm.program.records]
    if asm.program.open_record is not None and asm.program.open_record.items:
        rows.append(t_row(asm.program.open_record, is_open=True))
    if asm.entry_address is not None:
        rows.append(RecordRow("E", end_text(asm.entry_address), asm.entry_address))
    return tuple(rows)


def copy_symtab(symtab):
    return tuple(SymbolRow(s.name, s.address, s.defined, tuple(r.describe() for r in s.refs))
                 for s in symtab.values())


def copy_littab(littab):
    return tuple(LiteralRow(lit.text, len(lit.value), lit.value.hex().upper(), lit.address, lit.placed,
                            tuple(r.describe() for r in lit.refs))
                 for lit in littab.values())


# ------------------------------------------------------------------------- text file

def _hex(value):
    return f"{value:06X}" if value is not None else "------"


def snapshot_text(snap):
    origin = f" (original line {snap.original_line_no})" if snap.original_line_no else ""
    out = ["=" * 78,
           f"LINE {snap.line_no}{origin}   LOCCTR {_hex(snap.address)} -> {_hex(snap.locctr_after)}",
           f"  {snap.source}"]
    if not snap.is_statement:
        return out
    if snap.produced:
        out.append("  Object code produced:")
        for p in snap.produced:
            out.append(f"    {p.address:06X}  {p.hex:<10} mask {p.mask}  {p.description}")
    else:
        out.append("  Object code produced: (none)")
    for error in snap.errors:
        out.append(f"  ** {error.text()}")
    out.append("  SYMTAB:")
    if not snap.symbols:
        out.append("    (empty)")
    for s in snap.symbols:
        out.append(f"    {s.name:<8} {_hex(s.address)}  {'defined' if s.defined else 'UNDEFINED'}")
        out += [f"        pending: {ref}" for ref in s.pending]
    out.append("  LITTAB:")
    if not snap.literals:
        out.append("    (empty)")
    for lit in snap.literals:
        out.append(f"    {lit.text:<12} len {lit.length:<3} {_hex(lit.address)}  "
                   f"{'placed' if lit.placed else 'not placed'}")
        out += [f"        pending: {ref}" for ref in lit.pending]
    out.append("  Records:")
    for record in snap.records:
        tag = " <- OPEN" if record.is_open else (" (correction)" if record.is_correction else "")
        out.append(f"    {record.text}{tag}")
    return out


def render_trace(result):
    """The whole trace as text: rearrangement report, then one block per line."""
    lines = result.rearrangement.report_lines()
    lines += ["", f"Rearranged source: {len(result.rearrangement.rearranged_lines)} lines", ""]
    for snap in result.assembly.history:
        lines += snapshot_text(snap)
    lines += ["=" * 78, "FINAL OBJECT PROGRAM"] + result.assembly.object_lines() + [""]
    return "\n".join(lines) + "\n"
