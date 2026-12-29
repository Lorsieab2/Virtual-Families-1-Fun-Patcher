"""Names longer than their save field: the short form in the save, the whole name in the save's Names file.

Every name box takes up to ``vf1_text.NAME_BOX_BYTES`` bytes (1,200; see vf1_text for why), but the save keeps
each name in a fixed field: the family name 19 bytes (theGameState+0x1B12C, GetText(.., 0x14) at 0x41C72B), the
slot menu's names 20, a family member's name 18 as typed (GetText(.., 0x13) at 0x43682A, 0x43829D, 0x44BCE1,
0x44BDDE) in a 25-byte field. The save format is never changed, so:

* a name that fits its field is stored as it is, exactly as before;
* a longer name is stored as its SHORT FORM: the longest start of it that fits, cut between whole characters, then
  ``NAME_MARK`` ("...") -- or, when that short form already stands for another name in this save, "2...", "3..."
  and so on. A short form therefore names one name only: it follows the family member wherever the game copies
  their name (the parents' names of their children, the family tree's records, a death), and the stock game (or
  the patch off) loads, plays and shows it as it is;
* the whole name is kept in the save's Names file, "Virtual Families 1 Patcher Data\\Names\\Virtual
  Families<N>.ldw.txt" (one per save slot N), header ``VF1 Names 2`` and one line per short form:
  ``short<TAB>room<TAB>name<TAB>CRC``, where room is the field's bytes it was made for and CRC is the CRC-32 of
  everything before the last tab, as 8 upper-case hex digits (a record that is cut short or merged with another fails
  it and is skipped; a ``VF1 Names 1`` file, whose lines have no CRC, is still read, and the next write makes it
  version 2). The game itself (vf1text.dll / vf1font.dll, either Unicode setting) writes
  it when a name is typed, and draws the whole name wherever its short form is drawn; the patcher's readers and
  tools read and write it here, by the same rule.

A line is never removed by the game: a short form no longer in the save is harmless (a new short form is never
made equal to it), so the older autosave copies "<N+20>" / "<N+40>" stay readable too. A file that cannot be read
is read as empty: the save still shows its short forms.
"""
from __future__ import annotations

import os
import uuid
import zlib
from dataclasses import dataclass
from pathlib import Path

import vf1_long_paths as lp
import vf1_save_layout as layout
import vf1_text

NAME_BOX_BYTES = vf1_text.NAME_BOX_BYTES
MARK = vf1_text.NAME_MARK
FOLDER = "Names"
HEADER = "VF1 Names 2"            # what is written: every record carries its CRC-32
HEADER_V1 = "VF1 Names 1"         # still read: records without a CRC

FAMILY_ROOM = 19          # theGameState+0x1B12C: GetText(.., 0x14) keeps 19 bytes
MEMBER_ROOM = 18          # a family member's name: GetText(.., 0x13) keeps 18 bytes


@dataclass(frozen=True)
class Entry:
    short: str
    room: int
    full: str


def names_path(folder: Path, slot: int) -> Path:
    """The slot's Names file, where the router says it is (vf1_save_layout.place): read and written there."""
    return layout.place(folder, FOLDER, file_name(slot))


def file_name(slot: int) -> str:
    return f"Virtual Families{slot}.ldw.txt"


def name_problem(full: str) -> str | None:
    """Why ``full`` cannot be a name (None when it can): at least one character, at most NAME_BOX_BYTES bytes (there
    is no separate character cap), no control characters."""
    if not full:
        return "A name needs at least one character."
    for ch in full:
        cp = ord(ch)
        if cp < 0x20 or 0x7F <= cp < 0xA0:
            return "A name cannot hold control characters (tabs, line breaks)."
        if 0xD800 <= cp <= 0xDFFF:
            return "A name cannot hold a lone surrogate."
    stored = len(vf1_text.encode(full))
    if stored > NAME_BOX_BYTES:
        return (f"A name is too long: at most {NAME_BOX_BYTES:,} bytes as stored (this one is "
                f"{stored:,}); some characters, such as joined emoji, take many bytes.")
    return None


