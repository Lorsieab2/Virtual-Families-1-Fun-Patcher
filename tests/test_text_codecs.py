"""No patcher module reads or writes text with a narrow codec where a name, a path or translated text can reach it.

Virtual Families 1 names may hold any Unicode text ("Pénella Ωλ花"), so an "ascii", "latin-1", "cp1252" or
"utf-16" encode or decode that such text reaches is a crash (UnicodeEncodeError / UnicodeDecodeError). Save and log
text goes through patcher/vf1_text.py (the one rule: Windows-1252 bytes where they read back, UTF-8 for the rest);
paths go to Windows as str (the wide APIs).

The source scan (ported from the Virtual Families 2 patcher's tests/test_shared_text_rule.py) finds every narrow
codec any patcher/*.py names, and fails on one that is not in ALLOWED (each with the number of uses in that module
and why it is safe), on an allowed entry that no longer matches, and on a text file opened without naming its codec
(the default is the Windows code page, Windows-1252). The rest drives the allowed sites a name can reach with
non-ASCII names and checks that ASCII names give the same bytes as before.

The picture kit (src/picture_kit: the shared picture kit, copied byte for byte and never edited here) is not under
patcher/, so the scan never sees it; FOREIGN skips it if a copy is ever put beside the modules.
"""
from __future__ import annotations

import ast
import locale
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import child_documents
import vf1_looks_files as lf
import vf1_move_slot as ms
import vf1_patcher as vp
import vf1_text

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "patcher"

UNICODE_NAME = "Pénella Ωλ花"            # no single-byte form: é is one byte, Ω λ 花 are UTF-8
CP1252_NAME = "Zoë"                      # the game's single-byte path: ë is the one byte 0xEB
ASCII_NAME = "Smith"

# ---------------------------------------------------------------- the source scan

# (module, codec): (uses, why it is safe). Every other narrow codec in patcher/*.py fails.
ALLOWED = {
    ("translation_format.py", "utf-16-le"): (2, "a translation file with a UTF-16 LE BOM (full Unicode; bad bytes "
                                                "raise TranslationError), and counting UTF-16 units of decoded text"),
    ("translation_format.py", "utf-16-be"): (1, "a translation file with a UTF-16 BE BOM (full Unicode; bad bytes "
                                                "raise TranslationError)"),
    ("vf1_art_fonts.py", "latin-1"): (1, "the game's single-byte font tables: glyph labels and fixed sample text, "
                                         "with errors=\"replace\""),
    ("vf1_family_tree.py", "ascii"): (2, "base64 text of a picture"),
    ("vf1_game_fonts.py", "latin-1"): (1, "a C string in the game's executable (never raises)"),
    ("vf1_glyph_color.py", "utf-16-le"): (1, "counting UTF-16 units of text handed to DirectWrite (surrogatepass, "
                                             "as ctypes passes it)"),
    ("vf1_glyph_gdi.py", "utf-16-le"): (1, "counting UTF-16 units of text handed to GDI (surrogatepass, as ctypes "
                                           "passes it)"),
    ("vf1_glyph_gdi.py", "utf-16-be"): (1, "a font file's own name table (errors=\"replace\")"),
    ("vf1_glyph_gdi.py", "mac_roman"): (1, "a font file's own name table, Macintosh records (errors=\"replace\")"),
    ("vf1_line_break.py", "utf-16-le"): (1, "UTF-16 units for ICU's line breaker (surrogatepass)"),
    ("vf1_log_tools.py", "latin-1"): (1, "checking that Slot <N>.ini (numbers the game writes) parses; never raises"),
    ("vf1_looks_files.py", "ascii"): (5, "the files' fixed first line and the hex digits of stored names (a "
                                         "non-hex field is caught and kept)"),
    ("vf1_move_slot.py", "ascii"): (1, "\"(Save <number>)\"; the family name's bytes are kept as they are"),
    ("vf1_patcher.py", "utf-16"): (2, "settings.ini when it has a UTF-16 BOM (Windows' Unicode ini form)"),
    ("vf1_patcher.py", "latin-1"): (4, "settings.ini without a BOM (ANSI; every byte round-trips), kept ANSI only "
                                       "while all its text is ASCII (encode_ini)"),
    ("vf1_patcher.py", "utf-16-le"): (1, "settings.ini in Windows' Unicode form (BOM + UTF-16 LE) once any letter in "
                                         "it is not ASCII (encode_ini); every reader uses the wide profile calls"),
    ("vf1_patcher.py", "ascii"): (3, "HDScale=<number> and the HD art's index.txt (the patcher's own art names)"),
    ("vf1_last_names.py", "mbcs"): (1, "vf1last.dll's note of fresh files: paths in the ANSI code page, as the DLL "
                                       "writes them (errors=\"replace\"; UTF-8 where there is no ANSI code page; "
                                       "never name text)"),
    ("vf1_save_layout.py", "mbcs"): (1, "counting a path's bytes in the ANSI code page, as the DLLs build it "
                                     "(errors=\"replace\"; never save text)"),
    ("vf1_sex_changes.py", "ascii"): (2, "the M / F letters of a Sex Changes line (errors=\"replace\"); the name "
                                          "goes through vf1_text"),
    ("vf1_text.py", "ascii"): (2, "the rule's own fast path, only for text that is all ASCII"),
    ("vf1_text.py", "latin-1"): (1, "a log line holding a NUL byte (never raises)"),
    ("vf1_translation_strings.py", "ascii"): (1, "the names of the string table's records in the executable "
                                                 "(UnicodeDecodeError caught)"),
    ("vf1_translation_strings.py", "cp1252"): (1, "the game's own English lines in the executable (UnicodeDecodeError "
                                                  "caught)"),
    ("vf1_translations_github.py", "ascii"): (2, "a translator's name made into a file-name part (errors=\"ignore\")"),
    ("vf1_unicode_font.py", "latin-1"): (1, "a new settings.ini starts as ANSI; encode_ini makes it Unicode once a "
                                            "font's name is not ASCII"),
}
# Modules shared byte for byte with the owner's other patchers, never edited here: not scanned.
FOREIGN = {"picture_kit": "shared picture kit, copied byte for byte"}

