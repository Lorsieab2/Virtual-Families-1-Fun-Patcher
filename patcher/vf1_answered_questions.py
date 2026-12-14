"""Answered questions: the read-only reconciliation's questions the player answered, kept per save slot and never asked
again (the Virtual Villagers patcher's src/vv_answered_questions.py, and its Log Decisions file,
src/vv_log_decisions.py, for Virtual Families 1).

The Virtual Villagers patcher's owner (v1.35.80): "once I answer a question it shouldn't be asked again (goes to an
answered questions section where I can change the answer)".

ASKED. Repair Saves & Logs asks every question the reconciliation (vf1_reconcile) finds, with its choices and "Don't
know (leave it)", which stays chosen until the player picks another. "Don't know" -- any answer that begins "Don't
know" -- is never kept: it is the only answer that is asked again. Any other answer is kept when Repair is pressed,
and the question is not asked again: the reconciliation shows it as a note, "You answered: ...".

THE FILE. One per save slot, the patcher's own (the game never reads it):

    <save folder>\\Virtual Families 1 Patcher\\Save <N>\\Data\\Log Checks\\
        Virtual Families 1 Log Decisions - Save <N>.json

UTF-8 JSON, as the Virtual Villagers patcher's Log Decisions file:

    {"version": 1,
     "decisions": [
       {"kind": "reconcile", "family": "<the family's name>", "field": "<the question's id>",
        "question": "<its words>", "options": ["<its choices>"], "verdict": "<the answer>",
        "edited": false, "date": "2026-12-13 10:20:30"}]}

(the words in English, as the logs are). A later answer to the same question replaces the earlier one. Written
through a temporary file moved into place; a file that cannot be read is taken as holding no answer, is never
rewritten by a change or a clear, and is moved aside (".unreadable") before a new answer is written, so what it held
may still be recovered by hand.

ANSWERED QUESTIONS (Repair Saves & Logs) lists every answer kept, newest first, with its date and whether it matches a
question now (`listing`). The player may change an answer or clear it (asked again). Nothing is written until Repair
is pressed (`keep`); the Run Log lists every answer kept, changed or cleared.

CARRIED OUT (the owner's answer to Q59, 2026-12-14: "carry out name answers like VV. Back up first, then apply the
answer to the save and the logs, matching VV's code"). One answer changes more than this file, as in the Virtual
Villagers patcher (src/vv_log_tools.py approve_repair, src/vv_reconcile.py remember and give_names_back):
"<the record's name> is right (give the name back)", to a "rename" question, gives that living family member the name
back in the save and the logs (`answer`, `give_names_back`), in the Virtual Villagers patcher's order:
  1. the save folder is backed up first, "(before last names)" (VV: vv_last_names.apply with its BACKUP_LABEL), the
     rename refused while the game runs;
  2. the name is given back through Family Members Have Last Names' renames (vf1_last_names.give_last_names, VV:
     vv_last_names.plan_renames and apply): the save and its older copies, the data files matched to them again, every
     Family History line naming them with their looks, the Family Tree Maker's files, the Names file (a long name) and
     the Last Names file, every file read back and all put back on a failure; one "Last names given" record, How
     GIVE_BACK_HOW;
  3. only then is every answer kept (`keep`). A rename that fails keeps no answer, so every question is asked again
     (VV: "a failed rename keeps no answer").
Every other answer changes nothing but this file, as before. (Until 2026-12-14 this said: "Answering never changes the
save, its copies or a log: this file is the only one written. An answer such as "give the name back" is kept, not
carried out (the Virtual Villagers patcher renames; this reconciliation only reads)." The owner's answer to Q59 changed
that.)
"""
from __future__ import annotations

import itertools
import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_genealogy as gen
import vf1_long_paths as lp
from vf1_window_text import E, T

KIND = "reconcile"                  # vf1_reconcile.DECISION_KIND: the Virtual Villagers patcher's kind
VERSION = 1
FOLDER = "Log Checks"
NAME = "Virtual Families 1 Log Decisions - Save {slot}.json"
PAGE = 40                           # rows per page of Answered questions (the Virtual Villagers patcher's)
SHORT = 160                         # a question's words in a Run Log line, at most


def path(folder: Path, slot: int) -> Path:
    """<save folder>\\Virtual Families 1 Patcher\\Save <N>\\Data\\Log Checks\\<NAME>."""
    return gen.slot_root(Path(folder), slot) / "Data" / FOLDER / NAME.format(slot=slot)


def dont_know(answer: str | None) -> bool:
    """No answer, or a "Don't know" (the only answer asked again)."""
    return not answer or answer.strip().lower().startswith("don't know")


