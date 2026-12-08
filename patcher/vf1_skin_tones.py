"""Skin Tones (vf1skin.dll): the tones, the inheritance rule and the per-save file, as the patcher's Python reads them.

One place for what the patcher must agree on with native/vf1skin/vf1skin.cpp (tests/test_skin_tones.py holds the two
together):

THE TONES. 1..10, light to dark: the owner's ten (2026-11-26), the Virtual Villagers patcher's names and colours. 15 is
Default/Base Game (the game's own skin), since 2026-12-04 a tone like the others; 0 is "none yet" (drawn as the game's
own too). The numbers never changed, so an older file's tones read exactly as they were.

THE SCALE (the owner, 2026-12-04: "Game default's skin tone is considered a tone ... it can be inherited by villagers
too", "i think default should be skin tone 1, then porcelain etc."; the Virtual Villagers patcher's skin_tone_rules.h):
Default/Base Game is FIRST, then Porcelain .. Ebony. A RANK is a place on it, 1..SCALE (11); the head rule and every
random roll work on ranks. RANDOM INHERITANCE (settings.ini [SkinTones] RandomInheritance, 0 off .. 100): that share of
babies get any of the eleven, the rest the head rule.

THE FILE. "<save folder>\\Virtual Families 1 Patcher Data\\Skin Tones\\<save file>.dat", one per save FILE, in the Up to
28 Children file's layout (vf1kids.cpp): the tag "VF1SKIN\\0", version 1, "VF1V101\\0", the file's size, the FNV-1a 64
and size of the save it was written with, the generations, parent 1's slot and sex, the entry count, the entries
(ENTRY bytes each) and the FNV-1a 64 of everything before it. Copy, Move and Delete Player Slot, Rename Family, Back Up
Saves and Game Speed carry it and re-match it to a save they rewrite (vf1_genealogy.sidecar_key / children_rekeys).

One entry: the villager slot (-1 when they are not in the house), sex, the stored name (25 bytes and a NUL), the tone
(the Virtual Villagers patcher's value byte: 0 none, 1..10, 15 Default/Base Game), the birth tone ("Reset to birth tone" puts it
back), head and body as last seen, two Family Tree places (generation 0: none) and a person number (a copy the game
makes of someone shares it).

THE TOOLS TAB'S SKIN TONES WINDOW (the Virtual Families 2 patcher's src/vf2_skin_tones.py, the same tool): see and
change each family member's tone in a closed game's saves.

    Which file the game uses for save N (vf1skin.cpp AfterLoad), and so the one file changed here
    1. the N file, when it names the hash and size of save N as it is on disk;
    2. else the N+20 file (the game's previous save's), when it names save N;
    3. else the N file, when it is valid and its generations, parent 1's slot and parent 1's sex are the save's
       current Family Tree's (SameFamily).
    None: the family has no skin tones yet (it is played once with Skin Tones on). A damaged N file: nothing is
    changed (the DLL sets it aside itself).

    A household member's entry: slot, sex and stored name all match. Changing a person changes the tone of every
    entry with their person number (copies of one person); only those tone bytes and the checksum change (the save's
    hash and size stay: the save is not changed).

    Safety, as Rename Family (vf1_rename_family): refused while the game runs; the save folder is backed up first
    ("(before skin tones)"); the file is written beside itself and swapped in, read back and checked, and put back on
    any failure. One "Appearance changed" record per changed person is added to the slot's Family History log when
    one exists ("How: Skin Tones window"; the game's own Change Appearance writes "How: Change Appearance"). The
    window's code is in vf1_patcher_gui.py; nothing here touches Tk.

    Each family member is shown with the mother and father the records name, as the Family Tree Maker reads them
    (vf1_genealogy: the save's Family Tree merged with the Family History log's Birth records); a parent no record
    names is not shown.
"""
from __future__ import annotations

import os
import re
import struct
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

TONE_NAMES = ("Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown", "Medium brown", "Deep brown",
              "Dark", "Ebony")
TONE_COLOURS = ("#fbe3d7", "#e1bd9c", "#d4aa7f", "#c19b6b", "#bf7e4e", "#a46d43", "#885834", "#69442a", "#4a2d1c",
                "#2b1b12")
