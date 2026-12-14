# A pregnancy for any couple, and a man who carries the baby (owner items #8 and #9): step 0

Research and tests only. Nothing in the game or the patcher changes in this step. It answers one question: can the
game's own pregnancy code carry a baby for any villager (a man, or either partner of a same-sex couple) without
breaking? The answer for Virtual Families 1 is **yes, with two conditions** (below). The tests are
`tests/test_pregnancy_any_carrier.py`. They run the vanilla executable in unicorn with no patcher DLL, and skip
without `VF1_VANILLA_DIR`.

## How the game makes a baby

- **The try-for-a-baby step** (0x48EB33..0x48EBB7) takes the mother from GetMatriarch 0x489950 and the father from
  GetPatriarch 0x4899C0. Each is the first villager in slot order who is at home, present, alive, has a career, and
  is of that sex; with nobody of that sex the answer is null. The step checks that the villager running it is a woman
  (0x48EB63), rolls ChanceOfPregnancy (0x48EB8C), then calls CVillager::Impregnate 0x4864D0 at 0x48EBB2 with
  ecx = the mother. It passes the constant name "Joey" and the father's head and body. This is the game's only
  Impregnate call.
- **Impregnate** stores the carrier's age as the conception time (+0x2AF8), how many babies (+0x2AFC, 1 to 3) and the
  partner's head and body (+0x2AD0, +0x2ACC). It spawns the babies (SpawnPeepFull 0x48B2E0, twins 0x48B350), adds
  them to the Family Tree (AddOffspring 0x481AA0), hides them (present byte 0), and writes their places to
  theGameState's reserved list +0x1B120 / +0x1B124 / +0x1B128 (0x486633..0x48663F, 0x4866F2, 0x48675F).
- **The delivery** (0x48C073..0x48C307, in the physiology pass 0x48BC90) runs for each living villager whose
  +0x2AF8 is set, once the term is up. It shows the babies in the reserved list, clears the list and the pregnancy,
  and sets the wait before the next baby (gs+0x1B150).

## What step 0 proved (VF1)

| Address | Finding | Proved by |
| --- | --- | --- |
| 0x4864D0 Impregnate, 0x48C073..0x48C307 delivery | No instruction of either reads any villager's sex (+0x2A38). | `test_impregnate_and_the_delivery_never_read_a_sex` (a memory watch on every sex field) |
| 0x4864F1 / 0x4864FD (Impregnate), 0x48C095 / 0x48C0A1 (delivery) | GetMatriarch / GetPatriarch are called, and each answer is null-checked (0x486504, 0x486516; 0x48C0A8, 0x48C0AC) before use. Impregnate uses them only for the twin bonus (+0x2B20). The delivery uses them only for the next baby's wait (gs+0x1B150). | `test_the_accessors_answer_null_for_a_missing_sex`, and the two-men and two-women cases running whole |
| 0x481AF9 (AddOffspring) | The only other sex read while a baby is made: the new baby's own sex, copied into its Family Tree entry. | the same memory-watch test |
| Impregnate on a man | Returns 1. His +0x2AF8 is his age, +0x2AFC is 1, the reserved list is (baby, -1, -1), and the baby waits hidden. The real delivery shows the baby and clears everything. | `test_any_carrier_conceives_and_delivers[a man carries a woman's baby]` |
| Impregnate for two men, for two women | The same, with the real accessors answering null for the missing sex. | `test_any_carrier_conceives_and_delivers[two men]`, `[two women]` |

From the research (disassembly, not run here):

- 0x489A30 counts the Matriarch's expected babies (event 0x4182C0 / 0x4182D0, strings 0x555 / 0x556). A man's
  pregnancy is not counted. This only affects wording.
- 0x48B170 reads [Matriarch + 0x2AF8] without a null check, but only when its flag is non-zero. Its only caller
  (0x488BED) passes 0.
- Sex is read together with the pregnancy at: 0x441070 (the drop pairing, before conception), 0x441DBF (voices),
  0x487100 (the embrace reply's same-sex refusal), 0x4941E7 (the pregnant or sick rest behavior 0x133 and its
  voice), and 0x48EB63 (the conception step: the villager running it must be a woman). None of them is in the
  delivery. The villager drawing (0x48B4D0) never reads the pregnancy, so there is no pregnant look to get wrong.

