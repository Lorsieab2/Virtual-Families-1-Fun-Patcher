"""Check Saves & Logs and Repair Saves & Logs: the Virtual Villagers Fun Patcher's two log tools (its
src/vv_log_tools.py and scripts/vvfp_consistency_check.py), for one family of Virtual Families 1.

Check Saves & Logs only reads. It looks at everything the game and the patcher keep for one save slot and says,
file by file, what agrees with the save and what does not:

    OK          the file agrees with the save (and with the other files where they overlap)
    WRONG       confirmed wrong; the line says whether Repair Saves & Logs can put it right
    NOTE        a difference that is not proof of an error (a log is a lower bound: it began later, or a patch
                was off for a while), or something left as it is on purpose
    UNCHECKED   nothing to check it against, or it could not be read

What is checked (the source of truth for each is the save, `Virtual Families<N>.ldw`):
    * the save and its two older copies (N+20, N+40): readable, not cut short (docs/vf1-save-format.md);
    * the slot menu's name in the options file (`Virtual Families0.ldw`) against the save's family name;
    * every value the game keeps within a range (docs/vf1-save-format.md section 2.7: health 0..100, the six needs
      and moods, fertility, "Wants kids?") for every family member in the save;
    * the Family History log (docs/FAMILY_HISTORY.md): each file readable, not cut off in the middle of a record,
      at most 2000 records, its "Family:" line; the family members at home against the records that name them, the
      Death records of people alive in the save, the log's generation against the save's;
    * the Names file (the whole names of long names, vf1_names): its header, damaged lines, and short forms in the
      save that have no line, with the whole name the logs prove;
    * the Up to 28 Children, Revive and Skin Tones files: readable as their DLLs read them, and describing the save
      beside them (the FNV-1a 64 hash and size they carry);
    * the Last Names file (vf1_last_names): readable, lines nothing reads, two lines for one person that disagree;
    * the Family Statistics state file (docs/FAMILY_STATISTICS.md): its version line;
    * the slot's `Slot <N>.ini` (vf1fun's per-save settings): readable;
    * the game's own log, `ldwLog.txt` (every family shares it; Keep the Game's Own Log): readable, no NUL bytes.

Repair Saves & Logs puts right only what can be put right safely, only what the player ticks, only while the game
is closed, and only after the whole save folder is backed up with Back Up Saves' own copier ("<date> Before
Repair", listed by Restore Saves):
    * End cut-off records: a Family History file that ends in the middle of a line (the game stopped while writing
      it) gets its line ended, so the next record starts on a line of its own; a run of NUL bytes at its end (left
      by a crash) is taken off first. Nothing already written is changed.
    * Set damaged data files aside: an Up to 28 Children, Revive or Skin Tones file its DLL cannot read is moved
      beside itself as "<name>.unreadable-<k>.dat", exactly as the DLL does at the next load; never deleted.
    * Restore whole names from the logs: a long name the save keeps as its short form ("Alexandr...") whose line
      the Names file lost gets it back, when the Family History log names exactly one whole name with that short
      form. Lines are only added; nothing in the file is changed.
    * Reset values the game cannot hold: a value outside the range the game's own setter keeps it in is set to the
      nearest end of that range (a negative to 0, as the game clamps). Only the save the game loads, slot N, is
      written; its Children, Revive, Skin Tones, Event Mail and Time Skip files are re-matched to it
      (vf1_genealogy.children_rekeys).
    * Restore names the Details screen cut short (the Virtual Villagers patcher's src/vv_cut_names.py; vf1_cut_names):
      a living family member's name the original game's Details screen cut ("Bartholomew Christopher" became
      "Bartholomew") gets back the whole name the Family History log keeps for the same head, body and sex, when the
      save's name is exactly what the stock screen leaves of it and nothing else could be them. Ticked when found.
    * Number duplicate names (the Virtual Villagers patcher's src/vv_number_names.py; vf1_number_names): family
      members who share a name, the dead too, numbered "Soda I", "Soda II"... oldest first, as the Family Tree Maker
      numbers them on its picture. Ticked when found, as the Virtual Villagers patcher's row is.
    Both rename family members everywhere, as "Give last names to everyone in the family tree" does
    (vf1_last_names.plan_everyone): the save and its older copies, every data file (the Children, Revive and Skin
    Tones files re-matched to the new save), the Family History log, the Family Tree Maker's files, the Names file and
    the Last Names file. Both sit, and run, where the Virtual Villagers patcher has its rows: after the repairs and
    the additions below, the cut names before the last names and the numbering after them, each planned again on the
    files everything before it left (so the numbering never works from a cut name, and the Renamed records are
    planned on the names as they were). Neither is asked about by the close-time check (vf1_close_check): renaming
    family members is offered only here, where the player sees the list.
Every file is written through a temporary file and read back; if anything fails, every file already changed is put
back. A WRONG line that is not repairable (a save cut short, a Last Names file that is not one) says what to do.
Once everything is written and checked again, one "Repaired" record goes at the end of the slot's Family History log,
when it has one (vf1_history_notes): each repair done, every value reset or line changed, and the backup's name.

What older records lack (the Virtual Villagers patcher's retroactive additions, src/vv_log_additions.py): Check Saves
& Logs lists it, and Repair Saves & Logs offers each kind under "Add what older records lack", ticked or not as the
kind's default says, after the repairs:
    * Babies lost with their mother (the Virtual Villagers patcher's src/vv_log_additions.py plan_lost): ticked when
      found. A mother who died expecting never gives birth (the physiology pass, the only delivery, runs for the
      living only), and since this patch's vf1logs.cpp her Death record says so ("  Nursing: yes, 2 babies (never
      born: lost with their mother)") and a "Lost before birth" record follows it. An older Death record gets what it
      lacks of the two (the line before its "  Head:" line, a "[backfilled, no date] Lost before birth <n>" record
      after it) only when the save's dead record of her name and looks still has its pregnancy field set (only the
      delivery clears it). When only the log hints at it (her Conception with no Birth after it, then her Death, and
      no record of her in the save), the player is ASKED, as the Virtual Villagers patcher asks (its plan_lost; the
      owner's answer to Q47, 2026-12-14: "Ask like VV"; until then this was a note and nothing was written): "<name>
      (head h, body b) was expecting N babies, and no Birth follows; <why>. Were the babies lost with her, never
      born?", with "Yes: her Death record, age A" and "Don't know (add nothing)". Yes adds the two as the save's proof
      does, its record's note saying it was the player's answer; the answer is kept in the slot's Log Decisions file
      (vf1_answered_questions), so the question is not asked again, and a kept answer is carried out again as given
      when the records are missing again. "Don't know" adds nothing, is not kept and is asked again. A save whose
      dead record of her says she was not expecting settles it: a note, nothing written. Namesakes are listed, never
      guessed.
    * Renamed records for family members renamed between two saves with none written (the Virtual Villagers
      patcher's src/vv_log_retro_records.py plan_renames; the owner, 2026-12-06: "retroactively fill old logs when you
      can too"): ticked when found. A family member an older copy of the save (N+20, N+40) or a backup holds under
      another whole name, with the same sex, head, body, voice and parents' looks and nobody else who could be them,
      was renamed with no record: a "[backfilled, no date] Renamed <n>" record is added, marked recorded afterwards
      and naming the two copies (vf1_retro_renames, docs/FAMILY_HISTORY.md). Never guessed; never twice.
    * Give last names to everyone in the family tree (the owner, 2026-12-04; vf1_tree_last_names): unticked by
      default. Never asked about by the close-time check (vf1_close_check), which asks only about what is wrong.
    * Death records of family members the Family Tree shows dead with none written (the Virtual Villagers patcher's
      src/vv_missing_deaths.py; the owner, 2026-12-06: every death is logged): ticked when found. A Family Tree
      place the game set to -1 (ReportDeath, the only writer) is a death the save proves; with no Death record of
      that name and sex in the family's part of the log, a "[backfilled, no date] Death <n>" record is added, marked
      recorded afterwards (docs/FAMILY_HISTORY.md). Namesakes the log cannot tell apart are listed, never guessed.
    * Birth, arrival and marriage records of family members with none written (vf1_missing_joins): ticked when found.
      Someone who was born, adopted or married in while the log was off, when the save says which, gets a "[backfilled,
      no date]" Birth, Arrived or Marriage record; anyone it does not say is listed, never guessed.
    * Revive records of family members who died with none made (the Virtual Villagers patcher runs its revival
      backfill inside Repair): ticked when found; Add Earlier Deaths to Revive's backfill (vf1_revive_backfill) for
      this family's three saves only, its changes written by repair() like every other kind's.

The kinds are a registry (KINDS: id, label, check, default tick, addition, the gray note when it finds nothing):
a new kind is one entry, its check adding its lines to the report and returning its row, whose changes repair()
writes. Every kind is a row of the checklist (CheckResult.rows), disabled when it has nothing to do. Each addition
is planned again on the files everything before it left, so a repair and an addition, or two additions, may change
one file.

Copied from the Virtual Villagers patcher: the four verdicts and the report's layout, the picker (save folder and
family), the Check / Repair split, the game-closed rule, the backup first, a checklist of what to repair. Not copied
(Virtual Villagers only): its heathens, masks, skills, totems, graves, Esteemed Elders, grave jobs, the "?" names of
an older build, the first-load cross-check and its re-arm markers, and its other questions to the player (ASK). The
one question asked here is the babies lost with their mother (above); the read-only reconciliation's questions are
vf1_reconcile's.
"""
from __future__ import annotations

import configparser
import os
import re
import struct
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_family_history as history
import vf1_genealogy as gen
import vf1_cut_names
import vf1_history_notes as history_notes
import vf1_last_names as last_names
import vf1_long_paths as lp
import vf1_names
import vf1_number_names
import vf1_rename_family as rename
import vf1_save as save_format
import vf1_save_backup as save_backup
import vf1_save_layout as layout
import vf1_text
from vf1_window_text import E, T, W

VERDICTS = ("OK", "WRONG", "NOTE", "UNCHECKED")
# The verdicts as the report shows them (the report's lines keep the codes above: the window colors WRONG by its code).
VERDICT_WORDS = {"OK": W("log_tools.verdict.ok", "OK"), "WRONG": W("log_tools.verdict.wrong", "WRONG"),
                 "NOTE": W("log_tools.verdict.note", "NOTE"), "UNCHECKED": W("log_tools.verdict.unchecked", "UNCHECKED")}
SLOTS = (1, 2, 3, 4, 5)
BACKUP_LABEL = save_backup.BEFORE_REPAIR
RECORDS_PER_FILE = 2000                       # vf1logs.cpp kRecordsPerFile
STATISTICS_HEADER = "VF FAMILY STATISTICS v1 game=1"   # docs/FAMILY_STATISTICS.md, the state file's first line

# The ranges the game's own setters keep each value in (docs/vf1-save-format.md section 2.7, VERIFIED in the
# vanilla exe): (offset in CVillagerState, what it is, lowest, highest). The six needs and moods have the same
# setters as Virtual Families 2's (its names are used; VF1's own labels for them are not traced).
STATE_AT = 0xA8                               # CVillagerState in a villager record
RANGES = (
    (0x0C, W("log_tools.value.health", "health"), 0, 100),
    (0x34, W("log_tools.value.energy", "energy"), 1, 100),
    (0x38, W("log_tools.value.happiness", "happiness"), 1, 100),
    (0x3C, W("log_tools.value.happiness_trend", "happiness trend"), -500, 500),
    (0x40, W("log_tools.value.hunger", "hunger"), 1, 100),
    (0x44, W("log_tools.value.dirtiness", "dirtiness"), 1, 100),
    (0x48, W("log_tools.value.bladder", "bladder"), 1, 100),
    (0x4C, W("log_tools.value.fertility", "fertility"), 1, 100),
    (0x50, W("log_tools.value.wants_kids", "\"Wants kids?\""), 1, 99),
)

SIDECARS = (
    (gen.CHILDREN_KIND, W("log_tools.sidecar.children", "Up to 28 Children file")),
    (gen.REVIVE_KIND, W("log_tools.sidecar.revive", "Revive file")),
    (gen.SKIN_KIND, W("log_tools.sidecar.skin_tones", "Skin Tones file")),
)
# The kinds' names (the checklist's rows, and the "Repair:" lines of the "Repaired" record, in English: E).
RESET_VALUES_LABEL = W("log_tools.kind.reset_values", "Reset values the game cannot hold")
END_CUT_LABEL = W("log_tools.kind.end_cut_records", "End cut-off records in the Family History log")
WHOLE_NAMES_LABEL = W("log_tools.kind.restore_whole_names", "Restore whole names from the logs")
SET_ASIDE_LABEL = W("log_tools.kind.set_aside", "Set damaged data files aside")
# Why the Family History log is not checked when it, or a folder on its way, is a link (vf1_family_history.links).
HISTORY_BEHIND_A_LINK = W("log_tools.history_behind_a_link", "not checked: the Family History log is reached through a "
                          "link (a junction or a symbolic link) to another place, and a log is never read or edited "
                          "through a link.")
# The fields of a record that name a family member (docs/FAMILY_HISTORY.md).
NAME_LABELS = ("Name", "Child", "Mother", "Father", "Family member", "Married", "Divorced", "Parent",
               "Parent (married in)", "Old name", "New name")


class LogToolError(Exception):
    """Nothing was done; the message says why."""


class GameRunning(LogToolError):
    """The game that saves in this folder is running."""


class NothingToRepair(LogToolError):
    """What was ticked has nothing left to do: nothing was backed up or changed. Repair Saves & Logs then backs up and
    keeps the setting and the answers all the same (back_up), as the Virtual Villagers patcher's Repair, which has no
    such refusal."""


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


@dataclass
class Report:
    lines: list[tuple[str, str, str]] = field(default_factory=list)   # (file, verdict, text)

    def add(self, file: str, verdict: str, text: str) -> None:
        self.lines.append((file, verdict, text))

    def counts(self) -> dict[str, int]:
        out = {verdict: 0 for verdict in VERDICTS}
        for _file, verdict, _text in self.lines:
            out[verdict] = out.get(verdict, 0) + 1
        return out

    def tagged(self) -> list[tuple[str, str]]:
        """Each line of the report with its tag: "file" for a file's heading, the verdict's code (OK, WRONG ...) for a
        line, "" for the blank line between two files."""
        out, current = [], None
        for file, verdict, text in self.lines:
            if file != current:
                out.append(("", ""))
                out.append((f"== {file}", "file"))
                current = file
            out.append((f"  {T(VERDICT_WORDS.get(verdict, verdict)):<9} {text}", verdict))
        return out[1:] if out else out

    def render(self) -> str:
        return "\n".join(line for line, _tag in self.tagged())


@dataclass(frozen=True)
class Change:
    """One file a repair writes: its bytes before (None: not there) and after, or the place it is moved to."""
    path: Path
    original: bytes | None
    updated: bytes | None = None
    moved_to: Path | None = None


@dataclass
class Repair:
    """One row of Repair Saves & Logs' checklist."""
    id: str
    title: str
    lines: list[str] = field(default_factory=list)       # what it does, one line per thing
    changes: list[Change] = field(default_factory=list)
    default: bool = True          # ticked when the checklist opens (the kind's default, KINDS)
    addition: bool = False        # adds what older records lack (not a repair of something wrong)
    renames: bool = False         # renames family members (the kind's, KINDS): planned again after the repairs
    count: int | None = None      # how many things it puts right or adds (None: one per line)
    # title and lines are in the window's words; the "Repaired" record writes these (always English; None: the same)
    log_title: str | None = None
    log_lines: list[str] | None = None

    @property
    def found(self) -> int:
        return self.count if self.count is not None else len(self.lines)

    @property
    def english_title(self) -> str:
        return self.title if self.log_title is None else self.log_title

    @property
    def english_lines(self) -> list[str]:
        return self.lines if self.log_lines is None else self.log_lines


