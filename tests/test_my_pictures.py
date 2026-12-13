"""The Picture Maker's My pictures tab (patcher/vf1_my_pictures.py, patcher/vf1_my_pictures_tab.py): the player's
own picture in place of one of the game's, kept in the patcher's own folder, put into a modded copy with the
original kept, put back exactly, and kept across a re-patch. Every game folder here is made in tmp."""
import json
import random
import tkinter as tk
from pathlib import Path

import pytest

import vf1_jpeg
import vf1_my_pictures as mp
import vf1_patcher as vp
import vf1_picture_image as pi


def solid(w, h, rgba):
    return pi.Image(w, h, bytes(rgba) * (w * h))


def noisy(w, h, seed=1):
    rng = random.Random(seed)
    img = pi.Image(w, h)
    for i in range(w * h):
        img.data[i * 4:i * 4 + 4] = bytes((rng.randrange(256), rng.randrange(256), rng.randrange(256), 255))
    return img


@pytest.fixture
def modded(tmp_path) -> Path:
    """A stand-in modded game folder: a PNG sheet of 10 cells (the bird house strip), a map tile (.jpg),
    a picture in a subfolder and one in Images\\DRM (never offered)."""
    game = tmp_path / "Virtual Families - Modded"
    images = game / "Images"
    (images / "DRM").mkdir(parents=True)
    (game / vp.PATCHER_FOLDER).mkdir()
    (images / "birdhStrip1.png").write_bytes(solid(40, 6, (1, 2, 3, 255)).to_png())
    (images / "MapX0Y0.jpg").write_bytes(mp.encode_jpeg(solid(16, 16, (200, 100, 50, 255))))
    (images / "Extra").mkdir()
    (images / "Extra" / "thing.png").write_bytes(solid(5, 5, (9, 9, 9, 255)).to_png())
    (images / "DRM" / "page.png").write_bytes(solid(5, 5, (0, 0, 0, 255)).to_png())
    return game


def visible(img):
    """The picture with every fully clear pixel made (0, 0, 0, 0): what it looks like, nothing else."""
    out = img.copy()
    for i in range(0, len(out.data), 4):
        if out.data[i + 3] == 0:
            out.data[i:i + 4] = bytes(4)
    return out


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


# ------------------------------------------------------------------ the JPEG writer

def test_the_jpeg_writer_round_trips_through_the_games_decoder():
    for w, h in ((1, 1), (13, 7), (64, 40)):
        picture = noisy(w, h, seed=w)
        data = mp.encode_jpeg(picture, 100)
        assert mp.picture_kind(data) == "jpeg" and mp.picture_size(data) == (w, h)
        back = vf1_jpeg.decode(data)                       # libjpeg 9's own decoding (tests/test_jpeg_decoder.py)
        assert (back.width, back.height) == (w, h)
        assert max(abs(a - b) for a, b in zip(picture.data, back.data)) <= 6
    flat = vf1_jpeg.decode(mp.encode_jpeg(solid(16, 16, (10, 200, 30, 255))))
    assert flat.pixel(7, 7) == (10, 200, 30, 255)


def test_picture_sizes_and_kinds():
    assert mp.picture_size(solid(7, 3, (0, 0, 0, 0)).to_png()) == (7, 3)
    with pytest.raises(mp.MyPicturesError, match="PNG and JPEG"):
        mp.picture_size(b"GIF89a....")
    with pytest.raises(mp.MyPicturesError):
        mp.read_picture(b"BM not a picture")


# ------------------------------------------------------------------ fitting and making

def test_fits():
    wide = solid(20, 10, (255, 0, 0, 255))
    fitted = mp.fit_picture(wide, 10, 10, "fit")
    assert fitted.bbox() == (0, 2, 10, 7)                  # 10 x 5 in the middle, clear above and below
    assert mp.fit_picture(wide, 10, 10, "fill").bbox() == (0, 0, 10, 10)
    assert mp.fit_picture(wide, 7, 30, "stretch").bbox() == (0, 0, 7, 30)
    assert mp.fit_picture(solid(2, 2, (1, 1, 1, 255)), 6, 6, "centre").bbox() == (2, 2, 4, 4)
    crisp = mp.fit_picture(pi.Image(2, 1, bytes((255, 0, 0, 255, 0, 0, 255, 255))), 4, 2, "stretch")
    assert crisp.pixel(1, 1) == (255, 0, 0, 255) and crisp.pixel(2, 0) == (0, 0, 255, 255)   # whole steps stay crisp


