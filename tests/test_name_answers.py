"""Name answers carried out as the Virtual Villagers patcher carries them out (the owner's answer to Q59, 2026-12-14:
"carry out name answers like VV. Back up first, then apply the answer to the save and the logs, matching VV's code").

The Virtual Villagers patcher's Repair Saves & Logs (src/vv_log_tools.py approve_repair; src/vv_reconcile.py remember
and give_names_back): of the read-only reconciliation's answers, only "<the record's name> is right (give the name back)"
changes anything. That family member gets the name back in the save and the logs through the patcher's own renames,
the save folder backed up first ("(before last names)"); only then is every answer kept. A rename that fails keeps no
answer, so every question is asked again. Every other answer changes nothing but the answers file, as before.

Every save folder here is built in tmp_path from a real save's fixture (tests/fixtures/vf1_saves) with a fake process
list; no real save, game or process is touched.
"""
from __future__ import annotations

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
    with pytest.raises(aq.GiveBackError):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(running=True), now=NOW)
    assert tree(renamed) == before and not aq.path(renamed, 1).exists()


def test_every_other_answer_changes_nothing_but_the_answers_file(renamed, monkeypatch):
    """Today's behavior for every answer but "give the name back": kept, and nothing else written, no backup."""
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("no backup for these answers"))
    answers = {RENAME: KEEP, asked[1].qid: asked[1].options_en[0]}
    done = aq.answer(renamed, 1, rec.family, asked, answers, processes=Processes(), now=NOW)
    assert done.renamed == {} and done.result is None and len(done.lines) == 2
    after = tree(renamed)
    assert set(after) - set(before) == {aq.path(renamed, 1).relative_to(renamed).as_posix()}
    assert all(after[k] == v for k, v in before.items() if "/Reconciliation/" not in k)
    assert aq.answered(renamed, 1) == answers


def test_repair_gives_the_name_back_and_lists_it_in_the_run_log(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    assert RENAME in [q.qid for q in checklist._vf1_asked]
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    assert "Penny" in names_in_save(renamed)
    assert [p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir()][0].endswith("(before last names)")
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and "  Pennella -> Penny\n" in log
    assert "(nothing in the save or the logs was changed)" not in log
    assert app.shown[-1][0] == "showinfo" and "Pennella -> Penny" in app.shown[-1][1][1]
    dialog.destroy()


def test_repair_with_a_failed_backup_says_so_and_changes_nothing(app, renamed, monkeypatch):
    dialog, checklist = checklist_of(app, renamed)
    before = {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k}

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    checklist._vf1_answers[RENAME] = GIVE_BACK
    checklist._vf1_start()
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(renamed, 1).exists()
    assert app.shown[-1][0] == "showerror" and "could not be given back" in app.shown[-1][1][1]
    assert "the names were not given back" in app.log_text.get("1.0", "end")
    dialog.destroy()
