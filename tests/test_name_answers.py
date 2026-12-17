"""Name answers carried out as the Virtual Villagers patcher carries them out (the owner's answer to Q59, 2026-12-14:
"carry out name answers like VV. Back up first, then apply the answer to the save and the logs, matching VV's code").

The Virtual Villagers patcher's Repair Saves & Logs (src/vv_log_tools.py approve_repair; src/vv_reconcile.py remember
and give_names_back): of the read-only reconciliation's answers, only "<the record's name> is right (give the name back)"
changes anything. That family member gets the name back in the save and the logs through the patcher's own renames,
the save folder backed up first (in a Repair, the Repair's one backup, "(before repair)"; called alone, "(before last
names)"); only then is every answer kept. A rename that fails keeps no
answer, so every question is asked again. Every other answer changes nothing in the save.

As VV also does: the rename is remembered as an alias entry in the answers file (src/vv_last_names.py _plan_answers),
so an answer follows the family member it renamed; every answer kept, changed or cleared is written in the Repairs log
(VF: the Family History log's "Repaired" record; src/vv_log_tools.py:638-641 and :660-662), only while the game is
closed; and someone who is not a living family member gets the name back in the logs only, the save untouched (VV's
plan_renames with dead=False), the backup first all the same.

Every save folder here is built in tmp_path from a real save's fixture (tests/fixtures/vf1_saves) with a fake process
list; no real save, game or process is touched.
"""
from __future__ import annotations

import json
import os
import re
import struct
from datetime import datetime

import pytest

import vf1_answered_questions as aq
import vf1_reconcile as rc
import vf1_rename_family as rename
import vf1_save as vs
import vf1_save_backup as sb
from test_answered_questions import checklist_of
from test_log_tools import BIRTH, Processes, app, folder, history_file, history_text, tk_root, tree  # noqa: F401

NOW = datetime(2026, 12, 14, 10, 0, 0)
RENAME = "rename|Penny|26|8|Pennella"
KEEP = "Keep as is: Pennella is right (I renamed them)"
GIVE_BACK = "Penny is right (give the name back)"
# A later record that names her by the save's name, with her looks: renamed with her.
CONCEPTION = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Pennella\r\n    Sex: Female\r\n    Head: 26\r\n"
              "    Body: 8\r\n  Father: Dico\r\n    Sex: Male\r\n    Head: 26\r\n    Body: 8\r\n  Generation: 6\r\n\r\n")


@pytest.fixture
def renamed(folder):
    """The fixture's family (Pennella: female, head 26, body 8, at home) and a Family History log whose Birth record
    calls her Penny: the reconciliation asks which is right."""
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Penny") + CONCEPTION))
    return folder


def asked_of(folder):
    rec = rc.reconcile(folder, 1)
    return rec, aq.questions(rec)


def names_in_save(folder) -> list[str]:
    save = vs.parse_save((folder / "Virtual Families1.ldw").read_bytes())
    return [v.name for v in save.villagers if v.present and v.name]


def log_text(folder) -> str:
    return history_file(folder).read_bytes().decode("utf-8")


def test_the_rename_question_says_whom_give_the_name_back_renames(renamed):
    _rec, asked = asked_of(renamed)
    question = next(q for q in asked if q.qid == RENAME)
    assert question.options_en == [KEEP, GIVE_BACK, rc.DONT_KNOW]
    # (the save's whole name, head, body, sex, the record's name): the Virtual Villagers patcher's rename=(new.key,
    # old.name) (src/vv_reconcile.py rename_question)
    assert question.rename == ("Pennella", 26, 8, 1, "Penny")
    assert aq.give_backs(asked, {RENAME: GIVE_BACK}) == {("Pennella", 26, 8, 1): "Penny"}
    assert aq.give_backs(asked, {RENAME: KEEP}) == {}
    assert aq.give_backs(asked, {RENAME: rc.DONT_KNOW}) == {}


def test_a_name_answer_backs_up_first_then_renames_in_the_save_and_logs_then_is_kept(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    events = []
    real_backup, real_write, real_keep = sb.copy_save_folder, rename._write_atomically, aq._write

    def backup(folder, *args, **kwargs):
        events.append("backup")
        result = real_backup(folder, *args, **kwargs)
        events.append(("backup holds", "Pennella" in names_in_save(result.backup_folder)))
        return result

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    def keep(target, decisions):
        events.append("answers kept")
        real_keep(target, decisions)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    monkeypatch.setattr(aq, "_write", keep)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)

    # The order the Virtual Villagers patcher keeps: the backup, then the save and the logs, then the answer.
    assert events[:2] == ["backup", ("backup holds", True)]
    writes = [e[1] for e in events if isinstance(e, tuple) and e[0] == "write"]
    assert "Virtual Families1.ldw" in writes and "Family History 1.txt" in writes
    assert events[-1] == "answers kept" and events.count("answers kept") == 1
    # The save: her name given back; the log: every line naming her with her looks, and one record of the rename.
    assert "Penny" in names_in_save(renamed) and "Pennella" not in names_in_save(renamed)
    text = log_text(renamed)
    assert "  Mother: Penny\r\n    Sex: Female\r\n    Head: 26\r\n    Body: 8\r\n" in text
    assert "Pennella" not in text.split("] Last names given 1")[0]
    record = text.split("] Last names given 1\r\n")[1]
    assert record.startswith("  Family member: Penny\r\n    Old name: Pennella\r\n")
    assert f"  How: {aq.GIVE_BACK_HOW}\r\n" in record
    # Kept: the answer, and the result says what was renamed and where the backup is.
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    assert done.lines == [f"Answered: {next(q.english for q in asked if q.qid == RENAME)} -- {GIVE_BACK}"]
    assert done.renamed == {("Pennella", 26, 8, 1): "Penny"}
    assert done.result.backup.backup_folder.name.endswith("(before last names)")
    assert done.result.backup.backup_folder.is_dir()
    # The contradiction is gone: the save and the log agree now.
    assert RENAME not in [q.qid for q in rc.reconcile(renamed, 1).questions]


def test_a_failed_backup_changes_nothing_and_keeps_no_answer(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    before = tree(renamed)

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(aq.GiveBackError, match="could not be given back"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK, asked[1].qid: asked[1].options_en[0]},
                  processes=Processes(), now=NOW)
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Reconciliation/" not in k}
    assert not aq.path(renamed, 1).exists(), "no answer kept: every question is asked again"
    assert not (renamed / sb.BACKUPS_FOLDER).exists()


def test_a_running_game_refuses_the_rename_and_keeps_no_answer(renamed):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    with pytest.raises(aq.GameRunningError, match="Close the game first"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(running=True), now=NOW)
    assert tree(renamed) == before and not aq.path(renamed, 1).exists()


