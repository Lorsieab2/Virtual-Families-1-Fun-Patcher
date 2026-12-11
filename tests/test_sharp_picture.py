"""Sharp Full Screen Picture (AI 4K Filter) (vf1sharp.dll, native/vf1sharp; a port of the Virtual Villagers Fun Patcher's
"VVFP Sharp Picture.dll", the owner, 2026-11-26/27: its own filter, up to 3840x2160, 4x above twice the picture's
size and a step-down on slow GPUs, black bars or stretch, the same window size for every game, off by default and on
in Owner's Defaults).

* The row, its defaults, its Settings window (bars or stretch, settings.ini [SharpPicture] Fit), its guides and
  vf1fun.dll's loader.
* The DLL's source: the filter files are the Virtual Villagers Fun Patcher's byte for byte (their SHA-256 pinned), and
  it changes only four import entries (the window's size is Big Game Window's, vf1bigwindow.dll, since 2026-12-05).
* The harness native/vf1sharp/sharp_picture_harness.c maps the vanilla executable into its process, makes the game's
  window, renderer and texture through the game's own imports (hidden), starts the companion's test build as vf1fun.dll
  starts it, runs the game's OWN frame routine (0x404670) as machine code with the real SDL2.dll, and compares the
  picture the companion drew on the GPU with the CPU reference (native/vf1sharp/vv4k_filters.c) in the window, at the
  screen's size and after the step-down; it checks the clicks on a bar and on the picture, vf1fsmouse.dll's mapping
  through the picture's rectangle, that a changed frame routine installs nothing, and the window's size: the game's
  800x600 with the filter alone, 1024x768 (and back to it after full screen) with Big Game Window's test build started
  after the mouse fix, as vf1fun.dll starts it. The game's files are never part of the repository: these use
  VF1_VANILLA_DIR's and skip without it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from argparse import Namespace
from pathlib import Path

import pytest

from conftest import MANIFEST, ROOT

import vf1_patcher as vp
import vf1_patcher_gui as gui

NATIVE = ROOT / "native" / "vf1sharp"
SOURCE = (NATIVE / "vf1sharp.c").read_text(encoding="utf-8")
CPP = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
MOUSE = (ROOT / "native" / "vf1fsmouse" / "vf1fsmouse.c").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
# The Virtual Villagers Fun Patcher's CPU reference filter (its native/vvfp_sharp_picture, v1.35.101 era), LF line ends.
VV_FILES = {
    "vv4k_filters.c": "453FA2A4CF9CB35A2B2548CEBCC7433F5700841DF96EE2D516F6EA48FF7A9403",
    "vv4k_filters.h": "967B3515C2BF3E565D96EEB2CA7109D9D1DAD8CBBC7238D3C26CF0BF0BEC9735",
}
# The Fish and Plant Tycoon Fix Patcher's picture kit v7 (its commit b1f334e; v5's Strength, v6's live preview, v7's
# preview worker that never holds the pane): the native side in native/common (the
# AI 4K Filter's shaders plus the Pixel-Sharp entry, the Direct3D side every game's companion shares, and the Upscaled
# Art drawing, vf1hdart.dll's), byte for byte with CRLF read as LF (the owner, 2026-12-09: "all
# chats need to coordinate so they have the same upscaling implementation, code etc!!!").
FP_COMMIT = "e30a517"
KIT_VERSION = "8.0-pre"
COMMON = ROOT / "native" / "common"
FP_FILES = {
    "sharp_picture.h": "20977873b0dff0f8e814cef1667d80576485e8996db2948f29b2db890ba7d7f0",
    "sharp_picture.hlsl": "abf7192265dade7783143013c1cd8442367466a1e46df762cffb5031f3371618",
    "upscaled_art.h": "6f02702b922db594a4908e0d54753dfdea90e69eb88dad5cbb2154cfceecaa33",
    "upscaled_art.hlsl": "fa37e39d65d2a9b0eaca2f5e8540e8a33adbfb041b7d8f61d8cbca4a872a8f72",
}
KIT_FILES = {
    "__init__.py": "e6f45ac1b1099d894958e85f6f353590b1a7dffc92450d9f09a0e8db95ec1392",
    "__main__.py": "b00308a55ab666499d3aca2e8072ad2068882cecc032bf48b5218fa890676004",
    "filter_preview.py": "f034e690e416f3eb6424fa46983a1928c69108420e301005bea8a3de69f84037",
    "studio.py": "600dd61476c522674c2733442c535e2f4b7e2e97856f0400757cf7f9231a2bbf",
    "styles.py": "3896302f068124f1b22c96b9cfb84a10d32670b318ab65206e0da8af8966b2e2",
    "upscaled_art.py": "9d3dfe6313676494f79c13491401e5f14f91ef95593ec1be4a51da88e56108ba",
    "waifu2x.py": "456553398f4526ac14ba705505de0ad1e7f4f7ab43cba35c823960500609013d",
}


def lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
ROW_ID = "SharpPicture"


def row() -> dict:
    return next(s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"] if s["id"] == ROW_ID)


# ===================================================================== the row, its defaults and its settings
def test_the_row_ships_the_dll_off_by_default():
    r = row()
    assert r["label"] == "Sharp Full Screen Picture (AI 4K Filter)"
    assert r["default"] is False and r["category"] == "main"
    assert r["files"] == [{"source": "vf1sharp.dll", "target": "Virtual Families 1 Patcher Files/vf1sharp.dll"}]
    assert "**Needs Fix Vanilla Game Bugs**" in r["description"]
    assert r["requires"] == ["FixVanillaGameBugs"]     # its mouse fix (Codex, #127)
    assert "**Not yet seen in a running game**" in r["description"]
    assert "1024x768" in r["description"] and "3840x2160" in r["description"]
    assert "With Big Game Window (1024x768) on (the default) it draws in that 1024x768 window" in r["description"]


def test_off_in_default_patches_on_in_owners_defaults_and_select_all():
    # the owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter"
    # (it was off in both since 2026-12-08: "Turn the 4k filter off in defaults and in owners defaults for all games
    # please. But keep the big windows patch")
    assert ROW_ID not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS          # Owner's Defaults ticks it
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert not settings[ROW_ID].default and not settings[ROW_ID].experimental   # Select All ticks it
    assert "Off by default; Owner's Defaults and Select All Patches tick it." in row()["description"]
    # Big Game Window is unchanged: on by default, ticked by Owner's Defaults, still needs only Fix Vanilla Game Bugs
    assert settings["BigGameWindow"].default and "BigGameWindow" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    big = next(s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"] if s["id"] == "BigGameWindow")
    assert big["requires"] == ["FixVanillaGameBugs"] and big["default"] is True


def test_the_fit_is_written_to_settings_ini():
    old = b"[Cheats]\r\nInterestRate=7\r\n\r\n[Patches]\r\nSharpPicture=1\r\n"
    assert vp.sharp_picture_fit(old) == "bars" and vp.sharp_picture_fit(None) == "bars"
    assert vp.with_sharp_picture_fit(old, None) == old
    new = vp.with_sharp_picture_fit(old, "stretch")
    assert vp.read_ini_section(new, "SharpPicture") == {"Fit": "stretch"} and vp.sharp_picture_fit(new) == "stretch"
    assert vp.read_ini_section(new, "Cheats") == {"InterestRate": "7"}
    assert vp.read_ini_section(new, "Patches") == {"SharpPicture": "1"}
    back = vp.with_sharp_picture_fit(new, "bars")
    assert vp.sharp_picture_fit(back) == "bars" and back.count(b"[SharpPicture]") == 1
    assert vp.sharp_picture_fit(b"[SharpPicture]\r\nFit=wide\r\n") == "bars"
    with pytest.raises(vp.PatchError):
        vp.with_sharp_picture_fit(old, "wide")
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-fit", "stretch"])
    assert args.sharp_picture_fit == "stretch"
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_fit is None


def test_a_build_writes_the_fit_and_keeps_it(workdir, vanilla_unchanged):
    from test_engine import apply, ini
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=[ROW_ID], sharp_picture_fit="stretch")
    assert vp.read_ini_section(ini(out), "SharpPicture") == {"Fit": "stretch"}
    assert vp.read_ini_section(ini(out), "Patches")[ROW_ID] == "1"
    assert (out / "Virtual Families 1 Patcher Files" / "vf1sharp.dll").is_file()
    apply(workdir, output_dir=out, enable=["FleaMarket"])                       # not given: kept as it is
    assert vp.read_ini_section(ini(out), "SharpPicture") == {"Fit": "stretch"}
    assert vp.read_ini_section(ini(out), "Patches")[ROW_ID] == "0"             # default off
    assert not (out / "Virtual Families 1 Patcher Files" / "vf1sharp.dll").exists()


def test_the_style_is_written_to_sharp_picture_ini():
    """The Picture tab's style: "Sharp Picture.ini" beside vf1sharp.dll, the picture kit's text (styles.ini_text)."""
    assert vp.SHARP_PICTURE_INI == "Sharp Picture.ini"
    assert vp.SHARP_PICTURE_INI_REL == "Virtual Families 1 Patcher Files/Sharp Picture.ini"
    # HD Upscaled Art (kit v8, the owner 2026-12-10: LDW Ultimate HD Remaster) is offered
    assert vp.SHARP_PICTURE_STYLES == ("ai-4k", "pixel-sharp", "upscaled-art")
    for style in vp.SHARP_PICTURE_STYLES:
        for fit, stretch in (("bars", 0), ("stretch", 1)):
            text = vp.sharp_picture_ini(style, fit)
            assert text == gui.picture_styles.ini_text(style, fit == "stretch", 50, False)
            assert vp.read_ini_section(text, "Sharp Picture") == {"Style": style, "Stretch": str(stretch),
                                                                  "Strength": "50", "HDCompressed": "0"}
            assert vp.sharp_picture_style(text) == style
    assert vp.sharp_picture_style(None) == "ai-4k" and vp.sharp_picture_style(b"[Sharp Picture]\r\nStyle=x\r\n") \
        == "ai-4k"
    assert vp.sharp_picture_style(b"[Sharp Picture]\r\nStyle=upscaled-art\r\n") == "upscaled-art"
    # Compressed art (HDCompressed): off unless asked; only 1 is on
    on = vp.sharp_picture_ini("upscaled-art", "bars", 50, True)
    assert vp.read_ini_section(on, "Sharp Picture")["HDCompressed"] == "1" and vp.sharp_picture_compressed(on)
    assert not vp.sharp_picture_compressed(vp.sharp_picture_ini("upscaled-art", "bars"))
    assert not vp.sharp_picture_compressed(None)
    assert gui.picture_kit.COMPRESSED_LABEL == "Compressed art (for weak computers)"
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-compressed", "on"])
    assert args.sharp_picture_compressed == "on"
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_compressed is None
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style", "pixel-sharp"])
    assert args.sharp_picture_style == "pixel-sharp"
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_style is None
    with pytest.raises(SystemExit):
        vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style", "wide"])
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style",
                                         "upscaled-art"]).sharp_picture_style == "upscaled-art"


def test_the_ini_payload(tmp_path):
    ini = vp.with_sharp_picture_fit(b"[Patches]\r\nSharpPicture=1\r\n", "stretch")
    off = Namespace(sharp_picture_style="pixel-sharp")
    assert vp.sharp_picture_ini_payload(off, set(), tmp_path, ini) is None            # the patch off: no file
    text = vp.sharp_picture_ini_payload(off, {ROW_ID}, tmp_path, ini)
    assert vp.read_ini_section(text, "Sharp Picture") == {"Style": "pixel-sharp", "Stretch": "1", "Strength": "50",
                                                          "HDCompressed": "0"}
    # not given: the folder's own is kept, else the default
    assert vp.sharp_picture_style(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) == "ai-4k"
    kept = tmp_path / vp.SHARP_PICTURE_INI_REL
    kept.parent.mkdir(parents=True)
    kept.write_bytes(vp.sharp_picture_ini("pixel-sharp", "bars"))
    assert vp.sharp_picture_style(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) \
        == "pixel-sharp"
    kept.write_bytes(b"[Sharp Picture]\r\nStyle=upscaled-art\r\nStretch=0\r\nHDCompressed=1\r\n")
    kept_text = vp.read_ini_section(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini), "Sharp Picture")
    assert kept_text["Style"] == "upscaled-art" and kept_text["HDCompressed"] == "1"       # both kept
    off_now = Namespace(sharp_picture_compressed="off")
    assert vp.read_ini_section(vp.sharp_picture_ini_payload(off_now, {ROW_ID}, tmp_path, ini),
                               "Sharp Picture")["HDCompressed"] == "0"
    with pytest.raises(vp.PatchError):
        vp.sharp_picture_ini_payload(Namespace(sharp_picture_style="wide"), {ROW_ID}, tmp_path, ini)


def test_the_strength_is_written_to_sharp_picture_ini(tmp_path):
    """The AI 4K Filter's Strength (picture kit v5; the owner, 2026-12-09: "ok when you do the final release and any
    updates in place = 50% strength 4k filter"): Strength= in "Sharp Picture.ini", 0..100 in steps of 5, 50 by
    default, read by the kit's rule (styles.strength_or_default, the rule sharp_picture.h reads it by)."""
    assert vp.sharp_picture_strength(None) == 50
    assert b"\r\nStrength=50\r\n" in vp.sharp_picture_ini("ai-4k", "bars")
    for strength in (0, 5, 50, 95, 100):
        text = vp.sharp_picture_ini("ai-4k", "bars", strength)
        assert vp.read_ini_section(text, "Sharp Picture")["Strength"] == str(strength)
        assert vp.sharp_picture_strength(text) == strength
    for bad in (b"Strength=37", b"Strength=105", b"Strength=-5", b"Strength=x", b""):
        assert vp.sharp_picture_strength(b"[Sharp Picture]\r\n" + bad + b"\r\n") == 50, bad
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-strength", "75"])
    assert args.sharp_picture_strength == 75
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_strength is None
    for bad in ("37", "105", "-5", "x"):
        with pytest.raises(SystemExit):
            vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-strength", bad])
    # the payload: the chosen Strength, else the folder's own, else 50
    ini = b"[Patches]\r\nSharpPicture=1\r\n"
    assert vp.sharp_picture_strength(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) == 50
    chosen = vp.sharp_picture_ini_payload(Namespace(sharp_picture_strength=20), {ROW_ID}, tmp_path, ini)
    assert vp.sharp_picture_strength(chosen) == 20
    kept = tmp_path / vp.SHARP_PICTURE_INI_REL
    kept.parent.mkdir(parents=True)
    kept.write_bytes(chosen)
    assert vp.sharp_picture_strength(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) == 20
    with pytest.raises(vp.PatchError):
        vp.sharp_picture_ini_payload(Namespace(sharp_picture_strength=33), {ROW_ID}, tmp_path, ini)


