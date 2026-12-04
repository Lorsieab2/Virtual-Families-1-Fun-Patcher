"""Skin Tones: Ebony a teensy bit less light (the Virtual Villagers patcher, the owner, 2026-12-01, chose 85%).

LIT_KEEP {"Ebony": 0.85}: Ebony's lit skin keeps 85% of its rise above Ebony's own lightness. Shadows, the middle,
chroma and hue are unchanged; every other tone is unchanged. LIT_CAP {"Ebony": 0.12} (the owner, 2026-12-04, "B:
medium cap"): that rise is then softly capped, 0.12 * tanh(rise / 0.12). patcher/vf1_skin_art.py has the rules and
native/vf1skin/skin_tables.h (tools/vf1_skin_tables.py) gives vf1skin.dll the same share per tone. Pure Python: runs
everywhere. VVFP_SKIN_SRC (optional, only read): the Virtual Villagers patcher's src folder; shade() is compared with
its own on a grid of offsets for every tone.
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))
import vf1_skin_art as art  # noqa: E402

OFFSETS = (-0.1, 0.0, 0.05, 0.1, 0.18)


def _lightness(tone, offset):
    """The lightness shade() hands to oklch_to_rgb (its out_L), and the colour it returns."""
    seen = []
    real = art.oklch_to_rgb
    art.oklch_to_rgb = lambda L, *rest: (seen.append(L), real(L, *rest))[1]
    try:
        rgb = art.shade(offset, tone, 0.2, 0.18)
    finally:
        art.oklch_to_rgb = real
    return seen[0], rgb


def test_ebony_is_a_teensy_bit_less_light():
    assert art.LIT_KEEP == {"Ebony": 0.85}
    assert art.TONE_TABLE[9][0] == "Ebony"           # tone 10, the last
    old, cap = dict(art.LIT_KEEP), dict(art.LIT_CAP)
    try:
        art.LIT_CAP.clear()                          # LIT_KEEP alone (the cap is test_ebony_lit_skin_is_softly_capped)
        art.LIT_KEEP.clear()
        before = {row[0]: [_lightness(row, o) for o in OFFSETS] for row in art.TONE_TABLE}
        art.LIT_KEEP.update(old)
        after = {row[0]: [_lightness(row, o) for o in OFFSETS] for row in art.TONE_TABLE}
    finally:
        art.LIT_KEEP.clear()
        art.LIT_KEEP.update(old)
        art.LIT_CAP.update(cap)
    for row in art.TONE_TABLE:
        name, L = row[0], row[2]
        now = after[name]
        assert now[:2] == before[name][:2], (name, "shadows and the middle stay as they were")
        if name != "Ebony":
            assert now == before[name], (name, "every other tone is unchanged")
            continue
        for (l_now, rgb_now), (l_was, rgb_was) in zip(now[2:], before[name][2:]):
            assert l_was > L
            assert l_now == pytest.approx(l_was - 0.15 * (l_was - L), abs=1e-12)   # 15% of its rise taken off
            assert sum(rgb_now) < sum(rgb_was), "Ebony's lit side is darker than it was"
            assert sum(rgb_now) > sum(now[1][1]), "but still lighter than its middle"


def test_ebony_lit_skin_is_softly_capped():
    """The owner, 2026-12-04: "Some of the ebony shading on certain sprites lightens the skin too much", then chose
    "B: medium cap" (the Virtual Villagers patcher's LIT_CAP {"Ebony": 0.12}): Ebony's rise above its own lightness r
    becomes 0.12 * tanh(r / 0.12). Its lightest skin is darker and never more than 0.12 above Ebony; its shadows and
    middle are unchanged, its lit side keeps its order; every other tone is unchanged."""
    assert art.LIT_CAP == {"Ebony": 0.12}
    offsets = (-0.25, -0.1, 0.0, 0.02, 0.05, 0.1, 0.18, 0.3)
    old = dict(art.LIT_CAP)
    try:
        art.LIT_CAP.clear()
        before = {row[0]: [_lightness(row, o) for o in offsets] for row in art.TONE_TABLE}
    finally:
        art.LIT_CAP.update(old)
    for row in art.TONE_TABLE:
        name, L = row[0], row[2]
        now = [_lightness(row, o) for o in offsets]
        if name != "Ebony":
            assert name not in art.LIT_CAP and now == before[name], (name, "every other tone is unchanged")
            continue
        assert now[:3] == before[name][:3], "Ebony's shadows and middle stay as they were"
        for (l_now, _rgb), (l_was, _was) in zip(now[3:], before[name][3:]):
            assert l_was > L
            assert l_now == pytest.approx(L + 0.12 * math.tanh((l_was - L) / 0.12), abs=1e-12)
            assert L < l_now < l_was and l_now - L < 0.12
        lit = [l for l, _rgb in now[3:]]
        assert lit == sorted(lit), "the order of light and dark is kept"
        lightest_now, lightest_was = now[-1][1], before[name][-1][1]
        assert sum(lightest_now) < sum(lightest_was), "Ebony's lightest skin is darker than it was"
        assert art.lightness(*lightest_was) - L > 0.12 + 0.01, "it was more than the cap above Ebony"
        assert art.lightness(*lightest_now) - L <= 0.12 + 0.01, "it is now never more than the cap above Ebony"


def test_the_dll_gets_the_same_share_per_tone():
    import vf1_skin_tables as tables
    header = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")
    # fresh: the same text, each number to within its last digit (math.sin/cos may round differently by platform)
    number = re.compile(r"-?\d+\.\d+(?:e-?\d+)?")
    have, want = header.replace("\r\n", "\n"), tables.table()
    assert number.sub("#", have) == number.sub("#", want), "run python tools/vf1_skin_tables.py"
    pairs = list(zip(number.findall(have), number.findall(want)))
    assert len(pairs) == len(number.findall(want))
    assert all(math.isclose(float(a), float(b), rel_tol=1e-14, abs_tol=1e-300) for a, b in pairs), \
        "run python tools/vf1_skin_tables.py"
    for name, *_ in art.TONE_TABLE:
        line = next(x for x in header.splitlines() if x.startswith(f'    {{ "{name}",'))
        fields = [x.strip() for x in line.split(",")]
        assert fields[5] == repr(float(art.LIT_KEEP.get(name, 1.0))), name   # name, L, chroma, cos, sin, litKeep
        assert fields[6] == repr(float(art.LIT_CAP.get(name, 0.0))), name    # litCap (0: no cap)
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    keep = "if (light > t.L) light = t.L + t.litKeep * (light - t.L);"
    cap = "if (light > t.L && t.litCap > 0)"
    assert keep in cpp and cap in cpp and cpp.index(keep) < cpp.index(cap)   # the cap right after LIT_KEEP
    assert "light = t.L + t.litCap * tanh((light - t.L) / t.litCap);" in cpp


def test_shade_is_the_virtual_villagers_patchers_own():
    src = os.environ.get("VVFP_SKIN_SRC")
    if not src or not (Path(src) / "vv_skin_tone_art.py").is_file():
        pytest.skip("set VVFP_SKIN_SRC to the Virtual Villagers Fun Patcher's src folder")
    sys.path.insert(0, src)
    import vv_skin_tone_art as vv
    import vv_skin_tones as vvt
    assert art.LIT_KEEP == vv.LIT_KEEP and art.SHADOW_TINT == vv.SHADOW_TINT
    assert art.LIT_CAP == vv.LIT_CAP
    assert not getattr(vv, "SHADING_LIKE", None)     # 57c45ccb4: Porcelain shaded like every other tone
    for mine, theirs in zip(art.TONE_TABLE, vvt.TONE_TABLE):
        for k in range(101):
            offset = -0.25 + k * 0.005
            for down, up in ((0.2, 0.18), (0.05, 0.3), (0.3, 0.04)):
                assert art.shade(offset, mine, down, up) == vv.shade(offset, theirs, down, up), (mine[0], offset)