def test_repair_gives_the_name_back_and_lists_it_in_the_run_log(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    assert RENAME in [q.qid for q in checklist._vf1_asked]
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    assert "Penny" in names_in_save(renamed)
    # ONE backup per Repair, "(before repair)", as the Virtual Villagers patcher's Repair makes (the VF chat's parity
    # call, 2026-12-17): the give-back makes no "(before last names)" of its own. Counted, never
    # picked by the order a folder listing gives (it differs between file systems).
    backups = [p for p in (renamed / sb.BACKUPS_FOLDER).iterdir()]
    assert len(backups) == 1, backups
    assert backups[0].name.endswith("(before repair)"), backups
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and "  Pennella -> Penny\n" in log
    assert "(nothing in the save or the logs was changed)" not in log
    # The Run Log and the Family History log's "Repaired" record name that one backup.
    assert f"the save folder was backed up first, into {backups[0]}):" in log
    assert "(before last names)" not in log
    records = repaired_records(renamed)
    assert len(records) == 1 and f"  Backup: {backups[0].name}\r\n" in records[0]
    assert app.shown[-1][0] == "showinfo" and "Pennella -> Penny" in app.shown[-1][1][1]
    dialog.destroy()


def test_repair_gives_a_name_back_in_the_logs_only_with_its_one_backup(app, gone):
    """Someone not living (give_names_in_logs): the Repair's one backup too, never a "(before last names)"."""
    dialog, checklist = checklist_of(app, gone)
    checklist._vf1_answers[DEAD] = DEAD_GIVE_BACK
    checklist._vf1_start()
    assert "  Father: Bingo\r\n" in log_text(gone)
    backups = [p for p in (gone / sb.BACKUPS_FOLDER).iterdir()]
    assert len(backups) == 1 and backups[0].name.endswith("(before repair)"), backups
    assert f"the save folder was backed up first, into {backups[0]}):" in app.log_text.get("1.0", "end")
    assert f"  Backup: {backups[0].name}\r\n" in repaired_records(gone)[0]
    dialog.destroy()


def test_a_give_back_given_the_repairs_backup_makes_none_of_its_own(renamed, monkeypatch):
    """answer(backup=...): the give-back uses the backup Repair made first; without one (another caller) it makes its
    own, "(before last names)" (test_a_name_answer_backs_up_first_then_renames_in_the_save_and_logs_then_is_kept)."""
    rec, asked = asked_of(renamed)
    made = sb.copy_save_folder(renamed, NOW, suffix=sb.BEFORE_REPAIR)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("one backup per Repair"))
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW,
                     backup=made)
    assert "Penny" in names_in_save(renamed)
    assert done.result.backups == [made]
    assert f"  Backup: {made.backup_folder.name}\r\n" in repaired_records(renamed)[0]


def test_the_last_names_tool_alone_still_backs_up_before_last_names(renamed):
    import vf1_last_names as last_names
    member = next(m for m in last_names.family_members(renamed, 1) if m.name == "Pennella")
    result = last_names.give_last_names(renamed, 1, {member.key: "Penny"}, processes=Processes(), now=NOW)
    assert result.backup.backup_folder.name.endswith("(before last names)")
    assert [p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir()] == [result.backup.backup_folder.name]


def test_repair_with_a_failed_write_after_its_backup_says_so_and_changes_nothing(app, renamed, monkeypatch):
    """The Repair's one backup is made; the give-back's first write fails: every file put back, no answer kept, no
    second backup, and the error says where the backup is."""
    dialog, checklist = checklist_of(app, renamed)
    before = {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k}
    real_backup = sb.copy_save_folder
    suffixes = []

    def backup(*args, **kwargs):
        suffixes.append(kwargs.get("suffix"))
        return real_backup(*args, **kwargs)

    def broken(path, data):
        raise OSError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", broken)
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    assert suffixes == [sb.BEFORE_REPAIR], suffixes
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(renamed, 1).exists()
    (made,) = list((renamed / sb.BACKUPS_FOLDER).iterdir())
    assert app.shown[-1][0] == "showerror" and "could not be given back" in app.shown[-1][1][1]
    assert made.name in app.shown[-1][1][1]
    assert "the names were not given back" in app.log_text.get("1.0", "end")
    dialog.destroy()


def test_repair_with_a_failed_first_backup_changes_nothing(app, renamed, monkeypatch):
    # The backup every Repair makes first fails: nothing given back, no answer kept.
    dialog, checklist = checklist_of(app, renamed)
    before = {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k}

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(renamed, 1).exists()
    assert app.shown[-1][0] == "showerror" and "disk full" in app.shown[-1][1][1]
    dialog.destroy()


# ---------------------------------------------------------------------------
# Remembered as the Virtual Villagers patcher remembers it: an alias entry in the answers file
# (src/vv_last_names.py _plan_answers; src/vv_log_decisions.py ALIAS_KIND, aliases, forward)
# ---------------------------------------------------------------------------

def decisions(folder) -> list[dict]:
    return json.loads(aq.path(folder, 1).read_bytes().decode("utf-8"))["decisions"]


def test_a_name_given_back_is_remembered_as_an_alias(renamed):
    rec, asked = asked_of(renamed)
    aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)
    alias = [d for d in decisions(renamed) if d.get("kind") == aq.ALIAS_KIND]
    # VV's entry: {"kind": "answered_alias", "name": <old>, "head", "body", "field": <new>, "verdict": "renamed"}
    assert alias == [{"kind": "answered_alias", "family": rec.family, "name": "Pennella", "head": 26, "body": 8,
                      "field": "Penny", "verdict": "renamed", "edited": False, "date": "2026-12-14 10:00:00"}]
    assert aq.aliases(renamed, 1) == {("Pennella", 26, 8): ("Penny", 26, 8)}
    # The alias is not an answer: the answers, the count and Answered questions are as before.
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK} and aq.count(renamed, 1) == 1
    assert [r.ident for r in aq.listing(renamed, 1)] == [RENAME]


def test_an_old_answers_file_loads_unchanged(folder):
    """A file written before the alias kind (version 1, answers only) is read and kept exactly as before."""
    old = {"version": 1, "decisions": [
        {"kind": "reconcile", "family": "Lorsieab2", "field": "lost|('Zelda', 99, 98)|log", "question": "Zelda?",
         "options": ["Keep as is (they left or died without a record)"],
         "verdict": "Keep as is (they left or died without a record)", "edited": False, "date": "2026-12-13 10:20:30"},
        {"kind": "something else", "field": "x", "verdict": "y"}]}
    target = aq.path(folder, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json.dumps(old, indent=1).replace("\n", "\r\n").encode("utf-8"))
    assert aq.answered(folder, 1) == {"lost|('Zelda', 99, 98)|log": "Keep as is (they left or died without a record)"}
    assert aq.count(folder, 1) == 1 and aq.aliases(folder, 1) == {}
    assert [r.ident for r in aq.listing(folder, 1)] == ["lost|('Zelda', 99, 98)|log"]
    # Keeping a new answer adds it, and every entry already there stays as it was.
    question = aq.Question("file|x", "X?", ["A", rc.DONT_KNOW], "X?", ["A", rc.DONT_KNOW])
    aq.keep(folder, 1, "Lorsieab2", [question], {"file|x": "A"}, now=NOW)
    assert decisions(folder)[:2] == old["decisions"]
    assert aq.aliases(folder, 1) == {}