def parse(data: bytes) -> list[Entry]:
    """A Names file's entries (in file order); anything not valid is left out."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") not in (HEADER, HEADER_V1):
        return []
    version2 = lines[0].rstrip("\r") == HEADER
    out: list[Entry] = []
    seen: set[str] = set()
    for line in lines[1:]:
        line = line.rstrip("\r")
        parts = line.split("\t")
        if len(parts) != (4 if version2 else 3) or not parts[1].isdigit():
            continue
        if version2 and parts[3] != record_crc("\t".join(parts[:3])):
            continue                                  # cut short, merged with another record, or damaged
        short, room, full = parts[0], int(parts[1]), parts[2]
        if (short in seen or not short or not short.endswith(MARK) or name_problem(full) is not None
                or not 1 <= room < NAME_BOX_BYTES or len(vf1_text.encode(short)) > room):
            continue
        seen.add(short)
        out.append(Entry(short, room, full))
    return out


def record_crc(body: str) -> str:
    """The CRC-32 of a record's text before its last tab (``short<TAB>room<TAB>whole``, as UTF-8), as 8 upper-case
    hex digits."""
    return f"{zlib.crc32(body.encode('utf-8')) & 0xFFFFFFFF:08X}"


def render_record(e: Entry) -> str:
    body = f"{e.short}\t{e.room}\t{e.full}"
    return f"{body}\t{record_crc(body)}"


def render(entries: list[Entry]) -> bytes:
    return ("\n".join([HEADER] + [render_record(e) for e in entries]) + "\n").encode("utf-8")


def read(path: Path) -> list[Entry]:
    try:
        return parse(lp.long_path(Path(path)).read_bytes())
    except OSError:
        return []


def read_slot(folder: Path, slot: int) -> list[Entry]:
    return read(names_path(folder, slot))


def merged(old: list[Entry], new: list[Entry]) -> list[Entry]:
    """The records a Names file keeps when ``new`` ones are added to the ``old`` ones it holds: every old record, in
    its order, then each new one whose short form is not there yet. A record is never removed or changed: the first
    record of a short form wins (as parse and vf1text.dll's reader read it), so a short form already in a save never
    starts to stand for another name (the Virtual Villagers patcher's vv_long_names.write and the Virtual Families 2
    patcher's vf2_names.write, the same rule)."""
    have = {e.short for e in old}
    out = list(old)
    for e in new:
        if e.short not in have:
            have.add(e.short)
            out.append(e)
    return out


def write(path: Path, entries: list[Entry]) -> None:
    """Keep ``entries`` in a Names file, append-only (``merged``: the file's own records stay first, unchanged, and a
    new record whose short form the file already holds is left out). The whole file is made in a temporary file
    beside it, flushed to the disk, and moved over the old one; when the move is refused the file is written in place
    (never emptied first). Then it must read back as written. A file that is there but cannot be read raises OSError
    and is left exactly as it is: it is never replaced by fewer records."""
    path = Path(path)
    try:
        old = parse(lp.long_path(path).read_bytes())
    except FileNotFoundError:
        old = []
    data = render(merged(old, list(entries)))
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:12]}.tmp")
    try:
        with open(lp.long_path(tmp), "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.replace(lp.long_path(tmp), lp.long_path(path))
        except OSError:
            with open(lp.long_path(path), "r+b" if lp.long_path(path).exists() else "wb") as handle:    # refused: in place, never emptied first
                handle.write(data)
                handle.truncate()
                handle.flush()
                os.fsync(handle.fileno())
    finally:
        if lp.long_path(tmp).exists():
            lp.long_path(tmp).unlink()
    if lp.long_path(path).read_bytes() != data:
        raise OSError(f"{path} did not read back as written")
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf1_save_layout)


