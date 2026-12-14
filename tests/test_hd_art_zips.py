"""tools/hd_art_zips.py: the release rule for HD art over the size gate (split by scale, then numbered parts of whole
files, filled largest first, each with the same listing.json; the gate; the smoke check; the release notes). Small
synthetic files and a lowered gate: never a real 2 GB zip."""
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

import hd_art_zips as hz
from conftest import ROOT  # noqa: F401  (tools/ and src/ on the path)
import sys
sys.path.insert(0, str(ROOT / "src"))   # package_hd_art, for the files a listing names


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


def test_the_default_is_unchanged_every_scale_ships_inside(tmp_path):
    files = {**_art(tmp_path, 2, {"a.png": 3000}), **_art(tmp_path, 4, {"a.png": 9000})}
    plan = hz.plan({"top/manifest.json": 500}, _sizes(files), STEM, "vf1", prefix="top/")
    assert plan == {"inside": sorted(files), "zips": []}


def test_split_by_scale_first_the_largest_scale_moves_out(tmp_path, monkeypatch):
    files = {**_art(tmp_path, 2, {"a.png": 3000, "b.png": 2000}), **_art(tmp_path, 4, {"a.png": 9000, "b.png": 8000})}
    sizes = _sizes(files)
    others = {"top/big.bin": 20000}               # room for 4x in a zip of its own
    two = {f"top/{r}": s for r, s in sizes.items() if r.startswith("hd_art/2x/")}
    monkeypatch.setattr(hz, "GATE", _bound({**others, **two}) + 1)       # the patcher zip holds 2x, not 4x too
    plan = hz.plan(others, sizes, STEM, "vf1", prefix="top/")
    assert plan["inside"] == sorted(r for r in files if r.startswith("hd_art/2x/"))
    assert [z["name"] for z in plan["zips"]] == [f"{STEM}-HD-Art-vf1-4x.zip"]   # one zip: it fits whole
    assert sorted(plan["zips"][0]["members"]) == sorted(r for r in files if r.startswith("hd_art/4x/"))
    assert plan["zips"][0]["scale"] == 4


def test_both_scales_move_out_when_the_smaller_alone_still_does_not_fit(tmp_path, monkeypatch):
    files = {**_art(tmp_path, 2, {"a.png": 3000}), **_art(tmp_path, 4, {"a.png": 3500})}
    sizes = _sizes(files)
    others = {"top/big.bin": 5000}
    monkeypatch.setattr(hz, "GATE", _bound(others) + 1000)    # the patcher's own files fit, with neither scale
    plan = hz.plan(others, sizes, STEM, "vf1", prefix="top/")
    assert plan["inside"] == []
    assert [(z["scale"], z["name"]) for z in plan["zips"]] == [
        (4, f"{STEM}-HD-Art-vf1-4x.zip"), (2, f"{STEM}-HD-Art-vf1-2x.zip")]


def test_a_scale_over_the_gate_gets_numbered_parts_filled_largest_first(tmp_path, monkeypatch):
    files = _art(tmp_path, 4, {"a.png": 5000, "b.png": 4000, "c.png": 3000, "d.png": 2000, "e.png": 1000})
    sizes = _sizes(files)
    listing = "hd_art/4x/listing.json"
    gate = _bound({listing: sizes[listing], "hd_art/4x/a.png": 5000, "hd_art/4x/c.png": 3000}) + 1
    monkeypatch.setattr(hz, "GATE", gate)
    plan = hz.plan({"top/manifest.json": 500}, sizes, STEM, "vf1", prefix="top/")
    names = [z["name"] for z in plan["zips"]]
    assert names == [f"{STEM}-HD-Art-vf1-4x-part-{n}-of-2.zip" for n in (1, 2)]
    first, second = (z["members"] for z in plan["zips"])
    assert first[0] == second[0] == listing                         # every part carries the listing
    assert first[1:] == ["hd_art/4x/a.png", "hd_art/4x/c.png"]      # largest first, then what still fits
    assert second[1:] == ["hd_art/4x/b.png", "hd_art/4x/d.png", "hd_art/4x/e.png"]
    for zip_plan in plan["zips"]:
        assert _bound({m: sizes[m] for m in zip_plan["members"]}) < gate


def test_the_build_refuses_a_file_that_cannot_fit_any_part(tmp_path, monkeypatch):
    files = _art(tmp_path, 4, {"a.png": 5000, "huge.png": 50000})
    sizes = _sizes(files)
    monkeypatch.setattr(hz, "GATE", _bound({"hd_art/4x/listing.json": 600, "hd_art/4x/a.png": 5000}) + 1)
    with pytest.raises(hz.HdArtZipError, match="huge.png"):
        hz.plan({"top/manifest.json": 500}, sizes, STEM, "vf1", prefix="top/")


def test_the_build_refuses_a_patcher_zip_over_the_gate_without_any_art(tmp_path, monkeypatch):
    files = _art(tmp_path, 4, {"a.png": 50})
    monkeypatch.setattr(hz, "GATE", 1000)
    with pytest.raises(hz.HdArtZipError, match="patcher zip"):
        hz.plan({"top/big.bin": 5000}, _sizes(files), STEM, "vf1", prefix="top/")


