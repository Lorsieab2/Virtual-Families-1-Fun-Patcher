"""The Picture tab's live preview (kit v5; the owner, 2026-12-09: "include a mockup pic so the user can see in
realtime how the different filter settings affect that pic (and the game)"): a CPU copy of native/common/
sharp_picture.hlsl -- ed_step1 + ed_step2 (the edge-directed 2x, twice when the picture is shown more than twice its
size), the Catmull-Rom fit (fit_rows, fit_columns), pixel_sharp and the Strength mix -- drawn for a small part of the
game's picture at the size the player's screen shows it.

THE GAME'S HOOK (each patcher's own module, not the kit):

    preview_scene(game_folder) -> (frame, focus) or None
        frame  an RGBA picture object (width, height, data: bytes, RGBA rows) of one whole game screen at the game's
               own size (800x600, 1024x768, ...), drawn at run time from the player's vanilla game files (read only;
               no game art ships with a patcher).  Alpha is ignored.
        focus  (x, y, w, h) in game pixels: the subject (a fish, a plant, a villager) the preview opens on.
        None, or an exception, when the files cannot be read: the preview shows test_pattern() and FALLBACK_NOTE.

Speed: numpy when the player's Python has it (the patchers do not need it otherwise); without it the same math in
plain Python on a smaller area (FAST_VIEW / SLOW_VIEW).  The numbers are the shader's own, in float32 (numpy) or
float64 (plain Python); the GPU's 16-bit rows texture is not copied, so a pixel may differ by about 1/255.
"""
from __future__ import annotations

import math

try:
    import numpy as np
except ImportError:          # the plain-Python path
    np = None

W1, W2 = -0.129633, 0.629633          # step 1 taps (sharp_picture.hlsl)
W3, W4 = -0.175068, 0.675068          # step 2 taps
LUMA = (0.2126, 0.7152, 0.0722)
MARGIN = 10                           # game pixels read around the shown area (the filters' reach is under 6)
FAST_VIEW, SLOW_VIEW = (480, 360), (160, 120)      # the preview's size in screen pixels: numpy, plain Python
DEBOUNCE_MS = 150
LABEL = "Preview: what the game will look like with these settings"
FALLBACK_NOTE = "The game's pictures could not be read (choose its vanilla folder), so a test picture is shown."
UPSCALED_NOTE = ("Upscaled Art is shown here as Pixel-Sharp: the preview does not draw the 4x art. In the game, "
                 "the 4x art replaces the game's pictures where it is available.")
SLOW_NOTE = "A smaller preview: this Python has no numpy (pip install numpy for a bigger one)."
ERROR_NOTE = "The preview could not be drawn: {error}"
# Every string the pane shows, by key: a patcher passes text(key, default) to PreviewPane to translate them.
TEXTS = {"label": LABEL, "zoom_label": "Preview size:", "zoom_1x": "1x", "zoom_2x": "2x", "note_fallback": FALLBACK_NOTE,
         "note_upscaled": UPSCALED_NOTE, "note_slow": SLOW_NOTE, "error": ERROR_NOTE}


class Frame:
    """A plain RGBA picture (the kit's own, for test_pattern)."""

    def __init__(self, width: int, height: int, data: bytes) -> None:
        self.width, self.height, self.data = width, height, bytes(data)


