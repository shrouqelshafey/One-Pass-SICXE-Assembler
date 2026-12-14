""" this file is responsible for creating the HTE records.
T records are cut when:
1. the record exceeds the maximum length (1E bytes).
2. when there is a RESW or RESB directive, or after a statement with an error.
3. immediately after an item that contains a final address and needs relocation
4. before correction records are added.
"""

from dataclasses import dataclass, field

MAX_T_LENGTH = 30  


def mask_for(hex_digits):
    return (1 << hex_digits) - 1


def mask_bits(mask): #This function converts the mask into a 12-bit binary representation so it is easier to read.
    #it is mainly used for displaying the mask, not for generating the machine code.
    
    bits = f"{mask:012b}"
    return f"{bits[0:4]} {bits[4:8]} {bits[8:12]}"


@dataclass
class TItem: # this class respresents each instruction information that will be stored in the T record.
    
    address: int
    data: bytes
    relocation: int = 0     
    line_no: int = 0
    note: str = ""

    @property #This converts the machine code from bytes into uppercase hexadecimal.
    def hex(self):
        return self.data.hex().upper()


@dataclass
class TRecord:# this class represents one complete or currently opened T record.
    start: int #the starting address of the T record
    items: list = field(default_factory=list) #object codes that will be stored in the T record
    is_correction: bool = False #whether this T record is a correction record or not
    note: str = ""

    @property  #This calculates the total number of bytes in the T record.
    def length(self):
        return sum(len(item.data) for item in self.items)

    @property #ending address of t record 
    def end(self):
        return self.start + self.length

    @property #This calculates the relocation mask of the T record.
    def mask(self):
        # if only the LAST item can need relocation (the record is cut right after it)
        return mask_for(self.items[-1].relocation) if self.items else 0

    def text(self, spaced=True): #This function converts the T record into its final object-program text.
        parts = ["T", f"{self.start:06X}", f"{self.length:02X}", f"{self.mask:03X}"]
        parts += [item.hex for item in self.items]
        return " ".join(parts) if spaced else "".join(parts)


def header_text(name, start, length, spaced=True): 
    parts = ["H", name[:6].ljust(6), f"{start:06X}", f"{length:06X}"]
    return " ".join(parts) if spaced else "".join(parts)


def end_text(entry, spaced=True):
    return ("E " if spaced else "E") + f"{entry:06X}"


class ObjectProgram:
    """The ObjectProgram class is responsible for collecting and organizing all the T records in the 
    object program. it adds machine-code items to the currently open T record and checks when 
    the record needs to be closed, such as when the next item is not continuous, 
    the record exceeds the 30-byte limit, or an item requires relocation.
    it uses the flush() function to close the current T record, save it in the list of completed records,
   and prepare for a new one. It also uses add_correction() 
   to create separate correction records when forward references are resolved."""

    def __init__(self):
        self.records = []          # finished T records
        self.open_record = None    # currently open T record

    def add(self, item):
        
        messages = []
        record = self.open_record

        if record is not None and item.address != record.end:
            messages += self.flush("next item is not contiguous")
        elif record is not None and record.length + len(item.data) > MAX_T_LENGTH:
            messages += self.flush("record is full (1E bytes)")
        if self.open_record is None:
            self.open_record = TRecord(item.address)
        self.open_record.items.append(item)
        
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