# Number Duplicate Names Automatically (`NumberNamesAutomatically`, vf1numbers.dll)

A port of the Virtual Villagers Fun Patcher's "Number villagers who share a name automatically" (VV main 81623812 and
later: `src/vv_number_names.py`, `native/vvfp_number_names/vvfp_number_names.c`,
`tests/test_auto_number_names.py`). The owner, 2026-10-20, for the Virtual Villagers patcher: numbering villagers who
share a full name ("Chip Kenobi I", "Chip Kenobi II", ...) "must be ON BY DEFAULT", done automatically "so names are
numbered in the game and in every log", and "a new namesake gets the next free number after the highest ever used
for that name (including dead/gone holders in the logs)".

For the Virtual Families patchers the owner decided, 2026-12-17, "Off by default": the patch row is off in Default
Patches, and Owner's Defaults and Select All Patches tick it. With the row off, `vf1last.dll` never loads
`vf1numbers.dll` (a settings.ini without the `NumberNamesAutomatically` line reads as off), so no baby is numbered.

## What it does

| Rule | Where |
|---|---|
| A baby named like a living family member (their name without its numeral: "Chip Kenobi II" is a Chip Kenobi) takes the next number after the highest such a family member holds, an unnumbered one counting as I | `native/vf1numbers/number_names.h` NnNext |
| A number the save's Number Names file keeps for the name (a dead or gone namesake's) counts like a living one's, even with no living namesake | NnRecorded |
| Each number given is added to the file at once; Repair Saves & Logs' Number duplicate names adds every number the family tree shows once it has numbered | NnGiven; `patcher/vf1_number_names.py` used_after, file_after; `vf1_log_tools._kind_number_names` |
| Repair Saves & Logs never gives a number the file keeps | `vf1_number_names.pending` (taken_names) |
| The number is given right after the baby's last name, before the Family Tree, the Family History log or Skin Tones sees the name | `native/vf1last/vf1last.cpp` GiveBorn -> NumberBorn |
| Everyone else at home and living counts (present, not left home, health above 0) | NumberBorn |
| An earlier twin or triplet of the same conception counts too, though Impregnate spawns every baby not present until the delivery (twins named alike: the second is numbered); no other slot that is not present counts | NumberBorn, ConceptionHook (Siblings) |
| The family member who already had the name keeps it until Repair Saves & Logs makes them "I" (in the save and every log, backed up first) | the Repair row |
| A name already ending in a numeral is left as it is; so is a numbered name that does not fit (18 bytes, or 1,200 with Render Unicode with In-Game Fonts or Use Unicode Font, the save then keeping the short form) | NnNext; NumberBorn |
| The save's own setting: "auto<TAB>off" in its file keeps every baby's name (no file, or no such line: on) | NnAutoOn; `vf1_number_names.read_auto` |
| Repair Saves & Logs' "Number family members who share a name automatically" tick is that setting: on, the Number duplicate names row is held ticked while there is something to number; off, a tick the setting made is taken back and the player's stays; kept when Repair is pressed, after the save folder's backup even when it is the only change (refused while the game runs; the numbers the file keeps are kept) | `vf1_patcher_gui.auto_number_tick`, `_show_repair_checklist`; `vf1_log_tools.save_number_auto`, `back_up` |
| A 7th to 28th child of Up to 28 Children is numbered too, through CFamilyTree::ChangeName as their last name is | `vf1last.cpp` PutName |

## The file

`<save folder>\Virtual Families 1 Patcher\Save <N>\Data\Number Names\Virtual Families 1 Number Names - Save <N>.dat`,
UTF-8: `VF1 NUMBER NAMES v1`, then `auto<TAB>on` or `auto<TAB>off`, then `used<TAB><name without its number><TAB><n>`
lines. It lives in the save's own folder, so Copy, Move and Delete Player Slot and Back Up Saves carry it with the
slot's other files (Copy renames its "- Save <N>"). A file whose first line is not the header is never replaced. A new
family in the slot moves the earlier family's file aside as `<name>.earlier-<k>.dat`, as vf1last.dll does with the
Last Names file, even while the setting is off (turned on again later, the new family starts with no used numbers and
the default `auto<TAB>on`). When that move fails (the file held open, access denied), the new family starts a fresh
file beside it, `<name>.new-family.dat`, used instead while it is there (by vf1numbers.dll through vf1last.dll, and by
the patcher), as the Last Names file's (docs/LAST_NAMES.md: the next numbered one, `<name>.new-family-<k>.dat`, when the family before's fresh file cannot be moved aside either; the newest is the family's; the note beside vf1last.dll); the earlier family's file is left exactly as it was.

