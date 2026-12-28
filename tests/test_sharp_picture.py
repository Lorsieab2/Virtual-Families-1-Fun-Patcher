"""Sharp Full Screen Picture (AI 4K Filter) (vf1sharp.dll, native/vf1sharp; a port of the Virtual Villagers Fun Patcher's
"VVFP Sharp Picture.dll", the owner, 2026-11-26/27: its own filter, up to 3840x2160, 4x above twice the picture's
size and a step-down on slow GPUs, black bars or stretch, the same window size for every game, off by default and on
in Owner's Defaults).

* The row, its defaults, the Upscaling tab (its switch, Picture size Off or Stretch to Screen and the four builds,
  settings.ini [SharpPicture] Fit), its guides and vf1fun.dll's loader.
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
  VF1_VANILLA_DIR's and skip without it. The pictures need Direct3D 9: on a computer whose graphics driver offers
  none, SDL draws with OpenGL, the companion leaves the picture to SDL, and the harness says SKIP (exit code 77).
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
# The Fish and Plant Tycoon Fix Patcher's picture kit 7.4 (its commit 630fd48; v5's Strength, v6's live preview, v7's
# preview worker that never holds the pane, 7.1's translatable preview strings): the native side in native/common (the
# AI 4K Filter's shaders plus the Pixel-Sharp entry, the Direct3D side every game's companion shares, and the Upscaled
# Art drawing, not wired into Virtual Families 1 yet), byte for byte with CRLF read as LF (the owner, 2026-12-09: "all
# chats need to coordinate so they have the same upscaling implementation, code etc!!!").
FP_COMMIT = "630fd48"
KIT_VERSION = "7.4"
COMMON = ROOT / "native" / "common"
FP_FILES = {
    "sharp_picture.h": "d92156d32b3921d9496029cef3d70378220d8bffeb3daf32e66ac5053dbb37a8",
    "sharp_picture.hlsl": "abf7192265dade7783143013c1cd8442367466a1e46df762cffb5031f3371618",
    "upscaled_art.h": "e8c536b29154f7c709032a39ca7aa11a6f7ac480628818fe12da5495bbfaa418",
    "upscaled_art.hlsl": "d91ca0e48a1102e579565f5c10b94f1758879ce6c707409403b52e4e661256f6",
}
KIT_FILES = {
    "__init__.py": "317ddcbb00d99416d23c6f90393aa8838f50c2d72a76ce254b1d11ce283cd349",
    "__main__.py": "b00308a55ab666499d3aca2e8072ad2068882cecc032bf48b5218fa890676004",
    "filter_preview.py": "321bf1630fef7fa693e45f07543667e0d75aa4674096b8b4ce4832025f8d0afd",
    "studio.py": "600dd61476c522674c2733442c535e2f4b7e2e97856f0400757cf7f9231a2bbf",
    "styles.py": "57c7ce49b53a803738e348f62a3689a6e61d9552232e80918019c4f7731680ff",
    "upscaled_art.py": "9d3dfe6313676494f79c13491401e5f14f91ef95593ec1be4a51da88e56108ba",
    "waifu2x.py": "2d0d2fac85916b3104972b8bb2873db004d46c725bb180c9b11c87dcc7ea468f",
    "hd_art.py": "a55dafb2542a1e4ed24bb2aa2e12c72c613d5ca3eda92d11bb72fc0dbd9ca682",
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
    """The Upscaling tab's style: "Sharp Picture.ini" beside vf1sharp.dll, the picture kit's text (styles.ini_text)."""
    assert vp.SHARP_PICTURE_INI == "Sharp Picture.ini"
    assert vp.SHARP_PICTURE_INI_REL == "Virtual Families 1 Patcher Files/Sharp Picture.ini"
    # Upscaled Art is on hold (the owner, 2026-12-09: "hold on the upscale work until I say so"): not offered
    assert vp.SHARP_PICTURE_STYLES == ("ai-4k", "pixel-sharp")
    for style in vp.SHARP_PICTURE_STYLES:
        for fit, stretch in (("bars", 0), ("stretch", 1)):
            text = vp.sharp_picture_ini(style, fit)
            assert text == gui.picture_styles.ini_text(style, fit == "stretch", 50).replace(
                b"(the Picture tab)", b"(the Upscaling tab)")         # the kit's words, naming the Upscaling tab
            assert vp.read_ini_section(text, "Sharp Picture") == {"Style": style, "Stretch": str(stretch),
                                                                  "Strength": "50"}
            assert vp.sharp_picture_style(text) == style
    assert vp.sharp_picture_style(None) == "ai-4k" and vp.sharp_picture_style(b"[Sharp Picture]\r\nStyle=x\r\n") \
        == "ai-4k"
    # an older Style=upscaled-art is the AI 4K Filter, read and written
    assert vp.sharp_picture_style(b"[Sharp Picture]\r\nStyle=upscaled-art\r\n") == "ai-4k"
    assert vp.sharp_picture_style(vp.sharp_picture_ini("upscaled-art", "bars")) == "ai-4k"
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style", "pixel-sharp"])
    assert args.sharp_picture_style == "pixel-sharp"
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_style is None
    with pytest.raises(SystemExit):
        vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style", "wide"])
    with pytest.raises(SystemExit):
        vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-style", "upscaled-art"])


def test_the_ini_payload(tmp_path):
    ini = vp.with_sharp_picture_fit(b"[Patches]\r\nSharpPicture=1\r\n", "stretch")
    off = Namespace(sharp_picture_style="pixel-sharp")
    assert vp.sharp_picture_ini_payload(off, set(), tmp_path, ini) is None            # the patch off: no file
    text = vp.sharp_picture_ini_payload(off, {ROW_ID}, tmp_path, ini)
    assert vp.read_ini_section(text, "Sharp Picture") == {"Style": "pixel-sharp", "Stretch": "1", "Strength": "50"}
    # not given: the folder's own is kept, else the default
    assert vp.sharp_picture_style(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) == "ai-4k"
    kept = tmp_path / vp.SHARP_PICTURE_INI_REL
    kept.parent.mkdir(parents=True)
    kept.write_bytes(vp.sharp_picture_ini("pixel-sharp", "bars"))
    assert vp.sharp_picture_style(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini)) \
        == "pixel-sharp"
    kept.write_bytes(b"[Sharp Picture]\r\nStyle=upscaled-art\r\nStretch=0\r\n")    # an older choice
    assert vp.read_ini_section(vp.sharp_picture_ini_payload(Namespace(), {ROW_ID}, tmp_path, ini),
                               "Sharp Picture")["Style"] == "ai-4k"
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
                                                             "Strength": "35"}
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
    settings.write_text(json.dumps({"sharp_picture_style": "upscaled-art"}), encoding="utf-8")   # an older one
    assert gui.load_sharp_picture_style(settings) == "ai-4k"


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

def test_the_picture_size_setting_and_the_old_keys(tmp_path):
    """Picture size is kept as "upscaling_fits" {"vf1": "off" | "stretch"} (the key every patcher shares); an older
    file's "sharp_picture_fit" is read: "stretch" is Stretch to Screen, "bars" (black bars) is Off."""
    settings = tmp_path / "local.json"
    assert gui.load_upscaling_fit(settings) == "off"                          # no file: Off
    gui.save_upscaling_fit("stretch", settings)
    assert gui.load_upscaling_fit(settings) == "stretch"
    assert json.loads(settings.read_text(encoding="utf-8"))["upscaling_fits"] == {"vf1": "stretch"}
    gui.save_upscaling_fit("off", settings)
    assert gui.load_upscaling_fit(settings) == "off"
    assert json.loads(settings.read_text(encoding="utf-8"))["upscaling_fits"] == {"vf1": "off"}
    for old, fit in (("stretch", "stretch"), ("bars", "off"), ("wide", "off"), (None, "off")):
        settings.write_text(json.dumps({"sharp_picture_fit": old, "sharp_picture_style": "pixel-sharp"}),
                            encoding="utf-8")
        assert gui.load_upscaling_fit(settings) == fit, old
    gui.save_upscaling_fit("stretch", settings)                              # the old key goes, the others stay
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert "sharp_picture_fit" not in data and data["sharp_picture_style"] == "pixel-sharp"
    for saved, fit in (({"vf1": "bars"}, "off"), ({"vf1": "nope"}, "off"), ({}, "off"), ("stretch", "stretch"),
                       ({"vf1": "stretch"}, "stretch")):
        settings.write_text(json.dumps({"upscaling_fits": saved, "sharp_picture_fit": "stretch"}), encoding="utf-8")
        assert gui.load_upscaling_fit(settings) == fit, saved                 # the new key wins over the old one


