"""Game Mechanics: the Family members group -- every person a chosen Virtual Families 1 save holds, one by one (the
owner approved the port of the Virtual Villagers Fun Patcher's per-villager group, 2026-11-26).

Each family member is one bullet -- their name, sex, age and health -- with sub-bullets for what else the save keeps
for them: being sick and an infection, the needs the Details screen shows (happiness, Fed, energy) and the hidden ones
(the happiness trend, dirtiness, the bathroom need), food groups, career, level, progress and salary, likes and
dislikes, "Wants kids?" and fertility, their place in the save's Family Tree (spouse, parents, children), a pregnancy,
and the whole name from the patcher's Names file.  Family members at home come first (oldest first), then those who
left home, then anyone who died whose body is still in the house.  Nothing is guessed: every value is a field of the
save, read with the patcher's own reader (vf1_save; the whole names through its Names file, vf1_names), and the
rules each value means are the ones the page's other groups state.  When the slot has a Family History log (the
Family History Log patch; vf1_family_history), each family member also gets what its records say of them and the save
forgets -- how they were born (the mother and the father the game named, twins or triplets), joined or left home, every
marriage with its earlier spouse, divorces, and a death's cause and age in the game's own words -- and the group says
who was oldest at death.  Only records that name the family member by name, sex, head and body are used.

Where each value is in a villager record (gs+0xE790 + slot x 0x6B8; docs/vf1-save-format.md 2.4 and
docs/game-mechanics/spec.md section 19).  The record copies CVillagerState (villager +0x2AD4, 0x26 dwords, 0x48F760)
whole at +0xA8, so a state field +s is record +0xA8 + s; the Details screen's bars read the same villager fields
(patcher/vf1_art_meters.py: Happiness +0x2B0C, Fed 100 - hunger +0x2B14, Energy +0x2B08, Health +0x2AE0):
  +0xB4 health, +0xB8 cause of death, +0xCC age unit of conception, +0xD0 babies carried,
  +0xDC energy, +0xE0 happiness, +0xE4 happiness trend (-500..500), +0xE8 hunger, +0xEC dirtiness, +0xF0 bathroom
  need ("poo"), +0xF4 fertility, +0xF8 "Wants kids?",
  +0x104..+0x10A the seven symptoms: IsSick 0x48FD40 is "any of the seven bytes set" (an infection alone is not
  sick); +0x10C.. each symptom's end, a real-time stamp set to now + (rand(12) + 6) x 3,600 at 0x48FD80;
  +0x128 / +0x129 the mild and the serious infection (villager +0x2B54 / +0x2B55, set by UpdateDisease 0x4907B2 /
  0x4907C1);
  +0x12C..+0x12F the four food groups' flags (Grains, Dairy, Meats, Fruits and Veggies) and +0x130.. their ends, real
  time.  FoodGroupsActive 0x48FE30 counts five slots: a slot counts while its flag is set and its end is not before
  now (unsigned), and an ended slot's flag is cleared; the fifth slot's flag is the low byte of the Grains end and its
  end is the career id (-1, no career, never ends);
  +0x140 career, +0x144 level, +0x148 progress toward the next promotion (the Details screen's Progress bar, 3,000 at
  Master), +0x14C salary; +0x150 / +0x15C the likes and dislikes (3 places each, -1 empty), each an index into the
  game's own comma list, string 0x45B (likes) or 0x45C (dislikes), read by 0x481E20 / 0x481420 (LIKE_WORDS; the
  Family Tree's words for the same people match them, tests/test_game_mechanics_family.py).
A baby made in the house: the try's success (0x48EBA9) calls Impregnate 0x4864D0 with the father's name as the
literal "Joey" (0x4B7060) and the father's looks from the Patriarch (head +0x2A60, body +0x2A64), so the save never
keeps the father's own name: the page names him through the save's Family Tree (or, for a pregnancy, by those looks).
"Wants kids?" is 0x48FCC0: value / 10 picks No Way (0, 1), Not Really (2, 3), Maybe (4, 5), Would Be Nice (6, 7),
Definitely (8, 9, 10).

Live countdowns (docs/game-mechanics/spec.md section 26): a running symptom's end and a running food group's end are
real-time stamps of the save (they run while paused and while the game is closed), so their lines carry those moments
(Fact.due) for the window to count down to, for a family member at home and alive.  Nothing on the age clock (a
birthday, a pregnancy, career progress) gets one: the save cannot say when it will be reached.

Read only: the save is read, never written.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import vf1_game_mechanics as gm
import vf1_save
import vf1_sex_changes as sexes
from vf1_window_text import T, W

GROUP = gm.FAMILY
C, E, U = gm.VERIFIED_C, gm.VERIFIED_E, gm.UNCONFIRMED

# Record offsets (see the module's docstring).
ENERGY, HAPPINESS, TREND, HUNGER, DIRTINESS, POO = 0xDC, 0xE0, 0xE4, 0xE8, 0xEC, 0xF0
SYMPTOMS, SYMPTOM_ENDS, MILD, SERIOUS = 0x104, 0x10C, 0x128, 0x129
GROUP_FLAGS, GROUP_ENDS = 0x12C, 0x130
CAREER, PROGRESS = 0x140, 0x148
FOOD_GROUPS = tuple(gm._FOOD_GROUPS[n] for n in range(4, 8))      # Grains, Dairy, Meats, Fruits and Veggies
# The Doctor Consultation's names for the seven symptoms (the Sickness group).
SYMPTOM_NAMES = (W("mechanics_family.symptom.hiccups", "hiccups"),
                 W("mechanics_family.symptom.sore_throat", "a sore throat"),
                 W("mechanics_family.symptom.upset_stomach", "an upset stomach"),
                 W("mechanics_family.symptom.headache", "a headache"),
                 W("mechanics_family.symptom.cough", "a cough"),
                 W("mechanics_family.symptom.skin_rash", "a skin rash"),
                 W("mechanics_family.symptom.blocked_nose", "a blocked nose"))
# String 0x45B (likes) and 0x45C (dislikes) of the stock exe: the same list, picked by place (0x481E20, 0x481420).
LIKE_WORDS = tuple(w.strip() for w in (
    "ants, crowds, resting, laundry, medicine, turnips, butterflies, flowers, bees, the dark, snakes, wind, rocks, "
    "heights, playing, exploring, blue, green, red, yellow, bushes, sand, sunlight, wood, crab meat, fish, fruit, "
    "flies, swimming, running, studying, dancing, birds, work, lifting, surprises, jokes, sleeping, jumping, cooking, "
    "eating, dreaming, talking, holidays, vegetables, quiet, clouds, dirt, plants, rain, fog, sitting, stories, "
    "thunder, lightning, stars, exercising, strolling, toys, insects, grass, spiders, roses, crickets, bathing, "
    "shaving, combing hair, makeup, flossing, brushing teeth, cleaning, loose socks, dusting, organizing, TV, "
    "Internet, spam, reading, technology, snacking, tools, computers, carbs, meat, milk, eggs, BBQ, burgers, pizza, "
    "sweets, pasta, soup, chocolate, peanut butter, soda, coffee, rice, bread, chicken, solitude, garbage, fixing, "
    "shopping, pinball, music, art, gophers").split(","))
WANTS_KIDS = ("No Way", "No Way", "Not Really", "Not Really", "Maybe", "Maybe", "Would Be Nice", "Would Be Nice",
              "Definitely", "Definitely", "Definitely")
ROOMS = {1: W("mechanics_family.room.kitchen", "the Kitchen"), 2: W("mechanics_family.room.office", "the Office"),
         3: W("mechanics_family.room.workshop", "the Workshop")}
FATHER_STAND_IN = "Joey"            # 0x4B7060, the name every baby made in the house gets for its father
GROWN_UP = 360                      # 18 years: work, a try for a baby, marriage (the Careers and Pregnancy groups)
OLD = 1100                          # 55 years: IsNotOld 0x4897E0, the slower recovery and the birthday roll
PREGNANCY_UNITS = 21                # delivered on the unit after conception + 20 (Pregnancy and babies)
PROMOTION = 3000
# The eating rules the food estimates are built from (Needs and upkeep; docs/game-mechanics/spec.md section 2,
# AllVillagersRealtimePhysiologyAndProductivityUpkeep 0x48BC90): hunger +5 every 4 age units (0x48BD21); a family
# member with hunger over 50 eats 3 food for 3 hunger (0x48BDFB); with 50 food or less a meal is missed half the
# time (50.05%) and a missed meal is a 30.03% chance of -1 health; with 1,000 food or more a hungry member's meal
# is a 76.05% chance of 3 more food used (0x48BE5A).
HUNGER_RISE, HUNGER_EVERY, HUNGRY, MEAL = 5, 4, 50, 3
LOW_FOOD, WASTE_FROM, WASTE_CHANCE = 50, 1000, 0.7605
FOOD_HOURS = (8, 24)


@dataclass(frozen=True)
class Family:
    """A family save the window offers: its label and file."""
    label: str
    path: Path


def find_families(folders) -> list[Family]:
    """Every slot's save (Virtual Families1..5.ldw) in the save folders that the patcher can read, in folder then
    slot order.  Only reads."""
    out: list[Family] = []
    for folder in folders:
        for slot in range(1, 6):
            path = Path(folder) / f"{vf1_save.SAVE_PREFIX}{slot}.ldw"
            try:
                save = vf1_save.read_save(path)
            except (OSError, ValueError, struct.error):
                continue
            out.append(Family(T("mechanics_family.save", "Save {slot}: {family} ({folder})", slot=slot,
                                family=save.family_name or T("mechanics_family.no_name", "(no name)"),
                                folder=Path(folder).name), path))
    return out


def _i32(raw: bytes, at: int) -> int:
    return struct.unpack_from("<i", raw, at)[0]


def _u32(raw: bytes, at: int) -> int:
    return struct.unpack_from("<I", raw, at)[0]


def _years(n: int) -> str:
    return T("mechanics_family.years", "{number} {count: one=year | other=years}", number=f"{n:,}", count=n)


def _age_units(n: int) -> str:
    return T("mechanics_family.age_units", "{number} {count: one=age unit | other=age units}", number=f"{n:,}",
             count=n)


def when(save: vf1_save.VF1Save, stamp: int) -> str:
    """A real-time stamp of the save (seconds from the family's start, the header's time) as your PC's local time."""
    return gm.moment(save.header.epoch + stamp)


