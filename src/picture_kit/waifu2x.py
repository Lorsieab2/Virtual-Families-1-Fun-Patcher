"""waifu2x upscaling with transparency kept: 2x, or 4x (2x run twice).

Part of the picture kit (picture_kit/__init__.py): Picture Studio's "waifu2x 2x / 4x" sizes and the Upscaled Art
builder of every patcher.

The tool is waifu2x-ncnn-vulkan (github.com/nihui/waifu2x-ncnn-vulkan, MIT), run with the cunet model at
noise level 0 (the owner's choice, 2026-12-08: "waifu2x"). It only knows RGB, so for a picture with
transparency:

1. the picture gets a clear border of PAD pixels (nothing at an edge is cut or smeared);
2. RGB is "bled" outward into the clear pixels, so no black or white fringe is upscaled into the edges;
3. RGB is upscaled by waifu2x (each 2x step one waifu2x run for every picture at once: its start-up costs
   about 20 seconds, so pictures are batched);
4. the alpha is scaled bilinearly and steepened (waifu2x on a cut-out's alpha keeps its stair steps), so the
   outline is smooth but crisp, near-clear becomes clear and near-solid solid;
5. RGB under fully clear pixels is set to 0 and the border is cut off again.

A fully opaque picture skips 2-5. Pure Python on the patcher's RGBA image class, no other packages.
"""

from __future__ import annotations

import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from picture_kit import PictureError

PAD = 8
STEEP = 3.0                    # how sharp the upscaled outline is (1: plain bilinear)
MODEL = "models-cunet"
NOISE = "0"
EXE_NAME = "waifu2x-ncnn-vulkan.exe"


class Waifu2xMissing(PictureError):
    """waifu2x is not where the patcher looks for it."""


def find_exe(extra: Path | None = None) -> Path:
    """waifu2x-ncnn-vulkan.exe: `extra`, $WAIFU2X_EXE, or a Tools\\waifu2x folder in the patcher's folder (or the
    one above it)."""
    candidates = [extra] if extra else []
    if os.environ.get("WAIFU2X_EXE"):
        candidates.append(Path(os.environ["WAIFU2X_EXE"]))
    for top in Path(__file__).resolve().parents[1:4]:
        candidates += [top / "Tools" / "waifu2x" / EXE_NAME, top / "tools" / "waifu2x" / EXE_NAME]
    for c in candidates:
        if c and c.is_file() and (c.parent / MODEL).is_dir():
            return c
    raise Waifu2xMissing("waifu2x is not installed: put waifu2x-ncnn-vulkan (its exe and models-cunet folder) "
                         "in a Tools\\waifu2x folder beside the patcher.")


_gpu: str | None = None


def _gpu_choice(exe: Path) -> str:
    """The GPU to use: a discrete one (NVIDIA / AMD) when there is one, found once and kept in gpu.txt in the
    user's own folder (%LOCALAPPDATA%\\picture_kit; nothing is written beside waifu2x, which may be read-only). An
    integrated GPU can be several times slower."""
    global _gpu
    if _gpu is not None:
        return _gpu
    cache = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "picture_kit" / "gpu.txt"
    try:
        _gpu = cache.read_text(encoding="ascii").strip() or "auto"
        return _gpu
    except OSError:
        pass
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix="picture_kit_waifu2x_") as tmp:     # a probe: lists the GPUs, makes nothing
        probe = subprocess.run([str(exe), "-i", str(Path(tmp) / "none.png"), "-o", str(Path(tmp) / "none_out.png")],
                               capture_output=True, text=True, creationflags=flags)
    _gpu = "auto"
    for line in (probe.stderr or "").splitlines():
        line = line.strip()
        if line.startswith("[") and " " in line:
            idx, name = line[1:].split(" ", 1)
            if idx.isdigit() and any(k in name for k in ("NVIDIA", "GeForce", "Radeon RX", "AMD Radeon Pro")):
                _gpu = idx
                break
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(_gpu, encoding="ascii")
    except OSError:
        pass
    return _gpu