def test_make_into_one_cell_or_over_the_game(modded):
    strip = mp.slot_for(modded, "Images/birdhStrip1.png")
    assert (strip.columns, strip.rows) == (10, 1) and len(strip.cells()) == 10 and strip.cells()[3] == (12, 0, 4, 6)
    now = mp.current_picture(modded, strip)
    red = solid(4, 6, (255, 0, 0, 255))
    one = mp.make_picture(strip, now, red, cell=3, fit="stretch")
    assert one.pixel(13, 2) == (255, 0, 0, 255) and one.pixel(0, 0) == (1, 2, 3, 255)  # the other cells kept
    whole = mp.make_picture(strip, now, solid(1, 1, (0, 0, 0, 0)), fit="stretch")
    assert whole.bbox() is None                               # replace: clear where yours is clear
    over = mp.make_picture(strip, now, solid(1, 1, (0, 0, 0, 0)), fit="stretch", over=True)
    assert over == now
    tile = mp.slot_for(modded, "Images/MapX0Y0.jpg")
    made = mp.make_picture(tile, mp.current_picture(modded, tile), solid(4, 4, (0, 0, 255, 255)), fit="centre")
    assert made.pixel(0, 0)[3] == 255 and made.pixel(8, 8) == (0, 0, 255, 255)   # a .jpg is always over the game's
    with pytest.raises(mp.MyPicturesError):
        mp.make_picture(strip, now, red, cell=10)


def test_the_slots(modded):
    rels = [s.rel for s in mp.slots(modded)]
    assert rels == ["Images/birdhStrip1.png", "Images/Extra/thing.png", "Images/MapX0Y0.jpg"]
    groups = {s.rel: s.group for s in mp.slots(modded)}
    assert groups["Images/MapX0Y0.jpg"] == "The house's map tiles" and groups["Images/Extra/thing.png"] == "Extra"
    for bad in ("Images/../x.png", "Sounds/a.png", "Images/DRM/page.png", "Images/a.bmp", "C:/Images/a.png"):
        with pytest.raises(mp.MyPicturesError):
            mp.slot_rel(bad)


# ------------------------------------------------------------------ the library

def test_keep_and_forget_never_delete(tmp_path):
    library = tmp_path / "My Pictures"
    first, second = solid(5, 5, (1, 1, 1, 255)).to_png(), solid(5, 5, (2, 2, 2, 255)).to_png()
    mp.keep(library, "Images/Extra/thing.png", first)
    mp.keep(library, "Images/Extra/thing.png", second)
    assert (library / "Images" / "Extra" / "thing.png").read_bytes() == second
    assert [p.read_bytes() for p in (library / mp.EARLIER).rglob("*.png")] == [first]
    moved = mp.forget(library, "Images/Extra/thing.png")
    assert moved.read_bytes() == second and mp.REMOVED in moved.parts
    assert mp.library_pictures(library) == {} and mp.forget(library, "Images/Extra/thing.png") is None
    with pytest.raises(mp.MyPicturesError, match="JPEG"):
        mp.keep(library, "Images/MapX0Y0.jpg", first)          # a .jpg slot takes a JPEG file


# ------------------------------------------------------------------ installing and putting back

def test_install_and_put_back_restore_every_byte(modded, tmp_path):
    library = tmp_path / "My Pictures"
    before = files(modded)
    mine = solid(40, 6, (9, 8, 7, 255)).to_png()
    mp.keep(library, "Images/birdhStrip1.png", mine)
    mp.keep(library, "Images/Extra/thing.png", solid(6, 6, (1, 1, 1, 255)).to_png())     # the wrong size
    mp.keep(library, "Images/Nowhere.png", solid(2, 2, (1, 1, 1, 255)).to_png())
    result = mp.install(modded, library)
    assert result.done == ["Images/birdhStrip1.png"]
    assert {rel for rel, _why in result.skipped} == {"Images/Extra/thing.png", "Images/Nowhere.png"}
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == mine
    assert (modded / mp.ORIGINALS / "Images" / "birdhStrip1.png").read_bytes() == before["Images/birdhStrip1.png"]
    assert mp.installed_slots(modded) == ["Images/birdhStrip1.png"]
    assert mp.install(modded, library).done == ["Images/birdhStrip1.png"]                # again: no change
    assert (modded / mp.ORIGINALS / "Images" / "birdhStrip1.png").read_bytes() == before["Images/birdhStrip1.png"]
    back = mp.put_back(modded)
    assert back.done == ["Images/birdhStrip1.png"] and mp.installed_slots(modded) == []
    after = {k: v for k, v in files(modded).items() if not k.startswith(mp.RECORD_DIR)}
    assert after == before


