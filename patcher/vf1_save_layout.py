"""One folder per save, under short names, so no path is too long for Windows: where each file
the patcher keeps in the save folder is. docs/per-save-folders.md is the inventory, the
table of names and the rules; native/common/save_route.h is the DLLs' twin, and both always pick the same file.

    the short layout   <save folder>\\Patcher\\Save <S>\\<Kind>.dat ("<Kind> <n>.dat" for its older copies)
    the save's own     <save folder>\\Virtual Families 1 Patcher\\Save <S>\\...
    the older layout   <save folder>\\Virtual Families 1 Patcher Data\\<Kind>\\Virtual Families<n>.ldw.dat

A file is known everywhere by its LONG name (its place in one of the two long layouts: `key`), and `route` says where
it is now. `short` and `key` translate one into the other, by names only.

NOTHING IS MOVED HERE, and nothing here makes a folder or writes a file. The short layout is used in a save folder only
once it has a "Patcher" folder, which only the patcher's own move makes (vf1_short_names.move, after it has seen that
every installed copy's DLLs know the short names); until then every answer is what it always was. The answer is decided
only by what is already there, never by a clock or a guess, so a writer and every reader always agree. A writer that
wrote a file the router sent to a longer place because of a link says so in one log line (log_written, on LOG)."""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

import vf1_long_paths as lp

DATA = "Virtual Families 1 Patcher Data"      # the older layout: one folder for every save
SAVES = "Virtual Families 1 Patcher"          # the save's own folder: SAVES\Save <S>
SAVE_DATA = "Data"
SHORT = "Patcher"                             # the short layout: SHORT\Save <S> (its folder there: it is in use)
SAVE_NAME = "Virtual Families"                # a save file is SAVE_NAME<n>.ldw
# The kinds that move, as the DLLs name their folders, and the extension of their files.
KINDS = {
    "Children": ".dat",          # vf1kids.cpp SidecarPath
    "Revive": ".dat",            # vf1revive.cpp SidecarPath
    "Skin Tones": ".dat",        # vf1skin.cpp SidecarPath
    "Outfits": ".dat",           # vf1fun outfits.inc OutfitPaths
    "Item Slots": ".dat",        # vf1slots.cpp Paths
    "Event Mail": ".dat",        # vf1fun event_mail.inc EvMailPaths
    "Time Skip": ".dat",         # vf1fun time_skip.inc TimeSkipPaths
    "Last Names": ".dat",        # vf1last.cpp LastNamesPath
    "Names": ".txt",             # vf1text names.inc NamesPath
}
# What the DLLs keep in the older layout that has no place in "Save <S>\Data" (it does have a short name): Slot <S>.ini
# (vf1fun features.inc SidecarPath) and every save's written Custom Events (vf1fun custom_events.inc CeWrittenPath).
NEVER_MOVED = ("Slot <S>.ini", "Custom Events")
MAX_PATH = 260                   # the games' path limit: a new place that would not fit is never used
HELPER_ROOM = 32                 # the longest helper name a writer adds (".unreadable-<k>.dat", ".tmp")
# The writers' log line (log_written): the patcher's Run Log shows LOG's lines; without it they go to stderr.
LOG = logging.getLogger("vf1_save_layout")
LINK_WRITTEN = ("A link (a junction or a symbolic link) was found at {link}, so {file} was written in the older place, "
                "{older}, instead.")

_KIND_NAMES = {kind.casefold(): kind for kind in KINDS}
_SAVE_FILE = re.compile(r"^(Virtual Families(\d+)\.ldw)(.*)$", re.IGNORECASE)
_SET_ASIDE = re.compile(r"^\.unreadable-\d+\.dat$", re.IGNORECASE)

