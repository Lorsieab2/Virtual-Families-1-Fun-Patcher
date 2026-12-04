"""The Original Looks and Gender Presentation files (vf1origlook.dll, vf1gender.dll; native/vf1looks/looks_common.h)
when the patcher renames family members in a closed game's save.

Both files key each person by their villager slot and their stored name, and the whole file by the stored name of
generation 1's first parent (the founder):

    <save folder>\\Virtual Families 1 Patcher\\Save <S>\\Data\\<Kind>\\<Kind> - Save <S>.dat
    VFP ORIGINAL LOOKS 1 | VFP GENDER PRESENTATION 1
    Game: VF1
    Founder: <hex of the stored name bytes>
    P <slot -1..29> <hex of the stored name bytes> <value> ...

A rename that changes a save's stored names without changing these files would detach every renamed person's
entries (a presentation turned off, an original look taken again from their current look) and, for the founder, set
both whole files aside as another family's. ``carry_renames`` gives every tool that renames people in a save (the
Last Names window's ``vf1_last_names.plan``; Repair's "give last names to everyone") the changed files to write with
the save: each living person whose stored name changed in the save keeps their entries under the new name, and the
founder key follows generation 1's first parent. Nothing else in a file changes; a file that does not read is left
as it is (the DLL sets such a file aside itself).
"""
from __future__ import annotations

from pathlib import Path

import vf1_save as save_format

KINDS = (("Original Looks", "VFP ORIGINAL LOOKS 1"), ("Gender Presentation", "VFP GENDER PRESENTATION 1"))
SLOT_ROOT = "Virtual Families 1 Patcher"
_VILLAGER_NAME, _NAME_FIELD = 0x18, 0x1C        # in a villager record (vf1_last_names)
_PEEP_FIELD = 0x1A
_NAME_BYTES = 25                                # what the DLLs read of a name (the game's 0x19-byte field)


def path(folder: Path, slot: int, kind: str) -> Path:
    return Path(folder) / SLOT_ROOT / f"Save {slot}" / "Data" / kind / f"{kind} - Save {slot}.dat"


def _name(buf: bytes, at: int, width: int) -> bytes:
    raw = bytes(buf[at:at + min(width, _NAME_BYTES)])
    return raw.split(b"\0", 1)[0]


def _names(data: bytes) -> tuple[dict[int, bytes], bytes | None]:
    """Each villager slot's stored name, and generation 1's first parent's (None: no family)."""
    header = save_format.parse_header(data)
    base = header.size - save_format.GS_BASE
    people = {}
    for k in range(save_format.VILLAGER_SLOTS):
        rec = base + save_format.GS_VILLAGERS + k * save_format.VILLAGER_RECORD
        people[k] = _name(data, rec + _VILLAGER_NAME, _NAME_FIELD)
    tree = base + save_format.GS_FAMILY_TREE
    founder = _name(data, tree + 4, _PEEP_FIELD) if data[tree] else None
    return people, founder


def renamed(before: bytes, after: bytes) -> tuple[dict[tuple[int, bytes], bytes], tuple[bytes, bytes] | None]:
    """(slot, old stored name) -> new stored name for every villager slot whose name changed, and the founder's
    (old, new) when it changed. Saves that do not read give nothing."""
    try:
        old, old_founder = _names(before)
        new, new_founder = _names(after)
    except (save_format.SaveFormatError, IndexError, ValueError):
        return {}, None
    people = {(k, old[k]): new[k] for k in old if old[k] and new[k] and old[k] != new[k]}
    founder = (old_founder, new_founder) if old_founder and new_founder and old_founder != new_founder else None
    return people, founder


def rename_file(text: bytes, magic: str, people: dict[tuple[int, bytes], bytes],
                founder: tuple[bytes, bytes] | None) -> bytes:
    """One file with the renamed people's entries and the founder key carried; the same bytes when nothing changes or
    the file is not one of these."""
    lines = text.split(b"\r\n")
    if not lines or lines[0] != magic.encode("ascii"):
        return text
    out = []
    for line in lines:
        if founder and line == b"Founder: " + founder[0].hex().upper().encode("ascii"):
            line = b"Founder: " + founder[1].hex().upper().encode("ascii")
        elif line.startswith(b"P "):
            parts = line.split(b" ")
            try:
                slot, name = int(parts[1]), bytes.fromhex(parts[2].decode("ascii"))
            except (IndexError, ValueError):
                out.append(line)
                continue
            new = people.get((slot, name))
            if new is not None:
                parts[2] = new.hex().upper().encode("ascii")
                line = b" ".join(parts)
        out.append(line)
    return b"\r\n".join(out)


def carry_renames(folder: Path, slot: int, before: bytes, after: bytes) -> list[tuple[Path, bytes, bytes]]:
    """(path, original, updated) for each of the slot's two files that a rename from ``before`` to ``after`` (the
    slot's own save, Virtual Families<slot>.ldw) changes. Nothing is written."""
    people, founder = renamed(before, after)
    if not people and not founder:
        return []
    changes = []
    for kind, magic in KINDS:
        p = path(folder, slot, kind)
        try:
            data = p.read_bytes()
        except OSError:
            continue
        updated = rename_file(data, magic, people, founder)
        if updated != data:
            changes.append((p, data, updated))
    return changes
