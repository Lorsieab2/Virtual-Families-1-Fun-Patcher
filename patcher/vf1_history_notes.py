"""The records the patcher's own tools add to a slot's Family History log (docs/FAMILY_HISTORY.md).

The owner (2026-12-06, every Virtual Villagers and Virtual Families game): "everything is important and must be logged
for everything". The game's own events are written by vf1logs.dll; every tool of the patcher that changes a family's
files while the game is closed adds its own record, in the log's own layout, to the end of the slot's newest Family
History file:

    [YYYY-MM-DD HH:MM:SS] <Kind> <n>
      Label: value
        Label: value            (a family member's own lines, one step further in)
    (a blank line)

numbered per kind across every file of the slot, as vf1logs.dll numbers its records. One record per action, and none
when nothing changed. A log is never started (a slot with no Family History file gets no record) and nothing already
written is changed. A log with a link on its way (a junction or a symbolic link: vf1_family_history.links) gets no
record: nothing is ever written through a link. The kinds written here: Last names given, Last name rules changed (the
Last Names window), Repaired (Repair Saves & Logs), Backup restored (Restore Saves), Game speed changed (Game Speed).
Rename Family, Copy Player Slot, Move Player Slot and the Skin Tones window write theirs in their own modules, in the
same layout.
"""
from __future__ import annotations

import re
import struct
from datetime import datetime
from pathlib import Path

import vf1_family_history as family_history
import vf1_long_paths as lp
import vf1_text


def files(folder: Path, slot: int) -> list[Path]:
    """The slot's Family History files, oldest first (Family History 1.txt, 2.txt ...)."""
    return family_history.files(Path(folder), slot)


def next_number(paths: list[Path], kind: str) -> int:
    """The number the next ``kind`` record gets: one more than the highest in every file (1 for the first)."""
    heading = re.compile(rf"^\[[^\]]*\] {re.escape(kind)} (\d+)\r?$", re.MULTILINE)
    number = 1
    for path in paths:
        text = vf1_text.decode_lines(lp.long_path(path).read_bytes())
        number = max([number] + [int(n) + 1 for n in heading.findall(text)])
    return number


def record(kind: str, number: int, when: datetime, lines: list[str]) -> str:
    """One record: its heading, ``lines`` (each already indented, "  Label: value"), then a blank line."""
    body = "".join(f"{line}\r\n" for line in lines)
    return f"[{when:%Y-%m-%d %H:%M:%S}] {kind} {number}\r\n{body}\r\n"


def person_lines(label: str, name: str, sex: int | str | None, head: int | None, body: int | None,
                 extra: list[str] = ()) -> list[str]:
    """A family member as the log writes one: "  <label>: <name>", then (one step in) ``extra`` and their sex, head
    and body (the parts known)."""
    out = [f"  {label}: {name}"]
    out += [f"    {line}" for line in extra]
    words = {0: "Male", 1: "Female"}.get(sex, sex) if not isinstance(sex, str) else sex
    if words:
        out.append(f"    Sex: {words}")
    if head is not None:
        out.append(f"    Head: {head}")
    if body is not None:
        out.append(f"    Body: {body}")
    return out


def save_generation(folder: Path, slot: int) -> int | None:
    """The generation the slot's save is at (its Family Tree's records), or None when it cannot be read."""
    import vf1_save
    try:
        return vf1_save.parse_save(lp.long_path(Path(folder) / f"{vf1_save.SAVE_PREFIX}{slot}.ldw").read_bytes()).generation
    except (OSError, ValueError, IndexError, struct.error, vf1_save.SaveFormatError):
        return None


def append(folder: Path, slot: int, kind: str, lines: list[str], when: datetime,
           generation: int | None = None) -> Path | None:
    """Add one ``kind`` record (``lines``, then "  Generation: <generation>" when given) to the end of the slot's
    newest Family History file; returns that file, or None when the slot has no log (no log is ever started) or the
    log has a link on its way (vf1_family_history.appendable). OSError when the log cannot be read or written."""
    paths = family_history.appendable(Path(folder), slot)
    if not paths:
        return None
    number = next_number(paths, kind)
    newest = paths[-1]
    data = lp.long_path(newest).read_bytes()
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    full = list(lines) + ([f"  Generation: {generation}"] if generation is not None else [])
    with open(lp.long_path(newest), "ab") as out:
        out.write(prefix + record(kind, number, when, full).encode("utf-8"))
    return newest
