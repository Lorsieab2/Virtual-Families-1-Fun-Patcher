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

import dataclasses
import os
import re
import struct
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_long_paths as lp
from vf1_window_text import T, W

# The tones' names: English in the logs (tone_name), and through T the words the Skin Tones window shows (tone_label).
TONE_NAMES = (W("skin_tones.tone.porcelain", "Porcelain"), W("skin_tones.tone.fair", "Fair"),
              W("skin_tones.tone.light_golden", "Light golden"), W("skin_tones.tone.light_olive", "Light olive"),
              W("skin_tones.tone.copper", "Copper"), W("skin_tones.tone.warm_brown", "Warm brown"),
              W("skin_tones.tone.medium_brown", "Medium brown"), W("skin_tones.tone.deep_brown", "Deep brown"),
              W("skin_tones.tone.dark", "Dark"), W("skin_tones.tone.ebony", "Ebony"))
TONE_COLOURS = ("#fbe3d7", "#e1bd9c", "#d4aa7f", "#c19b6b", "#bf7e4e", "#a46d43", "#885834", "#69442a", "#4a2d1c",
                "#2b1b12")
TONE_COUNT = len(TONE_NAMES)
TONE_NONE = 0
TONE_DEFAULT = 15
DEFAULT_NAME = W("skin_tones.default_name", "Default/Base Game")    # the owner, 2026-12-04: "Default/Base Game is my suggestion"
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
RESET_LABEL = W("skin_tones.reset", "Reset to birth tone")
NOT_SET_LABEL = W("skin_tones.not_set", "(not set yet)")
NO_TONE_YET = W("skin_tones.no_tone_yet", "(no tone yet: play this family once)")
_TONE_AT = 34                    # an entry's tone byte


class SkinToneError(Exception):
    """A change that was refused or failed, with a reason a player can read."""


class GameRunning(SkinToneError):
    """The game that uses this save folder is running."""


def sidecar_path(folder: Path, number: int) -> Path:
    """The tones file of save file ``number`` (vf1skin.cpp SidecarPath), where the router says it is
    (vf1_save_layout.place): read and written there."""
    import vf1_save
    import vf1_save_layout as layout
    return layout.place(folder, FOLDER, f"{vf1_save.SAVE_PREFIX}{number}.ldw.dat")


def describes(tones: TonesFile, save: bytes) -> bool:
    return tones.save_size == len(save) and tones.save_hash == fnv1a64(save)


def tone_label(tone: int, tr=T) -> str:
    """The tone as the window's box shows it (tr=T), or in English (tr=E)."""
    if tone == NONE:
        return tr(NOT_SET_LABEL)
    return f"S{tone} {tr(TONE_NAMES[tone - 1])}" if 1 <= tone <= TONE_COUNT else tr(GAME_OWN_LABEL)


def presets(tr=T) -> list[str]:
    """Default/Base Game and the ten tones, as the boxes show them, in scale() order (a tone's place is its value)."""
    return [tr(GAME_OWN_LABEL)] + [tone_label(k, tr) for k in range(1, TONE_COUNT + 1)]


PRESETS = tuple(presets(lambda text: str(text)))   # in English


def choice_value(label: str, birth: int) -> int | None:
    """The tone a box's choice stores, or None for a choice that changes nothing ("(not set yet)"). ``label`` is
    one of the labels tone_label, presets and choices gave the box (they are looked up the same way, so the answer
    is the same in any language)."""
    if label == T(GAME_OWN_LABEL):
        return GAME_OWN
    if label == T(RESET_LABEL):
        return birth if is_tone(birth) else None
    shown = presets()
    if label in shown:
        return shown.index(label)
    return None