def test_the_dll_reads_the_strength():
    """vf1sharp.dll reads Strength= through the kit's sp_read_style (sharp_picture.h), and the kit's sp_render binds
    the frame on sampler s1 for fit_columns' mix (lerp(pixel_sharp, ai4k, s)); 100 skips the mix."""
    header = (COMMON / "sharp_picture.h").read_text(encoding="utf-8")
    assert "static int sp_strength = 50;" in header
    assert 'GetPrivateProfileStringW(L"Sharp Picture", L"Strength", L"", value, 32, ini);' in header
    assert "sp_strength = sp_read_strength(ini);" in header
    assert "IDirect3DDevice9_SetTexture(dev, 1, (IDirect3DBaseTexture9 *)sp_frame);" in header
    hlsl = (COMMON / "sharp_picture.hlsl").read_text(encoding="utf-8")
    assert "float4 strength : register(c4);" in hlsl and "[branch] if (strength.x < 1.0) {" in hlsl
    assert "sp_style = sp_read_style(path);" in SOURCE and "sp_render(cw, ch, &stages, &q)" in SOURCE


def test_a_build_writes_the_style_and_takes_it_away(workdir, vanilla_unchanged):
    from test_engine import apply, ini
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=[ROW_ID], sharp_picture_fit="stretch",
          sharp_picture_style="pixel-sharp", sharp_picture_strength=35)
    written = (out / vp.SHARP_PICTURE_INI_REL).read_bytes()
    assert vp.read_ini_section(written, "Sharp Picture") == {"Style": "pixel-sharp", "Stretch": "1",
                                                             "Strength": "35", "HDCompressed": "0"}
    assert not (out / vp.HD_ART_DLL_REL).exists()                     # only with HD Upscaled Art
    assert written.endswith(b"\r\n") and b"\n" not in written.replace(b"\r\n", b"")
    apply(workdir, output_dir=out, enable=[ROW_ID])                                     # kept when not given
    assert vp.sharp_picture_style((out / vp.SHARP_PICTURE_INI_REL).read_bytes()) == "pixel-sharp"
    assert vp.sharp_picture_strength((out / vp.SHARP_PICTURE_INI_REL).read_bytes()) == 35
    assert vp.read_ini_section(ini(out), "SharpPicture") == {"Fit": "stretch"}
    apply(workdir, output_dir=out, enable=["FleaMarket"])                               # the patch off: removed
    assert not (out / vp.SHARP_PICTURE_INI_REL).exists()


