"""HD Graphics in Virtual Families 1: the Virtual Villagers Fun Patcher's HD shadow renderer (the owner, 2026-12-11: VF
has "the same implementation"; VV owns it) inside vf1sharp.dll (native/vf1sharp/hd), and the Upscaling tab's HD
Graphics row (Disabled / 2x / 4x; Disabled by default, 4x in Owner's Defaults).

* The copies: VV's files byte for byte (data/hd_renderer_source.json: the commit, each file's SHA-256 and git blob),
  and hd_render_vf1.h made from VV's hd_render.h with only Virtual Families 1's parts changed.
* VV's unit harness (hd_unit_harness.c: the registry, the texels, the blends, the span table, the clips, the line,
  the tiles), built and run as VV's tests/test_hd_renderer.py runs it, and VV's VF-sized tile-file check.
* The hooked entries: Virtual Families 1.01.00's stock bytes, whole instructions (with VF1_VANILLA_DIR).
* The wiring: the filter's frame hooks hand HD the frame; vf1fun.dll starts HD after every other companion; Skin
  Tones lets HD follow its blit hook; the in-game popup's tall answer art blits through the game's import.
* No debug code ships: the built DLL has none of VV's debug strings, and has the HD Graphics Log.
* The patcher: HDScale= in "Sharp Picture.ini", the art installed for the build's own files, the command line, the
  Upscaling tab's row and its presets.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_patcher as vp
import vf1_patcher_gui as gui

HD = ROOT / "native" / "vf1sharp" / "hd"
RENDER = (HD / "hd_render_vf1.h").read_text(encoding="utf-8")
SHADERS = HD / "hd_vf1_shaders.hlsl"
BUILD_BAT = ROOT / "native" / "build_sharp.bat"
SHARP = (ROOT / "native" / "vf1sharp" / "vf1sharp.c").read_text(encoding="utf-8")
FUN = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
SKIN = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
RECORD = json.loads((ROOT / "data" / "hd_renderer_source.json").read_text(encoding="utf-8"))
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
# VV's tests/test_hd_renderer.py's list: none of these is in a shipped DLL.
DEBUG_STRINGS = ("HD Debug.txt", "VVFP_HD_SHOTS", "VVFP_TEST_DOCUMENTS", "HDDiffEvery", "HD renderer started",
                 "HD Trace.txt", "VVFP_HD_TRACE", "VVFP_HD_TILE")
SITES = [0x40B350, 0x404C30, 0x408EC0, 0x403B40, 0x403DD0, 0x402940, 0x404200, 0x40B6D0]


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


# ---- the copies ------------------------------------------------------------------------------------------------------

def test_the_copies_are_the_virtual_villagers_files_byte_for_byte():
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert sorted(RECORD["files"]) == sorted(
        [f"native/vf1sharp/hd/{n}" for n in ("hd_art.h", "hd_index.h", "hd_math.h", "hd_registry.h",
                                             "hd_shaders.hlsl", "hd_unit_harness.c", "install_sites.h")]
        + ["src/package_hd_art.py", "tests/test_package_hd_art.py"])
    for name, pins in RECORD["files"].items():
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], name
        assert _git_blob(data) == pins["git_blob"], name


def test_git_keeps_the_copies_byte_for_byte():
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    for line in ("native/vf1sharp/hd/** -text", "src/package_hd_art.py -text", "tests/test_package_hd_art.py -text",
                 "assets/hd_art/** -text"):
        assert line in attributes


def test_the_adapter_changes_only_virtual_families_1s_parts():
    derived = RECORD["derived"]["native/vf1sharp/hd/hd_render_vf1.h"]
    assert derived["source"] == "native/vvfp_sharp_picture/hd_render.h"
    assert re.fullmatch(r"[0-9a-f]{40}", derived["source_git_blob"])
    assert RECORD["source_commit"][:9] in RENDER          # the header names the commit it was made from
    assert "HD_VV1" not in RENDER and "g_frame_w" not in RENDER
    # no debug or test code of VV's: never compiled in, never included
    assert "#define HD_DEBUG 0" in RENDER
    assert '#include "hd_debug.h"' not in RENDER and '#include "hd_test.h"' not in RENDER
    assert "VvfpHdOffscreen" not in RENDER and "VVFP_TEST_DOCUMENTS" not in RENDER
    for header in ("hd_math.h", "hd_registry.h", "hd_art.h", "install_sites.h"):
        assert f'#include "{header}"' in RENDER, header


def _sites() -> list[tuple[int, bytes]]:
    block = RENDER[RENDER.index("HD_VF1[HD_SITES] = {"):]
    block = block[:block.index("};")]
    found = []
    for va, length, data in re.findall(r"\{(0x[0-9A-Fa-f]+), (\d+), \{([^}]*)\}\}", block):
        raw = bytes(int(b, 16) for b in data.split(","))
        assert len(raw) == int(length)
        found.append((int(va, 16), raw))
    return found


def test_eight_sites():
    assert [va for va, _ in _sites()] == SITES


def test_the_stock_bytes(vanilla_dir):
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(vanilla_dir / vp.VANILLA_EXE))
    base = pe.OPTIONAL_HEADER.ImageBase
    for va, raw in _sites():
        assert pe.get_data(va - base, len(raw)) == raw, hex(va)


# ---- VV's unit harness ---------------------------------------------------------------------------------------------

def _build_harness(out: Path) -> Path:
    exe = out / "hd_unit_harness.exe"
    build = subprocess.run(
        f'call "{VCVARS}" >nul && cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /Fo"{out}\\\\" /O2 /W4 /WX "{HD / "hd_unit_harness.c"}" /Fe"{exe}"',
        shell=True, capture_output=True, text=True, cwd=out, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


@pytest.mark.skipif(not VCVARS.is_file(), reason="the 32-bit MSVC toolchain is not installed")
def test_the_harness(tmp_path):
    run = subprocess.run([str(_build_harness(tmp_path))], capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout
    assert "ALL PASSED" in run.stdout and "FAIL" not in run.stdout
    worst = dict(re.findall(r"^MAX (\w+) (\d+)$", run.stdout, re.M))
    # "within rounding" (VV's bounds): the GPU's blends at most 2 levels from the game's; the colored font exactly
    assert int(worst["ex"]) <= 2 and int(worst["rect"]) <= 2 and int(worst["tint"]) <= 2
    assert int(worst["font_tint"]) == 0


@pytest.mark.skipif(not VCVARS.is_file(), reason="the 32-bit MSVC toolchain is not installed")
def test_a_vf_sized_sheet_installs_as_tile_files_the_dll_reads_one_at_a_time(tmp_path):
    """VV's own check, for Virtual Families 1's biggest sheet: female_bodies at 4x (11,904 x 18,600: 16 x 25 cells of
    185 x 185 with 2-texel gutters) installs as tile files cut on cell edges, and the DLL's index reader finds whole
    grids of tiles of at most 4,096 a side -- at most 64 MB decoded at a time, never the 885 MB sheet."""
    image = pytest.importorskip("PIL.Image")
    sys.path.insert(0, str(ROOT / "src"))
    import package_hd_art
    exe = _build_harness(tmp_path)
    art, game, dest = tmp_path / "art", tmp_path / "game", tmp_path / "dest"
    (game / "Images").mkdir(parents=True)
    art.mkdir()
    sheet = image.new("RGBA", (11904, 18600), (120, 80, 40, 255))
    for c in range(16):
        sheet.paste((c * 15, 200, 25 * 4, 255), (c * 744, 0, c * 744 + 744, 744))
    sheet.save(art / "Images__female_bodies.png.png", compress_level=1)
    del sheet
    original = b"original Images/female_bodies.png"
    (game / "Images" / "female_bodies.png").write_bytes(original)
    picture = {"kind": "grid", "logical_w": 2960, "logical_h": 4625, "texture_w": 11904, "texture_h": 18600,
               "cell_w": 185, "cell_h": 185, "cols": 16, "rows": 25, "gutter": 2,
               "file": "Images__female_bodies.png.png", "source": "Images/female_bodies.png", "scale": 4,
               "source_sha256": hashlib.sha256(original).hexdigest(),
               "png_sha256": package_hd_art._sha256(art / "Images__female_bodies.png.png")}
    (art / "listing.json").write_text(json.dumps({"format": package_hd_art.FORMAT, "version": 1, "game": "vf1",
                                                  "scale": 4, "pictures": [picture]}))
    result = package_hd_art.install(art, game, dest)
    assert (result["pictures"], result["damaged"]) == (1, [])
    assert not (dest / "Images__female_bodies.png.png").exists()        # never the whole sheet
    run = subprocess.run([str(exe), str(dest)], capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout
    assert "TILED female_bodies.png 11904x18600 4 x 5" in run.stdout
    assert int(re.search(r"^MAX tile_decode_bytes (\d+)$", run.stdout, re.M).group(1)) <= 64 << 20


# ---- the memory budget ----------------------------------------------------------------------------------------------

BUDGET_HARNESS = r"""
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hd_registry.h"
static int released;
static void let_go(hd_surf *s) { ++released; s->tex = NULL; }
%s
int main(void) {
    static char at[12];
    hd_registry r;
    hd_surf *s[12];
    int i, frame, loads = 0;
    hd_reg_init(&r, let_go);
    for (i = 0; i < 12; ++i) s[i] = hd_reg_add(&r, &at[i], i == 11 ? HD_KIND_SCREEN : HD_KIND_STATIC, 10, 10);
    for (frame = 0; frame < 100; ++frame) {      /* ten pictures and the screen, 100 bytes each, on a budget of 300 */
        for (i = 0; i < 12; ++i) {
            if (i == 10 && frame > 0) continue;  /* drawn in the first frame only */
            hd_reg_touch(&r, s[i]);
            if (s[i]->tex == NULL) {
                s[i]->tex = (void *)1;
                hd_reg_has_tex(&r, s[i], 100);
                ++loads;
            }
        }
        hd_reg_end_frame(&r);
        hd_evict_idle(&r, 300, HD_KEEP_FRAMES);
    }
    printf("loads %%d released %%d idle %%d", loads, released, s[10]->tex != NULL);
    hd_evict_idle(&r, 0, 0);
    printf(" critical %%d screen %%d\n", r.with_tex, s[11]->tex != NULL);
    return 0;
}
"""


@pytest.mark.skipif(not VCVARS.is_file(), reason="the 32-bit MSVC toolchain is not installed")
def test_a_screen_over_the_budget_is_not_loaded_again_every_frame(tmp_path):
    """The pictures on the screen stay loaded even over the budget (they were released after each frame and loaded
    again in the next); one not drawn lately goes; all but the screen go when the address space is
    nearly used up."""
    text = RENDER.replace("\r\n", "\n")
    code = text[text.index("#define HD_KEEP_FRAMES"):]
    code = code[:code.index("\n}\n") + 3]
    source, exe = tmp_path / "budget.c", tmp_path / "budget.exe"
    source.write_text(BUDGET_HARNESS % code, encoding="utf-8")
    build = subprocess.run(f'call "{VCVARS}" >nul && cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /W3 /I "{HD}" /Fo"{tmp_path}\\\\" "{source}" /Fe"{exe}"',
                           shell=True, capture_output=True, text=True, cwd=tmp_path, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert run.stdout.strip() == "loads 12 released 1 idle 0 critical 1 screen 1"


def test_the_frames_end_uses_the_budget_that_keeps_the_screen():
    end = RENDER.replace("\r\n", "\n").split("static void hd_frame_end(void) {", 1)[1].split("\n}\n", 1)[0]
    assert end.index("hd_reg_end_frame(&hd_reg);") < end.index("hd_evict_idle(&hd_reg,")
    assert "critical ? 0 : HD_KEEP_FRAMES" in end and "hd_reg_evict(" not in end


# ---- the wiring -----------------------------------------------------------------------------------------------------

def test_the_filter_hands_hd_the_frame_and_hd_presents_it():
    assert SHARP.index('#include "hd_render_vf1.h"') < SHARP.index("static int __cdecl sp_update_texture(")
    update = SHARP.split("static int __cdecl sp_update_texture(", 1)[1].split("\n}\n", 1)[0]
    assert update.index("hd_take_frame(pixels, pitch)") < update.index("sp_upload(pixels, pitch)")
    present = SHARP.split("static void __cdecl sp_render_present(", 1)[1].split("\n}\n", 1)[0]
    assert present.index("if (hd_present())") < present.index("ok = sp_draw();")
    settings = SHARP.split("static void sp_read_settings(void) {", 1)[1].split("\n}\n", 1)[0]
    assert settings.index("hd_read_settings(path);") < settings.index('L"settings.ini"')
    start = SHARP.split("int __cdecl VF1SharpPicture_StartHD(void) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (!g_installed)" in start and "hd_start(module, sdl);" in start


def test_vf1fun_starts_hd_after_every_other_companion():
    startup = FUN.split('LoadFixCompanion(L"vf1sharp.dll", "VF1SharpPicture_Startup");', 1)[1]
    startup = startup.split("\n}\n", 1)[0].replace("\r\n", "\n")
    assert startup.index("LoadTranslationsCompanion();") < startup.index('"VF1SharpPicture_StartHD"')
    assert startup.rstrip().endswith("if (startHd) startHd();\n    }")      # the very last thing it starts


def test_hd_follows_skin_tones_blit_hook():
    chain = SKIN.split("void *__cdecl VF1Skin_ChainBlit(", 1)[1].split("\n}\n", 1)[0]
    assert "VF1Skin_Status.installed" in chain
    assert "InterlockedExchangePointer(&EntryNext[E_BLIT], handler)" in chain
    # a kept row comes with its sheet, height and index: HD makes its HD art from the sheet's (hd_derive_row)
    assert "if (HdRowKept) HdRowKept(made, from, cellHeight, row);" in SKIN
    assert "if (HdRowFreed) HdRowFreed(oldest->surface);" in SKIN
    start = RENDER.split("static void hd_start(HMODULE module, HMODULE sdl) {", 1)[1]
    assert "chain((void *)hd_ex, hd_row_kept, hd_row_freed)" in start
    assert "chain((void *)hd_ex_orig, NULL, NULL);" in start         # undone when the other sites cannot be written


def test_every_graphic_is_drawn_in_hd():
    """The owner, 2026-12-11: "upscale every graphic ... no skips".  Beyond the game's own pictures: the light spots
    (a copy of the screen, then the alpha copy 0x40B6D0), Skin Tones' toned rows (their HD art made once from the
    sheet's) and Render Unicode with In-Game Fonts' letters (its sheets' packaged art; the pages Windows draws, drawn
    again K times the size)."""
    drawn_from = RENDER.split("static hd_surf *hd_drawn_from(", 1)[1].split("\n}\n", 1)[0]
    assert "(src->kind == HD_KIND_SCREEN && target->kind == HD_KIND_SCREEN)" in drawn_from
    amask = RENDER.split("static void __fastcall hd_amask(", 1)[1].split("\n}\n", 1)[0]
    assert "c->blend = HD_BLEND_ALPHA;" in amask and "hd_amask_orig(impl, edx, src, x, y, rect);" in amask
    assert "blend == HD_BLEND_ALPHA ? D3DCOLORWRITEENABLE_ALPHA : 0xF" in RENDER
    derive = RENDER.split("static IDirect3DTexture9 *hd_derive_row(", 1)[1].split("\n}\n", 1)[0]
    assert "hd_art_draw(&c, sheet, k, hd_ps_derive);" in derive
    assert "ps_derive" in (HD / "hd_vf1_shaders.hlsl").read_text(encoding="utf-8")
    assert "/E ps_derive" in (ROOT / "native" / "build_sharp.bat").read_text(encoding="utf-8")
    text = (ROOT / "native" / "vf1text" / "vf1text.cpp").read_text(encoding="utf-8")
    inc = lambda name: (ROOT / "native" / "vf1text" / name).read_text(encoding="utf-8")
    assert '#include "hd_text.inc"' in text and "HdNewPage(page);" in text and "HdTint(white, s, colour);" in text
    assert "HdPutLetter(f, e, use, count, drawn, rows, w);" in inc("glyph_gdi.inc")
    assert "HdPutColour(f, e, face, text, units, rows, w);" in inc("glyph_color.inc")
    assert "HdSheet(f->shipped.white, path);" in inc("glyph_file.inc")
    for name in ("HdScale", "HdPage", "HdPageChanged", "HdTint", "HdSheet"):
        assert f'"VF1SharpPicture_{name}"' in inc("hd_text.inc"), name
        assert f"VF1SharpPicture_{name}(" in SHARP, name


def test_the_release_ships_the_install_step_and_the_art(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import package_release
    package = (ROOT / "tools" / "package_release.py").read_text(encoding="utf-8")
    assert 'files["package_hd_art.py"] = (ROOT / "src" / "package_hd_art.py").read_bytes()' in package
    _art(tmp_path / "2x", [("Images/map.png", b"stock map", b"art")])
    shipped = package_release.hd_art_files(tmp_path)
    assert sorted(shipped) == ["hd_art/2x/listing.json", "hd_art/2x/p0.png"]
    (tmp_path / "2x" / "p0.png").unlink()
    with pytest.raises(SystemExit):
        package_release.hd_art_files(tmp_path)
    # where the patcher looks for it in the download: hd_art/<k>x beside its modules
    assert vp.HD_ART_FOLDERS[0] == Path(vp.__file__).resolve().parent / "hd_art"


def test_the_screen_made_before_hd_starts_is_found_by_its_pixels():
    target = RENDER.split("static hd_surf *hd_target(", 1)[1].split("\n}\n", 1)[0]
    assert "hd_screen == NULL && hd_frame_pixels != NULL && HD_S_PIXELS(surface) == hd_frame_pixels" in target
    assert "s->kind = HD_KIND_SCREEN;" in target


# ---- what ships -------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built_dll(tmp_path_factory) -> Path:
    if not VCVARS.is_file():
        pytest.skip("the 32-bit MSVC toolchain is not installed")
    out = tmp_path_factory.mktemp("vf1sharp_hd")
    run = subprocess.run(["cmd", "/c", str(ROOT / "native" / "build_sharp.bat")], capture_output=True, text=True,
                         env={**os.environ, "VF1_BUILD_DIR": str(out)}, timeout=900)
    assert run.returncode == 0, run.stdout + run.stderr
    return out / "vf1sharp.dll"


def test_no_debug_code_ships_and_the_log_does(built_dll):
    shipped = built_dll.read_bytes()
    for text in DEBUG_STRINGS:
        assert text.encode("ascii") not in shipped and text.encode("utf-16-le") not in shipped, text
    assert b"HD Graphics Log.txt" in shipped
    assert b"cannot be cut into tiles" in shipped and b"is drawn from %d x %d tiles" in shipped


def test_the_exports(built_dll):
    pefile = pytest.importorskip("pefile")
    names = {s.name.decode() for s in pefile.PE(str(built_dll)).DIRECTORY_ENTRY_EXPORT.symbols if s.name}
    assert {"VF1SharpPicture_Startup", "VF1SharpPicture_StartHD", "VF1SharpPicture_Rect"} <= names
    assert {"VF1SharpPicture_HdScale", "VF1SharpPicture_HdPage", "VF1SharpPicture_HdPageChanged",
            "VF1SharpPicture_HdTint", "VF1SharpPicture_HdSheet"} <= names
    assert not any(n.startswith(("VvfpHd", "VF1SharpPicture_Test")) for n in names)


# ---- the patcher --------------------------------------------------------------------------------------------------------

def test_hdscale_is_written_only_when_on():
    off = vp.sharp_picture_ini("ai-4k", "bars", 50)
    assert vp.sharp_picture_ini("ai-4k", "bars", 50, 0) == off and b"HDScale" not in off
    for hd in (2, 4):
        text = vp.sharp_picture_ini("ai-4k", "bars", 50, hd)
        assert text == off + f"HDScale={hd}\r\n".encode("ascii")
        assert vp.sharp_picture_hd(text) == hd
    assert vp.sharp_picture_hd(None) == 0 and vp.sharp_picture_hd(b"[Sharp Picture]\r\nHDScale=3\r\n") == 0
    assert vp.SHARP_PICTURE_HD_DEFAULT == 0 and vp.SHARP_PICTURE_HD_OWNERS_DEFAULT == 4


def test_the_choice_or_the_folders_own(tmp_path):
    old = vp.sharp_picture_ini("ai-4k", "bars", 50, 2)
    assert vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=None), old) == 2
    assert vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=4), old) == 4
    assert vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=0), old) == 0
    with pytest.raises(vp.PatchError):
        vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=3), old)
    args = vp.build_parser().parse_args(["apply", "--output-dir", "x", "--sharp-picture-hd", "4"])
    assert args.sharp_picture_hd == 4
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x"]).sharp_picture_hd is None


def _art(folder: Path, pictures: list[tuple[str, bytes, bytes]]) -> None:
    """A tiny 2x art folder: (listing key, the file the art was made from, the art PNG's bytes)."""
    folder.mkdir(parents=True)
    listing = []
    for i, (key, original, png) in enumerate(pictures):
        (folder / f"p{i}.png").write_bytes(png)
        listing.append({"source": key, "file": f"p{i}.png", "kind": "whole", "scale": 2, "logical_w": 1,
                        "logical_h": 1, "texture_w": 2, "texture_h": 2,
                        "source_sha256": hashlib.sha256(original).hexdigest(),
                        "png_sha256": hashlib.sha256(png).hexdigest()})
    (folder / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf1",
                                                     "scale": 2, "pictures": listing}), encoding="utf-8")


