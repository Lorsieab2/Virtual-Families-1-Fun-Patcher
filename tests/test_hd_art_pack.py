"""src/hd_art_pack.py: a pack of a scale's art installs what package_hd_art.install installs from its PNGs (the same
index.txt, the same files, the same pixels), without Pillow; a damaged pack or picture is refused in plain words.
Shared by the Virtual Families patchers byte for byte.

Unpacking needs hdart_x64.dll: HDART_DLL_DIR (a folder holding it), or HDART_VCVARS (the folder of Visual Studio's
vcvars64.bat) to build it here with build_hdart.bat; without either those tests are skipped."""
from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
Image = pytest.importorskip("PIL.Image")

import hd_art_pack  # noqa: E402
import package_hd_art as pha  # noqa: E402

NATIVE = next(p for p in (ROOT / "native", ROOT / "runtime" / "native") if (p / "build_hdart.bat").is_file())
if not __import__("PIL.features", fromlist=["check"]).check("webp"):
    pytest.skip("this Pillow has no WebP", allow_module_level=True)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(scope="session")
def dlls(tmp_path_factory) -> Path:
    if os.environ.get("HDART_DLL_DIR"):
        return Path(os.environ["HDART_DLL_DIR"])
    if not os.environ.get("HDART_VCVARS"):
        pytest.skip("no HDART_DLL_DIR or HDART_VCVARS")
    out = tmp_path_factory.mktemp("hdart")
    built = subprocess.run(["cmd.exe", "/c", ".\\build_hdart.bat", str(out)], cwd=NATIVE, capture_output=True)
    assert built.returncode == 0, built.stdout[-2000:]
    return out


@pytest.fixture
def decoder(dlls, monkeypatch):
    monkeypatch.setattr(hd_art_pack, "_LIBRARY", hd_art_pack.decoder(dlls))
    return dlls


def _picture(size: tuple[int, int], seed: int) -> "Image.Image":
    """Colors under clear pixels included, which a lossy or careless copy loses."""
    rng = random.Random(seed)
    small = Image.frombytes("RGBA", (16, 16), bytes(rng.randrange(256) for _ in range(1024)))
    im = small.resize(size, Image.Resampling.NEAREST)
    im.putpixel((0, 0), (9, 8, 7, 0))
    return im


@pytest.fixture
def art(tmp_path) -> dict:
    """Art with a plain picture, the same picture again, a sheet cut into tiles, one in parts, one the game lacks and
    one a mod changed."""
    folder, game = tmp_path / "art", tmp_path / "game"
    (game / "Images").mkdir(parents=True)
    folder.mkdir()
    pictures = []

    def add(name: str, w: int, h: int, seed: int, **more) -> None:
        original = b"original " + name.encode()
        if name != "gone.png":
            (game / "Images" / name).write_bytes(b"a mod's" if name == "modded.png" else original)
        file = f"Images__{name}.png"
        im = _picture((w * 2, h * 2), seed)
        im.save(folder / file)
        pictures.append({"file": file, "source": f"Images/{name}", "source_sha256": _sha(original), "scale": 2,
                         "kind": "whole", "logical_w": w, "logical_h": h, "texture_w": w * 2, "texture_h": h * 2,
                         "gutter": 0, "cell_w": w, "cell_h": h, "cols": 1, "rows": 1,
                         "png_sha256": _sha((folder / file).read_bytes()), **more})
    add("face.png", 16, 24, 1)
    add("again.png", 16, 24, 1)
    add("gone.png", 16, 16, 2)
    add("modded.png", 16, 16, 3)
    add("tall.png", 2, 8300, 5)                                           # over WebP's 16,383 rows: in two bands
    add("sheet.png", 64, 4300, 4, kind="grid", cell_h=100, rows=43)
    listing = {"format": pha.FORMAT, "version": 1, "game": "test", "scale": 2, "pictures": pictures}
    (folder / "listing.json").write_text(json.dumps(listing), encoding="utf-8")
    return {"art": folder, "game": game, "pack": tmp_path / "2x.hdart", "tmp": tmp_path}


def _pixels(folder: Path) -> dict[str, tuple]:
    out = {}
    for path in folder.iterdir():
        if path.suffix == ".png":
            with Image.open(path) as im:
                assert im.mode == "RGBA"
                out[path.name] = (im.size, im.tobytes())
    return out


def test_a_pack_installs_what_the_pngs_install(art, decoder):
    made = hd_art_pack.build(art["art"], art["pack"], workers=1)
    assert made["pictures"] == 6
    with zipfile.ZipFile(art["pack"]) as z:
        _listing, index = hd_art_pack.read_pack(z)
        assert [n for n in z.namelist() if n.count(".") == 2] == [f"p/{index['pictures'][4][1]}.1.webp"]
    assert index["pictures"][0][1] == index["pictures"][1][1]            # the same picture is kept once
    old, new = art["tmp"] / "old", art["tmp"] / "new"
    new.mkdir()
    (new / "stale.png").write_bytes(b"old")
    first = pha.install(art["art"], art["game"], old)
    second = hd_art_pack.install(art["pack"], art["game"], new)
    assert {k: second[k] for k in ("scale", "pictures", "left_out", "damaged")} == \
        {k: first[k] for k in ("scale", "pictures", "left_out", "damaged")}
    assert sorted(second["left_out"]) == ["Images/gone.png", "Images/modded.png"]
    assert {p.name for p in new.iterdir()} == {p.name for p in old.iterdir()}
    for name in ("index.txt", "listing.json"):
        assert (new / name).read_bytes() == (old / name).read_bytes()
    assert any(".tile" in p.name for p in new.iterdir()), "the sheet is cut into tiles"
    assert _pixels(new) == _pixels(old)