def real(save: vf1_save.VF1Save, stamp: int) -> float:
    """A real-time stamp of the save as Unix seconds (the moment a live countdown counts down to)."""
    return float(save.header.epoch + stamp)


def symptom_dues(save: vf1_save.VF1Save, v: vf1_save.Villager) -> tuple[float, ...]:
    """The real moments the symptoms that were still running when the family was saved end, in the order the
    Sickness line names them.  Each runs on the real-time clock (also while paused and while the game is closed)."""
    raw = v.raw
    ends = [_u32(raw, SYMPTOM_ENDS + 4 * k) for k in range(7) if raw[SYMPTOMS + k]]
    return tuple(real(save, end) for end in ends if end >= save.time.saved_at)


def food_group_dues(save: vf1_save.VF1Save, v: vf1_save.Villager) -> tuple[float, ...]:
    """The real moments the four food groups still running when the family was saved end, in the order the Food
    groups line names them (real time, also while paused and while the game is closed)."""
    raw, now = v.raw, save.time.saved_at
    out = []
    for k in range(4):
        end = _u32(raw, GROUP_ENDS + 4 * k)
        if raw[GROUP_FLAGS + k] and end >= now:
            out.append(real(save, end))
    return tuple(out)


def ages(units: int, alive: bool = True) -> str:
    """'41 years (827 age units; 13 more to the next birthday)'; for someone who died, no next birthday."""
    years = units // vf1_save.AGE_UNITS_PER_YEAR
    if not alive:
        return T("mechanics_family.age_dead", "{years} ({units} age units)", years=_years(years), units=f"{units:,}")
    left = vf1_save.AGE_UNITS_PER_YEAR - units % vf1_save.AGE_UNITS_PER_YEAR
    return T("mechanics_family.age", "{years} ({units} age units; {left} more to the next birthday)",
             years=_years(years), units=f"{units:,}", left=left)


