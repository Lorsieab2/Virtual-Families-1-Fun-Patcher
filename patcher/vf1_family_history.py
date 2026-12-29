"""The Family History log, when the Family History Log patch wrote one: every family event, which the save forgets
and the Family Tree Maker needs (docs/FAMILY_HISTORY.md; native/vf1logs/vf1logs.cpp writes every record read here,
Rename Family its "Family Renamed" record, Copy Player Slot its "Family Copied" record and Move Player Slot its
"Family Moved" record).  Optional: the tree works from the save alone when there is no log,
and then says what is not known.  Only read.

    <save folder>\\Virtual Families 1 Patcher\\Save <N>\\Logs\\Family History\\Family History <k>.txt

Each record is the Virtual Villagers patcher's layout: a heading "[YYYY-MM-DD HH:MM:SS] <Kind> <n>" (or
"[backfilled, no date] Family Tree <g>" for what the save's Family Tree held when the log began), then
"  Label: value" lines, a family member's own lines one step further in ("    Sex: Female"), then a blank line.
The kinds: Conception, Birth, Death, Marriage, Divorce, Arrived, Left Home, Generation, New Generation, Random
Event (an "Email Event" or a "Popup Event"), Roll the Dice, Pick an Event, Evict Family, Start Over, Family Renamed, Family Copied, Family Tree,
Revived (Revive a Family Member: a Death record is never rewritten; the person is alive again in the save), Daily
changes (a family member's everyday health and sickness changes, one record a game day), Appearance
changed (Skin Tones' Change Appearance: "Old skin tone" / "New skin tone"; Change sex and Reset to original: "Old sex" /
"New sex"; Gender presentation: "Old gender presentation" / "New gender presentation"), and the patcher's own tools' records
(vf1_history_notes: Last names given, Last name rules changed, Repaired, Backup restored, Game speed changed; and
Repair Saves & Logs' "[backfilled, no date] Renamed <n>", vf1_retro_renames), kept as entries.
Only the records after the last Evict Family belong to the family in the save.
A family member whose sex changed (vf1_sex_changes: the slot's Sex Changes file, or an "Appearance changed" record's
Old sex / New sex) is the same person whichever sex a record shows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import vf1_genealogy as gen
import vf1_long_paths as lp
import vf1_save_layout as layout
import vf1_sex_changes as sexes
import vf1_text

_HEADING = re.compile(r"^\[(?P<when>[^\]]*)\] (?P<kind>.+) (?P<n>\d+)$")
_FIELD = re.compile(r"^(?P<indent> +)(?P<label>[^:]+): ?(?P<value>.*)$")
_EARLIER = re.compile(r"^(.+?)(?: \((died|divorced)\))?$")
SOURCE = "The Family History log (the Family History Log patch)."
EVENT_KINDS = ("Email Event", "Popup Event")


@dataclass
class Entry:
    """One record: its kind, number, time ("backfilled, no date" for the backfill) and its lines."""
    kind: str
    number: int
    when: str
    fields: list[tuple[str, str, dict]] = field(default_factory=list)   # (label, value, the lines under it)

    def get(self, label: str, default: str | None = None) -> str | None:
        return next((v for lab, v, _sub in self.fields if lab == label), default)

    def sub(self, label: str) -> dict:
        return next((s for lab, _v, s in self.fields if lab == label), {})

    @property
    def backfilled(self) -> bool:
        return self.when.startswith("backfilled")

    def generation(self) -> int | None:
        g = self.get("Generation")
        return int(g) if g and g.isdigit() else None


@dataclass
class Marriage:
    again: bool
    head: str
    head_sex: str
    spouse: str
    spouse_sex: str
    spouse_years: int | None
    generation: int
    earlier: str | None
    earlier_how: str | None              # "died", "divorced" or None
    backfilled: bool
    spouse_head: str = ""               # the look they married in with
    spouse_body: str = ""
    head_head: str = ""                 # the look of the one they married, then
    head_body: str = ""


@dataclass
class Birth:
    mother: str
    father: str | None                  # None: "(unknown)"
    generation: int
    babies: list[tuple[str, str]]       # (name, sex), born together
    size: int = 1                       # 1, 2 twins, 3 triplets ("Born as")
    backfilled: bool = False            # recorded afterwards (Repair Saves & Logs): the father is never known


@dataclass
class Event:
    kind: str                           # "Email Event" or "Popup Event"
    title: str                          # as the player saw it
    choice: str | None
    when: str


@dataclass
class History:
    entries: list[Entry] = field(default_factory=list)
    marriages: list[Marriage] = field(default_factory=list)
    divorces: list[tuple] = field(default_factory=list)    # (spouse, sex, years, from, generation)
    deaths: list[tuple] = field(default_factory=list)      # (name, sex, years, role, generation, cause)
    births: list[Birth] = field(default_factory=list)
    joined: list[tuple] = field(default_factory=list)      # (name, sex, years, how, parents, generation)
    left: list[tuple] = field(default_factory=list)        # (name, sex, years, what happened, generation)
    heirs: list[tuple] = field(default_factory=list)       # (name, sex, years, how, generation)
    events: list[Event] = field(default_factory=list)
    # Who a Death (a parent's) or Divorce record names: (name, sex, generation) -> each look there, (head, body)
    last_looks: dict[tuple[str, str, int], list[tuple]] = field(default_factory=dict)
    renames: list[tuple[str, str]] = field(default_factory=list)
    # Appearance changed: (name, sex, old skin tone, new skin tone, generation)
    appearances: list[tuple[str, str, str, str, int]] = field(default_factory=list)
    # Gender presentation changed: (name, old, new, generation), "Own look" / "Other sex's look"
    presentations: list[tuple[str, str, str, int]] = field(default_factory=list)
    sex_changed: set[str] = field(default_factory=set)     # names whose sex changed (vf1_sex_changes)
    backfilled: bool = False                               # the log began after the family did
    evictions: int = 0
    files: list[Path] = field(default_factory=list)


HISTORY_FILE = re.compile(r"^(?:Family )?History (\d+)\.txt$", re.IGNORECASE)     # the long name, or the short one


def history_path(folder: Path, slot: int, number: int) -> Path:
    """The slot's Family History file ``number``, where the router says it is (vf1_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Logs", "Family History", f"Family History {number}.txt")


