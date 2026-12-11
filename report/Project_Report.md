# One-Pass SIC/XE Assembler: Project Report

**Student:** Shrouq
**Course project:** One-Pass SIC/XE Assembler (modified SIC/XE machine)
**Bonus attempted:** graphical interface instead of the trace file
**Early delivery:** the specification's early-delivery date is 8 December 2026. Claim this bonus only if the submission is made by that date.

---

## 1. Overview

The program assembles a source file for the modified SIC/XE machine in two stages:

1. **R1 rearrangement.** The original source is reordered so that variable definitions come first. The result is written to `<name>_student_rearranged.txt`.
2. **One pass.** The rearranged source is read exactly once, line by line, assemble-and-load style:
   * an undefined symbol is written as dummy zeros;
   * a correction T record rewrites the instruction when the symbol is defined;
   * literals are pooled at LTORG and END;
   * T records carry a 12-bit relocation mask in half-byte units.

After every line, the engine stores an immutable snapshot of its whole state. The GUI shows these snapshots, so it replaces the R7 trace file. An optional text export of the same snapshots is available for anyone who wants the file.

## 2. Architecture

```
source --> parser.py --> statement.py --> rearrange.py (R1) --> engine.py (one pass)
                         (format, size,                         |   uses encoder.py (bytes)
                          line errors)                          |   uses records.py (H/T/E, mask)
                                                                |   uses trace.py   (snapshot per line)
                                                                v
                                                   object program + trace
pipeline.py runs everything; it is used by both main.py --cli and the GUI.
```

| File | Lines | What it does |
|---|---|---|
| optab.py + opcodes.txt | 53 | the opcode table and register numbers |
| parser.py | 133 | splits a line into fields |
| statement.py | 343 | format, size and line errors of a statement |
| encoder.py | 128 | bytes of formats 1-6 and WORD |
| rearrange.py | 313 | R1 |
| engine.py | 474 | the one pass (most of it comments) |
| records.py | 134 | H/T/E records, cutting, mask |
| trace.py | 161 | snapshots and the text trace |
| errors.py | 67 | error types |
| pipeline.py | 49 | runs everything, writes files |

The modules are split by responsibility:

* **No GUI dependency in the engine.** The engine (`assembler/`) imports nothing from the GUI.
* **No encoding in the GUI.** The GUI (`gui/`) contains no encoding logic. `gui/view_models.py` only turns snapshots into rows of text, and it has its own tests.
* **One size definition.** `statement.py` is the only place that decides a statement's format and size, and the only place that finds context-free errors. The R1 address simulation and the engine both use it, so they cannot disagree. A test also compares the two address calculations on every sample program.
* **Pure encoder.** `encoder.py` only does arithmetic on bits. The same function encodes an instruction the first time (with dummy zeros) and again in its correction record.

## 3. Source rearrangement (R1)

Definitions:

* A **variable definition** is a labeled RESW, RESB, BYTE, or WORD with a decimal constant.
* A WORD whose operand is a label is never moved.
* Unlabeled data is never moved.
* START stays first and END stays last. Instructions and LTORG keep their order.

**Algorithm.**

1. Compute the original layout with `compute_layout` in `rearrange.py`. This gives the address of every statement, symbol and literal. Literal pools are sized exactly as the engine sizes them.
2. Record every PC-relative format 3 reference. Mark which ones assemble, meaning their displacement is within −2048..2047 in the original layout.
3. Examine the candidates in original order. For each candidate, lay out the arrangement *START, already accepted moves, this candidate, everything else in original order*.
4. The candidate is accepted only if every reference that assembled in the original layout still assembles in this layout.
5. If a reference breaks, the candidate stays in place. The report records the first broken reference, preferring one that refers to the candidate itself. It gives the instruction's line, text, target, and the displacement before and after the move.

**Why every reference is checked, not only the candidate's.** Moving a variable to the top shifts all statements between the top and its old place. An instruction in that region moves away from the variables that were already moved to the top. So moving `BIG` can push a reference to an already-moved `SMALL` out of range. `samples/SAMPLE_BLOCKED.txt` and `test_move_that_breaks_an_already_moved_variable_is_refused` show this case.

Two more rules apply:

* Instruction formats are never changed. A test confirms that the sequence of operations and prefixes is identical before and after the move.
* The E record uses the END operand's address. If END has no operand, it uses the address of the first instruction statement. The START address is not used.

## 4. Instruction formats (R3)

