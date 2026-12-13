"""The shared both-scroll-bars helper for Tk (patcher/scroll_both.py): the Virtual Villagers Fun Patcher's, copied byte
for byte (the owner, 2026-12-12: every window shows a horizontal and a vertical scroll bar, always, grayed when nothing
overflows). The copy matches its record, data/scroll_both_tk_source.json (data/scroll_both_source.json is the in-game
dialogs' native/common/scroll_both.h: tests/test_dialog_scroll_bars.py), keeps its bytes (no line ending conversion)
and ships with the patcher; its own words go through the window-text lookup (vf1_scrollbars.use_window_text)."""
import hashlib
import json
import re
from pathlib import Path

import scroll_both
import vf1_scrollbars
import vf1_window_text as wt

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "data" / "scroll_both_tk_source.json").read_text(encoding="utf-8"))


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_copy_is_the_virtual_villagers_copy_byte_for_byte():
    assert sorted(RECORD["files"]) == ["patcher/scroll_both.py"]
    for path, pins in RECORD["files"].items():
        data = (ROOT / path).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], path
        assert _git_blob(data) == pins["git_blob"], path
        assert b"\r\n" not in data, f"{path}: its line endings were converted"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert RECORD["source_path"] == "src/scroll_both.py"
    assert Path(scroll_both.__file__).resolve() == (ROOT / "patcher" / "scroll_both.py").resolve()


def test_git_keeps_the_copys_bytes():
    rules = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    for path in RECORD["files"]:
        assert f"{path} -text" in rules, path


def test_the_patcher_ships_it():
    """A release holds every module in patcher/ (tools/package_release.py), this one among them."""
    source = (ROOT / "tools" / "package_release.py").read_text(encoding="utf-8")
    assert 'for path in sorted((ROOT / "patcher").glob("*.py")):' in source
    assert (ROOT / "patcher" / "scroll_both.py").is_file()


def test_its_own_words_are_window_lines_with_its_english():
    """Every word scroll_both shows (scroll_both.TEXTS) is a window line here, with the same English: a recopy whose
    English changed fails here until the line is declared again."""
    assert set(vf1_scrollbars.SCROLL_BOTH_WORDS) == set(scroll_both.TEXTS)
    for key, english in scroll_both.TEXTS.items():
        line = vf1_scrollbars.SCROLL_BOTH_WORDS[key]
        assert str(line) == english, key
        assert line.name == f"scroll_both.{key}"
    rows = {row["name"]: row["english"]
            for row in json.loads((ROOT / "data" / "vf1_window_strings.json").read_text(encoding="utf-8"))["strings"]}
    for key, english in scroll_both.TEXTS.items():
        assert rows[f"scroll_both.{key}"] == english


def test_the_patcher_installs_the_lookup_when_it_starts():
    source = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    main = source.split("\ndef main(", 1)[1]
    assert main.index("vf1_window_text.load_chosen()") < main.index("vf1_scrollbars.use_window_text()") \
        < main.index("VF1PatcherGUI(root)")


def test_its_words_follow_the_chosen_translation():
    try:
        vf1_scrollbars.use_window_text()
        assert scroll_both.text("cancel") == "Cancel"
        wt.use({wt.key_of("scroll_both.cancel", "Cancel"): "Annuler",
                wt.key_of("scroll_both.smallest", "The smallest allowed is {minvalue}."):
                    "Le plus petit permis est {minvalue}."}, "fr")
        assert scroll_both.text("cancel") == "Annuler"
        assert scroll_both.text("ok") == "OK"                              # not translated: the English
        assert scroll_both.text("smallest").format(minvalue=3) == "Le plus petit permis est 3."
        # A word whose English is no longer what is declared here: its English, never an old translation.
        assert vf1_scrollbars.scroll_both_text("cancel", "Cancel now") == "Cancel now"
    finally:
        wt.use({})
        scroll_both.set_text(None)