# VF2's CODEC, except that a codecs call's file mode ("r", "wb") is not taken for its codec.
CODEC = re.compile(r"""(?:\.(?:decode|encode)\(\s*|encoding\s*=\s*|codecs\.\w+\([^)]*?)["'](?![rwaxbtU+]{1,4}["'])"""
                   r"""([A-Za-z0-9_-]+)["']""")
# A narrow codec's name as any string literal: also one kept in a constant or a variable (ENCODING = "latin-1").
NARROW = re.compile(r"""["']((?:us-?)?ascii|latin[-_]?1|l1|iso[-_]?8859[-_]?\d+|(?:cp|windows-)\d+|mbcs|oem|"""
                    r"""utf[-_]?(?:16|32)(?:[-_]?[lb]e)?|ucs-?2|mac[-_]?(?:roman|latin2|cyrillic|greek|turkish)|"""
                    r"""shift[-_]?jis|sjis|euc[-_]\w+|gbk|gb2312|gb18030|big5\w*|koi8[-_]\w+)["']""", re.IGNORECASE)
UTF8 = {"utf-8", "utf8", "utf_8", "u8", "utf-8-sig", "utf_8_sig"}


def modules() -> list[Path]:
    return [p for p in sorted(PATCHER.glob("*.py"))
            if not any(p.name.startswith(prefix) for prefix in FOREIGN)]


def codecs_in(source: str) -> list[tuple[int, str]]:
    """(line, codec) of every non-UTF-8 codec ``source`` names."""
    found: dict[int, str] = {}
    for pattern in (CODEC, NARROW):
        for m in pattern.finditer(source):
            codec = m.group(1).lower()
            if codec not in UTF8:
                found[m.start(1)] = codec
    return [(source.count("\n", 0, at) + 1, codec) for at, codec in sorted(found.items())]


def scan() -> dict[tuple[str, str], list[int]]:
    found: dict[tuple[str, str], list[int]] = {}
    for path in modules():
        for line, codec in codecs_in(path.read_text(encoding="utf-8-sig")):
            found.setdefault((path.name, codec), []).append(line)
    return found


