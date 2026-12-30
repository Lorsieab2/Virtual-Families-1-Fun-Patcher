"""Answered questions: the read-only reconciliation's questions the player answered, kept per save slot and never asked
again (the Virtual Villagers patcher's src/vv_answered_questions.py, and its Log Decisions file,
src/vv_log_decisions.py, for Virtual Families 1).

The Virtual Villagers patcher's owner (v1.35.80): "once I answer a question it shouldn't be asked again (goes to an
answered questions section where I can change the answer)".

ASKED. Repair Saves & Logs asks every question the reconciliation (vf1_reconcile) finds, with its choices and "Don't
know (leave it)", which stays chosen until the player picks another; and, beside them, the question its checklist's
"Babies lost with their mother" row asks (vf1_log_tools LostQuestion, `log_questions`; the Virtual Villagers patcher's
plan_lost question, with its "Don't know (add nothing)"), kept here the same way. "Don't know" -- any answer that
begins "Don't know" -- is never kept: it is the only answer that is asked again. Any other answer is kept when Repair
is pressed, and the question is not asked again: the reconciliation shows it as a note, "You answered: ...".

THE FILE. One per save slot, the patcher's own (the game never reads it):

    <save folder>\\Virtual Families 1 Patcher\\Save <N>\\Data\\Log Checks\\
        Virtual Families 1 Log Decisions - Save <N>.json

UTF-8 JSON, as the Virtual Villagers patcher's Log Decisions file:

    {"version": 1,
     "decisions": [
       {"kind": "reconcile", "family": "<the family's name>", "field": "<the question's id>",
        "question": "<its words>", "options": ["<its choices>"], "verdict": "<the answer>",
        "edited": false, "date": "2026-12-13 10:20:30"},
       {"kind": "answered_alias", "family": "<the family's name>", "name": "<old name>", "head": 26, "body": 8,
        "field": "<the name given back>", "verdict": "renamed", "edited": false, "date": "2026-12-14 10:00:00"}]}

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
"<the record's name> is right (give the name back)", to a "rename" question, gives that family member the name back
(`answer`, `give_names_back`), in the Virtual Villagers patcher's order:
  0. nothing is done while the game runs (GameRunningError: no answer kept);
  1. the save folder is backed up first: the backup the Repair made first, "(before repair)", one backup per Repair
     (the VF chat's parity call, 2026-12-17: one backup per Repair, as the Virtual Villagers patcher's Repair makes);
     a give-back without a Repair's backup makes
     its own, "(before last names)" (VV: vv_last_names.apply with its BACKUP_LABEL); the rename refused while the game
     runs;
  2. a living family member gets the name back through Family Members Have Last Names' renames
     (vf1_last_names.give_last_names, VV: vv_last_names.plan_renames and apply): the save and its older copies, the
     data files matched to them again, every Family History line naming them with their looks, the Family Tree Maker's
     files, the Names file (a long name) and the Last Names file, every file read back and all put back on a failure;
     one "Last names given" record, How GIVE_BACK_HOW. Anyone else gets it in the Family History log, never a Death or
     Left Home record, and in the save only as the father's or mother's name in each living child's record at home,
     and as the father a living mother at home is expecting by, that names them by name and looks; their own records
     are untouched (vf1_last_names.give_names_in_logs; VV: plan_renames with dead=False renames only the living in the
     save, but every living villager's parent and expecting-father names that name the renamed person, and skips
     Death, Disappeared and Epitaph records; the owner's answer to Q59, "Match VV", and its follow-up), How
     GIVE_BACK_PARENTS_HOW with an "In the save" line per field changed, or GIVE_BACK_LOGS_HOW when no field named them;
  3. only then is every answer kept (`keep`), each name given back with it as an alias entry (ALIAS_KIND, VV's
     _plan_answers), so an answer follows the family member it renamed (canon_qid). A rename that fails keeps no
     answer, so every question is asked again (VV: "a failed rename keeps no answer");
  4. every answer kept, changed or cleared is written in the Family History log's "Repaired" record (repaired_record:
     the Virtual Villagers patcher's Repairs log record of its answers).
Every other answer changes nothing in the save. (Until 2026-12-14 this said: "Answering never changes the
save, its copies or a log: this file is the only one written. An answer such as "give the name back" is kept, not
carried out (the Virtual Villagers patcher renames; this reconciliation only reads)." The owner's answer to Q59 changed
that.)
The babies lost with their mother are added by the Repair the answer was given in
(vf1_log_tools.repair with the answers), before the answer is kept.
"""
from __future__ import annotations

