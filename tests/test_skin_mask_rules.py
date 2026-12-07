"""tools/skin_mask_rules.py: the automatic rules the head masks follow (the Virtual Villagers patcher's, the owner
2026-12-03): eye whites are never skin, and an old head's mask follows its young head's. Drawn heads, no game art."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import skin_mask_rules as R  # noqa: E402

SKIN, HAIR, GREY = (236, 190, 150, 255), (70, 45, 25, 255), (200, 200, 200, 255)
WHITE, IRIS = (250, 250, 250, 255), (40, 25, 15, 255)
ONE = {"male_heads00": (1, 1), "male_heads10": (1, 1)}     # a sheet of one cell


def _head():
    """A 56 x 56 head cell: hair over the top, a face below, two eyes (a 7 x 5 white, a 3 x 3 iris in it)."""
    cell = np.zeros((56, 56, 4), np.uint8)
    yy, xx = np.mgrid[0:56, 0:56]
    cell[((yy - 30) / 22.0) ** 2 + ((xx - 28) / 18.0) ** 2 <= 1] = SKIN
    cell[(yy < 18) & (cell[..., 3] > 0)] = HAIR
    for x0 in (17, 32):
        cell[29:34, x0:x0 + 7] = WHITE
        cell[30:33, x0 + 2:x0 + 5] = IRIS
    face = (cell[..., 3] > 0) & (yy >= 18)
    return cell, face


def _is(cell, colour):
    return (cell[..., :3] == colour[:3]).all(-1)


def test_eye_whites_are_never_skin():
    cell, face = _head()
    alpha = np.where(face, 255, 0).astype(np.uint8)            # a mask that painted the eyes too
    out = R.apply_rules({"male_heads00": cell}, {"male_heads00": alpha}, ONE)["male_heads00"]
    white = _is(cell, WHITE)
    assert white.sum() == 2 * (35 - 9)
    assert not out[white].any()                                  # every eye white beside an iris is out
    assert (out[face & ~white] == 255).all()                     # the rest of the face, irises included, stays
    assert not (out > alpha).any()                               # nothing is ever added


def test_white_by_the_fringe_in_the_top_30_percent_is_not_an_eye():
    cell, face = _head()
    cell[18, 20:30] = WHITE                                      # white against the dark fringe: crown, not an eye
    alpha = np.where(face, 255, 0).astype(np.uint8)
    out = R.apply_rules({"male_heads00": cell}, {"male_heads00": alpha}, ONE)["male_heads00"]
    assert (out[18, 20:30] == 255).all()
    assert not out[_is(cell, WHITE) & (np.arange(56)[:, None] > 25)].any()     # the real eye whites still go


def test_a_pale_cheek_under_an_eye_is_skin_but_the_white_rim_is_not():
    cell, face = _head()
    cell[34:37, 17:24] = (248, 232, 214, 255)                   # a pale highlight under the eye (chroma 0.03)
    alpha = np.where(face, 255, 0).astype(np.uint8)
    out = R.apply_rules({"male_heads00": cell}, {"male_heads00": alpha}, ONE)["male_heads00"]
    assert not out[33, 17:24].any()                              # the eye white's bottom row goes
    assert (out[34:37, 17:24] == 255).all()                      # the cheek on the skin's own path stays skin


def test_the_description_tools_eye_whites_leave_a_pale_cheek_under_an_eye_toned():
    """The same pale cheek through tools/skin_masks_from_descriptions.py's eye_whites(), which runs last of all on
    every head: the cheek highlight two pixels from the iris stays skin; the eye whites (bottom row included) go."""
    import skin_masks_from_descriptions as D
    plain, face = _head()
    cell = plain.copy()
    cell[34:37, 17:24] = (248, 232, 214, 255)
    white = D.eye_whites(cell, face)
    assert not white[34:37, 17:24].any()                          # the cheek is skin
    assert white[33, 18:23].all()                                  # the eye white's bottom row is not
    assert (white == D.eye_whites(plain, face)).all()              # the same eye whites as without the cheek
    assert not (white & ~_is(cell, WHITE)).any()                   # and nothing but eye white


def test_the_description_tools_eye_whites_leave_a_highlight_by_a_nostril_or_a_freckle_toned():
    """The owner: only eyes, brows, lips and hair stay untoned; cheeks and highlights are skin.  A near-white highlight
    beside a nostril or a freckle (a small dark piece, as dark as a pupil, but sitting in the skin) is no eye white."""
    import skin_masks_from_descriptions as D
    plain, face = _head()
    cell = plain.copy()
    nostril, freckle, shine = (60, 35, 25, 255), (70, 40, 30, 255), (252, 250, 248, 255)
    cell[40, 26:28] = nostril
    cell[40, 28:30] = shine                                      # a white shine on the nose, beside the nostril
    cell[39, 27:29] = shine
    cell[24, 40] = freckle
    cell[24, 41:43] = shine                                      # a highlight beside a freckle on the forehead
    white = D.eye_whites(cell, face)
    assert not white[_is(cell, shine)].any()                     # both highlights stay skin
    assert (white == D.eye_whites(plain, face)).all()            # the eyes exactly as without them
    assert white[_is(cell, WHITE)].sum() >= 2 * 20                # and the eye whites are still found


def test_the_description_tools_eye_whites_find_a_gray_white_eye_with_a_gray_iris():
    """VF2 women 35 and 36 (front view, 2026-12-06): a wide eye of gray whites (not near-white at the corners) and a gray
    iris around a small pupil.  Found from the anatomy, the pupil in its iris and white, every gray white and the iris
    go; the pale cheek under it and the rest of the face stay skin.  The same tool runs on VF1's heads."""
    import skin_masks_from_descriptions as D
    cell, face = _head()
    gray, corner, rim, pupil = (205, 205, 205, 255), (185, 185, 185, 255), (150, 140, 130, 255), (50, 40, 35, 255)
    cheek = (248, 232, 214, 255)
    cell[28:34, 14:27] = gray                                    # a wide gray white, 13 x 6
    cell[28:34, 14:16] = corner                                  # its far corner darker still (OKLab L about 0.78)
    cell[29:33, 18:22] = rim                                     # a gray iris
    cell[30:32, 19:21] = pupil                                   # around a small pupil
    cell[34:37, 14:27] = cheek                                   # a pale highlight right under it
    white = D.eye_whites(cell, face)
    eye = _is(cell, gray) | _is(cell, corner) | _is(cell, rim)
    assert white[eye].all()                                      # every gray white and the gray iris
    assert not white[_is(cell, cheek)].any()                     # the cheek is skin
    assert not white[_is(cell, SKIN)].any()                      # and so is the rest of the face
    assert white[_is(cell, WHITE)].sum() >= 20                   # the other eye is still found


