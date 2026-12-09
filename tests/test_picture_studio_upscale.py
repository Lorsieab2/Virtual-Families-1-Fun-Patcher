"""Picture Studio's waifu2x 2x / 4x and Upscaled Art 4x sizes (the owner, 2026-12-08: "implement the waifu2x upscaling
on the picture studio too!!!!!!!!!", "i dont need preview pics, just use waifu2x"; 2026-12-09: "make sure picture
studio can have the upscaled art too"), through the Fish and Plant Tycoon patcher's picture kit (src/picture_kit).

* The sizes' options; waifu2x missing says where to put it, before a file or folder is asked for.
* Upscaled Art 4x: a fake bundled art set (the kit's upscaled_art.json listing): the picture is drawn 4x, each cell
  cut from the 4x art at its rectangle x4 and placed at its place x4; a sheet with no 4x art, or one too big to read
  whole, is enlarged smoothly. The size is offered only while the art is there; the preview stays at game size.
* Save all with waifu2x: one waifu2x run for every picture (faked here), names kept apart.
* The real waifu2x (WAIFU2X_EXE, skipped without it): 2x and 4x keep the transparency.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import vf1_people_pictures as pp
import vf1_picture_image as pi
import vf1_picture_kit as kit
import vf1_picture_maker as pm
from vf1_picture_kit import studio, waifu2x
from test_picture_maker import _save, art, game, tk_root  # noqa: F401  (fixtures)
from test_vf1_save import villager_record

RED = (250, 0, 0, 255)
SPEC = {"view": "house", "female": True, "age": 600}


def test_the_size_options():
    assert pm.export_options("w2x2") == {"margin": pi.MARGIN, "waifu2x": 2}
    assert pm.export_options("w2x4", margin=False) == {"margin": 0, "waifu2x": 4}
    assert studio.SIZE_KEY == "art4" and studio.SIZE_LABEL == "Upscaled Art 4x"
    assert pm.export_options(studio.SIZE_KEY) == {"margin": pi.MARGIN * 4, "upscaled_art": True}
    assert pm.export_options("2x") == {"margin": pi.MARGIN, "scale": 2}


def _art_set(folder: Path, art: pp.Art, names: list[str]) -> Path:
    """A bundled 4x art set: each sheet 4x, its drawn pixels red (to tell them from the enlarged ones)."""
    listing = {}
    for name in names:
        small = art.image(name)
        big = small.scaled(4)
        for i in range(0, len(big.data), 4):
            if big.data[i + 3]:
                big.data[i:i + 4] = bytes(RED)
        (folder / "images").mkdir(parents=True, exist_ok=True)
        (folder / "images" / name).write_bytes(big.to_png())
        listing[f"images/{name}"] = {"file": f"images/{name}", "upscaled": [big.width, big.height]}
    (folder / "upscaled_art.json").write_text(json.dumps(listing), encoding="utf-8")
    return folder


@pytest.fixture
def art_set(tmp_path, monkeypatch, art):
    folder = _art_set(tmp_path / pm.kit.ART_NAME, art, ["female_actions00.png"])
    monkeypatch.setattr(kit, "upscaled_art_folder", lambda: folder)
    kit._listings.clear()
    yield folder
    kit._listings.clear()


def _reds(image: pi.Image) -> list[tuple[int, int]]:
    return [(i // 4 % image.width, i // 4 // image.width) for i in range(0, len(image.data), 4)
            if bytes(image.data[i:i + 4]) == bytes(RED)]


def test_upscaled_art_draws_each_cell_from_the_4x_art_in_its_place(art, art_set):
    small = pp.render(art, SPEC)
    assert not _reds(small)
    with studio.upscaled_art(art_set):
        assert studio.upscaling() == 4
        big = pp.render(art, SPEC)
    assert studio.upscaling() == 1
    assert (big.width, big.height) == (small.width * 4, small.height * 4)      # the game's layout, 4x
    reds = _reds(big)
    assert reds, "the body is cut from the 4x art"
    # placed at 4x its place: every red pixel sits over a pixel drawn at game size
    assert all(small.pixel(x // 4, y // 4)[3] for x, y in reds)
    # the rest (the head: no 4x art) enlarged smoothly: the whole picture keeps its place, 4x
    box, big_box = small.bbox(), big.bbox()
    assert box is not None and big_box is not None
    for k in range(4):
        assert abs(big_box[k] - 4 * box[k]) <= 4, (box, big_box)


def test_a_sheet_too_big_to_read_whole_is_enlarged_smoothly(art, art_set, monkeypatch):
    monkeypatch.setattr(kit, "ART4_MAX_PIXELS", 1)
    small = pp.render(art, SPEC)
    with studio.upscaled_art(art_set):
        big = pp.render(art, SPEC)
    assert (big.width, big.height) == (small.width * 4, small.height * 4) and not _reds(big)


def test_drawn_needs_the_art_and_draws_4x_once(art, monkeypatch):
    monkeypatch.setattr(kit, "upscaled_art_folder", lambda: None)
    assert pm.drawn({}, lambda: 7) == 7
    with pytest.raises(pi.PictureError):
        pm.drawn({"upscaled_art": True}, lambda: 7)


def test_save_all_runs_waifu2x_once_for_every_picture(tmp_path, monkeypatch):
    runs = []

    def fake(pictures, factor, exe=None):
        runs.append((sorted(pictures), factor))
        return {k: v.scaled(factor) for k, v in pictures.items()}
    monkeypatch.setattr(waifu2x, "upscale_many", fake)
    saver = pm.Saver({"margin": 0, "waifu2x": 2})
    dot = pi.Image(3, 2)
    dot.data[0:4] = bytes(RED)
    saver.add(dot, tmp_path / "a.png", "a")
    saver.add(dot, tmp_path / "a.png", "a again")                 # the same name, not written yet: kept apart
    assert not list(tmp_path.iterdir())                            # nothing written before waifu2x
    assert saver.finish() == []
    assert runs == [(["0", "1"], 2)]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a (2).png", "a.png"]
    out = pi.decode_png((tmp_path / "a.png").read_bytes())
    assert (out.width, out.height) == (2, 2)                       # cropped to the one pixel, then 2x


def test_save_all_reports_waifu2x_failing(tmp_path, monkeypatch):
    def broken(pictures, factor, exe=None):
        raise waifu2x.Waifu2xMissing("waifu2x is not installed")
    monkeypatch.setattr(waifu2x, "upscale_many", broken)
    saver = pm.Saver({"margin": 0, "waifu2x": 4})
    saver.add(pi.Image(2, 2), tmp_path / "b.png", "b")
    assert saver.finish() == ["b: waifu2x is not installed"] and not list(tmp_path.iterdir())


def _radios(widget):
    if widget.winfo_class() == "TRadiobutton":
        yield widget.cget("text")
    for child in widget.winfo_children():
        yield from _radios(child)


def test_the_window_offers_the_sizes(tk_root, game, tmp_path, monkeypatch):  # noqa: F811
    folder = tmp_path / "saves"
    _save(folder, 3, {0: villager_record(name="Ann", sex=1, age=500, head=3, body=4)})
    monkeypatch.setattr(kit, "upscaled_art_folder", lambda: None)
    maker = pm.open_window(tk_root, save_folders=[folder], game_folders=[game], hold=lambda _w: None)
    try:
        maker.quiet = True
        sizes = list(_radios(maker.window))
        assert "waifu2x 2x" in sizes and "waifu2x 4x" in sizes and studio.SIZE_LABEL not in sizes
        # no waifu2x: said before a file is asked for
        def missing(extra=None):
            raise waifu2x.Waifu2xMissing("waifu2x is not installed: put waifu2x-ncnn-vulkan (its exe and "
                                         "models-cunet folder) in a Tools\\waifu2x folder beside the patcher.")
        monkeypatch.setattr(waifu2x, "find_exe", missing)
        maker.size_var.set("w2x2")
        assert maker.save_png("custom") is None and "Tools\\waifu2x" in maker.last_message
    finally:
        maker.close()


def test_the_window_saves_upscaled_art_4x(tk_root, game, tmp_path, monkeypatch):  # noqa: F811
    art = pp.Art(game)
    art_folder = _art_set(tmp_path / kit.ART_NAME, art, ["female_actions00.png"])
    monkeypatch.setattr(kit, "upscaled_art_folder", lambda: art_folder)
    kit._listings.clear()
    folder = tmp_path / "saves"
    _save(folder, 3, {0: villager_record(name="Ann", sex=1, age=500, head=3, body=4)})
    maker = pm.open_window(tk_root, save_folders=[folder], game_folders=[game], hold=lambda _w: None)
    try:
        maker.quiet = True
        assert studio.SIZE_LABEL in list(_radios(maker.window))
        maker.set_custom(view="house", female=True)
        shown = maker.shown["custom"]
        one = pi.decode_png(maker.save_png("custom", str(tmp_path / "one.png")).read_bytes())
        maker.size_var.set(studio.SIZE_KEY)
        four = pi.decode_png(maker.save_png("custom", str(tmp_path / "four.png")).read_bytes())
        assert maker.shown["custom"] is shown or maker.shown["custom"].width == shown.width   # preview at game size
        assert studio.upscaling() == 1
        assert abs(four.width - 4 * one.width) <= 8 and abs(four.height - 4 * one.height) <= 8
        assert _reds(four)
    finally:
        maker.close()
        kit._listings.clear()


def test_every_picture_save_all_draws_upscaled_art_4x(tmp_path, monkeypatch):
    """The Every picture tab's Save all (save_arts) at Upscaled Art 4x: each cell from the 4x art, the margin 4x;
    the studio is back at game size afterwards."""
    import vf1_game_art as ga
    from test_game_art import _sheet
    game = tmp_path / "Virtual Families"
    (game / "Images").mkdir(parents=True)
    (game / "Images" / "toolbox.png").write_bytes(_sheet(7, 5, 1, 1, 3).to_png())
    files = ga.GameFiles(game)
    folder = tmp_path / kit.ART_NAME
    (folder / "images").mkdir(parents=True)
    big = files.image("toolbox.png").scaled(4)
    for i in range(0, len(big.data), 4):
        if big.data[i + 3]:
            big.data[i:i + 4] = bytes(RED)
    (folder / "images" / "toolbox.png").write_bytes(big.to_png())
    (folder / "upscaled_art.json").write_text(json.dumps(
        {"images/toolbox.png": {"file": "images/toolbox.png", "upscaled": [28, 20]}}), encoding="utf-8")
    monkeypatch.setattr(kit, "upscaled_art_folder", lambda: folder)
    kit._listings.clear()
    arts = [ga.Art("b", "Store", "Toolbox", (ga.whole("toolbox.png"),), True, "w")]
    options = pm.export_options(studio.SIZE_KEY)
    saved, failed, blank = pm.save_arts(files, arts, tmp_path / "out", options)
    assert (saved, failed, blank) == (1, [], 0) and studio.upscaling() == 1
    (png,) = (tmp_path / "out").rglob("*.png")
    out = pi.decode_png(png.read_bytes())
    small = files.image("toolbox.png").cropped(pi.MARGIN)
    assert (out.width, out.height) == (small.width * 4, small.height * 4)
    drawn = [bytes(out.data[i:i + 4]) for i in range(0, len(out.data), 4) if out.data[i + 3]]
    assert drawn and all(p == bytes(RED) for p in drawn)
    kit._listings.clear()


def _real_waifu2x() -> Path:
    value = os.environ.get("WAIFU2X_EXE")
    if not value or not Path(value).is_file():
        pytest.skip("set WAIFU2X_EXE to waifu2x-ncnn-vulkan.exe (with its models-cunet folder)")
    return Path(value)


@pytest.mark.parametrize("factor", [2, 4])
def test_the_real_waifu2x_keeps_the_transparency(factor):
    _real_waifu2x()
    image = pi.Image(12, 10)
    for y in range(2, 8):
        for x in range(3, 9):
            at = (y * image.width + x) * 4
            image.data[at:at + 4] = bytes((40, 160, 90, 255))
    out = pi.export(image, margin=2, waifu2x=factor)
    cropped = image.cropped(2)
    assert (out.width, out.height) == (cropped.width * factor, cropped.height * factor)
    assert out.pixel(0, 0)[3] == 0 and out.pixel(out.width - 1, out.height - 1)[3] == 0
    middle = out.pixel(out.width // 2, out.height // 2)
    assert middle[3] == 255 and abs(middle[1] - 160) < 24