def test_the_art_is_installed_for_the_files_the_build_has(tmp_path, monkeypatch):
    """Custom Map/Game Images puts the patcher's picture in Images in place of the game's: the art installed is the
    one made from the file the modded folder holds there, never both (one name, one picture)."""
    stock, custom = b"stock map", b"custom map"
    _art(tmp_path / "art" / "2x", [("Images/map.png", stock, b"art of the stock map"),
                                   ("vf1fp/CustomImages/map.png", custom, b"art of the custom map"),
                                   ("vf1fp/UnicodeText/SegoeUi33.png", b"letters", b"art of the letters")])
    monkeypatch.setattr(vp, "HD_ART_FOLDERS", (tmp_path / "art",))
    out = tmp_path / "out"
    (out / "Images").mkdir(parents=True)
    (out / vp.PATCHER_FOLDER).mkdir()
    for content, expected in ((stock, b"art of the stock map"), (custom, b"art of the custom map")):
        (out / "Images" / "map.png").write_bytes(content)
        result = vp.install_hd_art(out, 2)
        assert (result["scale"], result["pictures"], result["damaged"], result["no_art"]) == (2, 1, [], False)
        index = (out / vp.HD_ART_REL / "2x" / "index.txt").read_text(encoding="ascii").splitlines()
        assert [line.split("\t")[1] for line in index if line.startswith("P\t")] == ["map.png"]
        file = next(line.split("\t")[2] for line in index if line.startswith("P\t"))
        assert (out / vp.HD_ART_REL / "2x" / file).read_bytes() == expected
    # Render Unicode with In-Game Fonts' letter sheet (installed by its setting into the patcher folder): its art too,
    # as "vf1text/<name>" beside the game's own sheet of the same name (vf1text.dll asks for it by that name)
    (out / "Images" / "SegoeUi33.png").write_bytes(b"game font")
    (out / vp.HD_ART_TEXT_REL).mkdir(parents=True)
    (out / vp.HD_ART_TEXT_REL / "SegoeUi33.png").write_bytes(b"letters")
    _art(tmp_path / "art2" / "2x", [("Images/SegoeUi33.png", b"game font", b"art of the game font"),
                                    ("vf1fp/UnicodeText/SegoeUi33.png", b"letters", b"art of the letters")])
    monkeypatch.setattr(vp, "HD_ART_FOLDERS", (tmp_path / "art2",))
    result = vp.install_hd_art(out, 2)
    assert (result["pictures"], result["left_out"], result["damaged"]) == (2, [], [])
    index = (out / vp.HD_ART_REL / "2x" / "index.txt").read_text(encoding="ascii").splitlines()
    files = {line.split("\t")[1]: line.split("\t")[2] for line in index if line.startswith("P\t")}
    assert sorted(files) == ["segoeui33.png", "vf1text/segoeui33.png"]
    assert (out / vp.HD_ART_REL / "2x" / files["segoeui33.png"]).read_bytes() == b"art of the game font"
    assert (out / vp.HD_ART_REL / "2x" / files["vf1text/segoeui33.png"]).read_bytes() == b"art of the letters"
    monkeypatch.setattr(vp, "HD_ART_FOLDERS", (tmp_path / "art",))
    # another scale, or Disabled: the folders go; HD on without art for its scale: none installed, said so
    assert vp.install_hd_art(out, 0) == {"scale": 0, "pictures": 0, "left_out": [], "damaged": [], "no_art": False}
    assert not (out / vp.HD_ART_REL).exists()
    vp.install_hd_art(out, 2)
    assert vp.install_hd_art(out, 4)["no_art"] is True and not (out / vp.HD_ART_REL).exists()