@pytest.mark.parametrize("filter_on, fit, ships, style, patcher_fit", [
    (False, "off", False, None, "bars"),                  # nothing installed
    (False, "stretch", True, "pixel-sharp", "stretch"),   # the plain game picture stretched (Style=pixel-sharp)
    (True, "off", True, "chosen", "bars"),                # the filter keeping the picture's shape (Stretch=0)
    (True, "stretch", True, "chosen", "stretch"),         # the filter, stretched (Stretch=1)
])
def test_the_four_builds(filter_on, fit, ships, style, patcher_fit):
    assert gui.upscaling_companion_needed(filter_on, fit) is ships
    for chosen in ("ai-4k", "pixel-sharp"):
        assert gui.upscaling_style(filter_on, chosen) == (chosen if style == "chosen" else "pixel-sharp")
    assert gui.upscaling_patcher_fit(fit) == patcher_fit
    if ships:
        text = vp.sharp_picture_ini(gui.upscaling_style(filter_on, "ai-4k"), gui.upscaling_patcher_fit(fit), 50)
        stretch = "1" if fit == "stretch" else "0"
        assert vp.read_ini_section(text, "Sharp Picture") == {
            "Style": "ai-4k" if filter_on else "pixel-sharp", "Stretch": stretch, "Strength": "50"}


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