# ---------------------------------------------------------------- the short names (docs/per-save-folders.md, the table)
# (the long name below "SAVES\Save <S>", the short one below "SHORT\Save <S>", what may follow both). "#" is the
# save's number. native/common/save_route.h vf1_route_names holds the DLLs' own rows of it, in the same words.
_DOT = r"\.[^\\/]*"
SLOT_NAMES = (
    ("Logs\\Family History\\Family History ", "Logs\\History ", r"\d+\.[^\\/]*"),
    ("Daily Changes\\Daily Changes", "Daily Changes", _DOT),
    ("Statistics\\Family Statistics", "Statistics", r"\.(?!previous-)[^\\/]*"),
    ("Data\\Original Looks\\Original Looks - Save #", "Original Looks", _DOT),
    ("Data\\Gender Presentation\\Gender Presentation - Save #", "Gender", _DOT),
    ("Data\\Head Look\\Head Look - Save #", "Head Look", _DOT),
    ("Data\\Custom Likes\\Custom Likes - Save #", "Custom Likes", _DOT),
    ("Data\\Sex Changes\\Sex Changes - Save #", "Sex Changes", _DOT),
    ("Data\\Number Names\\Virtual Families 1 Number Names - Save #", "Number Names", _DOT),
    # an earlier family's statistics (vf1stats sets them aside beside the file, under the name its layout has)
    ("Statistics\\Family Statistics.previous-family-", "Statistics.previous-", r"[^\\/]*"),
    # the patcher's own files (no DLL reads or writes them)
    ("Logs\\Family Roster\\Family Roster", "Logs\\Roster", r"(?: \d+)?\.[^\\/]*"),
    ("Logs\\Reconciliation\\Virtual Families 1 Reconciliation - Save #", "Logs\\Reconciliation", _DOT),
    ("Data\\Log Checks\\Virtual Families 1 Log Decisions - Save #", "Log Decisions", _DOT),
    ("Data\\Family Tree\\Virtual Families 1 Family Tree Edits - Save #", "Tree Edits", _DOT),
    ("Data\\Family Tree\\Virtual Families 1 Family Tree - Save #", "Family Tree", _DOT),
    ("Family Tree\\Virtual Families 1 Family Tree - Save #", "Family Tree\\Tree", r"(?: - Page \d+)?\.[^\\/]*"),
    ("Data\\Family Tree\\Pictures\\", "Pictures\\", r".+"),
    ("Data\\Family Tree\\", "Exports\\", r".+"),
)
NATIVE_SLOT_NAMES = 9                         # the first rows: the ones the DLLs' router holds too
# The Family Tree Maker's files of an earlier family: the long name's words, and the short ones.
_EARLIER_LONG = re.compile(r"^Data\\Family Tree\\Virtual Families 1 Family Tree(?P<edits> Edits)? - Save (?P<slot>\d) "
                           r"\(earlier family, kept (?P<when>\d{4}-\d\d-\d\d \d\d-\d\d-\d\d)\)(?P<end>\.\w+)$",
                           re.IGNORECASE)
_EARLIER_SHORT = re.compile(r"^Old (?P<what>Tree|Edits) (?P<when>\d{4}-\d\d-\d\d \d\d-\d\d-\d\d)(?P<end>\.\w+)$",
                            re.IGNORECASE)
# The same for the older layout's files that are not one of KINDS: (the long name below DATA, the short one below SHORT).
_SETTINGS_LONG = re.compile(r"^Slot (?P<slot>[1-5])(?P<rest>(?: [^\\/]*)?\.[^\\/]*)$", re.IGNORECASE)
_SETTINGS_SHORT = re.compile(r"^Save (?P<slot>[1-5])\\Settings(?P<rest>(?: [^\\/]*)?\.[^\\/]*)$", re.IGNORECASE)
DATA_NAMES = (
    ("Custom Events\\Written Events", "Events\\Written", _DOT),
    ("Written Custom Events", "Events\\Older", _DOT),
    ("Custom Events\\", "Events\\", r".+"),
)
_BACKFILL_LONG = re.compile(r"^Revive\\Before Backfill (?P<when>[^\\/]+)\\Virtual Families(?P<n>\d+)\.ldw(?P<rest>\..*)$",
                            re.IGNORECASE)
_BACKFILL_SHORT = re.compile(r"^Backfill (?P<when>[^\\/]+)\\Revive (?P<n>\d+)(?P<rest>\..*)$", re.IGNORECASE)
_KIND_SHORT = re.compile(r"^Save (?P<slot>[1-5])\\(?P<kind>" + "|".join(re.escape(k) for k in KINDS)
                         + r")(?: (?P<n>\d+))?(?P<rest>\.[^\\/]*)$", re.IGNORECASE)
OTHER_DATA, OTHER_SAVES = "Other", "Other Saves"      # below SHORT: a file of neither table, under its own name