import ast
import itertools
import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_long_paths as lp
import vf1_save_layout as layout
from vf1_window_text import E, T

KIND = "reconcile"                  # vf1_reconcile.DECISION_KIND: the Virtual Villagers patcher's kind
VERSION = 1
FOLDER = "Log Checks"
NAME = "Virtual Families 1 Log Decisions - Save {slot}.json"
PAGE = 40                           # rows per page of Answered questions (the Virtual Villagers patcher's)
SHORT = 160                         # a question's words in a Run Log line, at most


def path(folder: Path, slot: int) -> Path:
    """<save folder>\\Patcher\\Save <N>\\Log Decisions.json, or its longer place "Virtual Families 1 Patcher\\
    Save <N>\\Data\\Log Checks\\<NAME>" (vf1_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Data", FOLDER, NAME.format(slot=slot))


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


# The renames the answers made ("give the name back"), kept in the same file so that every answer follows its family
# member, as the Virtual Villagers patcher keeps its own renames in its Log Decisions file (src/vv_log_decisions.py
# ALIAS_KIND, written by src/vv_last_names.py _plan_answers): {"kind": "answered_alias", "family": <the family>,
# "name": <old name>, "head": h, "body": b, "field": <new name>, "verdict": "renamed", "edited": false, "date": ...}.
# Only ever added. A reader that knows only the kind "reconcile" (load) passes over them, so every file stays readable.
ALIAS_KIND = "answered_alias"
_KEY_IN_ID = re.compile(r"\((?:'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"), (?:-?\d+|None), (?:-?\d+|None)\)")


def _aliases_of(decisions: list[dict]) -> dict[tuple, tuple]:
    out = {}
    for d in decisions:
        if d.get("kind") == ALIAS_KIND and isinstance(d.get("name"), str) and isinstance(d.get("field"), str):
            out[(d["name"], d.get("head"), d.get("body"))] = (d["field"], d.get("head"), d.get("body"))
    return out


def aliases(folder: Path, slot: int) -> dict[tuple, tuple]:
    """(old name, head, body) -> (new name, head, body), from the renames the slot's file keeps (VV's
    vv_log_decisions.aliases). Reads only; an unreadable file keeps none."""
    return _aliases_of(_read(path(folder, slot)) or [])


def forward(who: tuple, renamed: dict[tuple, tuple]) -> tuple:
    """``who`` (name, head, body) under the latest name the renames gave them, a chain followed (a loop stops where it
    began): VV's vv_log_decisions.forward."""
    seen = {who}
    while who in renamed:
        who = renamed[who]
        if who in seen:
            break
        seen.add(who)
    return who


def canon_qid(qid: str, renamed: dict[tuple, tuple]) -> str:
    """A question id with every family member it names ((name, head, body)) under the latest name the renames gave
    them, so an answer follows its family member (VV's vv_reconcile._canon_qid)."""
    if not renamed:
        return qid

    def one(m: re.Match) -> str:
        try:
            who = ast.literal_eval(m.group(0))
        except (ValueError, SyntaxError):
            return m.group(0)
        return repr(forward(tuple(who), renamed))
    return _KEY_IN_ID.sub(one, qid)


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
    label: str | None = None        # the checklist row that asks it (None: the reconciliation)
    rename: tuple | None = None     # a "rename" question's vf1_reconcile.Finding.rename: whom give_names_back renames

    @property
    def default(self) -> str:
        """The answer chosen until the player picks another: its "Don't know"."""
        return next((o for o in self.options_en if dont_know(o)), "Don't know (leave it)")

    def english_of(self, shown: str) -> str:
        """The English of the choice shown (a choice that is not one: as it is)."""
        return self.options_en[self.options.index(shown)] if shown in self.options else shown

    def shown_of(self, english: str) -> str:
        return self.options[self.options_en.index(english)] if english in self.options_en else english