def choices(member: "Member") -> list[str]:
    """The box's values for one family member: the presets, and Reset to birth tone when they have one."""
    out = presets()
    if is_tone(member.birth):
        out.append(T(RESET_LABEL))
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
        return ", ".join(text for text, name in (
            (T("skin_tones.mother", "mother {name}", name=(self.mother or "").rstrip(" ")), self.mother),
            (T("skin_tones.father", "father {name}", name=(self.father or "").rstrip(" ")), self.father)) if name)

    @property
    def shown_tone(self) -> str:
        return tone_label(self.tone) if self.editable else T(NO_TONE_YET)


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
        return lp.long_path(path).read_bytes()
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
        return None, b"", None, T("skin_tones.file_damaged", "The skin tones file {file} is damaged, so nothing can "
                                  "be changed. The game sets it aside by itself the next time it loads this family.",
                                  file=own.name)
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
    return None, b"", None, T("skin_tones.no_tones_yet", "This family has no skin tones yet. Play it once with the "
                              "Skin Tones patch on: the game gives everybody a tone then.")


def read_family(folder: Path, slot: int) -> Family:
    """The family in ``slot`` and the tones the game uses for it. Only read."""
    import vf1_names
    import vf1_save
    folder = Path(folder)
    family = Family(folder, slot)
    save_file = folder / f"{vf1_save.SAVE_PREFIX}{slot}.ldw"
    try:
        data = lp.long_path(save_file).read_bytes()
    except FileNotFoundError:
        family.problem = T("skin_tones.no_family", "This slot has no family.")
        return family
    except OSError as exc:
        family.problem = T("skin_tones.not_read", "The save could not be read: {error}", error=exc)
        return family
    try:
        save = vf1_save.parse_save(data)
    except (vf1_save.SaveFormatError, ValueError, struct.error):
        family.problem = T("skin_tones.not_a_save", "{file} is not a Virtual Families save the game can load.",
                           file=save_file.name)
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
    first: bool = False              # a first tone, given to someone the file kept none for ("(none)" before)


@dataclass
class ToneResult:
    folder: Path
    slot: int
    path: Path
    backup: object                                       # vf1_save_backup.BackupResult
    changes: list[Change] = field(default_factory=list)
    notes: list[Path] = field(default_factory=list)      # the Family History files that noted the changes


def _is_tone_choice(tone) -> bool:
    return not isinstance(tone, bool) and isinstance(tone, int) and (1 <= tone <= TONE_COUNT or tone == GAME_OWN)


def pack_person(p: Person) -> bytes:
    """One 64-byte entry of the file, as vf1skin.cpp's Entry lays it out (the inverse of ``read``'s entry)."""
    gens = [g for g, _q in p.places] + [0] * (2 - len(p.places))
    spots = [q for _g, q in p.places] + [0] * (2 - len(p.places))
    return (struct.pack("<ii", p.slot, p.sex) + bytes(p.name[:25]).ljust(26, b"\0") + bytes((p.tone, p.birth))
            + struct.pack("<iiiiiiI", p.head, p.body, gens[0], gens[1], spots[0], spots[1], p.person))


