#!/usr/bin/env python3
"""Package a player release: outputs/Virtual-Families-1-Fun-Patcher-<version>.zip.

usage: package_release.py VERSION [--dll PATH] [--out-dir DIR]
       package_release.py --transparency-log    (rewrite release/Transparency Log.txt)

Needs build/vf1fun.dll (native/build.bat), patcher/stub.json
(tools/build_stub.py) and payload/ (the files settings install, in the repository). The layout follows the Virtual Families 2 patcher's
release bundle: one folder, "Virtual-Families-1-Fun-Patcher-<version>", holding only what the player opens

  Launch_GUI.bat, Uninstall_Python.bat, Apply_<version>_Patcher.bat, How to Use.txt,
  README-<version>-PATCHER.txt, Transparency Log.txt, Custom Events/ (the example file, off)

and one folder, "Virtual Families 1 Fun Patcher Files" (vf1_patcher.BUNDLE_FOLDER, as the Virtual Villagers
patcher's "Virtual Villagers Fun Patcher Files"), holding the rest, which the two .bat files run from it:

  manifest.json, every module in patcher/ (patcher/*.py), among them
  vf1_patcher.py, vf1_patcher_gui.py, vf1_save_backup.py (Back Up Saves / Restore Saves),
  vf1_save.py, vf1_rename_family.py (Rename Family), vf1_copy_slot.py (Copy Player Slot),
  vf1_game_speed.py (Game Speed),
  vf1_game_mechanics.py (Game Mechanics), the Picture Maker (vf1_picture_maker.py, vf1_people_pictures.py,
  vf1_picture_image.py, and for its Every picture tab vf1_game_art.py, vf1_art_*.py, vf1_jpeg.py,
  vf1_small_formats.py),
  vf1_how_to_use.py and how_to_use.json (the "?" guides), the Family Tree
  Maker (vf1_genealogy.py, vf1_family_history.py, vf1_tree_memory.py, vf1_family_tree*.py,
  vf1_member_info.py, vf1_relationships.py, vf1_line_colours.py, vf1_tree_editor_tools.py, vf1_gdiplus.py, and its backgrounds
  and logos in tree_pictures/), the Game Text tool and Render Unicode with In-Game Fonts' shared text rule
  (vf1_text.py, vf1_names.py -- the whole names of the one name limit --, vf1_game_fonts.py, vf1_glyph_gdi.py, vf1_glyph_maker.py, vf1_game_text.py, vf1_unicode_font.py,
  vf1_emoji.py and vf1_glyph_color.py -- colour emoji --, and payload/UnicodeText), stub.json, payload/vf1fun.dll,
  patcher_icon.ico and patcher_icon.png (Virtual Families 1's own icon, from patcher/assets/), picture_kit/ (the
  Fish and Plant Tycoon patcher's picture kit, src/picture_kit, byte for byte), and HD Graphics' install step
  package_hd_art.py (src/, the Virtual Villagers Fun Patcher's, byte for byte) with its art, hd_art/<k>x/ (from
  assets/hd_art/vf1/<k>x/, when committed). Only when that art would take the ZIP to the size gate (2,147,000,000
  bytes) does a scale move out, into zips of its own beside it (tools/hd_art_zips.py), which manifest.json and the
  README name

manifest.json gets the version and the SHA-256 and size of every payload
file, which the patcher checks before it installs them. No game files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
import vf1_patcher  # noqa: E402
sys.path.insert(0, str(ROOT / "src"))     # package_hd_art, the listing format, for verify_hd_art_zips
import hd_art_zips  # noqa: E402
import verify_hd_art_zips  # noqa: E402
import hd_art_pack  # noqa: E402

TRANSPARENCY_LOG = ROOT / "release" / "Transparency Log.txt"


def load_manifest() -> dict:
    return json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))


def write_transparency_log() -> Path:
    TRANSPARENCY_LOG.write_text(vf1_patcher.transparency_log_text(load_manifest()), encoding="utf-8", newline="\r\n")
    return TRANSPARENCY_LOG


TEST_MARK = "(TEST)"
TRANSLATIONS = ROOT / "translations"       # the repository's public translations/ folder
TRANSLATION_RECORD = "manifest.json"      # in it: scripts/translation_record.py's record of the files scanned clean
RECORD_GAME = "vf1"
CLEAN = "clean"


def is_test_translation(path: Path) -> bool:
    """A "(TEST)" translation (the owner: "Only exclude TEST files"): it lives in the repository's public
    translations/ folder for trying out and never ships in a release. Its display name (@language) or its credit
    (@translator) starts with "(TEST)"; its file name saying "(TEST)" is the backstop."""
    if TEST_MARK.lower() in path.name.lower():
        return True
    try:
        head = path.read_bytes()[:64 * 1024].decode("utf-8-sig", "replace")
    except OSError:
        return False
    for line in head.splitlines():
        cells = line.split("\t")
        key = cells[0].strip().replace("\uff20", "@")
        if key in ("@language", "@translator") and any(c.strip().upper().startswith(TEST_MARK) for c in cells[1:3]):
            return True
    return False


REFUSAL = ("only translations that translations/manifest.json lists as clean, with a matching SHA-256, can ship; "
           "commit the manifest from the Translation rescan run's translation-manifest download (or VT_API_KEY=<key> "
           "python -I scripts/translation_record.py; a file it leaves out must be removed) and build again")


def manifest_files(data) -> dict:
    """translations/manifest.json's {"<name>.tsv": entry} (read as JSON), as the Virtual Villagers Fun Patcher's
    manifest_files. Stricter: a manifest of any other shape stops the build (SystemExit) instead of listing nothing."""
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, dict):
        raise SystemExit(f"translations: translations/{TRANSLATION_RECORD} is not a manifest (no \"files\" object), "
                         f"so no translation can ship: {REFUSAL}")
    return files


def listed_clean(entry) -> bool:
    """A manifest entry scanned with the verdict "clean", and its SHA-256 recorded (the Virtual Villagers Fun
    Patcher's listed_clean). The build ships a translation only when this holds and sha256_matches its bytes."""
    return isinstance(entry, dict) and entry.get("verdict") == CLEAN and bool(entry.get("sha256"))


def sha256_matches(data: bytes, listed: str) -> bool:
    """`data` is the file that was scanned: its SHA-256 is exactly the one the manifest lists. Stricter than the
    Virtual Villagers Fun Patcher's: the record writes lower case, so any other spelling is a mismatch."""
    return hashlib.sha256(data).hexdigest() == listed


def translation_record(folder: Path = TRANSLATIONS) -> dict:
    """translations/manifest.json's "files", written by scripts/translation_record.py (the Translation rescan and
    Accept translation workflows) for every translations/*.tsv that passed the VirusTotal scan and the validator; a
    file VirusTotal flagged, or never scanned, is left out of it. The build stops when it is missing or unreadable,
    even with no translation to ship."""
    path = folder / TRANSLATION_RECORD
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"translations: translations/{TRANSLATION_RECORD} could not be read ({error}), so no "
                         f"translation can ship: {REFUSAL}") from None
    return manifest_files(data)


