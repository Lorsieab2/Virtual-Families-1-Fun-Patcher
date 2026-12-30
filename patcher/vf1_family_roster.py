"""Write Family Roster (the owner's #40): the family members living at home in one save, in one text file to read
and search.

The Virtual Villagers Fun Patcher's "Village Population" roster (its native/population_export/population_export.c:
WriteVillagePopulation, write_villager and publish_file), ported to Python and to a Virtual Families 1 family. It is
written only when asked: the Tools tab's Write Family Roster... and the Family Tree Maker's Tools > Write Family Roster.

Where
    <save folder>\\Virtual Families 1 Patcher\\Save <N>\\Logs\\Family Roster\\Family Roster.txt. As the Virtual
    Villagers roster, a file holds at most 256 people: a larger family goes on in "Family Roster 2.txt",
    "Family Roster 3.txt" ... and any higher-numbered file a larger family left there is deleted, so every file in the
    folder describes the family as it is now. The family is read from the save as the Family Tree Maker reads it
    (vf1_genealogy.load_village, with the members its tree file remembers); the save, the tree file and the other
    logs are only read.

How
    Each file is written to a temporary file of the write's own ("<its name>.<pid>-<thread>-<n>.tmp", under one gate:
    two writes never meet), flushed to the disk, then moved over the old one (os.replace), as the
    Virtual Villagers roster's publish_file (MoveFileExW): a write that fails puts back the files it had already
    replaced (their old text, kept in memory), removes the temporary files and leaves the old roster exactly as it
    was, never a half-written one nor one half old and half new. Every file call goes through vf1_long_paths, so a save
    folder of any length works. The text is English, as the logs are, in UTF-8 with Windows line ends.

What each family member's block says (the Virtual Villagers roster's fields, mapped to Virtual Families 1)
    Name (the whole name, with any last name, from the Names file) -- as Name; Age and Sex -- as Age and Sex; Head
    and Body -- the same numbers the Family History log writes; Nursing -- "Expecting: yes" for a mother-to-be, and
    Babies nursing -- "Babies on the way" when there are two or three; Likes and Dislikes -- the words the save's
    Family Tree keeps; Parents with their Head and Body -- the same block. Added for a family: Generation, Skin tone
    (the Skin Tones file), Career, each Spouse with their Head and Body, and Revived (a "Revived" record in the
    Family History log, or a revived snapshot in the Revive file of this very save).
    Left out, as Virtual Families keeps no such thing: Custom title, Special villager, Mask, Faction, the kept values
    of a title, the Father of the child she carries (the game keeps the parents of each baby, listed under the baby
    once born), and Skills (a family member has one career and its level, written as Career).

Who is listed (the owner: "Only the living, like VV")
    As the Virtual Villagers roster, the living only: it writes a villager only when living_villager passes
    (population_export.c:983-988, used at 1731 -- a live record of the village, not a look-alike, health above 0).
    Here that is a family member living at home (at_home): alive, and not left home. Left out: the dead, those who
    left home (college, Boarding School, The Talent Scout) or the house (Divorce Spouse, or gone with no word why),
    and a baby on the way until it is born. The departed stay in the logs and on the family tree, and a living
    member's block still names a departed spouse or parent.
"""
from __future__ import annotations

import itertools
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_family_history
import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_save_layout as layout

FOLDER = "Family Roster"                  # Save <N>\Logs\Family Roster
FILE_STEM = "Family Roster"
PEOPLE_PER_FILE = 256                     # the Virtual Villagers roster's VILLAGERS_PER_FILE
TITLE = f"{gen.GAME_TITLE} Family Roster"
NEWLINE = "\r\n"
_NUMBERED = re.compile(r"^(?:Family )?Roster (\d+)\.txt$", re.IGNORECASE)


@dataclass
class Written:
    """What one Write Family Roster wrote: the files (ordinary paths, file 1 first), the family members at home in
    them, and the higher-numbered files a larger family had left, deleted."""
    folder: Path
    slot: int
    family: str
    paths: list[Path]
    people: int
    removed: list[Path] = field(default_factory=list)


