"""Custom Stuff: Your Own Names (vf1_custom_stuff.py, its window, vf1custom.dll).

* The rules: which names are kept, how each is stored, and the game's own copy of the lists.
* The window, on Tk (skipped without a screen): load, check, import, save, close.
* The DLL (with Visual Studio): built with /W4 /WX and run against custom_names_harness.exe, a stand-in game that holds
  the game's own naming routine; the names it gives, their odds, and a game that differs by one byte left alone.
* The game itself (with the vanilla executable): the routine's bytes are the ones the DLL looks for.
* The two patchers' shared source is one source (its SHA-256 is pinned in both repositories).
"""
from __future__ import annotations

import collections
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))

import vf1_custom_stuff as cs  # noqa: E402
import vf1_last_names as ln  # noqa: E402

SHARED = ROOT / "native/shared"
DLL = "vf1custom.dll"
STARTUP = "VF1Custom_Startup"
POOL = 151                       # names the game rolls among
# Change both patchers' copies together, and this in both.
SHARED_SHA256 = {
    "custom_names.h": "f5a64a19bdb9e432295cfea8afa039429f94d95086ae0463787da1b9b96b9537",
    "custom_names_harness.c": "1d6f12f4f677057b1b6ebca9cff28ba9c611acef12cc918bb88861bf1e8bbd2b",
}


def test_the_shared_source_is_the_pinned_one():
    for name, sha in SHARED_SHA256.items():
        assert hashlib.sha256((SHARED / name).read_bytes()).hexdigest() == sha, name


# ---- the rules

@pytest.mark.parametrize("name, stored, needs", [
    ("Zorin", b"Zorin", False), ("René", b"Ren\xe9", False), ("O'Brien", b"O'Brien", False),
    ("Аня", "Аня".encode(), True), ("Žofie", b"\x8eofie", True),
    ("Ã©x", "Ã©x".encode(), True),          # the one-byte letters would read back as "é"
])
def test_a_name_is_stored_as_the_game_stores_it(name, stored, needs):
    assert cs.stored(name) == (stored, needs)


@pytest.mark.parametrize("kind, name", [
    ("male", "two words"), ("male", "a,b"), ("male", "a%s"), ("male", "a\tb"), ("male", "a\u00a0b"), ("male", "a\x07"),
    ("male", "XVI"), ("male", "Abcdefghijk"), ("male", "Аннапол"), ("last", "Abcdefghijklm"), ("last", "Аня"),
    ("male", "Zorin..."), ("last", "Smith..."), ("last", "Smi\u2026"),       # the mark of a name cut short
])
def test_a_refused_name_says_why(kind, name):
    problem, _note = cs.entry_problem(kind, name)
    assert problem


def test_the_list_skips_notes_and_refuses_doubles_and_the_games_own():
    text = "\ufeff# mine\r\nZorin\r\n\r\n  René \r\nzorin\r\n" + cs.STOCK_MALE[5].lower() + "\r\nАня\r\n"
    checked = cs.check_entries("male", text)
    assert [(c.line, c.text, c.ok) for c in checked] == [
        (2, "Zorin", True), (4, "René", True), (5, "zorin", False), (6, cs.STOCK_MALE[5].lower(), False),
        (7, "Аня", True)]
    assert checked[-1].note and not checked[0].note
    assert not cs.check_entries("last", ln.POOL[0])[0].ok
    many = "\n".join(f"N{i}" for i in range(cs.LIST_MAX + 3))
    assert len(cs.kept_entries("male", many)) == cs.LIST_MAX


def test_the_games_own_lists_are_whole():
    assert len(cs.STOCK_MALE) == len(set(cs.STOCK_MALE)) >= POOL
    assert len(cs.STOCK_FEMALE) == len(set(cs.STOCK_FEMALE)) >= POOL


def patched(tmp_path: Path) -> Path:
    game = tmp_path / "game"
    (game / cs.PATCHER_FILES).mkdir(parents=True)
    (game / cs.PATCHER_FILES / DLL).write_bytes(b"")
    return game


