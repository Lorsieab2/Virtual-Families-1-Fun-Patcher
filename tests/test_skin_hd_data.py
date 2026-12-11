"""Skin Tones in HD Upscaled Art: the per-sheet skin data for the picture kit's GPU skin-tone path
(patcher/vf1_skin_hd_data.py; the format fixed with the Fish and Plant Tycoon Fix Patcher, 2026-12-10).

  * The toned colours are vf1skin.dll's, exactly: the built DLL, run in emulation on the vanilla executable (as
    tests/test_skin_tone_draw.py runs it), draws a man in the house, a woman in an action pose and a portrait in all ten
    tones, and every pixel of every row it recolours is vf1_skin_hd_data.tone_row's (skin, pulled mouths and the lips
    outside the mask alike), to the bit.
  * The numbers are skin_tables.h's, double for double.
  * Every file: its name, its PNG format and size, the mask's share against vf1_skin_art.share, "cw ch".
  * Every sheet, tone and cell: the LUT at lum(source) is the toned colour of every source skin colour of the cell,
    except at the counted collisions (two pairs at one luminance toning differently: the most frequent wins), pinned.

Needs, or the test skips: VF1_VANILLA_DIR, a copy of the vanilla game (only read); for the DLL comparison the Visual
Studio 18 32-bit toolchain (native/build_skin.bat).
"""
from __future__ import annotations

import hashlib
import os
import re
import struct
import subprocess
from pathlib import Path

import pytest

import vf1_picture_image as pi
import vf1_skin_art as art
import vf1_skin_hd_data as H

ROOT = Path(__file__).resolve().parents[1]
TOOLCHAIN = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
HEAD, BODY = 7, 12
DRAWN = ("male_heads00.png", "male_heads10.png", "male_bodies00.png", "male_actions00.png", "male_sit00.png",
         "female_heads00.png", "female_heads10.png", "female_bodies00.png", "female_actions00.png", "female_sit00.png",
         "bigheads00.png", "bigheads10.png", "highrez_bodies_final2.png", "carrying.png")
# Measured 2026-12-10 on the vanilla sheets and the shipped masks (every sheet, tone and cell): LUT entries where two
# exact pairs at one luminance tone differently.  The LUT cannot hold both; the most frequent pixel's colour is kept.
COLLISIONS = 2_818_129
# Rows whose LUT pairs are re-derived from tone_row (every person of the row, every tone).
LINK_ROWS = (0, 7, 12, 49)


def _png_header(data: bytes):
    assert data[:8] == pi.PNG_MAGIC and data[12:16] == b"IHDR"
    return struct.unpack(">IIBBBBB", data[16:29])


@pytest.fixture(scope="module")
def images(vanilla_dir) -> Path:
    return vanilla_dir / "Images"


class Sheets:
    """name -> vf1_skin_hd_data.Sheet, read when asked, the last one kept (a body sheet is 53 MB: never all at once)."""

    def __init__(self, images: Path) -> None:
        self.images, self.info, self.last = images, art.mask_info(), None

    def __iter__(self):
        return iter(self.info)

    def __getitem__(self, name: str):
        if self.last is None or self.last.name != name:
            self.last = None
            self.last = H.read_sheet(self.images, name, self.info[name])
            assert self.last is not None, name
        return self.last

    def items(self):
        for name in self.info:
            yield name, self[name]


@pytest.fixture
def sheets(images):
    return Sheets(images)


