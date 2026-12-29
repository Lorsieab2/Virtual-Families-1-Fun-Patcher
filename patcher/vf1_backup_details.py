"""Backups... Details (the owner, 2026-12-03: the Virtual Villagers Fun Patcher's Backups window, in both Virtual
Families patchers): what each family save in one backup holds, read from the backup.  Read-only: nothing here writes,
moves or makes a file.

Ported from the Virtual Villagers Fun Patcher's src/vv_backup_details.py, with this game's facts.  Every value comes
from a reader the patcher already has -- no offset of its own:

  family name         vf1_save.read_save (the whole name from the backup's own Names file, vf1_names)
  slot menu name      vf1_rename_family.menu_name, from the backup's options file (Virtual Families0.ldw)
  family members      vf1_save: living at home, left home, and anyone who died whose body is still in the house,
                      as the Game Mechanics page's Family members group counts them; babies on the way apart
  generation          vf1_save.VF1Save.generation (the Family Tree's records)
  money, food         vf1_save
  game speed          vf1_game_speed.read_state (Normal, Paused, ...), as Game Speed shows it
  game clock          vf1_save.GameTime.seconds_at_save: the family's own game clock when it was saved
  family began        the save's Family Tree statistics' start stamp (real time)
  last played         the save's own time: when the game wrote it (real time, the header's clock)
  saved               the save file's own modified time (a backup keeps each file's time)
  real hours played   the whole real hours from family began to last played (the save's statistics' start
                      stamp to the save's own time): the Virtual Villagers patcher's Real Hours Played (the
                      owner, 2026-09-29: real-world hours since the village was founded, time the game was closed
                      included) as it stood when the save was written. Family Statistics has no such row, so it
                      is read from the save. Shown only when both times are known.
  patcher logs        the files in the backup's "Patcher\\Save <N>\\Logs" folder (an older one's: "Virtual
                      Families 1 Patcher\\Save <N>\\Logs")
  the backup          vf1_save_backup.list_backups: its date and time, label, files and size

A value that cannot be read is None and is shown as "unknown", never guessed; a save that cannot be read at all
says why, and everything else in the backup is still shown.
"""
from __future__ import annotations

import math
import struct
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf1_game_speed
import vf1_genealogy
import vf1_long_paths as lp
import vf1_rename_family
import vf1_save
import vf1_save_backup
import vf1_save_layout as layout
from vf1_window_text import T, W

# Everything here is only shown (the Backups window), never logged: its words are the window's (T).
UNKNOWN = W("backup_details.unknown", "unknown")
SLOTS = range(1, 6)
# A time before 2000 or more than ten years past now is no time the game wrote: shown as unknown.
_EARLIEST = 946_684_800
_TEN_YEARS = 10 * 365 * 86_400
MONTHS = (W("backup_details.january", "January"), W("backup_details.february", "February"),
          W("backup_details.march", "March"), W("backup_details.april", "April"), W("backup_details.may", "May"),
          W("backup_details.june", "June"), W("backup_details.july", "July"), W("backup_details.august", "August"),
          W("backup_details.september", "September"), W("backup_details.october", "October"),
          W("backup_details.november", "November"), W("backup_details.december", "December"))


@dataclass
class SlotDetails:
    slot: int
    save: Path
    family: str | None = None           # the family's whole name
    menu_name: str | None = None        # the name in the slot menu (the options file)
    generation: int | None = None
    at_home: int | None = None          # living family members at home
    left_home: int | None = None        # living family members who left home
    died: int | None = None             # died, the body still in the house
    babies: int | None = None           # babies on the way
    money: int | None = None
    food: int | None = None
    speed: str | None = None            # "Normal", "Paused", ... (vf1_game_speed's English label)
    speed_state: vf1_game_speed.SpeedState | None = None    # the speed read, shown in the window's words
    game_seconds: int | None = None     # the family's game clock when it was saved
    began: float | None = None          # the family's start (real time)
    last_played: float | None = None    # when the game wrote the save (real time)
    saved: float | None = None          # the save file's own modified time
    hours_played: int | None = None     # real hours from family began to last played (None: not shown)
    logs: dict[str, int] | None = None  # each patcher log folder and its file count
    notes: list[str] = field(default_factory=list)

    @property
    def living(self) -> int | None:
        if self.at_home is None or self.left_home is None:
            return None
        return self.at_home + self.left_home


@dataclass
class BackupDetails:
    info: vf1_save_backup.BackupInfo
    slots: list[SlotDetails]
    engine_log: bool = False


def _plausible(moment: float | None, now: float) -> float | None:
    if moment is None or not _EARLIEST <= moment <= now + _TEN_YEARS:
        return None
    return float(moment)


