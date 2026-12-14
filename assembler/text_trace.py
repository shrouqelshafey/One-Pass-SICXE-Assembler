"""Optional plain-text rendering of the R7 trace.

The GUI is the primary way to inspect the trace; this export renders the very
same snapshots as text, for printing or for an instructor who wants the file.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .execution_history import Snapshot

if TYPE_CHECKING:
    from .pipeline import PipelineResult

RULE = "=" * 78


def _addr(value: int | None) -> str:
    return f"{value:06X}" if value is not None else "------"


def render_snapshot(snap: Snapshot) -> list[str]:
    origin = f" (original line {snap.original_line_no})" if snap.original_line_no else ""
    out = [RULE, f"LINE {snap.line_no}{origin}   LOCCTR {_addr(snap.address)} -> "
                 f"{_addr(snap.locctr_after)}", f"  {snap.source}"]
    if not snap.is_statement:
        return out
    if snap.produced:
        out.append("  Object code produced:")
        out += [f"    {p.address:06X}  {p.hex:<10} mask {p.mask}  {p.description}"
                for p in snap.produced]
    else:
        out.append("  Object code produced: (none)")
    for error in snap.errors:
        out.append(f"  ** {error.console_text()}")
    out.append("  SYMTAB:")
    if not snap.symbols:
        out.append("    (empty)")
    for s in snap.symbols:
        state = "defined" if s.defined else "UNDEFINED"
        out.append(f"    {s.name:<8} {_addr(s.address)}  {state}")
        out += [f"        pending: {ref}" for ref in s.pending]
    out.append("  LITTAB:")
    if not snap.literals:
        out.append("    (empty)")
    for lit in snap.literals:
        state = "placed" if lit.placed else "not placed"
        out.append(f"    {lit.text:<12} len {lit.length:<3} {_addr(lit.address)}  {state}")
        out += [f"        pending: {ref}" for ref in lit.pending]
    out.append("  Records:")
    for record in snap.records:
        tags = " <- OPEN" if record.is_open else (" (correction)" if record.is_correction else "")
        out.append(f"    {record.text}{tags}")
    return out


def render_trace(result: "PipelineResult") -> str:
    lines = list(result.rearrangement.report_lines())
    lines += ["", f"Rearranged source: {len(result.rearrangement.rearranged_lines)} lines", ""]
    for snap in result.assembly.history:
        lines += render_snapshot(snap)
    lines += [RULE, "FINAL OBJECT PROGRAM", *result.assembly.object_lines(), ""]
    return "\n".join(lines) + "\n"