def test_the_upscaling_tab_row_and_presets(tmp_path):
    settings = tmp_path / "settings.json"
    assert gui.load_picture_hd(settings) == 0                             # Disabled by default
    gui.save_picture_hd(4, settings)
    assert gui.load_picture_hd(settings) == 4
    assert json.loads(settings.read_text(encoding="utf-8"))[gui.PICTURE_HD_SETTING_KEY] == {"vf1": 4}
    gui.save_picture_hd(3, settings)
    assert gui.load_picture_hd(settings) == 0
    assert gui.PICTURE_HD_CHOICES == ((0, "Disabled"), (2, "2x HD Graphics"), (4, "4x HD Graphics"))
    assert "**Needs Fix Vanilla Game Bugs**" in gui.PICTURE_HD_HELP
    # HD on ships the filter's DLL even with the filter's switch off (as Stretch to Screen does)
    assert gui.upscaling_companion_needed(False, "off", 2) and gui.upscaling_companion_needed(False, "off", 4)
    assert not gui.upscaling_companion_needed(False, "off", 0)
    source = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    defaults = source.split("    def select_default_settings(self) -> None:", 1)[1].split("\n    def ", 1)[0]
    owners = source.split("    def select_owners_defaults(self) -> None:", 1)[1].split("\n    def ", 1)[0]
    assert "self._set_picture_hd(patcher.SHARP_PICTURE_HD_DEFAULT)" in defaults
    assert "self._set_picture_hd(patcher.SHARP_PICTURE_HD_OWNERS_DEFAULT)" in owners
    assert "sharp_picture_hd=self.picture_hd()," in source
    tab = source.split("    def _build_picture_tab(self, tab: ttk.Frame) -> None:", 1)[1].split("\n    def ", 1)[0]
    assert "self._build_picture_hd(self.upscaling_hd_frame)" in tab