def _slot(number: int) -> int | None:
    """The slot of save file number `number` (S, S + 20, S + 40; vf1_save.slot_of_save_number), or None."""
    for base in (0, 20, 40):
        if 1 <= number - base <= 5:
            return number - base
    return None


def _unit_name(name: str, extension: str) -> str | None:
    """The name of the file `name` belongs to (itself, or the file a helper file is beside), or None when `name` is
    not one save's file of a kind with this extension (an earlier family's included)."""
    found = _SAVE_FILE.match(name)
    if not found or _slot(int(found.group(2))) is None:
        return None
    stem, rest = found.group(1), found.group(3)
    if rest.casefold() == extension or rest.casefold().startswith(extension + "."):
        return stem + rest[:len(extension)]
    if extension == ".dat" and _SET_ASIDE.match(rest):
        return stem + ".dat"
    return None


def _rows(rows, slot: int | None, text: str, forward: bool) -> str | None:
    """`text` (below its top folder) by the first of `rows` it fits, the other way's name; None when none does."""
    for long, short_, rest in rows:
        if slot is not None:
            long = long.replace("#", str(slot))
        source, target = (long, short_) if forward else (short_, long)
        if text.casefold().startswith(source.casefold()) and re.fullmatch(rest, text[len(source):], re.IGNORECASE):
            return target + text[len(source):]
    return None


def _short_text(relative: Path) -> str | None:
    parts = relative.parts
    if len(parts) < 2:
        return None
    top, inner = parts[0].casefold(), "\\".join(parts[1:])
    if top == DATA.casefold():
        kind = _KIND_NAMES.get(parts[1].casefold())
        found = _SAVE_FILE.match(parts[-1]) if kind is not None and len(parts) == 3 else None
        if found and found.group(3).startswith(".") and (slot := _slot(int(found.group(2)))) is not None:
            number = int(found.group(2))
            return f"Save {slot}\\{kind}{'' if number == slot else f' {number}'}{found.group(3)}"
        if found := _SETTINGS_LONG.match(inner):
            return f"Save {found['slot']}\\Settings{found['rest']}"
        if found := _BACKFILL_LONG.match(inner):
            return f"Backfill {found['when']}\\Revive {int(found['n'])}{found['rest']}"
        return _rows(DATA_NAMES, None, inner, True) or f"{OTHER_DATA}\\{inner}"
    if top == SAVES.casefold():
        save = re.fullmatch(r"Save ([1-5])", parts[1], re.IGNORECASE)
        if save is None or len(parts) < 3:
            return f"{OTHER_SAVES}\\{inner}"
        slot, below = int(save.group(1)), "\\".join(parts[2:])
        if len(parts) == 5 and parts[2].casefold() == SAVE_DATA.casefold() and parts[3].casefold() in _KIND_NAMES:
            found = _SAVE_FILE.match(parts[4])
            if found and _slot(int(found.group(2))) == slot:      # a sidecar in the save's own folder
                return _short_text(Path(DATA, parts[3], parts[4]))
        if (found := _EARLIER_LONG.match(below)) and int(found["slot"]) == slot:
            return f"Save {slot}\\Old {'Edits' if found['edits'] else 'Tree'} {found['when']}{found['end']}"
        return f"Save {slot}\\{_rows(SLOT_NAMES, slot, below, True) or below}"
    return None