TONE_COUNT = len(TONE_NAMES)
TONE_NONE = 0
TONE_DEFAULT = 15
DEFAULT_NAME = "Default/Base Game"    # the owner, 2026-12-04: "Default/Base Game is my suggestion"
LOG_WORD = "skin tone"          # "Old skin tone: ..." / "New skin tone: ..." in an "Appearance changed" record

FOLDER = "Skin Tones"
MAGIC = b"VF1SKIN\x00"
TAG = b"VF1V101\x00"
HEADER = 52
ENTRY = 64
MAX_ENTRIES = 400
HOUSEHOLD = 30                  # villager slots 0..29 (SKIN_HOUSEHOLD_SLOTS)
TREE_GENERATIONS = 30           # Family Tree places: generation 0 (none) .. 30 (SKIN_TREE_GENERATIONS)
PLACES = 8                      # parent 1, parent 2, six children


SCALE = TONE_COUNT + 1          # the eleven: Default/Base Game, then the ten
PREFERRED_PERCENT = 80          # 4 in 5 of the randomly made get the Preferred skin tone
NO_PREFERENCE = 0
RANDOM_DEFAULT = 0              # Random inheritance, players' default: off
RANDOM_OWNERS_DEFAULT = 50      # Owner's Defaults: on, at 50 (half random, half from the parents) ("my entire village to roughly be equal across all skin
                                # tones including default", the owner, 2026-12-04)


def tone_name(tone: int) -> str:
    """A tone as the menus and the log write it: "Copper", or "Default/Base Game" (15, or 0 for none yet)."""
    return TONE_NAMES[tone - 1] if 1 <= tone <= TONE_COUNT else DEFAULT_NAME


def is_tone(tone) -> bool:
    """1..10 or 15 (Default/Base Game)."""
    return not isinstance(tone, bool) and isinstance(tone, int) and (1 <= tone <= TONE_COUNT or tone == TONE_DEFAULT)


def rank(tone: int) -> int:
    """`tone`'s place on the scale: Default/Base Game 1, Porcelain 2 .. Ebony 11; 0 when it is not a tone."""
    if tone == TONE_DEFAULT:
        return 1
    return tone + 1 if is_tone(tone) else 0


def tone_at(place: int) -> int:
    """The tone at rank `place`, held to 1..SCALE."""
    place = min(max(place, 1), SCALE)
    return TONE_DEFAULT if place == 1 else place - 1


def scale() -> list[int]:
    """The eleven tones in the pickers' order: Default/Base Game, then light to dark."""
    return [tone_at(k) for k in range(1, SCALE + 1)]