# ---- the owner's pictures of 2026-12-28 --------------------------------------------------------------------------

def test_a_toned_row_is_never_made_from_a_sheet_that_was_released():
    """Black boxes, or no body, where the people are: a sheet released for the memory budget keeps its scale (tex_k),
    so only its texture says it is loaded; a toned row made without it was empty, and kept."""
    body = RENDER[RENDER.index("static IDirect3DTexture9 *hd_derive_row("):]
    body = body[:body.index("\n}\n")]
    wait = body.index("if ((sheet->tex == NULL || !HD_ART_LOADED(sheet)) && !hd_source_ready(sheet)) return NULL;")
    still = body.index("if (sheet->tex == NULL || !HD_ART_LOADED(sheet) || sheet->tex_k != k) return NULL;")
    assert wait < still < body.index("hd_upload_rows(") < body.index("hd_art_draw(")


def test_an_enlarged_picture_is_filtered_inside_its_own_box_and_by_its_alpha():
    """Thin lines through panels and gray outlines around icons: the card's own LINEAR filter also took the texels
    beside the drawn part, and the (often black or white) color under clear pixels."""
    draw = RENDER[RENDER.index("static void hd_draw_cmd("):]
    draw = draw[:draw.index("\n}\n")]
    soft = draw[draw.index("if (filter == D3DTEXF_LINEAR) {"):]
    assert "s->tex_w, s->tex_h, D3DTEXF_POINT);" in soft[:soft.index("break;")]
    source = SHADERS.read_text(encoding="utf-8")
    fn = source[source.index("hd_soft"):]
    assert "clamp(" in fn and ".a" in fn
    names = ("ps_soft_tex", "ps_soft_sdl", "ps_soft_ex", "ps_soft_tint")
    bat = BUILD_BAT.read_text(encoding="utf-8")
    for name in names:
        assert re.search(r"float4 %s\(" % name, source), name
        assert name in bat and f"g_hd_{name}, &hd_{name})" in RENDER and f"SP_RELEASE(hd_{name});" in RENDER, name