def test_a_file_changed_since_is_left_alone(modded, tmp_path):
    library = tmp_path / "My Pictures"
    mp.keep(library, "Images/birdhStrip1.png", solid(40, 6, (9, 8, 7, 255)).to_png())
    mp.install(modded, library)
    someone_else = solid(40, 6, (5, 5, 5, 255)).to_png()
    (modded / "Images" / "birdhStrip1.png").write_bytes(someone_else)
    result = mp.put_back(modded)
    assert result.done == [] and "changed since" in result.skipped[0][1]
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == someone_else
    assert mp.installed_slots(modded) == ["Images/birdhStrip1.png"]           # still on the record


def test_only_a_modded_copy_is_changed(tmp_path):
    vanilla = tmp_path / "Virtual Families"
    (vanilla / "Images").mkdir(parents=True)
    (vanilla / "Images" / "a.png").write_bytes(solid(2, 2, (1, 1, 1, 255)).to_png())
    library = tmp_path / "My Pictures"
    mp.keep(library, "Images/a.png", solid(2, 2, (3, 3, 3, 255)).to_png())
    before = files(vanilla)
    with pytest.raises(mp.MyPicturesError, match="modded"):
        mp.install(vanilla, library)
    assert files(vanilla) == before


def test_patching_puts_them_back_and_in_again(modded, tmp_path):
    library = tmp_path / "My Pictures"
    mine = solid(40, 6, (9, 8, 7, 255)).to_png()
    mp.keep(library, "Images/birdhStrip1.png", mine)
    mp.install(modded, library)
    original = (modded / mp.ORIGINALS / "Images" / "birdhStrip1.png").read_bytes()
    assert mp.hold_for_patching(modded, dry_run=True) == {}                      # a dry run changes nothing
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == mine
    held = mp.hold_for_patching(modded)
    assert list(held) == ["Images/birdhStrip1.png"]
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == original     # what the patcher wrote
    patched = solid(40, 6, (4, 4, 4, 255)).to_png()                            # the patch changes the file
    (modded / "Images" / "birdhStrip1.png").write_bytes(patched)
    assert mp.after_patching(modded, held, library).done == list(held)
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == mine
    assert (modded / mp.ORIGINALS / "Images" / "birdhStrip1.png").read_bytes() == patched
    mp.put_back(modded)
    assert (modded / "Images" / "birdhStrip1.png").read_bytes() == patched


SLOT, SIZE = "Images/birdhStrip1.png", (40, 6)