| Fmt | Bytes | Encoding | Relocation |
|---|---|---|---|
| 1 | 1 | opcode | 000 |
| 2 | 2 | opcode, r1, r2 (SHIFT n is stored as n−1, SVC n in r1) | 000 |
| 3 | 3 | opcode+n i, x b p e, 12-bit disp. Symbols and literals are always PC-relative (no BASE). `#n` and plain numbers 0..4095 are direct. | 000 |
| 4 | 4 | opcode+n i, x b p e=1, 20-bit address | 01F when the field holds a symbol or literal address, else 000 |
| 5 | 3 | F8/F9, register<<4, constant (0..255). Allowed registers: A X L B S T | 000 |
| 6 | 3 | opcode with n=i=0, 16-bit address (0000..FFFF). `,X`, `#` and `@` are errors. | 00F when the field holds a symbol or literal address, else 000 |

Every format 3 and format 4 instruction sets n or i, or both. The combination n = i = 0 only ever appears in format 6.

## 5. Tables (R2)

* **SYMTAB.** Each entry holds: name, address, defined flag, the line where it was defined, and its pending references.
* **Forward references.** A forward reference is stored as a `ForwardRef`. It holds everything needed to rebuild the item:
  * kind (instruction or WORD) and target;
  * address and size;
  * format, opcode, addressing mode and indexed flag;
  * line and statement text.
* **LITTAB.** Each entry holds: the exact literal text (the key), its bytes, length, address, placed flag and pending references. Insertion order is the pool order.

## 6. Forward references and correction records (R4)

* **Using an undefined symbol.**
  1. The instruction is written with its real opcode and n, i, x bits. Format 3 sets p=1 and format 4 sets e=1.
  2. The address field is filled with zeros. The relocation bit is 0, so no mask is set.
  3. A reference is appended to the symbol's list.
  4. This does **not** cut the record. The specification's example `T 001003 0B 01F 010005 0F100000 0F101000` holds a dummy-zero `+STA` followed by another item.
* **When the label is reached.** This happens before the labeled statement is assembled.
  1. The symbol is defined.
  2. The open T record is flushed.
  3. One correction T record is written per reference, oldest first. Each correction holds the whole instruction, starting at its address.
  4. The masks are: format 3 → 000, format 4 → 01F, format 6 → 00F, WORD → 03F.
* **When a correction is impossible.** A format 3 displacement out of range, or a format 6 address above FFFF, is reported. The error is attached to the referring line and notes the line where it was detected. No correction is written.
* **At END.** Every symbol that is still undefined is an error. The error lists all of the symbol's references.

## 7. Literal pools (R5)

* **Before the pool is placed.** The first reference to a literal is a forward reference, written as dummy zeros. Later references before the pool is placed join the same list.
* **At LTORG or END.** The engine:
  1. places the unplaced literals in order of first use, as ordinary bytes with mask 000;
  2. flushes the T record;
  3. writes the corrections literal by literal, and within each literal reference by reference.
* **After the pool is placed.** A reference to the literal is a backward reference. It is encoded directly, so format 4 gives mask 01F and format 6 gives mask 00F.

## 8. Object records and the relocation mask (R6)

The record layout is:

* `H name(6) start(6) length(6)`
* `T start(6) length(2) mask(3) code...`
* `E entry(6)`

Records are written in production order and never sorted.

The open T record is closed and a new one started in these cases.

**Regular cuts** (as studied in class):

* RESW / RESB (the next item is not contiguous);
* the record reaching 1E (30) bytes.

**Extra cuts required by R6:**

* right after an item whose relocation bit is 1 (a format 4, format 6 or WORD item holding a final address);
* when a forward reference is resolved (symbol defined, or literal pool placed), before its correction records.

Writing an item with dummy zeros does **not** cut the record. The record is also closed at END, and after an erroneous statement (it advanced LOCCTR without bytes, so the next item is not contiguous).

**Check against the instructor's TESTFW output.** Every cut in `TESTFW_obj.txt` falls under one of these rules:

| Record | Why it ends there |
|---|---|
| `T000000 02 000 4F4B` | `RESULT RESW 1` (regular cut) |
| `T000005 03 03F 000002` | `WORD RESULT` holds a final address (03F) |
| `T000008 07 01F 010005 0F100002` | `+STA RESULT` holds a final address (01F) |
| `T00000F 03 00F 000002` | `&LDA RESULT` holds a final address (00F) |
| `T000012 12 000 0C0000 1B2000 332000 000000 C0 B410 F81005` | `DONE` is defined: flush before its corrections. The three dummy-zero items did not cut it. |
| `T000012 03 00F 0C0024`, `T000018 03 000 332009`, `T00001B 03 03F 000024` | correction records for DONE, oldest first |
| `T000024 04 000 4F0000 01` | LTORG: pool written, then flush before the literal correction |
| `T000015 03 000 1B200F` | literal correction (disp = 27 − 18 = F) |

An item is never split across records.

