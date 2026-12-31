"""The ported apply / settings / restore engine (vf1_patcher.py)."""
import argparse
import json
from pathlib import Path

import pytest

import vf1_patcher as vp
from conftest import MANIFEST, ROOT, write_manifest

SPEC = {
    'FixVanillaGameBugs': ('Fix Vanilla Game Bugs',
        'Keeps a brand-new family if the game is closed without quitting (in the original game the last save was from before the adoption until its next autosave, every 10 minutes). In the Power Failure event, choosing to keep the food now says the food was not ok when people really get sick (the original game always said it was fine). An age set by a cheat no longer becomes the Oldest Villager record: the record only rises when a villager ages into it. A family with a dog is now offered the Pet Turtle in the store (the original game checked for a dog instead of a turtle, so with a dog the turtle never came, and with a turtle it still did). Buying a new pet never empties the family\'s pets without asking: the original game asked "Replace your current pet?" only when its first pet was there, then replaced every pet, so a save with more than one pet (from All Three Pets at Once) or with only a later one could lose them all without a word. Now any pet asks first: one pet, the game\'s own question; two or more, a Yes / No window (No the default) that says all of them go. With All Three Pets at Once on, that patch handles the drop instead. Each outfit bought keeps its own picture in the tray and puts on that outfit (in the original game every Male Outfit, or every Female Outfit, in the tray showed and put on the last one bought); the pictures are kept beside each save, so old saves load as before. The Bank no longer closes the game for a family with $0.42 or less whose members earn no pay (the original game\'s Next 7 Days chart divided by zero): its bars are drawn empty, and every other chart is drawn as before. Clicking the computer now says "Drag him to the computer to read message!", or her, for the family member selected (or the one at home; "him/her" when there are more) instead of showing "{him/her}" as the original game did; a translation\'s word is filled the same way. A family member dropped on a collectible that someone else has just picked up no longer makes another collectible of the same kind vanish up to 1,000 pixels away: a pickup now removes only the item it was dropped on (the original game removed the nearest item of that kind; a single pickup is unchanged). A maximized or full screen game window that comes back from the taskbar or an alt-tab no longer shows a frozen picture while the game plays on behind it (the game\'s own SDL2.dll, version 2.0.3, never told its drawing that such a window was back; un-maximizing the window was the only way out). The mouse now works in full screen and in a window bigger than the game\'s own 800x600 picture (maximized or dragged larger): the original game read the pointer in the window\'s pixels instead of its picture\'s, so its pointer ran ahead of the hand, the right and bottom of the picture could not be reached and clicks landed on the wrong things; a window of the game\'s own size is unchanged. Both are not yet seen in a running game. Installs two small DLLs, vf1winrestore.dll and vf1fsmouse.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes them. **Needs no other patch.**'),
    'OlderVillagerMortalityCurve': ('Older Villager Mortality Curve',
        "Replaces only the annual old-age death roll with a calibrated curve that accelerates past effective age 110. Active food groups still subtract 0-4 effective years. No hard maximum age."),
    'PrivateRomanticTime': ('Private Adult Romantic Time',
        'A married opposite-sex couple at six children can still have private romantic time when one is dropped on the other (the original game refuses with "They have enough kids already!"). Like the Virtual Families 2 patcher, a couple that cannot conceive (same-sex, or six children) is also never made to wait "It is too soon to try to make a baby again" after an attempt, and the action reads "Having private adult romantic time". No baby is possible for them.'),
    'AllChildrenCollectTogether': ('All Children Collect Together',
        'Dropping one child on a collectible in the yard makes every child collect it: at that moment the dropped child and each other child at home get the item, one each, exactly as if they had picked it up themselves (the first of an item goes into its collection, one the family already has is sold online for $5, $15 or $50, and the collection trophies count every one). The item stays where it was until the dropped child picks it up, as in the original game, and more children can be dropped on it meanwhile. The other children run over and pick it up, for show only: they already have it, so it counts even if they are interrupted or the item is gone. Nobody gets two of one item, even when dropped on it again. A child dropped with no other child at home is credited the same way, at the drop. A child is anyone under 14 who is at home and can be dragged (the game\'s own rules); teens, grown-ups, anyone away at school and messes (socks, wrappers, weeds) are left out, and dropping a grown-up on an item is unchanged. Each such drop is written to the Family History log as a "Collected together" record naming the item and who got it. Off by default; Select All Patches and Owner\'s Defaults tick it. Not yet tested in a running game. **Needs no other patch; the Family History Log writes its records.**'),
    'AllThreePets': ('All Three Pets at Once',
        'The family can have a cat, a dog and a turtle at the same time, as in Virtual Families 2 (the original game keeps one pet: a new one replaces it). The store offers each pet the family does not have yet. Dropping a pet the family already has asks the game\'s own "Replace your current pet?" and replaces only that one. Picking pets up and moving them with the mouse is part of Pet Fixes. With Cheat Upgrades, its Cheat Upgrades window can remove one pet (you pick which) or all of them, asking first; each removal is written to the Family History log. The save stays the original game\'s: the game already keeps room for 30 pets in every save, so nothing new is stored and no file is added. A save with two or three pets still loads with this patch off, but the original game then keeps one pet at a time: buying a new pet replaces all of them, after asking first (with Fix Vanilla Game Bugs on). Off by default; Select All Patches and Owner\'s Defaults tick it. Not yet tested in a running game. Installs its own small DLL, vf1pets.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it. **Removing pets needs Cheat Upgrades; the Family History Log writes the removals.**'),
    'PetFixes': ('Pet Fixes',
        "Fixes the family's pets, with one pet or, with All Three Pets at Once, with three. Pets can be picked up and moved with the mouse, as in Virtual Families 2: hold the mouse button on a pet and move it, and the pet hangs from the mouse until you let go, then lands on the nearest spot it can walk. The house moves along as it does with a family member in your hand: the view moves towards the pointer, faster the further it is from the middle of the picture. Clicking a pet makes a sound, with Virtual Families 2's sounds: a bark (one of 9), a meow (one of 5), and for the turtle the lizard's sound, because Virtual Families 2's own turtle is silent. The sounds are made as loud as this game's own. The pet still reacts to a click as before, and the sounds follow the game's sound volume. Saves are not changed. On by default. Installs its own small DLL, vf1petfix.dll, and the Pet Sounds folder in the Virtual Families 1 Patcher Files folder; unticking the setting removes them."),
    'FraternalTwins': ('Fraternal Twins/Triplets',
        "Twins and triplets can be fraternal. In the original game every twin and triplet is an identical copy of the first baby. With this patch, half of the twin and triplet births are identical and half are not. Twins: 50% identical, 50% fraternal. Triplets: 50% all identical, 25% two identical and one fraternal, 25% all fraternal. A fraternal baby is a baby of its own from the same two parents: its own sex (boy or girl, 50% each), head, body, likes and dislikes. With Skin Tones on, a fraternal baby also gets its own skin tone from the parents, unless its Twins and triplets sliders pick random tones. How often twins and triplets come is not changed, and babies already on the way or born stay as they are. Cheat Upgrades' next babies (boys or girls) still holds for every baby. With the Family History log on, each Birth record of such a birth says who is identical to whom. The save stays the original game's."),
    'UpTo28Children': ('Up to 28 Children',
        'Lets one generation have up to 28 children instead of 6. Only the first 6 children appear in the Family Tree, exactly as before; every child, including the 7th to the 28th, can be chosen to inherit the house in Next Generation. Twins and triplets never take a family past 28: with 27 children a twin or triplet pregnancy has one baby, with 26 a triplet pregnancy has two, and at 28 no more babies come (the normal twin and triplet chances are unchanged while there is room). Children 7 to 28 are remembered in a small file beside each save (the Patcher\\Save N folder in the save folder); the save file itself is not changed. Virtual Families 1 natively keeps up to 6 children per generation in its Family Tree, and a household holds at most 30 villagers (2 parents and 28 children). This patch keeps children 7 to 28 in a separate file beside the save, so they never overwrite Family Tree entries; storing more than 6 children in the Family Tree itself would overwrite its entries and glitch the game. Experimental: not yet tested in a running game. Back up your saves before using it. Installs its own small DLL, vf1kids.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it.'),
    'FamilyHistory': ('Family History Log',
        'Writes a Family History log of every family event, as it happens, in the Virtual Villagers Fun Patcher\'s record layout and the game\'s own words: conceptions, births (twins and triplets, with both parents), deaths with their cause and age, marriages and remarriages (the current spouse, the earlier one and why they left), Divorce Spouse, everyone who joins (Adopt Outside Child, The Little Visitor, Spawn Child, Adopt New Person) or leaves home (college, Boarding School, The Talent Scout), Next Generation and its heir, a new family, Start Over, Evict Family, Roll the Dice, Pick an Event, and every Random Event as an Email Event or a Popup Event by the subject line or title the player sees. The Family Tree Maker reads it for what the save forgets. Each save slot has its own log beside the save (Patcher\\Save N\\Logs). A family that already exists gets what its Family Tree holds, marked "backfilled, no date", once. A new family or Start Over clears that slot\'s folder (a Backups folder in it and every picture are kept). The save file itself is not changed. Not yet tested in a running game. Installs its own small DLL, vf1logs.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it.'),
    'FamilyStatistics': ('Family Statistics',
        "Writes a Family Statistics file for each family, at every save of the game: a plain text file beside the save (Patcher\\Save N\\Statistics.txt). It shows the family members at home now, the oldest of them and the current generation, and counts from the family's own Family History log: generations begun, babies conceived, babies born (single births, twins and triplets), marriages (remarriages and same-sex marriages), divorces, who joined the family and how, who left home and why, deaths by cause, the oldest age at death, family members revived, Random Events (Email Events and Popup Events), Roll the Dice and Pick an Event. Each row counts exactly what it says; events from before the Family History log began are not in the log, so they are not counted. The statistics belong to the family, not to the save slot: a new family in the same slot gets new statistics, and the old file is kept beside it, never deleted; anyone the families share means it is the same family. A file open in another program is never replaced. The save file itself is not changed. Not yet tested in a running game. Installs its own small DLL, vf1stats.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it."),
    'Revive': ('Revive a Family Member',
        'Brings back a family member who died, in the game: the Upgrades button\'s Family page has a Revive a Family Member button, which lists everyone of the family who died and brings one back for $25,000 (free while Free and Guaranteed Cheats is on). Only the dead can be revived: never someone who divorced, left with The Talent Scout or was evicted. They come back as the same person: their name (a long name\'s whole name too), sex, head and body, their parents\' names and looks, likes and dislikes, career, fertility and "Wants kids?"; their moods and needs start fresh. Someone who died at 20 or older comes back at exactly 20, with their career, level and salary; someone who died younger (18 and 19 included) comes back at the age they died at and follows the game\'s own rules. A child of the family gets their own place in the Family Tree back; a parent or spouse gets theirs back while it is still free, and a spouse whose partner has remarried comes back as a family member, not a spouse, living in the house; they take no place in the Family Tree (no child place, no heir) and are drawn on the game\'s Family Tree screen under the current spouse, in the game\'s own frame, portrait and name, and clicking them opens the game\'s own person window. Someone brought back at 20 who had no career is a grown-up all the same: never sent to college, and able to be the mother or father of a baby. Only the current generation can be revived for now. A snapshot of each person is taken at their death, kept in a small file beside each save that follows the save (the Patcher\\Save N folder in the save folder); the save file itself is not changed. For people who died before this patch was on, the Tools tab\'s Add Earlier Deaths to Revive makes the snapshots from what the saves, the older saves and backups, the Family Tree, the Family History log and the Names file still hold, marking each detail exact, inferred or unknown (unknown details start fresh; someone whose age at death is not known comes back at 20). A revival is written to the Family History log as a "Revived" record when the Family History Log is on. Off by default; Owner\'s Defaults and Select All Patches tick it, as the Virtual Villagers Fun Patcher\'s Revive Buried/Disappeared Villagers. Not yet tested in a running game. Installs its own small DLL, vf1revive.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it.'),
    'LastNames': ('Family Members Have Last Names',
        "Family members get a last name after their first name, as the Virtual Villagers Fun Patcher's villagers do. The founder of a family (a new family, a family after Evict Family, Adopt New Person) takes the family's name, the name typed for the family. A baby takes a parent's last name by the family's rule, chosen in the Tools tab's Last Names window: from the father (the default), from the mother, 50:50, or a random one of the last names the family has ever used. A family member can also have a rule of their own for their children, which always wins over the family's: the same four, or a random last name from the list, a fresh draw for each child, twins and triplets too. When both parents have a rule of their own and they disagree, a coin toss for each child picks whose. From the father and From the mother never give the other parent's: a parent with no last name gives none (a father the game does not know leaves the mother's). An adopted child (The Little Visitor, Adopt Outside Child) takes the family's last name: the one a baby of the current couple would take by the same rules, or the family's name when that gives none. A married-in spouse arrives with a last name drawn at random from the list: the owner's 101 last names and the Virtual Villagers games' 50, every name that fits equally likely. A name the player types with a last name already in it (more than one word) is kept as it is. A last name is added only when the whole name fits: the 18 letters the game keeps of a name (its Details screen would cut a longer one), or up to 1,200 bytes with Render Unicode with In-Game Fonts or Use Unicode Font on (the save then keeps a short form and the Names file the whole name). The Last Names window also gives any living family member a last name, or changes it, in the save and in every Family History log, with a backup first. The rules and the last names the family has used are kept in a small file beside each save (the Patcher\\Save N folder), which Copy, Move and Delete Player Slot and Back Up Saves carry; a new family in the slot starts with a new one (the earlier family's is kept beside it); the last name is part of the name the game saves, so it stays even if this patch is later turned off. Only people named from now on get one: the family members who already have names keep them until you change them in the Last Names window. The game's random numbers are never used for the draws. Not yet tested in a running game. Installs its own small DLL, vf1last.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it. **Needs no other patch; the Family History Log writes each name with its last name, and long last names need Render Unicode with In-Game Fonts or Use Unicode Font.**"),
    'NumberNamesAutomatically': ('Number Duplicate Names Automatically',
        'A baby named like a living family member is numbered as it is named, as the Virtual Villagers Fun Patcher\'s villagers are: when someone at home already has the baby\'s whole name ("Chip Kenobi", or a numbered "Chip Kenobi II"), the baby takes the next number after the highest one of them holds, an unnumbered one counting as I ("Chip Kenobi" is born "Chip Kenobi II"; with a Chip Kenobi I and a Chip Kenobi III at home, "Chip Kenobi IV"). A number is never given twice: every number given, and every number Repair Saves & Logs\' Number duplicate names gives, is kept in a small file beside each save (Patcher\\Save N), so a baby named like a namesake who died or left takes the number after theirs too. The number is given the moment the baby is named, right after its last name, so the Family Tree, the Family History log and Skin Tones see the numbered name, and it is part of the name the game saves. The family member who already had the name keeps it until Repair Saves & Logs\' Number duplicate names makes them "I" (in the save and every log, with a backup first). A baby whose name already ends in a numeral is left as it is, and so is a numbered name too long for the game: the 18 letters it keeps of a name, or up to 1,200 bytes with Render Unicode with In-Game Fonts or Use Unicode Font on. A 7th to 28th child (Up to 28 Children) is numbered too. Each save can turn it off: Repair Saves & Logs\' Number family members who share a name automatically. Off by default; Select All Patches and Owner\'s Defaults tick it. Not yet tested in a running game. Installs its own small DLL, vf1numbers.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it. **Needs Family Members Have Last Names: its DLL names each baby and asks this one for the number.**'),
    'CustomNames': ('Custom Stuff: Your Own Names',
        'Your own first names and last names join the game\'s. Write them in the Custom Stuff window (Tools tab, "Custom Stuff..."): each of your first names is as likely as each name on the game\'s own list whenever the game names someone from it, and none of the game\'s names is taken away. The names the game puts together from syllables (about half of them) are left as they are. Your last names join the list "Family Members Have Last Names" draws from. Nothing is written into the game\'s program or your saves\' layout. With no names of your own, the game is exactly as before.'),
    'CustomLikes': ('Custom Stuff: Your Own Likes and Dislikes',
        'Your own likes and dislikes join the game\'s. Write them in the Custom Stuff window (Tools tab, "Custom Stuff..."): whenever the game picks a like or a dislike for someone new (a baby, a spouse, an adopted child, a new family\'s first person), each of yours is as likely as each one on the game\'s own list, and none of the game\'s is taken away. Each can have an effect, what one of the game\'s own likes and dislikes does ("racing" with the effect of "running"), or none, and then it is only shown. They show wherever the game shows likes and dislikes. How many a person gets is unchanged, and everyone already in the family keeps theirs. The save itself only ever holds the game\'s own likes and dislikes; who has which of yours is kept in a small file beside it that follows the save, so if you turn this off, each of yours shows as one of the game\'s own. With no likes or dislikes of your own, the game is exactly as before.'),
    'SkinTones': ('Skin Tones',
        'Gives every family member one of eleven skin tones, drawn in the game: Default/Base Game (the game\'s own skin), then light to dark S1 Porcelain, S2 Fair, S3 Light golden, S4 Light olive, S5 Copper, S6 Warm brown, S7 Medium brown, S8 Deep brown, S9 Dark and S10 Ebony. The tones look exactly like the Virtual Villagers Fun Patcher\'s: only the skin\'s color changes, and the art\'s own shading stays. All bare skin is toned (face, neck, arms, hands, legs and feet): in the house, walking, sitting and in every action, in the Details, Adoption and marriage proposal portraits, in a Random Event\'s picture and in the Family Tree, and the baby a mother carries is drawn in the baby\'s own tone; hair, eyes, lips and clothes stay the game\'s own. Founders, everyone who joins the family (married-in spouses, adopted children, visitors), Adoption and proposal candidates, and everyone already in a family when this setting is first on get a random tone, any of the eleven. Preferred skin tone (in this patch\'s Settings... window): No preference gives those random tones; with one of the eleven chosen, 4 in 5 of them get that tone and the rest one of the other ten. A baby\'s tone comes from the parents, whatever the preference, as a head does. It is decided once, at the conception, on the scale Default/Base Game, Porcelain ... Ebony: usually the average of the parents\' places, the same or one lighter or darker at random (95%); sometimes any tone (5%); twins and triplets share it, and a parent with no tone yet counts as the other parent. Random inheritance (also in the Settings... window, a tick and a Chance of random skin tone from 1 to 100): that share of babies get any of the eleven tones instead. Default Patches: No preference, Random inheritance off; Owner\'s Defaults: No preference, Random inheritance on at 50. Now and then (about 1 baby in 20) a baby\'s skin tone is quite different from both parents\' -- just as in real life, where a family may carry genes from an ancestor long ago. This is only for fun and variety; no real-life offense or controversy is intended. A copy the game makes of someone (Next Generation\'s grown-up heir) keeps their tone. Pick a tone for anyone, or Reset to birth tone, free, in the Upgrades button\'s Villager Cheats, Change Appearance (with Cheat Upgrades on); each change is written to the Family History log as an "Appearance changed" record when the Family History Log is on. The tones are kept in a small file beside each save that follows the save (the Patcher\\Save N folder in the save folder); the save file itself is not changed. Which pixels are skin comes from mask pictures the patcher installs (black and white shapes, no game art); a mask is used only with the game\'s own unchanged picture, so changed game art is drawn as it is. Off by default (everyone has the game\'s own skin) and in Select All Patches; Owner\'s Defaults ticks it, as in the Virtual Villagers Fun Patcher. Installs its own small DLL, vf1skin.dll, and the Skin Masks folder in the Virtual Families 1 Patcher Files folder; unticking the setting removes them.'),
    'ChangeSexAndGender': ('Change Sex and Gender Presentation',
        "Adds Change sex... and Gender presentation: use the other sex's look to Change Appearance (the Details screen's Upgrades button) and to the Upgrades button's Villager Cheats (with Cheat Upgrades on), as the Virtual Villagers Fun Patcher has them. Free. Change sex asks Yes / No first, then changes the sex the game keeps (press it again to change it back); the name, history, skills, career, marriage and parents stay, a pregnant family member stays pregnant, and babies follow the game's own rule (one female and one male). Gender presentation only changes how someone is drawn; each change is written to the Family History log with the Virtual Villagers Fun Patcher's \"Old gender presentation\" / \"New gender presentation\" lines. Kept in small files in the save slot's own folder. Off by default and in Select All Patches; Owner's Defaults ticks it, as in the Virtual Villagers Fun Patcher. Not yet tested in a running game. Installs its own small DLL, vf1gender.dll; unticking the setting removes it."),
    'DetailsUpgrades': ('Upgrades Button on the Details Screen',
        "Adds an Upgrades button beside Done on the Details screen (the game's own button), as the Virtual Villagers Fun Patcher has on its Villager Details screen. It opens Villager Upgrades for the family member shown, each row with the Virtual Villagers picture beside it, with the Virtual Villagers prices in money: Grant Youth ($50,000: 35 years younger, never younger than 5, and a grown-up never younger than 18), Grant Running ($40,000: the Running like, which makes a family member run, and its dislike removed), Set Age to 18 ($50,000) and Change Appearance ($5,000: a picker with a live preview of the head on the outfit as the Details screen draws them, in the family member's skin tone, and the head look Auto, Young or Old; charged once, only when OK changes something; Cancel changes nothing. Its Head by hair color buttons (Black, Brown, Red / Ginger, Blonde, Other, as the Virtual Villagers Fun Patcher's) pick a head with that hair. Its Gender presentation box and skin tone list are free; its Change sex... button is free and done at once, not by OK or Cancel). Each asks OK / Cancel first, and charges nothing when there is nothing to change or not enough money. The prices follow the Prices slider; Free and Guaranteed Cheats makes them free. Every upgrade is written to the Family History log. Under the rows, for the whole family: Grant Running to All Family Members ($1,000,000: every living family member's Running dislike removed and the Running like given where there is a free place) and All Family Members are Exactly 18 ($1,000,000), as the Virtual Villagers Fun Patcher's Tech screen rows, paid once and only when someone changed; Change Appearance for All ($450,000: the Tech screen's window for men and women, with a head and an outfit for each, the whole family's heads by hair color or at random, random outfits, the head look and the skin tone; paid once, only if someone's head, outfit or head look changed; a skin tone alone is free); and Choose Time Skip Amount moves the whole family forward 1 to 72 years at the Time Warp's price, as on Time Controls. **The skin tone row needs Skin Tones; Reset to original needs Original Looks; Change sex... and Gender presentation need Change Sex and Gender Presentation; Choose Time Skip Amount needs Time Controls.** The head look is kept in a small file in the save slot's own folder; the save file is not changed. On by default. Not yet tested in a running game. Installs its own small DLL, vf1headlook.dll; unticking the setting removes it."),
    'OriginalLooks': ('Original Looks',
        "Keeps each family member's original look (sex, head and body; not the skin tone) from the first time the patcher sees them, for Reset to original in the Upgrades button's Villager Cheats (with Cheat Upgrades on). Free. Reset to original asks Yes / No first, then puts the head and body back, turns gender presentation off, changes the sex back and, with Skin Tones on, the birth tone. A look the game itself gives counts as their own. Kept in a small file in the save slot's own folder; the save file is not changed. On by default. Not yet tested in a running game. Installs its own small DLL, vf1origlook.dll; unticking the setting removes it."),
    'BigGameWindow': ('Big Game Window (1024x768)',
        "The game's window opens at 1024x768 (the same size as the Virtual Villagers games' windows) instead of 800x600, about the same middle of the screen, and comes back at 1024x768 after full screen, whether Sharp Full Screen Picture (AI 4K Filter) is on or off. The game is not made aware of Windows display scaling, so above 100% Windows enlarges the window by its scaling too. The picture keeps its shape and fills the window: with Sharp Full Screen Picture off the game stretches it as it does in full screen (a little blocky); with it on it is drawn sharp. Full screen is unchanged, and any other size you give the window (dragging its edge, maximizing it) is kept. **Needs Fix Vanilla Game Bugs** (its mouse fix puts the mouse on the right spot in a window bigger than the game's 800x600 picture; without it the window stays 800x600). **Not yet seen in a running game with Sharp Full Screen Picture off** (checked with the game's own event pump and its own SDL2.dll). Game files, art and saves are untouched. On by default. Installs its own small DLL, vf1bigwindow.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it."),
    'SharpPicture': ('Sharp Full Screen Picture (AI 4K Filter)',
        "Draws the game's picture sharp at your screen's own size -- up to 4K (3840x2160) -- with the AI 4K Filter, an AI filter made for these games (the Virtual Villagers Fun Patcher's own; no art is replaced): edges and text come out smooth and crisp instead of blocky or blurred. With Big Game Window (1024x768) on (the default) it draws in that 1024x768 window; full screen uses the whole screen. Its switch is on the Upscaling tab, beside Picture size: Off keeps the picture's shape with black bars at the sides (a click on a bar does nothing); Stretch to Screen fills the whole screen (with the filter off, Stretch to Screen makes the plain game picture fill the screen the same way). When the picture is shown at more than twice its size the filter runs twice (4x); when the computer's graphics cannot keep up, it switches to the lighter 2x by itself. With Windows display scaling above 100%, Windows itself enlarges the finished picture a little (the game is not made aware of the scaling), so it is sharpest at 100%. **Needs Fix Vanilla Game Bugs** (its mouse fix puts the mouse on the right spot of the sharp picture). **If the graphics card cannot run it, the game draws its picture as before.** **Not yet seen in a running game** (checked with the game's own drawing code and its own SDL2.dll). Game files, art and saves are untouched. Off by default; Owner's Defaults and Select All Patches tick it. Installs its own small DLL, vf1sharp.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it."),
    'RenderUnicodeInGameFonts': ('Render Unicode with In-Game Fonts',
        'Lets the game take and show any letter or symbol in Unicode: accents (French, Turkish, Polish, Vietnamese...), Greek, Cyrillic, Japanese, Chinese, Korean, Cuneiform, emoji and the rest. Typing in the game\'s own name boxes accepts every character the keyboard gives (accent keys, dead keys, Alt codes and an input method\'s text), and backspace deletes a whole character. Every piece of text is drawn with the game\'s own fonts: the game\'s own letter when it has one; otherwise a patcher-made letter in that font\'s style (accented letters are built from the game\'s own letters and accents); otherwise a letter Windows draws on the spot in the font\'s size, weight and color (Segoe UI, then Segoe UI Historic, Symbol and Emoji, the Japanese, Chinese and Korean fonts, Nirmala UI, Ebrima and others); otherwise a small box. Arabic, Hebrew, the Indic scripts, Thai and the other shaped scripts are drawn as Windows draws them: joined, with their marks in place, and right to left where they read that way. Emoji are drawn as color pictures (Segoe UI Emoji through DirectWrite: a skin tone, a joined family or a keycap as one picture; any letter from a color font, such as Noto Color Emoji, in its own colors too; a country flag as its two letters in the text\'s color, as everywhere in Windows), at the text\'s size and on its baseline, never tinted by the text\'s color; settings.ini [UnicodeText] ColourEmoji=0, or a Windows without Direct2D, draws them in black and white as before. Text in a script written without spaces (Japanese, Chinese, Korean, Thai, Lao, Khmer, Myanmar and emoji) wraps onto the next line where the Unicode line-breaking rules allow (the ICU that comes with Windows; on Windows before 10 version 1903 the shared ICU word lists for Thai, Lao, Khmer, Burmese, Chinese and Japanese, read only when such text is shown, and a built-in table), never inside a character and never with a closing mark (a Japanese full stop, comma or closing bracket) at the start of a line; a word wider than the whole line (which stops the stock game for good) is cut between characters; text with none of these letters is laid out exactly as before. Every name box (the family name, the slot menu, adoption, a new baby, renaming a family member, and the Upgrades menu\'s Spawn Child and Adopt Outside Child) takes up to 1,200 bytes as stored (up to 1,200 plain letters, fewer when letters need more bytes; there is no separate character cap), the same limit as the owner\'s other patchers (the game\'s own text boxes cannot hold more than 1,200 bytes). The save\'s name fields are not made any bigger: a name that fits is stored as it is, one letter at a time (a Windows-1252 letter as its one byte, any other letter as UTF-8); a longer one is stored as its short form (its start and "...", or "2...", "3..." when two would be alike), and the whole name is kept beside the save in Patcher\\Save N. The whole name is shown wherever the game shows that name (fitted with an ellipsis where the game leaves only a name\'s room), in the Family History log and in the patcher\'s Family Tree, Rename Family and Copy Player Slot. Old saves read exactly as before. The stock game, or the game with this setting off, still loads, shows and saves such a save without harm, but shows each accented letter as two or more other letters (for example "Zoë" as "ZoÃ«"). Characters no Windows font has are drawn from the open fonts the patcher ships, loaded for the game only and fitted to the game font\'s height, weight and color: GNU Unifont, Noto Sans Cuneiform, Noto Serif Tangut and Unicode\'s Last Resort (a box naming the character\'s block), so every character of Unicode 18.0 shows. Installs its own small DLL, vf1text.dll, the patcher-made letters (the Unicode Text folder), these fonts with their licenses (its Fonts folder) and the word lists with their license (the Word Lists folder) in the Virtual Families 1 Patcher Files folder; the game\'s own art is not changed, and unticking the setting removes them.'),
    'UseUnicodeFont': ('Use Unicode Font (overrides in-game fonts)',
        'Draws all of the game\'s text with a Unicode font of your choice instead of the game\'s own letters: any font installed in Windows or a .ttf or .otf file, picked with Unicode Font... on the Tools tab (Segoe UI when none is picked). Characters the chosen font lacks come from Segoe UI and then the Windows fonts for other scripts (Segoe UI Historic, Symbol and Emoji, the Japanese, Chinese and Korean fonts, Nirmala UI, Ebrima and others, and Noto when installed). Arabic, Hebrew, the Indic scripts, Thai and the other shaped scripts are drawn as Windows draws them: joined, with their marks in place, and right to left where they read that way. Each of the game\'s four fonts keeps its height, baseline, weight and color, and its size is fitted so that a line of text is as wide as the game\'s own, so screens still fit. Emoji are drawn as color pictures (Segoe UI Emoji through DirectWrite: a skin tone, a joined family or a keycap as one picture; any letter from a color font, such as Noto Color Emoji, in its own colors too; a country flag as its two letters in the text\'s color, as everywhere in Windows), at the text\'s size and on its baseline, never tinted by the text\'s color; settings.ini [UnicodeText] ColourEmoji=0, or a Windows without Direct2D, draws them in black and white as before. Text in a script written without spaces (Japanese, Chinese, Korean, Thai, Lao, Khmer, Myanmar and emoji) wraps onto the next line where the Unicode line-breaking rules allow (the ICU that comes with Windows; on Windows before 10 version 1903 the shared ICU word lists for Thai, Lao, Khmer, Burmese, Chinese and Japanese, read only when such text is shown, and a built-in table), never inside a character and never with a closing mark (a Japanese full stop, comma or closing bracket) at the start of a line; a word wider than the whole line (which stops the stock game for good) is cut between characters; text with none of these letters is laid out exactly as before. Everything Render Unicode with In-Game Fonts does for typing and keeping names works the same: any character can be typed in the game\'s name boxes, up to 1,200 bytes (up to 1,200 plain letters), and is kept in the save one letter at a time (a Windows-1252 letter as its one byte, any other letter as UTF-8) in the game\'s own name fields (a longer name as its short form, the whole name in Patcher\\Save N); the stock game, or the game with this setting off, still loads, shows and saves such a save without harm, but shows each accented letter as two or more other letters (for example "Zoë" as "ZoÃ«"). Characters no Windows font has are drawn from the open fonts the patcher ships, loaded for the game only and fitted to the game font\'s height, weight and color: GNU Unifont, Noto Sans Cuneiform, Noto Serif Tangut and Unicode\'s Last Resort (a box naming the character\'s block), so every character of Unicode 18.0 shows. Installs its own small DLL, vf1font.dll, the fonts\' size data (the Unicode Font folder), these fonts with their licenses (its Fonts folder) and the word lists with their license (the Word Lists folder) in the Virtual Families 1 Patcher Files folder; the game\'s own art is not changed, and unticking the setting removes them.'),
    'Translations': ('Translations',
        'Lets the game show a translation of its own text in another language, chosen with Translations... on the Tools tab (English (original) by default). The choice takes effect the next time the game starts, without patching again. A line the translation does not have, or has wrong, stays in English, and no translated line is ever longer than the space the game keeps for it, or runs off the screen: a line that would is moved to the screen\'s edge, or cut with "..." when it is wider than the screen (the editor warns about such lines and can wrap them). Without the Unicode settings the game shows Latin letters only (French, German, Spanish, Portuguese, Italian, Dutch...); with Render Unicode with In-Game Fonts or Use Unicode Font any language shows. The Family History log keeps its English words. Installs its own small DLL, vf1tr.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it.'),
    'KeepGameLog': ("Keep the Game's Own Log (ldwLog.txt)",
        "Keeps the game's own log, ldwLog.txt in the save folder (Documents\\LDW\\<game name>), which the original game erases every time it starts and only writes when it closes cleanly. Every run's lines are kept, each start is marked \"---- Game started ----\", and every line is written at once, so it can be read while the game runs and survives a crash. A line the game repeats is written once a minute with how many times it repeated, at most 1,000 lines a minute are written, and a log that reaches 4 MB is kept as \"ldwLog <n>.txt\" and a new one started; nothing is ever deleted. The game writes only problems there: a missing picture, sound or font, a damaged string table, or its clock running ahead. No game value or save is changed. Not yet tested in a running game. Installs its own small DLL, vf1gamelog.dll, in the Virtual Families 1 Patcher Files folder; unticking the setting removes it."),
    'FullNamesOnDetailsScreen': ('Full Names on the Details Screen',
        'The family member Details screen keeps each member\'s whole name. In the original game its name box is only as wide as 21 spaces, and the screen writes the box back into the member when it closes or another member is picked, so just opening it cut a name for good: a name wider than the box lost its end ("Bartholomew Christopher" became "Bartholomew"), and a name longer than 18 letters (Spawn Child and Adopt Outside Child give up to 24) was cut to 18. Now the box is as wide as the name plate under the mirror, a name that still does not fit is shown whole, starting at the box\'s left edge and running past its right edge (never cut short with "…", also while you type), and a name you did not change is never written back, so it stays whole in the save and on the Family Tree. A name you type is stored as before, up to the 18 letters the game keeps. With Render Unicode with In-Game Fonts or Use Unicode Font on, those settings already keep the whole name; this setting then makes the box wider and has them draw the whole name too. Not yet tested in a running game. Part of vf1fun.dll: no other file is installed. **Needs no other patch.**'),
    'AllowOlderPregnancies': ('Allow Older Pregnancies',
        'Optional patch: preserves normal fertility behavior below age 50, then allows a small pregnancy chance when either parent is 50 or older. The older parent caps the chance from 10.0% at age 50 down to a permanent 0.1% floor at age 69+. Failed attempts involving an age-50+ parent do not start the stock try-for-baby cooldown. The stock Next Generation flow also becomes available when the oldest living person reaches age 60, provided there is a surviving child.'),
    'ClampMoneyAndFood': ('Clamp Max Money and Food',
        "Keeps coins at no more than 4,000,000,000 and food at no more than 2,147,483,647, the Virtual Families 2 patcher's maximums (the original game has no limit, and food wraps to a negative number past 2,147,483,647, which glitches the game)."),
    'SpecialUpgrades': ('Add visible mobile version purchases',
        "Special Upgrades in the Upgrades menu: Brokerage Account, Food Club, Health Plan and Lucky Rock, as in the Virtual Families 2 patcher, plus a Maid and a Gardener who keep the house and yard clean, and the Virtual Villagers Fun Patcher's two doublers in money: the Money Doubler ($500,000: every salary payment and the pay for each job done doubled) and the Food Doubler ($500,000: the food of every grocery bag put in the kitchen and of the School Fund-raiser doubled), with its pictures and its checkmark while owned; an owned one's button removes it, asking first, with no refund. Also a Services page with Virtual Families 2's store services and upgrades at its prices: Time Warp ($2,000: the family lives 3 years at once, the money it brings capped at $750), Adoption Services ($4,000: spawn outside child in house, 3 years old, male or female at random), and for the family member picked: Boarding School ($1,500, children), Systematic Desensitization ($2,500: every dislike removed), Psychotherapy ($1,750: happiness raised in Virtual Families 2's bands), Higher Learning Classes ($1,000: one new like), Advanced Career Training ($1,100 times the career level + 1, adults; a promotion; not sold to a Master) and Career Change ($1,200, adults: a new career at Beginner). A family that cannot afford one is refused and nothing changes."),
    'CheatUpgrades': ('Cheat Upgrades',
        "Adds the Upgrades button's cheat pages: money, food, interest rate, villager cheats (health, cures, happiness, energy, fed, Add Running Like, Set Age to 18, appearance), store price multipliers, achievements and collections, house and yard mess, and the Family page (marriage candidates: opposite sex, same sex or either; candidate reroll, divorce, pregnancy one-shots, spawn child in house, spawn outside child in house, Adopt New Person after a game over, Evict Family), and the Story / Cheat Upgrades page: buttons to the story pages (Pick an Event, Roll the Dice, Revive a Family Member, Family, Services, money and food, Villager Cheats) and one family member's exact age (0 to 100,000,000 years), health (1-100), happiness, energy (0-100) and Fed (0-99); a grown-up made a child, a child made older than 18 or an age past the game's oldest asks \"do this at your own risk\" first. Its Owned Upgrades window turns any one-time upgrade on or off for free (Home Improvements, Anti-spam Software, Special Upgrades), asking first; one turned off is not refunded. **Force Successful Pregnancy, the Clothing and Hairstyles page and Anti-Spam Software Ownership also need Free and Guaranteed Cheats.**"),
    'FleaMarket': ('Flea Market',
        'A page that lists every tray item the store sells, to buy at its normal price at any time. **Get for free also needs Free and Guaranteed Cheats.**'),
    'FreeAndGuaranteedCheats': ('Free and Guaranteed Cheats',
        "Cheats that give something for nothing or never fail: Force Successful Pregnancy (Family page), the Clothing and Hairstyles page (gives any outfit or hairstyle free), Anti-Spam Software Ownership (Store Cheats), the Flea Market's Get for free, and every paid item free: the Services page (Time Warp, Adoption Services, Boarding School, Systematic Desensitization, Psychotherapy, Higher Learning Classes, Advanced Career Training, Career Change), Time Controls' Time Warp and Choose Time Skip Amount, Roll the Dice and Pick an Event. While it is off their buttons are hidden and the paid items cost their prices. **Each one also needs its own page: Cheat Upgrades for Force Successful Pregnancy, Clothing and Hairstyles and Anti-Spam; Flea Market for Get for free; Add visible mobile version purchases for the Services page; Time Controls for its Time Warp and Choose Time Skip Amount; Roll the Dice and Pick an Event for themselves.**"),
    'LearningSkillsNeverFails': ('Learning Skills Never Fails',
        "Every work session a family member does at their career succeeds, at every career level (the game's own chance is 56% for a Beginner up to 100% for a Master), so the career progress and the pay for a successful session come every time: the Virtual Villagers Fun Patcher's Learning Skills Never Fails, for Virtual Families 1's one skill, the career. How much a success brings stays the game's own; the Career Progress Speed and Salary sliders still apply. It wins over the 0.1-10x Skill/Career Practice Success slider: while it is ticked that slider's number is not used. Off by default and in Owner's Defaults; Select All Patches ticks it, as in the Virtual Villagers Fun Patcher. Nothing in a save is changed. Not yet tested in a running game. **Needs no other patch.**"),
    'StoreRefreshKey': ('R Refreshes the Store',
        "Pressing R (small r or capital R) in the store redraws its Flea Market, the six random items (the game's code calls them the specials), and the random Male Outfit and Female Outfit pictures, every time it is pressed. The original game has the same hidden key, a small r only, and only once more than 1 hour of real time has passed since the last draw. The game's own draw is used, so the items and clothes follow the game's own odds, and the wait for the next automatic draw starts over, as after the original key. Nothing else changes: the half-price grocery, the store's other items and prices, and every outfit already bought (it keeps its picture) stay as they are. R does nothing on any other screen, and nothing in the Upgrades menu's Flea Market page, which already lists every tray item at once."),
    'ScrollableItemSlots': ('Scrollable Item Slots (like the Decorate tab)',
        "The item tray on the left of the house and the store scrolls like the Virtual Families 2 Decorate tab and holds up to 512 items (the Decorate tab's number) plus the two gloves: drag it from an empty place, or turn the mouse wheel over it; nothing scrolls while an item is in the hand. With the places shown full, a purchase or an event's item goes into the list's first empty place. The save stays the original game's (it holds the places shown and still loads in the original game); the rest is kept in a file beside it, which the slot tools and Back Up Saves carry."),
    'TimeControls': ('Time Controls',
        "Adds Time Controls to the Upgrades button's menu in the store (Time Controls: pause, speed...): a window to pause and resume the game, choose Slow, Normal or Fast (the game's own speeds, the same three the Virtual Villagers games offer) or the extra 5x and 10x, and fast-forward everyone at home by three years with Time Warp (birthdays, leaving home and old age all still happen normally). Time Warp costs the same as the store's Time Warp on the Services page ($2,000, times the Prices slider; Virtual Families 2's price); a family that cannot afford it is told so and nothing changes. Choose Time Skip Amount (the Virtual Villagers Fun Patcher's upgrade of that name, on Time Controls and in the Details screen's Upgrades window) asks for 1 to 72 years and moves the family forward that many years, one Time Warp of up to 3 years at a time, the game running normally between them (birthdays, babies, leaving home and old age as after a Time Warp); it costs the Time Warp's price once, waits while the game is paused, refuses a Time Warp while it runs, survives a quit (a saved skip goes on when that same save is loaded, with no new charge), and stops if another family or another version of the save is loaded, a new family starts or no one is left at home; a message says when the years have passed, and the Family History log has a Time Skip record when it starts and ends and a Time Warp record for each step. With Free and Guaranteed Cheats ticked both are free. The chosen speed is never saved: a saved family always comes back at normal speed, so a family saved at 10x does not age years while the game is closed. As in the Virtual Families 2 patcher it is a patch of its own, on by default, not a cheat (it was part of Cheat Upgrades before). Unticked, the menu's Time Controls button is grayed out. **Needs no other patch.**"),
    'CopyPasteInTextBoxes': ('Copy and Paste in Text Boxes',
        "Copy and paste in the game's own text boxes (the family name, the slot menu's names, adoption, a new baby, renaming a family member and the game's other boxes), while a box has the typing cursor: Ctrl+V or Shift+Insert pastes the clipboard's text at the end of the box; Ctrl+C or Ctrl+Insert copies the box's whole text (a long name whole, never its short form); Ctrl+X copies it and empties the box. A pasted line break or tab becomes one space; other control characters are dropped; the text is cut between whole characters at the box's limit. With Render Unicode with In-Game Fonts or Use Unicode Font on, any character pastes and a name box takes up to 1,200 bytes (up to 1,200 plain letters); with both off, only the letters the game's own fonts can store and draw are kept (Windows-1252: plain letters, digits, punctuation and the Latin-1 accented letters), one byte each, up to the box's own length. A numbers-only box takes only digits. Works with or without the Unicode settings. Anywhere else the keys reach the game exactly as before, and they never type a v, c or x. The Upgrades menu's own windows already copy and paste as any Windows box does."),
    'RollTheDice': ('Roll the Dice',
        "$2,000, Virtual Families 2's price: a Popup Event happens right away. Free with Free and Guaranteed Cheats."),
    'PickAnEvent': ('Pick an Event',
        'On the Upgrades menu: pick any of the game\'s 71 Random Events (its Email Events and Popup Events, by the game\'s own titles, as the Family History log names them) and it happens through the game\'s own event code, for $2,000, Roll the Dice\'s price: a Popup Event pops up as soon as the Upgrades menu is closed, an Email Event arrives on the computer and is read when you drop a family member on the computer, as the game\'s own event e-mails are. Free with Free and Guaranteed Cheats. The list marks each event that can\'t happen right now and says what it needs. Its Override box (unticked each time the list opens, with a warning first) lets you pick an event the game would not run right now when what the event\'s own code needs is there; it may not make story sense, and its effects happen as the event says. Events that are truly impossible stay closed. An event that still can\'t happen (for example The Little Visitor with no room for another child) does not happen, and the money is given back. Written to the Family History log as a "Pick an Event" record when the Family History Log is on.'),
    'EveryEventCanHappen': ('Every Random Event Can Happen', 'The Virtual Villagers Fun Patcher\'s Every Island Event Can Happen, for Virtual Families\' Random Events. The one Random Event the game has but never lets happen, the spam e-mail "Funny" (Random Event 4: a joke a friend forwards), can now come like the other four spam e-mails: as an Email Event, chosen by the game\'s own random draw, Roll the Dice and Pick an Event like any other, and never again once the Anti-spam Software is installed. Its text and its effect (nothing) are the game\'s own. It also covers the added events of More Events: with both on, their age limits and needs are skipped, except TV Night\'s TV (the event is impossible without one), and More Events\' replacement chance is unchanged. Every other event, how often events come and how one is chosen stay as in the normal game. The game\'s files are not changed. Off by default; Owner\'s Defaults and Select All Patches tick it. Not yet tested in a running game. **Needs no other patch.**'),
    'EventsScaleWithMoney': ('Random Events Scale With Money',
        "Random Events' money gains and losses grow with what the family has: each amount becomes the game's own amount plus a tenth of the family's money at that moment, rounded down, and never less than the game's own amount. For example, with $5,000 a gain of $50 becomes $550, and a loss of $50 becomes a loss of $550. The money of 29 of the game's events is scaled: every Random Event whose words show its amount (the bills, fees, gifts and prizes of the e-mails, The Neighborhood Children's Association, The Neighborhood Aesthetic Society, The Birdwatcher Society, The Photo Contest, The Community Association, The Talent Scout's advance, The Mysterious Collector's offer, the Scratch-Off Lottery Ticket's prize and The Rare Bird's bill) and The Broken Window. Their popups show the scaled amount (they print the amount the game set). A price an event's words name before you choose (the $20 lottery ticket, the $100 C.O.D., the $10 contest entry and its $100 prize, the cleaning services, the career training, the trainer and the popcorn) stays the game's own, as its words say, and so does the pay a career brings after Professional Network, Professional Association Award or Professional Career Training (the Salary slider's). More Events' money gains and losses grow the same way, and their lines show the scaled amount; an amount their words fix stays what they say: a price a button names (The Ice Cream Truck's $15, Fix-It Afternoon's $20 call, The Lost Tooth's dollar), a small amount the words name (Lost Tooth's coin under the pillow, Lost Cat Found's small thank-you, the Yard Sale's loose change, the library's forgiven late fee, The Big Game's ice cream after a loss) and The Family Trip's price. Custom Events keep their own amounts. A loss still never takes the money below $0, and the Family History log writes the money each event gave or took. Nothing is saved, so the patch can be ticked or unticked at any time. Off by default and in Owner's Defaults, as the Virtual Villagers Fun Patcher's; Select All Patches ticks it. Not yet tested in a running game. **Needs no other patch.**"),
    'CustomEvents': ('Custom Events',
        'On the Upgrades menu: Custom Events... plays an event you wrote yourself, in a plain text file in the patcher\'s Custom Events folder (beside How to Use.txt; the example file there, which is off, shows how). An event has a title, its text, up to 7 answers, random outcomes, and pages that branch, and comes as a popup or as an e-mail read on the computer. It can change money, food, happiness, health, energy, fed (each of these five can also be set to a number, 0 too), a sickness or a cure, a career promotion, house mess, weeds and cleaning; a like, a dislike, the age, the first name or the hairstyle of the event\'s person; bring a child, a collectible or a tray item; and, with Change Sex and Gender Presentation on, change a gender presentation or a sex. The patcher checks every file when you click Enable/Disable Patches and says what it could not use and why. Or write one in the game: the Custom Event window opens on the editor; Queue event saves it beside your saves and buys it, and From the library... plays, edits or deletes one. A picked popup shows as soon as the Upgrades menu is closed, and a picked e-mail waits on the computer, for $2,000, Pick an Event\'s price (free with Free and Guaranteed Cheats). Its popups\' text scrolls, so long text is never cut. The keys 1 to 7 pick an answer, and Enter or Esc is OK. With More Events on, the events of the folder also come by themselves while "My custom events also come by themselves" is ticked in this patch\'s Settings window; the game\'s own Random Events keep their odds among themselves. An event that lowers or sets health, sets the food to 0 or changes a family member or the family for good asks "Do this at your own risk?" first when you pick it; when it comes by itself it does not ask, and "Natural: no" in its file keeps it from coming by itself. Lowering health stops at 1, but setting it to 0 (Health: set 0) lets them die.'),
    'MoreEvents': ('More Events',
        "Adds the owner's 68 new Random Events to Virtual Families 1 (29 Email Events, letters in the inbox, and 39 Popup Events), such as The Ice Cream Truck, Pancake Sunday and Lost Tooth. Three of them, The Family Trip, Milestone and Good News From School / Work, are put together from the owner's lines each time, only from lines that fit one another (the place, the person's age, the milestone, school or work); a family trip costs $100 to $500 by the place and is offered only when the family can pay for it. Their effects are kinds the game's own events have: money, food, happiness, energy, a mild sickness, a career promotion, a collectible, a tray item, weeds, a tidier house, the family watching TV or running to the yard. Each natural Random Event has a 30% chance (50% in Owner's Defaults; 0 to 100% in steps of 5 with the slider in its Settings... window) to be one of these instead, of the same kind, or one of your own custom events (Custom Events, Settings...); events you pick are never replaced; the game's own events keep their odds among themselves, and the Event Frequency slider changes how often both come. Each needs the right family member (an adult, a child, a teen) and some need a TV, the night or two people at home; with Every Random Event Can Happen on, only TV Night's TV is still needed. Pick an Event lists them, the Family History log writes them, the Content Filters apply, and their text scrolls, never cut. Family Event Packs, a row of its own, adds family-friendly ones about families of every kind, chosen names and coming out. Off by default; Owner's Defaults and Select All tick it."),
    'FamilyEventPacks': ('Family Event Packs',
        "The Virtual Villagers Fun Patcher's Isola Grand Event Collection, for Virtual Families 1's More Events: 28 family-friendly Random Events (2 Email Events and 26 Popup Events) adapted from the owner's anthology in the Virtual Villagers patcher, in two packs. Families of Every Kind: a child asks why people fall in love, the neighbors throw one big wedding party for several couples (same-sex couples among them), the library celebrates families of every kind, a chalk day, a party without labels, a single adult happy without romance, a single adult's feelings for a close friend, an old friend who becomes family by choice, and three for a same-sex couple at home: still sweethearts after many years, renewing their vows, and Family Day at their child's school. Names, Coming Out and Presentation: a new name that fits, one from the family tree, one at work, a private truth told to one trusted person, coming out after many years, a friend who needed time, a parent who wants to understand, clothes that feel right, a new beginning at seventeen, a different look after many years, telling the family who they have always been, a couple trying new looks together, a new name for someone who married into the family, and a bold new hair color. Nobody is ever renamed by them: eight show a new name drawn from the game's own first names, one no family member has (a sex the DLL cannot know counts as male, as in Virtual Villagers), the same on every line; with Family Members Have Last Names on, a last name after it: the person's own, the spouse's for the spouse's new name, one of Last Names' list for someone the family does not know. Five can dress their family member in the other sex's style (the gender presentation; the sex the game records never changes), only while Change Sex and Gender Presentation is installed and started; otherwise another outcome of that choice comes, and Content Filter F27 drops those outcomes. One gives their family member a new hairstyle, any other one of the game's own (as Change Appearance gives it; the game has no separate hair color), and Content Filter F27 drops that outcome too. They come as More Events' own do: as natural Random Events (the replacement chance) and from Pick an Event, after the game's 71; the Content Filters apply, and Every Random Event Can Happen covers them, but never brings a couple's or a single adult's event to someone it is not true of. With this row off, none of them can come, and Pick an Event does not list them. Off by default; Owner's Defaults and Select All tick it. Not yet tested in a running game."),
    'ContentFilters': ('Content Filters',
        "Keeps chosen kinds of content out of the Random Events: the Virtual Villagers Fun Patcher's 28 content filters (for example Fires, Serious disasters, Abandonment and orphanhood), ticked in this patch's Settings window. A game event whose own words touch a ticked filter no longer happens: up to 7 of the 71 do (The Earthquake, Allergy Season, The Power Failure, both Little Visitors and two old friends' e-mails), and Roll the Dice and Pick an Event leave them out too. A custom event that touches a ticked filter is left out, and a random outcome that alone touches one is dropped while the others keep their shares. **For custom events it works with Custom Events.** Off by default, in Select All Patches and in Owner's Defaults, as in the Virtual Villagers Fun Patcher. Not yet tested in a running game."),
    'ContentNotes': ('Content Notes',
        'A custom event that may show a sensitive subject starts with a short note, for example "Content note: Bereavement" (the Virtual Villagers Fun Patcher\'s labels). It never gives away which outcome comes. No game event needs one, so the game\'s own text is unchanged. **Needs Custom Events.** Off by default and in Select All Patches; on in Owner\'s Defaults only, as in the Virtual Villagers Fun Patcher.'),
    'CustomMapImages': ('Custom Map/Game Images',
        'Replaces the standard house and some game images with customized ones. Credit to the original creators on LDWForums.'),
    'VF2Songs': ('VF1 + VF2 Songs',
        'Adds VF2 songs in addition to the normal VF1 songs.'),
    'GlowingCollectables': ('Glowing Collectables',
        'Makes the collectables in the yard glow, so they are easier to spot.'),
    'BehaviorLabelVariants': ('Behavior Label Variants',
        'Varies the caption shown for a villager\'s action, using the Virtual Families 2 patcher\'s own captions: Watching TV, Reading, Browsing the web, Playing video games, Playing a board game, Doing homework and taking an online test, the sandbox, watering the flower boxes, Taking a nap (dreams), Needs to sit down, Enjoying the patio, the pool, Taking a shower, Getting a drink, Looking for snacks, Preparing a meal, Heating up some food, Making coffee and lattes, washing and grooming at the bathroom sink, stargazing, career work at the computer, kitchen and workshop, and "Having private adult romantic time" for a couple that cannot conceive. Age-appropriate, as in VF2: online shopping from 13, social media, teen games and teen homework from 14, child pool games and homework for younger villagers, bath toys for children and spa days from 14, jewelry for girls and women from 14. At the computer, browsing the web and playing video games are chosen 50:50, as in VF2: a villager dropped on the computer flips a coin, and one choosing by itself picks the two equally often while using the computer as often as in the original game (nothing in the save is changed). Otherwise the behaviors, their chances and career progression are unchanged.'),
}