class Checks:
    """on_cell: each cell's pairs against its LUT row, as the module hands them over."""

    def __init__(self) -> None:
        self.collisions = 0
        self.pairs_checked = 0
        self.pixels_checked = 0
        self.pixels_off = 0            # pixels whose colour the LUT does not give (all at collisions)
        self.worst_off = 0             # the largest channel difference there
        self.bad: list = []
        self.rows: dict = {}           # (sheet, tone): sha256 of the LUT rows, in cell order
        self.cells: dict = {}          # (sheet, tone): cells seen
        self.linked: dict = {}         # (sheet, tone, cell): pairs, for LINK_ROWS

    def __call__(self, sheet, tone, cell, pairs, lut) -> None:
        by_lum: dict[int, dict] = {}
        for (src, toned), n in pairs.items():
            assert n > 0
            by_lum.setdefault(H.luminance(src), {})[(src, toned)] = n
        for lum, found in by_lum.items():
            colliding = len({t for _s, t in found}) > 1
            self.collisions += colliding
            best = max(found.values())
            winners = {t for (_s, t), n in found.items() if n == best}
            if lut[lum] not in winners:
                self.bad.append((sheet, tone, cell, lum, "not the most frequent"))
            for (src, toned), n in found.items():
                self.pairs_checked += 1
                self.pixels_checked += n
                if lut[lum] != toned:
                    if not colliding:
                        self.bad.append((sheet, tone, cell, lum, src, toned, lut[lum]))
                    self.pixels_off += n
                    self.worst_off = max(self.worst_off, max(abs((toned >> s & 0xFF) - (lut[lum] >> s & 0xFF))
                                                             for s in (0, 8, 16)))
        if not pairs:
            assert lut == [v | v << 8 | v << 16 for v in range(256)]
        key = (sheet, tone)
        h = self.rows.setdefault(key, hashlib.sha256())
        h.update(b"".join(bytes((c & 0xFF, c >> 8 & 0xFF, c >> 16, 255)) for c in lut))
        self.cells[key] = self.cells.get(key, -1) + 1
        assert self.cells[key] == cell                # every cell once, in order
        columns = art.COLUMNS[sheet]
        if cell // columns in LINK_ROWS:
            self.linked[(sheet, tone, cell)] = dict(pairs)


@pytest.fixture(scope="module")
def built_data(images):
    checks, report = Checks(), H.Report()
    files = H.hd_skin_data(images, report, on_cell=checks)
    print(f"\nHD skin data: {len(report.sheets)} sheets, {len(files)} files, {sum(map(len, files.values()))} bytes, "
          f"{report.seconds:.1f} s; collisions {report.collisions}; {checks.pixels_off} of {checks.pixels_checked} "
          f"pixel-tones not exact (worst channel {checks.worst_off}); pulled {report.pulled}, lips outside the mask "
          f"{report.lips_outside}")
    return files, report, checks


# ------------------------------------------------------------------------------------------------ the numbers
def test_the_numbers_are_skin_tables_h():
    """Every constant and table vf1skin.dll is built with, double for double."""
    text = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")

    def block(name):
        body = text[text.index(name):]
        body = body[body.index("{") + 1:body.index("};")]
        return [float(v) for v in re.findall(r"-?\d+\.\d+(?:e-?\d+)?|-?\d+", body)]
    assert block("SkinLinear[256]") == list(H.LINEAR)
    assert block("SkinEncode[255]") == list(H.ENCODE)
    for name, m in (("SkinToLms", H.TO_LMS), ("SkinToLab", H.TO_LAB), ("SkinLabToLms", H.LAB_TO_LMS),
                    ("SkinLmsToLinear", H.LMS_TO_LINEAR)):
        assert block(name + "[3][3]") == [v for row in m for v in row], name
    for k, t in H.SKIN_TONES.items():
        line = next(x for x in text.splitlines() if x.startswith(f'    {{ "{t.name}",'))
        values = [float(v) for v in line.split('",', 1)[1].strip(" },").split(",")]
        assert values == [t.L, t.chroma, t.cos_hue, t.sin_hue, t.lit_keep, t.lit_cap, t.hue, t.tint, t.tint_chroma,
                          t.tint_turn, t.mean_above], t.name
    scalars = dict(re.findall(r"(Skin\w+) = (-?[\d.]+)", text))
    for name, value in (("SkinFloor", H.FLOOR), ("SkinCeil", H.CEIL), ("SkinGive", H.GIVE),
                        ("SkinShading", H.SHADING), ("SkinChromaFloor", H.CHROMA_FLOOR),
                        ("SkinShadowChroma", H.SHADOW_CHROMA), ("SkinSheenMax", H.SHEEN_MAX),
                        ("SkinSheenPower", H.SHEEN_POWER), ("SkinSheenChroma", H.SHEEN_CHROMA),
                        ("SkinShadowShading", H.SHADOW_SHADING), ("SkinShadowFloor", H.SHADOW_FLOOR),
                        ("SkinFeatureGive", H.FEATURE_GIVE), ("SkinAnchorSteps", H.ANCHOR_STEPS),
                        ("SkinFrameFull", H.FRAME_FULL), ("SkinSolidShare", H.SOLID_SHARE)):
        assert float(scalars[name]) == value, name
    assert "#define SKIN_TONE_COUNT 10" in text and H.TONES == tuple(range(1, 11))
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert "COLOUR_BITS = 17, COLOUR_SLOTS = 1 << COLOUR_BITS, COLOUR_MOST = COLOUR_SLOTS / 4 * 3" in cpp
    assert H.COLOUR_MOST == (1 << 17) // 4 * 3