def save_path(folder: Path, slot: int) -> Path:
    return vf1_rename_family.save_path(Path(folder), slot)


def logs_in(folder: Path, slot: int, places: dict[Path, Path] | None = None) -> dict[str, int]:
    """Each folder of the slot's patcher logs in ``folder`` and how many files it holds ("Family History": 2).
    ``places``: a backup's long files kept under short names in its Long Paths folder (vf1_save_backup.long_places),
    counted at their own places."""
    found: dict[str, int] = {}
    own = vf1_genealogy.slot_root(Path(), slot) / "Logs"
    for relative in places or {}:
        parts = layout.key(relative).parts
        if len(parts) > len(own.parts) and tuple(p.casefold() for p in parts[:len(own.parts)]) == \
                tuple(p.casefold() for p in own.parts):
            name = parts[len(own.parts)]
            found[name] = found.get(name, 0) + 1
    entries: list[Path] = []
    for root in layout.slot_roots(folder, slot):
        try:
            entries += lp.iterdir(root / "Logs")
        except OSError:
            continue
    for entry in entries:
        try:
            if lp.is_link(entry):
                continue                     # a junction or a symbolic link: never followed (vf1_long_paths.walk)
            if lp.long_path(entry).is_dir():
                count = sum(1 for p in lp.rglob(entry, "*") if lp.long_path(p).is_file())
                if count:
                    found[entry.name] = found.get(entry.name, 0) + count
            elif lp.long_path(entry).is_file():
                name = layout.key(entry.relative_to(folder)).parts[len(own.parts)]    # "History 2.txt": Family History
                found[name] = found.get(name, 0) + 1
        except OSError:
            continue
    return dict(sorted(found.items(), key=lambda item: item[0].casefold()))


def _menu_name(folder: Path, slot: int, places: dict[Path, Path] | None = None) -> str | None:
    options_file = vf1_rename_family.options_path(Path(folder))
    try:
        options = lp.long_path((places or {}).get(vf1_rename_family.options_path(Path()), options_file)).read_bytes()
    except OSError:
        return None
    name = vf1_rename_family.menu_name(options, slot)
    if not name:
        return None
    try:
        import vf1_names
        return vf1_names.Book(Path(folder)).full(slot, name)
    except (OSError, ValueError):
        return name


def read_slot(folder: Path, slot: int, now: float | None = None, places: dict[Path, Path] | None = None) -> SlotDetails:
    """One family save's details, read from ``folder`` (a backup, or any save folder).  Reads only.  ``places``:
    where a file is when it is not at its own place in ``folder`` (a backup's long file kept under a short name in
    its Long Paths folder, vf1_save_backup.long_places)."""
    now = time.time() if now is None else now
    path = (places or {}).get(save_path(Path(), slot), save_path(folder, slot))
    out = SlotDetails(slot, path)
    out.logs = logs_in(folder, slot, places)
    out.menu_name = _menu_name(folder, slot, places)
    try:
        out.saved = lp.long_path(path).stat().st_mtime
        data = lp.long_path(path).read_bytes()
    except OSError as exc:
        out.notes.append(T("backup_details.save_not_read", "The save could not be read ({error}).",
                           error=exc.strerror or exc))
        return out
    state = vf1_game_speed.read_state(data)
    out.speed = state.label if state is not None else None
    out.speed_state = state
    try:
        save = vf1_save.read_save(path)
    except (OSError, ValueError, struct.error) as exc:
        out.notes.append(T("backup_details.not_a_save", "{file} is not a Virtual Families save this tool can read "
                           "({error}).", file=path.name, error=exc))
        return out
    out.family = save.family_name or None
    out.generation = save.generation
    people = save.household()
    out.at_home = sum(1 for v in people if not v.dead and not v.left_home)
    out.left_home = sum(1 for v in people if not v.dead and v.left_home)
    out.died = sum(1 for v in people if v.dead)
    out.babies = sum(1 for s in save.pending_babies if 0 <= s < vf1_save.VILLAGER_SLOTS)
    out.money = int(save.money) if math.isfinite(save.money) else None
    out.food = save.food
    out.game_seconds = save.time.seconds_at_save() if save.time.seconds_at_save() >= 0 else None
    epoch = save.header.epoch
    out.began = _plausible(epoch + save.stats.village_started, now) if save.stats.village_started else None
    out.last_played = _plausible(epoch + save.time.saved_at, now)
    if out.began is not None and out.last_played is not None and out.last_played >= out.began:
        out.hours_played = int(out.last_played - out.began) // 3600
    return out