def test_the_description_tools_face_fill_tones_a_forehead_under_bangs_and_a_brows_blended_edge():
    """VF2 big heads (the owner, 2026-12-06: "splotchy and inconsistently colored at the forehead and cheeks"): a
    cream forehead under black bangs is skin, and so is the ring of pixels that blends the skin with a black brow; the
    bangs, the brow's core, brown hair, the eye whites and the irises stay as they are."""
    import skin_masks_from_descriptions as D
    cell, face = _head()
    black, cream, blend = (30, 30, 30, 255), (240, 200, 165, 255), (150, 115, 90, 255)
    cell[14:22, 8:25] = black                                    # black bangs over the forehead
    cell[18:22, 13:22] = cream                                   # a cream forehead under them, the mask left out
    cell[21:25, 31:41] = blend                                   # a brow's blended edge ...
    cell[22:24, 32:40] = black                                   # ... round its black core
    mask = face & _is(cell, SKIN)
    add = D.face_fill(cell, mask, mask)
    assert add[_is(cell, cream)].all()                           # the forehead under the bangs
    assert add[_is(cell, blend)].all()                           # the brow's blended edge
    for kept in (black, HAIR, WHITE, IRIS):
        assert not add[_is(cell, kept)].any()                    # never the bangs, the brow, hair or the eyes


