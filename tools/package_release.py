#!/usr/bin/env python3
"""Package a player release: outputs/Virtual-Families-1-Fun-Patcher-<version>.zip.

usage: package_release.py VERSION [--dll PATH] [--out-dir DIR]
       package_release.py --transparency-log    (rewrite release/Transparency Log.txt)

Needs build/vf1fun.dll (native/build.bat), patcher/stub.json
(tools/build_stub.py) and payload/ (the files settings install, in the repository). The layout follows the Virtual Families 2 patcher's
release bundle: one folder, "Virtual-Families-1-Fun-Patcher-<version>", holding only what the player opens

  Launch_GUI.bat, Apply_<version>_Patcher.bat, How to Use.txt,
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
  assets/hd_art/vf1/<k>x/, when committed)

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


def translation_record(folder: Path = TRANSLATIONS) -> dict:
    """translations/manifest.json's "files" ({file name: entry}), written by scripts/translation_record.py (the
    Translation rescan and Accept translation workflows) for every translations/*.tsv that passed the VirusTotal scan
    and the validator. A release ships only what it lists, so a missing or unreadable record stops the build."""
    path = folder / TRANSLATION_RECORD
    try:
        files = json.loads(path.read_text(encoding="utf-8"))["files"]
    except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        files = exc
    if not isinstance(files, dict):
        raise SystemExit(f"translations/{TRANSLATION_RECORD} is missing or unreadable ({path}: {files!r}): a release "
                         "ships only the translations it records as scanned clean. Commit the current record "
                         "(VT_API_KEY=<key> python -I scripts/translation_record.py, or the Translation rescan run's "
                         "translation-manifest download) and build again.")
    return files


def why_not_shipped(path: Path, record: dict) -> str:
    """Why a release leaves this translation out, or "" when it ships: the record must list it with verdict "clean",
    a scan date, this game and exactly its SHA-256 (a file changed after the scan is not the file that was scanned),
    and it must not be a "(TEST)" one."""
    if path.suffix.lower() != ".tsv":
        return "not a .tsv (the record covers translations/*.tsv only)"
    if is_test_translation(path):
        return 'a "(TEST)" translation, never shipped'
    entry = record.get(path.name)
    if not isinstance(entry, dict):
        return f"not in translations/{TRANSLATION_RECORD} (never scanned, or flagged or refused by the record)"
    if entry.get("verdict") != CLEAN:
        return f"recorded {entry.get('verdict')!r}, not {CLEAN!r}"
    if not isinstance(entry.get("scanned"), str) or not entry["scanned"].strip():
        return "the record has no scan date for it"
    if entry.get("game") != RECORD_GAME:
        return f"recorded for game {entry.get('game')!r}, not {RECORD_GAME!r}"
    if entry.get("test") is not False:
        return 'recorded as a "(TEST)" translation, never shipped'
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if entry.get("sha256") != sha:
        return f"its SHA-256 {sha} is not the one recorded clean ({entry.get('sha256')!r})"
    return ""


def shipped_translations(folder: Path = TRANSLATIONS) -> tuple[list[Path], list[str]]:
    """The translations a release ships from the public translations/ folder, and "<name>: <why>" for every one it
    leaves out (why_not_shipped). SystemExit when the folder's record is missing or unreadable."""
    record = translation_record(folder)
    shipped, left_out = [], []
    for path in sorted((p for p in [*folder.glob("*.tsv"), *folder.glob("*.txt")] if p.is_file()), key=lambda p: p.name):
        why = why_not_shipped(path, record)
        if why:
            left_out.append(f"{path.name}: {why}")
        else:
            shipped.append(path)
    return shipped, left_out


def build(version: str, dll: Path, out_dir: Path, payload_root: Path | None = None,
          translations: Path | None = None) -> Path:
    top = f"Virtual-Families-1-Fun-Patcher-{version}"
    manifest = load_manifest()
    vf1_patcher.manifest_settings(manifest)  # refuse an inconsistent manifest
    vf1_patcher.manifest_output_exe_name(manifest)  # and a forbidden exe name
    # The translations: only the ones translations/manifest.json records as scanned clean, with their exact bytes
    # (a missing or unreadable record stops the build here, before anything is written).
    shipped, left_out = shipped_translations(TRANSLATIONS if translations is None else translations)
    for line in left_out:
        print(f"translations: left out {line}")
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
    files["package_hd_art.py"] = (ROOT / "src" / "package_hd_art.py").read_bytes()
    art_files = hd_art_files()
    entries.update({f"{vf1_patcher.BUNDLE_FOLDER}/{name}": data for name, data in files.items()})
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{top}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in entries.items():
            z.writestr(f"{top}/{name}", data)
        for name, path in art_files.items():   # PNGs are compressed already: stored, read from disk one at a time
            z.write(path, f"{top}/{vf1_patcher.BUNDLE_FOLDER}/{name}",
                    compress_type=zipfile.ZIP_STORED if path.suffix.lower() in (".png", ".dds") else zipfile.ZIP_DEFLATED)
    return out


HD_ART = ROOT / "assets" / "hd_art" / "vf1"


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
    out = build(args.version, args.dll, args.out_dir, args.payload)
    data = out.read_bytes()
    print(f"{out}  {len(data):,} bytes  SHA-256 {hashlib.sha256(data).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