def _question(f, text, tr=T) -> Question:
    return Question(f.qid, text, f.choices(tr), f.question(E), f.choices(E), rename=getattr(f, "rename", None))


def questions(rec, tr=T) -> list[Question]:
    """The reconciliation's questions not answered yet, numbered as its report numbers them."""
    return [_question(f, f"{n}. {f.text(tr)}", tr) for n, f in enumerate(rec.questions, 1)]


def log_questions(result, tr=T) -> list[Question]:
    """The questions Repair Saves & Logs' checklist rows ask (vf1_log_tools.CheckResult.questions, not answered yet),
    each with its row's label, as the Virtual Villagers patcher asks its kinds' questions ("<kind label>:
    <question>")."""
    import vf1_log_tools
    label = tr(vf1_log_tools.LOST_LABEL)
    return [Question(q.qid, q.question(tr), q.choices(tr), q.question(E), q.choices(E), label)
            for q in getattr(result, "questions", None) or []]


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
    renamed = aliases(folder, slot)
    if renamed:         # an answer kept under an older name matches its question under the new one (canon_qid)
        held = {**{canon_qid(qid, renamed): q for qid, q in held.items()}, **held}
    latest: dict[str, dict] = {}
    for d in sorted(load(folder, slot), key=lambda d: str(d.get("date", ""))):
        if isinstance(d.get("verdict"), str) and not dont_know(d["verdict"]):
            latest[d["field"]] = d
    rows = []
    for qid, d in latest.items():
        live = (held.get(qid) or held.get(canon_qid(qid, renamed)) or (None, None))[0]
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
         now: datetime | None = None, renamed: dict[tuple, str] | None = None) -> list[str]:
    """Keep the player's answers (_keep, below), the file read, changed and written under _GATE."""
    with _GATE:
        return _keep(folder, slot, family, asked, answers, changed, cleared, now, renamed)