@dataclass
class Row:
    """One kind as the Repair Saves & Logs checklist shows it (every kind has a row, as the Virtual Villagers
    patcher's checklist: one with nothing to do is shown disabled, with a gray note saying why)."""
    id: str
    label: str
    fix: Repair | None            # None: nothing to do (the row is shown disabled)
    note: str                     # the gray note under a row with nothing to do
    addition: bool = False
    noun: bool = False            # the label names what is added ("Add <label>: N decided")
    adds: str = ""                # a noun kind's own "Add ...: {count} decided" (Kind.adds)
    questions: int = 0            # the questions for the player it asks (Repair Saves & Logs: Answer the questions...)

    @property
    def text(self) -> str:
        """The row's words with its count, in the Virtual Villagers patcher's wording: "Add <what>: N decided" for an
        addition named by what it adds, "<label>: N found" for the rest; then ", N question(s) for you" when it asks
        (its gui.py _repair_checklist: `if kind.asked`)."""
        found = self.fix.found if self.fix is not None else 0
        if self.noun and self.adds:
            text = T(self.adds, count=found)
        elif self.noun:
            text = T("log_tools.row_add", "Add {what}: {count} decided", what=self.label[0].lower() + self.label[1:],
                     count=found)
        else:
            text = T("log_tools.row_found", "{label}: {count} found", label=self.label, count=found)
        if self.questions:
            text += T("log_tools.row_questions", ", {count} question(s) for you", count=self.questions)
        return text


@dataclass
class CheckResult:
    folder: Path
    slot: int
    family: str
    text: str
    counts: dict[str, int] = field(default_factory=dict)
    repairs: list[Repair] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)        # every kind, in KINDS order (the checklist's rows)
    tagged: list[tuple[str, str]] = field(default_factory=list)   # text's lines with their tags (Report.tagged)
    questions: list = field(default_factory=list)   # the questions for the player (LostQuestion), not answered yet

    @property
    def wrong(self) -> int:
        return self.counts.get("WRONG", 0)

    @property
    def summary(self) -> str:
        parts = ", ".join(T("log_tools.summary_count", "{count} {verdict}", count=self.counts.get(v, 0),
                            verdict=T(VERDICT_WORDS[v])) for v in VERDICTS)
        verdict = (T("log_tools.summary_none_wrong", "nothing is confirmed wrong") if not self.wrong
                   else T("log_tools.summary_wrong", "{count} confirmed wrong", count=self.wrong))
        if self.repairs:
            verdict += T("log_tools.summary_can_do", "; Repair Saves & Logs can do {count} thing(s)",
                         count=len(self.repairs))
        return T("log_tools.summary", "Save {slot}: {verdict} ({counts}).", slot=self.slot, verdict=verdict,
                 counts=parts)


# ---------------------------------------------------------------------------
# Small readers
# ---------------------------------------------------------------------------


def save_path(folder: Path, number: int) -> Path:
    return Path(folder) / f"{save_format.SAVE_PREFIX}{number}.ldw"


def _read(path: Path) -> bytes | None:
    try:
        return lp.long_path(path).read_bytes()
    except FileNotFoundError:
        return None


def _rel(folder: Path, path: Path) -> str:
    try:
        return str(path.relative_to(folder))
    except ValueError:
        return str(path)


def _history_label(folder: Path, slot: int) -> str:
    """The Family History log in the report: its folder, below the save folder."""
    return _rel(folder, history.history_folder(folder, slot))


def _names(values, limit: int = 12) -> str:
    values = list(values)
    more = T("log_tools.and_more", " and {count} more", count=len(values) - limit) if len(values) > limit else ""
    return ", ".join(values[:limit]) + more


def _aside(path: Path) -> Path:
    """Where a damaged file is set aside: "<name less .dat>.unreadable-<k>.dat", k the first free number (the DLLs'
    own MoveAside)."""
    stem = path.name[:-4] if path.name.lower().endswith(".dat") else path.name
    k = 1
    while lp.long_path(path.parent / f"{stem}.unreadable-{k}.dat").exists():
        k += 1
    return path.parent / f"{stem}.unreadable-{k}.dat"


# ---------------------------------------------------------------------------
# The checks, one per file
# ---------------------------------------------------------------------------


def _check_saves(report: Report, folder: Path, slot: int) -> dict[int, bytes]:
    """The save and its older copies; returns the bytes of each one there (by save number)."""
    found: dict[int, bytes] = {}
    for number in (slot, slot + 20, slot + 40):
        path = save_path(folder, number)
        label = path.name
        try:
            data = _read(path)
        except OSError as exc:
            report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
            continue
        if data is None:
            if number == slot:
                report.add(label, "WRONG", T("log_tools.save_missing", "is not there: this slot has no family. Not "
                                             "repairable here."))
            continue
        own = number == slot
        what = (T("log_tools.save_own", "the game cannot load it; Restore Saves can put back a backup of it (not "
                  "repairable here)") if own
                else T("log_tools.save_older", "an older copy, which the game never loads"))
        if not data:
            report.add(label, "WRONG" if own else "NOTE", T("log_tools.save_empty", "is empty (0 bytes): {what}.",
                                                            what=what))
            continue
        found[number] = data
        if data[:4] == save_format.MAGIC:
            for size, at in ((save_format.HEADER_SIZE, 0x10), (save_format.LEGACY_HEADER_SIZE, 8)):
                if len(data) >= at + 4 and struct.unpack_from("<I", data, at)[0] == save_format.PAYLOAD_SIZE:
                    if len(data) < size + save_format.PAYLOAD_SIZE:
                        report.add(label, "WRONG" if own else "NOTE", T(
                            "log_tools.save_cut_short", "is cut short: {size} of {expected} bytes: {what}.",
                            size=f"{len(data):,}", expected=f"{size + save_format.PAYLOAD_SIZE:,}", what=what))
                        data = b""
                    break
        if not data:
            continue
        try:
            header = save_format.parse_header(data)
        except save_format.SaveFormatError as exc:
            report.add(label, "WRONG" if own else "NOTE", T("log_tools.save_not_a_save", "is not a save ({error}): "
                                                            "{what}.", error=exc, what=what))
            continue
        expected = header.size + save_format.PAYLOAD_SIZE
        if header.payload_size != save_format.PAYLOAD_SIZE:
            report.add(label, "WRONG" if own else "NOTE",
                       T("log_tools.save_no_family", "does not hold a family (its header says {size} bytes): {what}.",
                         size=f"{header.payload_size:,}", what=what))
            continue
        if len(data) < expected:
            report.add(label, "WRONG" if own else "NOTE",
                       T("log_tools.save_cut_short", "is cut short: {size} of {expected} bytes: {what}.",
                         size=f"{len(data):,}", expected=f"{expected:,}", what=what))
            continue
        try:
            save = save_format.parse_save(data)
        except (save_format.SaveFormatError, struct.error, ValueError) as exc:
            report.add(label, "WRONG" if own else "NOTE", T("log_tools.save_cannot_be_read", "cannot be read ({error}): "
                                                            "{what}.", error=exc, what=what))
            continue
        if len(data) > expected:
            report.add(label, "NOTE", T("log_tools.save_bytes_after", "has {count} byte(s) after the save, which the "
                                        "game never reads.", count=f"{len(data) - expected:,}"))
        if own:
            home = [v for v in save.villagers if v.present and not v.dead and not v.left_home]
            report.add(label, "OK", T("log_tools.save_ok", "reads as a save: generation {generation}, {count} family "
                                      "member(s) at home.", generation=save.generation, count=len(home)))
        else:
            report.add(label, "OK", T("log_tools.save_older_ok", "reads as a save (an older copy, which the game never "
                                      "loads)."))
    return found


