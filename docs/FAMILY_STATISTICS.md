# Family Statistics (vf1stats.dll): the rows, where each number comes from, and the same-family rules

The patch **Family Statistics** (setting `FamilyStatistics`, a Main Patch, on by default, **requires the Family History
Log**) is the Virtual Villagers Fun Patcher's Village Statistics (`native/statistics_export/` in that repository) for
a family game. At every successful save of a family slot it writes a plain text file beside the save:

    <save folder>\Virtual Families 1 Patcher\Save <N>\Statistics\Family Statistics.txt     the statistics
    <save folder>\Virtual Families 1 Patcher\Save <N>\Statistics\Family Statistics.dat     which family they are

Nothing is written into the save. **Not live tested**: the counting, the same-family rules and the files run in
`tests/test_family_statistics.py` through `native/vf1stats/family_stats_harness.cpp`, which includes the very
`family_stats.h` the DLL ships; the Save slot it is called from is pinned and proved (`tools/vf1_logs_sites.py`).

## Where the numbers come from

Virtual Families 1 keeps no history in its save (docs/vf1-save-format.md section 3), so the counted rows are read
from the slot's own **Family History log** (`docs/FAMILY_HISTORY.md`), which writes every family event as it happens.
The "now" rows are the game's memory at the save. Each row counts exactly what its label says.

| Row | Source |
|---|---|
| Family members at home | the household slots now: present, not left home, health above 0 |
| Oldest family member at home | the greatest age (years) among them, every one at that age named |
| Current generation | the Family Tree's generation (the number the log writes as "Generation:") |
| Generations begun | `Generation` and `New Generation` records |
| Babies conceived | `Conception` records |
| Babies born | `Birth` records (one per baby) |
| Single births / Babies born as twins / Babies born as triplets | their `Born as:` line |
| Marriages | `Marriage` records |
| Remarriages | `Remarried: yes` |
| Same-sex marriages | the family member's and the spouse's `Sex:` lines are the same |
| Divorces | `Divorce` records |
| Family members who joined | `Arrived` records, then one line per `How:` |
| Family members who left home | `Left Home` records, then one line per `What happened:` ("... is going to college!" as "Went to college") |
| Deaths | `Death` records, then one line per `Cause of death:` (the game's own words) |
| Oldest age at death | the greatest `Age at death:`, with the name |
| Family members revived | `Revived` records (Revive a Family Member), and an `Arrived` record whose `How:` starts "Revived" (the Virtual Families 2 patcher's Revive wrote that before 2026-12-03; `family_stats.h` is shared word for word) |
| Random Events / Email Events / Popup Events | `Random Event` records and their `Email Event:` / `Popup Event:` line |
| Roll the Dice used / Pick an Event used | `Roll the Dice` and `Pick an Event` records |

**Left out, because Virtual Families 1 does not record them and a guess is not a count:** money earned and money
spent (the save holds only the balance), careers reached (no history of promotions), and anything before the Family
History log began (the backfilled `Family Tree` record has no dates or events and counts for nothing). The Villagers-only
rows (food gathered, tech points, mushrooms, stews, puzzles, Village Elders, graves) have no family equivalent.

## Which records are this family's

A record is the family's from its **start**: the log's first record; or the record after the last `Evict Family` or
`Start Over` (everything before Evict Family belongs to the family that left); or, when the family at home changed and
the log saw no such record (it was off), the end of the log at the save that found the change -- from then on only.
A new family or Start Over deletes the slot's `Save <N>` folder through `vf1logs.dll` (Backups and pictures kept), so a new
family's statistics begin with its new log.

## The same family (Virtual Villagers' roster rules, for Virtual Families)

The `.dat` holds the family at home at the last save: each person's household slot, a fingerprint of sex, head and
body (what renaming does not change) and the whole name, and how many records the log held at that save. At the
next save:

- any person in the same slot with the same fingerprint means **the same family** (births, deaths, renames);
- with no fingerprint match, people in the same slot with the same name are the same family only as a strict
  majority of the smaller family (names repeat; a look can change with Change Appearance);
- an heir the log named since the last save (a `New Generation` record, or a `Generation` record with `How: Heir ...`
  or `How: Adopt New Person`) who is at home now means **the same family**: Next Generation after the parents died
  and the children left home shares nobody with the recorded family, and is still the family (a founder is never an
  heir);
- nobody shared means **a new family**: the old `.txt` and `.dat` are moved aside as
  `Family Statistics.previous-family-<ticks>-<n>.txt` / `.dat` (never deleted, never over another file);
- nobody at home (on either side) gives nothing to compare: the same family, and the recorded family is kept;
- a `.dat` that is not a valid `VF FAMILY STATISTICS v1 game=1` file is **never the same family**: it is moved aside
  as `... .unreadable-<ticks>-<n>.dat`, never overwritten, and nothing of an unknown family is credited;
- a `.dat` that cannot be opened (another program holds it) writes nothing at all; the next save tries again.

## The files

- Every Family History file the log writer can make (up to 4,096) is read, one file at a time.

- Each file is written whole to `<name>.tmp`, flushed, then put in place in one step.
- A file open in another program is **never replaced**: the temporary file is removed and the old file stays. When
  only the statistics file is held, the state is still written and the next save writes the statistics.
- For a new family the old state is moved aside first and put back if anything after it fails, so a failed save
  leaves the next save to find the change again.
- The state file's first line is its version, `VF FAMILY STATISTICS v1 game=1`; another version is never read.

## How it is called

`vf1stats.dll` holds no game address and installs no hook. `vf1logs.dll` (Family History Log), which already reads the
family from the game, loads it while `settings.ini` says `[Patches] FamilyStatistics=1`, and only then chains
theGameState's Save vtable slot (0x4B5E6C, the stock 0x423790 or another companion's handler, as vf1revive.dll and
vf1skin.dll chain it). After a successful `Save(N)` for N = 1..5 (never the settings file 0 nor the backup N+20) it
hands `VF1Stats_AfterSave` the slot folder and the family at home (`native/vf1stats/family_stats_live.h`).

## Live checks still pending

- The file written at a real save, in the right slot folder, with the family's own numbers.
- A new family adopted in a used slot, Start Over, and Evict Family followed by a new family.
- The Save slot chained together with Revive (vf1revive.dll) and Skin Tones (vf1skin.dll).
