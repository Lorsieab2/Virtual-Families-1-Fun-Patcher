"""HD Upscaled Art (picture kit v8, the LDW Ultimate HD Remaster; the owner, 2026-12-10): vf1hdart.dll's hooks and
their order behind Skin Tones, the files a patch run installs or removes, and "Sharp Picture.ini"'s HDCompressed."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
import vf1_patcher as vp  # noqa: E402
import vf1_upscaled_art as hd  # noqa: E402

NATIVE = ROOT / "native"


def text(rel: str) -> str:
    return (NATIVE / rel).read_text(encoding="utf-8")


# ===================================================================== the DLLs' order and hooks
def test_vf1fun_starts_hd_art_after_skin_tones():
    """vf1hdart.dll goes behind vf1skin.dll's blitter hook (it sees the swapped sheet) and after vf1sharp.dll (it draws
    in that DLL's present): vf1fun starts Sharp Picture, then Skin Tones, then HD Upscaled Art."""
    src = text("vf1fun/vf1fun.cpp")
    sharp = src.index('"VF1SharpPicture_Startup"')
    skin = src.index("LoadSkinCompanion();", sharp)
    hdart = src.index('LoadFixCompanion(L"vf1hdart.dll", "VF1HDArt_Startup")')
    assert sharp < skin < hdart


def test_skin_tones_hands_its_blitter_and_rows_to_hd_art():
    skin = text("vf1skin/vf1skin.cpp")
    assert "VF1Skin_ChainBlit(void *handler)" in skin and "VF1Skin_NoteRows(RowNoteFn note)" in skin
    # every toned row is told when made (its sheet, place and tone) and before it is freed
    assert "RowNote(made, (void *)from, 0, row * cellHeight, (int)tone)" in skin
    assert re.search(r"if \(RowNote\) RowNote\(oldest->surface, 0, 0, 0, 0\);\s*\n[^\n]*FreeSurface", skin)
    art = text("vf1hdart/vf1hdart.c")
    assert '"VF1Skin_ChainBlit"' in art and '"VF1Skin_NoteRows"' in art
    # a made row's art is the sheet's art toned by the kit (ua_toned); a dropped one is forgotten
    assert "ua_toned(row, sheet, tone, x, y);" in art and "ua_forget(row);" in art


def test_hd_art_hooks_and_notes_every_draw():
    art = text("vf1hdart/vf1hdart.c")
    assert "#define UA_SDL2 1" in art and "ua_size(800, 600)" in art
    for va in ("0x40B350", "0x404C30", "0x402940", "0x403B40"):   # loader, blitter, font tint, fill
        assert va in art, va
    for call in ("ua_loaded(", "ua_drew(", "ua_clip_blit(", "ua_recolored(", "ua_filled(", "ua_forget(",
                 "ua_show(", "ua_fit("):
        assert call in art, call
    assert "UA_DREW_BLEND" in art
    sharp = text("vf1sharp/vf1sharp.c")
    assert "VF1SharpPicture_UseRect" in sharp and "g_shown_rect" in sharp   # the mouse follows UA's fit
    assert '"VF1SharpPicture_UseRect"' in art and "VF1HDArt_Rect" in art


def test_no_debug_and_no_pc_paths_in_the_dll_source():
    art = text("vf1hdart/vf1hdart.c")
    for bad in ("OutputDebugString", "printf(", "C:\\\\", "Users\\\\"):
        assert bad not in art, bad


# ===================================================================== the patch run's files
@pytest.fixture
def bundle(tmp_path):
    """A release-shaped folder: patcher/manifest.json, payload/UpscaledArt with two pictures and Skin Tones' data,
    and build/vf1hdart.dll (a checkout's, not pinned)."""
    manifest = tmp_path / "patcher" / "manifest.json"
    art = tmp_path / "patcher" / "payload" / "UpscaledArt"
    (art / "images").mkdir(parents=True)
    listing = {}
    for key in ("images/a.png", "images/b.png"):
        data = key.encode()
        (art / f"{key}.png").write_bytes(data)
        listing[key] = {"file": f"{key}.png", "png_sha256": hashlib.sha256(data).hexdigest()}
    (art / hd.LISTING).write_text(json.dumps(listing), encoding="utf-8")
    (art / "images" / "hd_mask_x.png").write_bytes(b"mask")
    (art / hd.SKIN_LISTING).write_text(json.dumps({"images/hd_mask_x.png": hashlib.sha256(b"mask").hexdigest()}),
                                       encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / hd.DLL).write_bytes(b"MZ dll")
    return manifest