# ------------------------------------------------------------------------------------------------ the DLL itself
@pytest.fixture(scope="module")
def built_dll(tmp_path_factory) -> Path:
    if not TOOLCHAIN.is_file():
        pytest.skip("needs the Visual Studio 18 32-bit toolchain")
    pytest.importorskip("unicorn")
    out = tmp_path_factory.mktemp("skin_hd_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_skin.bat")], capture_output=True, text=True,
                       env=dict(os.environ, VF1_BUILD_DIR=str(out)))
    assert (out / "vf1skin.dll").is_file(), r.stdout + r.stderr
    return out / "vf1skin.dll"


def test_every_toned_pixel_is_the_dlls_own(vanilla_dir, built_dll):
    """The built vf1skin.dll, in emulation: a man in the house (head and body), a woman in an action pose and a
    portrait (big head, big body), in all ten tones.  Every row it makes is the game's row with tone_row's colours,
    every byte (skin, pulled mouths, the lips outside the mask; alpha and all else the game's own)."""
    import skin_emu
    decoded = {}

    def pixels(name):
        if name not in decoded:
            decoded[name] = pi.decode_png((vanilla_dir / "Images" / name).read_bytes())
        im = decoded[name]
        return im.width, im.height, bytes(im.data)
    rows = pixels_compared = lips = 0
    seen = set()
    for female, pose, draw in ((False, 0, "house"), (True, 46, "house"), (False, 0, "portrait")):
        decoded.clear()                 # each draw's two sheets only (memory)
        held = {}
        emu = None
        emu = skin_emu.SkinEmu(vanilla_dir, built_dll, pixels=pixels, wanted=DRAWN + ("peep_shadow1.png",))
        emu.villager(female=female, age=600, head=HEAD, body=BODY, pose=pose)
        emu.name(0, "Pat")
        drawn = emu.draw_house if draw == "house" else emu.draw_portrait
        stock = drawn()
        assert emu.install() == 1
        for tone in H.TONES:
            assert emu.set_tone(0, tone) == 1
            toned = drawn()
            assert len(toned) == len(stock)
            made = 0
            for was, now in zip(stock, toned):
                if now["surface"] not in emu.made:
                    continue
                made += 1
                if was["file"] not in held:
                    held[was["file"]] = H.read_sheet(vanilla_dir / "Images", was["file"],
                                                     art.mask_info()[was["file"]])
                s = held[was["file"]]
                w, h, data = emu.surface_pixels(now["surface"])
                assert (w, h) == (s.width, s.ch)
                row = was["rect"][1] // h
                want = bytearray(s.data[4 * row * h * w:4 * (row + 1) * h * w])
                changes = H.tone_row(s, row, tone)
                for i, c in changes.items():
                    j = i - row * h * w
                    want[4 * j:4 * j + 3] = bytes((c & 0xFF, c >> 8 & 0xFF, c >> 16))
                    lips += not s.shares[i]
                if bytes(want) != data:
                    off = [(k // 4, data[k], want[k]) for k in range(len(data)) if data[k] != want[k]]
                    pytest.fail(f"{was['file']} row {row} tone {tone}: {len(off)} bytes differ, e.g. {off[:5]}")
                rows += 1
                pixels_compared += len(changes)
                seen.add(was["file"])
            assert made == 2
    print(f"\nvf1skin.dll vs vf1_skin_hd_data: {rows} rows, {pixels_compared} changed pixels ({lips} lips outside the "
          f"mask), every byte equal; sheets {sorted(seen)}")
    assert rows == 60 and len(seen) == 6


# ------------------------------------------------------------------------------------------------ the files
def test_every_file_is_named_and_made_as_agreed(built_data, sheets):
    files, report, _checks = built_data
    assert H.SUBFOLDER == "Upscaled Art"
    names = set()
    for name in sheets:
        stem = Path(name).stem
        names |= {f"hd_mask_{stem}.png", f"hd_cells_{stem}.txt"} | {f"hd_lut_{t:02d}_{stem}.png" for t in H.TONES}
    assert set(files) == names and len(files) == 14 * 12
    assert sorted(report.sheets) == sorted(sheets)
    for name, s in sheets.items():
        stem = Path(name).stem
        info = art.mask_info()[name]
        assert (s.cw, s.ch) == (s.width // art.COLUMNS[name], s.height // info["rows"])
        assert files[f"hd_cells_{stem}.txt"] == f"{s.cw} {s.ch}".encode("ascii")
        mask = files[f"hd_mask_{stem}.png"]
        assert _png_header(mask) == (s.width, s.height, 8, 6, 0, 0, 0)
        im = pi.decode_png(mask)
        d = im.data
        assert d[0::4] == d[1::4] == d[2::4] == d[3::4]
        _w, _h, rows = art.read_mask((art.MASKS / name).read_bytes())
        want = bytearray(s.width * s.height)
        for y, values in enumerate(rows):
            for m in re.finditer(rb"[^\x00]+", values):
                for x in range(m.start(), m.end()):
                    want[y * s.width + x] = art.share(values[x], s.data[4 * (y * s.width + x) + 3])
        assert bytes(d[0::4]) == bytes(want) == bytes(s.shares), name
        assert sum(1 for v in want if v) <= info["skin_pixels"]
        for tone in H.TONES:
            lut = files[f"hd_lut_{tone:02d}_{stem}.png"]
            assert _png_header(lut) == (256, art.COLUMNS[name] * info["rows"], 8, 6, 0, 0, 0)


def test_every_lut_gives_the_dlls_colour(built_data, sheets):
    """Every sheet, tone and cell: the LUT at lum(source) is the toned colour of each source skin colour of the cell,
    except at the counted collisions; the PNGs hold exactly the rows checked."""
    files, report, checks = built_data
    assert not checks.bad, checks.bad[:10]
    for name in sheets:
        cells = art.COLUMNS[name] * art.mask_info()[name]["rows"]
        for tone in H.TONES:
            assert checks.cells[(name, tone)] == cells - 1
            im = pi.decode_png(files[f"hd_lut_{tone:02d}_{Path(name).stem}.png"])
            assert hashlib.sha256(bytes(im.data)).digest() == checks.rows[(name, tone)].digest(), (name, tone)
    assert checks.collisions == report.collisions == sum(report.collisions_by_sheet.values())
    assert report.rows_refused == 0
    assert report.collisions == COLLISIONS


def test_the_lut_pairs_are_tone_rows_own(built_data, sheets):
    """The pairs each LUT row is made from are tone_row's (the DLL's, test above) colours of the cell's skin pixels:
    LINK_ROWS of every sheet, every tone."""
    _files, _report, checks = built_data
    n = want = 0
    for name, s in sheets.items():
        want += 10 * len([r for r in LINK_ROWS if r < s.rows]) * s.columns
        for row in LINK_ROWS:
            if row >= s.rows:
                continue
            for tone in H.TONES:
                changes = H.tone_row(s, row, tone)
                cells: dict[int, dict] = {}
                for y in range(row * s.ch, (row + 1) * s.ch):
                    for x in s.skin_x[y]:
                        i = y * s.width + x
                        assert s.shares[i] == 255           # the shipped masks are 1-bit: every share whole
                        d = cells.setdefault(row * s.columns + x // s.cw, {})
                        key = (s.rgb(i), changes[i])
                        d[key] = d.get(key, 0) + 1
                for cx in range(s.columns):
                    cell = row * s.columns + cx
                    assert checks.linked[(name, tone, cell)] == cells.get(cell, {}), (name, tone, cell)
                    n += 1
    assert n == want
