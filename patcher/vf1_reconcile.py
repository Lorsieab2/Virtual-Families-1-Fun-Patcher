"""The always-on, read-only reconciliation of one family's save, its older copies and its Family History log (the
Virtual Villagers patcher's src/vv_reconcile.py, for Virtual Families 1).

The Virtual Villagers patcher's owner (2026-10-11), for every game the patchers serve: "THE PATCHER SHOULD ALWAYS DO A
READ-ONLY RECONCILIATION OF RECORDS, LOGS, AND FILES TO MAKE SURE ABSOLUTELY NOTHING IS LOST" and "THE PATCHER MUST BE
ABLE TO TELL APART VILLAGERS". Every family picker of this patcher runs it in the background when a family is chosen
(vf1_reconcile_view) and shows its one-line summary.

WHAT IS READ (never written). For one save slot's family:
  * the save, "Virtual Families<N>.ldw", and the game's own two older copies of it, "<N+20>" and "<N+40>" (only those
    saved before the save; one that holds another family is left out, as a note). The save now's Family Tree too;
  * the Family History log (docs/FAMILY_HISTORY.md), the family's part of it (after the last Evict Family or Start
    Over): every record that names a family member with their looks, and its departures (Death, Left Home, Divorce);
  * the Names file, for the whole names of long names (vf1_names);
  Never the patcher's Backups (the Virtual Villagers patcher's reconciliation reads only the save and the logs):
  vf1_retro_renames, whose code this reuses for renames, is asked with backups=False.

WHO IS WHO. Family members are followed by who they are, never by their record slot: sex, head, body, voice and their
parents' looks (vf1_retro_renames.identity and match: the same name and identity, else the only one of that name and
sex, no younger now). Two family members of one name are two people: each is followed by their own looks, and a Death
record explains only the one whose name and looks it gives.

WHAT IS REPORTED. Each contradiction is a QUESTION (kind "ask"), with the Virtual Villagers patcher's question id
(qid) and its choices; Repair Saves & Logs asks it, "Don't know (leave it)" chosen until the player picks another
(vf1_answered_questions). Any other answer is kept, in the slot's Log Decisions file, and the question is not asked
again: it is a note, "You answered: ...", until the player changes or clears the answer in Answered questions.
"Don't know" changes nothing and is asked again. This module never changes the save, its copies or a log. Repair Saves &
Logs carries out one answer, as the Virtual Villagers patcher does (its src/vv_log_tools.py approve_repair and
src/vv_reconcile.py remember and give_names_back): "<the record's name> is right (give the name back)" gives that
family member the name back in the save and the logs, the save folder backed up first (vf1_answered_questions.answer;
the question's `rename` says whom). Every other answer changes nothing but the answers file. (Until 2026-12-14 this
said "an answer such as "give the name back" is kept, not carried out"; the owner's answer to Q59 changed that.) What
the game or the patcher explains is a NOTE. Questions:
  * a family member in an older copy of the save and not in the next one, with no Death, Left Home or Divorce record,
    and not in the save's Family Tree: possibly lost ("lost", several at once "lost-many");
  * a family member the log records (born, arrived, married in, an heir) who is nowhere in the save or its Family Tree
    and has no departure record: possibly lost ("lost");
  * a family member the log records under one name and the save holds under another, with the same sex, head and
    body and no record of a rename ("rename"); a rename an older copy proves with no record ("rename", from
    vf1_retro_renames.find);
  * a family member whose sex changed with no record of it ("sex");
  * a Family History file missing from the numbered run, so the files after it are never read ("missing");
  * records of the family's life dated after the save was written: the save may be older than its log, a backup put
    back or the game closed without saving ("save-behind-logs").
Notes: looks changed with no Appearance changed record (the game's own changes are not all logged), an older copy of
another family, departures from before the log began, and each question answered before.

The report goes to "Virtual Families 1 Patcher\\Save <N>\\Logs\\Reconciliation\\Virtual Families 1 Reconciliation -
Save <N>.txt" (the patcher's own folder for the slot, never a game file), written whole each time through a temporary
file moved into place: the only file this module writes, and only through `export`. Its lines are in English, as the
logs are; the summary is in the window's language.
"""
from __future__ import annotations

