"""Make Pet Fixes' 15 sounds (patcher/payload/PetSounds) from Virtual Families 2's, as loud as Virtual Families 1's own.

    python tools/louder_pet_sounds.py "<your Virtual Families 2>/Sounds" patcher/payload/PetSounds

The owner (2026-12-31): "make the pet sounds louder". The game plays them at full sound volume already, and Virtual
Families 2's files are quiet: a meow's loudest moment is about 12 dB under the short sounds of Virtual Families 1. Each
sound is raised until its loudest 50 ms reach TARGET_DB (the louder quarter of the game's own short sounds; no more than
MOST_DB), and a limiter that looks ahead keeps every peak under CEILING_DB, so nothing clips. Nothing else is changed.
Always start from the game's files, never from the louder ones: each pass through Ogg Vorbis loses a little.

Needs numpy and soundfile (pip install numpy soundfile).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

NAMES = ([f"sfx_catmeow{n}.ogg" for n in ("", "_2", "_3", "_4", "_5")]
         + [f"sfx_dog{n}.ogg" for n in ("", "_2", "_3", "_4", "_5", "_6", "_7", "_8", "_9")] + ["sfx_lizard.ogg"])
TARGET_DB, MOST_DB, CEILING_DB = -9.0, 24.0, -1.0


def loudest(x: np.ndarray, rate: int) -> float:
    """The loudest 50 ms, in dB of full scale, over both channels."""
    n = int(rate * .05)
    power = np.concatenate([[0.0], np.cumsum((x ** 2).mean(axis=1))])
    return 10 * np.log10((power[n:] - power[:-n]).max() / n + 1e-12)


def limit(x: np.ndarray, rate: int, ceiling: float) -> np.ndarray:
    """Turn down around each peak above the ceiling, smoothly, 4 ms before and after it."""
    n = int(rate * .004) | 1
    need = np.minimum(1.0, ceiling / np.maximum(np.abs(x).max(axis=1), 1e-9))
    pad = np.pad(need, n - 1, mode="edge")
    lowest = np.lib.stride_tricks.sliding_window_view(pad, n).min(axis=1)
    window = np.hanning(n + 2)[1:-1]
    return x * np.convolve(lowest, window / window.sum(), mode="valid")[:, None]


def louder(x: np.ndarray, rate: int) -> np.ndarray:
    raised = 0.0
    for _ in range(12):     # the limiter takes a little back: ask for that much more
        out = limit(x * 10 ** (raised / 20), rate, 10 ** (CEILING_DB / 20))
        short = TARGET_DB - loudest(out, rate)
        if abs(short) < .05 or (raised >= MOST_DB and short > 0):
            break
        raised = min(MOST_DB, raised + short)
    return out


def main(source: str, target: str) -> None:
    for name in NAMES:
        x, rate = sf.read(Path(source) / name, always_2d=True)
        out = louder(x, rate)
        sf.write(Path(target) / name, out, rate, format="OGG", subtype="VORBIS", compression_level=0.2)
        back, _ = sf.read(Path(target) / name, always_2d=True)
        print(f"{name:20} loudest {loudest(x, rate):6.1f} -> {loudest(back, rate):6.1f} dB, "
              f"peak {20 * np.log10(np.abs(back).max()):5.1f} dB, {len(back) / rate:.2f} s (was {len(x) / rate:.2f})")


if __name__ == "__main__":
    main(*sys.argv[1:])