def test_the_installed_bytes_are_held_not_the_librarys(modded, tmp_path):
    """Keeping a new picture without installing it never changes what a patch puts back in."""
    library = tmp_path / "My Pictures"
    a, b = solid(*SIZE, (9, 8, 7, 255)).to_png(), solid(*SIZE, (1, 1, 1, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    mp.keep(library, SLOT, b)                                      # kept, not installed
    held = mp.hold_for_patching(modded)
    assert mp.read_record(modded)[mp.key(SLOT)]["held"] is True
    assert (modded / mp.ORIGINALS / SLOT).read_bytes() == a       # the installed bytes, held
    mp.after_patching(modded, held, library)
    assert (modded / SLOT).read_bytes() == a
    mp.hold_for_patching(modded)
    mp.forget(library, SLOT)                                       # removed from the library while held
    assert mp.after_patching(modded, [SLOT]).done == [SLOT] and (modded / SLOT).read_bytes() == a


def test_a_locked_slot_loses_nothing(modded, tmp_path, monkeypatch):
    """The swap writes the new copy beside the old one first: if the slot cannot be written, both files are as
    they were; a swap stopped half way is finished from the files alone."""
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    original = (modded / mp.ORIGINALS / SLOT).read_bytes()
    real = mp._atomic_write

    def locked(path, data):
        if Path(path) == modded / Path(SLOT):
            raise PermissionError("the game has it open")
        real(path, data)
    monkeypatch.setattr(mp, "_atomic_write", locked)
    assert mp.hold_for_patching(modded) == {}
    assert (modded / SLOT).read_bytes() == a and (modded / mp.ORIGINALS / SLOT).read_bytes() == original
    assert not list((modded / mp.ORIGINALS).rglob("*" + mp.SWAPPING))
    monkeypatch.setattr(mp, "_atomic_write", real)
    # Stopped after the slot was written, before the copy took its place (and before the record said held):
    store = modded / mp.ORIGINALS / SLOT
    real(store.with_name(store.name + mp.SWAPPING), a)
    real(modded / SLOT, original)
    held = mp.hold_for_patching(modded)
    assert held == {SLOT: a} and (modded / SLOT).read_bytes() == original and store.read_bytes() == a
    # Stopped after the picture went back in, before the record said so:
    real(modded / SLOT, a)
    store.write_bytes(original)
    assert mp.put_back(modded).done == [SLOT] and (modded / SLOT).read_bytes() == original


def test_a_retry_after_a_lost_record_keeps_the_original(modded, tmp_path, monkeypatch):
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    original = (modded / SLOT).read_bytes()
    mp.keep(library, SLOT, a)

    def locked(*_a, **_k):
        raise PermissionError("installed.json is open")
    monkeypatch.setattr(mp, "_write_record", locked)
    with pytest.raises(PermissionError):
        mp.install(modded, library)
    monkeypatch.undo()
    assert (modded / SLOT).read_bytes() == a and mp.installed_slots(modded) == []
    assert mp.install(modded, library).done == [SLOT]                         # the retry
    assert (modded / mp.ORIGINALS / SLOT).read_bytes() == original
    assert mp.put_back(modded).done == [SLOT] and (modded / SLOT).read_bytes() == original


def test_a_held_folder_is_complete_and_finishes(modded, tmp_path):
    """A folder left held (a patch that stopped, or a backup restored from the moment of holding) says so in its
    record, and the next install or put back finishes it."""
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    original = (modded / mp.ORIGINALS / SLOT).read_bytes()
    mp.hold_for_patching(modded)
    assert (modded / SLOT).read_bytes() == original
    assert list(mp.hold_for_patching(modded)) == [SLOT]                  # holding again changes nothing
    assert (modded / SLOT).read_bytes() == original and (modded / mp.ORIGINALS / SLOT).read_bytes() == a
    assert mp.install(modded, library).done == [SLOT] and (modded / SLOT).read_bytes() == a
    mp.hold_for_patching(modded)
    back = mp.put_back(modded)
    assert back.done == [SLOT] and (modded / SLOT).read_bytes() == original and mp.installed_slots(modded) == []
    taken = list((modded / mp.RECORD_DIR / "Taken out").rglob("*.*"))
    assert [p.read_bytes() for p in taken] == [a]                  # your copy moved aside, not deleted


def test_the_engine_holds_and_returns_them(workdir, vanilla_unchanged):
    """A real re-patch of a modded folder: the player's picture over a Custom Map/Game Images tile survives
    turning that setting off and on, and the originals always end up where the patcher expects them."""
    out = workdir / "out"
    library = workdir / "My Pictures"
    args = dict(manifest=workdir / "patcher" / "manifest.json", my_pictures_dir=library)

    def apply(**kw):
        from test_engine import ns
        a = ns(**args, **kw)
        assert vp.apply_manifest(a) == 0
        return a.last_apply_summary
    apply(game_dir=vanilla_unchanged, output_dir=out)
    tile = out / "Images" / "MapX0Y0.jpg"
    custom = tile.read_bytes()                               # the stand-in Custom Map/Game Images tile
    vanilla_tile = (vanilla_unchanged / "Images" / "MapX0Y0.jpg").read_bytes()
    assert custom != vanilla_tile
    mine = mp.encode_jpeg(solid(*mp.picture_size(vanilla_tile), (0, 0, 255, 255)))
    mp.keep(library, "Images/MapX0Y0.jpg", mine)
    # The stand-in tile is not a picture, so its size cannot match: the slot is installed over the game's own.
    apply(output_dir=out, disable=["CustomMapImages"])
    assert tile.read_bytes() == vanilla_tile
    assert mp.install(out, library).done == ["Images/MapX0Y0.jpg"] and tile.read_bytes() == mine
    summary = apply(output_dir=out, disable=["CustomMapImages"])                    # a reconfigure
    assert tile.read_bytes() == mine and mp.installed_slots(out) == ["Images/MapX0Y0.jpg"]
    assert summary["mode"] == "existing_modded_output"
    apply(output_dir=out, enable=["CustomMapImages"])                                # the setting back on
    assert tile.read_bytes() == custom                       # the patch's own (stand-in) tile is not a picture,
    row = mp.read_record(out)[mp.key("Images/MapX0Y0.jpg")]    # so yours could not go over it: it stays held
    assert row["held"] is True and (out / mp.ORIGINALS / "Images" / "MapX0Y0.jpg").read_bytes() == mine
    apply(output_dir=out, disable=["CustomMapImages"])
    assert tile.read_bytes() == mine                         # back in once the game's picture fits again
    apply(game_dir=vanilla_unchanged, output_dir=out, disable=["CustomMapImages"])     # a full rebuild
    assert tile.read_bytes() == mine
    # Restore Backup of a run that held the picture: the folder comes back held, complete, and finishes.
    summary = apply(output_dir=out, disable=["CustomMapImages"])
    assert tile.read_bytes() == mine
    assert vp.restore_backup(ns_restore(summary["backup_dir"])) == 0
    assert mp.read_record(out)[mp.key("Images/MapX0Y0.jpg")].get("held") is True
    assert (out / mp.ORIGINALS / "Images" / "MapX0Y0.jpg").read_bytes() == mine
    apply(output_dir=out, disable=["CustomMapImages"])
    assert tile.read_bytes() == mine and mp.read_record(out)[mp.key("Images/MapX0Y0.jpg")].get("held") is None
    mp.put_back(out)
    assert tile.read_bytes() == vanilla_tile
    assert (out / vp.original_store_rel("Images/MapX0Y0.jpg")).exists() is False


def ns_restore(backup_dir):
    from test_engine import ns
    return ns(backup_dir=backup_dir, force_game_dir=False)


# ------------------------------------------------------------------ the tab

@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def test_the_tab(tk_root, modded, tmp_path):
    import vf1_picture_maker as pm
    picture = tmp_path / "mine.png"
    picture.write_bytes(solid(8, 3, (0, 255, 0, 255)).to_png())
    maker = pm.PictureMaker(tk_root, game_folders=[modded])
    try:
        maker.quiet = True
        assert [maker.notebook.tab(t, "text") for t in maker.notebook.tabs()][-1] == "My pictures"
        tab = maker.my_pictures
        tab.library = tmp_path / "My Pictures"
        maker.game_var.set(str(modded))
        tab.fill()
        assert sorted(s.rel for s in tab.slot_nodes.values()) == ["Images/Extra/thing.png", "Images/MapX0Y0.jpg",
                                                                    "Images/birdhStrip1.png"]
        assert "modded copy" in tab.info_var.get()
        assert tab.keep() is None and "make yours first" in maker.last_message
        slot = tab.select_slot("Images/birdhStrip1.png")
        assert len(tab.cell_box.cget("values")) == 11
        tab.choose_file(str(picture))
        tab.cell_var.set(tab.cell_box.cget("values")[2])                  # cell 2
        tab.fit_var.set(dict(mp.FITS)["stretch"])
        tab.refresh()
        assert tab.made.pixel(5, 1) == (0, 255, 0, 255) and tab.made.pixel(0, 0) == (1, 2, 3, 255)
        kept = tab.keep()
        assert kept.is_file() and pi.decode_png(kept.read_bytes()) == tab.made
        node = next(n for n, s in tab.slot_nodes.items() if s.rel == slot.rel)
        assert tab.tree.set(node, "yours") == "kept"
        copied = []
        maker.copy_again = lambda: copied.append(True)     # Picture Studio's copy of the pictures is made again
        before = files(modded)
        maker.answer = False                               # No: nothing is written, nothing is said
        said = maker.last_message
        assert tab.install() is None and files(modded) == before and copied == [] and maker.last_message == said
        assert maker.asked == [f"Put your kept pictures into the game folder {modded}?\n\nThe game's own pictures "
                               "they replace are kept, and \"Put the game's pictures back\" returns them."]
        maker.answer = True
        result = tab.install()
        assert len(maker.asked) == 2
        assert result.done == ["Images/birdhStrip1.png"] and "next start" in maker.last_message
        assert copied == [True]
        assert (modded / "Images" / "birdhStrip1.png").read_bytes() == kept.read_bytes()
        node = next(n for n, s in tab.slot_nodes.items() if s.rel == slot.rel)
        assert tab.tree.set(node, "yours") == "in this folder"
        tab.select_slot("Images/MapX0Y0.jpg")
        assert str(tab.over_check.cget("state")) == "disabled"
        tab.source_var.set("tab")
        tab.refresh()
        assert tab.made is None                                           # no picture on Make your own here
        back = tab.put_back()
        assert back.done == ["Images/birdhStrip1.png"] and copied == [True, True]
        assert pi.decode_png((modded / "Images" / "birdhStrip1.png").read_bytes()) == solid(40, 6, (1, 2, 3, 255))
        # A picture made on another tab since is the one shown when My pictures is shown again.
        tab.select_slot("Images/birdhStrip1.png")
        tab.source_var.set("tab")
        tab.tab_var.set("Make your own")
        tab.cell_var.set(tab.cell_box.cget("values")[0])
        tab.fit_var.set(dict(mp.FITS)["stretch"])
        maker.shown["custom"] = solid(2, 2, (7, 77, 177, 255))
        maker.notebook.select(maker.notebook.tabs()[0])
        maker.notebook.select(str(tab.frame))
        maker.window.update()
        assert tab.made is not None and tab.made.pixel(20, 3) == (7, 77, 177, 255)
        # The Text tab's picture too (VF2's list: the Text tab sits between Make your own and Everything)
        assert list(tab.other_box.cget("values")) == ["From my save", "Make your own", "Text", "Everything"]
        tab.tab_var.set("Text")
        maker.shown["text"] = solid(2, 2, (200, 10, 20, 255))
        assert tab.source_picture() is maker.shown["text"]
        tab.select_slot("Images/birdhStrip1.png")
        moved = tab.forget()
        assert moved is not None and mp.REMOVED in moved.parts and mp.library_pictures(tab.library) == {}
    finally:
        maker.close()


def test_text_in_the_games_font(tk_root, tmp_path):
    """Text is drawn by vf1_game_fonts (the game's own fonts); needs the vanilla game folder's exe and sheets."""
    import os
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / vp.VANILLA_EXE).is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    import shutil
    import vf1_game_fonts as gf
    import vf1_picture_maker as pm
    game = tmp_path / "game"
    (game / "Images").mkdir(parents=True)
    (game / vp.PATCHER_FOLDER).mkdir()
    shutil.copy2(Path(value) / vp.VANILLA_EXE, game / vp.VANILLA_EXE)
    for name in gf.GAME_FONTS:
        shutil.copy2(Path(value) / "Images" / f"{name}.png", game / "Images" / f"{name}.png")
    (game / "Images" / "sign.png").write_bytes(solid(120, 40, (0, 0, 0, 0)).to_png())
    maker = pm.PictureMaker(tk_root, game_folders=[game])
    try:
        maker.quiet = True
        tab = maker.my_pictures
        tab.library = tmp_path / "My Pictures"
        maker.game_var.set(str(game))
        tab.fill()
        tab.select_slot("Images/sign.png")
        tab.fit_var.set(dict(mp.FITS)["centre"])
        tab.set_text("Hi")
        assert tab.font_var.get() == gf.GAME_FONTS[0]
        expected = gf.Fonts(game).font(gf.GAME_FONTS[0]).render("Hi")
        assert tab.made is not None and tab.made.bbox() is not None
        assert visible(tab.made.cropped(0)) == visible(expected.cropped(0))   # exactly the game's letters
    finally:
        maker.close()
