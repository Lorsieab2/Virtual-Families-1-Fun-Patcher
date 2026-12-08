# Skin tools ported from the Virtual Villagers patcher

The owner, 2026-12-07: "help the vf chat so its tools and crap are exactly like yours."  These are the Virtual
Villagers patcher's skin mask tools (its `scripts/`, as of the v1.35.103 release gate, PR #965), ported so the
Virtual Families patchers check and fix their masks the same way.  The files are the same in VF1 (`tools/`) and VF2
(`runtime/tools/`): `skin_vf_marks.py` finds which patcher it is in.

Tools only: nothing here changes a mask, the tone formula or a tone sheet unless it is run with `--write`, and the
gate audit never writes in the repo at all.  Game art is never written or committed: every tool takes the vanilla
game's `Images` folder (`--images`).

## The adapter: `skin_vf_marks.py`

VV keeps a mask folder per sheet (`mask.png` and ten `skin_NN.png` tone layers) under
`assets/skin_tones/owner_edits/<game>/`; a Virtual Families sheet has one mask picture (1-bit, or 8-bit for part
skin), pinned in `masks.json`.  The adapter gives the VV tools what they read there:

| VV | here |
| --- | --- |
| `S.stock(game, stem)` (the game's sheet) | `M.stock(stem)` from `--images`; VF2's Holiday outfits from the patcher's art, found by SHA-256 |
| `mask.png` + `skin_NN.png` | `M.read_mask(stem)` (0..255), `M.write_mask(stem, values)` (writes the PNG the patcher's way and pins `masks.json`, and VF2's GUI copies, again) |
| `full_marks` (mask and every layer whole) | `M.full_marks(new, alpha)`: every marked pixel 255 |
| part share (a layer's alpha under the sprite's) | `M.part_shares`: the art module's share, `min(255, ceil(mask*255/alpha))`, under 255 |
| `art.sheets_of(game)`, `art.spec_named` | `M.sheets_of()`, `M.all_sheets()` (with VF2's Holiday outfits), `M.spec_named(stem)` |
| the recolor (`vv_skin_tone_art`) | `M.toned_sheet`: the patcher's own `Band` (VF1 `patcher/vf1_skin_art.py`, VF2 `src/vf2_skin_art.py`) |
| `--only vv4:male_heads00` | `--only vf1:male_heads00` or `--only male_heads00` |

## The tools

| Tool | What it does | Writes |
| --- | --- | --- |
| `skin_gate_audit.py` | The release gate's numeric audit (a_in, a_edge, b_eye, b_brow, b_lip, c_bleed, c_odd, d_part per cell; `cells.csv`, `sheets.csv`) and its contact sheets: per row art / Porcelain / Ebony, red box = audit flag, yellow = cloth- or hair-like toned. `--out` must be outside the repo. | only `--out` |
| `skin_marks_audit.py` | The per-sheet counts: part shares, light left out, eye whites, dark, lips and odd hues toned. | nothing |
| `skin_release_gate.py` | The gate's cell fixes (fill, free, cloth, hair, brows, bald, chin) for the cells listed in `ITEMS`. `ITEMS` is empty here until the owner lists Virtual Families cells (VV's list is kept as `VV_ITEMS`). | `--write` |
| `skin_heads_full.py` | Port of `skin_vv45_heads_full.py`: every head pixel whole skin, eye whites out. | `--write` |
| `skin_gate_eyes_2026_12_07.py` | Every head's whole eye (white, iris, rim) out of the mask. | `--write` |
| `skin_gate_lips_brows_2026_12_07.py` | Toned lips and brows out of every head mask. | `--write` |
| `skin_gate_cheeks_highlights_2026_12_07.py` | Blush and face highlights in, on the heads listed in `SHEETS` (empty here); `--scan` lists what the rules find on every head. | `--write` |
| `skin_hairline_sweep.py` | Every head toned up to the hairline (the owner, 2026-12-06). | `--write` |
| `skin_head_sweep.py` | Light pixels left inside the faces toned (holes, outline, the owner's rows). The hair atlas is the same-sex heads00 + heads10 rows (the bigheads apart). | `--write` |
| `skin_body_sweep.py` | Bodies: part shares made whole, light specks inside the skin put in; VV1's row sweep only on `BODY_SHEETS` (empty here). | `--write` |
| `skin_anatomy.py` | The shared anatomy rules (round-pupil eyes, eye boxes, hair cap, gray cap, bald heads from the owner's descriptions). | nothing |

Every tool:

    python <tool> --images "<vanilla game>/Images" [--marks <masks folder>] [--only <sheet> ...] [--write]

`--marks` defaults to the shipped masks (VF1 `patcher/payload/SkinMasks`, VF2 `patcher_assets/skin_masks`).  To try
a fix without touching them, copy that folder and pass the copy as `--marks`.

The gate, by the numbers and by eye:

    python skin_gate_audit.py --images "<vanilla game>/Images" --out "C:\Claude Worktrees\<VF1 or VF2>\skin-tools-review"

## Not ported, and why

| VV tool | Why not |
| --- | --- |
| `skin_grey_heads.py` | VV1's Grey Hair at 55 heads are art the VV patcher makes; Virtual Families has its own old heads (`*heads10`), whose masks follow the young heads by `skin_mask_rules.py` rule 2. |
| `skin_owner_answers_2026_12_06.py`, `skin_audit_fixes_2026_12_06.py`, `skin_mask_row_fixes.py` | One-off fixes of named VV villagers and rows; their general rules live in `skin_anatomy.py` and the sweeps above, and the Virtual Families row rules in `skin_masks_from_descriptions.py`. |
| `skin_masks_from_descriptions.py`, `skin_tone_preview.py` | This patcher has its own (`skin_masks_from_descriptions.py`, `skin_mask_previews.py`, and the art modules that hold the DLL's pixels). |
| `build_skin_tone_harness.ps1`, `build_vv2_skin_atlases.py` | VV's C DLL test harness and VV2's atlases; the Virtual Families DLLs are tested by their own tests. |
| `skin_tone_sheets.py` workbench commands (spread, import, learn, pin, reshade) | The Virtual Families GIMP workbench has its own `skin_tone_tools.py` with these commands, kept with the owner's workbench files, not in the repo. |
