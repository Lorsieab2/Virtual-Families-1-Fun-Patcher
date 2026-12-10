"""The owner: "Make sure all games have the bugs i mentioned fixed" -- one of them, in the Virtual Villagers patcher,
was a game's heading showing another game's icon. Every icon this patcher shows is Virtual Families 1's own: the
icon in the game's exe, never Virtual Families 2's, a Virtual Villagers game's or Tk's feather.

The pictures are compared pixel for pixel (SHA-256 of each frame's RGBA bytes) with the icon group in the vanilla
exe (VF1_VANILLA_DIR or VF1_VANILLA_EXE; without it, with the hashes measured from that exe and kept below).
"""
from __future__ import annotations

import io
import os
import re
import struct
from hashlib import sha256
from pathlib import Path

import pytest
from PIL import Image

import vf1_close_check
import vf1_patcher
import vf1_patcher_gui as gui
from conftest import ROOT

ASSETS = ROOT / "patcher" / "assets"

# Each frame of the icon group (RT_GROUP_ICON 101) in the vanilla Virtual Families.exe (SHA-256 5db828c3...),
# by its size: SHA-256 of the frame's RGBA pixels.
VF1_ICON = {
    16: "a795d2580dea8e5a44b7a96cfd92f077e93da324322f0ddf84cc015c9392e73f",
    32: "fd03a2f5477b9a6576d58d4a41629bd77033abfe36122d73020a7409edef1e1a",
    48: "0e9c68baeabe66440e78db5415012239e8c25bf4cfac9209b923fcb266ecddd3",
    64: "72f0bbbe5ef33897edaf05a9eec89499f5cce0d91de2737fbedfb50aedcf4d17",
    256: "7c04b2b8cf149ca70ad99aa4db6057b48b6322668d609027a7726a4b8eccd2e1",
}
# ... and in Virtual Families 2's exe: never shown here.
VF2_ICON = {
    16: "108cc968c408d031c388e3ea825e5ccae97e65e9e8e6883f26f7048cae03b19e",
    32: "ef0263498ff2baa8634ef05e6b31cd6b87c077491b50455378f4792708ca46d7",
    48: "81ad53c1062f29eead7fcd8094175fc6012c1d50ac78e6077330092c7ea81b31",
    64: "f2dd1e1d3e45d2cdaa008ec91f267acb3daae6a44b1f6e0f7bf785305f739fa8",
    256: "9cb88bc1bf1e474d2c1b66bf7d72704c518878dff83b852ceb9395086c027912",
}
# The picture beside the title is the icon's 8-bit 64x64 frame at its own size (the owner: "I would like the
# patcher icons to be big", "64 px"), Pillow's ico.getimage((64, 64), bpp=8). 64x64 has only that one frame.
VF1_ICON_64_8BIT = "72f0bbbe5ef33897edaf05a9eec89499f5cce0d91de2737fbedfb50aedcf4d17"
VF2_ICON_64_8BIT = "f2dd1e1d3e45d2cdaa008ec91f267acb3daae6a44b1f6e0f7bf785305f739fa8"


def pixels(image: Image.Image) -> str:
    return sha256(image.convert("RGBA").tobytes()).hexdigest()


def ico_frames(data: bytes) -> dict[int, str]:
    image = Image.open(io.BytesIO(data))
    out = {}
    for size in sorted(image.info["sizes"]):
        image.size = size
        assert size[0] == size[1]
        out[size[0]] = pixels(image)
    return out


def exe_icon_group(exe: Path, group: int = 101) -> bytes:
    """The exe's icon group ``group`` as .ico bytes (its RT_GROUP_ICON and the RT_ICONs it names)."""
    data = exe.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections, opt_size = struct.unpack_from("<HxxxxxxxxxxxxH", data, pe + 6)
    opt = pe + 24
    rsrc_rva = struct.unpack_from("<I", data, opt + (96 if struct.unpack_from("<H", data, opt)[0] == 0x10B else 112)
                                  + 2 * 8)[0]
    table = [struct.unpack_from("<8sIIII", data, opt + opt_size + 40 * i) for i in range(sections)]

    def offset(rva: int) -> int:
        for _n, vsize, va, rsize, raw in table:
            if va <= rva < va + max(vsize, rsize):
                return raw + rva - va
        raise ValueError(hex(rva))

    base = offset(rsrc_rva)

    def entries(at: int) -> dict[int, int]:
        named, ids = struct.unpack_from("<HH", data, base + at + 12)
        return {struct.unpack_from("<I", data, base + at + 16 + 8 * i)[0]:
                struct.unpack_from("<I", data, base + at + 20 + 8 * i)[0] for i in range(named + ids)}

    def leaf(kind: int, ident: int) -> bytes:
        lang = entries(entries(entries(0)[kind] & 0x7FFFFFFF)[ident] & 0x7FFFFFFF)
        rva, size = struct.unpack_from("<II", data, base + next(iter(lang.values())))
        return data[offset(rva):offset(rva) + size]

    grp = leaf(14, group)
    count = struct.unpack_from("<H", grp, 4)[0]
    head, body, at = struct.pack("<HHH", 0, 1, count), b"", 6 + 16 * count
    for i in range(count):
        w, h, colors, res, planes, bits, _size, ident = struct.unpack_from("<BBBBHHIH", grp, 6 + 14 * i)
        frame = leaf(3, ident)
        head += struct.pack("<BBBBHHII", w, h, colors, res, planes, bits, len(frame), at)
        body += frame
        at += len(frame)
    return head + body


