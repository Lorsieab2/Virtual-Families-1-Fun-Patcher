"""A small pixel classifier for skin tones: skin, hair, eye, lip or line, learned from the labels we trust.

The owner, 2026-12-11: "Make sure all light spots are covered on the face!!!", "Look at the hair color first and
note its shape" and "use learning to paint the right pixels!!!".  Only the eyes, brows, lips and hair stay
untoned; every other light pixel of a face is skin.

It needs only one frame's RGBA pixels, its skin mark and, where known, its eye and lip pixels.  No paths, no game
names.

Per frame:
  1. the hair first (hair_of): the face is the hull of the marked skin; the hair mass is the unmarked, opaque,
     non-line pixels outside the face (hair, buns, strands, headbands, flowers); its palette is those pixels' colors;
     its shape is the mass grown into the face through pixels that match the palette (bangs, sideburns, strands over
     the face, the hairline).  A pixel in the hair's shape with the hair's colors is hair;
  2. features per opaque pixel (features): OKLab color, chroma, hue; the 3x3 neighborhood's mean color and spread;
     the distance to the hair palette; the distances to the hair mass, to the eyes and to the face's edge; the place
     in the face hull; in the hair's shape or not; the distance to the marked skin;
  3. a gradient-boosted tree model (scikit-learn) learns SKIN / HAIR / EYE / LIP / LINE from labeled pixels (train)
     and gives each unlabeled pixel its class and probabilities (predict).

LEAKED_FEATURES: "to_skin" (0 on every marked pixel) and "in_hair_shape" (the shape grows only through unmarked
pixels) give away a pixel's own label.  A model trained with them learns the mark, not the anatomy, and reads every
unmarked light pixel as "not skin".  Leave them out of training and prediction (FEATURES_USED); the hair shape is
still used as a gate by the caller.

The final marks never come from the model directly: its proposals are rendered, checked by eye and written as a
reviewed list.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

SKIN, HAIR, EYE, LIP, LINE = range(5)
NAMES = ("skin", "hair", "eye", "lip", "line")
N8 = np.ones((3, 3), bool)
LINE_L = 0.30          # OKLab lightness under which an unmarked pixel is an outline, a pupil or a dark brow
PALETTE_MATCH = 0.06   # OKLab distance within which a pixel has the hair's color
PALETTE_MAX = 400      # hair pixels kept as the palette (an even sample)


def oklab(rgb):
    """sRGB (..., 3) uint8 -> OKLab (..., 3) float (L 0..1)."""
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lv = 0.4122214708 * c[..., 0] + 0.5363325363 * c[..., 1] + 0.0514459929 * c[..., 2]
    mv = 0.2119034982 * c[..., 0] + 0.6806995451 * c[..., 1] + 0.1073969566 * c[..., 2]
    sv = 0.0883024619 * c[..., 0] + 0.2817188376 * c[..., 1] + 0.6299787005 * c[..., 2]
    lv, mv, sv = np.cbrt(lv), np.cbrt(mv), np.cbrt(sv)
    return np.stack([0.2104542553 * lv + 0.7936177850 * mv - 0.0040720468 * sv,
                     1.9779984951 * lv - 2.4285922050 * mv + 0.4505937099 * sv,
                     0.0259040371 * lv + 0.7827717662 * mv - 0.8086757660 * sv], -1)


def face_hull(skin):
    """The convex hull of the marked skin (the face)."""
    if not skin.any():
        return skin.copy()
    from skimage.morphology import convex_hull_image
    return convex_hull_image(skin)


def hair_of(lab, op, skin):
    """The hair, found first: (mass, shape, palette distance).  mass = unmarked, opaque, non-line pixels out of the
    face (the hull of the skin, grown by 1); shape = the mass grown into the face through pixels of the hair's
    colors; palette distance = each pixel's OKLab distance to the nearest hair color (1.0 with no hair)."""
    face = ndimage.binary_dilation(face_hull(skin), N8)
    un = op & ~skin & (lab[..., 0] >= LINE_L)
    mass = un & ~face
    px = lab[mass]
    if len(px) > PALETTE_MAX:
        px = px[np.linspace(0, len(px) - 1, PALETTE_MAX).astype(int)]
    if len(px):
        flat = lab.reshape(-1, 3)
        d = np.full(len(flat), np.inf)
        for i in range(0, len(px), 50):
            d = np.minimum(d, np.linalg.norm(flat[:, None, :] - px[None, i:i + 50, :], axis=-1).min(axis=1))
        dist = d.reshape(lab.shape[:2])
    else:
        dist = np.ones(lab.shape[:2])
    match = un & (dist < PALETTE_MATCH)
    shape = mass.copy()
    while True:
        grown = shape | (ndimage.binary_dilation(shape, N8) & match)
        if (grown == shape).all():
            break
        shape = grown
    return mass, shape, dist