def edited(data: bytes, family: Family, wanted: dict[int, int],
           entries: dict[int, tuple["Member", int]] | None = None,
           created: list[tuple[Person, "Member", int]] | None = None) -> tuple[bytes, list[Change]]:
    """The file's bytes with each wanted tone (villager slot -> stored tone) set on every entry of that person: only
    those tone bytes and the checksum change. ``entries`` (entry index -> (the person, stored tone)) sets people who
    are not in the house (the dead and gone the file keeps, slot -1) the same way: By generation. ``created`` ((the
    new entry, the person, stored tone)) adds an entry for someone the file keeps no tone for yet (tree_tones made it
    the way the DLL finds people); refused when the file has meanwhile got one for them, or is full."""
    tones = read(data)
    if tones is None:
        raise SkinToneError("The skin tones file is damaged, so nothing can be changed.")
    people = list(tones.people)
    changes: list[Change] = []
    added: list[Person] = []
    number = max([p.person for p in people] + [0])
    for new_person, member, tone in created or []:
        if not _is_tone_choice(tone):
            raise SkinToneError(f"{tone} is not a skin tone.")
        if _already_kept(people, new_person):
            raise SkinToneError(f"{member.name} has been given a skin tone since the window was opened, so nothing "
                                "was changed. Open the Skin Tones window again.")
        if len(people) >= MAX_ENTRIES:
            raise SkinToneError(f"The skin tones file is full ({MAX_ENTRIES} people), so nothing was changed.")
        number += 1
        made = dataclasses.replace(new_person, tone=tone, birth=tone, person=number)
        people.append(made)
        added.append(made)
        member.entry = len(people) - 1
        member.tone = member.birth = tone
        changes.append(Change(member, NONE, tone, first=True))
    out = bytearray(data[:-8] + b"".join(pack_person(p) for p in added) + bytes(8))
    struct.pack_into("<I", out, 20, len(out))
    struct.pack_into("<I", out, 48, len(people))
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
        if not _is_tone_choice(new):
            raise SkinToneError(f"{new} is not a skin tone.")
        old = out[HEADER + member.entry * ENTRY + _TONE_AT]
        if new == old:
            continue
        person = people[member.entry].person
        for k, e in enumerate(people):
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
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    except BaseException:
        try:
            lp.long_path(temporary).unlink()
        except OSError:
            pass
        raise
    if lp.long_path(path).read_bytes() != data:
        raise SkinToneError(f"{path.name} did not read back as written.")
    import vf1_save_layout as layout
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf1_save_layout)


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
            f"  Old {LOG_WORD}: {'(none)' if change.first else tone_name(change.old)}\r\n"
            f"  New {LOG_WORD}: {tone_name(change.new)}\r\n"
            f"  How: {how}\r\n"
            f"  Generation: {generations}\r\n\r\n")


def log_changes(folder: Path, slot: int, changes: list[Change], generations: int, when: datetime,
                how: str = "Skin Tones window") -> Path | None:
    """One "Appearance changed" record per change, added to the slot's newest Family History file and numbered after
    every earlier one in all of its files, if the log exists; returns the file written. Old files are never
    rewritten, and no log is ever started; a log with a link on its way gets none (vf1_family_history.appendable)."""
    import vf1_family_history as family_history
    import vf1_text
    files = family_history.appendable(folder, slot)
    if not files or not changes:
        return None
    number = 1
    for path in files:
        text = vf1_text.decode_lines(lp.long_path(path).read_bytes())
        number = max([number] + [int(n) + 1 for n in _CHANGED.findall(text)])
    newest = files[-1]
    data = lp.long_path(newest).read_bytes()
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    text = "".join(history_record(c, generations, when, number + k, how) for k, c in enumerate(changes))
    with open(lp.long_path(newest), "ab") as out:
        out.write(prefix + text.encode("utf-8"))
    return newest


