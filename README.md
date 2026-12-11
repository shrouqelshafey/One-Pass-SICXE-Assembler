# One-Pass SIC/XE Assembler (modified machine)

A one-pass, assemble-and-load assembler for the modified SIC/XE machine described in
the project specification (*Project: One-Pass SIC/XE Assembler*). It has a desktop GUI that
replaces the trace file (bonus) and shows the full R7 trace interactively.

Author: Shrouq

## 1. Features

| Requirement | What is implemented |
|---|---|
| R1 Rearrangement | Labeled RESW/RESB/BYTE/WORD-decimal moved after START in original order. WORD with a label operand, unlabeled data, instructions, LTORG and END never move. A move is refused if any format 3 reference that was in PC-relative range would go out of range. The blocking instruction is reported. |
| R2 Tables | One LOCCTR, SYMTAB (address, defined flag, forward-reference list) and LITTAB (text, length, address, placed flag, forward-reference list) |
| R3 Encoding | Formats 1, 2, 3, 4, **5** (ADDK/SUBK) and **6** (`&` prefix), WORD, BYTE, literal pools |
| R4 Forward references | Dummy zeros, oldest-first reference lists, a flush when a symbol is defined, then one correction T record per reference. A correction is refused when it is out of range. Undefined symbols are reported at END. |
| R5 Literals | `=C'..'` / `=X'..'`, one entry per identical text, pools at LTORG and END in first-use order, literal corrections, backward references to placed pools |
| R6 Records | H/T/E in production order. Regular cuts: RESW/RESB, or the record reaching 1E (30) bytes. Extra cuts required by R6: right after an item holding a final address (mask ≠ 000), and before the correction records when a forward reference is resolved. 12-bit **half-byte** relocation mask (01F / 00F / 03F / 000) |
| R7 Trace | Each line's state is stored in an immutable snapshot and browsed in the GUI. An optional text trace export is also available. |
| R8 Errors | Every listed error, with the line number, in the GUI and on the console. An erroneous statement produces no code but still advances LOCCTR. |

## 2. Requirements

* Python 3.10 or newer
* PySide6 (GUI only) and pytest (tests only): `pip install -r requirements.txt`

The assembler engine (`assembler/`) uses only the Python standard library, so the command
line works without PySide6.

## 3. Installation

```bash
cd OnePassSICXE
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## 4. Running

### GUI

```bash
python main.py                      # empty window
python main.py input/TESTFW.txt     # opens and assembles the file
```

1. **Load a source:** use *Open...* (Ctrl+O) or the *Samples* menu. The source appears in the *Source* tab, where you can also edit it.
2. **Assemble:** press **F5**, or click *Assemble*. The window then:
   * runs the real R1 rearrangement and the one-pass engine;
   * prints the errors to the console;
   * fills every tab.
3. **Rearrangement (R1) tab:** shows the original and rearranged sources side by side, with one row per variable: moved or not, its original and new address, and the reason. Select a row to see the blocking instruction and its displacement before and after the move.
4. **Execution trace (R7) tab:** this replaces the trace file.
   * **Navigation:** *First*, *Previous*, *Next* and *Last* (Ctrl+Home, Ctrl+Left, Ctrl+Right, Ctrl+End). You can also use the step box or the slider, or click any line of the listing.
   * **Playback:** *Play*/*Pause* (Ctrl+P) and *Stop*, with four speeds.
   * **What each step shows:**
     * the line number, the original line and LOCCTR (before → after);
     * the statement and the object code it produced;
     * the bytes produced, including correction records;
     * "What happened": definitions, flushes, corrections, pool placement;
     * the errors on that line;
     * the full SYMTAB and LITTAB as they were after that line;
     * every H/T record produced so far, with the open T record marked **OPEN**, corrections in purple, and the E record at END.
   * The H length shows `000000` until END, as R7 allows.
5. **Symbol & literal tables tab:** shows the final SYMTAB and LITTAB. Undefined symbols are red, and selecting one shows its pending references.
6. **Object program tab:** a records table (type, start, length, mask, code, and whether the record is a correction) plus the raw object file. You can copy it to the clipboard or save it. Files are written in the compact layout of the instructor's `TESTFW_obj.txt` (`HTESTFW000000000028`); a checkbox shows blanks between fields for reading.
7. **Errors tab:** shows the severity, line, original line, type, item, message and effect on the code. Double-click an error to open that step in the trace.
8. **Summary & export tab:** shows the program facts. *Export all outputs...* writes the files below to a folder you choose:
   * `<name>_student_obj.txt`
   * `<name>_student_rearranged.txt`
   * the error report, SYMTAB, LITTAB and summary.

### Command line

```bash
python main.py --cli input/TESTFW.txt            # writes output/TESTFW_student_obj.txt
                                                 #    and output/TESTFW_student_rearranged.txt