import itertools
import os
import re
import struct
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import vf1_family_history as history
import vf1_long_paths as lp
import vf1_names
import vf1_retro_renames as retro
import vf1_save as save_format
import vf1_save_layout as layout
import vf1_text
from vf1_window_text import E, T

GAME_TITLE = "Virtual Families 1"
REPORT_FOLDER = "Reconciliation"
REPORT_NAME = "Virtual Families 1 Reconciliation - Save {slot}.txt"
# The kind the Virtual Villagers patcher keeps the player's answers under (its src/vv_log_decisions.py "reconcile"):
# the answers' file (vf1_answered_questions) keeps them under this kind and each question's qid.
DECISION_KIND = "reconcile"
DEPARTURES = ("Death", "Left Home", "Divorce")
# The records of the family's own life (the game writes them as it happens): one dated after the save was written is
# something the save does not hold. The patcher's own tools' records are left out (written while the game is closed).
LIFE = ("Conception", "Birth", "Death", "Marriage", "Divorce", "Arrived", "Left Home", "Generation", "New Generation",
        "Revived")
LOST_MANY = 4                       # this many lost between two copies at once: one contradiction naming each
SLACK = timedelta(minutes=1)        # a record written in the same minute as the save is not after it
# The answer that keeps a question asked (the Virtual Villagers patcher's DONT_KNOW): never kept as an answer.
DONT_KNOW = "Don't know (leave it)"

Words = Callable[[Callable], str]   # words(tr): the line in the window's language (tr=T) or in English (tr=E)


class ReconcileError(Exception):
    """The family could not be reconciled at all; the message says why."""


class LinkRefused(OSError):
    """The report was not written: ``link`` (a junction or a symbolic link) is on the way to it. The window that
    shows the summary also puts a line in the Run Log (vf1_reconcile_view)."""

    def __init__(self, message: str, link: Path) -> None:
        super().__init__(message)
        self.link = link


@dataclass(frozen=True)
class Seen:
    """One family member as one source gives them."""
    name: str
    sex: int | None                 # 0 male, 1 female, None: the source does not say
    head: int | None
    body: int | None

    @property
    def key(self) -> tuple:
        """(name, head, body): the Virtual Villagers patcher's key in a question's id."""
        return (self.name, self.head, self.body)


@dataclass
class Finding:
    kind: str                       # "ask" (a contradiction) | "note"
    topic: str
    qid: str                        # the Virtual Villagers patcher's question id (src/vv_reconcile.py)
    words: Words
    options: list[Words] = field(default_factory=list)  # its choices ("Don't know (leave it)" is added when asked)
    answer: str | None = None       # the player's kept answer (its English, vf1_answered_questions)
    asked: Words | None = None      # an answered note: the question's own words, without "You answered"
    # A "rename" question: (the save's whole name, head, body, sex, the record's name) -- whom "<the record's name> is
    # right (give the name back)" renames, and to what (the Virtual Villagers patcher's rename=(new.key, old.name),
    # its src/vv_reconcile.py rename_question).
    rename: tuple | None = None

    def text(self, tr=T) -> str:
        return self.words(tr)

    def question(self, tr=T) -> str:
        """The question's own words (an answered note's without "You answered: ...")."""
        return (self.asked or self.words)(tr)

    def choices(self, tr=T) -> list[str]:
        """What Repair Saves & Logs offers: its choices, then "Don't know (leave it)"."""
        return [o(tr) for o in self.options] + [dont_know(tr)]