def test_the_description_tools_hair_pair_finds_blond_hair_that_greys_and_never_the_face_or_a_beard():
    """The full audit (2026-12-06: whole long hair toned on VF2's big heads): a head's young and old drawings are the
    same drawing, and the old head's hair is gray.  Blond hair as light as the skin is found that way; the face, the
    eyes and an old man's gray beard (below the top of his head) are not hair."""
    import skin_masks_from_descriptions as D
    young, face = _head()
    blond = (230, 200, 120, 255)
    young[_is(young, HAIR)] = blond
    old = young.copy()
    old[_is(old, blond)] = GREY                                  # the old head's hair is gray
    old[46:52, 20:36] = GREY                                     # and an old man grows a gray beard on his chin
    for man in (False, True):
        hair = D.hair_pair(young, old, man)
        assert hair[_is(young, blond)].all()                     # every blond hair pixel
        assert not hair[face].any() if man else not hair[face & ~_is(old, GREY)].any()
    assert not D.hair_pair(young, young, True).any()             # a drawing that does not change has no such hair
    shifted = np.roll(old, 12, axis=1)
    assert not D.hair_pair(young, shifted, False).any()          # nor does a pair whose outlines differ


def test_the_description_tools_hair_leftovers_take_a_curls_line_and_a_fringe_speck_but_never_the_face():
    """The hair crops (2026-12-06): a curl's thin highlight that kept its hue in both drawings stayed a toned line
    through blond hair, and a lock's tips stayed toned specks along a long fringe.  They are hair; the face's own
    edge along the hairline is not."""
    import skin_masks_from_descriptions as D
    hair = np.zeros((40, 40), bool)
    hair[:14] = True                                             # the hair over the top
    skin = np.zeros((40, 40), bool)
    skin[14:36, 6:34] = True                                     # the face below it
    hair[5, 4:30] = False
    skin[5, 4:30] = True                                         # a one-pixel toned line through the hair
    hair[10:12, 36:38] = False
    skin[10:12, 36:38] = True                                    # a speck at the fringe, apart from the face
    hair[14:30, 34:38] = True                                    # (a lock down the face's side)
    out = D.hair_leftovers(skin, hair)
    assert out[5, 4:30].all() and out[10:12, 36:38].all()
    assert not out[14:36, 6:34].any()                            # the face, hairline and all, stays
    assert not D.hair_leftovers(skin, np.zeros(hair.shape, bool)).any()


def test_the_description_tools_ears_tone_an_ear_beside_the_face_but_never_hair():
    """The full audit (2026-12-06: VF1 big head 5,1 had both ears cream): a small piece of skin colour beside the face,
    between it and the background, is an ear and is skin.  The same piece is never toned when it is hair."""
    import skin_masks_from_descriptions as D
    cell, face = _head()
    ear = (225, 178, 140, 255)
    cell[30:36, 7:10] = ear                                      # an ear on the face's left edge
    mask = face & _is(cell, SKIN)
    add = D.ears(cell, mask, mask, np.zeros(mask.shape, bool))
    assert add[_is(cell, ear)].all()                             # the ear is skin
    assert not (add & ~_is(cell, ear)).any()                     # and nothing else is added
    assert not D.ears(cell, mask, mask, _is(cell, ear)).any()    # hair (HAIR PAIR) is never an ear


def test_the_description_tools_long_socks_leave_the_sock_cloth_and_tone_the_strip_above_it():
    """The owner (2026-12-06, VF1 man 4): "Yellow-shirt is wearing long socks with a thin skin strip between it and the
    shorts".  Found by position: a leg walked up from its shoe to the shorts; the strip next to the shorts is skin,
    the sock below it is cloth, whatever the mask had; the shoe and the shorts are never touched."""
    import skin_masks_from_descriptions as D
    cell = np.zeros((70, 40, 4), np.uint8)
    khaki, cream, shoe = (140, 120, 60, 255), (255, 250, 200, 255), (70, 50, 30, 255)
    cell[5:40, 8:32] = khaki                                     # shirt and shorts: the body
    cell[40:58, 12:18] = cream                                   # a long sock up to the shorts' hem
    cell[58:63, 10:20] = shoe                                    # its shoe
    mask = _is(cell, cream)                                      # the mask had the whole sock toned
    leg, dist, k = D.sock_legs(cell)
    assert k == 1 and leg[_is(cell, cream)].all()                # the whole leg is found, the strip one pixel
    assert not leg[_is(cell, shoe) | _is(cell, khaki)].any()
    sheets = {"male_bodies00": (cell, mask, mask)}
    new_skin = {"male_bodies00": mask.copy()}
    soft = {"male_bodies00": np.zeros(mask.shape, bool)}
    layout = dict(D.LAYOUT)
    D.LAYOUT.clear()
    D.LAYOUT["male_bodies00"] = (1, 1, "body")
    try:
        _add, removed, socks, strips = D.long_socks(sheets, new_skin, soft, {("m", 0)})
    finally:
        D.LAYOUT.clear()
        D.LAYOUT.update(layout)
    out = new_skin["male_bodies00"]
    assert out[40, 12:18].all()                                  # the strip under the hem is skin
    assert not out[41:58, 12:18].any()                           # the sock is cloth
    assert not out[_is(cell, shoe) | _is(cell, khaki)].any()     # the shoe and the shorts never
    assert socks["male_bodies00"][45, 14] and removed > 0
    assert strips["male_bodies00"][40, 12:18].all() and not strips["male_bodies00"][41:].any()   # kept from later rounds