## Condition 1: one pregnancy per house

theGameState keeps ONE reserved list. Impregnate overwrites it without checking it (0x486633..0x48663F). The delivery
shows whatever the list holds, whoever is delivering. So when a second villager conceives while someone in the house
is still expecting:

- the list holds only the second pregnancy's babies;
- the first carrier's delivery shows the SECOND carrier's babies, and the second carrier's delivery finds the list
  empty;
- the first carrier's own babies stay hidden for good. They are still children in the Family Tree, and FindEmptySlot
  0x489C70 gives their place to the next newcomer.

`test_a_second_pregnancy_in_the_house_hides_the_first_baby_for_good` shows this. It documents today's game behavior:
the corruption the guard must prevent. **Any new way to start a pregnancy must require that nobody living in the house
is expecting (+0x2AF8 is 0).** The reserved places alone are not the test: a mother who died expecting leaves them
set for good (only the delivery, which runs for the living, clears them), and a guard on them would stop every later
baby in the house (laptop2/fix-revive-second-pregnancy).

### Can an existing path start a second pregnancy today?

Checked for every path that reaches Impregnate:

- **The game's own step** has no check of the house. Only the Matriarch can be the mother. The refusals before the
  step look at the couple only: the drop pairing's 0x441079 (the dropped villager is not expecting) and the embrace
  reply's 0x4871FD / 0x487205 (neither partner is expecting). In the vanilla game the Matriarch is the only woman at
  home with a career, so there is no second woman to choose. This step did not prove whether a drop of the man onto
  his expecting wife can still reach the step; that is a live check.
- **vf1fun** adds no Impregnate call. Its ImpregnateWrapper at 0x48EBB2 only passes the call on. Force Successful
  Pregnancy only answers the roll at 0x48EB8C and the pairing's cooldown clock at 0x4412CA (the game stores no
  cooldown after a success, so this is not a guard). The next-pregnancy one-shots (sex, single, twins, triplets) act
  inside Impregnate. The More Events and Custom Events effects have no pregnancy effect today. None of these can
  start a second pregnancy.
- **vf1revive CAN.** Revive's choice of mother for the step (0x48EB40) is the first woman at home with a career OR a
  revived grown-up. Example: Bob married Cat, Cat died childless, and Bob married Ann, who is expecting. If Cat is
  revived into a place before Ann's, the step's mother is Cat, and Impregnate runs for her while Ann expects. Ann's
  baby is then lost as above. (If Cat's place comes after Ann's, the mother is Ann again, already expecting, and
  Impregnate runs on her a second time.) This is a save-corrupting bug in today's code.
  **Fixed** in its own PR (laptop2/fix-revive-second-pregnancy, v1.14): Revive's choice of mother answers null while
  anybody living in the house is expecting, and the step takes its own no-mother exit. Its tests are in
  tests/test_pregnancy_any_carrier.py (this branch carries the same file, so it merges cleanly after that PR).

## Condition 2: the baby's parent fields and "Joey"

Impregnate passes SpawnPeepFull parent 1 = the name it is given and parent 2 = the carrier's name. Init writes them
at 0x485226..0x485266, and the game never reads them.

- vf1fun's MeChildOf (native/vf1fun/more_events.inc) accepts either name.
- The genealogy (patcher/vf1_genealogy.py) takes a child's parents from the tree by sex (`_parents_by_sex`).

So no father/mother swap is needed in VF1, even for a man carrying.

**Keep "Joey".** The game's field keeps the constant "Joey" for every pregnancy, including one started by the
coming effect. `vf1_genealogy.py:615-616` reads it: a baby whose parent 1 is not "Joey" is labeled "Spawn Child".
The real partner goes to the logs through a vf1logs.dll export (step 1 of the plan: the Conception Notes and the
Birth record's parents by sex), not through the game's field.

## Live checks (main PC, a running game)

- A man carrying: he walks and works as usual, the delivery happens at term, and the baby appears and walks.
- Drop the husband onto his expecting wife (vanilla, no Revive): is the try-for-a-baby step refused?
- With Revive, the gap above happens in the game as it does under emulation (once, on a copy of a save).
