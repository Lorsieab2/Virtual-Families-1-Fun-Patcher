"""Skin Tones in HD Upscaled Art: the per-sheet skin data the picture kit's GPU skin-tone path reads (the kit's
ua_toned(surface, base_surface, tone, base_x, base_y), the format fixed with the Fish and Plant Tycoon Fix Patcher,
2026-12-10, and used the same way by the Virtual Villagers patcher's vv_skin_tone_art.write_hd_skin_data).

Per sheet of people (vf1_skin_art.COLUMNS), into the "Upscaled Art" folder beside the 4x art (SUBFOLDER; the Virtual
Villagers patcher writes these files straight into its "Upscaled Art" folder, not a subfolder):

  * hd_mask_<sheet>.png     the sheet's size (1x): each pixel's share of the tone, 0..255, in r = g = b = a -- what
                            vf1skin.dll gives it (vf1_skin_art.share: the shipped mask against the sprite's alpha).
  * hd_lut_NN_<sheet>.png   one per tone NN (01..10, the tones vf1skin.dll draws): 256 wide, indexed by the untoned
                            colour's Rec.601 luminance (77 R + 150 G + 29 B) >> 8; one row per cell (row = y * columns
                            + x on the sheet's cell grid); each pixel the toned RGB (alpha 255).
  * hd_cells_<sheet>.txt    "cw ch", a cell's width and height.

THE TONED COLOUR is exactly what vf1skin.dll writes (native/vf1skin/vf1skin.cpp ToneCells / ShadeColours / Lips) for a
pixel at a whole share: this file is that C, operation for operation, in Python doubles (the DLL sets the x87 to double
precision for the recolour, so every +, -, *, / and comparison is the same IEEE double), with skin_tables.h's numbers
made the way tools/vf1_skin_tables.py makes them (its own Newton cube root, its stored-value table SkinEncode, its
lightness ordering and its Neumaier sums).  patcher/vf1_skin_art.py is the same method but rounds differently (to one
colour level, tests/test_skin_tone_draw.py), so it is not used for the colours here; tests/test_skin_hd_data.py holds
this file's colours to the built DLL's, pixel for pixel, in emulation.

What a pixel's toned colour depends on: not only its colour and the tone.  The DLL shades each PERSON of a row of
cells on their own skin (their reach and middle, vf1_skin_art's docstring), so one colour tones differently from person
to person -- hence a LUT row per cell (a cell is always one person's).  And on a head sheet a small mouth drawn inside
the mask is "pulled" out of it (vf1_skin_art.lip_pixels, LIP_PULL): the DLL gives those skin pixels a lip colour
(lip_piece) instead.  Each pixel is placed with the colour the DLL gives that pixel.

THE LUT ROW of a cell: every (source colour -> toned colour) pair found among the cell's skin pixels (share > 0) is
placed at lum(source); where two pairs at one luminance tone differently (a COLLISION) the one with the most pixels
wins (then the lower source colour, then the lower toned colour) and the collision is counted; the gaps between placed
entries are filled in a straight line (rounded to nearest, halves up), the ends held flat.  A cell with no skin is the
identity gray (v, v, v), as in the Virtual Villagers patcher.

Not carried by this data (reported, not hidden): the lips the DLL tones OUTSIDE the mask (share 0 there) -- the GPU
path leaves those pixels as the art draws them; `Report.lips_outside` counts them.

A sheet whose file is not the vanilla one masks.json names (SHA-256) is skipped, as vf1skin.dll refuses it.
"""
from __future__ import annotations

import bisect
import hashlib
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import vf1_picture_image as pi
import vf1_skin_art as art
import vf1_skin_tones as tones

SUBFOLDER = "Upscaled Art"           # the kit's FOLDER (picture_kit.upscaled_art), under the Patcher Files folder
TONES = tuple(range(1, tones.TONE_COUNT + 1))     # skin_tables.h SKIN_TONE_COUNT: the tones vf1skin.dll draws
SOLID_SHARE = art.SOLID_SHARE
COLOUR_MOST = (1 << 17) // 4 * 3     # vf1skin.cpp COLOUR_MOST: a person with more colours is not toned (whole row)
SKIN_MOST_FRAMES = 32
LIP_CELL_MOST, LIP_SIDE_MOST = 128 * 128, 256


def mask_name(sheet: str) -> str:
    return f"hd_mask_{Path(sheet).stem}.png"


def lut_name(tone: int, sheet: str) -> str:
    return f"hd_lut_{tone:02d}_{Path(sheet).stem}.png"


def cells_name(sheet: str) -> str:
    return f"hd_cells_{Path(sheet).stem}.txt"


def luminance(rgb: int) -> int:
    """Rec.601 luminance of 0xBBGGRR, as the kit's shader indexes the LUT: (77 R + 150 G + 29 B) >> 8."""
    return (77 * (rgb & 0xFF) + 150 * (rgb >> 8 & 0xFF) + 29 * (rgb >> 16)) >> 8


