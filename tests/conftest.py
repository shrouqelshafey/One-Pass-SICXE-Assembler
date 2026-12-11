"""Shared helpers. Expected values in the tests are computed by hand from the
specification (bit layouts written out in comments), never copied from the
assembler's own output."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assembler.engine import Assembler  # noqa: E402


def src(text: str) -> str:
    """Dedent a triple-quoted program; labels end up in column 1."""
    return textwrap.dedent(text).lstrip("\n")


def assemble(text: str):
    """Run the one-pass engine directly (no R1 rearrangement)."""
    return Assembler().assemble(src(text))


def code_of(result, line_no: int) -> str:
    """Object code the given line produced when it was read (corrections excluded)."""
    return next(row.object_code for row in result.listing if row.line_no == line_no)


def address_of(result, line_no: int):
    return next(row.address for row in result.listing if row.line_no == line_no)


def kinds(result) -> list:
    return [e.kind for e in result.errors]


def records(result) -> list:
    return result.object_lines()
