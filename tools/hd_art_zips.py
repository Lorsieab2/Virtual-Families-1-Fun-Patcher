"""HD art zips: the release rule for HD art that would push the patcher zip over the size gate.

The owner's release rule: "if the HD art pushes a zip over the gate, split it into its own zip(s) by scale". The art
(hd_art/<k>x: listing.json and the PNGs it names) ships inside the patcher zip, as always; only when the patcher zip
would reach GATE does the build move scales out, the largest first, each into its own zip,
"<patcher zip's stem>-HD-Art-<game>-<k>x.zip". A scale still at or over GATE on its own is cut into numbered parts,
"<stem>-HD-Art-<game>-<k>x-part-<n>-of-<m>.zip":

* whole files only, never a multi-volume archive: each part is an ordinary zip;
* each part holds the same paths as the patcher zip (hd_art/<k>x/...), to be extracted into the patcher folder;
* every part carries the same listing.json;
* the parts are filled largest file first (each file into the first part it fits);
* any zip at or over GATE is refused, the patcher zip included, and so is a file that cannot fit a part.

There is no installer: the patcher's ready check finds every file the release manifest lists for the scale (size and
SHA-256), and until they are all in, HD stays off and the patcher names the zips. The smoke check (verify) checks
each zip against the release manifest's record of it, each zip's members against the listing, and that the zips and
the patcher zip together hold the listing exactly, no file twice.

Shared by the Virtual Families patchers byte for byte; it imports nothing patcher-specific but package_hd_art (the
Virtual Villagers Fun Patcher's, byte for byte), for the files a listing names.
"""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path
from typing import Callable

GATE = 2_000_000_000            # bytes: no zip may be this big (the release host's file size limit, with room)
ZIP_END = 1024                  # bytes: the zip's end records (zip64 included), with room to spare
LISTING = "listing.json"
_SCALE = re.compile(r"^hd_art/(\d+)x/")


class HdArtZipError(ValueError):
    pass


def _gate() -> int:
    return GATE


def member_bound(name: str, size: int) -> int:
    """The most bytes a file of `size` named `name` takes in a zip: zlib's bound for deflate (a file that does not
    compress is barely bigger), its local and central headers and zip64 fields."""
    return size + (size >> 12) + (size >> 14) + (size >> 25) + 13 + 200 + 2 * len(name.encode("utf-8"))


def zip_bound(members: dict[str, int]) -> int:
    """The most bytes a zip of these members ({name: size}) takes."""
    return ZIP_END + sum(member_bound(name, size) for name, size in members.items())


def scale_of(rel: str) -> int | None:
    match = _SCALE.match(rel)
    return int(match.group(1)) if match else None


def zip_name(stem: str, game: str, scale: int, part: int | None = None, parts: int | None = None) -> str:
    name = f"{stem}-HD-Art-{game}-{scale}x"
    return f"{name}-part-{part}-of-{parts}.zip" if part is not None else f"{name}.zip"


def _by_scale(art: dict[str, int]) -> dict[int, dict[str, int]]:
    scales: dict[int, dict[str, int]] = {}
    for rel, size in art.items():
        scale = scale_of(rel)
        if scale is None:
            raise HdArtZipError(f"{rel}: not in an hd_art/<k>x folder")
        scales.setdefault(scale, {})[rel] = size
    return scales


def _parts(scale: int, files: dict[str, int], gate: int) -> list[list[str]]:
    """The scale's files in parts under the gate, each beginning with listing.json: largest file first, each into
    the first part it fits."""
    listing = f"hd_art/{scale}x/{LISTING}"
    if listing not in files:
        raise HdArtZipError(f"hd_art/{scale}x has no {LISTING}")
    start = ZIP_END + member_bound(listing, files[listing])
    parts: list[list[str]] = []
    totals: list[int] = []
    for rel in sorted((r for r in files if r != listing), key=lambda r: (-files[r], r)):
        cost = member_bound(rel, files[rel])
        if start + cost >= gate:
            raise HdArtZipError(f"{rel}: {files[rel]:,} bytes cannot fit a zip under the gate of {gate:,} bytes "
                                f"(with {LISTING})")
        for n, total in enumerate(totals):
            if total + cost < gate:
                parts[n].append(rel)
                totals[n] += cost
                break
        else:
            parts.append([listing, rel])
            totals.append(start + cost)
    return parts or [[listing]]