def listing_problem(name: str, data: bytes, entry) -> str:
    """Why a translation that is not a "(TEST)" one cannot ship, in the Virtual Villagers Fun Patcher's words (and
    the record's other fields: this game, not a test entry, a scan date), or "" when it can."""
    if entry is None:
        return f"translations/{name} (not listed)"
    if not listed_clean(entry):
        verdict = entry.get("verdict") if isinstance(entry, dict) else None
        return (f"translations/{name} (listed as {verdict!r}, not clean)" if verdict != CLEAN
                else f"translations/{name} (listed clean with no SHA-256)")
    if entry.get("game") != RECORD_GAME:
        return f"translations/{name} (listed for the game {entry.get('game')!r}, not {RECORD_GAME!r})"
    if entry.get("test") is not False:
        return f"translations/{name} (listed as a TEST file)"
    if not isinstance(entry.get("scanned"), str) or not entry["scanned"].strip():
        return f"translations/{name} (listed clean with no scan date)"
    if not sha256_matches(data, entry["sha256"]):
        return f"translations/{name} (its SHA-256 is not the one listed)"
    return ""


def shipped_translations(folder: Path = TRANSLATIONS) -> list[Path]:
    """The translations a release ships: every translations/*.tsv but the "(TEST)" ones (never shipped, never an
    error). Each must be listed clean with exactly its SHA-256 (listing_problem); otherwise the whole build is
    refused (SystemExit) before anything is written, naming every such file, as the Virtual Villagers Fun Patcher's
    release does. A missing or unreadable manifest stops it too."""
    listed = translation_record(folder)
    shipped, problems = [], []
    for path in sorted((p for p in folder.glob("*.tsv") if p.is_file()), key=lambda p: p.name):
        if is_test_translation(path):
            continue
        problem = listing_problem(path.name, path.read_bytes(), listed.get(path.name))
        if problem:
            problems.append(problem)
        else:
            shipped.append(path)
    if problems:
        raise SystemExit(f"translations: {REFUSAL}: " + "; ".join(problems))
    return shipped