def _read(target: Path) -> list[dict] | None:
    """The file's answers: [] when it is not there, None when it is there and cannot be read."""
    file = lp.long_path(target)
    if not file.is_file():
        return []
    try:
        data = json.loads(file.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("decisions"), list):
        return None
    return [d for d in data["decisions"] if isinstance(d, dict)]


def load(folder: Path, slot: int) -> list[dict]:
    """Every answer kept for the slot (an unreadable file holds none). Reads only."""
    return [d for d in _read(path(folder, slot)) or [] if d.get("kind") == KIND and isinstance(d.get("field"), str)]


def answered(folder: Path, slot: int) -> dict[str, str]:
    """{question id: the answer kept (its English)}, the latest of each; never a "Don't know". Reads only."""
    out: dict[str, str] = {}
    for d in sorted(load(folder, slot), key=lambda d: str(d.get("date", ""))):
        verdict = d.get("verdict")
        if isinstance(verdict, str) and not dont_know(verdict):
            out[d["field"]] = verdict
    return out


def count(folder: Path, slot: int) -> int:
    """How many answers the slot's file keeps. Reads only."""
    return len(answered(folder, slot))


# ---------------------------------------------------------------------------
# The questions, as Repair Saves & Logs asks them
# ---------------------------------------------------------------------------

@dataclass
class Question:
    """One question to ask: its words and choices in the window's language, and their English (kept in the file)."""
    qid: str
    text: str
    options: list[str]
    english: str
    options_en: list[str]
    rename: tuple | None = None     # a "rename" question's vf1_reconcile.Finding.rename: whom give_names_back renames

    def english_of(self, shown: str) -> str:
        """The English of the choice shown (a choice that is not one: as it is)."""
        return self.options_en[self.options.index(shown)] if shown in self.options else shown

    def shown_of(self, english: str) -> str:
        return self.options[self.options_en.index(english)] if english in self.options_en else english


def _question(f, text, tr=T) -> Question:
    return Question(f.qid, text, f.choices(tr), f.question(E), f.choices(E), getattr(f, "rename", None))


def questions(rec, tr=T) -> list[Question]:
    """The reconciliation's questions not answered yet, numbered as its report numbers them."""
    return [_question(f, f"{n}. {f.text(tr)}", tr) for n, f in enumerate(rec.questions, 1)]


def held_back(rec, tr=T) -> dict[str, tuple[Question, str]]:
    """The questions answered before (not asked): qid -> (the question, the answer kept: its English)."""
    return {f.qid: (_question(f, f.question(tr), tr), f.answer) for f in rec.answered}


# ---------------------------------------------------------------------------
# Answered questions: every answer kept, to change or clear
# ---------------------------------------------------------------------------

@dataclass
class Row:
    ident: str                      # the question's id
    text: str                       # the question (the window's language when it matches one now)
    answer: str                     # the answer kept (its English)
    date: str
    matches: bool                   # a question found now is this one (its answer is used, and it is not asked)
    options: list[str] = field(default_factory=list)       # its choices' English (empty: it can only be cleared)
    live: Question | None = None    # the question held back now

    def shown(self, english: str) -> str:
        """A choice's English in the window's language (as kept, when the question is not found now)."""
        return self.live.shown_of(english) if self.live is not None else english

    def status(self, tr=T) -> str:
        if self.matches:
            return tr("answers.status_matches", "Matches a question now: your answer is used, and the question is "
                      "not asked.")
        return tr("answers.status_gone", "No longer matches any question now (what it was about changed); kept, "
                  "and used again if it ever comes back.")


def listing(folder: Path, slot: int, rec=None, tr=T) -> list[Row]:
    """Every answer kept for the slot, newest first; `rec` (the reconciliation now) says which match a question."""
    held = held_back(rec, tr) if rec is not None else {}
    latest: dict[str, dict] = {}
    for d in sorted(load(folder, slot), key=lambda d: str(d.get("date", ""))):
        if isinstance(d.get("verdict"), str) and not dont_know(d["verdict"]):
            latest[d["field"]] = d
    rows = []
    for qid, d in latest.items():
        live = held.get(qid, (None, None))[0]
        options = [o for o in d.get("options") or [] if isinstance(o, str) and not dont_know(o)]
        if live is not None:
            options = [o for o in live.options_en if not dont_know(o)]
        text = live.text if live is not None else str(d.get("question") or tr(
            "answers.question_id", "Reconciliation question {id}", id=qid))
        rows.append(Row(qid, text, d["verdict"], str(d.get("date", "")), live is not None, options, live))
    return sorted(rows, key=lambda r: r.date, reverse=True)


