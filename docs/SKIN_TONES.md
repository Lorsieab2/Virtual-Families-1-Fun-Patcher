# Skin Tones (vf1skin.dll): design, pins and evidence (emulated, no live test)

The owner's decisions (2026-11-26): ten tones, S1 Porcelain to S10 Ebony (the Virtual Villagers patcher's table and
look), plus Default/Base Game (the game's own skin). All bare skin is toned, and of the baby art only the held baby. One file per
save, never a save field. Random tones for founders, arrivals and everybody already in a family when the setting is
first on; babies inherit by the Virtual Villagers rule. The picker is a Skin tone row in Villager Cheats > Change
Appearance; each change is an "Appearance changed" record. The masks ship as shape-only pictures.

The owner's decisions (2026-11-28):

1. **Look:** the recolour is the Virtual Villagers Fun Patcher's, number for number (its `vv_skin_tone_art.py`
   `shade` / `tone_scales` / `oklch_to_rgb` and `vv_skin_tones.py` `TONE_TABLE`; SHADING 0.65, L_FLOOR 0.14,
   L_CEIL 0.985, GIVE 0.3, CHROMA_FLOOR 0.78, SHADOW_CHROMA 0.22), with one change (2026-12-06, below): each PERSON in a
   row is shaded on their own skin, with a middle that sets their average. `patcher/vf1_skin_art.py` is the Python
   copy, `MakeRow` in vf1skin.cpp the C.
   **A face is the same tone as the body (2026-12-06).** VV takes the 2nd, 50th and 98th percentiles of a whole row
   of cells' skin lightness. A head's skin and a body's are spread differently, so the same tone came out lighter on
   heads (small heads about 0.025 lighter than the portrait body at tones 4 to 9); a side view can be far lighter
   than the rest of its head row (up to 0.24); and a big-head row holds two people, so one was shaded from the
   other's skin (Virtual Families 2's Rosella Fischer: face 0.887 against a row median of 0.859, about 0.04 lighter
   than her neck, arms and legs). Now each PERSON is shaded once for all their frames: one mapping per person per row, so a colour is toned the
   same in every frame and nothing flickers as they walk or turn. A person is a head row (one head's twelve
   views), a body, action or sitting row (one outfit's frames), or one of a big-head row's or portrait row's two
   people (`PEOPLE_ACROSS` in `vf1_skin_art.py`, `SkinColumns` in vf1skin.cpp, with each sheet's columns). The
   person's 2nd and 98th percentiles set the reach, and the middle (the lightness that maps to the tone's colour) is
   found by a 24-step search (`middle`, `SkinAnchorSteps`) so that the person's frames, every frame counting alike,
   average the tone's lightness plus `MEAN_ABOVE[tone]` over their solid skin (shares of 128 or more; all when none;
   never the skin's see-through outline, mask value 254, `MASK_OUTLINE`, `SkinOutline`: toned since 2026-12-13, it
   never moves the rest of the skin's colour).
   A frame with fewer than `FRAME_FULL` (10) counted skin pixels counts in proportion, so a hand at a frame's edge
   does not weigh as much as a whole face. `MEAN_ABOVE` is the same in both Virtual Families games (from -0.017 for
   Porcelain to +0.027 for Dark: the portrait body's own average under the old row median). Every group of heads,
   bodies, poses and portraits now averages within 0.0063 of the portrait body at every tone; one view of a
   person can still sit apart from the rest of their row, as the game's own art has it (VF1 male_heads10 row 22's
   side view: +0.17 at Medium brown, its person +0.003).
2. **Default:** off for players (everyone has the game's own skin); on in Owner's Defaults. *Superseded (the owner,
   2026-12-08, "use the same defaults as vv"):* it was on in Select All Patches too; now Select All Patches leaves it
   off, as the Virtual Villagers Fun Patcher's Select All does.
3. **Preferred skin tone:** No preference (random tones, as before) or one of the ten; with one, 80 in 100
   (`Random(100) < 80`) of the randomly made family members get it and the other 20 one of the OTHER nine tones
   (never the chosen one), so exactly 4 in 5 have it: the Virtual Villagers patcher's rule. Babies always inherit.
   In the patch's own Settings... window (as in the Virtual Families 2 patcher), used only while it is ticked; written by Enable/Disable
   Patches to `settings.ini` `[SkinTones] PreferredTone=0..10` (`--skin-tone-preference` on the command line; not
   given: kept as it is).
4. **Description:** the owner's genetics note, word for word, in the patch's description.
5. **Preview:** the Skin Tones "?" and the Preferred skin tone "?" show a woman and a man standing, facing you
   (actions column 14, the head straight out: the Change Appearance standing look), in S1..S10, made at run time from
   the player's own game folder with the shipped masks (`vf1_skin_art.preview`); no game art is shipped. A sheet that
   is not the game's own (its SHA-256 differs from `SkinMasks/masks.json`) gives no preview, as the DLL then draws the
   game's own skin.

The owner's decisions (2026-11-30), for the (PREVIEW) release:

6. **VV's final look** (the Virtual Villagers patcher at b13c2a2f): the ten colours are now Porcelain `#f2cfcf` (`#fbe3d7`
   with pink shadows since 2026-12-04, decision 8), Fair
   `#e1bd9c`, Light golden `#d4aa7f`, Light olive `#c19b6b`, Copper `#bf7e4e`, Warm brown `#a46d43`, Medium brown
   `#885834`, Deep brown `#69442a`, Dark `#4a2d1c`, Ebony `#2b1b12`; and **the sheen**: the lit half of each row's
   skin (a pixel's height above the row's middle, as a share of the reach above, to the power SHEEN_POWER 0.9) is
   lifted by up to SHEEN_MAX 0.15 lightness (`sheen_gain`, the same on every tone) and up to SHEEN_CHROMA 0.15 more
   chroma; highlights may reach L_CEIL 0.985.
7. **Soft-edged masks:** the shipped masks' skin is 255 (built from the workbench's masks: every skin pixel wholly
   toned, exactly as before; 8-bit since 2026-12-13, when 254 marks the skin's outline). The DLL and `vf1_skin_art.py` also take an 8-bit greyscale mask (a future
   hand cut with feathered edges), with the Virtual Villagers patcher's rules (its `recolour(..., weights)` and
   `write_tone_sheets`): a pixel's share is `min(255, ceil(mask * 255 / the sprite's own alpha))` (the mask carries
   the sprite's faint outline, which stays wholly toned); a share under 255 gives
   `round((toned * share + original * (255 - share)) / 255)`, alpha untouched, so a soft edge never becomes full
   skin; the row's 2nd/50th/98th percentiles count only pixels with a share of 128 or more (all of them when a row has
   none). `tools/vf1_skin_masks.py --soft` writes such a mask from a workbench mask's alpha. VV raised its sheet
   maker's version so patched games remake cached sheets; VF1 keeps no sheet on disk (its toned rows live in memory
   for the session), so there is nothing to remake.
8. **Porcelain (owner, 2026-12-04, as the Virtual Villagers patcher's #910, commit 57c45ccb4):** Porcelain's lit
   skin is `#fbe3d7`, shaded like every other tone, and its shadows take the pink of the earlier Porcelain `#f2cfcf`:
   `SHADOW_TINT = {"Porcelain": "#f2cfcf"}` in `vf1_skin_art.py` blends the chroma and hue toward the tint's by the
   pixel's shadow depth (0 on the lit half, 1 at the row's darkest); lightness is untouched. The DLL does the same
   (`skin_tables.h` carries each tone's hue, a tint flag, the tint's chroma and the hue turn, from
   `tools/vf1_skin_tables.py`).