# The Difficulty Sliders (the owner, 2026-11-29: off for players, on in Owner's Defaults); their labels and descriptions
# are pinned by tests/test_difficulty_sliders.py.
SLIDERS_DEFAULT_OFF = frozenset(row["id"] for row in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]
                                if row.get("category") == "sliders")
SPEC.update({row["id"]: (row["label"], row["description"])
             for row in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"] if row["id"] in SLIDERS_DEFAULT_OFF})


def settings_from(rows):
    return vp.manifest_settings({"settings": rows})


def ns(**kw):
    base = dict(game_dir=None, output_dir=None, output_parent_dir=None, manifest=None, backup_dir=None, log=None,
                dry_run=False, enable=None, disable=None, enable_all=False, disable_all=False, exe_name=None,
                dll=None, exe=None, progress_callback=lambda message: None)
    base.update(kw)
    return argparse.Namespace(**{k: (str(v) if isinstance(v, Path) else v) for k, v in base.items()})


# ---------------------------------------------------------------- manifest

# Experimental settings are exempt by rule, not by name: they default OFF (the owner's decision, 2026-10-22:
# Up to 28 Children is Experimental). Every setting outside that category must still default on.
MANIFEST_ROWS = json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]
# Off by default: the Experimental settings, and the cheats (the owner, 2026-11-01: "Turn all the cheats and free
# stuff you mentioned default off (except in owner's defaults)"; "Keep off by default: All items show in flea
# market/outfits/hairstyles"). Everything that costs or adds content stays on.
# Learning Skills Never Fails: off by default and in Owner's Defaults, ticked by Select All Patches, as in the Virtual
# Villagers Fun Patcher (the owner, 2026-12-03; Select All 2026-12-08: "use the same defaults as vv").
CHEATS_DEFAULT_OFF = frozenset({"CheatUpgrades", "FreeAndGuaranteedCheats", "FleaMarket", "LearningSkillsNeverFails"})
# Use Unicode Font (overrides in-game fonts): off by default and off in Owner's Defaults (the owner, 2026-11-01); it cannot
# be on with Render Unicode with In-Game Fonts, which is on by default.
OVERRIDES_DEFAULT_OFF = frozenset({"UseUnicodeFont"})
# Skin Tones: off by default for players and in Select All Patches, on in Owner's Defaults (the owner, 2026-11-28, as
# in the Virtual Villagers Fun Patcher); Change Sex and Gender Presentation the same.
LOOKS_DEFAULT_OFF = frozenset({"SkinTones", "ChangeSexAndGender", "FraternalTwins"})   # the owner, 2026-12-04: Change Sex off
# Sharp Full Screen Picture (AI 4K Filter): off by default, on in Owner's Defaults and Select All Patches (the owner,
# 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter").
PICTURE_DEFAULT_OFF = frozenset({"SharpPicture"})
# Content Filters and Content Notes: the Virtual Villagers Fun Patcher's content filters are off everywhere and its
# content notes on in Owner's Defaults only (both rows remove nothing a player sees by default).
CONTENT_DEFAULT_OFF = frozenset({"ContentFilters", "ContentNotes"})
# Every Random Event Can Happen: as the Virtual Villagers Fun Patcher's Every Island Event Can Happen, off by default,
# ticked by Owner's Defaults and Select All Patches (the owner, 2026-12-03, for the spam e-mail "Funny"). Family Event
# Packs the same (the owner, Q62 of 2026-12-14: "the packs get their own row like VV's").
# Random Events Scale With Money: the owner's decision Q55 (2026-12-15), the Virtual Villagers Fun Patcher's Island
# Events Scale With Stored Food and Tech Points by the money: off by default and in Owner's Defaults; Select All ticks it.
EVENTS_DEFAULT_OFF = frozenset({"EveryEventCanHappen", "EventsScaleWithMoney", "MoreEvents", "FamilyEventPacks"})
# All Children Collect Together: off by default, ticked by Owner's Defaults and Select All Patches (the owner,
# 2026-12-07, relayed by the VV chat). All Three Pets at Once the same (no Virtual Villagers patch to follow; the
# owner's newest Virtual Families gameplay rows are off by default and ticked by both).
GAMEPLAY_DEFAULT_OFF = frozenset({"AllChildrenCollectTogether", "AllThreePets"})
# Revive a Family Member: off by default, ticked by Owner's Defaults and Select All Patches, as the Virtual Villagers
# Fun Patcher's Revive Buried/Disappeared Villagers (the owner, 2026-12-08: "use the same defaults as vv").
REVIVE_DEFAULT_OFF = frozenset({"Revive"})
# Number Duplicate Names Automatically: off by default, ticked by Owner's Defaults and Select All Patches (the owner,
# 2026-12-17: "Off by default").
NUMBER_NAMES_DEFAULT_OFF = frozenset({"NumberNamesAutomatically"})
# More Events: the same (the Virtual Villagers patcher's More Island Events row, 2026-12-03).
OWNER_APPROVED_DEFAULT_OFF = frozenset(row["id"] for row in MANIFEST_ROWS
                                       if row.get("category") == "experimental") | CHEATS_DEFAULT_OFF | \
    OVERRIDES_DEFAULT_OFF | SLIDERS_DEFAULT_OFF | CONTENT_DEFAULT_OFF | LOOKS_DEFAULT_OFF | EVENTS_DEFAULT_OFF | PICTURE_DEFAULT_OFF | \
    GAMEPLAY_DEFAULT_OFF | REVIVE_DEFAULT_OFF | NUMBER_NAMES_DEFAULT_OFF


def test_shipped_manifest_offers_every_setting_all_on():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    assert list(settings) == list(SPEC)
    for setting_id, (label, description) in SPEC.items():
        s = settings[setting_id]
        expected = setting_id not in OWNER_APPROVED_DEFAULT_OFF
        assert (s.label, s.description, s.default) == (label, description, expected), setting_id
    assert {k for k, s in settings.items() if not s.default} == set(OWNER_APPROVED_DEFAULT_OFF)
    assert OWNER_APPROVED_DEFAULT_OFF - SLIDERS_DEFAULT_OFF == {"UpTo28Children", "CheatUpgrades", "LearningSkillsNeverFails",
                                                                "FreeAndGuaranteedCheats", "FleaMarket", "UseUnicodeFont",
                                                                "ContentFilters", "ContentNotes",
                                                                "SkinTones", "ChangeSexAndGender", "FraternalTwins", "EveryEventCanHappen", "EventsScaleWithMoney",
                                                                "MoreEvents", "FamilyEventPacks",
                                                                "SharpPicture", "AllChildrenCollectTogether", "AllThreePets", "Revive",
                                                                "NumberNamesAutomatically"}
    assert len(SLIDERS_DEFAULT_OFF) == 11
    assert settings["UseUnicodeFont"].excludes == ("RenderUnicodeInGameFonts",)
    assert settings["RenderUnicodeInGameFonts"].excludes == ("UseUnicodeFont",)
    # Family History Log: a Main Patch, on by default (the owner, 2026-10-26: "don't put it under experimental")
    assert settings["FamilyHistory"].category == "main" and settings["FamilyHistory"].default is True
    assert all(settings[k].experimental for k in OWNER_APPROVED_DEFAULT_OFF - CHEATS_DEFAULT_OFF - OVERRIDES_DEFAULT_OFF
               - CONTENT_DEFAULT_OFF - SLIDERS_DEFAULT_OFF - LOOKS_DEFAULT_OFF - EVENTS_DEFAULT_OFF - PICTURE_DEFAULT_OFF
               - GAMEPLAY_DEFAULT_OFF - REVIVE_DEFAULT_OFF - NUMBER_NAMES_DEFAULT_OFF)
    assert all(settings[k].category == "sliders" for k in SLIDERS_DEFAULT_OFF)
    assert settings["SkinTones"].category == "main"
    assert settings["SharpPicture"].category == "main"
    assert all(settings[k].category == "optional" for k in CHEATS_DEFAULT_OFF)


def test_enable_all_leaves_experimental_settings_off():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    every = vp.resolve_enabled_settings(settings, ns(enable_all=True, disable_all=False, enable=None, disable=None))
    # --enable-all ticks what Select All Patches ticks, as the Virtual Villagers Fun Patcher's Select All: not the
    # Experimental settings, Skin Tones, Change Sex and Gender Presentation, Content Notes, Content Filters or the
    # Difficulty Sliders, except 0.1-10x Sickness Speed and 0.1-10x Food Eaten; Learning Skills Never Fails is ticked
    select_all_off = {"FraternalTwins", "SkinTones", "ChangeSexAndGender", "ContentNotes", "ContentFilters"}
    select_all_sliders = {"SicknessMultiplier", "FoodEatenMultiplier"}
    assert every == set(settings) - {"UpTo28Children", "UseUnicodeFont"} - select_all_off \
        - (SLIDERS_DEFAULT_OFF - select_all_sliders) and "FamilyHistory" in every
    assert {"LearningSkillsNeverFails", "Revive", "NumberNamesAutomatically"} | select_all_sliders <= every
    named = vp.resolve_enabled_settings(settings, ns(enable_all=True, disable_all=False, enable=["UpTo28Children"],
                                                     disable=None))
    assert named == every | {"UpTo28Children"}
    defaults = vp.resolve_enabled_settings(settings, ns(enable_all=False, disable_all=False, enable=None, disable=None))
    assert "UpTo28Children" not in defaults and "FamilyHistory" in defaults
    assert "NumberNamesAutomatically" not in defaults   # the owner, 2026-12-17: "Off by default"
    assert settings["FixVanillaGameBugs"].category == "main"


@pytest.mark.parametrize("rows, message", [
    ([{"id": "A"}, {"id": "a"}], "Duplicate"),
    ([{"id": "A", "requires": ["B"]}], "unknown setting"),
    ([{"id": "A", "requires": ["B"]}, {"id": "B", "requires": ["A"]}], "depends on itself"),
    ([{"id": "A", "requires": ["A"]}], "cannot require itself"),
    ([{"id": "A", "default": "yes"}], "true or false"),
    ([{"id": "A=1"}], "unsupported"),
    ([{"id": "A", "files": [{"source": "x.png", "target": "Images/x.png"}]}], "must be inside"),
    ([{"id": "A", "files": [{"source": "x", "target": "Virtual Families 1 Patcher Files/settings.ini"}]}], "belongs to the patcher"),
    ([{"id": "A", "files": [{"source": "x", "target": "Virtual Families 1 Patcher Files/../x"}]}], "'..'"),
    ([{"id": "A", "files": [{"source": "x", "target": "Virtual Families 1 Patcher Files/x"}]},
      {"id": "B", "files": [{"source": "y", "target": "virtual families 1 patcher files/X"}]}], "both"),
])
def test_manifest_mistakes_are_refused(rows, message):
    with pytest.raises(vp.PatchError, match=message):
        settings_from(rows)


def test_dependencies_are_transitive_and_stated_in_bold():
    settings = settings_from([
        {"id": "Base", "label": "Base Patch"},
        {"id": "Mid", "label": "Middle", "requires": ["Base"]},
        {"id": "Top", "label": "Top", "requires": ["Mid"]},
    ])
    pre = vp.setting_prerequisites(settings)
    assert pre["Top"] == {"Mid", "Base"} and pre["Base"] == frozenset()
    assert vp.requires_note(pre["Top"], settings) == " **Requires: Base Patch, Middle.**"
    report = vp.effective_settings_report(settings, {"Top", "Mid"})
    assert report["enabled"] == set()
    assert report["inactive"]["Top"] == "selected but inactive: requires Base Patch"


def test_selection_order_defaults_then_all_then_each():
    settings = settings_from([{"id": "A", "default": True}, {"id": "B"}, {"id": "C"}])
    assert vp.resolve_enabled_settings(settings, ns()) == {"A"}
    assert vp.resolve_enabled_settings(settings, ns(disable_all=True, enable=["B,C"])) == {"B", "C"}
    assert vp.resolve_enabled_settings(settings, ns(enable_all=True, disable=["A"])) == {"B", "C"}
    with pytest.raises(vp.PatchError, match="Unknown"):
        vp.resolve_enabled_settings(settings, ns(enable=["Nope"]))
    with pytest.raises(vp.PatchError, match="both"):
        vp.resolve_enabled_settings(settings, ns(enable=["B"], disable=["B"]))


# ------------------------------------------------------------- settings.ini

def test_new_settings_ini_has_one_line_per_setting():
    data = vp.render_settings_ini(None, {"A": 1, "B": 0})
    assert data.startswith(b"[Patches]\r\n;")
    assert vp.read_ini_section(data, "Patches") == {"A": "1", "B": "0"}


def test_settings_ini_keeps_everything_else():
    old = (b"; top comment\r\n[Cheats]\r\nInterestRate=7.5\r\n\r\n[patches]\r\nfleamarket=1\r\n"
           b"FutureThing=1\r\n; note\r\nFleaMarket=0\r\n\r\n[Other]\r\nx=\xe9\r\n")
    new = vp.render_settings_ini(old, {"FleaMarket": 0, "RollTheDice": 1})
    assert vp.read_ini_section(new, "Cheats") == {"InterestRate": "7.5"}
    assert vp.read_ini_section(new, "Other") == {"x": "\xe9"}
    assert vp.read_ini_section(new, "Patches") == {"FleaMarket": "0", "FutureThing": "1", "RollTheDice": "1"}
    # "é" is not ASCII, so the file is written in Windows' Unicode form (encode_ini): every comment, section and value
    # kept, read the same by the DLLs' wide profile calls on any Windows code page
    assert new.startswith(b"\xff\xfe")
    text = new[2:].decode("utf-16-le")
    assert "; top comment" in text and "; note" in text and "x=\xe9" in text
    assert text.count("FleaMarket") == 1  # the duplicate the DLL would never read is gone
    assert vp.render_settings_ini(new, {"FleaMarket": 0, "RollTheDice": 1}) == new  # stable


def test_an_all_ascii_settings_ini_stays_ansi_byte_for_byte():
    old = (b"; top comment\r\n[Cheats]\r\nInterestRate=7.5\r\n\r\n[patches]\r\nfleamarket=1\r\n"
           b"FutureThing=1\r\n; note\r\nFleaMarket=0\r\n\r\n[Other]\r\nx=e\r\n")
    new = vp.render_settings_ini(old, {"FleaMarket": 0, "RollTheDice": 1})
    assert new.isascii() and not new.startswith(b"\xff\xfe")
    assert b"; top comment" in new and b"; note" in new and b"x=e\r\n" in new  # ANSI bytes kept
    assert new.count(b"FleaMarket") == 1
    assert vp.read_ini_section(new, "Patches") == {"FleaMarket": "0", "FutureThing": "1", "RollTheDice": "1"}
    assert vp.render_settings_ini(new, {"FleaMarket": 0, "RollTheDice": 1}) == new


def test_the_preferred_skin_tone_is_its_own_section_and_kept_unless_given():
    """Skin Tones' Preferred skin tone (the owner, 2026-11-28): [SkinTones] PreferredTone, 0 or 1..10; None keeps it."""
    old = b"[Cheats]\r\nInterestRate=7\r\n\r\n[Patches]\r\nSkinTones=1\r\n\r\n[SkinTones]\r\nPreferredTone=3\r\n"
    assert vp.skin_tone_preference(old) == 3 and vp.skin_tone_preference(None) == 0
    assert vp.with_skin_tone_preference(old, None) == old
    new = vp.with_skin_tone_preference(old, 9)
    assert vp.read_ini_section(new, "SkinTones") == {"PreferredTone": "9"} and new.count(b"[SkinTones]") == 1
    assert vp.read_ini_section(new, "Cheats") == {"InterestRate": "7"}
    assert vp.read_ini_section(new, "Patches") == {"SkinTones": "1"}
    assert vp.skin_tone_preference(vp.with_skin_tone_preference(new, 0)) == 0
    for bad in (b"[SkinTones]\r\nPreferredTone=11\r\n", b"[SkinTones]\r\nPreferredTone=x\r\n"):
        assert vp.skin_tone_preference(bad) == 0
    with pytest.raises(vp.PatchError):
        vp.with_skin_tone_preference(old, 11)
    # Default/Base Game (15) is a tone (the owner, 2026-12-04); Random inheritance is a second key, kept unless given
    assert vp.skin_tone_preference(vp.with_skin_tone_preference(old, 15)) == 15
    both = vp.with_skin_tone_preference(old, 0, 100)
    assert vp.read_ini_section(both, "SkinTones") == {"PreferredTone": "0", "RandomInheritance": "100"}
    assert vp.skin_tone_random(both) == 100 and vp.skin_tone_random(old) == 0 and vp.skin_tone_random(None) == 0
    assert vp.skin_tone_random(vp.with_skin_tone_preference(both, 4)) == 100       # the chance is kept
    assert vp.skin_tone_random(vp.with_skin_tone_preference(both, None, 0)) == 0
    for bad in (b"[SkinTones]\r\nRandomInheritance=101\r\n", b"[SkinTones]\r\nRandomInheritance=-1\r\n"):
        assert vp.skin_tone_random(bad) == 0
    with pytest.raises(vp.PatchError):
        vp.with_skin_tone_preference(old, None, 101)


def test_apply_writes_the_preferred_skin_tone_and_a_reconfigure_keeps_it(workdir, vanilla_unchanged):
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=["SkinTones"], skin_tone_preference=6)
    assert vp.read_ini_section(ini(out), "SkinTones") == {"PreferredTone": "6"}
    assert vp.read_ini_section(ini(out), "Patches")["SkinTones"] == "1"
    apply(workdir, output_dir=out, enable=["FleaMarket"])                     # not given: kept as it is
    assert vp.read_ini_section(ini(out), "SkinTones") == {"PreferredTone": "6"}
    assert vp.read_ini_section(ini(out), "Patches")["SkinTones"] == "0"       # default off
    assert vp.build_parser().parse_args(["apply", "--output-dir", "x", "--skin-tone-preference", "10"]) \
        .skin_tone_preference == 10