def key(relative: str | os.PathLike[str]) -> Path:
    """The LONG name (its place in the older layout, or in the save's own folder) of a save-folder-relative path in the
    short layout; any other path as it is. Names only: what the tools compare, renumber and ask the owner of."""
    relative = Path(relative)
    parts = relative.parts
    if len(parts) < 3 or parts[0].casefold() != SHORT.casefold():
        return relative
    inner = "\\".join(parts[1:])
    if found := _KIND_SHORT.match(inner):
        slot, number = int(found["slot"]), int(found["n"] or found["slot"])
        kind = _KIND_NAMES[found["kind"].casefold()]
        if _slot(number) == slot:
            return Path(DATA, kind, f"{SAVE_NAME}{number}.ldw{found['rest']}")
    if found := _SETTINGS_SHORT.match(inner):
        return Path(DATA, f"Slot {found['slot']}{found['rest']}")
    if found := _BACKFILL_SHORT.match(inner):
        return Path(DATA, "Revive", f"Before Backfill {found['when']}", f"{SAVE_NAME}{found['n']}.ldw{found['rest']}")
    save = re.fullmatch(r"Save ([1-5])", parts[1], re.IGNORECASE)
    if save is not None:
        slot, below = int(save.group(1)), "\\".join(parts[2:])
        if found := _EARLIER_SHORT.match(below):
            long = ("Data\\Family Tree\\Virtual Families 1 Family Tree"
                    f"{' Edits' if found['what'].casefold() == 'edits' else ''} - Save {slot} "
                    f"(earlier family, kept {found['when']}){found['end']}")
        else:
            long = _rows(SLOT_NAMES, slot, below, False) or below
        return Path(SAVES, f"Save {slot}", *long.split("\\"))
    if parts[1].casefold() == OTHER_DATA.casefold():
        return Path(DATA, *parts[2:])
    if parts[1].casefold() == OTHER_SAVES.casefold():
        return Path(SAVES, *parts[2:])
    long = _rows(DATA_NAMES, None, inner, False)
    return Path(DATA, *long.split("\\")) if long is not None else relative


def short(relative: str | os.PathLike[str]) -> Path | None:
    """The short layout's place of a save-folder-relative path in either long layout (one already there: itself), or
    None: a file that is not the patcher's (the game's own, the Backups folder), or one whose short name would stand
    for another file's (it then stays where it is). Names only."""
    relative = Path(relative)
    if relative.parts and relative.parts[0].casefold() == SHORT.casefold():
        return relative
    text = _short_text(relative)
    if text is None:
        return None
    out = Path(SHORT, *text.split("\\"))
    back, own = key(out), data_kind(relative)
    if own is not None and not is_older_layout(relative):
        relative = Path(DATA, own, relative.name)       # a sidecar in the save's own folder: known by its older place
    return out if str(back).casefold() == str(relative).casefold() else None


def is_short(relative: str | os.PathLike[str]) -> bool:
    """Whether a save-folder-relative path is in the short layout's folder (or is that folder). Names only."""
    parts = Path(relative).parts
    return bool(parts) and parts[0].casefold() == SHORT.casefold()


def in_use(folder: str | os.PathLike[str]) -> bool:
    """Whether save folder `folder` uses the short layout: its "Patcher" folder is there (the patcher's move made it),
    and is no link."""
    top = Path(folder) / SHORT
    return _there(top) is not False and not lp.is_link(top) and not _is_file(top)


def renamed(relative: str | os.PathLike[str], change) -> Path:
    """`change(its long name)` in the layout save-folder-relative `relative` is in: what a tool that renumbers a slot's
    files uses, so its rules are the long names' only."""
    out = change(key(relative))
    return (short(out) or out) if is_short(relative) else out


def layout_place(folder: str | os.PathLike[str], relative: str | os.PathLike[str]) -> Path:
    """The save-folder-relative place a file known by `relative` (in any layout) has in the layout save folder `folder`
    uses now: its short name, or its long one. What a tool that carries files from elsewhere (a backup, another slot)
    writes, so nothing is left in a layout the DLLs there do not read. The game's own files: as they are."""
    long = key(relative)
    return (short(long) or long) if in_use(folder) else long


def per_save_place(old_path: str | os.PathLike[str]) -> Path | None:
    """The place in its save's own folder of a file of the older layout, or None when it does not move (see above).
    Names only; nothing is looked at."""
    old = Path(old_path)
    parts = old.parts
    if len(parts) < 4 or parts[-3].casefold() != DATA.casefold():
        return None
    kind = _KIND_NAMES.get(parts[-2].casefold())
    if kind is None or _unit_name(parts[-1], KINDS[kind]) is None:
        return None
    slot = _slot(int(_SAVE_FILE.match(parts[-1]).group(2)))
    return old.parents[2] / SAVES / f"Save {slot}" / SAVE_DATA / kind / parts[-1]


def _there(path: Path) -> bool | None:
    """True a file or folder, False certainly absent, None there but not examinable (counted as there)."""
    try:
        os.stat(lp.long_path(path))
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None


def _written(path: Path) -> int:
    try:
        return os.stat(lp.long_path(path)).st_mtime_ns
    except OSError:
        return -1