def history_folder(folder: Path, slot: int) -> Path:
    """The folder of the slot's first Family History file (vf1_save_layout: "Patcher\\Save <N>\\Logs", or the longer
    "Virtual Families 1 Patcher\\Save <N>\\Logs\\Family History")."""
    return history_path(folder, slot, 1).parent


def history_folders(folder: Path, slot: int) -> list[Path]:
    """Every folder the slot's Family History files may be in, the longer one first (one, until the save folder uses
    the short names)."""
    names = (("Logs", "Family History"), ("Logs",))
    return [root.joinpath(*parts) for root, parts in zip(layout.slot_roots(folder, slot), names)
            if not layout.is_short(root.relative_to(folder)) or layout.in_use(folder)]


def link_to(folder: Path, path: Path) -> Path | None:
    """The first link (a junction or a symbolic link: vf1_long_paths.is_link) on the way from the save folder
    ``folder`` down to ``path``, ``path`` itself included; None when there is none, or ``path`` is not in ``folder``.
    A log reached through one is outside the save folder, or another file than it looks."""
    try:
        relative = Path(path).relative_to(Path(folder))
    except ValueError:
        return None
    return lp.link_on_the_way(Path(folder), relative)


def links(folder: Path, slot: int) -> list[Path]:
    """The links no log edit of the slot ever goes through (the Virtual Villagers patcher's rule, its #1039): a link
    on the way from the save folder down to the Family History folder (that folder itself included), else each Family
    History file that is itself one. Nothing in the place a link names is read, and no record is written or added
    through one; the Run Log names each (vf1_patcher_gui._log_history_links)."""
    found: list[Path] = []
    for base in history_folders(folder, slot):
        link = link_to(folder, base)
        if link is not None:
            return [link]
        try:
            found += sorted(p for p in lp.iterdir(base) if HISTORY_FILE.match(p.name) and lp.is_link(p))
        except OSError:
            continue
    return found