def roster_folder(folder: Path, slot: int) -> Path:
    """The folder of the slot's roster: <save folder>\\Patcher\\Save <N>\\Logs, or its longer place "Virtual Families 1
    Patcher\\Save <N>\\Logs\\Family Roster"."""
    return roster_path(folder, slot).parent


def roster_path(folder: Path, slot: int, number: int = 1) -> Path:
    """File ``number`` of the roster: "Family Roster.txt", then "Family Roster 2.txt", "Family Roster 3.txt" ..."""
    name = f"{FILE_STEM}.txt" if number == 1 else f"{FILE_STEM} {number}.txt"
    return layout.slot_place(folder, slot, "Logs", FOLDER, name)


# ---------------------------------------------------------------------------------------------- what is read
def _looks_match(p: gen.Person, name: str, head: str, body: str) -> bool:
    return (name == p.name or name in p.former) and head.strip() == str(p.head) and body.strip() == str(p.body)


def _match(village: gen.Village, name: str, head: str, body: str) -> gen.Person | None:
    """The family member a record names: their name and looks; else the one family member of that name (a look the
    record does not give, or one changed since)."""
    people = [p for p in village.known()]
    exact = [p for p in people if _looks_match(p, name, head, body)]
    if len(exact) == 1:
        return exact[0]
    named = [p for p in people if name and (name == p.name or name in p.former)]
    return named[0] if len(named) == 1 and not exact else None


def revived_ids(folder: Path, slot: int, village: gen.Village) -> set[int]:
    """The family members brought back with Revive a Family Member: a "Revived" record in the slot's Family History
    log, or a revived snapshot in the Revive file of this very save (vf1revive marks a snapshot revived)."""
    found: set[int] = set()
    history = vf1_family_history.read(Path(folder), slot)
    for e in history.entries if history is not None else []:
        if e.kind == "Revived":
            p = _match(village, e.get("Name") or "", e.get("Head") or "", e.get("Body") or "")
            if p is not None:
                found.add(p.id)
    import vf1_revive_backfill as revive
    try:
        save = lp.long_path(gen.save_path(Path(folder), slot)).read_bytes()
        data = lp.long_path(revive.sidecar_path(Path(folder), slot)).read_bytes()
    except OSError:
        return found
    sidecar = revive.read_sidecar(data)
    if sidecar is None or (sidecar.save_hash, sidecar.save_size) != (gen.fnv1a64(save), len(save)):
        return found
    for raw in sidecar.entries:
        snap = revive.Snapshot(raw)
        if snap.state != revive.STATE_REVIVED:
            continue
        for name in dict.fromkeys(n for n in (snap.whole_name, snap.name) if n):
            p = _match(village, name, str(snap.head), str(snap.body))
            if p is not None:
                found.add(p.id)
                break
    return found


# ---------------------------------------------------------------------------------------------- who is listed
def at_home(p: gen.Person) -> bool:
    """Listed on the roster: alive and at home -- the Virtual Villagers roster's living_villager (a live record of the
    village, health above 0), for a family. Not the dead, not those who left home or the house, not a baby on the
    way."""
    return p.alive and not p.left_home and not p.upcoming


def listed(village: gen.Village) -> list[gen.Person]:
    """The family members the roster lists, oldest first (their numbers on the Family Tree)."""
    return sorted((p for p in village.people.values() if at_home(p)),
                  key=lambda q: (q.number if q.number is not None else 1 << 30, q.order_key()))


# ---------------------------------------------------------------------------------------------- the text
def _number(value: int | None) -> str:
    return "unknown" if value is None else str(value)


def spouses(village: gen.Village, p: gen.Person) -> list[gen.Person]:
    """Everyone the family's records marry to ``p``: the other parent of their generation's couple, a spouse the
    Family History log names (a marriage with no child), and the other parent of each of their children."""
    people = village.people
    found: list[int] = []

    def add(pid) -> None:
        if pid is not None and pid != p.id and pid in people and not people[pid].upcoming and pid not in found:
            found.append(pid)
    for couple in village.couples.values():
        if p.id in couple:
            for pid in couple:
                add(pid)
    add(p.partner)
    for q in people.values():
        if q.partner == p.id:
            add(q.id)
    for child in village.children_of(p.id):
        add(child.mother if child.father == p.id else child.father)
    return sorted((people[pid] for pid in found), key=lambda q: q.order_key())