def short_form(full: str, room: int, taken: dict[str, str]) -> str:
    """What the save field of ``room`` bytes stores for ``full``, given the short forms already ``taken`` (short ->
    name, in file order). The same rule as vf1text.dll's ShortFor:

    * a short form already standing for this very name, that fits, is used again;
    * a name that fits and is no short form of another name is stored as it is;
    * else the longest start that fits with the mark (trailing spaces dropped) + "...", then + "2...", "3...", ...
      until one is not taken."""
    for short, name in taken.items():
        if name == full and len(vf1_text.encode(short)) <= room:
            return short
    if len(vf1_text.encode(full)) <= room and full not in taken:
        return full
    n = 1
    while True:
        tail = MARK if n == 1 else f"{n}{MARK}"
        if len(tail) > room:
            raise ValueError("no room for a short form")
        head = vf1_text.cut_to_bytes(full, room - len(tail)).rstrip(" ")
        short = head + tail
        if short not in taken:
            return short
        n += 1


def full_name(stored: str, entries) -> str:
    """The whole name for a name as the save stores it (itself when it is no short form)."""
    for e in entries:
        if e.short == stored:
            return e.full
    return stored


def names_as_stored(folder: Path) -> set[str]:
    """Every name the folder's saves (the older autosave copies too) and their Up to 28 Children files store that ends
    in ``NAME_MARK``: a short form, or a name typed that way, which no Names file line tells of. A file that cannot be
    read gives none."""
    import vf1_genealogy as genealogy
    import vf1_save as save_format
    out: set[str] = set()

    def note(stored: str) -> str:
        if stored.endswith(MARK):
            out.add(stored)
        return stored
    for number in (slot + extra for extra in (0, 20, 40) for slot in range(1, 6)):
        name = f"{save_format.SAVE_PREFIX}{number}.ldw"
        try:
            save = save_format.parse_save(lp.long_path(Path(folder) / name).read_bytes())
        except (OSError, ValueError, IndexError, save_format.SaveFormatError):
            continue
        save_format.with_whole_names(save, note)
        try:
            data = lp.long_path(layout.place(folder, genealogy.CHILDREN_KIND, f"{name}.dat")).read_bytes()
        except OSError:
            continue
        children = genealogy.read_children_sidecar(data)
        for child in children.children if children is not None else ():
            note(child.name)
    return out


class Book:
    """Every slot's Names file in one save folder: what the readers show, and what the tools write.  For a backup,
    ``stored``: its long files' places (vf1_save_backup.long_places), so a Names file kept in its Long Paths folder is
    read there, and ``live``: the save folder it is of (vf1_save_layout.place)."""

    def __init__(self, folder: Path, stored: dict[Path, Path] | None = None, live: Path | None = None):
        self.folder = Path(folder)
        self.slots: dict[int, list[Entry]] = {
            s: read(layout.place(self.folder, FOLDER, file_name(s), stored, live)) for s in range(1, 6)}
        self._stored: set[str] | None = None        # names_as_stored, read when a short form is made

    def taken(self) -> dict[str, str]:
        """Every short form of every slot (a family name's short form shows in the slot menu beside the others'), and
        every other name in the saves that looks like one, as itself (names_as_stored): a new short form equal to it
        would show the new name in its place."""
        out: dict[str, str] = {}
        for slot in range(1, 6):
            for e in self.slots[slot]:
                out.setdefault(e.short, e.full)
        if self._stored is None:
            self._stored = names_as_stored(self.folder)
        for name in sorted(self._stored):
            out.setdefault(name, name)
        return out

    def full(self, slot: int, stored: str) -> str:
        """``stored`` as a family member of ``slot`` (or any slot's family name) is called."""
        for e in self.slots.get(slot, []):
            if e.short == stored:
                return e.full
        for s in range(1, 6):
            for e in self.slots[s]:
                if e.short == stored:
                    return e.full
        return stored

    def store(self, slot: int, full: str, room: int) -> tuple[str, Entry | None]:
        """The short form to store for ``full`` in ``slot``'s field of ``room`` bytes, and the new line for the slot's
        Names file (None when none is needed). Nothing is written here."""
        short = short_form(full, room, self.taken())
        if short == full:
            return short, None
        for e in self.slots[slot]:
            if e.short == short:
                return short, None
        return short, Entry(short, room, full)

    def add(self, slot: int, entry: Entry) -> None:
        self.slots[slot] = [e for e in self.slots[slot] if e.short != entry.short] + [entry]

    def write_slot(self, slot: int) -> None:
        write(names_path(self.folder, slot), self.slots[slot])