def test_the_gui_hands_the_style_to_the_patcher(tmp_path):
    ns = gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                   sharp_picture_style="pixel-sharp")
    assert ns.sharp_picture_style == "pixel-sharp"
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path)) \
        .sharp_picture_style is None
    settings = tmp_path / "local.json"
    assert gui.load_sharp_picture_style(settings) == "ai-4k"
    gui.save_sharp_picture_style("pixel-sharp", settings)
    assert gui.load_sharp_picture_style(settings) == "pixel-sharp"
    assert json.loads(settings.read_text(encoding="utf-8"))["sharp_picture_style"] == "pixel-sharp"
    gui.save_sharp_picture_style("nonsense", settings)
    assert gui.load_sharp_picture_style(settings) == "ai-4k"
    settings.write_text(json.dumps({"sharp_picture_style": "upscaled-art"}), encoding="utf-8")   # offered again
    assert gui.load_sharp_picture_style(settings) == "upscaled-art"


def test_the_gui_hands_compressed_art_to_the_patcher(tmp_path):
    ns = gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                   sharp_picture_compressed=True)
    assert ns.sharp_picture_compressed == "on"
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                     sharp_picture_compressed=False).sharp_picture_compressed == "off"
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path)) \
        .sharp_picture_compressed is None
    settings = tmp_path / "local.json"
    assert gui.load_sharp_picture_compressed(settings) is False                  # lossless by default
    gui.save_sharp_picture_compressed(True, settings)
    assert gui.load_sharp_picture_compressed(settings) is True
    assert json.loads(settings.read_text(encoding="utf-8"))["sharp_picture_compressed"] is True


