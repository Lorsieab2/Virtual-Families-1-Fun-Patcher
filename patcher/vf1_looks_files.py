"""The Original Looks and Gender Presentation files (vf1origlook.dll, vf1gender.dll; native/vf1looks/looks_common.h)
when the patcher renames family members in a closed game's save.

Both files key each person by their villager slot and their stored name, and the whole file by the stored name of
generation 1's first parent (the founder):

    <save folder>\\Virtual Families 1 Patcher\\Save <S>\\Data\\<Kind>\\<Kind> - Save <S>.dat
    VFP ORIGINAL LOOKS 1 | VFP GENDER PRESENTATION 1 | VFP HEAD LOOK 1 | VFP CUSTOM LIKES 1
    Game: VF1
    Founder: <hex of the stored name bytes>
    P <slot -1..29> <hex of the stored name bytes> <value> ... [L <sex> <head> <body>]

Custom Likes (vf1likes; native custom_likes.h) also has " W <1 like | 2 dislike> <word number> <hex of the word>" for
each of the person's own words, before the look.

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

import vf1_long_paths as lp
import vf1_save as save_format
import vf1_save_layout as layout
import vf1_text as save_format_text

KINDS = (("Original Looks", "VFP ORIGINAL LOOKS 1"), ("Gender Presentation", "VFP GENDER PRESENTATION 1"),
         ("Head Look", "VFP HEAD LOOK 1"), ("Custom Likes", "VFP CUSTOM LIKES 1"))
SLOT_ROOT = "Virtual Families 1 Patcher"
_VILLAGER_NAME, _NAME_FIELD = 0x18, 0x1C        # in a villager record (vf1_last_names)
_PEEP_FIELD = 0x1A
_NAME_BYTES = 25                                # what the DLLs read of a name (the game's 0x19-byte field)


def path(folder: Path, slot: int, kind: str) -> Path:
    return layout.slot_place(folder, slot, "Data", kind, f"{kind} - Save {slot}.dat")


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


def _look(parts: list[bytes]) -> tuple[int, int, int] | None:
    """The " L <sex> <head> <body>" a line ends with (the person's look when last seen in the slot), or None."""
    if len(parts) >= 4 and parts[-4] == b"L":
        try:
            return int(parts[-3]), int(parts[-2]), int(parts[-1])
        except ValueError:
            return None
    return None


def _departed_new(name: bytes, look, departed: dict[tuple, bytes], whole, alone: bool) -> bytes | None:
    """The new stored name of the departed (slot -1) entry ``name`` / ``look``: the one rename of that whole name and
    look (with no look kept: the one new name every rename of that whole name agrees on, and only when ``alone``, the
    file's one slot -1 entry of that name). None: not renamed, or not told apart."""
    try:
        who = whole(save_format_text.decode(name))
    except (UnicodeDecodeError, ValueError):
        return None
    if look is not None:
        sex, head, body = look
        return departed.get((who, head, body, sex))
    news = {new for (n, _h, _b, _s), new in departed.items() if n == who}
    return news.pop() if alone and len(news) == 1 else None


def rename_file(text: bytes, magic: str, people: dict[tuple[int, bytes], bytes],
                founder: tuple[bytes, bytes] | None, departed: dict[tuple, bytes] | None = None,
                whole=lambda name: name) -> bytes:
    """One file with the renamed people's entries and the founder key carried; the same bytes when nothing changes or
    the file is not one of these. ``departed`` ((whole name, head, body, sex) -> new stored name, the dead renamed in the
    family tree) renames the slot -1 entries: by their kept look, or, with none kept, the file's one slot -1 entry of
    that name; ``whole`` gives a stored name's whole name."""
    lines = text.split(b"\r\n")
    if not lines or lines[0] != magic.encode("ascii"):
        return text
    gone: dict[bytes, int] = {}
    for line in lines:
        parts = line.split(b" ")
        if line.startswith(b"P -1 ") and len(parts) > 2:
            gone[parts[2]] = gone.get(parts[2], 0) + 1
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
            if new is None and slot == -1 and departed:
                new = _departed_new(name, _look(parts), departed, whole, gone.get(parts[2]) == 1)
            if new is not None:
                parts[2] = new.hex().upper().encode("ascii")
                line = b" ".join(parts)
        out.append(line)
    return b"\r\n".join(out)


def custom_likes(folder: Path, slot: int, save: bytes) -> dict[int, dict[tuple[int, int], str]]:
    """The player's own likes and dislikes (Custom Stuff) of save ``slot``, its file ``save``: villager slot ->
    {(1 a like or 2 a dislike, the word number in the save): the word shown}. Nobody's when there is no file, or it is
    another family's."""
    kind, magic = KINDS[-1]
    out: dict[int, dict[tuple[int, int], str]] = {}
    try:
        lines = lp.long_path(path(folder, slot, kind)).read_bytes().split(b"\r\n")
        names, founder = _names(save)
        if lines[0] != magic.encode() or founder is None or bytes.fromhex(lines[2].decode().split()[-1]) != founder:
            return {}
        for parts in (line.split(b" ") for line in lines if line.startswith(b"P ")):
            who = int(parts[1])
            if names.get(who) != bytes.fromhex(parts[2].decode()):
                continue
            for at in range(3, len(parts) - 3):
                if parts[at] == b"W":
                    key = int(parts[at + 1]), int(parts[at + 2])
                    out.setdefault(who, {})[key] = save_format_text.decode(bytes.fromhex(parts[at + 3].decode()))
    except (OSError, IndexError, ValueError):
        return {}
    return out


def carry_renames(folder: Path, slot: int, before: bytes | None, after: bytes | None,
                  departed: dict[tuple, bytes] | None = None, whole=lambda name: name) -> list[tuple[Path, bytes, bytes]]:
    """(path, original, updated) for each of the slot's two files that a rename from ``before`` to ``after`` (the
    slot's own save, Virtual Families<slot>.ldw; None when it did not change) changes, and, with ``departed`` (Repair's
    "give last names to everyone": (whole name, head, body, sex) -> new stored name), the renamed dead's slot -1
    entries (see rename_file). Nothing is written."""
    people, founder = renamed(before, after) if before is not None and after is not None else ({}, None)
    if not people and not founder and not departed:
        return []
    changes = []
    for kind, magic in KINDS:
        p = path(folder, slot, kind)
        try:
            data = lp.long_path(p).read_bytes()
        except OSError:
            continue
        updated = rename_file(data, magic, people, founder, departed, whole)
        if updated != data:
            changes.append((p, data, updated))
    return changes