def test_an_answer_follows_the_family_member_an_alias_renamed():
    """VV's _canon_qid: a question id naming (name, head, body) is read under the latest name the renames gave."""
    renames = {("Pennella", 26, 8): ("Penny", 26, 8)}
    assert aq.canon_qid("sex|('Pennella', 26, 8)", renames) == "sex|('Penny', 26, 8)"
    assert aq.canon_qid("sex|('Dico', 26, 8)", renames) == "sex|('Dico', 26, 8)"
    b = rc._Builder({"sex|('Pennella', 26, 8)": "Keep as is"}, renames)
    b.ask("sex", "sex|('Penny', 26, 8)", lambda tr: "Which sex?", [lambda tr: "Keep as is"])
    found = b.findings["sex|('Penny', 26, 8)"]
    assert found.kind == "note" and found.answer == "Keep as is"


def test_every_repair_that_renames_keeps_its_renames_as_aliases(renamed):
    """A Repair that renames anyone (here Give last names to everyone in the family tree) keeps each rename as an
    alias entry beside the answers, whether or not any answer is kept with it, so an answer kept before under the old
    name follows the family member (Codex on VF2 #773; the same here). A Repair that renames nobody adds nothing."""
    import vf1_log_tools as lt
    done = lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    given = dict(lt.names_given(done))
    assert "Pennella" in given
    aliases = aq.aliases(renamed, 1)
    assert aliases[("Pennella", 26, 8)] == (given["Pennella"], 26, 8)
    assert all(aliases[key][0] == given[key[0]] for key in aliases)
    assert aq.answered(renamed, 1) == {}, "an alias is not an answer"
    assert aq.path(renamed, 1) in done.changed
    before = aq.path(renamed, 1).read_bytes()
    with pytest.raises(lt.LogToolError):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert aq.path(renamed, 1).read_bytes() == before


def _files_outside_backups(folder) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and "Backups" not in p.relative_to(folder).parts}


def _fail_the_answers_read_back(monkeypatch, folder):
    """The repair's read-back of the answers file after keep() wrote it raises OSError (Codex on #324)."""
    import vf1_log_tools as lt
    real, target, seen = lt._read, aq.path(folder, 1), []

    def failing(path):
        if path == target:
            seen.append(path)
            if len(seen) >= 2:
                raise OSError("read back failed")
        return real(path)
    monkeypatch.setattr(lt, "_read", failing)
    return seen


def test_a_repair_whose_aliases_fail_to_read_back_puts_the_answers_file_back(renamed, monkeypatch):
    """When the answers file cannot be read back after its aliases were kept, the Repair fails and puts back every
    file, the answers file too: no alias is left naming a last name the restored family members do not have (Codex
    on #324)."""
    import vf1_log_tools as lt
    before = _files_outside_backups(renamed)
    assert not aq.path(renamed, 1).exists()
    seen = _fail_the_answers_read_back(monkeypatch, renamed)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert len(seen) >= 2, "the read back was reached"
    assert not aq.path(renamed, 1).exists()
    assert aq.aliases(renamed, 1) == {}
    assert _files_outside_backups(renamed) == before


def test_a_failed_repair_moves_an_unreadable_answers_file_back(renamed, monkeypatch):
    """keep() moves an unreadable answers file aside (".unreadable") before it writes the aliases; when the Repair
    then fails, the unreadable file is moved back as it was, and no ".unreadable" copy is left (Codex on #324)."""
    import vf1_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"{not json")
    before = _files_outside_backups(renamed)
    _fail_the_answers_read_back(monkeypatch, renamed)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target.read_bytes() == b"{not json"
    assert not list(target.parent.glob(target.name + ".unreadable*"))
    assert _files_outside_backups(renamed) == before


def test_a_refused_answers_file_link_is_never_replaced_by_the_rollback(renamed, tmp_path):
    """The answers file is a symbolic link: keep() refuses to write through it, the Repair fails and puts back what
    it changed, and the link is left a link, pointing where it did, its target byte for byte. Only a path keep()
    changed is rolled back; a refused link never is (Codex on #324)."""
    import vf1_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_bytes(b"[]")
    try:
        os.symlink(elsewhere, target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links cannot be made here: {exc}")
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target.is_symlink(), "the link is still a link"
    assert os.path.realpath(target) == os.path.realpath(elsewhere)
    assert elsewhere.read_bytes() == b"[]"


def test_a_refused_answers_file_is_never_rolled_back(renamed, monkeypatch):
    """The same without symbolic links (Windows without Developer Mode): keep() refuses the answers file as a link
    in the way, and the failed Repair's rollback never writes it (nothing is written over a path keep() refused)."""
    import vf1_long_paths
    import vf1_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"[]")
    real_link, real_write, written = vf1_long_paths.link_in_the_way, lt._write, []

    def link_in_the_way(folder, paths):
        return target if target in list(paths) else real_link(folder, paths)

    def write(path, data):
        written.append(path)
        return real_write(path, data)
    monkeypatch.setattr(aq.lp, "link_in_the_way", link_in_the_way)
    monkeypatch.setattr(lt, "_write", write)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target not in written
    assert target.read_bytes() == b"[]"


def test_aliases_are_never_duplicated_and_a_rename_chain_reaches_the_name_now(folder):
    """Ann -> Beth in one Repair, Beth -> Clara in a later one: an answer kept under Ann is read under Clara. The same
    rename kept again adds nothing, so the file cannot grow without bound; a name given back to an earlier one
    (Clara -> Ann) leaves no alias that would carry Ann away from the name she has now."""
    qid = "sex|('Ann', 1, 1)"
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Ann", 1, 1, 1): "Beth"})
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Beth", 1, 1, 1): "Clara"})
    assert aq.canon_qid(qid, aq.aliases(folder, 1)) == "sex|('Clara', 1, 1)"
    size = len(decisions(folder))
    for _ in range(3):
        aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Ann", 1, 1, 1): "Beth", ("Beth", 1, 1, 1): "Clara"})
    assert len(decisions(folder)) == size == 2
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Clara", 1, 1, 1): "Ann"})
    renames = aq.aliases(folder, 1)
    assert aq.canon_qid(qid, renames) == qid, "Ann is her name now"
    assert aq.canon_qid("sex|('Beth', 1, 1)", renames) == qid
    assert aq.canon_qid("sex|('Clara', 1, 1)", renames) == qid
    assert len(decisions(folder)) <= 3
    # One Repair renaming a chain at once (A -> B and B -> C): both kept, whatever order they come in.
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Dan", 2, 2, 0): "Eli", ("Cy", 2, 2, 0): "Dan"})
    assert aq.canon_qid("sex|('Cy', 2, 2)", aq.aliases(folder, 1)) == "sex|('Eli', 2, 2)"


