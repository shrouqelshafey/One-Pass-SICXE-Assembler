"""
pipeline.py - runs the whole thing (used by the command line AND the GUI):

    original source --(R1 rearrange)--> rearranged source --(one pass)--> object program + trace
"""

import sys
from dataclasses import dataclass

from .engine import Assembler
from .rearrange import rearrange
from .trace import render_trace


@dataclass
class PipelineResult:
    source_name: str
    source_text: str
    rearrangement: object     # rearrange.RearrangementResult
    assembly: object          # engine.AssemblyResult


def run_pipeline(source_text, source_name="SOURCE"):
    rearranged = rearrange(source_text)
    assembly = Assembler().assemble(rearranged.rearranged_text, rearranged.origin_line_numbers)
    return PipelineResult(source_name, source_text, rearranged, assembly)


def print_diagnostics(result, stream=None):
    """R8: print every error with its line number on the console."""
    stream = stream or sys.stdout
    for error in result.assembly.errors:
        print(error.text(), file=stream)
    print(f"{result.assembly.error_count} error(s), {result.assembly.warning_count} warning(s)", file=stream)


def write_outputs(result, out_dir, stem, spaced=False, include_trace=False):
    """Write <stem>_student_obj.txt, <stem>_student_rearranged.txt (and the trace if asked)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "object": out_dir / f"{stem}_student_obj.txt",
        "rearranged": out_dir / f"{stem}_student_rearranged.txt",
    }
    paths["object"].write_text(result.assembly.object_text(spaced), encoding="utf-8")
    paths["rearranged"].write_text(result.rearrangement.rearranged_text, encoding="utf-8")
    if include_trace:
        paths["trace"] = out_dir / f"{stem}_student_trace.txt"
        paths["trace"].write_text(render_trace(result), encoding="utf-8")
    return paths