def test_the_library_is_copied_into_a_patched_game_only(tmp_path):
    root = tmp_path / "library"
    cs.write_library("male", "Zorin\ntwo words\n", root)
    assert cs.apply_library(tmp_path, root) is None and not (tmp_path / cs.PATCHER_FILES).exists()
    game = patched(tmp_path)
    target = cs.apply_library(game, root)
    male = target / cs.FILE_NAMES["male"]
    assert [x for x in male.read_text("utf-8").split("\n") if x and x[0] != "#"] == ["Zorin"]
    assert not (target / cs.FILE_NAMES["female"]).exists()
    cs.write_library("male", "", root)
    cs.apply_library(game, root)
    assert [x for x in male.read_text("utf-8").split("\n") if x and x[0] != "#"] == []     # removed there too
    assert cs.read_library("male", root) == "" and cs.read_library("last", root) == ""
    assert cs.patched_copies(["", str(tmp_path), f'"{game}"', game]) == [game.resolve()]


def test_a_newly_unzipped_patcher_keeps_the_names_the_game_has(tmp_path):
    game, root = patched(tmp_path), tmp_path / "library"
    male, last = (game / cs.game_file(kind) for kind in ("male", "last"))
    male.parent.mkdir()
    male.write_text("# note\nZorin\n", "utf-8")
    last.write_text("Fairweather\n", "utf-8")
    cs.write_library("last", "", root)                              # emptied by the player: not "no list"
    planned = cs.planned_files(game, root)
    assert planned[cs.game_file("male")] == male.read_bytes() and cs.game_file("female") not in planned
    assert b"Fairweather" not in planned[cs.game_file("last")]
    cs.adopt_names([tmp_path / "nowhere", game], root)
    assert cs.kept_entries("male", cs.read_library("male", root)) == ["Zorin"]
    assert cs.read_library("last", root) == "" and not cs.library_path("female", root).exists()
    cs.write_library("male", "Starla\n", root)
    cs.adopt_names([game], root)                                    # a list of its own is never touched
    assert cs.read_library("male", root) == "Starla\n"


def test_the_window_opens_with_the_names_the_game_has(tmp_path, root):
    import vf1_custom_stuff_window as win
    game = patched(tmp_path)
    (game / cs.game_file("male")).parent.mkdir()
    (game / cs.game_file("male")).write_text("Zorin\n", "utf-8")
    top = win.open_custom_stuff(root, [str(game)], tmp_path / "library")
    assert cs.kept_entries("male", top.custom_stuff.text_of("male")) == ["Zorin"] and not top.custom_stuff.dirty()
    top.destroy()


def test_the_players_last_names_join_the_patchers_own_draws(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, "LIBRARY_DIR", tmp_path)
    assert ln.pool() == ln.POOL
    cs.write_library("last", "Fairweather\nbad name\n")
    assert ln.pool() == ln.POOL + ("Fairweather",)
    cs.write_library("last", "Fairweather\nApplewood\n")
    assert ln.pool() == ln.POOL + ("Fairweather", "Applewood")


def test_the_prompt_and_the_template_follow_the_rules():
    for kind in cs.KINDS:
        prompt = cs.ai_prompt(kind, 25)
        assert "25 new" in prompt and cs.stock_entries(kind)[3] in prompt
        assert all(c.ok for c in cs.check_entries(kind, cs.template_text(kind)))
        assert len(cs.kept_entries(kind, cs.template_text(kind))) == 2


# ---- the window

@pytest.fixture(scope="module")
def root():
    tk = pytest.importorskip("tkinter")
    for attempt in range(3):
        try:
            made = tk.Tk()
            break
        except tk.TclError as exc:              # several workers starting Tk at once can miss its own files
            if attempt == 2:
                pytest.skip(f"no screen: {exc}")
            time.sleep(0.5)
    made.withdraw()
    yield made
    made.destroy()


