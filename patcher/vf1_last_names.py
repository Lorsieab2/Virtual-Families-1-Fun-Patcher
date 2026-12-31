"""Family Members Have Last Names (the LastNames setting, vf1last.dll): the rules, the save's Last Names file, and the
Last Names window's renames.

The Virtual Villagers Fun Patcher's "Villagers Have Last Names" (its src/vv_last_names.py and
native/vvfp_last_names), ported to Virtual Families 1 (docs/LAST_NAMES.md). The owner's rules (2026-11-28):

* The family name is the last name of everyone born into the family: a baby takes a parent's last name by the
  family's rule, "From the father" (the default), "From the mother", "50:50" or "Random from ever-used names". A
  person's own rule (the same four, or "Random from the list") is the rule for their children and always wins over the
  family's: one parent's own rule; both parents' when they agree; a fair coin for each child when they disagree. The
  father's and the mother's rules never fall back to the other parent: a named parent who is known but has no last
  name gives none; a father the game does not know leaves the mother's (the Virtual Families 2 patcher's rule). 50:50
  gives the other parent's when the one the coin picked has none.
* The founder of a family (a new family, a family after Evict Family, Adopt New Person) gets the family's name, the
  name typed for the family (Virtual Families 2 has no family name and gives its founder one from the list).
* An adopted child (The Little Visitor, Adopt Outside Child; the owner, 2026-12-03) takes the family's last name
  (``adopted_last_name``): the one a baby of the current generation's couple would take by the same rules, or, when
  that gives none (no couple yet, or the parent the rule names has none), the family's name.
* A married-in spouse arrives with a last name drawn at random from the list: the owner's list and the Virtual Villagers games' own last names (POOL), every
  name that fits equally likely among those nobody at home carries and that are not the family's name (the Virtual
  Villagers patcher's arrivals: "one no living villager has"); any that fits once every one is taken.
* A name with more than one word is kept as it is (the player typed a last name), and so is a short form.
* The last name is added only when the whole name fits: 18 bytes as stored (what the game keeps of a name typed in
  its boxes; the stock Details screen copies its box back into the name when it closes), or, with Render
  Unicode with In-Game Fonts or Use Unicode Font on, the one name limit (vf1_text.NAME_BOX_BYTES); the save then keeps
  the short form and the Names file the whole name (vf1_names).

The Last Names file (one per save slot; patcher/vf1_copy_slot carries it with the slot):

    <save folder>\\Virtual Families 1 Patcher Data\\Last Names\\Virtual Families<N>.ldw.dat

UTF-8 text, one record per line, tab-separated, the Virtual Families 2 patcher's records: the header
``VF1 LAST NAMES v1``; ``rule<TAB><rule>`` (the family's: father, mother, random, village);
``person<TAB><whole name><TAB><head><TAB><body><TAB><M|F><TAB><rule>`` (a person's
own rule: father, mother, random, list, village), keyed by the person's identity, never by a save slot; and
``used<TAB><last name>``, every last name the family has ever used (only ever added to: vf1last.dll adds the ones it
gives). A line this reader does not know is kept as it is. A new family in the slot (the DLL: the Family Tree is
empty when its founder is adopted) moves the earlier family's file aside to ``Virtual Families<N>.ldw.earlier-<k>.dat``.
When that move fails (the file held open, access denied), the new family starts a fresh file instead,
``Virtual Families<N>.ldw.new-family.dat`` in the older layout's Last Names folder (the owner, 2026-12-17, "Start a
fresh file"): it is the family's file while it is there (``record_path``), and the earlier family's file is never read
or written for the new family.

Each use of the Last Names window that changes something adds one record to the slot's Family History log, when it has
one (vf1_history_notes): "Last names given" (who got which name, and any rule changed with it) or "Last name rules
changed" (history_record_lines). Repair Saves & Logs' retroactive last names are listed in its own "Repaired" record.
"""
from __future__ import annotations

import os
import random
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import vf1_long_paths as lp
import vf1_save_layout as layout
import vf1_text
from vf1_window_text import T, W

FOLDER = "Last Names"
HEADER = "VF1 LAST NAMES v1"
NEW_FAMILY = ".new-family.dat"              # vf1last.dll's fresh file for a new family (record_path)
ROOM = 18                                   # stored bytes the game keeps of a name typed in its boxes (GetText
                                            # (.., 0x13); the stock Details screen copies its box back on closing)

# The owner's list (2026-11-28), "Calpurnica" and "Campagnia" as typed, then the Virtual Villagers games' own last
# names (the same 50 in all five games' executables).
OWNER_NAMES = (
    "Humphrey", "Bayes", "Boole", "Cyphera", "Concat", "Dennis", "Linker", "Quanta", "Rossum", "Richards", "Ritchie",
    "Stroustrup", "Gosling", "Tukey", "Messina", "Lombardi", "Roma", "Albis", "Calpurnica", "Caesar", "Cornelius",
    "Verona", "Firenze", "Milano", "Torino", "Genovia", "Bergamo", "Campagnia", "Pelagia", "Tidewell", "Delmar",
    "Archer", "Auris", "Beck", "Fischer", "Marin", "Pinehurst", "Darkmoor", "Raymor", "Sterling", "Montague",
    "Beaumont", "Cavendish", "Whitmor", "Torres", "Bello", "Dubois", "Diallo", "Amari", "Halabi", "Tresoro", "Wilde",
    "Walker", "Abdul", "Thatcher", "Everett", "Hunter", "Harding", "Altomare", "Chang", "Amabile", "Zappone",
    "Valentia", "Vallero", "Vaccari", "Ali", "Kamau", "Amaya", "Maina", "Valiant", "Kaze", "Ianni", "Isbell", "Irvine",
    "Faron", "Fairchild", "Quinn", "Watchford", "Wegnar", "Wimberley", "Garfinkle", "Garlitz", "Golding", "Gaul",
    "Sarkisian", "Swarovski", "Sitara", "Izar", "Lyons", "Sussex", "Smith", "Argent", "Fendley", "Watters", "Isaac",
    "Augustine", "Qin", "Wan", "Long", "Hoshino", "Williams",
)
VV_NAMES = (
    "Akikai", "Alosaka", "Awanata", "Bahati", "Bandele", "Chinaka", "Chuchip", "Guedado", "Halima", "Helaku", "Jafari",
    "Jumapili", "Kaikala", "Kawanga", "Kalama", "Kenobi", "Kantigi", "Kekipi", "Kereteki", "Kimomi", "Kotori",
    "Mahuru", "Makawee", "Mashudu", "Matareka", "Murago", "Okelani", "Pamuya", "Pauwau", "Peponi", "Powaka", "Runako",
    "Sakura", "Salongo", "Shartati", "Shukura", "Sirikit", "Siutiti", "Tamikai", "Tangaroa", "Taranga", "Tasunke",
    "Tawonga", "Temitope", "Tokidoki", "Uzumati", "Wakanda", "Wambui", "Wanjiko", "Wikimak",
)
POOL = tuple(dict.fromkeys(OWNER_NAMES + VV_NAMES))

def pool() -> tuple[str, ...]:
    """POOL and the player's own last names (Custom Stuff), as vf1last.dll draws from them."""
    import vf1_custom_stuff
    own = vf1_custom_stuff.last_names()
    return tuple(dict.fromkeys(POOL + own)) if own else POOL


# The rules' words, as the Last Names window lists them (T) and the Family History log writes them (as they are: the
# logs stay in English).
FAMILY_RULES = {
    "father": W("last_names.rule.father", "From the father"),
    "mother": W("last_names.rule.mother", "From the mother"),
    "random": W("last_names.rule.random", "50:50"),
    "village": W("last_names.rule.village", "Random from ever-used names"),
}
OWN_RULES = {
    "": W("last_names.rule.family", "Use the family's rule"),
    "father": W("last_names.rule.father", "From the father"),
    "mother": W("last_names.rule.mother", "From the mother"),
    "random": W("last_names.rule.random", "50:50"),
    "list": W("last_names.rule.list", "Random from the list"),
    "village": W("last_names.rule.village", "Random from ever-used names"),
}
DEFAULT_RULE = "father"
_SEX_LETTER = {0: "M", 1: "F"}
NUMERAL = re.compile(r"^[IVXLCDM]+$")


# ---------------------------------------------------------------------------------------------- the name rule
def words(name: str) -> list[str]:
    return [w for w in name.split(" ") if w]


# In a list of known last names: the words after it are one first name ("Mary Ann"), not a first and a last name (the
# Last Names window's tick, as the Virtual Villagers patcher's; the record's "whole" lines).
WHOLE = "\0whole\t"


def base_of(name: str) -> str:
    """The name's words without a numeral after them."""
    w = words(name)
    while len(w) > 1 and NUMERAL.match(w[-1]):
        w.pop()
    return " ".join(w)


def one_first_name(name: str, known=()) -> bool:
    """Whether the player said this name's words are one first name (``known`` holds WHOLE + its words)."""
    return WHOLE + base_of(name) in known


def has_last_name(name: str, known=()) -> bool:
    """A name with more than one word (the player typed a last name), or a short form whose whole name is not known:
    it is kept as it is. A name the player said is one first name (``known``) has none."""
    return (len(words(name)) > 1 and not one_first_name(name, known)) or name.endswith(vf1_text.NAME_MARK)


def last_of(name: str, known=()) -> str:
    """The last name a whole name carries ("" for none): after the first word, the longest run of words up to the end
    (a trailing Roman numeral passed over) that is a known last name (``known`` and POOL), else the last word. The same
    rule as vf1last.dll's LastOf."""
    w = words(name)
    while len(w) > 1 and NUMERAL.match(w[-1]):
        w.pop()
    if len(w) < 2 or WHOLE + " ".join(w) in known:
        return ""
    names = set(known) | set(pool())
    for k in range(1, len(w) - 1):
        if " ".join(w[k:]) in names:
            return " ".join(w[k:])
    return w[-1]


def first_of(name: str, known=()) -> str:
    """The name without its last name (any numeral after it is dropped too)."""
    last = last_of(name, known)
    if not last:
        return " ".join(words(name))
    w = words(name)
    while len(w) > 1 and NUMERAL.match(w[-1]):
        w.pop()
    return " ".join(w[:len(w) - len(last.split(" "))])


def with_last(name: str, last: str, known=()) -> str:
    """``name`` with its last name replaced by ``last`` ("" removes it); a trailing numeral is kept after it."""
    w = words(name)
    suffix = []
    while len(w) > 1 and NUMERAL.match(w[-1]):
        suffix.insert(0, w.pop())
    first = first_of(" ".join(w), known)
    return " ".join(part for part in (first, last.strip(), " ".join(suffix)) if part)


def fits(name: str, long_names: bool) -> bool:
    """Whether a whole name fits: ROOM (18) bytes as stored, or the one name limit with long names."""
    return len(vf1_text.encode(name)) <= (vf1_text.NAME_BOX_BYTES if long_names else ROOM)


def appended(name: str, last: str, long_names: bool) -> str | None:
    """``name`` + " " + ``last`` when it fits, else None (the name is kept). A stored name can end in a space (live
    v1.13: "Brunolo "): it is trimmed first, so the new name never holds two spaces ("Brunolo Milano")."""
    last = last.strip(" ")
    if not last:
        return None
    whole = f"{name.rstrip(' ')} {last}"
    return whole if fits(whole, long_names) else None