def test_the_presets(app):
    """Default Patches: the filter off, Picture size Off (nothing installed). Owner's Defaults: the filter on (AI 4K
    Filter, Strength 50), Picture size Off (the owner, 2026-12-12: "i want stretch to screen off in owners defaults").
    Select All Patches: the filter on, Picture size Off."""
    app.upscaling_fit_var.set("stretch")
    app.sharp_picture_strength_var.set(80)
    app._save_sharp_picture_strength()
    app.setting_vars[ROW_ID].set(False)
    app.select_owners_defaults()
    assert app.setting_vars[ROW_ID].get() is True and app.upscaling_fit() == "off"
    assert gui.load_upscaling_fit() == "off"
    assert app.sharp_picture_style_var.get() == "ai-4k" and gui.load_sharp_picture_style() == "ai-4k"
    assert app.sharp_picture_strength() == 50 and gui.load_sharp_picture_strength() == 50       # Strength 50
    assert app.setting_vars["BigGameWindow"].get() is True
    assert app.setting_vars["FixVanillaGameBugs"].get() is True
    assert app.upscaling_build()[1:] == ("ai-4k", "bars")
    app.upscaling_fit_var.set("stretch")
    app.sharp_picture_style_var.set("pixel-sharp")
    app.sharp_picture_strength_var.set(15)
    app.setting_vars[ROW_ID].set(True)
    app.select_default_settings()
    assert app.setting_vars[ROW_ID].get() is False and app.upscaling_fit() == "off"
    assert app.sharp_picture_style_var.get() == "ai-4k"
    assert app.sharp_picture_strength() == 50 and gui.load_sharp_picture_strength() == 50       # the default
    assert app.setting_vars["BigGameWindow"].get() is True
    assert ROW_ID not in app.upscaling_build()[0]                                               # nothing installed
    app.upscaling_fit_var.set("stretch")
    app.select_all_settings()
    assert app.setting_vars[ROW_ID].get() is True and app.upscaling_fit() == "off"
    app.upscaling_fit_var.set("stretch")
    app.clear_all_settings()                                                 # Deselect All: nothing installed
    assert app.setting_vars[ROW_ID].get() is False and app.upscaling_fit() == "off"
    assert ROW_ID not in app.upscaling_build()[0]


