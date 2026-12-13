"""src/package_hd_art.py: BC3 copies made from the committed PNGs, and the patch-time install (only pictures whose
game file is the one the art was made from; index.txt for the DLL)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image  # noqa: E402

import package_hd_art  # noqa: E402

try:   # the BC3 encoder's (the build PC has it; CI does not)
    import numpy  # noqa: F401
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PackageHdArtTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.art, self.game, self.dest = base / "art", base / "game", base / "dest"
        (self.game / "Images").mkdir(parents=True)
        self.art.mkdir()
        pictures = []
        for name, size, kind in (("bg.png", 512, "whole"), ("face.png", 16, "whole"), ("gone.png", 16, "whole"),
                                 ("modded.png", 16, "whole")):
            source = f"Images/{name}"
            original = b"original " + name.encode()
            if name != "gone.png":
                (self.game / "Images" / name).write_bytes(b"a mod's picture" if name == "modded.png" else original)
            file = source.replace("/", "__") + ".png"
            Image.frombytes("RGBA", (size * 2, size * 2), os.urandom(size * size * 16)).save(self.art / file)
            pictures.append({"file": file, "source": source, "source_sha256": _sha(original), "scale": 2,
                             "kind": kind, "logical_w": size, "logical_h": size, "texture_w": size * 2,
                             "texture_h": size * 2, "gutter": 0, "cell_w": size, "cell_h": size, "cols": 1, "rows": 1,
                             "png_sha256": _sha((self.art / file).read_bytes())})
        listing = {"format": package_hd_art.FORMAT, "version": 1, "game": "vv1", "scale": 2, "pictures": pictures}
        (self.art / "listing.json").write_text(json.dumps(listing), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    @unittest.skipUnless(HAS_NUMPY, "the BC3 encoder needs numpy")
    def test_bc3_made_once_and_records_its_png(self) -> None:
        self.assertEqual(package_hd_art.make_bc3(self.art)["made"], 1)
        dds = self.art / "bc3" / "Images__bg.png.dds"
        listing = package_hd_art.read_listing(self.art)
        self.assertEqual(package_hd_art.dds_png_sha256(dds), listing["pictures"][0]["png_sha256"])
        self.assertEqual(dds.stat().st_size, 128 + (1024 // 4) ** 2 * 16)
        self.assertEqual(package_hd_art.make_bc3(self.art), {"made": 0, "kept": 1, "worst_mean_error": 0.0})
        shipped = {p.relative_to(self.art).as_posix() for p in package_hd_art.shipped_files(self.art)}
        self.assertEqual(shipped, {"listing.json", "bc3/Images__bg.png.dds", "Images__bg.png.png", "Images__face.png.png",
                                   "Images__gone.png.png", "Images__modded.png.png"})

    @unittest.skipUnless(HAS_NUMPY, "the BC3 encoder needs numpy")
    def test_install_keeps_only_matching_pictures(self) -> None:
        package_hd_art.make_bc3(self.art)
        (self.dest).mkdir()
        (self.dest / "stale.png").write_bytes(b"old")
        result = package_hd_art.install(self.art, self.game, self.dest)
        self.assertEqual(result["pictures"], 2)
        self.assertEqual(sorted(result["left_out"]), ["Images/gone.png", "Images/modded.png"])
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()),
                         ["Images__bg.png.dds", "Images__face.png.png", "index.txt", "listing.json"])
        lines = (self.dest / "index.txt").read_text(encoding="ascii").splitlines()
        fnv = f"{package_hd_art.fnv1a32(b'original bg.png'):08X}"
        self.assertEqual(lines[0].split("\t"), ["P", "bg.png", "Images__bg.png.dds", "0", "512", "512", "1024", "1024",
                                                "512", "512", "1", "1", "0", fnv])
        self.assertEqual(lines[1].split("\t")[:3], ["P", "face.png", "Images__face.png.png"])

    def test_install_without_bc3_uses_the_png_and_refuses_a_changed_png(self) -> None:
        (self.art / "Images__face.png.png").write_bytes(b"not the art")
        result = package_hd_art.install(self.art, self.game, self.dest)
        self.assertIn("Images/face.png", result["left_out"])
        self.assertTrue((self.dest / "Images__bg.png.png").is_file())
        self.assertTrue(any("Images__face.png.png" in m for m in result["damaged"]))


class TooBigTests(unittest.TestCase):
    def test_textures_over_16384_are_named(self) -> None:
        listing = {"pictures": [{"source": "Images/a.png", "texture_w": 16384, "texture_h": 16384},
                                {"source": "Images/body.png", "texture_w": 11900, "texture_h": 18600},
                                {"source": "Images/wide.png", "texture_w": 16388, "texture_h": 8}]}
        self.assertEqual(package_hd_art.too_big(listing), ["Images/body.png: 11900x18600", "Images/wide.png: 16388x8"])

    def test_make_bc3_warns(self) -> None:
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp)
            listing = {"format": package_hd_art.FORMAT, "version": 1, "game": "vf2", "scale": 4, "pictures": [
                {"file": "x.png", "source": "Images/body.png", "kind": "grid", "logical_w": 2975, "logical_h": 4650,
                 "texture_w": 11900, "texture_h": 18600, "png_sha256": "0" * 64}]}
            (art / "listing.json").write_text(json.dumps(listing), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                package_hd_art.make_bc3(art)
            self.assertIn("WARNING", err.getvalue())
            self.assertIn("Images/body.png: 11900x18600 is over 16384 px", err.getvalue())


class TileFileTests(unittest.TestCase):
    """Sheets too big to decode whole in a 32-bit game install as tile files (the VF-sized round trip, read by the
    DLL's own index reader: tests/test_hd_renderer.py)."""

    def test_the_cut_matches_the_renderer(self) -> None:
        stride = 166 * 4 + 4
        boxes = [(i * stride, (i + 1) * stride) for i in range(50)]
        self.assertEqual(package_hd_art.tile_cuts(50 * stride, 8192, boxes)[:2], [0, 12 * stride])   # as the harness
        self.assertEqual(len(package_hd_art.tile_cuts(50 * stride, 8192, boxes)) - 1, 5)
        self.assertEqual(len(package_hd_art.tile_cuts(50 * stride, 2048, boxes)) - 1, 17)
        self.assertEqual(package_hd_art.tile_cuts(50 * stride, 600, boxes), [])
        self.assertEqual(package_hd_art.tile_cuts(50 * stride, 668, boxes, cap=4), [])
        self.assertEqual(package_hd_art.tile_cuts(9000, 8192, [(0, 9000)]), [])

    def test_which_pictures_become_tile_files(self) -> None:
        def entry(kind, w, h):
            return {"kind": kind, "texture_w": w, "texture_h": h}
        self.assertTrue(package_hd_art.needs_tile_files(entry("grid", 1328, 33200)))
        self.assertTrue(package_hd_art.needs_tile_files(entry("glyphs", 14024, 100)))
        self.assertTrue(package_hd_art.needs_tile_files(entry("grid", 6000, 6000)))       # 137 MB of RGBA
        self.assertFalse(package_hd_art.needs_tile_files(entry("grid", 5952, 5000)))
        self.assertFalse(package_hd_art.needs_tile_files(entry("whole", 9000, 9000)))     # never cut: one file

    def test_a_sheet_that_cannot_be_cut_installs_whole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            art, game, dest = base / "art", base / "game", base / "dest"
            (game / "Images").mkdir(parents=True)
            art.mkdir()
            original = b"original big.png"
            (game / "Images" / "big.png").write_bytes(original)
            Image.new("RGBA", (8200, 8), (1, 2, 3, 255)).save(art / "big.png")
            entry = {"file": "big.png", "source": "Images/big.png", "source_sha256": _sha(original), "scale": 4,
                     "kind": "grid", "logical_w": 2050, "logical_h": 2, "texture_w": 8200, "texture_h": 8,
                     "cell_w": 2050, "cell_h": 2, "cols": 1, "rows": 1, "gutter": 0,
                     "png_sha256": _sha((art / "big.png").read_bytes())}   # one cell wider than a tile file
            (art / "listing.json").write_text(json.dumps({"format": package_hd_art.FORMAT, "version": 1,
                                                          "game": "vf1", "scale": 4, "pictures": [entry]}))
            package_hd_art.install(art, game, dest)
            self.assertTrue((dest / "big.png").is_file())
            self.assertEqual((dest / "index.txt").read_text().split("\t")[2], "big.png")


class SplitPictureTests(unittest.TestCase):
    """A picture split for GitHub's file size limit ("parts" + "rgba_sha256" instead of "file" + "png_sha256")."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.art, self.game, self.dest = base / "art", base / "game", base / "dest"
        (self.game / "Images").mkdir(parents=True)
        self.art.mkdir()
        original = b"original map.png"
        (self.game / "Images" / "map.png").write_bytes(original)
        self.whole = Image.frombytes("RGBA", (24, 30), os.urandom(24 * 30 * 4))
        parts, y = [], 0
        for i, height in enumerate((12, 10, 8), 1):
            file = f"Images__map.png.part{i}.png"
            self.whole.crop((0, y, 24, y + height)).save(self.art / file)
            parts.append({"file": file, "y": y, "height": height, "png_sha256": _sha((self.art / file).read_bytes())})
            y += height
        entry = {"source": "Images/map.png", "source_sha256": _sha(original), "scale": 2, "kind": "whole",
                 "logical_w": 12, "logical_h": 15, "texture_w": 24, "texture_h": 30, "gutter": 0,
                 "parts": parts, "rgba_sha256": _sha(self.whole.tobytes())}
        self.listing = {"format": package_hd_art.FORMAT, "version": 1, "game": "vv1", "scale": 2, "pictures": [entry]}
        self._write()

    def _write(self) -> None:
        (self.art / "listing.json").write_text(json.dumps(self.listing), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_three_parts_round_trip(self) -> None:
        result = package_hd_art.install(self.art, self.game, self.dest)
        self.assertEqual((result["pictures"], result["left_out"], result["damaged"]), (1, [], []))
        with Image.open(self.dest / "Images__map.png.png") as im:
            self.assertEqual(im.convert("RGBA").tobytes(), self.whole.tobytes())
        line = (self.dest / "index.txt").read_text(encoding="ascii").splitlines()[0].split("\t")
        self.assertEqual(line[:8], ["P", "map.png", "Images__map.png.png", "0", "12", "15", "24", "30"])
        shipped = {p.relative_to(self.art).as_posix() for p in package_hd_art.shipped_files(self.art)}
        self.assertEqual(shipped, {"listing.json", "Images__map.png.part1.png", "Images__map.png.part2.png",
                                   "Images__map.png.part3.png"})

    def test_a_bad_part_hash_refuses_the_picture(self) -> None:
        self.listing["pictures"][0]["parts"][1]["png_sha256"] = "0" * 64
        self._write()
        result = package_hd_art.install(self.art, self.game, self.dest)
        self.assertEqual((result["pictures"], result["left_out"]), (0, ["Images/map.png"]))
        self.assertIn("Images__map.png.part2.png: damaged part", result["damaged"][0])
        self.assertFalse((self.dest / "Images__map.png.png").exists())
        with self.assertRaisesRegex(ValueError, "damaged part"):
            package_hd_art.stitch_parts(self.art, self.listing["pictures"][0])

    def test_a_wrong_whole_hash_or_size_refuses_the_picture(self) -> None:
        entry = self.listing["pictures"][0]
        entry["rgba_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "rgba_sha256"):
            package_hd_art.stitch_parts(self.art, entry)
        entry["rgba_sha256"], entry["texture_h"] = _sha(self.whole.tobytes()), 32
        with self.assertRaisesRegex(ValueError, "30 rows high, the picture is 32"):
            package_hd_art.stitch_parts(self.art, entry)

    @unittest.skipUnless(HAS_NUMPY, "the BC3 encoder needs numpy")
    def test_a_big_split_picture_gets_its_bc3_from_the_stitched_whole(self) -> None:
        big = Image.frombytes("RGBA", (1024, 1024), os.urandom(1024 * 1024 * 4))
        entry = self.listing["pictures"][0]
        parts, y = [], 0
        for i, height in enumerate((400, 400, 224), 1):
            file = f"Images__map.png.part{i}.png"
            big.crop((0, y, 1024, y + height)).save(self.art / file)
            parts.append({"file": file, "y": y, "height": height, "png_sha256": _sha((self.art / file).read_bytes())})
            y += height
        entry.update(logical_w=512, logical_h=512, texture_w=1024, texture_h=1024, parts=parts,
                     rgba_sha256=_sha(big.tobytes()))
        self._write()
        self.assertEqual(package_hd_art.make_bc3(self.art)["made"], 1)
        self.assertEqual(package_hd_art.dds_png_sha256(self.art / "bc3" / "Images__map.png.dds"), entry["rgba_sha256"])
        self.assertEqual(package_hd_art.make_bc3(self.art)["kept"], 1)
        result = package_hd_art.install(self.art, self.game, self.dest)
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["Images__map.png.dds", "index.txt", "listing.json"])
        self.assertEqual(result["pictures"], 1)


class DerivedPictureTests(unittest.TestCase):
    """A skin tone's copy of a sheet (any picture made from a listed one pixel for pixel at 1x) gets HD art made from
    the sheet's HD art (the owner, 2026-12-11: "make every resized/toned form once and cache it"): a texel whose 1x
    pixel the copy left alone is the HD art's own, byte for byte; a changed one takes the change; made once, cached."""

    K, CELL, COLS, ROWS, G = 2, (4, 3), 2, 2, 2

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.art, self.game, self.dest, self.cache = base / "art", base / "game", base / "dest", base / "cache"
        (self.game / "Images").mkdir(parents=True)
        self.art.mkdir()
        (cw, ch), k, g = self.CELL, self.K, self.G
        lw, lh = cw * self.COLS, ch * self.ROWS
        self.sheet = Image.frombytes("RGBA", (lw, lh), bytes((i * 37 + 11) % 256 if i % 4 != 3 else 255
                                                             for i in range(lw * lh * 4)))
        self.sheet_path = self.game / "Images" / "heads.png"
        self.sheet.save(self.sheet_path)
        self.entry = {"source": "Images/heads.png", "file": "Images__heads.png.png", "scale": k, "kind": "grid",
                      "logical_w": lw, "logical_h": lh, "texture_w": (cw * k + 2 * g) * self.COLS,
                      "texture_h": (ch * k + 2 * g) * self.ROWS, "cell_w": cw, "cell_h": ch, "cols": self.COLS,
                      "rows": self.ROWS, "gutter": g, "source_sha256": _sha(self.sheet_path.read_bytes())}
        # the HD art: the sheet spread, with detail of its own on every texel
        hd = package_hd_art.spread(self.sheet, self.entry, k)
        self.hd = Image.frombytes("RGBA", hd.size, bytes(
            (v + (i * 7) % 9) % 256 if i % 4 != 3 else 255 for i, v in enumerate(hd.tobytes())))
        self.hd.save(self.art / self.entry["file"])
        self.entry["png_sha256"] = _sha((self.art / self.entry["file"]).read_bytes())
        (self.art / "listing.json").write_text(json.dumps({"format": package_hd_art.FORMAT, "version": 1,
                                                            "game": "vv1", "scale": k, "pictures": [self.entry]}))
        # the copy: two pixels toned (cell 0's (1, 1) and cell 3's (2, 0))
        self.toned = self.sheet.copy()
        self.changed = {(1, 1): (60, 40, 30, 255), (cw + 2, ch): (90, 60, 45, 255)}
        for xy, rgba in self.changed.items():
            self.toned.putpixel(xy, rgba)
        self.copy_path = self.game / "Images" / "vvfp_skin_10_heads.png"
        self.toned.save(self.copy_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def install(self) -> dict:
        return package_hd_art.install(self.art, self.game, self.dest, derived={
            "Images/vvfp_skin_10_heads.png": ("Images/heads.png", self.copy_path)}, cache=self.cache)

    def texel_owner(self) -> dict:
        """Each texel -> the 1x pixel it grew from (gutters: the cell's nearest edge pixel)."""
        (cw, ch), k, g = self.CELL, self.K, self.G
        sx, sy = cw * k + 2 * g, ch * k + 2 * g
        out = {}
        for ty in range(self.entry["texture_h"]):
            for tx in range(self.entry["texture_w"]):
                c, r = tx // sx, ty // sy
                ix = min(max((tx % sx - g) // k, 0), cw - 1)
                iy = min(max((ty % sy - g) // k, 0), ch - 1)
                out[(tx, ty)] = (c * cw + ix, r * ch + iy)
        return out

    def test_untouched_texels_are_the_hd_arts_own_and_changed_ones_take_the_change(self) -> None:
        result = self.install()
        self.assertEqual((result["pictures"], result["derived"], result["derived_made"]), (1, 1, 1))
        made = Image.open(self.dest / "Images__vvfp_skin_10_heads.png.png").convert("RGBA")
        self.assertEqual(made.size, self.hd.size)
        owner = self.texel_owner()
        changed = 0
        near_change = {(x + dx, y + dy) for x, y in self.changed for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        for xy, src in owner.items():
            if src not in near_change:
                # outside the change and its edge: the HD art's own, byte for byte
                self.assertEqual(made.getpixel(xy), self.hd.getpixel(xy), xy)
            elif src in self.changed:
                changed += 1
                self.assertNotEqual(made.getpixel(xy), self.hd.getpixel(xy), xy)
                self.assertEqual(made.getpixel(xy)[3], self.hd.getpixel(xy)[3])
                # the changed color plus the HD detail scaled: within the detail's reach of the toned 1x color
                for got, want in zip(made.getpixel(xy)[:3], self.changed[src][:3]):
                    self.assertLessEqual(abs(got - want), 8 * package_hd_art.DERIVE_SCALE[1] + 1)
            else:
                self.assertEqual(made.getpixel(xy)[3], self.hd.getpixel(xy)[3])
        self.assertEqual(changed, 2 * self.K * self.K + self.G * self.K)   # the second sits on its cell's top edge
        index = (self.dest / "index.txt").read_text(encoding="ascii").splitlines()
        line = next(l.split("\t") for l in index if l.startswith("P\tvvfp_skin_10_heads.png\t"))
        base = next(l.split("\t") for l in index if l.startswith("P\theads.png\t"))
        self.assertEqual(line[3:13], base[3:13])                                  # the sheet's own layout
        self.assertEqual(line[13], f"{package_hd_art.fnv1a32(self.copy_path.read_bytes()):08X}")

    def test_a_flat_change_is_exactly_the_toned_color(self) -> None:
        """A cell of one color toned to one color, its HD art that color too (no detail of its own): every texel of
        the cell is exactly the toned color; the other cells' texels are the HD art's."""
        (cw, ch), k, g = self.CELL, self.K, self.G
        sheet = self.sheet.copy()
        sheet.paste((200, 160, 120, 255), (0, 0, cw, ch))
        toned = sheet.copy()
        toned.paste((70, 45, 30, 255), (0, 0, cw, ch))
        flat = package_hd_art.spread(sheet, self.entry, k)
        made = package_hd_art.derive(flat, sheet, toned, self.entry, k)
        for xy, (x, y) in self.texel_owner().items():
            want = (70, 45, 30, 255) if x < cw and y < ch else flat.getpixel(xy)
            self.assertEqual(made.getpixel(xy), want, xy)

    def test_the_change_follows_the_hd_shapes_not_the_1x_squares(self) -> None:
        """Two changed pixels side by side with different toned colors: the texels between them blend (bilinear),
        never a hard step at the 1x pixels' edge; an unchanged neighbor lends nothing."""
        (cw, ch), k = self.CELL, self.K
        sheet = Image.new("RGBA", self.sheet.size, (200, 160, 120, 255))
        toned = sheet.copy()
        toned.putpixel((1, 1), (100, 60, 40, 255))
        toned.putpixel((2, 1), (60, 30, 20, 255))
        flat = package_hd_art.spread(sheet, self.entry, k)
        made = package_hd_art.derive(flat, sheet, toned, self.entry, k)
        g = self.G
        row = [made.getpixel((g + x, g + 1 * k + 1))[0] for x in range(1 * k, 3 * k)]
        self.assertEqual(row, sorted(row, reverse=True))                       # 100 down to 60, in steps
        self.assertGreater(len(set(row)), 2)
        self.assertTrue(all(60 <= v <= 100 for v in row), row)                 # no 200 from the unchanged pixels

    def _two_part_cell(self, left, right, toned_left):
        """Cell 0 (4 x 3): pixel columns 0-1 `left`, 2-3 `right`; the copy changes columns 0-1 to `toned_left`; the
        other cells clear.  Returns (sheet, toned, the flat HD art)."""
        (cw, ch), k = self.CELL, self.K
        sheet = Image.new("RGBA", self.sheet.size, (0, 0, 0, 0))
        sheet.paste(left, (0, 0, 2, ch))
        sheet.paste(right, (2, 0, cw, ch))
        toned = sheet.copy()
        toned.paste(toned_left, (0, 0, 2, ch))
        return sheet, toned, package_hd_art.spread(sheet, self.entry, k)

    def test_the_edge_follows_the_hd_arts_shapes(self) -> None:
        """Skin (columns 0-1, toned) beside an eye's white (columns 2-3, kept).  The HD art draws the skin one texel
        into the white's first pixel and the white one texel into the skin's last pixel: the skin texel is toned, the
        white texel stays the HD art's own, and the white beyond the edge is untouched."""
        k, g = self.K, self.G
        skin, white, toned_skin = (200, 160, 120, 255), (250, 250, 250, 255), (70, 45, 30, 255)
        sheet, toned, hd = self._two_part_cell(skin, white, toned_skin)
        for y in range(3 * k + 2 * g):               # the cell's whole height, its gutters too
            hd.putpixel((g + 2 * k, y), skin)        # skin drawn past the 1x edge
            hd.putpixel((g + 2 * k - 1, y), white)   # the white drawn into the skin's pixel
        made = package_hd_art.derive(hd, sheet, toned, self.entry, k)
        for y in range(g, g + 3 * k):
            self.assertEqual(made.getpixel((g + 2 * k, y)), toned_skin, y)
            self.assertEqual(made.getpixel((g + 2 * k - 1, y)), white, y)
            self.assertEqual(made.getpixel((g + 2 * k + 1, y)), white, y)
            self.assertEqual(made.getpixel((g, y)), toned_skin, y)

    def test_hair_beside_the_skin_is_never_toned(self) -> None:
        k, g = self.K, self.G
        skin, hair = (220, 170, 100, 255), (150, 120, 40, 255)
        sheet, toned, hd = self._two_part_cell(skin, hair, (70, 45, 30, 255))
        made = package_hd_art.derive(hd, sheet, toned, self.entry, k)
        for y in range(g, g + 3 * k):
            for x in range(g + 2 * k, g + 4 * k):
                self.assertEqual(made.getpixel((x, y)), hair, (x, y))

    def test_the_skins_soft_rim_the_1x_change_left_is_toned(self) -> None:
        """A chin's rim: a kept pixel of shaded skin between the changed skin and the clear outside takes the change;
        a kept pixel of hair in the same place does not (its chroma is not the skin's)."""
        (cw, ch), k, g = self.CELL, self.K, self.G
        skin, toned_skin = (220, 170, 100, 255), (70, 45, 30, 255)
        for rim, toned_expected in (((180, 135, 80, 255), True), ((150, 120, 40, 255), False)):
            with self.subTest(rim=rim):
                sheet = Image.new("RGBA", self.sheet.size, (0, 0, 0, 0))
                sheet.paste(skin, (0, 0, cw, 2))
                sheet.paste(rim, (0, 2, cw, 3))       # the cell's bottom row, the clear cell 2 below it
                toned = sheet.copy()
                toned.paste(toned_skin, (0, 0, cw, 2))
                hd = package_hd_art.spread(sheet, self.entry, k)
                made = package_hd_art.derive(hd, sheet, toned, self.entry, k)
                texel = (g + 1 * k, g + 2 * k + 1)    # inside the rim's pixel
                self.assertEqual(made.getpixel(texel) != hd.getpixel(texel), toned_expected)

    def test_other_art_under_a_changed_pixel_is_not_carried_as_detail(self) -> None:
        """A bright highlight in the HD art where the 1x pixel is a lip: the toned texel is not lifted by more than
        DERIVE_DETAIL times the scale."""
        k, g = self.K, self.G
        lip, toned_lip = (150, 40, 50, 255), (90, 20, 25, 255)
        sheet, toned, hd = self._two_part_cell(lip, lip, toned_lip)
        toned.paste(toned_lip, (0, 0, 4, 3))
        hd.putpixel((g + 1, g + 1), (250, 240, 200, 255))
        made = package_hd_art.derive(hd, sheet, toned, self.entry, k)
        luma = (lambda r, gr, b: 0.299 * r + 0.587 * gr + 0.114 * b)
        lo, hi = package_hd_art.DERIVE_SCALE
        scale = max(lo, min(hi, luma(*toned_lip[:3]) / luma(*lip[:3])))
        for got, want in zip(made.getpixel((g + 1, g + 1))[:3], toned_lip[:3]):
            self.assertLessEqual(got - want, package_hd_art.DERIVE_DETAIL * scale + 2)

    def test_a_lone_changed_pixel_keeps_its_whole_block(self) -> None:
        """A single changed 1x pixel at 2x is a 2 x 2 block, never taken for a speck."""
        k, g = self.K, self.G
        sheet = Image.new("RGBA", self.sheet.size, (250, 250, 250, 255))
        sheet.putpixel((1, 1), (200, 160, 120, 255))
        toned = sheet.copy()
        toned.putpixel((1, 1), (70, 45, 30, 255))
        hd = package_hd_art.spread(sheet, self.entry, k)
        made = package_hd_art.derive(hd, sheet, toned, self.entry, k)
        for dx in range(k):
            for dy in range(k):
                self.assertEqual(made.getpixel((g + k + dx, g + k + dy)), (70, 45, 30, 255))

    def test_made_once_then_cached_and_a_stale_file_removed(self) -> None:
        self.assertEqual(self.install()["derived_made"], 1)
        first = sorted(p.name for p in self.cache.iterdir())
        self.assertEqual(self.install()["derived_made"], 0)
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), first)
        self.toned.putpixel((0, 0), (1, 2, 3, 255))
        self.toned.save(self.copy_path)
        self.assertEqual(self.install()["derived_made"], 1)
        self.assertEqual(len(list(self.cache.iterdir())), 1)
        self.assertNotEqual(sorted(p.name for p in self.cache.iterdir()), first)

    def test_no_hd_art_when_the_sheet_has_none_installed(self) -> None:
        self.sheet_path.write_bytes(b"a mod's sheet")
        result = self.install()
        self.assertEqual((result["pictures"], result["derived"]), (0, 0))
        self.assertIn("Images/vvfp_skin_10_heads.png", result["left_out"])

    def test_the_patcher_finds_the_skin_tone_copies(self) -> None:
        import vv_fun_patcher
        (self.game / "Images" / "vvfp_skin_03_other.png").write_bytes(b"no HD art")
        found = vv_fun_patcher.sharp_picture_hd_toned(self.art, self.game / "Images")
        self.assertEqual(found, {"Images/vvfp_skin_10_heads.png": ("Images/heads.png", self.copy_path)})

    def test_the_hd_art_is_installed_after_the_skin_tone_copies_are_made(self) -> None:
        text = (ROOT / "src" / "vv_fun_patcher.py").read_text(encoding="utf-8")
        tones = text.index("    _write_skin_tone_sheets(output_folder, fun_patches)\n")
        self.assertLess(tones, text.index("    _write_sharp_picture_hd_art(output_folder, fun_patches)\n"))
        choice = text[text.index("def _write_sharp_picture_choice("):text.index("def _write_sharp_picture_hd_art(")]
        self.assertNotIn("_copy_sharp_picture_hd_art", choice)


if __name__ == "__main__":
    unittest.main()