**The mask.** The mask's last bit lines up with the record's last hex digit. Because the record is cut right after a relocatable item, only the last item can be marked. The mask therefore has the last 5, 4 or 6 bits set (01F, 00F, 03F). This reproduces the specification's example exactly (`test_specification_example_record`).

## 9. GUI design (R7 bonus)

The GUI is a PySide6 desktop application with a dark IDE theme. It has seven tabs:

1. **Source.** An editable source editor with line numbers and syntax highlighting. The highlighting uses the real parser, so colours match assembly. The rearranged source is shown beside it.
2. **Rearrangement (R1).** The original and rearranged sources, plus a decision table with original and new lines and addresses and the reason for each decision. Selecting a row shows details, including the blocking instruction's displacement before and after the move.
3. **Execution trace (R7).**
   * Navigation: first, previous, next and last; a step box; a slider; play, pause and stop with four speeds; click any listing line to jump to it.
   * For the selected step: line, original line, LOCCTR before and after, statement, the object code produced, the bytes produced (corrections shown separately), a "what happened" log, and the errors on that line.
   * The full SYMTAB and LITTAB at that step.
   * All H and T records so far, with the open record marked OPEN and corrections highlighted. The E record appears at END.
4. **Symbol and literal tables.** The final state, with undefined symbols in red and details for the selected symbol.
5. **Object program.** A records table with the mask bits in a tooltip, the raw object file, copy to clipboard, save, and the spaced or compact layout.
6. **Errors.** Severity, line, original line, type, item, message and effect. Double-click an error to open its trace step.
7. **Summary and export.** Program facts, plus export of the object program, rearranged source, error report, SYMTAB, LITTAB and summary.

The GUI only reads results from `pipeline.run_pipeline`, the function the command line also uses. Snapshots are frozen dataclasses made of tuples. Moving backwards through them reads stored states and cannot change the result.

## 10. Error handling (R8)

| Error | Kind |
|---|---|
| Duplicate label (first definition kept) | `DUPLICATE_LABEL` |
| Unknown instruction | `UNKNOWN_INSTRUCTION` |
| BASE, NOBASE, EQU, ORG, USE, CSECT | `UNSUPPORTED_DIRECTIVE` |
| Bad operand: syntax, expressions, register lists, value ranges, WORD range, RESW/RESB count | `BAD_OPERAND` |
| Undefined symbol at END | `UNDEFINED_SYMBOL` |
| Format 3 displacement outside −2048..2047, found immediately or at correction time | `F3_DISPLACEMENT_RANGE` |
| Format 5 constant | `F5_CONSTANT` |
| Format 5 register | `F5_REGISTER` |
| Format 6 address above FFFF, found immediately or at correction time | `F6_ADDRESS_RANGE` |
| Format 6 `,X` | `F6_INDEXED` |
| Format 6 `#` | `F6_IMMEDIATE` |
| Format 6 `@` | `F6_INDIRECT` |
| Wrong prefix (anything other than `+`/`&`, combined prefixes, prefix on a directive) | `WRONG_PREFIX` |
| Prefix on format 1, 2 or 5 | `PREFIX_FORMAT1/2/5` |
| Odd hex digits in `X'..'` | `ODD_HEX_DIGITS` |
| Missing END, START not first, invalid label | `SYNTAX` |

**What happens to an erroneous statement:**

* It produces no bytes.
* LOCCTR still advances by the size the statement would have had:
  * an unknown instruction counts as 3 bytes, or 4 with `+`;
  * a bad X constant counts as ceil(digits ÷ 2) bytes.
* The next item is not contiguous with the open record, so a new T record starts and later addresses are unaffected.

Errors are shown in the GUI and printed on the console. Each one carries the rearranged line number and the original line number.

## 11. Interpretations and open points

These points are not fully settled by the specification. The table records the choice made for each one so it can be confirmed.