def test_no_module_uses_another_narrow_codec():
    found = scan()
    unexpected = {f"{name}:{line} {codec}" for (name, codec), lines in found.items() if (name, codec) not in ALLOWED
                  for line in lines}
    assert sorted(unexpected) == [], "read and write names, paths and text with vf1_text or UTF-8, not a narrow codec"


def test_each_allowed_module_uses_its_codec_as_often_as_listed():
    found = scan()
    changed = {key: (count, len(found.get(key, []))) for key, (count, _why) in ALLOWED.items()
               if len(found.get(key, [])) != count}
    assert changed == {}, "(listed, found): a new use needs its own look; a removed one, the count lowered"


def test_the_allowed_list_has_no_stale_entries():
    found = scan()
    stale = sorted(key for key in ALLOWED if key not in found)
    assert stale == [], "these modules no longer use the codec: remove the entries"
    assert all(why.strip() and count > 0 for count, why in ALLOWED.values())


def test_the_scan_catches_every_form():
    source = ('name = raw.decode("cp1252", "replace")\nopen(p, encoding="latin-1")\nENCODING = "ascii"\n'
              "codecs.open(p, 'r', 'utf-16-le')\nx = s.encode('mac_roman')\nok = s.encode('utf-8')\n"
              'y = b.decode("shift_jis")\n')
    assert codecs_in(source) == [(1, "cp1252"), (2, "latin-1"), (3, "ascii"), (4, "utf-16-le"), (5, "mac_roman"),
                                 (7, "shift_jis")]


TEXT_CALLS = ("open", "read_text", "write_text")