def test_the_gui_hands_the_strength_to_the_patcher(tmp_path):
    ns = gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                   sharp_picture_strength=25)
    assert ns.sharp_picture_strength == 25
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path)) \
        .sharp_picture_strength is None
    settings = tmp_path / "local.json"
    assert gui.load_sharp_picture_strength(settings) == 50
    gui.save_sharp_picture_strength(85, settings)
    assert gui.load_sharp_picture_strength(settings) == 85
    assert json.loads(settings.read_text(encoding="utf-8"))["sharp_picture_strength"] == 85
    gui.save_sharp_picture_strength(33, settings)
    assert gui.load_sharp_picture_strength(settings) == 50


def test_the_gui_hands_the_fit_to_the_patcher(tmp_path):
    ns = gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                   sharp_picture_fit="stretch")
    assert isinstance(ns, Namespace) and ns.sharp_picture_fit == "stretch"
    assert gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path)) \
        .sharp_picture_fit is None
    settings = tmp_path / "local.json"
    assert gui.load_sharp_picture_fit(settings) == "bars"
    gui.save_sharp_picture_fit("stretch", settings)
    assert gui.load_sharp_picture_fit(settings) == "stretch"
    assert json.loads(settings.read_text(encoding="utf-8"))["sharp_picture_fit"] == "stretch"
    gui.save_sharp_picture_fit("bars", settings)
    assert gui.load_sharp_picture_fit(settings) == "bars"