9. **The newest masks everywhere (owner, 2026-12-04: "Use the newest masks for everything even picture studio"):**
   there is one mask set, `patcher/payload/SkinMasks`, and every toned picture reads it: the DLL (installed from the
   payload), the Skin Tones preview, the house and Picture Studio people pictures (`vf1_people_pictures`). There are
   no painted per-tone layers in VF1; every tone is made from the mask. The masks are fixed from the owner's
   descriptions (`docs/skin-tones/fixing-masks-from-descriptions.md`).

The owner's decisions (2026-12-04), the Virtual Villagers patcher's #910 (its `docs/skin-tones/tone-rules-2026-12-04.md`),
the same in both Virtual Families patchers:

10. **Eleven tones.** Default/Base Game (the game's own skin, stored as 15; it was "Game's own") is a tone like the
    others and FIRST on the scale, then S1 Porcelain .. S10 Ebony. A RANK is a place on the scale (Default/Base Game
    1, Porcelain 2 .. Ebony 11); the head rule and every random roll work on ranks (`vf1_skin_tones.rank` /
    `tone_at` / `scale`, vf1skin.cpp `Rank` / `ToneAt`). Every picker lists Default/Base Game first. The stored numbers
    never changed, so older files keep every tone (`test_an_older_file_keeps_every_tone`); a birth tone may now be 15.
11. **Random people** (founders, married-in spouses, adopted children, visitors, Adoption and proposal candidates, the
    family's first load): any of the eleven, or the Preferred skin tone 4 in 5 (the rest one of the other ten).
    Since 2026-12-08 (the owner: "when rolling random villagers, skin tones should be randomly picked too", adoptions
    "all ways, events, buying it in the cheat menu", "and marriage propsals too") each random new person gets the tone
    **the moment the game makes them**, through a hook on SpawnSpecificPeep's three-argument wrapper 0x48BC60
    (`skin_spawn.h`, `SpawnHook`, `NewPerson`), so every Try Again and Reject rolls a NEW tone and the certificate
    and proposal portraits show it at once. Before, a re-rolled candidate with the same name in the same slot kept
    the tone of the one before, and an accepted candidate whose typed name the game wrote straight in (Adopt
    0x436845, Marry 0x4382B7) was given a second, different tone. See "Random new people" below.
12. **Random inheritance:** a tick and a "Chance of random skin tone" slider (1..100) in the Settings... window,
    `settings.ini [SkinTones] RandomInheritance` (0 off). That share of babies get any of the eleven; the rest the
    head rule (`Newborn`).
12a. **Twins and triplets** (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit
    from parents or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL
    CHANCE OF ALL 3 OUTCOMES"; "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100"; "use
    the same defaults as vv!!!!!!!"): three sliders in the Settings... window, 0..100 in steps of 5, labeled "Same
    tone", "Each inherits from the parents" and "Each random", each with its live share of the three;
    `settings.ini [SkinTones] TwinsSame / TwinsInherit / TwinsRandom` (`--skin-tone-twins SAME INHERIT RANDOM`).
    Each multiple birth picks ONE outcome for all its babies at the conception, chance = slider / sum (`BabiesMade`,
    `TwinsOutcome`): Same tone (the first baby by the usual rule, the others copy it), Each inherits from the parents
    (each baby its own `Newborn` roll), Each random (each baby any of the eleven). All three 0: Same tone, with a
    note under the sliders. A single baby rolls nothing more than before. The Birth record of each twin or triplet
    says which ("Twins and triplets skin tone: ..."), even when the babies were conceived in an earlier session: until
    the birth, the tones file keeps the outcome in the top bits of each unborn baby's birth byte
    (`test_the_outcome_outlives_a_save_and_load_until_the_birth`).
    Fraternal Twins/Triplets: "Same tone" is for babies identical to each other. A fraternal one gets its own tone by the
    baby rule, and one identical to nobody in the birth is recorded as "Each inherits". The other two outcomes are
    unchanged.
13. **Defaults:** Default Patches: No preference, Random inheritance off, twins and triplets 100 / 0 / 0 (as before:
    twins copy the first). Owner's Defaults: No preference, twins and triplets 100 / 100 / 100 (each a third), Random
    inheritance on at 50 (the owner, 2026-12-04, first at 100: "my entire village to roughly be equal across all skin tones including default"; then: "maybe for owners defaults there should be a 50:50 random:head inheritance chance.").
14. **The red IMPORTANT line** starts the row's description: "IMPORTANT: Before patching, please check Settings
    beside this patch's name to configure how skin tones work in-game."
15. **Free:** every skin tone change costs nothing, Reset to birth tone included (the owner: "Changing tone gender
    appearance is free"). Change Appearance's tone row never charged.
16. **Records:** a Birth record's child has a `Skin tone:` line (vf1logs.dll asks `VF1Skin_Get`); "Appearance
    changed" has Old / New skin tone; Picture Studio's From my save names every kept tone, Default/Base Game too.
    The Virtual Villagers patcher's Family Tree and Repair record no tones, so neither does this one.

## What the player sees

- Every family member drawn in their tone: in the house (walking, every action, sitting), the Details, Adoption and
  marriage proposal portraits (the big heads and big bodies), a Random Event's picture, the Family Tree (the dead and
  those who left too) and the menu's background family. Each baby a mother carries (carrying.png cell 3, one bundle
  per baby) is drawn in that baby's own tone: bundle k is the baby in reserved slot k, so twins and triplets of
  different tones each show theirs, and a Default/Base Game baby keeps the game's own skin beside a toned one. Hair, eyes, lips and clothes stay the game's own.
- Villager Cheats (with Cheat Upgrades on) > Change Appearance has a Skin tone row: Default/Base Game (the game's own skin),
  S1 Porcelain ... S10 Ebony, and Reset to birth tone, for the picked villager or Everyone. Each change writes an
  "Appearance changed" record ("Old skin tone" / "New skin tone") to the Family History log when the log is on.
- The Tools tab's Skin Tones... link (with its "?"), the Virtual Families 2 patcher's same tool, after Revive
  Backfill: pick a save folder and a family, then a tone for each family member (Default/Base Game, S1 Porcelain ... S10
  Ebony, Reset to birth tone), then Apply. The game must be closed. It changes the one file the game uses for that
  save (the save's own, else its previous save's N+20 file that names it, else its own file of the same family:
  `AfterLoad`'s order), every entry of the chosen person, the tone bytes and the checksum only. The save folder is
  backed up first ("Before Tones"), the file is swapped in, read back and put back on any failure, and each
  change is an "Appearance changed" record ("How: Skin Tones window") when the family has a log
  (`patcher/vf1_skin_tones.py`, `tests/test_skin_tones_tool.py`, `tests/test_skin_tones_window.py`).
- The same window's **By generation** (the owner, 2026-12-07: "and allow changing skin tones in the family tree. per
  generation like how last names will work"): pick a generation, 1 to 30 (the Last Names window's numbering,
  `vf1_tree_last_names.generations`: 1 the founders, a child one below the later of their parents, a married-in spouse
  beside their spouse). "Set for the whole generation" (a tone, or Random: one tone for all of it) sets everyone in
  it, except a tone set by hand; every person in the generation is listed too (name, age or "died at N", generation)
  with their own box and their own Random. The children born to a person whose tone changes, and then theirs, follow
  by the head rule's middle (`vf1_skin_tones.inherited_tone`: `Inherit` with no +-1 and no 5 in 100 random roll; one
  parent with no tone counts as the other; neither known: left as they are and listed); adopted children do not
  inherit, and a child whose tone does not change passes nothing on. A tone set by hand is never changed by it.
  Everyone is found exactly as the DLL finds them (`tree_tones`): someone living at home by villager slot, sex and
  stored name (`slot_entry`, SlotPerson); anyone else by their Family Tree places, sex and stored name (`tree_entry`,
  TreePerson, the heir's entry one generation over included), every copy with its person number following; someone at
  home whose looks changed after the tree noted them is found through the villager slot their tree entry names. A
  whole generation covers EVERYONE in it (the VF chat for the owner, 2026-12-08, as last names do): someone the file
  keeps no tone for gets the entry the DLL would find (`new_slot_entry`: slot, sex, stored name, head, body;
  `new_tree_entry`: slot -1, the sex, stored name, head and body of their Family Tree entry and its places, at most
  two), with the tone as their birth tone and a new person number. Anyone who cannot be matched safely (not in the
  save's Family Tree, two file entries for one person, two people with the same name and looks, unknown looks, more
  than two places, no stored name) is grayed out with the reason on their row. Changes show in red bold; nothing is
  written until Apply, through `set_tones` (`entries=` for the departed the file keeps, `created=` for the new
  entries; refused when the file meanwhile got an entry for them, or is full): the same backup, swap, read-back and one
  "Appearance changed" record per person ("How: Skin Tones window, By generation"; a first tone says "Old skin tone:
  (none)", as vf1logs' own first-tone record) (`tests/test_skin_tones_by_generation.py`; the real DLL finding the
  added entries under emulation: `tests/test_skin_tones.py::test_by_generations_new_entries_are_found_by_the_dll`).

## Who gets which tone

| Who | Tone | Where in the code |
|---|---|---|
| A family with no tones file (the patch is new, or the file was lost) | everybody in the house and every Family Tree entry of every generation: a random tone, which is also their birth tone | `AfterLoad` -> `Reconcile(true)` |
| Every random new person the game makes: the Adoption certificate's candidate (and each Try Again), the proposal's suitor (and each Reject with Allow Reroll), The Little Visitor 1 and 2's adopted child, vf1fun's Adopt Outside Child / "Spawn outside child in house" / the store's Adoption Services, the title screen's family | a NEW random tone the moment SpawnSpecificPeep's wrapper 0x48BC60 returns, also their birth tone: any of the eleven, or the Preferred skin tone 4 times in 5; the typed name or last name written straight into them afterwards keeps it (same slot, sex, head and body) | `SpawnHook`, `NewPerson`, `Fresh` in `Newcomer` |
| Founders and spouses already in the house, visitors, anyone else first seen (real villager records in the house) | random, any of the eleven; with a Preferred skin tone, that tone about 4 times in 5 (the family's first load too) | `Newcomer`, `RandomTone` |
| A baby | rolled once, at the conception (CVillager::Impregnate spawns the babies hidden in theGameState +0x1B120/24/28): with Random inheritance, that share any of the eleven; otherwise 95% `ToneAt((rank(father) + rank(mother)) / 2 + rand(3) - 1)` held to the scale, 5% any of the eleven; a parent with no tone yet counts as the other parent (Default/Base Game is rank 1); twins and triplets: one Twins and triplets outcome per birth (12a) | `BabiesMade` (the conception call 0x48EBB2, chained), `Newborn`, `TwinsOutcome` |
| vf1fun's Spawn Child (a child whose two parents are the current couple) | inherited, the same rule | `CoupleTones` |
| A copy the game makes of someone (the death behaviour's copy, Next Generation's adult heir) | theirs (one person: a change to either changes both) | `Newcomer`, `person` |

The random numbers are the DLL's own (xorshift32 seeded from the clock), never the game's rand(), so the game's own
events never shift. The father is the patriarch whose head and body the conception step passes (its name argument is
the constant "Joey"), as vf1logs.dll finds him.

## Random new people (2026-12-08)

Every random new person of Virtual Families 1 is made by CVillagerManager::SpawnSpecificPeep's three-argument wrapper
0x48BC60 (nine zeros pushed: no parents, no looks to copy), which calls the twelve-argument 0x48B2E0. Its entry is
hooked (`skin_spawn.h`: 41 bytes compared, all but its call's displacement, which must reach 0x48B2E0 or a
companion's wrapper outside the executable; the pattern occurs exactly once; the first 8 bytes, two whole
instructions, run from a trampoline). The hook is optional: when the wrapper is not as pinned, Skin Tones installs as
before and newcomers get their tone when first seen. Every route, each proved (`tests/test_skin_random_people.py`):

| Route | Where | Proof |
|---|---|---|
| Adoption certificate's candidate; Try Again; Adopt New Person; a new family | CAdoptionScene::GeneratePeepCandidate's call 0x4365A7 | emulated through its own call instruction: a tone at once; 44 re-rolls of the same name in the same slot roll again |
| Marriage proposal's suitor; Reject with Allow Reroll; Marriage candidates (Same sex, Either) | CDatingScene::GeneratePeepCandidate's call 0x43845F (vf1fun's CandidateSpawnWrapper there calls the wrapper too) | emulated, the same |
| The Little Visitor 1 and 2 (Random Events 49 and 50), choice A | ImpactGame's calls 0x418812, 0x4188C2 | the REAL ImpactGame emulated; the tone is saved with the child |
| vf1fun: Adopt Outside Child, the Family page's "Spawn outside child in house", the store's Adoption Services (the cheat menu's adoption) | family.inc `AdoptOutsideChild` calls 0x48BC60 itself; services.inc `SV_ADOPTION` and family_page.inc call it | emulated through the wrapper; the source calls checked |
| The title screen's background family | CIntroPage2::Enter's call 0x44CAE6 | emulated |

The wrapper's callers in the executable are exactly those five (`test_the_wrapper_is_pinned_exactly_once_and_its_
callers_are_every_route`). Babies (CVillager::Impregnate 0x486627) and vf1fun's Spawn Child (with the couple's names)
call the twelve-argument function directly and inherit, as before. Revive gives back the person's own two bytes.

The Family History log names the tone in the record that tells of each new person (vf1logs.dll asks `VF1Skin_Get`):
"Skin tone:" under the spouse in a Marriage record, in an Arrived record (adoptions, Spawn Child, The Little Visitor)
and in a founder's or Adopt New Person's Generation record. A rejected candidate is never logged. A first tone told
while the log itself is asking (`gAskingSkin`) is not written again as "First seen".

## How it draws (section 2 of C:\vf1\skin-tone-runtime-design.md)

Each sheet of people is one SDL surface shared by everybody; every cell draw ends in BlitRectWithAlpha 0x404C30. While
a toned person is drawn, a blit from a sheet of people gets a kept copy of that one row of the sheet (one head, one
outfit) with the skin recoloured by the Virtual Villagers patcher's method (`MakeRow`: person by person, the person's skin
colours counted per pixel, sorted by lightness for its percentiles, its middle searched for, each colour shaded once; `skin_tables.h` from
tools/vf1_skin_tables.py, which reads `patcher/vf1_skin_art.py`), and the rectangle moves to the copy's row. At most 96 MB of copies are kept, least recently used first. The DLL reads each
sheet from the image table's grid (+0x2C), so it never loads a picture the game has not loaded.

Who is being drawn:

| Draw | Hook | The person |
|---|---|---|
| The house, the menu's family | DrawVillager 0x48B4D0, entry | the slot argument |
| The held babies | the carried-items draw 0x48A100, its two calls 0x48B7DE / 0x48B9F9 | each bundle its own reserved baby slot's tone (bundle k: slot k), only on carrying.png cell 3 |
| Details, Adoption, proposal | the portrait 0x486B60, entry | `this` (one no longer in the house: see below) |
| Random Event picture, the patcher's own popups, the scene's selected person | 0x486D20, entry | `this` (the same) |
| The Clothing and Hairstyles page (vf1fun) | `VF1Skin_TonePicture` on each option's row | the picked family member |
| Family Tree | the tree scene's three calls 0x439CC6 / 0x439E01 (DrawParent, the record in edi) and 0x439FA0 (DrawChild, record + k * 0xD8 in ebp) | the tree entry: its villager slot while the name and sex are theirs, else the person who holds that tree place |

The plain blit 0x404BC0 (the unscaled grid draws 0x4088B0 / 0x408920) is not reached by any of these: no direct call
path leads there (a call-graph walk from the five functions), and every emulated draw records that it is never entered.
theAlignVillagerScene also draws people but is a developer tool the game never opens (game state 5 is never set).

The portrait and the event picture draw a person by their record, and the record need not be in the house: the
adoption and proposal scenes hide the candidate (present 0), and a picture can name someone who has died or moved out.
Such a person is drawn in the tone kept for them: still bound to the slot they had, else the one kept person of their
sex, name, head and body; nobody fits, or more than one, the game's own skin. Drawing never gives anyone a tone.

Every picture of a person, site by site (the owner, 2026-12-09: babies, villagers in events, marriage proposals, the
parents on a child's details; `tests/test_skin_tone_every_site.py`, which also holds every direct call of a
people-drawing primitive to a hooked entry, the tree's helper, AlignVillager or the world's object draw):

| Site | How it is toned |
|---|---|
| The house: grown-ups, children, babies on the floor, the menu's family | DrawVillager |
| Babies held or carried (one, twins, triplets; mother or father) | the carried-items draw, each bundle its own baby |
| Details screen, Adoption candidates, the marriage proposal's suitor | the portrait |
| Island events' pictures, the patcher's own event popups (`ingame_popup.inc`), the selected person in the scene | the event picture |
| Family Tree: parents, children, the dead, Revive's late spouse | the tree's three calls |
| A child's parents and family | the stock Details screen pictures only the person; their parents and children are pictured in the Family Tree (above), Member Info and the Family Tree Maker |
| Clothing and Hairstyles page | `VF1Skin_TonePicture` per option row, the picked member's tone |
| Change Appearance preview (Details Upgrades) | `VF1Skin_TonePicture` |
| Family Tree Maker, Member Info, Picture Studio (the patcher) | `vf1_people_pictures.toned_row` / `toned_sheets` |
| The store's clothes, the furniture | not a person: the game's own |

## The masks

`patcher/payload/SkinMasks/<sheet>.png`: 8-bit greyscale pictures (255 = skin, 254 = the skin's see-through outline,
0 = not skin; 1-bit black and white before 2026-12-13, which the DLL and `vf1_skin_art.py` still read by the PNG's bit
depth), no game pixel, about 670 KB for the 14 sheets, made by `tools/vf1_skin_masks.py` from the workbench's `layers\<sheet>\Skin mask.png`
(the owner's workbench: `Documents\VVFP Skin Tones Workbench\VF1`, where its `import` puts the owner's paint:
white, alpha = skin). After the owner paints: `python tools/vf1_skin_masks.py --workbench "<that folder>"
--images "<vanilla game>\Images" --write` (add `--soft` to keep feathered edges), then the freshness test
with `VF1_SKIN_WORKBENCH` set. On 2026-11-30 the workbench as it stood reproduced the shipped masks byte for
byte (no part-painted pixels). Last of all the tool adds the skin's see-through outline (2026-12-13: the faint
skin-coloured edge pixels the cut at alpha 128 left untoned, as 254: toned, never counted;
docs/skin-tones/fixing-masks-from-descriptions.md). carrying.png's
mask is cell 3 only (the tool refuses anything else). An 8-bit greyscale mask (0 not skin .. 255 wholly skin) is read
too: the soft-edged rule above (decision 7); `--soft` makes one, and its `masks.json` entry then counts its
`part_skin_pixels`. The DLL decodes them itself (its own inflate, CRC and Adler
checks) and uses a mask only when the game's sheet file is the very file it was made from (size and FNV-1a 64 in
`skin_masks.h`) and the picture is the sheet's size; any other sheet is drawn as the game draws it.

## The file

`<save folder>\Patcher\Save <N>\Skin Tones[ <n>].dat`, the Children file's header (tag
`VF1SKIN`), up to 400 entries of 64 bytes: slot (-1 when not in the house), sex, the stored name, the tone (0 none,
1..10, 15 Default/Base Game), the birth tone (low four bits; the top bits hold an unborn twin's or triplet's Twins
and triplets outcome, 1..3, 0 for everyone else), head and body as last seen, two Family Tree places and a person number. Written
after theGameState::Save of every save file (temp file, then replace), rotated with the save; after a load, the file
naming the loaded save's FNV-1a 64 and size is used, else the backup's (slot + 20), else another save of the same
family's; an unreadable file is renamed `.unreadable-<k>.dat`, never deleted; a file another program holds is left as
it is and nothing is toned or written for that save in that session. Before a save only who is in the house or in
the tree is kept. Copy, Move and Delete Player Slot, Rename Family, Back Up Saves and Game Speed carry it and re-match
it (vf1_genealogy.sidecar_key / children_rekeys, vf1_copy_slot.slot_files, vf1_save.file_owner).

## For Revive (vf1revive.dll)

    int VF1Skin_ToneOf(int slot, int *birth);            // at the death: the tone (0 none, 1..10, 15) and *birth
    int VF1Skin_ToneGive(int slot, int tone, int birth); // after the revival, in the new slot: 1 when given

## Reset to birth tone, for other helpers

    int __cdecl VF1Skin_ToneReset(int slot);             // the VV name (VvfpSkinToneReset); VF1Skin_Reset the same

`GetModuleHandleW(L"vf1skin.dll")` + `GetProcAddress(.., "VF1Skin_ToneReset")`: the person in villager slot `slot`
gets their birth tone back (Default/Base Game too), every copy of them, logged as "Appearance changed" like any change,
and free. 1 when they have it now; 0 when Skin Tones is off or suspended, the slot holds nobody, or no birth tone is
kept. Change Appearance's "Reset to Original" (feat/change-sex-original-looks) calls it.

`GetModuleHandleW(L"vf1skin.dll")` + `GetProcAddress`; with Skin Tones off both give 0 and do nothing. ToneOf with
nothing held gives 0, and Give(slot, 0, ...) is refused: the revived villager is then a newcomer (a random tone).
Giving is not logged.

## Evidence

- `tools/vf1_skin_sites.py`: 16 pins on the vanilla exe, every hooked call's callers, the stolen bytes (whole, no
  branch, no eip), the tree registers never written between where they are set and the calls, the image table entries.
- `tests/test_skin_tone_draw.py` (Unicorn, the real DLL on the real exe, the shipped masks on the vanilla sheets):
  every hook site and the trampoline page made PAGE_EXECUTE_READWRITE; Default is the game's own draw byte for byte;
  a tone recolours exactly the skin of the head and body rows to `vf1_skin_art.py`'s colours (one level), alpha and
  every other pixel the game's own; all ten tones on the house's heads, bodies and actions and the portrait's big head
  and big body (60 rows); the older heads, actions, sitting, the portrait (big head, big body), the event
  picture, the Family Tree's parents and children, the held babies (cell 3 only, each bundle in its own baby's tone: one baby, twins and triplets of
  mixed tones, a Default/Base Game baby beside toned ones, never the mother's tone, a father carrying); a modded sheet and
  a broken mask are drawn as the game draws them; the plain blit is never entered; a toned family picture; the
  preview picture; an 8-bit soft-edged mask (a feathered copy of the shipped one) read by the DLL, every pixel
  `vf1_skin_art.py`'s, the soft edge part toned. With `VVFP_SKIN_SRC` set to the Virtual Villagers patcher's `src`
  folder, `vf1_skin_art.py` is compared with its `vv_skin_tone_art.py` on real VF1 rows, with the shipped masks and
  with soft-edged ones (VV's `recolour(..., weights)`): the same pixels, 0 difference.
- `tests/test_skin_tones.py` (Revive's harness: the real Impregnate, ChangeName, SaveCurrentGame): first-load random
  tones kept across save and load; the Preferred skin tone (about 4 in 5 newcomers, babies still inherit, the setting
  held to 0..10); inheritance (60 conceptions, twins), a parent with no tone; arrivals and copies;
  renames; the tree, the dead and an earlier generation; Change Appearance, Reset to birth tone and the log record;
  Revive's two exports; the backup, a damaged file set aside, a shut file left alone, another family's file.
- `tests/test_family_history.py`: the "Appearance changed" record's lines.

## Not proven (needs the live game)

1. The real-PC time of a first draw of a row (a few ms expected) and of a sheet's first use (hashing the sheet file,
   decoding its mask: tens of ms for the walking sheets).
2. Real SDL: the row copies are SDL_CreateRGBSurface surfaces in the sheet's own format; proven on emulated surfaces.
3. The kept-row limit's freeing (96 MB): designed to free only between blits; not reached in the tests.
4. Two Family Tree people with the same name and sex in neighbouring generations who are NOT the same person and have
   the same head and body could share a tone (the heir rule).
5. The Clothing and Hairstyles page shows each option in the picked member's tone (proven in a harness on stand-in
   sheets; the real page by eye in the live game). The Family Tree Maker
   draws each portrait in the person's kept tone (the Virtual Villagers patcher's "Family Tree portraits show the
   person's skin tone"): the tone is read from the file the game uses (`choose_file`), each person found as the DLL
   finds them (`vf1_genealogy.read_skin_tones`: SlotPerson for the living, TreePerson's place rule for everyone else),
   and the head from a copy of the sheet whose faces are toned by `vf1_people_pictures.toned_row` -- only while Skin
   Tones is on in the game folder and only from the game's own sheet; Default/Base Game, no tone kept, or a changed
   sheet draws the head as before. The hover text names the tone (`tests/test_tree_portrait_skin_tones.py`, which also
   holds the tree's face to `VF1Skin_TonePicture` on the same row). Picture Studio draws every family-member picture in any tone (Skin tone, Baby's skin
   tone) with this recolour (vf1_skin_art.toned_band), and From my save starts at the tone this file keeps.
6. A first draw of a row now sorts each person's skin colours, searches for its middle (24 steps over its colours) and
   shades each colour with the VV method (14-step searches): a little slower than before the first time a row is
   drawn in a tone; to be timed in the live game.
7. The look of the sheen and the new colours on real displays, every tone, especially the lightest (Porcelain's
   highlights can reach near white) and the darkest faces.