def _check_menu(report: Report, folder: Path, slot: int, data: bytes) -> None:
    path = rename.options_path(folder)
    try:
        options = _read(path)
    except OSError as exc:
        report.add(path.name, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    if options is None:
        report.add(path.name, "NOTE", T("log_tools.menu_missing", "is not there; the game makes it again at its next "
                                        "start."))
        return
    menu, own = rename.menu_name(options, slot), rename.save_name(data)
    if menu is None:
        report.add(path.name, "NOTE", T("log_tools.menu_not_options", "is not an options file this tool can read; the "
                                        "game makes the slot menu again from the saves at its next start."))
    elif own is not None and menu != own:
        report.add(path.name, "NOTE", T("log_tools.menu_differs", "the slot menu says \"{menu}\" for Save {slot}, the "
                                        "save \"{save}\"; the game puts the slot menu right from the saves at its next "
                                        "start.", menu=menu, slot=slot, save=own))
    else:
        report.add(path.name, "OK", T("log_tools.menu_ok", "the slot menu's name for Save {slot} is the save's.",
                                      slot=slot))


def out_of_range(data: bytes, tr=T) -> list[tuple[int, int, int, str, str]]:
    """(file offset, value, the value the game would keep, whose, what) of every value of a family member in the save
    (a record the game holds: present) outside its range. ``tr``: the words of a nameless "whose" (E for the logs)."""
    header = save_format.parse_header(data)
    save = save_format.parse_save(data)
    out = []
    for v in save.villagers:
        if not v.present:
            continue
        base = header.size + save_format.GS_VILLAGERS - save_format.GS_BASE + v.slot * save_format.VILLAGER_RECORD
        for off, what, low, high in RANGES:
            at = base + STATE_AT + off
            value = struct.unpack_from("<i", data, at)[0]
            if value < low or value > high:
                out.append((at, value, max(low, min(high, value)),
                            v.name or tr("log_tools.no_name_slot", "(no name, slot {slot})", slot=v.slot), what))
    return out


def _reset_line(tr, who: str, what: str, value: int, fixed: int) -> str:
    return tr("log_tools.reset_line", "{who}: {what} {value}, which the game keeps within its range; reset to {fixed}",
              who=who, what=tr(what), value=f"{value:,}", fixed=f"{fixed:,}")


def _check_ranges(report: Report, path: Path, data: bytes) -> Repair | None:
    label = T("log_tools.file_values", "{file} (values)", file=path.name)
    try:
        bad = out_of_range(data)
        bad_english = out_of_range(data, E)
    except (save_format.SaveFormatError, struct.error, ValueError) as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return None
    if not bad:
        report.add(label, "OK", T("log_tools.values_ok", "every family member's health, needs, moods, fertility and "
                                  "\"Wants kids?\" are within the game's ranges."))
        return None
    updated = bytearray(data)
    lines, log_lines = [], []
    for (at, value, fixed, who, what), english in zip(bad, bad_english):
        struct.pack_into("<i", updated, at, fixed)
        line = _reset_line(T, who, what, value, fixed)
        lines.append(line)
        log_lines.append(_reset_line(E, english[3], what, value, fixed))
        report.add(label, "WRONG", T("log_tools.reset_wrong", "{line} by Repair Saves & Logs (repairable).", line=line))
    return Repair("reset_values", T(RESET_VALUES_LABEL), lines, [Change(path, data, bytes(updated))],
                  log_title=E(RESET_VALUES_LABEL), log_lines=log_lines)


@dataclass
class _Log:
    entries: list = field(default_factory=list)          # every record of every file, in order
    names: set = field(default_factory=set)              # every whole name the log writes
    files: int = 0


def _looks(e) -> list[tuple[str, str, str]]:
    """(name, head, body) of each person a record names with their looks."""
    out = []
    if e.get("Name") is not None and e.get("Head") is not None and e.get("Body") is not None:
        out.append((e.get("Name"), e.get("Head"), e.get("Body")))
    for label, value, sub in e.fields:
        if "Head" in sub and "Body" in sub:
            out.append((value, sub["Head"], sub["Body"]))
    return out


def _check_history(report: Report, folder: Path, slot: int) -> tuple[_Log | None, Repair | None]:
    paths = history.files(folder, slot)
    label_root = _history_label(folder, slot)
    # A log, or a folder on its way, that is a link is never read (vf1_family_history.links): said as the reason,
    # not as a missing log.
    linked = history.links(folder, slot)
    for link in linked:
        report.add(_rel(folder, link), "UNCHECKED", T(HISTORY_BEHIND_A_LINK))
    if not paths and linked:
        return None, None
    if not paths:
        report.add(label_root, "UNCHECKED", T("log_tools.no_history", "there is no Family History log (the Family "
                                              "History Log patch was off, or the family has not been played with it)."))
        return None, None
    log = _Log()
    repair = Repair("end_cut_records", T(END_CUT_LABEL), log_title=E(END_CUT_LABEL), log_lines=[])
    for path in paths:
        label = _rel(folder, path)
        try:
            data = lp.long_path(path).read_bytes()
        except OSError as exc:
            report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
            continue
        log.files += 1
        body = data.rstrip(b"\0")
        trailing = len(data) - len(body)
        inner = body.count(b"\0")
        text = vf1_text.decode_lines(body)
        records = history.entries(text)
        log.entries.extend(records)
        for e in records:
            for label_, value, _sub in e.fields:
                if label_ in NAME_LABELS and value and not value.endswith(vf1_names.MARK):
                    log.names.add(value)
        first = text.split("\n", 1)[0].rstrip("\r")
        if first.startswith("Family: "):
            m = re.match(r"^Family: (.*) \(Save \d+\)$", first)
            if m and m.group(1) != "(no name)":
                log.names.add(m.group(1))
        else:
            report.add(label, "NOTE", T("log_tools.no_family_line", "does not open with its \"Family:\" line."))
        if len(records) > RECORDS_PER_FILE:
            report.add(label, "NOTE", T("log_tools.too_many_records", "holds {count} records; the game starts a new file "
                                        "after {most}.", count=f"{len(records):,}", most=f"{RECORDS_PER_FILE:,}"))
        if inner:
            report.add(label, "NOTE", T("log_tools.nul_inside", "holds {count} NUL byte(s) inside it; the lines around "
                                        "them are read as they are.", count=f"{inner:,}"))
        ending = None
        if body and not body.endswith(b"\n"):
            ending = b"\r\n\r\n" if records else b"\r\n"
            report.add(label, "WRONG", T("log_tools.ends_mid_line", "ends in the middle of a line (the game stopped "
                                         "while writing it), so the next record would run into it: Repair Saves & Logs "
                                         "ends the line (repairable)."))
        elif records and not body.endswith(b"\n\n") and not body.endswith(b"\r\n\r\n"):
            ending = b"\r\n"
            report.add(label, "NOTE", T("log_tools.no_blank_line", "its last record has no blank line after it (the "
                                        "game stopped while writing it): Repair Saves & Logs adds it."))
        if trailing:
            report.add(label, "WRONG", T("log_tools.nul_at_end", "ends in {count} NUL byte(s) (left by a crash): Repair "
                                         "Saves & Logs takes them off (repairable).", count=f"{trailing:,}"))
            ending = ending if ending is not None else b""
        if ending is not None:
            repair.lines.append(_cut_line(T, label, trailing, ending))
            repair.log_lines.append(_cut_line(E, label, trailing, ending))
            repair.changes.append(Change(path, data, body + ending))
        elif not inner:
            report.add(label, "OK", T("log_tools.records_whole", "{count} record(s), each whole.",
                                      count=f"{len(records):,}"))
    return log, (repair if repair.changes else None)


def _cut_line(tr, label: str, trailing: int, ending: bytes) -> str:
    """What End cut-off records does to one file (``tr`` E: as the "Repaired" record writes it)."""
    if trailing:
        return (tr("log_tools.cut_nul_line_ended", "{file}: NUL bytes taken off; line ended", file=label) if ending
                else tr("log_tools.cut_nul_only", "{file}: NUL bytes taken off; nothing else changed", file=label))
    return (tr("log_tools.cut_line_ended", "{file}: line ended", file=label) if ending
            else tr("log_tools.cut_nothing", "{file}: nothing else changed", file=label))


def family_part(entries: list) -> list:
    """The records of the family in the save: those after the last Evict Family or Start Over."""
    start = 0
    for i, e in enumerate(entries):
        if e.kind in ("Evict Family", "Start Over"):
            start = i + 1
    return entries[start:]


def _check_history_against_save(report: Report, folder: Path, slot: int, log: _Log, save) -> None:
    label = T("log_tools.file_against_save", "{folder} (against the save)",
              folder=_history_label(folder, slot))
    part = family_part(log.entries)
    numbers: dict[tuple[str, int], int] = {}
    for e in log.entries:
        numbers[(e.kind, e.number)] = numbers.get((e.kind, e.number), 0) + 1
    twice = sorted(f"{kind} {n}" for (kind, n), count in numbers.items() if count > 1)
    if twice:
        report.add(label, "NOTE", T("log_tools.numbers_twice", "record numbers used more than once: {records} (kept "
                                    "as they are; a repeat is not a lost record).", records=_names(twice)))
    named = set()
    for e in part:
        for name, head, body in _looks(e):
            named.add((name, head.strip(), body.strip()))
    living = [v for v in save.villagers if v.present and not v.dead]
    missing = [v.name for v in living if (v.name, str(v.head), str(v.body)) not in named]
    if missing:
        report.add(label, "NOTE", T("log_tools.members_no_record", "{count} family member(s) in the save have no "
                                    "record in the log (it began after they joined, or the patch was off then): "
                                    "{names}.", count=len(missing), names=_names(missing)))
    else:
        report.add(label, "OK", T("log_tools.members_recorded", "every family member in the save ({count}) has a record "
                                  "in the log.", count=len(living)))
    alive = {(v.name, str(v.head), str(v.body)) for v in living}
    for i, e in enumerate(part):
        if e.kind != "Death":
            continue
        key = (e.get("Name", ""), (e.get("Head") or "").strip(), (e.get("Body") or "").strip())
        revived = any(later.kind == "Revived" and (later.get("Name", ""), (later.get("Head") or "").strip(),
                                                    (later.get("Body") or "").strip()) == key for later in part[i + 1:])
        if key in alive and not revived:
            report.add(label, "NOTE", T("log_tools.dead_but_alive", "{name} is recorded as dead (Death {number}) but "
                                        "is alive in the save (a namesake with the same looks, or a backup restored).",
                                        name=key[0], number=e.number))
    generations = [g for e in part if (g := e.generation()) is not None]
    if generations and save.generation:
        top = max(generations)
        if top > save.generation:
            report.add(label, "NOTE", T("log_tools.log_ahead", "the log reaches generation {log}, the save {save} (the "
                                        "log is ahead of the save: the game was closed without saving, or a backup was "
                                        "restored).", log=top, save=save.generation))
        elif top < save.generation:
            report.add(label, "NOTE", T("log_tools.log_behind", "the log reaches generation {log}, the save {save} (the "
                                        "log began later, or the patch was off for a generation).", log=top,
                                        save=save.generation))
        else:
            report.add(label, "OK", T("log_tools.log_same", "the log and the save are both at generation {generation}.",
                                      generation=top))


def short_form_of(full: str, short: str, room: int) -> bool:
    """True when ``short`` is the short form the game makes of ``full`` for a field of ``room`` bytes (vf1_names.
    short_form: the longest start that fits, trailing spaces dropped, then "..." or "<n>...")."""
    mark = vf1_names.MARK
    if full == short or not short.endswith(mark) or len(vf1_text.encode(full)) <= room:
        return False
    number = re.search(r"(\d*)" + re.escape(mark) + r"$", short)
    tails = ([f"{number.group(1)}{mark}"] if number and number.group(1) else []) + [mark]
    for tail in tails:
        if len(tail) > room:
            continue
        if vf1_text.cut_to_bytes(full, room - len(tail)).rstrip(" ") + tail == short:
            return True
    return False


def _short_forms(data: bytes) -> list[tuple[str, int]]:
    """Every name the save stores as a short form, with the room of its field."""
    save = save_format.parse_save(data)
    out: dict[str, int] = {}
    if save.family_name.endswith(vf1_names.MARK):
        out[save.family_name] = vf1_names.FAMILY_ROOM
    names = [v.name for v in save.villagers if v.present]
    for record in save.family_records:
        names += [p.name for p in [record.parent1, record.parent2] + list(record.children) if p.used]
    for name in names:
        if name.endswith(vf1_names.MARK):
            out.setdefault(name, vf1_names.MEMBER_ROOM)
    return list(out.items())


def _check_names(report: Report, folder: Path, slot: int, data: bytes, log: _Log | None) -> Repair | None:
    path = vf1_names.names_path(folder, slot)
    label = _rel(folder, path)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return None
    entries: list = []
    if raw is not None:
        text = raw.decode("utf-8", errors="replace")
        lines = [line for line in text.split("\n")]
        if not lines or lines[0].rstrip("\r") not in (vf1_names.HEADER, vf1_names.HEADER_V1):
            report.add(label, "WRONG", T("log_tools.not_names_file", "is not a Names file (its first line is not the "
                                         "header), so no whole name in it is read; Restore Saves can put back a backup "
                                         "of it (not repairable here)."))
            return None
        entries = vf1_names.parse(raw)
        records = [line for line in lines[1:] if line.rstrip("\r")]
        damaged = len(records) - len(entries)
        if damaged > 0:
            report.add(label, "NOTE", T("log_tools.names_damaged", "{count} line(s) are damaged (cut short or run into "
                                        "another) or repeat a short form, and are skipped; they are left as they are.",
                                        count=damaged))
        else:
            report.add(label, "OK", T("log_tools.names_ok", "{count} whole name(s), every line whole.",
                                      count=len(entries)))
    try:
        shorts = _short_forms(data)
    except (save_format.SaveFormatError, struct.error, ValueError):
        return None
    book = vf1_names.Book(folder)
    lost = [(short, room) for short, room in shorts if book.full(slot, short) == short]
    if not lost:
        if raw is None and shorts:
            report.add(label, "OK", T("log_tools.short_forms_ok", "every short form in the save has its whole name."))
        return None
    repair = Repair("restore_whole_names", T(WHOLE_NAMES_LABEL), log_title=E(WHOLE_NAMES_LABEL), log_lines=[])
    added: list[vf1_names.Entry] = []
    for short, room in lost:
        candidates = sorted(n for n in (log.names if log else ()) if short_form_of(n, short, room))
        if len(candidates) == 1:
            added.append(vf1_names.Entry(short, room, candidates[0]))
            for tr, into in ((T, repair.lines), (E, repair.log_lines)):
                into.append(tr("log_tools.whole_name_line", "\"{short}\" is \"{whole}\" (the Family History log)",
                               short=short, whole=candidates[0]))
            report.add(label, "NOTE", T("log_tools.short_form_restorable", "\"{short}\" is a short form with no line "
                                        "here, so the game shows it short; the Family History log names \"{whole}\": "
                                        "Repair Saves & Logs restores it.", short=short, whole=candidates[0]))
        elif candidates:
            report.add(label, "NOTE", T("log_tools.short_form_several", "\"{short}\" is a short form with no line here; "
                                        "the log names {count} whole names it could be ({names}), so it is left as it "
                                        "is.", short=short, count=len(candidates), names=_names(candidates, 4)))
        else:
            report.add(label, "NOTE", T("log_tools.short_form_unknown", "\"{short}\" is a short form with no line here, "
                                        "and no log holds its whole name; the game shows it short.", short=short))
    if not added:
        return None
    base = raw if raw is not None else (vf1_names.HEADER + "\n").encode("utf-8")
    if not base.endswith(b"\n"):
        base += b"\n"
    if base.split(b"\n", 1)[0].rstrip(b"\r") == vf1_names.HEADER_V1.encode("utf-8"):
        # an older file, kept as it is: its own records have no CRC, so the added ones have none either
        lines = "".join(f"{e.short}\t{e.room}\t{e.full}\n" for e in added)
    else:
        lines = "".join(vf1_names.render_record(e) + "\n" for e in added)
    updated = base + lines.encode("utf-8")
    if vf1_names.parse(updated)[-len(added):] != added:
        return None                               # the file would not read them back (a short form there already)
    repair.changes.append(Change(path, raw, updated))
    return repair


def _check_sidecars(report: Report, folder: Path, slot: int, saves: dict[int, bytes]) -> Repair | None:
    repair = Repair("set_aside", T(SET_ASIDE_LABEL), log_title=E(SET_ASIDE_LABEL), log_lines=[])
    for kind, what in SIDECARS:
        what = T(what)
        # each file wherever it is (vf1_save_layout.places): the older layout's folder, the save's own, or both
        for number, path in ((n, p) for n in (slot, slot + 20, slot + 40)
                             for p in layout.places(folder, kind, f"{save_format.SAVE_PREFIX}{n}.ldw.dat")):
            label = _rel(folder, path)
            try:
                data = _read(path)
            except OSError as exc:
                report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
                continue
            if data is None:
                continue
            key = gen.sidecar_key(data)
            if key is None:
                report.add(label, "WRONG", T("log_tools.sidecar_damaged", "the {what} is damaged, so the game cannot "
                                             "read it: Repair Saves & Logs sets it aside, never deleted (repairable; "
                                             "the game does the same at its next load).", what=what))
                aside = _aside(path)
                repair.lines.append(f"{label} -> {aside.name}")
                repair.log_lines.append(f"{label} -> {aside.name}")
                repair.changes.append(Change(path, data, None, aside))
                continue
            save = saves.get(number)
            if save is None:
                report.add(label, "NOTE", T("log_tools.sidecar_no_save", "the {what} belongs to {save}, which is not "
                                            "there; the game never reads it.", what=what,
                                            save=save_path(folder, number).name))
            elif key == (gen.fnv1a64(save), len(save)):
                report.add(label, "OK", T("log_tools.sidecar_ok", "the {what} describes the save beside it.", what=what))
            else:
                report.add(label, "NOTE", T("log_tools.sidecar_other_save", "the {what} describes another version of "
                                            "{save} (one written before it, or a backup), so the game does not use it "
                                            "for this save; it is left as it is.", what=what,
                                            save=save_path(folder, number).name))
        for where in layout.kind_folders(folder, kind, slot):
            aside = sorted(p.name for p in lp.glob(where, "*.unreadable-*.dat")
                           if (layout.long_name(folder, p, kind) or "").casefold().startswith(
                               f"{save_format.SAVE_PREFIX}{slot}.ldw.".casefold()))
            if aside:
                report.add(_rel(folder, where), "NOTE", T(
                    "log_tools.set_aside_earlier", "{count} damaged file(s) set aside earlier are kept, never deleted: "
                    "{names}.", count=len(aside), names=_names(aside, 4)))
    return repair if repair.changes else None


def _check_last_names(report: Report, folder: Path, slot: int) -> None:
    try:
        path = last_names.record_path(folder, slot)
    except last_names.NoteUnreadable as exc:     # which file the family uses is not known now: nothing is read
        report.add(_rel(folder, last_names.fresh_base(folder, slot)), "UNCHECKED",
                   T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    label = _rel(folder, path)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    if raw is None:
        return
    record = last_names.parse(raw)
    if record is None:
        report.add(label, "WRONG", T("log_tools.not_last_names_file", "is not a Last Names file (its first line is not "
                                     "the header, or it is not UTF-8), so the game and the patcher leave it alone and "
                                     "read no rules; Restore Saves can put back a backup of it (not repairable here)."))
        return
    seen: dict[tuple, set] = {}
    for line in raw.decode("utf-8-sig").split("\n")[1:]:
        parts = line.rstrip("\r").split("\t")
        if parts[0] == "person" and len(parts) == 6:
            seen.setdefault(tuple(parts[1:5]), set()).add(parts[5])
    clash = sorted(key[0] for key, rules in seen.items() if len(rules) > 1)
    if clash:
        report.add(label, "NOTE", T("log_tools.own_rules_clash", "two lines for one person that disagree, so neither "
                                    "own rule is used: {names}. Set it again in Last Names... to choose.",
                                    names=_names(clash)))
    if record.other:
        report.add(label, "NOTE", T("log_tools.lines_unread", "{count} line(s) nothing reads; they are kept as they "
                                    "are.", count=len(record.other)))
    if not clash and not record.other:
        report.add(label, "OK", T("log_tools.last_names_ok", "the family's rule ({rule}), {own} own rule(s) and {used} "
                                  "last name(s) used.", rule=T(last_names.FAMILY_RULES[record.family_rule]),
                                  own=len(record.own), used=len(record.used)))
    # Wrong last names (the Virtual Villagers patcher's check): the ones the family's rules do not give.
    import vf1_tree_last_names as tree_names
    try:
        wrong = tree_names.check_wrong(folder, slot)
    except (gen.GenealogyError, OSError, ValueError) as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    if wrong:
        report.add(label, "NOTE", T(
            "log_tools.wrong_last_names", "{count} last name(s) are not what the rules give: {people}. The Tools tab's "
            "Last Names... window, Fix wrong last names, puts them right.", count=len(wrong),
            people=_names([f"{name} ({want.mark()})" for name, want in wrong])))


def _check_statistics(report: Report, folder: Path, slot: int) -> None:
    state, table = (layout.slot_place(folder, slot, "Statistics", f"Family Statistics{end}") for end in (".dat", ".txt"))
    root = state.parent
    label = _rel(folder, state)
    try:
        raw = _read(state)
    except OSError as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    if raw is None:
        if lp.long_path(table).is_file():
            report.add(label, "NOTE", T("log_tools.statistics_missing", "is not there beside {file}; the "
                                        "game writes it again at its next save.", file=table.name))
        return
    first = raw.split(b"\n", 1)[0].rstrip(b"\r").decode("utf-8", errors="replace")
    if first != STATISTICS_HEADER:
        report.add(label, "NOTE", T("log_tools.statistics_not_read", "is not a Family Statistics state file the game "
                                    "reads; at its next save the game sets it aside (never deleted) and starts the "
                                    "statistics again."))
    else:
        report.add(label, "OK", T("log_tools.statistics_ok", "the state file's version line is right."))
    left = sorted(p.name for p in lp.glob(root, f"{state.stem}*.tmp"))
    if left:
        report.add(_rel(folder, root), "NOTE", T("log_tools.statistics_tmp", "{count} temporary file(s) left by a save "
                                                 "that was cut off: {names}; the game never reads them.",
                                                 count=len(left), names=_names(left, 4)))


def _check_slot_ini(report: Report, folder: Path, slot: int) -> None:
    path = layout.route(layout.older_place(folder, "", f"Slot {slot}.ini"))
    label = _rel(folder, path)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    if raw is None:
        return
    if b"\0" in raw:
        report.add(label, "NOTE", T("log_tools.ini_nul", "holds NUL bytes (left by a crash); the game reads what it can "
                                    "of it and writes it again at its next save."))
        return
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        parser.read_string(raw.decode("latin-1"))
    except configparser.Error as exc:
        report.add(label, "NOTE", T("log_tools.ini_not_whole", "is not a settings file Windows reads in full ({error}); "
                                    "the game writes it again at its next save.", error=exc.__class__.__name__))
        return
    report.add(label, "OK", T("log_tools.ini_ok", "{count} section(s).", count=len(parser.sections())))


def _check_game_log(report: Report, folder: Path) -> None:
    path = Path(folder) / save_backup.ENGINE_LOG
    label = T("log_tools.file_game_log", "{file} (the game's own log, every family)", file=path.name)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", T("log_tools.unreadable", "could not be read ({error})", error=exc))
        return
    rolled = sorted(lp.glob(Path(folder), "ldwLog *.txt"))
    if raw is None:
        report.add(label, "UNCHECKED", T("log_tools.game_log_missing", "is not there (the game has not written it "
                                         "yet)."))
        return
    nul = raw.count(b"\0")
    if nul:
        report.add(label, "NOTE", T("log_tools.game_log_nul", "holds {count} NUL byte(s) (left by a crash); the lines "
                                    "around them are kept.", count=f"{nul:,}"))
    elif rolled:
        report.add(label, "OK", T("log_tools.game_log_older", "{size}, and {count} older file(s) kept beside it.",
                                  size=save_backup.describe_size(len(raw)), count=len(rolled)))
    else:
        report.add(label, "OK", T("log_tools.game_log_ok", "{size}.", size=save_backup.describe_size(len(raw))))


# ---------------------------------------------------------------------------
# Check Saves & Logs
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# The kinds of check: a registry, so a new kind drops in (the owner picks more from the Virtual Villagers patcher's
# list later). Each kind checks (adding its lines to the report) and, when it can put something right or add what
# older records lack, returns the Repair Saves & Logs row for it; its changes are written by repair().
# ---------------------------------------------------------------------------


@dataclass
class Context:
    """What the checks share for one slot (filled in as they run)."""
    folder: Path
    slot: int
    report: Report
    saves: dict[int, bytes] = field(default_factory=dict)
    data: bytes | None = None          # the save the game loads
    save: object = None                # it, parsed (None when it cannot be read)
    log: object = None                 # the Family History log (_Log), when there is one
    notes: dict[str, str] = field(default_factory=dict)    # kind id -> why it has nothing to do (its gray note)
    renamed_now: frozenset = frozenset()   # (old, new) names this repair gave, its record not yet written
    number_order: str = "appearance"   # Number duplicate names' order (vf1_genealogy.NUMBER_ORDERS)
    answers: dict = field(default_factory=dict)            # question id -> the player's answer (English), this Repair
    questions: dict = field(default_factory=dict)          # kind id -> the questions it asks the player


@dataclass(frozen=True)
class Kind:
    id: str
    label: str                         # the checklist's words
    run: object                        # run(Context) -> Repair | None
    default: bool = True               # ticked when the checklist opens
    addition: bool = False             # adds what older records lack
    none: str = W("log_tools.none.default", "nothing to do.")   # the gray note when it finds nothing (a kind may say
                                                                    # more: Context.notes)
    noun: bool = False                 # the label names what is added (its row says "Add <label>: N decided")
    renames: bool = False              # renames family members: planned again on the files the repairs before it
                                       # left, as an addition is; never asked about by the close-time check
    adds: str = ""                     # a noun kind's row in its own words: "Add ...: {count} decided"


def _kind_ranges(ctx: Context) -> Repair | None:
    if ctx.save is None:
        return None
    fix = _check_ranges(ctx.report, save_path(ctx.folder, ctx.slot), ctx.data)
    if fix is not None:
        fix.changes += [Change(path, now, rekeyed) for path, now, rekeyed
                        in gen.children_rekeys(ctx.folder, ctx.slot, [(ctx.data, fix.changes[0].updated)])]
    return fix


def _kind_history(ctx: Context) -> Repair | None:
    ctx.log, cut = _check_history(ctx.report, ctx.folder, ctx.slot)
    if ctx.log is not None and ctx.save is not None:
        book = vf1_names.Book(ctx.folder)
        whole = save_format.with_whole_names(ctx.save, lambda s: book.full(ctx.slot, s))
        _check_history_against_save(ctx.report, ctx.folder, ctx.slot, ctx.log, whole)
    return cut


def _kind_names(ctx: Context) -> Repair | None:
    return _check_names(ctx.report, ctx.folder, ctx.slot, ctx.data, ctx.log) if ctx.save is not None else None


def _kind_sidecars(ctx: Context) -> Repair | None:
    return _check_sidecars(ctx.report, ctx.folder, ctx.slot, ctx.saves)


def _rename_changes(ctx: Context, work) -> list[Change]:
    """The files a rename planned by vf1_last_names (plan_everyone) writes, as Repair's changes: the save and its
    older copies, every data file (re-matched to the new save), the Family History log, the Family Tree Maker's files,
    then the Names file (a long name's whole name) and the Last Names file."""
    changes = [Change(c.path, c.original, c.updated) for c in work.changes]
    if work.names:
        path = vf1_names.names_path(ctx.folder, ctx.slot)
        before = _read(path)
        old = vf1_names.parse(before) if before is not None else []
        changes.append(Change(path, before, vf1_names.render(vf1_names.merged(old, work.names))))
    if work.record is not None:
        path = last_names.record_path(ctx.folder, ctx.slot)
        before = _read(path)
        after = last_names.render(work.record)
        if after != before:
            changes.append(Change(path, before, after))
    return changes


def _kind_cut_names(ctx: Context) -> Repair | None:
    """Restore names the Details screen cut short (vf1_cut_names): each living family member's cut name, and the
    whole name the Family History log keeps."""
    import vf1_cut_names as cut_names
    label = T("log_tools.file_cut_names", "{folder} (names the Details screen cut short)",
              folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[cut_names.KIND_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    if ctx.log is None and history.links(ctx.folder, ctx.slot):
        ctx.notes[cut_names.KIND_ID] = T(HISTORY_BEHIND_A_LINK)
        return None
    if ctx.log is None:
        ctx.notes[cut_names.KIND_ID] = T("log_tools.no_log_for_whole_names", "there is no Family History log to find "
                                         "the whole names in.")
        return None
    try:
        found = cut_names.find(ctx.folder, ctx.slot, ctx.log.entries)
    except (OSError, ValueError, struct.error, save_format.SaveFormatError) as exc:
        ctx.report.add(label, "UNCHECKED", T("log_tools.cut_names_unreadable", "could not be read ({error}).", error=exc))
        ctx.notes[cut_names.KIND_ID] = T("log_tools.not_checked_file", "not checked: a file could not be read "
                                         "({error}).", error=exc)
        return None
    for note in found.notes:
        ctx.report.add(label, "NOTE", T("log_tools.left_note", "left as it is: {note}.", note=note))
    if not found.cuts:
        if not found.notes:
            ctx.report.add(label, "OK", T("log_tools.cut_names_ok", "no name in the save is one the Details screen cut "
                                          "short from a whole name in the log."))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.cut_names_found", "{count} {count: one=name | other=names} in the save "
                                    "are what the original game's Details screen left of a whole name the log keeps "
                                    "for the same looks and sex: {names}. Repair Saves & Logs can restore them.",
                                    count=len(found.cuts),
                                    names=_names(f"{c.member.name} -> {c.full}" for c in found.cuts)))
    try:
        work = last_names.plan_everyone(ctx.folder, ctx.slot, found.renamed)
    except last_names.NothingToDo:
        return None
    except (last_names.LastNamesError, OSError) as exc:
        ctx.report.add(label, "NOTE", T("log_tools.cut_names_not_now", "the whole names cannot be restored now "
                                        "({error}).", error=exc))
        ctx.notes[cut_names.KIND_ID] = T("log_tools.not_offered", "not offered: {error}", error=exc)
        return None
    lines, log_lines = [], []
    for tr, into, notes in ((T, lines, found.notes), (E, log_lines, found.log_notes)):
        into += [c.line(tr) for c in found.cuts] + [tr("log_tools.left_line", "Left as it is: {note}.", note=n)
                                                    for n in notes]
        into.append(tr("log_tools.cut_names_go", "The whole names go into the save and its older copies, every data "
                       "file, the Family History log, the Family Tree Maker's files, the Names file and the Last Names "
                       "file."))
    return Repair(cut_names.KIND_ID, T(cut_names.LABEL), lines, _rename_changes(ctx, work), count=len(found.cuts),
                  log_title=E(cut_names.LABEL), log_lines=log_lines)


def _kind_number_names(ctx: Context) -> Repair | None:
    """Number duplicate names (vf1_number_names): everyone the family tree knows who shares a name, numbered."""
    import vf1_number_names as number_names
    label = T("log_tools.file_duplicate_names", "Family tree (duplicate names)")
    if ctx.save is None:
        ctx.notes[number_names.KIND_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    try:
        wanted = number_names.pending(ctx.folder, ctx.slot, ctx.number_order)
    except (gen.GenealogyError, OSError, ValueError, struct.error) as exc:
        ctx.report.add(label, "UNCHECKED", T("log_tools.tree_unreadable", "the family tree could not be read "
                                             "({error}).", error=exc))
        ctx.notes[number_names.KIND_ID] = T("log_tools.not_checked_file", "not checked: a file could not be read "
                                            "({error}).", error=exc)
        return None
    for note in wanted.notes:
        ctx.report.add(label, "NOTE", T("log_tools.left_note", "left as it is: {note}.", note=note))
    if not wanted.renamed:
        if not wanted.notes:
            ctx.report.add(label, "OK", T("log_tools.number_names_ok", "no two family members share a name (or every "
                                          "namesake is numbered)."))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.number_names_found", "{count} family "
                                    "{count: one=member shares | other=members share} a name with another; Repair "
                                    "Saves & Logs can number them in the save and the logs: {names}.",
                                    count=len(wanted.renamed), names=_names(wanted.lines)))
    try:
        work = last_names.plan_everyone(ctx.folder, ctx.slot, wanted.renamed)
    except last_names.NothingToDo:
        return None
    except (last_names.LastNamesError, OSError) as exc:
        ctx.report.add(label, "NOTE", T("log_tools.number_names_not_now", "the names cannot be numbered now ({error}).",
                                        error=exc))
        ctx.notes[number_names.KIND_ID] = T("log_tools.not_offered", "not offered: {error}", error=exc)
        return None
    lines, log_lines = [], []
    for tr, into, done, notes in ((T, lines, wanted.lines, wanted.notes),
                                  (E, log_lines, wanted.log_lines, wanted.log_notes)):
        into += list(done) + [tr("log_tools.left_line", "Left as it is: {note}.", note=n) for n in notes]
        into.append(tr("log_tools.number_names_go", "The numbered names go into the save and its older copies, every "
                       "data file, the Family History log, the Family Tree Maker's files, the Names file and the Last "
                       "Names file."))
    changes = _rename_changes(ctx, work)
    # The save's Number Names file keeps every number now in use, so none is ever given again (vf1numbers.dll reads it
    # at each baby; the Virtual Villagers patcher's record_used).
    path, before, after = number_names.file_after(ctx.folder, ctx.slot, wanted)
    if after is not None:
        changes.append(Change(path, before, after))
    return Repair(number_names.KIND_ID, T(number_names.LABEL), lines, changes,
                  count=len(wanted.renamed), log_title=E(number_names.LABEL), log_lines=log_lines)


def _kind_tree_last_names(ctx: Context) -> Repair | None:
    """Give last names to everyone in the family tree (vf1_tree_last_names): who has none, and the name each gets."""
    import vf1_tree_last_names as tree_names
    if ctx.save is None:
        return None
    label = T("log_tools.file_tree_last_names", "Family tree (last names)")
    try:
        found = tree_names.suggest(ctx.folder, ctx.slot)
    except (gen.GenealogyError, OSError, ValueError) as exc:
        ctx.report.add(label, "UNCHECKED", T("log_tools.tree_unreadable", "the family tree could not be read ({error}).",
                                             error=exc))
        return None
    for skipped in found.skipped:
        ctx.report.add(label, "NOTE", T("log_tools.tree_left", "left as they are: {who}.", who=skipped))
    if not found.renamed:
        ctx.report.add(label, "OK", T("log_tools.tree_ok", "everyone in the family tree has a last name ({count}), or "
                                      "is listed above.", count=found.kept))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.tree_no_last_name", "{count} people in the family tree have no last name "
                                    "(records from before Last Names); Repair Saves & Logs can give them one "
                                    "(\"{kind}\"): {names}.", count=len(found.renamed), kind=T(tree_names.LABEL),
                                    names=_names(found.lines)))
    try:
        work = last_names.plan_everyone(ctx.folder, ctx.slot, found.renamed)
    except last_names.NothingToDo:
        return None
    except (last_names.LastNamesError, OSError) as exc:
        ctx.report.add(label, "NOTE", T("log_tools.tree_not_now", "the last names cannot be given now ({error}).",
                                        error=exc))
        return None
    changes = _rename_changes(ctx, work)
    lines = list(found.lines) + [T("log_tools.tree_left_line", "Left as they are: {who}.", who=s)
                                 for s in found.skipped]
    lines.append(T("log_tools.tree_names_go", "The new names go into the save and its older copies, every data file, "
                   "the Family History log, the Family Tree Maker's files, the Names file and the Last Names file, so "
                   "the logs keep matching the save."))
    log_lines = list(found.log_lines) + [E("log_tools.tree_left_line", "Left as they are: {who}.", who=s)
                                         for s in found.log_skipped]
    log_lines.append(E("log_tools.tree_names_go", "The new names go into the save and its older copies, every data "
                       "file, the Family History log, the Family Tree Maker's files, the Names file and the Last Names "
                       "file, so the logs keep matching the save."))
    return Repair(tree_names.KIND_ID, T(tree_names.LABEL), lines, changes,
                  count=sum(1 for line in found.log_lines if " -> " in line), log_title=E(tree_names.LABEL),
                  log_lines=log_lines)