# ---------------------------------------------------------------------------
# Writing: only when Repair is pressed
# ---------------------------------------------------------------------------

def _set_aside(target: Path) -> None:
    """An unreadable file moved beside itself (".unreadable", numbered when taken), never written over."""
    k = 0
    while True:
        aside = target.with_name(target.name + (".unreadable" if k == 0 else f".unreadable{k}"))
        if not lp.long_path(aside).exists():
            break
        k += 1
    os.replace(lp.long_path(target), lp.long_path(aside))


# Every answers file is read, changed and written under this gate: two keeps of one save's answers (Repair Saves &
# Logs and Answered questions) never lose each other's answers or meet at a temporary file.
_GATE = threading.RLock()
_TEMPORARY = itertools.count(1)             # the temporary files' numbers, never one twice in a run (under the gate)


def _write(target: Path, decisions: list[dict]) -> None:
    """Write the answers through a temporary file of this write's own, moved into place (under _GATE, from keep). A
    write that fails removes its own temporary file, and only that one."""
    lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
    # In the file's own folder (one volume for os.replace), named for this process, thread and write.
    temporary = target.with_name(f"{target.name}.{os.getpid()}-{threading.get_ident()}-{next(_TEMPORARY)}.tmp")
    data = json.dumps({"version": VERSION, "decisions": decisions}, ensure_ascii=False, indent=1) + "\n"
    try:
        lp.long_path(temporary).write_bytes(data.replace("\n", "\r\n").encode("utf-8"))
        os.replace(lp.long_path(temporary), lp.long_path(target))
    except BaseException:
        try:
            lp.long_path(temporary).unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _short(text: str) -> str:
    return text[:SHORT]


def keep(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
         changed: dict[str, str] | None = None, cleared: set[str] | None = None,
         now: datetime | None = None) -> list[str]:
    """Keep the player's answers (_keep, below), the file read, changed and written under _GATE."""
    with _GATE:
        return _keep(folder, slot, family, asked, answers, changed, cleared, now)


def _keep(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
          changed: dict[str, str] | None, cleared: set[str] | None, now: datetime | None) -> list[str]:
    """Keep the player's answers: each question of `asked` answered (answers: qid -> the English of the choice) other
    than "Don't know"; `changed` (qid -> a new answer's English) and `cleared` (qids: asked again) from Answered
    questions. Only this slot's answers file is written, and only when something changes. Returns the Run Log's
    lines (English). Raises OSError when nothing could be written (no answer is then kept)."""
    changed, cleared = dict(changed or {}), set(cleared or ())
    target = path(folder, slot)
    found = _read(target)
    if found is None:
        if changed or cleared:
            raise OSError(T("answers.unreadable", "{file} could not be read, so no answer was changed or cleared.",
                            file=target.name))
        _set_aside(target)
        found = []
    when = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    before = {d.get("field"): d for d in found if d.get("kind") == KIND}
    lines: list[str] = []
    out = list(found)
    for qid in sorted(cleared):
        old = before.get(qid)
        if old is None:
            continue
        out = [d for d in out if not (d.get("kind") == KIND and d.get("field") == qid)]
        lines.append(E("answers.log_cleared", "Answer cleared (asked again): {question} -- was: {answer}",
                       question=_short(str(old.get("question") or qid)), answer=old.get("verdict")))
    for qid, verdict in changed.items():
        old = before.get(qid)
        if old is None or qid in cleared or dont_know(verdict) or verdict == old.get("verdict"):
            continue
        out = [{**d, "verdict": verdict, "date": when} if d.get("kind") == KIND and d.get("field") == qid else d
               for d in out]
        lines.append(E("answers.log_changed", "Answer changed: {question} -- {answer} (was: {old})",
                       question=_short(str(old.get("question") or qid)), answer=verdict, old=old.get("verdict")))
    for q in asked:
        verdict = answers.get(q.qid)
        if dont_know(verdict) or verdict not in q.options_en:
            continue                    # "Don't know": nothing kept, asked again
        old = before.get(q.qid)
        if old is not None and old.get("verdict") == verdict and q.qid not in cleared:
            continue
        entry = {"kind": KIND, "family": family, "field": q.qid, "question": q.english,
                 "options": [o for o in q.options_en if not dont_know(o)], "verdict": verdict, "edited": False,
                 "date": when}
        out = [d for d in out if not (d.get("kind") == KIND and d.get("field") == q.qid)] + [entry]
        if old is not None and q.qid not in cleared:
            lines.append(E("answers.log_changed", "Answer changed: {question} -- {answer} (was: {old})",
                           question=_short(q.english), answer=verdict, old=old.get("verdict")))
        else:
            lines.append(E("answers.log_answered", "Answered: {question} -- {answer}", question=_short(q.english),
                           answer=verdict))
    if lines:
        _write(target, out)
    return lines