# ---- skin_tables.h, made as tools/vf1_skin_tables.py makes it ------------------------------------------------------
FLOOR, CEIL, GIVE = art.L_FLOOR, art.L_CEIL, art.GIVE
SHADING, CHROMA_FLOOR, SHADOW_CHROMA = art.SHADING, art.CHROMA_FLOOR, art.SHADOW_CHROMA
SHEEN_MAX, SHEEN_POWER, SHEEN_CHROMA = art.SHEEN_MAX, art.SHEEN_POWER, art.SHEEN_CHROMA
SHADOW_SHADING, SHADOW_FLOOR, FEATURE_GIVE = art.SHADOW_SHADING, art.SHADOW_FLOOR, art.FEATURE_GIVE
FRAME_FULL, ANCHOR_STEPS, PERCENTILES = art.FRAME_FULL, art.ANCHOR_STEPS, art.PERCENTILES
TO_LMS = ((0.4122214708, 0.5363325363, 0.0514459929), (0.2119034982, 0.6806995451, 0.1073969566),
          (0.0883024619, 0.2817188376, 0.6299787005))
TO_LAB = ((0.2104542553, 0.7936177850, -0.0040720468), (1.9779984951, -2.4285922050, 0.4505937099),
          (0.0259040371, 0.7827717662, -0.8086757660))
LAB_TO_LMS = ((1.0, 0.3963377774, 0.2158037573), (1.0, -0.1055613458, -0.0638541728),
              (1.0, -0.0894841775, -1.2914855480))
LMS_TO_LINEAR = ((4.0767416621, -3.3077115913, 0.2309699292), (-1.2684380046, 2.6097574011, -0.3413193965),
                 (-0.0041960863, -0.7034186147, 1.7076147010))
LINEAR = tuple(art._LINEAR)