def plan(patcher_members: dict[str, int], art: dict[str, int], stem: str, game: str, prefix: str = "") -> dict:
    """Which HD art ships inside the patcher zip and which in zips of its own.

    patcher_members: the patcher zip's other members ({name in the zip: size}); art: {"hd_art/<k>x/<file>": size},
    every scale's listing.json and files, which sit in the patcher zip at prefix + that path. Returns
    {"inside": [art path, ...], "zips": [{"name", "scale", "members": [art path, ...]}, ...]}: everything inside when
    the patcher zip stays under the gate (the default); else the largest scale moved out, then the next, until it
    does, each in one zip or, still over the gate, in parts (listing.json first in each). Raises HdArtZipError for a
    patcher zip over the gate with no art in it, and for a file no part can hold."""
    gate = _gate()
    scales = _by_scale(art)
    inside = sorted(scales)
    moved: list[int] = []

    def patcher_bound() -> int:
        return zip_bound({**patcher_members, **{prefix + rel: size for k in inside
                                               for rel, size in scales[k].items()}})

    while patcher_bound() >= gate:
        if not inside:
            raise HdArtZipError(f"the patcher zip is over the gate of {gate:,} bytes even without its HD art")
        largest = max(inside, key=lambda k: (sum(scales[k].values()), k))
        inside.remove(largest)
        moved.append(largest)
    zips = []
    for scale in moved:
        files = scales[scale]
        if zip_bound(files) < gate:
            listing = f"hd_art/{scale}x/{LISTING}"
            zips.append({"name": zip_name(stem, game, scale), "scale": scale,
                         "members": [listing] + sorted(r for r in files if r != listing)})
            continue
        parts = _parts(scale, files, gate)
        for n, members in enumerate(parts, 1):
            zips.append({"name": zip_name(stem, game, scale, n, len(parts)), "scale": scale, "members": members})
    return {"inside": sorted(rel for k in inside for rel in scales[k]), "zips": zips}


def clear(out_dir: Path, stem: str) -> None:
    """Removes the HD art zips an earlier build of this release left in out_dir."""
    for old in Path(out_dir).glob(f"{glob_escape(stem)}-HD-Art-*.zip"):
        old.unlink()


def glob_escape(text: str) -> str:
    return re.sub(r"([*?\[])", r"[\1]", text)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(the_plan: dict, sources: dict[str, Path], out_dir: Path,
          compression: Callable[[str], int] | None = None) -> list[dict]:
    """The plan's zips written into out_dir (an earlier build's removed first), each file read once. Returns the
    release manifest's record of them: [{"name", "scale", "size", "sha256", "files": {art path: {"size", "sha256"}}}].
    A zip at or over the gate is removed and refused (HdArtZipError). compression(art path): the zipfile
    compression for that file (default: deflated)."""
    gate = _gate()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stems = {z["name"].split("-HD-Art-", 1)[0] for z in the_plan["zips"]}
    for stem in stems:
        clear(out_dir, stem)
    records = []
    for z in the_plan["zips"]:
        path = out_dir / z["name"]
        files = {}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for rel in z["members"]:
                data = sources[rel].read_bytes()
                files[rel] = {"size": len(data), "sha256": _sha256(data)}
                archive.writestr(rel, data, compress_type=compression(rel) if compression else zipfile.ZIP_DEFLATED)
        size = path.stat().st_size
        if size >= gate:
            path.unlink()
            raise HdArtZipError(f"{z['name']}: {size:,} bytes, at or over the gate of {gate:,} bytes")
        records.append({"name": z["name"], "scale": z["scale"], "size": size, "sha256": _file_sha256(path),
                        "files": files})
    return records


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_size(path: Path) -> None:
    """Refuses (HdArtZipError) a zip at or over the gate."""
    size = Path(path).stat().st_size
    if size >= _gate():
        raise HdArtZipError(f"{Path(path).name}: {size:,} bytes, at or over the gate of {_gate():,} bytes")


def listing_files(listing: dict) -> tuple[set[str], set[str]]:
    """(the files a listing names that every release ships: its PNGs, each part of a split picture; the files it may
    ship besides: its big pictures' .dds), relative to its folder."""
    import package_hd_art
    pngs: set[str] = set()
    for e in listing.get("pictures", []):
        if "parts" in e:
            pngs.update(p["file"] for p in e["parts"])
        else:
            pngs.add(e["file"])
    dds = {package_hd_art.bc3_name(e) for e in listing.get("pictures", []) if package_hd_art.uses_bc3(e)}
    return pngs, dds