@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    window = gui.VF1PatcherGUI(root)
    window.manifest_var.set(str(MANIFEST))
    assert window.load_manifest_settings()
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def test_the_settings_window_and_the_presets(app):
    assert app.sharp_picture_fit_var.get() == "bars"
    dialog = app.open_sharp_picture_settings()
    radios = [w for w in _walk(dialog) if w.winfo_class() == "TRadiobutton"]
    styles = [f"{label}: {about}" for _key, label, about in gui.picture_kit.STYLES]
    assert [s[0] for s in gui.picture_kit.STYLES] == ["ai-4k", "pixel-sharp", "upscaled-art"]
    assert gui.picture_kit.STYLES[2][1] == "HD Upscaled Art"
    assert [r.cget("text") for r in radios] == styles + [gui.SHARP_PICTURE_BARS_LABEL,
                                                         gui.SHARP_PICTURE_STRETCH_LABEL]
    texts = [w.cget("text") for w in _walk(dialog) if w.winfo_class() == "TLabel"]
    assert gui.SHARP_PICTURE_SETTINGS_INTRO in texts and gui.picture_styles.TAB_INTRO in texts
    assert "sharp_picture_fit" in app.help_keys
    radios[-1].invoke()                                                      # saved at once
    assert app.sharp_picture_fit_var.get() == "stretch" and gui.load_sharp_picture_fit() == "stretch"
    radios[1].invoke()                                                       # Pixel-Sharp, saved at once
    assert app.sharp_picture_style_var.get() == "pixel-sharp" and gui.load_sharp_picture_style() == "pixel-sharp"
    _check_strength_slider(app, dialog)
    dialog.destroy()
    app.sharp_picture_strength_var.set(80)
    app._save_sharp_picture_strength()
    app.setting_vars[ROW_ID].set(True)
    app.setting_vars[ROW_ID].set(False)
    app.sharp_picture_compressed_var.set(True)
    app.select_owners_defaults()                                  # on, HD Upscaled Art, AI 4K at 50, lossless, bars
    assert app.setting_vars[ROW_ID].get() is True and app.sharp_picture_fit_var.get() == "bars"
    assert app.sharp_picture_style_var.get() == "upscaled-art" and gui.load_sharp_picture_style() == "upscaled-art"
    assert app.sharp_picture_strength() == 50 and gui.load_sharp_picture_strength() == 50       # Strength 50
    assert app.sharp_picture_compressed_var.get() is False and gui.load_sharp_picture_compressed() is False
    assert app.setting_vars["BigGameWindow"].get() is True
    assert app.setting_vars["FixVanillaGameBugs"].get() is True
    app.sharp_picture_fit_var.set("stretch")
    app.sharp_picture_style_var.set("pixel-sharp")
    app.sharp_picture_strength_var.set(15)
    app.sharp_picture_compressed_var.set(True)
    app.setting_vars[ROW_ID].set(True)
    app.select_default_settings()
    assert app.setting_vars[ROW_ID].get() is False and app.sharp_picture_fit_var.get() == "bars"
    assert app.sharp_picture_style_var.get() == "ai-4k"                    # HD off in Default Patches
    assert app.sharp_picture_compressed_var.get() is False
    assert app.sharp_picture_strength() == 50 and gui.load_sharp_picture_strength() == 50       # the default
    assert app.setting_vars["BigGameWindow"].get() is True
    app.select_all_settings()
    assert app.setting_vars[ROW_ID].get() is True


def test_the_picture_tab(app):
    """The Picture tab (between Patches and Tools): the kit's intro, the two styles offered each with its line, black
    bars or stretch, and whether Sharp Full Screen Picture is ticked; a choice is saved at once and patched with."""
    assert [app.sections.tab(t, "text") for t in app.sections.tabs()] == ["Patches", "Picture", "Tools"]
    tab = app.root.nametowidget(app.sections.tabs()[1])
    preview = set(_walk(app.picture_preview.frame))                 # the live preview's own 1x / 2x (kit v6)
    radios = [w for w in _walk(tab) if w.winfo_class() == "TRadiobutton" and w not in preview]
    assert [r.cget("text") for r in radios] == [f"{label}: {about}" for _k, label, about in
                                                gui.picture_kit.STYLES] + \
        [gui.SHARP_PICTURE_BARS_LABEL, gui.SHARP_PICTURE_STRETCH_LABEL]
    texts = [w.cget("text") for w in _walk(tab) if w.winfo_class() == "TLabel"]
    assert gui.picture_styles.TAB_INTRO in texts
    checks = [w for w in _walk(tab) if w.winfo_class() == "TCheckbutton" and w not in preview]
    assert [c.cget("text") for c in checks] == ["Compressed art (for weak computers)"]
    checks[0].invoke()
    assert gui.load_sharp_picture_compressed() is True                     # saved at once
    checks[0].invoke()
    assert gui.load_sharp_picture_compressed() is False
    assert app.sharp_picture_style_var.get() == "ai-4k"
    app.setting_vars[ROW_ID].set(False)
    assert app.picture_tab_note.cget("text") == gui.PICTURE_TAB_OFF_NOTE
    app.setting_vars[ROW_ID].set(True)
    assert app.picture_tab_note.cget("text") == gui.PICTURE_TAB_ON_NOTE
    radios[1].invoke()
    assert gui.load_sharp_picture_style() == "pixel-sharp"
    radios[-1].invoke()                                                     # stretch
    assert gui.load_sharp_picture_fit() == "stretch"
    _check_strength_slider(app, tab)