| # | Point | Choice |
|---|---|---|
| 1 | Does a dummy-zero item cut the T record? | No. This is consistent with the specification's example record. The flush happens when the symbol is resolved, before the corrections. |
| 2 | Flush when any label is defined? | Only when that symbol has pending references. Flushing at every label would only fragment the records. |
| 3 | Maximum T record length | 1E (30) bytes, confirmed by the instructor. |
| 4 | Format 3 references that were out of range in the original layout | They do not block a move. Rule 3 says "was in range in the original layout". |
| 5 | Variables whose label is defined twice | Not moved. Moving one would change which definition counts as the duplicate. |
| 6 | Format 3 numeric operand (`LDA 100`, `#5`) | Direct, with b = p = 0 and range 0..4095. Format 4 and format 6 numeric operands are constants with mask 000. |
| 7 | Entry point without an END operand | The first instruction statement. |
| 8 | Symbol case | Symbols are case-insensitive and stored in upper case. Literals are identified by their exact text. |
| 9 | Object file layout | Compact, no blanks (as in the instructor's `TESTFW_obj.txt`). `--spaced` and a GUI checkbox give the layout with blanks. |
| 10 | Program name and SYMTAB | The program name is not entered in SYMTAB. `END <program name>` uses the START address. |
| 11 | Unknown instruction size | 3 bytes, or 4 with `+`. |

**Confirmed by the instructor's TESTFW output:** points 1, 2, 3 and 9 (the generated object file is identical to `TESTFW_obj.txt`).

**Still to confirm:** the supplied opcode table. `assembler/opcodes.txt` holds the standard table without SIO, HIO and TIO, plus ADDK and SUBK.

## 12. Testing strategy and results

Expected values were **derived by hand** from the specification, never copied from the program's output. The bit layouts are written in the test comments.

**Worked example (`samples/SAMPLE_FULL.txt`).**

The rearranged addresses are:

| Item | Address |
|---|---|
| COUNT | 1000 |
| BUFFER | 1003 |
| RESULT | 1013 |
| TABLE | 1016 |
| MSG | 101C |
| FIRST | 101E |
| +JSUB | 1021 |
| LOOP | 1028 |
| JLT | 1030 |
| &STA | 1033 |
| LDA =C'EOF' | 1036 |
| J DONE | 1039 |
| PTR | 103C |
| pool `EOF` | 103F |
| SUBR | 1042 |
| LDB =X'0A' | 104A |
| +STA | 104D |
| RSUB | 1051 |
| DONE | 1054 |
| FIX | 1057 |
| END pool `0A` | 1058 |

The program length is 59. Some of the derived records:

* **`T 00101C 1A 00F ...`** The record ends with `&STA RESULT` = `0C1013`. That is a final format 6 address, so the mask is 00F and the record is cut.
* **`T 001036 09 03F ...`** The record ends with `WORD COUNT` = `001000`, so the mask is 03F.
* **`T 001036 03 000 032006`** This is the literal correction: disp = 103F − 1039 = 6.
* **`T 001021 04 01F 4B101042`** This is the format 4 correction for SUBR.
* **`T 001039 03 000 3F2018`** This is `J DONE`: disp = 1054 − 103C = 0x18.
* **`T 00104A 03 000 6B200B`** This is the correction written after the END pool: disp = 1058 − 104D = 0xB.

The full expected file is in `tests/test_integration.py`, and the program reproduces it exactly.

**Coverage by file.**

| File | Tests | Covers |
|---|---|---|
| test_parser.py | 13 | fields, comments, quoted blanks, prefixes, column-1 operations |
| test_formats.py | 69 | all six formats; displacement −2048, +2047 and out of range; every format 5 register and constant limit; format 6 at 0000, FFFF and above; every prefix error |
| test_directives.py | 13 | WORD, BYTE, RESW, RESB, unsupported directives, H padding, entry point |
| test_forward_references.py | 8 | oldest-first order, several symbols, WORD 03F, flush before corrections, undefined at END |
| test_literals.py | 7 | pool order, correction order, backward references, odd hex, format 4 and format 6 literal masks |
| test_relocation.py | 6 | mask values, the specification's example, cut after relocation, 30-byte limit, production order |
| test_errors.py | 7 | every R8 error with its line, no code, LOCCTR advance, console output matches the GUI data |
| test_rearrangement.py | 10 | order rules, report addresses, blocking instruction, cascade case, comments preserved |
| test_history.py | 5 | H length hidden until END, OPEN record, E only at END, immutability |
| test_integration.py | 11 | worked example; layout and engine agree on all samples; output files; TESTFW identical to the instructor's object file |
| test_view_models.py | 5 | GUI rows show the engine's data exactly |
| test_gui.py | 3 | real PySide6, off-screen: open, assemble, navigate, copy, invalid input |

**Last run in the development environment:** 154 passed and 1 skipped. The skipped file is the PySide6 GUI test, because PySide6 could not be installed in the build environment. The GUI's Python wiring was exercised there against a stand-in Qt module. Run `python -m pytest` with PySide6 installed to execute `test_gui.py` for real.

## 13. Deliverables checklist

| Deliverable | Status |
|---|---|
| Source code and README | included |
| `TESTFW_student_obj.txt` | `output/`; identical to the instructor's `TESTFW_obj.txt` |
| `TESTFW_student_rearranged.txt` | `output/` (MSG and RESULT are already after START; PTR and PTR2 are `WORD <label>` and stay) |
| Trace | GUI (bonus). An optional text trace is available with `--trace`. |
| Report | this document |