def test_pattern(width: int = 800, height: int = 600):
    """A neutral picture made here (no game art): soft background, a checkerboard, rings, thin diagonal lines and
    small block letters around the centre. Returns (Frame, focus)."""
    data = bytearray(width * height * 4)
    cx, cy = width // 2, height // 2
    for y in range(height):
        for x in range(width):
            r, g, b = 90 + (x * 60) // width, 110 + (y * 60) // height, 140
            dx, dy = x - cx, y - cy
            if abs(dx) < 100 and abs(dy) < 75:
                if dx < -40:
                    r = g = b = 235 if ((x // 4 + y // 4) % 2) else 40
                elif dx < 30:
                    d = int(math.hypot(dx - (-5), dy))
                    r, g, b = (230, 200, 60) if (d // 6) % 2 else (60, 40, 120)
                else:
                    r, g, b = (250, 250, 250) if (x + y) % 7 == 0 else (30, 90, 60)
            i = 4 * (y * width + x)
            data[i:i + 4] = bytes((r, g, b, 255))
    return Frame(width, height, data), (cx - 100, cy - 75, 200, 150)


# ------------------------------------------------------------------ the shader's arithmetic

def fit_rect(window_w: int, window_h: int, frame_w: int, frame_h: int, stretch: bool, round_bars: bool = True):
    """sharp_picture.h sp_fit: where the picture goes in the window, (x, y, w, h)."""
    if stretch:
        return 0, 0, window_w, window_h
    if window_w * frame_h >= window_h * frame_w:
        h = window_h
        w = (window_h * frame_w + (frame_h // 2 if round_bars else 0)) // frame_h
    else:
        w = window_w
        h = (window_w * frame_h + (frame_w // 2 if round_bars else 0)) // frame_w
    return (window_w - w) // 2, (window_h - h) // 2, w, h


def stages(fit_w: int, fit_h: int, frame_w: int, frame_h: int) -> int:
    """sp_render: the edge-directed 2x twice (4x) only when the picture is shown more than twice its size."""
    return 2 if fit_w > 2 * frame_w and fit_h > 2 * frame_h else 1


def kernel(out: int, frame: int, prescale: int):
    """sp_kernel: (stretch, support, taps) along one axis."""
    ratio = out / (frame * prescale)
    stretch = max(min(ratio, 1.0), 0.5)
    support = 2.0 / stretch
    return stretch, support, min(8, math.ceil(2.0 * support))


def catmull_rom(x: float) -> float:
    x = abs(x)
    if x < 1.0:
        return (1.5 * x - 2.5) * x * x + 1.0
    if x < 2.0:
        return ((-0.5 * x + 2.5) * x - 4.0) * x + 2.0
    return 0.0


def _fit_axis(n_out_from: int, n_out_to: int, fit: int, frame: int, prescale: int, offset: float, origin: int,
              n_full: int):
    """For window pixels n_out_from..n_out_to-1 (from the picture's corner): the doubled image's taps (relative to
    a sub-image starting at `origin`, clamped at the whole image's edges) and their normalised weights."""
    stretch, support, taps = kernel(fit, frame, prescale)
    out = []
    for i in range(n_out_from, n_out_to):
        local = i + 0.5
        c = prescale * (local * frame / fit) + offset - 0.5
        lo = math.floor(c - support) + 1.0
        idx, w = [], []
        for k in range(taps):
            w.append(catmull_rom((lo + k - c) * stretch))
            idx.append(min(max(int(lo) + k, 0), n_full - 1) - origin)
        total = sum(w)
        out.append((idx, [v / total for v in w]))
    return out


def _ps_axis(n_out_from: int, n_out_to: int, fit: int, frame: int, origin: int):
    """pixel_sharp along one axis: (i0, i1, t) per window pixel, i0/i1 relative to `origin`."""
    scale = fit / frame
    whole = max(math.floor(scale), 1.0)
    rng = 0.5 - 0.5 / whole
    out = []
    for i in range(n_out_from, n_out_to):
        u = (i + 0.5) / scale
        cell = math.floor(u)
        d = (u - cell) - 0.5
        m = cell + (d - min(max(d, -rng), rng)) * whole + 0.5
        q = m - 0.5
        i0 = math.floor(q)
        t = q - i0
        i1 = min(i0 + 1, frame - 1)
        out.append((max(i0, 0) - origin, i1 - origin, t))
    return out


# ---- plain Python (lists of rows of [r, g, b] floats)

def _interp(P, wa, wb):
    L = [LUMA[0] * p[0] + LUMA[1] * p[1] + LUMA[2] * p[2] for p in P]
    a = lambda i, j: abs(L[i] - L[j])      # noqa: E731
    along_main = (4.0 * a(5, 10) + 2.0 * (a(1, 6) + a(6, 11) + a(4, 9) + a(9, 14)) +
                  a(0, 5) + a(10, 15) + a(2, 7) + a(8, 13))
    along_anti = (4.0 * a(6, 9) + 2.0 * (a(2, 5) + a(5, 8) + a(7, 10) + a(10, 13)) +
                  a(3, 6) + a(9, 12) + a(1, 4) + a(11, 14))
    k = 0.5 + (along_anti - along_main) / (2.0 * (0.1 * (along_anti + along_main) + 0.0001 / 255.0))
    k = min(max(k, 0.0), 1.0)
    out = []
    for ch in range(3):
        main_line = wa * (P[0][ch] + P[15][ch]) + wb * (P[5][ch] + P[10][ch])
        anti_line = wa * (P[3][ch] + P[12][ch]) + wb * (P[6][ch] + P[9][ch])
        o = anti_line + (main_line - anti_line) * k
        lo = min(P[5][ch], P[6][ch], P[9][ch], P[10][ch])
        hi = max(P[5][ch], P[6][ch], P[9][ch], P[10][ch])
        out.append(min(max(o, lo), hi))
    return out


def _reflect(v: int, n: int) -> int:
    v = abs(v)
    return 2 * (n - 1) - v if v >= n else v


def _ed2x_py(img):
    h, w = len(img), len(img[0])
    H, W = 2 * h, 2 * w
    black = [0.0, 0.0, 0.0]
    lat = [[black] * W for _ in range(H)]
    for y in range(h):
        for x in range(w):
            lat[2 * y][2 * x] = img[y][x]
            P = [img[min(max(y + r - 1, 0), h - 1)][min(max(x + c - 1, 0), w - 1)] for r in range(4) for c in range(4)]
            lat[2 * y + 1][2 * x + 1] = _interp(P, W1, W2)
    out = [row[:] for row in lat]
    for oy in range(H):
        for ox in range((oy + 1) % 2, W, 2):
            P = []
            for r in range(4):
                for c in range(4):
                    s, t = 2 * r - 3, 2 * c - 3
                    P.append(lat[_reflect(oy + (s - t) // 2, H)][_reflect(ox + (s + t) // 2, W)])
            out[oy][ox] = _interp(P, W3, W4)
    return out


def _render_py(sub, fx, fy, ps_x, ps_y, ai, mix):
    rows = len(ps_y)
    cols = len(ps_x)
    ps = [[None] * cols for _ in range(rows)]
    for j, (y0, y1, ty) in enumerate(ps_y):
        for i, (x0, x1, tx) in enumerate(ps_x):
            a, b, c, d = sub[y0][x0], sub[y0][x1], sub[y1][x0], sub[y1][x1]
            ps[j][i] = [(a[k] + (b[k] - a[k]) * tx) + ((c[k] + (d[k] - c[k]) * tx) - (a[k] + (b[k] - a[k]) * tx)) * ty
                        for k in range(3)]
    if not ai:
        return ps
    big = sub
    for _ in range(ai):
        big = _ed2x_py(big)
    mid = []
    for row in big:          # fit_rows: every doubled row at the shown columns
        mid.append([[sum(w * row[ix][k] for ix, w in zip(idx, wts)) for k in range(3)] for idx, wts in fx])
    out = []
    for j, (idy, wty) in enumerate(fy):
        line = []
        for i in range(cols):
            v = [min(max(sum(w * mid[iy][i][k] for iy, w in zip(idy, wty)), 0.0), 1.0) for k in range(3)]
            if mix < 1.0:
                p = ps[j][i]
                v = [p[k] + (v[k] - p[k]) * mix for k in range(3)]
            line.append(v)
        out.append(line)
    return out


# ---- numpy

def _interp_np(P, wa, wb):
    L = P @ np.asarray(LUMA, np.float32)
    a = lambda i, j: np.abs(L[i] - L[j])      # noqa: E731
    along_main = 4 * a(5, 10) + 2 * (a(1, 6) + a(6, 11) + a(4, 9) + a(9, 14)) + a(0, 5) + a(10, 15) + a(2, 7) + a(8, 13)
    along_anti = 4 * a(6, 9) + 2 * (a(2, 5) + a(5, 8) + a(7, 10) + a(10, 13)) + a(3, 6) + a(9, 12) + a(1, 4) + a(11, 14)
    main_line = np.float32(wa) * (P[0] + P[15]) + np.float32(wb) * (P[5] + P[10])
    anti_line = np.float32(wa) * (P[3] + P[12]) + np.float32(wb) * (P[6] + P[9])
    k = np.clip(0.5 + (along_anti - along_main) /
                (2.0 * (0.1 * (along_anti + along_main) + 0.0001 / 255.0)), 0, 1).astype(np.float32)[..., None]
    o = anti_line + (main_line - anti_line) * k
    lo = np.minimum(np.minimum(P[5], P[6]), np.minimum(P[9], P[10]))
    hi = np.maximum(np.maximum(P[5], P[6]), np.maximum(P[9], P[10]))
    return np.clip(o, lo, hi)


def _ed2x_np(img):
    h, w, _ = img.shape
    ys, xs = np.arange(h), np.arange(w)
    P = np.stack([img[np.clip(ys + r - 1, 0, h - 1)][:, np.clip(xs + c - 1, 0, w - 1)]
                  for r in range(4) for c in range(4)])
    H, W = 2 * h, 2 * w
    lat = np.zeros((H, W, 3), np.float32)
    lat[0::2, 0::2] = img
    lat[1::2, 1::2] = _interp_np(P, W1, W2)
    oy, ox = np.nonzero(((np.arange(H)[:, None] + np.arange(W)[None]) % 2) == 1)

    def refl(v, n):
        v = np.abs(v)
        return np.where(v >= n, 2 * (n - 1) - v, v)
    P2 = np.stack([lat[refl(oy + (2 * r - 3 - (2 * c - 3)) // 2, H), refl(ox + (2 * r - 3 + 2 * c - 3) // 2, W)]
                   for r in range(4) for c in range(4)])
    out = lat.copy()
    out[oy, ox] = _interp_np(P2, W3, W4)
    return out


def _sub_np(data, W, gx0, gx1, gy0, gy1):
    whole = np.frombuffer(bytes(data), np.uint8).reshape(-1, W, 4)
    return whole[gy0:gy1, gx0:gx1, :3].astype(np.float32) / np.float32(255.0)


def _render_np(sub, fx, fy, ps_x, ps_y, ai, mix):
    x0, x1, tx = (np.array(v) for v in zip(*ps_x))
    y0, y1, ty = (np.array(v) for v in zip(*ps_y))
    tx, ty = tx.astype(np.float32)[None, :, None], ty.astype(np.float32)[:, None, None]
    top = sub[y0][:, x0] + (sub[y0][:, x1] - sub[y0][:, x0]) * tx
    bot = sub[y1][:, x0] + (sub[y1][:, x1] - sub[y1][:, x0]) * tx
    ps = top + (bot - top) * ty
    if not ai:
        return ps
    big = sub
    for _ in range(ai):
        big = _ed2x_np(big)
    ix = np.array([i for i, _w in fx])
    wx = np.array([w for _i, w in fx], np.float32)
    iy = np.array([i for i, _w in fy])
    wy = np.array([w for _i, w in fy], np.float32)
    mid = np.einsum("ok,hokc->hoc", wx, big[:, ix])
    out = np.clip(np.einsum("ok,okwc->owc", wy, mid[iy]), 0, 1)
    if mix < 1.0:
        out = ps + (out - ps) * np.float32(mix)
    return out


def render(frame, style: str, strength: int, window: tuple, stretch: bool, box: tuple, *, round_bars: bool = True,
           use_numpy: bool | None = None):
    """The window pixels `box` = (x0, y0, x1, y1), counted from the picture's corner inside the window, as Sharp
    Picture.dll draws them for this style (ai-4k: the filter mixed with Pixel-Sharp by `strength`; anything else
    Pixel-Sharp). Returns (width, height, RGB bytes)."""
    W, H = frame.width, frame.height
    _x, _y, fw, fh = fit_rect(window[0], window[1], W, H, stretch, round_bars)
    x0, y0, x1, y1 = box
    gx0 = max(0, math.floor(x0 * W / fw) - MARGIN)
    gx1 = min(W, math.ceil(x1 * W / fw) + MARGIN)
    gy0 = max(0, math.floor(y0 * H / fh) - MARGIN)
    gy1 = min(H, math.ceil(y1 * H / fh) + MARGIN)
    data = frame.data
    ps_x = _ps_axis(x0, x1, fw, W, gx0)
    ps_y = _ps_axis(y0, y1, fh, H, gy0)
    ai, mix, fx, fy = 0, 1.0, None, None
    if style == "ai-4k":
        ai = stages(fw, fh, W, H)
        n = 1 << ai
        offset = -1.5 if ai == 2 else -0.5
        fx = _fit_axis(x0, x1, fw, W, n, offset, n * gx0, n * W)
        fy = _fit_axis(y0, y1, fh, H, n, offset, n * gy0, n * H)
        mix = max(0, min(int(strength), 100)) / 100.0
    if use_numpy is None:
        use_numpy = np is not None
    if use_numpy:
        out = _render_np(_sub_np(data, W, gx0, gx1, gy0, gy1), fx, fy, ps_x, ps_y, ai, mix)
        rgb = np.floor(np.clip(out, 0, 1) * 255.0 + 0.5).astype(np.uint8).tobytes()
    else:
        sub = [[[data[4 * (y * W + x) + k] / 255.0 for k in range(3)] for x in range(gx0, gx1)]
               for y in range(gy0, gy1)]
        out = _render_py(sub, fx, fy, ps_x, ps_y, ai, mix)
        rgb = bytes(int(min(max(v, 0.0), 1.0) * 255.0 + 0.5) for row in out for px in row for v in px)
    return x1 - x0, y1 - y0, rgb


def preview(frame, focus, style: str, strength: int, *, screen: tuple, stretch: bool = False, zoom: int = 1,
            view: tuple | None = None, round_bars: bool = True, use_numpy: bool | None = None):
    """The preview picture: `view` screen pixels (FAST_VIEW, or SLOW_VIEW without numpy) of the game shown full
    screen on a `screen` (w, h) display, centred on `focus`, at 1x or 2x (each screen pixel a 2x2 block).
    Returns (width, height, RGB bytes)."""
    if use_numpy is None:
        use_numpy = np is not None
    vw, vh = view or (FAST_VIEW if use_numpy else SLOW_VIEW)
    zoom = 2 if zoom == 2 else 1
    W, H = frame.width, frame.height
    _x, _y, fw, fh = fit_rect(screen[0], screen[1], W, H, stretch, round_bars)
    bw, bh = min(fw, vw // zoom), min(fh, vh // zoom)
    fx, fy, fwid, fhei = focus
    cx = (fx + fwid / 2) * fw / W
    cy = (fy + fhei / 2) * fh / H
    x0 = int(min(max(round(cx - bw / 2), 0), fw - bw))
    y0 = int(min(max(round(cy - bh / 2), 0), fh - bh))
    w, h, rgb = render(frame, style, strength, screen, stretch, (x0, y0, x0 + bw, y0 + bh), round_bars=round_bars,
                       use_numpy=use_numpy)
    if zoom == 2:
        rgb = _zoom2(w, h, rgb)
        w, h = 2 * w, 2 * h
    return w, h, rgb


def best_zoom(frame, focus, screen: tuple, *, stretch: bool = False, view: tuple | None = None,
              round_bars: bool = True) -> int:
    """2 when the subject still fits the preview at 2x (it then fills more of it), else 1."""
    vw, vh = view or (FAST_VIEW if np is not None else SLOW_VIEW)
    _x, _y, fw, fh = fit_rect(screen[0], screen[1], frame.width, frame.height, stretch, round_bars)
    shown_w, shown_h = focus[2] * fw / frame.width, focus[3] * fh / frame.height
    return 2 if 2 * shown_w <= vw and 2 * shown_h <= vh else 1


def _zoom2(w: int, h: int, rgb: bytes) -> bytes:
    out = bytearray()
    for y in range(h):
        row = rgb[3 * w * y:3 * w * (y + 1)]
        wide = bytearray(6 * w)
        for k in range(3):
            wide[k::6] = row[k::3]
            wide[3 + k::6] = row[k::3]
        out += wide + wide
    return bytes(out)


def ppm(w: int, h: int, rgb: bytes) -> bytes:
    """A binary PPM (tkinter.PhotoImage(data=...) reads it)."""
    return b"P6\n%d %d\n255\n" % (w, h) + rgb


# ------------------------------------------------------------------ the Picture tab's pane (tkinter)

import threading as _threading

_gc_lock = _threading.Lock()
_gc_workers = 0
_gc_was_on = False      # the preview turned the collector off (it was on); the main thread turns it back on


def _workers_gc(step: int) -> None:
    """Python's cycle collector is off while any preview worker runs (kit v8; found by the VF chat: a worker's numpy
    work can start a collection on the worker thread, which may free a closed window's Tk objects there, and Tcl aborts
    the process when a Tk object is freed off the main thread). Collections then run only on the main thread."""
    import gc
    global _gc_workers, _gc_was_on
    with _gc_lock:
        _gc_workers += step
        if step > 0 and _gc_workers == 1 and gc.isenabled():
            _gc_was_on = True
            gc.disable()
        elif step < 0 and _gc_workers == 0 and _gc_was_on:   # (the worker's last act: it allocates nothing after)
            _gc_was_on = False
            gc.enable()


def _gc_resume() -> None:
    """On the main thread: the collector back on once no preview worker runs (if a preview turned it off)."""
    import gc
    global _gc_was_on
    with _gc_lock:
        if _gc_workers == 0 and _gc_was_on:
            _gc_was_on = False
            gc.enable()


class PreviewPane:
    """The preview for one game on a Picture tab: its label, the picture, a 1x / 2x choice and a note.

        pane = PreviewPane(parent, scene, settings, folder)
        scene(folder) -> (frame, focus) or None   (the game's preview_scene; run in a worker thread)
        settings()    -> (style, strength, stretch)
        folder()      -> the chosen vanilla game folder (a string; "" for none)
        pane.changed()   after any of them changes (redrawn 150 ms after the last change; a new folder is read again)
        text(key, default) -> str   optional: the patcher's translation of each string in TEXTS (called on the main
                                    thread only; "error" keeps its {error})
    """

    def __init__(self, parent, scene, settings, folder, *, screen: tuple | None = None, text=None) -> None:
        import tkinter as tk
        from tkinter import ttk
        self.tk = tk
        self.scene, self.settings, self.folder = scene, settings, folder
        self.text = text
        self.frame = ttk.Frame(parent)
        ttk.Label(self.frame, text=self._t("label")).pack(anchor="w")
        self.canvas = tk.Label(self.frame, background="#000000", borderwidth=0)
        self.canvas.pack(anchor="w", pady=(2, 2))
        row = ttk.Frame(self.frame)
        row.pack(anchor="w")
        self.zoom = tk.IntVar(master=self.frame, value=1)
        self._zoom_picked = False            # until the player picks, the zoom that fills the preview (best_zoom)
        # kit 7.3 (the owner, 2026-12-11): say it's only the preview's size, not HD art's 2x / 4x
        ttk.Label(row, text=self._t("zoom_label")).pack(side="left", padx=(0, 6))
        for value in (1, 2):
            ttk.Radiobutton(row, text=self._t(f"zoom_{value}x"), value=value, variable=self.zoom,
                            command=self._zoom_chosen).pack(side="left", padx=(0, 8))
        self.note = ttk.Label(self.frame, text="", wraplength=480, justify="left", foreground="#666666")
        self.note.pack(anchor="w")
        self.screen = screen or (self.frame.winfo_screenwidth(), self.frame.winfo_screenheight())
        self._cache = {}                     # the scene, filled by the worker: folder, frame (frame, focus), fallback
        self._result = {}                    # "done": the worker's result, read on the main thread
        self._job = self._poll_job = None
        self.photo = None
        self._worker = None
        self._again = False
        self._closed = False
        self._wanted = self._shown = 0
        self.frame.bind("<Destroy>", self._destroyed, add="+")

    def pack(self, **options) -> None:
        self.frame.pack(**options)

    def _zoom_chosen(self) -> None:
        self._zoom_picked = True
        self.changed()

    def changed(self) -> None:
        if self._closed:
            return
        if self._job is not None:
            self.frame.after_cancel(self._job)
        self._job = self.frame.after(DEBOUNCE_MS, self.draw)

    def _destroyed(self, event) -> None:
        """The pane's frame is going away (main thread): stop polling and drop every Tk reference here, so a draw
        still running in the worker can never be the last holder of a Tk object (Tcl aborts when one is freed off the
        main thread). The worker holds no reference to the pane, so it just finishes and its result is dropped."""
        if event.widget is not self.frame or self._closed:
            return
        self._closed = True
        for job in (self._job, self._poll_job):
            if job is not None:
                try:
                    self.frame.after_cancel(job)
                except Exception:
                    pass
        self._job = self._poll_job = None
        self.photo = None
        _gc_resume()

    def draw(self) -> None:
        """Draws in a worker thread (the AI 4K Filter takes about a second in numpy); the newest request wins.
        The worker touches no Tk object and holds no reference to the pane: only the scene function, the scene cache
        (a dict) and a result box (a dict) that the main thread reads in _poll."""
        import threading
        self._job = None
        if self._closed:
            return
        self._wanted += 1
        wanted = self._wanted
        style, strength, stretch = self.settings()
        zoom = self.zoom.get() if self._zoom_picked else None
        folder = str(self.folder() or "").strip().strip('"')
        scene, cache, screen, box = self.scene, self._cache, self.screen, self._result

        def work() -> None:
            _workers_gc(+1)
            try:
                _work()
            finally:
                _workers_gc(-1)

        def _work() -> None:
            try:
                if cache.get("folder") != folder or "frame" not in cache:
                    try:
                        found = scene(folder) if folder else None
                    except Exception:      # unreadable game files: the test picture
                        found = None
                    cache.update(folder=folder, frame=found or test_pattern(), fallback=found is None)
                frame, focus = cache["frame"]
                z = zoom or best_zoom(frame, focus, screen, stretch=stretch)
                done = preview(frame, focus, style, strength, screen=screen, stretch=stretch, zoom=z)
                box["done"] = (wanted, done, cache["fallback"], style, z)
            except Exception as exc:        # shown as a note; the patcher keeps working
                box["done"] = (wanted, None, False, str(exc), zoom or 1)     # worded on the main thread (show)
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=work, daemon=True)
            self._worker.start()
            self._poll()
        else:                               # drawn again when the running one ends
            self._again = True

    def _poll(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        if self._worker is not None and self._worker.is_alive():
            self._poll_job = self.frame.after(40, self._poll)
            return
        self._worker = None
        _gc_resume()
        done = self._result.pop("done", None)
        if done is not None:
            self.show(*done)
        if self._again or self._shown < self._wanted:
            self._again = False
            self._wanted -= 1
            self.draw()

    def _t(self, key: str) -> str:
        """The pane's string `key`, translated by the patcher's text() when it gave one (else the English)."""
        default = TEXTS[key]
        if self.text is None:
            return default
        try:
            found = self.text(key, default)
        except Exception:
            return default
        return found if isinstance(found, str) and found else default

    def show(self, wanted: int, done, fallback: bool, style: str, zoom: int = 1) -> None:
        """`style` is the style drawn, or (when `done` is None) the error's message."""
        self._shown = wanted
        if not self._zoom_picked:
            self.zoom.set(zoom)
        if done is None:
            try:
                message = self._t("error").format(error=style)
            except (KeyError, IndexError, ValueError):
                message = ERROR_NOTE.format(error=style)
            self.note.configure(text=message)
            return
        w, h, rgb = done
        self.photo = self.tk.PhotoImage(master=self.frame, data=ppm(w, h, rgb), format="PPM")
        self.canvas.configure(image=self.photo)
        notes = [self._t("note_fallback")] if fallback else []
        if style == "upscaled-art":
            notes.append(self._t("note_upscaled"))
        if np is None:
            notes.append(self._t("note_slow"))
        self.note.configure(text=" ".join(notes))
