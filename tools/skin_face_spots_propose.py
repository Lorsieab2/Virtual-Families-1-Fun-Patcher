"""FACE SPOTS, step 1: propose the light face pixels that are skin, hair first, then a learned classifier.

    python tools/skin_face_spots_propose.py --images <the vanilla game's Images> --masks <a SkinMasks folder> --out <a new folder>

Writes <out>/proposals.json (every candidate pixel: sheet, row, column, x, y, add or not and why), <out>/hair.txt
(per head cell: the hair's kind, the size of its mass and its shape in the face, its median OKLab color) and
<out>/report.txt (the classifier's held-out accuracy and confusion table, the counts per sheet).  The masks given are
the ones before the face spots (the forehead list applied, FACE_SPOTS empty).  Nothing here writes a mask: the
proposals are rendered, checked by eye on Ebony, and what the review keeps is written to
tools/skin_face_spots_list.py (see tools/skin_face_spots.py).

Per head cell:
  1. the hair first: its mass outside the face, its palette and its shape grown into the face
     (skin_pixel_classifier.hair_of), and its kind (hair_kind: black, brown, light brown, blond, orange/red, gray,
     white) from the mass's median color;
  2. the guards: the whole eye (white, iris, the pupil and lashes touching them; a warm cream rim with skin around it
     is skin), the lips (pink or red only), the brows;
  3. the candidates: untoned opaque pixels of OKLab lightness 0.45 or more in the face, joined to the skin, outside
     the guards;
  4. the strict places a candidate may be skin (strict_categories: enclosed, outline, temple);
  5. the model (trained on the labels we trust; head rows 0, 3, 6, ... held out for the accuracy) vetoes any of them
     it reads as hair, eye or lip with probability 0.6 or more.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_masks_from_descriptions as D  # noqa: E402
import skin_pixel_classifier as K  # noqa: E402

HEADS = ("male_heads00", "male_heads10", "female_heads00", "female_heads10", "bigheads00", "bigheads10")
LIGHT_L = 0.45
N8 = np.ones((3, 3), bool)
K3 = np.ones((3, 3), int)


def hair_kind(med) -> str:
    """A word for the head's hair color from the hair mass's median OKLab color (None: no hair)."""
    if med is None:
        return "none"
    L, a, b = (float(v) for v in med)
    C = float(np.hypot(a, b))
    hue = float(np.degrees(np.arctan2(b, a)) % 360)
    if C < 0.03:
        return "white" if L > 0.80 else ("gray" if L > 0.45 else "black")
    if L < 0.35:
        return "black"
    if 20 <= hue <= 60 and C > 0.08 and L > 0.5:
        return "orange/red"
    if 60 < hue <= 110 and L > 0.70:
        return "blond"
    if L < 0.55:
        return "brown"
    return "light brown"


def guards(a, m):
    """(eyes, whites, lips, brows) of one cell: the whole white of each eye, the iris and the dark pixels touching
    them; the lips (pink or red); the brows."""
    import skin_anatomy as SA
    op = a[..., 3] > 0
    whites = D.eye_whites(a, m)
    dark, lips, iris = D.head_features(a, op, m)
    lab = D.oklab(a[..., :3])
    # the whole white: the neutral near-white piece joined to what eye_whites() finds beside the pupil or iris
    nw = op & (lab[..., 0] >= 0.8) & (np.hypot(lab[..., 1], lab[..., 2]) < 0.05)
    seed = whites | (nw & D.dilate(iris | (dark & D.dilate(whites, 1)), 1))
    lbl, n = ndimage.label(nw | seed, N8)
    if n:
        keep = np.zeros(n + 1, bool)
        keep[np.unique(lbl[seed])] = True
        keep[0] = False
        whites = whites | (keep[lbl] & nw)
    # lips are pink or red; an orange jaw or cheek dot redder than a pale face is not
    lips = lips & (np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360 < 55)
    eyes = whites | iris | (dark & D.dilate(whites | iris, 1))
    # a light warm rim or lid at the eye's edge with skin on 3 or more of its 8 sides is skin
    C = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    sides = ndimage.convolve((m & op).astype(int), K3, mode="constant")
    rim = eyes & ~m & (C >= 0.05) & (lab[..., 0] >= 0.6) & (hue >= 50) & (hue <= 115) & (sides >= 3)
    eyes = eyes & ~rim
    # an eye is only where an eye can be (around a compact round pupil or iris)
    boxes = D.dilate(SA.eye_boxes(lab, op, a.shape[0] > 80), 1)
    if boxes.any():
        eyes = eyes & boxes
        whites = whites & boxes
    try:
        br = D.brows(a, op & ~eyes)
    except Exception:  # noqa: BLE001  (a cell with no face)
        br = np.zeros_like(op)
    return eyes, whites, lips, br


def brow_bands(eyes, big):
    """The band above each eye where its brow is: 5 rows (9 on a big head) over its top row, its columns +-2."""
    out = np.zeros(eyes.shape, bool)
    lbl, _n = ndimage.label(eyes, N8)
    up = 9 if big else 5
    for sl in ndimage.find_objects(lbl):
        if sl is None:
            continue
        y0 = sl[0].start
        out[max(0, y0 - up):y0, max(0, sl[1].start - 2):sl[1].stop + 2] = True
    return out


def strict_categories(a, skin, cand, eyes, lips, brows, shape, mass, pd, kind, X, speck):
    """Per candidate pixel, the strict place it may be skin, or "":
      "enclosed": skin on 6 or more of its 8 sides (7 in a brow band), warm (OKLab chroma 0.035+, hue 50-115) or a
                  small hueless white speck (L 0.85+);
      "outline":  beside a see-through pixel, skin on 3 or more sides, warm, below the eyes' top row, never touching
                  the hair (the yellow or orange dots of the jaw and cheek outline);
      "temple":   warm (chroma 0.05+), beside a non-skin pixel 0.2 or more darker, skin on 2 or more sides, outside
                  the brow bands, not of the hair's colors, never on a blond, orange or light-brown head; grown up to
                  2 steps through such pixels (the orange-tan strips beside black, brown or gray hair).
    Never within 2 px of an eye or the lips, never pink or red (hue under 50)."""
    h, w = skin.shape
    out = np.full((h, w), "", dtype=object)
    if not cand.any():
        return out
    big = h > 80
    L, A, B = X[..., 0], X[..., 1], X[..., 2]
    C = np.hypot(A, B)
    hue = np.degrees(np.arctan2(B, A)) % 360
    op = a[..., 3] > 0
    warm = (C >= 0.035) & (hue >= 50) & (hue <= 115)
    pink = (C >= 0.03) & (hue < 50)
    near_eye = ndimage.binary_dilation(eyes, N8, iterations=2)
    near_lip = ndimage.binary_dilation(lips, N8, iterations=2)
    band = brow_bands(eyes, big) | ndimage.binary_dilation(brows, N8)
    ok = cand & ~near_eye & ~near_lip & ~pink
    nskin = ndimage.convolve(skin.astype(int), K3, mode="constant")
    see = ndimage.binary_dilation(~op, N8)
    hair = ndimage.binary_dilation(shape | mass, N8)
    rows = np.nonzero(eyes.any(1))[0]
    eye_top = int(rows.min()) if len(rows) else 0
    yy = np.arange(h)[:, None] * np.ones((1, w), int)
    enclosed = ok & (((nskin >= 6) & ~band) | (nskin >= 7)) & (warm | (speck & (L >= 0.85)))
    outline = ok & see & (nskin >= 3) & warm & ~hair & (yy > eye_top)
    temple = np.zeros_like(ok)
    if kind not in ("blond", "orange/red", "light brown"):
        other = op & ~skin & ~cand
        darkest = ndimage.minimum_filter(np.where(other, L, 9.0), size=3, mode="constant", cval=9.0)
        seed = ok & ~band & (C >= 0.05) & warm & (darkest <= L - 0.2) & (nskin >= 2) & (pd >= 0.06)
        temple = seed.copy()
        grow_ok = ok & ~band & (C >= 0.05) & warm & (pd >= 0.06)
        for _ in range(2):
            temple |= ndimage.binary_dilation(temple, N8) & grow_ok
    out[temple] = "temple"
    out[outline] = "outline"
    out[enclosed] = "enclosed"
    return out


def main(argv=None) -> int:
    import skin_mask_rules as R
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--images", required=True, type=Path, help="the vanilla game's Images folder (only read)")
    ap.add_argument("--masks", required=True, type=Path, help="the SkinMasks folder before the face spots")
    ap.add_argument("--out", required=True, type=Path, help="a folder for the proposals")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261211)
    use = list(K.FEATURES_USED)
    tr_X, tr_y, te_X, te_y, cands, hair_lines = [], [], [], [], [], []
    for sheet in HEADS:
        art = np.array(Image.open(args.images / f"{sheet}.png").convert("RGBA"))
        mask = np.array(Image.open(args.masks / f"{sheet}.png").convert("L"))[:art.shape[0], :art.shape[1]] > 0
        mask &= art[..., 3] > 0
        cols, rows, _kind = D.LAYOUT[sheet]
        rwhite = R.eye_whites(art, np.where(mask, 255, 0).astype(np.uint8), cols, rows)
        for r in range(rows):
            for c in range(cols):
                sl = D.cell(art, sheet, r, c)
                a = art[sl]
                op = a[..., 3] > 0
                skin = mask[sl] & op
                if skin.sum() < 20:
                    continue
                eyes, whites, lips, br = guards(a, skin)
                eyes, whites = eyes | rwhite[sl], whites | rwhite[sl]
                X, mass, shape = K.features(a, skin, eyes if eyes.any() else None)
                XU = X[..., use]
                L = X[..., 0]
                pd = X[..., K.FEATURES.index("palette_dist")]
                y = K.labels(op, skin, mass, L, eyes=eyes, lips=lips, hair_shape=shape & (pd < 0.03))
                y[op & br & ~skin] = K.LINE
                med = np.median(K.oklab(a[..., :3])[mass], 0) if mass.any() else None
                kind = hair_kind(med)
                test = r % 3 == 0
                for k in range(len(K.NAMES)):
                    idx = np.flatnonzero(y.ravel() == k)
                    if len(idx) > 80:
                        idx = rng.choice(idx, 80, replace=False)
                    (te_X if test else tr_X).append(XU.reshape(-1, XU.shape[-1])[idx])
                    (te_y if test else tr_y).append(np.full(len(idx), k, np.int8))
                has_face = bool(whites.any())
                hair_lines.append(
                    f"{sheet} r{r} c{c} hair={kind} mass={int(mass.sum())} shape_in_face={int((shape & ~mass).sum())}"
                    f" face={int(has_face)}" + ("" if med is None else
                                                f" L={med[0]:.2f} C={np.hypot(med[1], med[2]):.3f}"
                                                f" h={np.degrees(np.arctan2(med[2], med[1])) % 360:.0f}"))
                if not has_face:
                    continue
                face = ndimage.binary_dilation(K.face_hull(skin), N8)
                light = op & ~skin & (L >= LIGHT_L) & face & ~eyes & ~lips & ~br
                comp, n = ndimage.label(light, N8)
                if not n:
                    continue
                joined = np.zeros(n + 1, bool)
                joined[np.unique(comp[light & ndimage.binary_dilation(skin, N8)])] = True
                joined[0] = False
                cand = joined[comp]
                # a hueless light pixel is skin only as a small speck (3 px or fewer) with no dark pixel beside it
                hl = cand & (np.hypot(X[..., 1], X[..., 2]) < 0.035)
                hlab, hn = ndimage.label(hl, N8)
                hsz = np.bincount(hlab.ravel(), minlength=hn + 1)
                bad = np.zeros(hn + 1, bool)
                bad[np.unique(hlab[ndimage.binary_dilation(op & (L < 0.35), N8) & hl])] = True
                speck = hl & (hsz[hlab] <= 3) & ~bad[hlab]
                cat = strict_categories(a, skin, cand, eyes, lips, br, shape, mass, pd, kind, X, speck)
                for yy, xx in zip(*np.nonzero(cand)):
                    cands.append((sheet, r, c, int(yy), int(xx), kind, cat[yy, xx], XU[yy, xx]))
        print(sheet, "candidates so far", len(cands), flush=True)
    Xtr, ytr = np.concatenate(tr_X), np.concatenate(tr_y)
    Xte, yte = np.concatenate(te_X), np.concatenate(te_y)
    pred, _ = K.predict(K.train(Xtr, ytr), Xte)
    conf, acc = K.confusion(yte, pred), float((pred == yte).mean())
    clf = K.train(np.concatenate([Xtr, Xte]), np.concatenate([ytr, yte]))
    Xc = np.array([c[-1] for c in cands]) if cands else np.zeros((0, len(use)), np.float32)
    pc, pp = K.predict(clf, Xc)
    props = []
    for (sheet, r, c, yy, xx, kind, cat, _x), k, p in zip(cands, pc, pp):
        if not cat:
            add, why = False, "not enclosed skin, a face outline dot or a temple strip by dark hair"
        elif k in (K.HAIR, K.EYE, K.LIP) and p[k] >= 0.6:
            add, why = False, f"{cat}, but the model reads it as {K.NAMES[k]} ({p[k]:.2f})"
        else:
            add, why = True, cat
        props.append({"sheet": sheet, "r": r, "c": c, "x": xx, "y": yy, "add": add, "why": why, "cls": K.NAMES[k],
                      "p_skin": round(float(p[K.SKIN]), 3), "hair": kind})
    (args.out / "proposals.json").write_text(json.dumps(props), encoding="utf-8")
    (args.out / "hair.txt").write_text("\n".join(hair_lines) + "\n", encoding="utf-8")
    lines = [f"held-out accuracy {acc:.4f} (head rows 0, 3, 6, ... held out; {len(yte)} labeled px; "
             f"trained on {len(ytr)})", "  truth \\ predicted: " + " ".join(f"{x:>6}" for x in K.NAMES)]
    lines += [f"  {K.NAMES[i]:>17}: " + " ".join(f"{v:>6}" for v in row) for i, row in enumerate(conf)]
    for s in HEADS:
        adds = sum(1 for p in props if p["sheet"] == s and p["add"])
        lines.append(f"{s}: candidates {sum(1 for p in props if p['sheet'] == s)}, proposed {adds}")
    (args.out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