def test_settings_ini_unicode_file_stays_unicode():
    old = "﻿[Cheats]\r\nInterestRate=3\r\n".encode("utf-16-le")
    new = vp.render_settings_ini(old, {"A": 1})
    assert new.startswith(b"\xff\xfe")
    assert vp.read_ini_section(new, "Cheats") == {"InterestRate": "3"}
    assert vp.read_ini_section(new, "Patches") == {"A": "1"}


# ---------------------------------------------------------------- naming

@pytest.mark.parametrize("name", ["Virtual Families Patched.exe", "PATCH.exe", "vf1-patcher.exe",
                                  "Virtual Families.exe", "virtual families.EXE", "Modded", "a/b.exe", "x?.exe"])
def test_bad_modded_exe_names_are_refused(name):
    with pytest.raises(vp.PatchError):
        vp.validate_exe_name(name)


def test_default_exe_name():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert vp.manifest_output_exe_name(manifest) == "Virtual Families - Modded.exe"
    manifest["output"]["default_exe_name"] = "Virtual Families Patch.exe"
    with pytest.raises(vp.PatchError, match="patch"):
        vp.manifest_output_exe_name(manifest)


def test_default_output_parent_avoids_program_files(monkeypatch, tmp_path):
    pf = tmp_path / "Program Files (x86)"
    monkeypatch.setenv("ProgramFiles(x86)", str(pf))
    assert vp.default_output_parent(pf / "Virtual Families") == Path.home() / "Games"
    assert vp.default_output_parent(tmp_path / "Games" / "Virtual Families") == (tmp_path / "Games").resolve()