def inherit(father: int, mother: int, r100: int, r3: int, rn: int) -> int:
    """A baby's tone (vf1skin.cpp Inherit; the Virtual Villagers patcher's vvfp_skin_tone_inherit, on ranks): `father`,
    `mother` tones, anything else for not known; r100, r3 and rn the rolls rand(100), rand(3) and rand(11). Always a
    tone."""
    father, mother = rank(father), rank(mother)
    if r100 % 100 < 5 or (father == 0 and mother == 0):
        return tone_at(rn % SCALE + 1)
    father, mother = father or mother, mother or father
    return tone_at((father + mother) // 2 + r3 % 3 - 1)


def newborn(father: int, mother: int, random_percent: int, rr: int, r100: int, r3: int, rn: int) -> int:
    """A baby's tone with Random inheritance's chance (vf1skin.cpp Newborn; vvfp_skin_tone_newborn): rr is one more
    roll, rand(100)."""
    if rr % 100 < random_percent:
        return tone_at(rn % SCALE + 1)
    return inherit(father, mother, r100, r3, rn)


def random_tone(preferred: int, r100: int, rn: int) -> int:
    """A randomly made family member's tone (vf1skin.cpp RandomTone; vvfp_skin_tone_random): `preferred` 0 none, else
    a tone; r100, rn the rolls rand(100) and rand(11). With none, each of the eleven alike; with one, 4 in 5 get it and
    the rest one of the other ten."""
    want = rank(preferred)
    if want == 0:
        return tone_at(rn % SCALE + 1)
    if r100 % 100 < PREFERRED_PERCENT:
        return preferred
    other = rn % (SCALE - 1) + 1
    return tone_at(other + 1 if other >= want else other)


@dataclass
class Person:
    slot: int
    sex: int
    name: bytes
    tone: int
    birth: int
    head: int
    body: int
    places: tuple[tuple[int, int], ...]
    person: int


@dataclass
class TonesFile:
    save_hash: int
    save_size: int
    generations: int
    parent_slot: int
    parent_sex: int
    people: list[Person]


def fnv1a64(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def read(data: bytes) -> TonesFile | None:
    """The file as vf1skin.dll reads it (vf1skin.cpp ReadSidecar), or None when the DLL would set it aside."""
    if len(data) < HEADER + 8 or data[:8] != MAGIC or data[12:20] != TAG:
        return None
    version, size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 20)[0]
    count = struct.unpack_from("<I", data, 48)[0]
    if version != 1 or size != len(data) or count > MAX_ENTRIES or len(data) != HEADER + count * ENTRY + 8:
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    people = []
    for i in range(count):
        e = data[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]
        slot, sex = struct.unpack_from("<ii", e, 0)
        name = e[8:34]
        # the birth byte's top bits: an unborn twin's or triplet's Twins and triplets outcome (1..3), for its Birth record
        tone, birth, twins = e[34], e[35] & 0x0F, e[35] >> 4
        if twins > 3:
            return None
        head, body, g0, g1, p0, p1, person = struct.unpack_from("<iiiiiiI", e, 36)
        if not (-1 <= slot < HOUSEHOLD) or sex not in (0, 1) or name[25] != 0:
            return None
        if not (tone <= TONE_COUNT or tone == TONE_DEFAULT) or not (birth <= TONE_COUNT or birth == TONE_DEFAULT):
            return None
        if not all(0 <= g <= TREE_GENERATIONS and 0 <= q < PLACES for g, q in ((g0, p0), (g1, p1))):
            return None
        places = tuple((g, p) for g, p in ((g0, p0), (g1, p1)) if g)
        people.append(Person(slot, sex, name.split(b"\0", 1)[0], tone, birth, head, body, places, person))
    save_hash, save_size, gens, pslot, psex = struct.unpack_from("<QIiii", data, 24)
    return TonesFile(save_hash, save_size, gens, pslot, psex, people)


# ---------------------------------------------------------------------------------------------------------------------
# The Tools tab's Skin Tones window (see the module's notes)
# ---------------------------------------------------------------------------------------------------------------------

SLOTS = (1, 2, 3, 4, 5)
PREVIOUS_SAVE_OFFSET = 20        # vf1skin_sites.h SKIN_SAVE_BACKUP_OFFSET: save N's previous save is N+20
NONE = TONE_NONE
GAME_OWN = TONE_DEFAULT
GAME_OWN_LABEL = DEFAULT_NAME
RESET_LABEL = "Reset to birth tone"
NOT_SET_LABEL = "(not set yet)"
NO_TONE_YET = "(no tone yet: play this family once)"
PRESETS = (GAME_OWN_LABEL,) + tuple(f"S{k} {name}" for k, name in enumerate(TONE_NAMES, start=1))   # scale() order
_TONE_AT = 34                    # an entry's tone byte


class SkinToneError(Exception):
    """A change that was refused or failed, with a reason a player can read."""


class GameRunning(SkinToneError):
    """The game that uses this save folder is running."""


def sidecar_path(folder: Path, number: int) -> Path:
    """The tones file of save file ``number`` (vf1skin.cpp SidecarPath)."""
    import vf1_save
    return Path(folder) / vf1_save.PATCHER_DATA / FOLDER / f"{vf1_save.SAVE_PREFIX}{number}.ldw.dat"


def describes(tones: TonesFile, save: bytes) -> bool:
    return tones.save_size == len(save) and tones.save_hash == fnv1a64(save)


def tone_label(tone: int) -> str:
    """The tone as the window's box shows it."""
    if tone == NONE:
        return NOT_SET_LABEL
    return f"S{tone} {TONE_NAMES[tone - 1]}" if 1 <= tone <= TONE_COUNT else GAME_OWN_LABEL


def choice_value(label: str, birth: int) -> int | None:
    """The tone a box's choice stores, or None for a choice that changes nothing ("(not set yet)")."""
    if label == GAME_OWN_LABEL:
        return GAME_OWN
    if label == RESET_LABEL:
        return birth if is_tone(birth) else None
    if label in PRESETS:
        return PRESETS.index(label)
    return None


def choices(member: "Member") -> list[str]:
    """The box's values for one family member: the presets, and Reset to birth tone when they have one."""
    out = list(PRESETS)
    if is_tone(member.birth):
        out.append(RESET_LABEL)
    return out


@dataclass
class Member:
    slot: int                 # the villager slot
    gender: int               # 0 male, 1 female
    name: str                 # the whole name
    age_years: int
    head: int
    body: int
    entry: int | None         # index into the file's entries, or None (no tone yet)
    tone: int = NONE
    birth: int = NONE
    mother: str | None = None   # as the Family Tree Maker reads the family (the save, merged with the Family History
    father: str | None = None   # log by vf1_genealogy); None when no record names them (never guessed)

    @property
    def editable(self) -> bool:
        return self.entry is not None

    @property
    def parents_text(self) -> str:
        """"mother Ann, father Bob" (only the parents a record names), or ""."""
        return ", ".join(f"{word} {name.rstrip(' ')}" for word, name in (("mother", self.mother),
                                                                          ("father", self.father)) if name)

    @property
    def shown_tone(self) -> str:
        return tone_label(self.tone) if self.editable else NO_TONE_YET


@dataclass
class Family:
    folder: Path
    slot: int
    problem: str | None = None            # why nothing can be changed (no tones yet, a damaged file, ...)
    path: Path | None = None              # the file the game uses for this save
    data: bytes = b""                     # its bytes as read
    tones: TonesFile | None = None
    members: list[Member] = field(default_factory=list)
    generations: int = 0


def _stored_name(villager) -> bytes:
    """The villager's name as the save stores it (bio +0x10, 25 bytes and a NUL), as the DLL compares it."""
    raw = villager.raw[0x18:0x18 + 25]
    end = raw.find(b"\0")
    return bytes(raw if end < 0 else raw[:end])


def _family_tree_key(save) -> tuple[int, int, int] | None:
    cur = save.current_family
    if cur is None:
        return None
    return save.generation, cur.parent1.slot, cur.parent1.sex


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SkinToneError(f"Could not read {path.name}: {exc}") from exc


def choose_file(folder: Path, slot: int, save_bytes: bytes,
                save) -> tuple[Path | None, bytes, TonesFile | None, str | None]:
    """The file the game uses for save ``slot`` (path, bytes, parsed), or (None, b"", None, why)."""
    own = sidecar_path(folder, slot)
    own_bytes = _read(own)
    own_file = read(own_bytes) if own_bytes is not None else None
    if own_bytes is not None and own_file is None:
        return None, b"", None, (f"The skin tones file {own.name} is damaged, so nothing can be changed. The game "
                                 "sets it aside by itself the next time it loads this family.")
    if own_file is not None and describes(own_file, save_bytes):
        return own, own_bytes, own_file, None
    previous = sidecar_path(folder, slot + PREVIOUS_SAVE_OFFSET)
    previous_bytes = _read(previous)
    previous_file = read(previous_bytes) if previous_bytes is not None else None
    if previous_file is not None and describes(previous_file, save_bytes):
        return previous, previous_bytes, previous_file, None
    key = _family_tree_key(save)
    if own_file is not None and key is not None and \
            (own_file.generations, own_file.parent_slot, own_file.parent_sex) == key:
        return own, own_bytes, own_file, None
    return None, b"", None, ("This family has no skin tones yet. Play it once with the Skin Tones patch on: the "
                             "game gives everybody a tone then.")


def read_family(folder: Path, slot: int) -> Family:
    """The family in ``slot`` and the tones the game uses for it. Only read."""
    import vf1_names
    import vf1_save
    folder = Path(folder)
    family = Family(folder, slot)
    save_file = folder / f"{vf1_save.SAVE_PREFIX}{slot}.ldw"
    try:
        data = save_file.read_bytes()
    except FileNotFoundError:
        family.problem = "This slot has no family."
        return family
    except OSError as exc:
        family.problem = f"The save could not be read: {exc}"
        return family
    try:
        save = vf1_save.parse_save(data)
    except (vf1_save.SaveFormatError, ValueError, struct.error):
        family.problem = f"{save_file.name} is not a Virtual Families save the game can load."
        return family
    family.generations = save.generation
    try:
        path, raw, tones, problem = choose_file(folder, slot, data, save)
    except SkinToneError as exc:
        family.problem = str(exc)
        return family
    family.path, family.data, family.tones, family.problem = path, raw, tones, problem
    book = vf1_names.Book(folder)
    for v in save.household():
        entry = None
        if tones is not None:
            stored = _stored_name(v)
            entry = next((k for k, e in enumerate(tones.people)
                          if e.slot == v.slot and e.sex == v.sex and e.name == stored), None)
        member = Member(v.slot, v.sex, book.full(slot, v.name), v.years, v.head, v.body, entry)
        if entry is not None:
            member.tone, member.birth = tones.people[entry].tone, tones.people[entry].birth
        family.members.append(member)
    _add_parents(folder, slot, family.members)
    return family


def _add_parents(folder: Path, slot: int, members: list[Member]) -> None:
    """Each member's mother and father as vf1_genealogy reads the family: the save's Family Tree with the Family History
    log's Birth records merged in (an earlier spouse's children, a father the tree no longer holds). Only what a record
    names; a family the genealogy cannot read leaves every parent unknown."""
    import vf1_genealogy as gen
    try:
        village = gen.load_village(folder, slot=slot)
    except (gen.GenealogyError, OSError, ValueError, IndexError, struct.error):
        return
    people = village.people
    by_slot: dict[int, list] = {}
    for p in people.values():
        if p.slot is not None and p.alive and not p.upcoming:
            by_slot.setdefault(p.slot, []).append(p)
    for m in members:
        hits = [p for p in by_slot.get(m.slot, []) if p.name == m.name]
        if len(hits) != 1:
            continue                       # nobody, or two: never a guess
        p = hits[0]
        m.mother = people[p.mother].name if p.mother in people else None
        m.father = people[p.father].name if p.father in people else None


@dataclass
class Change:
    member: Member
    old: int
    new: int


@dataclass
class ToneResult:
    folder: Path
    slot: int
    path: Path
    backup: object                                       # vf1_save_backup.BackupResult
    changes: list[Change] = field(default_factory=list)
    notes: list[Path] = field(default_factory=list)      # the Family History files that noted the changes


def edited(data: bytes, family: Family, wanted: dict[int, int],
           entries: dict[int, tuple["Member", int]] | None = None) -> tuple[bytes, list[Change]]:
    """The file's bytes with each wanted tone (villager slot -> stored tone) set on every entry of that person: only
    those tone bytes and the checksum change. ``entries`` (entry index -> (the person, stored tone)) sets people who
    are not in the house (the dead and gone the file keeps, slot -1) the same way: By generation."""
    tones = read(data)
    if tones is None:
        raise SkinToneError("The skin tones file is damaged, so nothing can be changed.")
    out = bytearray(data)
    changes: list[Change] = []
    by_slot = {m.slot: m for m in family.members}
    todo: list[tuple[Member | None, int]] = [(by_slot.get(slot), new) for slot, new in wanted.items()]
    for k, (member, new) in (entries or {}).items():
        if not 0 <= k < len(tones.people):
            raise SkinToneError("That person has no skin tone in the file any more.")
        member.entry = k
        todo.append((member, new))
    for member, new in todo:
        if member is None or member.entry is None:
            raise SkinToneError("That family member has no skin tone yet: play this family once with Skin Tones on.")
        if isinstance(new, bool) or not isinstance(new, int) or not (1 <= new <= TONE_COUNT or new == GAME_OWN):
            raise SkinToneError(f"{new} is not a skin tone.")
        old = out[HEADER + member.entry * ENTRY + _TONE_AT]
        if new == old:
            continue
        person = tones.people[member.entry].person
        for k, e in enumerate(tones.people):
            if k == member.entry or (person and e.person == person):
                out[HEADER + k * ENTRY + _TONE_AT] = new
        changes.append(Change(member, old, new))
    struct.pack_into("<Q", out, len(out) - 8, fnv1a64(bytes(out[:-8])))
    return bytes(out), changes


def _refuse_if_running(folder: Path, processes) -> None:
    import vf1_save_backup as save_backup
    exe = save_backup.game_exe_name(folder)
    try:
        running = processes.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise SkinToneError(f"Could not check whether {exe} is running, so nothing was changed ({exc}).") from exc
    if running:
        raise GameRunning(
            f"{exe} is running. Close the game first (quit it normally from its menu): it writes the skin tones "
            "itself when it saves, which would put the old ones back. Nothing was changed."
        )


def _write_atomically(path: Path, data: bytes) -> None:
    temporary = path.with_name(f"{path.name}.skin-{uuid.uuid4().hex[:12]}.tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise
    if path.read_bytes() != data:
        raise SkinToneError(f"{path.name} did not read back as written.")


_CHANGED = re.compile(r"^\[[^\]]*\] Appearance changed (\d+)\r?$", re.MULTILINE)


def history_record(change: Change, generations: int, when: datetime, number: int,
                   how: str = "Skin Tones window") -> str:
    """One "Appearance changed" record, in the Family History log's own layout (vf1logs.cpp EV_APPEARANCE: Self,
    Field)."""
    m = change.member
    return (f"[{when:%Y-%m-%d %H:%M:%S}] Appearance changed {number}\r\n"
            f"  Name: {m.name}\r\n"
            + (f"  Age: {m.age_years}\r\n" if m.age_years >= 0 else "")     # -1: not known (the departed)
            + f"  Sex: {'Female' if m.gender == 1 else 'Male'}\r\n"
            f"  Head: {m.head}\r\n"
            f"  Body: {m.body}\r\n"
            f"  Old {LOG_WORD}: {tone_name(change.old)}\r\n"
            f"  New {LOG_WORD}: {tone_name(change.new)}\r\n"
            f"  How: {how}\r\n"
            f"  Generation: {generations}\r\n\r\n")


def log_changes(folder: Path, slot: int, changes: list[Change], generations: int, when: datetime,
                how: str = "Skin Tones window") -> Path | None:
    """One "Appearance changed" record per change, added to the slot's newest Family History file and numbered after
    every earlier one in all of its files, if the log exists; returns the file written. Old files are never
    rewritten, and no log is ever started."""
    import vf1_family_history as family_history
    import vf1_text
    files = family_history.files(folder, slot)
    if not files or not changes:
        return None
    number = 1
    for path in files:
        text = vf1_text.decode_lines(path.read_bytes())
        number = max([number] + [int(n) + 1 for n in _CHANGED.findall(text)])
    newest = files[-1]
    data = newest.read_bytes()
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    text = "".join(history_record(c, generations, when, number + k, how) for k, c in enumerate(changes))
    with open(newest, "ab") as out:
        out.write(prefix + text.encode("utf-8"))
    return newest


def set_tones(folder: Path, slot: int, wanted: dict[int, int], processes=None,
              now: datetime | None = None, entries: dict[int, tuple[Member, int]] | None = None,
              how: str = "Skin Tones window") -> ToneResult:
    """Set the tones ``wanted`` (villager slot -> stored tone: 1..10, 15 Default/Base Game) for the family in ``slot``,
    and ``entries`` (entry index -> (the person, stored tone): the dead and gone the file keeps, By generation).

    Refused (SkinToneError, nothing changed) while the game runs, when the family has no tones file or a damaged one,
    or when nothing would change. Otherwise the folder is backed up first, the file is replaced atomically and read
    back, and any failure puts it back as it was."""
    import vf1_save_backup as save_backup
    folder = Path(folder)
    if slot not in SLOTS:
        raise SkinToneError(f"There is no family slot {slot}.")
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    family = read_family(folder, slot)
    if family.problem is not None or family.tones is None or family.path is None:
        raise SkinToneError(family.problem or "This family has no skin tones yet.")
    new_bytes, changes = edited(family.data, family, wanted, entries)
    if not changes:
        raise SkinToneError("Nothing to change: every family member already has the tone chosen.")
    expected = read(new_bytes)
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=save_backup.BEFORE_SKIN_TONES)
    except save_backup.BackupError as exc:
        raise SkinToneError(f"The backup before changing the skin tones failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    path, original = family.path, family.data
    try:
        changed_meanwhile = path.read_bytes() != original
    except OSError as exc:
        raise SkinToneError(f"{path.name} could not be read again, so nothing was changed ({exc}).") from exc
    if changed_meanwhile:
        # Someone else changed it during the backup: leave their file as it is (never put ours back over it).
        raise SkinToneError(f"{path.name} changed while the skin tones were being set, so nothing was changed. "
                            f"A backup is in {backup.backup_folder}.")
    try:
        _write_atomically(path, new_bytes)
        if read(path.read_bytes()) != expected:
            raise SkinToneError(f"{path.name} does not hold the new skin tones.")
    except (OSError, SkinToneError) as exc:
        problem = None
        try:
            if path.read_bytes() != original:
                _write_atomically(path, original)
        except (OSError, SkinToneError) as undo:
            problem = undo
        if problem is not None:
            raise SkinToneError(
                f"Setting the skin tones failed ({exc}) and {path.name} could not be put back ({problem}). "
                f"Your backup is in {backup.backup_folder}.") from exc
        raise SkinToneError(
            f"Setting the skin tones failed ({exc}); the file was put back as it was. A backup is in "
            f"{backup.backup_folder}.") from exc
    notes: list[Path] = []
    try:
        noted = log_changes(folder, slot, changes, family.generations, when, how)
        if noted is not None:
            notes.append(noted)
    except OSError:
        pass            # the tones are set; a log the patcher cannot write is left as it is
    return ToneResult(folder, slot, path, backup, changes, notes)


# ---------------------------------------------------------------------------------------------------------------------
# By generation (the owner, 2026-12-07: "and allow changing skin tones in the family tree. per generation like how
# last names will work"): everyone the family tree knows (vf1_tree_last_names.load: generations 1 the founders, a
# child one below the later of their parents, a married-in spouse beside their spouse), each with the tone the file
# keeps for them, when it keeps one.
# ---------------------------------------------------------------------------------------------------------------------

NO_ENTRY = ("no skin tone is kept for them: the game gives a tone to each person it sees with Skin Tones on, and "
            "the file has none for them")
TWO_ENTRIES = "two people in the skin tones file match their name and looks, so they cannot be told apart"


@dataclass
class TreeTone:
    """One person of the family tree as By generation shows them."""
    person: object                      # vf1_tree_last_names.TreePerson
    member: Member | None               # the household member (a villager slot), or one made for a file entry
    entry: int | None                   # the file entry the tone is set on (copies share its person number)
    household: bool = False
    problem: str | None = None          # why the tone cannot be changed (shown on the grayed-out row)

    @property
    def tone(self) -> int:
        return self.member.tone if self.member is not None else NONE


def inherited_tone(father: int, mother: int) -> int | None:
    """The tone By generation's autofill gives a child born to parents of these tones (0, or any non-tone: not known):
    the head rule of ``inherit`` (vf1skin.cpp Inherit) at its middle: the average of the parents' places on the scale,
    or the one known parent's; the game's own +-1 and 5 in 100 random rolls are not made. None when neither parent's
    tone is known (the game would draw any of the eleven)."""
    f, m = rank(father), rank(mother)
    if f == 0 and m == 0:
        return None
    return inherit(father, mother, 99, 1, 0)


def tree_tones(folder: Path, slot: int, family: Family | None = None) -> tuple[Family, object, list[TreeTone]]:
    """(the household's tones, the family tree, a TreeTone for everyone the tree knows, oldest generation first). A
    living household member is matched by whole name, head, body and sex; anyone else by an entry of the file that is
    not in the house (slot -1) with their sex, head, body and (whole) name. Only read."""
    import vf1_names
    import vf1_text
    import vf1_tree_last_names as tree_names
    folder = Path(folder)
    family = family if family is not None else read_family(folder, slot)
    tree = tree_names.load(folder, slot)
    book = vf1_names.Book(folder)
    out: list[TreeTone] = []
    household = {}
    in_house = {m.slot for m in family.members}
    for m in family.members:
        household.setdefault((m.name, m.head, m.body, m.gender), []).append(m)
    for p in tree.people:
        row = TreeTone(p, None, None)
        out.append(row)
        if family.problem is not None or family.tones is None:
            row.problem = family.problem or NO_TONE_YET
            continue
        if p.key is None:
            row.problem = "their looks are not known (the save no longer holds them)"
            continue
        hits = household.get(p.key, []) if p.alive else []
        if len(hits) == 1:
            row.member, row.household, row.entry = hits[0], True, hits[0].entry
            if row.entry is None:
                row.problem = NO_TONE_YET
            continue
        name, head, body, sex = p.key
        found = [k for k, e in enumerate(family.tones.people)
                 if e.slot not in in_house and e.sex == sex and e.head == head and e.body == body
                 and book.full(slot, vf1_text.decode(e.name)) == name]
        people = {family.tones.people[k].person or -1 - k for k in found}
        if not found:
            row.problem = NO_ENTRY
            continue
        if len(people) > 1:
            row.problem = TWO_ENTRIES
            continue
        k = found[0]
        e = family.tones.people[k]
        row.entry = k
        row.member = Member(-1, sex, name, p.years if p.years is not None else -1, head, body, k, e.tone, e.birth)
    return family, tree, out