def test_the_upscaling_tab(app):
    """The Upscaling tab (between Patches and Tools), as the Virtual Villagers Fun Patcher's: its intro, Picture size
    (Off or Stretch to Screen, with its "?"), the AI 4K Filter's switch (Sharp Full Screen Picture's tick, with its
    "?") and note, the two styles and the Strength, an empty place for HD art, and the preview. The row is not on the
    Patches tab and has no Settings window. A choice is saved at once and patched with."""
    assert [app.sections.tab(t, "text") for t in app.sections.tabs()] == ["Patches", "Upscaling", "Tools"]
    tab = app.root.nametowidget(app.sections.tabs()[1])
    preview = set(_walk(app.picture_preview.frame))                 # the live preview's own 1x / 2x (kit v6)
    radios = [w for w in _walk(tab) if w.winfo_class() == "TRadiobutton" and w not in preview]
    assert [s[0] for s in gui.picture_kit.STYLES] == ["ai-4k", "pixel-sharp"]          # no Upscaled Art
    assert [r.cget("text") for r in radios] == [gui.UPSCALING_FIT_OFF, gui.UPSCALING_FIT_STRETCH] + \
        [f"{label}: {about}" for _k, label, about in gui.picture_kit.STYLES] + \
        [label for _value, label in gui.PICTURE_HD_CHOICES]                     # HD Graphics (Disabled / 2x / 4x)
    texts = [w.cget("text") for w in _walk(tab) if w.winfo_class() == "TLabel"]
    for words in (gui.UPSCALING_TAB_INTRO, gui.UPSCALING_FIT_LABEL, gui.UPSCALING_FILTER_NOTE):
        assert words in texts, words
    checks = [w for w in _walk(tab) if w.winfo_class() == "TCheckbutton"]
    assert [c.cget("text") for c in checks] == [gui.UPSCALING_FILTER_LABEL]
    assert str(checks[0].cget("variable")) == str(app.setting_vars[ROW_ID])
    assert {"sharp_picture_fit", "patch:" + ROW_ID} <= app.help_keys
    assert app.upscaling_hd_frame.winfo_children() != []                         # HD Graphics in HD art's place
    assert not any("Upscaled" in str(w.cget("text")) for w in _walk(tab) if w.winfo_class() in ("TLabel",
                                                                                              "TRadiobutton"))
    # not on the Patches tab, no Settings window
    assert not hasattr(app, "open_sharp_picture_settings")
    patches = [w.cget("text") for w in _walk(app.settings_inner) if w.winfo_class() == "TCheckbutton"]
    assert gui.UPSCALING_FILTER_LABEL not in patches and app.settings[ROW_ID].label not in patches
    # the switch: style and Strength grayed out while it is off; Picture size never
    scale = next(w for w in _walk(tab) if w.winfo_class() == "Scale")
    app.setting_vars[ROW_ID].set(False)
    assert all(r.instate(["disabled"]) for r in radios[2:4]) and str(scale.cget("state")) == "disabled"
    assert not any(r.instate(["disabled"]) for r in radios[:2] + radios[4:])   # Picture size and HD Graphics never
    checks[0].invoke()
    assert app.setting_vars[ROW_ID].get() is True
    assert not any(r.instate(["disabled"]) for r in radios) and str(scale.cget("state")) == "normal"
    assert app.setting_vars["FixVanillaGameBugs"].get() is True                  # its prerequisite ticked with it
    radios[3].invoke()
    assert gui.load_sharp_picture_style() == "pixel-sharp"
    radios[1].invoke()                                                           # Stretch to Screen, saved at once
    assert app.upscaling_fit() == "stretch" and gui.load_upscaling_fit() == "stretch"
    checks[0].invoke()                                                           # the filter off: the fit stays
    assert app.setting_vars[ROW_ID].get() is False and app.upscaling_fit() == "stretch"
    radios[0].invoke()
    assert gui.load_upscaling_fit() == "off"
    checks[0].invoke()
    _check_strength_slider(app, tab)


@pytest.mark.parametrize("filter_on, fit, installed, style, patcher_fit", [
    (False, "off", False, "pixel-sharp", "bars"),
    (False, "stretch", True, "pixel-sharp", "stretch"),
    (True, "off", True, "ai-4k", "bars"),
    (True, "stretch", True, "ai-4k", "stretch"),
])
def test_the_window_hands_the_four_builds_to_the_patcher(app, tmp_path, filter_on, fit, installed, style,
                                                         patcher_fit):
    """What Enable/Disable Patches applies for each combination: Stretch to Screen without the filter adds Sharp Full
    Screen Picture to the patch only (its tick stays off) with Style=pixel-sharp."""
    app.select_default_settings()
    app.setting_vars[ROW_ID].set(filter_on)
    app.upscaling_fit_var.set(fit)
    selected, got_style, got_fit = app.upscaling_build()
    assert (ROW_ID in selected, got_style, got_fit) == (installed, style, patcher_fit)
    assert app.setting_vars[ROW_ID].get() is filter_on                          # the saved tick is untouched
    ran = {}
    app._run_worker = lambda label, func, *, args=None, dry_run=False: ran.update(args=args)
    app.output_dir_var.set(str(tmp_path))
    app.start_apply(dry_run=True)                                                # a dry run asks nothing
    args = ran["args"]
    assert (ROW_ID in (args.enable or []), args.sharp_picture_style, args.sharp_picture_fit) == \
        (installed, style, patcher_fit)