def decide(father_rule: str | None, mother_rule: str | None, family_rule: str | None, coin=None) -> str:
    """The rule a birth uses: one parent's own rule; both parents' when they are the same; when they disagree, the
    father's or the mother's by a fair coin for this child (``coin()`` True: the father's); the family's only when
    neither parent has one (DEFAULT_RULE when the family has none)."""
    if father_rule and mother_rule:
        if father_rule == mother_rule:
            return father_rule
        return father_rule if (coin or (lambda: random.random() < 0.5))() else mother_rule
    return father_rule or mother_rule or family_rule or DEFAULT_RULE


def child_last_name(rule: str, father: str | None, mother: str | None, family: str, *, known=(), coin=None,
                    draw=None, used=()) -> str:
    """The last name a child is given by ``rule`` (the rule ``decide`` chose). ``father`` and ``mother`` are the
    parents' whole names, None when that parent is not known. ``family`` is the family's name. ``draw(names)`` picks
    one of a list (every one as likely); ``used`` are the family's ever-used last names. ``family`` is not used by
    the rules any more (kept so callers need not change)."""
    return child_last(rule, last_of(father, known) if father is not None else None,
                      last_of(mother, known) if mother is not None else None, coin=coin, draw=draw, used=used)


def child_last(rule: str, father_last: str | None, mother_last: str | None, *, coin=None, draw=None, used=()) -> str:
    """``child_last_name`` from the parents' last names themselves ("" a parent with none, None a parent who is not
    known): Random last names and the window's autofill give a child the last name of their parents' NEW names."""
    pick = draw or (lambda names: random.choice(names) if names else "")
    flip = coin or (lambda: random.random() < 0.5)
    father, mother = father_last, mother_last
    fl, ml = father_last or "", mother_last or ""
    if rule == "father":
        return fl if father is not None else ml          # a father the game does not know: the mother's
    if rule == "mother":
        return ml if mother is not None else fl
    if rule == "random":
        first, second = ((father, fl), (mother, ml)) if flip() else ((mother, ml), (father, fl))
        if first[1]:
            return first[1]
        return second[1]
    if rule == "list":
        return pick(list(pool()))
    if rule == "village":
        names = list(dict.fromkeys(n for n in used if n))
        return pick(names) if names else pick(list(pool()))
    return ""


def adopted_last_name(rule: str, father: str | None, mother: str | None, family: str, **kw) -> str:
    """The last name an adopted child takes (the owner, 2026-12-03): the family's last name. ``father`` and
    ``mother`` are the current generation's couple (the parents of the current record; None when not there), ``rule``
    the rule ``decide`` chose for their children. A child of theirs would take ``child_last_name``; when that is none
    (no couple yet, or the parent the rule names has no last name), the family's name, the name typed for the family
    (whole, whatever its words), which its founder carries."""
    last = child_last_name(rule, father, mother, family, **kw) if (father is not None or mother is not None) else ""
    return last or family.strip()


def adopted_last(rule: str, father_last: str | None, mother_last: str | None, family: str, *, coin=None, draw=None,
                 used=()) -> str:
    """``adopted_last_name`` from the couple's last names themselves (as ``child_last``)."""
    last = child_last(rule, father_last, mother_last, coin=coin, draw=draw, used=used) \
        if (father_last is not None or mother_last is not None) else ""
    return last or family.strip()


# ---------------------------------------------------------------------------------------------- the file
@dataclass
class Record:
    rule: str | None = None                                   # the family's rule; None: none recorded (father)
    own: dict[tuple, str] = field(default_factory=dict)       # (whole name, head, body, sex 0/1) -> own rule
    used: list[str] = field(default_factory=list)             # every last name ever used, in file order
    other: list[str] = field(default_factory=list)            # lines this reader does not know, kept as they are
    clashed: set = field(default_factory=set)                 # keys whose lines disagreed (no own rule; not written)
    whole: set[str] = field(default_factory=set)              # names whose words are one first name ("Mary Ann")
    given: set[tuple] = field(default_factory=set)            # people whose last name the player gave: never "wrong"

    def known_names(self, family: str = "") -> list[str]:
        """What last_of reads a name by: the used last names, the family's own name, and WHOLE + each one first name."""
        return list(self.used) + ([family] if family else []) + [WHOLE + n for n in sorted(self.whole)]

    @property
    def family_rule(self) -> str:
        return self.rule or DEFAULT_RULE

    def own_rule(self, key: tuple) -> str | None:
        """The own rule of the person (whole name, head, body, sex), as vf1last.dll's OwnRule finds it: their exact
        look's line; else, as their looks change and they stay the same person (outfits change the body, hairstyles
        the head, and the Family Tree keeps an older look), their lines with their name and sex: the rule they all give,
        else the one their lines with the same head give, else the one those with the same body give. None for none."""
        if key in self.clashed:
            return None
        if key in self.own:
            return self.own[key] or None
        name, head, body, sex = key
        mine = [(k, r) for k, r in self.own.items() if r and k[0] == name and k[3] == sex]
        mine += [(k, None) for k in self.clashed if k[0] == name and k[3] == sex]    # a clash is a disagreement
        for pick in (lambda k: True, lambda k: k[1] == head, lambda k: k[2] == body):
            rules = {r for k, r in mine if pick(k)}
            if len(rules) == 1 and None not in rules:
                return rules.pop()                          # these lines all agree
        return None

    def given_of(self, keys) -> set[tuple]:
        """Those of ``keys`` whose last name the player gave (given_who)."""
        return set(given_who(self.given, keys).values())

    def drop_own(self, key: tuple) -> None:
        """No own rule for the person any more: every line own_rule could find them by (their name and sex) goes."""
        for k in [k for k in self.own if k[0] == key[0] and k[3] == key[3]]:
            del self.own[k]
        self.clashed = {k for k in self.clashed if not (k[0] == key[0] and k[3] == key[3])}


def given_who(given, keys) -> dict[tuple, tuple]:
    """Whose each "given" line is among ``keys`` (whole name, head, body, sex): the person of its exact look; else, as
    own_rule finds a person whose looks changed (the game's own outfits tell nobody), a line nobody's look matches is
    that of the only one with its name and sex, or the only one of them with its head, or its body. A line that could be
    more than one person's is left out."""
    keys = set(keys)
    out = {line: line for line in given if line in keys}
    for line in sorted(set(given) - keys):
        same = [k for k in keys - set(out.values()) if k[0] == line[0] and k[3] == line[3]]
        for some in (same, [k for k in same if k[1] == line[1]], [k for k in same if k[2] == line[2]]):
            if len(some) == 1:
                out[line] = some[0]
                break
    return out


def carry_given(given, renamed: dict[tuple, str], everyone) -> set[tuple]:
    """The "given" lines after ``renamed`` (key -> new whole name): each follows its person, with the look they have now
    when it was kept with an older one. ``everyone()``: the keys of everyone the family tree knows, as they are named
    before the renames; asked for only when a line's look is not a renamed person's."""
    older = any(line not in renamed and any(k[0] == line[0] and k[3] == line[3] for k in renamed) for line in given)
    who = given_who(given, everyone()) if older else {}
    out = set()
    for line in given:
        key = who.get(line, line)
        out.add((renamed[key], *key[1:]) if key in renamed else line)
    return out


def fresh_base(folder: Path, slot: int) -> Path:
    """The Last Names file whose fresh files and ".earlier-<k>.dat" names vf1last.dll gives, whatever the router says of
    the file itself (vf1_save_layout.aside_place): the short place once the save folder uses it, else the older
    layout's."""
    return layout.aside_place(folder, layout.older_place("", FOLDER, f"Virtual Families{slot}.ldw.dat"))


def record_path(folder: Path, slot: int) -> Path:
    """The slot's Last Names file, where the router says it is (vf1_save_layout.place): read and written there. While
    the new family's fresh file is there (vf1last.dll could not set the earlier family's file aside), that one: beside
    fresh_base whatever the router says, as the DLL keeps it."""
    fresh = family_fresh(fresh_base(folder, slot))
    if fresh is not None:
        return fresh
    return layout.place(folder, FOLDER, f"Virtual Families{slot}.ldw.dat")


FRESH_MOST = 64                             # vf1last.cpp FreshMost
# vf1last.dll's note beside itself: the fresh file each family uses, one path a line (vf1last.cpp Mark), so a fresh
# file it could not make still keeps the earlier family's file unread. The patcher reads it in the folders of the
# patched copies it knows (remember_dll_folders: the patcher window gives them).
NOTE = "vf1last.new-family.txt"
_dll_folders: list[Path] = []
# The note's paths are in Windows' ANSI code page (CP_ACP), as vf1last.dll builds every path (native/common/
# long_path.h), not the game's name text (Codex on #331, "Decode note paths using the Windows ANSI code page").
NOTE_CODEC = "mbcs"


class NoteUnreadable(OSError):
    """The note beside vf1last.dll is there but cannot be read now (another program holds it): a tool that would
    change or keep it stops, as it does when the note cannot be written (Codex on #331, "Fail the restore when an
    existing note cannot be read"), with words a player can read."""


def _read_note(note: Path) -> bytes | None:
    """The note's bytes; None when it is not there (the DLL reads no note as an empty one); NoteUnreadable when it is
    there but cannot be read."""
    try:
        return lp.long_path(note).read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as exc:
        raise NoteUnreadable(T("last_names.note_unreadable", "The note of new families' files beside vf1last.dll "
                               "({path}) cannot be read right now ({error}). Close any program that has it open and "
                               "try again.", path=lp.shown_path(note), error=exc.strerror or exc)) from exc


