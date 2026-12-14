"""End-to-end workflow shared by the GUI and the command line.

    original source --R1--> rearranged source --one pass--> object program
                                                         +-> execution history (R7)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from .assembler_engine import AssemblyResult, OnePassAssembler
from .opcode_table import OpcodeTable, default_table
from .source_rearranger import RearrangementResult, rearrange
from .text_trace import render_trace


@dataclass
class PipelineResult:
    source_name: str
    source_text: str
    rearrangement: RearrangementResult
    assembly: AssemblyResult


def run_pipeline(source_text: str, source_name: str = "SOURCE",
                 optab: OpcodeTable | None = None) -> PipelineResult:
    optab = optab or default_table()
    rearrangement = rearrange(source_text, optab)
    assembly = OnePassAssembler(optab).assemble(rearrangement.rearranged_text,
                                                rearrangement.origin_line_numbers)
    return PipelineResult(source_name, source_text, rearrangement, assembly)


def print_diagnostics(result: PipelineResult, stream: TextIO | None = None) -> None:
    """R8: report errors on the console with their line numbers."""
    stream = stream or sys.stdout
    for error in result.assembly.errors:
        print(error.console_text(), file=stream)
    print(f"{result.assembly.error_count} error(s), {result.assembly.warning_count} warning(s)",
          file=stream)


def output_paths(out_dir: Path, stem: str) -> dict[str, Path]:
    return {
        "object": out_dir / f"{stem}_student_obj.txt",
        "rearranged": out_dir / f"{stem}_student_rearranged.txt",
        "trace": out_dir / f"{stem}_student_trace.txt",
    }


def write_outputs(result: PipelineResult, out_dir: Path, stem: str, spaced: bool = False,
                  include_trace: bool = False) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = output_paths(out_dir, stem)
    paths["object"].write_text(result.assembly.object_text(spaced), encoding="utf-8")
    paths["rearranged"].write_text(result.rearrangement.rearranged_text, encoding="utf-8")
    if include_trace:
        paths["trace"].write_text(render_trace(result), encoding="utf-8")
    else:
        del paths["trace"]
    return paths
