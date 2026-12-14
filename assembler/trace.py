"""
This file is responsible
 for recording and displaying what happens during the assembly process, 
 step by step. So it takes information from the assembler each line and saves a snapshot 
 of the current state of the assembler.
"""

from dataclasses import dataclass

from .records import header_text, end_text


@dataclass(frozen=True)
class SymbolRow:  # this class takes one symbol and saves its information 
    name: str
    address: int
    defined: bool
    pending: tuple # Stores references that are still waiting for this symbol to be defined.


@dataclass(frozen=True)
class LiteralRow: # This class stores information about one literal in the Literal Table (LITTAB).
    text: str
    length: int
    value_hex: str
    address: int
    placed: bool #Tells us whether it has been assigned a place in memory or not yet
    pending: tuple


@dataclass(frozen=True)
class RecordRow:     # this class is responsible for storing information about each record
    kind: str             
    text: str
    start: int = None
    length: int = None
    mask: str = ""
    object_code: str = ""
    is_correction: bool = False  #whether this record is a correction record or not
    is_open: bool = False   #the T record is still open for more object codes to be added 
    note: str = ""


@dataclass(frozen=True)
class Produced:  #It tells us what object code was generated, where it was generated, and what it represents.
    address: int
    hex: str
    role: str               #what it represents(instr,data,literal)
    description: str        # <-- put this line back (before mask)
    mask: str = "000"     #default mask is 000, but it can be changed if needed


@dataclass(frozen=True)
class Snapshot:#A Snapshot is like taking a picture of the assembler's 
                    # situation after processing one line of code.
                    #we know from this snapshot:
# What was the LOCCTR before and after this line?
# What object code was generated?
# What symbols are currently in SYMTAB?
# What literals are currently in LITTAB?
# What records have been created?
# Did any errors happen?
    step: int
    line_no: int
    original_line_no: int
    source: str
    is_statement: bool
    address: int            # LOCCTR when the line was read
    locctr_after: int       # LOCCTR after the line
    produced: tuple
    events: tuple           
    errors: tuple
    symbols: tuple
    literals: tuple
    records: tuple

    @property
    def open_record(self): #An open T record is a T record that is still being filled with object code.
        for record in self.records:
            if record.is_open:
                return record
        return None


def t_row(record, is_open=False): 
    #This function takes an existing T record and converts it into a RecordRow object.
#because we want to store the T record in a format that our trace file can understand and display.
    return RecordRow("T", record.text(), record.start, record.length, f"{record.mask:03X}",
                     " ".join(item.hex for item in record.items), record.is_correction, is_open,
                     record.note)


def copy_records(asm, finished): 
    #This function collects all the object records created so far and makes copies of them for the Snapshot.
    length = asm.locctr - asm.start_address if finished else 0
    rows = [RecordRow("H", header_text(asm.program_name, asm.start_address, length),
                      asm.start_address, length)]
    rows += [t_row(record) for record in asm.program.records]
    if asm.program.open_record is not None and asm.program.open_record.items:
        rows.append(t_row(asm.program.open_record, is_open=True))
    if asm.entry_address is not None:
        rows.append(RecordRow("E", end_text(asm.entry_address), asm.entry_address))
    return tuple(rows) #returns all the records together as a tuple.


def copy_symtab(symtab): #This function takes the current symbol table and prepares its information to be displayed in the trace.
    return tuple(SymbolRow(s.name, s.address, s.defined, tuple(r.describe() for r in s.refs))
                 for s in symtab.values())


def copy_littab(littab): #This function takes the current literal table and prepares its information to be displayed in the trace.
    return tuple(LiteralRow(lit.text, len(lit.value), lit.value.hex().upper(), lit.address, lit.placed,
                            tuple(r.describe() for r in lit.refs))
                 for lit in littab.values())


def _hex(value): #This function converts a number into hexadecimal using six digits.
    return f"{value:06X}" if value is not None else "------"

# the snapshot_text() function converts one Snapshot into a readable report.
# it shows what happened during one assembly line, including the LOCCTR, 
# generated object code, errors, symbol table, literal table, and object records."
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

#the render_trace() function creates the complete trace report of the assembler. 
# it first displays the rearrangement report, then shows the Snapshot of each assembly step,
#  and finally displays the final object program.
def render_trace(result):
    """The whole trace as text: rearrangement report, then one block per line."""
    lines = result.rearrangement.report_lines()
    lines += ["", f"Rearranged source: {len(result.rearrangement.rearranged_lines)} lines", ""]
    for snap in result.assembly.history:
        lines += snapshot_text(snap)
    lines += ["=" * 78, "FINAL OBJECT PROGRAM"] + result.assembly.object_lines() + [""]
    return "\n".join(lines) + "\n"