def _is_file(path: Path) -> bool:
    return lp.long_path(path).is_file()


def _ansi_length(text: str) -> int:
    """`text`'s length in bytes in the ANSI code page, the DLLs' paths (a letter it lacks counts one)."""
    try:
        return len(text.encode("mbcs", "replace"))
    except LookupError:          # not Windows: no ANSI code page
        return len(text)


def _fits(path: str | os.PathLike[str]) -> bool:
    """Whether a DLL can use `path` and its helper files: its length (the longer of its UTF-16 units and its ANSI
    bytes) plus the helper names' room is below MAX_PATH. The native router counts the same way."""
    text = str(lp.plain_path(path))
    units = sum(2 if ord(c) > 0xFFFF else 1 for c in text)
    return max(units, _ansi_length(text)) + HELPER_ROOM < MAX_PATH


def link_in_the_way(path: str | os.PathLike[str]) -> Path | None:
    """The first link (a junction or a symbolic link: vf1_long_paths.is_link) on the way from the save folder down to
    `path`, a place in the short layout (SHORT\\...), the save's own folder (SAVES\\Save <S>\\...) or the older layout's
    (DATA\\...), `path` itself included; None when there is none, or `path` is in neither. A file there would be read from, or written into, the
    place the link names, outside the save folder: the router uses the older place instead (route), a writer that
    asked route writes there and logs it (log_written), and a writer that builds such a path by hand refuses it."""
    parts = Path(path).parts
    for k in range(len(parts) - 1, -1, -1):
        if parts[k].casefold() in (SAVES.casefold(), DATA.casefold(), SHORT.casefold()):
            current = Path(*parts[:k]) if k else Path()
            for part in parts[k:]:
                current = current / part
                if lp.is_link(current):
                    return current
            return None
    return None


def _link_at(new: Path, new_unit: Path) -> Path | None:
    """The first link on the way to the save's own place of a file (`new_unit`) or of its helper file (`new`, its
    own name: a helper that is itself a link would be written through even when its file is ordinary)."""
    link = link_in_the_way(new_unit)
    return link if link is not None or new == new_unit else link_in_the_way(new)


def _long_route(old: Path) -> Path:
    """The two long layouts' answer for a file of the older layout (docs/per-save-folders.md section 5, rules 1-5):
    a save's own place that does not fit MAX_PATH, or that a link is on the way to (link_in_the_way), is never used; only
    one place has the file: that one; both: the one written last (a tie: the save's own); neither: the save's own once
    its folder of that kind exists, else the older one. A helper file goes where its file goes: the length checked is
    the file's own (HELPER_ROOM is the helper names' room); but a helper's own place that is a link is never used
    either (_link_at). Any other file: its own path."""
    new = per_save_place(old)
    if new is None:
        return old
    kind = KINDS[_KIND_NAMES[new.parent.name.casefold()]]
    unit = _unit_name(old.name, kind)
    old_unit, new_unit = old.with_name(unit), new.with_name(unit)
    if not _fits(new_unit) or _link_at(new, new_unit) is not None:
        return old
    old_there, new_there = _there(old_unit), _there(new_unit)
    if old_there is False and new_there is False:
        return new if lp.long_path(new.parent).is_dir() else old
    if old_there is False:
        return new
    if new_there is False:
        return old
    if _is_file(old_unit) and _is_file(new_unit) and _written(old_unit) > _written(new_unit):
        return old
    return new


def _split(path: Path) -> tuple[Path, Path] | None:
    """(the save folder, the path below it) of a path in one of the two long layouts, or None."""
    parts = path.parts
    for k in range(len(parts) - 2, -1, -1):
        if parts[k].casefold() in (SAVES.casefold(), DATA.casefold()):
            return (Path(*parts[:k]) if k else Path()), Path(*parts[k:])
    return None


def _unit_of(name: str, relative: Path) -> str:
    """The name of the file `name` belongs to: itself, or the file a helper file (".tmp", a sidecar's ".new",
    ".unreadable-<k>.dat") is beside."""
    kind = data_kind(relative)
    if kind is not None:
        return _unit_name(name, KINDS[kind]) or name
    return name[:-4] if name.casefold().endswith(".tmp") else name


