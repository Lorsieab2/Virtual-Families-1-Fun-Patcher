# One folder per save (owner #38): the inventory, the target layout and the routing rules

The owner asked for every file the patcher keeps about a save to sit in one folder per save, so a save's patcher
files can be found, copied or deleted together (Virtual Villagers did the same: its `docs/per-save-folders.md` and
`src/vv_save_layout.py`). This page is the Virtual Families 1 side: what is written per save today, where it goes,
what never moves, and the rules every reader and writer will follow. Each row was checked against the source; a
`file:line` names the line that builds the path or touches the file.

## 0. Short names

No patcher file or folder name repeats the game's, the patcher's or the kind's name. Both games use the same names
wherever they have the same file. S is save 1..5; n is the save file's number (S, and S+20 and S+40 for its older copies).
The long names of the sections below stay the names a file is KNOWN by (`key`, `short` translate); sections 1 to 6
describe the two longer layouts, which are still read.

    <save>\Patcher\Save S\<Kind>.dat              the save's own file
    <save>\Patcher\Save S\<Kind> n.dat            its older copies
    <save>\Patcher\Save S\Logs\History k.txt      the logs a player reads
    <save>\Patcher\Events\Written.dat             the Custom Events written in the game (every save's)
    <save>\Backups\YYYY-MM-DD HH-MM-SS Reason     the reason in one or two words

| Old name (below `Virtual Families 1 Patcher\Save S` or `Virtual Families 1 Patcher Data`) | Short name (below `Patcher\Save S`) |
|---|---|
| `<Kind>\Virtual Families<n>.ldw.dat`: Children, Revive, Skin Tones, Outfits, Item Slots, Event Mail, Time Skip, Last Names | `<Kind>.dat`, `<Kind> n.dat` |
| `Names\Virtual Families<n>.ldw.txt` | `Names.txt` |
| `Slot <S>.ini` | `Settings.ini` |
| `Custom Events\Written Events.dat`; `Written Custom Events.dat` | `Patcher\Events\Written.dat`; `Patcher\Events\Older.dat` |
| `Revive\Before Backfill <date>\Virtual Families<n>.ldw.dat` | `Patcher\Backfill <date>\Revive n.dat` |
| `Logs\Family History\Family History <k>.txt` | `Logs\History k.txt` |
| `Logs\Family Roster\Family Roster[ <k>].txt` | `Logs\Roster[ k].txt` |
| `Logs\Reconciliation\Virtual Families 1 Reconciliation - Save <S>.txt` | `Logs\Reconciliation.txt` |
| `Daily Changes\Daily Changes.dat` | `Daily Changes.dat` |
| `Statistics\Family Statistics.txt`, `.dat`, `.previous-family-<t>-<k>`, `.unreadable-<t>-<k>` | `Statistics.txt`, `.dat`, `.previous-t-k`, `.unreadable-t-k` |
| `Data\Original Looks\Original Looks - Save <S>.dat` | `Original Looks.dat` |
| `Data\Gender Presentation\Gender Presentation - Save <S>.dat` | `Gender.dat` |
| `Data\Head Look\...`, `Data\Custom Likes\...`, `Data\Sex Changes\Sex Changes - Save <S>.txt` | `Head Look.dat`, `Custom Likes.dat`, `Sex Changes.txt` |
| `Data\Number Names\Virtual Families 1 Number Names - Save <S>.dat` | `Number Names.dat` |
| `Data\Log Checks\Virtual Families 1 Log Decisions - Save <S>.json` | `Log Decisions.json` |
| `Data\Family Tree\Virtual Families 1 Family Tree - Save <S>.tree`; `... Family Tree Edits - Save <S>.json` | `Family Tree.tree`; `Tree Edits.json` |
| the same with ` (earlier family, kept <date>)` | `Old Tree <date>.tree`; `Old Edits <date>.json` |
| `Data\Family Tree\Pictures\...`; other exports in `Data\Family Tree` | `Pictures\...`; `Exports\...` |
| `Family Tree\Virtual Families 1 Family Tree - Save <S>[ - Page <k>]...` | `Family Tree\Tree[ - Page k]...` |

A helper file keeps its end beside its file: `.tmp`, `.unreadable-k.dat`, `.earlier-k.dat`, `.new-family.dat`,
`.new-family-k.dat`, `.other-k.dat`. A file of neither table that is found in an older layout keeps its own name and its
folders: below `Patcher\Save S` when it was in `Save S`, else below `Patcher\Other` or `Patcher\Other Saves`.

Backups: `<date>` (Back Up Saves), `<date> Before Restore`, `Before Rename`, `Before Speed`, `Before Copy`,
`Before Move` (a slot moved), `Before Names`, `Before Tones`, `Before Repair`, `Before Tidy` (before this move);
`<date> Replaced Save S` (what a copy or a move set aside); ` 2`, ` 3`... after the date when two are made in one second;
` tmp` while one is written and ` Part` when it could not be finished. Inside a backup, files whose path would still be
too long go in `Patcher Long` (`Index.txt` names them). Every old backup name is still listed, read and restored; a
restore writes the layout the save folder uses now.

Budget (`tests/test_short_names.py`): from the save folder, every live file is at most 60 characters and every file
inside a backup at most 100.

**Where a file is.** Three places: the short one, `Virtual Families 1 Patcher\Save S\...` and `Virtual Families 1 Patcher Data\...`. One router on each side,
`patcher/vf1_save_layout.py` (`route`) and `native/common/save_route.h` (`vf1_route_sidecar`, `vf1_route_place`), and both always give the same place:

- The short names are IN USE in a save folder once its `Patcher` folder is there (a real folder, not a link). Only the
  patcher makes that folder. Until then every answer is what sections 1 to 6 say.
- In use: a file is read AND written at the short place, unless only a longer place has it, or a longer place's was
  written last (a tie: the short one); then it is read and written there until the patcher moves it. So a DLL never
  leaves two copies of a file, of which the stale one could come back later. DLLs never move or delete a longer one.
- A link on the way to the short place: the longer places' answer, and the writer logs it (section 5 rule 1).

**The move** (`patcher/vf1_short_names.py`: when a game is patched, and Move Files to Save Folders... on the Tools tab). Refused, nothing
changed, while the game runs, and while any installed copy the patcher knows that uses the same save folder has a DLL
that does not carry the marker "Virtual Families 1 per-save routing, version 2" (that DLL would not find a moved file).
Then: the whole save folder is backed up (`<date> Before Tidy`); every file is copied to its short name through a
temporary file, read back and compared; only then the old ones are deleted, each only while it still has the bytes that
were copied; a second copy in another place only when the backup holds its very bytes. Any failure puts everything
back. If it is stopped halfway, every file is still found by the rules above, and the next run goes on. A file whose
short place is behind a link stays where it is. One Run Log line a file.

The rest of this page is from before the short names: where the files are until they are moved.

**The Python side routes (step 4).** No module but the router names `Virtual Families 1 Patcher Data`: each reader and
writer asks `place` (one file: `vf1_names.names_path`, `vf1_last_names.record_path`, `vf1_genealogy.children_sidecar_path`,
`vf1_skin_tones.sidecar_path`, `vf1_revive_backfill.sidecar_path`, `vf1_people_pictures`), and the tools that need both
places ask `places` / `kind_folders` / `data_kind` (`vf1_genealogy.children_rekeys`, `vf1_copy_slot.slot_files` and
`plan_copy`, `vf1_move_slot`, `vf1_delete_slot`, `vf1_log_tools._check_sidecars`, `vf1_save.file_owner`).
`older_place` (the older path itself) is only for what never moves: `Slot <S>.ini`, the Revive backfill's copies, a
copy's new Names file and a message's folder name. `tests/test_save_layout.py` scans every Python source for this, and
`tests/test_save_layout_callers.py` runs each kind of caller on a file in the save's own folder. The tables' Python
column names the callers (and their lines) as they were before this step.

Every routed write goes through one of six functions, and each calls `log_written` right after its file reads back as
written (section 5, rule 1): `vf1_names.write` (the Names file), `vf1_rename_family._write_atomically` (Rename Family,
Last Names' renames and the data files re-keyed with them), `vf1_log_tools._write` (Repair Saves & Logs),
`vf1_skin_tones._write_atomically`, `vf1_revive_backfill._replace` and `vf1_last_names.write` (the Last Names file).
So a writer of any kind that the router sent to the older place because of a link logs it, and a new writer that uses
one of them does too. The Run Log shows those lines (`vf1_patcher_gui.RouterLines`: a line logged on another thread,
a tool behind the "Please wait" window, waits for the next Run Log line). Copy and Move do not ask `route` for the
files they write; they refuse a link in the way instead. `tests/test_save_layout_callers.py` runs each of the six with
a link and without one.

**The native side routes (step 5).** Every DLL that keeps a save's file in the older layout asks the one shared router,
`native/common/save_route.h` (`vf1_route_sidecar`: the save file's path, the kind and the extension), which applies the
rules of section 5 exactly as `route` does, counting the length on the ANSI path the DLLs build: vf1kids, vf1revive
and vf1skin (`SidecarPath`), vf1fun's `outfits.inc` (`OutfitPaths`), `event_mail.inc` (`EvMailPaths`) and
`time_skip.inc` (`TimeSkipPaths`), vf1slots (`Paths`), vf1last (`LastNamesPath`) and vf1text's `names.inc`
(`NamesPath`). Each caller puts its helper files (`.tmp`, `.unreadable-<k>.dat`) beside the answer; an earlier family's
`.earlier-<k>.dat` (vf1slots, vf1last) is set aside in the older layout's folder whatever the answer (section 3).
An unreadable file's `.unreadable-<k>.dat` is never routed and never replaces anything (no MOVEFILE_REPLACE_EXISTING);
a set-aside that fails is never silent: `vf1_route_aside_failed` logs the file, Windows' error (its number and words)
and that the file was kept where it is, in the DLL's own log. The same goes for an earlier family's `.earlier-<k>.dat`
(vf1last's Last Names and Number Names files, vf1slots' list): `vf1_route_earlier_aside_failed` logs "The earlier
family's file ... could not be set aside ..." in vf1last.log or vf1slots.log. vf1last then starts the new family's
fresh file, `<save file>.new-family.dat` in the older layout's Last Names folder (never routed, never moved by "Move
Files to Save Folders...", like an `.earlier-<k>.dat`; the Number Names one beside its file), and reads and writes it
instead until the earlier family's file can be moved (the owner, 2026-12-17); a later family whose family before's fresh file is stuck too starts `<save file>.new-family-<k>.dat`, the newest always the family's. vf1stats (`.unreadable-<stamp>-<k>`) and
the looks DLLs (`.other-<k>.dat`) have no log of their own, so their set-asides are not logged.
When both layouts hold the file, a DLL that sets an earlier family's file aside sets aside each copy, routed again
after each (vf1slots at a save with nothing beyond the eight places, vf1last at a new family), and vf1kids, vf1revive
and vf1skin set aside, as a foreign one (`.unreadable-<k>.dat`), the other layout's copy their rotation never reached:
left there, the next load would route to it (PR #319).
Each writer asks the router for its temporary file too (`vf1_route_temp`, the native twin of the helper check,
`_link_at`, section 5 rule 1; `vf1_route_helper` gives the same answer from a whole route): beside its file, except
when the temporary file's own place in the save's own folder is itself a link: then it is written in the older place
(its folders made), moved over the file, and the writer logs the line `log_written` gives for that helper
(`vf1_route_note_at`). A save's own place that is too long to use still has its links looked at, so a writer logs a
link there as `log_written` does. A
native writer that the router kept in the older place because of a link logs the same line as `log_written`, in the
same words and with its paths relative to the save folder (`vf1_route_note`), in its own log (`<the DLL's name>.log`
beside it: the one vf1kids, vf1revive and vf1skin already keep; vf1fun, vf1slots, vf1last and vf1text start one
for it). Native readers log nothing either. With no save's own folder the
router asks one question and every DLL behaves exactly as before. The files with one long place
(`Slot <S>.ini`, Custom Events, the logs, the statistics, the looks, Number Names) are given to `vf1_route_place`. `tests/test_native_save_route.py` checks every caller and runs the router
on the real file system against `route`; each DLL's own emulated tests run it on moved files.

`<save>` is the game's save folder, `Documents\LDW\<exe name cut at its first dot>` (or the picked folder's
`LDW\<name>`; `native/common/save_folder.h`). `<save file>` is `Virtual Families<n>.ldw`: n = 1..5 is slot n's save,
n + 20 and n + 40 its two older copies (`docs/vf1-save-format.md` section 1.1; `patcher/vf1_save.py`
`slot_of_save_number` 444-452).

## 1. Inventory: the older layout, `<save>\Virtual Families 1 Patcher Data`

One folder shared by every save; each kind has its own subfolder and each file is named after its save file.
"Numbers" says which save files have one: `S` only, or `S, S+20, S+40` (the file follows the game's rotation).

| Kind (folder) | File | Numbers | Native writer: path, write, set aside, rotate | Native readers | Python readers and writers |
|---|---|---|---|---|---|
| (the folder itself) | `Slot <S>.ini` | S (1..5) | vf1fun `features.inc` PatcherDataFolder 67-75, SidecarPath 77-83 (`"\\Slot %d.ini"` 81), SaveVillageState 111 (WritePrivateProfileString) | `features.inc` LoadVillageState 85 | `vf1_save.file_owner` 468-472; `vf1_copy_slot.slot_files` 277; `vf1_move_slot.slot_of_relative` 140, target 160; `vf1_log_tools._check_slot_ini` 853-854 |
| `Children` | `<save file>.dat`, `.dat.tmp`, `<save file>.unreadable-<k>.dat` | S, S+20, S+40 | vf1kids `vf1kids.cpp` SidecarPath 585 (literal 596), EnsureFolders 609-623, WriteSidecar 672 (temp 706, replace 714), MoveAside 719 (727), RotateSidecars 852 (delete 869, S to S+20 873, delete 875) | `vf1kids.cpp` AfterLoad 796 | `vf1_genealogy` CHILDREN_FOLDER 46, `children_sidecar_path` 192-193 (read 555), `children_rekeys` 350 (361); `vf1_save.file_owner` 473; `vf1_copy_slot` DATA_FOLDERS 260, `slot_files` 269-289; `vf1_move_slot.slot_everything` 115-122; `vf1_delete_slot._discover` 137; `vf1_log_tools` SIDECARS 156-160, `_check_sidecars` 746; `vf1_last_names._plan_files` 801 (836-842); `vf1_rename_family` 423; `vf1_game_speed` 450, 601; `vf1_save_backup._rematch_children` 608 (621) |
| `Revive` | the same three names | S, S+20, S+40 | vf1revive `vf1revive.cpp` SidecarPath 437 (448), WriteSidecar 516 (540, 548), MoveAside 552 (559), RotateSidecars 670 (684, 687, 689) | `vf1revive.cpp` AfterLoad 617 | `vf1_revive_backfill` FOLDER 56, `sidecar_path` 115-116 (553), its copies `Revive\Before Backfill <date>\` 619-624; `vf1_genealogy` REVIVE_FOLDER 47, `children_rekeys` 361; `vf1_save.file_owner` 481; `vf1_log_tools` SIDECARS 156-160, 1270, 1284; and every Children reader above that loops over the kinds |
| `Skin Tones` | the same three names | S, S+20, S+40 | vf1skin `vf1skin.cpp` SidecarPath 2663 (2674), WriteSidecar 2749 (2779, 2787), MoveAside 2791 (2798), RotateSidecars 2904 (2910, 2913, 2915) | `vf1skin.cpp` AfterLoad 2848 | `vf1_skin_tones` FOLDER 80, `sidecar_path` 244-247 (S 359, S+20 368); `vf1_people_pictures` SKIN_FOLDER 1203, `skin_file` 1206-1210; `vf1_genealogy` SKIN_FOLDER 48; `vf1_save.file_owner` 489; `vf1_log_tools` SIDECARS 156-160 |
| `Outfits` | `<save file>.dat`, `.dat.tmp`, `.unreadable-<k>.dat` | S | vf1fun `outfits.inc` OutfitPaths 259 (267), OutfitMoveAside 274, OutfitsAfterSave 311 (temp 327) | `outfits.inc` OutfitsAfterLoad 288 | `vf1_people_pictures` OUTFITS_FOLDER 1137, `outfit_sidecar` 1144-1147; `vf1_save.file_owner` 511; `vf1_copy_slot` DATA_FOLDERS 260 |
| `Item Slots` | `<save file>.dat`, `.dat.tmp`, `.unreadable-<k>.dat`, **`.earlier-<k>.dat`** | S | vf1slots `vf1slots.cpp` Paths 462 (`"\\Item Slots"` 473), MoveAside 482 (496), AfterSave 548 (earlier 559, folders 567-568, temp 570, replace 577) | `vf1slots.cpp` AfterLoad 507 (517) | `vf1_save.file_owner` 519; `vf1_copy_slot` ITEM_SLOTS 137, DATA_FOLDERS 260 |
| `Event Mail` | `<save file>.dat`, `.dat.tmp`, `.unreadable-<k>.dat` | S | vf1fun `event_mail.inc` EvMailPaths 158 (166), EventMailAfterSave 395, EvMailWrite 408 (temp 417, replace 424), set aside with OutfitMoveAside 278, 307, 370 | `event_mail.inc` EventMailAfterLoad 335 | `vf1_genealogy` EVENT_MAIL_FOLDER 49, `children_rekeys` 361; `vf1_save.file_owner` 529; `vf1_copy_slot` EVENT_MAIL 134 (moved and deleted, never copied) |
| `Time Skip` | `<save file>.dat`, `.dat.tmp`, `.unreadable-<k>.dat` | S | vf1fun `time_skip.inc` TimeSkipPaths 389 (397), TimeSkipAfterSave 447 (temp 470, replace 477), set aside 422, 426 | `time_skip.inc` TimeSkipAfterLoad 406 | **none** (Copy, Move, Delete and `file_owner` do not know it yet: plan step 0) |
| `Last Names` | `<save file>.dat`, `.dat.tmp`, **`<save file>.earlier-<k>.dat`** | S | vf1last `vf1last.cpp` LastNamesPath 313 (`"\\Last Names\\"` 322), WriteOut 531 (temp 539, replace 546), NewFamily 911 (earlier 921-930) | `vf1last.cpp` 374 | `vf1_last_names` FOLDER 58, `record_path` 271-272 (332, 347, 1016); `vf1_log_tools._check_last_names` 790-791, 981; `vf1_save.file_owner` 504; `vf1_copy_slot` LAST_NAMES 135-136 |
| `Names` | `<save file>.txt`, `.txt.tmp` | S | vf1text `names.inc` NamesPath 80 (`"\\Names\\"` 90), WriteBook 251 (folders 275-276, temp 279, replace 286) | `names.inc` 176 | `vf1_names` FOLDER 40, `names_path` 56-57; `vf1_rename_family.stored_name` 349 (356); `vf1_last_names` 1014-1020; `vf1_log_tools._check_names` 673-674, 976; `vf1_save.file_owner` 497; `vf1_copy_slot` 523 |
| `Custom Events` | `Written Events.dat` | **every save** | vf1fun `custom_events.inc` CeWrittenPath 146 (`"\\Custom Events"` 149, 151; the older `Written Custom Events.dat` 155-170) | the same | none |

## 2. Inventory: already per save, `<save>\Virtual Families 1 Patcher\Save <S>`

`vf1_genealogy.slot_root` 187-189. Copy, Move, Delete and Back Up Saves already carry this folder whole.

| File | Writer | Readers |
|---|---|---|
| `Logs\Family History\Family History <k>.txt` | vf1logs `vf1logs.cpp` kSaves 501, SlotRoot 503-509, HistoryFile 511-517 | `vf1stats/family_stats.h` FsLogPath 299; `vf1_family_history` 119; `vf1_reconcile` 262; `vf1_rename_family` 436; `vf1_backup_details` 111-113 |
| `Daily Changes\Daily Changes.dat` (and `.tmp`) | `vf1logs.cpp` DailyPath 1168-1175 | the same |
| `Statistics\Family Statistics.txt`, `.dat` | `vf1logs.cpp` StatisticsAfterSave 2709 (SlotRoot 2712) hands the root to `vf1stats/family_stats.h` FsPath 717-720, FsAfterSave 722 (726-729) | `vf1_log_tools._check_statistics` 825-826 |
| `Data\Original Looks\Original Looks - Save <S>.dat`, `Data\Gender Presentation\...`, `Data\Head Look\...`, `Data\Custom Likes\...` (and `.tmp`, `.other-<k>.dat`) | `vf1looks/looks_common.h` DataPath 193-202 (temp 239, `.other-` 273); kinds in `vf1origlook.cpp` 22, `vf1gender.cpp` 27, `vf1headlook.cpp` 23, `native/shared/custom_likes.h` | `vf1_looks_files.path` 37-38 |
| `Data\Sex Changes\Sex Changes - Save <S>.txt` | `vf1gender.cpp` 222 | `vf1_sex_changes.path` 42-44 |
| `Data\Family Tree\...` (the `.tree` file, the edits, exported and pasted pictures) | `vf1_family_tree.data_folder` 1543-1545; `vf1_tree_memory` 44 | the Family Tree Maker |
| `Family Tree\...` (the page, pictures and report) | `vf1_family_tree.reports_folder` 1548-1550 | the Family Tree Maker |
| `Logs\Reconciliation\...` | `vf1_reconcile` 538 | the same |
| `Backups\Replaced by copy <date>\...` | `vf1_copy_slot` REPLACED 131 | nothing (kept for the player) |

Start Over and a new family wipe this folder: vf1logs `vf1logs.cpp` DeleteTree 1378-1412 and WipeSlot 1414-1424
(called at 1718 and 2589) delete everything in it except any `Backups` folder and every picture (IsPicture 1373).
Nothing in `Virtual Families 1 Patcher Data` is touched by it today.

## 3. Not per save, never moved (between the two longer layouts; section 0 gives them short names too)

- `Virtual Families0.ldw` (the options file), `ldwLog.txt` and `ldwLog <n>.txt` (vf1gamelog), the saves themselves.
- `Virtual Families 1 Patcher Data\Slot <S>.ini` (owner's answer: leave it).
- `Virtual Families 1 Patcher Data\Custom Events\Written Events.dat` (every save's).
- `Statistics`, `Daily Changes`, `Family Tree` and `Logs` stay where they are inside `Save <S>` (owner's answer).
- Every DLL's own log (`vf1kids.log` and the others), beside the DLLs in `Virtual Families 1 Patcher Files`.
- The earlier family's files, promised never to be deleted: `Item Slots\<save file>.earlier-<k>.dat` and
  `Last Names\<save file>.earlier-<k>.dat`. They stay in the older layout, where no wipe reaches them.
- The Revive backfill's copies, `Revive\Before Backfill <date>\...` (several saves' files in one folder).
- `Backups` (the save folder's own and any inside `Save <S>`).

## 4. The target layout

    <save>\Virtual Families 1 Patcher\Save <S>\Data\<Kind>\<today's file name>

`<Kind>` is the folder name from section 1 (`Children`, `Revive`, `Skin Tones`, `Outfits`, `Item Slots`, `Event Mail`,
`Time Skip`, `Last Names`, `Names`) and the file keeps its name, older copies included: slot 1's
`Virtual Families21.ldw.dat` (its first older copy) goes to `Save 1\Data\Children\Virtual Families21.ldw.dat`. A helper
file (`.tmp`, `.unreadable-<k>.dat`) goes with its file. The path is 7 characters longer than today's.

## 5. The routing rules (`patcher/vf1_save_layout.py`)

`per_save_place(old)` maps an older-layout path to its place in the save's own folder (names only, nothing is read),
or None when it does not move (section 3, or not a save's file). `route(old)` is the one place to read AND write it:

1. A new place that does not fit MAX_PATH is never used: the older one stays (see "Fits"). Nor is one with a link
   (a junction or a symbolic link) on the way from the save folder down to it, the file itself included
   (`link_in_the_way`): it is outside the save folder. A helper file's own place that is a link counts too, even
   when its file is ordinary: that helper is then written in the older place (and logged, below), while its file
   stays where it is. A reader uses the older place; a writer that builds a path in
   the save's own folder by hand asks `link_in_the_way` first, and refuses and logs it.
   A writer that asked `route` writes the older place, never through the link, and logs it (main PC, 2026-12-15):
   right after each write it calls `log_written(path)`, which logs one line when a link is why the file is in the
   older place, its paths relative to the save folder, and nothing otherwise:
   `A link (a junction or a symbolic link) was found at Virtual Families 1 Patcher\Save 3\Data\Children, so Virtual
   Families3.ldw.dat was written in the older place, Virtual Families 1 Patcher Data\Children, instead.`
   The line goes to the logger `vf1_save_layout` (`LOG`), which the patcher's Run Log shows; stderr when nothing shows
   it. A reader logs nothing: `route` cannot tell a reader from a writer (writers ask it too), readers run at every
   check and window, so a line per read would repeat endlessly, and a reader only reads inside the save folder.
2. Only the older place has the file: the older place.
3. Only the new place has it: the new place.
4. Both have it (an older patch wrote after the move, or a backup was restored): the one written last; a tie, the new.
5. Neither has it: the new place once the save's own `Data\<Kind>` folder exists (the move made it), else the older
   place. A folder that exists but is empty therefore takes the next file.

Rule 5 differs from Virtual Villagers (which always picks the new place): here the Python side switches to the
router (step 4) before the DLLs do (steps 5 and 6), so until the player moves a kind no file may start in a place an
older DLL does not read. The same rule is how a "log" folder is routed in Virtual Villagers ("the new folder once it
exists"); Virtual Families has no logs in the older layout, so there is nothing else to route.

`both_places(old)` lists every place the file is, older first, for the readers that must see both (Copy, Move,
Delete, the checks); a new place with a link on the way is not one of them. A writer that changes a file found in
both places changes only the one the router reads: changing both would write the other one last, and the router
would then read it.

**Fits.** A helper file goes where its file goes, so the path checked is the file's own (`Virtual Families1.ldw.dat`
for its `.tmp`). A path fits when its length plus 32 (room for the longest helper name) is below MAX_PATH (260), its
length being the longer of its UTF-16 units (a character outside the Basic Multilingual Plane counts 2, as Windows
counts it) and its bytes in the ANSI code page (the DLLs build these paths as ANSI strings). The native router must
count the same way, so both sides always pick the same place. In a backup a file is read where it is, whatever the
length of the backup's own path for it (`place` given the backup's Long Paths map).

## 6. Decisions (main PC, 2026-12-13)

- Approved: the shared router in every sidecar DLL, with a Virtual Families marker string (not Virtual Villagers'
  literal, which the log DLLs already contain): `vf1_route_marker`, "Virtual Families 1 per-save routing, version 1" (2 since the short names)
  (`native/common/save_route.h`), in every DLL that writes a routed file.
- Start Over and a new family delete the moved sidecars, as Virtual Villagers does, but NEVER the "earlier" files
  (they never move, section 3).
- A wipe keeps the `.unreadable-<k>.dat` files too, as it keeps the "earlier" files (each DLL promises "never
  deleted"); they move with their file, so a wipe inside `Save <S>` must skip them.
- File names are kept. `Slot <S>.ini`, Statistics, Daily Changes and the Family Tree stay where they are.
- The move tool writes one Run Log line per file and one Repairs Made record per save.
- Copy leaves an in-progress Time Skip out (as it does Event Mail) and says so in its report.
