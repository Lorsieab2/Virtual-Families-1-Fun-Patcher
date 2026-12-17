"""One folder per save (the owner, #38): where each file the patcher keeps about a save is, in the older layout or in
the save's own folder. Ported from the Virtual Villagers Fun Patcher (src/vv_save_layout.py, per_save_place, route,
both_places and _fits); docs/per-save-folders.md is the inventory and the rules.

    the older layout   <save folder>\\Virtual Families 1 Patcher Data\\<Kind>\\<its name>
    the save's own     <save folder>\\Virtual Families 1 Patcher\\Save <S>\\Data\\<Kind>\\<the same name>

A file keeps its name ("Virtual Families<n>.ldw.dat", n = S, S + 20 or S + 40; the Names file's ".ldw.txt"), and a
helper file (".tmp", ".unreadable-<k>.dat") goes with the file it belongs to.

NOTHING IS MOVED HERE. Every reader and writer builds the older path and asks `route` where the file is: the older
place or the save's own, decided only by what is already there (never by a clock or a guess), so a writer and every
reader always agree. Only the player's "Move Files to Save Folders..." moves files, once every installed DLL routes
too. Never moved (per_save_place gives None): Slot <S>.ini, Custom Events, an earlier family's ".earlier-<k>.dat"
file (promised never to be deleted), the Revive backfill's "Before Backfill <date>" copies, and everything that is
already in the save's own folder.

Nothing here creates a folder or writes a file. A writer that wrote a file the router sent to the older place because
a link is on the way to its save's own place says so in one log line (log_written, on LOG)."""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

import vf1_long_paths as lp

DATA = "Virtual Families 1 Patcher Data"      # the older layout: one folder for every save
SAVES = "Virtual Families 1 Patcher"          # the save's own folder: SAVES\Save <S>
SAVE_DATA = "Data"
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
# What the DLLs keep in the older layout that never moves: Slot <S>.ini (vf1fun features.inc SidecarPath) and every
# save's written Custom Events (vf1fun custom_events.inc CeWrittenPath).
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
    `path`, a place in the save's own folder (SAVES\\Save <S>\\...) or the older layout's (DATA\\...), `path` itself
    included; None when there is none, or `path` is in neither. A file there would be read from, or written into, the
    place the link names, outside the save folder: the router uses the older place instead (route), a writer that
    asked route writes there and logs it (log_written), and a writer that builds such a path by hand refuses it."""
    parts = Path(path).parts
    for k in range(len(parts) - 1, -1, -1):
        if parts[k].casefold() in (SAVES.casefold(), DATA.casefold()):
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


def route(old_path: str | os.PathLike[str]) -> Path:
    """The one place to read AND write a file of the older layout (docs/per-save-folders.md section 5):
    a new place that does not fit MAX_PATH, or that a link is on the way to (link_in_the_way), is never used; only one
    place has the file: that one; both: the one written last (a tie: the new); neither: the new place once the save's
    own folder of that kind exists, else the older one. A helper file goes where its file goes: the length checked is
    the file's own (HELPER_ROOM is the helper names' room); but a helper's own new place that is a link is never used
    either (_link_at). A file that does not move: its own path."""
    old = Path(old_path)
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


def log_written(path: str | os.PathLike[str]) -> str | None:
    """Called by a writer right after it wrote `path`, a place route gave it. When that is the older place of a file
    that moves because a link is on the way to its save's own place (link_in_the_way: route never uses that place, so
    nothing went through the link), one line says so, its paths relative to the save folder (LINK_WRITTEN), logged on
    LOG as a warning; it is returned. None, and nothing logged, for any other path. Looks at links only."""
    old = Path(path)
    new = per_save_place(old)
    if new is None:
        return None
    unit = _unit_name(old.name, KINDS[_KIND_NAMES[new.parent.name.casefold()]])
    link = _link_at(new, new.with_name(unit))
    if link is None:
        return None
    save = old.parents[2]
    line = LINK_WRITTEN.format(link=link.relative_to(save), file=old.name, older=old.parent.relative_to(save))
    LOG.warning(line)
    return line


def both_places(old_path: str | os.PathLike[str]) -> list[Path]:
    """Every place a file of the older layout is: the older one first, then the save's own; none when it is nowhere.
    A save's own place that a link is on the way to (link_in_the_way) is in no save's folder: it is left out."""
    old = Path(old_path)
    new = per_save_place(old)
    if new is not None and link_in_the_way(new) is not None:
        new = None
    return [p for p in (old, new) if p is not None and _there(p) is not False]


# ---------------------------------------------------------------- what the readers and writers ask
# No other module names the older layout's folder (tests/test_save_layout.py's source scan): each builds its paths
# here, so every reader and writer finds a file where the router says it is.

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
    chooses it (a tie: the save's own), whatever the length of the backup's own path for it. `live`: the save folder
    the backup belongs to, whose MAX_PATH rule route keeps: when both places hold the file and the save's own place in
    `live` does not fit (_fits), the DLLs read the older copy there whichever was written last, so that one is used."""
    if stored is not None:
        found = places(folder, kind, name, stored)
        if len(found) == 2 and live is not None and not _live_fits(live, kind, name):
            return found[0]
        if len(found) == 2 and _is_file(found[0]) and _is_file(found[1]) \
                and _written(found[0]) > _written(found[1]):
            return found[0]
        if found:
            return found[-1]
    return route(older_place(folder, kind, name))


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
    The save's own place with a link on the way to it (link_in_the_way) is in no save's folder: it is left out."""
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
    """The save-folder-relative places of save file `name`'s file of `kind`: the older one, then the save's own when
    it moves. Names only."""
    old = older_place("", kind, name)
    new = per_save_place(Path("save") / old)        # a save folder's name to take off again
    return [old] if new is None else [old, new.relative_to("save")]


def kind_folders(folder: str | os.PathLike[str], kind: str, slot: int) -> list[Path]:
    """Both folders slot `slot`'s files of `kind` may be in, older first (whether they exist is not looked at): for
    listing the helper files beside a file (".unreadable-<k>.dat", ".tmp")."""
    return [older_place(folder, kind), Path(folder) / SAVES / f"Save {slot}" / SAVE_DATA / kind]


def data_kind(relative: str | os.PathLike[str]) -> str | None:
    """The kind (as KINDS names it) of a save-folder-relative path of a file of a kind that moves, in either place:
    `DATA\\<kind>\\<file>` or `SAVES\\Save <S>\\Data\\<kind>\\<file>`; else None. Names only."""
    parts = Path(relative).parts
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