def read_backup(info: vf1_save_backup.BackupInfo, now: float | None = None) -> BackupDetails:
    """Every family save in one backup (vf1_save_backup.list_backups' BackupInfo), each read where it is in the
    backup (a long one kept under a short name in its Long Paths folder, vf1_save_backup.long_places)."""
    folder = Path(info.path)
    try:
        places = vf1_save_backup.long_places(folder)
    except OSError:
        places = {}
    # its own save (not an older copy alone)
    slots = [slot for slot in SLOTS if lp.long_path(places.get(save_path(Path(), slot), save_path(folder, slot))).is_file()]
    engine = lp.long_path(places.get(Path(vf1_save_backup.ENGINE_LOG), folder / vf1_save_backup.ENGINE_LOG)).is_file()
    return BackupDetails(info, [read_slot(folder, slot, now, places) for slot in slots], engine)


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------


def _n(value: int | None) -> str:
    return T(UNKNOWN) if value is None else f"{value:,}"


def when(value: float | None) -> str:
    """'3 December 2026, 2:03:09 PM' (your PC's local time), or unknown."""
    if value is None:
        return T(UNKNOWN)
    stamp = datetime.fromtimestamp(value)
    return _clock(stamp)


def _clock(stamp: datetime) -> str:
    hour = stamp.hour % 12 or 12
    return T("backup_details.clock", "{day} {month} {year}, {hour}:{minute}:{second} {am_pm}", day=stamp.day,
             month=T(MONTHS[stamp.month - 1]), year=stamp.year, hour=hour, minute=f"{stamp.minute:02d}",
             second=f"{stamp.second:02d}",
             am_pm=T("backup_details.am", "AM") if stamp.hour < 12 else T("backup_details.pm", "PM"))