def _check_strength_slider(app, parent):
    """One Strength slider: the kit's label, 0..100 in steps of 5, 50 by default, saved as it moves (no preview)."""
    assert gui.picture_styles.STRENGTH_LABEL == \
        "Strength: lower keeps the original pixel art; higher is smoother (more AI look)"
    texts = [w.cget("text") for w in _walk(parent) if w.winfo_class() == "TLabel"]
    assert gui.picture_styles.STRENGTH_LABEL in texts
    scales = [w for w in _walk(parent) if w.winfo_class() == "Scale"]
    assert len(scales) == 1
    scale = scales[0]
    assert (float(scale.cget("from")), float(scale.cget("to")), float(scale.cget("resolution"))) == (0, 100, 5)
    assert app.sharp_picture_strength() == gui.load_sharp_picture_strength()
    scale.set(65)
    scale.update()
    assert app.sharp_picture_strength() == 65 and gui.load_sharp_picture_strength() == 65
    scale.set(50)
    scale.update()
    assert gui.load_sharp_picture_strength() == 50


def test_the_guides_name_it():
    guide = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    lines = next(p["guide"] for p in guide["patches"] if ROW_ID in p["ids"])
    assert any("Fix Vanilla Game Bugs" in line for line in lines) and any("4K" in line for line in lines)
    assert guide["controls"]["sharp_picture_fit"]["title"] == "Black bars or stretch"
    text = (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "Sharp Full Screen Picture (AI 4K Filter) (off by default; Owner's Defaults and Select All Patches " \
           "tick it)" in flat
    assert "The Picture tab:" in flat and "Pixel-Sharp" in flat
    # HD Upscaled Art (the owner, 2026-12-10) is described in both, with Compressed art
    for words in ("HD Upscaled Art", "Compressed art (for weak computers)"):
        assert words in flat and words in json.dumps(guide), words
    assert any("The Picture tab picks its style" in line for line in lines)
    assert "Off by default; Owner's Defaults and Select All Patches tick it." in " ".join(lines)
    owners = " ".join(guide["controls"]["owners_defaults"]["guide"])
    assert any("Strength slider (0 to 100, 50 by default): lower keeps the original pixel art" in line
               for line in lines)
    assert "Strength (0 to 100, 50 by default): lower keeps the original pixel art;" in text
    assert "Under it a preview shows the game's Details screen, drawn from your game folder" in flat
    assert any(line.startswith("Under it a preview shows the game's Details screen") for line in lines)
    assert "Sharp Full Screen Picture (AI 4K Filter) is on, with HD Upscaled Art (lossless), the AI 4K Filter at " \
           "Strength 50 and black bars; Big Game Window (1024x768) stays on." in owners


def test_vf1fun_starts_it_before_the_mouse_fix():
    start = 'LoadFixCompanion(L"vf1sharp.dll", "VF1SharpPicture_Startup");'
    assert CPP.count('L"vf1sharp.dll"') == 1
    assert re.search(r'if \(SettingOn\(L"SharpPicture", false\)\)\s+' + re.escape(start), CPP)
    assert CPP.index(start) < CPP.index('LoadFixCompanion(L"vf1fsmouse.dll"')


def test_the_mouse_fix_asks_it_where_the_picture_is():
    assert 'GetModuleHandleA("vf1sharp.dll")' in MOUSE and '"VF1SharpPicture_Rect"' in MOUSE
    assert "LoadLibrary" not in MOUSE.split("*/", 1)[1]       # only when it is already loaded


def test_it_shows_no_text():
    import vf1_patch_text
    assert vf1_patch_text.DLLS["vf1sharp"] is False
    assert vf1_patch_text.shows_text("vf1sharp") == []


# ===================================================================== the DLL's source
@pytest.mark.parametrize("name", sorted(VV_FILES))
def test_the_filter_files_are_the_virtual_villagers_patchers(name):
    data = (NATIVE / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest().upper() == VV_FILES[name]


@pytest.mark.parametrize("name", sorted(FP_FILES))
def test_the_native_kit_files_are_the_fish_tycoon_patchers(name):
    assert lf_sha256(COMMON / name) == FP_FILES[name], FP_COMMIT
    assert not (NATIVE / name).exists(), "no copy of a kit file beside vf1sharp.c: native/common only"


@pytest.mark.parametrize("name", sorted(KIT_FILES))
def test_the_picture_kit_is_version_6(name):
    import picture_kit
    assert picture_kit.KIT_VERSION == KIT_VERSION
    assert lf_sha256(ROOT / "src" / "picture_kit" / name) == KIT_FILES[name], FP_COMMIT


def test_the_pixel_sharp_entry_is_built_and_the_style_read():
    """The build compiles the Pixel-Sharp shader as the other five; the DLL reads the Picture tab's style from
    "Sharp Picture.ini" beside it (picture_kit.styles.ini_text), its Stretch too, and settings.ini's Fit otherwise."""
    bat = (ROOT / "native" / "build_sharp.bat").read_text(encoding="utf-8")
    assert re.search(r"for %%E in \(ed_step1 ed_step2 fit_rows fit_columns pixel_sharp\) do", bat)
    assert bat.count(r'"%ROOT%\native\common\sharp_picture.hlsl"') == 2 and r'/I "%ROOT%\native\common"' in bat
    hlsl = (COMMON / "sharp_picture.hlsl").read_text(encoding="utf-8")
    assert re.search(r"\bpixel_sharp\s*\(", hlsl)
    header = (COMMON / "sharp_picture.h").read_text(encoding="utf-8")
    assert "sharp_picture_pixel_sharp.h" in header and "SP_STYLE_PIXEL_SHARP" in header
    assert '#include "sharp_picture.h"' in SOURCE
    assert 'L"Sharp Picture.ini"' in SOURCE and "sp_style = sp_read_style(" in SOURCE
    assert 'L"Stretch"' in SOURCE


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("sharp_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_sharp.bat")], capture_output=True, text=True,
                       env=_env(out))
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def test_the_shader_entries_compile(built):
    """fxc compiles every entry, Pixel-Sharp among them, into the header the DLL is built with."""
    found = {p.name for p in built.rglob("sharp_picture_*.h")}
    for entry in ("ed_step1", "ed_step2", "fit_rows", "fit_columns", "pixel_sharp"):
        assert f"sharp_picture_{entry}.h" in found, (entry, sorted(found))
    pixel = next(built.rglob("sharp_picture_pixel_sharp.h")).read_text(encoding="utf-8", errors="replace")
    assert "g_sp_pixel_sharp" in pixel
    assert (built / "vf1sharp.dll").is_file()