NOTE = "Stretch to Screen needs Fix Vanilla Game Bugs (Patches tab)."
FALLBACK = ("Picture size: Off for this patch. Stretch to Screen needs Fix Vanilla Game Bugs, which is not ticked "
            "(the Patches tab).")


def test_stretch_is_grayed_out_while_fix_vanilla_game_bugs_is_off(app):
    """Stretch to Screen without the filter installs vf1sharp.dll, which needs Fix Vanilla Game Bugs (the owner,
    2026-12-12: an option that needs a patch that is off is grayed out with a short note, and the build treats Picture
    size as Off). The buttons show Off, the saved choice stays Stretch to Screen, and ticking the patch brings it back;
    it follows the Patches tab and the filter's switch live."""
    off, stretch = app.upscaling_fit_buttons
    note = app.upscaling_stretch_note
    app.select_default_settings()
    app.upscaling_fit_shown_var.set("stretch")
    app._choose_upscaling_fit()                                                  # Stretch to Screen chosen and saved
    assert gui.load_upscaling_fit() == "stretch" and not stretch.instate(["disabled"])
    assert note.winfo_manager() == "" and app.upscaling_fallback_message() is None
    app.setting_vars["FixVanillaGameBugs"].set(False)                            # unticked on the Patches tab
    assert stretch.instate(["disabled"]) and not off.instate(["disabled"])
    assert note.cget("text") == NOTE and note.winfo_manager() == "pack"
    assert app.upscaling_fit_shown_var.get() == "off"                            # Off is shown ...
    assert app.upscaling_fit() == "stretch" and gui.load_upscaling_fit() == "stretch"   # ... the choice is kept
    assert app.upscaling_effective_fit() == "off" and app.upscaling_preview_settings()[2] is False
    assert app.upscaling_fallback_message() == FALLBACK
    assert app.setting_vars["FixVanillaGameBugs"].get() is False                 # never ticked by itself
    app.setting_vars["FixVanillaGameBugs"].set(True)                             # ticked again: Stretch to Screen back
    assert not stretch.instate(["disabled"]) and note.winfo_manager() == ""
    assert app.upscaling_fit_shown_var.get() == "stretch" and app.upscaling_effective_fit() == "stretch"
    # the filter's switch ticks what it needs, so Stretch to Screen is never grayed out with the filter on
    app.setting_vars["FixVanillaGameBugs"].set(False)
    assert stretch.instate(["disabled"])
    app.setting_vars[ROW_ID].set(True)
    assert app.setting_vars["FixVanillaGameBugs"].get() is True and not stretch.instate(["disabled"])
    # Off chosen: Stretch to Screen is still grayed out (with its note) while the patch is off, Off shown
    app.setting_vars[ROW_ID].set(False)
    app.upscaling_fit_shown_var.set("off")
    app._choose_upscaling_fit()
    app.setting_vars["FixVanillaGameBugs"].set(False)
    assert stretch.instate(["disabled"]) and note.cget("text") == NOTE and app.upscaling_fallback_message() is None
    assert gui.UPSCALING_STRETCH_NEEDS_NOTE in gui.UPSCALING_TEXTS               # with the tab's other window text


def test_stretch_without_fix_vanilla_game_bugs_builds_with_off(app, tmp_path):
    """The build never fails over it: with Fix Vanilla Game Bugs off it uses Picture size Off (nothing installed),
    says so in the log, and never ticks the other patch."""
    app.select_default_settings()
    app.upscaling_fit_var.set("stretch")
    app.setting_vars["FixVanillaGameBugs"].set(False)
    selected, style, fit = app.upscaling_build()
    assert ROW_ID not in selected and "FixVanillaGameBugs" not in selected and fit == "bars"
    assert not hasattr(gui, "UPSCALING_STRETCH_NEEDS")                           # the old refusal is gone
    ran = {}
    app._run_worker = lambda label, func, *, args=None, dry_run=False: ran.update(args=args)
    app.output_dir_var.set(str(tmp_path))
    app.start_apply(dry_run=True)
    args = ran["args"]
    assert ROW_ID not in (args.enable or []) and args.sharp_picture_fit == "bars"
    assert FALLBACK in app.log_text.get("1.0", "end")
    assert app.setting_vars["FixVanillaGameBugs"].get() is False and app.upscaling_fit() == "stretch"
    app.upscaling_fit_var.set("off")
    assert ROW_ID not in app.upscaling_build()[0] and app.upscaling_fallback_message() is None