def career_text(p: gen.Person) -> str:
    """"Pastry Designer, Novice": the game's own words, as the Family Tree Maker's Career line; "" without one."""
    import vf1_game_mechanics as gm
    if p.career is None or not 0 <= p.career < len(gm.CAREER_LIST):
        return ""
    career = gm.CAREER_LIST[p.career].name
    level = p.career_level
    return f"{career}, {gm.LEVELS[level]}" if level is not None and 0 <= level < len(gm.LEVELS) else career


def skin_text(p: gen.Person) -> str:
    import vf1_skin_tones
    return str(vf1_skin_tones.tone_name(p.skin_tone)) if p.skin_tone else ""


def person_lines(village: gen.Village, p: gen.Person, number: int, revived: set[int]) -> list[str]:
    """One family member's block, in the Virtual Villagers roster's order and wording."""
    people = village.people
    lines = [f"Family member {number}", f"  Name: {p.name}", f"  Generation: {gen.roman(p.generation)}"]
    lines.append(f"  Age: {_number(p.years)}")
    lines.append(f"  Sex: {p.sex or '(unknown)'}")
    lines += [f"  Head: {_number(p.head)}", f"  Body: {_number(p.body)}"]
    for label, text in (("Skin tone", skin_text(p)), ("Career", career_text(p))):
        if text:
            lines.append(f"  {label}: {text}")
    if p.expecting:
        lines.append("  Expecting: yes")
        babies = sum(1 for q in people.values() if q.upcoming and q.mother == p.id)
        if babies > 1:
            lines.append(f"  Babies on the way: {babies}")
    for label, words in (("Likes", p.likes), ("Dislikes", p.dislikes)):
        if words:
            lines.append(f"  {label}: {', '.join(words)}")
    for q in spouses(village, p):
        lines += [f"  Spouse: {q.name}" + (" (divorced)" if q.divorced or p.divorced else ""),
                  f"    Head: {_number(q.head)}", f"    Body: {_number(q.body)}"]
    parents = [(label, people[pid]) for label, pid in (("Father", p.father), ("Mother", p.mother))
               if pid is not None and pid in people]
    if parents:
        lines.append("  Parents:")
        for label, q in parents:
            lines += [f"    {label}: {q.name}", f"      Head: {_number(q.head)}", f"      Body: {_number(q.body)}"]
    lines.append(f"  Revived: {'yes' if p.id in revived else 'no'}")
    return lines


def roster_texts(village: gen.Village, revived: set[int], when: datetime) -> list[str]:
    """The roster's files, each its whole text: PEOPLE_PER_FILE family members at home a file (listed), oldest first
    (their numbers on the Family Tree). A family with no one at home is one file with the heading only, never the old
    roster left in place."""
    people = listed(village)
    chunks = [people[k:k + PEOPLE_PER_FILE] for k in range(0, len(people), PEOPLE_PER_FILE)] or [[]]
    family = village.tribe or "(no name)"
    texts = []
    start = 1
    for k, chunk in enumerate(chunks, 1):
        lines = [TITLE, f"Family: {family} (Save {village.slot})", f"Written: {when:%Y-%m-%d %H:%M:%S}",
                 f"Family members at home: {len(people)}"]
        if len(chunks) > 1:
            lines.append(f"File {k} of {len(chunks)}: family members {start} to {start + len(chunk) - 1}")
        lines.append("")
        for n, p in enumerate(chunk, start):
            lines += person_lines(village, p, n, revived) + [""]
        start += len(chunk)
        texts.append(NEWLINE.join(lines) + NEWLINE)
    return texts


# ---------------------------------------------------------------------------------------------- the files
def _write_bytes(path: Path, data: bytes) -> None:
    with open(lp.long_path(path), "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _write_file(path: Path, text: str) -> None:
    _write_bytes(path, text.encode("utf-8"))


def _temporary(path: Path) -> Path:
    return path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}-{next(_TEMPORARY)}.tmp")