def vanilla_exe() -> Path | None:
    for value in (os.environ.get("VF1_VANILLA_EXE"),
                  os.environ.get("VF1_VANILLA_DIR") and str(Path(os.environ["VF1_VANILLA_DIR"]) / vf1_patcher.VANILLA_EXE)):
        if value and Path(value).is_file():
            return Path(value)
    return None


def test_the_kept_hashes_are_the_vanilla_exes_icon():
    exe = vanilla_exe()
    if exe is None:
        pytest.skip("set VF1_VANILLA_DIR or VF1_VANILLA_EXE to check the kept hashes against the game's exe")
    assert ico_frames(exe_icon_group(exe)) == VF1_ICON


def test_the_icon_files_are_virtual_families_1s_own():
    """patcher_icon.ico is the game's icon group, frame for frame; patcher_icon.png (beside the title) its 8-bit
    64x64 frame, pixel for pixel."""
    assert vf1_patcher.PATCHER_ICON_FOLDER == ASSETS
    assert vf1_patcher.PATCHER_ICON_FILES == (gui.PATCHER_ICON_ICO, gui.PATCHER_ICON_PNG)
    assert ico_frames((ASSETS / gui.PATCHER_ICON_ICO).read_bytes()) == VF1_ICON
    ico = Image.open(ASSETS / gui.PATCHER_ICON_ICO).ico
    assert [entry.bpp for entry in ico.entry if (entry.width, entry.height) == (64, 64)] == [8]
    frame = ico.getimage((64, 64), bpp=8)
    png = Image.open(ASSETS / gui.PATCHER_ICON_PNG)
    assert png.size == (64, 64) and pixels(png) == pixels(frame) == VF1_ICON_64_8BIT == VF1_ICON[64]


def test_no_picture_in_the_patcher_is_another_games_icon():
    """No picture the patcher has (its icons, tree pictures, payload) is a frame of Virtual Families 2's icon."""
    other = set(VF2_ICON.values()) | {VF2_ICON_64_8BIT}
    for path in (ROOT / "patcher").rglob("*"):
        if path.suffix.lower() not in (".png", ".ico", ".bmp", ".gif", ".jpg"):
            continue
        image = Image.open(path)
        frames = image.info.get("sizes") or [image.size]
        for size in frames:
            if path.suffix.lower() == ".ico":
                image.size = size
            assert pixels(image) not in other, path


def test_only_the_patcher_window_and_the_close_check_set_an_icon():
    """Every other window is a Toplevel of the patcher's window, which sets the icon as the default of every window
    (iconphoto(True, ...)); the close check is its own program and sets it itself. No module sets another icon."""
    setters = {p.name for p in (ROOT / "patcher").glob("*.py")
               if re.search(r"\.(iconbitmap|iconphoto|wm_iconbitmap|wm_iconphoto)\(", p.read_text(encoding="utf-8"))}
    assert setters == {"vf1_patcher_gui.py", "vf1_close_check.py"}
    source = (ROOT / "patcher" / "vf1_patcher_gui.py").read_text(encoding="utf-8")
    assert "self.root.iconphoto(True, self.window_icon_image)" in source


@pytest.fixture(scope="module")
def tk_root():
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


class Recorder:
    """A Tk root that notes the icons it is given."""

    def __init__(self, root):
        self.root, self.calls = root, []

    def iconbitmap(self, path):
        self.calls.append(("iconbitmap", Path(path)))
        self.root.iconbitmap(path)

    def iconphoto(self, default, image):
        self.calls.append(("iconphoto", default, Path(image.cget("file"))))
        self.root.iconphoto(default, image)


def test_the_patcher_window_loads_the_games_icon(tk_root):
    """The patcher's window and title: the .ico and the .png from patcher\\assets, the PNG the default of every
    window it opens, and the picture beside the title is the 64x64 frame at its own size, never scaled."""
    probe = type("Probe", (), {})()
    probe.root = Recorder(tk_root)
    probe._asset_path_candidates = lambda name: gui.VF1PatcherGUI._asset_path_candidates(probe, name)
    gui.VF1PatcherGUI._load_icons(probe)
    assert probe.root.calls == [("iconbitmap", ASSETS / gui.PATCHER_ICON_ICO),
                                ("iconphoto", True, ASSETS / gui.PATCHER_ICON_PNG)]
    assert probe.title_icon_image is probe.window_icon_image
    assert (probe.title_icon_image.width(), probe.title_icon_image.height()) == (64, 64)


def test_the_close_check_prompt_has_the_games_icon(tk_root, monkeypatch):
    """The Repair / Not now window, shown by its own program after the game closes, sets the same icon itself."""
    seen = []
    import tkinter as tk
    monkeypatch.setattr(tk.Wm, "iconbitmap", lambda self, path=None, default=None: seen.append(Path(path)))
    monkeypatch.setattr(tk.Wm, "iconphoto", lambda self, default, image: seen.append(Path(image.cget("file"))))
    window, *_ = vf1_close_check.build_prompt(tk_root, "A question.")
    try:
        assert seen == [ASSETS / gui.PATCHER_ICON_ICO, ASSETS / gui.PATCHER_ICON_PNG]
        assert window._vf1_icon.cget("file") == str(ASSETS / gui.PATCHER_ICON_PNG)
    finally:
        window.destroy()
