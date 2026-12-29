"""Apply Owner's Defaults to a COPY of a vanilla Virtual Families 1 folder through the patcher's own GUI code, then
dump every setting that was written.

The release check compares a built bundle against the GUI with it:

    python tools/vf1_owners_defaults_dump.py --vanilla <read-only vanilla folder> --work <new empty folder>
    python tools/vf1_owners_defaults_dump.py --vanilla <...> --work <...> --patcher-dir <unzipped bundle>\\patcher

How it applies: the real window (vf1_patcher_gui.VF1PatcherGUI, hidden) loads the manifest, its Owner's Defaults
button's own method (select_owners_defaults) sets every patch, slider and Settings... window value, and its own Apply
(start_apply, with dry_run False) builds the apply from those. Only two things are swapped out, so that it runs here
and now: the "Continue?" question is answered Yes, and the work runs at once instead of on a worker thread.

What it never touches:
- the vanilla folder: it is copied into <work>\\vanilla first, and only the copy is patched (into <work>\\modded);
- the user's saves: Documents is pointed at <work>\\Documents;
- the patcher's own remembered settings: its local settings file is <work>\\local settings.json.

What it writes: <work>\\owners_defaults_dump.json (everything below) and <work>\\owners_defaults_dump.txt (the same,
to read), and prints the text.
- the window's choices: every patch on or off, the eleven sliders' numbers, Skin Tones' Preferred skin tone and
  Random inheritance, More Events' replacement chance, the Content Filters, Sharp Full Screen Picture (AI 4K
  Filter)'s Upscaling tab choices (its style, the AI 4K Filter's Strength and Picture size) and Check logs
  automatically;
- what the apply wrote: the modded folder's settings.ini and Sharp Picture.ini (the Upscaling tab's, written only
  while Sharp Full Screen Picture is on), every section and key as the files hold them, and the patcher's own
  summary (the enabled patches, the slider numbers, the ini values it set, the files it wrote).
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument("--vanilla", required=True, type=Path, help="a vanilla Virtual Families 1 folder (only read)")
    p.add_argument("--work", required=True, type=Path, help="a new folder for the copy, the modded output and the dump")
    p.add_argument("--patcher-dir", type=Path, default=ROOT / "patcher",
                   help="the patcher folder to use (default: this repository's; give a bundle's to check the bundle)")
    p.add_argument("--manifest", type=Path, help="the manifest (default: manifest.json in --patcher-dir)")
    return p.parse_args(argv)


def read_ini(path: Path) -> dict[str, dict[str, str]]:
    ini = configparser.RawConfigParser(strict=False, interpolation=None)
    ini.optionxform = str                       # keep the keys' own capitals
    if not Path(path).is_file():
        return {}
    data = Path(path).read_bytes()      # settings.ini is UTF-16 with a BOM when a path needs it (vf1_patcher.encode_ini)
    ini.read_string(data.decode("utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data.decode("utf-8-sig"))
    return {section: dict(ini.items(section)) for section in ini.sections()}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None) -> int:
    args = parse_args(argv)
    vanilla = args.vanilla.resolve()
    work = args.work.resolve()
    patcher_dir = args.patcher_dir.resolve()
    manifest = (args.manifest or patcher_dir / "manifest.json").resolve()
    if not (vanilla / "Virtual Families.exe").is_file():
        sys.exit(f"{vanilla} holds no Virtual Families.exe")
    if work.exists() and any(work.iterdir()):
        sys.exit(f"{work} is not empty: give a new folder")
    if work == vanilla or vanilla in work.parents or work in vanilla.parents:
        sys.exit("--work must be outside the vanilla folder, and the vanilla folder outside --work")

    copy = work / "vanilla"
    modded = work / "modded"
    shutil.copytree(vanilla, copy)
    (work / "Documents").mkdir()

    sys.path.insert(0, str(patcher_dir))
    import tkinter as tk
    from tkinter import messagebox

    import vf1_patcher as patcher
    import vf1_patcher_gui as gui
    import vf1_sliders as sliders

    # Nothing outside <work>: the saves folder, the remembered settings, the usual install folders.
    patcher.documents_dir = lambda: work / "Documents"
    gui.local_settings_path = lambda base_dir=None: work / "local settings.json"
    gui.guess_game_dir = lambda: ""
    messagebox.askyesno = lambda *a, **k: True          # the Apply button's "Continue?"
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: print("ERROR shown:", a, file=sys.stderr)

    root = tk.Tk()
    root.withdraw()
    window = gui.VF1PatcherGUI(root)
    window._open_work_wait = lambda label: None
    ran = {}

    def run_now(label, func, *, args=None, dry_run=False):   # the Apply button's work, here and now
        ran["label"], ran["args"] = label, args
        func()
        ran["summary"] = getattr(args, "last_apply_summary", None)
    window._run_worker = run_now

    window.manifest_var.set(str(manifest))
    if not window.load_manifest_settings():
        sys.exit(f"the window could not load {manifest}")
    window.game_dir_var.set(str(copy))
    window.output_dir_var.set(str(modded))
    window.backup_dir_var.set(str(work / "backups"))
    window.log_path_var.set(str(work / "apply log.json"))

    window.select_owners_defaults()                     # the Owner's Defaults button

    def value(name):                                    # a Settings... window's value; an older patcher may lack it
        got = getattr(window, name, None)
        if got is None:
            return "(not in this patcher)"
        got = got() if callable(got) else got.get()
        return sorted(got) if isinstance(got, (set, frozenset)) else got
    chosen = {
        "patches": {sid: bool(var.get()) for sid, var in sorted(window.setting_vars.items())},
        "sliders": {s.ini_key: window.slider_values().get(s.key) for s in sliders.SLIDERS},
        "skin_tone_preferred": value("skin_tone_preference"),
        "skin_tone_random_inheritance": value("skin_tone_random"),
        "skin_tone_twins": value("skin_tone_twins"),
        "more_events_replace_percent": value("more_events_replace_percent"),
        "custom_events_natural": value("custom_natural_var"),
        "content_filters": value("content_filters"),
        "sharp_picture_style": value("sharp_picture_style_var"),
        "sharp_picture_strength": value("sharp_picture_strength"),
        "upscaling_fit": value("upscaling_fit"),         # the Upscaling tab's Picture size: off or stretch
        "check_logs_automatically": value("check_logs_var"),
    }
    window.start_apply(dry_run=False)                   # the Apply button
    if "summary" not in ran or not ran["summary"]:
        sys.exit("the apply did not run: see the messages above")
    root.destroy()

    ini_path = modded / patcher.PATCHER_FOLDER / patcher.SETTINGS_INI
    picture_ini = modded / patcher.PATCHER_FOLDER / getattr(patcher, "SHARP_PICTURE_INI", "Sharp Picture.ini")
    summary = ran["summary"]
    dump = {
        "patcher_dir": str(patcher_dir),
        "manifest": str(manifest),
        "manifest_sha256": sha256(manifest),
        "window_after_owners_defaults": chosen,
        "settings_ini_path": str(ini_path),
        "settings_ini": read_ini(ini_path),
        "sharp_picture_ini": read_ini(picture_ini) if picture_ini.is_file() else None,
        "apply_summary": {k: summary.get(k) for k in ("enabled_settings", "difficulty_sliders", "settings_ini",
                                                       "written_files", "removed_files", "mode")},
    }
    (work / "owners_defaults_dump.json").write_text(json.dumps(dump, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")

    lines = [f"Owner's Defaults through the GUI ({patcher_dir})", f"manifest {manifest} sha256 {dump['manifest_sha256']}",
             "", "== Patches (the window after Owner's Defaults)"]
    lines += [f"  {'ON ' if on else 'off'} {sid}" for sid, on in chosen["patches"].items()]
    lines += ["", "== Settings windows"]
    lines += [f"  slider {k} = {v}" for k, v in chosen["sliders"].items()]
    for key in ("skin_tone_preferred", "skin_tone_random_inheritance", "skin_tone_twins", "more_events_replace_percent",
                "custom_events_natural",
                "content_filters", "sharp_picture_style", "sharp_picture_strength", "upscaling_fit",
                "check_logs_automatically"):
        lines.append(f"  {key} = {chosen[key]}")
    lines += ["", f"== {ini_path}"]
    for section, keys in dump["settings_ini"].items():
        lines.append(f"[{section}]")
        lines += [f"{k}={v}" for k, v in keys.items()]
    lines += ["", f"== {picture_ini}"]
    if dump["sharp_picture_ini"] is None:
        lines.append("  (not written: Sharp Full Screen Picture is off)")
    for section, keys in (dump["sharp_picture_ini"] or {}).items():
        lines.append(f"[{section}]")
        lines += [f"{k}={v}" for k, v in keys.items()]
    lines += ["", "== Files the apply wrote"]
    lines += [f"  {f['file_path']}  {f['size']}  {f['sha256']}" for f in summary.get("written_files", [])]
    text = "\n".join(lines) + "\n"
    (work / "owners_defaults_dump.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
