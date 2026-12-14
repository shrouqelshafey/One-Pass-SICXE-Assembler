## How to build and run

### 1. Requirements
- Python 3.12 (recommended)
- PySide6 (for the GUI) and pytest (for the tests), both listed in `requirements.txt`

### 2. Get the code
```bash
git clone https://github.com/shrouqelshafey/One-Pass-SICXE-Assembler.git
cd One-Pass-SICXE-Assembler
```

### 3. Install the requirements
```bash
pip install -r requirements.txt
```
> Using Anaconda? Make a clean environment first to avoid Qt DLL errors:
> `conda create -n sicxe python=3.12` then `conda activate sicxe`

There is nothing to compile. Python runs the source files directly.

### 4. Run the assembler
| What you want | Command |
|---|---|
| Open the GUI | `python main.py input/TESTFW.txt` |
| Show the results in the terminal | `python main.py --cli input/TESTFW.txt` |
| Also write the trace file | `python main.py --cli input/TESTFW.txt --trace` |
| Write the outputs to another folder | `python main.py --cli input/TESTFW.txt -o my_output` |

In the GUI: open a source file, press **F5** to assemble, then use **Export outputs...** to save the files.

### 5. Output files (in `output/`)
- `TESTFW_student_obj.txt`: object program (H, T, E records)
- `TESTFW_student_rearranged.txt`: rearranged source (R1)
- `TESTFW_student_trace.txt`: text trace (only with `--trace`)

### 6. Run the tests
```bash
python -m pytest
```