def implicit_codecs(source: str) -> list[int]:
    """Lines of text-mode file I/O that names no codec (Python then uses the Windows code page)."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
        keywords = {k.arg for k in node.keywords}
        if name not in TEXT_CALLS or "encoding" in keywords or None in keywords:
            continue
        if name == "open":
            if not isinstance(func, ast.Name):
                continue                                   # webbrowser.open, Image.open, ...: not a text file
            mode = node.args[1] if len(node.args) > 1 else next(
                (k.value for k in node.keywords if k.arg == "mode"), ast.Constant("r"))
            if not isinstance(mode, ast.Constant) or "b" in str(mode.value):
                continue
        elif name == "read_text" and node.args:
            continue                                       # read_text("utf-8"): the codec given by position
        elif name == "write_text" and len(node.args) > 1:
            continue
        lines.append(node.lineno)
    return lines


def test_every_text_file_names_its_codec():
    missing = [f"{path.name}:{line}" for path in modules()
               for line in implicit_codecs(path.read_text(encoding="utf-8-sig"))]
    assert missing == [], "name the codec (encoding=\"utf-8\"): the default is the Windows code page"


def test_the_implicit_codec_scan_catches_every_form():
    source = ('open(p)\nopen(p, "w")\nopen(p, "rb")\nopen(p, mode="a")\nopen(p, "w", encoding="utf-8")\n'
              "q.read_text()\nq.write_text(s)\nq.read_text('utf-8')\nwebbrowser.open(url)\n")
    assert implicit_codecs(source) == [1, 2, 4, 6, 7]


# ---------------------------------------------------------------- the allowed sites a name reaches


def test_the_rule_stores_ascii_and_single_byte_names_as_before():
    assert vf1_text.encode(ASCII_NAME) == b"Smith"
    assert vf1_text.encode(CP1252_NAME) == b"Zo\xeb"
    stored = vf1_text.encode(UNICODE_NAME)
    assert stored == b"P\xe9nella " + "Ωλ花".encode("utf-8")
    for name in (ASCII_NAME, CP1252_NAME, UNICODE_NAME):
        assert vf1_text.decode(vf1_text.encode_field(name, 28)) == name


def test_a_log_line_with_a_nul_reads_without_raising():
    data = b"Name: " + vf1_text.encode(UNICODE_NAME) + b"\nOld: Zo\xeb\0\x81\nNew: " + vf1_text.encode(CP1252_NAME)
    assert vf1_text.decode_lines(data) == f"Name: {UNICODE_NAME}\nOld: Zoë\0\x81\nNew: {CP1252_NAME}"


@pytest.mark.parametrize("name", [UNICODE_NAME, CP1252_NAME, ASCII_NAME])
def test_moving_a_slot_keeps_the_family_names_bytes(name):
    stored = vf1_text.encode(name)
    data = b"Family: " + stored + b" (Save 1)\r\n[x] Birth 1\r\n"
    assert ms.moved_history(data, 1, 4) == b"Family: " + stored + b" (Save 4)\r\n[x] Birth 1\r\n"


def test_the_looks_files_carry_unicode_renames():
    hx = lambda name: vf1_text.encode(name).hex().upper().encode("ascii")    # noqa: E731
    for _kind, magic in lf.KINDS:
        text = (magic.encode("ascii") + b"\r\nGame: VF1\r\nFounder: " + hx(ASCII_NAME) + b"\r\n"
                + b"P 0 " + hx(CP1252_NAME) + b" 0 11 12\r\nP 1 " + hx(ASCII_NAME) + b" 1 3 4\r\n"
                + b"P 2 Zo\xeb 1 3 4\r\n")                                    # a hand-edited, not hex: kept
        people = {(0, vf1_text.encode(CP1252_NAME)): vf1_text.encode(UNICODE_NAME),
                  (1, vf1_text.encode(ASCII_NAME)): vf1_text.encode("Ann")}
        founder = (vf1_text.encode(ASCII_NAME), vf1_text.encode(UNICODE_NAME))
        out = lf.rename_file(text, magic, people, founder)
        assert out == (magic.encode("ascii") + b"\r\nGame: VF1\r\nFounder: " + hx(UNICODE_NAME) + b"\r\n"
                       + b"P 0 " + hx(UNICODE_NAME) + b" 0 11 12\r\nP 1 " + hx("Ann") + b" 1 3 4\r\n"
                       + b"P 2 Zo\xeb 1 3 4\r\n")
        assert lf.rename_file(text, magic, {}, None) == text                   # nothing renamed: the same bytes


def test_a_sex_change_of_a_unicode_name_reads():
    import vf1_sex_changes as sc
    raw = b"".join(old + b"\t" + new + b"\t" + vf1_text.encode(name) + b"\r\n" for old, new, name in (
        (b"M", b"F", UNICODE_NAME), (b"F", b"M", CP1252_NAME), (b"M", b"F", ASCII_NAME), (b"\xc9", b"F", "Ann")))
    assert sc.parse(raw) == [sc.SexChange("M", "F", UNICODE_NAME), sc.SexChange("F", "M", CP1252_NAME),
                             sc.SexChange("M", "F", ASCII_NAME)]               # a non-ASCII letter: not a change

def test_check_logs_paths_go_in_whatever_their_letters():
    ascii_ini = vp.with_check_logs(b"", "on", python=r"C:\Python\pythonw.exe", patcher=r"C:\Patcher")
    assert ascii_ini == (b"[CheckLogs]\r\n" + vp.CHECK_LOGS_COMMENT.encode("ascii")
                         + b"\r\nAutomatic=1\r\nPython=C:\\Python\\pythonw.exe\r\nPatcher=C:\\Patcher\r\n")
    for name in (CP1252_NAME, UNICODE_NAME):                    # "Zoë" too: ANSI would read it by the PC's code page
        data = vp.with_check_logs(b"", "on", python=rf"C:\{name}\pythonw.exe", patcher=rf"C:\{name}")
        assert data.startswith(b"\xff\xfe")
        assert vp.read_ini_section(data, vp.CHECK_LOGS_SECTION) == {
            "Automatic": "1", "Python": rf"C:\{name}\pythonw.exe", "Patcher": rf"C:\{name}"}


def test_a_unicode_ini_keeps_its_form():
    existing = "\ufeff[Other]\r\nName=Ωλ花\r\n".encode("utf-16-le")
    data = vp.render_ini_section(existing, "Patches", {"A": 1}, "; c")
    assert data.startswith(b"\xff\xfe")
    assert data.decode("utf-16") == "[Other]\r\nName=Ωλ花\r\n\r\n[Patches]\r\n; c\r\nA=1\r\n"


def test_a_unicode_font_name_is_written_in_windows_unicode_form(tmp_path):
    import vf1_unicode_font as uf
    ini = uf.settings_path(tmp_path)
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    uf.write_choice(tmp_path, UNICODE_NAME)
    assert ini.read_bytes().startswith(b"\xff\xfe") and uf.read_choice(tmp_path) == (UNICODE_NAME, "")
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    uf.write_choice(tmp_path, "Segoe UI")                                  # an ASCII name: the bytes as before
    assert ini.read_bytes() == (b"[Patches]\r\nUseUnicodeFont=1\r\n\r\n[UnicodeFont]\r\n; Written by the Virtual "
                                b"Families 1 Fun Patcher's Unicode Font tool (Use Unicode Font).\r\nFace=Segoe UI\r\n"
                                b"File=\r\n")


def test_a_translators_unicode_name_makes_a_file_name_part():
    import vf1_translations_github as gh
    assert gh._slug(UNICODE_NAME) == "penella"
    assert gh._slug("Ωλ花") == "translator"
    assert gh._slug(CP1252_NAME) == "zoe"


def test_a_picture_in_a_unicode_folder_is_embedded(tmp_path):
    import vf1_family_tree as ft
    folder = tmp_path / UNICODE_NAME
    folder.mkdir()
    picture = folder / f"{CP1252_NAME}.png"
    picture.write_bytes(b"\x89PNG\r\n\x1a\n")
    assert ft._href(picture) == "data:image/png;base64,iVBORw0KGgo="



LONE_SURROGATE = "a\ud83d"                # half an emoji: what odd typed or pasted text can hold


def test_gdi_counts_a_lone_surrogate_as_ctypes_passes_it():
    import vf1_glyph_gdi as gdi
    assert gdi._units(LONE_SURROGATE) == 2
    assert gdi._units("\U0001f600") == 2 and gdi._units(UNICODE_NAME) == len(UNICODE_NAME)      # as before


def test_directwrite_takes_a_lone_surrogate():
    import vf1_glyph_color as colour
    if colour.factories() is None:
        pytest.skip("needs Direct2D and DirectWrite")
    picture = colour.draw(LONE_SURROGATE, 400, 16, 14, 18)                 # no UnicodeEncodeError
    assert picture is None or picture.width > 0


def run_cli(*args: str) -> subprocess.CompletedProcess:
    """The patcher's command line with its output piped, as a script or another program runs it: no PYTHONIOENCODING,
    so Python writes in the Windows code page. Its Documents are the test's own (tests/child_documents.py)."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    return subprocess.run([sys.executable, "-c", child_documents.COMMAND_LINE, str(PATCHER), *args], capture_output=True,
                          env=env,
                          timeout=300)


def piped(text: str) -> bytes:
    """``text`` as the piped child writes it: its code page, a character the code page lacks as "?"."""
    return text.encode("utf-8" if sys.flags.utf8_mode else locale.getencoding(), "replace")


def test_the_command_line_prints_a_unicode_path_when_piped(tmp_path):
    folder = tmp_path / UNICODE_NAME
    folder.mkdir()
    target = folder / "settings.json"
    done = run_cli("settings", "--json", str(target))
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert target.is_file()
    assert piped(f"Settings JSON written: {target.resolve()}") in done.stdout
    assert b"Traceback" not in done.stderr


def test_the_command_line_reports_an_error_with_a_unicode_path_when_piped(tmp_path):
    missing = tmp_path / UNICODE_NAME / "Backup"
    done = run_cli("restore", "--backup-dir", str(missing))
    assert done.returncode == 2
    assert done.stderr.startswith(b"ERROR: ") and piped(str(missing)) in done.stderr
    assert b"Traceback" not in done.stderr

def test_stub_json_is_read_as_utf_8():
    assert vp.STUB.read_bytes().isascii()             # read the same in any codec; named so it never depends on one
