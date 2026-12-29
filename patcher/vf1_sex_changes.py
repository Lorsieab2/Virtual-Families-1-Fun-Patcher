"""A family member's sex can change during play: Change Sex and Gender Presentation's "Change sex..." (vf1gender.dll,
in Villager Cheats' Looks area and in Change Appearance) and Reset to original. Nothing else on the person changes:
the name, head and body stay, and the parents and the sexes recorded before stay as recorded (the game's own Family
Tree entries of earlier generations, and every Family History record written before, keep the old sex).

A port of the Virtual Villagers Fun Patcher's src/vv_sex_changes.py. Each change is one line of the save slot's own
"Sex Changes" file (native/vf1gender/vf1gender.cpp Change):

    <save folder>\\Virtual Families 1 Patcher\\Save <S>\\Data\\Sex Changes\\Sex Changes - Save <S>.txt
    <old>\\t<new>\\t<name>\\r\\n        old / new: M or F; the name as the save stores it

and the Family History log gets an "Appearance changed" record with "Old sex: Male" / "New sex: Female" lines.

THE ONE RULE (same_villager_sex): two looks at a family member agree on the sex when they say the same sex, or when
either does not say, or when the person's name is one the Sex Changes file (or an Appearance changed record's Old sex
/ New sex lines) names. A person named there is the same person whichever sex a record shows: never a death and a
new arrival, never a sex to "fix". Two candidates stay a question, as before: this rule only lets a candidate
through, it never picks one. Nothing here writes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import vf1_long_paths as lp
import vf1_save_layout as layout
import vf1_text

KIND = "Sex Changes"
SLOT_ROOT = "Virtual Families 1 Patcher"
SEX_LINE = re.compile(r"^\s*(Old|New) sex:\s*(\S.*?)\s*$", re.I)
SEX_NUMBERS = {0: "M", 1: "F"}          # the game's sex field (CVillager +2A38h, the Family Tree's bio +4)


@dataclass(frozen=True)
class SexChange:
    old: str        # "M" or "F"
    new: str
    name: str


def path(folder: Path, slot: int) -> Path:
    """The slot's Sex Changes file (vf1gender.cpp DataPath)."""
    return layout.slot_place(folder, int(slot), "Data", KIND, f"{KIND} - Save {int(slot)}.txt")


def letter(sex) -> str | None:
    """"M" / "F" for any way a reader holds a sex ("Male", "female", "M", or the game's 0 / 1), else None."""
    if sex is None or isinstance(sex, bool):
        return None
    if isinstance(sex, int):
        return SEX_NUMBERS.get(sex)
    text = str(sex).strip().upper()
    return text[:1] if text[:1] in ("M", "F") else None


def parse(raw: bytes) -> list[SexChange]:
    """Every well-formed line, in order (a name in the save's own text: vf1_text.decode)."""
    out = []
    for line in raw.split(b"\n"):
        parts = line.rstrip(b"\r").split(b"\t", 2)
        if len(parts) != 3:
            continue
        old_raw, new_raw = parts[0].decode("ascii", "replace"), parts[1].decode("ascii", "replace")
        old, new, name = letter(old_raw), letter(new_raw), vf1_text.decode(parts[2])
        if old and new and old != new and name and len(old_raw.strip()) == 1 and len(new_raw.strip()) == 1:
            out.append(SexChange(old, new, name))
    return out


def read(folder: Path, slot: int) -> list[SexChange]:
    """Every change the slot's file holds, in order; a missing or unreadable file is no changes."""
    try:
        return parse(lp.long_path(path(folder, slot)).read_bytes())
    except OSError:
        return []


def changed_names(folder: Path | None, slot: int | None, extra=()) -> set[str]:
    """The names whose sex changed: the slot's Sex Changes file, plus `extra` (names a reader found in the Family
    History log's records, history_names)."""
    out = {n for n in extra if n}
    if folder is not None and slot is not None:
        out |= {c.name for c in read(folder, slot)}
    return out


def record_name(name: str | None, old_sex: str | None, new_sex: str | None) -> str | None:
    """The person an "Appearance changed" record (its Name, Old sex and New sex values) says changed sex -- the two
    differ -- else None."""
    old, new = letter(old_sex), letter(new_sex)
    return name if name and old and new and old != new else None


def history_names(entries) -> set[str]:
    """The names of the Family History log's "Appearance changed" records whose Old sex / New sex differ (entries
    with `kind` and `get`: vf1_family_history.Entry)."""
    out = set()
    for e in entries:
        if e.kind == "Appearance changed":
            n = record_name(e.get("Name"), e.get("Old sex"), e.get("New sex"))
            if n:
                out.add(n)
    return out


def is_sex_line(line: str) -> bool:
    """An Appearance changed record's "Old sex:" / "New sex:" line: kept as written, never a contradiction."""
    return bool(SEX_LINE.match(line))


def same_villager_sex(name, sex_a, sex_b, changed=frozenset()) -> bool:
    """THE rule: True when the two sexes agree (a side that does not say agrees), or when `name` (a name or
    several) is one whose sex changed."""
    if sex_a is None or sex_b is None or sex_a == "" or sex_b == "":
        return True
    a, b = letter(sex_a), letter(sex_b)
    if a is not None and b is not None:
        if a == b:
            return True
    elif str(sex_a).strip().lower() == str(sex_b).strip().lower():
        return True
    names = (name,) if isinstance(name, str) or name is None else tuple(name)
    return any(n in changed for n in names if n)