## The DLLs

`vf1numbers.dll` holds no game address and installs no hook, as the Virtual Villagers patcher's "VVFP Number
Names.dll": the DLL that names a baby, `vf1last.dll`, loads it from its own folder while settings.ini says `[Patches]
NumberNamesAutomatically=1` (the manifest installs it only then) and calls `VF1Numbers_Next(file, name, living,
count)`, `VF1Numbers_Numeral(number, out, cap)` and `VF1Numbers_Given(file, name, number)`, with names in UTF-8.
`number_names.h` is word for word the Virtual Families 2 patcher's (`runtime/native/b200numbers`), but for its header.

## Differences from the Virtual Villagers patcher, and why

* **A patch setting of its own**, needing Family Members Have Last Names (the main PC, 2026-12-13). The Virtual
  Villagers patcher ships its DLL inside the Births log feature (the companion that writes the Birth record calls it);
  Virtual Families has no such Births bundle, and its rule is one feature per DLL and per setting, so the numbering
  is its own DLL behind its own setting, and the DLL that names a baby, vf1last.dll, asks it.
* **The per-save tick is the Virtual Villagers patcher's** ("Number villagers who share a name automatically" in
  Repair Saves & Logs, here "Number family members..."): the same file line, the same hold of the Number duplicate
  names row (auto_number_tick, ported), kept after the repairs. As there, Repair with only the tick changed is a
  Repair all the same (the main PC, 2026-12-13: Virtual Families matches the Virtual Villagers patcher here): the
  save folder is backed up first, then the setting is kept, and the report and the Run Log give both. Repair with
  nothing ticked and the tick unchanged backs up too and reports the backup, as the Virtual Villagers Repair does;
  with only answers to the reconciliation's questions, the backup comes first and then the answers are kept.
* **Numbered at the conception**, where Virtual Families 1 names its babies (CVillager::Impregnate), not at the
  delivery.
* **A 7th to 28th child (Up to 28 Children) is numbered too** (the main PC, 2026-12-13), with no new executable
  site: such a child has no Family Tree record, so vf1last.dll renames them through CFamilyTree::ChangeName 0x481C20
  (already used for their last name). ChangeName first looks for their record (FindPeepRecord 0x4817B0) and, finding
  none, returns before its pass over the previous generation (0x481C30: that pass matches by name alone and would
  rename a namesake), so only vf1kids.dll's hook on it, which keeps the child's own entry, sees the new name.
* **The save not known yet** (no slot): only the living count and nothing is written; the Virtual Villagers DLL also
  checks that no save of the game has its setting off.
* **Repair writes the file only when it numbers someone** (as one of the Repair's own changes, backed up and put back
  with the rest); the Virtual Villagers patcher also writes it quietly when there is nothing to number.
* **No number is ever taken out of the file**: the Virtual Villagers patcher takes one out when it takes off a number a
  looks or title change gave ("it was never given", vv_number_names.py take_numbers_off), which is not ported.

## Tests

* `tests/test_number_names_dll.py`: the manifest row, no game address in the new DLL, vf1last.dll's call order; the
  native harness (`native/vf1numbers/numbers_harness.cpp`, built by `native\build_numbers.bat harness`); and the REAL
  vf1last.dll on the REAL vanilla executable in Unicorn with vf1numbers.dll stood in for
  (`tests/last_names_scenarios.py` NumbersStandIn).
  A 7th child (AddOffspring recording nothing) is numbered through ChangeName and the record is left alone.
* `tests/test_number_and_cut_names.py`: the file, the numbers never given twice, the Repair row writing it, the
  per-save tick (auto_number_tick, save_number_auto, the checklist holding the row and keeping the setting, and Repair with only the tick changed backing the save
  folder up first).