# ---------------------------------------------------------------------------
# The Repairs log: the Family History log's "Repaired" record (VV: src/vv_log_tools.py:638-641 and :659-662,
# note_word_repair at :987-1011), written for every answer kept, changed or cleared
# ---------------------------------------------------------------------------

def repaired_records(folder) -> list[str]:
    return [part.split("\r\n\r\n")[0] for part in log_text(folder).split("] Repaired ")[1:]]


def test_every_answer_kept_is_written_in_the_repaired_record(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("no backup for these answers"))
    answers = {RENAME: KEEP, asked[1].qid: asked[1].options_en[0]}
    done = aq.answer(renamed, 1, rec.family, asked, answers, processes=Processes(), now=NOW)
    assert done.renamed == {} and done.result is None and len(done.lines) == 2
    records = repaired_records(renamed)
    assert len(records) == 1
    assert records[0] == ("1\r\n" + f"  Checked: {aq.ANSWERS_CHECKED}\r\n"
                          + "".join(f"  {line}\r\n" for line in done.lines)
                          + "  How: Repair Saves & Logs\r\n  Generation: 6")
    assert done.record == history_file(renamed)
    # The save and everything else as they were; no backup (none was made, so the record names none).
    after = tree(renamed)
    assert set(after) - set(before) == {aq.path(renamed, 1).relative_to(renamed).as_posix()}
    assert all(after[k] == v for k, v in before.items() if "/Reconciliation/" not in k and "Family History" not in k)
    assert aq.answered(renamed, 1) == answers


def test_a_name_given_back_is_in_the_repaired_record_with_its_backup(renamed):
    rec, asked = asked_of(renamed)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)
    records = repaired_records(renamed)
    assert len(records) == 1
    assert f"  Answered: {next(q.english for q in asked if q.qid == RENAME)} -- {GIVE_BACK}\r\n" in records[0]
    assert f"  Backup: {done.result.backup.backup_folder.name}\r\n" in records[0]


def test_dont_know_writes_no_record(renamed):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: rc.DONT_KNOW}, processes=Processes(), now=NOW)
    assert done.lines == [] and done.record is None
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Reconciliation/" not in k}


def test_a_running_game_keeps_no_answer_at_all(renamed):
    """The record is written only while the game is closed: with the game running nothing is kept or written."""
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    with pytest.raises(OSError, match="Close the game first"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: KEEP}, processes=Processes(running=True), now=NOW)
    assert tree(renamed) == before and not aq.path(renamed, 1).exists()


def test_repair_says_the_answers_are_in_the_repaired_record(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    checklist._vf1_answers[RENAME] = KEEP
    checklist._vf1_start()
    assert len(repaired_records(renamed)) == 1
    log = app.log_text.get("1.0", "end")
    assert "the Family History log's Repaired record" in log
    dialog.destroy()


# ---------------------------------------------------------------------------
# Someone who is not a living family member: the logs only, as VV does (plan_renames with dead=False renames only
# the living in the save, src/vv_last_names.py:1417-1638; their records in the logs, :2190-2294, but never a Death
# record, :2247-2248); the backup first all the same
# ---------------------------------------------------------------------------

DEAD = "rename|Bingo|5|12|Bingur"
DEAD_GIVE_BACK = "Bingo is right (give the name back)"
DEAD_BIRTH = ("[2026-10-24 12:34:56] Birth 1\r\n  Child: Bingo\r\n    Sex: Male\r\n    Head: 5\r\n    Body: 12\r\n"
              "  Mother: Tilde\r\n    Head: 25\r\n    Body: 20\r\n  Father: (unknown)\r\n  Born as: Single birth\r\n"
              "  Generation: 6\r\n\r\n")
DEAD_CONCEPTION = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Tilde\r\n    Sex: Female\r\n    Head: 25\r\n"
                   "    Body: 20\r\n  Father: Bingur\r\n    Sex: Male\r\n    Head: 5\r\n    Body: 12\r\n"
                   "  Generation: 6\r\n\r\n")
DEAD_DEATH = ("[2026-10-26 09:00:00] Death 1\r\n  Name: Bingur\r\n  Sex: Male\r\n  Head: 5\r\n  Body: 12\r\n"
              "  Generation: 6\r\n\r\n")


@pytest.fixture
def gone(folder):
    """Bingur (male, head 5, body 12) is only in the save's Family Tree, not a living family member; the log's Birth
    record calls him Bingo."""
    history_file(folder).write_bytes(history_text(DEAD_BIRTH + DEAD_CONCEPTION + DEAD_DEATH))
    return folder


def test_a_name_given_back_to_someone_not_living_renames_the_logs_only(gone, monkeypatch):
    rec, asked = asked_of(gone)
    assert next(q for q in asked if q.qid == DEAD).rename == ("Bingur", 5, 12, 0, "Bingo")
    save_before = (gone / "Virtual Families1.ldw").read_bytes()
    events = []
    real_backup, real_write = sb.copy_save_folder, rename._write_atomically

    def backup(folder, *args, **kwargs):
        events.append("backup")
        return real_backup(folder, *args, **kwargs)

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    done = aq.answer(gone, 1, rec.family, asked, {DEAD: DEAD_GIVE_BACK}, processes=Processes(), now=NOW)
    assert events[0] == "backup" and ("write", "Family History 1.txt") in events
    assert not any(e == ("write", "Virtual Families1.ldw") for e in events)
    assert (gone / "Virtual Families1.ldw").read_bytes() == save_before, "the save is not touched for him"
    text = log_text(gone)
    assert "  Father: Bingo\r\n    Sex: Male\r\n    Head: 5\r\n    Body: 12\r\n" in text
    assert "] Death 1\r\n  Name: Bingur\r\n" in text, "a Death record is never renamed (VV)"
    record = text.split("] Last names given 1\r\n")[1]
    assert record.startswith("  Family member: Bingo\r\n    Old name: Bingur\r\n")
    assert f"  How: {aq.GIVE_BACK_LOGS_HOW}\r\n" in record
    assert done.renamed == {("Bingur", 5, 12, 0): "Bingo"} and done.logs_only == {("Bingur", 5, 12, 0): "Bingo"}
    assert done.result.backup.backup_folder.name.endswith("(before last names)")
    assert aq.answered(gone, 1) == {DEAD: DEAD_GIVE_BACK}
    assert aq.aliases(gone, 1) == {("Bingur", 5, 12): ("Bingo", 5, 12)}


