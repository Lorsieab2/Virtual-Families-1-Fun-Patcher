# The Family History log (vf1logs.dll): every record, where it is written, and how each event is seen

One log, the **Family History**, of every family event Virtual Families 1 has, for the Family Tree Maker (the save
forgets a spouse who leaves or dies before any child, every earlier spouse, twins and triplets, causes of death and
how anyone joined or left). The patch **Family History Log** (setting `FamilyHistory`, a Main Patch, on by default
since 26 October 2026, ticked by Select All Patches) installs its own DLL, `vf1logs.dll`, which writes each event as it happens, from the
game's own memory and with the game's own words (the executable's string table, read at run time with `GetString`:
"Male", "Female", "Nursing", the six causes of death 0x507..0x50C, "{name} is going to college!", "New Generation",
every e-mail subject and pop-up title). The layout is the Virtual Villagers Fun Patcher's records (its Births,
Deaths, Arrived and Island Events records), with family words. In Virtual Families the game's random events are
**Random Events**, each an **Email Event** or a **Popup Event**.

## The file (per save slot, beside the save)

    <save folder>\Patcher\Save <N>\Logs\History <k>.txt

It opens with `Family: <family name> (Save <N>)`. Each record is a heading `[YYYY-MM-DD HH:MM:SS] <Kind> <n>`
(numbered per kind across all files, as the Virtual Villagers logs number theirs), its `  Label: value` lines (a
family member's own lines one step further in), then a blank line. A family member is written as the Virtual
Villagers patcher writes a villager: the name, then the age (in years), sex, head and body. Nothing is rewritten;
after 2000 records the next one opens file `<k+1>`. The slot is theGameState+0x1B188 (the Load argument at a load).

The read-only reconciliation (`patcher/vf1_reconcile.py`, run by every family picker) reads the files in their
numbered run and follows each family member a record names with their looks into the save or its Family Tree; a
Death, Left Home or Divorce record explains only the family member whose name and looks it gives. A file missing
from the run (`Family History 3.txt` with no `2`) is listed, as its later files are never read. It writes only its
report, `Patcher\Save <N>\Logs\Reconciliation.txt`;
this log is never changed by it.

## Every record

```
[2026-10-24 12:34:56] Conception 1        [2026-10-24 12:34:56] Birth 1
  Mother: Ann                               Child: Cid
    Age at conception: 26                     Sex: Male
    Sex: Female                               Head: 3
    Head: 3                                   Body: 4
    Body: 4                                 Mother: Ann
  Father: Bob   (or "Father: (unknown)")      Head: 3
    Age at conception: 27                     Body: 4
    Sex: Male                               Father: Bob   (or "Father: (unknown)")
    Head: 7                                   Head: 7
    Body: 8                                   Body: 8
  Babies Nursing: 2                         Born as: Single birth | Twin | Triplet
  Generation: 1                             Generation: 1

[...] Death 1                             [...] Marriage 2
  Name: Bob                                 Family member: Ann
  Age at death: 27                            Age: 26
  Sex: Male                                   Sex: Female
  Cause of death: Old age                     Head: 3
  Head: 7                                     Body: 4
  Body: 8                                   Married: Carl
  Family role: Parent (married in)            Age: 29
  Generation: 1                               Sex: Male
  Current spouse of Ann: (none)               Head: 5
                                              Body: 6
[...] Divorce 1                             Remarried: yes                       (a remarriage only)
  Family member: Ann                        Earlier spouse: Bob (died|divorced)  (a remarriage only)
    Sex: Female                             Current spouse of Ann: Carl
    Head: 3                                 Generation: 1
    Body: 4
  Divorced: Bob                           [...] Arrived 1
    Age: 27                                 Name: Wren
    Sex: Male                               Age at arrival: 3
    Head: 7                                 Sex: Female
    Body: 8                                 Head: 3
  How: Divorce Spouse                       Body: 4
  Current spouse of Ann: (none)             How: Adopted (Popup Event: The Little Visitor)
  Generation: 1                                  | Adopted (Adopt Outside Child) | Spawn Child (then "  Parents:",
                                                   "    Mother: Ann", "      Head: 3", "      Body: 4", "    Father: ...")
[...] Left Home 1                           Family role: Child
  Name: Eve                                 Generation: 1
  Age: 19
  Sex: Female                             [...] Random Event 1
  Head: 3                                   Popup Event: The Little Visitor     (or "Email Event: Subject: Tax Audit")
  Body: 4                                   Choice: A                           (an event with choices: A or B)
  What happened: Eve is going to college!   Generation: 1
     | Left home with The Talent Scout (Popup Event)
     | Sent to Boarding School | Left the house (Popup Event: <title>)

[...] Generation 1 / New Generation 1 / Generation 2
  Name: Ann
  Age: 26
  Sex: Female
  Head: 3
  Body: 4
  How: Founder (adopted and started the family) | Founder (after the eviction) | Heir (inherited the house)
     | Adopt New Person
  Removed: 3 files (...) / Kept: ...    (a new family over an earlier family's files, not after Start Over)
  Generation: 1
  Note: Generation 1 of the family after the eviction (...)    (after an eviction only)

[...] Roll the Dice 1          [...] Evict Family 1                  [...] Start Over 1
  Cost: $500                     Family members: Ann, Bob              The earlier family's history was cleared.
  Popup Event: Adoption Day      Generation: 1                         Removed: 12 files (the logs, ...)
  Generation: 1                                                        Kept: the Backups folder and 2 pictures
                                                                       Not removed: 1 file (...)   (only when one was)

[...] Revived 1               (vf1fun's Revive a Family Member, with vf1revive.dll: docs/REVIVE.md)
  Name: Ola
  Age: 18                        (the age they came back at; Sex, Head and Body follow)
  Age at death: 71
  How: Revive a Family Member
  Returned as: Child | Parent | Spouse | Family member (not in the Family Tree)
  Family role: (not in the Family Tree)
  Generation: 1

[...] Appearance changed 1     (Skin Tones' Change Appearance, with vf1skin.dll: docs/SKIN_TONES.md)
  Name: Ola
  Age: 18                        (Sex, Head and Body follow)
  Old skin tone: Copper          (Default/Base Game -- the game's own skin --, Porcelain, Fair, Light golden,
  New skin tone: Default/Base Game  Light olive, Copper, Warm brown, Medium brown, Deep brown, Dark, Ebony)
  How: Change Appearance
  Generation: 1

[...] Appearance changed 2     (Skin Tones' first tone for someone already in the house, once per person)
  Name: Bob                      (Age, Sex, Head and Body follow)
  Old skin tone: (none)
  New skin tone: Light olive
  How: First seen
  Generation: 1

[...] Appearance changed 3     (vf1fun's Change Appearance, Gender Presentation; vf1gender's Change sex)
  Name: Bob
  Old head: 7                    Old body: 8   New head: 9   New body: 8
  Old sex: Male                  New sex: Male
  How: Change Appearance | Change Appearance (random look) | Gender presentation on | Gender presentation off
     | Change sex | Reset to original
  Generation: 1

[...] Career changed 1         (the game changed a career: work, an item, an event)
  Name: Bob                      (Age, Sex, Head and Body follow)
  Old career: Soup Taster, Beginner
  New career: Soup Taster, Novice
  How: Popup Event: Professional Career Training     (only when an event did it)
  Generation: 1

[...] Values changed 1         (one of vf1fun's actions on a family member: only the values it changed)
  Name: Ann
  Age: 26 -> 30                  (also Health, Happiness, Energy, Fed: "<old> -> <new>")
  Old career: Soup Taster, Beginner    (when the same action changed the career)
  New career: Soup Taster, Practiced
  Likes: running -> running, cooking   (Dislikes, Illnesses: cured, Cost: $750: what the action did)
  How: Set exact values | Set Age to 18 | Add Running Like | <a villager cheat> | <a paid service>
  Generation: 1

[...] Cheat 1                  (vf1fun's cheats and stores: one record per button, what it changed)
  Cheat: Money and Food Cheats | Flea Market | Store, Achievement and Collection Cheats | House and Yard
     | Special Upgrades | Owned Upgrades | Family: Marriage, Babies and Children
  Money: $1000 -> $11000         (each change on its own line: "Bought: Cola for $5", "Turned on: ...",
                                  "Marriage candidates: Opposite sex -> Either")
  Generation: 1

[...] Time Warp 1              [...] Achievement unlocked 1
  Cost: $5000                    Patcher achievement: Big Family
  Age units added: 61 (3 years)  Generation: 1
  Generation: 1

[2026-10-24 15:00:00] Daily changes 1    (once a game day: a family member whose health or sickness changed on its own)
  Name: Bob
  From: 2026-10-24 12:00:00      (" (arrived)" when the day began when they came)
  To: 2026-10-24 15:00:00        (" (last seen)" for someone gone: died and taken away, left home)
  Game days: 3                   (only when the save ended more than one game day: time away, a Time Warp, a time skip)
  Age: 27
  Sex: Male
  Head: 7
  Body: 8
  Health: 90 -> 80               (two lines when a feature's own record changed it that day: before it, and after)
  Became sick: 2026-10-24 12:30:00        (or "between <time> and <time>": found after a load, in the time away)
  Recovered: 2026-10-24 14:00:00
  More sickness changes that day: 2       (beyond the first eight)
  Changed by: Everyday life
  Generation: 1

[...] Collected together 1     (All Children Collect Together: one record per child dropped on a collectible)
  Name: Ann                      (the dropped child, who picks it up as the game always did; Age, Sex, Head
  Item: Old Coins, common 3       and Body follow. The item by the Game Mechanics page's name: Old Coins, Nuts
  Collected by: Ann (new in the collection)              and Twigs, Picture Pieces or Bugs; common, uncommon
  Collected by: Bob (a duplicate, sold online for $5)    or rare; 1-4. Every child is credited at the drop, the
  Collected by: Cid (a duplicate, sold online for $5)    dropped one first; nobody is paid for it again later)
  How: All Children Collect Together
  Generation: 1

[...] Family Renamed 1         (written by Rename Family on the Tools tab)
  Old name: Smith
  New name: Brand New

[...] Family Copied 1          (written by Copy Player Slot at the end of the copy's newest file)
  Copied from: Save 1
  Old name: Smith
  New name: Smith Two

[...] Family Moved 1           (written by Move Player Slot at the end of the moved family's newest file)
  Moved from: Save 1
  Moved to: Save 4
  Family: Smith

[...] Last names given 1       (the Last Names window; "Last name rules changed" when only a rule changed)
  Family member: Ann Smith
    Old name: Ann                (and "Old own rule: ..." / "New own rule: ..." when their own rule changed)
    Age: 26                      (Sex, Head and Body follow)
  Old family rule: From the father   (when the family's rule changed)
  New family rule: 50:50
  One first name: Mary Ann           (the window's "is a last name" tick was cleared; "A first and a last name: Mary
                                      Ann" when it was ticked again)
  How: Last Names window
  Generation: 1

[...] Repaired 1               (Repair Saves & Logs, once everything is written and checked again)
  Repair: Reset values the game cannot hold
    Changed: Ann: health -5, which the game keeps within its range; reset to 0
  How: Repair Saves & Logs
  Backup: 2026-12-06 10-00-00 Before Repair
  Generation: 1

[...] Backup restored 1        (Restore Saves: at the end of each changed slot's log as restored)
  Restored from: 2026-12-01 09-00-00 Before Rename
  Restored: Save 1               (or "the whole save folder")
  The saves before the restore: 2026-12-06 10-00-00 Before Restore
  How: Restore Saves
  Generation: 1

[...] Game speed changed 1     (the Game Speed window)
  Old speed: Normal
  New speed: Paused
  How: Game Speed window
  Backup: 2026-12-06 10-00-00 Before Speed
  Generation: 1

[backfilled, no date] Family Tree 1      (an existing family's first load, once: what the save's tree holds)
  Parent: Ann                    (Sex, Head, Body one step in; "    Died: yes" for a slot of -1)
  Parent (married in): Bob
  Child: Cid
  Current spouse of Ann: Bob     (the newest generation, both alive)
  Generation: 1
  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, causes, twins or earlier spouses)

[backfilled, no date] Birth 7            (Repair Saves & Logs: a family member with no record of how they joined, when
  Child: Dee                              the save says it (the log was off then); each kind numbered on from its
    Sex: Female                           highest. Born: their own record names the mother; the father's name is never
    Head: 13                              kept, nor whether they were a twin or a triplet)
    Body: 14
  Mother: Ann
    Head: 3                      (as the child's own record keeps her)
    Body: 4
  Father: (unknown)
  Generation: 1
  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date, father, twins or triplets)

[backfilled, no date] Arrived 2          (their own record names no parents: adopted; by which event is not kept)
  Name: Eli
  Sex: Male
  Head: 5
  Body: 6
  How: Adopted                   (or "Spawn Child", with its "  Parents:", when it names the couple)
  Family role: Child
  Generation: 1
  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date or age)

[backfilled, no date] Marriage 2         (the spouse the Family Tree holds for a generation, beside the parent they
  Family member: Ann                      married)
    Sex: Female
    Head: 3
    Body: 4
  Married: Bob
    Sex: Male
    Head: 7
    Body: 8
  Generation: 1
  Note: Recorded afterwards (from the save's Family Tree: no date, ages or earlier spouses)

[backfilled, no date] Death 3            (Repair Saves & Logs: a family member the save's Family Tree shows dead,
  Name: Cal                               slot -1, with no Death record in the family's part of the log; numbered
  Sex: Male                               on from the log's highest Death record)
  Head: 11
  Body: 12
  Family role: Child             (their place in that generation's Family Tree record: Parent, Parent (married in)
  Generation: 1                   or Child; the generation is the record's)
  Note: Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)

[...] Death 4                             (a mother who died expecting: the babies lost with her, the Virtual
  Name: Ann                                Villagers patcher's line; Repair Saves & Logs adds it to an older
  Age at death: 26                         Death record the save or the log proves, before its Head line)
  Sex: Female
  Cause of death: Disease
  Nursing: yes, 2 babies (never born: lost with their mother)     ("1 baby" for one)
  Head: 3
  Body: 4
  Family role: Parent
  Generation: 1

[...] Lost before birth 1                 (right after her Death record: the Virtual Villagers patcher's record of
  Mother: Ann                              the babies, never born; Repair Saves & Logs adds it, as
    Head: 3                                "[backfilled, no date] Lost before birth <n>" with the Note below, after
    Body: 4                                an older Death record the save proves)
  Father: Bob   (or "Father: (unknown)")
    Head: 7
    Body: 8
  Babies Nursing: 2
  What happened: the mother died while nursing; never born
  Generation: 1
  Note: Recorded afterwards (from the save: her record still holds the pregnancy)     (Repair's only)

[backfilled, no date] Renamed 1          (Repair Saves & Logs: a rename an older copy of the save or a backup proves,
  Old name: Ann                           with no record; Virtual Families 2's Details box record, recorded
  New name: Ann Smith                     afterwards; patcher/vf1_retro_renames.py)
  Age: (unknown)
  Sex: Female
  Head: 3                        (the head and body in the newer of the two copies)
  Body: 4
  Generation: 1                  (only when both copies are at the same generation)
  Note: Recorded afterwards (Ann in Backups\2026-12-01 10-00-00 Before Names\Virtual Families1.ldw,
        saved 2026-12-01 09:58:12, aged 26; Ann Smith in Virtual Families1.ldw, saved 2026-12-06 20:14:03, aged 27:
        the same sex, head, body, voice and parents' looks; when the name changed is not known, so the age is unknown)
```

With Fraternal Twins/Triplets, a birth whose babies are not all alike adds one line under "Born as":
`Birth type: Identical to Ann; fraternal to Bob`. Identical babies have the same sex, head, body, likes and dislikes.
When all are alike, as the original game makes them, the record is as it always was.

A Birth, Arrived or Marriage record is backfilled only for someone the family's part of the log has no such record of
(nor a Generation or Family Tree record), under any name a Renamed record links to them. Someone the save does not say it
of (a child of an earlier generation, one whose own record is gone, a spouse the game moved into the place of the one they
married), and namesakes that cannot be told apart, are listed by Check Saves & Logs and nothing is written.

A rename is backfilled only when the two copies prove it: the same sex, head, body, voice and parents' looks under two
whole names, nobody else in either copy with that identity, the old name nobody's in the newer copy and the new name
nobody's in the older one, someone of the family under the same name in both, the older copy saved first, and no
dated record after the newer copy naming anyone by the old name. A
`Renamed` record, a `Last names given` record's `Old name` or a `Repaired` record's `Changed: <old> -> <new>` line
naming the same two names means it is already written. (The Note is one line in the file.)

With Skin Tones in the game (vf1skin.dll), a Birth record's child also has a `    Skin tone: <tone>` line under its
`    Body:` line: the tone rolled at the conception (the Virtual Villagers patcher's Birth record line).

A Random Event record also has what the event changed, one `  Effect: ` line each: `Effect: Money: $1000 -> $975`,
`Effect: Food: 0 -> 100` and `Effect: Ann: Happiness 40 -> 55` (age, health, happiness, energy, fed of each family
member at home before and after). `  Effect: (no effect)` is written only for a stock event and choice whose own
code (every branch of the result text +0x2C, the choice +0x38 and ImpactGame +0x30 / +0x34, read in the vanilla
disassembly) can change nothing but the money, the food or the event's own amount, and then only when those did not
change, no career changed and nobody came or left (see the table below). Any other event leaves the line out: an
item, the yard, an illness, the weather, a villager's animation, a house flag or career progress is a change the log
does not compare.

vf1fun's own events (More Events and Custom Events, a `Custom Event: <title>`) add
`  Family member: <who>`, `  Choice: <button words>, then <button words>` (every answer, by its words, never a
letter), each effect line as the popup showed it (in English;
`(no effect)` when an ending did nothing) and `  Cost: $<price>` when one was paid. A Custom Event's like, dislike
or age change also has its Values changed record (`How: Custom Event`), and a child it brings the record an
adoption or a birth has. A Conception made by Force
Successful Pregnancy has `  How: Force Successful Pregnancy`; a Death after vf1fun set the health to 0 has
`  How: <what set it>` under its cause. Nothing is written when nothing changed, and nothing per tick.

A couple pregnancy made by an event (owner items #8 and #9; the More Events effect is plan step 3) tells the log the
partner first (`VF1Logs_ConceptionPartner(partner, partnerCarries)`), then makes the carrier pregnant through the
step's own Impregnate call. The game keeps the constant "Joey" in the baby's field; the log names the real partner. As
the Virtual Villagers patcher writes them:

- The Conception names the carrier as its Mother and the partner as its Father, whatever their sex. A man who carries
  gets `  Note: Carried by <him>, who is male (named as the Mother; <partner> is named as the Father)`. When the carry
  roll gave the babies to the partner of the villager the event named, the note is instead
  `  Note: The partner carries (<carrier> carries the babies instead of <named>; <carrier> is named as the Mother)`,
  followed by `  Note: <carrier>, who carries, is male` when he is.
- The Birth names the parents by their sex: when a man carried a woman's baby, she is its Mother and he its Father,
  each with their own head and body, and the record ends with
  `  Note: Carried by <him>, who is male (named as the Father; <her> is named as the Mother)`. Two of one sex, or a
  partner who is not known, keep the carrier as the Mother, as the game recorded it. Repair Saves & Logs pairs his
  Conception with that Birth by this note (and leaves her own Conception, if she is expecting too, open).
- The partner is for that one conception only: when the Impregnate call does not pass the partner's head and body, or
  a physiology pass comes first, the log forgets the partner, finds the father as for any other conception, and
  writes none of these notes.

The stock events and choices that the test house shows with no money, food, value, career or household change (the
chooser also sets the event's own "shown" flag, 0x502048 + number, after every event; that is not the choice's doing).
"Said" is whether the record says `(no effect)` (tests/test_family_history.py pins this table: the DLL's `kNoEffect`,
the functions read, and every byte each one changed under emulation). "A" is also an event with no choices.

| Event | Choice | What its code writes | Said |
|---|---|---|---|
| 3, 6, 10, 11, 31, 32, 33, 35 (e-mails) | A | a chosen villager's animation and thought (0x48C910, 0x48DDA0, 0x48DE50; 3, 6, 11, 31, 32 also 0x48CAF0), then the money | no (unproven) |
| 5 Professional Association Fee | A | the same, and the event's own amount | no |
| 7 Professional Network | A | a villager's animation and AdvanceCareer 0x48F590 (career progress +0x2B74, not only the level) | no |
| 9 Infringement Complaint | A | a villager's career progress (+0x2B74 = 0) and animation | no |
| 12-18 (e-mails) | A | nothing (ImpactGame is a plain ret) | yes |
| 19 Oh! A collectible! | A | a collectible (0x414A20) | no |
| 20 My Weather Machine | A | the weather (0x4921B0, 0x492280) | no |
| 21 An extra hammock | A | a hammock (house +0xEC) and every villager's animation | no |
| 22, 23, 24, 27, 34, 45 | A | the money only (AdjustMoney + the event's amount) | yes, when it did not change |
| 28, 29, 30, 36, 46 | A | the money only (AdjustMoney - the event's amount) | yes, when it did not change |
| 40 Allergy Season | A | an illness for each family member (+0x2B36) | no |
| 41 Adoption Day | A | every villager's animation 0x76 (0x48AB50, villager +0x13590) | no |
| 47 The Blowing Trash, 48 The Free Lawn Service | A | the yard (0x413D40 / 0x413DC0) | no |
| 51, 52, 53 (packages) | A | an item (0x4973E0 on 0x8958E8) | no |
| 54 A Tiny White Box | A | the food only (food - food / 3) | yes, when it did not change |
| 57 The Delivery Truck | A | a house flag (+0x3C) and the money | no |
| 64 The Water Pressure Surge | A / B | nothing (a plain ret) / five house things through 0x4938C0 | yes / no |
| 67 The Cooking Class | A / B | three house things through 0x4938C0 / nothing | no / yes |
| 68 The Power Failure | B | 0x4938C0 and an illness (+0x2B32) | no |
| 58 The Talent Scout, 70 The Rare Bird | B | the event's own amount only | yes |
| 49, 50, 51, 52, 53, 54, 55, 56, 59, 62, 65, 66, 69, 71 | B | nothing (a plain ret) | yes |

55, 59, 66 and 71 choice A change only the money and the food too, but always change them (an Effect line).

The two mails that are not one of the 71 events are Email Events too: `Email Event: A marriage proposal (the dating
e-mail)` and `Email Event: A letter from a child who left home`.

- **New family** (StartNextGeneration with no generation before it, outside a load, not after Evict Family) and
  **Start Over** (the menu's confirmed call of theGameState::Restart) delete everything in `Save <N>\` but what the
  Virtual Villagers Fun Patcher's Start Over keeps: a `Backups` folder (never entered) and every picture (`.png`,
  `.jpg`, `.jpeg`, `.bmp`, `.gif`, in any folder: the tree pictures in `Family Tree`, the exported ones in
  `Data\Family Tree` and the pasted ones in `Data\Family Tree\Pictures`); a link is never followed. Start Over then
  writes its `Start Over 1` record (dated then), saying what it removed and kept, as the slot's only record;
  the next family's log opens with that record and `Generation 1`. Its `Kept:` line (and a new family's) names
  everything kept: `the Backups folder` when `Save <N>\` has one, else `a Backups folder` when only a deeper one
  (such as `Data\Backups`) was kept, and every kept picture (`1 picture`, `2 pictures`); it is left out when nothing
  was kept. (Restart saves the emptied family at once, so
  the record never sits over a family that is still played.)
- **Never through a link:** when `Save <N>` or its patcher folder is a junction or symbolic link, nothing is deleted.
- **Set-aside files stay:** the looks' `.other-<k>.dat` and the statistics' `.previous-family-`/`.unreadable-` files.
- **Evict Family** keeps the log: everything before the `Evict Family` record belongs to the family that left; the
  next family's records follow them, its first `Generation <k>` record (numbered on from the evicted family's)
  saying `Founder (after the eviction)`, `Generation: 1` and `Note: Generation 1 of the family after the eviction
  (the records before Evict Family are the family that left)`.
- Whether a new family follows an eviction or a Start Over is read from **that slot's own log** (its last
  `Evict Family`, `Start Over`, `Generation` or `New Generation` record), never kept in memory: it belongs to its own
  slot (a new family begun in another slot in the same session is that slot's new family: its folder wiped, no
  `Start Over` record, not "after the eviction"), and it survives the game being closed before the next adoption.
  Every file is read to its end; when one cannot be, nothing is deleted, and the new family's first record says
  `Not removed: everything (the slot's Family History could not be read whole)`.
- **Babies lost with their mother** (Death; the Virtual Villagers patcher's `cod_lost.inc` lost_line): a mother who
  dies while expecting keeps her pregnancy field (+2AF8h) set, because its only write of 0 is the delivery inside the
  physiology pass (0x48C2EE, below), and that pass runs for living family members only (docs/game-mechanics/spec.md
  section 2); vf1fun's Divorce Spouse and Evict Family clear it only for someone who leaves alive. So her babies are
  never born: her Death record says `  Nursing: yes, N babies (never born: lost with their mother)` (`1 baby` for
  one; the babies expected, +2AFCh, read before the game's own ReportDeath), right after the cause of death (and its
  `How`), in the game's own word for the state ("Nursing", as the Conception's `Babies Nursing`), and a
  `Lost before birth <n>` record follows it (the Virtual Villagers patcher's cod_lost.inc lost_record; a difference
  from VV: VV writes it unnumbered in its own Births and Conceptions log, while VF has the one Family History log,
  whose headings always carry a number, so here it is numbered per kind as every record is): the
  mother's name and looks, the father as her babies' Birth record would name him (read before the game's own
  ReportDeath, or `(unknown)`), `Babies Nursing: N` and `What happened: the mother died while nursing; never born`.
  The babies get no record of their own. Repair Saves & Logs' "Babies lost with their mother (never born)" adds what
  an older Death record lacks of the two (the line before its `Head:` line, the record right after it, with the
  father of her open Conception when the log has one) only when the save's dead record of that name and looks still
  has its pregnancy field set; never twice. When only the log hints at it (her
  Conception with no Birth, Divorce or Left Home after it, then her Death, and no dead record of her in the save),
  the player is asked, as the Virtual Villagers patcher asks (its `plan_lost`; the owner's answer to Q47,
  2026-12-14: "Ask like VV"; until then it was a NOTE and nothing was written): "<name> (head h, body b) was
  expecting N babies, and no Birth follows; <why>. Were the babies lost with her, never born?", with "Yes: her Death
  record, age A" and "Don't know (add nothing)". Yes adds the two, the record's note `Recorded afterwards (her
  Conception had no Birth, and her Death record follows it; your answer in Repair Saves & Logs)`, and the answer is
  kept in the slot's Log Decisions file, so it is not asked again; "Don't know" adds nothing and asks again. A dead
  record of hers in the save that is not expecting settles it: a NOTE, nothing written. Namesakes are never guessed
  between (the owner's Q47 follow-up: as VV): when more than one Death record has her name and looks, the player is
  asked the same question with `<why>` "more than one record with her name and looks says she died" and one
  `Yes: her Death record, age A` per record (` (another)` after the same words, as VV's); a namesake who died before
  her Conception (or younger than she was at it) is not her, and the one her Lost before birth record follows is
  hers.
- **Family role** (Death, Revived): `Parent`, `Parent (married in)` or `Child` from the current generation's
  record; children 7 to 28 (Up to 28 Children, not in the record) are `Child` too, as vf1kids.dll's
  `VF1Kids_IsExtraChild` answers; a parent of the generation before is `Grandparent`; anyone else is
  `(not in the Family Tree)`.
- **Daily changes** (the Virtual Villagers patcher's record, its `native/vvfp_cause_of_death/cod_daily.inc`; the
  owner, 2026-12-06: "everything is important and must be logged for everything in all vv and vf games"): the slow
  everyday changes nothing else logs, one record per family member per game day, only for one whose health or
  sickness changed that day. The game day is the game's own clock, `CGameTime::Seconds` 0x422320 on CGameTime
  0x50C5D0 (the clock the bank's daily interest and the Food Club count days by; the save keeps it, a Time Warp
  moves it 36,600 s), over 86,400 (VV's own `DAILY_SECONDS`, `cod_daily.inc` 65).
  A day ends at a save of the family's slot (theGameState's Save, slots 1..5: the
  autosave, the quit, a Start Over's): the first save of a new game day ends the day before, each family member's
  health at the start of their day against now; a save several game days later ends one day, with `Game days: <n>`.
  While vf1fun's Choose Time Skip Amount is under way (its `Time Skip` record began it, or a load resumed it, and no
  `Time Skip` record with `Ended:` has ended it) no day ends, so a whole time skip is one record; the Daily Changes
  file's header keeps that the moment it changes, so a save during the skip, or a load after a quit or a crash in
  it, never ends a day early (an end record written into another slot's log clears that slot's file). Sickness is any of
  the seven symptoms or two infections (CVillagerState +0x5C..+0x62, +0x80, +0x81: what Cure illnesses clears),
  looked at after each physiology pass (the 2-second step, where the game's sickness check runs), with the time each
  change was seen; a change the first pass after a load finds is `between` the last save's time and then. Someone
  gone (died, even with the body still in the house -- VV's `daily_day_now` leaves out a villager whose health is 0
  or less, `cod_daily.inc` 501 --, taken away, left home, or someone else in their place) gets their record at the
  next save, as last seen alive, never with health 0; someone who came starts their day then, `(arrived)`. Never twice: a change a feature made and wrote in its
  own record is not the day's: a `Values changed` record's health, a `Cheat` record's (its details: the member it
  names, or everyone when it names none), a Random Event's `Effect` lines (the game's own
  events: health; More Events and Custom Events: health and sickness). The day ends where the feature found them
  and goes on from where it left them (`Health: 90 -> 85` then `Health: 50 -> 48`); a sickness a feature started or
  ended is never written as `Became sick` or `Recovered`. A game event's illness (Allergy Season, The Power Failure
  B) is not in its record, so the day tells it. Kept between sessions in
  `Patcher\Save <N>\Daily Changes.dat` (vf1logs.dll's own file), written at each
  save before any record of it (a temporary file moved over the last), so a quit and a load neither lose a day nor
  write one twice; a load starts again from it (an unsaved session's changes are not counted); Start Over and a new
  family delete it with the slot's folder; Copy Player Slot and Move Player Slot copy and move it with that folder,
  as it is (it names no slot or family name). Differences from VV: Virtual Families has no skills, so only health and
  sickness; the record is numbered per kind (`Daily changes 1`) in the one Family History log, where VV writes it
  unnumbered in its Births and Conceptions log; the family member's age and sex follow the name, and the
  generation closes it, as every VF record; a time skip is one record (VV has no time skip of its own); Repair
  Saves & Logs adds no Daily changes record afterwards (VV's backfill, "Changes between saves", is of skills only:
  health is not in an older save's copy to compare).
- **Appearance changed is written at the next save** (the owner, #13: as the Virtual Villagers patcher, whose
  Parentage Export holds the record until the village is next saved, `native/shared/appearance_log.h` and
  `look_change_log.h`): the game keeps a new look in the save only when it saves, so the log never runs ahead of
  the save. Every "Appearance changed" record the running game makes (Change Appearance, Skin Tones' tones and first
  tone, Gender presentation, Change sex, Reset to original) is made at the change, with the name, age and looks as
  they were then, kept in vf1logs.dll's memory in order with its save slot, and written by that slot's next save
  (theGameState's Save, slots 1..5: the autosave, the quit), before that save's Daily changes record; its heading is
  dated and numbered then. A save of another slot leaves it waiting for its own. Start Over and a new family drop the
  slot's waiting records with the rest of its history; one still waiting when the game closes without saving (a
  crash) is not written, as the save never kept that look either (VV: writing at exit could hang the game's
  shutdown). Nothing new is kept on disk. Records of every other kind are written at once, as before, so a record
  made between the change and the save comes before it in the file (VV also holds those behind it). The patcher's
  own Skin Tones window writes its records into the file directly, as before.
- **Divorce of a widowed spouse**: Divorce Spouse takes parent 2 whenever that villager lives, also after parent 1
  died with children (the game keeps parent 1 in the record with slot -1). Then nobody living is left behind, and
  the record says `Family member: (none)` with no `Current spouse` line; it never names the dead parent.

## Hooks (each traced in the vanilla disassembly, proved by tools/vf1_logs_sites.py, emulated in tests/test_family_history.py)

Every hook is **VERIFIED-E**: the shipped DLL itself runs in unicorn with the real game code, each hook reached
from a live caller (tests/history_scenarios.py lists what runs for real and every stand-in).

| Records | Where | Kind | Evidence |
|---|---|---|---|
| Conception | 0x48EBB2, the only call of CVillager::Impregnate | call retarget (chains vf1fun's wrapper) | the try-for-a-baby step passes the patriarch's head/body (0x48EB99..0x48EBA8) and the constant name "Joey" (0x48EBA9): the father is the patriarch with that head and body. Emulated from the step itself |
| Birth (single, twin, triplet) | 0x424F93, the only call of the physiology pass 0x48BC90 | call retarget | the only delivery (0x48C073..0x48C307) and the only write of 0 to the pregnancy field (0x48C2EE) are inside it. The father: the one seen at conception this session, else the record's other parent whose head and body equal the mother's +0x2AD0 / +0x2ACC (Impregnate stores them, 0x48653F..0x486559), else "(unknown)". Emulated: single, twins, triplets, after a load, and with the father gone |
| Death | 0x48E200 and 0x489D8F, the only calls of ReportDeath 0x481CF0 | call retargets | the cause is CVillagerState+0x10, stored only by SetHealth 0x48F820 / AdjustHealth 0x48F860; each caller sets present 0 right after (0x48E233, 0x489D8B), so a death is reported once. Emulated both paths |
| Marriage, remarriage (any sexes) | CFamilyTree::UpdateParents 0x4819C0 | entry (8 bytes) | the Marry button (0x438337) and vf1fun's same-sex wedding (Cheat Upgrades) call it; the spouse is the one it writes into parent 2. The earlier spouse and why they left: the slot's own log (their Marriage record after the record that began the generation, since Adopt New Person at 30 generations leaves two generations saying 30; a Death or Divorce record of them after it, in the same generation, a Death only when it is not a child's: a namesake son is never the earlier spouse). Emulated: opposite-sex, same-sex (as vf1fun calls it), after a childless death (the real ReportDeath frees parent 2) and after Divorce Spouse |
| Generation, New Generation | CFamilyTree::StartNextGeneration 0x481B30 | entry (6 bytes, chains vf1kids' jmp) | its only stock callers: the adoption scene's accept 0x4368E6 (Next Generation: the heir and their place) and StartFamilyTree 0x481E11 (a new family); vf1fun's Adopt New Person calls it with -1. Emulated from the adoption scene's own accept (0x4368DD) and as vf1fun calls it |
| Left Home | CVillager::SetLeftHome 0x4857F0 | entry (8 bytes) | its only stock callers: AllVillagersTimeflowUpkeep at 19 (returns to 0x489ECA: college) and The Talent Scout's ImpactGame (0x418F4B); vf1fun's Boarding School tells the DLL first. Emulated from 0x489EC3, from the Talent Scout's own dialog, and as vf1fun calls it |
| Random Event (Email Event / Popup Event), Arrived and Left Home with it | 0x41B2C5, the event chooser's only call of ldwDialog::DoModal 0x401B10 | call retarget | the chooser 0x41B1F0 is reached only from FireEvent 0x41B360 (pop-up: the main scene 0x445353, and vf1fun's Roll the Dice and Pick an Event) and FireEmailEvent 0x41B3A0 (an opened e-mail, 0x44507D, and vf1fun's Pick an Event for an Email Event); it is the only caller of the dialog's constructor 0x41A970, which keeps the event at +0x50 and GetString(GetTitle()) at +0x54; the draw 0x419D70 prints +0x54 as the title, laid out as an e-mail when the event's vtable +0x14 is true (Email Event, else Popup Event). The choice is +0x830 (0 A, 1 B), read when the event's vtable +0x10 (has choices) is true. DoModal runs with "update the parent" 0 (0x41B2C2), so only the dialog's handler 0x41B0A0 (ImpactGame on OK) changes the family during the call: a member who appears is Arrived ("Adopted (Popup Event: <title>)"), one who goes is Left Home. Emulated from both live callers for every event the test house can fire (59 of 71), choice A then OK through the real handler; each title is the executable's text, checked against docs/game-mechanics/events_registry.tsv |
| Email Event: the dating e-mail, the letter | 0x445023 (the dating scene's switch 0x440E60) and 0x445030 (the only call of the letter 0x415B60) in the main scene's mail branch | call retargets | the branch tells the mail types apart: 2 (0x445002), 3 (0x44502A), else an event (0x44503A). Emulated from 0x445007 and 0x44502F |
| Start Over | 0x448426, the only call of theGameState::Restart 0x4243C0 | call retarget | emulated: the slot folder is emptied, Backups and pictures kept, the record says what went and stayed, and the next family's log says so |
| After a load | theGameState vtable Load slot 0x4B5E68 | vtable (chains vf1fun) | emulated, also over a vf1fun-style handler; the backfill on copies of real saves |
| Daily changes; the held Appearance changed records | theGameState vtable Save slot 0x4B5E6C (the day's end, slots 1..5; the held records first), the physiology pass call 0x424F93 (sickness), CGameTime::Seconds 0x422320 on 0x50C5D0 (the game day, pinned: its own call in SetLeftHome 0x4857FF) | vtable (chains Revive and Skin Tones; another handler of the executable's own there: no Daily changes record, the log installs without it, and `vf1logs.log` beside the DLL says so) | emulated: one record a game day, several days at once, a time skip, the sickness times, a load, someone gone or arrived, a feature's own record left out |
| Divorce, Evict Family, Arrived (Spawn Child, Adopt Outside Child), Roll the Dice, Pick an Event, Boarding School, Revived | vf1fun.dll calls `VF1Logs_Event(kind, who, a, b)` (Appearance changed: vf1skin.dll calls it, kind 8, `a` / `b` the old and new tone; Pick an Event is kind 9, `a` the price paid) | export | vf1fun's own functions, before they change anything (Divorce before the spouse leaves, Evict before the tree is reset, Boarding School before SetLeftHome); Roll the Dice and Pick an Event after the event they fired |
| Purchase refused (the Family page's Spawn buttons) | vf1fun.dll's `LogPurchase` through `VF1Logs_Record` | export | a refused Spawn child in house / Spawn outside child in house button (family_page.inc `LogSpawnRefused`), before its box: `Item:` the button's English name, `Age typed:` the Age box as typed (`(blank)` when empty), `Price: $0`, `Charged: nothing`, `How:` the refusal in English. Nothing when the child was put in the house (its `Arrived` record instead). Emulated: tests/test_spawn_refusals_logged.py |
| Values changed, Cheat, Time Warp, Achievement unlocked, Collected together, Appearance changed (looks), More Events / Custom Events, Force Successful Pregnancy | vf1fun.dll calls `VF1Logs_ValuesEx`, `VF1Logs_Cheat`, `VF1Logs_TimeWarp`, `VF1Logs_Record`, `VF1Logs_AppearanceChanged`, `VF1Logs_RandomEventEx`, `VF1Logs_ConceptionHow` | export | after the action, with what it read before it; English words in UTF-8. Emulated: each record's lines, and nothing when nothing changed |
| Career changed; a Random Event's Effect lines | no hook of their own: careers (villager +0x2B6C id, +0x2B70 level) are compared after the physiology pass, around the event dialog and after vf1fun's actions; the event's money (0x50C60C), food (0x50C550) and values are read before and after DoModal | snapshot | AdvanceCareer 0x48F590 runs up to 20 times for one change (0x4178EE, 0x443705) and ResetCareer 0x48F020 is a jmp thunk, so neither is hooked. Emulated with the real ImpactGame of The School Fund-raiser and Professional Career Training |
| An event's couple pregnancy (partner, who carries) | vf1fun.dll will call `VF1Logs_ConceptionPartner(partner, partnerCarries)` just before it calls the head of the 0x48EBB2 chain with ecx = the carrier | export | for that conception only; the partner is used only when the call passes the partner's head and body, and is otherwise forgotten (as it is by the next physiology pass). Emulated: a man carrying, the partner carries, two men, two women, a partner the call does not pass, a partner told for a conception that never ran, a man carrying with no partner told (no note), and the next conception as before |
| (read back) | `VF1Logs_ConceptionFather(mother)` and `VF1Logs_IsParentOf(child, parent)`: vf1skin.dll and vf1last.dll ask the father when the Family Tree does not say; vf1fun's More Events asks for a parent the tree does not hold (Birth and Arrived records) | export | emulated |

Found while tracing (stock game, not changed): **Landscaping Service (60) and Housekeeping Services (61) are never
shown.** Each has choices and a CanFire that returns true without choosing a villager (0x417FE0), so GetTarget
(0x4173C0) returns 0 and the dialog's constructor skips showing it (0x41AAE1..0x41AAF1 leave +0x4C at 0); the chooser
then returns false and nothing happens (VERIFIED-C; VERIFIED-E with the constructor's stand-in). Events 1, 4, 25, 26,
37, 38, 39, 42, 43 and 63 could not fire in the test house (their CanFire was false there); their titles are
checked, not their run.

The death behavior's second removal (0x48E217..0x48E22D) is **not a family member** (VERIFIED-C): the dying
villager's +0x1353C is the slot of a copy of them that 0x48B380, called at 0x48E1CA, makes for the death behavior (it
copies the whole 0x145FC-byte villager into a free slot and marks the copy present); the behavior's end takes the
copy away again. Nothing is logged for it.

## UNCONFIRMED

- After Next Generation the adoption scene runs a loop over every villager (0x4368EB..0x436907; the Game Mechanics
  spec: it "hides every other villager"). Who leaves the household there is not logged as Left Home.
- Where the game shows "Babies Nursing" and the career level words on screen is not traced (they are its strings).

## Live checks still pending (nothing here has run in the game)

- Every record above written in the right slot folder in a running game, with the game's own words.
- theGameState+0x1B188 holding the new slot when a brand-new family is adopted (the wipe uses it).
- The start-up's loads of slots 1..5 backfilling each slot from its own save.
- Windows file behavior (a log held open by another program; long paths).
