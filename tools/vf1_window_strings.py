#!/usr/bin/env python3
"""Writes data/vf1_window_strings.json: every line of the patcher's own windows (patcher/vf1_window_text.py).

Read from the source, never run: each W("name", "English") and T("name", "English") call in the window modules
(vf1_window_text.WINDOW_MODULES), and each patch's name and description in patcher/manifest.json (the window shows
them with T("setting.<id>.label", ...) and T("setting.<id>.description", ...)). A line's English must be written out
there (a string, or strings joined with +); an f-string cannot be translated: write {name} and give T the value.

    python tools/vf1_window_strings.py           # write the file
    python tools/vf1_window_strings.py --check   # exit 1 if the file is not what the source gives (the tests run it)
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
import vf1_window_text as wt  # noqa: E402

OUT = ROOT / "data" / "vf1_window_strings.json"
MANIFEST = ROOT / "patcher" / "manifest.json"
CALLS = {"W", "T", "E", "tr"}     # tr(...): a function's `tr=T` parameter, given E for a log (vf1_window_text.E)
COMMENT = "Written by tools/vf1_window_strings.py from the patcher's window modules and manifest; do not edit."


class WindowTextError(ValueError):
    pass


def _english(node: ast.AST, where: str) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _english(node.left, where) + _english(node.right, where)
    if isinstance(node, ast.JoinedStr):
        raise WindowTextError(f"{where}: an f-string cannot be translated: write {{name}} in the English and give "
                              "T the value (T(..., name=value))")
    raise WindowTextError(f"{where}: the English must be written out (a string, or strings joined with +)")


def _call_name(node: ast.Call) -> str:
    f = node.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def _is_text_call(node: ast.Call) -> bool:
    """W(...), T(...), E(...), tr(...), or wt.T(...) / vf1_window_text.T(...)."""
    f = node.func
    if isinstance(f, ast.Name):
        return f.id in CALLS
    return (isinstance(f, ast.Attribute) and f.attr in CALLS and isinstance(f.value, ast.Name)
            and f.value.id in ("wt", "vf1_window_text", "window_text"))


def calls_in(source: str, file_name: str) -> list[tuple[str, str, str]]:
    """[(name, English, where)] of each W/T call with a name and an English (T(a_W_constant) is the W's line)."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not _is_text_call(node):
            continue
        where = f"patcher/{file_name}:{node.lineno}"
        if _call_name(node) == "W" and len(node.args) != 2:
            raise WindowTextError(f"{where}: W takes a name and its English")
        if len(node.args) < 2:
            continue
        name = node.args[0]
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
            raise WindowTextError(f"{where}: a line's name must be written out")
        out.append((name.value, _english(node.args[1], where), where))
    return out


def manifest_lines(manifest: dict) -> list[tuple[str, str, str]]:
    out = []
    for setting in manifest.get("settings", ()):
        sid = setting["id"]
        out.append((f"setting.{sid}.label", setting["label"], "patcher/manifest.json"))
        if setting.get("description"):
            out.append((f"setting.{sid}.description", setting["description"], "patcher/manifest.json"))
    return out


def collect(root: Path = ROOT) -> list[dict]:
    lines: list[tuple[str, str, str]] = []
    for path in sorted((root / "patcher").glob("*.py")):     # the window modules and the words they show from others
        if path.name != "vf1_window_text.py":
            lines += calls_in(path.read_text(encoding="utf-8-sig"), path.name)
    lines += manifest_lines(json.loads((root / "patcher" / "manifest.json").read_text(encoding="utf-8")))
    rows: dict[str, dict] = {}
    for name, english, where in lines:
        for part, part_english, _space in wt.part_names(name, english):
            try:
                wt.key_of(part, part_english)
            except ValueError as exc:
                raise WindowTextError(f"{where}: {part!r} cannot be a line's name") from exc
            if len(part_english.encode("utf-8")) > wt.MAX_ENGLISH:
                raise WindowTextError(f"{where}: a sentence of {name!r} is longer than {wt.MAX_ENGLISH} bytes")
            file_name = where.split(":", 1)[0]
            row = rows.get(part)
            if row is None:
                rows[part] = {"name": part, "english": part_english, "room": wt.room_of(part_english),
                              "where": [file_name]}
            elif row["english"] != part_english:
                raise WindowTextError(f"{where}: {part!r} is used with two different Englishes:\n  "
                                      f"{row['english']!r}\n  {part_english!r}")
            elif file_name not in row["where"]:
                row["where"].append(file_name)
    return [rows[k] for k in sorted(rows)]


# --------------------------------------------------------------------------- words that bypass T
# Where a window's words are handed to Tk: these keywords of any call (a widget, configure, a menu's add_command, a
# notebook's add, a message box's detail), a message box's title and message, and a window's title.
SINK_KEYWORDS = {"text", "title", "message", "label", "detail"}
MESSAGE_BOXES = {"showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askyesnocancel", "askquestion",
                 "askretrycancel"}
# A StringVar whose words a label shows (status lines and notes): `<name>.set(...)` where the name says so.
TEXT_VARS = re.compile(r"(^|_)(status|message|note|notes|text|title|summary|heading|caption|hint|label|words)"
                       r"(_var)?$")
# Calls whose result is already a window's translated words.
TRANSLATED = {"T", "tr", "setting_label", "setting_description"}
LETTER = re.compile(r"[A-Za-z]{2,}")
# A window module's constants in words that no window shows (file -> names): the log's own words (the logs stay in
# English, as the game's Family History does), file and folder names, web addresses, fonts and colors.
NOT_WINDOW_WORDS: dict[str, tuple[str, ...]] = {
    # the game's own words (its levels, careers, tips, trophies, actions: checked against the game by the parity
    # tests and shown as the game's data), the tests' own tables, and a style name
    "vf1_game_mechanics.py": ("UPGRADES_PAGES", "WEATHER_NAMES", "LEVELS", "_CAREERS", "RANDOM_TIPS", "_TROPHIES",
                              "_ACTIONS", "LINK_STYLE"),
    # file and folder names, the GitHub repository and client name, the languages (each in its own language), and
    # the confirmation the sharing test pins by name
    "vf1_translations.py": ("INI_NAME", "COPY_NAME", "SHARE_CONFIRMATION", "LANGUAGES"),
    "vf1_translations_github.py": ("OWNER_REPO", "USER_AGENT"),
    # the first line of the save's Number Names file (vf1numbers.dll's NN_HEADER)
    "vf1_number_names.py": ("SETTING_HEADER",),
    "vf1_my_pictures.py": ("PATCHER_FOLDER", "IMAGES", "LIBRARY_NAME", "EARLIER", "REMOVED", "RECORD_DIR"),
    # folder names, and the game's own collection names and captions (its data)
    "vf1_people_pictures.py": ("GAME_TITLE", "PATCHER_FOLDER", "ORIGINALS", "OUTFITS_KIND", "COLLECTIONS",
                               "ANIMATION_EXAMPLES"),
    # the font file's section and folder, the default face, the sample letters drawn in the game's font, and the
    # file dialog's patterns
    "vf1_unicode_font.py": ("SECTION", "FONT_FOLDER", "DEFAULT_FACE", "SAMPLE", "FONT_FILES"),
    # codes, folder and file names, and the English kept for the logs and records
    "vf1_log_tools.py": ("VERDICTS", "STATISTICS_HEADER", "NAME_LABELS", "BACKFILLED", "DEATH_NOTE", "REPAIRED",
                         "ROLES", "LOST_KIND", "LOST_WHAT", "LOST_NOTE",
                         "LOST_NOTE_ANSWERED"),
    "vf1_missing_joins.py": ("BACKFILLED", "BIRTH_NOTE", "ARRIVED_NOTE", "MARRIAGE_NOTE", "KINDS"),
    "vf1_save_backup.py": ("BACKUPS_FOLDER", "BACKUP_PREFIX", "GAME_NAME", "PATCHER_SAVE_FOLDER", "IN_PROGRESS",
                           "INCOMPLETE", "BEFORE_RESTORE", "BEFORE_RENAME", "BEFORE_SPEED_CHANGE", "BEFORE_COPY",
                           "BEFORE_MOVE", "BEFORE_LAST_NAMES",
                           "BEFORE_SKIN_TONES", "BEFORE_REPAIR", "BEFORE_SHORT_NAMES", "DELETING", "ENGINE_LOG", "PATCHER_SLOT_ROOT",
                           "SHARED", "RESTORED", "LONG_PATHS", "LONG_PATHS_INDEX", "NOTED_FRESH",
                           "OLD_NOTED_FRESH"),
    "vf1_copy_slot.py": ("NOT_COPIED", "REGENERATED", "REPLACED", "LOGS_ROOT", "EVENT_MAIL", "LAST_NAMES",
                         "ITEM_SLOTS", "TIME_SKIP", "DATA_FOLDERS"),
    "vf1_move_slot.py": ("REPLACED",),
    # the Save Folder companion's file and folder names (the game's and the patcher's, never translated)
    "vf1_save_folder.py": ("PATCHER_FILES_FOLDER", "COMPANION", "CHOICE_FILE", "LDW", "LOG_FILE", "SWITCH_LOG",
                           "BACKUPS"),
    "vf1_delete_slot.py": ("PICTURES",),
    "vf1_rename_family.py": ("LOGS_ROOT", "HISTORY_FOLDER"),
    "vf1_last_names.py": ("FOLDER", "HEADER", "OWNER_NAMES", "VV_NAMES", "LOGS_ONLY_SKIP", "PARENT_FIELDS"),
    # folder names, and the game's own first names (names are never translated)
    "vf1_custom_stuff.py": ("LIBRARY_DIR", "PATCHER_FILES", "GAME_SUBFOLDER", "GAME_NAME", "STOCK_MALE", "STOCK_FEMALE"),
    "vf1_retro_renames.py": ("RENAMED_LABEL", "RENAMED", "BACKFILLED", "SAME"),
    # the report's file and folder names, the game's name and the record kinds it reads (the report stays English, as
    # the logs do), and the Virtual Villagers patcher's answer that keeps a question asked
    "vf1_reconcile.py": ("GAME_TITLE", "REPORT_FOLDER", "REPORT_NAME", "DECISION_KIND", "DEPARTURES", "LIFE",
                         "DONT_KNOW"),
    # the answers file's folder and name, the Virtual Villagers patcher's kinds they are kept under, the end of the
    # answer carried out (matched against the English answer kept) and the Family History records' words (the logs
    # stay English)
    "vf1_answered_questions.py": ("KIND", "FOLDER", "NAME", "GIVE_BACK", "GIVE_BACK_HOW", "GIVE_BACK_LOGS_HOW",
                                  "GIVE_BACK_PARENTS_HOW", "ALIAS_KIND", "ANSWERS_CHECKED", "ANSWERS_HOW"),
    "vf1_revive_backfill.py": ("FOLDER", "FIELDS", "ROLE_WORDS"),
    # the game folder's files Picture Studio copies for its Everything tab
    "vf1_picture_maker.py": ("EVERYTHING_ROOT_FILES",),
    # the Text tab's kinds of letter (vf1_game_fonts.Glyph.kind) its legend keys on, and the manifest ids of the
    # Unicode settings its name-fit line reads
    "vf1_game_text.py": ("LEGEND", "UNICODE_SETTINGS"),
    "vf1_tree_last_names.py": ("ROOTS", "WHO"),
    # the game's own words, quoted as the game shows them
    "vf1_game_mechanics_family.py": ("WANTS_KIDS", "FATHER_STAND_IN"),
    # a clipboard marker and a font name
    "vf1_tree_editor_tools.py": ("CLIP_MARK", "TOOL_FONT_FAMILY"),
    # widget class names and font families
    "vf1_family_tree_window.py": ("TIP_CLASSES", "TEXT_FORMATS"),
    # folder and file names, the game's own words and the roman numerals
    "vf1_family_tree.py": ("TREES", "TREE_FORMAT", "TONED_FOLDER_NAME", "ADOPTED_HOWS"),
    "vf1_genealogy.py": ("GAME_TITLE", "PATCHER_FOLDER", "CHILDREN_KIND", "REVIVE_KIND", "SKIN_KIND", "EVENT_MAIL_KIND",
                         "TIME_SKIP_KIND",
                         "NATURAL_BIRTH_FATHER", "LITTLE_VISITOR", "ROMAN"),
    # a style name, the patches' ids and the English marker the warning line starts with (tests check it)
    "vf1_patcher_gui.py": ("PATCH_ROW_BUTTON_STYLE", "SKIN_TONES_ID", "SHARP_PICTURE_ID", "MORE_EVENTS_ID",
                           "SETTINGS_WARNING_PREFIX", "EVENT_PICK_WARNING_ROWS"),
    # Family History record words, folder, file and ini section names, a patch id, the event file's keywords, and
    # the note written into the game's own event text
    "vf1_game_speed.py": ("SPEED_CHANGED",),
    "vf1_skin_tones.py": ("LOG_WORD", "FOLDER"),
    "vf1_sliders.py": ("SECTION", "NEVER_FAILS_ID"),
    # (and the problem a newer Version: gets: English, as every problem the file's check writes)
    "vf1_custom_events.py": ("FOLDER_NAME", "COMPILED_NAME", "FILTERS_SECTION", "FORMAT_LINE", "FORMAT_LINE_2",
                             "FORMAT_LINE_3", "NOTE_PREFIX", "KEYWORDS", "KINDS", "HEADER_KEYWORDS_3",
                             "EFFECT_KEYWORDS_3", "NEWER_VERSION"),
    # the game's name, file and folder names, and a new page's text and a new button's words (written into the
    # event's file, as the player's own text)
    "vf1_custom_event_library.py": ("GAME_NAME", "EXAMPLE_NAME", "NEW_TEXT", "NEW_BUTTON", "BACKUP_FOLDER",
                                    "LOG_FOLDER", "LOG_NAME"),
}
# Shown words not yet in the lookup, on purpose (file -> constants and functions): none now. Every window line must
# be in it.
LATER: dict[str, tuple[str, ...]] = {}


def _target(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _english_bits(node: ast.AST):
    """Each piece of written-out English in a value handed to a window, that did not pass through T."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if LETTER.search(node.value):
            yield node
    elif isinstance(node, ast.JoinedStr):
        for value in node.values:
            if isinstance(value, ast.Constant):
                yield from _english_bits(value)
            elif isinstance(value, ast.FormattedValue):
                yield from _english_bits(value.value)
    elif isinstance(node, ast.BinOp):
        yield from _english_bits(node.left)
        yield from _english_bits(node.right)
    elif isinstance(node, ast.IfExp):
        yield from _english_bits(node.body)
        yield from _english_bits(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for value in node.values:
            yield from _english_bits(value)
    elif isinstance(node, ast.Call):
        name = _call_name(node)
        if name in TRANSLATED:
            return
        if name in ("join", "format") and isinstance(node.func, ast.Attribute):
            yield from _english_bits(node.func.value)
            for arg in node.args:
                yield from _english_bits(arg)
    elif isinstance(node, (ast.List, ast.Tuple)):
        for value in node.elts:
            yield from _english_bits(value)


def bypasses_in(source: str, file_name: str) -> list[str]:
    """Each place in a window module that hands a window English that does not pass through T."""
    found = []

    def report(sink: str, node: ast.AST) -> None:
        for bit in _english_bits(node):
            found.append(f"patcher/{file_name}:{bit.lineno}: {sink}: {ast.unparse(bit)[:70]}")

    tree = ast.parse(source)
    skip = NOT_WINDOW_WORDS.get(file_name, ()) + LATER.get(file_name, ())
    # a module's own constant in words (a sentence, or a name of a window or a button): declared with W
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [t.id for t in targets if isinstance(t, ast.Name)]
            if names and all(n.isupper() for n in names) and node.value is not None \
                    and not any(n in skip for n in names):
                for bit in _english_bits(node.value):
                    if " " in bit.value.strip() or bit.value[:1].isupper():
                        found.append(f"patcher/{file_name}:{bit.lineno}: {names[0]} =: {ast.unparse(bit)[:70]}")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        if _is_text_call(node):
            continue
        for keyword in node.keywords:
            if keyword.arg in SINK_KEYWORDS:
                report(f"{keyword.arg}=", keyword.value)
        if name in MESSAGE_BOXES:
            for arg in node.args[:2]:
                report(name, arg)
        elif name == "title" and isinstance(node.func, ast.Attribute) and len(node.args) == 1:
            report("title()", node.args[0])
        elif name == "set" and isinstance(node.func, ast.Attribute) and TEXT_VARS.search(_target(node.func.value)) \
                and len(node.args) == 1:
            report(f"{_target(node.func.value)}.set", node.args[0])
    later = [(f.lineno, f.end_lineno) for f in ast.walk(tree)
             if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name in LATER.get(file_name, ())]
    return [line for line in found if not any(a <= int(line.split(":")[1]) <= b for a, b in later)]


def bypasses(root: Path = ROOT) -> list[str]:
    out = []
    for name in wt.WINDOW_MODULES:
        out += bypasses_in((root / "patcher" / name).read_text(encoding="utf-8-sig"), name)
    return out


def render(rows: list[dict]) -> str:
    return json.dumps({"comment": COMMENT, "strings": rows}, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the file is out of date")
    parser.add_argument("--bypass", action="store_true",
                        help="list the words handed to a window without T (exit 1 if there are any)")
    args = parser.parse_args(argv)
    if args.bypass:
        found = bypasses()
        print("\n".join(found) or "none")
        return 1 if found else 0
    text = render(collect())
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print(f"{OUT.relative_to(ROOT)} is out of date: run python tools/vf1_window_strings.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(json.loads(text)['strings'])} lines written to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
