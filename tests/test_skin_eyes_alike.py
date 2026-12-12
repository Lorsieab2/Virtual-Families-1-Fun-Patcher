"""The owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left. same for all heads", then "i
mean the right eye is not a neat circle like the left one. and the smeared eye too."  (VF too.)

tools/skin_eyes_reviewed_2026_12_10.json lists, per head cell looked at by eye on Ebony, the stock eye-white pixels
put back (untoned: gray-white, of the eye's own white on the iris's rows, whose mirror in the other eye is untoned
white, never joining the two whites) and the light bridge pixels between the whites toned as skin.
tools/vf1_skin_masks.py applies it last, after the patcher's rules, so a regeneration keeps it; the audits count the
toned ones as the owner's.  The art tests need VF1_VANILLA_DIR (a copy of the vanilla game, only read) and skip
without it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import skin_masks_from_descriptions as D  # noqa: E402

LIST = ROOT / "tools" / "skin_eyes_reviewed_2026_12_10.json"
MASKS = ROOT / "patcher" / "payload" / "SkinMasks"
# per sheet: (cells, toned, untoned), as reviewed
COUNTS = {"male_heads00": (7, 3, 5), "male_heads10": (3, 2, 2), "female_heads00": (14, 9, 7),
          "female_heads10": (10, 9, 1), "bigheads00": (24, 0, 90), "bigheads10": (14, 0, 45)}
# faces whose two eyes now match better: a small head's chipped inner white, big heads' chipped rings put back
PINNED = (("male_heads00", 12, 11), ("bigheads00", 27, 4), ("bigheads00", 29, 4), ("bigheads10", 36, 4))


def test_the_list_quotes_the_owner_and_holds_the_reviewed_counts():
    d = json.loads(LIST.read_text(encoding="utf-8"))
    assert "fix this guy's eyes" in d["owner"] and "neat circle" in d["owner"]
    seen = {}
    for key, v in d["cells"].items():
        sheet, _r, _c = key.split()
        tone, untone = set(v["tone"].split()), set(v["untone"].split())
        assert not tone & untone, key
        n = seen.setdefault(sheet, [0, 0, 0])
        n[0] += 1
        n[1] += len(tone)
        n[2] += len(untone)
    assert {k: tuple(v) for k, v in seen.items()} == COUNTS


def test_the_generator_loads_every_cell_inside_its_cell():
    assert len(D.EYES_REVIEWED) == sum(v[0] for v in COUNTS.values())
    for (sheet, r, c), (tone, untone) in D.EYES_REVIEWED.items():
        cols, rows, kind = D.LAYOUT[sheet]
        assert kind == "head" and 0 <= r < rows and 0 <= c < cols
        h, w = (94, 99) if sheet.startswith("bigheads") else (56, 56)
        t, u = D.eyes_listed(sheet, r, c, (h, w))
        assert t.sum() == len(tone) and u.sum() == len(untone)


def _load(vanilla_dir, sheet):
    art = np.array(Image.open(vanilla_dir / "Images" / f"{sheet}.png").convert("RGBA"))
    mask = np.array(Image.open(MASKS / f"{sheet}.png").convert("L"))[:art.shape[0], :art.shape[1]] > 0
    return art, mask & (art[..., 3] > 0)


@pytest.mark.parametrize("sheet", sorted(COUNTS))
def test_the_shipped_masks_follow_the_list_and_never_untone_skin(vanilla_dir, sheet):
    """Each listed eye-white pixel is untoned and is the stock gray-white (light, nearly hueless); each listed bridge
    pixel is toned, light, and never an eye white."""
    art, mask = _load(vanilla_dir, sheet)
    lab = D.oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    for (s, r, c) in D.EYES_REVIEWED:
        if s != sheet:
            continue
        sl = D.cell(art, sheet, r, c)
        tone, untone = D.eyes_listed(sheet, r, c, mask[sl].shape)
        assert not mask[sl][untone].any(), f"{sheet} r{r} c{c}: a put-back eye white is toned"
        assert mask[sl][tone].all(), f"{sheet} r{r} c{c}: a bridge pixel is untoned"
        assert (L[sl][untone] >= 0.80).all() and (C[sl][untone] < 0.05).all()
        assert (L[sl][tone] >= 0.80).all()
        assert not (tone & D.eye_whites(art[sl], mask[sl])).any(), f"{sheet} r{r} c{c}: an eye white is toned"


def _mirror(art, skin):
    """How alike the two eyes' untoned stock whites are: the best overlap (intersection over union) of the whites
    with themselves mirrored about a vertical line, over every line through the cell."""
    lab = D.oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    e = (art[..., 3] >= 128) & (L >= 0.80) & (C < 0.05) & ~skin
    w = e.shape[1]
    best = 0.0
    for twice in range(w // 2, 3 * w // 2):          # the line at twice / 2
        xs = twice - np.arange(w)
        ok = (xs >= 0) & (xs < w)
        m = np.zeros_like(e)
        m[:, ok] = e[:, xs[ok]]
        union = (e | m).sum()
        if union:
            best = max(best, float((e & m).sum()) / union)
    return best


@pytest.mark.parametrize("sheet,row,col", PINNED)
def test_the_pinned_faces_eyes_match_better_than_before(vanilla_dir, sheet, row, col):
    art, mask = _load(vanilla_dir, sheet)
    sl = D.cell(art, sheet, row, col)
    tone, untone = D.eyes_listed(sheet, row, col, mask[sl].shape)
    after = mask[sl]
    before = (after | untone) & ~tone
    now, was = _mirror(art[sl], after), _mirror(art[sl], before)
    assert now > was + 0.02, f"{sheet} r{row} c{col}: the eyes match {was:.2f} before, {now:.2f} now"


def test_the_audits_count_a_listed_bridge_pixel_as_the_owners():
    import skin_vf_marks as M
    for (sheet, r, c), (tone, _untone) in D.EYES_REVIEWED.items():
        if tone:
            h, w = (94, 99) if sheet.startswith("bigheads") else (56, 56)
            ok = M.approved_skin(sheet, r, c, (h, w))
            y, x = tone[0]
            assert ok[y, x]
            break
    else:
        pytest.fail("no toned pixel in the list")