def _short_place(old: Path) -> tuple[Path, Path, Path] | None:
    """(the save folder, the short place of the file `old` belongs to, the short place of `old` itself): None when it
    has none or the save folder does not use the short layout."""
    found = _split(old)
    if found is None or not in_use(found[0]):
        return None
    folder, relative = found
    unit = short(relative.with_name(_unit_of(relative.name, relative)))
    own = short(relative)
    return None if unit is None or own is None else (folder, folder / unit, folder / own)


def route(old_path: str | os.PathLike[str]) -> Path:
    """The one place to read AND write a file known by its long path (docs/per-save-folders.md section 5): the short
    layout's once the save folder uses it (in_use) and no link is on the way there, unless only a longer place has the
    file, or a longer place's was written last (a tie: the short one); else what the long layouts answer (_long_route).
    A helper file goes where its file goes, but never to a place of its own that is a link."""
    old = Path(old_path)
    long = _long_route(old)
    places_ = _short_place(old)
    if places_ is None:
        return long
    folder, unit, own = places_
    if link_in_the_way(unit) is not None:
        return long
    long_unit = long.with_name(_unit_of(long.name, long.relative_to(folder)))
    long_there, short_there = _there(long_unit), _there(unit)
    if short_there is False and long_there is not False:
        return long
    if short_there is not False and _is_file(unit) and _is_file(long_unit) and _written(long_unit) > _written(unit):
        return long
    return old if own != unit and link_in_the_way(own) is not None else own


def log_written(path: str | os.PathLike[str]) -> str | None:
    """Called by a writer right after it wrote `path`, a place route gave it. When that is a longer place of a file
    because a link is on the way to its short place, or to its save's own place (link_in_the_way: route never uses such
    a place, so nothing went through the link), one line says so, its paths relative to the save folder (LINK_WRITTEN),
    logged on LOG as a warning; it is returned. None, and nothing logged, for any other path. Looks at links only (and,
    for a helper file, at where its file is)."""
    old = Path(path)
    link = None
    places_ = _short_place(old)
    if places_ is not None:
        folder, unit, own = places_
        link = link_in_the_way(unit)
        if link is None and own != unit and route(old.with_name(_unit_of(old.name, old.relative_to(folder)))) == unit:
            link = link_in_the_way(own)
    new = per_save_place(old)
    if link is None and new is not None:
        link = _link_at(new, new.with_name(_unit_name(old.name, KINDS[_KIND_NAMES[new.parent.name.casefold()]])))
    if link is None:
        return None
    save = _split(old)[0]
    line = LINK_WRITTEN.format(link=link.relative_to(save), file=old.name, older=old.parent.relative_to(save))
    LOG.warning(line)
    return line


def both_places(old_path: str | os.PathLike[str]) -> list[Path]:
    """Every place a file known by its long path is: the older one first, then the save's own, then the short one; none
    when it is nowhere. A place that a link is on the way to (link_in_the_way) is in no save's folder: it is left out
    (the path given is always looked at)."""
    old = Path(old_path)
    found = _split(old)
    others = [per_save_place(old), found and (name := short(found[1])) and found[0] / name]
    return [p for p in (old, *(p for p in others if p and link_in_the_way(p) is None)) if _there(p) is not False]


# ---------------------------------------------------------------- what the readers and writers ask
# No other module names the older layout's folder (tests/test_save_layout.py's source scan): each builds its paths
# here, so every reader and writer finds a file where the router says it is.

def long_folders() -> tuple[str, str]:
    """The two longer layouts' folders in a save folder (names only)."""
    return DATA, SAVES


def older_place(folder: str | os.PathLike[str], kind: str, name: str = "") -> Path:
    """`<folder>\\DATA\\<kind>\\<name>`, the older layout's path (names only): for a file that never moves (Slot <S>.ini
    with kind "", Custom Events, an earlier family's file, the Revive backfill's copies) and as a name to compare
    with or a key inside a backup. A file that moves is read and written at `place`."""
    path = Path(folder) / DATA
    if kind:
        path = path / kind
    return path / name if name else path