def stage(units: int) -> str:
    """The ages the game's own rules turn on (Careers, Pregnancy and babies, Old age and death)."""
    if units < GROWN_UP:
        return T("mechanics_family.stage.child", "a child: under 18, the age from which the game lets a family member "
                 "work, marry and have a baby")
    if units < OLD:
        return T("mechanics_family.stage.grown_up", "a grown-up (18 or older)")
    return T("mechanics_family.stage.old", "55 or older: old age is rolled on every birthday and recovery is slower "
             "(see Old age and death, Health)")


def like_text(places, own: dict[int, str] | None = None) -> str:
    """The likes or dislikes in `places`, in the game's own words (LIKE_WORDS) or, for a number in `own`, the player's
    (Custom Stuff)."""
    words = [own[i] if own and i in own else LIKE_WORDS[i] if 0 <= i < len(LIKE_WORDS) else
             T("mechanics_family.like_not_in_list", "(item {number}, not in the game's list)", number=i)
             for i in places if i != -1]
    return ", ".join(words) if words else T("mechanics_family.none", "none")


def wants_kids(value: int) -> str:
    return WANTS_KIDS[min(10, max(0, value // 10))]


def _group_slots(save: vf1_save.VF1Save, v: vf1_save.Villager) -> list[tuple[int, bool, int, bool]]:
    """Each of the five FoodGroupsActive slots at the moment the family was saved: (slot, flag set, end, live)."""
    raw, now = v.raw, save.time.saved_at
    out = []
    for k in range(5):
        flag = bool(raw[GROUP_FLAGS + k])
        end = _u32(raw, GROUP_ENDS + 4 * k)
        out.append((k, flag, end, flag and end >= now))
    return out


def food_groups(save: vf1_save.VF1Save, v: vf1_save.Villager) -> tuple[list[str], int]:
    """(the four groups' words, how many slots FoodGroupsActive counts) at the moment the family was saved."""
    words, counted = [], 0
    for k, flag, end, live in _group_slots(save, v):
        counted += live
        if k < 4 and flag:
            if live:
                words.append(T("mechanics_family.food_group_until", "{group} until {end}", group=T(FOOD_GROUPS[k]),
                               end=when(save, end)))
            else:
                words.append(T("mechanics_family.food_group_over", "{group} until {end} (already over)",
                               group=T(FOOD_GROUPS[k]), end=when(save, end)))
    return words, counted


def sick_words(save: vf1_save.VF1Save, v: vf1_save.Villager) -> str | None:
    raw = v.raw
    have = [k for k in range(7) if raw[SYMPTOMS + k]]
    infections = [w for at, w in ((MILD, T("mechanics_family.mild_infection", "a mild infection (Penicillin cures "
                                            "it)")),
                                  (SERIOUS, T("mechanics_family.serious_infection", "a serious infection (Vancomycin "
                                              "cures it)"))) if raw[at]]
    if not have and not infections:
        return None
    parts = []
    if have:
        symptoms = []
        for k in have:
            end = _u32(raw, SYMPTOM_ENDS + 4 * k)
            if end < save.time.saved_at:
                symptoms.append(T("mechanics_family.symptom_over", "{symptom} (its time ends {end}, real time, already "
                                  "over when the family was saved)", symptom=T(SYMPTOM_NAMES[k]), end=when(save, end)))
            else:
                symptoms.append(T("mechanics_family.symptom_ends", "{symptom} (its time ends {end}, real time)",
                                  symptom=T(SYMPTOM_NAMES[k]), end=when(save, end)))
        parts.append(T("mechanics_family.sick_with", "sick with {symptoms}", symptoms=", ".join(symptoms)))
    else:
        parts.append(T("mechanics_family.carries", "not sick by the game's test (no symptom), but carries {infections}",
                       infections=_and(infections)))
    if have and infections:
        parts.append(T("mechanics_family.also", "also {infections}", infections=_and(infections)))
    return "; ".join(parts)


def _and(words: list[str]) -> str:
    """One or two infections' words: "a and b"."""
    return words[0] if len(words) == 1 else T("mechanics_family.and", "{first} and {second}", first=words[0],
                                                second=words[1])


def _spouse_in_heirs_seat(save: vf1_save.VF1Save, sex_changed=frozenset()) -> bool:
    """Whether parent 1 of the current record is the married-in spouse of an heir (or founder) who died with no
    children: ReportDeath 0x481D44 copies parent 2's whole record there, whose child index was never written (0; a
    founder's is -1). As vf1_genealogy.build_family tells it: the child at that index is someone else."""
    rec = save.current_family
    k = rec.parent1.parent_child_index
    if rec.generation == 1:
        return k == 0
    prev = save.family_records[rec.generation - 2]
    if not 0 <= k < len(prev.children):
        return False
    child = prev.children[k]
    return child.name != rec.parent1.name and (child.head != rec.parent1.head or not sexes.same_villager_sex(
        (child.name, rec.parent1.name), child.sex, rec.parent1.sex, sex_changed))


def _tree_seat(save: vf1_save.VF1Save, v: vf1_save.Villager, sex_changed=frozenset()):
    """(seat words, (parent1, parent2) names from the save's Family Tree or None, whether they married into the
    family)."""
    rec = save.current_family
    if rec is None:
        return "", None, False
    if save.villager_for(rec.parent1) is v and not _spouse_in_heirs_seat(save, sex_changed):
        if rec.generation > 1 and rec.parent1.parent_child_index >= 0:
            prev = save.family_records[rec.generation - 2]
            k = rec.parent1.parent_child_index
            if k < len(prev.children):
                return (T("mechanics_family.seat.heir", "the head of the family, generation {generation} (the heir)",
                          generation=rec.generation), (prev.parent1.name, prev.parent2.name), False)
        if rec.generation == 1:
            return T("mechanics_family.seat.founder", "the head of the family, generation {generation} (the founder)",
                     generation=rec.generation), None, False
        return T("mechanics_family.seat.head", "the head of the family, generation {generation}",
                 generation=rec.generation), None, False
    if v in (save.villager_for(rec.parent1), save.villager_for(rec.parent2)):
        return T("mechanics_family.seat.married_in", "married into the family, generation {generation}",
                 generation=rec.generation), None, True
    for child in rec.children:
        if save.villager_for(child) is v:
            return (T("mechanics_family.seat.child", "a child of generation {generation}", generation=rec.generation),
                    (rec.parent1.name, rec.parent2.name), False)
    return "", None, False


def _parents_line(save, v, tree, married_in: bool = False) -> str:
    own = (v.parent1_name, v.parent2_name)
    if tree is not None:
        text = T("mechanics_family.parents_tree", "Parents: {first} and {second} (the save's Family Tree).",
                 first=tree[0], second=tree[1])
        if own != tree and any(own):
            if own[0] == FATHER_STAND_IN:
                text += T("mechanics_family.own_record_joey", " Their own record keeps \"{first}\" and \"{second}\": "
                          "\"{joey}\" is the name the game writes for the father when a try for a baby works.",
                          first=own[0], second=own[1], joey=FATHER_STAND_IN)
            else:
                text += T("mechanics_family.own_record", " Their own record keeps \"{first}\" and \"{second}\".",
                          first=own[0], second=own[1])
        return text
    if not any(own):
        if married_in:
            return T("mechanics_family.parents_married_in", "Parents: none: married into the family; the save keeps no "
                     "parents for them.")
        return T("mechanics_family.parents_none", "Parents: none in the save (a founder, an adopted child, or one the "
                 "game made without parents).")
    text = T("mechanics_family.parents_own", "Parents: their own record keeps \"{first}\" and \"{second}\"; the "
             "save's Family Tree does not list them.", first=own[0], second=own[1])
    if own[0] == FATHER_STAND_IN:
        text += T("mechanics_family.joey", " \"{joey}\" is the name the game writes for the father when a try for a "
                  "baby works.", joey=FATHER_STAND_IN)
    return text


def _other_parent(save, v):
    """The current generation's other parent when ``v`` is one of the two and that one died, else None."""
    rec = save.current_family
    if rec is None:
        return None
    for mine, theirs in ((rec.parent1, rec.parent2), (rec.parent2, rec.parent1)):
        if save.villager_for(mine) is v and theirs.used:
            them = save.villager_for(theirs)
            if theirs.slot == -1 or (them is not None and them.dead):
                return theirs
    return None


def _children_line(save, v) -> str | None:
    rec = save.current_family
    if rec is None or v not in [save.villager_for(rec.parent1), save.villager_for(rec.parent2)]:
        return None
    words = []
    for child in rec.children:
        kid = save.villager_for(child)
        unborn = 0 <= child.slot < vf1_save.VILLAGER_SLOTS and child.slot in save.pending_babies
        state = (T("mechanics_family.child.unborn", "on the way, not born yet") if unborn else
                 T("mechanics_family.child.died", "died") if child.slot == -1     # ReportDeath: a recorded death
                 else T("mechanics_family.child.not_in_house", "not in the house") if kid is None or not kid.present
                 else T("mechanics_family.child.died", "died") if kid.dead
                 else T("mechanics_family.child.left_home", "left home") if kid.left_home
                 else T("mechanics_family.child.at_home", "at home"))
        words.append(T("mechanics_family.child", "{name} ({state})", name=child.name, state=state))
    named = {c.name for c in rec.children}
    more = [k.name for k in save.household() if k.name not in named and k is not v
            and v.name in (k.parent1_name, k.parent2_name) and not k.dead]
    children = ", ".join(words) if words else T("mechanics_family.none", "none")
    if more:
        return T("mechanics_family.children_more", "Children in the save's Family Tree: {children}; more in the house "
                 "that name them as a parent: {more}.", children=children, more=", ".join(more))
    return T("mechanics_family.children", "Children in the save's Family Tree: {children}.", children=children)


def _career_line(v) -> str:
    if v.career == -1:
        return T("mechanics_family.career_none", "Career: none; no salary.")
    if not 0 <= v.career < len(gm.CAREER_LIST) or not 0 <= v.career_level < len(gm.LEVELS):
        return T("mechanics_family.career_unknown", "Career: number {career} at level {level}, not one of the game's 108 "
                 "careers and 8 levels.", career=v.career, level=v.career_level)
    career = gm.CAREER_LIST[v.career]            # its name and the level's are the game's own words
    level = gm.LEVELS[v.career_level]
    table = career.salaries[v.career_level]
    top = v.career_level == len(gm.LEVELS) - 1
    room = T(ROOMS[career.room]) if career.room in ROOMS else ""
    values = dict(career=career.name, room_number=career.room, room=room, level=level, number=v.career_level + 1,
                  progress=f"{v.skills_8:,}", promotion=f"{PROMOTION:,}", salary=f"{v.salary:,}",
                  hourly=f"{v.salary / 4:,.2f}", table=f"{table:,}")
    if top:
        text = T("mechanics_family.career_top", "Career: {career} (career room {room_number}, {room}), {level} (level "
                 "{number} of 8); progress {progress} of {promotion} (top level, no further promotion); salary "
                 "${salary}: ${hourly} per hour of game time (1 hour real time on Normal)", **values)
    else:
        text = T("mechanics_family.career", "Career: {career} (career room {room_number}, {room}), {level} (level "
                 "{number} of 8); progress {progress} of {promotion} (the Details screen's Progress bar); salary "
                 "${salary}: ${hourly} per hour of game time (1 hour real time on Normal)", **values)
    if v.salary != table:
        text += T("mechanics_family.career_table", ". The game's own table pays a {level} {career} ${table}: the save "
                  "holds ${salary}, and the save's value is the one paid", **values)
    return text + "."


def _pregnancy_line(save, v) -> str | None:
    if not v.pregnant:
        return None
    babies = {1: W("mechanics_family.one_baby", "1 baby"), 2: W("mechanics_family.twins", "twins"),
              3: W("mechanics_family.triplets", "triplets")}.get(v.babies_carried)
    babies = T(babies) if babies is not None else T("mechanics_family.babies", "{count} babies",
                                                     count=v.babies_carried)
    due = v.pregnant_since + PREGNANCY_UNITS
    left = max(0, due - v.age_processed)
    spouse = save.spouse_of(v.slot)
    father = (T("mechanics_family.father_spouse", "the father's looks are {name}'s", name=spouse.name)
              if spouse is not None and (v.pending_father_head, v.pending_father_body) == (spouse.head, spouse.body)
              else T("mechanics_family.father_looks", "the father's looks: head {head}, body {body}",
                     head=v.pending_father_head, body=v.pending_father_body))
    name = (T("mechanics_family.father_joey", " (the save keeps the father's name as \"{name}\", the name the game "
              "writes for the father when a try for a baby works)", name=v.pending_father_name)
            if v.pending_father_name == FATHER_STAND_IN else
            T("mechanics_family.father_name", " (the save keeps the father's name as \"{name}\")",
              name=v.pending_father_name))
    return T("mechanics_family.pregnant", "Pregnant with {babies}, conceived at the mother's age unit {since}: born "
             "at her age unit {due}, {left} to go ({age_time}); {father}{name}.", babies=babies,
             since=f"{v.pregnant_since:,}", due=f"{due:,}", left=_age_units(left), age_time=gm.units_text(left),
             father=father, name=name)


LOG = W("mechanics_family.log", "the Family History log")


def _is(e, label: str | None, v: vf1_save.Villager) -> bool:
    """Whether record ``e`` names ``v`` (by name, sex, head and body): its own Name/Sex/Head/Body lines (``label``
    None) or the person under ``label`` with their lines one step in."""
    if label is None:
        name, sex, head, body = e.get("Name"), e.get("Sex"), e.get("Head"), e.get("Body")
    else:
        sub = e.sub(label)
        name, sex, head, body = e.get(label), sub.get("Sex"), sub.get("Head"), sub.get("Body")
    return (name == v.name and sex == {0: "Male", 1: "Female"}.get(v.sex)
            and (head or "").strip() == str(v.head) and (body or "").strip() == str(v.body))


def _one_record(log, kind: str, label: str | None, v: vf1_save.Villager):
    """The one ``kind`` record of the family that names ``v``; None when none or more than one (never a guess)."""
    hits = [e for e in log.entries if e.kind == kind and _is(e, label, v)]
    return hits[0] if len(hits) == 1 else None


def log_lines(log, v: vf1_save.Villager) -> list[str]:
    """What the slot's Family History log (vf1_family_history.read: the family in the save, after any Evict Family)
    says of ``v`` that the save does not keep: how they were born (the mother, the father the game named, twins or
    triplets), how they joined or left home, every earlier spouse and divorce, and the cause and age of a death. Only
    the records that name them by name, sex, head and body; nothing is guessed."""
    if log is None:
        return []
    out: list[str] = []
    birth = _one_record(log, "Birth", "Child", v)
    if birth is not None:
        father = birth.get("Father")
        father = (T("mechanics_family.no_father", "the game kept no father it could name")
                  if father in (None, "", "(unknown)") else T("mechanics_family.father", "father {name}", name=father))
        born_as = (f"; {birth.get('Born as').lower()}" if birth.get("Born as") not in (None, "", "Single birth")
                   else "")
        out.append(T("mechanics_family.born", "Born ({log}, Birth {number}): mother {mother}, {father}{born_as}.",
                     log=T(LOG), number=birth.number,
                     mother=birth.get("Mother") or T("mechanics_family.not_named", "(not named)"), father=father,
                     born_as=born_as))
    arrived = _one_record(log, "Arrived", None, v)
    if arrived is not None and arrived.get("How"):
        if arrived.get("Age at arrival"):
            out.append(T("mechanics_family.joined_at", "Joined the family ({log}, Arrived {number}): {how}, at {age}.",
                         log=T(LOG), number=arrived.number, how=arrived.get("How"), age=arrived.get("Age at arrival")))
        else:
            out.append(T("mechanics_family.joined", "Joined the family ({log}, Arrived {number}): {how}.", log=T(LOG),
                         number=arrived.number, how=arrived.get("How")))
    left = _one_record(log, "Left Home", None, v)
    if left is not None and left.get("What happened"):
        what = left.get("What happened")
        out.append(T("mechanics_family.left_home", "Left home ({log}, Left Home {number}): {what}", log=T(LOG),
                     number=left.number, what=what) + ("" if what.endswith((".", "!", "?")) else "."))
    marriages = [e for e in log.entries if e.kind == "Marriage" and _is(e, "Family member", v)]
    if marriages:
        said = [T("mechanics_family.marriage", "{name} (Marriage {number}", name=e.get("Married"), number=e.number)
                + (T("mechanics_family.marriage_generation", ", generation {generation}",
                     generation=e.get("Generation")) if e.get("Generation") else "")
                + (T("mechanics_family.earlier_spouse", "; earlier spouse {name}", name=e.get("Earlier spouse"))
                   if e.get("Earlier spouse") else "") + ")"
                for e in marriages]
        what = said[0]
        for more in said[1:]:
            what = T("mechanics_family.then", "{before}; then {after}", before=what, after=more)
        out.append(T("mechanics_family.marriages", "Marriages ({log}): {marriages}.", log=T(LOG), marriages=what))
    divorces = [e for e in log.entries if e.kind == "Divorce" and _is(e, "Family member", v)]
    if divorces:
        out.append(T("mechanics_family.divorced", "Divorced ({log}): {divorces}.", log=T(LOG), divorces=", ".join(
            T("mechanics_family.divorce", "{name} (Divorce {number})", name=e.get("Divorced"), number=e.number)
            for e in divorces)))
    if v.dead:
        death = _one_record(log, "Death", None, v)
        if death is not None:
            parts = (T("mechanics_family.cause", "cause {cause}", cause=death.get("Cause of death"))
                     if death.get("Cause of death") else "",
                     T("mechanics_family.at_age", "at {age}", age=death.get("Age at death"))
                     if death.get("Age at death") else "",
                     T("mechanics_family.family_role", "family role {role}", role=death.get("Family role"))
                     if death.get("Family role") else "")
            out.append(T("mechanics_family.death", "Death ({log}, Death {number}): {what} (the game's own words, written "
                         "when it happened).", log=T(LOG), number=death.number,
                         what=", ".join(part for part in parts if part)))
    return out


def oldest_at_death(log) -> str | None:
    """The longevity line: how many Death records the family's log holds and who was oldest at death (every one of
    that age), with their causes; None when no Death record gives an age."""
    if log is None:
        return None
    deaths = [e for e in log.entries if e.kind == "Death"]
    aged = [(int(e.get("Age at death")), e) for e in deaths if (e.get("Age at death") or "").isdigit()]
    if not aged:
        return None
    top = max(a for a, _e in aged)
    who = [e for a, e in aged if a == top]
    return T("mechanics_family.oldest", "The Family History log holds {number} {count: one=Death record | other=Death "
             "records}; the oldest at death: {who}, at {age}.", number=f"{len(deaths):,}", count=len(deaths),
             who=", ".join(f"{e.get('Name')}" + (f" ({e.get('Cause of death')})" if e.get("Cause of death") else "")
                           for e in who), age=_years(top))


def _person(save, short: vf1_save.Villager, v: vf1_save.Villager, log=None, own=None,
            sex_changed=frozenset()) -> list[gm.Fact]:
    out: list[gm.Fact] = []

    def mine(kind: int) -> dict[int, str]:
        return {word: text for (k, word), text in (own or {}).get(v.slot, {}).items() if k == kind}

    def add(text: str, label: str = C, sub: bool = True, due: tuple[float, ...] = ()) -> None:
        out.append(gm.Fact(GROUP, text, label, sub, due))

    # Live countdowns only for someone at home: one who left home never updates again (see Leaving home).
    counting = not v.left_home
    raw = v.raw
    sex = (T("mechanics_family.male", "Male") if v.sex == 0 else T("mechanics_family.female", "Female") if v.sex == 1
           else T("mechanics_family.sex_value", "sex value {value}", value=v.sex))
    if v.dead:
        add(T("mechanics_family.dead", "{name}: {sex}, died at {age}; health {health}. The body is still in the house "
              "(it is removed 240 age units after their last update; see Old age and death).", name=v.name, sex=sex,
              age=ages(v.age_units, alive=False), health=v.health), C, False)
        # The cause is stored as the caller gives it (SetHealth 0x48F820); only 2 is proved (the old-age roll passes
        # it, 0x48C068). The other words follow the order of the strings 0x507..0x50C: the save reader marks that
        # map UNCONFIRMED (vf1_save.DEATH_CAUSES_UNCONFIRMED), and so is this line.
        # the cause words are the game's own (vf1_save)
        causes = vf1_save.DEATH_CAUSES_UNCONFIRMED
        cause = (causes[v.death_cause] if v.death_cause in causes else
                 T("mechanics_family.cause", "cause {cause}", cause=v.death_cause))
        if v.death_cause == 2:
            add(T("mechanics_family.cause_kept", "The cause the save keeps: {number}, {cause} (the old-age roll's own "
                  "cause).", number=v.death_cause, cause=cause), C)
        else:
            add(T("mechanics_family.cause_probably", "The cause the save keeps: {number}, probably {cause} (the order of "
                  "the game's cause words; the code that turns a cause into its word was not found).",
                  number=v.death_cause, cause=cause), U)
        for line in log_lines(log, v):
            add(line)
        return out
    sick = sick_words(save, v)
    symptoms = any(raw[SYMPTOMS + k] for k in range(7))         # the game's sick test: a symptom, not an infection
    values = dict(name=v.name, sex=sex, age=ages(v.age_units), health=v.health)
    add(T("mechanics_family.head_sick", "{name}: {sex}, {age}; health {health} of 100, sick.", **values) if symptoms
        else T("mechanics_family.head", "{name}: {sex}, {age}; health {health} of 100.", **values), C, False)
    seat, tree, married_in = _tree_seat(save, v, sex_changed)
    where = (T("mechanics_family.left_home_stage", "Left home: they stay in the save but never age or update again "
               "(see Leaving home); {stage}.", stage=stage(v.age_units)) if v.left_home else
             T("mechanics_family.at_home_stage", "At home; {stage}.", stage=stage(v.age_units)))
    add(where + (T("mechanics_family.seat", " In the save's Family Tree: {seat}.", seat=seat) if seat else ""))
    if short.name != v.name:
        add(T("mechanics_family.whole_name", "Whole name: {name}; the save keeps the short form \"{short}\" and the "
              "patcher's Names file the whole name (Virtual Families 1 Patcher Data\\Names).", name=v.name,
              short=short.name))
    if sick:
        add(T("mechanics_family.sick", "{sick}. See Sickness for what each does.", sick=sick[0].upper() + sick[1:]),
            due=symptom_dues(save, v) if counting else ())
    else:
        add(T("mechanics_family.not_sick", "Not sick: no symptom and no infection."))
    hunger = _i32(raw, HUNGER)
    add(T("mechanics_family.details", "Details screen: Happiness {happiness}, Health {health}, Fed {fed} (100 less the "
          "hunger, {hunger}), Energy {energy} (the game keeps happiness, hunger and energy 1 to 100, health 0 to "
          "100).", happiness=_i32(raw, HAPPINESS), health=v.health, fed=100 - hunger, hunger=hunger,
          energy=_i32(raw, ENERGY)))
    add(T("mechanics_family.hidden", "Hidden: happiness trend {trend} (-500 to 500; see Needs and upkeep for how it "
          "moves happiness), dirtiness {dirtiness}, bathroom need {need} (at 90 or more it drops to 25 to 49).",
          trend=f"{_i32(raw, TREND):+,}", dirtiness=_i32(raw, DIRTINESS), need=_i32(raw, POO)))
    groups, counted = food_groups(save, v)
    live = sum(1 for k, flag, _end, on in _group_slots(save, v) if k < 4 and flag and on)
    extra = counted - live
    values = dict(groups=", ".join(groups) or T("mechanics_family.none", "none"), count=counted, live=live)
    if extra > 0 and live:
        text = T("mechanics_family.food_groups_extra", "Food groups when the family was saved (each lasts 24 hours of "
                 "real time; your PC's clock): {groups}. The game's count is {count}: {live} for the groups above and 1 "
                 "more, the extra one every family member without a career gets once they have had Grains (see Needs "
                 "and upkeep).", **values)
    elif extra > 0:
        text = T("mechanics_family.food_groups_only_extra", "Food groups when the family was saved (each lasts 24 hours "
                 "of real time; your PC's clock): {groups}. The game's count is {count} because every family member "
                 "without a career gets one extra once they have had Grains (see Needs and upkeep), even with no "
                 "group now.", **values)
    else:
        text = T("mechanics_family.food_groups", "Food groups when the family was saved (each lasts 24 hours of real "
                 "time; your PC's clock): {groups}. The game's count is {count}.", **values)
    add(text, due=food_group_dues(save, v) if counting else ())
    n = v.name_index
    if n % 6 == 0:
        add(T("mechanics_family.name_number_6", "Name number {number}, a multiple of 6: with no food at all in the "
              "house the 1-health loss each age unit is certain, not 76.05% (see Health).", number=n))
    elif n % 2:
        add(T("mechanics_family.name_number_odd", "Name number {number}, odd: with no food at all and health 20 or "
              "less, a 31.03% chance of +1 health each age unit (see Health).", number=n))
    add(_career_line(v))
    add(T("mechanics_family.likes", "Likes: {likes}. Dislikes: {dislikes}.", likes=like_text(v.likes, mine(1)),
          dislikes=like_text(v.dislikes, mine(2))))
    values = dict(value=v.wants_children, words=wants_kids(v.wants_children), fertility=v.fertility,
                  over=v.fertility - 85)
    add(T("mechanics_family.wants_kids_over", "Wants kids?: {value} (\"{words}\", as the game words it); fertility "
          "{fertility} of 100 ({over} over 85, added to the twins and triplets chances).", **values)
        if v.fertility > 85 else
        T("mechanics_family.wants_kids", "Wants kids?: {value} (\"{words}\", as the game words it); fertility "
          "{fertility} of 100.", **values))
    spouse = save.spouse_of(v.slot)
    other = _other_parent(save, v)
    if spouse is not None and not spouse.dead:
        add(T("mechanics_family.spouse", "Spouse: {name} (the save's Family Tree, generation {generation}).",
              name=spouse.name, generation=save.generation))
    elif other is not None:
        # A widowed spouse: the tree keeps the one who died (ReportDeath sets their slot to -1; a body still in the
        # house is a record with health 0).
        add(T("mechanics_family.spouse_died", "Spouse: {name} (died; the save's Family Tree, generation "
              "{generation}).", name=other.name, generation=save.generation))
    add(_parents_line(save, v, tree, married_in=married_in))
    kids = _children_line(save, v)
    if kids:
        add(kids)
    pregnancy = _pregnancy_line(save, v)
    if pregnancy:
        add(pregnancy)
    for line in log_lines(log, v):
        add(line)
    return out


def _num(x: float) -> str:
    """A food amount: whole, or to one decimal place when it has a part (22.5, not 22)."""
    return f"{x:,.1f}".removesuffix(".0")


def _per_hour(per_unit: float, speed: int) -> float:
    """Food an hour of real time at `speed`, for `per_unit` food an age unit."""
    return per_unit * 3600 / gm.unit_seconds(1, speed)


def food_estimates(save: vf1_save.VF1Save, home: list[vf1_save.Villager], unborn: int) -> list[gm.Fact]:
    """The food needed lines: everyone at home and every baby on the way, counted as if all of them eat (the owner,
    2026-12-04: "the food needed to sustain the village should be calculated as if all the villagers ate food"),
    from the game's own eating rules (HUNGER_RISE ..).  Babies on the way are not in the house yet, so the game
    does not feed them until they are born; the plan counts them all the same."""
    out: list[gm.Fact] = []
    add = lambda text, sub=True: out.append(gm.Fact(GROUP, text, C, sub))  # noqa: E731
    eaters = len(home) + unborn
    member_unit = HUNGER_RISE / HUNGER_EVERY            # hunger gained = hunger eaten = food eaten, an age unit
    hour = {s: _per_hour(eaters * member_unit, s) for s in (gm.NORMAL, gm.SLOW, gm.FAST)}
    # Anyone above 50 hunger eats a meal every age unit until they are back at 50 or less: the food owed now.
    owed = sum(-(-(h - HUNGRY) // MEAL) * MEAL for h in (_i32(v.raw, HUNGER) for v in home) if h > HUNGRY)
    stay = LOW_FOOD + 1
    add(T("mechanics_family.food.estimates", "Food estimates (worked out from the game's eating rules, not figures the "
          "game shows), on Normal speed, the speed the game saves, with Slow and Fast beside it:"), sub=False)
    values = dict(eaters=f"{eaters:,}", home=f"{len(home):,}", unborn=f"{unborn:,}")
    add(T("mechanics_family.food.family_unborn", "Family for food: {eaters}, everyone at home ({home}) and the babies on "
          "the way ({unborn}), counted as if all of them eat. The game feeds every family member at home and alive, "
          "babies and children included (see Needs and upkeep); a baby on the way eats once it is born.", **values)
        if unborn else
        T("mechanics_family.food.family", "Family for food: {eaters}, everyone at home ({home}), counted as if all of "
          "them eat. The game feeds every family member at home and alive, babies and children included (see Needs "
          "and upkeep).", **values))
    add(T("mechanics_family.food.eating", "Eating: hunger rises by {rise} every {every} age units and a hungry family "
          "member (hunger over {hungry}) eats {meal} food for {meal} hunger, so each one eats {unit} food an age unit, "
          "{member_hour} an hour of real time on Normal. The family eats about {normal} an hour of real time on "
          "Normal, {slow} on Slow and {fast} on Fast.", rise=HUNGER_RISE, every=HUNGER_EVERY, hungry=HUNGRY,
          meal=MEAL, unit=f"{member_unit:g}", member_hour=f"{_per_hour(member_unit, gm.NORMAL):g}",
          normal=_num(hour[gm.NORMAL]), slow=_num(hour[gm.SLOW]), fast=_num(hour[gm.FAST])))
    if owed:
        add(T("mechanics_family.food.hunger_now", "Hunger now: the family members above {hungry} hunger eat about "
              "{owed} food first, {meal} at a meal, to come back down to {hungry}.", hungry=HUNGRY, owed=f"{owed:,}",
              meal=MEAL))
    for hours in FOOD_HOURS:
        need = {s: hour[s] * hours + owed + stay for s in hour}
        n = need[gm.NORMAL]
        held = (T("mechanics_family.food.enough", "enough") if save.food >= n else
                T("mechanics_family.food.short", "short by {amount}", amount=_num(n - save.food)))
        values = dict(hours=hours, need=_num(n), food=f"{save.food:,}", held=held, slow=_num(need[gm.SLOW]),
                      fast=_num(need[gm.FAST]), owed=f"{owed:,}", low=LOW_FOOD)
        if owed:
            add(T("mechanics_family.food.needed_owed", "Food needed over {hours} hours of real time on Normal, so that no "
                  "meal is missed: about {need}; the house holds {food} ({held}). On Slow about {slow}, on Fast about "
                  "{fast}. That is the eating, the {owed} owed now and staying above {low} food: with {low} or less a "
                  "meal is missed half the time, and a missed meal is a 30% chance of losing 1 health.", **values))
        else:
            add(T("mechanics_family.food.needed", "Food needed over {hours} hours of real time on Normal, so that no meal "
                  "is missed: about {need}; the house holds {food} ({held}). On Slow about {slow}, on Fast about {fast}. "
                  "That is the eating and staying above {low} food: with {low} or less a meal is missed half the time, "
                  "and a missed meal is a 30% chance of losing 1 health.", **values))
    waste_unit = eaters * member_unit / MEAL * WASTE_CHANCE * MEAL     # at most one chance at each meal
    add(T("mechanics_family.food.waste", "Waste, not counted above: while the house holds {from_food} food or more, a "
          "hungry family member's meal has a {chance} chance of using {meal} more food, up to about {amount} more an "
          "hour of real time on Normal for this family.", from_food=f"{WASTE_FROM:,}", chance=f"{WASTE_CHANCE:.2%}",
          meal=MEAL, amount=_num(_per_hour(waste_unit, gm.NORMAL))))
    add(T("mechanics_family.food.not_counted", "Also not counted: the patcher's Food Club (500 food each game day, 24 "
          "hours of game time, and its top-up before a meal) and its 0.1-10x Food Eaten slider (each meal takes that "
          "many times the food)."))
    return out


def facts_for(save: vf1_save.VF1Save, short: vf1_save.VF1Save, log=None, own=None,
              sex_changed=frozenset()) -> list[gm.Fact]:
    """The group for one save (`short` is the same save read without the Names file, for the short forms; `log` the
    slot's Family History log as vf1_family_history.read gives it, or None; `own` the player's own likes and dislikes as
    vf1_looks_files.custom_likes gives them; `sex_changed` the names whose sex changed, vf1_sex_changes)."""
    out: list[gm.Fact] = []
    people = [(short.villagers[v.slot], v) for v in save.household()]
    home = [p for p in people if not p[1].dead and not p[1].left_home]
    left = [p for p in people if not p[1].dead and p[1].left_home]
    dead = [p for p in people if p[1].dead]
    saved = when(save, save.time.saved_at)
    values = dict(family=save.family_name or T("mechanics_family.no_name", "(no name)"), generation=save.generation,
                  saved=saved, home=len(home), left=len(left), dead=len(dead))
    out.append(gm.Fact(GROUP, T("mechanics_family.summary_dead", "{family}, generation {generation}, saved {saved} "
                                "(your PC's clock): {home} at home, {left} left home, {dead} died with the body still "
                                "in the house. Every value below is read from the save as it was written; the game "
                                "moves them on from there. Ages count in age units (20 make a year; 1 age unit is 10 "
                                "minutes of game time, 10 minutes real time on Normal); the times are real time.",
                                **values) if dead else
                       T("mechanics_family.summary", "{family}, generation {generation}, saved {saved} (your PC's "
                         "clock): {home} at home, {left} left home. Every value below is read from the save as it "
                         "was written; the game moves them on from there. Ages count in age units (20 make a year; 1 "
                         "age unit is 10 minutes of game time, 10 minutes real time on Normal); the times are real "
                         "time.", **values), C))
    if log is not None:
        out.append(gm.Fact(GROUP, T("mechanics_family.log_note", "The slot's Family History log (the Family History Log "
                                    "patch) adds what the save does not keep: how each family member was born, joined "
                                    "or left, earlier spouses and divorces, and causes of death, in the game's own "
                                    "words; only records that name the family member by name, sex, head and body are "
                                    "used."), C))
        oldest = oldest_at_death(log)
        if oldest:
            out.append(gm.Fact(GROUP, oldest, C, True))
    unborn = [s for s in save.pending_babies if 0 <= s < vf1_save.VILLAGER_SLOTS]
    out += food_estimates(save, [p[1] for p in home], len(unborn))
    for title, group in (("At home", home), ("Left home", left), ("Died", dead)):
        if not group:
            continue
        for short_v, v in sorted(group, key=lambda p: (-p[1].age_units, p[1].slot)):
            out += _person(save, short_v, v, log, own, sex_changed)
    if unborn:
        out.append(gm.Fact(GROUP, T("mechanics_family.unborn", "Babies on the way: {count}, kept hidden in the house "
                                    "until they are born (see Pregnancy and babies).", count=len(unborn)), C))
    return out


def facts(path) -> list[gm.Fact]:
    """The Family members group for the save file `path` (one line saying why, when it cannot be read)."""
    try:
        data = Path(path).read_bytes()
        short = vf1_save.parse_save(data)
        save = vf1_save.read_save(path)
    except (OSError, ValueError, struct.error) as exc:
        return [gm.Fact(GROUP, T("mechanics_family.not_read", "This save could not be read: {error}.", error=exc), C)]
    return facts_for(save, short, family_log(path), own_likes(path, data), sex_changed(path))


def _slot_of(path) -> int | None:
    """N (1..5) of a save file Virtual Families<N>.ldw."""
    import re
    m = re.fullmatch(rf"{re.escape(vf1_save.SAVE_PREFIX)}([1-5])\.ldw", Path(path).name, re.IGNORECASE)
    return int(m.group(1)) if m else None


def sex_changed(path) -> set[str]:
    """The names whose sex changed (Change Sex and Gender Presentation) in the slot whose save is `path`."""
    import vf1_family_history
    slot = _slot_of(path)
    return vf1_family_history.sex_changed_names(Path(path).parent, slot) if slot else set()


def own_likes(path, data: bytes) -> dict:
    """The player's own likes and dislikes (Custom Stuff) kept beside the save `path`."""
    import vf1_looks_files
    slot = _slot_of(path)
    return vf1_looks_files.custom_likes(Path(path).parent, slot, data) if slot else {}


def family_log(path):
    """The Family History log of the slot whose save is `path` (Virtual Families<N>.ldw, N 1..5), or None."""
    import vf1_family_history
    slot = _slot_of(path)
    if slot is None:
        return None
    try:
        return vf1_family_history.read(Path(path).parent, slot)
    except (OSError, ValueError):
        return None