def test_transparency_log_is_current_and_names_every_setting():
    text = vp.transparency_log_text(json.loads(MANIFEST.read_text(encoding="utf-8")))
    committed = (ROOT / "release" / "Transparency Log.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert committed == text, "run: python tools/package_release.py --transparency-log"
    for setting_id, (label, description) in SPEC.items():
        state = "off" if setting_id in OWNER_APPROVED_DEFAULT_OFF else "on"
        assert f"{setting_id} [{state}]" in text and label in text and description in text


def test_transparency_log_describes_the_hd_art_install():
    """HD Graphics' install: the HDScale line and its file, what "HD Art\\<k>x" holds (listing.json, index.txt, the
    checked PNGs, the BC3 .dds, the stitched and tile files), where the art comes from, and what Disabled or unticking
    removes."""
    text = " ".join(vp.transparency_log_text(json.loads(MANIFEST.read_text(encoding="utf-8"))).split())
    hd_art = vp.HD_ART_REL.replace("/", "\\")
    for words in ("HDScale=2 or HDScale=4", "no HDScale line when HD Graphics is Disabled",
                  f"{hd_art}\\2x or \\4x", f'"{vp.BUNDLE_FOLDER}\\hd_art\\<k>x"', "listing.json", "index.txt",
                  ".dds", "made when the patcher was built", "<name>.tile<row>_<column>.png",
                  vp.HD_ART_TEXT_REL.replace("/", "\\"), f"removes {hd_art}\\2x and \\4x",
                  "HD Art is not in the run's backup"):
        assert words in text, words


def test_transparency_log_lists_setting_files(tmp_path):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["settings"].append({"id": "Extra", "label": "Extra Art", "requires": ["CheatUpgrades"],
                                 "files": [{"source": "art/x.png", "target": "Virtual Families 1 Patcher Files/x.png"}]})
    text = vp.transparency_log_text(manifest)
    assert "Virtual Families 1 Patcher Files\\x.png: only while Extra Art is on" in text
    assert "**Requires: Cheat Upgrades.**" in text


# ------------------------------------------------------ against the game

def apply(workdir, **kw):
    args = ns(manifest=workdir / "patcher" / "manifest.json", **kw)
    assert vp.apply_manifest(args) == 0
    return args.last_apply_summary


def ini(output):
    return (output / vp.SETTINGS_REL).read_bytes()


def test_dry_run_writes_nothing_but_its_log(workdir, vanilla_unchanged):
    out = workdir / "out"
    summary = apply(workdir, game_dir=vanilla_unchanged, output_dir=out, dry_run=True)
    assert not out.exists()
    assert summary["dry_run"] and Path(summary["log_path"]) == workdir / "patcher" / "patch_dry_run_log.json"


def test_build_writes_exactly_the_transparency_log_files(workdir, vanilla_unchanged):
    out = workdir / "Virtual Families - Modded"
    summary = apply(workdir, game_dir=vanilla_unchanged, output_dir=out, disable=["RollTheDice"])
    vanilla_files = set(vp.vanilla_rel_files(vanilla_unchanged))
    written = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    backups = {f for f in written if f.startswith(vp.DEFAULT_BACKUP_ROOT + "/")}
    extra = written - vanilla_files - backups
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = [row for setting in manifest["settings"] for row in setting.get("files", [])]
    replaced = {row["target"] for row in rows if row.get("replaces")}
    # a default-off setting (Up to 28 Children) installs nothing in a default build
    on_rows = [row for setting in manifest["settings"] if setting.get("default", True)
               for row in setting.get("files", [])]
    added = {row["target"] for row in on_rows if not row.get("replaces")}
    added.add(vp.CUSTOM_EVENTS_REL)   # Custom Events (on by default): the compiled events, none in the example
    assert not (out / "Virtual Families 1 Patcher Files" / "vf1kids.dll").exists()
    originals = {vp.original_store_rel(t) for t in replaced}
    assert extra == {"Virtual Families - Modded.exe", vp.DLL_REL, vp.SAVE_FOLDER_DLL_REL, vp.SETTINGS_REL} | added | originals
    assert not (out / vp.VANILLA_EXE).exists()
    for rel in vanilla_files - replaced:
        assert (out / rel).read_bytes() == (vanilla_unchanged / rel).read_bytes()
    for rel in replaced:  # the game file is the setting's art; the original is kept beside the patcher's files
        assert (out / rel).read_bytes().startswith(b"stand-in for ")
        assert (out / vp.original_store_rel(rel)).read_bytes() == (vanilla_unchanged / rel).read_bytes()
    assert (out / "Virtual Families - Modded.exe").read_bytes() == vp.patch_executable(
        (vanilla_unchanged / vp.VANILLA_EXE).read_bytes())
    assert vp.read_ini_section(ini(out), "Patches") == {
        "FixVanillaGameBugs": "1", "OlderVillagerMortalityCurve": "1", "PrivateRomanticTime": "1", "AllChildrenCollectTogether": "0", "AllThreePets": "0", "PetFixes": "1", "FraternalTwins": "0", "UpTo28Children": "0", "FamilyHistory": "1", "FamilyStatistics": "1", "Revive": "0", "LastNames": "1", "NumberNamesAutomatically": "0", "CustomNames": "1", "CustomLikes": "1", "SkinTones": "0", "ChangeSexAndGender": "0", "DetailsUpgrades": "1", "OriginalLooks": "1", "BigGameWindow": "1", "SharpPicture": "0", "RenderUnicodeInGameFonts": "1", "UseUnicodeFont": "0", "Translations": "1", "KeepGameLog": "1", "FullNamesOnDetailsScreen": "1", "AllowOlderPregnancies": "1", "ClampMoneyAndFood": "1", "SpecialUpgrades": "1",
        "CheatUpgrades": "0", "FleaMarket": "0", "FreeAndGuaranteedCheats": "0", "StoreRefreshKey": "1", "ScrollableItemSlots": "1", "TimeControls": "1", "LearningSkillsNeverFails": "0", "CopyPasteInTextBoxes": "1", "RollTheDice": "0", "PickAnEvent": "1", "EveryEventCanHappen": "0", "EventsScaleWithMoney": "0", "CustomEvents": "1", "MoreEvents": "0", "FamilyEventPacks": "0", "ContentFilters": "0", "ContentNotes": "0", "CustomMapImages": "1", "VF2Songs": "1", "GlowingCollectables": "1", "BehaviorLabelVariants": "1",
        **{k: "0" for k in SLIDERS_DEFAULT_OFF}}
    text = vp.transparency_log_text(json.loads(MANIFEST.read_text(encoding="utf-8")))
    for rel in extra - originals:
        assert rel.replace("/", "\\") in text
    for setting in manifest["settings"]:
        for row in setting.get("files", []):
            if row.get("replaces"):
                assert row["target"].replace("/", "\\") + ": replaced only while " + setting["label"] + " is on" in text
    for name in {Path(b).name for b in backups if "/files/" not in b}:
        assert name in text
    assert summary["modded_save_dir"].endswith("LDW\\Virtual Families - Modded")


def test_reconfigure_only_rewrites_settings_and_restore_puts_it_back(workdir, vanilla_unchanged):
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    exe = out / "Virtual Families - Modded.exe"
    exe_before = exe.read_bytes()
    with open(out / vp.SETTINGS_REL, "ab") as f:  # what the DLL writes in play
        f.write(b"[Cheats]\r\nInterestRate=9\r\n")
    before = ini(out)
    summary = apply(workdir, output_dir=out, enable=["FleaMarket", "CheatUpgrades"])  # both off by default
    assert summary["mode"] == "existing_modded_output"
    assert [row["file_path"] for row in summary["written_files"]] == [vp.SETTINGS_REL]
    assert vp.DLL_REL in summary["unchanged_files"]
    assert exe.read_bytes() == exe_before
    assert vp.read_ini_section(ini(out), "Patches") == {
        "FixVanillaGameBugs": "1", "OlderVillagerMortalityCurve": "1", "PrivateRomanticTime": "1", "AllChildrenCollectTogether": "0", "AllThreePets": "0", "PetFixes": "1", "FraternalTwins": "0", "UpTo28Children": "0", "FamilyHistory": "1", "FamilyStatistics": "1", "Revive": "0", "LastNames": "1", "NumberNamesAutomatically": "0", "CustomNames": "1", "CustomLikes": "1", "SkinTones": "0", "ChangeSexAndGender": "0", "DetailsUpgrades": "1", "OriginalLooks": "1", "BigGameWindow": "1", "SharpPicture": "0", "RenderUnicodeInGameFonts": "1", "UseUnicodeFont": "0", "Translations": "1", "KeepGameLog": "1", "FullNamesOnDetailsScreen": "1", "AllowOlderPregnancies": "1", "ClampMoneyAndFood": "1", "SpecialUpgrades": "1",
        "CheatUpgrades": "1", "FleaMarket": "1", "FreeAndGuaranteedCheats": "0", "StoreRefreshKey": "1", "ScrollableItemSlots": "1", "TimeControls": "1", "LearningSkillsNeverFails": "0", "CopyPasteInTextBoxes": "1", "RollTheDice": "1", "PickAnEvent": "1", "EveryEventCanHappen": "0", "EventsScaleWithMoney": "0", "CustomEvents": "1", "MoreEvents": "0", "FamilyEventPacks": "0", "ContentFilters": "0", "ContentNotes": "0", "CustomMapImages": "1", "VF2Songs": "1", "GlowingCollectables": "1", "BehaviorLabelVariants": "1",
        **{k: "0" for k in SLIDERS_DEFAULT_OFF}}
    assert vp.read_ini_section(ini(out), "Cheats") == {"InterestRate": "9"}
    vp.restore_backup(ns(backup_dir=summary["backup_dir"], force_game_dir=False))
    assert ini(out) == before


def test_reconfigure_lets_a_game_patched_earlier_use_4_gb(workdir, vanilla_unchanged):
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    exe = out / "Virtual Families - Modded.exe"
    now = exe.read_bytes()
    earlier = vp.PE(now)                                                   # as v1.25 first wrote it: no 4 GB mark
    earlier.data[earlier.pe + 22] &= ~vp.LARGE_ADDRESS_AWARE & 0xFF
    earlier.update_checksum()
    exe.write_bytes(bytes(earlier.data))
    summary = apply(workdir, output_dir=out)
    assert exe.read_bytes() == now
    assert exe.name in [row["file_path"] for row in summary["written_files"]]
    vp.restore_backup(ns(backup_dir=summary["backup_dir"], force_game_dir=False))
    assert exe.read_bytes() == bytes(earlier.data)


def test_rebuild_keeps_remembered_cheats_and_restore_undoes_a_first_build(workdir, vanilla_unchanged):
    out = workdir / "out"
    first = apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    with open(out / vp.SETTINGS_REL, "ab") as f:
        f.write(b"[Cheats]\r\nInterestRate=4\r\n")
    (out / "Sounds" / "stray.txt").write_text("left over")
    second = apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    assert vp.read_ini_section(ini(out), "Cheats") == {"InterestRate": "4"}
    assert not (out / "Sounds" / "stray.txt").exists()
    # Restoring the second run's backup brings the stray file back.
    vp.restore_backup(ns(backup_dir=second["backup_dir"]))
    assert (out / "Sounds" / "stray.txt").read_text() == "left over"
    # Restoring the first run's backup removes everything that run created.
    vp.restore_backup(ns(backup_dir=first["backup_dir"]))
    left = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {f for f in left if not f.startswith(vp.DEFAULT_BACKUP_ROOT + "/")} == {"Sounds/stray.txt"}


def test_setting_files_follow_their_setting(workdir, vanilla_unchanged):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["settings"].append({"id": "Extra", "label": "Extra", "default": True, "requires": ["SpecialUpgrades"],
                                 "files": [{"source": "art/x.png", "target": "Virtual Families 1 Patcher Files/art/x.png"}]})
    write_manifest(workdir / "patcher" / "manifest.json", settings=manifest["settings"])
    (workdir / "patcher" / "payload" / "art").mkdir()
    (workdir / "patcher" / "payload" / "art" / "x.png").write_bytes(b"png")
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    target = out / "Virtual Families 1 Patcher Files" / "art" / "x.png"
    assert target.read_bytes() == b"png"
    off = apply(workdir, output_dir=out, disable=["SpecialUpgrades"])  # Extra's prerequisite
    assert not target.exists()
    assert off["removed_files"] == ["Virtual Families 1 Patcher Files/art/x.png"]
    assert vp.read_ini_section(ini(out), "Patches")["Extra"] == "0"
    assert "requires Add visible mobile version purchases" in off["settings"]["selected_but_inactive"]["Extra"]
    vp.restore_backup(ns(backup_dir=off["backup_dir"]))
    assert target.read_bytes() == b"png"


def test_exe_argument_builds_or_reconfigures(workdir, vanilla_unchanged):
    summary = apply(workdir, exe=vanilla_unchanged / vp.VANILLA_EXE, output_parent_dir=workdir)
    out = workdir / "Virtual Families - Modded"
    assert Path(summary["output_dir"]) == out.resolve() and summary["mode"] == "vanilla_to_modded_output"
    again = apply(workdir, exe=out / "Virtual Families - Modded.exe", disable=["RollTheDice"])
    assert again["mode"] == "existing_modded_output"


def test_refusals(workdir, vanilla_unchanged):
    out = workdir / "out"
    for kw, message in [
        (dict(game_dir=vanilla_unchanged, output_dir=vanilla_unchanged), "separate folder"),
        (dict(game_dir=vanilla_unchanged, output_dir=vanilla_unchanged / "Modded"), "not inside"),
        (dict(output_dir=workdir / "patcher"), "not recognized"),
        (dict(game_dir=vanilla_unchanged, output_dir=out, exe_name="Patched VF.exe"), "patch"),
    ]:
        with pytest.raises(vp.PatchError, match=message):
            apply(workdir, **kw)
    (workdir / "mine").mkdir()
    (workdir / "mine" / "notes.txt").write_text("my files")
    with pytest.raises(vp.PatchError, match="not recognized"):
        apply(workdir, game_dir=vanilla_unchanged, output_dir=workdir / "mine")
    assert (workdir / "mine" / "notes.txt").read_text() == "my files"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    with pytest.raises(vp.PatchError, match="already-patched"):
        apply(workdir, game_dir=out, output_dir=workdir / "out2")
    # A modded executable from another patcher version needs the vanilla folder.
    exe = out / "Virtual Families - Modded.exe"
    data = bytearray(exe.read_bytes())
    raw = {s[0]: s for s in vp.PE(bytes(data)).sections()}[".vf1fun"][3]
    data[raw + 10] ^= 0xFF
    exe.write_bytes(bytes(data))
    with pytest.raises(vp.PatchError, match="different version"):
        apply(workdir, output_dir=out)


def test_pinned_payload_must_match(workdir, vanilla_unchanged):
    manifest_path = workdir / "patcher" / "manifest.json"
    write_manifest(manifest_path, payload={vp.DLL_NAME: {"sha256": "0" * 64, "size": 1}})
    with pytest.raises(vp.PatchError, match="does not match"):
        apply(workdir, game_dir=vanilla_unchanged, output_dir=workdir / "out", dry_run=True)
    assert json.loads((workdir / "patcher" / "patch_error_log.json").read_text())["status"] == "failure"


def test_restore_guards(workdir, vanilla_unchanged):
    out = workdir / "out"
    summary = apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    with pytest.raises(vp.PatchError, match="different folder"):
        vp.restore_backup(ns(backup_dir=summary["backup_dir"], game_dir=workdir, force_game_dir=False))
    with pytest.raises(vp.PatchError, match="vanilla game folder"):
        vp.restore_backup(ns(backup_dir=summary["backup_dir"], game_dir=vanilla_unchanged, force_game_dir=True))


def test_cli_reports_errors_with_exit_code_2(workdir, capsys):
    assert vp.main(["apply", "--manifest", str(workdir / "patcher" / "manifest.json")]) == 2
    assert "ERROR:" in capsys.readouterr().err
    assert vp.main(["settings", "--manifest", str(MANIFEST)]) == 0
    assert "RollTheDice [default on] - Roll the Dice" in capsys.readouterr().out


def test_replaced_game_files_are_put_back_when_their_setting_is_off(workdir, vanilla_unchanged):
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    rows = [row for setting in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]
            if setting["id"] == "CustomMapImages" for row in setting["files"]]
    targets = [row["target"] for row in rows]
    assert targets and all((out / t).read_bytes().startswith(b"stand-in for ") for t in targets)
    # Switching it off (no vanilla folder needed) puts every original back and drops the saved copies.
    off = apply(workdir, output_dir=out, disable=["CustomMapImages"])
    for t in targets:
        assert (out / t).read_bytes() == (vanilla_unchanged / t).read_bytes()
        assert not (out / vp.original_store_rel(t)).exists()
    assert vp.read_ini_section(ini(out), "Patches")["CustomMapImages"] == "0"
    # Switching it on again saves the originals first, then writes the art.
    apply(workdir, output_dir=out)
    for t in targets:
        assert (out / t).read_bytes().startswith(b"stand-in for ")
        assert (out / vp.original_store_rel(t)).read_bytes() == (vanilla_unchanged / t).read_bytes()
    # A restore of the off-run brings the art back exactly as it was.
    vp.restore_backup(ns(backup_dir=off["backup_dir"], force_game_dir=False))
    for t in targets:
        assert (out / t).read_bytes().startswith(b"stand-in for ")