def place(folder: str | os.PathLike[str], kind: str, name: str,
          stored: dict[Path, Path] | None = None, live: str | os.PathLike[str] | None = None) -> Path:
    """The one place to read and write save file `name`'s file of `kind` in save folder `folder` (route). `stored`
    (given for a backup only, even when empty): where the backup keeps a file that is not at its own place (see
    `places`). In a backup the file is used where it is: among the places that hold it, the one written last as route
    chooses it (a tie: the shortest layout's), whatever the length of the backup's own path for it. `live`: the save
    folder the backup belongs to, whose MAX_PATH rule route keeps: when the older place holds the file and the save's own
    place in `live` does not fit (_fits), the DLLs never read that one, whichever was written last."""
    if stored is not None:
        found = places(folder, kind, name, stored)
        if live is not None and not _live_fits(live, kind, name):
            own = _at(folder, relative_places(kind, name)[1], stored)
            if own in found and own != found[0]:
                found.remove(own)
        if found:
            return _last_written(found)
        return older_place(folder, kind, name)
    return route(older_place(folder, kind, name))


def _last_written(found: list[Path]) -> Path:
    """Of a file's places (the older layout's first) the one route reads: the last written, a tie the later layout's."""
    best = found[0]
    for path in found[1:]:
        if not (_is_file(best) and _is_file(path) and _written(best) > _written(path)):
            best = path
    return best


def copy_rank(folder: str | os.PathLike[str], relative: Path, stored: str | os.PathLike[str]) -> tuple[int, int]:
    """Orders the copies of one file kept in several layouts as the router chooses between them in save folder `folder`
    (the greatest is the one that is read): the one written last, a tie the later layout's, and never a save's own place
    the length rule leaves unread (_live_fits). `relative`: the copy's place; `stored`: the file that has it."""
    kind = data_kind(relative)
    if kind is not None and not is_short(relative) and not is_older_layout(relative) \
            and not _live_fits(folder, kind, relative.name):
        return -1, 0
    return _written(Path(stored)), 2 if is_short(relative) else 0 if is_older_layout(relative) else 1


def _at(folder: str | os.PathLike[str], relative: Path, stored: dict[Path, Path] | None) -> Path:
    return (stored or {}).get(relative, Path(folder) / relative)


def slot_place(folder: str | os.PathLike[str], slot: int, *parts: str, stored: dict[Path, Path] | None = None) -> Path:
    """The one place to read and write slot `slot`'s file SAVES\\Save <slot>\\<parts>, by its long name (route). `stored`:
    in a backup, as `place`: the file where the backup has it, the last written of its places."""
    relative = Path(SAVES, f"Save {slot}", *parts)
    if stored is None:
        return route(Path(folder) / relative)
    found = [p for r in (relative, short(relative)) if r is not None
             for p in [_at(folder, r, stored)] if _there(p) is not False]
    return _last_written(found) if found else Path(folder) / relative


def now_at(path: str | os.PathLike[str]) -> Path:
    """Where a file the patcher keeps, named by its whole path (a picture a tree file names), is now: `path` itself
    while it is there, else the place it was moved to, or `path` when it is nowhere."""
    path = Path(path)
    if _there(path) is not False:
        return path
    parts = path.parts
    for k in range(len(parts) - 2, 0, -1):
        if parts[k].casefold() in (SAVES.casefold(), DATA.casefold(), SHORT.casefold()):
            folder, long = Path(*parts[:k]), key(Path(*parts[k:]))
            for relative in (short(long), long):
                if relative is not None and link_in_the_way(folder / relative) is None and _is_file(folder / relative):
                    return folder / relative
    return path


def slot_folder(folder: str | os.PathLike[str], slot: int, *parts: str) -> Path:
    """Slot `slot`'s folder SAVES\\Save <slot>\\<parts>, by its long name, in the layout the save folder uses now: for a
    tool that makes files of the player's own in it (pictures, an export), or opens it."""
    long = Path(SAVES, f"Save {slot}", *parts)
    name = short(long / "-") if in_use(folder) else None
    if name is not None and link_in_the_way(Path(folder) / name.parent) is None:
        return Path(folder) / name.parent
    return Path(folder) / long


def slot_roots(folder: str | os.PathLike[str], slot: int) -> list[Path]:
    """Slot `slot`'s own folder in each layout that has one, the long one first (whether they exist is not looked at)."""
    return [Path(folder) / SAVES / f"Save {slot}", Path(folder) / SHORT / f"Save {slot}"]