def test_the_card_is_asked_its_largest_picture_before_the_art_is_opened():
    """Two of the game's fonts (SegoeUiBold24, SegoeUi33) stayed at their original art: "a tile is bigger than the card
    takes ... this graphics card's largest picture: 2048", said before the card had been asked."""
    assert RENDER.index("if (hd_scale > 1) hd_ask_max_tex();") < RENDER.index("!hd_art_open(hd_scale)")


def test_a_big_picture_needs_no_single_large_piece_of_memory():
    """People who were only a head: the sheet of bodies is 50 MB, and the game (2 GB of addresses, HD art and toned
    people in it) had no free piece that long, so the dynamic texture could not be written and nothing was drawn."""
    body = RENDER[RENDER.index("static IDirect3DTexture9 *hd_upload_bands("):]
    body = body[:body.index("\n}\n")]
    assert "hd_art_create(w, h, made)" in body and "hd_art_fill(t, w, made, pixels, pitch, y, n)" in body
    assert "D3DUSAGE_DYNAMIC" not in body and "hd_upload_pixels" not in body
    assert body.index("IDirect3DTexture9_Release(t);") < body.rindex("return t;")
    pick = RENDER[RENDER.index("static IDirect3DTexture9 *hd_upload_picture("):]
    pick = pick[:pick.index("\n}\n")]
    assert "big ? hd_upload_bands(s->surface) : hd_upload_pixels(s->surface)" in pick
    assert "if (t == NULL) t = big ?" in pick and "hd_log(" in pick, "the other way next, and never silent"
    ready = RENDER[RENDER.index("static int hd_source_ready(hd_surf *s) {"):]
    ready = ready[:ready.index("\n}\n")]
    assert "hd_upload_picture(s)" in ready and "hd_upload_pixels(" not in ready


def test_the_question_before_a_patch_says_how_much_memory_the_game_needs():
    plenty = gui.memory_text(4, (31.4, 9.0))
    assert "with 4x HD Graphics: about %s GB, and up to about %s GB" % (gui.MEMORY_USE_GB[4], gui.MEMORY_MOST_GB[4]) in plenty
    assert "This PC has 31.4 GB, and 9.0 GB is free now." in plenty and "Closing the game frees it all." in plenty
    assert "may not be enough" not in plenty
    assert "set HD Graphics to Disabled" in gui.memory_text(2, (8.0, 1.2))
    off = gui.memory_text(0, (4.0, 0.7))
    assert "with HD Graphics off: about %s GB" % gui.MEMORY_USE_GB[0] in off
    assert "Close other programs" in off and "Upscaling" not in off
    assert "This PC has" not in gui.memory_text(0, None)                   # Windows did not say
    if sys.platform == "win32":
        total, free = gui.pc_memory_gb()
        assert 0 < free < total
    else:
        assert gui.pc_memory_gb() is None
    source = Path(gui.__file__).read_text(encoding="utf-8")
    assert "memory_text(self.picture_hd(), pc_memory_gb())" in source.split("def start_apply", 1)[1].split("\n    def ", 1)[0]