def _decode(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


ENCODE = tuple(_decode((v - 0.5) / 255) for v in range(1, 256))
DEG_TO_RAD, RAD_TO_DEG = math.pi / 180.0, 180.0 / math.pi


@dataclass(frozen=True)
class Tone:
    """skin_tables.h SkinTone."""
    name: str
    L: float
    chroma: float
    cos_hue: float
    sin_hue: float
    lit_keep: float
    lit_cap: float
    hue: float
    tint: int
    tint_chroma: float
    tint_turn: float
    mean_above: float


def _tone(row) -> Tone:
    name, _hex, L, c, hue = row
    h = math.radians(hue)
    tint, tint_c, turn = 0, 0.0, 0.0
    if name in art.SHADOW_TINT:
        _tl, tint_c, tint_h = art.oklch(art.SHADOW_TINT[name])
        tint, turn = 1, math.radians((tint_h - hue + 180) % 360 - 180)
    return Tone(name, L, c, math.cos(h), math.sin(h), float(art.LIT_KEEP.get(name, 1.0)),
                float(art.LIT_CAP.get(name, 0.0)), h, tint, tint_c, turn, float(art.MEAN_ABOVE[name]))


SKIN_TONES = {k: _tone(row) for k, row in enumerate(art.TONE_TABLE, 1)}


# ---- vf1skin.cpp's recolour, operation for operation ---------------------------------------------------------------
def _min(a, b):
    return a if a < b else b


def _max(a, b):
    return a if a > b else b


def cube_root(v: float) -> float:
    """vf1skin.cpp CubeRoot (Newton's method)."""
    if v <= 0:
        return 0.0
    x = 0.2 if v < 0.008 else (0.4 if v < 0.125 else 0.8)
    for _ in range(40):
        nxt = x - (x * x * x - v) / (3 * x * x)
        if nxt == x:
            break
        x = nxt
    return x


_LIGHT: dict[int, float] = {}


def lightness(rgb: int) -> float:
    """vf1skin.cpp Lightness of 0xBBGGRR (cached)."""
    v = _LIGHT.get(rgb)
    if v is None:
        l0, l1, l2 = LINEAR[rgb & 0xFF], LINEAR[rgb >> 8 & 0xFF], LINEAR[rgb >> 16]
        v = 0.0
        for i in range(3):
            m = TO_LMS[i]
            v += TO_LAB[0][i] * cube_root(m[0] * l0 + m[1] * l1 + m[2] * l2)
        _LIGHT[rgb] = v
    return v


(_A0, _A1, _A2), (_B0, _B1, _B2), (_C0, _C1, _C2) = LAB_TO_LMS
(_P0, _P1, _P2), (_Q0, _Q1, _Q2), (_R0, _R1, _R2) = LMS_TO_LINEAR
_LOW, _HIGH = -1e-4, 1 + 1e-4


def _linear(L: float, c: float, cos_h: float, sin_h: float):
    """vf1skin.cpp Linear: (inside sRGB, linear r g b), the same products and sums in the same order."""
    a, b = c * cos_h, c * sin_h
    x = _A0 * L + _A1 * a + _A2 * b
    y = _B0 * L + _B1 * a + _B2 * b
    z = _C0 * L + _C1 * a + _C2 * b
    x, y, z = x * x * x, y * y * y, z * z * z
    r = _P0 * x + _P1 * y + _P2 * z
    g = _Q0 * x + _Q1 * y + _Q2 * z
    bl = _R0 * x + _R1 * y + _R2 * z
    return (_LOW <= r <= _HIGH and _LOW <= g <= _HIGH and _LOW <= bl <= _HIGH), (r, g, bl)


def _fits(L: float, c: float, cos_h: float, sin_h: float) -> bool:
    a, b = c * cos_h, c * sin_h
    x = _A0 * L + _A1 * a + _A2 * b
    y = _B0 * L + _B1 * a + _B2 * b
    z = _C0 * L + _C1 * a + _C2 * b
    x, y, z = x * x * x, y * y * y, z * z * z
    v = _P0 * x + _P1 * y + _P2 * z
    if v < _LOW or v > _HIGH:
        return False
    v = _Q0 * x + _Q1 * y + _Q2 * z
    if v < _LOW or v > _HIGH:
        return False
    v = _R0 * x + _R1 * y + _R2 * z
    return not (v < _LOW or v > _HIGH)


def to_rgb(L: float, c: float, cos_h: float, sin_h: float, floor: float, toward: float) -> int:
    """vf1skin.cpp ToRgb: 0xBBGGRR."""
    floor = _min(floor, c)
    if not _fits(L, floor, cos_h, sin_h):
        lo, hi = L, toward
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(mid, floor, cos_h, sin_h):
                hi = mid
            else:
                lo = mid
        L = hi
    if not _fits(L, c, cos_h, sin_h):
        lo, hi = floor, c
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(L, mid, cos_h, sin_h):
                lo = mid
            else:
                hi = mid
        c = lo
    out = _linear(L, c, cos_h, sin_h)[1]
    v = [bisect.bisect_right(ENCODE, 0.0 if o < 0 else (1.0 if o > 1 else o)) for o in out]
    return v[0] | v[1] << 8 | v[2] << 16


def scales(t: Tone, down: float, up: float, floor: float = FLOOR, give: float = GIVE):
    s_down0 = _max(_min(1.0, (t.L - floor) / _max(down, 1e-6)), 0.0)
    s_up0 = _max(_min(1.0, (CEIL - t.L) / _max(up, 1e-6)), 0.0)
    more_up = _min(1 + give * (1 - s_down0), (CEIL - t.L) / _max(up, 1e-6))
    more_down = _min(1 + give * (1 - s_up0), (t.L - floor) / _max(down, 1e-6))
    return (more_down if s_up0 < 1 else s_down0), (more_up if s_down0 < 1 else s_up0)


def tone_light(t: Tone, raw: float, up_raw: float, s_down: float, s_up: float):
    """vf1skin.cpp ToneLight: (light, lit)."""
    lit = math.pow(_min(_max(raw / _max(up_raw, 1e-6), 0.0), 1.0), SHEEN_POWER)
    offset = raw * SHADING
    light = _min(_max(t.L + (offset * s_down if offset < 0 else offset * s_up) + lit * SHEEN_MAX, FLOOR), CEIL)
    if light > t.L:
        light = t.L + t.lit_keep * (light - t.L)
    if light > t.L and t.lit_cap > 0:
        light = t.L + t.lit_cap * math.tanh((light - t.L) / t.lit_cap)
    return light, lit


def shadow_light(t: Tone, raw: float, down_raw: float, up_raw: float) -> float:
    s_down, _s = scales(t, down_raw * SHADOW_SHADING, up_raw * SHADING + SHEEN_MAX, SHADOW_FLOOR, FEATURE_GIVE)
    return _min(_max(t.L + raw * SHADOW_SHADING * s_down, SHADOW_FLOOR), CEIL)


def middle(t: Tone, lo: float, hi: float, frames: int, colours) -> float:
    """vf1skin.cpp Middle; `colours`: (light, weight), darkest first."""
    target = t.L + t.mean_above
    per = frames / float(FRAME_FULL)
    a, b = lo, hi
    L, keep, cap = t.L, t.lit_keep, t.lit_cap
    pw, mx = math.pow, SHEEN_MAX
    lights = [light for light, _w in colours]
    for _ in range(ANCHOR_STEPS):
        mid = (a + b) / 2
        up = hi - mid
        s_down, s_up = scales(t, (mid - lo) * SHADING, up * SHADING)
        upm = _max(up, 1e-6)
        total = 0.0
        split = bisect.bisect_left(lights, mid)
        # below the middle (raw < 0): no sheen (pow(0, 0.9) is 0, adding 0.0 changes nothing) and never above L
        for light, weight in colours[:split]:
            v = L + (light - mid) * SHADING * s_down
            total += weight * (FLOOR if not v > FLOOR else v)
        for light, weight in colours[split:]:
            raw = light - mid
            q = raw / upm
            lit = pw(q if q < 1.0 else 1.0, SHEEN_POWER) if q > 0.0 else 0.0     # pow(0, 0.9) is 0
            offset = raw * SHADING
            v = L + (offset * s_down if offset < 0 else offset * s_up) + lit * mx
            v = FLOOR if not v > FLOOR else v
            v = v if v < CEIL else CEIL
            if v > L:
                v = L + keep * (v - L)
                if v > L and cap > 0:
                    v = L + cap * math.tanh((v - L) / cap)
            total += weight * v
        if total / per > target:
            a = mid
        else:
            b = mid
    return (a + b) / 2


def shade_one(t: Tone, raw: float, down_raw: float, up_raw: float, s_down: float, s_up: float) -> int:
    """vf1skin.cpp ShadeOne: 0xBBGGRR."""
    lit = 0.0
    if raw < 0:
        light = shadow_light(t, raw, down_raw, up_raw)
    else:
        light, lit = tone_light(t, raw, up_raw, s_down, s_up)
    offset = raw * SHADING
    depth = _min(_max(-offset / _max(down_raw * SHADING, 1e-6), 0.0), 1.0)
    chroma, cos_h, sin_h = t.chroma, t.cos_hue, t.sin_hue
    if t.tint and depth > 0:
        chroma = t.chroma + (t.tint_chroma - t.chroma) * depth
        h = t.hue + t.tint_turn * depth
        cos_h, sin_h = math.cos(h), math.sin(h)
    return to_rgb(light, chroma * (1 + SHADOW_CHROMA * depth) * (1 + SHEEN_CHROMA * lit), cos_h, sin_h,
                  CHROMA_FLOOR * chroma * _min(1.0, light / t.L), t.L)


# ---- the lips (vf1skin.cpp Oklab, LipSteps, LipPiece) ----------------------------------------------------------------
def oklab(rgb: int):
    """vf1skin.cpp Oklab: ((L, a, b), hue in degrees, chroma)."""
    l0, l1, l2 = LINEAR[rgb & 0xFF], LINEAR[rgb >> 8 & 0xFF], LINEAR[rgb >> 16]
    cube = [cube_root(m[0] * l0 + m[1] * l1 + m[2] * l2) for m in TO_LMS]
    v = [0.0, 0.0, 0.0]
    for k in range(3):
        for i in range(3):
            v[k] += TO_LAB[k][i] * cube[i]
    h = math.fmod(math.atan2(v[2], v[1]) * RAD_TO_DEG, 360.0)
    if h != 0 and h < 0:
        h += 360.0
    c = math.hypot(v[1], v[2])
    return (v[0], c * math.cos(h * DEG_TO_RAD), c * math.sin(h * DEG_TO_RAD)), h, c


def _distance(a, b) -> float:
    return math.sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]))


