"""tools/verify_hd_art_zips.py: the release's smoke check of its HD art zips, which reads the zips, their
listing.json and their hashes itself and never asks the planner (tools/hd_art_zips.py) what it meant to write: each
part's files in the listing, the parts and the patcher zip together the listing exactly, none twice, every zip under
the gate. Small synthetic zips (made by the planner) and a lowered gate."""
import ast
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

import hd_art_zips as hz
import verify_hd_art_zips as vz
from conftest import ROOT

VERIFIER = ROOT / "tools" / "verify_hd_art_zips.py"


STEM = "Patcher-9.9"


def _art(folder: Path, scale: int, sizes: dict[str, int]) -> dict[str, Path]:
    """A synthetic art folder hd_art/<k>x: listing.json naming every PNG, and the PNGs of the given sizes."""
    art = folder / "hd_art" / f"{scale}x"
    art.mkdir(parents=True, exist_ok=True)
    pictures = []
    for n, (name, size) in enumerate(sorted(sizes.items())):
        (art / name).write_bytes(bytes([n % 251]) * size)
        pictures.append({"source": f"Images/{name}", "file": name, "kind": "grid", "logical_w": 8, "logical_h": 8,
                         "texture_w": 8 * scale, "texture_h": 8 * scale,
                         "png_sha256": hashlib.sha256((art / name).read_bytes()).hexdigest()})
    (art / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf",
                                                  "scale": scale, "pictures": pictures}), encoding="utf-8")
    return {f"hd_art/{scale}x/{p.name}": p for p in art.iterdir()}


def _sizes(files: dict[str, Path]) -> dict[str, int]:
    return {rel: path.stat().st_size for rel, path in files.items()}


def _bound(sizes: dict[str, int]) -> int:
    return hz.zip_bound(sizes)


def _patcher_zip(path: Path, prefix: str, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(prefix + "manifest.json", b"{}")
        for rel, data in members.items():
            z.writestr(prefix + rel, data)
    return path


def _split(tmp_path, monkeypatch):
    two = _art(tmp_path, 2, {"a.png": 300})
    four = _art(tmp_path, 4, {"a.png": 5000, "b.png": 4000, "c.png": 3000})
    sizes = _sizes(four)
    listing = "hd_art/4x/listing.json"
    monkeypatch.setattr(hz, "GATE", _bound({listing: sizes[listing], "hd_art/4x/a.png": 5000}) + 1)
    plan = hz.plan({}, sizes, STEM, "vf1")
    out = tmp_path / "out"
    records = hz.write(plan, four, out)
    patcher = _patcher_zip(out / f"{STEM}.zip", "top/files/", {r: p.read_bytes() for r, p in two.items()})
    return patcher, records, out, four


def test_the_smoke_check_passes_parts_that_together_are_the_listing(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    summary = vz.verify_hd_art_zips(patcher, "top/files/", records, out)
    assert summary == {2: {"inside": 1, "zips": []}, 4: {"inside": 0, "zips": [r["name"] for r in records]}}


def test_the_smoke_check_refuses_a_part_member_outside_the_listing(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    path = out / records[0]["name"]
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("hd_art/4x/stray.png", b"not in the listing")
    data = path.read_bytes()
    records[0]["size"], records[0]["sha256"] = len(data), hashlib.sha256(data).hexdigest()
    records[0]["files"]["hd_art/4x/stray.png"] = {"size": 18, "sha256": hashlib.sha256(b"not in the listing").hexdigest()}
    with pytest.raises(ValueError, match="stray.png"):
        vz.verify_hd_art_zips(patcher, "top/files/", records, out)


def test_the_smoke_check_refuses_overlap_and_a_missing_file(tmp_path, monkeypatch):
    patcher, records, out, four = _split(tmp_path, monkeypatch)
    with zipfile.ZipFile(patcher, "a") as z:                            # a 4x file both inside and in a part
        z.writestr("top/files/hd_art/4x/a.png", four["hd_art/4x/a.png"].read_bytes())
    with pytest.raises(ValueError, match="a.png"):
        vz.verify_hd_art_zips(patcher, "top/files/", records, out)
    patcher, records, out, four = _split(tmp_path / "again", monkeypatch)
    with pytest.raises(ValueError, match="b.png|c.png"):          # a part left out: the listing is short
        vz.verify_hd_art_zips(patcher, "top/files/", [r for r in records if "hd_art/4x/a.png" in r["files"]], out)


def test_the_smoke_check_refuses_a_part_that_is_not_the_one_the_manifest_lists(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    records[1]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match=records[1]["name"]):
        vz.verify_hd_art_zips(patcher, "top/files/", records, out)


def test_the_smoke_check_refuses_any_zip_at_the_gate(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    monkeypatch.setattr(vz, "GATE", patcher.stat().st_size)
    with pytest.raises(ValueError, match="gate"):
        vz.verify_hd_art_zips(patcher, "top/files/", records, out)


def test_the_smoke_check_never_imports_the_planner():
    """It reads the zips itself: nothing of hd_art_zips (the plan, the writer) is imported, so a planner bug cannot
    pass its own check. (package_hd_art, the listing format, is the low-level reader it may use.)"""
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert not {name for name in imported if name.split(".")[0] == "hd_art_zips"}
    assert vz.GATE == hz.GATE == 2_147_000_000


def test_a_part_the_manifest_describes_wrongly_is_refused(tmp_path, monkeypatch):
    """A part whose files the release manifest's record lists wrongly (a size, a hash): the zip itself is read."""
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    name = next(iter(records[0]["files"]))
    records[0]["files"][name] = {"size": 1, "sha256": "0" * 64}
    with pytest.raises(ValueError, match=records[0]["name"]):
        vz.verify_hd_art_zips(patcher, "top/files/", records, out)