def _run_folder(exe: Path, src: Path, dst: Path) -> None:
    """One waifu2x run over every PNG in `src` (2x) into `dst`; one start-up for all of them."""
    dst.mkdir(parents=True, exist_ok=True)
    args = [str(exe), "-i", str(src), "-o", str(dst), "-s", "2", "-n", NOISE,
            "-m", str(exe.parent / MODEL), "-f", "png"]
    gpu = _gpu_choice(exe)
    if gpu != "auto":
        args += ["-g", gpu]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    done = subprocess.run(args, capture_output=True, text=True, creationflags=flags)
    missing = [q.name for q in src.glob("*.png") if not (dst / q.name).exists()]
    if done.returncode != 0 or missing:
        raise PictureError("waifu2x could not upscale the picture: " + (done.stderr or "").strip()[-300:])


def _rgb_png(img: object) -> bytes:
    """A 3-channel PNG (no alpha channel): waifu2x writes an RGBA input's alpha as 0 on a second pass."""
    rows = bytearray()
    d = img.data
    for y in range(img.height):
        rows.append(0)
        row = d[y * img.width * 4:(y + 1) * img.width * 4]
        out = bytearray(img.width * 3)
        out[0::3] = row[0::4]; out[1::3] = row[1::4]; out[2::3] = row[2::4]
        rows += out

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", img.width, img.height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


def _upscale_files(exe: Path, pictures: dict, steps: int, work: Path) -> dict:
    """{name: opaque picture} each made 2**steps times bigger, all in one waifu2x run per step."""
    cur = work / "step0"
    cur.mkdir(parents=True)
    for name, img in pictures.items():
        (cur / f"{name}.png").write_bytes(_rgb_png(img))
    for step in range(1, steps + 1):
        nxt = work / f"step{step}"
        _run_folder(exe, cur, nxt)
        cur = nxt
    return {name: _opaque(type(img).from_png((cur / f"{name}.png").read_bytes())) for name, img in pictures.items()}


def _padded(img: object, pad: int) -> object:
    out = type(img)(img.width + 2 * pad, img.height + 2 * pad)
    row = img.width * 4
    for y in range(img.height):
        o = ((y + pad) * out.width + pad) * 4
        out.data[o:o + row] = img.data[y * row:(y + 1) * row]
    return out