def _note_decode(raw: bytes) -> str:
    """A line (or the whole) of the note as the DLL wrote it: a byte the code page lacks reads as U+FFFD, so that line
    names no file (never raises). Not on Windows (no ANSI code page): UTF-8."""
    try:
        return raw.decode(NOTE_CODEC, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def _note_encode(text: str) -> bytes:
    """A path as the DLL writes it in the note: a letter the code page lacks becomes "?" (as WideCharToMultiByte
    gives it), so that line names no file and is never taken for another. Not on Windows: UTF-8."""
    try:
        return text.encode(NOTE_CODEC, "replace")
    except LookupError:
        return text.encode("utf-8", "replace")


def remember_dll_folders(folders) -> None:
    """The folders vf1last.dll may be in (each patched copy's "Virtual Families 1 Patcher Files")."""
    global _dll_folders
    found: list[Path] = []
    for f in folders:
        if f and Path(f) not in found:
            found.append(Path(f))
    _dll_folders = found


def _fresh_name(path: Path, k: int) -> Path:
    stem = path.name[:-len(".dat")]
    return path.with_name(f"{stem}{NEW_FAMILY}" if k == 1 else f"{stem}.new-family-{k}.dat")


def _same(a: Path | str, b: Path | str) -> bool:
    return os.path.normcase(os.path.normpath(lp.shown_path(a))) == os.path.normcase(os.path.normpath(lp.shown_path(b)))


def noted_fresh(path: Path) -> tuple[int, Path | None]:
    """The fresh file of ``path`` a note of vf1last.dll's names (vf1last.cpp Marked) and its number; (0, None): none.
    NoteUnreadable when a note is there but cannot be read: the family's file is then not known, and nothing falls back
    to the earlier family's (Codex on #331, "Refuse family-file lookups when the note is unreadable")."""
    for folder in _dll_folders:
        raw = _read_note(Path(folder) / NOTE)
        if raw is None:
            continue
        text = _note_decode(raw)                        # the DLL's paths, in the ANSI code page
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            for k in range(1, FRESH_MOST + 1):
                if _same(line, _fresh_name(path, k)):
                    return k, _fresh_name(path, k)
    return 0, None


def _note_bases(folder: Path, slot: int) -> list[Path]:
    """The files of the slot whose fresh files the note may name: the Last Names file (the older layout's, as the DLL
    names it) and the Number Names file."""
    import vf1_number_names
    return [fresh_base(folder, slot),
            vf1_number_names.base_path(folder, slot)]


def _fresh_number(line: str, base: Path) -> int:
    for k in range(1, FRESH_MOST + 1):
        if _same(line, _fresh_name(base, k)):
            return k
    return 0


def retarget_note(folder: Path, target: int, source: int | None = None,
                  keep_source: bool = True) -> list[tuple[Path, bytes]]:
    """vf1last.dll's note follows the slot tools (Codex on #331): the lines of slot ``target`` of ``folder`` are
    dropped (a replaced, moved-over or deleted family's), and with ``source`` that slot's lines are carried to
    ``target`` with its fresh files (kept for the source on a copy, ``keep_source``; dropped on a move). Every other
    line is kept byte for byte. Returns (note, bytes before) for each note changed, for restore_notes; OSError when
    one cannot be written, or NoteUnreadable when one is there but cannot be read (the notes changed before it are put
    back first)."""
    changed: list[tuple[Path, bytes]] = []
    targets = _note_bases(folder, target)
    sources = _note_bases(folder, source) if source is not None else []
    for dll in _dll_folders:
        note = Path(dll) / NOTE
        try:
            raw = _read_note(note)
        except NoteUnreadable:
            restore_notes(changed)
            raise
        if raw is None:
            continue
        out: list[bytes] = []
        carried: list[bytes] = []
        for line in raw.splitlines():
            text = _note_decode(line).strip()
            if not text:
                continue
            if any(_fresh_number(text, base) for base in targets):
                continue                                # the target's family is gone from that slot
            kept = True
            for i, base in enumerate(sources):
                k = _fresh_number(text, base)
                if k:
                    carried.append(_note_encode(str(_fresh_name(targets[i], k))))
                    kept = keep_source
            if kept:
                out.append(line)
        new = b"".join(b + b"\r\n" for b in out + carried)
        if new == raw:
            continue
        try:
            _write_note(note, new)
        except OSError:
            restore_notes(changed)
            raise
        changed.append((note, raw))
    return changed


def shorten_note(folder: Path) -> list[tuple[Path, bytes]]:
    """vf1last.dll's note when ``folder``'s files have just been given their short names (vf1_short_names.move): each
    line that names a fresh file by its longer place names it by the short one. Every other line is kept byte for byte.
    Returns as retarget_note does."""
    import vf1_number_names
    pairs = [(Path(folder) / long, layout.aside_place(folder, long)) for slot in range(1, 6)
             for long in (layout.older_place("", FOLDER, f"Virtual Families{slot}.ldw.dat"),
                          vf1_number_names.long_place(slot))]
    changed: list[tuple[Path, bytes]] = []
    for dll in _dll_folders:
        note = Path(dll) / NOTE
        try:
            raw = _read_note(note)
        except NoteUnreadable:
            restore_notes(changed)
            raise
        out: list[bytes] = []
        for line in (raw or b"").splitlines():
            text = _note_decode(line).strip()
            for long, now in pairs if text else ():
                k = _fresh_number(text, long)
                if k and now != long:
                    line = _note_encode(str(_fresh_name(now, k)))
                    break
            out.append(line)
        new = b"".join(line + b"\r\n" for line in out)
        if raw is None or out == raw.splitlines():
            continue
        try:
            _write_note(note, new)
        except OSError:
            restore_notes(changed)
            raise
        changed.append((note, raw))
    return changed


def noted_numbers(folder: Path, slots=range(1, 6)) -> dict[tuple[int, int], int]:
    """The fresh files the notes name for ``slots`` of ``folder``, made or not (Codex on #331, "Preserve noted-only
    fresh-file state in backups"): (slot, 0 Last Names / 1 Number Names) -> the fresh file's number, the newest a note
    names. Back Up Saves keeps them, so a restore puts back a fresh file that was noted but never made."""
    found: dict[tuple[int, int], int] = {}
    bases = [((slot, i), base) for slot in slots for i, base in enumerate(_note_bases(folder, slot))]
    for dll in _dll_folders:
        raw = _read_note(Path(dll) / NOTE)              # NoteUnreadable: the backup fails, never leaves it out
        if raw is None:
            continue
        for line in raw.splitlines():
            text = _note_decode(line).strip()
            for key, base in bases:
                k = _fresh_number(text, base) if text else 0
                if k > found.get(key, 0):
                    found[key] = k
    return found


def sync_note(folder: Path, slots, held: dict[tuple[int, int], int] | None = None,
              write: bool = True, kinds=(0, 1)) -> list[tuple[Path, bytes]]:
    """vf1last.dll's note matches restored files (Codex on #331, "Synchronize fresh-file marks when restoring a
    backup"): for each slot of ``slots`` (the ones a restore changed) each line of its Last Names and Number Names
    fresh files becomes the newest fresh file there now (vf1last.cpp NewestFresh), or the one the backup's note named
    (``held``, noted_numbers) when that is newer (it was noted but never made: vf1last.cpp InUse), or goes when there
    is none: a line left naming a family the restore took away would hide the restored family's own file. Every other
    line is kept byte for byte, and a line that already names the right fresh file stays where it is, so a note that
    already matches is never written. With ``write`` False nothing is written: the notes that would change are
    returned (restore planning, Codex on #331 "Include note-only differences in restore planning"). ``kinds``: the
    lines it looks at (0 Last Names, 1 Number Names; restore planning asks each, to name it). Returns as retarget_note
    does."""
    changed: list[tuple[Path, bytes]] = []
    held = held or {}
    keyed = [((slot, i), base) for slot in slots for i, base in enumerate(_note_bases(folder, slot)) if i in kinds]
    bases = [base for _key, base in keyed]
    if not bases:
        return changed
    now = []
    for key, base in keyed:
        k = max(_newest(base)[0], held.get(key, 0))
        now.append((base, k))
    needs_note = any(held.get(key, 0) for key, _base in keyed)
    for dll in _dll_folders:
        note = Path(dll) / NOTE
        try:
            raw = _read_note(note)
        except NoteUnreadable:                          # never taken as matching: the restore fails and is undone
            restore_notes(changed if write else [])
            raise
        if raw is None:
            if not (needs_note and lp.long_path(Path(dll)).is_dir()):
                continue
            raw = b""                                   # the DLL reads no note as an empty one
        lines = [line for line in raw.splitlines() if _note_decode(line).strip()]
        out: list[bytes] = []
        kept: set[int] = set()
        for line in lines:
            text = _note_decode(line).strip()
            at = next((i for i, base in enumerate(bases) if _fresh_number(text, base)), None)
            if at is None:
                out.append(line)                        # another slot's, or another save folder's
            elif at not in kept and now[at][1] and _fresh_number(text, bases[at]) == now[at][1]:
                out.append(line)                        # already the right one: kept where it is
                kept.add(at)
        out += [_note_encode(str(_fresh_name(base, k))) for i, (base, k) in enumerate(now) if k and i not in kept]
        if out == lines:
            continue
        new = b"".join(b + b"\r\n" for b in out)
        if not write:
            changed.append((note, raw))
            continue
        try:
            _write_note(note, new)
        except OSError:
            restore_notes(changed)
            raise
        changed.append((note, raw))
    return changed


def _write_note(note: Path, data: bytes) -> None:
    """The note written whole: a temporary file beside it, then moved over it, so a failure leaves the old note as it
    was and the temporary file is taken away."""
    temp = note.with_name(note.name + ".tmp")
    try:
        lp.long_path(temp).write_bytes(data)
        os.replace(lp.long_path(temp), lp.long_path(note))
    except OSError:
        try:
            lp.long_path(temp).unlink()
        except OSError:
            pass
        raise


def restore_notes(changed: list[tuple[Path, bytes]]) -> list[str]:
    """Each note retarget_note changed put back as it was; the ones that could not be, by name."""
    problems = []
    for note, data in reversed(changed):
        try:
            _write_note(note, data)
        except OSError as exc:
            problems.append(f"{lp.shown_path(note)} ({exc})")
    return problems


def newest_fresh(path: Path) -> Path | None:
    """The newest of ``path``'s fresh files there (vf1last.cpp NewestFresh): "<name less .dat>.new-family.dat", then
    "...new-family-<k>.dat" for a new family that began while the one before still used its fresh file; None: none."""
    return _newest(path)[1]


def _newest(path: Path) -> tuple[int, Path | None]:
    newest: tuple[int, Path | None] = (0, None)
    for k in range(1, FRESH_MOST + 1):
        fresh = _fresh_name(path, k)
        if lp.long_path(fresh).is_file():
            newest = (k, fresh)
    return newest


def family_fresh(path: Path) -> Path | None:
    """The fresh file the family uses (vf1last.cpp InUse): the noted one when it is newer than every one there (the
    DLL could not make it: it may not be there), else the newest there; None: the family uses ``path`` itself."""
    k, newest = _newest(path)
    at, marked = noted_fresh(path)
    return marked if at > k else newest


def waiting_text(fresh: Path) -> str | None:
    """The plain line while the family's fresh file is noted but not there (None when it is there)."""
    if lp.long_path(fresh).is_file() or NEW_FAMILY[:-len(".dat")] not in fresh.name:
        return None
    return T("last_names.fresh_waiting", "The earlier family's file is kept aside, and the new family's file could "
             "not be made yet ({path}), so nothing of the earlier family's is shown as the new family's.",
             path=lp.shown_path(fresh))


def waiting_line(folder: Path, slot: int) -> str | None:
    """The plain line when the slot's new family's Last Names file could not be made yet; None: nothing waits."""
    return waiting_text(record_path(folder, slot))


def usable_last_name(last: str) -> bool:
    return bool(last.strip()) and "\t" not in last and "\n" not in last and "\r" not in last and \
        len(vf1_text.encode(last)) <= vf1_text.NAME_BOX_BYTES


def parse(data: bytes) -> Record | None:
    """The file's record; None when it is not one (its first line is not the header, or it is not UTF-8)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != HEADER:
        return None
    rec = Record()
    clash: set[tuple] = set()
    for line in lines[1:]:
        line = line.rstrip("\r")
        if not line:
            continue
        parts = line.split("\t")
        if parts[0] == "rule" and len(parts) == 2 and parts[1] in FAMILY_RULES:
            rec.rule = parts[1]
        elif (parts[0] == "person" and len(parts) == 6 and parts[1] and re.fullmatch(r"-?\d+", parts[2])
              and re.fullmatch(r"-?\d+", parts[3]) and parts[4] in ("M", "F") and parts[5] in OWN_RULES
              and parts[5]):
            key = (parts[1], int(parts[2]), int(parts[3]), 0 if parts[4] == "M" else 1)
            if rec.own.get(key, parts[5]) != parts[5]:
                clash.add(key)
            rec.own[key] = parts[5]
        elif parts[0] == "used" and len(parts) == 2 and usable_last_name(parts[1]):
            if parts[1] not in rec.used:
                rec.used.append(parts[1])
        elif parts[0] == "whole" and len(parts) == 2 and len(words(parts[1])) > 1:
            rec.whole.add(parts[1])
        elif (parts[0] == "given" and len(parts) == 5 and parts[1] and re.fullmatch(r"-?\d+", parts[2])
              and re.fullmatch(r"-?\d+", parts[3]) and parts[4] in ("M", "F")):
            rec.given.add((parts[1], int(parts[2]), int(parts[3]), 0 if parts[4] == "M" else 1))
        else:
            rec.other.append(line)
    for key in clash:                         # two lines for one person that disagree: no own rule (as the DLL)
        del rec.own[key]
    rec.clashed = clash
    return rec


def render(rec: Record) -> bytes:
    lines = [HEADER] + ([f"rule\t{rec.rule}"] if rec.rule else [])
    for (name, head, body, sex), rule in rec.own.items():
        if rule:
            lines.append(f"person\t{name}\t{head}\t{body}\t{_SEX_LETTER[sex]}\t{rule}")
    lines += [f"whole\t{n}" for n in sorted(rec.whole)]
    lines += [f"given\t{name}\t{head}\t{body}\t{_SEX_LETTER[sex]}" for name, head, body, sex in sorted(rec.given)]
    lines += [f"used\t{n}" for n in rec.used]
    lines += rec.other
    return ("\n".join(lines) + "\n").encode("utf-8")


class RecordError(OSError):
    """The file is there but is not a Last Names file (or cannot be read): it is left as it is."""


def read(folder: Path, slot: int) -> Record:
    """The slot's record (an empty one when there is no file). RecordError when the file is there but unreadable."""
    path = record_path(folder, slot)
    try:
        data = lp.long_path(path).read_bytes()
    except FileNotFoundError:
        return Record()
    rec = parse(data)
    if rec is None:
        raise RecordError(T("last_names.not_a_file", "{file} is not a Last Names file; it was left as it is.",
                            file=path))
    return rec


def write(folder: Path, slot: int, rec: Record) -> Path:
    """Write the slot's record: the "used" names only ever grow (the file's, which the game may have added to since it
    was read, are kept), through a temporary file flushed to the disk and moved over the old one, then read back."""
    path = record_path(folder, slot)
    try:
        now = parse(lp.long_path(path).read_bytes())
    except FileNotFoundError:
        now = Record()
    if now is None:
        raise RecordError(T("last_names.not_a_file", "{file} is not a Last Names file; it was left as it is.",
                            file=path))
    used = list(now.used) + [n for n in rec.used if n not in now.used]
    out = Record(rec.rule, dict(rec.own), used, list(rec.other), whole=set(rec.whole), given=set(rec.given))
    data = render(out)
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:12]}.tmp")
    try:
        with open(lp.long_path(tmp), "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(tmp), lp.long_path(path))
    finally:
        if lp.long_path(tmp).exists():
            lp.long_path(tmp).unlink()
    if lp.long_path(path).read_bytes() != data:
        raise OSError(T("last_names.not_read_back", "{file} did not read back as written", file=path))
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf1_save_layout)
    return path