def test_the_gate_is_two_billion_bytes_and_at_the_gate_is_refused(tmp_path, monkeypatch):
    assert hz.GATE == 2_000_000_000
    files = _art(tmp_path, 4, {"a.png": 5000, "b.png": 4000})
    sizes = _sizes(files)
    plan = {"inside": [], "zips": [{"name": f"{STEM}-HD-Art-vf1-4x.zip", "scale": 4, "members": sorted(files)}]}
    out = tmp_path / "out"
    written = hz.write(plan, files, out)
    size = written[0]["size"]
    monkeypatch.setattr(hz, "GATE", size)                         # exactly at the gate: refused, and not left behind
    with pytest.raises(hz.HdArtZipError, match="2,000,000,000|gate"):
        hz.write(plan, files, out)
    assert not (out / f"{STEM}-HD-Art-vf1-4x.zip").exists()
    monkeypatch.setattr(hz, "GATE", size + 1)
    assert hz.write(plan, files, out)[0]["size"] == size


def test_each_part_is_an_ordinary_zip_with_the_patcher_zips_paths_and_the_same_listing(tmp_path, monkeypatch):
    files = _art(tmp_path, 4, {"a.png": 5000, "b.png": 4000, "c.png": 3000})
    sizes = _sizes(files)
    listing = "hd_art/4x/listing.json"
    monkeypatch.setattr(hz, "GATE", _bound({listing: sizes[listing], "hd_art/4x/a.png": 5000}) + 1)
    plan = hz.plan({}, sizes, STEM, "vf1")
    out = tmp_path / "out"
    (out).mkdir()
    (out / f"{STEM}-HD-Art-vf1-4x-part-9-of-9.zip").write_bytes(b"an older build's part")
    records = hz.write(plan, files, out)
    assert [r["name"] for r in records] == [f"{STEM}-HD-Art-vf1-4x-part-{n}-of-3.zip" for n in (1, 2, 3)]
    assert sorted(p.name for p in out.iterdir()) == sorted(r["name"] for r in records)   # the old part is gone
    extracted = tmp_path / "patcher folder"
    for record in records:
        path = out / record["name"]
        data = path.read_bytes()
        assert record["size"] == len(data) and record["sha256"] == hashlib.sha256(data).hexdigest()
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
            assert all(not i.flag_bits & 0x1 for i in z.infolist())        # not encrypted, not spanned
            assert z.read(listing) == files[listing].read_bytes()
            assert sorted(record["files"]) == sorted(z.namelist())
            for name in z.namelist():
                assert record["files"][name] == {"size": len(z.read(name)),
                                                 "sha256": hashlib.sha256(z.read(name)).hexdigest()}
            z.extractall(extracted)
    for rel, path in files.items():                                     # all parts extracted: the whole folder
        assert (extracted / rel).read_bytes() == path.read_bytes()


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
    summary = hz.verify(patcher, "top/files/", records, out)
    assert summary == {2: {"inside": 1, "zips": []}, 4: {"inside": 0, "zips": [r["name"] for r in records]}}


def test_the_smoke_check_refuses_a_part_member_outside_the_listing(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    path = out / records[0]["name"]
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("hd_art/4x/stray.png", b"not in the listing")
    data = path.read_bytes()
    records[0]["size"], records[0]["sha256"] = len(data), hashlib.sha256(data).hexdigest()
    records[0]["files"]["hd_art/4x/stray.png"] = {"size": 18, "sha256": hashlib.sha256(b"not in the listing").hexdigest()}
    with pytest.raises(hz.HdArtZipError, match="stray.png"):
        hz.verify(patcher, "top/files/", records, out)


def test_the_smoke_check_refuses_overlap_and_a_missing_file(tmp_path, monkeypatch):
    patcher, records, out, four = _split(tmp_path, monkeypatch)
    with zipfile.ZipFile(patcher, "a") as z:                            # a 4x file both inside and in a part
        z.writestr("top/files/hd_art/4x/a.png", four["hd_art/4x/a.png"].read_bytes())
    with pytest.raises(hz.HdArtZipError, match="a.png"):
        hz.verify(patcher, "top/files/", records, out)
    patcher, records, out, four = _split(tmp_path / "again", monkeypatch)
    with pytest.raises(hz.HdArtZipError, match="b.png|c.png"):          # a part left out: the listing is short
        hz.verify(patcher, "top/files/", [r for r in records if "hd_art/4x/a.png" in r["files"]], out)


def test_the_smoke_check_refuses_a_part_that_is_not_the_one_the_manifest_lists(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    records[1]["sha256"] = "0" * 64
    with pytest.raises(hz.HdArtZipError, match=records[1]["name"]):
        hz.verify(patcher, "top/files/", records, out)


def test_the_smoke_check_refuses_any_zip_at_the_gate(tmp_path, monkeypatch):
    patcher, records, out, _four = _split(tmp_path, monkeypatch)
    monkeypatch.setattr(hz, "GATE", patcher.stat().st_size)
    with pytest.raises(hz.HdArtZipError, match="gate"):
        hz.verify(patcher, "top/files/", records, out)


def test_the_release_notes_say_download_every_part_and_extract_all(tmp_path, monkeypatch):
    _patcher, records, _out, _four = _split(tmp_path, monkeypatch)
    text = hz.notes(records, "the patcher folder name")
    assert "download every part for 4x and extract all into the patcher folder" in text
    for record in records:
        assert record["name"] in text
    assert hz.notes([], "x") == ""
    single = [{"name": f"{STEM}-HD-Art-vf1-4x.zip", "scale": 4}]
    assert f"{STEM}-HD-Art-vf1-4x.zip" in hz.notes(single, "x") and "every part" not in hz.notes(single, "x")
