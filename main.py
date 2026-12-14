"""The main.py file is the entry point of the entire assembler project. 
It is the file that starts the program and allows the user to choose between running the assembler
 through the GUI (Graphical User Interface) or the CLI (Command Line Interface).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from assembler.pipeline import print_diagnostics, run_pipeline, write_outputs


#This gets the location of the project folder. 
# It is used to determine where the output folder should be created by default.

PROJECT_DIR = Path(__file__).resolve().parent

## This function runs the assembler through the command line, without opening the GUI.
def run_cli(source: Path, out_dir: Path, spaced: bool, trace: bool) -> int:
    try:
        text = source.read_text(encoding="utf-8") #The program tries to read the assembly source file.
       #if it cannot read the file, it displays an error message and returns 2
    except OSError as exc:
        print(f"cannot read {source}: {exc}", file=sys.stderr)
        return 2
    result = run_pipeline(text, source.name) 
      #This sends the source code to the pipeline, which:
       # Rearranges the source code.
      # Runs the assembler.
      # Collects the results.
    print("\n".join(result.rearrangement.report_lines()))
    print()
    print(result.assembly.object_text(spaced), end="")
    print()
    print_diagnostics(result)
    paths = write_outputs(result, out_dir, source.stem, spaced=spaced, include_trace=trace)
    for kind, path in paths.items():
        print(f"{kind:<11} -> {path}")
    return 1 if result.assembly.error_count else 0

"""The def main() function reads and processes the arguments entered by the user,
then decides how to run the assembler. If the user selects CLI mode, it calls run_cli();
otherwise, it launches the GUI. It also handles possible errors 
and returns an exit code indicating the program's status."""

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-pass assembler for the modified SIC/XE machine")
    parser.add_argument("source", nargs="?", type=Path, help="assembly source file")
    parser.add_argument("--cli", action="store_true", help="assemble without opening the GUI")
    parser.add_argument("-o", "--out", type=Path, default=PROJECT_DIR / "output",
                        help="output folder (default: ./output)")
    parser.add_argument("--spaced", action="store_true",
                        help="put blanks between record fields (default: compact, like the "
                             "instructor's TESTFW_obj.txt)")
    parser.add_argument("--trace", action="store_true",
                        help="also write an optional text trace (the GUI is the primary trace)")
    args = parser.parse_args(argv)

    if args.cli:
        if args.source is None:
            parser.error("--cli needs a source file")
        return run_cli(args.source, args.out, args.spaced, args.trace)

    try:
        from gui.main_window import launch
    except ModuleNotFoundError as exc:
        print(f"The GUI needs PySide6 ({exc}). Install it with: pip install -r requirements.txt\n"
              f"or use: python main.py --cli <source>", file=sys.stderr)
        return 3
    except ImportError as exc:
        print(f"PySide6 is installed but could not be loaded ({exc}).\n"
              f"This usually means another Qt installation (for example Anaconda's) is clashing "
              f"with it.\nCreate a clean environment and install PySide6 there:\n"
              f"    conda create -n sicxe python=3.12 -y\n"
              f"    conda activate sicxe\n"
              f"    pip install -r requirements.txt\n"
              f"The command line works meanwhile: python main.py --cli <source>", file=sys.stderr)
        return 3
    return launch(args.source, args.out)

#it checks whether main.py is being executed directly.
#If it is, the program calls main() and exits using the returned exit code.
if __name__ == "__main__":
    sys.exit(main())