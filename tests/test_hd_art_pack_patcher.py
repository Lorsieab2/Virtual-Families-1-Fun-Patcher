"""HD Graphics' art packs in the patcher (patcher/vf1_patcher.py): the download's pack is used before the repository's art
folders, and a PC that cannot unpack it is told why (hd_art_problem) instead of the patcher failing."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "patcher"), str(ROOT / "src")]

import hd_art_pack  # noqa: E402
import vf1_patcher as patcher  # noqa: E402


def test_the_pack_beside_the_patcher_is_used_first(tmp_path, monkeypatch):
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "hd_art", *patcher.HD_ART_FOLDERS[1:]))
    assert patcher.hd_art_pack_file(2) is None and patcher.hd_art_problem(2) == ""
    (tmp_path / "hd_art").mkdir()
    pack = tmp_path / "hd_art" / "2x.hdart"
    pack.write_bytes(b"pack")
    assert patcher.hd_art_pack_file(2) == pack and patcher.hd_art_pack_file(4) is None
    used, game = [], tmp_path / "game"
    game.mkdir()
    monkeypatch.setattr(hd_art_pack, "listing_of", lambda path: {"pictures": []})

    def install(path, output, dest, extra_sources=None, only=None):
        used.append((path, dest.name))
        return {"scale": 2, "pictures": 0, "left_out": [], "damaged": []}
    monkeypatch.setattr(hd_art_pack, "install", install)
    assert patcher.install_hd_art(game, 2)["scale"] == 2
    assert used == [(pack, "2x")]


def test_a_pc_that_cannot_unpack_it_is_told_why(tmp_path, monkeypatch):
    (tmp_path / "hd_art").mkdir()
    (tmp_path / "hd_art" / "4x.hdart").write_bytes(b"pack")
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "hd_art", *patcher.HD_ART_FOLDERS[1:]))
    monkeypatch.setattr(hd_art_pack, "_LIBRARY", None)
    monkeypatch.setattr(hd_art_pack, "library_name", lambda: "hdart_none.dll")
    assert "hdart_none.dll is missing" in patcher.hd_art_problem(4)
    assert patcher.hd_art_problem(2) == "" and patcher.hd_art_problem(0) == ""
