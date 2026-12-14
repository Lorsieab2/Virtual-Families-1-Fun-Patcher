"""What a "nothing changed" test leaves out of its snapshot of a save folder.

Every family window (Rename, Copy, Last Names, Skin Tones, Game Speed, the Family Tree Maker, Check and Repair) runs
the read-only reconciliation on its own when a family is chosen, and writes its report to
"Virtual Families 1 Patcher\\Save <N>\\Logs\\Reconciliation\\" (vf1_reconcile_view). That folder, and only that one,
is not a change the tests look for; every other file still has to be the same."""
import re
import sys
from pathlib import PurePath

_REPORT = re.compile(r"(?:^|/)Save \d+/Logs/Reconciliation(?:/|$)")


def is_reconciliation_report(relative) -> bool:
    """True for a path (relative to the save folder; str or Path) inside some Save <N>/Logs/Reconciliation/."""
    return _REPORT.search(PurePath(relative).as_posix()) is not None


def wait_for_reports() -> None:
    """Every reconciliation worker still running, waited for (vf1_reconcile_view.wait_for_workers): a snapshot
    taken meanwhile could read a report's temporary file while it is written (PermissionError) or just as it is moved
    into place (FileNotFoundError). No worker starts while a test's own code runs: only a Tk event starts one."""
    view = sys.modules.get("vf1_reconcile_view")
    if view is not None:
        view.wait_for_workers()


def without_reconciliation_reports(snapshot: dict) -> dict:
    """The snapshot ({relative path: bytes}) without the reconciliation's reports."""
    return {key: value for key, value in snapshot.items() if not is_reconciliation_report(key)}