def test_a_replaced_file_must_be_under_images():
    with pytest.raises(vp.PatchError, match="must be under"):
        settings_from([{"id": "A", "files": [{"source": "x.png", "target": "Sounds/x.png", "replaces": True}]}])


def test_a_rebuild_keeps_the_font_file_chosen_in_unicode_font(workdir, vanilla_unchanged):
    """settings.ini keeps [UnicodeFont] File= across a rebuild, so the file it names stays too; an older font file
    nobody uses any more goes, as every other file does."""
    import vf1_unicode_font as uf
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    fonts = out / vp.PATCHER_FOLDER / uf.FONT_FOLDER
    fonts.mkdir(parents=True)
    (fonts / "Mine.ttf").write_bytes(b"the font")
    (fonts / "Old.ttf").write_bytes(b"an old one")
    target = out / vp.SETTINGS_REL
    target.write_bytes(uf.with_section(target.read_bytes(), {"Face": "Mine", "File": "Mine.ttf"}))
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out)
    assert uf.read_choice(out) == ("Mine", "Mine.ttf")
    assert [p.name for p in fonts.iterdir()] == ["Mine.ttf"] and (fonts / "Mine.ttf").read_bytes() == b"the font"
    for bad in ("..\\settings.ini", "gone.ttf"):                       # never outside the folder, never a file not there
        target.write_bytes(uf.with_section(target.read_bytes(), {"Face": "Mine", "File": bad}))
        assert vp._chosen_font_file(out) is None