def test_a_failed_backup_before_a_logs_only_rename_changes_nothing(gone, monkeypatch):
    rec, asked = asked_of(gone)
    before = {k: v for k, v in tree(gone).items() if "/Reconciliation/" not in k}

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(aq.GiveBackError, match="could not be given back"):
        aq.answer(gone, 1, rec.family, asked, {DEAD: DEAD_GIVE_BACK}, processes=Processes(), now=NOW)
    assert {k: v for k, v in tree(gone).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(gone, 1).exists()


# ---------------------------------------------------------------------------
# The owner's answer to Q59 ("Match VV (Recommended)"): someone who is not a living family member also gets the name
# back as the parent's name in each living child's record at home, as VV's renames do (src/vv_last_names.py:1497-1506:
# every living villager's father's and mother's names that name the renamed villager by name AND looks, written with
# _put_name, :1364-1368); the backup first, every file put back on a failure, and the Family History and Run Log say it
# ---------------------------------------------------------------------------

import vf1_genealogy as gen  # noqa: E402
import vf1_last_names as ln  # noqa: E402
import vf1_names  # noqa: E402
from test_log_tools import fixture_save, record_at, with_value  # noqa: E402

MOTHER = "rename|Vestina|24|47|Vesta"
MOTHER_GIVE_BACK = "Vestina is right (give the name back)"
MOTHER_RECORDS = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Vestina\r\n    Sex: Female\r\n    Head: 24\r\n"
                  "    Body: 47\r\n  Father: Bengor\r\n    Sex: Male\r\n    Head: 29\r\n    Body: 26\r\n"
                  "  Generation: 6\r\n\r\n"
                  "[2026-10-26 09:00:00] Death 1\r\n  Name: Vesta\r\n  Sex: Female\r\n  Head: 24\r\n  Body: 47\r\n"
                  "  Generation: 6\r\n\r\n")
VESTA = ("Vesta", 24, 47, 1)
SAVE = "Virtual Families1.ldw"
AT_HOME = (3, 4, 5)         # Pennella, Tilde, Fabiana: living, at home; their mother's name is Vesta (head 24, body 47)
AWAY = (1, 2)               # Input, Dico: left home
DEAD_CHILD = 6              # Francone: dead below


def mother_name(data: bytes, slot: int) -> str:
    at = record_at(data, slot) + 0x56                       # bio +0x4E, char[26] (docs/vf1-save-format.md 2.4)
    return data[at:at + 0x1A].split(b"\0", 1)[0].decode("utf-8")


@pytest.fixture
def orphans(folder):
    """Vesta (female, head 24, body 47), the mother of the fixture's children, has died: she is not a living family
    member. Francone, one of her children, has died too; Input and Dico have left home. The log calls her Vestina."""
    data = with_value(with_value(fixture_save(), 11, 0xC, 0), DEAD_CHILD, 0xC, 0)      # health 0
    (folder / SAVE).write_bytes(data)
    history_file(folder).write_bytes(history_text(MOTHER_RECORDS))
    return folder