@pytest.fixture
def window(tmp_path, root):
    import vf1_custom_stuff_window as win
    cs.write_library("male", "Zorin\n", tmp_path / "library")
    top = win.open_custom_stuff(root, [str(patched(tmp_path))], tmp_path / "library")
    yield top.custom_stuff
    if top.winfo_exists():
        top.destroy()


def test_the_window_opens_wide_enough_for_its_text(tmp_path, root, monkeypatch):
    import tkinter as tk

    import vf1_custom_stuff_window as win
    asked, real = [], tk.Toplevel.geometry
    monkeypatch.setattr(tk.Toplevel, "geometry", lambda self, new=None: asked.append(new) or real(self, new))
    top = win.open_custom_stuff(root, [], tmp_path / "library")
    width, height = (int(n) for n in [a for a in asked if a][-1].split("x"))
    assert width >= min(640, top.winfo_screenwidth() - 80)
    assert height >= min(560, top.winfo_screenheight() - 160)
    top.destroy()


def test_the_window_checks_imports_and_saves(window, tmp_path, monkeypatch):
    import vf1_custom_stuff_window as win
    assert window.text_of("male") == "Zorin\n" and not window.dirty()
    window.editors["male"].insert("end", "two words\n")
    assert [c.ok for c in window.check("male")] == [True, False]
    assert "two words" in window.problems["male"].get()
    mine = tmp_path / "mine.txt"
    mine.write_bytes(b"\xef\xbb\xbfStarla\r\nRen\xc3\xa9e\r\n")
    monkeypatch.setattr(win.filedialog, "askopenfilename", lambda **_kw: str(mine))
    window.import_file("female")
    assert window.text_of("female") == "Starla\nRenée\n" and window.dirty()
    assert window.save() and not window.dirty()
    copy = tmp_path / "game" / cs.PATCHER_FILES / cs.GAME_SUBFOLDER
    assert cs.kept_entries("female", (copy / cs.FILE_NAMES["female"]).read_text("utf-8")) == ["Starla", "Renée"]
    assert str(tmp_path / "game") in window.status_var.get()
    out = tmp_path / "prompt.txt"
    monkeypatch.setattr(win.filedialog, "asksaveasfilename", lambda **_kw: str(out))
    window.ai_kind.current(2)
    window.refresh_prompt()
    window.save_prompt()
    assert "last names" in out.read_text("utf-8")
    window.save_template()
    assert len(cs.kept_entries("last", out.read_text("utf-8"))) == 2


def test_the_window_asks_before_it_closes_over_changes(window, monkeypatch):
    import vf1_custom_stuff_window as win
    window.editors["last"].insert("end", "Fairweather")
    monkeypatch.setattr(win.messagebox, "askyesnocancel", lambda *_a, **_kw: None)
    window.close()
    assert window.top.winfo_exists()
    monkeypatch.setattr(win.messagebox, "askyesnocancel", lambda *_a, **_kw: False)
    window.close()
    assert not window.top.winfo_exists() and cs.read_library("last", window.root) == ""