def test_hd_style_installs_the_dll_the_art_and_skin_data(bundle):
    ini = vp.sharp_picture_ini("upscaled-art", "bars")
    writes, removes = vp.hd_art_payload(ini, bundle, {})
    folder = "Virtual Families 1 Patcher Files/Upscaled Art"
    assert removes == []
    assert set(writes) == {"Virtual Families 1 Patcher Files/vf1hdart.dll", f"{folder}/{hd.LISTING}",
                           f"{folder}/images/a.png.png", f"{folder}/images/b.png.png",
                           f"{folder}/images/hd_mask_x.png", f"{folder}/{hd.SKIN_LISTING}"}
    assert writes[f"{folder}/images/hd_mask_x.png"] == b"mask"


def test_other_styles_and_the_patch_off_remove_them(bundle):
    for ini in (vp.sharp_picture_ini("ai-4k", "bars"), vp.sharp_picture_ini("pixel-sharp", "bars"), None):
        writes, removes = vp.hd_art_payload(ini, bundle, {})
        assert writes == {}
        assert "Virtual Families 1 Patcher Files/vf1hdart.dll" in removes
        assert "Virtual Families 1 Patcher Files/Upscaled Art/images/hd_mask_x.png" in removes
        assert len(removes) == 6


def test_a_changed_art_file_is_refused(bundle):
    (bundle.parent / "payload" / "UpscaledArt" / "images" / "a.png.png").write_bytes(b"other")
    with pytest.raises(vp.PatchError):
        vp.hd_art_payload(vp.sharp_picture_ini("upscaled-art", "bars"), bundle, {})


def test_the_choice_is_logged():
    log: list = []
    vp.log_picture_choice(log, vp.sharp_picture_ini("upscaled-art", "stretch", 50, True))
    assert log[-1]["kind"] == "picture" and log[-1]["style"] == "upscaled-art"
    assert log[-1]["hd_upscaled_art"] is True and log[-1]["hd_compressed"] is True and log[-1]["stretch"] is True
    assert log[-1]["strength"] == 50
    vp.log_picture_choice(log, None)
    assert "off" in log[-1]["note"]


def test_compressed_is_kept_or_set(tmp_path):
    ini = b"[Patches]\r\nSharpPicture=1\r\n"
    on = vp.sharp_picture_ini_payload(Namespace(sharp_picture_style="upscaled-art", sharp_picture_compressed="on"),
                                      {"SharpPicture"}, tmp_path, ini)
    assert vp.read_ini_section(on, "Sharp Picture")["HDCompressed"] == "1"
    off = vp.sharp_picture_ini_payload(Namespace(sharp_picture_style="upscaled-art"), {"SharpPicture"}, tmp_path, ini)
    assert vp.read_ini_section(off, "Sharp Picture")["HDCompressed"] == "0"          # lossless by default


def test_the_upscaler_is_one_swappable_function(tmp_path, monkeypatch):
    """The art's upscaler (the owner, 2026-12-11: another model may replace waifu2x) is one function handed to build;
    the kit's own is put back afterwards."""
    from vf1_picture_image import Image
    monkeypatch.setattr(hd, "sources", lambda game: {"images/a.png": b"x"})
    monkeypatch.setattr(hd, "decode", lambda name, data: Image(1, 1, bytearray(b"\x01\x02\x03\xff")))
    calls = []

    def nearest(images, factor):
        calls.append(factor)
        return {n: Image(i.width * factor, i.height * factor, bytearray(bytes(i.data) * factor * factor))
                for n, i in images.items()}
    stock = hd.kit.waifu2x
    listing = hd.build(tmp_path, tmp_path / "out", upscale=nearest)
    assert calls == [4] and listing["images/a.png"]["upscaled"] == [4, 4]
    assert hd.kit.waifu2x is stock
