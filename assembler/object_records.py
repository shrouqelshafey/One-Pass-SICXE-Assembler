"""H / T / E records and the T-record builder (R6).

T-record cutting. The open T record is written out (flushed) and a new one is
started when:

* the next item does not fit (more than ``MAX_TEXT_BYTES`` bytes), or is not
  contiguous with the record (after RESW/RESB or after a statement with an
  error, which advanced LOCCTR without producing bytes);
* RESW / RESB is reached;
* immediately after an item whose relocation bit is 1 (the mask then marks
  that item);
* a forward reference is resolved (symbol defined / literal pool placed),
  before the correction records are written (R4, R5);
* END.

Correction records are written as their own T records, in production order.
Records are never sorted.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .relocation import mask_for, mask_hex

MAX_TEXT_BYTES = 30   # 0x1E: 60 hex digits of object code per T record
MAX_RECORD_LENGTH = 0xFF  # largest value of the 2-hex-digit length field


@dataclass(frozen=True)
class TextItem:
    """One instruction / data item / literal written to a T record."""

    address: int
    data: bytes
    relocation_half_bytes: int = 0  # 0 = relocation bit 0
    line_no: int = 0
    note: str = ""

    @property
    def hex(self) -> str:
        return self.data.hex().upper()

    @property
    def end(self) -> int:
        return self.address + len(self.data)


@dataclass
class TextRecord:
    start: int
    items: list[TextItem] = field(default_factory=list)
    is_correction: bool = False
    note: str = ""

    @property
    def length(self) -> int:
        return sum(len(item.data) for item in self.items)

    @property
    def end(self) -> int:
        return self.start + self.length

    @property
    def mask(self) -> int:
        """Non-zero only when the last item holds a final address (R6)."""
        if not self.items:
            return 0
        return mask_for(self.items[-1].relocation_half_bytes)

    def format(self, spaced: bool = True) -> str:
        fields = ["T", f"{self.start:06X}", f"{self.length:02X}", mask_hex(self.mask)]
        if spaced:
            return " ".join(fields + [item.hex for item in self.items])
        return "".join(fields + [item.hex for item in self.items])


@dataclass(frozen=True)
class HeaderRecord:
    name: str
    start: int
    length: int

    def format(self, spaced: bool = True) -> str:
        name = self.name[:6].ljust(6)
        sep = " " if spaced else ""
        return sep.join(["H", name, f"{self.start:06X}", f"{self.length:06X}"])


@dataclass(frozen=True)
class EndRecord:
    entry: int

    def format(self, spaced: bool = True) -> str:
        return ("E " if spaced else "E") + f"{self.entry:06X}"


class ObjectProgramBuilder:
    """Accumulates records in the order they are produced."""

    def __init__(self) -> None:
        self.header: HeaderRecord | None = None
        self.text_records: list[TextRecord] = []
        self.open_record: TextRecord | None = None
        self.end_record: EndRecord | None = None

    # ------------------------------------------------------------------ text items
    def add_item(self, item: TextItem) -> list[str]:
        """Append an item to the open record, cutting records as R6 requires.

        Returns human-readable events (for the execution history).
        """
        events: list[str] = []
        record = self.open_record
        if record is not None:
            if item.address != record.end:
                events += self._flush("next item is not contiguous")
            elif record.length + len(item.data) > MAX_TEXT_BYTES:
                events += self._flush("record full")
        if len(item.data) > MAX_RECORD_LENGTH:
            raise ValueError("item larger than the T record length field allows")
        if self.open_record is None:
            self.open_record = TextRecord(item.address)
        self.open_record.items.append(item)
        if item.relocation_half_bytes:
            events += self._flush(f"item at {item.address:06X} holds a final address "
                                  f"(mask {mask_hex(self.open_record.mask)})")
        return events

    def add_correction(self, item: TextItem, note: str) -> TextRecord:
        """Write a correction T record (the open record must already be flushed)."""
        if self.open_record is not None:
            raise RuntimeError("flush the open T record before writing corrections")
        record = TextRecord(item.address, [item], is_correction=True, note=note)
        self.text_records.append(record)
        return record

    def flush(self, reason: str) -> list[str]:
        return self._flush(reason)

    def _flush(self, reason: str) -> list[str]:
        record = self.open_record
        if record is None:
            return []
        self.open_record = None
        if not record.items:
            return []
        self.text_records.append(record)
        return [f"T record {record.start:06X} written ({reason})"]

    # ------------------------------------------------------------------ output
    def lines(self, spaced: bool = True, include_open: bool = False) -> list[str]:
        out: list[str] = []
        if self.header is not None:
            out.append(self.header.format(spaced))
        out += [record.format(spaced) for record in self.text_records]
        if include_open and self.open_record is not None and self.open_record.items:
            out.append(self.open_record.format(spaced))
        if self.end_record is not None:
            out.append(self.end_record.format(spaced))
        return out