def files(folder: Path, slot: int) -> list[Path]:
    """The slot's Family History files, oldest first (Family History 1.txt, 2.txt ... up to the first number missing),
    never one reached through a link (links): a link on the way to the folder leaves every file out, and a file that
    is one is left out, so no tool reads it or edits it."""
    bases = history_folders(folder, slot)
    if any(link_to(folder, base) is not None for base in bases):
        return []
    out, k = [], 1
    while True:
        path = history_path(folder, slot, k)
        if not is_link_number(folder, slot, k):
            if not lp.long_path(path).is_file():
                return out
            out.append(path)
        k += 1


def is_link_number(folder: Path, slot: int, number: int) -> bool:
    """Whether the slot's Family History file ``number`` is itself a link, in any of its places."""
    long, *shorter = history_folders(folder, slot)
    return lp.is_link(long / f"Family History {number}.txt") or any(
        lp.is_link(base / f"History {number}.txt") for base in shorter)


def every_file(folder: Path, slot: int) -> list[Path]:
    """Every Family History file of the slot, numbers missing or not, by name; never one reached through a link
    (links), as files."""
    out: dict[int, Path] = {}
    for base in history_folders(folder, slot):
        if link_to(folder, base) is not None:
            return []
        try:
            entries = list(lp.iterdir(base))
        except OSError:
            continue
        for p in entries:
            match = HISTORY_FILE.match(p.name)
            if match and not lp.is_link(p) and lp.long_path(p).is_file():
                number = int(match.group(1))
                routed = history_path(folder, slot, number)     # one number in both folders: the one that is read
                out[number] = routed if number in out else p
    return sorted(out.values())


def appendable(folder: Path, slot: int) -> list[Path]:
    """files, for a tool that adds a record at the end of the newest file, numbered after every earlier one: none (no
    record is added) when the log has a link on its way (links), so a record is never written through one, never goes
    into an older file in place of the newest, and is never numbered without the records behind the link."""
    return [] if links(folder, slot) else files(folder, slot)