def test_it_changes_only_four_import_entries():
    for never in ("WriteProcessMemory", "VirtualAlloc(", "CreateFile", "WriteFile", "OutputDebugString", "printf",
                  "MessageBox", "SetWindowsHookEx", "LoadLibrary", "SetProcessDpiAware"):
        assert never not in SOURCE, never
    assert "#define SP_FRAME 0x404670u" in SOURCE
    assert "#define SP_FRAME_W 800" in SOURCE and "#define SP_FRAME_H 600" in SOURCE
    assert "version.major == 2 && version.minor == 0 && version.patch == 3 ? sdl : NULL" in SOURCE
    for name in ("SDL_UpdateTexture", "SDL_RenderClear", "SDL_RenderCopy", "SDL_RenderPresent"):
        assert f'"{name}"' in SOURCE, name
    # the window's size moved to Big Game Window (vf1bigwindow.dll): this companion no longer sizes or moves it
    for gone in ("SDL_SetWindowSize", "SDL_SetWindowPosition", "SP_WINDOW_W", "1024, 768"):
        assert gone not in SOURCE.split("*/", 1)[1], gone
    assert SOURCE.count("sp_set(frame_slots[") == 4 and SOURCE.count("sp_set(") == 5   # four calls and the function
    assert 'L"SharpPicture"' in SOURCE and 'L"Fit"' in SOURCE


# ===================================================================== the game's frame routine, a real window
def vanilla_dir() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / "Virtual Families.exe").is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    return Path(value)


def _env(out: Path) -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", VF1_BUILD_DIR=str(out))


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    image = pytest.importorskip("PIL.Image")
    game_dir = vanilla_dir()
    sdl = game_dir / "SDL2.dll"
    if not sdl.is_file() or hashlib.sha256(sdl.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF1_VANILLA_DIR")
    out = tmp_path_factory.mktemp("sharp_picture")
    for bat in ("build_sharp.bat", "build_fsmouse.bat", "build_bigwindow.bat"):
        r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / bat), "harness"], capture_output=True, text=True,
                           env=_env(out))
        assert r.returncode == 0, bat + "\n" + r.stdout + r.stderr
    (out / "sdl").mkdir()
    shutil.copy2(sdl, out / "sdl" / "SDL2.dll")
    shutil.copy2(game_dir / "Virtual Families.exe", out / "game.exe")    # a copy: the vanilla folder is only read
    # the companion as the game loads it (vf1sharp.dll: vf1fsmouse.dll asks for it by that name), its settings.ini beside
    co = out / "co"
    co.mkdir()
    shutil.copy2(out / "vf1sharp.test.dll", co / "vf1sharp.dll")
    shutil.copy2(out / "vf1fsmouse.test.dll", co / "vf1fsmouse.dll")
    shutil.copy2(out / "vf1bigwindow.test.dll", co / "vf1bigwindow.dll")
    # one of the game's own 800x600 pictures as the frame (its help page), 0xAARRGGBB
    with image.open(game_dir / "Images" / "help1.jpg") as picture:
        frame = picture.convert("RGBA")
    assert frame.size == (800, 600)
    (out / "frame.argb").write_bytes(frame.tobytes("raw", "BGRA"))
    return out


def run(out: Path, mode: str, fit: str = "bars", mouse: bool = True, big: bool = True, strength: int = 100) -> str:
    """The harness; "Sharp Picture.ini" beside the companion says Strength=<strength> (100: the filter as before
    picture kit v5, which the CPU reference is)."""
    args = [str(out / "sharp_picture_harness.exe"), str(out / "sdl"), str(out / "game.exe"),
            str(out / "co" / "vf1sharp.dll"), str(out / "frame.argb"),
            str(out / f"vf1.{mode}.{fit}.{big}.s{strength}"), mode, fit]
    if mouse:
        args.append(str(out / "co" / "vf1fsmouse.dll"))
        if big:
            args.append(str(out / "co" / "vf1bigwindow.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300,
                       env=dict(os.environ, VF1_SHARP_PICTURE_STRENGTH=str(strength)))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    shipped = {"VF1SharpPicture_Startup", "VF1SharpPicture_Installed", "VF1SharpPicture_Rect",
               "VF1SharpPicture_UseRect"}                          # HD Upscaled Art's fit for the mouse
    for name, exports in (("vf1sharp.dll", shipped),
                          ("vf1sharp.test.dll", shipped | {"VF1SharpPicture_TestPicture",
                                                           "VF1SharpPicture_TestUseModule",
                                                           "VF1SharpPicture_TestStepDown"})):
        pe = pefile.PE(str(harness / name))
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        # Direct3D comes from the d3d9.dll SDL already loaded: nothing but KERNEL32 and USER32 is imported
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"KERNEL32.DLL", "USER32.DLL"}, name