def _keep(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
          changed: dict[str, str] | None, cleared: set[str] | None, now: datetime | None,
          renamed: dict[tuple, str] | None = None) -> list[str]:
    """Keep the player's answers: each question of `asked` answered (answers: qid -> the English of the choice) other
    than "Don't know"; `changed` (qid -> a new answer's English) and `cleared` (qids: asked again) from Answered
    questions; and `renamed` ((old name, head, body, ...) -> the new name: the names the answers gave back) as alias
    entries (ALIAS_KIND), each added once. Only this slot's answers file is written, and only when something changes.
    Returns the Run Log's lines (English). Raises OSError when nothing could be written (no answer is then kept)."""
    changed, cleared = dict(changed or {}), set(cleared or ())
    target = path(folder, slot)
    link = lp.link_in_the_way(folder, [target])
    if link is not None:
        raise OSError(T("answers.link_in_the_way", "{link} is a link (a junction or a symbolic link) to another place, "
                        "and nothing is ever written through a link, so no answer was kept.",
                        link=lp.shown_path(link)))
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
    # An answer kept under a family member's older name is the same question as one asked under the name the renames
    # gave them (canon_qid; listing matches it through the alias): an answer to it replaces that entry (Codex on #307).
    renames = _aliases_of(found)
    for q in asked:
        verdict = answers.get(q.qid)
        if dont_know(verdict) or verdict not in q.options_en:
            continue                    # "Don't know": nothing kept, asked again
        same = canon_qid(q.qid, renames)
        older = {d.get("field") for d in out if d.get("kind") == KIND and d.get("field") != q.qid
                 and isinstance(d.get("field"), str) and d["field"] not in cleared
                 and canon_qid(d["field"], renames) == same}
        old = before.get(q.qid)
        if old is None and older:
            old = max((before[f] for f in older if f in before), key=lambda d: str(d.get("date", "")), default=None)
        if old is not None and old.get("verdict") == verdict and q.qid not in cleared:
            continue
        entry = {"kind": KIND, "family": family, "field": q.qid, "question": q.english,
                 "options": [o for o in q.options_en if not dont_know(o)], "verdict": verdict, "edited": False,
                 "date": when}
        out = [d for d in out if not (d.get("kind") == KIND and (d.get("field") == q.qid or d.get("field") in older))
               ] + [entry]
        if old is not None and q.qid not in cleared:
            lines.append(E("answers.log_changed", "Answer changed: {question} -- {answer} (was: {old})",
                           question=_short(q.english), answer=verdict, old=old.get("verdict")))
        else:
            lines.append(E("answers.log_answered", "Answered: {question} -- {answer}", question=_short(q.english),
                           answer=verdict))
    # The renames, as alias entries: one per (name, head, body), so the file never grows by a rename kept again. A new
    # one for a name replaces the older one; and a family member renamed to a name an alias of the file carries away
    # (Ann -> Beth kept, then Beth -> Ann) has that name now, so that alias goes (Codex on VF2 #773; the same here). A
    # chain across Repairs (Ann -> Beth, then Beth -> Clara) stays as its links, which forward follows to the name now.
    known = _aliases_of(out)
    fresh = {tuple(key[:3]): {"kind": ALIAS_KIND, "family": family, "name": key[0], "head": key[1], "body": key[2],
                              "field": new, "verdict": "renamed", "edited": False, "date": when}
             for key, new in sorted((renamed or {}).items(), key=lambda kv: (str(kv[0]), kv[1]))
             if new and new != key[0] and known.get(tuple(key[:3])) != (new, key[1], key[2])}
    added = list(fresh.values())
    gone = set(fresh) | {(d["field"], d["head"], d["body"]) for d in added}
    out = [d for d in out
           if not (d.get("kind") == ALIAS_KIND and (d.get("name"), d.get("head"), d.get("body")) in gone)]
    out += added
    if lines or added:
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
    vv_reconcile.remember: `rename and answer.endswith("(give the name back)")`). Reads only.

    Two such answers that give one family member two different names are refused (GiveBackError) before anything
    changes, so the player chooses one: the Virtual Villagers patcher keeps the later one by question order
    (src/vv_reconcile.py remember, `renames[tuple(rename[0])] = rename[1]`), which wrote one name and kept both
    answers (Codex on #307)."""
    out: dict[tuple, str] = {}
    for q in asked:
        verdict = answers.get(q.qid)
        if q.rename is None or dont_know(verdict) or verdict not in q.options_en or not verdict.endswith(GIVE_BACK):
            continue
        name, head, body, sex, old = q.rename
        key = (name, head, body, sex)
        if out.get(key, old) != old:
            raise GiveBackError(T("answers.give_back_two_names", "The name(s) could not be given back: your answers "
                                  "give {name} (head {head}, body {body}) two names, {first} and {second}. Choose one "
                                  "of them and answer the other \"Don't know (leave it)\". Nothing was changed.",
                                  name=name, head=head, body=body, first=out[key], second=old))
        out[key] = old
    return out


def retarget(folder: Path, slot: int, asked: list[Question], given: set[tuple[str, str]]) -> list[Question]:
    """``asked`` with each "rename" question's family member under the name the repairs just run gave them (``given``:
    (old, new) of each name given, vf1_log_tools.names_given), so "give the name back" still finds them after Give
    last names to everyone in the family tree, Restore cut names or Number duplicate names renamed them (Codex on #307).
    A member is followed only to the one living family member now with a name the renames lead to and the same head,
    body and sex. Someone who is not a living family member (give_names_in_logs: the logs, and the parent names in the
    save) is followed to the one name the renames lead to that the Family History log now names with their head and
    body, when it no longer names them by the old one (Codex on #307: Bingur, renamed Bingur Cyphera by Give last names
    to everyone in the family tree, would otherwise keep "give the name back" as an answer that changed nothing).
    Anyone else keeps the question's target. A member whose new name is already the record's name needs no rename: the
    question is kept as an answer only. Reads only."""
    if not given:
        return list(asked)
    import dataclasses
    import vf1_last_names as last_names
    members = last_names.family_members(Path(folder), slot)
    logged = None               # the Family History log's people, read once when someone not living needs it
    out = []
    for q in asked:
        if q.rename is None:
            out.append(q)
            continue
        name, head, body, sex, old = q.rename
        reach, todo = set(), [name]
        while todo:
            was = todo.pop()
            for a, b in given:
                if a == was and b not in reach:
                    reach.add(b)
                    todo.append(b)
        if reach and not any((m.name, m.head, m.body, m.sex) == (name, head, body, sex) for m in members):
            found = [m for m in members if m.name in reach and (m.head, m.body) == (head, body)
                     and (sex is None or m.sex == sex)]
            now = None
            if len(found) == 1:
                now = found[0].name
            elif not found:
                if logged is None:
                    logged = last_names.logged_people(Path(folder), slot)
                looks = (str(head), str(body))
                named = [n for n in reach if (n, *looks) in logged]
                if len(named) == 1 and (name, *looks) not in logged:
                    now = named[0]
            if now is not None:
                q = dataclasses.replace(q, rename=None if now == old else (now, head, body, sex, old))
        out.append(q)
    return out


def followed(folder: Path, slot: int, asked: list[Question], given: set[tuple[str, str]]) -> dict[tuple, str]:
    """The renames the repairs just run made (``given``: (old, new) of each name given, vf1_log_tools.names_given) of
    the family members ``asked``'s question ids name, as ``keep``'s ``renamed`` ((old name, head, body) -> the new
    name): kept beside answers kept under the names as asked, as alias entries, so each answer follows its family
    member to the new name (Codex on VF2 #773: a lost-babies Yes answered in the Repair that gave the mother a last
    name). A member is followed, through every rename in turn, only to the one name the renames lead to that the Family
    History log now names with their head and body, when it no longer names them by the old one (as retarget follows
    someone not living). Reads only."""
    if not given:
        return {}
    import vf1_last_names as last_names
    logged = None
    out: dict[tuple, str] = {}
    for q in asked:
        for m in _KEY_IN_ID.finditer(q.qid):
            try:
                name, head, body = ast.literal_eval(m.group(0))
            except (ValueError, SyntaxError, TypeError):
                continue
            if (name, head, body) in out:
                continue
            reach, todo = set(), [name]
            while todo:
                was = todo.pop()
                for a, b in given:
                    if a == was and b not in reach:
                        reach.add(b)
                        todo.append(b)
            reach.discard(name)
            if not reach:
                continue
            if logged is None:
                logged = last_names.logged_people(Path(folder), slot)
            looks = (str(head), str(body))
            named = [n for n in reach if (n, *looks) in logged]
            if len(named) == 1 and (name, *looks) not in logged:
                out[(name, head, body)] = named[0]
    return out


def logged_renames(folder: Path, slot: int, given: set[tuple[str, str]]) -> dict[tuple, str]:
    """Every rename of ``given`` ((old, new) of each name the repairs just run gave, vf1_log_tools.names_given) as
    ``keep``'s ``renamed`` ((old name, head, body) -> the new name), for every Repair that renames anyone to keep as
    alias entries (Codex on VF2 #773; the same here). Each old name is followed, through every rename in turn, to the
    one name the renames lead to that the Family History log now names with a head and body it no longer names by the
    old name (as ``followed`` and ``retarget`` follow someone). Reads only."""
    if not given:
        return {}
    import vf1_last_names as last_names
    logged = last_names.logged_people(Path(folder), slot)
    looks_of: dict[str, set] = {}
    for name, head, body in logged:
        looks_of.setdefault(name, set()).add((head, body))

    def number(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return value

    out: dict[tuple, str] = {}
    for old in sorted({a for a, _b in given}):
        reach, todo = set(), [old]
        while todo:
            was = todo.pop()
            for a, b in given:
                if a == was and b not in reach:
                    reach.add(b)
                    todo.append(b)
        reach.discard(old)
        named: dict[tuple, set] = {}
        for new in reach:
            for looks in looks_of.get(new, ()):
                if (old, *looks) not in logged:
                    named.setdefault(looks, set()).add(new)
        for (head, body), names in sorted(named.items()):
            if len(names) == 1:
                out[(old, number(head), number(body))] = next(iter(names))
    return out


GIVE_BACK_LOGS_HOW = ("Repair Saves & Logs (your answer: the name given back, in the logs only: not a living family "
                      "member)")
GIVE_BACK_PARENTS_HOW = ("Repair Saves & Logs (your answer: the name given back, in the logs and as a parent's name in "
                         "the save: not a living family member)")
# The "Repaired" record of the answers (the Virtual Villagers patcher's Repairs log record: "Checked: ..." then one line
# per answer, src/vv_log_tools.py note_word_repair; its words, src/vv_log_additions.py CHECKED["reconcile"]).
ANSWERS_CHECKED = ("the read-only reconciliation's contradictions between the save, its older copies, the Family "
                   "History log and the patcher's files, and the player's answers")
ANSWERS_HOW = "Repair Saves & Logs"


class GameRunningError(OSError):
    """The game is running: no answer is kept and nothing is written (the answers go in its Family History log)."""


@dataclass
class GivenBack:
    """The names given back: the living in the save and the logs, the others in the logs (and as the parent's name in
    each living child's record at home, or the father a mother at home is expecting by)."""
    renamed: dict                                   # (the save's whole name, head, body, sex) -> the name given back
    logs_only: dict = field(default_factory=dict)   # the ones not a living family member: never their own records
    parents: dict = field(default_factory=dict)     # of `logs_only`: key -> [(child, "father" / "mother")] in the save
    changed: list = field(default_factory=list)     # every file changed
    backups: list = field(default_factory=list)     # each backup made first (vf1_save_backup.BackupResult)

    @property
    def backup(self):
        return self.backups[0] if self.backups else None


def give_names_back(folder: Path, slot: int, wanted: dict[tuple, str], processes=None, now: datetime | None = None,
                    backup=None):
    """Each family member of `wanted` ((the save's whole name, head, body, sex) -> the record's name) gets that name
    back, as the Virtual Villagers patcher's give_names_back does (vv_last_names.plan_renames with dead=False, and apply):
    a living family member in the save and the logs, through Family Members Have Last Names' renames
    (vf1_last_names.give_last_names); anyone else in the logs and as the parent's name in each living child's record
    at home (or the father a mother at home is expecting by), never their own records
    (vf1_last_names.give_names_in_logs).
    Each refused while the game runs, the save folder backed up first, every file put back on a failure: `backup`, the
    backup Repair made first ("(before repair)", a vf1_save_backup.BackupResult), is that backup -- one backup per
    Repair, as the Virtual Villagers patcher's Repair makes (the VF chat's parity call, 2026-12-17); without
    one each makes its own, "(before last names)". Returns a GivenBack (None: nothing was changed); GiveBackError
    otherwise (its `given_back`: what was given back before it failed, or None)."""
    import vf1_last_names as last_names
    folder = Path(folder)
    members = last_names.family_members(folder, slot)
    chosen: dict[tuple, str] = {}
    others: dict[tuple, str] = {}
    for (name, head, body, sex), old in wanted.items():
        found = [m.key for m in members
                 if (m.name, m.head, m.body) == (name, head, body) and (sex is None or m.sex == sex)]
        if len(found) > 1:
            raise GiveBackError(T("answers.give_back_not_living", "The name(s) could not be given back ({name}, head "
                                  "{head}, body {body}, is not one living member of the family in Save {slot}). "
                                  "Nothing was changed.", name=name, head=head, body=body, slot=slot))
        if found:
            chosen[found[0]] = old
        else:
            others[(name, head, body, sex)] = old
    given = GivenBack({})
    try:
        for part, give in ((chosen, lambda: last_names.give_last_names(folder, slot, chosen, processes=processes,
                                                                       now=now, how=GIVE_BACK_HOW, backup=backup)),
                           (others, lambda: last_names.give_names_in_logs(folder, slot, others, processes=processes,
                                                                          now=now, how=GIVE_BACK_LOGS_HOW,
                                                                          save_how=GIVE_BACK_PARENTS_HOW,
                                                                          backup=backup))):
            if not part:
                continue
            result = give()
            given.renamed.update(result.renamed)
            if part is others:
                given.logs_only.update(result.renamed)
                given.parents.update(result.parents)
            given.changed += [p for p in result.changed if p not in given.changed]
            if result.backup is not None and result.backup not in given.backups:
                given.backups.append(result.backup)     # the Repair's one backup is listed once
    except last_names.LastNamesError as exc:
        error = GiveBackError(T("answers.give_back_failed", "The name(s) could not be given back ({error}).",
                                error=exc))
        error.given_back = given if given.renamed else None
        raise error from exc
    return given if given.renamed else None


def _refuse_if_running(folder: Path, processes) -> None:
    """GameRunningError while the game runs (its Family History log is written with the answers)."""
    import vf1_save_backup as save_backup
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    exe = save_backup.game_exe_name(folder)
    try:
        running = controller.find(exe)
    except (OSError, save_backup.BackupError) as exc:
        raise GameRunningError(T("answers.not_checked", "Could not check whether {exe} is running, so no answer was "
                                 "kept ({error}).", exe=exe, error=exc)) from exc
    if running:
        raise GameRunningError(T("answers.game_running", "{exe} is running. Close the game first (quit it normally "
                                 "from its menu): your answers are written in its Family History log. No answer was "
                                 "kept.", exe=exe))


def repaired_record(folder: Path, slot: int, lines: list[str], backup: str | None, now: datetime | None = None):
    """The answers' "Repaired" record at the end of the slot's Family History log (the Virtual Villagers patcher's
    Repairs log record, src/vv_log_tools.py:638-641 and :660-662, note_word_repair): "Checked: ...", one line per answer
    kept, changed or cleared, "How: Repair Saves & Logs", and "Backup: <folder>" when one was made. Returns the file
    written (None: the slot has no log; none is started). OSError when the log cannot be written."""
    import vf1_history_notes as notes
    record = [f"  Checked: {ANSWERS_CHECKED}"] + [f"  {line}" for line in lines] + [f"  How: {ANSWERS_HOW}"]
    if backup:
        record.append(f"  Backup: {backup}")
    return notes.append(folder, slot, "Repaired", record, now or datetime.now(), notes.save_generation(folder, slot))


@dataclass
class Answered:
    """What Repair Saves & Logs' answers did."""
    lines: list[str]                # the Run Log's lines (English): every answer kept, changed or cleared
    renamed: dict                   # (the save's whole name, head, body, sex) -> the name given back
    result: GivenBack | None = None     # the names given back (the backups, the files changed); None: none
    logs_only: dict = field(default_factory=dict)   # of `renamed`, the ones given back in the logs only
    record: Path | None = None      # the Family History file the "Repaired" record went in (None: none written)
    record_error: str | None = None     # why the "Repaired" record could not be written


def answer(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
           changed: dict[str, str] | None = None, cleared: set[str] | None = None, processes=None,
           now: datetime | None = None, backup=None) -> Answered:
    """Repair Saves & Logs' answers, carried out in the Virtual Villagers patcher's order (vv_log_tools.approve_repair,
    vv_reconcile.remember: "THE RENAMES COME FIRST"): refused while the game runs (GameRunningError, nothing kept);
    the names given back first (give_names_back: the backup, then the save and the logs, or the logs only); then every
    answer kept (keep), with each name given back as an alias entry; then, when any answer was kept, changed or cleared,
    the "Repaired" record in the Family History log (repaired_record). `backup` (a vf1_save_backup.BackupResult): the
    backup Repair made first, "(before repair)": a name given back uses it and makes none of its own (one backup per
    Repair, as the Virtual Villagers patcher's), and the record names it; without one (another caller) a give-back makes
    its own, "(before last names)". A give-back that fails raises GiveBackError and keeps no answer, so every question
    is asked again. An OSError from keeping the answers after the names were given back carries the give-back as its
    `given_back`."""
    _refuse_if_running(folder, processes)
    wanted = give_backs(asked, answers)
    result = give_names_back(folder, slot, wanted, processes, now, backup) if wanted else None
    try:
        lines = keep(folder, slot, family, asked, answers, changed, cleared, now,
                     result.renamed if result is not None else None)
    except OSError as exc:
        if result is not None:
            exc.given_back = result         # the names were given back; the caller lists them in the Run Log
        raise
    record = error = None
    if lines:
        made = result.backup if result is not None and result.backup is not None else backup
        made = made.backup_folder.name if made is not None else None
        try:
            record = repaired_record(folder, slot, lines, made, now)
        except OSError as exc:
            error = str(exc)                # the answers are kept; the caller says the record was not written
    return Answered(lines, dict(result.renamed) if result is not None else {}, result,
                    dict(result.logs_only) if result is not None else {}, record, error)