def _years(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() else None


def _look(head: str | None, body: str | None) -> tuple[int, int] | None:
    """(head, body) from a record's own words; None when it has not both."""
    try:
        return int(head or ""), int(body or "")
    except ValueError:
        return None


def entries(text: str) -> list[Entry]:
    """Every record of a file, in order."""
    out: list[Entry] = []
    top: dict | None = None
    for line in text.replace("\r\n", "\n").split("\n"):
        h = _HEADING.match(line)
        if h:
            out.append(Entry(h.group("kind"), int(h.group("n")), h.group("when")))
            top = None
            continue
        f = _FIELD.match(line)
        if not f or not out:
            continue
        if len(f.group("indent")) == 2:
            top = {}
            out[-1].fields.append((f.group("label"), f.group("value"), top))
        elif top is not None and f.group("label") not in top:
            top[f.group("label")] = f.group("value")
    return out


def parse(text: str, history: History | None = None) -> History:
    h = history or History()
    for e in entries(text):
        _take(h, e)
    return h


def _take(h: History, e: Entry) -> None:
    if e.kind == "Evict Family":
        # Another family follows: what came before is not this family's.
        files_read, evictions = h.files, h.evictions + 1
        h.__init__()
        h.files, h.evictions = files_read, evictions
        return
    h.entries.append(e)
    g = e.generation() or 0
    if e.backfilled:
        h.backfilled = True
    if e.kind == "Marriage":
        earlier = _EARLIER.match(e.get("Earlier spouse") or "")
        h.marriages.append(Marriage(e.get("Remarried") == "yes", e.get("Family member", ""),
                                    e.sub("Family member").get("Sex", ""), e.get("Married", ""),
                                    e.sub("Married").get("Sex", ""), _years(e.sub("Married").get("Age")), g,
                                    earlier.group(1) if earlier and earlier.group(1) else None,
                                    earlier.group(2) if earlier else None, e.backfilled,
                                    e.sub("Married").get("Head", ""), e.sub("Married").get("Body", ""),
                                    e.sub("Family member").get("Head", ""), e.sub("Family member").get("Body", "")))
    elif e.kind == "Family Tree":                           # the backfill: the couple the save's tree held
        if e.get("Parent") and e.get("Parent (married in)"):
            h.marriages.append(Marriage(False, e.get("Parent"), e.sub("Parent").get("Sex", ""),
                                        e.get("Parent (married in)"), e.sub("Parent (married in)").get("Sex", ""),
                                        None, g, None, None, True,
                                        e.sub("Parent (married in)").get("Head", ""),
                                        e.sub("Parent (married in)").get("Body", ""),
                                        e.sub("Parent").get("Head", ""), e.sub("Parent").get("Body", "")))
    elif e.kind == "Divorce":
        d = e.sub("Divorced")
        h.divorces.append((e.get("Divorced", ""), d.get("Sex", ""), _years(d.get("Age")), e.get("Family member", ""), g))
        h.last_looks.setdefault((e.get("Divorced", ""), d.get("Sex", ""), g), []).append(
            _look(d.get("Head"), d.get("Body")))
    elif e.kind == "Death":
        h.deaths.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age at death")), e.get("Family role", ""), g,
                         e.get("Cause of death", "")))
        if e.get("Family role", "").startswith("Parent"):       # a child of the same name is somebody else
            h.last_looks.setdefault((e.get("Name", ""), e.get("Sex", ""), g), []).append(
                _look(e.get("Head"), e.get("Body")))
    elif e.kind == "Birth":
        father = e.get("Father")
        father = None if father in (None, "(unknown)") else father
        baby = (e.get("Child", ""), e.sub("Child").get("Sex", ""))
        size = {"Twin": 2, "Triplet": 3}.get(e.get("Born as", ""), 1)
        last = h.births[-1] if h.births else None
        if size > 1 and last and last.size == size and last.mother == e.get("Mother") and last.father == father \
                and len(last.babies) < size:
            last.babies.append(baby)
        else:
            h.births.append(Birth(e.get("Mother", ""), father, g, [baby], size, e.backfilled))
    elif e.kind == "Arrived":
        parents = [v for k, v in e.sub("Parents").items() if k in ("Mother", "Father")]
        # one recorded afterwards has no date: it goes first, so what the log dated (a Revived since) stands
        h.joined.insert(0 if e.backfilled else len(h.joined),
                        (e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age at arrival")),
                         e.get("How", ""), parents, g))
    elif e.kind == "Left Home":
        h.left.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age")), e.get("What happened", ""), g))
    elif e.kind in ("Generation", "New Generation"):
        h.heirs.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age")), e.get("How", ""), g))
    elif e.kind == "Random Event":
        for label, value, _sub in e.fields:
            if label in EVENT_KINDS:
                h.events.append(Event(label, value, e.get("Choice"), e.when))
    elif e.kind in ("Family Renamed", "Family Copied"):     # a copy is a new name for the same family
        h.renames.append((e.get("Old name", ""), e.get("New name", "")))
    elif e.kind == "Appearance changed":                 # Skin Tones: Change Appearance, or the Skin Tones window
        h.appearances.append((e.get("Name", ""), e.get("Sex", ""), e.get("Old skin tone", ""),
                              e.get("New skin tone", ""), g))
        h.sex_changed |= sexes.history_names([e])            # Change sex / Reset to original: Old sex, New sex
        if e.get("Old gender presentation") is not None and e.get("New gender presentation") is not None:
            h.presentations.append((e.get("Name", ""), e.get("Old gender presentation", ""),
                                    e.get("New gender presentation", ""), g))


def _whole_names(folder: Path, slot: int):
    """A log written before its names were whole (One character limit for every name box: the save keeps a longer
    name's short form, vf1logs writes the whole name since): each short form that is a whole field value (after
    ": " or ", ", before the line's end, " (" or ",") read as the whole name the slot's Names file keeps."""
    import re
    import vf1_names
    book = vf1_names.Book(folder)
    entries: dict[str, str] = {}
    for s in [slot] + [k for k in range(1, 6) if k != slot]:      # the slot's own first
        for e in book.slots[s]:
            entries.setdefault(e.short, e.full)
    if not entries:
        return lambda text: text
    alternatives = "|".join(re.escape(s) for s in sorted(entries, key=len, reverse=True))
    pattern = re.compile(rf"(?m)(?<=: |, )({alternatives})(?=\r?$| \(|,)")
    return lambda text: pattern.sub(lambda m: entries[m.group(1)], text)


