"""The picture kit (src/picture_kit): the upscaling code every patcher runs byte for byte (the owner, 2026-12-09:
"all chats need to coordinate so they have the same upscaling implementation, code etc!!!"). This test is copied
unchanged into every patcher, beside its copy of the kit folder: it fails when any kit file differs from SHA256SUMS
(a copy edited, or a change in the owner's copy without "python -m picture_kit" and a KIT_VERSION raise)."""
import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import picture_kit  # noqa: E402


class PictureKitTests(unittest.TestCase):
    def test_every_kit_file_is_the_listed_one(self):
        listed = (picture_kit.HERE / picture_kit.SUMS).read_text(encoding="ascii")
        self.assertEqual(listed, picture_kit.sums_text(),
                         "the picture kit differs from SHA256SUMS: copy the kit again from the Fish & Plant "
                         "Tycoon Fix Patcher (never edit a copy)")

    def test_the_kit_imports_nothing_of_the_patcher(self):
        own = {"picture_kit", "__future__", "contextlib", "pathlib", "hashlib", "io", "json", "shutil", "typing",
               "os", "struct", "subprocess", "tempfile", "zlib", "concurrent", "PIL",
               "math", "numpy", "threading", "tkinter", "gc"}       # filter_preview.py (kit v6): numpy optional
        for path in picture_kit.HERE.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else                     [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for name in names:
                    self.assertIn(name.split(".")[0], own, f"{path.name} imports {name}")

if __name__ == "__main__":
    unittest.main()
