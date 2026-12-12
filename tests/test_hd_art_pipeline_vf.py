"""The HD art pipeline in this patcher: the VV patcher's code byte for byte, and this game's config.

The config tests that read the game's pictures need a copy of the game folder in VF_HD_ART_SOURCE (they skip
without one)."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "src" / "hd_art_pipeline"
sys.path.insert(0, str(ROOT / "src"))
GAME = "vf1" if (PIPELINE / "vf1_config.py").is_file() else "vf2"


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class PipelineIsVVsByteForByte(unittest.TestCase):
    def test_blobs_match_the_recorded_commit(self):
        record = json.loads((PIPELINE / "PIPELINE_SOURCE.json").read_text(encoding="utf-8"))
        for name, blob in record["git_blobs"].items():
            self.assertEqual(git_blob((PIPELINE / name).read_bytes()), blob, name)

    def test_only_the_config_is_ours(self):
        names = {p.name for p in PIPELINE.iterdir() if p.suffix == ".py"}
        self.assertEqual(names, {"__init__.py", "hd_art_build.py", f"{GAME}_config.py"})


class ConfigCuts(unittest.TestCase):
    """The people sheets are cut as the engine cuts them (the image table; GetCellRect run in Unicorn elsewhere)."""

    def setUp(self):
        self.config = importlib.import_module(f"hd_art_pipeline.{GAME}_config")
        if GAME == "vf1":
            self.table = self.config.layout_table()
        else:
            self.table = self.config.stock_layouts()

    def cut(self, name):
        entry = self.table[name.lower()]
        return entry[1], entry[2], entry[3]

    def test_people(self):
        for name in ("female_heads00.png", "female_heads10.png", "male_heads00.png", "male_heads10.png"):
            self.assertEqual(self.cut(name), ("grid", 12, 50), name)          # 56 x 56 cells, two files across
        for name in ("bigheads00.png", "bigheads10.png"):
            self.assertEqual(self.cut(name), ("grid", 6, 50), name)           # 99 x 94 cells
        for name, cols in (("female_bodies00.png", 32), ("male_actions00.png", 15), ("female_sit00.png", 9)):
            self.assertEqual(self.cut(name), ("grid", cols, 50), name)        # 91 x 91 cells

    def test_strips_are_one_row(self):
        self.assertEqual(self.cut("sparklestrip.png"), ("grid", 10, 1))


@unittest.skipUnless(os.environ.get("VF_HD_ART_SOURCE"), "VF_HD_ART_SOURCE (a copy of the game folder) is not set")
class ConfigPictures(unittest.TestCase):
    def test_every_picture_once_and_nothing_loaded_left_out(self):
        config = importlib.import_module(f"hd_art_pipeline.{GAME}_config")
        source = Path(os.environ["VF_HD_ART_SOURCE"])
        pics = config.pictures(source)
        keys = [p.key.lower() for p in pics]
        self.assertEqual(len(keys), len(set(keys)))
        fonts = [p for p in pics if p.kind == "glyphs" and p.key.startswith("Images/")]
        self.assertEqual(len(fonts), 4)
        left_out = set(config.unused(source))
        never_loaded = {"vf1": {"help1.jpg", "credits.jpg", "hut_states.png", "DRM/logo1.gif"},
                        "vf2": {"main_BG.png", "VD_BG_2.png", "MenuBtnCurrency2.png", "DRM/logo1.gif"}}[GAME]
        self.assertTrue(never_loaded <= left_out, never_loaded - left_out)
        self.assertFalse(any(n.lower().startswith("mapx") for n in left_out))


if __name__ == "__main__":
    unittest.main()