def test_the_command_line_uses_off_when_the_filter_is_inactive(workdir, vanilla_unchanged):
    """The command line: --sharp-picture-fit stretch with Sharp Full Screen Picture enabled but Fix Vanilla Game Bugs
    off builds (the filter selected but inactive) with Fit=bars, and the log says so in plain words."""
    from test_engine import apply, ini
    out = workdir / "out"
    lines = []
    summary = apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=[ROW_ID],
                    disable=["FixVanillaGameBugs"], sharp_picture_fit="stretch", progress_callback=lines.append)
    assert summary is not None
    assert FALLBACK in lines
    assert vp.read_ini_section(ini(out), "SharpPicture") == {"Fit": "bars"}
    assert not (out / "Virtual Families 1 Patcher Files" / "vf1sharp.dll").exists()
    assert vp.read_ini_section(ini(out), "Patches")["FixVanillaGameBugs"] == "0"   # never ticked by itself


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
    assert guide["controls"]["sharp_picture_fit"]["title"] == "Picture size"
    text = (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "Sharp Full Screen Picture (AI 4K Filter) (off by default; Owner's Defaults and Select All Patches " \
           "tick it)" in flat
    assert "The Upscaling tab:" in flat and "Pixel-Sharp" in flat
    # every upscaling is on hold (the owner, 2026-12-09): none is offered or described
    for words in ("Upscaled Art", "waifu2x"):
        assert words not in text and words not in json.dumps(guide), words
    assert any(line.startswith("Its switch is on the Upscaling tab, with its style") for line in lines)
    assert any(line.startswith("Picture size there: Off keeps the picture's shape") for line in lines)
    assert "Picture size: Off (the game keeps its own shape) or Stretch to Screen" in flat
    assert "Settings window" not in " ".join(lines) and "Settings..." not in " ".join(lines)
    assert "Off by default; Owner's Defaults and Select All Patches tick it." in " ".join(lines)
    owners = " ".join(guide["controls"]["owners_defaults"]["guide"])
    assert any("Strength slider (0 to 100, 50 by default): lower keeps the original pixel art" in line
               for line in lines)
    assert "Strength (0 to 100, 50 by default): lower keeps the original pixel art;" in text
    assert "Under it a preview shows the game's Details screen, drawn from your game folder" in flat
    assert any(line.startswith("Under it a preview shows the game's Details screen") for line in lines)
    assert "Sharp Full Screen Picture (AI 4K Filter) is on, with the AI 4K Filter at Strength 50 and black bars " \
           "(Picture size Off); Big Game Window " \
           "(1024x768) stays on." in owners


def test_vf1fun_starts_it_before_the_mouse_fix():
    start = 'LoadFixCompanion(L"vf1sharp.dll", "VF1SharpPicture_Startup");'
    assert CPP.count('LoadFixCompanion(L"vf1sharp.dll"') == 1
    # HD Graphics' start, last, only asks the DLL already loaded (tests/test_hd_renderer_vf1.py)
    assert CPP.count('L"vf1sharp.dll"') == 2 and 'GetModuleHandleW(L"vf1sharp.dll")' in CPP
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
def test_the_picture_kit_is_version_7_1(name):
    import picture_kit
    assert picture_kit.KIT_VERSION == KIT_VERSION
    assert lf_sha256(ROOT / "src" / "picture_kit" / name) == KIT_FILES[name], FP_COMMIT


def test_the_pixel_sharp_entry_is_built_and_the_style_read():
    """The build compiles the Pixel-Sharp shader as the other five; the DLL reads the Upscaling tab's style from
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
    if r.returncode == 77 and r.stdout.startswith("SKIP "):
        # SDL's own renderer is not Direct3D on this computer (no Direct3D 9 in its graphics driver): the companion
        # leaves the picture to SDL there, so the picture it draws cannot be checked
        pytest.skip(r.stdout.strip()[5:])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    shipped = {"VF1SharpPicture_Startup", "VF1SharpPicture_Installed", "VF1SharpPicture_Rect",
               "VF1SharpPicture_StartHD", "VF1SharpPicture_HdScale", "VF1SharpPicture_HdPage",
               "VF1SharpPicture_HdPageChanged", "VF1SharpPicture_HdTint", "VF1SharpPicture_HdSheet"}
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