def _old_bytes(path: Path) -> bytes | None:
    """The file's text now (a roster file is small), None when there is no file; OSError when it cannot be read."""
    try:
        return lp.long_path(path).read_bytes()
    except FileNotFoundError:
        return None


def _put_back(replaced: list[tuple[Path, bytes | None]]) -> None:
    """After a failed write: each file this write had already replaced, last first, back as it was -- its old text,
    through a temporary file moved over it, or no file where there was none."""
    for path, old in reversed(replaced):
        try:
            if old is None:
                lp.long_path(path).unlink(missing_ok=True)
                continue
            temporary = _temporary(path)
            try:
                _write_bytes(temporary, old)
                os.replace(lp.long_path(temporary), lp.long_path(path))
            finally:
                lp.long_path(temporary).unlink(missing_ok=True)
        except OSError:
            pass


# Every roster write, from its temporary files to the removal of the files a larger family left, is made under this
# gate: two writes of one roster (the Tools tab's and the Family Tree Maker's) never meet at a temporary file.
_GATE = threading.RLock()
_TEMPORARY = itertools.count(1)             # the temporary files' numbers, never one twice in a run (under the gate)


def publish(paths: list[Path], texts: list[str]) -> None:
    """Every file written to a temporary file of this write's own first (in its folder, named for the process, the
    thread and the write: "<name>.<pid>-<thread>-<n>.tmp"), the old files read, then each moved over its old one. Any
    failure puts back every file this write had already replaced (a later file open in another program: the earlier
    ones get their old text again, and a file that was not there is removed), removes every temporary file of this
    write, and only those, and raises: the old roster is left as it was, never half old and half new."""
    temporaries = [_temporary(path) for path in paths]
    replaced: list[tuple[Path, bytes | None]] = []
    try:
        for temporary, text in zip(temporaries, texts):
            _write_file(temporary, text)
        olds = [_old_bytes(path) for path in paths]
        for temporary, path, old in zip(temporaries, paths, olds):
            os.replace(lp.long_path(temporary), lp.long_path(path))
            replaced.append((path, old))
    except BaseException:
        _put_back(replaced)
        for temporary in temporaries:
            try:
                lp.long_path(temporary).unlink(missing_ok=True)
            except OSError:
                pass
        raise


def write_roster(folder: Path, slot: int, when: datetime | None = None,
                 village: gen.Village | None = None) -> Written:
    """Write the slot's Family Roster (and only it). ``village``: the family already read (the Family Tree Maker's),
    else it is read from the save. Raises vf1_genealogy.GenealogyError when the save cannot be read and OSError when
    a file cannot be written; then the roster already there is left as it was."""
    folder = Path(folder)
    if village is None:
        # As the Family Tree Maker reads the family: with the members its tree file remembers (a spouse whose record
        # the save gave to another spouse), only read (write_memory False).
        village = gen.load_village(folder, gen.GAME, slot, remember=True, write_memory=False)
    texts = roster_texts(village, revived_ids(folder, slot, village), when or datetime.now())
    target = roster_folder(folder, slot)
    with _GATE:
        paths = [roster_path(folder, slot, k) for k in range(1, len(texts) + 1)]
        for path in paths:
            lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
        publish(paths, texts)
        removed = []
        for old in lp.iterdir(target):
            m = _NUMBERED.match(old.name)
            if m and int(m.group(1)) > len(paths):
                try:
                    lp.long_path(old).unlink()
                    removed.append(old)
                except OSError:
                    pass
    return Written(folder, slot, village.tribe, paths, len(listed(village)), removed)


def describe(written: Written) -> str:
    """The Run Log's words for one write (English, as the log is)."""
    family = written.family or "(no name)"
    more = f" (and {len(written.paths) - 1} more files beside it)" if len(written.paths) > 1 else ""
    gone = f"; {len(written.removed)} older roster files deleted" if written.removed else ""
    return (f"Write Family Roster: {family} (Save {written.slot}): {written.people} family members at home "
            f"written to {lp.shown_path(written.paths[0])}{more}{gone}.")