# ---------------------------------------------------------------------------
# Missing Death records (the Virtual Villagers patcher's src/vv_missing_deaths.py; the owner, 2026-12-06: every death
# is logged, so Revive and the family tree know of it)
# ---------------------------------------------------------------------------

MISSING_DEATHS_ID = "missing_deaths"
MISSING_DEATHS_LABEL = W("log_tools.kind.missing_deaths",
                         "Death records of family members the Family Tree shows dead with none written")
MISSING_DEATHS_ADDS = W("log_tools.adds.missing_deaths", "Add death records of family members the Family Tree shows "
                        "dead with none written: {count} decided")
BACKFILLED = "backfilled, no date"
DEATH_NOTE = "Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)"
ROLES = {0: "Parent", 1: "Parent (married in)"}          # any other place in a generation's record: "Child"
# The roles as Repair Saves & Logs' list says them (ROLES are the record's own words).
ROLE_WORDS = {"Parent": W("log_tools.role.parent", "parent"),
              "Parent (married in)": W("log_tools.role.married_in", "parent (married in)"),
              "Child": W("log_tools.role.child", "child")}


@dataclass
class MissingDeath:
    name: str            # the whole name
    sex: int
    head: int
    body: int
    generation: int      # the Family Tree generation whose record holds them
    role: str            # their place in it: Parent, Parent (married in) or Child

    def lines(self) -> list[str]:
        """The record's lines, as docs/FAMILY_HISTORY.md lays out a Death record recorded afterwards."""
        return [f"  Name: {self.name}", f"  Sex: {'Female' if self.sex == 1 else 'Male'}", f"  Head: {self.head}",
                f"  Body: {self.body}", f"  Family role: {self.role}", f"  Generation: {self.generation}",
                f"  Note: {DEATH_NOTE}"]

    def describe(self, tr=T) -> str:
        """As Repair Saves & Logs lists them (``tr`` E: as its "Repaired" record writes it)."""
        sex = tr("log_tools.female", "Female") if self.sex == 1 else tr("log_tools.male", "Male")
        return tr("log_tools.missing_death", "{name} ({sex}, head {head}, body {body}): {role} of generation "
                  "{generation} in the Family Tree, which shows them dead", name=self.name, sex=sex, head=self.head,
                  body=self.body, role=tr(ROLE_WORDS.get(self.role, self.role.lower())), generation=self.generation)


