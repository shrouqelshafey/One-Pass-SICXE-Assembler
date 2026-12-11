"""
records.py - the object program: H, T and E records (requirement R6).

  H record:  H  name(6)  start(6)  length(6)
  T record:  T  start(6) length(2) mask(3)  object code
  E record:  E  entry address(6)

WHEN IS A T RECORD CUT (closed and a new one started)?
  Regular rules:
    1. RESW / RESB (memory is reserved, so the next code is not contiguous)
    2. the record would go over 1E (30) bytes
  Extra rules from the project:
    3. right after an item that holds a FINAL address (relocation bit 1):
       a format 4 / format 6 / WORD that uses an already-defined label
    4. when a forward reference is resolved, before the correction records
  Writing dummy zeros does NOT cut the record.

THE MASK (12 bits = 3 hex digits) works in HALF-BYTES (hex digits):
  its last bit lines up with the last hex digit of the record, and a 1 means
  "the loader must fix this hex digit". Because of rule 3 the only item that
  can need fixing is the last one, so the mask is simply:
      format 4 address -> last 5 hex digits -> 0000 0001 1111 = 01F
      format 6 address -> last 4 hex digits -> 0000 0000 1111 = 00F
      WORD address     -> last 6 hex digits -> 0000 0011 1111 = 03F
      anything else    -> 000

Example from the PDF:   T 001003 0B 01F 010005 0F100000 0F101000
  the last item (+STA, address 01000) holds a final address -> mask 01F.
"""

from dataclasses import dataclass, field

MAX_T_LENGTH = 30   # 1E bytes


def mask_for(hex_digits):
    """Mask with the last 'hex_digits' bits set: 5 -> 0x01F, 4 -> 0x00F, 6 -> 0x03F, 0 -> 0x000."""
    return (1 << hex_digits) - 1


def mask_bits(mask):
    """0x01F -> '0000 0001 1111' (for display)."""
    bits = f"{mask:012b}"
    return f"{bits[0:4]} {bits[4:8]} {bits[8:12]}"


@dataclass
class TItem:
    """One instruction / data item / literal inside a T record."""
    address: int
    data: bytes
    relocation: int = 0     # hex digits the loader must fix (0, 4, 5 or 6)
    line_no: int = 0
    note: str = ""

    @property
    def hex(self):
        return self.data.hex().upper()


@dataclass
class TRecord:
    start: int
    items: list = field(default_factory=list)
    is_correction: bool = False
    note: str = ""

    @property
    def length(self):
        return sum(len(item.data) for item in self.items)

    @property
    def end(self):
        return self.start + self.length

    @property
    def mask(self):
        # only the LAST item can need relocation (the record is cut right after it)
        return mask_for(self.items[-1].relocation) if self.items else 0

    def text(self, spaced=True):
        parts = ["T", f"{self.start:06X}", f"{self.length:02X}", f"{self.mask:03X}"]
        parts += [item.hex for item in self.items]
        return " ".join(parts) if spaced else "".join(parts)


def header_text(name, start, length, spaced=True):
    parts = ["H", name[:6].ljust(6), f"{start:06X}", f"{length:06X}"]
    return " ".join(parts) if spaced else "".join(parts)


def end_text(entry, spaced=True):
    return ("E " if spaced else "E") + f"{entry:06X}"


class ObjectProgram:
    """Collects the T records in the order they are produced (never sorted)."""

    def __init__(self):
        self.records = []          # finished T records
        self.open_record = None    # the T record we are still filling

    def add(self, item):
        """Add an item to the open T record. Returns messages for the trace."""
        messages = []
        record = self.open_record
        # Cut if the item does not continue the record, or if it would not fit
        if record is not None and item.address != record.end:
            messages += self.flush("next item is not contiguous")
        elif record is not None and record.length + len(item.data) > MAX_T_LENGTH:
            messages += self.flush("record is full (1E bytes)")
        if self.open_record is None:
            self.open_record = TRecord(item.address)
        self.open_record.items.append(item)
        # Rule 3: an item holding a final address ends the record
        if item.relocation:
            messages += self.flush(f"item at {item.address:06X} holds a final address "
                                   f"(mask {mask_for(item.relocation):03X})")
        return messages

    def flush(self, reason):
        """Close the open T record (if it has anything in it)."""
        record = self.open_record
        self.open_record = None
        if record is None or not record.items:
            return []
        self.records.append(record)
        return [f"T record {record.start:06X} written ({reason})"]

    def add_correction(self, item, note):
        """A correction is its own T record holding the whole corrected instruction."""
        record = TRecord(item.address, [item], is_correction=True, note=note)
        self.records.append(record)
        return record