def build(version: str, dll: Path, out_dir: Path, payload_root: Path | None = None,
          translations: Path | None = None, art_root: Path | None = None, packs: Path | None = None) -> Path:
    top = f"Virtual-Families-1-Fun-Patcher-{version}"
    manifest = load_manifest()
    vf1_patcher.manifest_settings(manifest)  # refuse an inconsistent manifest
    vf1_patcher.manifest_output_exe_name(manifest)  # and a forbidden exe name
    # The translations: every one but the "(TEST)" ones must be listed clean in translations/manifest.json, with
    # exactly its bytes' SHA-256, or the build is refused here, before anything is written.
    shipped = shipped_translations(TRANSLATIONS if translations is None else translations)
    payload = {vf1_patcher.DLL_NAME: dll,
               # Custom Save Folder: native\\build_save_folder.bat builds it beside vf1fun.dll
               vf1_patcher.SAVE_FOLDER_DLL: dll.parent / vf1_patcher.SAVE_FOLDER_DLL}
    for setting in vf1_patcher.manifest_settings(manifest).values():
        for f in setting.files:
            path = (payload_root or ROOT / "patcher" / "payload") / f.source
            if not path.is_file() and f.source.lower().endswith(".dll"):
                path = ROOT / "build" / f.source   # a companion DLL is built (native\build_kids.bat), never committed
            payload[f.source] = path
    missing = [str(p) for p in [*payload.values(), vf1_patcher.STUB] if not p.is_file()]
    if missing:
        raise SystemExit("missing:\n  " + "\n  ".join(missing))
    manifest["version"] = version
    manifest["payload"] = {
        rel: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size": path.stat().st_size}
        for rel, path in sorted(payload.items())
    }
    text = lambda name: (ROOT / "release" / name).read_text(encoding="utf-8").replace("{VERSION}", version)
    crlf = lambda s: s.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    entries: dict[str, bytes] = {   # what the player opens, at the top
        "Launch_GUI.bat": crlf(text("Launch_GUI.bat")),
        "Uninstall_Python.bat": crlf(text("Uninstall_Python.bat")),
        f"Apply_{version}_Patcher.bat": crlf(text("Apply_Patcher.bat")),
        "How to Use.txt": crlf(text("How to Use.txt")),
        f"README-{version}-PATCHER.txt": crlf(text("README-PATCHER.txt")),
        "Transparency Log.txt": crlf(vf1_patcher.transparency_log_text(manifest)),
    }
    # Custom Events: the folder players write their own events in (vf1_custom_events.default_folder), with the one
    # example file, which is off.
    for path in sorted((ROOT / "release" / "Custom Events").glob("*.txt")):
        entries[f"Custom Events/{path.name}"] = crlf(path.read_text(encoding="utf-8"))
    files: dict[str, bytes] = {     # the patcher's own files, in BUNDLE_FOLDER
        "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode("utf-8"),
        "how_to_use.json": (ROOT / "patcher" / "how_to_use.json").read_bytes(),
        "stub.json": vf1_patcher.STUB.read_bytes(),
        # Translations (docs/translations.md): the room of the game's lines (the modules ship below)
        "vf1_translation_limits.json": (ROOT / "data" / "vf1_translation_limits.json").read_bytes(),
        # ... and the lines the patches add (tools/vf1_patch_text.py), after the game's in the template
        "vf1_patch_strings.json": (ROOT / "data" / "vf1_patch_strings.json").read_bytes(),
        # ... and the lines of the patcher's own windows (tools/vf1_window_strings.py), after those
        "vf1_window_strings.json": (ROOT / "data" / "vf1_window_strings.json").read_bytes(),
    }
    # Every module in patcher/: the tools import each other, some only when a window opens (the Picture Maker's
    # Every picture tab loads vf1_game_art, vf1_art_*, vf1_jpeg and vf1_small_formats), so a hand-kept list
    # left modules out (v1.7's first build shipped without vf1_game_art and the Picture Maker could not open).
    for path in sorted((ROOT / "patcher").glob("*.py")):
        files[path.name] = path.read_bytes()
    # Finds Python for the two launchers, and offers to install it and numpy (the Virtual Families 2 patcher's too)
    files["find_python.bat"] = (ROOT / "patcher" / "find_python.bat").read_bytes()
    # The Fish and Plant Tycoon patcher's picture kit (src/picture_kit, byte for byte, with its SHA256SUMS): beside
    # the modules, where vf1_picture_kit imports it from (the Upscaling tab's styles and the picture error). The kit's
    # upscaling parts are on hold (the owner, 2026-12-09) and nothing offers them; waifu2x is never shipped.
    for path in sorted((ROOT / "src" / "picture_kit").iterdir()):
        if path.is_file():
            files[f"picture_kit/{path.name}"] = path.read_bytes()
    # The accepted translations (the repository's public translations/ folder) that its record lists clean, never a
    # "(TEST)" one (the owner: "Only exclude TEST files").
    for path in shipped:
        files[f"translations/vf1/{path.name}"] = path.read_bytes()
    for path in sorted(vf1_patcher.TREE_PICTURES.glob("*.png")):   # the Family Tree Maker's own pictures
        files[f"tree_pictures/{path.name}"] = path.read_bytes()
    for name in vf1_patcher.PATCHER_ICON_FILES:   # Virtual Families 1's own icon, on the patcher's windows
        files[name] = (vf1_patcher.PATCHER_ICON_FOLDER / name).read_bytes()
    for rel, path in payload.items():
        files[f"payload/{rel}"] = path.read_bytes()
    # the Game Text tool's styles and glyph boxes for the font sheets the game never draws (the four game fonts'
    # files are payload above: Render Unicode with In-Game Fonts installs them)
    for path in sorted((ROOT / "patcher" / "payload" / "UnicodeText").glob("*.txt")):
        files.setdefault(f"payload/UnicodeText/{path.name}", path.read_bytes())
    # the skin masks' sheet list and hashes: the Skin Tones "?" preview (vf1_skin_art.mask_info) checks the player's
    # sheets against it (the masks themselves are payload above: Skin Tones installs them)
    files["payload/SkinMasks/masks.json"] = (ROOT / "patcher" / "payload" / "SkinMasks" / "masks.json").read_bytes()
    # HD Graphics (the Upscaling tab; the owner, 2026-12-11: the pre-made 4x art ships in the patcher): its install step
    # (src/package_hd_art.py, the Virtual Villagers Fun Patcher's, byte for byte) beside the modules, and each
    # committed art folder (assets/hd_art/vf1/<k>x: listing.json and its PNGs) as hd_art/<k>x, where
    # vf1_patcher.hd_art_source finds it; the patcher installs the chosen scale into the game's patcher folder.
    # A release ships the art as packs (`packs`: src/hd_art_pack.py, hd_art/<k>x.hdart, with the decoders beside the
    # modules): both scales fit inside, and nothing but Python is needed to install them.
    files["package_hd_art.py"] = (ROOT / "src" / "package_hd_art.py").read_bytes()
    files["hd_art_pack.py"] = (ROOT / "src" / "hd_art_pack.py").read_bytes()
    art_files, pack_files = {}, {}
    if packs is None:
        art_files = hd_art_files(HD_ART if art_root is None else art_root)
    else:
        try:
            pack_files = hd_art_pack.release_files(HD_ART if art_root is None else art_root, packs)
        except (ValueError, OSError) as exc:
            raise SystemExit(f"HD art: {exc}") from exc
    entries.update({f"{vf1_patcher.BUNDLE_FOLDER}/{name}": data for name, data in files.items()})
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{top}.zip"
    # The size gate (tools/hd_art_zips.py; the owner's release rule): the art ships inside, unless it would take this
    # ZIP to the gate; then the largest scale moves out into a zip of its own (in parts when it is over the gate by
    # itself), the next too if need be. manifest.json lists those zips (hd_art_downloads: each one's size and SHA-256,
    # and each file's, for the patcher's ready check) and the README says to download them.
    prefix = f"{top}/{vf1_patcher.BUNDLE_FOLDER}/"
    hd_art_zips.clear(out_dir, top)
    try:
        plan = hd_art_zips.plan({f"{top}/{name}": len(data) for name, data in entries.items()}
                                | {prefix + name: path.stat().st_size for name, path in pack_files.items()},
                                {name: path.stat().st_size for name, path in art_files.items()}, top, "vf1", prefix)
        records = hd_art_zips.write(plan, art_files, out_dir, _art_compression) if plan["zips"] else []
    except hd_art_zips.HdArtZipError as exc:
        raise SystemExit(f"HD art: {exc}") from exc
    if records:
        manifest[HD_ART_DOWNLOADS] = records
        entries[f"{vf1_patcher.BUNDLE_FOLDER}/manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
        notes = hd_art_zips.notes(records, f'"{vf1_patcher.BUNDLE_FOLDER}", the folder beside Launch_GUI.bat')
        entries[f"README-{version}-PATCHER.txt"] = crlf(text("README-PATCHER.txt").rstrip("\n") + "\n\n" + notes + "\n")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in entries.items():
            z.writestr(f"{top}/{name}", data)
        for name in plan["inside"]:   # PNGs are compressed already: stored, read from disk one at a time
            z.write(art_files[name], prefix + name, compress_type=_art_compression(name))
        for name, path in pack_files.items():
            z.write(path, prefix + name, compress_type=_art_compression(name))
    # The smoke check (tools/verify_hd_art_zips.py, which reads the zips themselves, never the plan): every zip under
    # the gate, each HD art zip the one manifest.json lists, and the zips together the listings' files exactly. A
    # release that fails it is removed, never left looking finished.
    try:
        verify_hd_art_zips.verify_hd_art_zips(out, prefix, records, out_dir)
        if pack_files and len(hd_art_pack.check_release(out, prefix)) != len(pack_files) - len(hd_art_pack.LIBRARIES):
            raise ValueError("a scale's pack is missing")
    except (ValueError, KeyError, zipfile.BadZipFile) as exc:
        out.unlink()
        hd_art_zips.clear(out_dir, top)
        raise SystemExit(f"HD art: {exc}") from exc
    return out


HD_ART = ROOT / "assets" / "hd_art" / "vf1"
HD_ART_DOWNLOADS = "hd_art_downloads"     # manifest.json's list of the HD art zips (vf1_patcher.hd_art_downloads)


def _art_compression(name: str) -> int:
    """PNGs (and .dds) and the packs are compressed already: stored."""
    return zipfile.ZIP_STORED if name.lower().endswith((".png", ".dds", ".hdart")) else zipfile.ZIP_DEFLATED


def hd_art_files(art_root: Path = HD_ART) -> dict[str, Path]:
    """The HD art a release ships: every assets/hd_art/vf1/<k>x folder with a listing (package_hd_art.shipped_files:
    listing.json and every PNG; a .dds only when the build made it, numpy being on the build PC) as hd_art/<k>x/...
    Every file the listing names must be there."""
    sys.path.insert(0, str(ROOT / "src"))
    import package_hd_art
    out: dict[str, Path] = {}
    for listing in sorted(art_root.glob("*x/listing.json")):
        art = listing.parent
        for path in package_hd_art.shipped_files(art):
            if path.suffix.lower() == ".dds" and not path.is_file():
                continue
            if not path.is_file():
                raise SystemExit(f"HD art: {path} is named in {listing} but missing")
            out[f"hd_art/{art.name}/{path.relative_to(art).as_posix()}"] = path
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", nargs="?")
    ap.add_argument("--dll", type=Path, default=ROOT / "build" / vf1_patcher.DLL_NAME)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "outputs")
    ap.add_argument("--payload", type=Path, default=ROOT / "patcher" / "payload", help="folder holding the files settings install")
    ap.add_argument("--hd-art-packs", type=Path, default=ROOT / "build" / "hd_art",
                    help="folder holding HD Graphics' art packs, <k>x.hdart (src/hd_art_pack.py build), and their "
                         "decoders (native/build_hdart.bat)")
    ap.add_argument("--transparency-log", action="store_true", help="rewrite release/Transparency Log.txt")
    args = ap.parse_args(argv)
    if args.transparency_log:
        print(write_transparency_log())
        return 0
    if not args.version:
        ap.error("VERSION is required")
    expected = vf1_patcher.transparency_log_text(load_manifest())
    if TRANSPARENCY_LOG.read_text(encoding="utf-8").replace("\r\n", "\n") != expected:
        print("release/Transparency Log.txt is out of date: run tools/package_release.py --transparency-log")
        return 1
    out = build(args.version, args.dll, args.out_dir, args.payload, packs=args.hd_art_packs)
    data = out.read_bytes()
    print(f"{out}  {len(data):,} bytes  SHA-256 {hashlib.sha256(data).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