# ---- the DLL

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    vcvars = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
    if os.name != "nt" or not vcvars.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("custom_names")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_custom.bat"), "harness"], capture_output=True,
                       text=True, env=dict(os.environ, VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    folder = out / cs.GAME_SUBFOLDER
    folder.mkdir()
    (folder / cs.FILE_NAMES["male"]).write_bytes(
        "\ufeff# mine\r\nZorin\r\nRené\r\n\r\ntwo words\r\nXVI\r\na%b\r\nZorin\r\nStar...\r\nSta\u2026\r\nAbcdefghijk\r\nАня\r\nÃ©x\r\n".encode())
    (folder / cs.FILE_NAMES["female"]).write_bytes(b"Starla")
    (folder / cs.FILE_NAMES["last"]).write_bytes("Fairweather\nO'Brien\nSmith...\nSmi\u2026\nАня\nAbcdefghijklm\n".encode())
    return out


def run(folder: Path, *args) -> list[bytes]:
    r = subprocess.run([str(folder / "custom_names_harness.exe"), DLL, STARTUP, *map(str, args)], cwd=folder,
                       capture_output=True, timeout=120)
    assert r.returncode == 0, (r.returncode, r.stdout[-300:])
    return r.stdout.replace(b"\r\n", b"\n").split(b"\n")


def test_custom_names_are_as_likely_as_the_games_own(built):
    draws = 200000
    lines = run(built, draws)
    assert lines[0] == b"started 1"
    count = collections.Counter(lines)
    names = {sex: {k.split(b" ", 1)[1]: n for k, n in count.items() if k.startswith(sex + b" ")}
             for sex in (b"male", b"female")}
    assert set(names[b"male"]) == {b"Male%d" % i for i in range(1, POOL + 1)} | {b"Zorin", b"Ren\xe9"}
    assert set(names[b"female"]) == {b"Female%d" % i for i in range(1, POOL + 1)} | {b"Starla"}
    for sex, own in ((b"male", (b"Zorin", b"Ren\xe9")), (b"female", (b"Starla",))):
        expected = draws / (POOL + len(own))
        for name in own:                                    # 6 standard deviations
            assert abs(names[sex][name] - expected) < 6 * expected ** 0.5, (name, names[sex][name], expected)
    assert [x for x in lines if x.startswith(b"last ")] == [b"last Fairweather", b"last O'Brien"]


def test_letters_the_games_fonts_lack_need_a_unicode_companion(built):
    (built / "vf1text.dll").write_bytes((built / DLL).read_bytes())
    own = {x for x in run(built, 20000, "vf1text.dll") if x.startswith(b"male ") and b"Male" not in x}
    assert own == {b"male Zorin", b"male Ren\xe9", b"male " + "Аня".encode(), b"male " + "Ã©x".encode()}


def test_another_game_is_left_alone(built):
    assert run(built, 1, "-", "damaged")[:2] == [b"started 0", b"changed 0"]


def test_empty_lists_change_nothing(built, tmp_path):
    for name in (DLL, "custom_names_harness.exe"):
        (tmp_path / name).write_bytes((built / name).read_bytes())
    lines = run(tmp_path, 2000)
    assert lines[0] == b"started 0"
    assert all(b"Male" in x or b"Female" in x for x in lines[1:] if x)


def test_the_vanilla_routine_is_the_one_the_dll_looks_for():
    folder = os.environ.get("VF1_VANILLA_DIR")
    exe = Path(folder or "") / "Virtual Families.exe"
    if not folder or not exe.is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    data = exe.read_bytes()
    source = (ROOT / "native" / "vf1custom" / "vf1custom.c").read_text("utf-8")

    def array(name: str) -> bytes:
        return bytes(int(x, 16) for x in source.split(f"{name}[] = {{", 1)[1].split("}", 1)[0].replace("\n", " ").split(",")
                     if x.strip())
    for name, va in (("roll", 0x4896F0), ("tail", 0x489788), ("out", 0x48974D)):
        assert f"0x{va:X}u" in source
        at, bytes_ = va - 0x400000, array(name)
        assert data[at:at + len(bytes_)] == bytes_, name
    for va, names in ((0x4D6FC8, cs.STOCK_MALE), (0x4D73C8, cs.STOCK_FEMALE)):
        at = va - 0x400000
        assert data[at:data.index(0, at)].decode("cp1252").rstrip(",").split(",") == list(names)


def test_the_row_and_the_loader():
    import json
    rows = {s["id"]: s for s in json.loads((ROOT / "patcher" / "manifest.json").read_text("utf-8"))["settings"]}
    row = rows["CustomNames"]
    assert row["label"] == "Custom Stuff: Your Own Names" and row["default"] is True
    assert row["files"] == [{"source": DLL, "target": f"{cs.PATCHER_FILES}/{DLL}"}]
    fun = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text("utf-8")
    assert fun.index(f'LoadFixCompanion(L"{DLL}", "{STARTUP}")') > fun.index('SettingOn(L"CustomNames", true)')
    last = (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text("utf-8")
    assert last.count(f'GetModuleHandleW(L"{DLL}")') == 2