# ---------------------------------------------------------------------------------------------- the family now
import struct  # noqa: E402
from datetime import datetime  # noqa: E402

import vf1_genealogy as gen  # noqa: E402
import vf1_names  # noqa: E402
import vf1_rename_family as rename  # noqa: E402
import vf1_save as save_format  # noqa: E402
import vf1_save_backup as save_backup  # noqa: E402

SLOTS = (1, 2, 3, 4, 5)
GENERATIONS = (0, 20, 40)                  # slot N's save and its two older copies, N+20 and N+40
BACKUP_LABEL = save_backup.BEFORE_LAST_NAMES   # "(before last names)", as the VV and VF2 patchers' (Restore Saves
                                               # lists it)
SEX_WORDS = {0: "Male", 1: "Female"}


class LastNamesError(Exception):
    """Nothing was changed (or everything was put back); the message says why."""


class NothingToDo(LastNamesError):
    """Every person already has the name chosen: nothing was changed (information, not an error)."""


@dataclass
class Member:
    """A living family member (in the save, present and alive), by their whole name."""
    slot: int                  # villager slot
    name: str                  # whole name (a short form's whole name from the Names file)
    stored: str                # what the save's field holds
    head: int
    body: int
    sex: int                   # 0 male, 1 female
    years: int
    at_home: bool

    @property
    def key(self) -> tuple:
        return (self.name, self.head, self.body, self.sex)


def long_names_on(folder: Path) -> bool:
    """Whether a name longer than its field can be kept (the patcher can always write the Names file; the game shows
    the whole name only with a Unicode row on, and the short form otherwise)."""
    return True


def family_members(folder: Path, slot: int) -> list[Member]:
    """The slot's living family members, oldest first. Empty when the slot has no save."""
    path = rename.save_path(Path(folder), slot)
    try:
        raw = save_format.parse_save(lp.long_path(path).read_bytes())
    except (OSError, save_format.SaveFormatError):
        return []
    book = vf1_names.Book(Path(folder))
    out = []
    for v in raw.villagers:
        if not v.present or v.dead or not v.name:
            continue
        out.append(Member(v.slot, book.full(slot, v.name), v.name, v.head, v.body, v.sex, v.years, v.at_home))
    out.sort(key=lambda m: (-m.years, m.slot))
    return out


def family_name(folder: Path, slot: int) -> str:
    try:
        data = lp.long_path(rename.save_path(Path(folder), slot)).read_bytes()
    except OSError:
        return ""
    stored = rename.save_name(data) or ""
    return vf1_names.Book(Path(folder)).full(slot, stored)


def name_problem(name: str) -> str | None:
    """Why a whole name with its new last name cannot be kept (None when it can)."""
    return vf1_names.name_problem(name)


# ---------------------------------------------------------------------------------------------- renaming
_VILLAGER_NAME, _NAME_FIELD = 0x18, 0x1C          # bio +0x10 in a villager record (the record +8)
_PARENT1, _PARENT2, _PARENT_FIELD = 0x3C, 0x56, 0x1A
_PARENT1_LOOKS, _PARENT2_LOOKS = 0x70, 0x78       # bio +0x68 / +0x70: head, body
_PENDING, _PENDING_FIELD, _PENDING_LOOKS = 0x84, 0x1C, (0xA4, 0xA0)   # bio +0x7C; head bio +0x9C, body +0x98
_PEEP_FIELD = 0x1A


def _cstr(data, at: int, width: int) -> str:
    return vf1_text.decode(bytes(data[at:at + width]).split(b"\0", 1)[0])


def _put(buf: bytearray, at: int, width: int, stored: str) -> None:
    encoded = vf1_text.encode(stored)
    if len(encoded) + 1 > width:
        raise LastNamesError(T("last_names.does_not_fit", "{name} does not fit a {width}-byte name field.",
                               name=repr(stored), width=width))
    buf[at:at + width] = encoded + b"\0" * (width - len(encoded))


def shared_looks(keys) -> set[tuple]:
    """The (name, head, body) that a man and a woman among ``keys`` (whole name, head, body, sex) share: a line or a
    field that names one of them without a sex cannot say which."""
    seen: dict[tuple, set] = {}
    for name, head, body, sex in keys:
        seen.setdefault((name, head, body), set()).add(sex)
    return {looks for looks, sexes in seen.items() if len(sexes) > 1}


def _one_by_looks(renames: dict[tuple, str], shared=frozenset()) -> dict[tuple, tuple]:
    """(whole name, head, body) -> the one key of ``renames`` with that name and those looks, for what names a person
    without their sex; nobody for looks two people share (``shared``: shared_looks of everyone known)."""
    alike = shared_looks(renames) | set(shared)
    return {key[:3]: key for key in renames if key[:3] not in alike}


def rename_save(data: bytes, renames: dict[tuple, str], whole, shared=frozenset()) -> tuple[bytes, int]:
    """``data`` (a slot save) with every person of ``renames`` ((whole name, head, body, sex) -> new stored name)
    renamed: their own name, their Family Tree entries (name, head, body and sex), and the parents' names in their
    children's records and a pregnant mother's father-of-the-baby name (name, head and body; left as they are where a
    man and a woman share all three, ``shared``). ``whole(stored)`` gives a stored name's whole name. Returns the new bytes and how many fields changed."""
    header = save_format.parse_header(data)
    base = header.size - save_format.GS_BASE
    buf = bytearray(data)
    changed = 0
    by_looks = {looks: renames[key] for looks, key in _one_by_looks(renames, shared).items()}
    for k in range(save_format.VILLAGER_SLOTS):
        rec = base + save_format.GS_VILLAGERS + k * save_format.VILLAGER_RECORD
        sex, head, body = struct.unpack_from("<i", buf, rec + 0xC)[0], *struct.unpack_from("<ii", buf, rec + 0x34)
        name = whole(_cstr(buf, rec + _VILLAGER_NAME, _NAME_FIELD))
        new = renames.get((name, head, body, sex))
        if new is not None:
            _put(buf, rec + _VILLAGER_NAME, _NAME_FIELD, new)
            changed += 1
        for at, looks in ((_PARENT1, _PARENT1_LOOKS), (_PARENT2, _PARENT2_LOOKS)):
            ph, pb = struct.unpack_from("<ii", buf, rec + looks)
            new = by_looks.get((whole(_cstr(buf, rec + at, _PARENT_FIELD)), ph, pb))
            if new is not None:
                _put(buf, rec + at, _PARENT_FIELD, new)
                changed += 1
        ph, pb = struct.unpack_from("<i", buf, rec + _PENDING_LOOKS[0])[0], struct.unpack_from("<i", buf, rec + _PENDING_LOOKS[1])[0]
        new = by_looks.get((whole(_cstr(buf, rec + _PENDING, _PENDING_FIELD)), ph, pb))
        if new is not None:
            _put(buf, rec + _PENDING, _PENDING_FIELD, new)
            changed += 1
    tree = base + save_format.GS_FAMILY_TREE
    for r in range(save_format.FAMILY_RECORDS):
        at = tree + r * save_format.FAMILY_RECORD
        if not buf[at]:
            break
        count = max(0, min(struct.unpack_from("<i", buf, at + 0x1B4)[0], save_format.TREE_CHILDREN))
        for peep in [at + 4, at + 0xDC] + [at + 0x1B8 + c * save_format.PEEP_RECORD for c in range(count)]:
            sex, head, body = struct.unpack_from("<iii", buf, peep + 0x1C)
            new = renames.get((whole(_cstr(buf, peep, _PEEP_FIELD)), head, body, sex))
            if new is not None:
                _put(buf, peep, _PEEP_FIELD, new)
                changed += 1
    return bytes(buf), changed


