# One-Pass SIC/XE Assembler

A one-pass, assemble-and-load assembler for a **modified SIC/XE machine**, written in Python, with a PySide6 GUI that shows the state of the assembler after every line.

The output for the course test program (`TESTFW.txt`) matches the instructor's expected object file exactly.

## Features

- **All six instruction formats**, including the two new ones:
  - **Format 5** (`ADDK`, `SUBK`): register + 8-bit constant → `ADDK X,5` = `F81005`
  - **Format 6** (`&` prefix): 16-bit direct address, n = i = 0 → `&LDA RESULT` = `000002`
- **One pass:** a label used before it's defined gets dummy zeros, then a **correction T record** when the label is reached.
- **Literals** (`=C'EOF'`, `=X'01'`) with pools at `LTORG` and `END`.
- **Relocation mask** in half-byte units: `01F` (format 4), `00F` (format 6), `03F` (WORD).
- **Source rearrangement (R1):** variables move to the top, but only if no format 3 instruction goes out of range.
- **Error reporting (R8):** a bad line produces no code, but LOCCTR still advances.
- **Trace (R7):** a snapshot after every line, shown in the GUI or written to a text file.
  
## The GUI

The PySide6 interface replaces the classic trace file. You can watch the assembler work line by line and inspect every table at any moment. The header always shows the file name, whether it assembled cleanly, and the program's start address, length and entry point.

### Execution trace (R7)

![Execution trace](docs/screenshots/1-execution-trace.png)

The heart of the GUI.
- **Left:** the rearranged source with each line's LOCCTR and the object code it produced. Click any line to jump to it.
- **Right:** the state *after* the selected line: LOCCTR before → after, the statement, and the bytes produced.
- **Activity tabs:** *What happened* (labels defined, forward references, flushes, corrections) and *Errors at this line*.
- **Bottom tabs:** the H/T/E records produced so far, with correction records in purple and the open T record marked, plus SYMTAB and LITTAB exactly as they were at that step.
- **Navigation:** First / Previous / Next / Last, a slider, and Play with adjustable speed.

### Rearrangement (R1)

![Rearrangement](docs/screenshots/2-rearrangement.png)

- **Top:** the original and rearranged sources side by side, with line numbers and syntax highlighting.
- **Middle table:** one row per labeled data definition: original and new line, original and new address, and whether it moved. Green = moved, amber = kept in place.
- **Decision details:** select a row to see the rule that decided it, or the exact instruction that would have gone out of range.

### Object program

![Object program](docs/screenshots/3-object-program.png)

- **Records table:** every H, T and E record in production order (never sorted), with start address, length, relocation mask and object code.
- **Correction records** are highlighted in purple so you can see which dummy zeros they fix. Hover a row to see the mask in bits.
- **Object file:** the final file in the compact format. You can copy it to the clipboard, save it, or switch to a spaced view for reading.

### Symbol and literal tables

![Symbol and literal tables](docs/screenshots/4-symbol-literal-tables.png)

- **SYMTAB:** every label with its address, whether it's defined, and any forward references still waiting for it. Undefined symbols show in red.
- **LITTAB:** every literal with its value, length, address and whether its pool has been placed. The pool order is the order of first use.
- **Details panel:** select a symbol to see its pending references.

### Summary and export

![Summary and export](docs/screenshots/5-summary-export.png)

- **Summary:** program facts (name, start, length, entry point, number of symbols, literals, T and correction records, errors), the rearrangement report and the final object program.
- **Export buttons:** save the object program, rearranged source, error report, symbol table and literal table, or all of them at once.

## Architecture

The source goes in at the top. Each file hands its result to the next. Dashed lines are helper files used along the way.

```mermaid
flowchart TD
    SRC["TESTFW.txt<br/>assembly source"] --> PIPE["main.py + pipeline.py<br/>start and run everything"]
    PIPE --> RE["rearrange.py<br/>R1: variables to the top"]
    RE --> ENG["engine.py<br/>one pass · SYMTAB · LITTAB<br/>dummy zeros → corrections"]
    RE --> RS["Rearranged source"]
    PARSER["parser.py<br/>splits a line into fields"] -.-> RE
    STMT["statement.py<br/>format, size, line errors"] -.-> RE
    PARSER -.-> ENG
    STMT -.-> ENG
    ENC["encoder.py<br/>bytes of formats 1–6"] -.-> ENG
    ERR["errors.py<br/>error types (R8)"] -.-> ENG
    REC["records.py<br/>T records, cuts, mask"] -.-> ENG
    TR["trace.py<br/>snapshot per line"] -.-> ENG
    ENG --> OBJ["Object program<br/>H, T, E records"]
    ENG --> TRC["Trace file + GUI"]

    classDef mariam fill:#dbeafe,stroke:#2563eb
    classDef noor fill:#fde2d8,stroke:#ea580c
    classDef pair fill:#d1fae5,stroke:#1e3a5f,stroke-width:2px
    classDef jomana fill:#e2e8f0,stroke:#1e3a5f
    class PARSER,STMT,ENC mariam
    class RE,ERR noor
    class ENG pair
    class PIPE,REC,TR jomana
```