def read(folder: Path, slot: int) -> History | None:
    paths = files(folder, slot)
    if not paths:
        return None
    h = History()
    whole = _whole_names(folder, slot)
    for path in paths:
        try:
            parse(whole(vf1_text.decode_lines(lp.long_path(path).read_bytes())), h)
        except OSError:
            continue
        h.files.append(path)
    h.sex_changed |= sex_changed_names(folder, slot)
    return h


def sex_changed_names(folder: Path, slot: int) -> set[str]:
    """The names in the slot's Sex Changes file, each as its whole name too (the file keeps the name the save
    stores; the log and the tree use the whole name the slot's Names file keeps)."""
    import vf1_names
    stored = sexes.changed_names(folder, slot)
    if not stored:
        return set()
    book = vf1_names.Book(folder)
    return stored | {book.full(slot, n) for n in stored}


def _row(p: gen.Person) -> int | None:
    m = re.match(r"g(\d+)\.", p.seat or "")
    return int(m.group(1)) if m else None


def _one(people: dict, name: str, sex: str | None = None, pred=lambda p: True,
         generation: int | None = None, changed=frozenset()) -> gen.Person | None:
    """The one family member with this name (and sex) the predicate allows; narrowed to a generation's seats when
    more than one has the name.  None when it is nobody, or still more than one (never a guess).  A name in
    `changed` (vf1_sex_changes) is that person whichever sex the record shows."""
    hits = [p for p in people.values()
            if p.name == name and (not sex or sexes.same_villager_sex(name, p.sex, sex, changed)) and pred(p)]
    if len(hits) > 1 and generation is not None:
        hits = [p for p in hits if _row(p) == generation]
    return hits[0] if len(hits) == 1 else None


def _drop(p: gen.Person, *starts: str) -> None:
    p.unknowns = [u for u in p.unknowns if not u.startswith(starts)]


def event_of(text: str) -> str:
    """"Popup Event: The Little Visitor" out of "Adopted (Popup Event: The Little Visitor)" or "Left home with The
    Talent Scout (Popup Event)"; "" when the text names no Random Event."""
    m = re.search(r"\((Email Event|Popup Event): (.+)\)$", text)
    if m:
        return f"{m.group(1)}: {m.group(2)}"
    m = re.match(r"^Left home with (.+) \((Email Event|Popup Event)\)$", text)
    return f"{m.group(2)}: {m.group(1)}" if m else ""


