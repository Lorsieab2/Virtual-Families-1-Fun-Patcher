"""The smoke check of a release's HD art zips (tools/hd_art_zips.py's release rule), run by tools/package_release.py
on every build. It reads the zips, their listing.json (with package_hd_art's listing format) and their hashes itself
and never imports the planner, so a mistake in the plan cannot pass its own check: every zip under the size gate,
the patcher zip included; each HD art zip the release manifest lists, with its size and SHA-256 and each file's;
each zip's files in its scale's listing; and the HD art zips and the patcher zip together the listing's files
exactly, none twice.
"""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

GATE = 2_000_000_000            # bytes: no zip of the release may be this big (the release rule's size gate)
_HD_ART_FOLDER = re.compile(r"^hd_art/(\d+)x/")


def _hd_art_scale(rel: str) -> int | None:
    match = _HD_ART_FOLDER.match(rel)
    return int(match.group(1)) if match else None


def _zip_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hd_art_listing_files(listing: dict) -> tuple[set[str], set[str]]:
    """(the files a listing.json names that the release must ship -- each picture's PNG, each part of a split
    picture --, the files it may ship besides -- the BC3 .dds of each picture that has one), relative to its folder.
    Read here from the listing itself with package_hd_art's listing format (the low-level reader), never from the
    plan."""
    import package_hd_art
    pngs: set[str] = set()
    for entry in listing.get("pictures", []):
        if "parts" in entry:
            pngs.update(str(part["file"]) for part in entry["parts"])
        else:
            pngs.add(str(entry["file"]))
    dds = {package_hd_art.bc3_name(e) for e in listing.get("pictures", []) if package_hd_art.uses_bc3(e)}
    return pngs, dds


def verify_hd_art_zips(patcher_zip: Path, prefix: str, records: list[dict], folder: Path) -> dict:
    """The smoke check of a release's HD art, from the zips themselves: every zip under GATE, the patcher zip
    included; each HD art zip the release manifest lists (`records`, its hd_art_downloads) is in `folder` with that
    size and SHA-256, and holds exactly the files the record lists, each with its size and SHA-256; every zip of a
    scale carries the same listing.json; each zip's files are in its scale's listing; and for every scale the HD art
    zips' files and the patcher zip's (under `prefix`) together are the listing's files exactly, none twice.
    Returns {scale: {"inside": the patcher zip's files of it, "zips": [its zips]}}; raises ValueError."""
    def under_gate(path: Path) -> None:
        size = Path(path).stat().st_size
        if size >= GATE:
            raise ValueError(f"{Path(path).name}: {size:,} bytes, at or over the gate of {GATE:,} bytes")

    under_gate(patcher_zip)
    places: dict[int, dict[str, list[str]]] = {}
    listings: dict[int, bytes] = {}
    summary: dict[int, dict] = {}
    with zipfile.ZipFile(patcher_zip) as z:
        for name in z.namelist():
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            rel = name[len(prefix):]
            scale = _hd_art_scale(rel)
            if scale is None:
                continue
            summary.setdefault(scale, {"inside": 0, "zips": []})
            if rel == f"hd_art/{scale}x/listing.json":
                listings[scale] = z.read(name)
                continue
            places.setdefault(scale, {}).setdefault(rel, []).append(Path(patcher_zip).name)
            summary[scale]["inside"] += 1
    for record in records:
        name, scale = record["name"], record["scale"]
        path = Path(folder) / name
        if not path.is_file():
            raise ValueError(f"{name}: missing beside {Path(patcher_zip).name}")
        under_gate(path)
        if path.stat().st_size != record["size"] or _zip_file_sha256(path) != record["sha256"]:
            raise ValueError(f"{name}: not the zip the release manifest lists (size or SHA-256)")
        summary.setdefault(scale, {"inside": 0, "zips": []})["zips"].append(name)
        listing_rel = f"hd_art/{scale}x/listing.json"
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if sorted(names) != sorted(record["files"]):
                raise ValueError(f"{name}: its files are not the ones the release manifest lists")
            if listing_rel not in names:
                raise ValueError(f"{name}: has no listing.json")
            for member in names:
                data = z.read(member)
                if {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} != record["files"][member]:
                    raise ValueError(f"{name}: {member} is not the file the release manifest lists")
                if _hd_art_scale(member) != scale:
                    raise ValueError(f"{name}: {member} is not {scale}x art")
                if member == listing_rel:
                    if listings.setdefault(scale, data) != data:
                        raise ValueError(f"{name}: its listing.json is not the one the other {scale}x zips carry")
                    continue
                places.setdefault(scale, {}).setdefault(member, []).append(name)
    for scale in sorted(summary):
        if scale not in listings:
            raise ValueError(f"hd_art/{scale}x has no listing.json")
        try:
            pngs, dds = hd_art_listing_files(json.loads(listings[scale].decode("utf-8")))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"hd_art/{scale}x/listing.json cannot be read: {exc}") from exc
        base = f"hd_art/{scale}x/"
        listed = {base + f for f in pngs}
        allowed = listed | {base + f for f in dds}
        found = places.get(scale, {})
        stray = sorted(rel for rel in found if rel not in allowed)
        if stray:
            raise ValueError(f"{scale}x: not in its listing.json: {', '.join(stray[:5])} "
                             f"(in {', '.join(sorted({w for r in stray for w in found[r]}))})")
        twice = sorted(rel for rel, where in found.items() if len(where) > 1)
        if twice:
            raise ValueError(f"{scale}x: in more than one zip: " + ", ".join(
                f"{rel} ({', '.join(found[rel])})" for rel in twice[:5]))
        missing = sorted(listed - set(found))
        if missing:
            raise ValueError(f"{scale}x: its listing.json names files no zip holds: {', '.join(missing[:5])}")
    return {scale: summary[scale] for scale in sorted(summary)}
