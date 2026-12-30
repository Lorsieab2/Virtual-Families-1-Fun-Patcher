"""Use Unicode Font (overrides in-game fonts): the setting, its exclusion with Render Unicode with In-Game Fonts (the
manifest, the command line, the patcher window and Patch Selection Settings), the Unicode Font tool, and vf1font.dll
drawing the game's text with the chosen font (the real DLL on the real exe in Unicorn, real GDI)."""
import argparse
import ctypes
import json
import os
import struct
import tkinter as tk
from pathlib import Path

import pytest

from conftest import MANIFEST, ROOT

import vf1_game_fonts as gf
import vf1_glyph_gdi as gdi
import vf1_patcher as vp
import vf1_text
import vf1_unicode_font as uf

ARIAL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts" / "arial.ttf"


def settings():
    return vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))


def ns(**kw):
    base = dict(enable=None, disable=None, enable_all=False, disable_all=False)
    base.update(kw)
    return argparse.Namespace(**base)


# --------------------------------------------------------------------------- the setting
def test_the_setting_and_its_exclusion():
    s = settings()
    row = s["UseUnicodeFont"]
    assert row.label == "Use Unicode Font (overrides in-game fonts)" and row.default is False
    assert row.excludes == ("RenderUnicodeInGameFonts",) and s["RenderUnicodeInGameFonts"].excludes == ("UseUnicodeFont",)
    assert s["RenderUnicodeInGameFonts"].label == "Render Unicode with In-Game Fonts" and s["RenderUnicodeInGameFonts"].default
    assert {f.target for f in row.files} == {
        "Virtual Families 1 Patcher Files/vf1font.dll",
        *(f"Virtual Families 1 Patcher Files/Unicode Font/{n}.txt" for n in gf.GAME_FONTS),
        *(f"Virtual Families 1 Patcher Files/Unicode Font/Word Lists/{n}" for n in
          ("thaidict.txt", "laodict.txt", "khmerdict.txt", "burmesedict.txt", "cjdict.txt", "ICU-LICENSE.txt")),
        *(f"Virtual Families 1 Patcher Files/Unicode Font/Fonts/{n}" for n in
          ("unifont-18.0.01.otf", "unifont_upper-18.0.01.otf", "NotoSansCuneiform-Regular.otf",
           "NotoSerifTangut-Regular.otf", "LastResortHE-Regular.ttf", "Unifont-OFL-1.1.txt",
           "Unifont-GPL-2.0-COPYING.txt", "NotoSansCuneiform-OFL-1.1.txt", "NotoSerifTangut-OFL-1.1.txt",
           "LastResort-OFL-1.1.txt"))}
    assert "Cannot be on with Render Unicode with In-Game Fonts" in vp.excludes_note(row, s)


def test_the_command_line_picks_one_and_refuses_both():
    s = settings()
    defaults = vp.resolve_enabled_settings(s, ns())
    assert "RenderUnicodeInGameFonts" in defaults and "UseUnicodeFont" not in defaults
    chosen = vp.resolve_enabled_settings(s, ns(enable=["UseUnicodeFont"]))
    assert "UseUnicodeFont" in chosen and "RenderUnicodeInGameFonts" not in chosen
    every = vp.resolve_enabled_settings(s, ns(enable_all=True))
    assert "RenderUnicodeInGameFonts" in every and "UseUnicodeFont" not in every
    every = vp.resolve_enabled_settings(s, ns(enable_all=True, enable=["UseUnicodeFont"]))
    assert "UseUnicodeFont" in every and "RenderUnicodeInGameFonts" not in every
    with pytest.raises(vp.PatchError, match="cannot both be on"):
        vp.resolve_enabled_settings(s, ns(enable=["UseUnicodeFont", "RenderUnicodeInGameFonts"]))
    off = vp.resolve_enabled_settings(s, ns(disable=["RenderUnicodeInGameFonts"]))
    assert not {"RenderUnicodeInGameFonts", "UseUnicodeFont"} & off


def test_the_manifest_refuses_bad_exclusions():
    def manifest(rows):
        return {"settings": rows}
    with pytest.raises(vp.PatchError, match="unknown"):
        vp.manifest_settings(manifest([{"id": "A", "excludes": ["B"]}]))
    with pytest.raises(vp.PatchError, match="itself"):
        vp.manifest_settings(manifest([{"id": "A", "excludes": ["A"]}]))
    with pytest.raises(vp.PatchError, match="both be on by default"):
        vp.manifest_settings(manifest([{"id": "A", "default": True, "excludes": ["B"]}, {"id": "B", "default": True}]))
    s = vp.manifest_settings(manifest([{"id": "A", "excludes": ["B"]}, {"id": "B"}]))
    assert s["B"].excludes == ("A",)                       # always both ways