@dataclass
class Reconciliation:
    folder: Path
    slot: int
    family: str | None
    findings: list[Finding]
    sources: list[Words]
    followed: int

    @property
    def questions(self) -> list[Finding]:
        """The contradictions not answered yet (Repair Saves & Logs asks each)."""
        return [f for f in self.findings if f.kind == "ask"]

    @property
    def answered(self) -> list[Finding]:
        """The questions answered before: notes now, not asked (Answered questions lists them)."""
        return [f for f in self.findings if f.kind == "note" and f.answer is not None and f.options]

    @property
    def notes(self) -> list[Finding]:
        return [f for f in self.findings if f.kind == "note"]

    def summary(self, tr=T) -> str:
        """The one line every family picker shows."""
        count = len(self.questions)
        if not count:
            return tr("reconcile.summary_none", "Reconciliation (read-only): nothing lost, no contradiction ({count} "
                      "family members followed).", count=self.followed)
        return tr("reconcile.summary_questions", "Reconciliation (read-only): {count} question(s) only you can answer "
                  "-- see the report, and answer them in Repair Saves & Logs. Nothing was changed.", count=count)

    def render(self, tr=E) -> str:
        """The report (English, as the logs are)."""
        out = [tr("reconcile.report_title", "{game} -- read-only reconciliation", game=GAME_TITLE),
               tr("reconcile.report_family", "Save {slot}: {family}", slot=self.slot,
                  family=self.family or tr("reconcile.report_no_family", "(the family name could not be read)")),
               tr("reconcile.report_written_asked", "Written {when}. Nothing was changed: the save, its copies and "
                  "every log were only read. Every question waits for your answer in Repair Saves & Logs.",
                  when=f"{datetime.now():%Y-%m-%d %H:%M:%S}"),
               "",
               tr("reconcile.report_followed", "Family members followed: {count}", count=self.followed),
               tr("reconcile.report_sources", "Sources read:")]
        out += [f"  {s(tr)}" for s in self.sources]
        out += ["", tr("reconcile.report_asked", "Questions ({count}):", count=len(self.questions))]
        for n, f in enumerate(self.questions, 1):
            out.append(f"  {n}. {f.text(tr)}")
            out.append(tr("reconcile.report_choices", "     Choices: {choices}", choices=" / ".join(f.choices(tr))))
        if not self.questions:
            out.append(tr("reconcile.report_none", "  (none)"))
        out += ["", tr("reconcile.report_notes", "Notes ({count}):", count=len(self.notes))]
        out += [f"  - {f.text(tr)}" for f in self.notes] or [tr("reconcile.report_none", "  (none)")]
        return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def _int(value) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _sex(value) -> int | None:
    word = str(value or "").strip().lower()
    return 1 if word == "female" else 0 if word == "male" else None


def _when(text: str) -> datetime | None:
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _stamp(when: datetime) -> str:
    return f"{when:%Y-%m-%d %H:%M:%S}"


def dont_know(tr=T) -> str:
    """DONT_KNOW in the window's language (tr=T), or its English (tr=E): the choice that keeps a question asked."""
    return tr("reconcile.dont_know", "Don't know (leave it)")


def said(answer: str, options: list[Words], tr=T) -> str:
    """A kept answer (its English) in the window's language: the choice it is, else as it was kept."""
    for o in options:
        if o(E) == answer:
            return o(tr)
    return answer


def described(s: Seen, tr=T) -> str:
    """"Ann (female, head 3, body 4)"."""
    if s.head is None or s.body is None:
        return s.name
    sex = {1: tr("reconcile.female", "female"), 0: tr("reconcile.male", "male")}.get(s.sex)
    if sex is None:
        return tr("reconcile.looks", "{name} (head {head}, body {body})", name=s.name, head=s.head, body=s.body)
    return tr("reconcile.described", "{name} ({sex}, head {head}, body {body})", name=s.name, sex=sex, head=s.head,
              body=s.body)


def mentioned(e) -> list[Seen]:
    """Each family member a record names with their looks: its own Name / Sex / Head / Body lines, and each field
    with Head and Body one step in (a Birth's Child, a Marriage's two, the Family Tree backfill's)."""
    out = []
    if e.get("Name") and _int(e.get("Head")) is not None and _int(e.get("Body")) is not None:
        out.append(Seen(e.get("Name"), _sex(e.get("Sex")), _int(e.get("Head")), _int(e.get("Body"))))
    for label, value, sub in e.fields:
        if value and _int(sub.get("Head")) is not None and _int(sub.get("Body")) is not None:
            out.append(Seen(value, _sex(sub.get("Sex")), _int(sub.get("Head")), _int(sub.get("Body"))))
    return out


def departed(e) -> list[Seen]:
    """Who a departure record says left the family (Death and Left Home: Name; Divorce: Divorced), with the looks it
    gives (None: it gives none)."""
    if e.kind in ("Death", "Left Home"):
        return [Seen(e.get("Name") or "", _sex(e.get("Sex")), _int(e.get("Head")), _int(e.get("Body")))]
    if e.kind == "Divorce":
        sub = e.sub("Divorced")
        return [Seen(e.get("Divorced") or "", _sex(sub.get("Sex")), _int(sub.get("Head")), _int(sub.get("Body")))]
    return []