def plan_missing_deaths(save, entries: list, whole_of) -> tuple[list[MissingDeath], list[str]]:
    """The family members the save's Family Tree shows dead (the game set their place to -1 at their death:
    ReportDeath, the only writer) with no Death record in the family's part of the log, and what is left as it is.
    Never guessed: a person is matched to a Death record by their name and sex (a record's head and body may differ
    from the tree's, which keeps the look they had when entered); two of one name and sex with fewer records are told
    apart by their head, or are left as they are and listed."""
    import vf1_revive_backfill as revive
    part = family_part(entries)
    recorded: dict[tuple[str, str], list[str]] = {}
    for e in part:
        if e.kind == "Death":
            recorded.setdefault((whole_of(e.get("Name", "")), e.get("Sex", "")), []).append(
                (e.get("Head") or "").strip())      # whole: an older log has a long name's short form
    groups: dict[tuple[str, str], list[MissingDeath]] = {}
    for d in revive.dead_in_tree(save):
        if revive._alive(save, d):           # alive again (Revive), or a namesake with their looks: not proved dead
            continue
        person = MissingDeath(whole_of(d.name), d.sex, d.head, d.body, d.generation, ROLES.get(d.role, "Child"))
        groups.setdefault((person.name, "Female" if d.sex == 1 else "Male"), []).append(person)
    missing, notes = [], []
    for key, people in groups.items():
        heads = recorded.get(key, [])
        if len(heads) >= len(people):
            continue
        if not heads:
            missing += people
            continue
        unmatched = [p for p in people if str(p.head) not in heads]
        if len(unmatched) == len(people) - len(heads):
            missing += unmatched
        else:
            notes.append(T("log_tools.deaths_untold", "{name}: the Family Tree shows {count} of that name and sex dead "
                           "and the log has {records} Death record(s); which one has none cannot be told, so nothing "
                           "is added", name=key[0], count=len(people), records=len(heads)))
    return missing, notes


def death_records(existing: list[Path], missing: list[MissingDeath]) -> str:
    """The records added, numbered on from the log's highest Death record."""
    number = history_notes.next_number(existing, "Death")
    out = []
    for k, person in enumerate(missing):
        out.append(f"[{BACKFILLED}] Death {number + k}\r\n" + "".join(f"{line}\r\n" for line in person.lines()) + "\r\n")
    return "".join(out)


def _log_behind_a_link(ctx: Context, kind_id: str) -> bool:
    """True (the kind's row says why) when the slot's Family History log has a link (a junction or a symbolic link) on
    its way (vf1_family_history.links): records are never added to a log through a link."""
    if not history.links(ctx.folder, ctx.slot):
        return False
    ctx.notes[kind_id] = T("log_tools.log_behind_a_link", "not added: the Family History log is reached through a link "
                           "(a junction or a symbolic link) to another place, and a log is never edited through a "
                           "link.")
    return True