def set_tones(folder: Path, slot: int, wanted: dict[int, int], processes=None,
              now: datetime | None = None, entries: dict[int, tuple[Member, int]] | None = None,
              how: str = "Skin Tones window", created: list[tuple[Person, Member, int]] | None = None) -> ToneResult:
    """Set the tones ``wanted`` (villager slot -> stored tone: 1..10, 15 Default/Base Game) for the family in ``slot``,
    and ``entries`` (entry index -> (the person, stored tone): the dead and gone the file keeps, By generation), and
    add ``created`` ((TreeTone.new, the person, stored tone): By generation's people the file keeps no tone for yet).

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
    new_bytes, changes = edited(family.data, family, wanted, entries, created)
    if not changes:
        raise SkinToneError("Nothing to change: every family member already has the tone chosen.")
    expected = read(new_bytes)
    link = lp.link_in_the_way(folder, [family.path])
    if link is not None:
        raise SkinToneError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=save_backup.BEFORE_SKIN_TONES)
    except save_backup.BackupError as exc:
        raise SkinToneError(f"The backup before changing the skin tones failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    path, original = family.path, family.data
    try:
        changed_meanwhile = lp.long_path(path).read_bytes() != original
    except OSError as exc:
        raise SkinToneError(f"{path.name} could not be read again, so nothing was changed ({exc}).") from exc
    if changed_meanwhile:
        # Someone else changed it during the backup: leave their file as it is (never put ours back over it).
        raise SkinToneError(f"{path.name} changed while the skin tones were being set, so nothing was changed. "
                            f"A backup is in {backup.backup_folder}.")
    try:
        _write_atomically(path, new_bytes)
        if read(lp.long_path(path).read_bytes()) != expected:
            raise SkinToneError(f"{path.name} does not hold the new skin tones.")
    except (OSError, SkinToneError) as exc:
        problem = None
        try:
            if lp.long_path(path).read_bytes() != original:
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
# keeps for them, or the entry the DLL would find them by when it keeps none (the VF chat for the owner, 2026-12-08:
# a whole generation means everyone in it, as last names do).
# ---------------------------------------------------------------------------------------------------------------------

# Why a row of By generation cannot be set (only shown: a row's problem is T(one of these)).
NOT_IN_TREE = W("skin_tones.not_in_tree", "they are not in the save's Family Tree (only the patcher's own records "
                "remember them), so the game would never look up a tone for them")
TWO_ENTRIES = W("skin_tones.two_entries", "two people in the skin tones file match their Family Tree place, so they "
                "cannot be told apart")
SAME_LOOKS = W("skin_tones.same_looks", "someone else in the family tree has the same name, sex and looks, so the game "
               "could not tell them apart")
LOOKS_UNKNOWN = W("skin_tones.looks_unknown", "their looks are not known (the save no longer holds them)")
TOO_MANY_PLACES = W("skin_tones.too_many_places", "they hold more than two Family Tree places, more than the skin "
                    "tones file can keep for one person")
NO_STORED_NAME = W("skin_tones.no_stored_name", "their name is not kept in the save, so the game could not find a "
                   "tone for them")


@dataclass(frozen=True)
class TreePlace:
    """One Family Tree entry of the save, as the DLL reads it (vf1skin.cpp Record(gen), Peep(rec, place))."""
    gen: int                 # 1-based
    place: int               # 0 parent 1, 1 parent 2, 2..7 the children
    name: bytes              # the stored name (up to its NUL)
    gender: int
    head: int
    body: int
    slot: int                # the villager slot it names (-1: none)


def tree_places(save) -> list[TreePlace]:
    """Every valid Family Tree entry of the save (a vf1_save.VF1Save), generation 1 first (TreePass's order): the
    leading used records, parent 1, parent 2, then the children the record counts (at most six)."""
    import vf1_save
    out = []
    tree = vf1_save.GS_FAMILY_TREE - vf1_save.GS_BASE
    for r in range(len(save.family_records)):
        rec = tree + r * vf1_save.FAMILY_RECORD
        count = max(0, min(struct.unpack_from("<i", save.payload, rec + 0x1B4)[0], vf1_save.TREE_CHILDREN))
        offsets = [rec + 0x04, rec + 0xDC] + [rec + 0x1B8 + k * vf1_save.PEEP_RECORD for k in range(count)]
        for place, p in enumerate(offsets):
            if not save.payload[p + 0x1A]:                    # SKIN_PEEP_VALID
                continue
            gender, head, body, slot = struct.unpack_from("<iiii", save.payload, p + 0x1C)
            raw = save.payload[p:p + 25]
            end = raw.find(b"\0")
            out.append(TreePlace(r + 1, place, bytes(raw if end < 0 else raw[:end]), gender, head, body, slot))
    return out


def _is_villager(e: Person, gender: int, stored: bytes) -> bool:
    """vf1skin.cpp IsVillager / IsPeep: the sex and the stored name (NameEquals, up to the NUL)."""
    return e.sex == gender and e.name == stored[:25]


def _has_place(e: Person, gen: int, place: int) -> bool:
    return (gen, place) in e.places


def slot_entry(people, slot: int, gender: int, stored: bytes) -> int | None:
    """vf1skin.cpp SlotPerson: the entry of the person in villager slot ``slot`` (the first with that slot, sex and
    stored name), or None (the game would give them a random tone when it loads)."""
    return next((k for k, e in enumerate(people) if e.slot == slot and _is_villager(e, gender, stored)), None)


def tree_entry(people, at: TreePlace, household: dict[int, tuple[int, bytes]]) -> int | None:
    """vf1skin.cpp TreePerson: the entry the DLL draws a Family Tree place with: the person in the house it names
    (``household``: villager slot -> (sex, stored name) of who lives there now), else the entry that has this place,
    else the same person one generation over (Next Generation's heir). None: nobody is held for it."""
    if at.slot in household:
        gender, stored = household[at.slot]
        k = slot_entry(people, at.slot, gender, stored)
        if k is not None and _is_villager(people[k], at.gender, at.name):
            return k
    for k, e in enumerate(people):
        if _has_place(e, at.gen, at.place) and _is_villager(e, at.gender, at.name):
            return k
    for k, e in enumerate(people):
        if not _is_villager(e, at.gender, at.name) or e.head != at.head or e.body != at.body:
            continue
        for g, p in e.places:
            if g in (at.gen + 1, at.gen - 1) and (p < 2) != (at.place < 2):
                return k
    return None


def new_slot_entry(slot: int, gender: int, stored: bytes, head: int, body: int) -> Person:
    """The entry for someone living in villager slot ``slot`` whom the file keeps no tone for: what Bind writes (slot,
    sex, stored name, head, body); the DLL's SlotPerson finds it by slot, sex and stored name, and its TreePass adds
    their Family Tree places. Tone, birth tone and person number are given when it is added (edited)."""
    return Person(slot, gender, bytes(stored[:25]), NONE, NONE, head, body, (), 0)


def new_tree_entry(places: list[TreePlace]) -> Person:
    """The entry for someone not in the house whom the file keeps no tone for: what TreePass writes for a Family Tree
    entry nobody holds (slot -1, the sex, stored name, head and body of the entry, and its places, at most two); the
    DLL's TreePerson finds it by place, sex and stored name. Tone, birth tone and person number come later."""
    first = places[0]
    return Person(-1, first.gender, bytes(first.name[:25]), NONE, NONE, first.head, first.body,
                  tuple((at.gen, at.place) for at in places), 0)


def _already_kept(people, new: Person) -> bool:
    """Whether the DLL would now find someone for the person ``new`` was made for (edited's re-check)."""
    if new.slot >= 0:
        return slot_entry(people, new.slot, new.sex, new.name) is not None
    return any(_has_place(e, g, p) and _is_villager(e, new.sex, new.name) for g, p in new.places for e in people)


@dataclass
class TreeTone:
    """One person of the family tree as By generation shows them."""
    person: object                      # vf1_tree_last_names.TreePerson
    member: Member | None               # the household member (a villager slot), or one made for a file entry
    entry: int | None                   # the file entry the tone is set on (copies share its person number)
    household: bool = False
    problem: str | None = None          # why the tone cannot be changed (shown on the grayed-out row)
    new: Person | None = None           # no entry yet: the one Apply adds (tone, birth and person filled in then)

    @property
    def tone(self) -> int:
        return self.member.tone if self.member is not None else NONE

    @property
    def creatable(self) -> bool:
        return self.entry is None and self.new is not None and self.problem is None


def inherited_tone(father: int, mother: int) -> int | None:
    """The tone By generation's autofill gives a child born to parents of these tones (0, or any non-tone: not known):
    the head rule of ``inherit`` (vf1skin.cpp Inherit) at its middle: the average of the parents' places on the scale,
    or the one known parent's; the game's own +-1 and 5 in 100 random rolls are not made. None when neither parent's
    tone is known (the game would draw any of the eleven)."""
    f, m = rank(father), rank(mother)
    if f == 0 and m == 0:
        return None
    return inherit(father, mother, 99, 1, 0)


def _at_home(row: TreeTone, m: Member, living: dict[int, tuple[int, bytes]]) -> None:
    """``row`` is household member ``m``: their entry, or the one the DLL's SlotPerson would find (``new``)."""
    row.member, row.household, row.entry = m, True, m.entry
    if m.entry is None:
        stored = living[m.slot][1]
        if not stored:
            row.problem = T(NO_STORED_NAME)
        else:
            row.new = new_slot_entry(m.slot, m.gender, stored, m.head, m.body)


def tree_tones(folder: Path, slot: int, family: Family | None = None) -> tuple[Family, object, list[TreeTone]]:
    """(the household's tones, the family tree, a TreeTone for everyone the tree knows, oldest generation first).

    Each person is found exactly as the Skin Tones DLL finds them: someone living at home by their villager slot, sex
    and stored name (SlotPerson); anyone else by their Family Tree places in the save (TreePerson: the entry with that
    place, sex and stored name, or the heir's entry one generation over). Someone the file keeps no tone for gets the
    entry the DLL would find (``new``): a living person's slot, sex, stored name, head and body; anyone else slot -1 with
    the sex, stored name, head and body of their Family Tree places and those places. Anyone who cannot be matched
    safely gets the reason instead. Only read."""
    import vf1_names
    import vf1_save
    import vf1_text
    import vf1_tree_last_names as tree_names
    folder = Path(folder)
    family = family if family is not None else read_family(folder, slot)
    tree = tree_names.load(folder, slot)
    book = vf1_names.Book(folder)
    out: list[TreeTone] = []
    save = None
    if family.problem is None and family.tones is not None:
        save = vf1_save.parse_save(lp.long_path(folder / f"{vf1_save.SAVE_PREFIX}{slot}.ldw").read_bytes())
    people = family.tones.people if family.tones is not None else []
    household: dict[tuple, list[Member]] = {}
    living: dict[int, tuple[int, bytes]] = {}
    for m in family.members:
        household.setdefault((m.name, m.head, m.body, m.gender), []).append(m)
        if save is not None:
            living[m.slot] = (m.gender, _stored_name(save.villagers[m.slot]))
    places: dict[tuple, list[TreePlace]] = {}
    if save is not None:
        for at in tree_places(save):
            key = (book.full(slot, vf1_text.decode(at.name)), at.head, at.body, at.gender)
            places.setdefault(key, []).append(at)
    keys = [p.key for p in tree.people if p.key is not None]
    by_slot = {m.slot: m for m in family.members}
    for p in tree.people:
        row = TreeTone(p, None, None)
        out.append(row)
        if family.problem is not None or family.tones is None:
            row.problem = family.problem or T(NO_TONE_YET)
            continue
        if p.key is None:
            row.problem = T(LOOKS_UNKNOWN)
            continue
        hits = household.get(p.key, []) if p.alive else []
        if len(hits) == 1:
            _at_home(row, hits[0], living)
            continue
        if keys.count(p.key) > 1:
            row.problem = T(SAME_LOOKS)
            continue
        name, head, body, sex = p.key
        mine = places.get(p.key, [])
        if not mine:
            row.problem = T(NOT_IN_TREE)
            continue
        # A place naming a villager slot whose person has this sex and stored name: the DLL finds them there (TreePerson's
        # first step), even when their looks have changed since the tree noted them.
        owners = {at.slot for at in mine if living.get(at.slot) == (at.gender, at.name)}
        if len(owners) > 1:
            row.problem = T(TWO_ENTRIES)
            continue
        if owners:
            _at_home(row, by_slot[owners.pop()], living)
            continue
        found = [k for k in (tree_entry(people, at, living) for at in mine) if k is not None]
        if len({people[k].person or -1 - k for k in found}) > 1:
            row.problem = T(TWO_ENTRIES)
            continue
        years = p.years if p.years is not None else -1
        if found:
            k = found[0]
            e = people[k]
            row.entry = k
            row.member = Member(-1, sex, name, years, head, body, k, e.tone, e.birth)
            continue
        if len(mine) > 2:
            row.problem = T(TOO_MANY_PLACES)
            continue
        if not mine[0].name:
            row.problem = T(NO_STORED_NAME)
            continue
        row.member = Member(-1, sex, name, years, head, body, None)
        row.new = new_tree_entry(mine)
    return family, tree, out