def test_the_same_bytes_in_another_shape_are_another_picture(art, decoder):
    listing = json.loads((art["art"] / "listing.json").read_text(encoding="utf-8"))
    for entry, size in zip(listing["pictures"], ((32, 48), (48, 32))):
        file = art["art"] / entry["file"]
        Image.new("RGBA", size).save(file)
        entry.update(texture_w=size[0], texture_h=size[1], logical_w=size[0] // 2, logical_h=size[1] // 2,
                     png_sha256=_sha(file.read_bytes()))
    (art["art"] / "listing.json").write_text(json.dumps(listing), encoding="utf-8")
    hd_art_pack.build(art["art"], art["pack"], workers=1)
    hd_art_pack.install(art["pack"], art["game"], art["tmp"] / "new")
    pixels = _pixels(art["tmp"] / "new")
    assert pixels["Images__face.png.png"][0] == (32, 48) and pixels["Images__again.png.png"][0] == (48, 32)


def test_only_and_extra_sources(art, decoder):
    hd_art_pack.build(art["art"], art["pack"], workers=1)
    elsewhere = art["tmp"] / "elsewhere.png"
    elsewhere.write_bytes(b"original gone.png")
    result = hd_art_pack.install(art["pack"], art["game"], art["tmp"] / "new", {"Images/gone.png": elsewhere},
                                 only={"Images/gone.png"})
    assert (result["pictures"], result["left_out"]) == (1, [])


def test_a_damaged_picture_is_left_out_and_named(art, decoder):
    hd_art_pack.build(art["art"], art["pack"], workers=1)
    data = bytearray(art["pack"].read_bytes())
    data[zipfile.ZipFile(art["pack"]).getinfo("p/0.webp").header_offset + 60] ^= 0xFF
    art["pack"].write_bytes(data)
    result = hd_art_pack.install(art["pack"], art["game"], art["tmp"] / "new")
    assert result["pictures"] == 2 and len(result["damaged"]) == 2
    assert "Unzip the whole download again" in result["damaged"][0]
    assert not (art["tmp"] / "new" / "Images__face.png.png").exists()


def test_install_needs_no_pillow(art, decoder):
    hd_art_pack.build(art["art"], art["pack"], workers=1)
    code = ("import sys; sys.modules['PIL'] = None; sys.path.insert(0, sys.argv[1]); import hd_art_pack as p; "
            "p._LIBRARY = p.decoder(sys.argv[2]); print(p.install(*sys.argv[3:])['pictures'])")
    run = subprocess.run([sys.executable, "-c", code, str(ROOT / "src"), str(decoder), str(art["pack"]),
                          str(art["game"]), str(art["tmp"] / "new")], capture_output=True, text=True)
    assert run.stdout.strip() == "4", run.stderr


def test_a_pack_that_is_not_one_is_refused(tmp_path):
    for members in ({"x": b""}, {"listing.json": b"{}", "index.json": b"{}"}, {"listing.json": b"no", "index.json": b"no"}):
        path = tmp_path / "2x.hdart"
        with zipfile.ZipFile(path, "w") as z:
            for name, data in members.items():
                z.writestr(name, data)
        with pytest.raises(hd_art_pack.HdArtPackError, match="Unzip the whole download again"):
            hd_art_pack.listing_of(path)


def test_a_missing_decoder_is_said_plainly(tmp_path, monkeypatch):
    with pytest.raises(hd_art_pack.HdArtPackError, match="is missing from the patcher's folder"):
        hd_art_pack.decoder(tmp_path)


def test_a_release_ships_a_pack_for_every_scale_and_the_decoders(art):
    packs, scales = art["tmp"] / "packs", art["tmp"] / "scales"
    packs.mkdir()
    scales.mkdir()
    art["art"].rename(scales / "2x")
    for name in hd_art_pack.LIBRARIES:
        (packs / name).write_bytes(b"dll")
    with pytest.raises(hd_art_pack.HdArtPackError, match="missing"):
        hd_art_pack.release_files(scales, packs)
    hd_art_pack.build(scales / "2x", packs / "2x.hdart", workers=1)
    files = hd_art_pack.release_files(scales, packs)
    assert set(files) == {"hd_art/2x.hdart", *hd_art_pack.LIBRARIES}
    out = art["tmp"] / "release.zip"

    def write(names) -> None:
        with zipfile.ZipFile(out, "w") as z:
            for name in names:
                z.write(files.get(name, files["hd_art/2x.hdart"]), "top/" + name)
    write(files)
    assert hd_art_pack.check_release(out, "top/") == {2: {"inside": 6, "zips": []}}
    write(["hd_art/2x.hdart"])
    with pytest.raises(hd_art_pack.HdArtPackError, match="to unpack the HD art with"):
        hd_art_pack.check_release(out, "top/")
    write([*files, "hd_art/2x/listing.json"])
    with pytest.raises(hd_art_pack.HdArtPackError, match="loose files too"):
        hd_art_pack.check_release(out, "top/")
    listing = scales / "2x" / "listing.json"
    listing.write_bytes(listing.read_bytes() + b"\n")
    with pytest.raises(hd_art_pack.HdArtPackError, match="another listing.json"):
        hd_art_pack.release_files(scales, packs)


def test_the_module_is_the_same_everywhere():
    copies = [p for p in (ROOT / "work" / "hd_art_pack.py",) if p.is_file()]
    assert all(p.read_bytes() == (ROOT / "src" / "hd_art_pack.py").read_bytes() for p in copies)