def verify(patcher_zip: Path, prefix: str, records: list[dict], folder: Path) -> dict:
    """The smoke check of a release's HD art: every zip under the gate; each HD art zip in `folder` the one `records`
    (the release manifest's) lists, its size, SHA-256 and each file's; each zip's members part of its scale's
    listing, the same listing.json in every zip of a scale; and, for every scale, the zips' files and the patcher
    zip's (under `prefix`, its hd_art/<k>x) together the listing's files exactly, none twice. Returns {scale:
    {"inside": files in the patcher zip, "zips": [names]}}; raises HdArtZipError."""
    check_size(patcher_zip)
    places: dict[int, dict[str, list[str]]] = {}      # scale -> {file: [where it is]}
    listings: dict[int, bytes] = {}
    summary: dict[int, dict] = {}
    with zipfile.ZipFile(patcher_zip) as z:
        for name in z.namelist():
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            rel = name[len(prefix):]
            scale = scale_of(rel)
            if scale is None:
                continue
            summary.setdefault(scale, {"inside": 0, "zips": []})
            if rel == f"hd_art/{scale}x/{LISTING}":
                listings[scale] = z.read(name)
                continue
            places.setdefault(scale, {}).setdefault(rel, []).append(Path(patcher_zip).name)
            summary[scale]["inside"] += 1
    for record in records:
        name, scale = record["name"], record["scale"]
        path = Path(folder) / name
        if not path.is_file():
            raise HdArtZipError(f"{name}: missing beside {Path(patcher_zip).name}")
        check_size(path)
        if path.stat().st_size != record["size"] or _file_sha256(path) != record["sha256"]:
            raise HdArtZipError(f"{name}: not the zip the release manifest lists (size or SHA-256)")
        summary.setdefault(scale, {"inside": 0, "zips": []})["zips"].append(name)
        listing_rel = f"hd_art/{scale}x/{LISTING}"
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if sorted(names) != sorted(record["files"]):
                raise HdArtZipError(f"{name}: its files are not the ones the release manifest lists")
            for member in names:
                data = z.read(member)
                if {"size": len(data), "sha256": _sha256(data)} != record["files"][member]:
                    raise HdArtZipError(f"{name}: {member} is not the file the release manifest lists")
                if scale_of(member) != scale:
                    raise HdArtZipError(f"{name}: {member} is not {scale}x art")
                if member == listing_rel:
                    if listings.setdefault(scale, data) != data:
                        raise HdArtZipError(f"{name}: its {LISTING} is not the one the other {scale}x zips carry")
                    continue
                places.setdefault(scale, {}).setdefault(member, []).append(name)
            if listing_rel not in names:
                raise HdArtZipError(f"{name}: has no {LISTING}")
    for scale in sorted(set(places) | set(summary)):
        if scale not in listings:
            raise HdArtZipError(f"hd_art/{scale}x has no {LISTING}")
        pngs, dds = listing_files(json.loads(listings[scale].decode("utf-8")))
        base = f"hd_art/{scale}x/"
        listed = {base + f for f in pngs}
        allowed = listed | {base + f for f in dds}
        found = places.get(scale, {})
        stray = sorted(rel for rel in found if rel not in allowed)
        if stray:
            raise HdArtZipError(f"{scale}x: not in its {LISTING}: {', '.join(stray[:5])} "
                                f"(in {', '.join(sorted({w for r in stray for w in found[r]}))})")
        twice = sorted(rel for rel, where in found.items() if len(where) > 1)
        if twice:
            raise HdArtZipError(f"{scale}x: in more than one zip: " + ", ".join(
                f"{rel} ({', '.join(found[rel])})" for rel in twice[:5]))
        missing = sorted(listed - set(found))
        if missing:
            raise HdArtZipError(f"{scale}x: its {LISTING} names files no zip holds: {', '.join(missing[:5])}")
    return {scale: summary[scale] for scale in sorted(summary)}


def notes(records: list[dict], folder: str) -> str:
    """The release notes' words for the HD art zips (empty when there are none): for each scale, its zip, or "download
    every part for <k>x and extract all into the patcher folder" and the parts. `folder` says which folder that is."""
    lines = []
    for scale in sorted({r["scale"] for r in records}):
        names = [r["name"] for r in records if r["scale"] == scale]
        if len(names) == 1:
            lines.append(f"HD Graphics {scale}x: its art is a download of its own. Download {names[0]} and extract "
                         f"it into the patcher folder ({folder}). Until then, {scale}x HD Graphics stays off.")
        else:
            lines.append(f"HD Graphics {scale}x: its art is a download of its own, in {len(names)} parts: "
                         f"download every part for {scale}x and extract all into the patcher folder ({folder}). "
                         f"Until every part is in, {scale}x HD Graphics stays off. The parts: {', '.join(names)}.")
    return "\n\n".join(lines)