def test_the_description_tools_long_socks_never_walk_up_an_arm_from_a_shading_speck():
    """The full per-frame check (2026-12-06): a hand's dark shading speck beside the shorts started a "leg" that
    walked up the whole arm, and the arm lost its tone.  A speck starts a leg only low on the figure, and the walk
    never crosses skin-hued pixels; the real sock below is still found."""
    import skin_masks_from_descriptions as D
    cell = np.zeros((70, 50, 4), np.uint8)
    khaki, cream, shoe, peach = (140, 120, 60, 255), (255, 250, 200, 255), (70, 50, 30, 255), (240, 190, 150, 255)
    cell[5:40, 12:36] = khaki                                    # shirt and shorts: the body
    cell[8:38, 6:12] = peach                                     # an arm hanging beside it, touching the shirt
    cell[38, 8] = shoe                                           # a shading speck at the hand
    cell[40:58, 16:22] = cream                                   # a long sock up to the shorts' hem
    cell[58:63, 14:24] = shoe                                    # its shoe
    leg, _dist, _k = D.sock_legs(cell)
    assert leg[_is(cell, cream)].all()                           # the sock is found
    assert not leg[_is(cell, peach)].any()                       # the arm never is

def test_the_description_tools_short_socks_stay_cloth_and_a_bent_knee_keeps_its_mask():
    """The owner (2026-12-06, VF2's knee shorts): "the pale pink-white between the shorts and the shoes is SOCKS".  The
    pale socks low on the figure are never toned; a warm knee between the shorts and the sock keeps its mask."""
    import skin_masks_from_descriptions as D
    cell = np.zeros((70, 40, 4), np.uint8)
    khaki, sock, knee, shoe = (190, 175, 130, 255), (250, 240, 240, 255), (225, 170, 130, 255), (70, 50, 30, 255)
    cell[5:40, 8:32] = khaki                                     # shirt and knee shorts
    cell[40:42, 12:18] = knee                                    # a bent knee's skin under the hem
    cell[42:58, 12:18] = sock                                    # the pale sock
    cell[58:63, 10:20] = shoe
    mask = _is(cell, sock) | _is(cell, knee)                     # a mask that had the sock toned
    sheets = {"male_bodies00": (cell, mask, mask)}
    new_skin = {"male_bodies00": mask.copy()}
    soft = {"male_bodies00": np.zeros(mask.shape, bool)}
    layout = dict(D.LAYOUT)
    D.LAYOUT.clear()
    D.LAYOUT["male_bodies00"] = (1, 1, "body")
    try:
        removed, socks = D.short_socks(sheets, new_skin, soft, {("m", 0)})
    finally:
        D.LAYOUT.clear()
        D.LAYOUT.update(layout)
    out = new_skin["male_bodies00"]
    assert not out[_is(cell, sock)].any() and removed == int(_is(cell, sock).sum())
    assert socks["male_bodies00"][_is(cell, sock)].all()        # never toned again
    assert out[_is(cell, knee)].all()                            # the knee keeps its mask