# --------------------------------------------------------------------------- the patcher window
from test_gui import app, tk_root  # noqa: E402,F401  (the patcher window, as tests/test_gui.py makes it)


def test_ticking_one_unticks_the_other(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.select_default_settings()
    assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()
    app.setting_vars["UseUnicodeFont"].set(True)
    assert not app.setting_vars["RenderUnicodeInGameFonts"].get()
    app.setting_vars["RenderUnicodeInGameFonts"].set(True)
    assert not app.setting_vars["UseUnicodeFont"].get()
    app.select_owners_defaults()       # the owner (2026-11-01): Render Unicode with In-Game Fonts, not Use Unicode Font
    assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()
    app.setting_vars["UseUnicodeFont"].set(True)
    app.select_owners_defaults()
    assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()
    app.select_all_settings()
    assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()
    app.clear_all_settings()
    app.select_category_settings("main")
    assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()


def test_patch_selection_settings_refuses_both(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.select_default_settings()
    dialog = app.open_patch_selection_settings()
    try:
        app.quiet_selection = True
        choices = {sid: var for sid, _l, var, _b in app._patch_selection_choices}
        choices["UseUnicodeFont"].set(True)
        choices["RenderUnicodeInGameFonts"].set(True)
        app._patch_selection_apply(True)
        assert "cannot both be on" in app.last_selection_problem
        assert app.setting_vars["RenderUnicodeInGameFonts"].get() and not app.setting_vars["UseUnicodeFont"].get()
        choices["RenderUnicodeInGameFonts"].set(False)
        app._patch_selection_apply(True)
        assert app.setting_vars["UseUnicodeFont"].get() and not app.setting_vars["RenderUnicodeInGameFonts"].get()
    finally:
        dialog.destroy()


# --------------------------------------------------------------------------- the Unicode Font tool
def test_the_choice_is_written_beside_the_other_settings(tmp_path):
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    with pytest.raises(uf.FontChoiceError, match="patched"):
        uf.write_choice(tmp_path, "Arial")
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n\r\n[Cheats]\r\nInterestRate=9\r\n")
    assert uf.read_choice(tmp_path) == ("Segoe UI", "")
    uf.write_choice(tmp_path, "Comic Sans MS")
    assert uf.read_choice(tmp_path) == ("Comic Sans MS", "") and uf.is_on(tmp_path)
    uf.write_choice(tmp_path, "Arial")
    data = ini.read_bytes()
    assert data.count(b"[UnicodeFont]") == 1 and b"InterestRate=9" in data and b"UseUnicodeFont=1" in data
    assert vp.read_ini_section(data, "UnicodeFont") == {"Face": "Arial", "File": ""}
    assert data == (b"[Patches]\r\nUseUnicodeFont=1\r\n\r\n[Cheats]\r\nInterestRate=9\r\n\r\n[UnicodeFont]\r\n; Written "
                    b"by the Virtual Families 1 Fun Patcher's Unicode Font tool (Use Unicode Font).\r\nFace=Arial\r\n"
                    b"File=\r\n")                                         # an ASCII name: the bytes as before


CHINESE_FACE = "\u6d4b\u8bd5\u5b57\u4f53"                                # a family name with no Latin letter


@pytest.mark.parametrize("face", [CHINESE_FACE, "Zo\u00eb Sans"])
def test_a_font_name_of_any_letters_is_written_and_read_back(tmp_path, face):
    """Never refused: with a letter beyond ASCII settings.ini becomes Windows' Unicode form (UTF-16 LE with a BOM),
    which vf1text.dll reads with GetPrivateProfileStringW; every other section stays."""
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n\r\n[Cheats]\r\nInterestRate=9\r\n")
    uf.write_choice(tmp_path, face)
    data = ini.read_bytes()
    assert data == b"\xff\xfe" + (f"[Patches]\r\nUseUnicodeFont=1\r\n\r\n[Cheats]\r\nInterestRate=9\r\n\r\n"
                                   f"[UnicodeFont]\r\n; Written by the Virtual Families 1 Fun Patcher's Unicode Font "
                                   f"tool (Use Unicode Font).\r\nFace={face}\r\nFile=\r\n").encode("utf-16-le")
    assert uf.read_choice(tmp_path) == (face, "") and uf.is_on(tmp_path)
    uf.write_choice(tmp_path, "Arial")                                     # a later choice keeps the form
    assert ini.read_bytes().startswith(b"\xff\xfe") and uf.read_choice(tmp_path) == ("Arial", "")


def test_a_localized_name_is_stored_as_windows_reports_it(tmp_path):
    """"\u5fae\u8f6f\u96c5\u9ed1" is Microsoft YaHei's Chinese name: Windows draws it, but reports "Microsoft YaHei"
    (GetTextFaceW) on an English Windows, so vf1text.dll would refuse the typed name; the reported one is stored."""
    if not gdi.AVAILABLE or gdi.resolve_face("Microsoft YaHei") != "Microsoft YaHei":
        pytest.skip("needs Windows with Microsoft YaHei")
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    dc = gdi.gdi32.CreateCompatibleDC(None)
    font = gdi.gdi32.CreateFontW(-24, 0, 0, 0, 400, 0, 0, 0, 1, 7, 0, 4, 0, "\u5fae\u8f6f\u96c5\u9ed1")
    old = gdi.gdi32.SelectObject(dc, font)
    reported = ctypes.create_unicode_buffer(64)
    gdi.gdi32.GetTextFaceW(dc, 64, reported)
    gdi.gdi32.SelectObject(dc, old)
    gdi.gdi32.DeleteObject(font)
    gdi.gdi32.DeleteDC(dc)
    assert uf.face_to_store("\u5fae\u8f6f\u96c5\u9ed1") == (reported.value, True)
    uf.write_choice(tmp_path, "\u5fae\u8f6f\u96c5\u9ed1")
    assert uf.read_choice(tmp_path) == (reported.value, "") and gdi.resolve_face(reported.value) == reported.value
    if reported.value == "Microsoft YaHei":                   # an English Windows (this laptop's): ASCII, no BOM
        assert ini.read_bytes().endswith(b"Face=Microsoft YaHei\r\nFile=\r\n")


def test_ascii_names_and_names_no_font_has_are_stored_as_they_are(tmp_path):
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    for face in ("Arial", "arial", "Segoe UI", "No Such Face Anywhere"):
        uf.write_choice(tmp_path, face)
        assert uf.read_choice(tmp_path) == (face, "")
        assert ini.read_bytes().endswith(f"Face={face}\r\nFile=\r\n".encode("ascii"))
    if gdi.AVAILABLE:
        assert uf.face_to_store("No Such Face Anywhere") == ("No Such Face Anywhere", False)
        assert uf.face_to_store("Arial") == ("Arial", True)


def test_faces_compare_as_vf1text_compares_them():
    assert gdi.same_face("Microsoft YaHei", "microsoft yahei") and gdi.same_face(CHINESE_FACE, CHINESE_FACE)
    assert not gdi.same_face("\u00c9cole", "\u00e9cole")                     # SameNoCase folds A..Z only


def test_the_list_keeps_every_name_but_the_vertical_ones(monkeypatch):
    import tkinter.font as tkfont
    monkeypatch.setattr(tkfont, "families", lambda: ("Arial", "@Arial", CHINESE_FACE, "Zo\u00eb Sans", "Arial"))
    assert uf.installed_faces() == ["Arial", "Zo\u00eb Sans", CHINESE_FACE]


def renamed_font(data: bytes, family: str) -> bytes:
    """A single TrueType / OpenType font with its name table replaced by Windows records in Simplified Chinese only:
    family, subfamily Regular, unique name and full name ``family``, and an ASCII PostScript name. (Windows takes a
    font only when its name table has a unique name, ID 3.)"""
    records = [(3, 1, 0x409, 6, "TestFace-Regular"), (3, 1, 0x804, 1, family), (3, 1, 0x804, 2, "Regular"),
               (3, 1, 0x804, 3, family), (3, 1, 0x804, 4, family)]
    rows, strings = [], b""
    for platform, encoding, language, name_id, text in records:
        raw = text.encode("utf-16-be")
        rows.append(struct.pack(">6H", platform, encoding, language, name_id, len(raw), len(strings)))
        strings += raw
    name = struct.pack(">3H", 0, len(records), 6 + 12 * len(records)) + b"".join(rows) + strings
    padded = name + b"\0" * (-len(name) % 4)
    out = bytearray(data + b"\0" * (-len(data) % 4))
    at = len(out)
    out += padded
    for i in range(struct.unpack_from(">H", data, 4)[0]):
        entry = 12 + 16 * i
        if out[entry:entry + 4] == b"name":
            checksum = sum(struct.unpack_from(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF
            struct.pack_into(">III", out, entry + 4, checksum, at, len(name))
            return bytes(out)
    raise AssertionError("no name table")


def test_a_font_file_with_a_chinese_name_and_file_name_is_used_as_the_game_uses_it(tmp_path):
    """A font file whose only family name is Chinese, under a Chinese file name: copied under its own name (no
    "font-xxxx" stand-in), the face and file written in Unicode form, and both read the way vf1text.dll reads them
    (ReadChosenFont: GetPrivateProfileStringW, AddFontResourceExW of the file; FaceFor: CreateFontW with the face,
    and the face Windows reports, GetTextFaceW, is that name)."""
    if not gdi.AVAILABLE:
        pytest.skip("needs Windows")
    from ctypes import wintypes
    source = ROOT / "patcher" / "payload" / "UnicodeFonts" / "NotoSansCuneiform-Regular.otf"
    font = tmp_path / f"{CHINESE_FACE}.otf"
    font.write_bytes(renamed_font(source.read_bytes(), CHINESE_FACE))
    assert gdi.font_file_family(font.read_bytes()) == CHINESE_FACE
    game = tmp_path / "game"
    ini = game / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    uf.write_choice(game, "ignored", font)
    copied = game / vp.PATCHER_FOLDER / uf.FONT_FOLDER / font.name
    assert copied.read_bytes() == font.read_bytes()
    assert ini.read_bytes().startswith(b"\xff\xfe") and uf.read_choice(game) == (CHINESE_FACE, font.name)
    assert uf.face_to_store(CHINESE_FACE, font) == (CHINESE_FACE, True)
    assert gdi.resolve_face(CHINESE_FACE) is None              # the file was let go again: no font of that name now

    kernel32, gdi32, user32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    value = ctypes.create_unicode_buffer(260)
    kernel32.GetPrivateProfileStringW("UnicodeFont", "Face", "Segoe UI", value, 64, str(ini))
    assert value.value == CHINESE_FACE
    kernel32.GetPrivateProfileStringW("UnicodeFont", "File", "", value, 260, str(ini))
    assert value.value == font.name
    gdi32.AddFontResourceExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
    gdi32.RemoveFontResourceExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
    gdi32.CreateFontW.restype = wintypes.HFONT
    gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
    gdi32.GetTextFaceW.argtypes = [wintypes.HDC, ctypes.c_int, wintypes.LPWSTR]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    assert gdi32.AddFontResourceExW(str(copied), 0x10, None) > 0                 # FR_PRIVATE
    dc = user32.GetDC(None)
    try:
        handle = gdi32.CreateFontW(-24, 0, 0, 0, 400, 0, 0, 0, 1, 7, 0, 4, 0, CHINESE_FACE)
        old = gdi32.SelectObject(dc, handle)
        got = ctypes.create_unicode_buffer(64)
        gdi32.GetTextFaceW(dc, 64, got)
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(handle)
        assert got.value == CHINESE_FACE
    finally:
        user32.ReleaseDC(None, dc)
        gdi32.RemoveFontResourceExW(str(copied), 0x10, None)


def test_an_installed_font_with_a_non_latin_name(tmp_path):
    """A font Windows lists by a name with no Latin letters (a Chinese or Japanese Windows lists its fonts by their
    own names): in the list, chosen, written in Unicode form and read back the same."""
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    try:
        names = [name for name in uf.installed_faces() if not name.isascii()
                 and not any("a" <= c.lower() <= "z" for c in name)]
    finally:
        root.destroy()
    if not names:
        pytest.skip("no installed font is listed by a non-Latin name (Windows lists them by their English names here)")
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    uf.write_choice(tmp_path, names[0])
    assert ini.read_bytes().startswith(b"\xff\xfe") and uf.read_choice(tmp_path) == (names[0], "")


def test_a_font_file_is_copied_and_named(tmp_path):
    if not ARIAL.is_file():
        pytest.skip("needs Windows' Arial")
    assert gdi.font_file_family(ARIAL.read_bytes()) == "Arial"
    assert gdi.font_file_family(b"not a font") is None
    ini = tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    uf.write_choice(tmp_path, "ignored", ARIAL)
    assert uf.read_choice(tmp_path) == ("Arial", "arial.ttf")
    assert (tmp_path / vp.PATCHER_FOLDER / uf.FONT_FOLDER / "arial.ttf").read_bytes() == ARIAL.read_bytes()
    with pytest.raises(uf.FontChoiceError):
        uf.write_choice(tmp_path, "x", tmp_path / vp.PATCHER_FOLDER / vp.SETTINGS_INI)


def test_the_size_is_fitted_to_the_games_width(vanilla_dir):
    if not gdi.AVAILABLE:
        pytest.skip("needs Windows")
    fonts = gf.Fonts(vanilla_dir)
    for name in gf.GAME_FONTS:
        f = fonts.font(name)
        game = f.width(gf.FIT_REFERENCE)
        for face in ("Segoe UI", "Arial", "Comic Sans MS", "Courier New"):
            o = f.with_unicode_font(face)
            em = o.override[1]
            assert f.style.em * 6 // 10 <= em <= f.style.em * 13 // 10
            if f.style.em * 6 // 10 < em < f.style.em * 13 // 10:
                drawn = o.renderer().extent(gf.FIT_REFERENCE)
                # within about 7% (one step of a fixed-width font's size moves a whole line by ~5%)
                assert abs(drawn - game) <= max(8, game // 15), (name, face, drawn, game)
            assert all(o.glyph(c).kind != "game" for c in "Hello")
        assert f.with_unicode_font("No Such Font Anywhere").override[1] == f.style.em


# --------------------------------------------------------------------------- vf1font.dll in the game
@pytest.fixture(scope="module")
def dlls(tmp_path_factory):
    from test_vf1_unicode_text import VCVARS, build_env
    import subprocess
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("font_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_text.bat")], capture_output=True, text=True,
                       env=dict(build_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return out


@pytest.mark.parametrize("face,file", [("Segoe UI", None), ("Comic Sans MS", None), ("Arial", "arial.ttf")])
def test_vf1font_draws_every_letter_with_the_chosen_font(dlls, vanilla_dir, face, file):
    """The game's DrawString and GetWidth with vf1font.dll: the game's own letters too are drawn by the chosen font,
    each place, box and pixel as the patcher's preview (vf1_game_fonts with_unicode_font) draws them."""
    if not gdi.AVAILABLE:
        pytest.skip("needs Windows")
    if file and not ARIAL.is_file():
        pytest.skip("needs Windows' Arial")
    import text_emu
    import vf1_picture_image as pi
    ini = {("UnicodeFont", "Face"): face}
    if file:
        ini[("UnicodeFont", "File")] = file
    w = text_emu.TextWorld(vanilla_dir / "Virtual Families.exe", dlls / "vf1font.dll", vanilla_dir, install=True,
                           real_gdi=True, ini=ini)
    if file:
        w.font_files[text_emu.FONT_FOLDER + file] = ARIAL
    assert w.installed == 1
    fonts = gf.Fonts(vanilla_dir)
    for font in gf.GAME_FONTS:
        f = fonts.font(font).with_unicode_font(face)
        for text in ["The Smith Family", "Zo\u00eb \u0130lkay \u65e5\u672c", "Line 1\nLine 2!"]:
            data = vf1_text.encode(text)
            blits = w.draw(data, font, x=1, y=2)
            ours = f.layout(text, 1, 2)
            assert len(blits) == len(ours), (font, text)
            for (kind, surface, box, place), (glyph, x, y) in zip(blits, ours):
                assert place == (x, y) and box[2] == glyph.width, (font, text)
                assert glyph.kind != "game"
                info = w.surfaces[surface]
                piece = pi.Image(info["w"], info["h"], w.surface_pixels(surface)).sub(*box)
                assert bytes(piece.data[3::4]) == bytes(glyph.image.data[3::4]), (font, text)
            assert w.width(data, font) == f.width(text)
    if file:
        assert "AddFontResourceExW" in w.gdi_calls


def test_the_unicode_font_window(app, vanilla_dir, tmp_path):
    folder = tmp_path / "modded"
    (folder / vp.PATCHER_FOLDER).mkdir(parents=True)
    for name in ("Virtual Families.exe",):
        (folder / name).write_bytes((vanilla_dir / name).read_bytes())
    (folder / "Images").mkdir()
    for name in gf.GAME_FONTS:
        (folder / "Images" / f"{name}.png").write_bytes((vanilla_dir / "Images" / f"{name}.png").read_bytes())
    (folder / vp.PATCHER_FOLDER / vp.SETTINGS_INI).write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    window = uf.open_window(app.root, game_folders=[folder])
    try:
        window.quiet = True
        assert "Use Unicode Font is on" in window.status_var.get() and window.face == "Segoe UI"
        assert len(window._photos) == 4
        assert "Arial" in window.faces
        window.set_face("Arial")
        assert window.save() is not None
        assert uf.read_choice(folder) == ("Arial", "")
    finally:
        window.close()


def test_the_window_previews_a_folder_the_patcher_made(app, vanilla_dir, tmp_path):
    """A modded folder has no "Virtual Families.exe", only the patched copy, whatever it was named: its fonts are drawn
    all the same."""
    folder = tmp_path / "modded"
    (folder / vp.PATCHER_FOLDER).mkdir(parents=True)
    (folder / "Images").mkdir()
    (folder / "A tool.exe").write_bytes(b"MZ not the game")
    (folder / "My Family.exe").write_bytes(vp.patch_executable((vanilla_dir / gf.EXE_NAME).read_bytes()))
    for name in gf.GAME_FONTS:
        (folder / "Images" / f"{name}.png").write_bytes((vanilla_dir / "Images" / f"{name}.png").read_bytes())
    (folder / vp.PATCHER_FOLDER / vp.SETTINGS_INI).write_bytes(b"[Patches]\r\nUseUnicodeFont=1\r\n")
    assert gf.game_exe(folder).name == "My Family.exe" and gf.game_exe(tmp_path) is None
    window = uf.open_window(app.root, game_folders=[folder])
    try:
        window.quiet = True
        assert len(window._photos) == 4
    finally:
        window.close()


def test_the_preview_draws_with_the_name_the_game_gets(monkeypatch, vanilla_dir):
    """A localized name is saved as the name Windows reports for it, so the preview draws with that one too."""
    if not gdi.AVAILABLE:
        pytest.skip("needs Windows")
    resolve = gdi.resolve_face
    monkeypatch.setattr(gdi, "resolve_face", lambda face, file=None: "Arial" if face == CHINESE_FACE
                        else resolve(face, file))
    drawn = [(label.split(" at ")[1], picture.width) for label, picture in uf.preview(vanilla_dir, CHINESE_FACE)]
    assert drawn == [(label.split(" at ")[1], picture.width) for label, picture in uf.preview(vanilla_dir, "Arial")]
    names = []
    monkeypatch.setattr(gf.GameFont, "with_unicode_font", _spy(gf.GameFont.with_unicode_font, names))
    uf.preview(vanilla_dir, CHINESE_FACE)
    assert set(names) == {"Arial"}


def _spy(function, names):
    def with_unicode_font(self, face, *args, **kwargs):
        names.append(face)
        return function(self, face, *args, **kwargs)
    return with_unicode_font


def test_the_game_text_tool_previews_use_unicode_font(app, vanilla_dir):
    """Game Text (Picture Studio's Text tab) previews the text in the chosen Unicode font's face."""
    import vf1_picture_maker as pm
    maker = pm.PictureMaker(app.root, game_folders=[vanilla_dir])
    try:
        maker.quiet = True
        tab = maker.text_tab
        tab.unicode_var.set(True)
        tab.unicode_face_var.set("Arial")
        font = tab.current_font()
        assert font.override is not None and font.override[0] == "Arial"
        tab.refresh()
        assert "drawn by Windows" in tab.info_var.get()
    finally:
        maker.close()


def test_owners_defaults_and_select_all_keep_the_events_and_their_fonts(app):
    """The owner (2026-12-05): More Events, Custom Events and Pick an Event require Render Unicode with In-Game Fonts.
    Neither Owner's Defaults nor Select All may end with Use Unicode Font on, or with an event patch dropped because
    its fonts were unticked."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    events = ("MoreEvents", "CustomEvents", "PickAnEvent")
    for pick in (app.select_owners_defaults, app.select_all_settings):
        app.clear_all_settings()
        app.setting_vars["UseUnicodeFont"].set(True)          # even after the player chose the other font
        pick()
        ticked = app.selected_settings()
        assert "RenderUnicodeInGameFonts" in ticked and "UseUnicodeFont" not in ticked, pick.__name__
        assert set(events) <= ticked, (pick.__name__, set(events) - ticked)