FEATURES = ("L", "a", "b", "chroma", "hue_cos", "hue_sin", "nL", "na", "nb", "nL_spread", "palette_dist",
            "to_hair", "to_eye", "to_edge", "hull_y", "hull_x", "in_hull", "in_hair_shape", "to_skin")
LEAKED_FEATURES = ("to_skin", "in_hair_shape")
FEATURES_USED = tuple(i for i, n in enumerate(FEATURES) if n not in LEAKED_FEATURES)


def features(rgba, skin, eyes=None):
    """One frame -> (features (H, W, len(FEATURES)) float32, hair mass, hair shape).  `skin` is the marked skin,
    `eyes` the known eye pixels (whites and pupils) or None."""
    op = rgba[..., 3] > 0
    lab = oklab(rgba[..., :3])
    lab[~op] = 0.0
    h, w = op.shape
    scale = float(max(h, w))
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.arctan2(lab[..., 2], lab[..., 1])
    k = np.ones((3, 3))
    cnt = ndimage.convolve(op.astype(float), k, mode="constant")
    cnt = np.maximum(cnt, 1.0)
    mean = [ndimage.convolve(lab[..., i] * op, k, mode="constant") / cnt for i in range(3)]
    sq = ndimage.convolve((lab[..., 0] ** 2) * op, k, mode="constant") / cnt
    spread = np.sqrt(np.maximum(sq - mean[0] ** 2, 0.0))
    mass, shape, pdist = hair_of(lab, op, skin)
    hull = face_hull(skin)

    def dist_to(m):
        return ndimage.distance_transform_edt(~m) / scale if m.any() else np.ones(op.shape)

    if eyes is None or not eyes.any():
        eyes = op & ~skin & (lab[..., 0] < LINE_L) & hull
    to_edge = ndimage.distance_transform_edt(hull) / scale if hull.any() else np.zeros(op.shape)
    if hull.any():
        yy, xx = np.nonzero(hull)
        y0, y1, x0, x1 = yy.min(), yy.max(), xx.min(), xx.max()
        gy, gx = np.mgrid[0:h, 0:w]
        hy = (gy - y0) / max(y1 - y0, 1)
        hx = np.abs(gx - (x0 + x1) / 2.0) / max((x1 - x0) / 2.0, 1)
    else:
        hy = hx = np.zeros(op.shape)
    f = np.stack([lab[..., 0], lab[..., 1], lab[..., 2], chroma, np.cos(hue) * chroma, np.sin(hue) * chroma,
                  mean[0], mean[1], mean[2], spread, np.minimum(pdist, 1.0), dist_to(mass), dist_to(eyes), to_edge,
                  hy, hx, hull.astype(float), shape.astype(float), dist_to(skin)], -1)
    return f.astype(np.float32), mass, shape


def labels(op, skin, mass, lab_l, eyes=None, lips=None, hair_shape=None):
    """The labels we trust for one frame (-1 = unlabeled): marked skin = SKIN; the hair mass out of the face (and
    the hair's shape, when given) = HAIR; known eyes = EYE; known lips = LIP; other unmarked dark pixels = LINE."""
    y = np.full(op.shape, -1, np.int8)
    y[op & ~skin & (lab_l < LINE_L)] = LINE
    y[mass] = HAIR
    if hair_shape is not None:
        y[hair_shape & ~skin] = HAIR
    y[op & skin] = SKIN
    if eyes is not None:
        y[op & eyes] = EYE
    if lips is not None:
        y[op & lips] = LIP
    y[~op] = -1
    return y


def model():
    """A fresh classifier (gradient-boosted trees)."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31,
                                          class_weight="balanced", random_state=20261211)


def train(X, y):
    clf = model()
    clf.fit(X, y)
    return clf


def predict(clf, X):
    """(class per row, probability per class (rows x 5))."""
    p = np.zeros((len(X), len(NAMES)))
    if len(X):
        p[:, clf.classes_] = clf.predict_proba(X)
    return p.argmax(axis=1), p


def confusion(y_true, y_pred):
    """5 x 5 counts, rows = truth, columns = prediction."""
    c = np.zeros((len(NAMES), len(NAMES)), int)
    np.add.at(c, (y_true, y_pred), 1)
    return c