def rename_children_file(data: bytes, renames: dict[tuple, str], whole, every_state: bool = False) -> bytes:
    """An Up to 28 Children file (vf1kids) with the living extra children of ``renames`` renamed (their entry's name),
    its checksum made again; the same bytes when nobody in it is renamed or it is not one vf1kids reads. With
    ``every_state`` the dead and gone extra children are renamed too (Give last names to everyone in the family tree)."""
    side = gen.read_children_sidecar(data)
    if side is None:
        return data
    buf = bytearray(data)
    for i, child in enumerate(side.children):
        if child.state != "alive" and not every_state:
            continue
        new = renames.get((whole(child.name), child.head, child.body, child.sex))
        if new is None:
            continue
        at = gen.KIDS_HEADER + i * gen.KIDS_ENTRY + 24
        _put(buf, at, 28, new)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, gen.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


_SKIN_MAGIC, _SKIN_HEADER, _SKIN_ENTRY = b"VF1SKIN\x00", 52, 64


def rename_skin_file(data: bytes, renames: dict[tuple, str], whole) -> bytes:
    """A Skin Tones file (vf1skin) with each renamed person's entry (sex, name, head and body as last seen) given the
    new name, so their tone stays theirs; its checksum made again. The same bytes when nobody in it is renamed."""
    if gen.sidecar_key(data) is None or data[:8] != _SKIN_MAGIC:
        return data
    count = struct.unpack_from("<I", data, 48)[0]
    buf = bytearray(data)
    for i in range(count):
        at = _SKIN_HEADER + i * _SKIN_ENTRY
        sex = struct.unpack_from("<i", buf, at + 4)[0]
        head, body = struct.unpack_from("<ii", buf, at + 36)
        new = renames.get((whole(_cstr(buf, at + 8, 25)), head, body, sex))
        if new is not None:
            _put(buf, at + 8, 26, new)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, gen.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


# The Revive file (vf1revive, vf1_revive_backfill): each snapshot keeps the person's bio (their name, and their parents'
# names and looks), their own Family Tree entry, the current generation's two parents' entries and their whole name.
_REV_BIO, _REV_PEEP, _REV_PARENT1, _REV_PARENT2, _REV_WHOLE, _REV_WHOLE_SIZE = 48, 400, 616, 832, 1048, 1204
_REV_HEADER, _REV_ENTRY = 52, gen.REVIVE_ENTRY


def rename_revive_file(data: bytes, renames: dict[tuple, str], whole_renames: dict[tuple, str], whole,
                       shared=frozenset()) -> bytes:
    """A Revive file with every snapshot of a renamed person given the new name (stored form in the bio and the Family
    Tree entries, the whole name in its whole-name field) and the renamed parents' names in each bio (``shared``: as
    rename_save), so vf1revive still knows them by name, sex, head and body; its checksum made again. The same bytes when nobody is renamed or it
    is not a Revive file."""
    if gen.sidecar_key(data) is None or data[:8] != gen.REVIVE_MAGIC:
        return data
    count = struct.unpack_from("<I", data, 48)[0]
    buf = bytearray(data)
    by_looks = {looks: renames[key] for looks, key in _one_by_looks(renames, shared).items()}
    for i in range(count):
        e = _REV_HEADER + i * _REV_ENTRY
        bio = e + _REV_BIO
        sex = struct.unpack_from("<i", buf, bio + 4)[0]
        head, body = struct.unpack_from("<ii", buf, bio + 0x2C)
        key = (whole(_cstr(buf, bio + 0x10, _NAME_FIELD)), head, body, sex)
        new = renames.get(key)
        if new is not None:
            _put(buf, bio + 0x10, _NAME_FIELD, new)
            if _cstr(buf, e + _REV_WHOLE, _REV_WHOLE_SIZE) or whole_renames[key] != new:
                _put(buf, e + _REV_WHOLE, _REV_WHOLE_SIZE, whole_renames[key])
        for at, looks in ((0x34, 0x68), (0x4E, 0x70)):
            ph, pb = struct.unpack_from("<ii", buf, bio + looks)
            new = by_looks.get((whole(_cstr(buf, bio + at, _PARENT_FIELD)), ph, pb))
            if new is not None:
                _put(buf, bio + at, _PARENT_FIELD, new)
        for peep in (e + _REV_PEEP, e + _REV_PARENT1, e + _REV_PARENT2):
            if not buf[peep]:
                continue
            psex, phead, pbody = struct.unpack_from("<iii", buf, peep + 0x1C)
            new = renames.get((whole(_cstr(buf, peep, _PEEP_FIELD)), phead, pbody, psex))
            if new is not None:
                _put(buf, peep, _PEEP_FIELD, new)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, gen.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


def _key_renames(whole_renames: dict[tuple, str], shared=frozenset()) -> dict[str, str]:
    """The Family Tree Maker's keys of the renamed ("name|head|body"), only where one person has that name and look."""
    return {f"{name}|{head}|{body}": f"{whole_renames[key]}|{head}|{body}"
            for (name, head, body), key in _one_by_looks(whole_renames, shared).items()}


def _renamed_key(key: str, keys: dict[str, str]) -> str:
    for prefix in ("", "upcoming|"):
        if not key.startswith(prefix):
            continue
        rest = key[len(prefix):]
        for old, new in keys.items():
            if rest == old or rest.startswith(old + "|"):
                return prefix + new + rest[len(old):]
    return key


def _rename_keys(value, keys: dict[str, str]):
    if isinstance(value, dict):
        return {(_renamed_key(k, keys) if isinstance(k, str) else k): _rename_keys(v, keys) for k, v in value.items()}
    if isinstance(value, list):
        return [_rename_keys(v, keys) for v in value]
    return value


def rename_tree_file(data: bytes, whole_renames: dict[tuple, str], edits_only: bool = False,
                     family: tuple[dict, dict] | None = None, shared=frozenset()) -> bytes:
    """The Family Tree Maker's tree file (vf1_tree_memory) with each renamed member's remembered name changed (by name,
    sex, head and body) and its edits' keys ("name|head|body...") following them; the edits file
    (``edits_only``) has only the keys. ``family`` (the save's vf1_tree_memory.family_id before and after the renames):
    a memory of that family is kept as the renamed family's, so the next opening does not start a fresh tree. The same
    bytes when nothing is renamed or it cannot be read."""
    import json
    try:
        tree = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return data
    if not isinstance(tree, dict):
        return data
    keys = _key_renames(whole_renames, shared)
    if edits_only:
        out = _rename_keys(tree, keys)
    else:
        out = dict(tree)
        members = out.get("members")
        if isinstance(members, dict) and isinstance(members.get("list"), list):
            members = dict(members)
            listed = []
            for m in members["list"]:
                if isinstance(m, dict):
                    sex = {"Male": 0, "Female": 1}.get(m.get("sex"))
                    new = whole_renames.get((m.get("name"), m.get("head"), m.get("body"), sex))
                    if new is not None:
                        m = dict(m, name=new)
                listed.append(m)
            members["list"] = listed
            if family is not None and family[0] and members.get("family") == family[0]:
                members["family"] = family[1]
            out["members"] = members
        if "edits" in out:
            out["edits"] = _rename_keys(out["edits"], keys)
    if out == tree:
        return data
    return json.dumps(out, indent=1).encode("utf-8")


# The Family History log: a person's line, with their looks on the lines after it (one step further in) or, for a
# record's own "Name:", on the record's own lines.
_FIELD = re.compile(r"^(\s*)([^:\r\n]+): (.*?)(\r?)$")
_HEADING = re.compile(r"^\[")
_RECORD_KIND = re.compile(r"^\[[^\]]*\] (.+?) \d+$")     # a record's heading: "[<date>] <kind> <n>"


def _looks_after(lines: list[str], i: int, indent: str, own: bool) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in lines[i + 1:]:
        if _HEADING.match(line) or not line.strip():
            break
        m = _FIELD.match(line)
        if not m:
            continue
        if own:
            if m.group(1) != indent:
                continue
        elif len(m.group(1)) <= len(indent):
            break
        elif len(m.group(1)) != len(indent) + 2:
            continue
        if m.group(2) in ("Head", "Body", "Sex") and m.group(2) not in out:
            out[m.group(2)] = m.group(3)
    return out


def rename_log(text: str, renames: dict[tuple, str], whole, unique: dict[str, str], skip: tuple[str, ...] = (),
               shared=frozenset()) -> str:
    """A Family History file's text with each renamed person's name changed: every line that names them with their
    head and body (and sex, when the line has one; a line without one is left as it is where a man and a woman share
    the name and looks, ``shared``), and the lines that name a person without looks ("Current spouse of
    <name>: <name>", "Earlier spouse: <name> (...)", "Family members: <name>, ...") only for a name ``unique`` gives
    (a name only that person has). A record of a kind in ``skip`` ("Death"...) is left as it is. Everything else stays
    byte for byte."""
    lines = text.split("\n")
    by_words = {(name, str(head), str(body), SEX_WORDS[sex]): new for (name, head, body, sex), new in renames.items()}
    by_looks = {(name, str(head), str(body)): renames[key]
                for (name, head, body), key in _one_by_looks(renames, shared).items()}
    out = list(lines)
    skipping = False
    for i, line in enumerate(lines):
        if _HEADING.match(line):
            kind = _RECORD_KIND.match(line.rstrip("\r"))
            skipping = bool(skip) and kind is not None and kind.group(1) in skip
            continue
        if skipping:
            continue
        m = _FIELD.match(line)
        if not m:
            continue
        indent, label, value, cr = m.groups()
        if label.startswith("Current spouse of "):
            who = label[len("Current spouse of "):]
            label = "Current spouse of " + unique.get(whole(who), who)
            value = unique.get(whole(value), value)
            out[i] = f"{indent}{label}: {value}{cr}"
            continue
        if label == "Earlier spouse":
            name, sep, rest = value.partition(" (")
            out[i] = f"{indent}{label}: {unique.get(whole(name), name)}{sep}{rest}{cr}"
            continue
        if label == "Family members":
            out[i] = f"{indent}{label}: {', '.join(unique.get(whole(n), n) for n in value.split(', '))}{cr}"
            continue
        looks = _looks_after(lines, i, indent, own=label == "Name")
        if "Head" not in looks or "Body" not in looks:
            continue
        who = (whole(value), looks["Head"], looks["Body"])
        new = by_words.get((*who, looks["Sex"])) if looks.get("Sex") in ("Male", "Female") else by_looks.get(who)
        if new is not None:
            out[i] = f"{indent}{label}: {new}{cr}"
    return "\n".join(out)


def _history_files(folder: Path, slot: int) -> list[Path]:
    """The slot's Family History files the renames rewrite: never one reached through a link (a junction or a symbolic
    link, vf1_family_history.every_file), so no log outside the save folder is ever edited."""
    import vf1_family_history as family_history
    return family_history.every_file(Path(folder), slot)


def logged_people(folder: Path, slot: int) -> set[tuple[str, str, str]]:
    """(whole name, head, body) of each person a line of the slot's Family History log names with their looks, as
    give_names_in_logs and rename_log read them: whom a name given in the logs can find. Reads only; a log that cannot
    be read gives nobody."""
    folder = Path(folder)
    book = vf1_names.Book(folder)
    out: set[tuple[str, str, str]] = set()
    for path in _history_files(folder, slot):
        try:
            lines = vf1_text.decode_lines(lp.long_path(path).read_bytes()).split("\n")
        except OSError:
            continue
        for i, line in enumerate(lines):
            m = _FIELD.match(line)
            if m:
                looks = _looks_after(lines, i, m.group(1), own=m.group(2) == "Name")
                if "Head" in looks and "Body" in looks:
                    out.add((book.full(slot, m.group(3)), looks["Head"], looks["Body"]))
    return out


