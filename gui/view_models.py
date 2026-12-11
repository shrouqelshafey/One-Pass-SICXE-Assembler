"""Qt-free presentation layer.

Turns assembler results and snapshots into rows of strings plus a status tag
that the Qt widgets only have to paint. Keeping this logic out of the widgets
lets it be unit-tested without a display, and guarantees the GUI shows exactly
what the engine produced (it never computes anything itself).

Status tags: "ok", "warn", "error", "info", "open", "correction", "muted".
"""

from __future__ import annotations

from dataclasses import dataclass

from assembler.records import mask_bits


def hex6(value: int | None) -> str:
    return f"{value:06X}" if value is not None else "------"


@dataclass(frozen=True)
class Row:
    cells: tuple[str, ...]
    status: str = ""
    tooltip: str = ""


# ------------------------------------------------------------------------------ tables

SYMBOL_HEADERS = ("Symbol", "Address", "Status", "Pending forward references")


def symbol_rows(symbols) -> list[Row]:
    rows = []
    for s in symbols:
        pending = "; ".join(s.pending) if s.pending else "-"
        rows.append(Row((s.name, hex6(s.address), "defined" if s.defined else "UNDEFINED", pending),
                        "ok" if s.defined else "error", "\n".join(s.pending)))
    return rows


LITERAL_HEADERS = ("Literal", "Value (hex)", "Length", "Address", "Pool", "Pending forward references")


def literal_rows(literals) -> list[Row]:
    rows = []
    for lit in literals:
        pending = "; ".join(lit.pending) if lit.pending else "-"
        rows.append(Row((lit.text, lit.value_hex, str(lit.length), hex6(lit.address),
                         "placed" if lit.placed else "not placed", pending),
                        "ok" if lit.placed else "warn", "\n".join(lit.pending)))
    return rows


RECORD_HEADERS = ("Type", "Start", "Length", "Mask", "Object code", "Kind")


def record_rows(records) -> list[Row]:
    rows = []
    for r in records:
        if r.kind == "T":
            kind = "OPEN" if r.is_open else ("correction" if r.is_correction else "text")
            status = "open" if r.is_open else ("correction" if r.is_correction else "")
            mask_tip = f"mask {r.mask} = {mask_bits(int(r.mask, 16))}" if r.mask else ""
            rows.append(Row(("T", hex6(r.start), f"{r.length:02X}", r.mask, r.object_code, kind),
                            status, "\n".join(t for t in (r.text, mask_tip, r.note) if t)))
        elif r.kind == "H":
            rows.append(Row(("H", hex6(r.start), f"{r.length:06X}", "", r.text[2:], "header"),
                            "info", r.text))
        else:
            rows.append(Row(("E", hex6(r.start), "", "", "", "end / entry point"), "info", r.text))
    return rows


DECISION_HEADERS = ("Variable", "Directive", "Orig. line", "Orig. address", "Moved",
                    "New line", "New address", "Reason / preventing instruction")


def decision_rows(decisions) -> list[Row]:
    rows = []
    for d in decisions:
        rows.append(Row(
            (d.name, d.directive, str(d.original_line_no), hex6(d.original_address),
             "YES" if d.moved else "no", str(d.new_line_no or ""),
             hex6(d.new_address) if d.moved else "", d.reason),
            "ok" if d.moved else "warn", d.statement))
    return rows


def decision_detail(d) -> str:
    lines = [f"{d.name}: {d.statement}", f"Original line {d.original_line_no}, "
             f"address {hex6(d.original_address)}"]
    if d.moved:
        lines.append(f"MOVED to line {d.new_line_no}, address {hex6(d.new_address)}.")
        return "\n".join(lines)
    lines.append(f"NOT MOVED: {d.reason}")
    for b in d.blocking:
        what = "displacement" if b.format == 3 else "address"
        old = str(b.original_value) if b.format == 3 else f"{b.original_value:X}"
        new = str(b.new_value) if b.format == 3 else f"{b.new_value:X}"
        lines.append(f"  - line {b.line_no}: {b.statement}  (format {b.format}, {what} to "
                     f"{b.target}: {old} -> {new})")
    return "\n".join(lines)


ERROR_HEADERS = ("", "Line", "Orig. line", "Type", "Symbol / item", "Message", "Effect on code")


