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
  patcher logs        the files in the backup's "Virtual Families 1 Patcher\\Save <N>\\Logs" folder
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
import vf1_rename_family
import vf1_save
import vf1_save_backup

UNKNOWN = "unknown"
SLOTS = range(1, 6)
# A time before 2000 or more than ten years past now is no time the game wrote: shown as unknown.
_EARLIEST = 946_684_800
_TEN_YEARS = 10 * 365 * 86_400
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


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
    speed: str | None = None            # "Normal", "Paused", ...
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


def logs_in(folder: Path, slot: int) -> dict[str, int]:
    """Each folder of the slot's patcher logs in ``folder`` and how many files it holds ("Family History": 2)."""
    root = vf1_genealogy.slot_root(Path(folder), slot) / "Logs"
    found: dict[str, int] = {}
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return found
    for entry in entries:
        try:
            if entry.is_dir():
                count = sum(1 for p in entry.rglob("*") if p.is_file())
                if count:
                    found[entry.name] = count
            elif entry.is_file():
                found[entry.name] = 1
        except OSError:
            continue
    return found


def _menu_name(folder: Path, slot: int) -> str | None:
    try:
        options = vf1_rename_family.options_path(Path(folder)).read_bytes()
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


def read_slot(folder: Path, slot: int, now: float | None = None) -> SlotDetails:
    """One family save's details, read from ``folder`` (a backup, or any save folder).  Reads only."""
    now = time.time() if now is None else now
    path = save_path(folder, slot)
    out = SlotDetails(slot, path)
    out.logs = logs_in(folder, slot)
    out.menu_name = _menu_name(folder, slot)
    try:
        out.saved = path.stat().st_mtime
        data = path.read_bytes()
    except OSError as exc:
        out.notes.append(f"The save could not be read ({exc.strerror or exc}).")
        return out
    state = vf1_game_speed.read_state(data)
    out.speed = state.label if state is not None else None
    try:
        save = vf1_save.read_save(path)
    except (OSError, ValueError, struct.error) as exc:
        out.notes.append(f"{path.name} is not a Virtual Families save this tool can read ({exc}).")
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
    """Every family save in one backup (vf1_save_backup.list_backups' BackupInfo)."""
    folder = Path(info.path)
    slots = [slot for slot in SLOTS if save_path(folder, slot).is_file()]   # its own save (not an older copy alone)
    engine = (folder / vf1_save_backup.ENGINE_LOG).is_file()
    return BackupDetails(info, [read_slot(folder, slot, now) for slot in slots], engine)


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------


def _n(value: int | None) -> str:
    return UNKNOWN if value is None else f"{value:,}"


def when(value: float | None) -> str:
    """'3 December 2026, 2:03:09 PM' (your PC's local time), or unknown."""
    if value is None:
        return UNKNOWN
    stamp = datetime.fromtimestamp(value)
    return _clock(stamp)


def _clock(stamp: datetime) -> str:
    hour = stamp.hour % 12 or 12
    return (f"{stamp.day} {MONTHS[stamp.month - 1]} {stamp.year}, {hour}:{stamp.minute:02d}:{stamp.second:02d} "
            f"{'AM' if stamp.hour < 12 else 'PM'}")


def duration(seconds: int | None) -> str:
    """'2 days 3 hours 10 minutes' of game time, or unknown."""
    if seconds is None:
        return UNKNOWN
    days, rest = divmod(int(seconds), 86_400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = [f"{n:,} {unit}{'' if n == 1 else 's'}" for n, unit in ((days, "day"), (hours, "hour"),
                                                                     (minutes, "minute")) if n]
    return " ".join(parts) or "under a minute"


def backup_label(info: vf1_save_backup.BackupInfo) -> str:
    """The backup's date and time and its label: "3 December 2026, 2:03:09 PM (before restore)"."""
    label = info.label
    suffix = label[len(info.when.strftime("%Y-%m-%d %H:%M:%S")):].strip()
    return f"{_clock(info.when)} {suffix}".strip()


def families(info: vf1_save_backup.BackupInfo) -> dict[int, str]:
    """Each slot the backup holds, with the family's name in the backup's own save (as Restore Saves lists it)."""
    names = {slot.slot: slot.name for slot in vf1_rename_family.read_slots(Path(info.path))}
    return {slot: names.get(slot) or "(no name)" for slot in info.slots}


def summary(info: vf1_save_backup.BackupInfo) -> str:
    """One line for the list of backups: when, which slots and families, files and size."""
    held = ", ".join(f"Save {slot}: {name}" for slot, name in families(info).items())
    return (f"{backup_label(info)}   {held or 'no family saves'}   "
            f"{info.file_count} files, {vf1_save_backup.describe_size(info.size)}")


def members_words(slot: SlotDetails) -> str:
    if slot.living is None:
        return UNKNOWN
    words = f"{slot.living:,} living ({slot.at_home:,} at home, {slot.left_home:,} left home)"
    if slot.died:
        words += f"; {slot.died:,} died, the body still in the house"
    if slot.babies:
        words += f"; {slot.babies:,} bab{'ies' if slot.babies != 1 else 'y'} on the way"
    return words


def slot_lines(slot: SlotDetails) -> list[str]:
    """The lines shown for one family save."""
    lines = [f"Save {slot.slot}: {slot.family if slot.family else UNKNOWN}"]
    lines += [f"  {note}" for note in slot.notes]
    if slot.menu_name and slot.menu_name != slot.family:
        lines.append(f"  Name in the slot menu: {slot.menu_name}")
    lines.append(f"  Family members: {members_words(slot)}")
    lines.append(f"  Generation: {_n(slot.generation)}")
    lines.append(f"  Money: {UNKNOWN if slot.money is None else f'${slot.money:,}'}")
    lines.append(f"  Food: {_n(slot.food)}")
    lines.append(f"  Game speed: {slot.speed or UNKNOWN}")
    lines.append(f"  Game clock: {duration(slot.game_seconds)}"
                 + (" of game time" if slot.game_seconds is not None else ""))
    lines.append(f"  Family began: {when(slot.began)} (real time)")
    lines.append(f"  Last played: {when(slot.last_played)} (the save's own time, when the game wrote it)")
    lines.append(f"  Last saved: {when(slot.saved)} (the save file's own time)")
    if slot.hours_played is not None:
        lines.append(f"  Real hours played: {slot.hours_played:,} (real time since the family began, to when "
                     "the save was written)")
    logs = slot.logs or {}
    lines.append("  Patcher logs: " + (", ".join(f"{name} ({count:,} file{'s' if count != 1 else ''})"
                                                 for name, count in logs.items()) or "none"))
    return lines


def backup_lines(details: BackupDetails) -> list[str]:
    """The lines shown for one backup: its date, folder, size and slots, then each family save."""
    info = details.info
    held = ", ".join(str(slot.slot) for slot in details.slots) or "none"
    lines = [f"Backup: {backup_label(info)}",
             f"  Folder: {info.path}",
             f"  Size: {vf1_save_backup.describe_size(info.size)} in {info.file_count:,} files",
             f"  Save slots held: {held}",
             f"  Game's own log ({vf1_save_backup.ENGINE_LOG}): {'yes' if details.engine_log else 'no'}"]
    for slot in details.slots:
        lines.append("")
        lines += slot_lines(slot)
    if not details.slots:
        lines += ["", "This backup holds no family save."]
    return lines