@dataclass
class Plan:
    changes: list = field(default_factory=list)           # vf1_rename_family.FileChange
    names: list = field(default_factory=list)             # new vf1_names.Entry records for the slot
    renamed: dict = field(default_factory=dict)           # key -> new whole name
    record: Record | None = None                          # the Last Names file to write (own rules re-keyed, used)


def plan(folder: Path, slot: int, chosen: dict[tuple, str]) -> Plan:
    """What giving each living person of ``chosen`` (Member.key -> their new whole name) changes. Nothing is written.
    A person whose name is already the chosen one is left out; NothingToDo when nobody is left."""
    folder = Path(folder)
    members = {m.key: m for m in family_members(folder, slot)}
    book = vf1_names.Book(folder)
    out = Plan()
    renames: dict[tuple, str] = {}
    taken = book.taken()
    for key, new in chosen.items():
        member = members.get(key)
        if member is None:
            raise LastNamesError(T("last_names.not_living", "{name} is not a living member of the family in Save {slot} "
                                   "any more.", name=key[0], slot=slot))
        new = " ".join(words(new))
        if new == member.name:
            continue
        problem = name_problem(new)
        if problem:
            raise LastNamesError(f"{new}: {problem}")
        stored = vf1_names.short_form(new, ROOM, taken)
        taken[stored] = new                     # a name kept as it is too: no other name's short form may equal it
        if stored != new:
            out.names.append(vf1_names.Entry(stored, ROOM, new))
        renames[key] = stored
        out.renamed[key] = new
    if not renames:
        raise NothingToDo(T("last_names.nothing_chosen", "Every family member chosen already has that name; nothing was "
                            "changed."))
    living = [m.key for m in family_members(folder, slot)]
    clash = {k for k in renames if living.count(k) > 1}
    if clash:
        raise LastNamesError(T("last_names.two_alike", "Two living family members share a name, head, body and sex, so "
                               "they cannot be told apart: {names}. Nothing was changed.",
                               names=", ".join(k[0] for k in clash)))

    seen: dict[str, set] = {}
    for m in members.values():
        seen.setdefault(m.name, set()).add((m.head, m.body))
    _with_every_record(folder, slot, book, renames, out)
    _plan_files(folder, slot, out, renames, book, seen)
    return out


def same_person(data: bytes, whole, side=None) -> list[set[tuple]]:
    """The keys (whole name, head, body, sex) of each person whose records differ: an heir's entry among the children of
    the generation before, their parent-1 entry of the generation they head, and the record at home of anyone still in
    the house, the children too (a grown-up's clothes, or a last name only one of them was given). They are one person,
    so they are renamed together; else the generations fall apart (vf2_tree_last_names.heir_records). ``side``: the
    Up to 28 Children file (vf1_genealogy.ChildrenSidecar); one of another save or generation is not used, as in
    build_family."""
    try:
        save = save_format.parse_save(data)
    except (save_format.SaveFormatError, ValueError, IndexError, struct.error):
        return []
    out = []
    records = save.family_records
    kids = [save_format.PeepRecord(c.name, True, c.sex, c.head, c.body, c.slot, 0, -1, "", "")
            for c in (side.children if side is not None and side.save_size == len(data)
                      and side.save_hash == gen.fnv1a64(data) and side.generations == len(records) else ())
            if c.state == "alive"]
    for n, rec in enumerate(records):
        current = n == len(records) - 1
        for peep in (rec.parent1, rec.parent2, *rec.children, *(kids if current else ())):
            if not peep.used:
                continue
            first = peep.name.split()[:1]
            alike = [peep]
            index = peep.parent_child_index
            if peep is rec.parent1 and n and 0 <= index < len(records[n - 1].children):
                alike.append(records[n - 1].children[index])
            if 0 <= peep.slot < save_format.VILLAGER_SLOTS:
                v = save.villagers[peep.slot]
                if v.present and v.health > 0 and (current or v.name == peep.name):
                    alike.append(v)
            group = {(whole(q.name), q.head, q.body, q.sex) for q in alike
                     if getattr(q, "used", True) and q.sex == peep.sex and q.head == peep.head
                     and first and q.name.split()[:1] == first}
            if len(group) > 1:
                out.append(group)
    return out


def _with_every_record(folder: Path, slot: int, book, renames: dict[tuple, str], out: "Plan") -> None:
    """Each person of ``renames`` by every record of theirs (same_person), so all of them get the one new name."""
    try:
        data = lp.long_path(rename.save_path(folder, slot)).read_bytes()
    except OSError:
        return
    try:
        side = gen.read_children_sidecar(lp.long_path(gen.children_sidecar_path(folder, slot)).read_bytes())
    except OSError:
        side = None
    for group in same_person(data, lambda stored: book.full(slot, stored), side):
        chosen = [key for key in renames if key in group]
        if len({out.renamed[key] for key in chosen}) != 1:
            continue
        for key in group - set(chosen):
            if key[0] != out.renamed[chosen[0]]:
                renames[key], out.renamed[key] = renames[chosen[0]], out.renamed[chosen[0]]


def _tree_keys(folder: Path, slot: int) -> set[tuple]:
    """The key of everyone the slot's family tree knows (none when it cannot be read)."""
    import vf1_genealogy as genealogy
    import vf1_tree_last_names as tree_names
    try:
        return {p.key for p in tree_names.load(folder, slot).people if p.key is not None}
    except (genealogy.GenealogyError, OSError, ValueError):
        return set()


def _shared_by_anyone(folder: Path, slot: int, renames) -> set[tuple]:
    """shared_looks of ``renames``' people, the living and everyone the family tree knows."""
    keys = set(renames) | {m.key for m in family_members(folder, slot)}
    return shared_looks(keys | _tree_keys(folder, slot))


def _plan_files(folder: Path, slot: int, out: Plan, renames: dict[tuple, str], book, seen: dict[str, set],
                everyone: bool = False) -> None:
    """The file changes of giving ``renames`` (key -> new stored name; ``out.renamed``: key -> new whole name): the
    save and its older copies, the sidecars (the Revive file's snapshots too: a living parent's name is in their dead
    child's snapshot), the Family History log, the Family Tree Maker's tree and edits files (its memory holds the
    living as well as the dead, so a living-only rename changes them too) and the Last Names file. With ``everyone``
    (the whole family tree, alive or dead), the dead and gone extra children too."""
    def whole(stored: str) -> str:
        return book.full(slot, stored)
    # a man and a woman of one name, head and body, renamed or not: what names one without a sex is nobody's
    shared = _shared_by_anyone(folder, slot, out.renamed)
    saves: list[tuple[bytes, bytes]] = []
    own_save = None
    for extra in GENERATIONS:
        path = rename.save_path(folder, slot + extra)
        try:
            data = lp.long_path(path).read_bytes()
        except FileNotFoundError:
            continue
        try:
            updated, n = rename_save(data, renames, whole, shared)
        except save_format.SaveFormatError:
            if extra:
                continue
            raise LastNamesError(T("last_names.save_unreadable", "{file} could not be read, so nothing was changed.",
                                   file=path.name))
        if n:
            out.changes.append(rename.FileChange(path, data, updated))
            saves.append((data, updated))
            if not extra:
                own_save = (data, updated)
    if not out.changes and not everyone:
        raise LastNamesError(T("last_names.save_unchanged", "Save {slot} could not be changed, so nothing was changed.",
                               slot=slot))
    # the sidecars: Up to 28 Children's extra children and Skin Tones' entries by name; every sidecar re-matched
    whole_renames = {key: out.renamed[key] for key in renames}

    def children(data: bytes, renames: dict, whole) -> bytes:
        return rename_children_file(data, renames, whole, every_state=everyone)

    def revive(data: bytes, renames: dict, whole) -> bytes:
        return rename_revive_file(data, renames, whole_renames, whole, shared)
    for kind, fix in ((gen.CHILDREN_KIND, children), (gen.REVIVE_KIND, revive),
                      (gen.SKIN_KIND, rename_skin_file), (gen.TIME_SKIP_KIND, None),
                      (gen.EVENT_MAIL_KIND, None)):
        for extra in GENERATIONS:
            path = layout.place(folder, kind, f"{save_format.SAVE_PREFIX}{slot + extra}.ldw.dat")
            try:
                data = lp.long_path(path).read_bytes()
            except OSError:
                continue
            named = fix(data, renames, whole) if fix else data
            rekeyed = gen.rekey_children_sidecar(named, saves)
            final = rekeyed if rekeyed is not None else named
            if final != data:
                out.changes.append(rename.FileChange(path, data, final))
    # Original Looks and Gender Presentation (vf1origlook / vf1gender): the renamed people's entries and the founder key
    # (with everyone: the renamed dead's slot -1 entries too, by their kept look)
    if own_save or everyone:
        import vf1_looks_files      # looked up at the call (the tree-repair test stands one in)
        departed = {key: vf1_text.encode(stored) for key, stored in renames.items()} if everyone else None
        before, after = own_save or (None, None)
        for path, data, final in vf1_looks_files.carry_renames(folder, slot, before, after, departed, whole):
            out.changes.append(rename.FileChange(path, data, final))
    # the logs: every file of the slot's Family History
    texts = []
    for path in _history_files(folder, slot):
        data = lp.long_path(path).read_bytes()
        text = vf1_text.decode_lines(data)
        texts.append((path, data, text))
        for line_no, line in enumerate(text.split("\n")):
            m = _FIELD.match(line)
            if m:
                looks = _looks_after(text.split("\n"), line_no, m.group(1), own=m.group(2) == "Name")
                if "Head" in looks and "Body" in looks:
                    seen.setdefault(whole(m.group(3)), set()).add((looks["Head"], looks["Body"]))
    unique = {}
    for key, new in out.renamed.items():
        looks = {(str(h), str(b)) for h, b in seen.get(key[0], set())}
        if len(looks) <= 1 and key[:3] not in shared:
            unique[key[0]] = new
    for path, data, text in texts:
        updated = rename_log(text, whole_renames, whole, unique, shared=shared)
        if updated != text:
            out.changes.append(rename.FileChange(path, data, updated.encode("utf-8")))
    # the Family Tree Maker's tree file (its memory of every member, living and dead, and its edits) and its edits
    # file: for every rename, so the tree never disagrees with the save
    import vf1_tree_memory
    main = None
    own_save = rename.save_path(folder, slot)
    for change in list(out.changes):
        if change.path == own_save:
            main = (vf1_tree_memory.family_id(save_format.parse_save(change.original)),
                    vf1_tree_memory.family_id(save_format.parse_save(change.updated)))
            # (the Original Looks / Gender Presentation files follow the renames above, for every rename)
    tree = vf1_tree_memory.tree_file(folder, slot)
    for path, edits_only in ((tree, False), (tree.parent / f"Virtual Families 1 Family Tree Edits - Save {slot}.json",
                                             True)):
        try:
            data = lp.long_path(path).read_bytes()
        except OSError:
            continue
        updated = rename_tree_file(data, whole_renames, edits_only, family=main, shared=shared)
        if updated != data:
            out.changes.append(rename.FileChange(path, data, updated))
    # the Last Names file: own rules follow the person; their new last names join the used ones (the family's own
    # name is known whole, whatever its words)
    rec = read(folder, slot)
    family = family_name(folder, slot).strip()
    own = {}
    for key, rule in rec.own.items():
        new = out.renamed.get(key)
        own[(new, key[1], key[2], key[3]) if new else key] = rule
    rec.own = own
    rec.given = carry_given(rec.given, out.renamed, lambda: _tree_keys(folder, slot))
    for new in out.renamed.values():
        last = last_of(new, rec.known_names(family))
        if last and last not in rec.used:
            rec.used.append(last)
    out.record = rec