def _common(text: str, big: bool = True) -> None:
    assert "ok installed with the stock SDL 2.0.3 and game" in text
    assert "ok vf1fsmouse.dll installed beside it" in text
    if big:
        assert "ok vf1bigwindow.dll (Big Game Window) installed beside it" in text
        assert "ok the window is 1024x768 (the Virtual Villagers games' size): 1024x768" in text
        assert "ok the game putting its window back to 800x600 gets 1024x768" in text
        assert "ok its place keeps the 800x600 window's middle (400,300 -> 288,216)" in text
    else:
        assert "ok without Big Game Window the filter keeps the game's window size: 800x600" in text
        assert "ok without Big Game Window the game putting its window back to 800x600 gets 800x600" in text
        assert "ok and its own place (400,300 -> 400,300)" in text
    assert "ok back: the picture is the filter's (largest difference" in text
    for label in ("window", "screen", "screen-2x"):
        assert re.search(rf"ok {re.escape(label)}: the picture is the window's size .*, [24]x\n", text), label
        assert f"ok {label}: the picture is the filter's (largest difference" in text, label
    assert re.search(r"ok screen-2x: the picture is the window's size .*, 2x\n", text)     # the step-down
    assert "ok window: a click on the picture reaches the game" in text
    assert "ok screen-size window: a click on the picture reaches the game" in text
    for where in ("window", "screen-size window"):
        assert f"ok {where}: the mouse in the middle of the sharp picture is the game's middle" in text
        assert f"ok {where}: the picture's last pixel is the game's last (799,599)" in text
        assert f"ok {where}: the picture's first pixel is the game's first (0,0)" in text
        assert f"ok {where}: the pointer warp lands on the same picture pixel (123,456 -> " in text
    assert "ok any other size the game asks for is the game's" in text


def test_black_bars(harness):
    text = run(harness, "fixed", "bars")
    _common(text)
    assert "ok window: the picture's rectangle" in text          # 1024x768 is 4:3 too: no bars there
    # the screen is wider than 4:3: bars at the sides
    assert "ok screen-size window: a click on a black bar does nothing" in text
    assert "ok screen-size window: the mouse over the left bar is the picture's left edge (0," in text
    assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", text)


def test_stretch(harness):
    text = run(harness, "fixed", "stretch")
    _common(text)
    assert "ok window: the picture fills the window (stretch)" in text
    assert "black bar" not in text
    assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", text)


def test_without_big_game_window_the_filter_keeps_the_games_window(harness):
    """The filter no longer sizes the window: alone it draws in the game's own 800x600 window."""
    text = run(harness, "fixed", "bars", big=False)
    _common(text, big=False)
    assert "ok window: the picture is the window's size (800x600, the window 800x600)" in text
    assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", text)


def _worst(a: bytes, b: bytes) -> int:
    """The largest color difference (B, G, R of each 4-byte pixel)."""
    return max(max(abs(x - y) for x, y in zip(a[k::4], b[k::4])) for k in range(3))


def test_the_strength_mixes_the_filter_with_pixel_sharp(harness):
    """Picture kit v5's Strength in the real companion, through the game's own frame routine: Strength 100 is the AI
    4K Filter exactly as before (the CPU reference's bar, test_black_bars), and 0, 50 and 100 differ, 50 being the
    other two half and half (fit_columns: lerp(pixel_sharp, ai4k, Strength / 100))."""
    pictures = {}
    for strength in (100, 0, 50):
        text = run(harness, "fixed", "bars", strength=strength)
        assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", text)
        if strength == 100:
            _common(text)
        else:
            assert f"window: Strength {strength}, the picture written" in text
            assert "the picture is the filter's" not in text
        pictures[strength] = (harness / f"vf1.fixed.bars.True.s{strength}.window.1024x768.argb").read_bytes()
    full, none, half = pictures[100], pictures[0], pictures[50]
    assert len(full) == len(none) == len(half) == 1024 * 768 * 4
    assert _worst(full, none) > 20                                  # the AI 4K Filter is not Pixel-Sharp
    assert _worst(half, full) > 5 and _worst(half, none) > 5        # 50 is neither
    mixed = bytes((x + y + 1) // 2 for x, y in zip(full, none))
    assert _worst(half, mixed) <= 2                                 # half and half (8-bit rounding once more)


def test_a_changed_frame_routine_installs_nothing(harness):
    text = run(harness, "refused", mouse=False)
    assert "ok nothing installed when the frame routine is not the stock one" in text
    assert "ok refused: the game's window keeps its 800x600" in text
    assert "== 2 check(s), 0 failure(s) ==" in text