def _kind_missing_deaths(ctx: Context) -> Repair | None:
    label = T("log_tools.file_death_records", "{folder} (Death records)",
              folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[MISSING_DEATHS_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    if _log_behind_a_link(ctx, MISSING_DEATHS_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[MISSING_DEATHS_ID] = T("log_tools.no_log_to_add_to", "there is no Family History log to add them to.")
        return None
    book = vf1_names.Book(ctx.folder)
    missing, notes = plan_missing_deaths(ctx.save, ctx.log.entries, lambda s: book.full(ctx.slot, s))
    for note in notes:
        ctx.report.add(label, "NOTE", note + ".")
    if not missing:
        if not notes:
            ctx.report.add(label, "OK", T("log_tools.deaths_ok", "everyone the Family Tree shows dead has a Death "
                                          "record."))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.deaths_missing", "{count} family member(s) the Family Tree shows dead "
                                    "have no Death record (they died before the Family History Log patch was on): "
                                    "{names}. Repair Saves & Logs can add them, marked as recorded afterwards.",
                                    count=len(missing), names=_names(p.name for p in missing)))
    paths = history.files(ctx.folder, ctx.slot)
    newest = paths[-1]
    try:
        data = lp.long_path(newest).read_bytes()
    except OSError as exc:
        ctx.notes[MISSING_DEATHS_ID] = T("log_tools.not_added_file", "not added: {file} could not be read ({error}).",
                                         file=newest.name, error=exc)
        return None
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + death_records(paths, missing).encode("utf-8")
    return Repair(MISSING_DEATHS_ID, T(MISSING_DEATHS_LABEL), [p.describe() for p in missing],
                  [Change(newest, data, updated)], count=len(missing), log_title=E(MISSING_DEATHS_LABEL),
                  log_lines=[p.describe(E) for p in missing])


# ---------------------------------------------------------------------------
# Missing Birth, Arrived and Marriage records (vf1_missing_joins)
# ---------------------------------------------------------------------------

MISSING_JOINS_ID = "missing_joins"
MISSING_JOINS_LABEL = W("log_tools.kind.missing_joins",
                        "Birth, arrival and marriage records of family members with none written")
MISSING_JOINS_ADDS = W("log_tools.adds.missing_joins", "Add birth, arrival and marriage records of family members with "
                       "none written: {count} decided")


def _kind_missing_joins(ctx: Context) -> Repair | None:
    import vf1_missing_joins as joins
    label = T("log_tools.file_join_records", "{folder} (Birth, Arrived and Marriage records)",
              folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[MISSING_JOINS_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    if _log_behind_a_link(ctx, MISSING_JOINS_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[MISSING_JOINS_ID] = T("log_tools.no_log_to_add_to", "there is no Family History log to add them to.")
        return None
    book = vf1_names.Book(ctx.folder)
    part, whole_of = family_part(ctx.log.entries), lambda s: book.full(ctx.slot, s)
    changed = joins.sex_changed(ctx.save, part, history.sex_changed_names(ctx.folder, ctx.slot), whole_of)
    family = gen.build_family(ctx.save, ctx.slot, data=ctx.data, sidecar=gen._sidecar(ctx.folder, ctx.slot, ctx.data),
                              sex_changed=changed)
    found, unsaid, untold = joins.plan(ctx.save, family, part, whole_of, changed)
    if unsaid:
        ctx.report.add(label, "NOTE", T("log_tools.joins_unsaid", "{count} family member(s) have no record of how they "
                                        "joined, and the save does not say whether they were born, adopted or married "
                                        "in, so nothing is added: {names}.", count=len(unsaid), names=_names(unsaid)))
    if untold:
        ctx.report.add(label, "NOTE", T("log_tools.joins_untold", "which of these names has no record of how they "
                                        "joined cannot be told (a namesake, or a name or look that changed), so nothing is "
                                        "added: {names}.", names=_names(untold)))
    if not found:
        if not unsaid and not untold:
            ctx.report.add(label, "OK", T("log_tools.joins_ok", "every family member has a record of how they joined."))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.joins_missing", "{count} family member(s) have no record of how they "
                                    "joined (the Family History Log patch was off then): {names}. Repair Saves & Logs "
                                    "can add them, marked as recorded afterwards.", count=len(found),
                                    names=_names(j.who.name for j in found)))
    paths = history.files(ctx.folder, ctx.slot)
    try:
        data = lp.long_path(paths[-1]).read_bytes()
        numbers = {kind: history_notes.next_number(paths, kind) for kind in joins.KINDS}
    except OSError as exc:
        ctx.notes[MISSING_JOINS_ID] = T("log_tools.not_added_log", "not added: the log could not be read ({error}).",
                                        error=exc)
        return None
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + joins.records(numbers, found).encode("utf-8")
    return Repair(MISSING_JOINS_ID, T(MISSING_JOINS_LABEL), [j.describe() for j in found],
                  [Change(paths[-1], data, updated)], count=len(found), log_title=E(MISSING_JOINS_LABEL),
                  log_lines=[j.describe(E) for j in found])


# ---------------------------------------------------------------------------
# Revive records (the Virtual Villagers patcher runs its src/vv_revive_backfill.py inside Repair Saves & Logs): the
# Add Earlier Deaths to Revive backfill (vf1_revive_backfill), for this slot's saves only
# ---------------------------------------------------------------------------

REVIVE_ID = "revive_records"
REVIVE_LABEL = W("log_tools.kind.revive_records", "Revive records of family members who died with none made")
REVIVE_ADDS = W("log_tools.adds.revive_records", "Add revive records of family members who died with none made: "
                "{count} decided")


def _kind_revive(ctx: Context) -> Repair | None:
    import vf1_revive_backfill as revive
    label = T("log_tools.file_revive", "{folder} (family members who died)",
              folder=_rel(ctx.folder, revive.sidecar_path(ctx.folder, ctx.slot).parent))
    if ctx.save is None:
        ctx.notes[REVIVE_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    try:
        planned = revive.plan_folder(ctx.folder, slots=(ctx.slot,))
    except (OSError, ValueError, struct.error, revive.BackfillError) as exc:
        ctx.report.add(label, "UNCHECKED", T("log_tools.unreadable_dot", "could not be read ({error}).", error=exc))
        ctx.notes[REVIVE_ID] = T("log_tools.not_checked_file", "not checked: a file could not be read ({error}).",
                                 error=exc)
        return None
    for path, why in planned.left:
        ctx.report.add(_rel(ctx.folder, path), "NOTE", T("log_tools.revive_left", "{why} (Revive records are not added "
                                                         "to it).", why=why))
    own = revive.sidecar_path(ctx.folder, ctx.slot)
    people = [s for p in planned.planned if p.path == own for s in p.added]
    if not planned.planned:
        ctx.report.add(label, "OK", T("log_tools.revive_ok", "everyone who died has a Revive record."))
        return None
    who = [s.whole_name or s.name for s in people]
    if people:
        ctx.report.add(label, "NOTE", T("log_tools.revive_missing", "{count} who died have no Revive record: {names}. "
                                        "Repair Saves & Logs can add them (Add Earlier Deaths to Revive, for this "
                                        "family only).", count=len(people), names=_names(who)))
    lines = [revive.summary(s) for s in people]
    log_lines = [revive.summary(s, E) for s in people]
    for p in planned.planned:
        if p.path != own:
            for tr, into in ((T, lines), (E, log_lines)):
                into.append(tr("log_tools.revive_older_copy", "{save} (an older copy): {count} record(s)",
                               save=p.path.name[:-len('.dat')], count=len(p.added)))
            if not people:
                ctx.report.add(_rel(ctx.folder, p.path), "NOTE", T("log_tools.revive_older_missing", "{count} who died "
                                                                   "have no Revive record in this older copy's file.",
                                                                   count=len(p.added)))
    return Repair(REVIVE_ID, T(REVIVE_LABEL), lines, [Change(p.path, p.old, p.new) for p in planned.planned],
                  count=len(people) if people else sum(len(p.added) for p in planned.planned),
                  log_title=E(REVIVE_LABEL), log_lines=log_lines)


# ---------------------------------------------------------------------------
# Renamed records (the Virtual Villagers patcher's src/vv_log_retro_records.py plan_renames): a rename the save's older
# copies and backups prove, with none written (vf1_retro_renames)
# ---------------------------------------------------------------------------

RENAMED_ID = "logged_renames"
RENAMED_LABEL = W("log_tools.kind.logged_renames",
                  "Renamed records for family members renamed between two saves with none written")
RENAMED_ADDS = W("log_tools.adds.logged_renames", "Add renamed records for family members renamed between two saves "
                 "with none written: {count} decided")


def _kind_renamed(ctx: Context) -> Repair | None:
    import vf1_retro_renames as retro
    label = T("log_tools.file_renamed_records", "{folder} (Renamed records)",
              folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[RENAMED_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    if _log_behind_a_link(ctx, RENAMED_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[RENAMED_ID] = T("log_tools.no_log_to_add_to", "there is no Family History log to add them to.")
        return None
    try:
        found, all_copies = retro.find(ctx.folder, ctx.slot, ctx.log.entries, ctx.renamed_now)
    except (OSError, ValueError, struct.error) as exc:
        ctx.report.add(label, "UNCHECKED", T("log_tools.copies_unreadable", "the older copies of the save could not be "
                                             "read ({error}).", error=exc))
        ctx.notes[RENAMED_ID] = T("log_tools.not_checked_file", "not checked: a file could not be read ({error}).",
                                  error=exc)
        return None
    if not found:
        ctx.report.add(label, "OK", T("log_tools.renames_ok", "every rename the save's older copies and backups prove "
                                      "has a record (or there is none)."))
        return None
    ctx.report.add(label, "NOTE", T("log_tools.renames_missing", "{count} rename(s) the save's older copies and backups "
                                    "prove have no record: {names}. Repair Saves & Logs can add them, marked as "
                                    "recorded afterwards.", count=len(found),
                                    names=_names(f"{c.before.name} -> {c.after.name}" for c in found)))
    paths = history.files(ctx.folder, ctx.slot)
    try:
        data = lp.long_path(paths[-1]).read_bytes()
        number = history_notes.next_number(paths, retro.RENAMED)
    except OSError as exc:
        ctx.notes[RENAMED_ID] = T("log_tools.not_added_log", "not added: the log could not be read ({error}).",
                                  error=exc)
        return None
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + retro.records(number, found, all_copies).encode("utf-8")
    return Repair(RENAMED_ID, T(RENAMED_LABEL), [retro.describe(c, all_copies) for c in found],
                  [Change(paths[-1], data, updated)], count=len(found), log_title=E(RENAMED_LABEL),
                  log_lines=[retro.describe(c, all_copies, E) for c in found])


# ---------------------------------------------------------------------------
# Babies lost with their mother (the Virtual Villagers patcher's src/vv_log_additions.py plan_lost; vf1logs.cpp
# ReportDeathHook writes the line as the death happens)
# ---------------------------------------------------------------------------

LOST_ID = "lost_babies"
LOST_LABEL = W("log_tools.kind.lost_babies", "Babies lost with their mother (never born)")
LOST_KIND = "Lost before birth"
LOST_WHAT = "the mother died while nursing; never born"
LOST_NOTE = "Recorded afterwards (from the save: her record still holds the pregnancy)"
# The player's answer (the Virtual Villagers patcher's note, its src/vv_log_additions.py _lost_record, and whose word
# it is).
LOST_NOTE_ANSWERED = ("Recorded afterwards (her Conception had no Birth, and her Death record follows it; your answer "
                      "in Repair Saves & Logs)")
# The question's id: the kind, the mother (name, head, body) and the two records' dates (the Virtual Villagers
# patcher's key: the kind, the fact and the villager, never a line number).
LOST_QID = "lost_babies"
# A pregnancy lasts 21 age units, 20 to a year (docs/game-mechanics/spec.md section 6): a mother who died before the
# delivery died at most 2 whole years older than she was at the conception.
LOST_YEARS = 2
_LOST_HEADING = re.compile(r"^\[(?P<when>[^\]]*)\] (?P<kind>.+) (?P<n>\d+)$")


def lost_line(babies: int) -> str:
    """The Death record's line, as vf1logs.cpp writes it (the Virtual Villagers patcher's cod_lost.inc lost_line)."""
    return f"  Nursing: yes, {babies} {'baby' if babies == 1 else 'babies'} (never born: lost with their mother)"


def lost_record_lines(name: str, head, body, father, babies: int, generation: str | None,
                      note: str = LOST_NOTE) -> list[str]:
    """The "Lost before birth" record's lines, as vf1logs.cpp writes them (the Virtual Villagers patcher's cod_lost.inc
    lost_record): the mother, the father (None: unknown), the babies, what happened; then, added afterwards, its
    generation and the note (LOST_NOTE_ANSWERED when the player's answer added it)."""
    lines = [f"  Mother: {name}", f"    Head: {head}", f"    Body: {body}"]
    lines += ([f"  Father: {father[0]}", f"    Head: {father[1]}", f"    Body: {father[2]}"] if father
              else ["  Father: (unknown)"])
    lines += [f"  Babies Nursing: {babies}", f"  What happened: {LOST_WHAT}"]
    if generation:
        lines.append(f"  Generation: {generation}")
    return lines + [f"  Note: {note}"]


def _lost_count(value) -> int:
    """How many babies a babies-expected value means: 2 or 3, else one."""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return 1
    return n if n in (2, 3) else 1


def _whole_years(value) -> int | None:
    text = (value or "").strip()
    return int(text) if text.isdigit() else None


@dataclass
class _Record:
    """One record of a Family History file, with where its lines are (indexes into the file's lines)."""
    file: int
    start: int                     # its heading line
    end: int                       # its last line with a field
    head: int | None               # its top-level "  Head:" line
    entry: object                  # vf1_family_history.Entry
    nursing: bool                  # it already has a top-level "Nursing:" line


@dataclass
class LostBabies:
    record: _Record                # her Death record
    name: str
    head: str
    body: str
    babies: int
    line: bool = True              # her Death record gets its Nursing line
    lost: bool = True              # a "Lost before birth" record goes after it
    father: tuple | None = None    # (name, head, body) from her open Conception, None: unknown
    answer: str | None = None      # the player's answer that added it (LostQuestion); None: the save proves it

    def describe(self, tr=T) -> str:
        """As Repair Saves & Logs lists it (``tr`` E: as its "Repaired" record writes it)."""
        babies = (tr("log_tools.lost_one_baby", "1 baby") if self.babies == 1
                  else tr("log_tools.lost_n_babies", "{count} babies", count=self.babies))
        number = self.record.entry.number
        what = (tr("log_tools.lost_both", "Death {number} gets its Nursing line and a Lost before birth record after "
                   "it", number=number) if self.line and self.lost
                else tr("log_tools.lost_line_only", "Death {number} gets its Nursing line", number=number) if self.line
                else tr("log_tools.lost_record_only", "a Lost before birth record goes after Death {number}",
                        number=number))
        if self.answer is not None:
            what = tr("log_tools.lost_by_answer", "{what} (your answer)", what=what)
        return tr("log_tools.lost_babies", "{name} (head {head}, body {body}): died expecting {babies}; {what}",
                  name=self.name, head=self.head, body=self.body, babies=babies, what=what)


def _qid_number(value: str):
    """A head or body in a question's id as the reconciliation's ids have it: a number, or None."""
    return int(value) if value.lstrip("-").isdigit() else None


@dataclass
class LostQuestion:
    """The question the Virtual Villagers patcher asks when the records cannot settle it (its src/vv_log_additions.py
    plan_lost): "<name> (head h, body b) was expecting N babies, and no Birth follows; <why>. Were the babies lost
    with her, never born?", with one "Yes: her Death record[, age A]" per Death record that may be hers (more than one
    when namesakes share her name and looks; " (another)" tells the same words apart, as VV's do) and "Don't know (add
    nothing)". Asked in Repair Saves & Logs beside the reconciliation's questions (vf1_answered_questions.log_questions),
    its answer kept in the same Log Decisions file under `qid`."""
    qid: str
    records: list                  # the Death records that may be hers (_Record), in the log's order
    name: str
    head: str
    body: str
    babies: int
    father: tuple | None
    ages: list                     # her age at death as each record that might have been hers says it (None: not said)
    why: object                    # why(tr): why the records cannot settle it
    # Of the records that might have been hers (`ages`), the ones still asked about, each by its place there, in
    # `records` order (None: all of them). Each Yes keeps the words the question about all of them gives it, so an
    # answer names the same record whichever of them a "Lost before birth" record leaves asked about (Codex on #320).
    shown: list | None = None

    def question(self, tr=T) -> str:
        babies = (tr("log_tools.lost_ask_one", "1 baby") if self.babies == 1
                  else tr("log_tools.lost_ask_n", "{count} babies", count=self.babies))
        return tr("log_tools.lost_question", "{name} (head {head}, body {body}) was expecting {babies}, and no Birth "
                  "follows; {why}. Were the babies lost with her, never born?", name=self.name, head=self.head,
                  body=self.body, babies=babies, why=self.why(tr))

    def text(self, tr=T) -> str:
        return self.question(tr)

    def yes_choices(self, tr=T) -> list[str]:
        """One "Yes" per record, in the records' order."""
        out: list[str] = []
        for age in self.ages:
            words = (tr("log_tools.lost_yes", "Yes: her Death record") if age is None
                     else tr("log_tools.lost_yes_age", "Yes: her Death record, age {age}", age=age))
            while words in out:
                words = tr("log_tools.lost_yes_another", "{choice} (another)", choice=words)
            out.append(words)
        return out if self.shown is None else [out[i] for i in self.shown]

    def yes(self, tr=T) -> str:
        return self.yes_choices(tr)[0]

    def choices(self, tr=T) -> list[str]:
        # The answer that adds nothing and asks again (the Virtual Villagers patcher's DONT_KNOW).
        return [*self.yes_choices(tr), tr("log_tools.lost_dont_know", "Don't know (add nothing)")]

    def chosen(self, answer: str | None):
        """The Death record the player's (English) answer names; None: none ("Don't know", or no answer)."""
        yes = self.yes_choices(E)
        return self.records[yes.index(answer)] if answer in yes else None


def _log_records(texts: list[str]) -> list[_Record]:
    """Every record of the log's files, in order, with its place."""
    out: list[_Record] = []
    for k, text in enumerate(texts):
        lines = text.split("\n")
        starts = [i for i, line in enumerate(lines) if _LOST_HEADING.match(line.rstrip("\r"))]
        for n, start in enumerate(starts):
            stop = starts[n + 1] if n + 1 < len(starts) else len(lines)
            block = [line.rstrip("\r") for line in lines[start:stop]]
            parsed = history.entries("\n".join(block))
            if not parsed:
                continue
            fields = [start + i for i, line in enumerate(block) if i and line.strip()]
            head = next((start + i for i, line in enumerate(block) if line.startswith("  Head:")), None)
            nursing = any(line.startswith("  Nursing:") for line in block)
            out.append(_Record(k, start, fields[-1] if fields else start, head, parsed[0], nursing))
    return out


def _looks_key(name, sub_or_entry) -> tuple[str, str, str]:
    return (name or "", (sub_or_entry.get("Head") or "").strip(), (sub_or_entry.get("Body") or "").strip())


def plan_lost_babies(texts: list[str], villagers, whole_of,
                     answers: dict | None = None) -> tuple[list[LostBabies], list[str], list[LostQuestion]]:
    """The Death records of mothers who died expecting that lack the babies lost with them (their Nursing line, or the
    "Lost before birth" record after them), oldest first; what is left as it is; and the questions for the player
    (``texts``: every file of the log, in order; ``villagers``: the save's villager records; ``whole_of``: a stored
    name's whole name; ``answers``: question id -> the player's answer, English, kept or given in this Repair).

    The save proves it: a dead family member's record keeps the pregnancy field it had (its only write of 0 is the
    delivery, in the physiology pass, which runs for the living only), so a dead record with it set died expecting,
    and its one Death record of that name and looks gets what it lacks. A dead record with it clear proves she was
    not: a note. When only the log hints at it (a Conception with no Birth after it, then the mother's Death, and no
    dead record of her in the save), the player is asked, as the Virtual Villagers patcher asks when its records
    cannot settle it (src/vv_log_additions.py plan_lost; the owner's answer to Q47: "Ask like VV"): her "Yes" adds
    the two, "Don't know" adds nothing and asks again. Never guessed: when namesakes share her name and looks, the
    player is asked which Death record is hers, as VV asks ("more than one record with her name and looks says she
    died"), with one "Yes" per record; a namesake who died before her Conception is not her, and the one her "Lost
    before birth" record follows is hers. A log written before its names were whole has a long name's short form: it is
    read as the whole name (as vf1_family_history.read reads it)."""
    answers = answers or {}

    def looks_key(name, sub_or_entry) -> tuple[str, str, str]:
        return _looks_key(whole_of(name or ""), sub_or_entry)
    records = _log_records(texts)
    start = 0
    for i, rec in enumerate(records):
        if rec.entry.kind in ("Evict Family", "Start Over"):
            start = i + 1
    part = records[start:]
    expecting: dict[tuple, int] = {}               # (whole name, head, body) -> babies, from a dead record
    not_expecting: set[tuple] = set()
    for v in villagers:
        if not v.name or v.health > 0:
            continue
        key = (whole_of(v.name), str(v.head), str(v.body))
        if v.pregnant_since:
            expecting[key] = _lost_count(v.babies_carried)
        else:
            not_expecting.add(key)
    # Walk the log: each Death of a mother-to-be, the open Conception it ends (its father and age), and whether a
    # "Lost before birth" record of hers follows it.
    deaths: dict[tuple, list[_Record]] = {}
    # id(Death record) -> (father or None, babies, age at conception, the Conception's date)
    conceived: dict[int, tuple] = {}
    recorded: set[int] = set()                     # id(Death record) followed by her "Lost before birth" record
    open_: dict[tuple, tuple] = {}                 # the mother's looks -> (father, babies, her age, its date)
    last_death: dict[tuple, _Record] = {}
    for rec in part:
        e = rec.entry
        if e.kind == "Conception":
            mother = e.sub("Mother")
            father = e.sub("Father")
            known = e.get("Father") not in (None, "", "(unknown)") and "Head" in father and "Body" in father
            open_[looks_key(e.get("Mother"), mother)] = (
                (whole_of(e.get("Father")), father["Head"].strip(), father["Body"].strip()) if known else None,
                _lost_count(e.get("Babies Nursing")), _whole_years(mother.get("Age at conception")), e.when)
        elif e.kind == "Birth" and not e.backfilled:   # one recorded afterwards does not say when it was
            # A man who carried a woman's baby is its Birth's Father (vf1logs.dll's parents by their sex), while his
            # Conception names him as its Mother; the Birth says so, in the Virtual Villagers patcher's words. Then
            # the Birth closes his Conception only: its Mother did not carry, and a Conception of her own stays open.
            father = e.get("Father") or ""
            carried = f"Carried by {father}, who is male (named as the Father;"
            if father and any(label == "Note" and value.startswith(carried) for label, value, _sub in e.fields):
                open_.pop(looks_key(father, e.sub("Father")), None)
            else:
                open_.pop(looks_key(e.get("Mother"), e.sub("Mother")), None)
        elif e.kind == "Divorce":
            for label in ("Family member", "Divorced"):
                open_.pop(looks_key(e.get(label), e.sub(label)), None)
        elif e.kind == "Left Home":
            open_.pop(looks_key(e.get("Name"), e), None)
        elif e.kind == "Appearance changed" and e.get("Old head") is not None and e.get("New head") is not None:
            old = (whole_of(e.get("Name") or ""), e.get("Old head", "").strip(), (e.get("Old body") or "").strip())
            if old in open_:
                open_[(old[0], e.get("New head", "").strip(), (e.get("New body") or "").strip())] = open_.pop(old)
        elif e.kind == LOST_KIND:
            death = last_death.get(looks_key(e.get("Mother"), e.sub("Mother")))
            if death is not None:
                recorded.add(id(death))
        elif e.kind == "Death":
            key = looks_key(e.get("Name"), e)
            deaths.setdefault(key, []).append(rec)
            last_death[key] = rec
            if key in open_ and not e.backfilled:
                conceived[id(rec)] = open_.pop(key)
    found: list[LostBabies] = []
    notes: list[str] = []
    questions: list[LostQuestion] = []
    order = {id(rec): i for i, rec in enumerate(part)}

    def died_at(rec: _Record) -> int | None:
        return _whole_years(rec.entry.get("Age at death"))

    def hers(key: tuple, recs: list[_Record]) -> tuple[list[_Record], _Record | None, list[_Record]]:
        """The Death records that may be hers, the one that ended her last open Conception (None: none did), and the
        records that might have been hers before any "Lost before birth" record said which (the question's id). As
        VV's plan_lost: every record of her name and looks, but "a namesake with her looks who was gone before this
        conception is not her" (one that died before it, or younger than she was at it; one that ended a Conception
        of its own is that namesake's); the one her "Lost before birth" record follows is hers."""
        ended = [r for r in recs if id(r) in conceived]
        if ended:
            base = ended[-1]
            age = conceived[id(base)][2]
            recs = [base] + [r for r in recs if order[id(r)] > order[id(base)] and id(r) not in conceived
                             and (age is None or died_at(r) is None or died_at(r) >= age)]
        else:
            base = None
        done = [r for r in recs if id(r) in recorded]
        return (done or recs), base, recs

    def namesakes(tr):
        return tr("log_tools.lost_why_namesakes", "more than one record with her name and looks says she died")

    def ask(key: tuple, recs: list[_Record], base: _Record | None, babies: int, why, every: list[_Record]) -> None:
        """Ask about ``recs`` (or carry out the answer already given). The question's id names ``every`` record that
        might have been hers, not only ``recs``: the Lost before birth record a Yes adds narrows ``recs`` to the one it
        named, and the kept Yes must still be found when her Nursing line alone goes missing (Codex on VF2 #773). Each
        Yes keeps the words the question about ``every`` record gives it ("..., age 40 (another)"), so an answer names
        the same record asked either way (Codex on #320); a Yes naming a record no longer hers is no answer."""
        father, when = (conceived[id(base)][0], conceived[id(base)][3]) if base is not None else (None, "(unknown)")
        who = (key[0], _qid_number(key[1]), _qid_number(key[2]))
        asked = f"|conceived {when}|died " + ", ".join(str(r.entry.when) for r in every)
        qid = f"{LOST_QID}|{who!r}{asked}"
        place = {id(r): i for i, r in enumerate(every)}
        question = LostQuestion(qid, recs, *key, babies, father, [died_at(r) for r in every], why,
                                [place[id(r)] for r in recs])
        # an answer kept while the question still named her by the short form her record has
        logged = (every[0].entry.get("Name") or "", *who[1:])
        answer = answers.get(qid, answers.get(f"{LOST_QID}|{logged!r}{asked}"))
        rec = question.chosen(answer)
        if rec is not None:
            line, lost = not rec.nursing, id(rec) not in recorded
            if line or lost:
                found.append(LostBabies(rec, *key, babies, line, lost, father, answer))
        elif any(not r.nursing or id(r) not in recorded for r in recs):
            questions.append(question)

    for key, babies in expecting.items():
        recs, base, every = hers(key, deaths.get(key, []))
        if len(recs) > 1:
            ask(key, recs, base, babies, namesakes, every)
            continue
        if not recs:
            continue
        rec = recs[0]
        line, lost = not rec.nursing, id(rec) not in recorded
        if line or lost:
            father = conceived[id(base)][0] if base is not None else None
            found.append(LostBabies(rec, *key, babies, line, lost, father))
    for rec in part:
        if id(rec) not in conceived:
            continue
        key = looks_key(rec.entry.get("Name"), rec.entry)
        # Her Nursing line alone does not close it: only her Lost before birth record does, as a Birth or a Lost before
        # birth record closes the Virtual Villagers patcher's (plan_lost), so a kept Yes still adds a lost one (Codex
        # on VF2 #773).
        if key in expecting or (rec.nursing and id(rec) in recorded):
            continue
        _father, babies, age, _when = conceived[id(rec)]
        if key in not_expecting:
            notes.append(T("log_tools.lost_not_expecting", "{name} (head {head}, body {body}): a Conception has no "
                           "Birth after it, but the save says she was not expecting when she died, so nothing is "
                           "added", name=key[0], head=key[1], body=key[2]))
            continue
        recs, _base, every = hers(key, [r for r in deaths.get(key, []) if r is rec or id(r) not in conceived])
        if len(recs) > 1:
            ask(key, recs, rec, babies, namesakes, every)
            continue
        # The log alone: asked, with the Virtual Villagers patcher's reasons (plan_lost's `why`).
        died = died_at(recs[0])
        if died is None or age is None:
            def why(tr):
                return tr("log_tools.lost_why_no_age", "her records do not say how old she was")
        elif died > age + LOST_YEARS:
            def why(tr, years=died - age):
                return tr("log_tools.lost_why_late", "she died {years} year(s) after it, after the baby was due (its "
                          "Birth may be missing)", years=years)
        else:
            def why(tr):
                return tr("log_tools.lost_why_log_only", "she died before they were due, but the save no longer holds "
                          "her record to prove it")
        ask(key, recs, rec, babies, why, every)
    found.sort(key=lambda p: (p.record.file, p.record.start))
    return found, notes, questions


def lost_babies_files(raws: list[bytes], planned: list[LostBabies], number: int) -> dict[int, bytes]:
    """Each file the lines go into (its index): its bytes with each Nursing line added before the record's "  Head:"
    line (where vf1logs.cpp writes it), or after its last line when it has none, and each "[backfilled, no date] Lost
    before birth <n>" record right after the Death record (``number``: the first one's; they go on from there, oldest
    first), with the file's own line ending. Nothing else changes."""
    numbers = {}
    for p in planned:
        if p.lost:
            numbers[id(p)] = number
            number += 1
    out: dict[int, bytes] = {}
    for k in sorted({p.record.file for p in planned}):
        lines = raws[k].split(b"\n")
        crlf = any(line.endswith(b"\r") for line in lines)
        end = b"\r" if crlf else b""
        for p in sorted((p for p in planned if p.record.file == k), key=lambda p: p.record.start, reverse=True):
            if p.lost:
                record = [f"[{BACKFILLED}] {LOST_KIND} {numbers[id(p)]}"]
                record += lost_record_lines(p.name, p.head, p.body, p.father, p.babies,
                                            p.record.entry.get("Generation"),
                                            LOST_NOTE if p.answer is None else LOST_NOTE_ANSWERED)
                block = [vf1_text.encode(line) + end for line in record]
                after = p.record.end + 1
                if all(not line.strip() for line in lines[after:]):
                    # The file's last record: the new one after its blank line, then the file's own ending.
                    lines[after:] = [end] + block + [end, b""]
                elif not lines[after].strip():
                    lines[after + 1:after + 1] = block + [end]
                else:
                    lines[after:after] = [end] + block
            if p.line:
                at = p.record.head if p.record.head is not None else p.record.end + 1
                lines.insert(at, vf1_text.encode(lost_line(p.babies)) + end)
        out[k] = b"\n".join(lines)
    return out


def _kind_lost_babies(ctx: Context) -> Repair | None:
    label = T("log_tools.file_lost_babies", "{folder} (babies lost with their mother)",
              folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[LOST_ID] = T("log_tools.not_checked_save", "not checked: the save could not be read.")
        return None
    if _log_behind_a_link(ctx, LOST_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[LOST_ID] = T("log_tools.no_log_to_add_to", "there is no Family History log to add them to.")
        return None
    paths = history.files(ctx.folder, ctx.slot)
    try:
        raws = [lp.long_path(p).read_bytes() for p in paths]
        number = history_notes.next_number(paths, LOST_KIND)
    except OSError as exc:
        ctx.notes[LOST_ID] = T("log_tools.not_added_log", "not added: the log could not be read ({error}).",
                               error=exc)
        return None
    book = vf1_names.Book(ctx.folder)
    # The player's answers: the ones kept in the slot's Log Decisions file (vf1_answered_questions), then the ones given
    # in this Repair (the Virtual Villagers patcher's remembered_answers, then the answers given). One kept under a
    # mother's older name is found under the name "give the name back" gave her (its alias entries in the same file),
    # as the reconciliation finds its own (canon_qid); one kept under her name now wins (Codex on VF2 #773). The
    # answers given, changed or cleared in this Repair go through the same mapping (Answered questions passes a change
    # or clear under the id it was kept under) and win over every kept one; one given under her name now wins over one
    # passed under her older name (Codex on #321).
    import vf1_answered_questions
    kept = vf1_answered_questions.answered(ctx.folder, ctx.slot)
    renamed = vf1_answered_questions.aliases(ctx.folder, ctx.slot)

    def canon(given: dict[str, str]) -> dict[str, str]:
        return {**{vf1_answered_questions.canon_qid(qid, renamed): answer for qid, answer in given.items()}, **given}

    answers = {**canon(kept), **canon(ctx.answers)}
    planned, notes, questions = plan_lost_babies([vf1_text.decode_lines(raw) for raw in raws], ctx.save.villagers,
                                                 lambda s: book.full(ctx.slot, s), answers)
    for note in notes:
        ctx.report.add(label, "NOTE", note + ".")
    for question in questions:
        ctx.report.add(label, "NOTE", T("log_tools.lost_asked", "{question} Repair Saves & Logs asks you; nothing is "
                                        "added until you answer.", question=question.question(T)))
    ctx.questions[LOST_ID] = questions
    if not planned:
        if not notes and not questions:
            ctx.report.add(label, "OK", T("log_tools.lost_ok", "every mother the save shows died expecting has the "
                                          "babies lost with her in the log (or there is none)."))
        if questions:
            ctx.notes[LOST_ID] = T("log_tools.lost_questions_note", "nothing is added unless you answer \"Yes\" "
                                   "(Answer the questions... below); \"Don't know\" adds nothing and asks again.")
        return None
    proved = [p for p in planned if p.answer is None]
    if proved:
        ctx.report.add(label, "NOTE", T("log_tools.lost_missing", "{count} mother(s) the save shows died expecting "
                                        "lack the babies lost with them in the log (the Nursing line on the Death "
                                        "record, or the Lost before birth record after it): {names}. Repair Saves & "
                                        "Logs can add them.", count=len(proved), names=_names(p.name for p in proved)))
    if len(proved) < len(planned):
        ctx.report.add(label, "NOTE", T("log_tools.lost_answered_missing", "{count} mother(s) your answers say lost "
                                        "babies with them lack them in the log: {names}. Repair Saves & Logs can add "
                                        "them.", count=len(planned) - len(proved),
                                        names=_names(p.name for p in planned if p.answer is not None)))
    updated = lost_babies_files(raws, planned, number)
    return Repair(LOST_ID, T(LOST_LABEL), [p.describe() for p in planned],
                  [Change(paths[k], raws[k], data) for k, data in updated.items()], count=len(planned),
                  log_title=E(LOST_LABEL), log_lines=[p.describe(E) for p in planned])


KINDS: tuple[Kind, ...] = (
    Kind("reset_values", RESET_VALUES_LABEL, _kind_ranges,
         none=W("log_tools.none.reset_values", "every family member's values are within the game's ranges.")),
    Kind("end_cut_records", END_CUT_LABEL, _kind_history,
         none=W("log_tools.none.end_cut_records", "every Family History record is whole (or there is no log).")),
    Kind("restore_whole_names", WHOLE_NAMES_LABEL, _kind_names,
         none=W("log_tools.none.restore_whole_names", "no short name in the save lost a whole name the logs prove.")),
    Kind("set_aside", SET_ASIDE_LABEL, _kind_sidecars,
         none=W("log_tools.none.set_aside", "every Up to 28 Children, Revive and Skin Tones file can be read.")),
    # Where the Virtual Villagers patcher runs its plan_lost: before the missing Death records and the renames. Ticked
    # when found, as its kinds are.
    Kind(LOST_ID, LOST_LABEL, _kind_lost_babies, addition=True, noun=True,
         none=W("log_tools.none.lost_babies", "no mother who died expecting is missing the babies lost with her.")),
    # The owner (2026-12-06): "retroactively fill old logs when you can too". Ticked when found, as the Virtual
    # Villagers patcher's kinds; before the renames below, so it reads the names as they were before this repair.
    Kind(RENAMED_ID, RENAMED_LABEL, _kind_renamed, addition=True, noun=True, adds=RENAMED_ADDS,
         none=W("log_tools.none.logged_renames", "every rename the save's older copies and backups prove has a "
                "record.")),
    # Beside the Death records: how each joined, when the save says it and the log does not.
    Kind(MISSING_JOINS_ID, MISSING_JOINS_LABEL, _kind_missing_joins, addition=True, noun=True, adds=MISSING_JOINS_ADDS,
         none=W("log_tools.none.missing_joins", "nobody whose way into the family the save says is missing a record.")),
    # The owner (2026-12-06): every death is logged. Ticked when found, as the Virtual Villagers patcher's kinds.
    Kind(MISSING_DEATHS_ID, MISSING_DEATHS_LABEL, _kind_missing_deaths, addition=True, noun=True,
         adds=MISSING_DEATHS_ADDS,
         none=W("log_tools.none.missing_deaths", "everyone the Family Tree shows dead has a Death record.")),
    # After the Death records, as the Virtual Villagers patcher runs its revival backfill after its records are in.
    Kind(REVIVE_ID, REVIVE_LABEL, _kind_revive, addition=True, noun=True, adds=REVIVE_ADDS,
         none=W("log_tools.none.revive_records", "everyone who died has a Revive record.")),
    # The renames, where the Virtual Villagers patcher has its rows and runs them: after every record its kinds add
    # (the Renamed records above are planned on the names as they were), then the cut names restored, the last names
    # given and the duplicate names numbered, in that order, so the numbering never works from a cut name or from a
    # name about to get its last name. The records just added are renamed with the rest.
    Kind("cut_names", vf1_cut_names.LABEL, _kind_cut_names, renames=True,
         none=W("log_tools.none.cut_names", "no name in the save was cut short by the Details screen (or none can be "
                "matched to a whole name in the log).")),
    # The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree".
    # Unticked when the checklist opens: it renames people, which the player chooses.
    Kind("tree_last_names", W("log_tools.kind.tree_last_names", "Give last names to everyone in the family tree"),
         _kind_tree_last_names, default=False, addition=True,
         none=W("log_tools.none.tree_last_names", "everyone in the family tree has a last name.")),
    # Ticked when found, as the Virtual Villagers patcher's row is.
    Kind("number_names", vf1_number_names.LABEL, _kind_number_names, renames=True,
         none=W("log_tools.none.number_names", "no two family members share a name (or every namesake is "
                "numbered).")),
)


def check(folder: Path, slot: int, renamed_now=frozenset(), number_order: str = "appearance",
          answers: dict | None = None) -> CheckResult:
    """Check one slot. Nothing is written. ``renamed_now``: (old, new) names Repair Saves & Logs has just given, whose
    record it writes after this check. ``number_order``: the order Number duplicate names numbers in
    (vf1_genealogy.NUMBER_ORDERS; the Family Tree Maker's own choice when it asks). ``answers``: question id -> the
    player's answer (English) given in this Repair, over the ones kept (CheckResult.questions: the ones still asked)."""
    folder = Path(folder)
    if slot not in SLOTS:
        raise LogToolError(T("log_tools.no_slot", "There is no save slot {slot}.", slot=slot))
    if not lp.long_path(save_path(folder, slot)).is_file():
        raise LogToolError(T("log_tools.no_family", "Save {slot} has no family in {folder} ({file} is not there).",
                             slot=slot, folder=folder.name, file=save_path(folder, slot).name))
    report = Report()
    repairs: list[Repair] = []
    ctx = Context(folder, slot, report, renamed_now=frozenset(renamed_now), number_order=number_order,
                  answers=dict(answers or {}))
    try:
        ctx.saves = _check_saves(report, folder, slot)
        ctx.data = ctx.saves.get(slot)
        family = ""
        readable = ctx.data is not None and not any(v == "WRONG" for f, v, _t in report.lines
                                                     if f == save_path(folder, slot).name)
        if readable:
            ctx.save = save_format.parse_save(ctx.data)
            family = vf1_names.Book(folder).full(slot, ctx.save.family_name)
            _check_menu(report, folder, slot, ctx.data)
        rows: list[Row] = []
        for kind in KINDS:
            fix = kind.run(ctx)
            if fix is not None:
                fix.default, fix.addition, fix.renames = kind.default, kind.addition, kind.renames
                repairs.append(fix)
            rows.append(Row(kind.id, T(kind.label), fix, ctx.notes.get(kind.id) or T(kind.none), kind.addition,
                            kind.noun, kind.adds, len(ctx.questions.get(kind.id, ()))))
        _check_last_names(report, folder, slot)
        _check_statistics(report, folder, slot)
        _check_slot_ini(report, folder, slot)
        _check_game_log(report, folder)
    except OSError as exc:
        raise LogToolError(T("log_tools.file_unreadable", "A file could not be read ({error}). If the game is saving "
                             "right now, try again in a moment. Nothing was changed.", error=exc)) from exc
    return CheckResult(folder, slot, family, report.render(), report.counts(), repairs, rows, report.tagged(),
                       [q for kind in KINDS for q in ctx.questions.get(kind.id, ())])


# ---------------------------------------------------------------------------
# Repair Saves & Logs
# ---------------------------------------------------------------------------


@dataclass
class RepairResult:
    folder: Path
    slot: int
    backup: save_backup.BackupResult
    done: list[Repair] = field(default_factory=list)
    changed: list[Path] = field(default_factory=list)


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    exe = save_backup.game_exe_name(folder)
    try:
        running = processes.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise LogToolError(T("log_tools.not_checked_running", "Could not check whether {exe} is running, so nothing "
                             "was changed ({error}).", exe=exe, error=exc)) from exc
    if running:
        raise GameRunning(T("log_tools.running", "{exe} is running.\n\nQuit the game first (from its own menu), then "
                            "choose Repair Saves & Logs again. Repair Saves & Logs never pauses or closes a game. "
                            "Nothing was changed.", exe=exe))


def _write(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` through a temporary file beside it, then read it back."""
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.repair-{uuid.uuid4().hex[:12]}.tmp")
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    finally:
        if lp.long_path(temporary).exists():
            lp.long_path(temporary).unlink()
    if lp.long_path(path).read_bytes() != data:
        raise LogToolError(T("log_tools.not_read_back", "{file} did not read back as written.", file=path.name))
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf1_save_layout)


def save_number_auto(folder: Path, slot: int, on: bool,
                     processes: save_backup.ProcessController | None = None) -> bool:
    """Repair Saves & Logs' "Number family members who share a name automatically": the save's own setting, the
    "auto" line of its Number Names file (vf1_number_names; the Virtual Villagers patcher's save_auto). Refused while
    the game runs (vf1numbers.dll reads it at each baby); the numbers the file keeps are kept with it, and a file that
    is not this patcher's is never replaced. True when it changed."""
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    _refuse_if_running(Path(folder), controller)
    if on == vf1_number_names.read_auto(folder, slot):
        return False
    path = vf1_number_names.setting_path(folder, slot)
    link = vf1_number_names.link_to(folder, slot)
    if link is not None:
        raise LogToolError(T("log_tools.number_auto_link", "{link} is a link (a junction or a symbolic link) to another "
                             "place, and nothing is ever written through a link, so the setting was not kept.",
                             link=link))
    if lp.long_path(path).exists() and vf1_number_names.read_lines(folder, slot) is None:
        raise LogToolError(T("log_tools.number_auto_not_ours", "{file} is not this patcher's file, so it was not "
                             "changed.", file=path.name))
    _write(path, vf1_number_names.render(on, vf1_number_names.read_used(folder, slot)))
    return True


def _used_change(folder: Path, slot: int) -> Change | None:
    """The save's Number Names file keeping every number a family member now carries (the Virtual Villagers patcher's
    record_used, which every Repair runs when the numbering does not), so vf1numbers.dll never gives one again, even
    once that family member is gone. None: nothing to add, the save could not be read, the file is not this
    patcher's (never replaced), or a link (a junction or a symbolic link) is on the way to it: nothing is ever written
    through one (vf1_number_names.link_to, as save_number_auto and file_after; Codex on #305)."""
    path = vf1_number_names.setting_path(folder, slot)
    if vf1_number_names.link_to(folder, slot) is not None:
        return None
    before = _read(path)
    if before is not None and vf1_number_names.read_lines(folder, slot) is None:
        return None
    try:
        village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    except (gen.GenealogyError, OSError, ValueError, struct.error):
        return None
    used = vf1_number_names.used_after(vf1_number_names.read_used(folder, slot), [p.name for p in village.known()])
    if before is None and not used:
        return None
    after = vf1_number_names.render(vf1_number_names.read_auto(folder, slot), used)
    return None if after == before else Change(path, before, after)


def back_up(folder: Path, processes: save_backup.ProcessController | None = None,
            now: datetime | None = None, slot: int | None = None) -> save_backup.BackupResult:
    """The backup every Repair Saves & Logs makes first, for a Repair with nothing (left) to repair: only "Number
    family members who share a name automatically" or the answers changed. The Virtual Villagers patcher's Repair
    backs the save folder up first whatever is ticked (vv_log_tools.approve_repair), checks again that the game is
    not running, keeps every number in use (record_used), then keeps the setting (save_number_auto). Refused while
    the game runs; ``slot``: the family whose numbers are kept."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    _refuse_if_running(folder, controller)
    try:
        backup = save_backup.copy_save_folder(folder, now or datetime.now(), suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise LogToolError(T("log_tools.backup_failed", "The backup before repairing failed, so nothing was changed. "
                             "{error}", error=exc)) from exc
    # The backup took a moment; the game may have been started meanwhile.
    _refuse_if_running(folder, controller)
    change = _used_change(folder, slot) if slot is not None else None
    if change is not None:
        try:
            _write(change.path, change.updated)
        except (OSError, LogToolError) as exc:
            raise LogToolError(T("log_tools.numbers_not_kept", "The numbers in use could not be kept ({error}). The "
                                 "backup is kept: {backup}", error=exc, backup=backup.backup_folder)) from exc
    return backup


def _undo(done: list[Change]) -> list[str]:
    problems = []
    for change in reversed(done):
        try:
            if change.moved_to is not None:
                if lp.long_path(change.moved_to).exists() and not lp.long_path(change.path).exists():
                    os.replace(lp.long_path(change.moved_to), lp.long_path(change.path))
            elif change.original is None:
                lp.long_path(change.path).unlink(missing_ok=True)
            else:
                _write(change.path, change.original)
        except (OSError, LogToolError) as exc:
            problems.append(f"{change.path.name}: {exc}")
    return problems


def _link_in_the_way(folder: Path, changes: list[Change]) -> Path | None:
    """The first link on the way to a file the changes write or move to (vf1_long_paths.link_in_the_way): the save,
    its sidecars, the Names and Last Names files and the tree file belong together, so none is written through one."""
    return lp.link_in_the_way(folder, [p for c in changes for p in (c.path, c.moved_to) if p is not None])


def repair(folder: Path, slot: int, chosen, processes: save_backup.ProcessController | None = None,
           now: datetime | None = None, number_order: str = "appearance", answers: dict | None = None) -> RepairResult:
    """Do the repairs ``chosen`` (their ids) for one slot: the game closed, the folder backed up first, every file
    written through a temporary file and read back, everything put back if anything fails. ``number_order``: the
    order Number duplicate names numbers in (the Family Tree Maker passes its own). ``answers``: question id -> the
    player's answer (English) to the questions a kind asks (CheckResult.questions), carried out as the kind plans it
    (the Virtual Villagers patcher's apply with its answers); the caller keeps them once the repair is done
    (vf1_answered_questions.keep), so a repair that fails keeps no answer."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    chosen = set(chosen)
    _refuse_if_running(folder, controller)
    planned = [r for r in check(folder, slot, number_order=number_order, answers=answers).repairs if r.id in chosen]
    if not planned:
        raise NothingToRepair(T("log_tools.nothing_to_repair", "There is nothing to repair. Nothing was changed."))
    link = _link_in_the_way(folder, [change for fix in planned for change in fix.changes])
    if link is not None:
        raise LogToolError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise LogToolError(T("log_tools.backup_failed", "The backup before repairing failed, so nothing was changed. "
                             "{error}", error=exc)) from exc
    # The backup took a moment; the game may have been started meanwhile, or saved.
    _refuse_if_running(folder, controller)
    again = [r for r in check(folder, slot, number_order=number_order, answers=answers).repairs if r.id in chosen]
    if [(r.id, r.changes) for r in again] != [(r.id, r.changes) for r in planned]:
        raise LogToolError(T("log_tools.changed_during_backup", "The files changed while the backup was made, so "
                             "nothing was repaired. Choose Repair Saves & Logs again. The backup is kept: {backup}",
                             backup=backup.backup_folder))
    done: list[Change] = []
    applied: list[Repair] = []                 # each repair as it was written (the later ones planned again)
    try:
        additions = {fix.id for fix in planned if fix.addition or fix.renames}
        for fix in _ordered(planned, additions, folder, slot, applied, number_order, answers):
            applied.append(fix)
            link = _link_in_the_way(folder, fix.changes)     # a repair planned again after the one before it
            if link is not None:
                raise LogToolError(save_backup.link_refusal(link))
            for change in fix.changes:
                now_bytes = _read(change.path)
                if now_bytes != change.original:
                    raise LogToolError(T("log_tools.changed_while_repaired", "{file} changed while it was being "
                                         "repaired.", file=change.path.name))
                done.append(change)
                if change.moved_to is not None:
                    if lp.long_path(change.moved_to).exists():
                        raise LogToolError(T("log_tools.already_there", "{file} is already there.",
                                             file=change.moved_to.name))
                    os.replace(lp.long_path(change.path), lp.long_path(change.moved_to))
                    if lp.long_path(change.moved_to).read_bytes() != change.original:
                        raise LogToolError(T("log_tools.not_read_back_as_it_was", "{file} did not read back as it "
                                             "was.", file=change.moved_to.name))
                else:
                    _write(change.path, change.updated)
        # Every number in use kept, whatever was ticked (the Virtual Villagers patcher's record_used).
        used = _used_change(folder, slot)
        if used is not None:
            done.append(used)
            _write(used.path, used.updated)
        # Read the result back through the checker: what was repaired is not offered again. The last names given here
        # are in the "Repaired" record written below, so the older copies' names are not a rename with no record. The
        # answers given in this Repair are read with it, as the repairs were planned: a kept answer changed or cleared
        # here is still in the answers file until the caller keeps the change (Codex on #315).
        after = check(folder, slot, _given(applied), number_order, answers)
        left = {r.id for r in after.repairs}
        still = [fix.title for fix in planned if fix.id in left]
        if still:
            raise LogToolError(T("log_tools.still_finds", "After repairing, the check still finds: {repairs}.",
                                 repairs="; ".join(still)))
        # Every rename done kept as an alias entry beside the player's answers (vf1_answered_questions.keep), whether
        # or not any answer is kept with it, so an answer kept under a family member's older name follows them
        # (Codex on VF2 #773; the same here). Only a new rename writes the file; a failure puts every file back.
        written = len(done)             # the answers file's changes (added below) are counted once, in aliases_kept
        aliases_kept = _keep_renames(folder, slot, after.family or None, _given(applied), done)
    except (OSError, LogToolError) as exc:
        problems = _undo(done)
        if problems:
            raise LogToolError(T("log_tools.failed_not_put_back", "The repair failed ({error}), and some files could "
                                 "not be put back: {files}. Restore Saves can put back the backup: {backup}",
                                 error=exc, files="; ".join(problems), backup=backup.backup_folder)) from exc
        raise LogToolError(T("log_tools.failed_put_back", "The repair failed ({error}); every file was put back as it "
                             "was. The backup is kept: {backup}", error=exc, backup=backup.backup_folder)) from exc
    try:
        history_notes.append(folder, slot, REPAIRED, repaired_lines(applied, backup), when,
                             history_notes.save_generation(folder, slot))
    except OSError:
        pass            # the repairs are done; a log the patcher cannot write is left as it is
    return RepairResult(folder, slot, backup, applied, [c.path for c in done[:written]] + aliases_kept)


def _keep_renames(folder: Path, slot: int, family: str | None, given: set[tuple[str, str]],
                  done: list[Change]) -> list[Path]:
    """Keep each rename of ``given`` ((old, new), _given) as an alias entry in the slot's answers file
    (vf1_answered_questions.logged_renames, then keep: one per name, never twice). Returns [the file] when it was
    written, else []. The answers file is part of the Repair: its changes are added to ``done``, so a Repair that
    fails after (or while) keeping them puts it back as it was, an unreadable file keep() moved aside moved back too
    (Codex on #324)."""
    import vf1_answered_questions
    moved = vf1_answered_questions.logged_renames(folder, slot, given)
    if not moved:
        return []
    target = vf1_answered_questions.path(folder, slot)
    before = _read(target)
    pattern = target.name + ".unreadable*"
    aside_before = set(lp.glob(target.parent, pattern)) if lp.long_path(target.parent).is_dir() else set()
    # keep() refuses a link on the way to the file and writes nothing: a refused path is never rolled back, so the
    # rollback never writes a regular file over the link (Codex on #324).
    refused = lp.link_in_the_way(folder, [target]) is not None
    existed = lp.long_path(target).exists()
    try:
        vf1_answered_questions.keep(folder, slot, family, [], {}, renamed=moved)
    finally:
        # Only what keep() changed is rolled back. Undone in reverse: the file keep() wrote removed first, then the
        # unreadable one moved back into its place.
        if not refused:
            aside = (set(lp.glob(target.parent, pattern)) - aside_before if lp.long_path(target.parent).is_dir()
                     else set())
            set_aside = next((p for p in aside if _read(p) == before), None) if before is not None else None
            if set_aside is not None:
                done.append(Change(target, before, moved_to=set_aside))
                done.append(Change(target, None))
            else:
                try:
                    changed = lp.long_path(target).exists() != existed or _read(target) != before
                except OSError:
                    changed = True          # it cannot be read back: put back as it was all the same
                if changed:
                    done.append(Change(target, before))
    return [target] if _read(target) != before else []


REPAIRED = "Repaired"


def _given(done: list[Repair]) -> set[tuple[str, str]]:
    """(old, new) of each name a repair gave ("Old -> New (why)": the last names, the cut names restored and the names
    numbered), as the "Repaired" record will say it."""
    import vf1_retro_renames as retro
    return retro.given(line for fix in done if fix.id == "tree_last_names" or fix.renames
                       for line in fix.english_lines)


def names_given(result: RepairResult) -> set[tuple[str, str]]:
    """(old, new) of each name a run of ``repair`` gave (the last names, the cut names restored and the names
    numbered): Repair Saves & Logs' answers follow the family members it renamed (vf1_answered_questions.retarget)."""
    return _given(result.done)


def repaired_lines(done: list[Repair], backup: save_backup.BackupResult) -> list[str]:
    """The Family History log's "Repaired" record of one run of Repair Saves & Logs (the owner, 2026-12-06:
    "everything is important and must be logged"): each repair done ("Repair: <title>") with each of its lines one step
    in ("Changed: <line>"), how, and the backup made first."""
    lines: list[str] = []
    for fix in done:
        lines.append(f"  Repair: {fix.english_title}")
        lines += [f"    Changed: {line}" for line in fix.english_lines]
    lines.append("  How: Repair Saves & Logs")
    lines.append(f"  Backup: {backup.backup_folder.name}")
    return lines


def _ordered(planned: list[Repair], additions: set[str], folder: Path, slot: int, applied: list[Repair] = (),
             number_order: str = "appearance", answers: dict | None = None):
    """The repairs first; then each rename and addition in KINDS order, each planned again on the files as everything
    before it left them (a repair and a rename, or two of them, may change one file: the cut names restored and the
    names numbered both go into the save, new last names and the Death records added both go into the Family History
    log, and the Revive records follow the save). Each is planned knowing the names given before it (``applied``, the
    repairs written so far), so a name just restored or numbered is not taken for a rename with no record."""
    yield from (fix for fix in planned if fix.id not in additions)
    for kind in KINDS:
        if kind.id in additions:
            fix = next((f for f in check(folder, slot, _given(list(applied)), number_order, answers).repairs
                        if f.id == kind.id), None)
            if fix is not None:
                yield fix


def describe(result: RepairResult) -> str:
    """What Repair Saves & Logs did, for its result window."""
    lines = [T("log_tools.describe", "Save {slot} ({folder}): {repairs} repair(s) done, {files} file(s) written and "
               "read back.", slot=result.slot, folder=result.folder.name, repairs=len(result.done),
               files=len(result.changed))]
    for fix in result.done:
        lines.append("")
        lines.append(T("log_tools.describe_repair", "{repair}:", repair=fix.title))
        lines += [f"  {line}" for line in fix.lines]
    lines += ["", T("log_tools.describe_backup", "Backup: {folder}", folder=result.backup.backup_folder)]
    return "\n".join(lines)
