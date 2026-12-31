# Virtual Families 1 Fun Patcher

A patcher for **Virtual Families** (Last Day of Work, 2014; PC version 1.01.00),
adding features from Virtual Families 2 and new cheats.

## What it adds

The store gets a new **Upgrades** button, next to Done. It opens ordinary
Windows dialogs, the way the Virtual Villagers Fun Patcher works. The pages
(Cheat Upgrades, Flea Market, Free and Guaranteed Cheats, Roll the Dice, Pick an
Event and Special Upgrades are separate patch settings you can switch off; **Cheat
Upgrades, Flea Market and Free and Guaranteed Cheats are off by default**):

- **Cheat Upgrades** (off by default):
  - money: No Money, +100, +10,000, Max, or set an exact amount;
  - food: No Food, +100, +10,000, Max, or set an exact amount;
  - change the bank's interest rate (1% to 11%), which is remembered between sessions.
  - Cheat money doesn't count toward the money achievements. The Clamp Max Money and Food setting keeps both at the VF2 maximums.
- **Villager Cheats** (Cheat Upgrades): for one villager or everyone (each button asks you to confirm):
  - max health, cure illnesses (every symptom and any infection, mild or serious), max happiness, max energy, fill up (Fed);
  - Add Running Like; Set Age to 18 (the selected villager only);
  - Change Appearance: any of the game's 50 heads (face and hairstyle) and 50
    bodies (clothes), or a random look. VF1 has no separate clothing or hair
    field, so these two rows are the whole look.
- **Store, Achievement and Collection Cheats** (Cheat Upgrades): store price multipliers,
  complete or reset achievements and collections, and Anti-Spam Software
  Ownership (also needs Free and Guaranteed Cheats).
- **House and Yard** (Cheat Upgrades): fill the house with trash or the yard with weeds, Clean
  House, Clean Garden, trigger or fix all house malfunctions.
- **Time Controls** (its own patch, optional and on by default, as in the Virtual Families 2 patcher; it was part of
  Cheat Upgrades before): pause, resume, Slow, Normal, Fast, 5x and 10x speed, and Time Warp at the store's Time Warp
  price ($2,000 x the Prices slider; free with Free and Guaranteed Cheats). The speed is never saved.
  - **Choose Time Skip Amount** (the Virtual Villagers Fun Patcher's upgrade): type 1 to 72 years and the family
    moves forward that many years, one Time Warp of up to 3 years at a time, with the game running normally between
    them, so birthdays, babies, leaving home and old age happen as after a Time Warp. It costs the Time Warp's price
    once (free with Free and Guaranteed Cheats), charged with the first step. As in VV it is refused while the game
    is paused, and no step is ever made while the game is paused or one of the game's own dialogs (an event, an
    e-mail, a question, a tutorial tip) is up: each step, the first too, waits until the game has run unpaused for
    1 second. Keep the game running (not paused) until a message says the years have passed; loading another save,
    a new family or no one left at home stops it. Each step is a Time Warp record
    in the Family History log.
- **Learning Skills Never Fails** (optional, off by default and in Owner's Defaults; Select All Patches ticks it, as in
  the Virtual Villagers Fun Patcher): every career work session succeeds, at every level. It wins over the
  Skill/Career Practice Success slider.
- **Special Upgrades** (on by default): VF2-style purchases (Brokerage Account, Food Club,
  Health Plan, Lucky Rock) plus a Maid and a Gardener who keep the house and
  yard clean. Each asks the Virtual Villagers Fun Patcher's question first ("Do you want to buy Food Club for
  $10,000? Press OK to confirm, or Cancel."), then says "Not enough money." or "Food Club completed."; buying one
  again removes it (no refund), as in VF2. With them (the owner, 2026-12-13) the Virtual Villagers Fun Patcher's Tech
  and Food Point Doublers in money: the **Money Doubler** ($500,000) doubles every salary payment and the pay for each
  job done, and the **Food Doubler** ($500,000) the food of every grocery bag put in the kitchen and of the School
  Fund-raiser (VV's scope: purchases, cheats, events and rewards are never doubled, except the career pay a Random Event gives,
  which is a salary; after the Difficulty Sliders).
  Each shows VV's picture (104, 105) beside the Buy button and VV's checkmark on it while owned; an owned one's button
  reads Remove, which asks first ("Remove Money Doubler? It is not refunded, and you can buy it again later.") and
  then says "Money Doubler was removed. No refund was issued.". Owned per save in `Slot N.ini` (`MoneyDoubler`, `FoodDoubler`; a save from before them owns neither),
  and on the Owned Upgrades window. The four calls they use (`0x48BDD4`, `0x48F657`, `0x446E70`, `0x419C8A`) are
  the Salary Payouts and Food Gained sliders' own, checked against the vanilla bytes and taken only once a Doubler is
  owned.
