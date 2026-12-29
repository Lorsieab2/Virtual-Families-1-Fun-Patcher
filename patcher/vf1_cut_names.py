"""Names the original game's Details screen cut short, matched to the whole names the Family History log keeps
(Repair Saves & Logs' "Restore names the Details screen cut short").

A port of the Virtual Villagers Fun Patcher's src/vv_cut_names.py. The stock game's Details screen cut a family member's
name for good just by being opened (native/vf1fun/details_names.inc, VERIFIED by tests/test_details_names.py running the
game's own code): its name box is 105 pixels wide in SegoeUiBold18, its draw deletes bytes from the end of the name
until it fits, and the screen copies the box back into the member with GetText(.., 0x13), which keeps 18 bytes. So
"Bartholomew Christopher" became "Bartholomew", "Mmmmmmmmm Wwwwwwww" became "Mmmmmmm", and a 24-byte name from Spawn
Child or Adopt Outside Child lost all but 18. Full Names on the Details Screen stops new cuts; this puts back the names
cut before it was on. The cut name went into the save, and so into every record written after it.

A living family member's name is the cut of a LONGER whole name the Family History log records, when everything that
can be compared agrees (the Virtual Villagers patcher's rules, for Virtual Families 1's records):

  * the save's name is exactly what the stock screen leaves of that whole name (``details_cut``: the start that fits
    the 105-pixel box, at most 18 bytes), so a name the player shortened on purpose ("Chapa Wanjiko" -> "Chapa") is
    never "restored";
  * the same head and body, and the same sex where the log says one (either sex for a name a Change sex record names);
  * the whole name is not dead (a Death record with no later Revived record), and no other living family member has it;
  * the whole name is one the Names file can keep (vf1_names.name_problem).

The Family History log keeps no likes or dislikes in its person records (only a "Values changed" record has them), so
they are not compared. Only the records of the family in the save count (after the last Evict Family or Start Over).
Exactly one whole name is the member's; several, or two living family members with the same cut name and looks,
decide nothing and are listed, never guessed.

Check Saves & Logs lists what it finds; Repair Saves & Logs restores the whole names, ticked when found, in the save and
its older copies, every data file (the Up to 28 Children, Revive, Skin Tones and Time Skip files re-matched to the new
save), the Family History log, the Family Tree Maker's files, the Names file and the Last Names file
(vf1_last_names.plan_everyone), with Repair's own safety: the game closed, the save folder backed up first ("Backup
<date> (before repair)"), every file written through a temporary file and read back, every file put back if anything
fails, and one "Repaired" record in the Family History log. Only reads here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import vf1_family_history as history
import vf1_last_names as ln
import vf1_long_paths as lp
import vf1_names
import vf1_text
from vf1_window_text import E, T, W

KIND_ID = "cut_names"
LABEL = W("log_tools.kind.cut_names", "Restore names the Details screen cut short")

DETAILS_BOX = 105          # the stock name box: 21 spaces of SegoeUiBold18 (0x44A69E), 76..181 (details_names.inc)
DETAILS_ROOM = 18          # GetText(.., 0x13) keeps 18 bytes (0x44BCE1, 0x44BDDE)
# SegoeUiBold18's box widths for " " to "~" (the vanilla exe's glyph table at 0x4ED538, spacing 0: ldwFont::GetWidth
# adds each byte's box width; vf1_game_fonts reads the same table). The stock box takes no other byte: SDL_TEXTINPUT
# text longer than one byte is dropped and keys from 0x80 are refused (vf1_rename_family).
WIDTHS = dict(zip(range(0x20, 0x7F), (
    5, 5, 8, 9, 9, 14, 12, 5, 6, 6, 7, 11, 4, 6, 4, 7, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 4, 4, 11, 11, 11, 7,
    15, 11, 10, 10, 12, 9, 8, 11, 12, 5, 7, 10, 8, 15, 13, 12, 10, 12, 10, 9, 9, 12, 11, 16, 10, 10, 10, 6, 7, 6, 11, 7,
    5, 9, 10, 8, 10, 9, 6, 10, 10, 5, 5, 9, 5, 15, 10, 10, 10, 10, 6, 7, 6, 10, 9, 13, 9, 9, 8, 6, 5, 6, 11)))
SEX = {"Male": 0, "Female": 1}


def details_cut(name: str) -> str | None:
    """What the stock Details screen leaves of ``name`` (the name itself when it is not cut), or None for a name the
    stock box could not hold (a character it never takes: such a name was typed with a Unicode setting on, which
    keeps names whole)."""
    if not name or any(ord(ch) not in WIDTHS for ch in name):
        return None
    width, kept = 0, 0
    for ch in name:
        width += WIDTHS[ord(ch)]
        if width > DETAILS_BOX:
            break
        kept += 1
    return name[:min(kept, DETAILS_ROOM)]


def could_be_cut(full: str, cut: str) -> bool:
    """``cut`` is exactly what the stock Details screen leaves of the longer ``full``."""
    return len(full) > len(cut) and details_cut(full) == cut


@dataclass
class Cut:
    """A living family member whose name the Details screen cut, and the whole name the log keeps."""
    member: ln.Member
    full: str

    @property
    def key(self) -> tuple:
        return self.member.key

    def line(self, tr=T) -> str:
        """"<cut> -> <whole> (why)": the checklist's line, and with ``tr`` E the Repaired record's "Changed:" line
        (vf1_retro_renames reads it)."""
        m = self.member
        sex = tr("cut_names.female", "Female") if m.sex == 1 else tr("cut_names.male", "Male")
        return tr("cut_names.line", "{old} -> {new} ({sex}, head {head}, body {body}, age {age}: the Details screen "
                  "cut it; the Family History log keeps the whole name)", old=m.name, new=self.full, sex=sex,
                  head=m.head, body=m.body, age=m.years)


@dataclass
class Found:
    cuts: list[Cut] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)      # what is left as it is, and why (the window's words)
    log_notes: list[str] = field(default_factory=list)  # the same, in English (the logs)

    def note(self, shown: str, logged: str) -> None:
        if shown not in self.notes:
            self.notes.append(shown)
            self.log_notes.append(logged)

    @property
    def renamed(self) -> dict[tuple, str]:
        return {c.key: c.full for c in self.cuts}


def _people(e) -> list[tuple[str, int, int, str | None]]:
    """(name, head, body, sex or None) of each person a record names with their looks."""
    out = []
    rows = []
    if e.get("Name") is not None:
        rows.append((e.get("Name"), {k: e.get(k) for k in ("Head", "Body", "Sex") if e.get(k) is not None}))
    rows += [(value, sub) for _label, value, sub in e.fields if "Head" in sub and "Body" in sub]
    for name, looks in rows:
        head, body = looks.get("Head", ""), looks.get("Body", "")
        if name and head.lstrip("-").isdigit() and body.lstrip("-").isdigit():
            out.append((name, int(head), int(body), looks.get("Sex")))
    return out


def family_part(entries: list) -> list:
    """The records of the family in the save: those after the last Evict Family or Start Over."""
    start = 0
    for i, e in enumerate(entries):
        if e.kind in ("Evict Family", "Start Over"):
            start = i + 1
    return entries[start:]


def log_entries(folder: Path, slot: int) -> list:
    out = []
    for path in history.files(Path(folder), slot):
        out += history.entries(vf1_text.decode_lines(lp.long_path(path).read_bytes()))
    return out


def find(folder: Path, slot: int, entries: list | None = None) -> Found:
    """Every living family member whose name the stock Details screen cut, with the whole name the Family History log
    keeps, and what cannot be decided. Reads only."""
    folder = Path(folder)
    part = family_part(entries if entries is not None else log_entries(folder, slot))
    out = Found()
    if not part:
        return out
    book = vf1_names.Book(folder)
    members = ln.family_members(folder, slot)
    living_names = {m.name for m in members}
    sexes: dict[tuple, set[str]] = {}
    died: dict[tuple, int] = {}
    revived: dict[tuple, int] = {}
    sex_changed: set[str] = set()
    for i, e in enumerate(part):
        people = _people(e)
        for name, head, body, sex in people:
            if sex in SEX:
                sexes.setdefault((name, head, body), set()).add(sex)
            else:
                sexes.setdefault((name, head, body), set())
        if e.kind == "Death" and people:
            died[people[0][:3]] = i
        elif e.kind == "Revived" and people:
            revived[people[0][:3]] = i
        elif e.kind == "Appearance changed" and e.get("Old sex") and e.get("Old sex") != e.get("New sex"):
            sex_changed.add(e.get("Name") or "")

    def dead(full: tuple, cut: tuple) -> bool:
        """Dead, unless revived after their death (under the whole name, or the cut one)."""
        return full in died and max(revived.get(full, -1), revived.get(cut, -1)) < died[full]

    same: dict[tuple, int] = {}
    for m in members:
        same[m.key] = same.get(m.key, 0) + 1
    matched: list[tuple[ln.Member, list[str]]] = []
    for m in members:
        if book.full(slot, m.stored) != m.stored or m.name.endswith(vf1_names.MARK):
            continue                                    # a short form: its whole name is the Names file's
        sex = next((word for word, code in SEX.items() if code == m.sex), "")     # as the log writes it
        found = sorted({name for (name, head, body), seen in sexes.items()
                        if (head, body) == (m.head, m.body) and could_be_cut(name, m.name)
                        and (not seen or seen == {sex} or bool({name, m.name} & sex_changed))
                        and not dead((name, head, body), (m.name, head, body)) and name not in living_names
                        and vf1_names.name_problem(name) is None})
        if found:
            matched.append((m, found))
    for m, found in matched:
        # a man and a woman alike in all else, and a whole name the log gives no sex for: it fits them both
        alike = sum(1 for other, theirs in matched if (other.head, other.body) == (m.head, m.body)
                    and set(theirs) & set(found))
        alike = max(alike, same[m.key])
        if alike > 1:
            out.note(*(tr("cut_names.note_alike", "{count} living family members are called {name} (head {head}, "
                          "body {body}), so which of them is {whole} cannot be told; their names are left as they are",
                          count=alike, name=m.name, head=m.head, body=m.body, whole=" / ".join(found))
                       for tr in (T, E)))
            continue
        if len(found) > 1:
            out.note(*(tr("cut_names.note_several", "{name} (head {head}, body {body}) could be {whole}; the name "
                          "is left as it is", name=m.name, head=m.head, body=m.body, whole=" / ".join(found))
                       for tr in (T, E)))
            continue
        out.cuts.append(Cut(m, found[0]))
    return out
