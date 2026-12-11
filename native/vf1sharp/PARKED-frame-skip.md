# Parked: AI 4K Filter frame skip

This branch holds two filter-only speedups, moved out of the popup-lag fix
on 2026-12-11 because the owner asked for all lag work that does not touch
the AI 4K filter or the HD upscaled art to be finished first.

1. Skip SDL's unused copy of each frame.
2. Do not redraw a frame that is identical to the one already on screen.

Status: parked. Not built for release, not measured live, no pull request.
Pick it up together with the rest of the HD Remaster filter work, and
measure it against the HD Remaster performance standards before it ships.