def apply(village: gen.Village, h: History) -> None:
    """Fill in from the log what the save cannot show: spouses who left or died before any child, a founder who died
    before any child (the game puts the spouse in their place), the order of
    each head's marriages (Husband 1, Wife 2...), divorces, causes and ages at death, the parents named at each
    birth, twins and triplets, how each member joined or left (the Random Event that brought them in or took them
    away).  A name the log gives that matches nobody, or more than one member, is left alone (never a guess)."""
    people = village.people
    lost = 0

    def one(name: str, sex: str | None = None, pred=lambda p: True, generation: int | None = None):
        return _one(people, name, sex, pred, generation, h.sex_changed)

    def add_logged(name: str, sex: str, g: int, look: tuple | None) -> gen.Person:
        """Someone only the log knows, as they looked last: in their one Death or Divorce record of that generation,
        else in ``look`` (their marriage's)."""
        last = h.last_looks.get((name, sex, g)) or []
        look = (last[0] if len(last) == 1 else None) or look
        pid = max(people, default=-1) + 1
        q = people[pid] = gen.Person(pid, name, *(look or (None, None)), sex=sex or None, logged_look=look is not None)
        q.sources.append(SOURCE)
        return q

    def add_spouse(name: str, sex: str, g: int, partner: str, look: tuple | None) -> gen.Person:
        nonlocal lost
        lost += 1
        order = max((p.birth_record or 0 for p in people.values()), default=0) + 1
        q = add_logged(name, sex, g, look)
        q.arrived, q.how, q.event = True, "Married in", "Married in"
        q.alive, q.gone = False, "left"
        q.seat = f"g{g}.p2#log{lost}"
        q.birth_record = order
        q.unknowns.append(f"Married {partner} (generation {g}); the save no longer holds them (it keeps no earlier "
                          + ("spouse); their looks are the Family History log's." if q.logged_look
                             else "spouse), so their looks are not known."))
        return q

    def add_founder(w: Marriage) -> gen.Person | None:
        """The parent 1 a marriage names, who died with no children: ReportDeath copies parent 2 over them (the save
        shows somebody who married in there), so only the log still has them. Only with their own Death record as a
        parent of that generation, and when nobody has their name; else nobody (never a guess)."""
        g = w.generation
        if not any(p.seat == f"g{g}.p1" and p.how == "Married in" for p in people.values()) \
                or any(p.name == w.head for p in people.values()) \
                or sum(1 for name, sex, _y, role, at, _c in h.deaths
                       if (name, sex, role, at) == (w.head, w.head_sex, "Parent", g)) != 1:
            return None
        order = min((p.birth_record for p in people.values() if p.birth_record is not None), default=0) - 1
        q = add_logged(w.head, w.head_sex, g, _look(w.head_head, w.head_body))
        q.how = "Founder" if g == 1 else ""
        q.alive, q.gone = False, "died"
        q.seat = f"g{g}.p1#log"
        q.birth_record = order
        q.unknowns.append("The save no longer holds them: they died with no children, and the game's Family Tree put "
                          "the one they married in their place.")
        return q

    def spouse_of(name: str, sex: str | None, g: int, partner: str, look: str = "", body: str = "") -> gen.Person:
        p = one(name, sex, lambda q: not q.upcoming, generation=g)
        if p is None and look:                  # a child of theirs has the same name: the one who married in, when the
            p = one(name, sex, lambda q: not q.upcoming and q.seat == f"g{g}.p2" and str(q.head) == look.strip(),
                    generation=g)               # record has their look (else it can be an earlier spouse's)
        return p if p is not None else add_spouse(name, sex or "", g, partner, _look(look, body))

    # Marriages: who married in, the earlier spouses the save no longer holds, and each head's order of marriages.
    order: dict[tuple[int, str], list] = {}
    for w in h.marriages:
        spouse = spouse_of(w.spouse, w.spouse_sex, w.generation, w.head, w.spouse_head, w.spouse_body)
        head = one(w.head, w.head_sex or None, lambda q: not q.upcoming, generation=w.generation) or add_founder(w)
        if head is not None and head.id != spouse.id:
            spouse.partner = head.id
            if head.seat == f"g{w.generation}.p1#log" and spouse.seat == f"g{w.generation}.p1":
                _drop(spouse, "Married in: the one they married")       # the log names who that was
        spouse.sources.append(f"Married {w.head} (generation {w.generation})"
                              + ("" if w.backfilled else ", Family History log") + ".")
        if w.again:
            if head is not None:
                head.remarried = True
            if w.earlier:
                spouse.sources.append(f"Remarried: {w.head} was married to {w.earlier} before"
                                      + (f" ({w.earlier_how})." if w.earlier_how else "."))
        order.setdefault((w.generation, w.head), []).append((spouse, w.backfilled))
    for spouses in order.values():
        # The order is proved only when the log saw the head's first marriage itself (not a backfill).
        if spouses and not spouses[0][1]:
            for k, (s, _b) in enumerate(spouses, 1):
                s.spouse_number = k

    # Divorces (the patcher's Divorce Spouse).
    for name, sex, years, partner, g in h.divorces:
        p = spouse_of(name, sex, g, partner)
        p.alive, p.gone, p.event, p.divorced = False, "left", "Divorce Spouse", True
        if years is not None:
            p.age = years * gen.UNITS_PER_YEAR
        _drop(p, "Not in the house now", "No longer in the save")
        p.unknowns = [u for u in p.unknowns if "Divorce" not in u]
        # "(none)": the other parent had died (a widowed spouse divorced); "(unknown)": no record of them.
        whom = f"Divorced from {partner}" if partner not in ("", "(none)", "(unknown)") else "Divorced"
        p.unknowns.append(f"{whom} (the patcher's Divorce Spouse): left the family at {years}"
                          if years is not None else f"{whom} (the patcher's Divorce Spouse).")
        p.sources.append(SOURCE)

    # Deaths, with the game's own cause.
    for name, sex, years, _role, g, cause in h.deaths:
        p = one(name, sex, lambda q: not q.alive and not q.upcoming, generation=g)
        if p is None:
            continue
        p.alive, p.gone = False, "died"
        if cause:
            p.cause = cause
        if years is not None:
            p.age = years * gen.UNITS_PER_YEAR
        _drop(p, "Not in the house now", "No longer in")
        p.sources.append(SOURCE)

    # Births: the parents named at each one (an earlier spouse's children too), and twins and triplets.
    litter = max((p.litter or 0 for p in people.values()), default=0)
    for b in h.births:
        in_gen = lambda q, g=b.generation: (_row(q) == g and ".c" not in q.seat) or not q.seat  # noqa: E731
        mother = one(b.mother, None, in_gen) or one(b.mother)
        father = None
        if b.father is not None:
            father = one(b.father, None, in_gen) or one(b.father)
        kids = []
        for name, sex in b.babies:
            c = one(name, sex, lambda q: not q.upcoming and ".c" in (q.seat or "c"), generation=b.generation)
            if c is None:
                continue
            kids.append(c)
            for parent, label in ((mother, "mother"), (father, "father")):
                if parent is not None and parent.id != c.id:
                    setattr(c, label, parent.id)
            if b.father is None and not b.backfilled:
                c.unknowns.append("Father: the Family History log has the birth, but the game kept no father it "
                                  "could name.")
            c.sources.append(SOURCE)
        if len(b.babies) > 1 and kids:
            litter += 1
            for c in kids:
                c.litter = litter

    # Who joined: the patcher's Spawn Child and Adopt Outside Child, and the Random Events' children.
    for name, sex, _years, how, _parents, _g in h.joined:
        p = one(name, sex, lambda q: not q.upcoming)
        if p is None:
            continue
        title = event_of(how)
        if how.startswith("Adopted"):
            p.adopted, p.arrived, p.how = True, True, "Adopted"
            p.event = title or (how[len("Adopted ("):-1] if how.startswith("Adopted (") else "Adopted")
        else:
            p.how = p.event = how
        p.event_title = title or p.event_title
        if how != "Adopted":                    # recorded afterwards: which event it was is still not known
            _drop(p, "Adopted:")
        p.sources.append(SOURCE)

    # Who left home, and how.
    for name, sex, _years, what, _g in h.left:
        p = one(name, sex, lambda q: not q.upcoming)
        if p is None:
            continue
        p.left_how = what
        p.event_title = event_of(what) or p.event_title
        p.sources.append(f"{what} (Family History log).")

    # Each generation's start: Adopt New Person brings an adult in.
    for name, sex, _years, how, _g in h.heirs:
        p = one(name, sex, lambda q: not q.upcoming)
        if p is not None and how == "Adopt New Person":
            p.arrived, p.how, p.event = True, "Adopt New Person", "Adopt New Person"

    village.history_events = [f"{e.when}: {e.kind}: {e.title}" for e in h.events]
    village.notes = [n for n in village.notes if not n.startswith("The save keeps no history")]
    village.notes.append("Filled in from the Family History log: marriages and divorces, deaths with their causes, "
                         "births (twins and triplets), who joined and left and the Random Events since the log began.")
    if h.backfilled:
        village.notes.append("The log began after the family did: what happened before it (the records marked "
                             "\"backfilled, no date\") is only what the save's Family Tree held then, so earlier "
                             "spouses, twins and causes of death from that time are not known.")
    village.sources.extend(str(p) for p in h.files)