- **Services** (with Special Upgrades, on by default): Virtual Families 2's store
  services and upgrades at VF2's prices. Pick a family member and an item; the
  price is shown for that family member, and a family that cannot afford it is
  refused with nothing changed:
  - Time Warp, $2,000: the whole family lives 3 years (61 age units) at once;
    the money it brings is capped at $750;
  - Adoption Services, $4,000: spawn outside child in house (3 years old, male
    or female at random), added to the Family Tree as an adopted child;
  - Boarding School, $1,500 (children): the child leaves home, as a child going
    to college does;
  - Systematic Desensitization, $2,500: every dislike is removed;
  - Psychotherapy, $1,750: happiness below 25 becomes 30-49, 25-49 becomes
    55-74, from 50 it rises by 5-24 (at most 100);
  - Higher Learning Classes, $1,000: one new like at random, if a like place is
    free (VF1's own likes list);
  - Advanced Career Training, $1,100 x (career level + 1), adults: a
    promotion with its new salary; not sold to a Master;
  - Career Change, $1,200, adults: a new career at random (VF1's 108), at
    Beginner.
- **Family** (Cheat Upgrades):
  - **Marriage candidates: Opposite sex / Same sex / Either** (each family its
    own; Opposite sex, the game's own, until changed, also in Owner's
    Defaults): Same sex makes every candidate the head's own sex, Either the
    same or the opposite sex, 50% each, rolled again for each candidate
    (Reject with Allow Reroll too). Each change is a Cheat record in the
    Family History log. It replaces the old Enable Same-Sex Marriage box, and
    a save it ticked reads as Same sex (owner item #11, the Virtual Villagers
    Fun Patcher's couples of any sex as a choice);
  - Allow Reroll of Marriage Candidates;
  - Force Marriage Email, and Divorce Spouse (spouse leaves);
  - next pregnancy one-shots: boys or girls, singleton, twins or triplets, and
    Force Successful Pregnancy (also needs Free and Guaranteed Cheats);
  - **Spawn child in house (male / female)**: the couple's own child, age 2-13,
    optional name, with their names as parents and their looks; it appears in
    the house at once (no game event or popup);
  - **Spawn outside child in house (male / female)**: a child from outside,
    age 2-13, optional name, with no parents and the game's random look, added
    to the Family Tree as adopted; what the game's own Little Visitor event's
    Adopt choice does, without its popup. A refused Spawn button (no family,
    no room for another child, an age outside 2-13, no parent in the house,
    the house is full) says why and writes a "Purchase refused" record in the
    Family History log: the button, the age typed and the reason;
  - Adopt New Person (only after "your family has been lost"; opens the game's
    own Adoption screen), which keeps your money and the Family Tree;
  - Evict Family (everyone leaves the house): resets the Family Tree and starts
    a new family, keeping the money and the house.
- **Story / Cheat Upgrades** (Cheat Upgrades): the Virtual Villagers Fun Patcher's
  Story / Cheat Upgrades window, for a family game. Most of VV's window already has
  its own page here, so this page links to them instead of copying them:
  - Story buttons open Pick an Event, Roll the Dice, Revive a Family Member, the
    Family page, Services, the money and food cheats and Villager Cheats, each
    through the Upgrades menu's own button (same setting, price and questions;
    greyed out when that page is off). Free upgrades are Free and Guaranteed Cheats.
  - **Set exact values** for one family member: age (0 to 100,000,000 years),
    health (0-100; 0 is how the game marks a death, so it asks Yes / No first:
    the family member may die, or the game may behave unpredictably), happiness
    and energy (0-100) and Fed (0-99). A blank box keeps the value. A grown-up made
    a child, a child made older than 18 (Set Age to 18 makes them exactly 18) or an
    age past the game's oldest (75, or 150 with Older Villager Mortality Curve) asks
    first: "Recommended to make a backup of the save. May cause issues with gameplay.
    Continue at your own risk!" (OK / Cancel, Cancel the default). As in VV's
    window, a warning line under the boxes says so (every value may be 0).
  - **Owned Upgrades...**: a tick box for every one-time upgrade the family can
    own: the 15 Home Improvements, the Anti-spam Software and (with Add visible
    mobile version purchases) the Brokerage Account, Food Club, Health Plan,
    Lucky Rock, Maid, Gardener, Money Doubler and Food Doubler. Ticked means owned; the boxes open showing
    what the family owns now. Apply asks first (Yes / No, No the default): each
    upgrade turned off on its own, "Remove X? It is not refunded, and you can
    buy it again later.", and once it is gone "X was removed. No refund was
    issued."; then one question listing every upgrade turned on. Each says what
    turning it back does not undo (the Brokerage Account's rate goes to 1% when
    removed; the Food Club's first delivery and the trophies a Home Improvement
    counts stay). It writes each one the game's own way. Turning one on is free.
    Not listed: the career rooms (levels), the pets, the repairs A Box of Tools
    and Parts makes permanent, services and consumables.
- **Patcher Achievements:** the Virtual Families 2 patcher's achievements that
  fit this game, with the same names (Lucky 70's, Great 80's, Mighty 90's,
  Centenarian, Oldest Person in History, Return of the Rainbow, Spiky!,
  Blue's Clues, A Decade in Blue,
  Achiever Extraordinaire; the maximum coins and food ones use the clamp's limits), kept per village on their own page. The game's
  Trophies screen is unchanged.
- **Flea Market** (off by default): a page listing every tray item the store
  sells, to buy at its normal price at any time. Get for free also needs Free
  and Guaranteed Cheats.
- **Free and Guaranteed Cheats** (off by default): the cheats that give
  something for nothing or never fail. With it on (each also needs its own
  page): Force Successful Pregnancy, the Clothing and Hairstyles page (gives
  any outfit or hairstyle free), Anti-Spam Software Ownership, the Flea
  Market's Get for free, and every Services item, Roll the Dice and Pick an
  Event for free.
  Without it those buttons are hidden and the paid items cost their prices.
- **Roll the Dice:** costs $2,000 (VF2's price), and a Popup Event happens right away,
  through the game's own event system. It asks OK / Cancel first, as every Virtual Villagers Fun Patcher purchase.
  Its button, Pick an Event's and Custom Events', and the Story page's Pick, Roll and Revive buttons show what each
  costs now (times the Prices slider; "free" with Free and Guaranteed Cheats).
- **Pick an Event:** a list of all 71 of the game's Random Events (its Email
  Events and Popup Events, by their own titles). The picked one pops up as soon
  as the Upgrades menu is closed (an Email Event arrives on the computer),
  through the game's own event code, for $2,000 (Roll the Dice's price; free
  with Free and Guaranteed Cheats). An event that can't
  happen right now (for example The Little Visitor with no room for another
  child) does not happen and the money is given back: the game's own rules for
  each event still apply, so no event is ever forced. With the Family History
  Log on it is written as a "Pick an Event" record after the event's own one.
  The window is the Virtual Villagers patcher's Pick Island Event: the list on
  the left (typing a letter jumps to the titles that start with it), the
  picked event described on the right (its kind, where it shows, its price; a
  More Events event's first words), **Pick This Event** and **Cancel** (Esc and
  the X too: nothing picked, nothing charged).
- **Every Random Event Can Happen** (off by default; Owner's Defaults and Select
  All Patches tick it), the Virtual Villagers Fun Patcher's Every Island Event
  Can Happen: the spam e-mail "Funny" (Random Event 4), which the game has but
  never sends, comes like the other spam e-mails (and stops once the Anti-spam
  Software is installed). Its text and effect (nothing) are the game's own.
  With More Events on too, the added events skip their age limits and needs
  (anyone at home, day or night), except TV Night, which still needs a TV.
- **Random Events Scale With Money** (off by default and in Owner's Defaults,
  as Virtual Villagers'; Select All Patches ticks it), the Virtual Villagers Fun Patcher's Island
  Events Scale With Stored Food and Tech Points, with the family's money as
  what is stored: a Random Event's money gain or loss becomes the game's own
  amount plus a tenth of the family's money at that moment, rounded down, and
  never less than the game's own amount (with $5,000, a $50 gift becomes $550
  and a $50 fee becomes $550). It scales the events whose words show their
  amount, the Scratch-Off Lottery Ticket's prize, The Rare Bird's bill and The
  Broken Window; the popups show the scaled amount and the Family History log
  writes it. A price an event names before you choose (the $20 lottery
  ticket, the $100 C.O.D., the cleaning services and the like) stays as its
  words say, and so does the pay a career brings after Professional Network,
  Professional Association Award or Professional Career Training. More
  Events grow the same way, but not an amount their words fix: a price their
  button names (The Ice Cream Truck's $15, Fix-It Afternoon's $20 call, The
  Lost Tooth's dollar), a small amount their words name (Lost Tooth's coin
  under the pillow, Lost Cat Found's small thank-you, the Yard Sale's loose
  change, the library's forgiven late fee, The Big Game's ice cream after a
  loss) or The Family Trip's price; Custom Events keep their own amounts. Nothing is saved, so it can be ticked or unticked at any
  time.
- **Custom Events** (patch Custom Events, on by default): events you write
  yourself in plain text files in the patcher's **Custom Events** folder
  (beside How to Use.txt; the example file there is off and only shows the
  format). The Virtual Villagers Fun Patcher's Custom Island Events: an event
  has a title, its text, up to 7 answers, random outcomes with weights, and
  pages that branch (never in a loop). It is a popup, or with `Kind: email` an
  e-mail that waits on the computer with its answers (`Subject:` and `From:`
  are its two lines there). Its effects are those the game's own Random
  Events already have (money, food, happiness, health, energy, fed, allergies
  or an upset stomach, a cure, a career promotion, house mess, weeds,
  cleaning); `Like:`, `Dislike:`, `Age:`, `Rename:` and `Hairstyle:` for the
  event's person; `Adopt:` and `Child:` (a new child), `Collectible:` and
  `Tray item:`; and the Virtual Villagers patcher's gender presentation:
  `Presentation: other` dresses the person in the other sex's style (the
  recorded sex stays) and `Presentation: own` brings their own style back,
  through Change Sex and Gender Presentation (without that row the change is
  not made and the outcome says so; Content Filter F27 drops such an
  outcome). An outcome with `If: presentation available` comes only while
  that row is on, and another outcome of its choice comes otherwise. `Sex
  change: yes` changes the sex the game keeps for the event's person, exactly
  as Change sex does (a pregnancy goes on; the popup says "<name> is now
  female." or "male."), with the same row, filter and `If:` as the
  presentation. An event with a presentation or an `If:` has `Version: 2`
  under its `Event:` line, and one with a sex change or anything else new here
  (an e-mail, more than 4 answers, the effects from `Like:` on, `Natural:`,
  `Draw weight:`) `Version: 3`, so an older
  patcher leaves it out instead of reading it wrongly. The
  patcher checks every file at Enable/Disable Patches (the
  row's **Settings...** window lists each event and why one is not used) and
  compiles the accepted ones into the game. The picked one pops up as soon as
  the Upgrades menu is closed, for $2,000 (Pick an Event's price; free with
  Free and Guaranteed Cheats). Its popups are the game's own event popups whose
  text **scrolls**, so long text is never cut; the keys 1 to 7 pick an answer,
  and Enter or Esc is OK. With More Events on, **My custom events also come
  by themselves** (the row's Settings... window, ticked at first;
  `--custom-events-natural on` on the command line, where it is off) puts the
  folder's events in More Events' own draw: an event with a bigger `Draw
  weight:` (1 to 10,000) comes more often, `Natural: no` keeps one out, and
  events written in the game come only when you pick them. The game's own
  events keep their odds among themselves. An
  event that lowers or sets health, sets the food to 0 or changes a family member or
  the family for good (`Age:`, `Rename:`, `Sex change:`, `Adopt:`, `Child:`)
  asks "Do this at your own risk?" first (Cancel is the default) when you pick
  it, but not when it comes by itself (`Natural: no` keeps it from coming so);
  lowering health stops at 1. Happiness, health, energy and Fed can also be set
  to a number from 0 to 100 (`Energy: set 0 person`, with `Version: 3`);
  `Health: set 0 person` (or `everyone`) means they die, as anyone in the game
  does, and Content Filters F01 and F03 drop such an outcome. They finish what
  they are doing first. If nobody is left, the game ends and the family starts over.
  - **Write an event in the game** (the Virtual Villagers patcher's Custom
    Island Event window): Custom Events... opens the **Custom Event** window on
    the editor: the **Event title** (a character counter, at most 60), the
    **Description** (`{name}` is the family member in the picture), **Popup**
    or **Email**, up to 7 answers and **Family member in the picture** (Random, or anyone at home).
    Each answer has its button words and 1 to 8 outcomes with their chances
    (1 to 1,000); each outcome has its result words and up to 16 effects, the
    same effects, ranges and refusals as a file's (0 is refused where it
    changes nothing). An event's one answer may have no words: it is then its
    single OK button (as in the Virtual Families 2 patcher). A value out of
    range is refused with a message naming the range. With Content Filter F08
    ticked the sickness effect is refused (and an event that has one is not
    played). **Queue event** saves the event and buys it (the money is checked
    before the window opens; a risky event asks "at your own risk" before the
    price question); **Cancel** keeps what was written for next time.
    **From the library...** lists every event, with **Play This Event**,
    **Edit...**, **Delete** (it keeps a numbered copy of the file first, as
    `Written Events.dat.before delete 1.bak`, never written over) and a
    **Not offered:** note naming what was
    not loaded and why. **Not in this game...** lists what a Virtual Villagers
    event can do that Virtual Families 1 cannot. Written events are saved in
    `Documents\LDW\<game>\Patcher\Events\Written.dat` (in the same format the patcher compiles; the old `Written
    Custom Events.dat` is copied there once and kept), so patching again keeps
    them. They have one page: pages that branch are written in the folder.
- **More Events** (patch More Events, off by default; Owner's Defaults and
  Select All tick it): the owner's 68 new Random Events (29 Email Events, 39
  Popup Events; `patcher/vf1_more_events.py`, the approved drafts word for
  word), played through Custom Events' own engine. Three of them (The Family
  Trip, Milestone, Good News From School / Work) are put together each time
  from the owner's pools of lines, only as the draft groups them and only
  from lines that suit one another (each line is tagged with what it takes
  for granted; `tools/mixer_sense_check.py` checks every combination and
  stops the table's build on a bad one); a family
  trip costs $100 to $500 by the place (the owner's prices, not scaled by
  the Prices slider) and offers only places the family can pay for; "got a
  raise" promotes someone with a career 1 time in 5. When a natural Random
  Event is due, a share from 30% to 50% is drawn each time and is the chance
  that one of these of the same kind comes instead (the Virtual Villagers
  patcher's rule); the game's own events keep their odds among themselves.
  Every roll and draw uses the patcher's own random numbers. Pick an Event
  lists them, the Family History log records them, and the Content Filters
  apply to them. Every Random Event Can Happen skips their age limits and
  needs (TV Night still needs a TV).
- **Family Event Packs** (patch Family Event Packs, off by default; Owner's
  Defaults and Select All tick it; needs More Events): a row of its own
  for More Events' two family-friendly packs (owner items #10 and #27, the
  Virtual Villagers patcher's Isola Grand Event Collection row): 28 events (2
  Email Events, 26 Popup Events) about families of every kind, chosen names,
  coming out and presentation, adapted from the owner's anthology. Nobody is
  ever renamed by them: eight show a new name (`Chosen:`) drawn once from the
  game's own first names, one no family member has, the same on every line.
  Three are for a same-sex couple at home and two for a
  single adult only; Every Random Event Can Happen never changes who they are
  about. Five can dress their family member in the other sex's style
  (`Presentation: other`; the recorded sex never changes), only while Change
  Sex and Gender Presentation is installed and started (`If: presentation
  available`): otherwise another outcome of that choice comes, and Content
  Filter F27 drops those outcomes. One gives its family member a new
  hairstyle (`Hair: random`: any other head row of the game's own, as Change
  Appearance writes it; the game has no separate hair color) whenever another
  can be given (`If: hair available`); it carries no Content Filter. The table marks each pack event and vf1fun.dll reads the
  `FamilyEventPacks` value: without it none of them is drawn, listed by Pick
  an Event or played from a waiting pick.
- **Content Filters** (off by default, in Owner's Defaults and in Select All Patches; its **Settings...** window holds the
  Virtual Villagers Fun Patcher's 28 filters) keep the ticked kinds of
  content out: a game event whose own words touch one no longer happens (up
  to 7 of the 71: The Earthquake, Allergy Season, The Power Failure, both
  Little Visitors and two old friends' e-mails; Roll the Dice and Pick an
  Event leave them out too), a custom event that touches one is left out, and
  a random outcome that alone touches one is dropped. **Content Notes** (on in
  Owner's Defaults only; Select All Patches does not tick it) start a custom event that may show a sensitive
  subject with "Content note: ..."; no game event needs one.
- **Counters** on the menu: Generation and Oldest Villager.

**Presets** (as in the Virtual Villagers Fun Patcher, each with a "?" guide):
**Select All Patches** ticks what the Virtual Villagers Fun Patcher's Select All
ticks (as `--enable-all`): every setting except the Experimental ones,
Fraternal Twins/Triplets, Skin Tones,
Change Sex and Gender Presentation, Content Notes, Content Filters and the
Difficulty Sliders other than 0.1-10x Sickness Speed and 0.1-10x Food Eaten
(their numbers are left as they are); Learning Skills Never Fails is ticked.
**Default Patches** ticks the defaults (every setting except Cheat Upgrades,
Flea Market, Free and Guaranteed Cheats, Learning Skills Never Fails,
Fraternal Twins/Triplets, Skin Tones,
Change Sex and Gender Presentation, Revive a Family Member, All Children Collect
Together, All Three Pets at Once, Sharp Full Screen Picture (AI 4K Filter), Use Unicode
Font, Up to 28 Children, Every Random Event Can Happen, Random Events Scale With Money,
More Events, Content Filters, Content Notes and the eleven Difficulty Sliders: of the 57
settings, 28 are on and 29 off) and sets
every Difficulty Slider back to 1x (the bank to the game's 10%); **Owner's Defaults**
ticks every setting except Up to 28 Children, Use Unicode Font (Render Unicode
with In-Game Fonts is ticked instead), Content Filters, Learning Skills Never
Fails and Random Events Scale With Money, and ticks Sharp Full Screen Picture (AI 4K Filter) with the AI 4K Filter style at Strength 50 and black bars (Big Game Window
stays ticked), and sets the Difficulty Sliders to the owner's numbers (below); **Deselect All
Patches** unticks everything. **Patch Selection Settings...** opens a window
with a search box and one checkbox per patch: tick some and press **Tick
These** or **Untick These**; a patch that needs another ticks it too.

**Search patch names:** (above the patch list, as the Virtual Villagers Fun Patcher's search on each game's tab, with
its "?" guide): typing shows only the patches whose names hold the text, in any case. Only names are searched, never
descriptions; a heading with no matching patch is hidden with its note, and the list goes back to the top. Clearing
the box shows every patch again. Searching never ticks or unticks anything.

Owner's Defaults' "?" guide starts with the owner's own words, in red and bold: "This setting modifies the game to
be generally harder, more expanded and different from the vanilla games. AKA: the preferred way the patcher creator
likes to play. Not recommended for new players!", then: "Get ready to backup saves and double-collect collectibles a
lot. I hope you have a good understanding of the game's mechanics. You will need them to survive. -Lorsieab2, the
Creator of the Patcher"

**Difficulty Sliders** (their own blue section of the patch list, as in the Virtual Villagers Fun Patcher): eleven rows,
each off by default, each with a **Settings...** button beside its "?" that opens its own window with a track and a
number box. The numbers go from 0.1x to 10x in tenths, 1x the normal game; as in the Virtual Villagers patcher the
label reads -10 to 10 (10 is 10 times, -2 half, -10 a tenth). The bank's rate is a whole percent, 1% to 11%.
**Difficulty: Easy / Normal / Hard** (above the sliders, with its "?") sets all eleven at once and ticks the ones it moves
from 1x (or 10%); Normal is the normal game with every slider unticked; Owner's Defaults is separate. The numbers
(`vf1_sliders.PRESETS`, the same as the Virtual Families 2 patcher's):
Easy 0.5x prices, sickness and food eaten, 2x career progress, salary, food gained and practice success, 11% interest;
Hard the other way (2x / 0.5x, 5% interest); age speed, event frequency and collectible frequency 1x in all three. Each slider multiplies on top of the game's own effects and the cheats and items (Health
Plan, Food Club, the Store Cheats' prices, the Lucky Rock, the Brokerage Account): it never replaces or blocks them.
The game's random numbers are drawn exactly as often as in the normal game (a slider's fractions come from
`vf1fun.dll`'s own numbers), and at 1x a slider changes nothing. The numbers are written in
`Virtual Families 1 Patcher Files\settings.ini`, section `[Sliders]` (`patcher/vf1_sliders.py`,
`native/vf1fun/sliders.inc`); on the command line, `--prices-multiplier 2` and so on.

| Slider (row id) | What it multiplies | Owner's Defaults |
|---|---|---|
| 0.1-10x Prices (`PricesMultiplier`) | every store price (items, groceries, outfits, house upgrades) and every Upgrades menu price (Roll the Dice, Pick an Event, Flea Market, Special Upgrades, Services, Bring Back to Life), after the discounts, the cheats and the career level; rounded to the dollar, never below $1; free stays free | 2x |
| 0.1-10x Sickness Speed (`SicknessMultiplier`) | the chance that a healthy family member falls ill (the check every 3 age units, 1 in 100; 1 in 40 with someone sick at home) | 2x |
| 0.1-10x Food Eaten (`FoodEatenMultiplier`) | the food each meal takes (3 a meal, the 3 more wasted at 1,000+ food, a meal plan's food); fullness unchanged | 2x |
| 0.1-10x Career Progress Speed (`CareerProgressMultiplier`) | the career progress of each successful work session (award events still promote at once) | 1x |
| 0.1-10x Salary Payouts (`SalaryMultiplier`) | every salary payment at every level: the pay every 3 age units and the pay for a work success | 0.5x |
| 1-11% Bank Interest Rate (`BankInterestRate`) | the family's rate until it buys the Brokerage Account (the game's 10%); the Brokerage Account still adds 2% a purchase up to 11% (again at 11%: 1%); the Cheat Upgrades rate still overrides it | 1% |
| 0.1-10x Food Gained per Food Source (`FoodGainMultiplier`) | groceries (150), organics (250), the School Fund-raiser (100), the Food Club's 500 a day and its 60 top-up, the cheats' + 100 and + 10,000 food buttons (No Food, Max and Set food to stay exact) | 1x |
| 0.1-10x Age Timer Speed (`AgeSpeedMultiplier`) | the age clock (VF1 counts growing up, pregnancy, old age, hunger, pay and the sickness checks in the same age units, so all of them follow it; time away too) | 1x |
| 0.1-10x Skill/Career Practice Success (`PracticeSuccessMultiplier`) | each work session's success chance (56% Beginner .. 100% Master), never past always; VF1 has no other skills | 1x |
| 0.1-10x Event Frequency (`EventFrequencyMultiplier`) | Random Events, e-mail and popup (the wait between checks is divided) | 4x |
| 0.1-10x Collectible Frequency (`CollectibleFrequencyMultiplier`) | yard collectibles (the spawn chance, on top of the Lucky Rock) | 1x |

**Not live tested yet** -- every site is checked against the vanilla game's bytes before it is changed, and the
arithmetic and the game's own routines with the sliders are run in the emulator (`tests/test_difficulty_sliders.py`).

Six settings change the base game on their own (plus the optional ones below):
- **Older Villager Mortality Curve:** VF2's calibrated old-age death curve, with
  no hard maximum age. Because parents can live on, the Family Tree's Next
  Generation button is also offered once the oldest parent at home is 60 and a
  child survives.
- **Private Adult Romantic Time:** a married opposite-sex couple at six children
  can still have private romantic time (the game refused with "They have enough
  kids already!"), with the stock cooldown, as in the VF2 patcher.
- **All Children Collect Together** (optional, off by default; Owner's Defaults ticks it): dropping one child
  on a collectible in the yard gives the dropped child and every other child at home one copy at once (a new item
  goes into the collection, a duplicate is sold online), and the others walk over for show. The item stays until the
  dropped child picks it up, as in the original game, and nobody is ever paid twice for one item. A child dropped with
  no other child at home is credited the same way, at the drop. Each drop is a Family History record.
- **All Three Pets at Once** (off by default; Select All Patches and Owner's Defaults tick it): the family can have a
  cat, a dog and a turtle at once, as in VF2. The store offers each pet the family lacks; dropping one it has asks the
  game's own "Replace your current pet?" and replaces only that one. Picking pets up is part of
  Pet Fixes. With Cheat Upgrades, its window removes one pet or all of them,
  asking first, each written to the Family History log. The save stays the original game's: the game already saves 30
  pet places. With the patch off, such a save still loads; buying a new pet then replaces all of them (the game's own
  one-pet rule; Fix Vanilla Game Bugs asks first). Its own DLL, `vf1pets.dll`.
- **Pet Fixes** (on by default), with one pet or three. Hold the mouse button on a pet and move to pick it up (VF2's
  way); it lands on the nearest walkable spot. While it is held, the house moves towards the pointer, faster the further it is
  from the middle, with the game's own scrolling for a family member in the hand. A click makes the pet bark or meow (VF2's 9 dog and 5 cat sounds, one at
  random) and react as before; the turtle has VF2's lizard sound, because VF2's own turtle is silent. The sounds are raised to
  the loudness of VF1's own (`tools/louder_pet_sounds.py`). The save is not changed. Its own DLL, `vf1petfix.dll`, and the `Pet Sounds` folder.
- **Fraternal Twins/Triplets** (off by default; Owner's Defaults ticks it). The
  original game's twins and triplets are copies of the first baby
  (`CVillager::InitTwin` 0x485310). With this on, twins are 50% identical and
  50% fraternal; triplets 50% all identical, 25% two identical and one
  fraternal, 25% all fraternal. A fraternal baby is made by the first baby's own
  call again (0x48B2E0) with a random sex, so it has its own sex, head, body,
  likes and dislikes from the same parents, and Skin Tones rolls its tone from
  the parents. The odds of twins and triplets do not change
  (`native/shared/fraternal_twins.h`, the same file as the Virtual Families 2
  patcher's).
- **Clamp Max Money and Food:** coins stay at or under 4,000,000,000 and food at or under
  2,147,483,647 (the VF2 maximums); the original game has no limit and food wraps negative.
  With or without it, an amount too wide for its box in the house or the store is shown without its cents
  (`native/vf1fun/money_box.inc`); the money itself does not change.
- **R Refreshes the Store** (optional, on by default): pressing R (small or capital) in the store redraws its
  Flea Market, the six random items (the game's code calls them the specials), and the random Male Outfit and
  Female Outfit pictures, every time, with the game's own draw and odds. The original game has the same hidden
  key, a small r only, once more than 1 hour of real time has passed since the last draw. The half-price
  grocery, the other items and prices, and outfits already bought (each keeps its picture) are unchanged; it works with the Flea Market page and Free and Guaranteed Cheats on or off; R
  does nothing on any other screen or in the Upgrades menu's Flea Market page, which lists every tray item at once.
- **Scrollable Item Slots (like the Decorate tab)** (optional, on by default): the item tray scrolls like the VF2
  Decorate tab and holds up to 512 items (the Decorate tab's number) plus the two gloves: drag it from an empty place or
  turn the mouse wheel over it. A purchase with the shown places full goes into the list's first empty place. The
  save stays the original game's (the eight places shown); the rest is kept in `vf1slots.dll`'s file beside the save
  (Patcher\Save <N>\Item Slots.dat), which the slot tools carry.
- **Behavior Label Variants** (optional): the caption under a villager varies, using the VF2 patcher's own captions,
  for TV, reading, the web, video games, board games, homework, the sandbox, the flower boxes, naps (with the
  sit-down captions), the pool, career work and private adult romantic time. At the computer, browsing the web
  and playing video games are chosen 50:50, as in VF2 (dropped on the computer or choosing by itself), with
  the computer used as often as in the original game and nothing in the save changed; apart from that,
  behaviors, chances and career progression are unchanged.
- **Allow Older Pregnancies:** mothers over 50 can still conceive (10% at 50, tapering
  to a 0.1% floor from 69), as in the VF2 patcher.
- **Fix Vanilla Game Bugs:** a brand-new family is kept if the game is closed
  without quitting, Power Failure's "keep the food" result text matches
  what happens, a family with a dog is offered the Pet Turtle (the original
  game checked for a dog instead of a turtle), and each outfit bought keeps its
  own picture in the tray and puts on that outfit (the original game showed and
  put on the last one bought for every outfit of a kind; the pictures are kept in
  `Patcher\Save <N>\Outfits.dat` beside each save, and the save is not changed).
  The bank no longer closes the game for a family with $0.42 or less whose members earn no
  pay: the original game's Next 7 Days chart divided by 0 there (0x415392); now it draws its
  bars empty, and every other chart is drawn exactly as before (`tests/test_bank_chart_fix.py`
  runs the game's code and the fix in Unicorn).
  A maximized or full screen game window that comes back from the taskbar or an alt-tab no longer
  shows a frozen picture while the game plays on (`vf1winrestore.dll`), and in full screen or in a window
  bigger than the game's 800x600 picture the mouse acts where the pointer is (`vf1fsmouse.dll`): both are
  bugs of the SDL 2.0.3 `SDL2.dll` the game ships (the same file as the Virtual Villagers games, whose
  patcher fixes them the same way). `tests/test_window_restore.py` and `tests/test_fullscreen_mouse.py`
  drive a real window with the game's own `SDL2.dll` (and, for the mouse, the game's own event pump) on a
  private desktop, stock and fixed. Not yet seen in a running game.
  Picking up a collectible the family already has says "Collecting another item" (v1.25): the original game says
  "Collecting an item for the scientists", a line left over from Virtual Villagers. A translation's own words for
  that line are shown as before.
- **4 GB of memory** (always on; v1.25): the modded program is marked "large address aware", so 64-bit Windows gives
  it 4 GB of addresses instead of 2 GB. HD Graphics needs the room. A folder patched earlier gets the mark the next time
  you click Enable/Disable Patches. The question that button asks says how much memory the game uses with your HD
  Graphics choice (`MEMORY_USE_GB`, `MEMORY_MOST_GB`), what this PC has and what is free.
- **Up to 28 Children** (in the patcher's own **Experimental** section, red heading, after Optional
  Patches, with the warning "Experimental: not yet tested in a running game. Back up your saves before using it."; off by default, and Select All Patches, Owner's Defaults and `--enable-all` leave it off,
  so it is only ever ticked deliberately): one generation may have up to 28 children instead of
  6. Only the first 6 appear in the Family Tree, as before; every child, the
  7th to the 28th included, can be chosen to inherit the house in Next
  Generation. Twins and triplets never take a family past 28 (27 children: a
  twin or triplet pregnancy has one baby; 26: a triplet pregnancy has two), and
  the normal chances are unchanged while there is room. Children 7 to 28 are
  remembered in a small file beside each save (`Patcher\Save <N>\Children.dat`); the save file itself is not changed. Virtual Families 1 natively keeps up to 6 children per generation in its Family Tree, and a household holds at most 30 villagers (2 parents and 28 children). This patch keeps children 7 to 28 in a separate file beside the save, so they never overwrite Family Tree entries; storing more than 6 children in the Family Tree itself would overwrite its entries and glitch the game. Experimental: not yet tested in a running game. Back up your saves before using it.
  It is its own DLL, `vf1kids.dll`, installed only while the setting is on.
  **Not live tested yet** -- see `docs/UP_TO_28_CHILDREN.md`.

- **Family History Log** (a Main Patch, on by default; Select All Patches ticks it like any other): one
  log, the Family History, of every family event, in the Virtual Villagers Fun Patcher's record layout and the
  game's own words: conceptions, births (twins and triplets, with both parents), deaths with cause and age,
  marriages and remarriages (the current spouse, the earlier one and why they left; any sexes), Divorce Spouse,
  who joins (Adopt Outside Child, The Little Visitor, Spawn Child, Adopt New Person) and who leaves home (college,
  Boarding School, The Talent Scout), Next Generation and its heir, a new family, Start Over, Evict Family, Roll the
  Dice, Rename Family, Copy Player Slot, and every Random Event as an Email Event or a Popup Event by the subject line or title the
  player sees, and once a game day a "Daily changes" record for each family member whose health or sickness changed on
  its own (the Virtual Villagers Fun Patcher's; a time skip is one record). A change of looks (an "Appearance
  changed" record: Change Appearance, a skin tone, gender presentation, Change sex, Reset to original) is written at
  the family's next save, as the Virtual Villagers Fun Patcher writes it, so the log never runs ahead of the save. One file per save slot, `Patcher\Save N\Logs\History <k>.txt`, rolling every 2000 records. An existing family gets what its Family Tree holds, marked "backfilled, no
  date", once; a new family or Start Over clears that slot's folder (Backups and pictures kept); Evict Family keeps it. Its own
  DLL, `vf1logs.dll`; every hook is emulated from a live caller. **Not live tested yet** -- see
  `docs/FAMILY_HISTORY.md`.

- **Family Statistics** (a Main Patch, on by default; **requires the Family History Log**): at every save of a
  family slot, a plain text file beside the save, `Patcher\Save N\Statistics.txt` -- the Virtual Villagers Fun Patcher's Village Statistics for a family game. Now: the family
  members at home, the oldest of them, the current generation. Counted from the family's own Family History log:
  generations begun, babies conceived, babies born (single births, twins, triplets), marriages (remarriages,
  same-sex marriages), divorces, who joined and how, who left home and why, deaths by cause, the oldest age at
  death, family members revived, Random Events (Email Events, Popup Events), Roll the Dice and Pick an Event used.
  Every row counts exactly what it says; what Virtual Families 1 does not record (money earned or spent, careers
  reached) is left out rather than guessed. The statistics belong to the living family, not to the slot: a new
  family in the slot (nobody shared with the family recorded at the last save, or the record unreadable) starts
  new statistics and the old files are moved aside, never deleted; a file open in another program is never
  replaced; the state file is versioned. Its own DLL, `vf1stats.dll`, holds no game address: `vf1logs.dll` loads it
  and chains theGameState's Save slot for it. **Not live tested yet** -- see `docs/FAMILY_STATISTICS.md`.

- **Family Members Have Last Names** (a Main Patch, on by default), the Virtual Villagers Fun Patcher's last names:
  the founder takes the family's name; a baby takes the father's last name (the default), the mother's, either
  50:50, or one the family has ever used, by the family's rule, and a person's own rule for their children (also
  "Random from the list") always wins, a coin for each child when the parents' own rules disagree; an adopted child
  (The Little Visitor, Adopt Outside Child) takes the family's last name, as a baby of the current couple would (the
  family's name when that gives none); a married-in spouse arrives with a random last name from the list (the
  owner's 101 and the Virtual Villagers games' 50) that nobody at home has and that is not the family's name, as
  the Virtual Villagers patcher's arrivals (any name from the list once every one is taken). A typed name with a last name in it is kept; a last name is
  added only when the whole name fits (18 bytes, what the game keeps of a name, or 1,200 with a Unicode setting
  on). The rules live in
  `Patcher\Save <N>\Last Names.dat`, set in the Tools tab's **Last Names...**
  window, which also gives living family members a last name in the save and every log (with a backup). Its own
  DLL, `vf1last.dll`, never uses the game's random numbers. **Not live tested yet** -- see `docs/LAST_NAMES.md`.

- **Custom Stuff: Your Own Names** (`CustomNames`, on by default) and **Custom Stuff...** (Tools tab), as the Virtual
  Villagers Fun Patcher's: the player's own first names and last names join the game's. The window (`patcher/vf1_custom_stuff_window.py`)
  keeps three lists, `First Names - Male.txt`, `First Names - Female.txt` and `Last Names.txt` (UTF-8, one name a line,
  the Virtual Villagers patcher's format), in the patcher's `Custom Stuff` folder; Check says why a name is refused,
  AI Help writes a prompt and a template, and Save (and every patch) copies the checked names to
  `Virtual Families 1 Patcher Files\Custom Stuff` in the patched copy, read as the game starts. `vf1custom.dll` hooks the one place where the
  game copies a name from its list (`CVillagerBio::SetRandomName`): with the game's list of S names and C of the
  player's for that sex, one of the player's comes with chance C / (S + C). The half of names the game builds from
  syllables is untouched, no name of the game's is replaced, and nothing is written into the executable file or a
  save's layout. Last names join Family Members Have Last Names's list wherever it draws from it. With empty lists nothing is changed.

- **Custom Stuff: Your Own Likes and Dislikes** (`CustomLikes`, on by default), the same window's Likes and Dislikes tab:
  the player's own likes and dislikes (`Likes and Dislikes.txt`, up to 16 letters each) join the game's. Right after the
  game picks a new person's likes and dislikes, `vf1likes.dll` makes each pick one of the player's C with chance
  C / (S + C), S the game's own list; it uses none of the game's random numbers and changes nobody who is already there.
  A line `racing = running` gives the word the effect of the game's own "running"; a word with no effect is only shown.
  The save only ever holds the game's own numbers: a stand-in with that effect, or one no code of the game asks about.
  Who has which word is kept in `<save folder>\Patcher\Save N\Custom Likes.dat`,
  which follows renames, Next Generation and Revive as the looks files do. The text routines the Details and Adoption
  screens and the Family Tree use (0x481E20, 0x481420) show the player's word, and so does the Family History
  log when a like or dislike changes. Other tools that read the save's numbers alone show the stand-in. See `native/shared/custom_likes.h`, the same file as the Virtual Families 2 patcher's.

- **Number Duplicate Names Automatically** (a Main Patch, off by default; Owner's Defaults and Select All Patches tick it,
  the owner's decision of 2026-12-17; needs Family Members Have Last Names), the
  Virtual Villagers Fun Patcher's "Number villagers who share a name automatically": a baby named like a living
  family member takes the next number as it is named ("Chip Kenobi" is born "Chip Kenobi II"; with a Chip Kenobi I
  and III at home, IV), right after its last name, so the Family Tree, the Family History log and Skin Tones see the
  numbered name. A number is never given twice: every number given, and every number Repair Saves & Logs' Number
  duplicate names gives, is kept in `Patcher\Save <N>\Number Names.dat`. The namesake who already had the name becomes "I" at the next Repair Saves & Logs;
  a name too long for the game or one already numbered is left for Repair Saves & Logs; a 7th to 28th child (Up to 28
  Children) is numbered too, through the game's ChangeName as its last name is. Each save's own setting is Repair Saves &
  Logs' **Number family members who share a name automatically** tick (the file's `auto` line, as the Virtual
  Villagers patcher's tick): off, that save's babies are not numbered and the Number duplicate names row is not held
  ticked. Its
  own DLL, `vf1numbers.dll`, holds no game address: `vf1last.dll` loads it and asks it for each baby's number.
  **Not live tested yet** -- see `docs/NUMBER_NAMES.md`.

- **Skin Tones** (a Main Patch, off by default and in Select All Patches; Owner's Defaults ticks it): every family member
  drawn in one of eleven skin tones, Default/Base Game (the game's own skin) then S1 Porcelain to S10 Ebony, looking
  exactly like the Virtual Villagers Fun Patcher's tones (its recolour, number for number: `patcher/vf1_skin_art.py`).
  Random tones (any of the eleven) for founders, newcomers and the family the first time; **Preferred skin tone** (in
  the patch's Settings... window) gives one tone to about 4 in 5 of them instead. Babies inherit from their parents
  by the head rule on the scale (about 1 in 20 is quite different from both); **Random inheritance** (a tick and a
  Chance of random skin tone, 1 to 100, in the same window) gives that share of babies any tone instead. Default
  Patches: No preference, Random inheritance off; Owner's Defaults: No preference, Random inheritance on at 50.
  Changing a tone in the game is always free. The "?" shows the ten tones on a woman and a man, drawn from your own game's pictures. Its own DLL,
  `vf1skin.dll`. **Not live tested yet** -- see `docs/SKIN_TONES.md`.

- **Change Sex and Gender Presentation** (a Main Patch, off by default and in Select All Patches; Owner's Defaults
  ticks it): the Virtual Villagers Fun Patcher's Change sex and Gender presentation, free, in Change Appearance (the
  Details screen's Upgrades button) and in a Looks area of the Upgrades button's Villager Cheats (needs Cheat Upgrades). Change sex (Yes / No, No the default) writes the sex
  field (`CVillager +2A38h`) and the current generation's own Family Tree entries (valid, slot, name); the head and
  body numbers, name, skills, career, marriage and parent records stay; a pregnant family member stays pregnant (the
  delivery reads no sex); babies follow the game's own rule (the Matriarch and Patriarch are found by the field; no
  gate added or removed). The birth sex and the presentation flag are kept in `Patcher\Save N\Gender.dat`, each change in `Patcher\Save N\Sex Changes.txt`, and an "Appearance changed" record (How: Change sex; a presentation change adds VV's "Old gender
  presentation" / "New gender presentation" lines) with the Family History Log on; the Family Tree Maker reads the
  Sex Changes file and those records so a person keeps one place whichever sex a record shows (`vf1_sex_changes.py`); Up to 28 Children,
  Revive a Family Member and Original Looks follow through `VvfpFamilyMemberSexChanged`, Skin Tones through its own
  `VF1Skin_ToneOf` / `VF1Skin_ToneGive`. Gender presentation splices the three draws that read the sex (DrawVillager
  0x48B58F, the portrait 0x486BD7, the Random Event picture 0x486DE4) to read the drawn sex; each site is pinned
  (`native/vf1looks/vf1looks_sites.h`, checked against the vanilla exe by `tests/test_looks.py`) and nothing is
  spliced unless all three still hold the stock bytes. Its own DLL, `vf1gender.dll`; the exe file is not changed.
  **Not live tested yet.**

- **Original Looks** (a Main Patch, on by default; Reset to original needs Cheat Upgrades): keeps each family
  member's first-seen sex, head and body (not the skin tone) in `Patcher\Save N\Original Looks.dat` (a look the game itself gives is folded in; the patcher's own changes are not)
  for Villager Cheats' "Reset to original", free: the original head and body, gender presentation off and the sex
  back through Change sex, then Skin Tones' reset to the birth tone (`VF1Skin_ToneReset` when Skin Tones has
  it, else its own `VF1Skin_Reset`); one "Appearance changed" record (How: Reset to original). Copy, Move and Delete
  Player Slot and Back Up Saves carry the files with the slot's own folder. Its own DLL, `vf1origlook.dll`.
  **Not live tested yet.**

- **Upgrades Button on the Details Screen** (a Main Patch, on by default in Default Patches and Owner's Defaults, as
  the Virtual Villagers Fun Patcher's Villager Details Upgrades button): an Upgrades button beside Done on the
  Details screen opens Villager Upgrades for the family member shown, with VV1's rows and prices in money: Grant
  Youth ($50,000: 35 years younger, at least 5, a grown-up at least 18, never older), Grant Running ($40,000: the
  Running like, its dislike removed), Set Age to 18 ($50,000) and Change Appearance ($5,000: a picker with a live
  preview from the game's own sheets, the head look Auto / Young / Old and VV's Head by hair color buttons (Black,
  Brown, Red / Ginger, Blonde, Other: a head of the drawn sex with that hair, from the game's 50 heads of each sex
  sorted by their hair in `details_upgrades.inc` kDuHair); charged once, only on an OK that changes something). Under them, for the whole family (the owner, 2026-12-13: VV's Tech screen rows), Grant Running to All
  Family Members ($1,000,000: VV2's ApplyVV2RunningToAll, every living family member's Running dislike removed and
  the like given where a like place is free) and All Family Members are Exactly 18 ($1,000,000: VV2's ApplyVV2AgeToAll,
  the age moved to 18), paid once and only when someone changed, with VV2's result words; and Change Appearance for
  All ($450,000: VV2's dialog 214 without its masks: for men and for women a Body and a Head cycler, each with "No
  change" first; the family-wide Heads, Off / Random (by sex) / All Black / Brown / Red / Ginger / Blonde / Other Hair,
  by Change Appearance's hair groups, and Bodies, Off / Random; the Head look rows, Leave as is / Auto / Young / Old /
  Random; the Skin tone list; Undo changes and Reset to original. VV's price question first; OK plans every living
  family member's look, warns once about head genetics, and pays once, only when someone's head, outfit or head look
  changed; a skin tone alone is free. It writes only through the looks writers Change Appearance uses (the record with
  Original Looks' patcher change, the family tree and Last Names, Head Look's file, Skin Tones' file): no file of its
  own. One record for each family member changed and one for the purchase); then Choose Time Skip
  Amount. Each asks OK / Cancel first; prices follow the Prices slider and Free and Guaranteed Cheats makes them
  free; every upgrade is written to the Family History log (a whole-family row: a record for each family member it
  changed and one for the purchase). Each row has VV's picture beside it and VV's checkmark
  badge, which VV shows only on an owned doubler, so it stays hidden here: the icons are VV's own, byte for byte
  (`native/vf1fun/origins`, built in by `native/vf1fun/vf1fun.rc`; `data/origins_icons_source.json`). The head look
  is kept in `Patcher\Save N\Head Look.dat` by its own DLL, `vf1headlook.dll`, which splices the game's three
  compares of the age with 45 years (DrawVillager 0x48B5AE, the portrait 0x486CD2, the Random Event picture
  0x486DF3; pinned in `native/vf1headlook/vf1headlook_sites.h`, checked by `tests/test_details_upgrades.py`).
  **Not live tested yet.**

- **Sharp Full Screen Picture (AI 4K Filter)** (a Main Patch, off by default; Owner's Defaults and Select All Patches
  tick it; the owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k
  filter"): the Virtual Villagers Fun Patcher's own filter (an edge-directed 2x step, run twice for 4x when the picture is
  shown at more than twice its size, then a Catmull-Rom fit; no art is replaced), an AI filter, draws the game's 800x600 picture at the
  window's own size, up to 3840x2160, on its own Direct3D 9Ex device. It does not size the window itself: with Big
  Game Window (1024x768) on (the default) it draws in that 1024x768 window. Over 20 ms of GPU time per frame it steps
  down to 2x for the session. The **Upscaling tab** (the owner, 2026-12-08: "I'd like options: Pixel-sharp / the 4k
  filter (rename to AI 4k filter) / the graphics replacement"; "use the fish tycoon chats approach"; 2026-12-11/12:
  every picture setting there and only there, as the Virtual Villagers Fun Patcher's) holds the filter's switch (the
  patch's own tick; the row is not on the Patches tab and has no Settings window) and **Picture size**: Off (the
  game keeps its own shape: nothing installed with the filter off, black bars with it on) or Stretch to Screen (the
  whole screen; with the filter off it installs the DLL with `Style=pixel-sharp`, the plain game picture made big),
  kept in the local settings file as `upscaling_fits` (`{"vf1": "off"|"stretch"}`; an older `sharp_picture_fit` is
  read: `bars` is Off) and Off in Default Patches, Select All Patches and Owner's Defaults (`settings.ini`
  `[SharpPicture] Fit`). It picks the style, written to `Sharp Picture.ini` (`[Sharp Picture] Style=ai-4k|pixel-sharp`,
  `Stretch=0|1`, `Strength=0..100`) beside the DLL whenever it is installed: AI 4K Filter (the default) or
  Pixel-Sharp (each game pixel a crisp square block, seams softened, one pass), and the AI 4K Filter's **Strength**
  slider (picture kit v5; 0 to 100 in steps of 5, 50 by default and in Owner's Defaults; "Strength: lower keeps the
  original pixel art; higher is smoother (more AI look)"): the filter's last pass mixes it with Pixel-Sharp, 100 is
  the filter exactly as before. Under it a **live preview** (picture kit v6, `filter_preview.PreviewPane`; the
  owner, 2026-12-09: "make the pic a screenshot of the details screen with a villager on it! for each individual
  games") shows the game's Details screen with one family member as the filter will show it on this screen with
  the chosen style, Strength and fit. `patcher/vf1_picture_preview.py` draws that screen at run time from the
  chosen game folder's own pictures (VD_BG_2.jpg, the bars, the Picture Studio's portrait at (123, 194), the name
  and age in the game's fonts; no game picture ships); without a readable game folder the kit's test picture is
  shown. numpy is optional (`Launch_GUI.bat` offers it once): without it the preview is smaller and drawn in plain Python. Upscaled Art and every other upscaling are on hold (the
  owner, 2026-12-09: "hold on the upscale work until I say so"): not offered, and an older `Style=upscaled-art` is
  read as the AI 4K Filter. The shaders and the Direct3D side are the Fish and Plant Tycoon Fix Patcher's
  **picture kit** (KIT_VERSION 7.4, its commit 630fd48: `native/common/sharp_picture.hlsl` / `sharp_picture.h`, and
  `src/picture_kit`, whose `styles` give the tab's choices and the ini's text), byte for byte, never edited here
  (`tests/test_picture_kit.py` checks its SHA256SUMS; `patcher/vf1_picture_kit.py` holds Virtual Families 1's own
  side; a release ships it as `picture_kit\` beside the modules) (the owner, 2026-12-09: "all chats need to
  coordinate so they have the same upscaling implementation, code etc!!!"). The game is not DPI aware, so above 100% Windows scaling Windows enlarges the finished
  picture. Its own DLL, `vf1sharp.dll`; the full screen mouse fix (`vf1fsmouse.dll`) asks it where the picture is.
  **Not live tested yet.**

- **Big Game Window (1024x768)** (a Main Patch, on by default; needs Fix Vanilla Game Bugs): the game's window opens
  at 1024x768 (the Virtual Villagers games' size) instead of 800x600, about the same middle, and comes back at
  1024x768 after full screen, with Sharp Full Screen Picture on or off (the owner, 2026-12-05: "Always big"). The game
  is not DPI aware, so Windows shows it at 1024x768 times the display scaling. SDL's logical size still fits the
  800x600 picture to the window, and Fix Vanilla Game Bugs' mouse fix (`vf1fsmouse.dll`) puts the mouse on the right
  pixel; without that fix installed the companion changes nothing. Its own DLL, `vf1bigwindow.dll` (the window-size
  part that was in `vf1sharp.dll`): two import entries, `SDL_SetWindowSize` and `SDL_SetWindowPosition`.
  `tests/test_big_window.py` drives a real window with the game's own `SDL2.dll` and event pump on a private desktop.
  **Not live tested yet** with the filter off.

- **Render Unicode with In-Game Fonts** (a Main Patch, on by default): the game types, keeps and shows any
  Unicode text with its own fonts. Typing in the game's own name boxes takes every character the keyboard gives
  (accent keys, dead keys, Alt codes, an input method's text; the stock game drops any SDL text event longer than
  one byte and any key from 0x80), and backspace deletes a whole character. Names are stored in the
  save's own name fields (no field is made bigger; a name is cut only between whole characters) one letter at a time: a
  Windows-1252 letter as its one byte, any other letter as UTF-8; each valid UTF-8 sequence reads as its letter and every
  other byte as before, one byte one character. Every piece of text is drawn letter by letter as the
  game draws its own: the game's letter (U+0020..U+007F, U+00A2..U+00FF), else a patcher-made letter in the
  font's style (`payload\UnicodeText`, made by `scripts/build_vf1_glyphs.py`: accented letters built from the
  game's own letters and accents, the rest drawn by Windows in the font's face, size and coverage; about 3,000
  per font), else a letter Windows draws on the spot (Segoe UI, Segoe UI Historic, Symbol, Emoji, Yu Gothic,
  Meiryo, Microsoft YaHei ... Noto Color Emoji: the shared Unicode spec's chain), else a box. Emoji (with Use
  Unicode Font too) are colour pictures drawn by DirectWrite and Direct2D (`native/vf1text/glyph_color.inc`), never
  tinted by the text's colour, as is any letter from a colour font; a country flag is its two letters; without
  Direct2D or with `settings.ini [UnicodeText] ColourEmoji=0`, black and white. The stock game, or the setting off,
  loads, shows and saves such a save without harm, showing each byte as a Latin-1 letter ("Zoë" as "ZoÃ«").
  Its own DLL, `vf1text.dll`; all of it is run on the real exe in the emulator, including letters drawn by the
  machine's own GDI. **Not live tested yet** -- see `docs/UNICODE_TEXT.md`.

- **Use Unicode Font (overrides in-game fonts)** (a Main Patch, off by default; Owner's Defaults leaves it off): the
  same typing and storage, but every letter, the game's own too, is drawn by Windows in a font chosen with
  **Unicode Font...** on the Tools tab (any installed font or a .ttf/.otf/.ttc file; Segoe UI when none), then
  Segoe UI and the same fallback chain. Each of the four game fonts keeps its height, baseline, weight and
  colour; its size is fitted so a reference line is as wide as the game font draws it (60% to 130% of its own
  size), so layouts still fit. It cannot be on with Render Unicode with In-Game Fonts: manifest `excludes`,
  enforced in the window (ticking one unticks the other; Select All and Enable All Main Patches keep Render;
  Owner's Defaults keeps Render too), in Patch Selection Settings (ticking both is refused) and on the
  command line (`--enable` of both is refused). Its own DLL, `vf1font.dll`: the same source as `vf1text.dll`
  built with `VF1_FONT_MODE`.

- **Translations** (a Main Patch, on by default): the game in another language, chosen with **Translations...** on
  the Tools tab; the choice applies from the next game start, with no re-patching. The file format is the one
  every patcher of this family shares (the Virtual Villagers Fun Patcher's `docs/translation-file-format.md` v1:
  tab-separated `Key / English / Translation / Notes`, keys `strings/<id>~<sha256-8>`, UTF-8 with a BOM, choices
  `{SUBJECT: key=text | ...}` with `m`/`f`/`o` and CLDR plurals), plus the game's own person choice `{il/elle}`.
  Its own DLL, `vf1tr.dll`, loaded last by `vf1fun.dll`: it sets the override pointer of each translated line in the
  game's static string records, which `GetString` 0x44FD90 and the template filler 0x44FDD0 already honour, so no
  code of the lookup changes; a missing or bad line stays English, and every line is held to the room the game gives
  it (a scan of the vanilla code, `tools/build_vf1_translation_limits.py`; eight data-driven copies are guarded).
  The Family History log keeps its English words. See [docs/translations.md](docs/translations.md).

- **Keep the Game's Own Log (ldwLog.txt)** (a Main Patch, on by default): the game's own log writer (0x40B9D0,
  the LDW engine's, the same bytes as Virtual Villagers') is replaced at the game's start by `vf1gamelog.dll` (the
  Virtual Villagers Fun Patcher's `VVFP Game Log.dll`, ported): `ldwLog.txt` in the save folder is appended to
  instead of erased at every start ("wt", 0x4B285C), each line is written at once, each start is marked
  `---- Game started ----`, an exact repeat is written once a minute with its count, at most 1,000 lines a minute,
  and at 4 MiB the file is kept as `ldwLog <n>.txt`. Another build of the game installs nothing. Its rules run in
  `native/vf1gamelog/game_log_harness.c` (`tests/test_game_log.py`). **Not live tested yet.**

- **Full Names on the Details Screen** (a Main Patch, on by default; `native/vf1fun/details_names.inc`): the stock
  Details screen's name box (made at 0x44A69E for 21 spaces: 105 pixels, centered on x = 128) is written back into
  the member when the screen closes or another member is picked (GetText(local, 0x13) at 0x44BCE1 / 0x44BDDE, then
  FamilyTree::ChangeName and strncpy 0x19), and its draw (0x40D140) deletes bytes from the end of an editable box's
  own text until it fits, so just opening the screen cut a wide name ("Bartholomew Christopher" to "Bartholomew")
  or a name of 19..24 bytes (Spawn Child, Adopt Outside Child) for good. vf1fun.dll widens the box to the name plate
  (177 pixels, 40..217) and, with neither Unicode setting installed, draws a fitted copy (its start with the
  Windows-1252 ellipsis, or the end being typed), gives the game "" at those two GetText calls while the box
  holds the name it was given (the game then skips both copies), and stops typing at 18 bytes. With
  vf1text.dll / vf1font.dll installed they already keep and fit the whole name (names.inc), so only the box is made
  wider. `tests/test_details_names.py` runs the game's own code for it. **Not live tested yet.**

Players: see [release/How to Use.txt](release/How to Use.txt).

## The patcher window: Patches and Tools

The window has two tabs, as in the Virtual Villagers Fun Patcher:
- **Patches:** the patch selection (Patch Input, Patch Settings, Dry Run, Enable/Disable
  Patches, Restore Backup) exactly as before, with Check for updates in the header.
- **Tools:** things that are not patches. Every list in the tools' windows (backups, families, slots, the How to Use
  topics) has a vertical and a sideways scroll bar, each shown only while the list is taller or wider than its box
  (the Virtual Villagers Fun Patcher's lists; the owner, 2026-11-11: scroll bars everywhere). For now:
  - **Back Up Saves:** copies the modded game's save folder
    (`Documents\LDW\Virtual Families - Modded`: the `Virtual Families<N>.ldw` slot saves, plus the patcher's own
    `Patcher` folder with a folder for each save: its settings, Children, Outfits and other files; an older save folder
    has them in `Virtual Families 1 Patcher Data`) into a new `Backups\<date and time>` folder inside it. The save folders are found
    automatically (Documents is read from Windows, so a OneDrive-redirected Documents works). A running game is
    paused for the copy and resumed; every copy is checked against the original (size and SHA-256); an existing
    backup is never replaced, and a copy that fails is kept as `... INCOMPLETE` and never offered for restore.
    Game speed is set to Paused in the backup's family saves (the copies only; your own saves are unchanged), so
    a restored backup opens paused and never catches up on the time since it was made. Only a family at Normal is
    paused; a save at another speed, or one that cannot be read, is copied exactly as it is. A backup's Children
    file that matched its family save is re-matched to the paused copy (as Copy Player Slot does), so a restored
    backup keeps every extra child, including those who left home or died; one that did not match is copied as
    it is. A file whose place in the backup would be 260 characters or more (a deep save folder) is kept under a
    short name in the backup's `Patcher Long` folder, its place named in that folder's
    `Index.txt` (as the Virtual Villagers Fun Patcher does); Restore Saves, the Backups window, Delete
    Player Slot and Repair Saves & Logs read it there, and a restore puts it back at its own place.
    Back up before Start Over: with the Family History Log on, Start Over wipes everything the patcher kept for
    that save slot, in `Patcher\Save <N>`: its logs, statistics, data (the looks too) and its
    Family Tree files (the tree file, page and report). It keeps the slot's Backups folder, the before-repair backups
    (in the save folder's Backups) and every picture: the tree pictures, exported and pasted ones too.
  - **Restore Saves:** lists the backups (newest first) and puts one back, the whole folder or one save slot.
    One save slot means the slot's saves and its `Patcher\Save <N>` folder (its settings, Children, Outfits and
    other files, Family History log, Family Tree files), so they all go back
    together.
    The game must be closed. It shows exactly which files will be replaced, added and removed, **asks you to
    confirm**, and first backs up your current saves as `<date> Before Restore`; if the restore fails
    part-way every file is put back. **Delete Backup...** removes a backup you no longer want (it asks first).
  - **Backups...** (Tools tab, beside Check Saves & Logs, as the Virtual Villagers Fun Patcher's Backups... button)
    and **Details...** (in Restore Saves, for the backup chosen there, and under each backup Back Up Saves made): the
    Backups window, as the Virtual Villagers Fun Patcher's. Backups... opens at the first save folder found and its
    newest backup. Pick the save folder; its backups are listed newest
    first, each with its date and time, the family in each slot, its file count and size. Choose one to see its
    folder, size, the save slots it holds and whether the game's own log is in it, and for each family save: the
    family's name (the whole name, from the backup's Names file), the slot menu's name when it differs, the family
    members (living, at home and left home; anyone who died whose body is still in the house; babies on the way),
    the generation, money, food, the game speed (or Paused), the family's game clock, when the family began,
    **last played** (the save's own time, when the game wrote it), **last saved** (the save file's own time),
    **real hours played** (the Virtual Villagers patcher's Real Hours Played: the real time from when the family began
    to when the save was written, time the game was closed included; read from the save, as Family Statistics has
    no such row, and left out when either time is unknown) and the patcher logs kept for that save. The values are read by the same code as Game Mechanics, Game Speed and
    Restore Saves. A value that cannot be read says "unknown", never a guess, and a save that cannot be read says
    why while the rest of the backup is still shown. The window only reads: no save, backup or setting is changed.
  - **Last Names...:** Family Members Have Last Names' rules (the family's, and each living person's own for their
    children) and the last name of everyone the family tree knows, living and dead, picked from the list or typed.
    Setting one person's last name, or picking another rule, fills in every generation's boxes by the rules, living
    and dead, and brothers and sisters share a name you give one of them (a box typed by hand is never changed); **Random last names...** gives random names from the list (only those with none, or everyone; each
    their own, or one per family with the children following their parents by the rules; a Seed and Reroll);
    **By generation** sets a whole generation (1-30) or each person in it, and the later generations follow. A
    last name the rules do not give is marked with the one they do (never one you gave yourself), and **Fix wrong last
    names** puts them right; **Suggest by the rules** also fills in the missing ones; **None for all** empties every
    box; a row with no last name is highlighted; **Sort by** orders the list; a tick says whether the second word of a
    name such as "Mary Ann" is a last name. The
    changed names show in red bold and nothing is written until Save; a changed last name renames the person in the
    save, its older copies, every data file, every Family History file and the family tree, only while the game is
    closed and after a `Before Names` backup (`docs/LAST_NAMES.md`).
  - **Rename Family...:** renames a family in a closed game's saves (the game must not be running). Pick a save
    slot and type the new name (1 to 1,200 bytes, refused, never cut; a name longer than the save's 19 bytes is
    kept there as its short form and whole in the slot's Names file, `docs/UNICODE_TEXT.md`; the window says so, and
    what the game then shows). It writes the verified
    family-name field of the slot save (and of its two older autosave copies when they hold the old name) and the
    slot-menu name in `Virtual Families0.ldw` (`docs/vf1-save-format.md`), first backing up everything as
    `<date> Before Rename`; every file is checked after writing and put back if anything fails. A family
    with a Family History log gets one `Family Renamed` record in its newest file (old files keep their name).
    The slot's Children files that matched the renamed saves are re-matched to them (as Copy Player Slot does),
    so the game keeps every extra child (7 to 28) on the next load; one that did not match is left as it is. The
    Revive, Skin Tones, Event Mail and Time Skip files are re-matched the same way (a time skip under way goes on).
    The module is `patcher/vf1_rename_family.py`, tested in `tests/test_rename_family.py`.
  - **Check Saves & Logs... / Repair Saves & Logs...:** the Virtual Villagers patcher's two log tools, for one
    family (pick the save folder and the family). Check only reads, so the game may run: the save and its older
    copies (readable, not cut short), the slot menu's name, every family member's health, needs, moods, fertility
    and "Wants kids?" against the ranges the game's own setters keep (`docs/vf1-save-format.md` 2.7), the Family
    History log (each file whole, the family members at home against its records, Death records of the living, its
    generation against the save's), the Names file, the Up to 28 Children / Revive / Skin Tones files (readable,
    describing the save beside them), the Last Names file, Family Statistics' state file, `Slot <N>.ini` and
    `ldwLog.txt`; each line OK, WRONG, NOTE or UNCHECKED. Repair, only with the game closed and after a
    `<date> Before Repair`, offers what can be put right safely, as a checklist: end a cut-off Family
    History record, set a damaged sidecar aside as `.unreadable-<k>.dat` (as its DLL does), add a long name's lost
    Names line when the log proves the whole name, and set out-of-range values to the nearest end of the range
    (the sidecars re-matched to the changed save). Every file is written through a temporary file and read back;
    any failure puts every file back. The module is `patcher/vf1_log_tools.py`, tested in `tests/test_log_tools.py`.
  - **The read-only reconciliation** (the Virtual Villagers patcher's `vv_reconcile.py`): every window that picks a
    family (Check / Repair Saves & Logs, Rename Family, Copy / Move / Delete Player Slot, Last Names, Skin Tones,
    Game Speed, the Family Tree Maker) runs it on a worker thread when a family is chosen and shows one line, such
    as "Reconciliation (read-only): nothing lost, no contradiction (6 family members followed).". It follows every
    family member through the save, the game's two older copies of it (never the patcher's Backups), the save's
    Family Tree and the Family History log by who they are (sex, head, body, voice, parents' looks; namesakes told apart by their looks) and
    lists each contradiction (someone gone with no Death, Left Home or Divorce record, a rename or a sex change
    with no record, a Family History file missing from the run, records dated after the save) as a question, with the
    Virtual Villagers patcher's question ids and choices. The report is
    `Patcher\Save <N>\Logs\Reconciliation.txt`
    (Copy / Move / Delete only read; Copy and Move leave it out). The modules are `patcher/vf1_reconcile.py` and `vf1_reconcile_view.py`,
    tested in `tests/test_reconcile.py`.
  - **Asking the player, and Answered questions** (the Virtual Villagers patcher's Repair Saves & Logs questions and
    `vv_answered_questions.py`): Repair Saves & Logs' checklist asks the reconciliation's questions (**Answer the
    questions...**: each with its choices and "Don't know (leave it)", chosen until another is picked). When Repair is
    pressed, any answer other than "Don't know" is kept in
    `Patcher\Save <N>\Log Decisions.json` (the
    Virtual Villagers patcher's Log Decisions format, kind `reconcile`) and the question is not asked again: the
    reconciliation shows it as a note, "You answered: ...". **Answered questions...** lists every answer kept, newest
    first, with its date and whether it matches a question now; an answer may be changed or cleared (asked again).
    One answer is carried out as the Virtual Villagers patcher carries it out (the owner's answer to Q59,
    2026-12-14; its `vv_log_tools.approve_repair` and `vv_reconcile.remember` / `give_names_back`): "<the record's
    name> is right (give the name back)" to a rename question. Then the save folder is backed up first ("Before Names"), and a living family member gets the name back in the save, its older copies, the data files
    matched to them, every Family History line naming them with their looks (and one "Last names given" record, How
    "Repair Saves & Logs (your answer: the name given back)"), the Family Tree Maker's files, the Names file and the
    Last Names file (Family Members Have Last Names' renames, `vf1_last_names.give_last_names`). Someone who is not
    a living family member gets it in the Family History log, never a Death or Left Home record, and in the save
    only as the father's or mother's name (record +0x3C / +0x56, char[26]; `docs/vf1-save-format.md` 2.4) in each
    living child's record at home, and as the father a living mother at home is expecting by (record +0x84,
    char[0x1C]; VV's "expecting" field), that names them by name and looks, the data files matched to the save again;
    their own records are untouched (VV's renames with `dead=False`: its `src/vv_last_names.py` rewrites every
    living villager's parent and expecting-father names that name the renamed person; the owner's answer to Q59,
    "Match VV"; `vf1_last_names.give_names_in_logs`). The "Last names given" record has an "In the save" line per
    field changed and How "... in the logs and as a parent's name in the save: not a living family member" ("... in
    the logs only: ..." when no field named them); the Run Log lists the fields too. Only then is every answer kept,
    each name given back with it as an `answered_alias` entry (VV's Log Decisions alias kind), so an answer follows
    the family member it renamed; a file without the
    kind reads as before. A rename that fails (the backup failing, a file that changed) changes nothing and keeps no
    answer: every question is asked again. Every other answer leaves the save and its copies as they are (the save
    folder is backed up first all the same, as by every Repair: the Virtual Villagers patcher's `approve_repair`
    backs up whatever is ticked or answered). Every answer kept, changed or cleared is written in the Family History
    log's "Repaired" record ("Checked: ...", one "Answered: <question> -- <answer>" line each, "How: Repair Saves & Logs", the backup when one was made;
    VV writes them in its Repairs log), so the answers are kept only while the game is closed. The Run Log lists
    every name given back, every file changed, the backup and every answer kept, changed or cleared. (Until
    2026-12-14 this said: "Answering writes only that file (no backup is needed: the save, its copies and every log
    are left as they are; an answer such as "give the name back" is kept, not carried out)".) The module is
    `patcher/vf1_answered_questions.py`, tested in `tests/test_answered_questions.py` and
    `tests/test_name_answers.py`.
    The checklist's **Babies lost with their mother** row asks one question of its own beside them, as the Virtual
    Villagers patcher's `plan_lost` does (the owner's answer to Q47, 2026-12-14: "Ask like VV"): when only the Family
    History log hints that a mother died expecting (her Conception with no Birth, then her Death, and no record of
    her in the save), or when more than one Death record has her name and looks (one "Yes" per record, as VV asks),
    "Yes: her Death record" adds the Nursing line and the Lost before birth record (backup first,
    noted as your answer) and then keeps the answer in the same file, so it is not asked again; "Don't know (add
    nothing)" adds nothing and asks again (`vf1_log_tools.LostQuestion`; tests: `tests/test_repair_backfills.py`).
    Two more rows rename family members, each ticked when it finds something (the Virtual Villagers patcher's
    `vv_cut_names.py` and `vv_number_names.py`): **Restore names the Details screen cut short** gives a living family
    member whose name the original game's Details screen cut ("Bartholomew Christopher" became "Bartholomew") the
    whole name the Family History log keeps for the same head, body and sex, when the save's name is exactly what the
    stock screen leaves of it (the start that fits its 105-pixel box, at most 18 bytes) and nothing else could be them
    (`patcher/vf1_cut_names.py`); **Number duplicate names (Soda I, Soda II...), in the game and the logs** numbers
    everyone the family tree knows who shares a name, the dead too, oldest first, as the Family Tree Maker numbers its
    picture (`patcher/vf1_number_names.py`). Two of one name with the same looks and sex, and records with no looks,
    are left as they are and listed. Both go everywhere the last names below go (`vf1_last_names.plan_everyone`: the
    save and its older copies, the Children, Revive, Skin Tones, Event Mail and Time Skip files re-matched to the new
    save, the Family History log, the Family Tree Maker's files, the Names and Last Names files), in the Virtual Villagers
    patcher's row order (after the repairs and the records added below, the cut names before the last names and the numbering after
    them), each planned again on the files the rows before it left, each listed in the `Repaired` record as
    `Changed: <old> -> <new> (...)`, and never asked about by the close-time check. The Family Tree Maker's **Number duplicate names** asks (OK / Cancel) to number them in the
    save and logs too, in the tree's own order, through the same Repair. Every Repair is also written to the Run Log.
    Tests: `tests/test_number_and_cut_names.py`.
    Its kinds are a registry (`vf1_log_tools.KINDS`: id, label, check, default tick, addition), so a new kind of check
    drops in. Under "Add what older records lack" (the Virtual Villagers patcher's retroactive additions; the owner,
    2026-12-04) is **Give last names to everyone in the family tree**, unticked by default
    (`patcher/vf1_tree_last_names.py`, `vf1_last_names.plan_everyone`; tests: `tests/test_tree_last_names.py`).
    Everyone the family tree knows, alive or dead, whose name has one word gets the last name the Last Names rules
    give: the founder (and Adopt New Person) the family's name; a child a parent's by the parents' own rules or the
    family's (from the father by default); an adopted child the family's; a married-in spouse one drawn from the
    list (seeded by the family and the person, so Check and Repair offer the same names). A name with a last name
    stays. The new names go into the save and its older copies (records, Family Tree, parents' names), the Up to 28
    Children (dead and gone too), Revive and Skin Tones files, the Family History log, the Family Tree Maker's tree
    and edits files, the Names file (a long name's whole name; the save keeps its short form), the Last Names file and, once Original Looks (`vf1_looks_files`, PR #145) is in, its files (`carry_renames`).
    Anyone whose looks are not known (a spouse only the log names), whose family the save does not record, or whose
    name would not fit is left as they are and listed. The close-time check never asks about it.
    Two more additions, each ticked when it finds something (the Virtual Villagers patcher's missing Death records
    and the revival backfill it runs inside Repair; the owner, 2026-12-06: every death is logged): **Add death
    records of family members the Family Tree shows dead with none written** adds a `[backfilled, no date] Death <n>`
    record (name, sex, head, body, family role and generation from the save's Family Tree, marked "Recorded
    afterwards"; `docs/FAMILY_HISTORY.md`) for each one the save proves dead with no Death record, never guessing
    between namesakes; **Add revive records of family members who died with none made** runs Add Earlier Deaths to
    Revive's backfill (`vf1_revive_backfill`) for this family's saves only (Check says "N who died have no Revive
    record"); the separate tool still covers every folder and its backups. The checklist always opens: every kind is
    a row with its count ("Add ...: N decided", "...: N found"), a row with nothing to do is disabled with a gray note,
    a row shows at most 8 lines then "... and N more" and **Show the list...**, and **Backups...** (the Backups
    window) and **Game speed...** (the Game Speed window, at this family) are rows too. Tests:
    `tests/test_repair_backfills.py`.
    **Add birth, arrival and marriage records of family members with none written** (ticked when found): someone born,
    adopted or married in while the Family History log was off gets a `[backfilled, no date]` Birth, Arrived or Marriage
    record, when the save says which it was (a child's own record: the mother's name, or no parents; the Family Tree's
    spouse), marked "Recorded afterwards" with no date, age or father (`docs/FAMILY_HISTORY.md`). Anyone the save does not
    say it of, and namesakes that cannot be told apart, are listed in Check Saves & Logs, never guessed
    (`vf1_missing_joins`). Tests: `tests/test_missing_joins.py`.
    **Add renamed records for family members renamed between two saves with none written** (ticked when found; the
    Virtual Villagers patcher's retro "Name changed" records, `vv_log_retro_records.plan_renames`): a family member an
    older copy of the save (`<N+20>`, `<N+40>`) or a backup holds under another whole name, with the same sex, head,
    body, voice and parents' looks and nobody else in either copy it could be, gets a `[backfilled, no date] Renamed
    <n>` record (old and new name, the age "(unknown)", and a Note naming the two copies; `docs/FAMILY_HISTORY.md`),
    one per change of name, oldest first. A rename a `Renamed`, `Last names given` or `Repaired` record already names is
    never added again; saves and backups are only read (`vf1_retro_renames`). Tests: `tests/test_retro_renames.py`.
  - **Check logs automatically** (the box under them, on by default; the Virtual Villagers patcher's setting of that
    name): written into the game when it is patched (`settings.ini [CheckLogs]`: `Automatic`, and the Python and
    patcher folder that ran the patch; `vf1_patcher.with_check_logs`). When the game starts, `vf1logs.dll`
    (`StartCloseCheck`, only with the Family History log installed) starts `patcher/vf1_close_check.py` with the
    game's process id and does nothing else. That program waits for the game to close (a quit, the window's X or a
    crash), then checks each family whose save was written meanwhile with `vf1_log_tools.check`, and only if Repair
    Saves & Logs can put something right it asks Repair or Not now; Repair is `vf1_log_tools.repair` (the backup
    first). Unlike the Virtual Villagers patcher's check, which runs inside the game after its quit save, nothing runs
    in the game and its quit is never held up; the check is exactly the two tools'. Tested in
    `tests/test_close_check.py` and, for the DLL under emulation, `tests/test_family_history.py`.
  - **Save Folder...** (Tools tab; Custom Save Folder, the same approach as the Virtual Villagers patcher's; the owner,
    2026-12-11: "all patchers MUST use the SAME APPROACH!"): where one patched copy saves: Documents (the default) or a
    folder the player picks, which stands in for Documents (the game makes `LDW\<game name>` inside it). The choice is
    the copy's own `Virtual Families 1 Patcher Files\VF1 Save Folder.txt`; patching again keeps it. `VF1 Save
    Folder.dll` is the Virtual Villagers patcher's companion copied byte for byte (`native/vvfp_save_folder` and
    `native/shared/install_sites.h`, pinned in `data/save_folder_source.json`), started before `WinMain` only when the
    choice file is there. Switching copies everything and checks every file; the originals stay. A folder the game
    cannot use or write to when it starts means Documents for that session, with one notice in the copy's language;
    a later switch to another folder is refused while those saves in Documents are newer (compared file by file; when
    each folder holds something newer, the window lists the files and asks), so none is left behind unseen. A folder
    that cannot be read stops the switch. Code: `patcher/vf1_save_folder.py`, `patcher/vf1_save_folder_window.py`. Tests: `tests/test_save_folder*.py`.
  - **Write Family Roster...** (Tools tab, beside Save Folder...; also the Family Tree Maker's Tools > Write Family
    Roster; the owner's #40, the Virtual Villagers patcher's Village Population roster): writes, only when asked, one
    text file listing the family members living at home in the chosen save:
    `Patcher\Save <N>\Logs\Roster.txt` (UTF-8, Windows line ends; more than
    256 people go on in `Family Roster 2.txt` and so on, and higher-numbered files a larger family left are
    deleted). Only the living, as the Virtual Villagers roster (its `living_villager`): the dead, those who left home
    (college, Boarding School, The Talent Scout) or the house (Divorce Spouse) and babies not yet born are left out;
    they stay in the logs and on the family tree. Each block: name, generation, age, sex, head and body, skin tone,
    career, expecting, likes and dislikes, each spouse and both parents with their head and body, and revived (the
    Family History log's `Revived` record, or the Revive file's snapshot). The Virtual Villagers fields Virtual Families 1 has no counterpart for (custom title, special
    villager, mask, faction, the father of a carried child, skills) are left out. Every file is written to a `.tmp`,
    flushed and moved over the old one, so a failed write leaves the old roster as it was; the save and the other
    logs are only read; each write is a Run Log line. Start Over clears the slot's logs, this roster too. Code:
    `patcher/vf1_family_roster.py`; tests: `tests/test_family_roster.py` (a golden file of a six-generation save).
  - **Copy Player Slot...:** copies a family into another save slot under a new name, in a closed game's saves.
    Pick the family, any other slot and the new name (the Rename Family rule). A slot with no
    `Virtual Families<N>.ldw` is empty whatever `Virtual Families0.ldw` still says for it, and a slot whose save is
    there holds a family: the game does the same, rebuilding every slot's menu flag from whether its save loads at
    each start (`theGameState::Load` 0x4247C0). A slot that holds a family is replaced; the Yes / No question then
    starts "Save <N> holds the <old name> family. It will be replaced by a copy of ..." (No is the default: Return
    and Escape answer No). A slot is the game's `Virtual Families<N>.ldw` and its two older copies `<N+20>` / `<N+40>`, the
    patcher's
    `Patcher\Save <N>` folder (its settings, Children, Outfits and other files with their `.unreadable-<k>.dat`,
    Family History log, Family Tree files) and the same files in an older save folder's longer places: all are copied with the target's numbers.
    Not copied: a time skip under way (Choose Time Skip Amount's `Time Skip.dat`; an empty
    record, with no skip under way, is copied), like the paid-for Event Mail: the skip goes on in the source slot
    and the copy starts with none, so it is never lived or paid for twice; the message and the Run Log say so.
    The new name goes into the copied save (and an older copy holding the old name) and into the target's
    slot-menu name in `Virtual Families0.ldw`, whose in-use flag for the target is set (traced in the stock exe:
    without it the menu shows the slot empty). Children files are re-matched to the copied save's bytes, the
    Family Tree files are renamed for the new slot, and the copied log gets one `Family Copied` record; outfit
    pictures need no change. The generated tree page and pictures, the reconciliation report
    (`Logs\Reconciliation`, written again when a family window shows the slot; the Run Log says it was left out)
    and the slot's `Backups` are not copied. It
    backs up first as `<date> Before Copy`, refuses while the game runs, then moves everything already
    in the target (a replaced family's save, `<N+20>` / `<N+40>`, sidecars and `Save <N>` folder, or what a family
    deleted in the game left) into `Backups\<date> Replaced Save <N>\` keeping their paths
    (never deleted; Restore Saves never lists that folder), writes every file through a temporary file, the slot
    menu last, reads everything back, and moves everything back if anything fails. Module
    `patcher/vf1_copy_slot.py`, tests `tests/test_copy_slot.py`.
    The window's **Do:** choice also offers the Virtual Villagers patcher's **Move** and **Delete** (its PR #847).
    **Move** takes the family itself, keeping its name, with every file of its slot (Copy's list, Event Mail and a
    time skip under way included, plus the slot's
    `Backups` and the generated tree page and pictures, but not the reconciliation report, which goes to the
    Recycle Bin after the move and is logged) to the target slot, renaming each file for the target and leaving the source empty; inside a file only the slot number changes (a Family History file's first line
    `Family: <name> (Save <N>)`, a tree file's `"slot"`), and the newest Family History file gets one `Family
    Moved` record (`Moved from: Save <S>`, `Moved to: Save <T>`, `Family: <name>`; a slot with no log gets
    none). The slot menu gets the family's name and in-use flag for
    the target and the source's flag cleared (what the game's own Delete Family does). It backs up first as
    `<date> Before Move`, lists every file (No is the default), sets a target's files aside in
    `Backups\<date> Replaced Save <N>\`, renames every file (never over another), refuses if
    anything changed after the player confirmed, verifies, and puts everything back on any failure
    (`patcher/vf1_move_slot.py`, `tests/test_move_slot.py`). **Delete** sends every file of one slot (Move's list, the Time Skip files
    included) -- in the save
    folder, inside every whole-folder backup, and the slot's own `<date> Replaced Save <N>` folders
    -- to the Recycle Bin (`SHFileOperationW` with `FOF_ALLOWUNDO`), keeping pictures, after the list and a second
    Yes / No; it makes no backup and clears only the slot's in-use flag, last (`patcher/vf1_delete_slot.py`,
    `tests/test_delete_slot.py`). It is fast (the Virtual Villagers patcher's PR #876): one Recycle Bin call for each
    part (the save folder, each backup, each set-aside folder); a folder holding nothing but 30 or more of the slot's
    files goes whole as one item; and `SHQueryRecycleBinW` (a drive with no Recycle Bin is refused, never a permanent
    delete) is asked once per drive, a fixed drive once per run, in the background while the player reads the list.
    Every file is checked afterwards, so a partial delete is reported exactly.
  - **Game Speed...:** shows each save's speed (Paused, Normal, an old Time Controls speed in words, or any other
    value raw) and sets a family to **Paused** or **Normal** in a closed game's save, writing what the game's own Pause / Unpause write (traced in
    the stock exe: Options 0x41E1CC / 0x41E21B, Space 0x440CB2, CGameTime::SetSpeed 0x422450, which stores 0 for
    999): the speed option gs+0x1B180 (10, or +999 when paused) and the saved CGameTime. Paused acts as if the game
    was paused just before it saved; Normal as if the paused family were unpaused now, so the clock carries on from
    where it stopped and each living villager's ageing stamp is set to now, exactly as the paused game's two-second
    update keeps it (0x489E6B): the paused time is never aged in. Any other speed is refused, as is an unpause that
    would have removed a dead body meanwhile. It backs up first as `<date> Before Speed`, writes
    only the slot save, reads it back, checks that no other byte changed and puts it back if anything fails. It
    writes no log. The slot's Children files that matched the save are re-matched to it (as Copy Player Slot
    does), so the game keeps every extra child on the next load; one that did not match is left as it is. The
    stock game sets no speed but 10 and the +999 pause. The patcher's own
    Time Controls speeds (Slow 20, Fast 5, 5x 2, 10x 1) are not offered either: vf1fun.dll saves every family at
    Normal (or Paused) and loads any save holding one of them at Normal (theGameState Save / Load wrappers, since
    v0.3.0), so no installed game can produce one in a save. A save the old v0.2.0 left at one is named in words
    and refused. Setting Normal asks first and says that the game will catch up the time from then until the family
    is next played (time away, up to 24 hours of it), as when you quit without pausing. Below, as in the Virtual
    Villagers patcher's Repair Saves & Logs: **Set the speed in a backup...** picks one of the folder's backups,
    a save in it and Paused or Normal, asks Yes/No and changes only that backup's copy (`set_backup_speed`: the
    same bytes as above, written through a temporary file, read back, its file time kept, and the backup's
    Children, Revive, Skin Tones, Event Mail and Time Skip files for it re-matched; anything that fails is put back); a
    tick box pauses the backed-up saves still at Normal (backups made before the patcher paused its backups,
    `unpaused_backup_saves`), and **Choose saves...** picks others, then **Set the saves to Paused** (Yes/No)
    pauses them (`pause_saves`: only a family's save in one of a save folder's backups; any other file, a
    family's own save included, is listed and left as it is). The live saves are never written by these.
    Module `patcher/vf1_game_speed.py`, tests `tests/test_game_speed.py`.
  - **Game Mechanics...:** a read-only window, modelled on the Virtual Villagers Fun Patcher's, that shows how
    the stock game works underneath, grouped by topic with a link to each at the top: time and ageing (with the
    emulated time-away limits), needs and upkeep, health, sickness, old age and death, pregnancy and babies,
    careers (all 108 with their salaries), money and interest, leaving home, dating and marriage, the 71 e-mail
    and pop-up events, messes, collectibles, malfunctions, and a chance and timer index. Wherever the patcher
    changes what a line says, a "With the patcher" line follows it, naming the patch setting and whether it is on
    by default (verified with the patcher's own DLLs run beside the vanilla exe). Every time is real time
    at Normal with the Time Controls Slow and Fast beside it, and every line carries its evidence label:
    **VERIFIED-E** (the game's own routine emulated with the game's inputs, odds counted exactly),
    **VERIFIED-C** (the game's own code on a traced call path) or **UNCONFIRMED**. The facts are VF1's own, from
    `docs/game-mechanics/spec.md` and re-checks in the exe; the module's docstring records which of the owner's
    proposed lines held and which were left out. Its **Family members** group lists every person of the family
    chosen at the top of the window, as the save holds them: age, health, sickness and infections, the Details
    screen's bars and the hidden needs, food groups, career, level, progress and salary, likes and dislikes,
    "Wants kids?" and fertility, spouse, parents, children, a pregnancy and the whole name from the patcher's Names
    file (`patcher/vf1_game_mechanics_family.py`, tests `tests/test_game_mechanics_family.py`). As in the Virtual
    Villagers patcher, a running symptom's or food group's end shows a **live countdown** after its date ("(in 12 min
    03 s)", one timer, no file read; only real-time timers the save keeps count down, not ageing, a pregnancy or a
    career). The line under the family says when the save was last written and, in red, when the game is running.
    **Refresh** reads the families and the save again; **Auto-refresh every 30 seconds** is off by default;
    **Browse...** picks the game's exe for the save folder, kept in the patcher's settings file, to recognize the
    running game (`docs/game-mechanics/spec.md` section 26, tests `tests/test_game_mechanics_live.py`). It never
    writes a save.
    Module `patcher/vf1_game_mechanics.py` (`python patcher/vf1_game_mechanics.py` prints the page), tests
    `tests/test_game_mechanics.py`.
  - **Game Text...:** opens Picture Studio on its *Text* tab (between Make your own and Everything), as the Virtual
    Villagers patcher's Game Text... does; it was a window of its own. Laid out as VV's Text tab: Font, Align (Left,
    the game's text draw; the game's Centered; Center each line, as the game centers an event's title; Right, which
    the game was not found to draw), Color (white, black, the game's button text, Custom color...) with Opacity, "Outline the
    letters that are not the game's own (preview only)" with its legend, a sample with accents and Clear, the text box
    with both scroll bars, and the Background list (Dark, Light, Grass green, Black, White, Clear (checkerboard)). Type
    anything in any of the game's fonts and see it exactly as the game draws text (every box and advance from the
    exe's own glyph tables and the game's DrawString / GetWidth, checked in the emulator; the game tints by ANDing its
    white letters). The four fonts the game uses come first; the ten font sheets in Images the game never draws
    follow, "(unused in the game; metrics not from the game)", with glyph boxes found from the sheet. The character
    pane searches by name or code point and says where each letter comes from (the game, patcher-made, drawn by
    Windows, or missing). "As the stock game shows it" draws the same text's stored bytes as the unpatched game
    would; "As Use Unicode Font draws it" in the face chosen; Color emoji on or off. The name-fit line says how many
    bytes the text takes as a family member's name as the game stores it, against the limit of the Unicode setting
    ticked in the patcher (Render Unicode with In-Game Fonts or Use Unicode Font: 1,200 bytes) or, with neither, the
    stock game's name box (18 bytes), red only past it. Save PNG uses Picture Studio's PNG size and small clear
    margin, or keeps the game's box. The fonts are read from Picture Studio's copy of the game's pictures. Module
    `patcher/vf1_game_text.py` (fonts in `vf1_game_fonts.py`).
  - **Unicode Font...:** the font Use Unicode Font draws with: the modded folder, an installed font or a font
    file (copied into `Virtual Families 1 Patcher Files\Unicode Font`), a preview of the four game fonts as the
    game will draw them, and Save (settings.ini `[UnicodeFont] Face=` and `File=`). Module
    `patcher/vf1_unicode_font.py`.
  - **Translations...:** the language in the game (each language by its own name; written into every modded copy
    the patcher knows as `Virtual Families 1 Patcher Files\Translation.ini` and `Translation.txt`), **Make a
    translation...** (a built-in two-column editor: search, untranslated only, progress, placeholders in colour with
    Insert buttons, `{il/elle}` and plural choices checked as you type, a preview in the game's own font, autosave,
    lines whose English changed marked), **Add translation file...** (or drag a `.txt` onto the window,
    WM_DROPFILES), **Check**, a multi-select list (click, Ctrl+click, Shift+click, Ctrl+A, **Select All**; the
    game's language stays the separate box above), **Export...** (one file each), **Delete...** (one Yes/No listing
    the files, No by default; to the Recycle Bin through `SHFileOperationW` with `FOF_ALLOWUNDO`, nothing deleted if
    that fails; English (original) is never deleted; a translation that came with the patcher comes back with the
    next update, and any file on GitHub can be downloaded again; deleting the language in use goes back to English),
    **Download from GitHub...** (the public [`translations/`](translations/README.md) folder through GitHub's
    read-only API, no login: language, credit, last change, "Update available", several at once; only files
    `translations-rescan.yml` recorded as scanned clean in `translations/manifest.json`, each checked as data and
    against its recorded SHA-256 before it is installed) and **Share on GitHub...** (the owner's confirmation, No by
    default; a credit name typed by hand, never filled in; email addresses are refused everywhere). The owner accepts
    a shared file with the `accept-translation` label: `.github/workflows/accept-translation.yml` first scans it with
    VirusTotal (`scripts/virustotal_scan.py`, failing closed), then checks it as data only
    (`scripts/accept_translation.py`) and keeps `translations/<code>.tsv`, with the regenerated manifest, as the
    run's download (it pushes nothing; the owner opens the pull request from that download). Pull
    requests that add files to `translations/` directly are checked and validated by
    `.github/workflows/translations-check.yml` (read-only; `translations-check-comment.yml` comments the result)
    and scanned with VirusTotal after the merge (`translations-rescan.yml`); releases ship every accepted file except "(TEST)" ones. Every patch's own text (the Upgrades menu and its pages, messages, captions; `native/vf1fun/translate.inc`, `tools/vf1_patch_text.py`, `data/vf1_patch_strings.json`) is in the template too, with its room; the Family History log stays in English. Modules `patcher/vf1_translations*.py`,
    `patcher/translation_format.py`, `patcher/vf1_translation_strings.py`; see `docs/translations.md`.
  - **Picture Studio...:** the Fish and Plant Tycoon patcher's Picture Studio for Virtual Families 1, laid out as the
    Virtual Villagers patcher's: one top row (Save folder, Family as "Save N: <family>", Game folder with *Find
    game...*, ?), a *PNG pictures* box (Size, Small clear margin), 300-pixel previews and the ? guide in a scrolling
    help window (Close, Esc); it does not hold the patcher. *From my
    save* lists a save's family members (at home, then those who left home) and the outfits in the store and the
    tool tray, and draws each as the game would now: their age, hair and face (head row), outfit (body row) and the
    babies they are expecting; a tray outfit uses the outfit fix's own picture when its sidecar matches the save
    (the patched look), else the stock game's last-bought one. *Make your own* builds anyone from gender, age, head
    0-49, body 0-49, any of the 56 house poses (32 walking frames in 4 directions, 15 actions, 9 sitting or lying),
    12 head turns, the game's 24 animations, shadow, ghost, babies on the way and anything carried, or the big
    portrait of the Adoption, Dating and family member screens (3 expressions), or an outfit as the store shows it.
    The game's other people draws are there too, run against the exe in Unicorn: the random event picture and the
    house screen's picture of the selected family member (0x486D20: head turned at 100%, or facing you at 75%, full
    size below 0.8 body scale) and the family tree (0x439040: a parent at 100%, a child at 60%, cut to the frame's
    rounded window exactly as the clip 0x407F00 cuts it; no age). *From my save* offers everyone every view, always
    (the owner, 2026-12-07: "we should always be able to choose all the posings"): the house, the portrait, the
    random event picture, the house screen's picture, the family tree as a parent and as a child, and their outfit,
    and lists everyone only in the family tree. A view the game never draws them in, in this save, is marked so and
    drawn from what the save has (the tree from their hair and face and outfit now; someone only in the tree, who has
    no age, as an adult). The game draws every age from the same sheets, so no view lacks art for any age; a choice a
    picture does not use is grayed out with the reason under the choices, never hidden.
    *Skin tone* and *Baby's skin tone* (both tabs, whether or not the patch is on): Default/Base Game or the ten Skin Tones
    tones, recoloured with vf1_skin_art's own recolour one row of cells at a time, as vf1skin.dll draws (only the
    sheets its masks were made from; the held baby in its own tone); From my save starts at the Skin Tones file's.
    *Carrying* (both tabs) offers all 150 pictures a family member can be drawn holding (carrying.png's 78 and
    collectables_small.png's 72), named, grouped by kind and listed with the actions that carry them, read from
    the exe: every carry step (0x48CE70, 0x486A10) and where its number comes from (a constant, rand(n) + c, the
    grocery picker 0x47C1F0, the TV remote and shed door drops, the collectible and mess pick-ups). 135 are shown
    by the game; the 15 it never shows are offered too, marked so with the reason: seven unused carrying.png
    pictures (pizza, champagne, pot of stew, cutting board, soda, basket of odds and ends, paint can), the baby
    bundle (the game draws the babies on the way instead; drawn at the first baby's spot, marked "not checked
    against the game"), the blue sock (it vanishes the frame it appears), the second cobweb (never spawned) and
    the five blank cells. *Animation* sets the pose and direction from the game's table 0x4FBE90; five
    animations draw what is carried and the babies 10 or 20 pixels lower (0x48A105), the newspaper and magazines
    while lying down, and one hides the shadow (0x48B694). With the game
    folder's own pictures, the stock ones (Original Files) or the patcher's own (payload). PNGs are transparent,
    at game size, 2x, 4x or a custom size. **Save PNG...**, **Save all in this group...** and **Save the whole
    family...** sit in one row under the choices, as the Virtual Villagers patcher's three: a group's pictures go into
    a new folder "<family> - <group>", each "<row label>.png" (" (2)" when taken); the whole family goes into a new
    folder "<family> - Virtual Families", a folder for each group (a group folder that cannot be made is named under
    "Not saved" and the rest are saved). Every rule comes from the game's own draw code (CVillagerManager
    0x48B4D0, CVillager 0x486B60, 0x496A10, Assets\animpts.dat and the loader 0x450F99, the blitter 0x404C30), and
    `tests/test_picture_maker.py` proves it with `tests/picture_emu.py`: the game's own drawing code runs in
    Unicorn on the vanilla exe and every planned draw (file, cell, place, scale, alpha) must equal the game's, at
    both 53- and 64-bit x87 precision; the game's blitter draws children, ghosts and outfits over three colours and
    the renderer's pixels must make the same screen; an adult's PNG must equal a Pillow composite of the cells
    at the emulated game's places; every carried number under every animation must draw as the game does, every
    carried picture's PNG must equal the Pillow composite, the animation start 0x485D50 must leave the pose and
    direction the renderer uses, and the carried numbers read from the exe must be the catalog's. No game art ships. As the Virtual Villagers patcher's Picture Studio does, the
    pictures are copied once from the game folder (only read) into *Picture Studio Pictures* beside the patcher, with a
    manifest (each file's size and SHA-256; built in a temporary folder and swapped in), and read from there; a copy
    that no longer matches its manifest, or was made from another folder, is made again. *Find game...* picks the
    game folder (refusing one that is not the game's) and copies again; when no copy can be made Picture Studio says
    why and reads the game folder itself. The Everything tab has its own copy (every file of Images, lsmap.dat and
    icon.bmp). *My pictures* writes into the real game folder, never the copy, and the copy is made again after.
    Modules `patcher/vf1_picture_maker.py` (window), `patcher/vf1_people_pictures.py` (renderer),
    `patcher/vf1_picture_image.py` (image, PNG, the game's blitter).
    *Everything* (the Virtual Villagers patcher's name for the tab) lists every picture the game folder has (about
    12,200 with the vanilla game), by category, with the count of pictures beside each line (VV's "What the game
    draws" / "Pictures" columns, and a horizontal scroll bar),
    searchable, each drawn as the game draws it: every picture file whole and cut into the cells the game cuts
    (the image table 0x4F2D00 and GetCellRect 0x40AD40), each cell named where the game's code says what it is;
    and the pictures the game assembles from several draws: the bar painter 0x44EEA0's bars (the Details
    screen's Progress, Happiness, Health, Fed and Energy, and the loading bar) empty and at each level where
    their look changes, the achievement progress bar, the bank's 7-day chart; buttons in their three states
    (there is no greyed-out state: 0x401938), check boxes, choices, the volume slider and scroll bars, the
    dialog backdrops tiled from their 9 tiles at the game's sizes, mouse pointers, icons and logos, the family
    tree's frames (the parent frame's left 8 pixels cut by the tree's clip, and the grey 0x408EC0 lays over the
    frame of a family member who is gone); the four
    fonts the game loads, every glyph and sample text in each colour the game uses (0x409660, tint 0x402940);
    the yard and house from the 16 map tiles, every room at every Home Improvement level, furniture and objects
    in every state and every TV and computer frame, weather, the rainbow and night (the 0x403B40 fill with the
    lsmap.dat lamps); every effect, animal and food animation frame, the ripples round a family member in the
    water, the birds on the ground and flying, the pets in every pose and heading; the store items,
    collectibles, screens and backgrounds; and the patcher's own pictures, marked "(patcher)". A picture or cell no reached code draws is
    marked "(unused)" with the reason (for example the status-bar slices, LoadColor, the dragonflies, butterfly
    and hummingbird, the shark (its draw is never put in the draw list, and its strip is blank), the pets' 20th
    pose, the store_* and collecting_* sheets, the 11 font files no code loads, help1-4.jpg and
    credits.jpg). Anything not proved by emulation says "Not checked against the game". JPEGs are decoded by
    `patcher/vf1_jpeg.py`, byte for byte as the game's own libjpeg-9.dll decodes them for SDL2_image. Save PNG;
    VV's *Save all of this...* (every picture of the picked one's own group) and *Save all...* beside the category
    box ("Every category" or one: a new folder "Virtual Families - <category>", or "- Everything"); or Save all
    (everything shown, or one group) into a folder per category, at game size, 2x, 4x or a custom
    size, cut to the drawn pixels or at the picture's whole size. Modules `patcher/vf1_game_art.py`
    (catalogue, drawing), `vf1_art_sheets.py` (files and cells), `vf1_art_meters.py`, `vf1_art_ui.py`,
    `vf1_art_house.py`, `vf1_art_misc.py`, `vf1_art_fonts.py`, `vf1_jpeg.py`, `vf1_small_formats.py` (icon.bmp,
    the DRM page's GIF); tests `tests/test_game_art.py` (the table and every cell rectangle against the exe's
    own code) and `tests/test_art_*.py` / `tests/test_jpeg_decoder.py`, which run the game's own drawing code
    (and libjpeg-9.dll) in Unicorn and require every draw to equal the game's.
    *My pictures* (Picture Studio's way of making a picture, for this game's own picture slots): pick any picture
    file of the game folder's Images (Images\DRM excepted), grouped as the catalogue groups them (the 16 map
    tiles on their own), with its size and, where the image table 0x4F2D00 cuts it into cells, each cell. Make
    yours from a PNG or JPEG file, from text in the game's own fonts (`vf1_game_fonts`, exactly as Game Text
    draws it, in any colour) or from the picture shown on another tab; fit it (inside with clear edges,
    stretched, filled and cut, or at its own size) into the whole picture or one cell, on a clear picture or over
    the game's (a .jpg is always over it: a JPEG has no clear parts, and the tab writes a real baseline JPEG for a
    .jpg slot). The game's picture and yours are shown side by side. *Keep as my picture* saves it, at the slot's
    exact size and format, in the patcher's own `patcher\My Pictures` folder (one kept before goes into
    `Earlier`, a removed one into `Removed`: nothing is deleted). *Put my pictures in this game folder* asks
    first (Yes/No; No writes nothing), then writes them into a modded copy only (one with the `Virtual Families 1 Patcher Files` folder), keeping each replaced
    file in `Virtual Families 1 Patcher Files\My Pictures\Originals` with a record of both SHA-256s; *Put the
    game's pictures back* moves each original back where the slot still holds your picture (a file changed
    since is left alone). Patching keeps them: before it plans, the patcher puts the originals back (so it sees
    exactly the files it wrote, Custom Map/Game Images' too), and when it has finished it puts your pictures in
    again over whatever the patch wrote (a slot whose size changed is skipped and said so in the patch log);
    a failed patch puts them back in the same way. No exe change. Modules `patcher/vf1_my_pictures.py`,
    `patcher/vf1_my_pictures_tab.py`; tests `tests/test_my_pictures.py` (the JPEG writer against the game's
    libjpeg-9 decoding, fitting into cells, keep / install / put back to the byte, a real reconfigure and rebuild
    with Custom Map/Game Images on and off, the tab, and text drawn exactly as the game's fonts draw it).
  - **Family Tree Maker:** draws a family's tree from its save, with each face from the game, and lets you mark,
    colour, arrange and export it (PNG or JPG); it is the Virtual Villagers Fun Patcher's Family Tree Maker
    (matched to its main at cdcface3: no job or skill lines on portraits). With the Family History Log it also
    shows what the save forgets: divorced and dead spouses, earlier spouses after a remarriage, causes and ages of
    death, twins and triplets, each child's real parents, and the event that brought a child in (The Little
    Visitor, Adopt Outside Child, Spawn Child); without a log it uses the save alone and says what is not known.
    Labels under each portrait, each its own tick box: Founder, Heir, Husband N / Wife N (the order of marriages,
    by the spouse's own sex), Remarried, Divorced, Deceased, Adopted, Runner, twins, the Random Event ("Popup
    Event: The Little Visitor"), the career in the game's words ("Career: Pastry Designer, Novice"), Left home.
    A spouse lost before any child is drawn with their partner's couple line.
    The Family Member Info tab's **Relationships** list names everyone of one kind of relative to the selected
    member -- parents and children, full and half siblings, twins and triplets, grandparents and grandchildren of
    any generation ("Great-great-grandmother", then "3× great-grandmother"), aunts, uncles, nieces, nephews,
    cousins of any degree and removal, half and double forms, partners (the other parent of a child, and a spouse),
    in-laws and step-relations -- the dead and those no longer in the house marked; click a name to select them
    (read-only; `patcher/vf1_relationships.py`, a port of the Virtual Villagers tool's). Two living family members
    with the same name and looks are two people with their own edits (told apart by their place in the save's
    Family Tree); older edits that cannot be told to be either one's are kept in the file but not shown. A title
    line you retyped keeps your words with the counts and date of the tree now, and big trees are drawn faster
    with the same picture.
    Saves and logs are only read; the tree keeps its own tree file per save. Its ready-made backgrounds and logos
    are the owner's pictures in `patcher/tree_pictures`. Modules `patcher/vf1_genealogy.py`,
    `vf1_family_history.py`, `vf1_tree_memory.py`, `vf1_family_tree*.py` and helpers; tests
    `tests/test_family_tree.py`, `tests/test_family_tree_memory.py`, `tests/test_relationships.py`,
    `tests/test_tree_living_namesakes.py`, `tests/test_tree_big_speed.py`.
  - Every button, patch and setting has a small **"?"** beside it that opens a brief How to Use guide, written
    in `patcher/how_to_use.json`; `tests/test_how_to_use.py` refuses a patch or button without one. The
    Tools tab's *How to Use...* link opens the full guide: every topic in a list, the page of the one chosen.

The save tools live in `patcher/vf1_save_backup.py` (no Tk; tested with temporary copies only, see
`tests/test_save_backup.py` and `tests/test_tools_tab.py`) and the guides in `patcher/vf1_how_to_use.py`.

## Planned

- **Cut content:** restored where the game ships unused text or art.

Data the game itself does not track (the purchases, the Family page's choices, each tray outfit's picture)
is kept per save slot in the patcher's own files under
`Documents\LDW\<exe name>\Patcher`, never inside the
game's records.

## How it works

The patcher writes a patched **copy** of the game into a new folder. The
original game folder is never changed. The patched executable gets one small
loader:
- it lives in its own read-and-execute section;
- its state lives in a separate read-write section;
- it is entered from two places: game start-up and the store screen.

The loader loads `Virtual Families 1 Patcher Files\vf1fun.dll` by full path.
If that DLL is missing, the game runs exactly as normal.

The patcher program is a port of the Virtual Families 2 patcher's: the same
window (Patch Input, Patch Settings, Run Log, Dry Run, Enable/Disable Patches,
Restore Backup; the Patches tab, plus a Tools tab as in the Virtual Villagers patcher), the same `apply` / `settings` / `restore` commands, backups
under `.vf1_patch_backups` in the modded folder, and JSON patch logs.
- **Settings** come from [patcher/manifest.json](patcher/manifest.json): one
  row per patch with its id, label, description, default, category and,
  optionally, `requires` (stated in bold in the window) and `files` (installed
  in the Patcher Files folder only while the patch is on). Adding a patch to
  the window means adding a row there.
- **Switching patches** writes `Virtual Families 1 Patcher Files\settings.ini`,
  section `[Patches]`, `Key=1/0`, which the DLL reads. With only a modded
  folder selected, Enable/Disable Patches changes that file (and the setting
  files) in place; the executable is never patched again.
- **[release/Transparency Log.txt](release/Transparency Log.txt)** lists every
  file the patcher writes. It is generated from the manifest:
  `python tools/package_release.py --transparency-log`.

VF1 ships no symbols, but Virtual Families 2 is the same engine and a VF2 build
leaked its object files:
- **Checked names:** `tools/recover_function_names.py` transfers function names
  from those objects to VF1 through RTTI vtables, checked against VF1's own
  string table.
- **Hints only:** names that come from the call graph are kept separately as
  unverified hints.
- **Every address the patch uses** is recorded with its evidence in
  [data/vf1_verified.json](data/vf1_verified.json), and was checked in a live
  game where it matters.

This repository contains no game files, except 20 sound files from Virtual Families 2 that the owner chose to
include: its five songs (`patcher/payload/VF2Songs`) and 15 pet sounds (`patcher/payload/PetSounds`, made louder). Tools take
the paths of your own copies as arguments.

## Building

- **DLLs:** `native\build.bat` builds `build\vf1fun.dll`,
  `native\build_kids.bat` builds `build\vf1kids.dll` (Up to 28 Children) and
  `native\build_logs.bat` builds `build\vf1logs.dll` (the Family History Log) and
  `native\build_revive.bat` builds `build\vf1revive.dll` (Revive a Family Member) and
  `native\build_last.bat` builds `build\vf1last.dll` (Family Members Have Last Names) and
  `native\build_custom.bat` builds `build\vf1custom.dll` (Custom Stuff: Your Own Names) and
  `native\build_likes.bat` builds `build\vf1likes.dll` (Custom Stuff: Your Own Likes and Dislikes) and
  `native\build_numbers.bat` builds `build\vf1numbers.dll` (Number Duplicate Names Automatically) and
  `native\build_gender.bat` builds `build\vf1gender.dll` (Change Sex and Gender Presentation) and
  `native\build_origlook.bat` builds `build\vf1origlook.dll` (Original Looks) and
  `native\build_headlook.bat` builds `build\vf1headlook.dll` (Upgrades Button on the Details Screen's head look) and
  `native\build_skin.bat` builds `build\vf1skin.dll` (Skin Tones; its masks are `patcher\payload\SkinMasks`,
  made by `tools\vf1_skin_masks.py`) and
  `native\build_sharp.bat` builds `build\vf1sharp.dll` (Sharp Full Screen Picture (AI 4K Filter); its shaders,
  Pixel-Sharp's `pixel_sharp` among them, are compiled with the Windows SDK's `fxc`) and
  `native\build_bigwindow.bat` builds `build\vf1bigwindow.dll` (Big Game Window (1024x768)) and
  `native\build_gamelog.bat` builds `build\vf1gamelog.dll` (Keep the Game's Own Log) and
  `native\build_stats.bat` builds `build\vf1stats.dll` (Family Statistics) and
  `native\build_pets.bat` builds `build\vf1pets.dll` (All Three Pets at Once) and
  `native\build_petfix.bat` builds `build\vf1petfix.dll` (Pet Fixes) and
  `native\build_text.bat` builds `build\vf1text.dll` (Render Unicode with In-Game Fonts) and
  `build\vf1font.dll` (Use Unicode Font).
  They need Visual Studio's 32-bit C++ tools.
- **Loader stub:** `python tools/build_stub.py` rebuilds `patcher/stub.json`
  after a change. It needs `keystone-engine`.
- **Release zip:** `python tools/package_release.py VERSION` writes
  `outputs/Virtual-Families-1-Fun-Patcher-VERSION.zip`, laid out like a VF2 release (Launch_GUI.bat,
  Apply_VERSION_Patcher.bat, How to Use.txt, README, Transparency Log.txt,
  manifest.json with each payload file's SHA-256 and size, the scripts,
  payload/vf1fun.dll and payload/vf1kids.dll).
- **Tests:** set `VF1_VANILLA_DIR` to a copy of your own vanilla Virtual
  Families folder (or `VF1_VANILLA_EXE` to its executable, for the
  executable-only tests), then run `pytest tests`. The tests only read that
  folder. Install the test tools with `pip install -r requirements-dev.txt`.

### Live checks: everything outside Documents\LDW

Every live check runs through `tools/vf1_live_check.py` (the owner, Q65: "VF live tests keep everything outside
Documents\LDW (Documents redirected to a scratch folder)"). It copies the patched game folder into
`<scratch>\Game` (the source is only read), picks `<scratch>\Documents` as that copy's Custom Save Folder (its
`VF1 Save Folder.txt`), and runs the copy with TEMP and TMP at `<scratch>\Temp`. The save folder companion then
answers every Documents lookup of the game's process with `<scratch>\Documents`, so the saves, `ldwLog.txt` and every
companion's files land in `<scratch>\Documents\LDW\<game name>`. A per-process USERPROFILE override is not used: the
game resolves Documents from the user's shell folders, so the harness could not prove it.

    python tools/vf1_live_check.py --game <patched game folder> --scratch <scratch folder> --plan
    python tools/vf1_live_check.py --game <patched game folder> --scratch <scratch folder>

`--plan` prints every path it would write and the launch, and writes nothing. The harness asks Windows where the real
Documents is at run time and **refuses** (exit 2, nothing copied or launched) when it cannot prove the redirect: no
Documents found, a scratch folder that is or overlaps Documents or the game folder (or holds files it did not make,
or, reused, holds a link, a junction or a hard-linked file the copy would write through), a save root the companion could not use, an executable without this patcher's WinMain loader, a `vf1fun.dll` that
does not start the companion, or no `VF1 Save Folder.dll` (`--companion` copies a built one into the scratch copy).
While the game runs it **stops it at once** (exit 3) if the companion is not loaded within `--proof-seconds`, if the
companion's log changes at all (it logs only when it cannot redirect; a log past 256 KiB is emptied first, so a
shorter log counts), or if the real `Documents\LDW` or any file or folder in the real `Documents\LDW\<game name>`
changes (every name, size and time there is compared at each check: an overwritten file changes no folder's time);
after the run it makes the same comparison once more (read only). `tests/test_live_check.py` checks all of it without
launching the game.

### Running the tests in parallel

`python scripts/run_tests_parallel.py` runs the whole suite at once: one
pytest process per test file, with the two slow files
(`test_up_to_28_children.py`, `test_engine.py`) cut into several jobs. Every
job gets its own short temp folder, and every DLL a test builds goes there
(`native\build_kids.bat` honours `VF1_BUILD_DIR`), so no two jobs write the
same file. A job that fails is run again on its own, and only what still fails
alone counts; the summary is printed and written to
`%TEMP%\vf1-parallel-tests\summary.txt` (change it with `--out`, the number of
processes with `--workers`). It exits 1 if anything still fails alone. On a
16-worker run the full suite takes about 1.5 minutes instead of about 6.

**Release-only tests.** A test that takes 15 seconds or more is listed in
`RELEASE_ONLY` in `tests/conftest.py`: a plain `pytest` run skips it and says
so; `pytest --release` (or `VF1_RELEASE=1`) runs it. The parallel runner
passes `--release` unless you give it `--quick`, and the run before a release
must be a full one (`python scripts/run_tests_parallel.py`, no `--quick`).
`tests/test_release_only.py` checks that every listed entry is a real test.

**CI.** `.github/workflows/tests.yml` runs `pytest tests` on Windows with
Python 3.12 for every pull request and every push to `main`, and puts a per-file
table on the run's Summary tab (the JUnit report is kept as an artifact). CI
has no game files and no Visual Studio 18 toolchain, so every test that needs
them skips with its reason: CI checks the manifest, engine, GUI, release
bundle and source-level tests, and the patched-executable, emulated-DLL and
native-build tests are checked only by a local run with the vanilla copy.

## Credits

- **Word lists for line breaking** (Thai, Lao, Khmer, Burmese, Chinese and Japanese, used only when Windows has no
  `icu.dll`): the ICU 77-1 dictionaries, shared by the owner's four Fun Patchers and shipped unchanged in
  `Virtual Families 1 Patcher Files\Unicode Text\Word Lists` (or `Unicode Font\Word Lists`) with their licence, `ICU-LICENSE.txt` (Unicode License V3 and
  third-party notices): ICU's Thai and Khmer dictionaries (IBM and others), the Lao word list by Brian Eugene Wilson
  and Robert Martin Campbell, the Myanmar Karen Word Lists, and Libtabe (Chinese) and IPADIC (Japanese) as
  combined by ICU.

- **Unicode 18.0**: the tables are made from the Unicode Character Database 18.0.0 (Unicode, Inc., under the Unicode
  License v3: `data/unicode18/LICENSE-Unicode.txt`). The open fonts drawn last for characters no Windows font has,
  loaded for the game only and shipped with their licences in `Unicode Text\Fonts` / `Unicode Font\Fonts`:
  GNU Unifont 18.0.01 (Roman Czyborra, Paul Hardy and contributors; GPL-2.0-or-later with the GNU font embedding
  exception, or SIL OFL 1.1), Noto Sans Cuneiform and Noto Serif Tangut (Google, SIL OFL 1.1), and Unicode's
  Last Resort font 18.000 (Unicode, Inc., SIL OFL 1.1).

## Related projects

- [Virtual Families 2 Restoration/Addition Patcher](https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher)
- Virtual Villagers Fun Patcher
