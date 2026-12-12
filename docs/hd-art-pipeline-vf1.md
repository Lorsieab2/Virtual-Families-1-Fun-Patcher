# HD art for Virtual Families 1: how it is made

Branch `feat/hd-art-pipeline`. The pipeline code (`src/hd_art_pipeline/__init__.py`, `hd_art_build.py`) is the VV
patcher's, copied byte for byte from Lorsieab2/Virtual-Villagers-Fun-Patcher `feat/hd-art-pipeline-vv1` at
61a2c3b02ab5278f50108ca3abf159960c6aabd0. `PIPELINE_SOURCE.json` records the commit and git blobs, and
`tests/test_hd_art_pipeline_vf.py` checks them. Never edit those two files here: a change goes to the VV patcher
first. VV's own guide is `docs/wip/hd-art-pipeline.md` on that branch.

This patcher's part is `src/hd_art_pipeline/vf1_config.py`: which pictures the game loads and how the engine cuts
each one.

## The owner's decisions (2026-12-11)

- HD art is off in Default Patches. Owner's Defaults turn it on at 4x, with the AI 4K Filter at Strength 50.
- Every picture the game can draw gets art. A picture is left out only with evidence that it is never loaded.
- The art is made once, shipped pre-made and cached. Nothing is upscaled on the player's PC.
- The art is kept in the repo: `assets/hd_art/vf1/2x/` and `assets/hd_art/vf1/4x/`, each holding `listing.json`
  and the PNGs unchanged. Commit one game and scale at a time, and keep every file under 95 MB. The cache
  (`assets/hd_art/cache/`) is not committed.
- Skin tones in HD: the mask plus a per-tone LUT, applied to the HD sheets.
- VV builds the in-game renderer first, and VF adopts it later.

## Cell sizes (checked against the game)

The cells come from the exe's image table 0x4F2D00 (`patcher/vf1_game_art.py` TABLE). A cell is the file's width
divided by its columns, and its height divided by its rows, using integer division (0x40AE68 / 0x40AE77).
`tests/test_game_art.py` runs GetCellRect 0x40AD40 in Unicorn for every cell.

| sheet | cut per file | cell |
|---|---|---|
| male/female_heads00.png, 10.png (two files across) | 12 x 50 | 56 x 56 |
| bigheads00.png, 10.png (two files across) | 6 x 50 | 99 x 94 (the bottom 10 rows are never drawn) |
| male/female_bodies00.png | 32 x 50 | 91 x 91 |
| male/female_actions00.png | 15 x 50 | 91 x 91 |
| male/female_sit00.png | 9 x 50 | 91 x 91 |
| highrez_bodies_final2.png (Details) | 2 x 50 | 164 x 164 |
| pet_grid.png | 24 x 3 | 60 x 60 |
| carrying.png | 13 x 6 | 56 x 56 |

Nine sheets do not divide evenly. Examples are bigheads, chopGreens1, TVAnimSmall and empty1. The engine never
draws the leftover right or bottom pixels, and the listing records them as `unused_remainder`.

## Coverage

There are 291 pictures, about 107 megapixels at 1x:

- **Image table files** that the game has: 222, as whole pictures and grids.
- **Map tiles:** the 16 `MapX%dY%d.jpg` files (0x495C60).
- **Splash:** `splash_bg.jpg` (0x448A30).
- **Fonts:** the 4 fonts the exe loads, as glyph atlases, with glyph boxes from `vf1_art_fonts` and spacing 0.
- **The patcher's own pictures:**
  - CustomImages (40), cut like the picture each one replaces;
  - GlowingCollectables;
  - the 4 UnicodeText letter sheets, as glyphs from their .txt files. A letter made of several code points is
    keyed by its code points in hex, joined by "+".
  - 20 family tree backgrounds.

These are left out, each with evidence that the game never loads it (`vf1_art_sheets.OTHER_FILES`,
`vf1_art_fonts`):

- help1-4.jpg, credits.jpg, hut_states.png and collection_photo-glass.png: no string in the exe names them.
- The DRM folder: the copy-protection page's art.
- The 15 other font pictures: the exe names only its four fonts.
- icon.bmp: Windows draws it.
- Image table entries whose file the game does not have, such as overview_bg.jpg: the game cannot draw them.
- The skin masks: they tone the art, and the game never draws them.

## Making it (PowerShell; run each step as its own heavy job)

The source is a copy of the game's folder, never the install. Set TEMP to a folder without spaces. Keep ONNX
threads low. `--gpu 0` runs on DirectML from the VV venv (`hd-venv-dml`).

```
# a copy of the vanilla game's Images folder
robocopy "<Virtual Families folder>\Images" "<work>\vf1_source\Images" /E

cd <repo>
$env:TEMP = "C:\hdtmp"; $env:TMP = "C:\hdtmp"

# samples, for the owner to check first: sharp | smooth | 2x | 4x, all at the same size
<venv>\Scripts\python.exe -u scripts\hd_art_samples_vf.py --game vf1 --source "<work>\vf1_source" --models "<onnx folder>" --out "<new Downloads folder>" --threads 2 --gpu 0

# the full art, one scale per job, written to assets/hd_art/vf1/<k>x/
cd src
$env:HD_ART_MODELS = "<folder with scale2x.onnx and scale4x.onnx>"
<venv>\Scripts\python.exe -u -m hd_art_pipeline.hd_art_build --game vf1 --source "<work>\vf1_source" --out ..\assets\hd_art --scales 2 --threads 2 --gpu 0
<venv>\Scripts\python.exe -u -m hd_art_pipeline.hd_art_build --game vf1 --source "<work>\vf1_source" --out ..\assets\hd_art --scales 4 --threads 2 --gpu 0
```

On this PC, wrap each job in the shared lock:
`powershell -NoProfile -ExecutionPolicy Bypass -File "<tools>\heavy-job.ps1" -Chat VF -Name "VF1 2x art" -Command "..."`.
