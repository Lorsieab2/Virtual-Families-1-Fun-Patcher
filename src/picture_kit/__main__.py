"""python -m picture_kit: rewrites SHA256SUMS (only in the owner's copy, the Fish & Plant Tycoon Fix Patcher)."""
from picture_kit import HERE, SUMS, sums_text

(HERE / SUMS).write_text(sums_text(), encoding="ascii", newline="\n")
print(sums_text(), end="")