python main.py --cli input/TESTFW.txt --trace    # also output/TESTFW_student_trace.txt
python main.py --cli prog.txt -o out --spaced    # other folder, blanks between fields
```

The exit code is 0 when there are no errors, 1 when there are assembly errors and 2 when the file is unreadable.

## 5. Input format

The parser is free-form: fields are separated by blanks or tabs, and fixed columns are not needed.

```
LABEL   OPERATION   OPERAND     comment
```

* A label starts in column 1. A line that starts with a blank has no label.
* A line whose first non-blank character is `.` is a comment.
* `C'...'` constants may contain blanks.
* An instruction that takes no operand (RSUB, format 1, LTORG) treats the rest of the line as a comment.
* Prefixes: `+` gives format 4 and `&` gives format 6. Format 5 (ADDK, SUBK) uses no prefix.
* Numbers in operands are decimal, except the START operand, which is hexadecimal.

> **Verified against TESTFW.txt:** `input/TESTFW.txt` assembles to an object file that is
> byte-for-byte identical to the instructor's `TESTFW_obj.txt` (kept in
> `tests/expected/TESTFW_obj.txt` and checked by `tests/test_integration.py`).

The opcode table is in `assembler/opcodes.txt`. It is the standard SIC/XE table without SIO,
HIO and TIO, plus ADDK (F8) and SUBK (F9). To use the instructor's table, edit this file.

## 6. Tests

```bash
python -m pytest              # all tests
python -m pytest -v tests/test_formats.py
```

The expected values in the tests were derived by hand from the specification. Comments in
the test files show the bit layouts. `tests/test_gui.py` drives the real GUI off-screen and is
skipped when PySide6 is not installed.

## 7. Project layout

```
main.py                     entry point (GUI / --cli)
assembler/                  engine (no GUI dependency)
  opcodes.txt, optab.py     the opcode table (OPTAB) and register numbers
  parser.py                 splits a line into label / operation / operand / comment
  statement.py              decides each line's format and size, checks operand errors
  encoder.py                builds the bytes of formats 1-6 and WORD
  rearrange.py              R1: moves the variables to the top
  engine.py                 the one pass: LOCCTR, SYMTAB, LITTAB, forward references, literals
  records.py                H/T/E records, when a T record is cut, the relocation mask
  trace.py                  snapshot after every line (R7) and the text trace
  errors.py                 the error types (R8)
  pipeline.py               runs R1 then the engine, writes the output files
gui/                        PySide6 interface (view_models.py is Qt-free and tested)
tests/                      pytest suite
samples/                    demonstration programs and their outputs
input/                      put TESTFW.txt here
output/                     generated TESTFW_student_*.txt
report/Project_Report.md    project report
```

## 8. Known limitations

* The instructor's opcode table was not supplied; `assembler/opcodes.txt` holds the standard
  table without SIO/HIO/TIO plus ADDK/SUBK. TESTFW.txt (which uses LDA, STA, ADD, JEQ,
  FLOAT, CLEAR, ADDK, RSUB) matches the expected output with it.
* BASE, NOBASE, EQU, ORG, USE, CSECT and expressions are rejected, as the specification requires.
* Early-delivery bonus: the deadline stated in the specification is 8 December 2026.