def test_a_name_given_back_to_someone_not_living_renames_their_living_childrens_parent_name(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    assert next(q for q in asked if q.qid == MOTHER).rename == (*VESTA, "Vestina")
    before = (orphans / SAVE).read_bytes()
    kids = gen.make_children_sidecar(before, 6, 11, 1, [])
    kids_path = gen.children_sidecar_path(orphans, 1)
    kids_path.parent.mkdir(parents=True)
    kids_path.write_bytes(kids)
    events = []
    real_backup, real_write = sb.copy_save_folder, rename._write_atomically

    def backup(folder, *args, **kwargs):
        events.append("backup")
        return real_backup(folder, *args, **kwargs)

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    done = aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    # the backup first, then the save
    assert events[0] == "backup" and ("write", SAVE) in events
    after = (orphans / SAVE).read_bytes()
    assert [mother_name(after, s) for s in AT_HOME] == ["Vestina"] * 3
    # only those three fields: her own record and Family Tree entry, and everyone else's, are as they were
    expected = bytearray(before)
    for s in AT_HOME:
        at = record_at(before, s) + 0x56
        expected[at:at + 0x1A] = b"Vestina".ljust(0x1A, b"\0")
    assert after == bytes(expected)
    # the Up to 28 Children file follows the save's new bytes (vf1kids reads it only for the save it names)
    assert gen.sidecar_key(kids_path.read_bytes()) == (gen.fnv1a64(after), len(after))
    assert done.renamed == {VESTA: "Vestina"} and done.logs_only == {VESTA: "Vestina"}
    assert done.result.parents == {VESTA: [("Pennella", "mother"), ("Tilde", "mother"), ("Fabiana", "mother")]}
    assert ("write", SAVE) in events and kids_path in done.result.changed and orphans / SAVE in done.result.changed


def test_a_dead_or_away_child_keeps_the_parent_name(orphans):
    rec, asked = asked_of(orphans)
    before = (orphans / SAVE).read_bytes()
    aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    after = (orphans / SAVE).read_bytes()
    for s in AWAY + (DEAD_CHILD,):
        assert mother_name(before, s) == "Vesta" and mother_name(after, s) == "Vesta"
    assert vs.parse_save(after).villagers[11].name == "Vesta", "her own record is not renamed (VV: dead=False)"


def test_the_backup_is_made_before_a_parent_name_changes(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    held = []
    real_backup = sb.copy_save_folder

    def backup(folder, *args, **kwargs):
        result = real_backup(folder, *args, **kwargs)
        held.append(mother_name((result.backup_folder / SAVE).read_bytes(), AT_HOME[0]))
        return result

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    done = aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert held == ["Vesta"], "the backup holds the save as it was"
    assert done.result.backup.backup_folder.name.endswith("(before last names)")


def test_a_failure_part_way_puts_every_file_back(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    kids_path = gen.children_sidecar_path(orphans, 1)  # written after the save
    kids_path.parent.mkdir(parents=True)
    kids_path.write_bytes(gen.make_children_sidecar((orphans / SAVE).read_bytes(), 6, 11, 1, []))
    before = {k: v for k, v in tree(orphans).items() if "/Reconciliation/" not in k}
    real_write = rename._write_atomically
    calls = []

    def write(path, data):
        calls.append(path.name)
        if len(calls) == 2:                 # the save is written, then the next file fails
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(rename, "_write_atomically", write)
    with pytest.raises(aq.GiveBackError, match="every file was put back"):
        aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert calls[0] == SAVE and len(calls) >= 3, "the save was written, then put back"
    assert {k: v for k, v in tree(orphans).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(orphans, 1).exists(), "no answer kept"


def test_the_family_history_says_which_parent_names_changed(orphans):
    rec, asked = asked_of(orphans)
    aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    text = log_text(orphans)
    assert "  Mother: Vestina\r\n    Sex: Female\r\n    Head: 24\r\n    Body: 47\r\n" in text
    assert "] Death 1\r\n  Name: Vesta\r\n" in text, "a Death record is never renamed (VV)"
    record = text.split("] Last names given 1\r\n")[1].split("\r\n\r\n")[0]
    assert record.startswith("  Family member: Vestina\r\n    Old name: Vesta\r\n")
    for child in ("Pennella", "Tilde", "Fabiana"):
        assert f"    In the save: mother's name in {child}'s record\r\n" in record
    assert "Input" not in record and "Francone" not in record
    assert f"  How: {aq.GIVE_BACK_PARENTS_HOW}" in record
    assert "logs only" not in record


def test_repair_lists_the_parent_names_in_the_run_log(app, orphans):
    dialog, checklist = checklist_of(app, orphans)
    checklist._vf1_answers[MOTHER] = MOTHER_GIVE_BACK
    checklist._vf1_start()
    log = app.log_text.get("1.0", "end")
    assert ("  Vesta -> Vestina (not a living family member: the logs, and in the save the mother's name in "
            "Pennella's, Tilde's and Fabiana's records)\n") in log
    assert "  Changed: Virtual Families1.ldw\n" in log
    assert "the save was not changed" not in log
    dialog.destroy()


@pytest.mark.parametrize("new", ["Vestina Abcdefghij", "Vestina Abcdefghijk"])
def test_a_name_at_the_length_limit_fits_the_parent_field(orphans, new):
    """18 bytes, the room a family member's name keeps (ROOM), are stored whole; one more byte makes the short form,
    the whole name in the Names file (as every rename of a family member)."""
    assert len(new.encode("utf-8")) in (ln.ROOM, ln.ROOM + 1)
    result = ln.give_names_in_logs(orphans, 1, {VESTA: new}, processes=Processes(), now=NOW,
                                   how=aq.GIVE_BACK_LOGS_HOW, save_how=aq.GIVE_BACK_PARENTS_HOW)
    data = (orphans / SAVE).read_bytes()
    stored = mother_name(data, AT_HOME[0])
    book = vf1_names.Book(orphans)
    if len(new.encode("utf-8")) <= ln.ROOM:
        assert stored == new and not vf1_names.names_path(orphans, 1).exists()
    else:
        assert stored == vf1_names.short_form(new, ln.ROOM, {}) and stored.endswith(vf1_names.MARK)
        assert book.full(1, stored) == new
    assert [book.full(1, mother_name(data, s)) for s in AT_HOME] == [new] * 3
    assert result.parents[VESTA][0] == ("Pennella", "mother")


# ---------------------------------------------------------------------------
# Codex on #307: two give-back answers for the same family member are refused before anything changes; and a name
# given back after the ticked repairs renamed that member (Give last names to everyone in the family tree) follows them
# ---------------------------------------------------------------------------

NELLA = "rename|Nella|26|8|Pennella"
NELLA_GIVE_BACK = "Nella is right (give the name back)"


@pytest.fixture
def two_names(folder):
    """Two Birth records call Pennella (female, head 26, body 8) by two other names, Penny and Nella."""
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Penny") + BIRTH.format(name="Nella")))
    return folder


def test_two_names_given_back_to_one_member_are_refused_and_change_nothing(two_names, monkeypatch):
    rec, asked = asked_of(two_names)
    assert {RENAME, NELLA} <= {q.qid for q in asked}
    before = {k: v for k, v in tree(two_names).items() if "/Reconciliation/" not in k}
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("nothing is backed up or changed"))
    with pytest.raises(aq.GiveBackError, match="two names") as caught:
        aq.answer(two_names, 1, rec.family, asked, {RENAME: GIVE_BACK, NELLA: NELLA_GIVE_BACK},
                  processes=Processes(), now=NOW)
    assert "Penny" in str(caught.value) and "Nella" in str(caught.value)
    assert {k: v for k, v in tree(two_names).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(two_names, 1).exists(), "no answer kept: both questions are asked again"


def test_one_of_two_names_given_back_is_carried_out(two_names):
    rec, asked = asked_of(two_names)
    aq.answer(two_names, 1, rec.family, asked, {RENAME: GIVE_BACK, NELLA: rc.DONT_KNOW}, processes=Processes(),
              now=NOW)
    assert "Penny" in names_in_save(two_names)


def test_a_name_given_back_after_the_ticked_last_names_follows_the_member(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    ticks = dict(checklist._vf1_ticks)
    ticks["tree_last_names"].set(True)
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    save = names_in_save(renamed)
    assert "Penny" in save and not any(n.startswith("Pennella") for n in save)
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and " -> Penny\n" in log
    assert "the names were not given back" not in log
    dialog.destroy()


def test_a_name_given_back_after_the_ticked_last_names_follows_someone_not_living(app, gone):
    """Bingur is not a living family member: Give last names to everyone in the family tree renames him in the logs
    first, and the name is still given back to him under his new name (Codex on #307), never kept as an answer that
    changed nothing."""
    dialog, checklist = checklist_of(app, gone)
    ticks = dict(checklist._vf1_ticks)
    ticks["tree_last_names"].set(True)
    checklist._vf1_answers[DEAD] = DEAD_GIVE_BACK
    checklist._vf1_start()
    text = log_text(gone)
    assert "  Father: Bingo\r\n    Sex: Male\r\n    Head: 5\r\n    Body: 12\r\n" in text
    assert "  Father: Bingur" not in text
    record = text.split("] Last names given ")[-1]
    assert "    Old name: Bingur" in record and f"  How: {aq.GIVE_BACK_LOGS_HOW}\r\n" in record
    assert aq.answered(gone, 1) == {DEAD: DEAD_GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and " -> Bingo" in log
    assert "the names were not given back" not in log
    dialog.destroy()


def test_someone_not_living_is_followed_only_to_a_name_the_log_gives_them(gone):
    _rec, asked = asked_of(gone)
    question = next(q for q in asked if q.qid == DEAD)
    # the log still names him Bingur (the rename was not written): he keeps the question's target
    assert aq.retarget(gone, 1, [question], {("Bingur", "Bingur Cyphera")})[0].rename == ("Bingur", 5, 12, 0, "Bingo")
    history_file(gone).write_bytes(history_text(DEAD_BIRTH + (DEAD_CONCEPTION + DEAD_DEATH).replace(
        "Bingur", "Bingur Cyphera")))
    assert (aq.retarget(gone, 1, [question], {("Bingur", "Bingur Cyphera")})[0].rename
            == ("Bingur Cyphera", 5, 12, 0, "Bingo"))
    # two names the renames lead to, both in the log with his looks: nobody can say which is his
    history_file(gone).write_bytes(history_text(DEAD_BIRTH + DEAD_CONCEPTION.replace("Bingur", "Bingur Cyphera")
                                                + DEAD_DEATH.replace("Bingur", "Bingur Sola")))
    assert aq.retarget(gone, 1, [question], {("Bingur", "Bingur Cyphera"), ("Bingur", "Bingur Sola")})[0].rename \
        == ("Bingur", 5, 12, 0, "Bingo")


# ---------------------------------------------------------------------------
# The Q59 follow-up (approved by the main PC): a living mother's "expecting father" name follows a name given back too,
# as VV's renames do (src/vv_last_names.py:1499-1506: the expecting field, f.expecting with its 0x18 cap and its own
# looks, in the same loop as the father's and mother's names)
# ---------------------------------------------------------------------------

FATHER = "rename|Bengo|29|26|Bengor"
FATHER_GIVE_BACK = "Bengo is right (give the name back)"
FATHER_RECORDS = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Vesta\r\n    Sex: Female\r\n    Head: 24\r\n"
                  "    Body: 47\r\n  Father: Bengo\r\n    Sex: Male\r\n    Head: 29\r\n    Body: 26\r\n"
                  "  Generation: 6\r\n\r\n"
                  "[2026-10-26 09:00:00] Death 1\r\n  Name: Bengor\r\n  Sex: Male\r\n  Head: 29\r\n  Body: 26\r\n"
                  "  Generation: 6\r\n\r\n")
BENGOR = ("Bengor", 29, 26, 0)
EXPECTING_AT_HOME = 11      # Vesta: living, at home
EXPECTING_AWAY = 2          # a record away from home (left home), and one dead below: never changed
EXPECTING_DEAD = 6


def expecting_name(data: bytes, slot: int) -> str:
    at = record_at(data, slot) + 0x84                       # bio +0x7C, char[0x1C] (docs/vf1-save-format.md 2.4)
    return data[at:at + 0x1C].split(b"\0", 1)[0].decode("utf-8")


def with_expecting(data: bytes, slot: int, name: str, head: int, body: int) -> bytes:
    out = bytearray(data)
    rec = record_at(data, slot)
    out[rec + 0x84:rec + 0x84 + 0x1C] = name.encode("ascii").ljust(0x1C, b"\0")
    struct.pack_into("<ii", out, rec + 0xA0, body, head)    # bio +0x98 body, +0x9C head
    return bytes(out)


@pytest.fixture
def widow(folder):
    """Bengor (male, head 29, body 26) has died: not a living family member. Vesta, at home, was expecting by him; the
    same name is set in a record away from home and in a dead one. The log calls him Bengo."""
    data = with_value(with_value(fixture_save(), 0, 0xC, 0), EXPECTING_DEAD, 0xC, 0)     # health 0
    for slot in (EXPECTING_AT_HOME, EXPECTING_AWAY, EXPECTING_DEAD):
        data = with_expecting(data, slot, "Bengor", 29, 26)
    (folder / SAVE).write_bytes(data)
    history_file(folder).write_bytes(history_text(FATHER_RECORDS))
    return folder


def test_a_living_mothers_expecting_father_follows_a_name_given_back(widow, monkeypatch):
    rec, asked = asked_of(widow)
    assert next(q for q in asked if q.qid == FATHER).rename == (*BENGOR, "Bengo")
    before = (widow / SAVE).read_bytes()
    events = []
    real_backup, real_write = sb.copy_save_folder, rename._write_atomically

    def backup(folder, *args, **kwargs):
        events.append("backup")
        return real_backup(folder, *args, **kwargs)

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    done = aq.answer(widow, 1, rec.family, asked, {FATHER: FATHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert events[0] == "backup" and ("write", SAVE) in events
    after = (widow / SAVE).read_bytes()
    assert expecting_name(after, EXPECTING_AT_HOME) == "Bengo"
    assert expecting_name(after, EXPECTING_AWAY) == "Bengor" and expecting_name(after, EXPECTING_DEAD) == "Bengor"
    expected = bytearray(before)
    at = record_at(before, EXPECTING_AT_HOME) + 0x84
    expected[at:at + 0x1C] = b"Bengo".ljust(0x1C, b"\0")
    assert after == bytes(expected), "only that field changes"
    assert done.result.parents == {BENGOR: [("Vesta", "expecting father")]}
    record = log_text(widow).split("] Last names given 1\r\n")[1].split("\r\n\r\n")[0]
    assert "    In the save: expecting father's name in Vesta's record\r\n" in record
    assert f"  How: {aq.GIVE_BACK_PARENTS_HOW}" in record


def test_the_run_log_names_the_expecting_father_field():
    assert ln.parent_field_words([("Tilde", "mother"), ("Vesta", "expecting father")]) == (
        "the mother's name in Tilde's record and the expecting father's name in Vesta's record")


def test_a_failure_after_the_expecting_father_is_written_puts_every_file_back(widow, monkeypatch):
    rec, asked = asked_of(widow)
    kids_path = gen.children_sidecar_path(widow, 1)  # written after the save
    kids_path.parent.mkdir(parents=True)
    kids_path.write_bytes(gen.make_children_sidecar((widow / SAVE).read_bytes(), 6, 11, 1, []))
    before = {k: v for k, v in tree(widow).items() if "/Reconciliation/" not in k}
    real_write = rename._write_atomically
    calls = []

    def write(path, data):
        calls.append(path.name)
        if len(calls) == 2:
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(rename, "_write_atomically", write)
    with pytest.raises(aq.GiveBackError, match="every file was put back"):
        aq.answer(widow, 1, rec.family, asked, {FATHER: FATHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert calls[0] == SAVE
    assert {k: v for k, v in tree(widow).items() if "/Reconciliation/" not in k} == before


# ---------------------------------------------------------------------------
# An answer kept under a family member's older name (an alias: the name given back) and matched to the question now
# through it (listing: Row.ident the old id, Row.live.qid the new one) is changed and cleared under the question now,
# and replaces the old entry (Codex on #307)
# ---------------------------------------------------------------------------

SEX_OLD = "sex|('Pennella', 26, 8)"
SEX_NOW = "sex|('Penny', 26, 8)"
SEX_KEEP = "Keep as is: Penny is right"
SEX_RECORD = "Penny was right"
LATER = datetime(2026, 12, 15, 10, 0, 0)


def aliased_sex_answer(folder):
    """A sex answer kept under Pennella's id, the alias the give-back kept (Pennella -> Penny), and a reconciliation
    holding the same question back now under Penny's id (its answer found through the alias)."""
    import types
    options = [SEX_KEEP, SEX_RECORD, rc.DONT_KNOW]
    aq.keep(folder, 1, "Lorsieab2", [aq.Question(SEX_OLD, "Which sex?", options, "Which sex?", options)],
            {SEX_OLD: SEX_KEEP}, now=NOW, renamed={("Pennella", 26, 8, 1): "Penny"})
    note = rc.Finding("note", "sex", SEX_NOW, lambda tr: "Which sex? You answered.",
                      [lambda tr: SEX_KEEP, lambda tr: SEX_RECORD], SEX_KEEP, lambda tr: "Which sex?")
    return types.SimpleNamespace(answered=[note], family="Lorsieab2")


def edit_aliased_answer(app, folder, rec, clear: bool):
    import types
    asked, answers, state = [], {}, {"changed": {}, "cleared": set()}
    window = app._answered_questions_dialog(app.root, folder, types.SimpleNamespace(slot=1, name="Lorsieab2"), rec,
                                            asked, answers, state)
    [row] = window._vf1_rows
    assert (row.ident, row.live.qid, row.answer) == (SEX_OLD, SEX_NOW, SEX_KEEP)
    if clear:
        window._vf1_clears[row.ident].set(True)
    else:
        window._vf1_choices[row.ident].set(row.shown(SEX_RECORD))
    window._vf1_keep()
    return asked, answers, state


def test_an_answer_kept_under_an_older_name_is_changed_under_the_question_now(app, renamed):
    rec = aliased_sex_answer(renamed)
    asked, answers, state = edit_aliased_answer(app, renamed, rec, clear=False)
    # Asked again under the question's id now, with the new answer chosen, as a first answer is.
    assert [q.qid for q in asked] == [SEX_NOW] and answers == {SEX_NOW: SEX_RECORD}
    lines = aq.keep(renamed, 1, rec.family, asked, answers, state["changed"], state["cleared"], now=LATER)
    assert lines == [f"Answer changed: Which sex? -- {SEX_RECORD} (was: {SEX_KEEP})"]
    # The new answer replaces the one kept under the older name: one answer, used for the question now.
    assert aq.answered(renamed, 1) == {SEX_NOW: SEX_RECORD}
    assert [(r.ident, r.answer, r.matches) for r in aq.listing(renamed, 1, rec)] == [(SEX_NOW, SEX_RECORD, True)]
    assert aq.aliases(renamed, 1) == {("Pennella", 26, 8): ("Penny", 26, 8)}


def test_an_answer_kept_under_an_older_name_is_cleared(app, renamed):
    rec = aliased_sex_answer(renamed)
    asked, answers, state = edit_aliased_answer(app, renamed, rec, clear=True)
    assert [q.qid for q in asked] == [SEX_NOW] and answers == {SEX_NOW: rc.DONT_KNOW}
    lines = aq.keep(renamed, 1, rec.family, asked, answers, state["changed"], state["cleared"], now=LATER)
    assert lines == [f"Answer cleared (asked again): Which sex? -- was: {SEX_KEEP}"]
    assert aq.answered(renamed, 1) == {} and aq.listing(renamed, 1, rec) == []


# ---------------------------------------------------------------------------
# Codex on #307 (vf1_last_names.py:1249): a logs-only rename never writes through a link (a junction or a symbolic
# link). As give_last_names does (vf1_long_paths.link_in_the_way, vf1_save_backup.link_refusal), every file it would
# write -- the save, the re-matched data files and the Names file of a long name -- is looked at before the backup,
# and one with a link on its way changes nothing at all.
# ---------------------------------------------------------------------------

from test_link_safe_tree_names_sidecars import LINKED, junction, move_out, snapshot  # noqa: E402,F401


@pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")
@pytest.mark.parametrize("linked, new", [
    (vf1_names.names_path, "Vestina Abcdefghijk"),                  # a long name: its Names file's folder
    (gen.children_sidecar_path, "Vestina"),                          # a data file re-matched: its folder
])
def test_a_logs_only_rename_never_writes_through_a_link(orphans, tmp_path, junction, linked, new):  # noqa: F811
    before_save = (orphans / SAVE).read_bytes()
    kids = gen.children_sidecar_path(orphans, 1)
    kids.parent.mkdir(parents=True, exist_ok=True)
    kids.write_bytes(gen.make_children_sidecar(before_save, 6, 11, 1, []))
    move_out(linked(orphans, 1).parent, tmp_path / "Outside", junction)
    before, outside = snapshot(orphans), snapshot(tmp_path / "Outside")
    with pytest.raises(ln.LastNamesError, match=re.escape(LINKED)):
        ln.give_names_in_logs(orphans, 1, {VESTA: new}, processes=Processes(), now=NOW,
                              how=aq.GIVE_BACK_LOGS_HOW, save_how=aq.GIVE_BACK_PARENTS_HOW)
    assert snapshot(orphans) == before and snapshot(tmp_path / "Outside") == outside
    assert sb.list_backups(orphans) == [], "refused before the backup"


# ---------------------------------------------------------------------------
# Codex on #307 (vf1_reconcile.py:591): the save's older copies show successive names (Ann, then Beth, then Clara);
# each change's "give the name back" renames the family member as they are in the save now, never the name an older
# copy gave them, and two give-backs for that one member are refused as two names
# ---------------------------------------------------------------------------

ANN_BETH = "rename|Ann|43|3|Beth"
BETH_CLARA = "rename|Beth|43|3|Clara"


@pytest.fixture
def successive(tmp_path):
    """Ann (female, head 43, body 3) is Ann in Virtual Families21.ldw, Beth in Virtual Families41.ldw and Clara in the
    save now; Bob is Bob in all three. No record says she was renamed."""
    import test_retro_renames as copies
    folder = copies.make_folder(tmp_path, copies.save({0: "Clara", 1: "Bob"}))
    (folder / "Virtual Families21.ldw").write_bytes(copies.save({0: "Ann", 1: "Bob"}, earlier=2 * copies.DAY))
    (folder / "Virtual Families41.ldw").write_bytes(copies.save({0: "Beth", 1: "Bob"}, earlier=copies.DAY))
    copies.write_log(folder)
    return folder


def test_a_give_back_across_successive_names_renames_the_member_in_the_save_now(successive):
    rec, asked = asked_of(successive)
    questions = {q.qid: q for q in asked}
    assert {ANN_BETH, BETH_CLARA} <= set(questions)
    # both changes rename the family member the save holds now: Clara
    assert questions[ANN_BETH].rename == ("Clara", 43, 3, 1, "Ann")
    assert questions[BETH_CLARA].rename == ("Clara", 43, 3, 1, "Beth")
    aq.answer(successive, 1, rec.family, asked, {ANN_BETH: "Ann is right (give the name back)"},
              processes=Processes(), now=NOW)
    save = names_in_save(successive)
    assert "Ann" in save and "Clara" not in save


def test_two_give_backs_across_successive_names_are_refused_as_two_names(successive, monkeypatch):
    rec, asked = asked_of(successive)
    before = names_in_save(successive)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("nothing is backed up or changed"))
    with pytest.raises(aq.GiveBackError, match="two names"):
        aq.answer(successive, 1, rec.family, asked, {ANN_BETH: "Ann is right (give the name back)",
                                                     BETH_CLARA: "Beth is right (give the name back)"},
                  processes=Processes(), now=NOW)
    assert names_in_save(successive) == before
    assert not aq.path(successive, 1).exists()