def error_rows(errors) -> list[Row]:
    rows = []
    for e in errors:
        icon = "WARN" if e.warning else "ERROR"
        message = e.message
        if e.detected_at is not None:
            message += f" (detected at line {e.detected_at})"
        rows.append(Row((icon, str(e.line_no), str(e.original_line_no or ""), e.kind,
                         e.item, message, e.effect),
                        "warn" if e.warning else "error", e.text()))
    return rows


LISTING_HEADERS = ("Line", "Orig.", "LOCCTR", "Source statement", "Object code")


def listing_rows(result) -> list[Row]:
    error_lines = {e.line_no for e in result.errors if not e.warning}
    rows = []
    for row in result.listing:
        status = "error" if row.line_no in error_lines else ("muted" if row.address is None else "")
        rows.append(Row((str(row.line_no), str(row.original_line_no or ""), hex6(row.address)
                         if row.address is not None else "", row.source, row.object_code), status))
    return rows


PRODUCED_HEADERS = ("Address", "Object code", "Mask", "Kind", "Description")


def produced_rows(snapshot) -> list[Row]:
    return [Row((hex6(p.address), p.hex, p.mask, p.role, p.description),
                "correction" if p.role == "correction" else "") for p in snapshot.produced]


# ------------------------------------------------------------------------ step summary

@dataclass(frozen=True)
class StepSummary:
    title: str
    origin: str
    locctr: str
    statement: str
    object_code: str
    status: str


def step_summary(snapshot, total_steps: int) -> StepSummary:
    origin = (f"original line {snapshot.original_line_no}"
              if snapshot.original_line_no is not None else "")
    if snapshot.address is not None:
        locctr = f"{hex6(snapshot.address)}  ->  {hex6(snapshot.locctr_after)}"
    else:
        locctr = hex6(snapshot.locctr_after) if snapshot.locctr_after is not None else "-"
    code = " ".join(p.hex for p in snapshot.produced if p.role != "correction") or "(none)"
    if any(not e.warning for e in snapshot.errors):
        status = "error"
    elif snapshot.errors:
        status = "warn"
    elif not snapshot.is_statement:
        status = "muted"
    else:
        status = "ok"
    return StepSummary(f"Step {snapshot.step + 1} of {total_steps}  -  line {snapshot.line_no}",
                       origin, locctr, snapshot.source, code, status)


# ------------------------------------------------------------------------- text exports

def summary_lines(result) -> list[str]:
    a = result.assembly
    r = result.rearrangement
    corrections = sum(1 for t in a.records if t.is_correction)
    return [
        f"Source file        : {result.source_name}",
        f"Program name       : {a.program_name or '(none)'}",
        f"Start address      : {hex6(a.start_address)}",
        f"Program length     : {hex6(a.program_length)}",
        f"Entry point (E)    : {hex6(a.entry_address)}",
        f"Source lines       : {len(r.rearranged_lines)}",
        f"Variables moved    : {len(r.moved)} of {len(r.decisions)}",
        f"Symbols            : {len(a.symtab)}",
        f"Literals           : {len(a.littab)}",
        f"T records          : {len(a.records)} ({corrections} correction records)",
        f"Errors / warnings  : {a.error_count} / {a.warning_count}",
    ]


def error_report_text(result) -> str:
    errors = result.assembly.errors
    if not errors:
        return "No errors or warnings.\n"
    lines = [e.text() + f"\n    effect: {e.effect}" for e in errors]
    return "\n".join(lines) + "\n"


def symbol_table_text(result) -> str:
    out = [f"{'SYMBOL':<10}{'ADDRESS':<9}STATUS"]
    for s in result.assembly.symtab.values():
        out.append(f"{s.name:<10}{hex6(s.address):<9}{'defined' if s.defined else 'UNDEFINED'}")
        out += [f"    pending: {ref.describe()}" for ref in s.refs]
    return "\n".join(out) + "\n"


def literal_table_text(result) -> str:
    out = [f"{'LITERAL':<16}{'VALUE':<14}{'LEN':<5}{'ADDRESS':<9}POOL"]
    for lit in result.assembly.littab.values():
        out.append(f"{lit.text:<16}{lit.value.hex().upper():<14}{len(lit.value):<5}"
                   f"{hex6(lit.address):<9}{'placed' if lit.placed else 'not placed'}")
    return "\n".join(out) + "\n"