def aside_place(folder: str | os.PathLike[str], relative: str | os.PathLike[str]) -> Path:
    """The path a DLL names an earlier family's set-aside files (".earlier-<k>.dat") and a new family's fresh file after,
    for the file known by its long save-folder-relative path: its short place once the save folder uses the short layout
    (and no link is on the way there), else its long one. Never where the file itself happens to be, so it does not
    change while a family's files are set aside one by one (save_route.h `older`)."""
    name = short(relative) if in_use(folder) else None
    if name is not None and link_in_the_way(Path(folder) / name) is None:
        return Path(folder) / name
    return Path(folder) / relative


def _live_fits(live: str | os.PathLike[str], kind: str, name: str) -> bool:
    """Whether route may use the save's own place of save file `name`'s file of `kind` in save folder `live` as far as
    its length goes (_fits, the file's own name as route checks it). A file that does not move: True."""
    new = per_save_place(older_place(live, kind, name))
    if new is None:
        return True
    return _fits(new.with_name(_unit_name(new.name, KINDS[_KIND_NAMES[new.parent.name.casefold()]])))


def places(folder: str | os.PathLike[str], kind: str, name: str,
           stored: dict[Path, Path] | None = None) -> list[Path]:
    """Every place that file is, older first (both_places): for Copy, Move, Delete and the checks. `stored`: where a
    backup keeps a file that is not at its own place (a long file under a short name, keyed by its relative place).
    The save's own place or the short one with a link on the way to it (link_in_the_way) is in no save's folder: it is left out."""
    out = []
    for relative in relative_places(kind, name):
        if relative in (stored or {}):
            path = stored[relative]
        else:
            path = Path(folder) / relative
            if not is_older_layout(relative) and link_in_the_way(path) is not None:
                continue
        if _there(path) is not False:
            out.append(path)
    return out


def relative_places(kind: str, name: str) -> list[Path]:
    """The save-folder-relative places of save file `name`'s file of `kind`: the older one, then the save's own and the
    short one when it moves. Names only."""
    old = older_place("", kind, name)
    new = per_save_place(Path("save") / old)        # a save folder's name to take off again
    return [old] if new is None else [old, new.relative_to("save"), short(old)]


def kind_folders(folder: str | os.PathLike[str], kind: str, slot: int) -> list[Path]:
    """Every folder slot `slot`'s files of `kind` may be in, older first (whether they exist is not looked at): for
    listing the files of a kind and the helper files beside them (".unreadable-<k>.dat", ".tmp"). The last, the short
    layout's, holds every kind: a name there is told by `long_name`."""
    return [older_place(folder, kind), Path(folder) / SAVES / f"Save {slot}" / SAVE_DATA / kind,
            Path(folder) / SHORT / f"Save {slot}"]


def long_name(folder: str | os.PathLike[str], path: str | os.PathLike[str], kind: str) -> str | None:
    """The long name ("Virtual Families<n>.ldw...") of `path`, a file in one of save folder `folder`'s kind_folders, or
    None when it is of another kind."""
    relative = Path(path).relative_to(folder)
    if not is_short(relative):
        return relative.name
    return key(relative).name if data_kind(relative) == kind else None


def data_kind(relative: str | os.PathLike[str]) -> str | None:
    """The kind (as KINDS names it) of a save-folder-relative path of a file of a kind that moves, in any place:
    `DATA\\<kind>\\<file>`, `SAVES\\Save <S>\\Data\\<kind>\\<file>` or `SHORT\\Save <S>\\<kind>...`; else None. Names only."""
    parts = key(relative).parts
    if len(parts) == 3 and parts[0].casefold() == DATA.casefold():
        return _KIND_NAMES.get(parts[1].casefold())
    if len(parts) == 5 and parts[0].casefold() == SAVES.casefold() and re.fullmatch(r"save [1-5]", parts[1].casefold()) \
            and parts[2].casefold() == SAVE_DATA.casefold():
        return _KIND_NAMES.get(parts[3].casefold())
    return None


def is_older_layout(relative: str | os.PathLike[str]) -> bool:
    """Whether a save-folder-relative path is in the older layout's folder (or is that folder). Names only."""
    parts = Path(relative).parts
    return bool(parts) and parts[0].casefold() == DATA.casefold()
