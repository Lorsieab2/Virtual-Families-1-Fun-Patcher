"""Writes native/vf1fun/more_events_data.inc from patcher/vf1_more_events.py (More Events' events as Custom Events'
structures; every text marked for the patch-strings list). Run it after changing the events, then
`python tools/vf1_patch_text.py`. tests/test_more_events.py fails when the file is stale."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))
import mixer_sense_check  # noqa: E402
import vf1_more_events  # noqa: E402

OUTPUT = ROOT / "native" / "vf1fun" / "more_events_data.inc"


def render() -> bytes:
    # the mixers' combos must all make sense before the table is written (the owner, 2026-12-11)
    mixer_sense_check.assert_sense()
    return vf1_more_events.native_table().replace("\n", "\r\n").encode("utf-8")


def main() -> int:
    OUTPUT.write_bytes(render())
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