def family_part(entries: list) -> list:
    """The records of the family in the save: those after the last Evict Family or Start Over (vf1_log_tools)."""
    import vf1_log_tools as log_tools
    return log_tools.family_part(entries)


def _live_copies(folder: Path, slot: int):
    """(the save now, the game's own older copies saved before it, oldest first): vf1_retro_renames.copies, never
    the patcher's Backups."""
    now, older = retro.copies(folder, slot, backups=False)
    live = list(older)
    live.sort(key=lambda c: (c.when, -c.order))
    return now, live


def _roster(copy, book: vf1_names.Book, slot: int) -> list[tuple[Seen, object]]:
    """(who, their villager record) for each family member a copy holds (vf1_retro_renames.people's list)."""
    out = []
    for v in copy.save.villagers:
        if not v.present or not v.name:
            continue
        whole = book.full(slot, v.name)
        out.append((Seen(whole, v.sex, v.head, v.body), v))
    return out


def _tree(save, book: vf1_names.Book, slot: int) -> list[Seen]:
    """Everyone the save's Family Tree holds, every generation (the dead too)."""
    out = []
    for record in save.family_records:
        for peep in [record.parent1, record.parent2] + list(record.children):
            if peep.used and peep.name:
                out.append(Seen(book.full(slot, peep.name), peep.sex, peep.head, peep.body))
    return out


def _history_files(folder: Path, slot: int) -> tuple[list[Path], list[Path], int]:
    """(the numbered Family History files the log is read from, those after a gap in the numbers, never read, and the
    first number missing). A file that is a link is left out of the log (history.files) but is no gap: the files after
    it are still read, so the gap is the first number with neither a file nor a link."""
    read = history.files(folder, slot)
    missing = 1
    while history.is_link_number(folder, slot, missing) or lp.long_path(
            history.history_path(folder, slot, missing)).is_file():
        missing += 1
    stranded = []
    for p in history.every_file(folder, slot):         # never through a link, as history.files
        m = history.HISTORY_FILE.match(p.name)
        if m and int(m.group(1)) > missing and p not in read:
            stranded.append(p)
    return read, sorted(stranded, key=lambda p: int(re.search(r"\d+", p.name).group(0))), missing


# ---------------------------------------------------------------------------
# The reconciliation
# ---------------------------------------------------------------------------

class _Builder:
    def __init__(self, answered: dict[str, str] | None, renamed: dict[tuple, tuple] | None = None):
        # The kept answers by their id with each family member under their latest name (the names the answers gave
        # back, vf1_answered_questions.aliases; the Virtual Villagers patcher's _Builder and _canon_qid): an answer
        # follows its family member.
        import vf1_answered_questions
        self.renamed = dict(renamed or {})
        self.answered = {vf1_answered_questions.canon_qid(qid, self.renamed): answer
                         for qid, answer in (answered or {}).items()}
        self.findings: dict[str, Finding] = {}

    def ask(self, topic: str, qid: str, words: Words, options: list[Words], rename: tuple | None = None) -> None:
        """A contradiction. `options`: the choices the Virtual Villagers patcher offers ("Don't know (leave it)" is
        added when asked). An answer kept for this qid (vf1_answered_questions) makes it a note. `rename`: a "rename"
        question's Finding.rename."""
        if qid in self.findings:
            return
        import vf1_answered_questions
        answer = self.answered.get(vf1_answered_questions.canon_qid(qid, self.renamed))
        if answer is not None and answer != DONT_KNOW:
            self.findings[qid] = Finding("note", topic, qid, lambda tr: tr(
                "reconcile.answered", "{text} You answered: \"{answer}\".", text=words(tr),
                answer=said(answer, options, tr)), list(options), answer, words, rename)
        else:
            self.findings[qid] = Finding("ask", topic, qid, words, list(options), rename=rename)

    def note(self, topic: str, qid: str, words: Words) -> None:
        if qid not in self.findings:
            self.findings[qid] = Finding("note", topic, qid, words)

    def has(self, prefix: str) -> bool:
        return any(q.startswith(prefix) for q in self.findings)


def _gone_with(departures: list[Seen], s: Seen) -> bool:
    """A departure record that is theirs: the same name and, when the record gives looks, the same looks (a namesake
    with other looks is someone else)."""
    for d in departures:
        if d.name != s.name:
            continue
        if d.head is None or d.body is None or s.head is None or s.body is None:
            return True
        if (d.head, d.body) == (s.head, s.body):
            return True
    return False