def test_an_old_heads_grey_hair_is_never_skin_and_its_face_follows_the_young_head():
    young, face = _head()
    old = young.copy()
    old[_is(young, HAIR)] = GREY                                 # the hair turned grey
    old[18:20, 20:36] = GREY                                     # and grey hair falls over the forehead
    old[40:44, 22:34] = (236, 190, 134, 255)                     # a wrinkle: changed, still the face's colours
    young_alpha = np.where(face, 255, 0).astype(np.uint8)
    old_alpha = young_alpha.copy()
    old_alpha[12:18, 20:36] = 255                                # the old mask painted the grey hair
    old_alpha[47, 10:46] = 0                                     # and left a row of the face out
    out = R.apply_rules({"male_heads00": young, "male_heads10": old},
                        {"male_heads00": young_alpha, "male_heads10": old_alpha}, ONE)["male_heads10"]
    grey = _is(old, GREY)
    assert old_alpha[18:20, 20:36].all() and not out[18:20, 22:34].any()   # grey hair over the face is not skin
    assert not out[:18][grey[:18]].any()                         # nor is the grey hair the old mask painted
    assert (out[40:44, 22:34] == 255).all()                       # the aged skin joined to the face stays
    assert not out[47, 10:46].any()                              # the young head's decision never adds skin
    assert not out[_is(old, WHITE)].any()                        # the eye-white rule is run on the old head too
    unchanged = face & ~grey & ~_is(old, WHITE) & (old_alpha > 0) & ~_is(old, IRIS)
    unchanged[40:44, 22:34] = False
    assert (out[unchanged] == 255).all()                         # the rest of the face as the young head has it
    assert not (out > old_alpha).any()


def test_dyed_hair_on_an_old_head_goes_even_when_the_mask_had_it():
    young, face = _head()
    old = young.copy()
    old[49:52, 25:31] = (200, 110, 50, 255)                      # a dyed lock over the chin, off the face's colours
    young_alpha = np.where(face, 255, 0).astype(np.uint8)
    out = R.apply_rules({"male_heads00": young, "male_heads10": old},
                        {"male_heads00": young_alpha, "male_heads10": young_alpha.copy()}, ONE)["male_heads10"]
    assert not out[49:52, 25:31].any()


def test_the_rules_are_deterministic():
    cell, face = _head()
    alpha = np.where(face, 255, 0).astype(np.uint8)
    runs = [R.apply_rules({"male_heads00": cell}, {"male_heads00": alpha}, ONE)["male_heads00"] for _ in range(2)]
    assert (runs[0] == runs[1]).all()


def test_a_soft_edge_of_an_old_heads_face_keeps_its_share():
    young, face = _head()
    old = young.copy()
    old[_is(young, HAIR)] = GREY
    yy, xx = np.mgrid[0:56, 0:56]
    edge = face & ~(((yy - 30) / 21.0) ** 2 + ((xx - 28) / 17.0) ** 2 <= 1) & (yy > 25)
    old[edge] = (150, 90, 120, 255)                             # a rim blended with a collar, off the face
    young_alpha = np.where(face, 255, 0).astype(np.uint8)
    old_alpha = young_alpha.copy()
    old_alpha[edge] = 90                                         # the mask gave the rim a soft share
    out = R.apply_rules({"male_heads00": young, "male_heads10": old},
                        {"male_heads00": young_alpha, "male_heads10": old_alpha}, ONE)["male_heads10"]
    assert edge.sum() > 20 and (out[edge] == 90).all()           # kept at its share, never raised
    assert not (out > old_alpha).any()


def test_a_light_detail_the_young_head_leaves_out_stays_out_even_where_it_shines():
    # Codex (#131): the shine passes must not bring back an unchanged pixel the young head's mask leaves out
    young, face = _head()
    young[37:39, 27:29] = (252, 222, 196, 255)                   # a light nose highlight, not skin on the young head
    old = young.copy()
    young_alpha = np.where(face, 255, 0).astype(np.uint8)
    young_alpha[37:39, 27:29] = 0
    old_alpha = np.where(face, 255, 0).astype(np.uint8)          # the old mask painted it
    out = R.apply_rules({"male_heads00": young, "male_heads10": old},
                        {"male_heads00": young_alpha, "male_heads10": old_alpha}, ONE)["male_heads10"]
    assert not out[37:39, 27:29].any()
