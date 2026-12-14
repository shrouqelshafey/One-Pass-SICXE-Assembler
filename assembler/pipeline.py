""" the role of the pipeline file is to take the original code and rearrenge it. 
 then convert the rearranged code into machine code, check if there are errors, and save the results in files
"""

import sys
from dataclasses import dataclass

from .engine import Assembler
from .rearrange import rearrange
from .trace import render_trace


@dataclass #this class stores the assembly of the entire assembly process
class PipelineResult:
    source_name: str #the name of the original file.
    source_text: str #the original code text.
    rearrangement: object     # result after rearranging the code.
    assembly: object          # converted machine code after assembling the rearranged code.


def run_pipeline(source_text, source_name="SOURCE"): #The function takes the original code and 
 #sends it to rearrange().
 #The rearrangement function organizes the code and gives us a new version.
    rearranged = rearrange(source_text) 
    assembly = Assembler().assemble(rearranged.rearranged_text, rearranged.origin_line_numbers)
    return PipelineResult(source_name, source_text, rearranged, assembly)


def print_diagnostics(result, stream=None):
    #prints the errors
    stream = stream or sys.stdout
    for error in result.assembly.errors:
        print(error.text(), file=stream)
    print(f"{result.assembly.error_count} error(s), {result.assembly.warning_count} warning(s)", file=stream)


def write_outputs(result, out_dir, stem, spaced=False, include_trace=False):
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
# this function saves the assembler's results into files. 
# it saves the object program and rearranged source code,
# and saves the trace file. 
# finally, it returns the locations of these files."