def plan_everyone(folder: Path, slot: int, renamed: dict[tuple, str]) -> Plan:
    """What giving everyone of ``renamed`` ((whole name, head, body, sex 0/1) -> new whole name), anyone in the family
    tree, alive or dead, changes: the save and its older copies (their records, the Family Tree, the parents' names),
    every sidecar, the Family History log, the Family Tree Maker's files, the Names file (a long name's whole name) and
    the Last Names file. Nothing is written. NothingToDo when nobody is left to rename."""
    folder = Path(folder)
    book = vf1_names.Book(folder)
    out = Plan()
    renames: dict[tuple, str] = {}
    taken = book.taken()
    for key, new in renamed.items():
        new = " ".join(words(new))
        if new == key[0]:
            continue
        problem = name_problem(new)
        if problem:
            raise LastNamesError(f"{new}: {problem}")
        stored = vf1_names.short_form(new, ROOM, taken)
        taken[stored] = new                     # a name kept as it is too: no other name's short form may equal it
        if stored != new:
            out.names.append(vf1_names.Entry(stored, ROOM, new))
        renames[key] = stored
        out.renamed[key] = new
    if not renames:
        raise NothingToDo(T("last_names.everyone_has_one", "Everyone in the family tree already has a last name; "
                            "nothing was changed."))
    seen: dict[str, set] = {}
    for name, head, body, _sex in renamed:
        seen.setdefault(name, set()).add((head, body))
    _with_every_record(folder, slot, book, renames, out)
    _plan_files(folder, slot, out, renames, book, seen, everyone=True)
    return out


@dataclass
class Result:
    folder: Path
    slot: int
    renamed: dict
    backup: object
    changed: list
    parents: dict = field(default_factory=dict)     # key -> [(child, "father" / "mother")]: parent names in the save


def _back_up(folder: Path, when: datetime) -> save_backup.BackupResult:
    """The save folder backed up before last names are given ("(before last names)"); LastNamesError when it fails."""
    try:
        return save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise LastNamesError(T("last_names.backup_failed", "The backup before giving last names failed, so nothing "
                               "was changed. {error}", error=exc)) from exc


def give_last_names(folder: Path, slot: int, chosen: dict[tuple, str], rule: str | None = None,
                    own: dict[tuple, str] | None = None, processes: save_backup.ProcessController | None = None,
                    now: datetime | None = None, everyone: bool = False, how: str | None = None,
                    backup: save_backup.BackupResult | None = None, whole: set[str] | None = None,
                    given: set[tuple] | None = None) -> Result:
    """Rename living family members (``chosen``: Member.key -> new whole name) in the save and every log, and keep the
    family's ``rule`` and the people's ``own`` rules (key -> rule, "" for none) in the Last Names file.

    With ``everyone`` (the Last Names window's rows for the whole family tree, Random last names), ``chosen`` may name
    anyone the family tree knows, alive or dead: the renames are planned by ``plan_everyone``, Repair Saves & Logs'
    "Give last names to everyone in the family tree", so the save, its older copies, every sidecar, the Family History
    log, the Family Tree Maker's files, the Names file and the Last Names file stay consistent. ``how`` is the Family
    History record's "How" (default "Last Names window").

    As Rename Family (vf1_rename_family): the game must be closed; the save folder is backed up first
    ("(before last names)"); the whole name of a long name goes in the Names file first; every file is written through a
    temporary file and read back; any failure puts every changed file back.

    ``backup``: the backup a Repair made first ("(before repair)"), used instead of a new one: one backup per Repair, as
    the Virtual Villagers patcher's Repair makes (the VF chat's parity call, 2026-12-17). The Last Names
    window passes none, so it still makes its own "(before last names)".

    ``whole``: the names whose words are one first name (the window's "is a last name" ticks); ``given``: the people
    (keys as they are named now) whose last name the player gave, which the wrong-last-name check leaves alone. None
    keeps the file's."""
    folder = Path(folder)
    if slot not in SLOTS:
        raise LastNamesError(T("last_names.no_slot", "There is no save slot {slot}.", slot=slot))
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise LastNamesError(str(exc)) from exc
    work = (plan_everyone(folder, slot, chosen) if everyone else plan(folder, slot, chosen)) if chosen else None
    rec = work.record if work else read(folder, slot)
    if whole is not None:
        rec.whole = set(whole)
        if work:                                  # the used last names, read again with the ticks as they are now
            kept = read(folder, slot).used
            known = Record(used=kept, whole=rec.whole).known_names(family_name(folder, slot).strip())
            rec.used = list(dict.fromkeys(kept + [n for n in (last_of(new, known) for new in work.renamed.values())
                                                  if n]))
    if given is not None:
        rec.given = carry_given(given, work.renamed if work else {}, lambda: _tree_keys(folder, slot))
    try:
        rules_then = read(folder, slot)            # the rules as they were, for the Family History record
    except RecordError:
        rules_then = Record()
    members_before = {m.key: m for m in family_members(folder, slot)}
    if rule is not None:
        rec.rule = rule if rule in FAMILY_RULES else None
    if own is not None:
        for key, r in own.items():
            key = (work.renamed.get(key, key[0]) if work else key[0], key[1], key[2], key[3])
            if r:
                rec.own[key] = r
            else:
                rec.drop_own(key)
    when = now or datetime.now()
    link = lp.link_in_the_way(folder, ([c.path for c in work.changes] if work else [])
                              + ([vf1_names.names_path(folder, slot)] if work and work.names else [])
                              + [record_path(folder, slot)])
    if link is not None:
        raise LastNamesError(save_backup.link_refusal(link))
    made = backup
    backup = None
    changed: list[Path] = []
    if work:
        backup = made if made is not None else _back_up(folder, when)
        try:
            rename._refuse_if_running(folder, controller)
        except rename.RenameError as exc:
            raise LastNamesError(str(exc)) from exc
        done = []
        names_path = vf1_names.names_path(folder, slot)
        names_before = lp.long_path(names_path).read_bytes() if lp.long_path(names_path).exists() else None
        rules_path = record_path(folder, slot)
        rules_before = lp.long_path(rules_path).read_bytes() if lp.long_path(rules_path).exists() else None
        try:
            if work.names:
                vf1_names.write(names_path, vf1_names.read(names_path) + work.names)
            for change in work.changes:
                if lp.long_path(change.path).read_bytes() != change.original:
                    raise LastNamesError(T("last_names.changed_meanwhile", "{file} changed while the last names were "
                                           "being given.", file=change.path.name))
                done.append(change)
                rename._write_atomically(change.path, change.updated)
            book = vf1_names.Book(folder)
            for key, new in work.renamed.items():
                if everyone and key not in members_before:
                    continue                          # the dead and gone: renamed in the save's Family Tree
                if new not in {book.full(slot, m.stored) for m in family_members(folder, slot)}:
                    raise LastNamesError(T("last_names.not_held", "Save {slot} does not hold {name}.", slot=slot,
                                           name=new))
            write(folder, slot, rec)                  # the rules last: a person's own rule follows their new name
        except (OSError, LastNamesError, rename.RenameError) as exc:
            problems = rename._restore(done, [])
            try:
                if rules_before is None:
                    lp.long_path(rules_path).unlink(missing_ok=True)
                elif lp.long_path(rules_path).read_bytes() != rules_before:
                    rename._write_atomically(rules_path, rules_before)
            except (OSError, rename.RenameError) as undo:
                problems.append(f"{rules_path.name}: {undo}")
            try:
                if names_before is None:
                    lp.long_path(names_path).unlink(missing_ok=True)
                elif lp.long_path(names_path).read_bytes() != names_before:
                    rename._write_atomically(names_path, names_before)
            except (OSError, rename.RenameError) as undo:
                problems.append(f"{names_path.name}: {undo}")
            where = T("last_names.backup_is_in", " Your backup is in {backup}.", backup=backup.backup_folder)
            if problems:
                raise LastNamesError(T("last_names.failed_not_put_back", "Giving the last names failed ({error}) and "
                                       "these files could not be put back: {files}.", error=exc,
                                       files="; ".join(problems)) + where) from exc
            raise LastNamesError(T("last_names.failed_put_back", "Giving the last names failed ({error}); every file "
                                   "was put back as it was.", error=exc) + where) from exc
        changed = [c.path for c in work.changes] + ([names_path] if work.names else []) + [rules_path]
    else:
        changed.append(write(folder, slot, rec))
    kind, lines = history_record_lines(work.renamed if work else {}, members_before, rules_then, rec, how)
    if kind is not None:
        import vf1_history_notes as notes
        try:
            notes.append(folder, slot, kind, lines, when, notes.save_generation(folder, slot))
        except OSError:
            pass            # the names and rules are kept; a log the patcher cannot write is left as it is
    return Result(folder, slot, dict(work.renamed) if work else {}, backup, changed)


# The records a rename of someone who is not a living family member never changes: the Virtual Villagers patcher's
# plan_renames with dead=False skips "Death", "Disappeared" and "Epitaph" (its src/vv_last_names.py _plan_logs); the
# Virtual Families 1 log's own are Death and Left Home.
LOGS_ONLY_SKIP = ("Death", "Left Home")
# The names of others in a villager record (docs/vf1-save-format.md 2.4): (name, its bytes, head, body, what it is):
# a child's parents (char[26], head and body at +0x70 / +0x78), and the father of the baby a mother expects (the
# pending father, char[0x1C] at +0x84, head +0xA4, body +0xA0; VV: its "expecting" field).
PARENT_FIELDS = ((_PARENT1, _PARENT_FIELD, _PARENT1_LOOKS, _PARENT1_LOOKS + 4, "father"),
                 (_PARENT2, _PARENT_FIELD, _PARENT2_LOOKS, _PARENT2_LOOKS + 4, "mother"),
                 (_PENDING, _PENDING_FIELD, _PENDING_LOOKS[0], _PENDING_LOOKS[1], "expecting father"))