def _later_names(done: set[tuple[str, str]], name: str) -> set[str]:
    """Every name the log says someone called `name` was given since, one rename after another (`done`:
    vf1_retro_renames.logged)."""
    later: set[str] = set()
    todo = [name]
    while todo:
        old = todo.pop()
        for a, b in done:
            if a == old and b != name and b not in later:
                later.add(b)
                todo.append(b)
    return later


def _in(roster: list[Seen], s: Seen) -> bool:
    return any(r.name == s.name and r.head == s.head and r.body == s.body for r in roster)


def reconcile(folder: Path, slot: int, answered: dict[str, str] | None = None) -> Reconciliation:
    """Read everything this slot's family has, follow every family member through it, and say what does not agree.
    Nothing is written. `answered`: the player's kept answers by qid (their English); None: the slot's Log Decisions
    file's (vf1_answered_questions.answered, kind DECISION_KIND, as the Virtual Villagers patcher reads its own)."""
    folder = Path(folder)
    if slot not in (1, 2, 3, 4, 5):
        raise ReconcileError(T("reconcile.no_slot", "There is no save slot {slot}.", slot=slot))
    save_file = folder / f"{save_format.SAVE_PREFIX}{slot}.ldw"
    if not lp.long_path(save_file).is_file():
        raise ReconcileError(T("reconcile.no_family", "Save {slot} has no family in {folder} ({file} is not there).",
                               slot=slot, folder=folder.name, file=save_file.name))
    now, older = _live_copies(folder, slot)
    if now is None:
        raise ReconcileError(T("reconcile.unreadable", "{file} could not be read as a save.", file=save_file.name))
    book = vf1_names.Book(folder)
    family = book.full(slot, now.save.family_name) or None
    import vf1_answered_questions
    if answered is None:
        answered = vf1_answered_questions.answered(folder, slot)
    b = _Builder(answered, vf1_answered_questions.aliases(folder, slot))
    sources: list[Words] = []

    # The log: the family's part, its departures and the moment it began.
    read_files, stranded, missing = _history_files(folder, slot)
    h = history.read(folder, slot) if read_files else None
    part = family_part(h.entries) if h is not None else []
    departures = [d for e in part for d in departed(e)]
    dated = [w for e in part if (w := _when(e.when)) is not None]
    log_began = min(dated) if dated else None
    if read_files:
        sources.append(lambda tr, n=len(read_files), r=len(part): tr(
            "reconcile.source_log", "the Family History log: {files} file(s), {records} record(s) of this family",
            files=n, records=r))
    else:
        sources.append(lambda tr: tr("reconcile.source_no_log", "the Family History log: none (the Family History Log "
                                     "patch was off, or the family has not been played with it)"))
    for p in stranded:
        b.ask("file", f"missing|{p.name}", lambda tr, p=p, n=missing: tr(
            "reconcile.history_gap", "{file} is there but Family History {missing}.txt is not, so {file} and the files "
            "after it are never read: what they hold is lost to every reader.", file=p.name, missing=n),
            [lambda tr: tr("reconcile.keep_removed", "Keep as is (I removed it)")])

    # The game's own copies of the save, oldest first, then the save now.
    chain = older + [now]
    rosters = [_roster(c, book, slot) for c in chain]
    for c, r in zip(chain, rosters):
        sources.append(lambda tr, c=c, n=len(r): tr("reconcile.source_save", "{file} (saved {when}): {count} family "
                                                    "member(s)", file=c.path.name, when=_stamp(c.when), count=n))
    tree_now = _tree(now.save, book, slot)
    sources.append(lambda tr, n=len(tree_now), g=now.save.generation: tr(
        "reconcile.source_tree", "the Family Tree in {file}: {count} person(s) in {generations} generation(s)",
        file=now.path.name, count=n, generations=g))
    sex_changed = set(h.sex_changed) if h is not None else set()
    looks_changed = {e.get("Name") for e in part if e.kind == "Appearance changed"}
    texts = []
    for p in read_files:
        try:
            texts.append(vf1_text.decode_lines(lp.long_path(p).read_bytes()))
        except OSError:
            continue
    done = retro.logged(part, texts) if part else set()

    def gone(s: Seen) -> bool:
        """A departure record is theirs, under this name or, with their looks, one a record gave them since."""
        if _gone_with(departures, s):
            return True
        later = _later_names(done, s.name)
        return s.head is not None and s.body is not None and any(
            d.name in later and (d.head, d.body) == (s.head, s.body)
            and (d.sex is None or s.sex is None or d.sex == s.sex or d.name in sex_changed) for d in departures)

    grouped: set[tuple] = set()                 # who the questions about several lost at once name (Seen.key)

    for k in range(len(chain) - 1):
        a, c = chain[k], chain[k + 1]
        old = [s for s, v in rosters[k] if not v.dead]
        old_all = [s for s, _v in rosters[k]]
        new_all = [s for s, _v in rosters[k + 1]]
        seen_old = retro.people(a, 0, book, slot)
        seen_new = retro.people(c, 1, book, slot)
        matched = retro.match(seen_old, seen_new)
        if seen_old and seen_new and not matched:
            b.note("save", f"other-village|{a.path.name}", lambda tr, a=a: tr(
                "reconcile.other_family", "{file} (an older copy of the save) holds another family: not compared.",
                file=a.path.name))
            continue
        kept = {(s.name, s.sex, s.head, s.body) for s in matched.values()}
        lost: list[Seen] = []
        for s in old:
            if (s.name, s.sex, s.head, s.body) in kept or s.name == "" or s.name.endswith(vf1_names.MARK):
                continue
            if s in new_all:
                continue
            # (someone of the other sex who was there before too is a namesake, not them)
            other_sex = [n for n in new_all if n.key == s.key and n not in old_all]
            if other_sex:
                if s.name in sex_changed:
                    continue                    # recorded (an Appearance changed record, or the Sex Changes file)
                n = other_sex[0]
                b.ask("sex", f"sex|{n.key}", lambda tr, s=s, n=n, a=a, c=c: tr(
                    "reconcile.sex", "{name} (head {head}, body {body}) is {old} in {before} but {new} in {after}, "
                    "and no record says their sex changed.", name=s.name, head=s.head, body=s.body,
                    old=tr("reconcile.female", "female") if s.sex == 1 else tr("reconcile.male", "male"),
                    new=tr("reconcile.female", "female") if n.sex == 1 else tr("reconcile.male", "male"),
                    before=a.path.name, after=c.path.name),
                    [lambda tr, n=n: tr("reconcile.keep_right", "Keep as is: {name} is right", name=described(n, tr)),
                     lambda tr, s=s: tr("reconcile.record_right", "{name} was right", name=described(s, tr))])
                continue
            same_name = [n for n in new_all if n.name == s.name and n.sex == s.sex]
            if len(same_name) == 1 and sum(1 for o in old if o.name == s.name and o.sex == s.sex) == 1:
                n = same_name[0]
                if s.name not in looks_changed:
                    b.note("looks", f"looks|{s.key}|{n.key}", lambda tr, s=s, n=n, a=a, c=c: tr(
                        "reconcile.looks_changed", "{name}'s looks are head {head}, body {body} in {before} and head "
                        "{new_head}, body {new_body} in {after}, with no Appearance changed record.", name=s.name,
                        head=s.head, body=s.body, new_head=n.head, new_body=n.body, before=a.path.name,
                        after=c.path.name))
                continue
            if gone(s) or _in(tree_now, s):
                continue                        # a departure record, or the Family Tree still holds them
            if log_began is None or c.when < log_began:
                b.note("lost", f"before-log|{s.key}|save", lambda tr, s=s, a=a, c=c: tr(
                    "reconcile.gone_before_log", "{who} is in {before} but not in {after}; the Family History log does "
                    "not reach back to then, so what became of them is not recorded.", who=described(s, tr),
                    before=a.path.name, after=c.path.name))
                continue
            lost.append(s)
        if len(lost) >= LOST_MANY:
            grouped |= {s.key for s in lost}
            # The id names who (their keys, in order): an answer about them never answers for others lost between
            # copies of the same names.
            who = "|".join(sorted(str(s.key) for s in lost))
            b.ask("lost", f"lost-many|{a.path.name}|{c.path.name}|{who}", lambda tr, lost=tuple(lost), a=a, c=c: tr(
                "reconcile.lost_many", "{count} family members are in {before} but not in {after}, and no Death, Left "
                "Home or Divorce record says what became of them: {names}. Possibly lost.", count=len(lost),
                before=a.path.name, after=c.path.name, names=", ".join(described(s, tr) for s in lost)),
                [lambda tr: tr("reconcile.keep_left", "Keep as is (they left or died without a record)")])
        else:
            for s in lost:
                b.ask("lost", f"lost|{s.key}|save", lambda tr, s=s, a=a, c=c: tr(
                    "reconcile.lost", "{who} is in {before} but not in {after}, and no Death, Left Home or Divorce "
                    "record says what became of them: possibly lost.", who=described(s, tr), before=a.path.name,
                    after=c.path.name),
                    [lambda tr: tr("reconcile.keep_left", "Keep as is (they left or died without a record)")])

    # The log against the save now: everyone a record names, followed into the save or its Family Tree.
    roster_now = [s for s, _v in rosters[-1]] + tree_now
    if part:
        written = retro.written(done)
        recorded: dict[tuple, Seen] = {}
        for e in part:
            if e.kind in DEPARTURES:
                continue
            for s in mentioned(e):
                if s.name and not s.name.endswith(vf1_names.MARK):
                    recorded.setdefault((s.name, s.head, s.body), s)
        everyone_now = set(roster_now)
        for s in recorded.values():
            if _in(roster_now, s) or gone(s):
                continue
            same_name = {r for r in everyone_now if r.name == s.name and (s.sex is None or r.sex == s.sex)}
            if same_name and s.name in looks_changed:
                continue                        # an Appearance changed record: the looks changed on record
            if len(same_name) == 1 and sum(1 for r in recorded.values() if r.name == s.name
                                           and (s.sex is None or r.sex == s.sex)) == 1:
                n = next(iter(same_name))       # one of that name in the log and one in the save: the same person
                b.note("looks", f"looks|{s.key}|{n.key}", lambda tr, s=s, n=n: tr(
                    "reconcile.looks_log", "{name}'s looks are head {head}, body {body} in the Family History log and "
                    "head {new_head}, body {new_body} in the save, with no Appearance changed record.", name=s.name,
                    head=s.head, body=s.body, new_head=n.head, new_body=n.body))
                continue
            # Namesakes are told apart by their looks: whoever has these looks now, under another name.
            same = {r for r in everyone_now if (r.head, r.body) == (s.head, s.body)
                    and (s.sex is None or r.sex == s.sex or r.name in sex_changed)}
            if len({r.name for r in same}) == 1:
                n = next(iter(same))
                if written(s.name, n.name) or n.name in _later_names(done, s.name) or s.name in sex_changed:
                    continue                    # a rename on record
                if n.name.startswith(s.name + " "):
                    b.note("name", f"related|{s.key}|{n.name}", lambda tr, s=s, n=n: tr(
                        "reconcile.last_name", "{old} in the Family History log is {new} in the save ({looks}): a last "
                        "name given.", old=s.name, new=n.name,
                        looks=tr("reconcile.looks_only", "head {head}, body {body}", head=n.head, body=n.body)))
                    continue
                b.ask("rename", f"rename|{s.name}|{n.head}|{n.body}|{n.name}", lambda tr, s=s, n=n: tr(
                    "reconcile.rename", "The Family History log says {old}; the save says {new} ({looks}). No record "
                    "says they were renamed. Which is right?", old=s.name, new=n.name,
                    looks=tr("reconcile.looks_only", "head {head}, body {body}", head=n.head, body=n.body)),
                    [lambda tr, n=n: tr("reconcile.keep_renamed", "Keep as is: {new} is right (I renamed them)",
                                        new=n.name),
                     lambda tr, s=s: tr("reconcile.give_back", "{old} is right (give the name back)", old=s.name)],
                    rename=(n.name, n.head, n.body, n.sex, s.name))
                continue
            if b.has(f"lost|{s.key}|") or s.key in grouped:
                continue
            b.ask("lost", f"lost|{s.key}|log", lambda tr, s=s: tr(
                "reconcile.lost_log", "{who} is in the Family History log but nowhere in the save or its Family Tree, "
                "and no Death, Left Home or Divorce record says what became of them: possibly lost.",
                who=described(s, tr)),
                [lambda tr: tr("reconcile.keep_left", "Keep as is (they left or died without a record)")])

        # Records of the family's life dated after the save was written.
        after = [e for e in part if e.kind in LIFE and (w := _when(e.when)) is not None and w > now.when + SLACK]
        if after:
            first = after[0]
            b.ask("file", f"save-behind-logs|{first.when}", lambda tr, first=first, n=len(after): tr(
                "reconcile.save_behind", "The save {file} ({when}) is older than {count} record(s) of the Family "
                "History log, from {first} ({kind} {number}) on: what they record is not in the save. A backup may "
                "have been put back, or the game did not save when it last closed.", file=now.path.name,
                when=_stamp(now.when), count=n, first=first.when, kind=first.kind, number=first.number),
                [lambda tr: tr("reconcile.keep_restored", "Keep as is (I restored it)")])

    # Renames the save's older copies prove with no record (vf1_retro_renames; never its Backups).
    try:
        changes, copies = retro.find(folder, slot, part, backups=False)
    except (OSError, ValueError, struct.error):
        changes, copies = [], []
    for ch in changes:
        s, n = ch.before, ch.after
        # A give-back renames the family member as the save holds them now: for Ann then Beth then Clara, "Ann is
        # right" renames Clara, never the Beth of an older copy (Codex on #307); two give-backs for her are two names.
        m = ch.now or n
        b.ask("rename", f"rename|{s.name}|{n.head}|{n.body}|{n.name}", lambda tr, ch=ch: tr(
            "reconcile.rename_copies", "{change}. No record says they were renamed. Which is right?",
            change=retro.describe(ch, copies, tr)),
            [lambda tr, n=n: tr("reconcile.keep_renamed", "Keep as is: {new} is right (I renamed them)", new=n.name),
             lambda tr, s=s: tr("reconcile.give_back", "{old} is right (give the name back)", old=s.name)],
            rename=(m.name, m.head, m.body, m.sex, s.name))

    followed = {(s.name, s.head, s.body) for r in rosters for s, _v in r}
    followed |= {(s.name, s.head, s.body) for s in tree_now}
    followed |= {(s.name, s.head, s.body) for e in part for s in mentioned(e)}
    return Reconciliation(folder, slot, family, list(b.findings.values()), sources, len(followed))