def _nsum(values) -> float:
    """vf1skin.cpp Sum (Neumaier)."""
    total = c = 0.0
    for x in values:
        t = total + x
        if abs(total) >= abs(x):
            c += (total - t) + x
        else:
            c += (x - t) + total
        total = t
    return total + c if c != 0 and c - c == 0 else total


def _median(values) -> float:
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def lip_steps(shaded: float, top: float, cheek_l: float, gap: float, tone_l: float) -> list[float]:
    steps = 16
    darker = [shaded + (SHADOW_FLOOR - shaded) * k / steps for k in range(steps + 1)] \
        if shaded > SHADOW_FLOOR else [shaded]
    if cheek_l >= art.LIP_LIGHT_FIRST and tone_l >= art.LIP_DARK_TONE:
        out = list(darker)
        if top > shaded:
            out += [shaded + (top - shaded) * k / (2 * steps) for k in range(1, 2 * steps + 1)]
        return out
    start = _min(_max(shaded, cheek_l + _max(art.LIP_LIFT, gap)), top)
    return [start + (top - start) * k / (2 * steps) for k in range(2 * steps + 1)] + darker


def lip_piece(t: Tone, rgbs, centre: float, cheek, toned, down: float, up: float) -> list[int]:
    """vf1skin.cpp LipPiece: the made colours of one piece (its art colours `rgbs` in sheet order)."""
    labs, hues, chromas = [], [], []
    for rgb in rgbs:
        lab, h, c = oklab(rgb)
        labs.append(lab)
        hues.append(h)
        chromas.append(c)
    n = len(rgbs)
    min_l = min(lab[0] for lab in labs)
    ref_l = sorted(lab[0] for lab in labs)[n // 2]
    target = _nsum(_distance(lab, cheek) for lab in labs) / n
    gap, want = abs(ref_l - cheek[0]), target * (1 + art.LIP_MARGIN)
    s_down, s_up = scales(t, down * SHADING, up * SHADING)
    shaded = lightness(shade_one(t, ref_l - centre, down, up, s_down, s_up))
    top = _min(toned[0] + _max(gap, want) + ref_l - min_l, CEIL)
    best, best_d = None, -1.0
    for step in lip_steps(shaded, top, toned[0], gap, t.L):
        made, dists = [], []
        for lab, h, c in zip(labs, hues, chromas):
            L = _min(_max(step + lab[0] - ref_l, 0.0), CEIL)
            m = to_rgb(L, c, math.cos(h * DEG_TO_RAD), math.sin(h * DEG_TO_RAD), 0.0, L)
            made.append(m)
            dists.append(_distance(oklab(m)[0], toned))
        d = _nsum(dists) / n
        if d >= want:
            return made
        if d > best_d:
            best, best_d = made, d
    return best


# ---- one sheet ---------------------------------------------------------------------------------------------------------
def share(mask_value: int, alpha: int) -> int:
    """vf1skin.cpp Share."""
    if not mask_value or not alpha:
        return 0
    v = (mask_value * 255 + alpha - 1) // alpha
    return v if v < 255 else 255


def _blend(c: int, rgb: int, part: int) -> int:
    q = 255 - part
    out = 0
    for s in (0, 8, 16):
        out |= ((c >> s & 0xFF) * part * 2 + (rgb >> s & 0xFF) * q * 2 + 255) // 510 << s
    return out


@dataclass
class Person:
    """One person of a row of cells (vf1skin.cpp ToneCells steps 0..2, tone-free part)."""
    x0: int
    x1: int
    any_solid: bool
    frames: int
    colours: list            # (light, weight) darkest first (Middle's order)
    keys: list               # 0xBBGGRR in the same order
    lo: float = 0.0
    hi: float = 0.0
    ok: bool = True


@dataclass
class Sheet:
    """A sheet of people, read: its pixels (RGBA), each pixel's share, its cell grid and its people."""
    name: str
    width: int
    height: int
    data: bytes
    shares: bytearray
    columns: int
    rows: int
    cw: int
    ch: int
    people: int
    lips: bool
    skin_x: list = field(default_factory=list)     # per line: the x of every pixel with a share

    def rgb(self, i: int) -> int:
        d = self.data
        return d[4 * i] | d[4 * i + 1] << 8 | d[4 * i + 2] << 16

    @property
    def person_width(self) -> int:
        return self.width // self.people


def read_sheet(images: Path, name: str, info: dict) -> Sheet | None:
    """The sheet `name` of the Images folder with its shipped mask, or None when vf1skin.dll would refuse it (no
    file, not the vanilla file, a mask that does not fit)."""
    path = Path(images) / name
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != info["sheet_sha256"]:
        return None
    image = pi.decode_png(raw)
    skin = art                     # the shipped masks, through vf1_skin_art (the one reader)
    w, h, mask_rows = skin.read_mask((skin.MASKS / name).read_bytes())
    if (w, h) != (image.width, image.height):
        return None
    data = image.data              # (only read: no copy of a 53 MB sheet)
    shares = bytearray(w * h)
    skin_x = []
    run = re.compile(rb"[^\x00]+")
    for y, values in enumerate(mask_rows):
        xs = []
        base = y * w
        for m in run.finditer(values):
            for x in range(m.start(), m.end()):
                s = share(values[x], data[4 * (base + x) + 3])
                if s:
                    shares[base + x] = s
                    xs.append(x)
        skin_x.append(xs)
    columns, rows = art.COLUMNS[name], info["rows"]
    return Sheet(name, w, h, data, shares, columns, rows, w // columns, h // rows, art.PEOPLE_ACROSS[name],
                 name in art.LIP_SHEETS, skin_x)


def people_of_row(s: Sheet, row: int) -> list[Person]:
    """vf1skin.cpp ToneCells steps 0 and 1 and the reach of step 2, for every person of row `row`."""
    out = []
    pw, cw = s.person_width, s.cw
    for x0 in range(0, s.width, pw):
        x1 = min(x0 + pw, s.width)
        frame_all, frame_solid = [0] * SKIN_MOST_FRAMES, [0] * SKIN_MOST_FRAMES
        any_solid = 0
        lines = []
        for y in range(row * s.ch, (row + 1) * s.ch):
            xs = [x for x in s.skin_x[y] if x0 <= x < x1]
            lines.append((y, xs))
            for x in xs:
                part = s.shares[y * s.width + x]
                frame_all[(x - x0) // cw] += 1
                if part >= SOLID_SHARE:
                    frame_solid[(x - x0) // cw] += 1
                    any_solid += 1
        counted = frame_solid if any_solid else frame_all
        frames = sum(min(n, FRAME_FULL) for n in counted)
        found: dict[int, list] = {}          # rgb: [all, count, weight]
        ok = True
        pixels = solid = 0
        for y, xs in lines:
            for x in xs:
                i = y * s.width + x
                part = s.shares[i]
                rgb = s.rgb(i)
                c = found.get(rgb)
                if c is None:
                    if len(found) >= COLOUR_MOST:
                        ok = False
                        break
                    c = found[rgb] = [0, 0, 0.0]
                c[0] += 1
                pixels += 1
                if part >= SOLID_SHARE:
                    c[1] += 1
                    solid += 1
                if not any_solid or part >= SOLID_SHARE:
                    f = counted[(x - x0) // cw]
                    c[2] += 1.0 / float(FRAME_FULL if f < FRAME_FULL else f)
            if not ok:
                break
        keys = sorted(found, key=lambda k: (lightness(k), k))
        p = Person(x0, x1, bool(any_solid), frames, [(lightness(k), found[k][2]) for k in keys], keys, ok=ok)
        if ok and pixels:
            count_all = not solid
            n = pixels if count_all else solid
            ordered = [(lightness(k), found[k][0] if count_all else found[k][1]) for k in keys]

            def light_at(index):
                seen = 0
                for light, m in ordered:
                    seen += m
                    if index < seen:
                        return light
                return ordered[-1][0]

            def percentile(q):
                at = ((n - 1) * q) / 100
                lo = int(at)
                hi = lo + 1 if lo + 1 < n else n - 1
                a, b = light_at(lo), light_at(hi)
                return a + (b - a) * (at - lo)
            p.lo, p.hi = percentile(PERCENTILES[0]), percentile(PERCENTILES[2])
        out.append(p)
    return out


def shade_person(p: Person, tone: int) -> tuple[float, dict[int, int]]:
    """(middle, {rgb: toned rgb}) of person `p` in `tone` (vf1skin.cpp Middle and ShadeColours)."""
    t = SKIN_TONES[tone]
    if not p.keys:
        return 0.0, {}
    mid = middle(t, p.lo, p.hi, p.frames, p.colours)
    down, up = mid - p.lo, p.hi - mid
    return mid, dict(zip(p.keys, shade_many(t, [light - mid for light, _w in p.colours], down, up)))


def shade_many(t: Tone, raws, down_raw: float, up_raw: float) -> list[int]:
    """shade_one of each of `raws` (ShadeColours): the same arithmetic, the per-person Scales worked out once."""
    s_down, s_up = scales(t, down_raw * SHADING, up_raw * SHADING)
    shadow_s, _s = scales(t, down_raw * SHADOW_SHADING, up_raw * SHADING + SHEEN_MAX, SHADOW_FLOOR, FEATURE_GIVE)
    deep = _max(down_raw * SHADING, 1e-6)
    upm = _max(up_raw, 1e-6)
    L, keep, cap = t.L, t.lit_keep, t.lit_cap
    out = []
    for raw in raws:
        lit = 0.0
        if raw < 0:
            light = _min(_max(L + raw * SHADOW_SHADING * shadow_s, SHADOW_FLOOR), CEIL)
        else:
            q = raw / upm
            lit = math.pow(0.0 if not q > 0.0 else (q if q < 1.0 else 1.0), SHEEN_POWER)
            offset = raw * SHADING
            light = _min(_max(L + (offset * s_down if offset < 0 else offset * s_up) + lit * SHEEN_MAX, FLOOR), CEIL)
            if light > L:
                light = L + keep * (light - L)
            if light > L and cap > 0:
                light = L + cap * math.tanh((light - L) / cap)
        offset = raw * SHADING
        depth = _min(_max(-offset / deep, 0.0), 1.0)
        chroma, cos_h, sin_h = t.chroma, t.cos_hue, t.sin_hue
        if t.tint and depth > 0:
            chroma = t.chroma + (t.tint_chroma - t.chroma) * depth
            h = t.hue + t.tint_turn * depth
            cos_h, sin_h = math.cos(h), math.sin(h)
        out.append(to_rgb(light, chroma * (1 + SHADOW_CHROMA * depth) * (1 + SHEEN_CHROMA * lit), cos_h, sin_h,
                          CHROMA_FLOOR * chroma * _min(1.0, light / L), L))
    return out


def _red_not_warm(rgb: int) -> bool:
    hue, c = art.hue_and_chroma(rgb & 0xFF, rgb >> 8 & 0xFF, rgb >> 16)
    return c >= art.LIP_C and (hue >= art.LIP_HUES[0] or hue <= art.LIP_HUES[1]) and \
        not (art.LIP_WARM < hue < art.LIP_HUES[0])


def cell_lips(s: Sheet, row: int, p: Person, cx0: int, cx1: int, every: bool) -> list[list[int]]:
    """The lip pieces (sheet pixel numbers, each sorted) vf1skin.cpp Lips tones in cell columns cx0..cx1 of row `row`
    (vf1_skin_art.lip_pixels, which the DLL's LipFind follows number for number).  Unless `every`, only when a skin
    pixel there could be pulled out of the mask (red and not warm), and only the pieces holding a skin pixel."""
    w, h = cx1 - cx0, s.ch
    if not s.lips or not p.ok or not p.keys or w <= 0 or w > LIP_SIDE_MOST or h > LIP_SIDE_MOST \
            or w * h > LIP_CELL_MOST or s.cw * s.ch > LIP_CELL_MOST:
        return []
    top = row * s.ch
    head = [(y - top) * s.width + x for y in range(top, top + h) for x in s.skin_x[y] if cx0 <= x < cx1]
    solid = sum(1 for i in head if not p.any_solid or s.shares[top * s.width + i] >= SOLID_SHARE)
    if not head or solid < art.HEAD_MIN:
        return []
    if not every and not any(_red_not_warm(s.rgb(top * s.width + i)) for i in head):
        return []
    band = s.data[4 * top * s.width:4 * (top + h) * s.width]
    found = art.lip_pixels(band, s.width, h, cx0, cx1, head, set(head))
    if not found:
        return []
    skin = set(head)
    return [[top * s.width + i for i in piece] for piece in art.pieces(found, s.width)
            if every or not skin.isdisjoint(piece)]


def tone_lips(s: Sheet, row: int, pieces, tone: int, mid: float, p: Person, values: dict[int, int],
              cx0: int, cx1: int) -> dict[int, int]:
    """{sheet pixel: made rgb} of `pieces` (cell_lips) in `tone` (vf1skin.cpp Lips: each piece with the cheek round
    it, the skin within LIP_RING not lips, on the art and toned)."""
    t = SKIN_TONES[tone]
    found = {i for piece in pieces for i in piece}
    top = row * s.ch
    out = {}
    for piece in pieces:
        ring = set()
        for i in piece:
            y, x = divmod(i, s.width)
            for yy in range(y - art.LIP_RING, y + art.LIP_RING + 1):
                for xx in range(x - art.LIP_RING, x + art.LIP_RING + 1):
                    if not (top <= yy < top + s.ch and cx0 <= xx < cx1):
                        continue
                    j = yy * s.width + xx
                    if s.shares[j] and j not in found:
                        ring.add(j)
        if not ring:
            continue
        arts = [oklab(s.rgb(j))[0] for j in ring]
        done = []
        for j in ring:
            c = values[s.rgb(j)]
            if s.shares[j] < 255:
                c = _blend(c, s.rgb(j), s.shares[j])
            done.append(oklab(c)[0])
        cheek = tuple(_median([v[q] for v in arts]) for q in range(3))
        toned = tuple(_median([v[q] for v in done]) for q in range(3))
        made = lip_piece(t, [s.rgb(i) for i in piece], mid, cheek, toned, mid - p.lo, p.hi - mid)
        out.update(zip(piece, made))
    return out


def tone_row(s: Sheet, row: int, tone: int, every_lip: bool = True) -> dict[int, int]:
    """{sheet pixel: rgb} of every pixel vf1skin.dll changes in row `row` in `tone` (its MakeRow), at each pixel's
    own share; with `every_lip` the lips outside the mask too."""
    out = {}
    for p in people_of_row(s, row):
        if not p.ok:
            return {}
        mid, values = shade_person(p, tone)
        for y in range(row * s.ch, (row + 1) * s.ch):
            for x in s.skin_x[y]:
                if p.x0 <= x < p.x1:
                    i = y * s.width + x
                    c = values[s.rgb(i)]
                    out[i] = c if s.shares[i] >= 255 else _blend(c, s.rgb(i), s.shares[i])
        if values and s.lips:
            for cx0 in range(p.x0, p.x1, s.cw):
                cx1 = min(cx0 + s.cw, p.x1)
                pieces = cell_lips(s, row, p, cx0, cx1, every_lip)
                out.update(tone_lips(s, row, pieces, tone, mid, p, values, cx0, cx1))
    return out


# ---- the LUTs ---------------------------------------------------------------------------------------------------------
def lut_row(pairs: dict[tuple[int, int], int]) -> tuple[list[int], int]:
    """(256 toned 0xBBGGRR by source luminance, collisions) from {(source, toned): pixels}."""
    by_lum: dict[int, dict[tuple[int, int], int]] = {}
    for pair, n in pairs.items():
        by_lum.setdefault(luminance(pair[0]), {})[pair] = n
    if not by_lum:
        return [v | v << 8 | v << 16 for v in range(256)], 0
    placed, collisions = {}, 0
    for lum, found in by_lum.items():
        if len({toned for _src, toned in found}) > 1:
            collisions += 1
        placed[lum] = max(found.items(), key=lambda kv: (kv[1], -kv[0][0], -kv[0][1]))[0][1]
    keys = sorted(placed)
    row = []
    j = 0
    for lum in range(256):
        if lum <= keys[0]:
            row.append(placed[keys[0]])
        elif lum >= keys[-1]:
            row.append(placed[keys[-1]])
        else:
            while keys[j + 1] < lum:
                j += 1
            a, b = keys[j], keys[j + 1]
            if lum == a:
                row.append(placed[a])
                continue
            va, vb, span = placed[a], placed[b], b - a
            c = 0
            for sh in (0, 8, 16):
                c |= (((va >> sh & 0xFF) * (b - lum) + (vb >> sh & 0xFF) * (lum - a)) * 2 + span) // (2 * span) << sh
            row.append(c)
    return row, collisions


@dataclass
class Report:
    sheets: list = field(default_factory=list)
    collisions: int = 0                                   # LUT entries where pairs at one luminance disagreed
    collisions_by_sheet: dict = field(default_factory=dict)
    pulled: int = 0                                       # skin pixel-tones given a lip colour (in the LUTs)
    lips_outside: int = 0                                 # lip pixel-tones the DLL tones outside the mask (not here)
    rows_refused: int = 0                                 # rows vf1skin.dll would not tone (too many colours)
    seconds: float = 0.0


def sheet_files(s: Sheet, report: Report | None = None, on_cell=None) -> dict[str, bytes]:
    """{file name: bytes} of one sheet's mask, cells and LUTs.  `on_cell(sheet, tone, cell, pairs, row)` (tests) is given each
    cell's {(source, toned): pixels} and its LUT row."""
    report = report if report is not None else Report()
    cells = s.columns * s.rows
    luts = {tone: bytearray(256 * cells * 4) for tone in TONES}
    collisions = 0
    for row in range(s.rows):
        for p in people_of_row(s, row):
            # each cell's colours (tone-free): {cell: {rgb: pixels}}
            counts: dict[int, dict[int, int]] = {}
            for y in range(row * s.ch, (row + 1) * s.ch):
                for x in s.skin_x[y]:
                    if p.x0 <= x < p.x1 and x < s.columns * s.cw:
                        d = counts.setdefault(x // s.cw, {})
                        rgb = s.rgb(y * s.width + x)
                        d[rgb] = d.get(rgb, 0) + 1
            if not p.ok:
                report.rows_refused += 1
                counts = {}
            lips = {}
            if s.lips and p.ok and p.keys:
                for cx0 in range(p.x0, p.x1, s.cw):
                    pieces = cell_lips(s, row, p, cx0, min(cx0 + s.cw, p.x1), False)
                    if pieces:
                        lips[cx0] = pieces
            for tone in TONES:
                mid, values = shade_person(p, tone) if p.ok else (0.0, {})
                pulled: dict[int, dict[tuple[int, int], int]] = {}
                for cx0, pieces in lips.items():
                    made = tone_lips(s, row, pieces, tone, mid, p, values, cx0, min(cx0 + s.cw, p.x1))
                    for i, c in made.items():
                        if s.shares[i]:
                            d = pulled.setdefault(cx0 // s.cw, {})
                            d[(s.rgb(i), c)] = d.get((s.rgb(i), c), 0) + 1
                            report.pulled += 1
                        else:
                            report.lips_outside += 1
                for cx in range(p.x0 // s.cw, min(-(-p.x1 // s.cw), s.columns)):
                    pairs: dict[tuple[int, int], int] = {}
                    for rgb, n in counts.get(cx, {}).items():
                        pairs[(rgb, values[rgb])] = n
                    for (rgb, c), n in pulled.get(cx, {}).items():
                        pairs[(rgb, values[rgb])] -= n
                        if not pairs[(rgb, values[rgb])]:
                            del pairs[(rgb, values[rgb])]
                        pairs[(rgb, c)] = pairs.get((rgb, c), 0) + n
                    lut, n_coll = lut_row(pairs)
                    collisions += n_coll
                    cell = row * s.columns + cx
                    buf = luts[tone]
                    at = cell * 256 * 4
                    for c in lut:
                        buf[at] = c & 0xFF
                        buf[at + 1] = c >> 8 & 0xFF
                        buf[at + 2] = c >> 16
                        buf[at + 3] = 255
                        at += 4
                    if on_cell is not None:
                        on_cell(s.name, tone, cell, pairs, lut)
    report.collisions += collisions
    report.collisions_by_sheet[s.name] = collisions
    report.sheets.append(s.name)
    mask = pi.Image(s.width, s.height)
    md = mask.data
    for i, v in enumerate(s.shares):
        if v:
            md[4 * i:4 * i + 4] = bytes((v, v, v, v))
    out = {mask_name(s.name): pi.encode_png(mask), cells_name(s.name): f"{s.cw} {s.ch}".encode("ascii")}
    for tone in TONES:
        out[lut_name(tone, s.name)] = pi.encode_png(pi.Image(256, cells, luts[tone]))
    return out


def hd_skin_data(images: Path, report: Report | None = None, on_cell=None, sheets=None) -> dict[str, bytes]:
    """hd_skin_files with a Report filled in (and `on_cell`, `sheets`: a subset, for tests)."""
    report = report if report is not None else Report()
    start = time.perf_counter()
    out: dict[str, bytes] = {}
    for name, info in art.mask_info().items():
        if sheets is not None and name not in sheets:
            continue
        s = read_sheet(Path(images), name, info)
        if s is None:
            continue
        out.update(sheet_files(s, report, on_cell))
    report.seconds = time.perf_counter() - start
    return out


def hd_skin_files(images: Path) -> dict[str, bytes]:
    """{file name inside SUBFOLDER: bytes}: every toned sheet's hd_mask, hd_cells and hd_lut files, from the game's
    Images folder `images` (only read) and the masks the patcher ships."""
    return hd_skin_data(images)