def test_restore_puts_the_hd_art_of_the_restored_scale_back(workdir, vanilla_unchanged, monkeypatch):
    """Changing HD Graphics in a modded folder replaces its art, which is not in the backup: Restore Backup makes the
    art of the scale it puts back again, and removes the other scale's."""
    from test_hd_renderer_vf1 import _art
    out, art = workdir / "out", workdir / "art"
    picture = next((vanilla_unchanged / "Images").glob("*.png"))
    for scale in (2, 4):
        _art(art / f"{scale}x", [(f"Images/{picture.name}", picture.read_bytes(), b"art at %d" % scale)])
        listing = art / f"{scale}x" / "listing.json"
        listing.write_text(listing.read_text(encoding="utf-8").replace('"scale": 2', f'"scale": {scale}'),
                           encoding="utf-8")
    monkeypatch.setattr(vp, "HD_ART_FOLDERS", (workdir / "none", art))
    said = []

    def installed():
        folder = out / vp.HD_ART_REL
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    def scale():
        return vp.sharp_picture_hd((out / vp.SHARP_PICTURE_INI_REL).read_bytes())
    first = apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=["SharpPicture"], sharp_picture_hd=2)
    two = installed()
    assert scale() == 2 and two["2x/p0.png"] == b"art at 2"
    changes = [apply(workdir, output_dir=out, enable=["SharpPicture"], sharp_picture_hd=hd) for hd in (4, 0)]
    assert installed() == {}
    vp.restore_backup(ns(backup_dir=changes[1]["backup_dir"], progress_callback=said.append))
    assert scale() == 4 and set(p.split("/")[0] for p in installed()) == {"4x"}
    vp.restore_backup(ns(backup_dir=changes[0]["backup_dir"], progress_callback=said.append))
    assert scale() == 2 and installed() == two
    # No art in this patcher any more: what is there stays, and one that is not is said, never a failure.
    monkeypatch.setattr(vp, "HD_ART_FOLDERS", (workdir / "none",))
    vp.restore_backup(ns(backup_dir=changes[0]["backup_dir"], progress_callback=said.append))
    assert installed() == two and not any("was not put back" in line for line in said)
    vp.restore_backup(ns(backup_dir=changes[1]["backup_dir"], progress_callback=said.append))
    assert scale() == 4 and installed() == {} and "was not put back" in said[-1]
    # A first build undone leaves no art behind.
    vp.restore_backup(ns(backup_dir=first["backup_dir"], progress_callback=said.append))
    assert installed() == {}