# ---------------------------------------------------------------------------
# Writing: the report (the only file written)
# ---------------------------------------------------------------------------

def report_path(folder: Path, slot: int) -> Path:
    """<save folder>\\Patcher\\Save <N>\\Logs\\Reconciliation.txt, or its longer place "Virtual Families 1 Patcher\\
    Save <N>\\Logs\\Reconciliation\\<REPORT_NAME>" (vf1_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Logs", REPORT_FOLDER, REPORT_NAME.format(slot=slot))


# Every report write, from its temporary file to its move into place, is made under this gate (the family pickers'
# workers also check their stop flag under it, vf1_reconcile_view): two writes of one report never overlap.
EXPORT_GATE = threading.RLock()
_TEMPORARY = itertools.count(1)             # the temporary files' numbers, never one twice in a run (under the gate)


def export(rec: Reconciliation) -> Path:
    """Write the report, in English, through a temporary file of its own moved into place, under EXPORT_GATE (at any
    path length: lp.long_path for the file calls; the path returned is the ordinary one). A write that fails removes
    its own temporary file, and only that one. Refused (OSError, nothing written) when the report, or a folder on the
    way to it from the save folder, is a link (a junction or a symbolic link): the report would land in the place it
    names."""
    target = report_path(rec.folder, rec.slot)
    data = rec.render(E).replace("\n", "\r\n").encode("utf-8")
    with EXPORT_GATE:
        link = history.link_to(rec.folder, target)
        if link is not None:
            raise LinkRefused(T("reconcile.link_in_the_way", "{link} is a link (a junction or a symbolic link) to "
                                "another place, and nothing is ever written through a link", link=link), link)
        lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
        # In the report's own folder (one volume for os.replace), named for this process, thread and write.
        temporary = target.with_name(f"{target.name}.{os.getpid()}-{threading.get_ident()}-{next(_TEMPORARY)}.tmp")
        try:
            lp.long_path(temporary).write_bytes(data)
            os.replace(lp.long_path(temporary), lp.long_path(target))
        except BaseException:
            try:
                lp.long_path(temporary).unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return target