### Following one line through the code

Take `JEQ DONE`, where `DONE` isn't defined yet:

1. `parser.py` splits it → op `JEQ`, operand `DONE`
2. `statement.py` → format 3, 3 bytes
3. `engine.py` → `DONE` is unknown, so it's added to DONE's waiting list
4. `encoder.py` → dummy zeros `332000`
5. `records.py` → added to the open T record

When `DONE RSUB` is reached, the engine defines `DONE = 000024`, closes the T record, and writes the correction `T000018 03 000 332009`.

## Team and responsibilities

| Member | Part | Files | Requirements |
|---|---|---|---|
| **Mariam** | Reading lines and building the bytes | `optab.py`, `opcodes.txt`, `parser.py`, `statement.py`, `encoder.py` | R3 |
| **Noor** | Rearrangement and errors | `rearrange.py`, `errors.py` | R1, R8 |
| **Shrouq** | The one-pass engine | `engine.py` | R2, R4, R5 |
| **Joumana** | Records, mask, trace and GUI | `records.py`, `trace.py`, `pipeline.py`, `main.py`, `gui/` | R6, R7 |

### Mariam: reading lines and building the bytes
Turns text into bytes.
- **`parser.py`** splits each line into label, operation, operand and comment.
- **`statement.py`** decides the format from the prefix: none = 3, `+` = 4, `&` = 6, and ADDK/SUBK = 5. It also computes each statement's size and catches line-level errors, such as `#` in format 6 or a format 5 constant above 255.
- **`encoder.py`** builds the exact bits of every format, including PC-relative displacements in 12-bit two's complement.

### Noor: rearrangement and errors
Runs before assembly and decides what counts as a mistake.
- **`rearrange.py`** moves labeled RESW/RESB/BYTE/WORD-number definitions to just after START. Before each move it recomputes every address and checks that no format 3 instruction leaves the −2048..2047 range. `WORD <label>` never moves.
- **`errors.py`** defines every error type. A bad line produces no code, but LOCCTR still moves forward.

### Shrouq: the one-pass engine
The heart of the assembler.
- **`engine.py`** reads the source once and keeps LOCCTR, SYMTAB and LITTAB.
- **Forward references:** a label used before it's defined gets dummy zeros and joins that label's waiting list. When the label is defined, the open T record is closed and one correction record is written per waiting instruction, oldest first.
- **Literal pools:** literals are placed at LTORG/END in order of first use, followed by their corrections.

### Jomana: records, mask, trace and GUI
Everything that comes out.
- **`records.py`** builds the H/T/E records and cuts a T record when:
  - memory is reserved (RESW/RESB);
  - it reaches 1E bytes;
  - right after an item holding a final address;
  - before correction records.

  It also computes the half-byte relocation mask.
- **`trace.py`** saves a frozen snapshot of all tables after every line.
- **`gui/`** displays those snapshots step by step; it never assembles anything itself.

## Project structure

```
main.py                 entry point (GUI, or --cli for the terminal)
assembler/
  opcodes.txt, optab.py  opcode table and registers
  parser.py              split a line into fields
  statement.py           format, size and line errors
  encoder.py             bytes of formats 1–6 and WORD
  rearrange.py           R1 source rearrangement
  engine.py              the one pass
  records.py             H/T/E records, T-record cutting, mask
  trace.py               snapshots and the text trace
  errors.py              error types
  pipeline.py            runs everything and writes the output files
gui/                     PySide6 interface
tests/                   pytest suite (154 tests)
input/TESTFW.txt         course test program
output/                  generated object program, rearranged source, trace
samples/                 extra demo programs (errors, blocked moves, all formats)
```

## Getting started

```bash
pip install -r requirements.txt               # PySide6 (GUI) + pytest
python main.py input/TESTFW.txt               # open the GUI
python main.py --cli input/TESTFW.txt         # results in the terminal
python main.py --cli input/TESTFW.txt --trace # also write the trace file
python -m pytest                              # run the tests
```

> Using Anaconda? Create a clean environment first (`conda create -n sicxe python=3.12`) to avoid Qt DLL conflicts.

## Example: TESTFW output

```
HTESTFW000000000028
T000000020004F4B
T0000050303F000002
T0000080701F0100050F100002
T00000F0300F000002
T000012120000C00001B2000332000000000C0B410F81005
T0000120300F0C0024
T00001803000332009
T00001B0303F000024
T000024040004F000001
T000015030001B200F
E000008
```

## Team

Shrouq · Noor · Mariam · Jomana