def _bleed(img: object, rounds: int = 12) -> None:
    """Give clear pixels the average color of their solid neighbours, growing outward `rounds` times."""
    w, h, d = img.width, img.height, img.data
    known = bytearray(1 if d[i * 4 + 3] else 0 for i in range(w * h))
    for _ in range(rounds):
        grow = []
        for y in range(h):
            for x in range(w):
                i = y * w + x
                if known[i]:
                    continue
                r = g = b = n = 0
                for dy in (-1, 0, 1):
                    yy = y + dy
                    if yy < 0 or yy >= h:
                        continue
                    for dx in (-1, 0, 1):
                        xx = x + dx
                        if 0 <= xx < w and known[yy * w + xx]:
                            j = (yy * w + xx) * 4
                            r += d[j]; g += d[j + 1]; b += d[j + 2]; n += 1
                if n:
                    grow.append((i, r // n, g // n, b // n))
        if not grow:
            break
        for i, r, g, b in grow:
            d[i * 4:i * 4 + 3] = bytes((r, g, b))
            known[i] = 1


def _opaque(img: object) -> object:
    out = type(img)(img.width, img.height, bytearray(img.data))
    out.data[3::4] = b"\xff" * (img.width * img.height)
    return out


def _alpha_up(img: object, factor: int) -> bytearray:
    """The alpha made `factor` times bigger: bilinear (so a diagonal edge becomes a straight line, not stairs),
    then, only where clear meets solid, steepened to an edge about a pixel wide (near-clear becomes clear and
    near-solid solid); soft transparency stays plain bilinear so shadows and glows keep their strength."""
    w, h, d = img.width, img.height, img.data
    W, H = w * factor, h * factor
    out = bytearray(W * H)
    for Y in range(H):
        fy = (Y + 0.5) / factor - 0.5
        y0 = min(max(int(fy // 1), 0), h - 1); y1 = min(y0 + 1, h - 1); ty = min(max(fy - y0, 0.0), 1.0)
        r0, r1 = y0 * w, y1 * w
        for X in range(W):
            fx = (X + 0.5) / factor - 0.5
            x0 = min(max(int(fx // 1), 0), w - 1); x1 = min(x0 + 1, w - 1); tx = min(max(fx - x0, 0.0), 1.0)
            a, b = d[(r0 + x0) * 4 + 3], d[(r0 + x1) * 4 + 3]
            c, e = d[(r1 + x0) * 4 + 3], d[(r1 + x1) * 4 + 3]
            v = (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + e * tx) * ty
            if min(a, b, c, e) <= 12 and max(a, b, c, e) >= 243:
                # a cut-out's edge (clear next to solid): steepened, so it stays about a pixel wide
                v = (v - 128.0) * STEEP + 128.0
                out[Y * W + X] = 0 if v < 12 else 255 if v > 243 else int(v)
            else:
                # soft transparency (shadows, glows, faint frames): plain bilinear, so it keeps its strength
                out[Y * W + X] = int(v + 0.5)
    return out


def _prepare(img: object) -> tuple[bool, dict]:
    """(alpha used, the opaque pictures to upscale for it)."""
    if all(a == 255 for a in img.data[3::4]):
        return False, {"rgb": _opaque(img)}
    src = _padded(img, PAD)
    _bleed(src)
    return True, {"rgb": _opaque(src), "_src": src}


def _finish(img: object, alpha_used: bool, big: dict, factor: int) -> object:
    rgb = big["rgb"]
    if not alpha_used:
        return _opaque(rgb)
    w, h = rgb.width, rgb.height
    alpha = _alpha_up(big["_src"], factor)
    pad = PAD * factor
    out = type(img)(img.width * factor, img.height * factor)
    od, rd = out.data, rgb.data
    for y in range(out.height):
        base = (y + pad) * w + pad
        for x in range(out.width):
            i = base + x
            a = alpha[i]
            if a:
                o = (y * out.width + x) * 4
                od[o:o + 4] = bytes((rd[i * 4], rd[i * 4 + 1], rd[i * 4 + 2], a))
    return out


def upscale_many(pictures: dict, factor: int, exe: Path | None = None) -> dict:
    """{name: picture} each made `factor` (2 or 4) times bigger by waifu2x, transparency kept; one waifu2x run
    per 2x step for all of them."""
    if factor not in (2, 4):
        raise PictureError("waifu2x makes pictures 2 or 4 times bigger.")
    tool = find_exe(exe)
    steps = 1 if factor == 2 else 2
    prepared = {name: _prepare(img) for name, img in pictures.items()}
    keys = list(prepared)                       # temp files by number: a name may hold "/" or odd characters
    flat = {f"p{i:05d}": prepared[k][1]["rgb"] for i, k in enumerate(keys)}
    with tempfile.TemporaryDirectory(prefix="picture_kit_waifu2x_") as tmp:
        big = _upscale_files(tool, flat, steps, Path(tmp))
    return {k: _finish(pictures[k], prepared[k][0], {"rgb": big[f"p{i:05d}"], "_src": prepared[k][1].get("_src")},
                       factor)
            for i, k in enumerate(keys)}


def upscale(img: object, factor: int, exe: Path | None = None) -> object:
    """`img` made `factor` (2 or 4) times bigger by waifu2x, its transparency kept."""
    return upscale_many({"picture": img}, factor, exe)["picture"]