# ---------------------------------------------------------------------------
# Carried out: "give the name back" (the Virtual Villagers patcher's src/vv_reconcile.py remember and give_names_back)
# ---------------------------------------------------------------------------

GIVE_BACK = "(give the name back)"  # the end of the one answer carried out (vf1_reconcile's "reconcile.give_back")
# The Family History record's How (the logs stay in English).
GIVE_BACK_HOW = "Repair Saves & Logs (your answer: the name given back)"


class GiveBackError(Exception):
    """The names could not be given back: nothing was changed (or every file was put back) and no answer was kept."""


def give_backs(asked: list[Question], answers: dict[str, str]) -> dict[tuple, str]:
    """The answers carried out: each asked "rename" question answered "<the record's name> is right (give the name
    back)" -> {(the save's whole name, head, body, sex): the record's name} (the Virtual Villagers patcher's
    vv_reconcile.remember: `rename and answer.endswith("(give the name back)")`). Reads only."""
    out: dict[tuple, str] = {}
    for q in asked:
        verdict = answers.get(q.qid)
        if q.rename is None or dont_know(verdict) or verdict not in q.options_en or not verdict.endswith(GIVE_BACK):
            continue
        name, head, body, sex, old = q.rename
        out[(name, head, body, sex)] = old
    return out


def give_names_back(folder: Path, slot: int, wanted: dict[tuple, str], processes=None, now: datetime | None = None):
    """Each living family member of `wanted` ((the save's whole name, head, body, sex) -> the record's name) gets that
    name back everywhere, as the Virtual Villagers patcher's give_names_back does (vv_last_names.plan_renames and
    apply, living only): through Family Members Have Last Names' renames (vf1_last_names.give_last_names), refused
    while the game runs, the save folder backed up first ("(before last names)"), every file put back on a failure.
    Returns its vf1_last_names.Result; GiveBackError (nothing changed) otherwise."""
    import vf1_last_names as last_names
    folder = Path(folder)
    members = last_names.family_members(folder, slot)
    chosen: dict[tuple, str] = {}
    for (name, head, body, sex), old in wanted.items():
        found = [m.key for m in members
                 if (m.name, m.head, m.body) == (name, head, body) and (sex is None or m.sex == sex)]
        if len(found) != 1:
            raise GiveBackError(T("answers.give_back_not_living", "The name(s) could not be given back ({name}, head "
                                  "{head}, body {body}, is not one living member of the family in Save {slot}). "
                                  "Nothing was changed.", name=name, head=head, body=body, slot=slot))
        chosen[found[0]] = old
    try:
        return last_names.give_last_names(folder, slot, chosen, processes=processes, now=now, how=GIVE_BACK_HOW)
    except last_names.LastNamesError as exc:
        raise GiveBackError(T("answers.give_back_failed", "The name(s) could not be given back ({error}).",
                              error=exc)) from exc


@dataclass
class Answered:
    """What Repair Saves & Logs' answers did."""
    lines: list[str]                # the Run Log's lines (English): every answer kept, changed or cleared
    renamed: dict                   # (the save's whole name, head, body, sex) -> the name given back
    result: object | None = None    # the give-back's vf1_last_names.Result (its backup, the files changed); None: none


def answer(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
           changed: dict[str, str] | None = None, cleared: set[str] | None = None, processes=None,
           now: datetime | None = None) -> Answered:
    """Repair Saves & Logs' answers, carried out in the Virtual Villagers patcher's order (vv_log_tools.approve_repair,
    vv_reconcile.remember: "THE RENAMES COME FIRST"): the names given back first (give_names_back: the backup, then the
    save and the logs), then every answer kept (keep). A give-back that fails raises GiveBackError and keeps no answer,
    so every question is asked again. With no "give the name back", only the answers file is written, as before. An
    OSError from keeping the answers after the names were given back carries the give-back as its `given_back`."""
    wanted = give_backs(asked, answers)
    result = give_names_back(folder, slot, wanted, processes, now) if wanted else None
    try:
        lines = keep(folder, slot, family, asked, answers, changed, cleared, now)
    except OSError as exc:
        if result is not None:
            exc.given_back = result         # the names were given back; the caller lists them in the Run Log
        raise
    return Answered(lines, dict(result.renamed) if result is not None else {}, result)
