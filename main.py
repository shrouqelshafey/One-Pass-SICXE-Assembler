"""One-Pass SIC/XE Assembler - entry point.

    python main.py                         launch the GUI
    python main.py input/TESTFW.txt        launch the GUI with a file loaded
    python main.py --cli input/TESTFW.txt  assemble from the command line
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from assembler.pipeline import print_diagnostics, run_pipeline, write_outputs

PROJECT_DIR = Path(__file__).resolve().parent


def run_cli(source: Path, out_dir: Path, spaced: bool, trace: bool) -> int:
    try:
        text = source.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cannot read {source}: {exc}", file=sys.stderr)
        return 2
    result = run_pipeline(text, source.name)
    print("\n".join(result.rearrangement.report_lines()))
    print()
    print(result.assembly.object_text(spaced), end="")
    print()
    print_diagnostics(result)
    paths = write_outputs(result, out_dir, source.stem, spaced=spaced, include_trace=trace)
    for kind, path in paths.items():
        print(f"{kind:<11} -> {path}")
    return 1 if result.assembly.error_count else 0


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


if __name__ == "__main__":
    sys.exit(main())