def duration(seconds: int | None) -> str:
    """'2 days 3 hours 10 minutes' of game time, or unknown."""
    if seconds is None:
        return T(UNKNOWN)
    days, rest = divmod(int(seconds), 86_400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = []
    if days:
        parts.append(T("backup_details.days", "{number} {count: one=day | other=days}", number=f"{days:,}",
                       count=days))
    if hours:
        parts.append(T("backup_details.hours", "{number} {count: one=hour | other=hours}", number=f"{hours:,}",
                       count=hours))
    if minutes:
        parts.append(T("backup_details.minutes", "{number} {count: one=minute | other=minutes}",
                       number=f"{minutes:,}", count=minutes))
    return " ".join(parts) or T("backup_details.under_a_minute", "under a minute")


def backup_label(info: vf1_save_backup.BackupInfo) -> str:
    """The backup's date and time and its label: "3 December 2026, 2:03:09 PM (before restore)"."""
    label = info.label
    suffix = label[len(info.when.strftime("%Y-%m-%d %H:%M:%S")):].strip()
    return f"{_clock(info.when)} {suffix}".strip()


def families(info: vf1_save_backup.BackupInfo) -> dict[int, str]:
    """Each slot the backup holds, with the family's name in the backup's own save (as Restore Saves lists it; a long
    one in its Long Paths folder, vf1_save_backup.long_places)."""
    names = {slot.slot: slot.name for slot in vf1_rename_family.read_slots(
        Path(info.path), vf1_save_backup.long_places(Path(info.path)))}
    return {slot: names.get(slot) or T("backup_details.no_name", "(no name)") for slot in info.slots}


def summary(info: vf1_save_backup.BackupInfo) -> str:
    """One line for the list of backups: when, which slots and families, files and size."""
    held = ", ".join(T("backup_details.save_name", "Save {slot}: {name}", slot=slot, name=name)
                     for slot, name in families(info).items())
    return T("backup_details.summary", "{when}   {held}   {count} files, {size}", when=backup_label(info),
             held=held or T("backup_details.no_family_saves", "no family saves"), count=info.file_count,
             size=vf1_save_backup.describe_size(info.size))


def members_words(slot: SlotDetails) -> str:
    if slot.living is None:
        return T(UNKNOWN)
    words = T("backup_details.living", "{living} living ({at_home} at home, {left_home} left home)",
              living=f"{slot.living:,}", at_home=f"{slot.at_home:,}", left_home=f"{slot.left_home:,}")
    if slot.died:
        words += "; " + T("backup_details.died", "{number} died, the body still in the house", number=f"{slot.died:,}")
    if slot.babies:
        words += "; " + T("backup_details.babies", "{number} {count: one=baby | other=babies} on the way",
                          number=f"{slot.babies:,}", count=slot.babies)
    return words


# A shown line's look in the Backups window: a backup's first line, a family save's first line, or plain.
HEADING, SLOT, PLAIN = "heading", "slot", None


def slot_rows(slot: SlotDetails) -> list[tuple[str | None, str]]:
    """The lines shown for one family save, each with its look (SLOT for its first line, else PLAIN)."""
    unknown = T(UNKNOWN)
    rows = [(SLOT, T("backup_details.save_name", "Save {slot}: {name}", slot=slot.slot,
                     name=slot.family if slot.family else unknown))]
    rows += [(PLAIN, f"  {note}") for note in slot.notes]
    if slot.menu_name and slot.menu_name != slot.family:
        rows.append((PLAIN, T("backup_details.menu_name", "  Name in the slot menu: {name}", name=slot.menu_name)))
    rows.append((PLAIN, T("backup_details.members", "  Family members: {members}", members=members_words(slot))))
    rows.append((PLAIN, T("backup_details.generation", "  Generation: {generation}", generation=_n(slot.generation))))
    rows.append((PLAIN, T("backup_details.money", "  Money: {money}",
                          money=unknown if slot.money is None else f"${slot.money:,}")))
    rows.append((PLAIN, T("backup_details.food", "  Food: {food}", food=_n(slot.food))))
    speed = (slot.speed_state.words(T) if slot.speed_state is not None
             else vf1_game_speed.shown_speed(slot.speed) if slot.speed else unknown)
    rows.append((PLAIN, T("backup_details.game_speed", "  Game speed: {speed}", speed=speed)))
    if slot.game_seconds is not None:
        rows.append((PLAIN, T("backup_details.game_clock_time", "  Game clock: {clock} of game time",
                              clock=duration(slot.game_seconds))))
    else:
        rows.append((PLAIN, T("backup_details.game_clock", "  Game clock: {clock}", clock=duration(slot.game_seconds))))
    rows.append((PLAIN, T("backup_details.began", "  Family began: {when} (real time)", when=when(slot.began))))
    rows.append((PLAIN, T("backup_details.last_played", "  Last played: {when} (the save's own time, when the game "
                          "wrote it)", when=when(slot.last_played))))
    rows.append((PLAIN, T("backup_details.last_saved", "  Last saved: {when} (the save file's own time)",
                          when=when(slot.saved))))
    if slot.hours_played is not None:
        rows.append((PLAIN, T("backup_details.hours_played", "  Real hours played: {hours} (real time since the "
                              "family began, to when the save was written)", hours=f"{slot.hours_played:,}")))
    logs = slot.logs or {}
    held = ", ".join(T("backup_details.log_files", "{name} ({number} {count: one=file | other=files})", name=name,
                       number=f"{count:,}", count=count) for name, count in logs.items())
    rows.append((PLAIN, T("backup_details.logs", "  Patcher logs: {logs}",
                          logs=held or T("backup_details.none", "none"))))
    return rows


def slot_lines(slot: SlotDetails) -> list[str]:
    """The lines shown for one family save."""
    return [text for _look, text in slot_rows(slot)]


def backup_head_rows(info: vf1_save_backup.BackupInfo) -> list[tuple[str | None, str]]:
    """A backup's first two lines: its date and label (HEADING), and its folder."""
    return [(HEADING, T("backup_details.backup", "Backup: {backup}", backup=backup_label(info))),
            (PLAIN, T("backup_details.folder", "  Folder: {folder}", folder=info.path))]


def backup_rows(details: BackupDetails) -> list[tuple[str | None, str]]:
    """The lines shown for one backup, each with its look: its date, folder, size and slots, then each family save."""
    info = details.info
    held = ", ".join(str(slot.slot) for slot in details.slots) or T("backup_details.none", "none")
    rows = backup_head_rows(info) + [
        (PLAIN, T("backup_details.size", "  Size: {size} in {count} files",
                  size=vf1_save_backup.describe_size(info.size), count=f"{info.file_count:,}")),
        (PLAIN, T("backup_details.slots_held", "  Save slots held: {slots}", slots=held)),
        (PLAIN, T("backup_details.engine_log", "  Game's own log ({file}): {answer}", file=vf1_save_backup.ENGINE_LOG,
                  answer=T("backup_details.yes", "yes") if details.engine_log else T("backup_details.no", "no")))]
    for slot in details.slots:
        rows.append((PLAIN, ""))
        rows += slot_rows(slot)
    if not details.slots:
        rows += [(PLAIN, ""), (PLAIN, T("backup_details.no_family_save", "This backup holds no family save."))]
    return rows


def backup_lines(details: BackupDetails) -> list[str]:
    """The lines shown for one backup: its date, folder, size and slots, then each family save."""
    return [text for _look, text in backup_rows(details)]