def parents_at_home(data: bytes, stored: dict[tuple, str], whole,
                    shared=frozenset()) -> tuple[bytes, dict[tuple, list[tuple[str, str]]]]:
    """``data`` (a slot save) with the father's and mother's names in each living child's record at home (present,
    alive, not left home), and a living mother's expecting father there, renamed where they name a person of
    ``stored`` ((whole name, head, body, sex) -> new stored name) by name AND looks -- the Virtual Villagers patcher's
    plan_renames for its living villagers (its src/vv_last_names.py: "A parent is the renamed villager only by name
    AND looks", the father, mother and expecting fields alike; a man and a woman who share both, ``shared``, are not
    told apart and the field is left as it is). Nobody's own name, Family Tree entry or any other field
    changes; anyone dead or away from home keeps the name. Returns the new bytes and, for each key, (the whole name of
    the one whose record it is, "father" / "mother" / "expecting father") for every field changed, in slot order."""
    save = save_format.parse_save(data)
    base = save_format.parse_header(data).size - save_format.GS_BASE
    by_looks = _one_by_looks(stored, shared)
    buf = bytearray(data)
    out: dict[tuple, list[tuple[str, str]]] = {}
    for v in save.villagers:
        if not v.at_home or v.dead or not v.name:
            continue
        rec = base + save_format.GS_VILLAGERS + v.slot * save_format.VILLAGER_RECORD
        for at, width, head, body, relation in PARENT_FIELDS:
            ph, pb = struct.unpack_from("<i", data, rec + head)[0], struct.unpack_from("<i", data, rec + body)[0]
            key = by_looks.get((whole(_cstr(data, rec + at, width)), ph, pb))
            if key is not None:
                _put(buf, rec + at, width, stored[key])
                out.setdefault(key, []).append((whole(v.name), relation))
    return bytes(buf), out


def parent_field_line(child: str, relation: str) -> str:
    """A "Last names given" record's "In the save" value: "mother's name in Tilde's record"."""
    return f"{relation}'s name in {child}'s record"


def parent_field_words(fields: list[tuple[str, str]]) -> str:
    """The Run Log's words for ``fields`` ((child, "father" / "mother"), parents_at_home): "the mother's name in
    Pennella's, Tilde's and Fabiana's records" (the fathers' first, the expecting fathers' last)."""
    def listed(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    groups = []
    for relation in ("father", "mother", "expecting father"):
        children = [f"{child}'s" for child, r in fields if r == relation]
        if children:
            groups.append(f"the {relation}'s name in {listed(children)} record" + ("s" if len(children) > 1 else ""))
    return " and ".join(groups)


def give_names_in_logs(folder: Path, slot: int, renames: dict[tuple, str],
                       processes: save_backup.ProcessController | None = None, now: datetime | None = None,
                       how: str | None = None, save_how: str | None = None,
                       backup: save_backup.BackupResult | None = None) -> Result:
    """Give each person of ``renames`` ((whole name, head, body, sex 0/1) -> new whole name) who is not a living family
    member that name as the Virtual Villagers patcher's renames do for anyone but the living (src/vv_last_names.py
    plan_renames, dead=False; the owner's answer to Q59, "Match VV"): in the Family History log, every line naming them
    with their looks, and a line naming them by name alone when only they have that name -- never a Death or Left Home
    record (LOGS_ONLY_SKIP); and in the save, the father's or mother's name in each living child's record at home, and
    the father a living mother at home is expecting by, that names them by name and looks (parents_at_home; a long
    name's short form, its whole name in the Names file), with the data files re-matched to the save's new bytes. Their
    own records, the save's older copies and every other file are left as they are.

    As give_last_names: refused while the game runs; the save folder backed up first ("(before last names)"); every
    file written through a temporary file and read back; any failure puts every changed file back (LastNamesError); one
    "Last names given" record, with an "In the save" line per field changed, How ``save_how`` when the save changed,
    else ``how``. A rename that changes no line and no field changes nothing (an empty Result). ``backup``: as
    give_last_names' (the Repair's own backup, used instead of a new one)."""
    import vf1_history_notes as notes
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise LastNamesError(str(exc)) from exc
    book = vf1_names.Book(folder)

    def whole(stored: str) -> str:
        return book.full(slot, stored)
    wanted: dict[tuple, str] = {}
    for key, new in renames.items():
        new = " ".join(words(new))
        if new == key[0]:
            continue
        problem = name_problem(new)
        if problem:
            raise LastNamesError(f"{new}: {problem}")
        wanted[key] = new
    # a line naming someone by name alone is theirs only when nobody else has the name (the living, the log's looks)
    seen: dict[str, set] = {}
    for m in family_members(folder, slot):
        seen.setdefault(m.name, set()).add((str(m.head), str(m.body)))
    for name, head, body, _sex in wanted:
        seen.setdefault(name, set()).add((str(head), str(body)))
    texts = []
    for path in _history_files(folder, slot):
        data = lp.long_path(path).read_bytes()
        text = vf1_text.decode_lines(data)
        texts.append((path, data, text))
        lines = text.split("\n")
        for line_no, line in enumerate(lines):
            m = _FIELD.match(line)
            if m:
                looks = _looks_after(lines, line_no, m.group(1), own=m.group(2) == "Name")
                if "Head" in looks and "Body" in looks:
                    seen.setdefault(whole(m.group(3)), set()).add((looks["Head"], looks["Body"]))
    shared = _shared_by_anyone(folder, slot, wanted)
    unique = {key[0]: new for key, new in wanted.items()
              if len(seen.get(key[0], set())) <= 1 and key[:3] not in shared}
    # the save: the parent's name in each living child's record at home, stored as every family member's name is
    # (vf1_names: a name longer than ROOM as its short form, the whole name in the Names file)
    taken = book.taken()
    stored: dict[tuple, str] = {}
    entries: dict[tuple, vf1_names.Entry] = {}
    for key, new in wanted.items():
        short = vf1_names.short_form(new, ROOM, taken)
        taken[short] = new
        if short != new:
            entries[key] = vf1_names.Entry(short, ROOM, new)
        stored[key] = short
    changes = []
    parents: dict[tuple, list[tuple[str, str]]] = {}
    names_entries: list = []
    save_file = rename.save_path(folder, slot)
    try:
        data = lp.long_path(save_file).read_bytes()
    except FileNotFoundError:
        data = None
    if data is not None:
        try:
            updated, parents = parents_at_home(data, stored, whole, shared)
        except save_format.SaveFormatError:
            raise LastNamesError(T("last_names.save_unreadable", "{file} could not be read, so nothing was changed.",
                                   file=save_file.name)) from None
        if updated != data:
            changes.append(rename.FileChange(save_file, data, updated))
            # the data files that name the save's hash and size (vf1kids, vf1revive, ...) follow its new bytes
            for path, before, after in gen.children_rekeys(folder, slot, [(data, updated)]):
                changes.append(rename.FileChange(path, before, after))
            names_entries = [entries[key] for key in parents if key in entries]
    for path, data, text in texts:
        updated = rename_log(text, wanted, whole, unique, skip=LOGS_ONLY_SKIP, shared=shared)
        if updated != text:
            changes.append(rename.FileChange(path, data, updated.encode("utf-8")))
    if not changes:
        return Result(folder, slot, {}, None, [])
    # as give_last_names: every file to be written (the save, the data files re-matched to it, the Names file of a
    # long name) is looked at before the backup, and one with a link on its way changes nothing (link_refusal)
    link = lp.link_in_the_way(folder, [c.path for c in changes]
                              + ([vf1_names.names_path(folder, slot)] if names_entries else []))
    if link is not None:
        raise LastNamesError(save_backup.link_refusal(link))
    when = now or datetime.now()
    if backup is None:
        backup = _back_up(folder, when)
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise LastNamesError(str(exc)) from exc
    done = []
    names_path = vf1_names.names_path(folder, slot)
    names_before = lp.long_path(names_path).read_bytes() if lp.long_path(names_path).exists() else None
    try:
        if names_entries:                       # the whole name of a long name first, as give_last_names does
            vf1_names.write(names_path, vf1_names.read(names_path) + names_entries)
        for change in changes:
            if lp.long_path(change.path).read_bytes() != change.original:
                raise LastNamesError(T("last_names.changed_meanwhile", "{file} changed while the last names were "
                                       "being given.", file=change.path.name))
            done.append(change)
            rename._write_atomically(change.path, change.updated)
    except (OSError, LastNamesError, rename.RenameError) as exc:
        problems = rename._restore(done, [])
        try:
            if names_before is None:
                lp.long_path(names_path).unlink(missing_ok=True)
            elif lp.long_path(names_path).read_bytes() != names_before:
                rename._write_atomically(names_path, names_before)
        except (OSError, rename.RenameError) as undo:
            problems.append(f"{names_path.name}: {undo}")
        where = T("last_names.backup_is_in", " Your backup is in {backup}.", backup=backup.backup_folder)
        if problems:
            raise LastNamesError(T("last_names.failed_not_put_back", "Giving the last names failed ({error}) and "
                                   "these files could not be put back: {files}.", error=exc,
                                   files="; ".join(problems)) + where) from exc
        raise LastNamesError(T("last_names.failed_put_back", "Giving the last names failed ({error}); every file "
                               "was put back as it was.", error=exc) + where) from exc
    kind, lines = history_record_lines(wanted, {}, Record(), Record(), save_how if parents and save_how else how,
                                       {key: [f"In the save: {parent_field_line(child, relation)}"
                                              for child, relation in fields] for key, fields in parents.items()})
    if kind is not None:
        try:
            notes.append(folder, slot, kind, lines, when, notes.save_generation(folder, slot))
        except OSError:
            pass            # the names are given; a log the patcher cannot write is left as it is
    changed = [c.path for c in changes] + ([names_path] if names_entries else [])
    return Result(folder, slot, dict(wanted), backup, changed, parents)


def history_record_lines(renamed: dict[tuple, str], members: dict[tuple, Member], before: Record,
                         after: Record, how: str | None = None,
                         more: dict[tuple, list[str]] | None = None) -> tuple[str | None, list[str]]:
    """The Family History record of one use of the Last Names window (the owner, 2026-12-06: "everything is important
    and must be logged"): "Last names given" when anyone was renamed, else "Last name rules changed" when a rule
    changed, else (None, []). One "Family member" per person (their new name; "Old name", an own rule's change, and
    their sex, head and body one step in; ``more``: further lines of a person by their key before the rename, such as
    "In the save: ..."), then the family's rule when it changed, the names now read as one first name (or no longer),
    then "How: Last Names window"."""
    import vf1_history_notes as notes
    people: dict[tuple, tuple[tuple, list[str]]] = {}         # new key -> (key before, lines one step in)
    for key, new in renamed.items():
        people[(new, key[1], key[2], key[3])] = (key, [f"Old name: {key[0]}"] + list((more or {}).get(key, [])))
    old_own = {(renamed.get(k, k[0]), k[1], k[2], k[3]): r for k, r in before.own.items()}
    for key in list(old_own) + [k for k in after.own if k not in old_own]:
        was, now = old_own.get(key, ""), after.own.get(key, "")
        if was != now:
            people.setdefault(key, (key, []))[1].extend([f"Old own rule: {OWN_RULES.get(was, was)}",
                                                         f"New own rule: {OWN_RULES.get(now, now)}"])
    lines: list[str] = []
    for (name, head, body, sex), (old_key, extra) in people.items():
        member = members.get(old_key)
        lines += notes.person_lines("Family member", name, sex, head, body,
                                    extra + ([f"Age: {member.years}"] if member is not None else []))
    if before.family_rule != after.family_rule:
        lines += [f"  Old family rule: {FAMILY_RULES[before.family_rule]}",
                  f"  New family rule: {FAMILY_RULES[after.family_rule]}"]
    lines += [f"  One first name: {name}" for name in sorted(after.whole - before.whole)]
    lines += [f"  A first and a last name: {name}" for name in sorted(before.whole - after.whole)]
    if not lines:
        return None, []
    lines.append(f"  How: {how or 'Last Names window'}")
    return ("Last names given" if renamed else "Last name rules changed"), lines
