"""HD art over the size gate, in Virtual Families 1's release (tools/package_release.py with tools/hd_art_zips.py) and
in the patcher (the ready check, the Upscaling tab's "(art not downloaded: ...)" and the Run Log). Small synthetic art
and a lowered gate: never a real 2 GB zip."""
import hashlib
import json
import tkinter as tk
import zipfile
from argparse import Namespace
from pathlib import Path

import pytest

import hd_art_zips as hz
import package_release
import vf1_patcher as vp
import vf1_patcher_gui as gui
import vf1_window_text as wt

VERSION = "1.14"
TOP = f"Virtual-Families-1-Fun-Patcher-{VERSION}"
FILES = vp.BUNDLE_FOLDER
PARTS = [f"{TOP}-HD-Art-vf1-4x-part-{n}-of-2.zip" for n in (1, 2)]


def _art(root: Path, scale: int, sizes: dict[str, int]) -> None:
    art = root / f"{scale}x"
    art.mkdir(parents=True)
    pictures = []
    for n, (name, size) in enumerate(sorted(sizes.items())):
        (art / name).write_bytes(bytes([n + scale]) * size)
        pictures.append({"source": f"Images/{name}", "file": name, "kind": "grid", "logical_w": 8, "logical_h": 8,
                         "texture_w": 8 * scale, "texture_h": 8 * scale,
                         "png_sha256": hashlib.sha256((art / name).read_bytes()).hexdigest()})
    (art / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf1",
                                                  "scale": scale, "pictures": pictures}), encoding="utf-8")


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    """A release build's inputs (stand-in DLLs and payload), synthetic art and a gate for it: the patcher zip with
    its 2x art just fits; the 4x art (three pictures, the largest first) does not, and needs two parts."""
    tmp_path = tmp_path_factory.mktemp("inputs")
    dll = tmp_path / "vf1fun.dll"
    dll.write_bytes(b"MZ stand-in vf1fun.dll")
    (tmp_path / vp.SAVE_FOLDER_DLL).write_bytes(b"MZ stand-in save folder DLL")
    payload = tmp_path / "payload"
    for setting in package_release.load_manifest()["settings"]:
        for row in setting.get("files", []):
            (payload / row["source"]).parent.mkdir(parents=True, exist_ok=True)
            (payload / row["source"]).write_bytes(b"stand-in for " + row["source"].encode())
    art = tmp_path / "art"
    _art(art, 2, {"Images__a.png.png": 3000})
    out = package_release.build(VERSION, dll, tmp_path / "measure", payload, art_root=art)
    with zipfile.ZipFile(out) as z:                     # the patcher zip's room, measured as the build measures it
        gate = hz.zip_bound({i.filename: i.file_size for i in z.infolist()}) + 1000
    _art(art, 4, {"Images__a.png.png": gate * 45 // 100, "Images__b.png.png": gate * 40 // 100,
                  "Images__c.png.png": gate * 35 // 100})
    return dll, payload, art, gate


@pytest.fixture
def release(inputs, tmp_path):
    dll, payload, art, gate = inputs

    def build(out):
        return package_release.build(VERSION, dll, out, payload, art_root=art)
    return build, gate


def _members(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        return z.namelist()


def _over_4x(monkeypatch, gate: int) -> None:
    """The gate lowered: the patcher zip passes it only without its 4x art, which then needs two parts."""
    monkeypatch.setattr(hz, "GATE", gate)


def test_by_default_the_art_ships_inside_the_patcher_zip(release, tmp_path):
    build, _gate = release
    out = build(tmp_path / "zip")
    names = _members(out)
    assert f"{TOP}/{FILES}/hd_art/4x/Images__a.png.png" in names and f"{TOP}/{FILES}/hd_art/2x/listing.json" in names
    assert sorted(p.name for p in out.parent.iterdir()) == [out.name]          # no HD art zips
    with zipfile.ZipFile(out) as z:
        manifest = json.loads(z.read(f"{TOP}/{FILES}/manifest.json"))
        readme = z.read(f"{TOP}/README-{VERSION}-PATCHER.txt").decode("utf-8")
    assert "hd_art_downloads" not in manifest and "HD-Art" not in readme


def test_over_the_gate_4x_moves_out_into_parts_named_for_the_release(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    names = _members(out)
    assert not [n for n in names if "/hd_art/4x/" in n]                       # 4x is out ...
    assert f"{TOP}/{FILES}/hd_art/2x/Images__a.png.png" in names               # ... 2x stays inside
    assert sorted(p.name for p in out.parent.iterdir()) == sorted([out.name, *PARTS])
    for part in PARTS:
        members = _members(out.parent / part)
        assert "hd_art/4x/listing.json" in members                             # the patcher zip's paths, from
        assert all(m.startswith("hd_art/4x/") for m in members)                # the patcher folder
    assert "hd_art/4x/Images__a.png.png" in _members(out.parent / PARTS[0])    # the largest file first


def test_the_release_manifest_lists_each_part_with_its_size_and_sha256(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    with zipfile.ZipFile(out) as z:
        manifest = json.loads(z.read(f"{TOP}/{FILES}/manifest.json"))
    rows = manifest["hd_art_downloads"]
    assert [r["name"] for r in rows] == PARTS
    for row in rows:
        data = (out.parent / row["name"]).read_bytes()
        assert row["scale"] == 4 and row["size"] == len(data) and row["sha256"] == hashlib.sha256(data).hexdigest()
        assert sorted(row["files"]) == sorted(_members(out.parent / row["name"]))


def test_the_release_notes_say_download_every_part_and_extract_all(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    with zipfile.ZipFile(out) as z:
        readme = z.read(f"{TOP}/README-{VERSION}-PATCHER.txt").decode("utf-8")
    assert "download every part for 4x and extract all into the patcher folder" in readme
    assert all(part in readme for part in PARTS) and FILES in readme


def test_the_build_runs_the_smoke_check_and_refuses_a_bad_release(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    real_write = hz.write

    def short_write(*args, **kwargs):                  # a part that loses a file: the parts are not the listing
        records = real_write(*args, **kwargs)
        path = Path(args[2]) / records[1]["name"]
        with zipfile.ZipFile(path) as z:
            kept = {n: z.read(n) for n in z.namelist()[:-1]}
        with zipfile.ZipFile(path, "w") as z:
            for n, data in kept.items():
                z.writestr(n, data)
        records[1].update(size=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                          files={n: {"size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in kept.items()})
        return records
    monkeypatch.setattr(hz, "write", short_write)
    with pytest.raises(SystemExit, match="HD art"):
        build(tmp_path / "zip")


def test_the_build_refuses_a_patcher_zip_over_the_gate(release, tmp_path, monkeypatch):
    build, _gate = release
    monkeypatch.setattr(hz, "GATE", 30000)
    with pytest.raises(SystemExit, match="even without its HD art"):
        build(tmp_path / "zip")


def _extract(out: Path, parts: list[str]) -> Path:
    folder = out.parent / "x"
    with zipfile.ZipFile(out) as z:
        z.extractall(folder)
    files = folder / TOP / FILES
    for part in parts:                                  # "extract all into the patcher folder"
        with zipfile.ZipFile(out.parent / part) as z:
            z.extractall(files)
    return files


def test_the_ready_check_waits_for_every_part(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    folder = _extract(out, [])
    assert vp.hd_art_missing(4, folder) == PARTS                        # none in: every part named
    assert vp.hd_art_missing(2, folder) == []                           # 2x is inside the patcher zip
    _extract(out, PARTS[:1])
    assert vp.hd_art_missing(4, folder) == PARTS                        # one of two: still every part named
    _extract(out, PARTS)
    assert vp.hd_art_missing(4, folder) == []
    picture = folder / "hd_art" / "4x" / "Images__c.png.png"
    data = picture.read_bytes()
    picture.write_bytes(bytes([data[0] ^ 1]) + data[1:])                 # same size, damaged
    assert vp.hd_art_missing(4, folder) == PARTS


def test_the_ready_check_hashes_once_then_trusts_size_and_time(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    folder = _extract(out, PARTS)
    hashed = []
    real = vp._hd_art_sha256
    monkeypatch.setattr(vp, "_hd_art_sha256", lambda path: hashed.append(path.name) or real(path))
    assert vp.hd_art_missing(4, folder) == [] and len(hashed) == 4      # listing.json and three pictures
    hashed.clear()
    vp._HD_ART_HASHES.clear()                                           # a new run: the cache file is read
    assert vp.hd_art_missing(4, folder) == [] and hashed == []
    picture = folder / "hd_art" / "4x" / "Images__b.png.png"
    picture.write_bytes(picture.read_bytes())                           # touched: hashed again, still the same
    import os
    os.utime(picture, ns=(picture.stat().st_atime_ns, picture.stat().st_mtime_ns + 10_000_000))
    assert vp.hd_art_missing(4, folder) == [] and hashed == ["Images__b.png.png"]


def test_the_quick_check_never_hashes(release, tmp_path, monkeypatch):
    build, gate = release
    _over_4x(monkeypatch, gate)
    out = build(tmp_path / "zip")
    folder = _extract(out, PARTS)
    monkeypatch.setattr(vp, "_hd_art_sha256", lambda path: pytest.fail("hashed"))
    assert vp.hd_art_missing(4, folder, hash_files=False) == []
    (folder / "hd_art" / "4x" / "Images__b.png.png").unlink()
    assert vp.hd_art_missing(4, folder, hash_files=False) == PARTS


def test_hd_stays_off_and_the_run_log_names_the_parts(monkeypatch):
    monkeypatch.setattr(vp, "hd_art_missing", lambda scale, folder=None, hash_files=True: PARTS if scale == 4 else [])
    lines = []
    args = Namespace(sharp_picture_hd=4, progress_callback=lines.append)
    assert vp.sharp_picture_hd_choice(args, None) == 0                  # HD stays off: no HDScale written
    assert lines == [f"HD Graphics: 4x HD Graphics (art not downloaded: {', '.join(PARTS)}). HD Graphics stays off "
                     "until every part is extracted into the patcher folder."]
    old = vp.sharp_picture_ini("ai-4k", "bars", 50, 4)                   # the folder's own 4x, kept: off too
    assert vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=None, progress_callback=lines.append), old) == 0
    args = Namespace(sharp_picture_hd=2, progress_callback=lines.append)
    assert vp.sharp_picture_hd_choice(args, None) == 2 and len(lines) == 2


def test_a_scale_in_one_zip_names_that_zip_never_every_part(monkeypatch):
    one = f"{TOP}-HD-Art-vf1-4x.zip"
    monkeypatch.setattr(vp, "hd_art_missing", lambda scale, folder=None, hash_files=True: [one] if scale == 4 else [])
    lines = []
    assert vp.sharp_picture_hd_choice(Namespace(sharp_picture_hd=4, progress_callback=lines.append), None) == 0
    assert lines == [f"HD Graphics: 4x HD Graphics (art not downloaded: {one}). HD Graphics stays off until it is "
                     "extracted into the patcher folder."]
    assert wt.T(gui.PICTURE_HD_NOT_DOWNLOADED, scale=4, parts=one) == f"4x HD Graphics (art not downloaded: {one})"


def test_a_planner_bug_does_not_fool_the_smoke_check(release, tmp_path, monkeypatch):
    """The smoke check reads the zips and the listing itself: a plan that leaves a file out of every part (and a
    release manifest that agrees with the zips written from it) is still refused."""
    build, gate = release
    _over_4x(monkeypatch, gate)
    real_plan = hz.plan

    def buggy_plan(*args, **kwargs):
        plan = real_plan(*args, **kwargs)
        plan["zips"][-1]["members"].pop()
        return plan
    monkeypatch.setattr(hz, "plan", buggy_plan)
    with pytest.raises(SystemExit, match="Images__c.png.png"):
        build(tmp_path / "zip")
    assert not list((tmp_path / "zip").glob("*.zip"))                  # nothing left looking released


def test_in_the_repository_nothing_is_a_download(tmp_path):
    assert vp.hd_art_downloads() == []                                   # patcher/manifest.json: no parts
    assert vp.hd_art_missing(4) == [] and vp.hd_art_missing(2) == []


def test_the_message_is_window_text_and_the_run_log_has_its_english():
    assert isinstance(gui.PICTURE_HD_NOT_DOWNLOADED, wt.Text)
    assert gui.PICTURE_HD_NOT_DOWNLOADED.name == "gui.upscaling.hd_not_downloaded"
    assert str(gui.PICTURE_HD_NOT_DOWNLOADED) == vp.HD_ART_NOT_DOWNLOADED
    assert gui.PICTURE_HD_NOT_DOWNLOADED in gui.UPSCALING_TEXTS
    assert wt.T(gui.PICTURE_HD_NOT_DOWNLOADED, scale=4, parts="A.zip, B.zip") == \
        "4x HD Graphics (art not downloaded: A.zip, B.zip)"
    strings = json.loads((Path(package_release.ROOT) / "data" / "vf1_window_strings.json").read_text(encoding="utf-8"))
    assert "(art not downloaded: {parts})" in json.dumps(strings)


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def _texts(widget) -> list[str]:
    out = []
    for child in widget.winfo_children():
        try:
            out.append(str(child.cget("text")))
        except tk.TclError:
            pass
        out += _texts(child)
    return out


def test_the_upscaling_tab_shows_art_not_downloaded_under_hd_graphics(tk_root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(vp, "hd_art_missing", lambda scale, folder=None, hash_files=True: PARTS if scale == 4 else [])
    top = tk.Toplevel(tk_root)
    top.withdraw()
    try:
        window = gui.VF1PatcherGUI(top)
        window._open_work_wait = lambda label: None
        shown = _texts(window.upscaling_hd_frame)
        assert f"4x HD Graphics (art not downloaded: {', '.join(PARTS)})" in shown
        assert not [t for t in shown if t.startswith("2x HD Graphics (art")]
    finally:
        for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
            tk_root.tk.call("after", "cancel", pending)
        top.destroy()
