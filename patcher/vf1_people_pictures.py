"""Picture Studio's renderer: Virtual Families 1's family members (and the outfits in the store and the
tool tray) drawn exactly as the game draws them, from the game's own pictures, read at run time from the
chosen game folder.  Nothing here writes a file; vf1_picture_maker.py is the window.

Where every rule comes from (the vanilla Virtual Families.exe 1.01.00; tests/test_picture_maker.py runs
these functions in Unicorn and compares every draw and pixel):

* The pictures (theGraphicsManager's image table 0x4F2D00, 0x30 bytes an entry: id, file, columns, rows,
  files across): heads 0x9C female / 0xA0 male, 24 x 50 cells over two files ("..._heads00.png" columns
  0-11, "..._heads10.png" columns 12-23: ldwImageGrid::GetCellRect 0x40AD40 picks the file by column);
  bodies 0x9D / 0xA1 (32 x 50), actions 0x9E / 0xA2 (15 x 50), sitting 0x9F / 0xA3 (9 x 50), the big
  portrait bodies 0x05 (highrez_bodies_final2.png, 2 x 50: male, female) and heads 0x04 (bigheads00/10,
  12 x 50: three expressions male, three female, the 10 file the older look), the shadow 0xA4
  (peep_shadow1.png), what is carried 0x68 (carrying.png, 13 x 6) and 0x77 (collectables_small.png,
  6 x 12).  A cell is the file's width / columns by height / rows (0x40AE68).
* Where each part goes: Assets\\animpts.dat (loaded at 0x450F99: 4 + 0x2D084 bytes into the animation
  table 0x570408 + 0x76F0, 4 + 0x5EB0 bytes into + 0x34774).  Body table: 57 poses x 0xCA4 bytes, each a
  count and four 0x328-byte blocks (block 0 male, 2 female): picture, column, then per body row the neck
  point (+8) and the foot point (+0x198).  Head table: 30 blocks (gender x 15 + head turn): picture,
  column, per head row the head's point (+0x198).  After loading, 0x45102A..0x451174 overwrite every
  block's picture and column (POSE_SHEETS, HEAD_SHEETS below).
* The family member in the house (CVillagerManager 0x48B4D0): the shadow (0x48B6CA..0x48B730), what is
  carried behind (0x48A100, direction 0 / 3 / 4), the body (0x48B8AD..0x48B908), the head
  (0x48B936..0x48B96E), what is carried in front.  Under 14 (280 age units) the body is drawn at
  age / 700 + 0.5 (0x4868F0) and the head at (age / 14 + 80) / 100 (0x48B5FF); from 45 (900) the head
  column moves 12 on, into the ..._heads10.png file (0x48B5AE).  A ghost (+0x13540) is drawn at
  0.75 x (1 - t / 30) alpha and without a shadow (0x48B510).
* What is carried (0x48A100, the number at +0x1358C): carrying.png's cell n for 0-77 at (x - 10, y - 10),
  collectables_small.png's cell n - 78 from 78 at (x, y); 3 is never drawn so (the babies on the way are).  The
  animation playing (+0x13588) lowers it, and the babies, by 10 (animations 2, 9, 17, 18) or 20 (23), and
  animation 6 has no shadow (0x48B694).  carried_things() lists all 150 pictures with the actions that carry each
  (read from the exe) and why the 15 the game never shows are never shown.
* The portrait of the Adoption, Dating and family member screens (0x486B60): the big body (pose 56) and
  a big head, expression 12 + n % 3 (0x486C9C), the older look 6 columns on from 45 (0x486CD2).
* An outfit in the store or the tool tray (0x496A10): the actions sheet's column 14 (standing, facing
  you) at the outfit's picture row, centred.
* The random event picture and the house screen's picture of the selected family member (0x486D20, event_plan) and
  the family tree (0x439040 through 0x439790 / 0x439930, tree_plan, cut to the frame's rounded window as the clip
  0x407F00 cuts a draw): tests/test_picture_maker.py runs them in Unicorn too.
* A skin tone (Skin Tones, vf1skin.dll): each toned cell cut from vf1_skin_art.toned_band's copy of its row of cells.
"""

from __future__ import annotations

import functools
import hashlib
import math
import struct
from dataclasses import dataclass
from pathlib import Path

import vf1_picture_image as pi
import vf1_save
import vf1_save_layout as layout
import vf1_skin_art as skin
import vf1_skin_tones as tones
from vf1_window_text import E, T, W

GAME_TITLE = "Virtual Families"
PATCHER_FOLDER = "Virtual Families 1 Patcher Files"
ORIGINALS = Path(PATCHER_FOLDER) / "Original Files"
ANIMPTS = Path("Assets") / "animpts.dat"
PAYLOAD = Path(__file__).resolve().parent / "payload"
# The patcher's own pictures for people's things (manifest.json): what is carried.
PATCHER_ART = {               # (patch id, its name (the patch's own line, shown with T), the patcher's picture)
    "carrying.png": ("CustomMapImages", W("setting.CustomMapImages.label", "Custom Map/Game Images"),
                     Path("CustomImages") / "carrying.png"),
    "collectables_small.png": ("GlowingCollectables", W("setting.GlowingCollectables.label", "Glowing Collectables"),
                               Path("GlowingCollectables") / "collectables_small.png"),
}

AGE_UNITS_PER_YEAR = vf1_save.AGE_UNITS_PER_YEAR
CHILD_UNTIL = 280            # 0x4868F7 / 0x48B5F4: drawn smaller below this age (14 years)
OLD_FROM = 900               # 0x48B5AE / 0x486CD2: the older head pictures from this age (45 years)

# image id: (file stem or name, columns, rows, files across); one file when files across is 1.
IMAGES = {
    0x9C: ("female_heads", 24, 50, 2), 0xA0: ("male_heads", 24, 50, 2),
    0x9D: ("female_bodies00.png", 32, 50, 1), 0xA1: ("male_bodies00.png", 32, 50, 1),
    0x9E: ("female_actions00.png", 15, 50, 1), 0xA2: ("male_actions00.png", 15, 50, 1),
    0x9F: ("female_sit00.png", 9, 50, 1), 0xA3: ("male_sit00.png", 9, 50, 1),
    0x04: ("bigheads", 12, 50, 2), 0x05: ("highrez_bodies_final2.png", 2, 50, 1),
    0xA4: ("peep_shadow1.png", 1, 1, 1), 0x68: ("carrying.png", 13, 6, 1),
    0x77: ("collectables_small.png", 6, 12, 1),
}
SHADOW, CARRYING, COLLECTABLES = 0xA4, 0x68, 0x77
CARRYING_CELLS, COLLECTABLE_CELLS = 78, 72
BUNDLE = 3                   # 0x48A159: a baby on the way is carrying.png's cell 3, one per baby


def image_files(image: int) -> list[str]:
    stem, _cols, _rows, files = IMAGES[image]
    return [stem] if files == 1 else [f"{stem}{k}0.png" for k in range(files)]


def required_files() -> list[str]:
    return sorted({name for image in IMAGES for name in image_files(image)})


# ------------------------------------------------------------------ poses
POSES = 57                   # 0..31 walking (eight steps in four directions), 32..46 actions, 47..55 sitting, 56 portrait
PORTRAIT_POSE = 56
STANDING_POSE = 46           # actions column 14: standing, facing you (the store's outfit picture, 0x496AF0)
FRONT_HEAD = 5               # head column 5 looks straight out
LOWERED_POSES = (48, 54)     # 0x48B578: drawn 20 pixels lower
HEAD_TURNS = 12
EXPRESSIONS = 3

# The animations (CVillager 0x485D50 keeps the id at +0x13588 and takes the pose and direction from the table
# 0x4FBE90 through 0x451690; an id outside 0..23 reads as 0): (pose, direction), -1 / -2 keep the family member's.
ANIMATIONS = ((2, -2), (32, 3), (48, 6), (36, 4), (-1, -1), (1, -2), (36, 4), (48, 6), (36, 4), (54, 1), (40, 0),
              (41, 1), (42, 2), (43, 3), (44, 6), (45, 4), (46, 6), (47, 0), (49, 3), (51, 0), (53, 3), (50, 0),
              (52, 3), (55, 2))
NO_ANIMATION = -1
NO_SHADOW_ANIMATION = 6                  # 0x48B694: no shadow while it plays
CARRY_LOWER = {2: 10, 9: 10, 17: 10, 18: 10, 23: 20}   # 0x48A105: what is carried (and the babies) drawn lower


def pose_sheet(pose: int, female: bool) -> tuple[int, int]:
    """(image, column) 0x45102A..0x451174 put in the pose's block."""
    if pose < 32:
        return (0x9D if female else 0xA1), pose
    if pose < 47:
        return (0x9E if female else 0xA2), pose - 32
    if pose < 56:
        return (0x9F if female else 0xA3), pose - 47
    if pose == PORTRAIT_POSE:
        return 0x05, 1 if female else 0
    raise pi.PictureError(T("people_pictures.no_pose", "There is no pose {number}.", number=pose))


def head_sheet(turn: int, female: bool) -> tuple[int, int]:
    """(image, column) of the head block gender x 15 + turn (0..11 the heads, 12..14 the big heads)."""
    if turn < 12:
        return (0x9C if female else 0xA0), turn
    if turn < 15:
        return 0x04, turn - 12 + (3 if female else 0)
    raise pi.PictureError(T("people_pictures.no_head_turn", "There is no head turn {number}.", number=turn))


@dataclass(frozen=True)
class Points:
    """Assets\\animpts.dat, as 0x450F99 loads it."""
    bodies: bytes        # 57 x 0xCA4 (table + 0x76F0)
    heads: bytes         # 30 x 0x328 (table + 0x34774)

    @classmethod
    def parse(cls, data: bytes) -> Points:
        try:
            n1 = struct.unpack_from("<I", data, 0)[0]
            if n1 != 0x2D084:
                raise ValueError
            bodies = data[4:4 + n1]
            n2 = struct.unpack_from("<I", data, 4 + n1)[0]
            if n2 != 0x5EB0:
                raise ValueError
            heads = data[8 + n1:8 + n1 + n2]
            if len(bodies) != n1 or len(heads) != n2:
                raise ValueError
        except (struct.error, ValueError):
            raise pi.PictureError(T("people_pictures.animpts_not_101", "The game's Assets\\animpts.dat is not the one "
                                    "Virtual Families 1.01 has.")) from None
        return cls(bytes(bodies), bytes(heads))

    def _point(self, table: bytes, at: int) -> tuple[int, int]:
        return struct.unpack_from("<ii", table, at)

    def body_points(self, pose: int, female: bool, row: int) -> tuple[tuple[int, int], tuple[int, int]]:
        """(neck, foot) of body row `row` in the pose's block (0x451430 / 0x4514A0)."""
        block = pose * 0xCA4 + 4 + (2 if female else 0) * 0x328
        return self._point(self.bodies, block + 8 + row * 8), self._point(self.bodies, block + 0x198 + row * 8)

    def head_point(self, turn: int, female: bool, row: int) -> tuple[int, int]:
        """The head's point (0x451540: block gender x 15 + turn, + 0x198 + row x 8)."""
        block = ((1 if female else 0) * 15 + turn) * 0x328
        return self._point(self.heads, block + 0x198 + row * 8)


def _round_half(value: int, scale: float) -> int:
    """trunc(value x scale + 0.5), as 0x451430 / 0x4514A0 / 0x451540 round a point (x87 doubles, ftol)."""
    return math.trunc(float(value) * scale + 0.5)


def body_scale(age: int) -> float:
    """CVillager 0x4868F0: age / 700 + 0.5 below 280, else 1 (a 32-bit float)."""
    return pi.f32(age / 700.0 + 0.5) if age < CHILD_UNTIL else 1.0


def head_scale(age: int) -> float:
    """0x48B5FF / 0x486BAF: (age / 14 + 80) / 100 below 280, else 1 (a 32-bit float)."""
    return pi.f32((age / 14.0 + 80.0) / 100.0) if age < CHILD_UNTIL else 1.0


# ------------------------------------------------------------------ life stages (the patcher's names)
STAGES = ((W("people_pictures.stage_baby", "Baby"), 0), (W("people_pictures.stage_toddler", "Toddler"), 1),
          (W("people_pictures.stage_child", "Child"), 4), (W("people_pictures.stage_teen", "Teen"), 13),
          (W("people_pictures.stage_adult", "Adult"), 18), (W("people_pictures.stage_elder", "Elder"), 45))


def stage_name(age_units: int) -> str:
    """The stage's name in English (a W line: shown with T)."""
    years = max(0, age_units) // AGE_UNITS_PER_YEAR
    name = STAGES[0][0]
    for label, start in STAGES:
        if years >= start:
            name = label
    return name


def age_choices(tr=T) -> list[tuple[int, str]]:
    """(age units, label) for Make your own: every year the game draws differently (each year under 14 is
    smaller), then one age for each look from 14 on.  tr=E: the labels in English (a file name)."""
    out = [(y * AGE_UNITS_PER_YEAR, tr("people_pictures.age_years", "{stage}, {count} {count: one=year | other=years}",
                                       stage=tr(stage_name(y * AGE_UNITS_PER_YEAR)), count=y))
           for y in range(14)]
    out += [(14 * AGE_UNITS_PER_YEAR, tr("people_pictures.age_teen", "Teen, 14-17 years (full size)")),
            (18 * AGE_UNITS_PER_YEAR, tr("people_pictures.age_adult", "Adult, 18-44 years")),
            (OLD_FROM, tr("people_pictures.age_elder", "Elder, 45 years and older (older head pictures)"))]
    return out


def pose_choices(tr=T) -> list[tuple[int, str]]:
    """(pose, label): the poses of the house view.  A walking step is the pose; its direction is a
    separate choice (the body column is step + 8 x direction, 0x48B5CE)."""
    out = [(STANDING_POSE, tr("people_pictures.pose_standing", "Standing, facing you (the store's outfit picture)"))]
    out += [(k, tr("people_pictures.pose_walking", "Walking, step {number}", number=k + 1)) for k in range(8)]
    out += [(32 + k, tr("people_pictures.pose_action", "Action pose {number}", number=k + 1)) for k in range(15)
            if 32 + k != STANDING_POSE]
    out += [(47 + k, tr("people_pictures.pose_sitting", "Sitting or lying pose {number}", number=k + 1))
            for k in range(9)]
    return out


# ------------------------------------------------------------------ the pictures


class Art:
    """The game's pictures from a game folder, read at run time (never copied, never shipped).

    look "game": the folder's Images as they are (the patched pictures if its patcher settings are on);
    "stock": the stock pictures (the patcher's backup in Original Files when a setting replaced one);
    "patched": the patcher's own pictures (payload) for what it replaces, else the folder's."""

    def __init__(self, folder: Path | None, look: str = "game", payload: Path | None = None) -> None:
        self.folder = Path(folder) if folder else None
        self.look = look
        self.payload = Path(payload) if payload is not None else PAYLOAD
        self._images: dict[str, pi.Image] = {}
        self._points: Points | None = None
        self._pieces: dict = {}
        self._masks: dict = {}
        self._bands: dict = {}

    def path(self, name: str) -> Path | None:
        if self.folder is None:
            return None
        if self.look == "patched" and name in PATCHER_ART:
            own = self.payload / PATCHER_ART[name][2]
            if own.is_file():
                return own
        if self.look == "stock":
            original = self.folder / ORIGINALS / "Images" / name
            if original.is_file():
                return original
        return self.folder / "Images" / name

    def patched_files(self) -> list[str]:
        """The people pictures this game folder has from the patcher (its Original Files keep the stock ones)."""
        if self.folder is None:
            return []
        return [name for name in PATCHER_ART if (self.folder / ORIGINALS / "Images" / name).is_file()]

    def image(self, name: str) -> pi.Image:
        key = f"{self.look}:{name.casefold()}"
        if key not in self._images:
            path = self.path(name)
            if path is None or not path.is_file():
                raise pi.PictureError(
                    T("people_pictures.picture_not_found_in", "The game picture Images\\{file} was not found in "
                      "{folder}.", file=name, folder=self.folder) if self.folder else
                    T("people_pictures.picture_not_found", "The game picture Images\\{file} was not found: pick the "
                      "game folder.", file=name))
            try:
                self._images[key] = pi.decode_png(path.read_bytes())
            except OSError as exc:
                raise pi.PictureError(T("people_pictures.picture_not_read", "Images\\{file} could not be read: {error}",
                                        file=name, error=exc)) from None
        return self._images[key]

    def size(self, name: str) -> tuple[int, int]:
        """(width, height) of a picture, from its PNG header (a plan needs no pixels)."""
        key = f"{self.look}:{name.casefold()}"
        if key in self._images:
            return self._images[key].width, self._images[key].height
        path = self.path(name)
        try:
            head = path.read_bytes()[:24] if path is not None else b""
        except OSError:
            head = b""
        if len(head) < 24 or not head.startswith(pi.PNG_MAGIC):
            self.image(name)                         # says what is wrong
        return struct.unpack(">II", head[16:24])

    def points(self) -> Points:
        if self._points is None:
            if self.folder is None or not (self.folder / ANIMPTS).is_file():
                raise pi.PictureError(T("people_pictures.no_animpts", "The game's Assets\\animpts.dat was not found: "
                                        "pick the game folder."))
            self._points = Points.parse((self.folder / ANIMPTS).read_bytes())
        return self._points

    def problem(self) -> str:
        """"" when everything needed is there, else one line saying what is missing."""
        if self.folder is None:
            return T("people_pictures.no_folder", "No game folder chosen: pick your Virtual Families folder to see the "
                     "pictures.")
        missing = [n for n in required_files() if self.path(n) is None or not self.path(n).is_file()]
        if not (self.folder / ANIMPTS).is_file():
            missing.insert(0, str(ANIMPTS))
        if missing:
            return T("people_pictures.not_a_game_folder", "Not a Virtual Families folder (missing {files}): {folder}",
                     files=", ".join(missing[:3]), folder=self.folder)
        return ""


def cell(art: Art, image: int, column: int, row: int) -> tuple[str, tuple[int, int, int, int]]:
    """(file, cell rect) of a grid cell: ldwImageGrid::GetCellRect 0x40AD40, the file picked by column
    when the grid spans files, the column and row clamped to the grid (0x40AD91..)."""
    stem, cols, rows, files = IMAGES[image]
    per_file = cols // files
    column = min(max(0, column), cols - 1)
    row = min(max(0, row), rows - 1)
    name = image_files(image)[column // per_file]
    width, height = art.size(name)
    cw, ch = width // per_file, height // rows
    x = (column % per_file) * cw
    return name, (x, row * ch, x + cw, row * ch + ch)


def whole(art: Art, image: int) -> tuple[str, tuple[int, int, int, int]]:
    name = image_files(image)[0]
    width, height = art.size(name)
    return name, (0, 0, width, height)


# ------------------------------------------------------------------ what gets drawn


@dataclass(frozen=True)
class Person:
    female: bool
    age: int                 # age units (a year is 20)
    head: int                # bio +0x2C: the head picture row (hair and face)
    body: int                # bio +0x30: the body picture row (the outfit)
    babies: int = 0          # babies carried (0 = not expecting)


@dataclass(frozen=True)
class HouseView:
    pose: int = STANDING_POSE
    direction: int = 0       # 0..3, for the walking steps (villager +0x13580)
    head_turn: int = FRONT_HEAD
    shadow: bool = True
    ghost: bool = False
    carried: int = -1        # -1 nothing; 0..77 carrying.png; 78.. collectables_small.png (villager +0x1358C)
    animation: int = NO_ANIMATION    # villager +0x13588: the animation playing (-1: none, the pose and direction as given)


def view_pose(view: HouseView) -> tuple[int, int]:
    """(pose, direction) the house draw reads (+0x13560 / +0x13580): an animation's own (0x485D50 -> 0x451690,
    table 0x4FBE90).  A direction of -2 is a walking direction the game picks at random (0x451350: one of the
    four), here the view's; -1 becomes 2 (0x485DBE).  Animation 5's pose is -1, which no picture has: it is never
    played, and is drawn here with the view's pose (not from the game)."""
    if view.animation == NO_ANIMATION:
        return view.pose, view.direction
    if not 0 <= view.animation < len(ANIMATIONS):
        raise pi.PictureError(T("people_pictures.no_animation", "There is no animation {number}.",
                                number=view.animation))
    pose, direction = ANIMATIONS[view.animation]
    if direction == -2:
        direction = view.direction
    elif not 0 <= direction < 8:
        direction = 2
    return (view.pose if pose < 0 else pose), direction


def house_plan(art: Art, person: Person, view: HouseView) -> list[pi.Draw]:
    """The draws of CVillagerManager 0x48B4D0 for one family member, their feet at (0, 0)."""
    if not 0 <= view.pose < PORTRAIT_POSE:
        raise pi.PictureError(T("people_pictures.no_house_pose", "There is no house pose {number}.",
                                number=view.pose))
    points = art.points()
    female, age = person.female, person.age
    s_body, s_head = body_scale(age), head_scale(age)
    alpha = pi.f32(0.75) if view.ghost else 1.0
    view_pose_, direction = view_pose(view)
    if not 0 <= view_pose_ < PORTRAIT_POSE:
        raise pi.PictureError(T("people_pictures.no_house_pose", "There is no house pose {number}.",
                                number=view_pose_))
    view = HouseView(view_pose_, direction, view.head_turn, view.shadow, view.ghost, view.carried, view.animation)
    pose = view.pose + 8 * view.direction if view.pose <= 7 else view.pose
    if not 0 <= pose < 32 and view.pose <= 7:
        raise pi.PictureError(T("people_pictures.four_directions", "A walking step has four directions."))
    lowered = 20 if view.pose in LOWERED_POSES else 0
    plan: list[pi.Draw] = []
    # The shadow (0x48B6CA): the shadow picture at the scale of the body, centred on the feet, none for a ghost
    # and none while animation 6 plays (0x48B694).
    if view.shadow and not view.ghost and view.animation != NO_SHADOW_ANIMATION:
        file, rect = whole(art, SHADOW)
        plan.append(pi.Draw("shadow", file, rect, -math.trunc(34.0 * s_body), -math.trunc(32.0 * s_body),
                            pi.percent_scale(s_body)[1], alpha))
    # What is carried (0x48A100) is drawn from the family member's place (FeetPos 0x4869C0 backwards).
    carried = _carried_draws(art, person, view, s_body, lowered)
    behind = view.direction in (0, 3, 4)       # 0x48B764: the direction field, whatever the pose
    if behind:
        plan += carried
    neck, foot = points.body_points(pose, female, person.body)
    image, column = pose_sheet(pose, female)
    file, rect = cell(art, image, column, person.body)
    bx, by = -_round_half(foot[0], s_body), lowered - _round_half(foot[1], s_body)
    plan.append(pi.Draw("body", file, rect, bx, by, pi.percent_scale(s_body)[1], alpha))
    hx, hy = bx + _round_half(neck[0], s_body), by + _round_half(neck[1], s_body)
    hp = points.head_point(view.head_turn, female, person.head)
    image, _column = head_sheet(view.head_turn, female)
    file, rect = cell(art, image, view.head_turn + (12 if age >= OLD_FROM else 0), person.head)
    plan.append(pi.Draw("head", file, rect, hx - _round_half(hp[0] + 6, s_head), hy - _round_half(hp[1] + 3, s_head),
                        pi.percent_scale(s_head)[1], alpha))
    if not behind:
        plan += carried
    return plan


def _carried_draws(art: Art, person: Person, view: HouseView, s_body: float, lowered: int) -> list[pi.Draw]:
    """0x48A100: the babies on the way (carrying.png cell 3, one to three) and what is carried, unscaled
    (0x44EC90 at 100%), from the family member's place: (feet x + trunc(-28 x s), feet y + trunc(-81 x s))
    (0x4869C0), lowered as the body is, plus (trunc(s x trunc(7 z)), trunc(s x trunc(33 z))) for the view's
    zoom z (0x56B800 + 0x300C, 1 at the game's size; 0x48B78E..0x48B7D2)."""
    x = math.trunc(-28.0 * s_body) + math.trunc(7 * s_body)
    y = math.trunc(-81.0 * s_body) + math.trunc(33 * s_body) + lowered
    y += CARRY_LOWER.get(view.animation, 0)        # 0x48A105..0x48A138: lower still during five animations
    out: list[pi.Draw] = []
    if person.babies > 0:
        spots = [(x - 10, y - 10)]
        if person.babies > 1:
            spots.append((x - 15, y - 5))
        if person.babies == 3:
            spots.append((x - 10, y - 1))
        for sx, sy in spots:
            file, rect = cell(art, CARRYING, BUNDLE % 13, BUNDLE // 13)
            out.append(pi.Draw("baby on the way", file, rect, sx, sy))
    item = view.carried
    if item == UNSHOWN_BUNDLE:              # never a game draw: the carrying.png rule (the first baby's spot)
        file, rect = cell(art, CARRYING, BUNDLE % 13, BUNDLE // 13)
        out.append(pi.Draw("carried (never shown in the game)", file, rect, x - 10, y - 10))
    elif item >= 0 and item != BUNDLE:
        if item >= CARRYING_CELLS:
            k = item - CARRYING_CELLS
            file, rect = cell(art, COLLECTABLES, k % 6, k // 6)
            out.append(pi.Draw("carried", file, rect, x, y))
        else:
            file, rect = cell(art, CARRYING, item % 13, item // 13)
            out.append(pi.Draw("carried", file, rect, x - 10, y - 10))
    return out


# ------------------------------------------------------------------ everything a family member can carry
#
# Read from the vanilla exe (VERIFIED-C; tests/test_picture_maker.py checks the draws in Unicorn): a family member
# carries what their plan's carry step says (step type 0x10, built by 0x48CE70, run at 0x48E458 through
# CVillager 0x486A10, which keeps it at +0x1358C), and the game's own code picks the item: a constant, a random one
# of a run (rand(7) + 13: a bowl, rand(3) + 57: a ruler, hammer or flashlight, rand(2) + 52 / 55, rand(2) + 29), a
# grocery from 0x47C1F0 (by what the house has), or what a family member is dropped on (0x413420: the TV remote
# 0x32, the shed door 0x33, and a collectible or mess, its own number).  Each plan's actions are the registered
# behaviours whose code (or a helper only they call) queues that step.  A number above 0x90 is refused
# (0x4135C0), a plan's end or reset puts -1 back (or 3 while expecting, 0x48C687), and 3 is never drawn as a
# carried thing (0x48A1C7: the babies on the way are drawn instead).  The game names none of them: the names
# here are the patcher's, from the pictures.
CARRYING_NAMES = (
    W("people_pictures.carrying.laundry_basket_empty", "Laundry basket (empty)"),
    W("people_pictures.carrying.folded_clothes", "Folded clothes"),
    W("people_pictures.carrying.basket_of_dirty_laundry", "Basket of dirty laundry"),
    W("people_pictures.carrying.baby_bundle", "Baby bundle"),
    W("people_pictures.carrying.wooden_plank", "Wooden plank"),
    W("people_pictures.carrying.basket_of_clean_laundry", "Basket of clean laundry"),
    W("people_pictures.carrying.clay_pot", "Clay pot"),
    W("people_pictures.carrying.bunch_of_flowers", "Bunch of flowers"),
    W("people_pictures.carrying.fish", "Fish"),
    W("people_pictures.carrying.crab", "Crab"),
    W("people_pictures.carrying.cake", "Cake"),
    W("people_pictures.carrying.wrench", "Wrench"),
    W("people_pictures.carrying.pizza", "Pizza"),
    W("people_pictures.carrying.bowl_of_candy", "Bowl of candy"),
    W("people_pictures.carrying.bowl_of_purple_berries", "Bowl of purple berries"),
    W("people_pictures.carrying.bowl_of_green_and_blue_candy", "Bowl of green and blue candy"),
    W("people_pictures.carrying.bowl_of_crackers", "Bowl of crackers"),
    W("people_pictures.carrying.bowl_of_rice", "Bowl of rice"),
    W("people_pictures.carrying.bowl_of_cereal_rings", "Bowl of cereal rings"),
    W("people_pictures.carrying.bowl_of_red_berries", "Bowl of red berries"),
    W("people_pictures.carrying.plate", "Plate"),
    W("people_pictures.carrying.bottle_of_champagne", "Bottle of champagne"),
    W("people_pictures.carrying.small_saucepan", "Small saucepan"),
    W("people_pictures.carrying.saucepan_of_vegetables", "Saucepan of vegetables"),
    W("people_pictures.carrying.pot_of_stew", "Pot of stew"),
    W("people_pictures.carrying.frying_pan", "Frying pan"),
    W("people_pictures.carrying.two_saucepans", "Two saucepans"),
    W("people_pictures.carrying.jug", "Jug"),
    W("people_pictures.carrying.frying_pan_of_vegetables", "Frying pan of vegetables"),
    W("people_pictures.carrying.cooking_pot_with_a_lid", "Cooking pot with a lid"),
    W("people_pictures.carrying.cooking_pot", "Cooking pot"),
    W("people_pictures.carrying.bag_of_pasta", "Bag of pasta"),
    W("people_pictures.carrying.cutting_board", "Cutting board"),
    W("people_pictures.carrying.bottle_of_soda", "Bottle of soda"),
    W("people_pictures.carrying.bottle_of_cleaner", "Bottle of cleaner"),
    W("people_pictures.carrying.checkers_board", "Checkers board"),
    W("people_pictures.carrying.fire_extinguisher", "Fire extinguisher"),
    W("people_pictures.carrying.red_rose", "Red rose"),
    W("people_pictures.carrying.plunger", "Plunger"),
    W("people_pictures.carrying.green_bucket", "Green bucket"),
    W("people_pictures.carrying.bucket_of_plaster", "Bucket of plaster"),
    W("people_pictures.carrying.garbage_bag", "Garbage bag"),
    W("people_pictures.carrying.feather_duster", "Feather duster"),
    W("people_pictures.carrying.basket_of_odds_and_ends", "Basket of odds and ends"),
    W("people_pictures.carrying.watering_can", "Watering can"),
    W("people_pictures.carrying.paint_can_and_brush", "Paint can and brush"),
    W("people_pictures.carrying.hand_vacuum", "Hand vacuum"),
    W("people_pictures.carrying.pliers", "Pliers"),
    W("people_pictures.carrying.newspaper", "Newspaper"),
    W("people_pictures.carrying.magazines", "Magazines"),
    W("people_pictures.carrying.tv_remote", "TV remote"),
    W("people_pictures.carrying.shed_door_knob", "Shed door knob"),
    W("people_pictures.carrying.yellow_folder", "Yellow folder"),
    W("people_pictures.carrying.sheets_of_paper", "Sheets of paper"),
    W("people_pictures.carrying.stack_of_documents", "Stack of documents"),
    W("people_pictures.carrying.stapler", "Stapler"),
    W("people_pictures.carrying.tape_dispenser", "Tape dispenser"),
    W("people_pictures.carrying.ruler", "Ruler"),
    W("people_pictures.carrying.hammer", "Hammer"),
    W("people_pictures.carrying.flashlight", "Flashlight"),
    W("people_pictures.carrying.gift", "Gift"),
    W("people_pictures.carrying.mug_of_coffee", "Mug of coffee"),
    W("people_pictures.carrying.letters", "Letters"),
    W("people_pictures.carrying.cleaning_rag", "Cleaning rag"),
    W("people_pictures.carrying.dirty_dishes", "Dirty dishes"),
    W("people_pictures.carrying.baguette", "Baguette"),
    W("people_pictures.carrying.bag_of_chips", "Bag of chips"),
    W("people_pictures.carrying.loaf_of_bread", "Loaf of bread"),
    W("people_pictures.carrying.carton_of_milk", "Carton of milk"),
    W("people_pictures.carrying.wheel_of_cheese", "Wheel of cheese"),
    W("people_pictures.carrying.yogurt", "Yogurt"),
    W("people_pictures.carrying.chicken", "Chicken"),
    W("people_pictures.carrying.steak", "Steak"),
    W("people_pictures.carrying.ground_beef", "Ground beef"),
    W("people_pictures.carrying.cucumber", "Cucumber"),
    W("people_pictures.carrying.eggplant", "Eggplant"),
    W("people_pictures.carrying.lettuce", "Lettuce"),
    W("people_pictures.carrying.hamburger", "Hamburger"),
)
CARRYING_KINDS = {
    W("people_pictures.kind_food", "Food"): (8, 9, 10, 12, 13, 14, 15, 16, 17, 18, 19, 21, 24, 31, 33, 61, 65, 66, 67, 68, 69, 70, 71, 72, 73,
             74, 75, 76, 77),
    W("people_pictures.kind_kitchen", "Kitchen"): (20, 22, 23, 25, 26, 27, 28, 29, 30, 32, 64),
    W("people_pictures.kind_laundry", "Laundry"): (0, 1, 2, 5),
    W("people_pictures.kind_cleaning", "Cleaning"): (34, 38, 39, 41, 42, 46, 63),
    W("people_pictures.kind_tools", "Tools and repairs"): (4, 11, 36, 40, 43, 44, 45, 47, 51, 57, 58, 59),
    W("people_pictures.kind_office", "Office and study"): (6, 52, 53, 54, 55, 56),
    W("people_pictures.kind_reading", "Reading and mail"): (48, 49, 62),
    W("people_pictures.kind_games", "Games, gifts and flowers"): (7, 35, 37, 50, 60),
    W("people_pictures.kind_baby", "Baby"): (3,),
}
KIND_COLLECTIBLE = W("people_pictures.kind_collectible", "Collectible")
KIND_MESS = W("people_pictures.kind_mess", "Mess")
KIND_EMPTY = W("people_pictures.kind_empty", "Empty picture")
# carried value: the actions (behaviour ids) whose plans carry it
CARRIED_BY = {
    0: (27,), 1: (119, 122, 127, 162, 163, 165), 2: (164,), 4: (93,), 5: (27, 163), 6: (93,), 7: (161,),
    8: (14, 57, 85, 126, 207, 212, 213), 9: (57, 85, 126, 207, 213), 10: (57, 85, 126, 140, 207, 213),
    11: (93, 257, 283, 284, 285), 13: (1, 14, 15, 57, 85, 126, 207, 213), 14: (1, 14, 15, 57, 85, 126, 207, 213),
    15: (1, 14, 15, 57, 85), 16: (1, 14, 15, 57, 85), 17: (1, 14, 15, 57, 85, 93), 18: (1, 14, 15, 57, 85),
    19: (1, 14, 15, 57, 85), 20: (57,), 22: (14, 15, 57, 85), 23: (14, 85), 25: (14, 57, 85, 207, 214), 26: (85,),
    27: (57, 85), 28: (85,), 29: (14, 57, 207), 30: (14,), 31: (14, 57, 85, 126, 207, 213), 34: (93, 206),
    35: (259,), 36: (282, 288), 37: (140, 297), 38: (286, 287), 39: (148,), 40: (148,), 41: (157,), 42: (29, 151),
    44: (136, 137), 46: (129,), 47: (22,), 48: (237,), 49: (57, 58, 85, 204, 264), 50: (91,), 51: (92,),
    52: (51, 192, 193), 53: (51, 192, 193), 54: (97, 195, 196, 197, 260), 55: (51,), 56: (51,), 57: (21, 22, 274),
    58: (21, 22, 93), 59: (21, 22), 60: (141, 271), 61: (211, 214), 62: (269,),
    63: (208, 219, 283, 284, 285, 286, 287), 64: (26, 57, 85, 262, 272),
    65: (57, 85, 126, 207, 213, 214, 222, 232), 66: (57, 85, 126, 207, 213), 67: (57, 85, 126, 207, 213),
    68: (57, 85, 126, 207, 213, 214, 217), 69: (57, 85, 126, 207, 213), 70: (57, 85, 126, 207, 213),
    71: (57, 85, 126, 207, 213), 72: (57, 85, 126, 207, 213), 73: (57, 85, 126, 207, 213),
    74: (57, 85, 126, 207, 213), 75: (57, 85, 126, 207, 213), 76: (57, 85, 126, 207, 213),
    77: (57, 85, 126, 207, 213, 216),
}
# The captions (vf1_game_mechanics.ACTION_LIST, the game's own strings); 91 and 92 are the drops on the TV remote
# and the shed door (0x4428A0 / 0x4429C0), which carry no behaviour number of their own.
ACTION_CAPTIONS = {
    1: "Testing bevmac chunk", 14: "Playing cook", 15: "Playing cook", 21: "Playing in the workshop",
    22: "Playing in the workshop", 26: "Cleaning up after a meal", 27: "Doing laundry", 29: "Dusting furniture",
    51: "Working on career", 57: "Preparing a meal", 58: "Reading a magazine", 85: "Working on career",
    91: "Returning the TV remote", 92: "Fixing the shed door", 93: "Working on career", 97: "Writing memoirs",
    119: "Organizing the closet", 122: "Cleaning the nightstand",
    126: "Putting away the groceries / Peeking at the groceries", 127: "Looking for laundry",
    129: "Vacuuming the living room", 136: "Watering the flowers", 137: "Watering the flowers",
    140: "Celebrating marriage", 141: "Celebrating a new baby", 148: "Repairing the workshop wall",
    151: "Sweeping the floor", 157: "Taking the garbage out", 161: "Remembering the dead", 162: "Mending a button",
    163: "Ironing", 164: "Dealing with all the socks", 165: "Putting away clean shirts",
    192: "Researching project online / Writing a paper for school", 193: "Doing homework",
    195: "Studying on the patio", 196: "Studying in the kitchen", 197: "Studying", 204: "Studying a recipe",
    206: "Cleaning the fridge", 207: "Throwing out old food", 208: "Cleaning the oven",
    211: "Making coffee", 212: "Checking out strange smell", 213: "Heating up some food",
    214: "Having breakfast", 216: "Eating a burger", 217: "Making a grande latte", 219: "Cleaning up BBQ",
    222: "Feeding the fish", 232: "Feeding the birds", 237: "Reading the newspaper", 257: "Admiring the tools",
    259: "Playing a board game", 260: "Shredding documents", 262: "Playing with the dishes",
    264: "Telling a story", 269: "Sorting mail", 271: "Hiding toys", 272: "Banging dishes!",
    274: "Measuring height", 282: "Putting out a stove fire", 283: "Fixing the leaky sink",
    284: "Fixing the leaky sink", 285: "Fixing the leaky sink", 286: "Fixing the shower",
    287: "Fixing the blocked toilet", 288: "Putting out the laundry fire", 297: "Trying to make a baby",
    306: "Found a new item", 52: "Picking up a sock", 53: "Throwing away a wrapper", 54: "Pulling a weed",
    55: "Cleaning cobwebs", 56: "Cleaning a dirt smudge",
}
# carrying.png cells no code ever carries: the art is in the game, unused (Custom Map/Game Images repaints 32 and 45).
CARRYING_UNUSED = (12, 21, 24, 32, 33, 43, 45)
# What the game draws lower while an animation plays (0x48A100), found with what is carried at the time.
CARRIED_LOWERED = {48: ((23, 237),), 49: ((23, 58),)}
COLLECTIONS = ("Old Coins", "Nuts and Twigs", "Picture Pieces", "Bugs")       # the game's own names (its text)
RARITIES = (W("people_pictures.rarity_common", "common"), W("people_pictures.rarity_uncommon", "uncommon"),
            W("people_pictures.rarity_rare", "rare"))
SOCKS = (W("people_pictures.sock_blue", "blue"), W("people_pictures.sock_yellow", "yellow"),
         W("people_pictures.sock_red_striped", "red striped"), W("people_pictures.sock_blue_orange", "blue and orange"),
         W("people_pictures.sock_orange_blue", "orange and blue"), W("people_pictures.sock_green", "green"))
WRAPPERS = (W("people_pictures.wrapper_pink", "pink"), W("people_pictures.wrapper_mint", "mint"),
            W("people_pictures.wrapper_yellow", "yellow"), W("people_pictures.wrapper_purple", "purple"))
UNSHOWN_BUNDLE = 1003          # Picture Studio's choice for carrying.png cell 3 as a carried thing


@dataclass(frozen=True)
class CarriedThing:
    value: int                  # villager +0x1358C (UNSHOWN_BUNDLE: the baby bundle, which the game never draws so)
    name: str
    kind: str
    file: str
    cell: int
    actions: tuple = ()         # behaviour ids
    shown: bool = True          # the game ever shows a family member carrying it
    why: str = ""               # why not, when not
    from_game: bool = True      # the place is the game's own draw (False: the nearest real rule)

    def label(self, tr=T) -> str:
        if self.shown:
            return tr("people_pictures.carried_label", "{name} ({kind})", name=self.name, kind=self.kind)
        return tr("people_pictures.carried_label_unshown", "{name} ({kind}) (never shown in the game)", name=self.name,
                  kind=self.kind)

    def note(self, tr=T) -> str:
        words = [tr("people_pictures.carrying_note", "Carrying: {name}, {file} cell {number}.", name=self.name,
                    file=self.file, number=self.cell + 1)]
        if self.actions:
            # the captions are the game's own text
            names = list(dict.fromkeys(ACTION_CAPTIONS.get(a) or tr("people_pictures.action_n", "action {number}",
                                                                    number=a) for a in self.actions))
            words.append(tr("people_pictures.shown_during", "The game shows it during: {actions}.",
                            actions=", ".join(names)) if self.shown else
                         tr("people_pictures.action_in_code", "Its action in the game's code: {actions}.",
                            actions=", ".join(names)))
        if not self.shown:
            words.append(tr("people_pictures.never_shown", "Never shown in the game: {why}", why=self.why))
        for animation, action in CARRIED_LOWERED.get(self.value, ()):
            words.append(tr("people_pictures.drawn_lower", "During {action} the game draws it {pixels} pixels lower "
                            "(animation {number}).", action=ACTION_CAPTIONS[action], pixels=CARRY_LOWER[animation],
                            number=animation + 1))
        if not self.from_game:
            words.append(tr("people_pictures.position_not_from_game", "Position not from the game: it is drawn by the "
                            "game's rule for carrying.png (the spot of the first baby on the way)."))
        return " ".join(words)


def _carrying_kind(cell: int) -> str:
    return next(kind for kind, cells in CARRYING_KINDS.items() if cell in cells)


def carried_things(tr=T) -> list[CarriedThing]:
    """Every picture a family member can be drawn carrying: carrying.png's 78 cells (values 0-77, the bundle as
    UNSHOWN_BUNDLE), then collectables_small.png's 72 (values 78-149), each with what the game does with it.
    Their names and words in the window's language (tr=T), or in English (tr=E: a file name)."""
    out = []
    for cell, name in enumerate(CARRYING_NAMES):
        if cell == BUNDLE:
            out.append(CarriedThing(UNSHOWN_BUNDLE, tr(name), tr(_carrying_kind(cell)), "carrying.png", cell,
                                    shown=False, from_game=False,
                                    why=tr("people_pictures.why_bundle", "a family member expecting a baby carries "
                                           "this number, and the game draws the babies on the way instead (the "
                                           "Babies on the way choice).")))
            continue
        actions = CARRIED_BY.get(cell, ())
        out.append(CarriedThing(cell, tr(name), tr(_carrying_kind(cell)), "carrying.png", cell, actions,
                                shown=bool(actions),
                                why="" if actions else tr("people_pictures.why_unused", "the picture is in "
                                                          "carrying.png, but no action ever carries it (unused in the "
                                                          "game).")))
    for cell in range(COLLECTABLE_CELLS):
        value = CARRYING_CELLS + cell
        shown, why = True, ""
        if cell < 48:
            group, k = divmod(cell, 12)
            name = tr("people_pictures.collectible", "{collection}, {rarity} {number}", collection=COLLECTIONS[group],
                      rarity=tr(RARITIES[k // 4]), number=k % 4 + 1)
            kind, actions = tr(KIND_COLLECTIBLE), (306,)
        elif cell < 54:
            name, kind, actions = (tr("people_pictures.sock", "Sock ({color})", color=tr(SOCKS[cell - 48])),
                                   tr(KIND_MESS), (52,))
            if cell == 48:
                shown, why = False, tr("people_pictures.why_blue_sock", "the blue sock vanishes the frame after it "
                                       "appears (see Game Mechanics, Messes), so nobody can pick it up.")
        elif cell < 58:
            name, kind, actions = (tr("people_pictures.wrapper", "Candy wrapper ({color})",
                                      color=tr(WRAPPERS[cell - 54])), tr(KIND_MESS), (53,))
        elif cell < 62:
            name, kind, actions = tr("people_pictures.weed", "Weed {number}", number=cell - 57), tr(KIND_MESS), (54,)
        elif cell < 64:
            name, kind, actions = tr("people_pictures.cobweb", "Cobweb {number}", number=cell - 61), tr(KIND_MESS), (55,)
            if cell == 63:
                actions, shown = (), False
                why = tr("people_pictures.why_cobweb", "a cobweb is always number 0x8C, the first picture (0x414ED4); "
                         "this second one is unused.")
        elif cell < 67:
            name, kind, actions = (tr("people_pictures.dirt", "Dirt smudge {number}", number=cell - 63), tr(KIND_MESS),
                                   (56,))
        else:
            name, kind, actions, shown = (tr("people_pictures.empty_cell", "Empty cell {number}", number=cell - 66),
                                          tr(KIND_EMPTY), (), False)
            why = tr("people_pictures.why_empty", "this cell of collectables_small.png is blank, and the game refuses "
                     "any number above 0x90 (0x4135C0): nothing is drawn.")
        out.append(CarriedThing(value, name, kind, "collectables_small.png", cell, actions, shown, why))
    return out


def carried_thing(value: int, tr=T) -> CarriedThing | None:
    return next((t for t in carried_things(tr) if t.value == value), None)


ANIMATION_EXAMPLES = (      # two of the actions that play each (0x48C6C0 / 0x48C730 / 0x48C7A0 in their plans)
    "Dancing, Feeding the fish", "Making the bed, Organizing the closet", "Sitting, Caring for baby",
    "Dealing with all the socks", "", "Eating, Watching TV", "", "", "", "Going to bed, Watching TV",
    "Brushing teeth, Doing the dishes", "Doing Tai Chi, Stretching", "Doing Tai Chi, Nature is calling!",
    "Cleaning the fridge, Making coffee", "Drinking rain", "Washing hands, Chatting online",
    "Cleaning the oven, Fixing the shower", "Watching TV, Playing with toys", "Watching TV, Listening to a story",
    "Doing homework, Studying", "Selling a collectible online, Working on hobby",
    "Playing video games, Studying in the kitchen", "Playing video games, Washing feet",
    "Reading the newspaper, Taking a nap",
)
UNPLAYED_ANIMATIONS = (4, 6, 7, 8)       # no plan step asks for them (0x48C6C0 / 0x48C730 / 0x48C7A0)


def _pose_name(pose: int, tr=T) -> str:
    if pose < 0:
        return tr("people_pictures.no_own_pose", "no pose of its own (the pose above: not from the game)")
    if pose < 8:
        return tr("people_pictures.walking_step", "walking step {number}", number=pose + 1)
    if pose == STANDING_POSE:            # its pose_choices label without "(the store's outfit picture)"
        return tr("people_pictures.standing", "Standing, facing you")
    return dict(pose_choices(tr)).get(pose) or tr("people_pictures.pose_n", "pose {number}", number=pose)


def animation_choices(tr=T) -> list[tuple[int, str]]:
    """(villager +0x13588, label): none, or one of the game's 24 animations (each sets the pose and, for all but
    three, the direction)."""
    out = [(NO_ANIMATION, tr("people_pictures.no_animation_choice", "None: the pose and direction above"))]
    for k, (pose, _direction) in enumerate(ANIMATIONS):
        bits = [_pose_name(pose, tr)]
        if k in CARRY_LOWER:
            bits.append(tr("people_pictures.carried_lower", "carried {pixels} px lower", pixels=CARRY_LOWER[k]))
        if k == NO_SHADOW_ANIMATION:
            bits.append(tr("people_pictures.no_shadow", "no shadow"))
        if k in UNPLAYED_ANIMATIONS:
            out.append((k, tr("people_pictures.animation_unplayed", "Animation {number}: {what} (never played by any "
                              "action)", number=k + 1, what=", ".join(bits))))
        else:                            # two of the game's own captions of the actions that play it
            out.append((k, tr("people_pictures.animation", "Animation {number}: {what} ({examples})", number=k + 1,
                              what=", ".join(bits), examples=ANIMATION_EXAMPLES[k])))
    return out


def portrait_plan(art: Art, person: Person, expression: int = 0) -> list[pi.Draw]:
    """The draws of CVillager 0x486B60 (the Adoption, Dating and family member screens), its point at (0, 0)."""
    points = art.points()
    female, age = person.female, person.age
    s_body, s_head = body_scale(age), head_scale(age)
    neck, foot = points.body_points(PORTRAIT_POSE, female, person.body)
    image, column = pose_sheet(PORTRAIT_POSE, female)
    file, rect = cell(art, image, column, person.body)
    bx, by = -_round_half(foot[0], s_body), -_round_half(foot[1], s_body)
    plan = [pi.Draw("body", file, rect, bx, by, pi.percent_scale(s_body)[1])]
    hx, hy = bx + _round_half(neck[0], s_body), by + _round_half(neck[1], s_body)
    turn = 12 + expression % EXPRESSIONS
    hp = points.head_point(turn, female, person.head)
    image, column = head_sheet(turn, female)
    file, rect = cell(art, image, column + (6 if age >= OLD_FROM else 0), person.head)
    plan.append(pi.Draw("head", file, rect, hx - _round_half(hp[0] + 6, s_head), hy - _round_half(hp[1] + 3, s_head),
                        pi.percent_scale(s_head)[1]))
    return plan


# ------------------------------------------------------------------ the random event picture and the house screen's
# 0x486D20 (the only other way the game draws a whole family member): called by the random event dialog's draw
# 0x419D70 (0x419DB5: scale 1, head turned) and by the house screen 0x440A20 for the selected family member (0x440B12:
# head facing you, scale 0.75, or 1 while the body is drawn below 0.8 of full size: 0x440ACA..0x440AF6).  The pose is
# 46 (standing, facing you), the body at the body scale x the given scale, the head at the head scale alone (not x
# the given scale), the shadow under them as in the house; the head turn is 5 (facing you) or 2 (turned)
# (0x486D23..0x486D37), the older head pictures from 45.  Facing you, the neck is at the place and the head is drawn
# from the place itself; turned, the feet are at the place (0x486E63..0x486EB3).
EVENT_TURNED, EVENT_FACING = 2, 5
SELECTED_SCALE, SELECTED_FULL_BELOW = 0.75, 0.800000011920929     # 0x4B27B8, 0x4B7028


def event_scale(age: int, facing_you: bool) -> float:
    """The scale 0x486D20 is given: 1 for the random event picture; the house screen's 0.75, or 1 while the body
    scale is below 0.8 (0x440ADD..0x440AF6)."""
    if not facing_you:
        return 1.0
    return 1.0 if body_scale(age) < SELECTED_FULL_BELOW else pi.f32(SELECTED_SCALE)


def event_plan(art: Art, person: Person, facing_you: bool) -> list[pi.Draw]:
    """The draws of 0x486D20 for one family member, its place at (0, 0): `facing_you` False is the random event
    picture (0x419DB5), True the house screen's picture of the selected family member (0x440B12)."""
    points = art.points()
    female, age = person.female, person.age
    s = pi.f32(body_scale(age) * event_scale(age, facing_you))
    s_head = head_scale(age)
    file, rect = whole(art, SHADOW)
    plan = [pi.Draw("shadow", file, rect, -math.trunc(34.0 * s), -math.trunc(32.0 * s), pi.percent_scale(s)[1])]
    neck, foot = points.body_points(STANDING_POSE, female, person.body)
    image, column = pose_sheet(STANDING_POSE, female)
    file, rect = cell(art, image, column, person.body)
    nx, ny = _round_half(neck[0], s), _round_half(neck[1], s)
    if facing_you:
        bx, by, hx, hy = -nx, -ny, 0, 0
    else:
        bx, by = -_round_half(foot[0], s), -_round_half(foot[1], s)
        hx, hy = bx + nx, by + ny
    plan.append(pi.Draw("body", file, rect, bx, by, pi.percent_scale(s)[1]))
    turn = EVENT_FACING if facing_you else EVENT_TURNED
    hp = points.head_point(turn, female, person.head)
    image, _column = head_sheet(turn, female)
    file, rect = cell(art, image, turn + (12 if age >= OLD_FROM else 0), person.head)
    plan.append(pi.Draw("head", file, rect, hx - _round_half(hp[0] + 6, s_head), hy - _round_half(hp[1] + 3, s_head),
                        pi.percent_scale(s_head)[1]))
    return plan


# ------------------------------------------------------------------ the family tree
# The family tree screen's family row 0x439BA0 draws each parent with 0x439790 (0x439CC6 / 0x439E01) and each child
# with 0x439930 (0x439FA0); both draw the person with 0x439040: the portrait body (pose 56) with its neck at the
# place and the big head of block 13 (the middle of the three, column 1 / 4) from the place itself, at 100% for a
# parent and 60% for a child (0x4B6C94), from the tree entry's sex, head and body only (no age: never smaller, never
# the older look).  Each is drawn inside its frame's window: once clipped to a rectangle, then once per row above
# and below it, each row narrower by the insets 0x4F0E9C (parents) / 0x4F0EB4 (children), which rounds the corners.
TREE_CHILD_SCALE = 0.6000000238418579                    # 0x4B6C94
TREE_PARENT_RECT = (-0x1E, -0x2F, 0x20, 4)              # 0x439C79..0x439CBB: the window round the place
TREE_CHILD_RECT = (-0x13, -0x1E, 0x13, 5)               # 0x439F4E..0x439F99
TREE_PARENT_INSETS = (2, 3, 3, 3, 4, 7)                  # 0x4F0E9C
TREE_CHILD_INSETS = (1, 3, 3, 3, 3, 5, 5, 0)             # 0x4F0EB4
TREE_HEAD = 13


def tree_clips(child: bool) -> list[tuple[int, int, int, int]]:
    """The clip rectangles in the order 0x439790 / 0x439930 draw through them, relative to the place."""
    left, top, right, bottom = TREE_CHILD_RECT if child else TREE_PARENT_RECT
    out = [(left, top, right, bottom)]
    x0, x1 = left, right
    if not child:
        for k, inset in enumerate(TREE_PARENT_INSETS):
            x0, x1 = x0 + inset, x1 - inset
            out += [(x0, top - k - 1, x1, top - k), (x0, bottom + k, x1, bottom + k + 1)]
        return out
    t = TREE_CHILD_INSETS
    for e in range(0, 8, 2):
        x0, x1 = x0 + t[e], x1 - t[e]
        out.append((x0, top - (e >> 1) - 1, x1, top - (e >> 1)))
        if t[e + 1]:
            x0, x1 = x0 + t[e + 1] - t[e], x1 - t[e + 1] + t[e]
            out.append((x0, bottom + (e >> 1), x1, bottom + (e >> 1) + 1))
    return out


def clip_draw(call: pi.Draw, percent: int, clip: tuple[int, int, int, int]) -> pi.Draw | None:
    """A draw cut to `clip` as the draw wrappers cut it before the blit: 0x407E60 at 100%, else 0x407F00 (the
    drawn size trunc(w x s + 0.5), each cut side's pixels back to the cell's by trunc(n / s + 0.5)); None when
    the draw is refused (wholly right of or below the clip, or ending left of or above it)."""
    cl, ct, cr, cb = clip
    x0, y0, x1, y1 = call.rect
    x, y = call.x, call.y
    if percent == 100:
        right, bottom = x + x1 - x0, y + y1 - y0
        if x >= cr or y >= cb or right < cl or bottom < ct:
            return None
        if x < cl:
            x0, x = x0 + cl - x, cl
        if right > cr:
            x1 += cr - right
        if y < ct:
            y0, y = y0 + ct - y, ct
        if bottom > cb:
            y1 += cb - bottom
    else:
        s = pi.f32(percent / 100.0)
        if x >= cr or y >= cb:
            return None
        right, bottom = x + math.trunc((x1 - x0) * s + 0.5), y + math.trunc((y1 - y0) * s + 0.5)
        if right < cl or bottom < ct:
            return None
        if x < cl:
            x0, x = x0 + math.trunc((cl - x) / s + 0.5), cl
        if right > cr:
            x1 -= math.trunc((right - cr) / s + 0.5)
        if y < ct:
            y0, y = y0 + math.trunc((ct - y) / s + 0.5), ct
        if bottom > cb:
            y1 -= math.trunc((bottom - cb) / s + 0.5)
    return pi.Draw(call.what, call.file, (x0, y0, x1, y1), x, y, call.scale, call.alpha)


def tree_plan(art: Art, person: Person, child: bool) -> list[pi.Draw]:
    """The draws of the family tree for one entry (0x439790 for a parent, 0x439930 for a child), its place at
    (0, 0): the person drawn once per clip rectangle (tree_clips), body then head."""
    points = art.points()
    female = person.female
    s = pi.f32(TREE_CHILD_SCALE) if child else 1.0
    percent, scale = pi.percent_scale(s)
    neck, _foot = points.body_points(PORTRAIT_POSE, female, person.body)
    image, column = pose_sheet(PORTRAIT_POSE, female)
    file, rect = cell(art, image, column, person.body)
    body = pi.Draw("body", file, rect, -_round_half(neck[0], s), -_round_half(neck[1], s), scale)
    hp = points.head_point(TREE_HEAD, female, person.head)
    image, column = head_sheet(TREE_HEAD, female)
    file, rect = cell(art, image, column, person.head)
    head = pi.Draw("head", file, rect, -_round_half(hp[0] + 6, s), -_round_half(hp[1] + 3, s), scale)
    plan = []
    for clip in tree_clips(child):
        for call in (body, head):
            cut = clip_draw(call, percent, clip)
            if cut is not None:
                plan.append(cut)
    return plan


OUTFIT_PERCENT = 70          # 0x496B5A: the store and the tray draw an outfit at 70%


def outfit_plan(art: Art, female: bool, picture: int) -> list[pi.Draw]:
    """An outfit as the store and the tool tray draw it (0x496A10): actions column 14 (standing, facing
    you), row = the picture, its cell centred on the place and 2 pixels lower (0x496B19..0x496B46), drawn at
    70% (0x409A40 -> 0x408D20) and centred again on the shrunk size, which 0x407F00 rounds
    (trunc(w x 0.7 + 0.5)) and halves toward zero."""
    file, rect = cell(art, 0x9E if female else 0xA2, 14, picture)
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    percent, scale = OUTFIT_PERCENT, pi.f32(OUTFIT_PERCENT / 100.0)
    s = pi.f32(percent / 100.0)

    def shift(size: int) -> int:
        rounded = math.trunc(size * s + 0.5)
        return -int((rounded - size) / 2)
    return [pi.Draw("outfit", file, rect, -int(w / 2) + shift(w), -int(h / 2) + 2 + shift(h), scale)]


# ------------------------------------------------------------------ skin tones (vf1skin.dll's recolour)
# vf1skin.dll (the Skin Tones patch) draws a toned family member from a copy of the one row of cells being drawn (one
# head, one outfit, in every pose) with the skin recoloured (vf1skin.cpp MakeRow; vf1_skin_art is the same recolour in
# Python and tests/test_skin_tone_draw.py holds the two together), and only for a sheet that is the very file its
# shipped mask was made from (any other sheet is drawn as the game draws it).  The house, the portrait, the random
# event picture, the house screen's picture and the family tree are all toned (docs/SKIN_TONES.md, "How it draws");
# in the carried-items draw only carrying.png's cell 3 (the babies on the way) is, each bundle in its own baby's tone
# (BabyTone: bundle k is reserved baby k, its kept tone, else the game's own).  The store's and the tool tray's
# outfits are never toned.
GAMES_OWN = 0
TONE_SAVED = "saved"            # From my save: as the Skin Tones file keeps it
TONE_SAME = "same"              # the babies: the family member's own choice


def tone_choices(saved: bool = False, tr=T) -> list[tuple]:
    """(value, label): "Default/Base Game" and the ten tones (vf1_skin_tones), with "As the Skin Tones file has it"
    first on From my save."""
    out = [(GAMES_OWN, tones.DEFAULT_NAME)] + [(n, tones.tone_name(n)) for n in range(1, tones.TONE_COUNT + 1)]
    return ([(TONE_SAVED, tr("people_pictures.tone_saved", "As the Skin Tones file has it"))] if saved else []) + out


def baby_tone_choices(saved: bool = False, tr=T) -> list[tuple]:
    """(value, label) for the babies on the way: as the game draws them (From my save) or the same as the
    family member (Make your own), then "Default/Base Game" and the ten tones."""
    first = ((TONE_SAVED, tr("people_pictures.baby_tone_saved", "As the game draws them")) if saved else
             (TONE_SAME, tr("people_pictures.baby_tone_same", "Same as the skin tone")))
    return [first] + tone_choices(tr=tr)


def tone_value(value) -> int:
    """A picked tone as the draw uses it: 1..10, else 0 (the game's own)."""
    try:
        tone = int(value)
    except (TypeError, ValueError):
        return GAMES_OWN
    return tone if 1 <= tone <= tones.TONE_COUNT else GAMES_OWN


@functools.lru_cache(maxsize=1)
def _mask_info() -> dict:
    return skin.mask_info()


_SHEET_ROWS = {name.casefold(): rows for image, (_stem, _cols, rows, _files) in IMAGES.items()
               for name in image_files(image)}


def skin_mask(art: Art, name: str) -> list[bytes] | None:
    """The shipped skin mask of Images\\<name> (one byte a pixel), or None when the patch would draw that sheet as
    it is: no mask for it, or the folder's file is not the one the mask was made from (vf1skin.cpp's size and
    FNV-1a check; masks.json keeps the SHA-256 of the same file)."""
    key = (art.look, name.casefold())
    if key not in art._masks:
        rows = None
        entry = _mask_info().get(name)
        path = art.path(name)
        if entry is not None and path is not None and path.is_file():
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() == entry["sheet_sha256"]:
                w, h, mask = skin.read_mask((skin.MASKS / name).read_bytes())
                if (w, h) == (entry["width"], entry["height"]):
                    rows = mask
        art._masks[key] = rows
    return art._masks[key]


def toned_row(art: Art, name: str, top: int, height: int, tone: int) -> pi.Image | None:
    """Rows top..top+height of the sheet (one row of cells) with the skin in `tone`, as vf1skin.dll's copy of that
    row (vf1_skin_art.toned_band, the patcher's own recolour); None when the sheet is drawn as it is."""
    mask = skin_mask(art, name)
    if mask is None:
        return None
    key = (art.look, name.casefold(), top, height, tone)
    if key not in art._bands:
        art._bands[key] = skin.toned_band(art.image(name), mask, top, height, tone, skin.COLUMNS[name],
                                          skin.PEOPLE_ACROSS[name], name in skin.LIP_SHEETS)
    return art._bands[key]


def baby_draw(call: pi.Draw) -> bool:
    """A draw of the carried-items draw 0x48A100 (the babies on the way, what is carried): toned in the baby's tone."""
    return call.what.startswith(("baby", "carried"))


def layer(art: Art, call: pi.Draw, tone: int = GAMES_OWN) -> pi.Image:
    """One draw's pixels; in `tone` (1..10) from the toned copy of its row of cells, as the Skin Tones patch draws."""
    x0, y0, x1, y1 = call.rect
    rows = _SHEET_ROWS.get(call.file.casefold())
    band = None
    if tone and rows and x1 > x0 and y1 > y0:
        cell_h = art.size(call.file)[1] // rows
        top = (y0 // cell_h) * cell_h
        band = toned_row(art, call.file, top, cell_h, tone)
    if band is None:
        tone = GAMES_OWN
    key = (art.look, call.file, call.rect, call.scale, call.alpha, tone)
    if key not in art._pieces:
        if x1 <= x0 or y1 <= y0:
            art._pieces[key] = pi.Image(0, 0)
        elif band is not None:
            art._pieces[key] = pi.game_layer(band, (x0, y0 - top, x1, y1 - top), call.scale, call.alpha)
        else:
            art._pieces[key] = pi.game_layer(art.image(call.file), call.rect, call.scale, call.alpha)
    return art._pieces[key]


def untoned_sheets(art: Art, plan: list[pi.Draw]) -> list[str]:
    """The people sheets of the plan the Skin Tones patch would draw as they are (not the file its mask was made
    from), for the window's note."""
    names = []
    for call in plan:
        if call.file in _mask_info() and skin_mask(art, call.file) is None and call.file not in names:
            names.append(call.file)
    return names


def baby_tones(baby, count: int) -> tuple[int, ...]:
    """The tones of `count` babies on the way from `baby`: one tone for all of them, or one each (a sequence, in the
    order the game draws the bundles; a missing one is the game's own)."""
    if isinstance(baby, (tuple, list)):
        return tuple(tone_value(baby[k]) if k < len(baby) else GAMES_OWN for k in range(count))
    return (tone_value(baby),) * count


def render_plan(art: Art, plan: list[pi.Draw], tone: int = GAMES_OWN, baby=GAMES_OWN) -> pi.Image:
    """The plan drawn in order on a transparent canvas just big enough for it; the family member in `tone` and the
    babies on the way in `baby` (0: the game's own): one tone for all, or one each in the order they are drawn."""
    bundles = [call for call in plan if call.what == "baby on the way"]
    each = dict(zip(map(id, bundles), baby_tones(baby, len(bundles))))
    first = baby_tones(baby, 1)[0]
    pieces = [(call, layer(art, call, each.get(id(call), first) if baby_draw(call) else tone)) for call in plan]
    if not pieces:
        return pi.Image(1, 1)
    left = min(c.x for c, _p in pieces)
    top = min(c.y for c, _p in pieces)
    right = max(c.x + p.width for c, p in pieces)
    bottom = max(c.y + p.height for c, p in pieces)
    canvas = pi.Image(max(1, right - left), max(1, bottom - top))
    for call, piece in pieces:
        if piece.width and piece.height:
            canvas.draw(piece, call.x - left, call.y - top)
    return canvas


# ------------------------------------------------------------------ the save


@dataclass(frozen=True)
class Slot:
    slot: int
    path: Path
    family: str


def save_slots(folder: Path) -> list[Slot]:
    """The family saves in a save folder (slots 1-5), read only."""
    out = []
    for slot in range(1, 6):
        path = Path(folder) / f"{vf1_save.SAVE_PREFIX}{slot}.ldw"
        if not path.is_file():
            continue
        try:
            save = vf1_save.read_save(path)
        except (OSError, vf1_save.SaveFormatError, struct.error):
            continue
        # English: it becomes part of a file name ("The {family} family - ..."); the list shows it in its own line
        out.append(Slot(slot, path, save.family_name or E("people_pictures.family_n", "Family {number}",
                                                            number=slot)))
    return out


GS_INVENTORY, GS_TOOL_TRAY = vf1_save.GS_INVENTORY, vf1_save.GS_TOOL_TRAY
MALE_OUTFIT, FEMALE_OUTFIT = 64, 65
TRAY_PLACES = 8
OUTFITS_KIND = "Outfits"                  # vf1fun outfits.inc OutfitPaths (vf1_save_layout.KINDS)


def _gs(payload: bytes, gs: int) -> int:
    return struct.unpack_from("<i", payload, gs - vf1_save.GS_BASE)[0]


def outfit_sidecar(folder: Path, save_path: Path, payload: bytes) -> list[int] | None:
    """The outfit fix's pictures for the tray's eight places (native/vf1fun/outfits.inc), when its sidecar
    is sound and describes exactly this save's tray and outfit fields; else None (the stock game's)."""
    path = layout.place(folder, OUTFITS_KIND, f"{save_path.name}.dat")
    try:
        data = path.read_bytes()
    except OSError:
        return None
    size = 24 + TRAY_PLACES * 8 + 5 * 4 + TRAY_PLACES * 4 + 8
    if len(data) != size or data[:8] != b"VF1OUTFT" or data[12:20] != b"VF1V101\0" \
            or struct.unpack_from("<I", data, 8)[0] != 1 or struct.unpack_from("<I", data, 20)[0] != size:
        return None
    h = 0xCBF29CE484222325
    for b in data[:-8]:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    if struct.unpack_from("<Q", data, size - 8)[0] != h:
        return None
    binding = b"".join(struct.pack("<ii", _gs(payload, GS_TOOL_TRAY + k * 8), _gs(payload, GS_TOOL_TRAY + k * 8 + 4))
                       for k in range(TRAY_PLACES))
    binding += b"".join(struct.pack("<i", _gs(payload, GS_INVENTORY + f)) for f in (0x108, 0x10C, 0x110, 0x114, 0x118))
    if data[24:24 + len(binding)] != binding:
        return None
    pictures = list(struct.unpack_from(f"<{TRAY_PLACES}i", data, 24 + len(binding)))
    if any(p != -1 and not 0 <= p < 50 for p in pictures):
        return None
    return pictures


@dataclass(frozen=True)
class SavedThing:
    item: pi.SavedItem
    person: Person | None = None
    outfit: tuple[bool, int] | None = None   # (female, picture)
    dead: bool = False
    views: tuple = ()                        # the ways the game draws them (VIEWS keys)
    tree_looks: tuple = ()                   # (tree view, Person): as each family tree entry has them (sex, head, body)
    tone: int = 0                            # the Skin Tones file's tone for them (1..10), 0: none (the game's own)
    baby_tone: int = 0                       # the first baby on the way's, as vf1skin.dll draws it (BabyTone)
    baby_tones: tuple = ()                   # each baby on the way's, in the order the game draws the bundles
    places: tuple = ()                       # (generation, place) of their family tree entries
    english: str = ""                        # item.label in English (a file name), "" when it is the same

    def tree_look(self, view: str) -> Person | None:
        """How the family tree draws them in `view` ("tree_parent" / "tree_child"): that entry's own sex, head and
        body (a child of one generation and a parent of the next may wear another outfit in each)."""
        return dict(self.tree_looks).get(view)


# Where a saved thing is (pi.SavedItem.location, its group in the window): compared as these, shown with T.
TREE_ONLY = W("people_pictures.tree_only", "Only in the family tree")
THE_FAMILY = W("people_pictures.the_family", "The family")
LEFT_HOME = W("people_pictures.left_home", "Left home")
STORE_AND_TRAY = W("people_pictures.store_and_tray", "Store and tool tray")
# What a saved thing is (pi.SavedItem.kind): shown with T.
KIND_MEMBER = W("people_pictures.kind_member", "family member")
KIND_TREE = W("people_pictures.kind_tree", "family tree")
KIND_OUTFIT = W("people_pictures.kind_outfit", "outfit")
SEXES = {True: W("people_pictures.female", "female"), False: W("people_pictures.male", "male")}
OUTFIT_SEXES = {True: W("people_pictures.outfit_female", "Female"), False: W("people_pictures.outfit_male", "Male")}


def skin_file(folder: Path, save_path: Path) -> tones.TonesFile | None:
    """The Skin Tones file of a save (vf1skin.cpp SidecarPath: "<save folder>\\Virtual Families 1 Patcher Data\\
    Skin Tones\\<save file>.dat"), as the DLL reads it, or None.  Only read."""
    try:
        return tones.read(layout.place(folder, tones.FOLDER, f"{save_path.name}.dat").read_bytes())
    except OSError:
        return None


def _kept(tone: int) -> int:
    """A kept tone as the DLL draws it (vf1skin.cpp Drawn): 1..10, else 0 (the game's own)."""
    return tone if 1 <= tone <= tones.TONE_COUNT else 0


def _slot_tone(kept: tones.TonesFile | None, slot: int, sex: int, raw_name: bytes, as_kept: bool = False) -> int:
    """The tone of the one in villager slot `slot` (vf1skin.cpp SlotPerson: their slot, sex and stored name), as the
    DLL draws it; `as_kept`: as the file keeps it (15 for Default/Base Game), for the words."""
    if kept is None:
        return 0
    for e in kept.people:
        if e.slot == slot and e.sex == sex and e.name == raw_name[:25]:
            return e.tone if as_kept else _kept(e.tone)
    return 0


def _place_tone(kept: tones.TonesFile | None, generation: int, place: int, sex: int, raw_name: bytes, head: int,
                body: int, as_kept: bool = False) -> int:
    """The tone of whoever holds this family tree place, as vf1skin.cpp TreePerson finds them for someone only in
    the tree: the entry holding this place with this sex and stored name; else the same person one generation
    over in the other kind of place (Next Generation's heir: a child of one record is a parent of the next), with the
    same head and body."""
    if kept is None:
        return 0
    same = [e for e in kept.people if e.sex == sex and e.name == raw_name[:25]]
    for e in same:
        if (generation, place) in e.places:
            return e.tone if as_kept else _kept(e.tone)
    for e in same:
        if e.head == head and e.body == body and any(
                g in (generation - 1, generation + 1) and (p < 2) != (place < 2) for g, p in e.places):
            return e.tone if as_kept else _kept(e.tone)
    return 0


def _raw_name(payload: bytes, at: int, size: int = 0x1A) -> bytes:
    """A name as the save stores it (the bytes before the NUL): a tree entry's at +0 (0x1A bytes)."""
    return bytes(payload[at:at + size]).split(b"\0", 1)[0]


def _villager_name(payload: bytes, slot: int) -> bytes:
    """Villager `slot`'s stored name (its record's +0x18, 0x1C bytes: CVillager::SaveState 0x485640)."""
    return _raw_name(payload, vf1_save.GS_VILLAGERS - vf1_save.GS_BASE + slot * vf1_save.VILLAGER_RECORD + 0x18, 0x1C)


def saved_things(folder: Path, slot: int) -> list[SavedThing]:
    """Everything the save holds that the game draws: its family members (at home, then those who left
    home), then everyone only in the family tree (earlier generations, those gone), then the outfits in the
    store and the tool tray.  Each family member's Skin Tones tone when the patch keeps one.  Read only."""
    path = Path(folder) / f"{vf1_save.SAVE_PREFIX}{slot}.ldw"
    save = vf1_save.read_save(path)
    payload = save.payload
    kept = skin_file(Path(folder), path)
    out: list[SavedThing] = []
    unborn = {s for s in save.pending_babies if 0 <= s < vf1_save.VILLAGER_SLOTS}   # not drawn until born
    members = [v for v in save.household() if not v.is_empty and v.slot not in unborn]
    tree_base = vf1_save.GS_FAMILY_TREE - vf1_save.GS_BASE
    places = []                              # (generation, place, peep, raw name)
    for record in save.family_records:
        base = tree_base + (record.generation - 1) * vf1_save.FAMILY_RECORD
        peeps = [(0, record.parent1, base + 4), (1, record.parent2, base + 0xDC)]
        peeps += [(2 + k, child, base + 0x1B8 + k * vf1_save.PEEP_RECORD) for k, child in enumerate(record.children)]
        for place, peep, at in peeps:
            if peep.used:
                places.append((record.generation, place, peep, _raw_name(payload, at)))
    claimed: set[int] = set()
    for v in sorted(members, key=lambda v: (v.left_home, -v.age_units)):
        years = v.years
        stage = stage_name(v.age_units)
        state = []
        if v.dead:
            state.append(T("people_pictures.state_deceased", "deceased"))
        if v.pregnant and not v.dead:
            state.append(T("people_pictures.expecting_twins", "expecting twins") if v.babies_carried == 2 else
                         T("people_pictures.expecting_triplets", "expecting triplets") if v.babies_carried == 3 else
                         T("people_pictures.expecting_baby", "expecting a baby"))

        def member_label(tr, v=v, stage=stage, years=years) -> str:
            text = tr("people_pictures.member_label", "{name} ({sex}, {stage}, {count} {count: one=year | other=years})",
                      name=v.name or tr("people_pictures.unnamed", "Unnamed"), sex=tr(SEXES[v.sex == 1]),
                      stage=tr(stage).lower(), count=years)
            return text + (" " + tr("people_pictures.deceased_mark", "(deceased)") if v.dead else "")
        raw = _villager_name(payload, v.slot)
        tone = _slot_tone(kept, v.slot, v.sex, raw)
        if _slot_tone(kept, v.slot, v.sex, raw, as_kept=True):      # Default/Base Game named too, as VV does
            state.append(T("people_pictures.state_tone", "skin tone {tone}", tone=tones.tone_name(tone)))
        values = dict(name=v.name, sex=T(SEXES[v.sex == 1]), years=years, units=v.age_units, head=v.head, body=v.body)
        detail = (T("people_pictures.member_detail_state", "{name}: {sex}, {years} years ({units} age units), hair and "
                    "face {head}, outfit {body}; {state}.", state=", ".join(state), **values) if state else
                  T("people_pictures.member_detail", "{name}: {sex}, {years} years ({units} age units), hair and face "
                    "{head}, outfit {body}.", **values))
        location = LEFT_HOME if v.left_home else THE_FAMILY
        person = Person(female=v.sex == 1, age=max(0, v.age_units), head=v.head, body=v.body,
                        babies=v.babies_carried if v.pregnant and not v.dead else 0)
        views = ["house", "portrait", "event", "selected"]
        looks: dict[str, Person] = {}
        for k, (generation, place, peep, name) in enumerate(places):
            if k in claimed or name != raw or peep.sex != v.sex or (peep.slot != v.slot and peep.head != v.head):
                continue
            claimed.add(k)
            view = "tree_parent" if place < 2 else "tree_child"
            if view not in views:
                views.append(view)
            looks.setdefault(view, Person(female=peep.sex != 0, age=person.age, head=peep.head, body=peep.body))
        babies = tuple(_slot_tone(kept, s, save.villagers[s].sex, _villager_name(payload, s))
                       if 0 <= s < vf1_save.VILLAGER_SLOTS else 0
                       for s in save.pending_babies[:person.babies])
        out.append(SavedThing(pi.SavedItem(f"member:{v.slot}", member_label(T), location, KIND_MEMBER, detail),
                              person=person, dead=v.dead,
                              views=tuple(views), tree_looks=tuple(looks.items()), tone=tone,
                              baby_tone=babies[0] if babies else 0, baby_tones=babies, english=member_label(E)))
    shown: dict[tuple, list[int]] = {}       # (name, sex, head, body): the items made for them
    for k, (generation, place, peep, name) in enumerate(places):
        if k in claimed:
            continue
        key = (name, peep.sex, peep.head, peep.body)
        view = "tree_parent" if place < 2 else "tree_child"
        tone = _place_tone(kept, generation, place, peep.sex, name, peep.head, peep.body)
        named = _place_tone(kept, generation, place, peep.sex, name, peep.head, peep.body, as_kept=True)
        # the same person only across the step vf1skin.cpp TreePerson links: a child of one generation who is a
        # parent of the next (or the other way), with the same name, sex, head and body; anyone else is their own
        same = next((n for n in shown.get(key, ()) if any(
            g in (generation - 1, generation + 1) and (q < 2) != (place < 2) for g, q in out[n].places)), None)
        if same is not None:
            old = out[same]
            out[same] = SavedThing(old.item, old.person, views=old.views + (() if view in old.views else (view,)),
                                   tree_looks=old.tree_looks + (() if old.tree_look(view) else ((view, old.person),)),
                                   tone=old.tone or tone, places=old.places + ((generation, place),),
                                   english=old.english)
            continue
        female = peep.sex != 0
        where = (T("people_pictures.as_parent", "a parent") if place < 2 else
                 T("people_pictures.as_child", "a child"))
        person = Person(female=peep.sex != 0, age=18 * AGE_UNITS_PER_YEAR, head=peep.head, body=peep.body)
        values = dict(name=peep.name, sex=T(SEXES[female]), where=where, generation=generation, head=peep.head,
                      body=peep.body)
        detail = (T("people_pictures.tree_detail_tone", "{name}: {sex}, in the family tree as {where} of generation "
                    "{generation}; hair and face {head}, outfit {body}; skin tone {tone}. The game draws them only in "
                    "the family tree (it keeps no age for them).", tone=tones.tone_name(tone), **values) if named else
                  T("people_pictures.tree_detail", "{name}: {sex}, in the family tree as {where} of generation "
                    "{generation}; hair and face {head}, outfit {body}. The game draws them only in the family tree "
                    "(it keeps no age for them).", **values))

        def tree_label(tr, peep=peep, female=female, generation=generation) -> str:
            return tr("people_pictures.tree_label", "{name} ({sex}, generation {generation})",
                      name=peep.name or tr("people_pictures.unnamed", "Unnamed"), sex=tr(SEXES[female]),
                      generation=generation)
        shown.setdefault(key, []).append(len(out))
        out.append(SavedThing(pi.SavedItem(f"tree:{generation}:{place}", tree_label(T), TREE_ONLY, KIND_TREE, detail),
                              person=person, views=(view,), tree_looks=((view, person),), tone=tone,
                              places=((generation, place),), english=tree_label(E)))
    fixed = outfit_sidecar(Path(folder), path, payload)
    store = [(False, _gs(payload, GS_INVENTORY + 0x108)), (True, _gs(payload, GS_INVENTORY + 0x10C))]
    for female, picture in store:
        if 0 <= picture < 50:
            def store_label(tr, female=female, picture=picture) -> str:
                return tr("people_pictures.store_label", "{sex} Outfit for sale (outfit {picture})",
                          sex=tr(OUTFIT_SEXES[female]), picture=picture)
            out.append(SavedThing(pi.SavedItem(f"store:{'female' if female else 'male'}", store_label(T),
                                               STORE_AND_TRAY, KIND_OUTFIT,
                                               T("people_pictures.store_detail", "The store's {sex} Outfit: outfit "
                                                 "{picture}.", sex=T(OUTFIT_SEXES[female]), picture=picture)),
                                  outfit=(female, picture), english=store_label(E)))
    for place in range(TRAY_PLACES):
        item = _gs(payload, GS_TOOL_TRAY + place * 8)
        if item not in (MALE_OUTFIT, FEMALE_OUTFIT):
            continue
        female = item == FEMALE_OUTFIT
        own = fixed[place] if fixed is not None else -1
        picture = own if own >= 0 else _gs(payload, GS_INVENTORY + (0x114 if female else 0x110))
        if not 0 <= picture < 50:
            continue
        how = (T("people_pictures.tray_own", "its own picture, kept by the patcher's outfit fix") if own >= 0 else
               T("people_pictures.tray_last", "the last one bought (the stock game shows every outfit of a kind as the "
                 "last one bought)"))

        def tray_label(tr, female=female, place=place, picture=picture) -> str:
            return tr("people_pictures.tray_label", "{sex} Outfit in the tool tray, place {place} (outfit {picture})",
                      sex=tr(OUTFIT_SEXES[female]), place=place + 1, picture=picture)
        out.append(SavedThing(pi.SavedItem(f"tray:{place}", tray_label(T), STORE_AND_TRAY, KIND_OUTFIT,
                                           T("people_pictures.tray_detail", "Tool tray place {place}: a {sex} Outfit, "
                                             "outfit {picture}: {how}.", place=place + 1, sex=T(OUTFIT_SEXES[female]),
                                             picture=picture, how=how)),
                              outfit=(female, picture), english=tray_label(E)))
    return out


# ------------------------------------------------------------------ for the window

# The views (their labels in English: shown with T; a file name keeps the English)
VIEWS = (("house", W("people_pictures.view_house", "In the house")),
         ("portrait", W("people_pictures.view_portrait", "Portrait (the Details, Adoption and Dating screens)")),
         ("event", W("people_pictures.view_event", "Random event picture (head turned)")),
         ("selected", W("people_pictures.view_selected", "House screen's picture of the selected family member "
                        "(facing you)")),
         ("tree_parent", W("people_pictures.view_tree_parent", "Family tree, as a parent")),
         ("tree_child", W("people_pictures.view_tree_child", "Family tree, as a child")),
         ("outfit", W("people_pictures.view_outfit", "Outfit (as the store and the tool tray show it)")))
TREE_VIEWS = ("tree_parent", "tree_child")
PERSON_VIEWS = tuple(v for v, _label in VIEWS if v != "outfit")
# From my save: every picture is offered for everyone (the owner, 2026-12-07: "we should always be able to choose
# all the posings"); the label of a family member's own outfit, and the mark on a way the game never draws them.
SAVED_OUTFIT_LABEL = W("people_pictures.their_outfit", "Their outfit (as the store and the tool tray show it)")
NOT_THEIRS_MARK = W("people_pictures.not_theirs_mark", " - not drawn so for them in this save")


def saved_view_note(thing: SavedThing, view: str) -> str:
    """"" when the game draws this saved family member this way; else what the picture is drawn from (it is still
    drawn: every view the game has is offered for everyone).  Virtual Families draws every age from the same
    sheets (only smaller below 14 and with the older hair and face from 45), so no view lacks art for any age."""
    if thing.person is None or view in thing.views or view == "outfit":
        return ""
    if view in TREE_VIEWS:
        where = (T("people_pictures.as_parent", "a parent") if view == "tree_parent" else
                 T("people_pictures.as_child", "a child"))
        if thing.item.location == TREE_ONLY:
            return T("people_pictures.not_in_tree_as", "The family tree does not have them as {where}: drawn from "
                     "their tree entry's hair and face and outfit.", where=where)
        return T("people_pictures.not_in_tree_as_now", "The family tree does not have them as {where} in this save: "
                 "drawn from their hair and face and outfit now.", where=where)
    return T("people_pictures.only_in_tree", "The game draws them only in the family tree, and the save keeps no age "
             "for them: drawn as an adult (18 years). Make your own draws any age.")


def direction_choices(tr=T) -> list[tuple[int, str]]:
    return [(d, tr("people_pictures.direction", "Direction {number}", number=d + 1)) for d in range(4)]


def head_turn_choices(tr=T) -> list[tuple[int, str]]:
    return [(t, tr("people_pictures.head_turn_front", "Head turn {number} (looking at you)", number=t + 1)
             if t == FRONT_HEAD else tr("people_pictures.head_turn", "Head turn {number}", number=t + 1))
            for t in range(HEAD_TURNS)]


def expression_choices(tr=T) -> list[tuple[int, str]]:
    return [(e, tr("people_pictures.expression", "Expression {number}", number=e + 1)) for e in range(EXPRESSIONS)]


# in English (the window shows direction_choices() and the others, in its language)
DIRECTIONS = tuple(direction_choices(E))
HEAD_TURN_CHOICES = tuple(head_turn_choices(E))
EXPRESSION_CHOICES = tuple(expression_choices(E))
LOOKS = (("game", W("people_pictures.look_game", "As this game folder has them")),
         ("stock", W("people_pictures.look_stock", "Stock game")),
         ("patched", W("people_pictures.look_patched", "Patched (Custom Map/Game Images, Glowing Collectables)")))


def carried_choices(tr=T) -> list[tuple[int, str]]:
    """(villager +0x1358C, label): nothing, then every picture a family member can be drawn carrying
    (carried_things: the 78 of carrying.png, which the patcher's Custom Map/Game Images partly repaints, and the
    72 of collectables_small.png, which Glowing Collectables repaints), the ones the game shows first."""
    things = carried_things(tr)
    out = [(-1, tr("people_pictures.nothing", "Nothing"))]
    out += [(t.value, t.label(tr)) for t in things if t.shown]
    out += [(t.value, t.label(tr)) for t in things if not t.shown]
    return out


def carried_note(value: int) -> str:
    """What the window says about a carried choice ("" for nothing)."""
    thing = carried_thing(value)
    return "" if thing is None else thing.note()


def plan_for(art: Art, spec: dict) -> list[pi.Draw]:
    """The draws of a picture from a spec: {"view": one of VIEWS, "female", "age", "head", "body", "babies",
    "pose", "direction", "head_turn", "shadow", "ghost", "carried", "animation", "expression", "picture"}."""
    view = spec.get("view", "house")
    female = bool(spec.get("female"))
    if view == "outfit":
        return outfit_plan(art, female, int(spec.get("picture", spec.get("body", 0))))
    person = Person(female=female, age=int(spec.get("age", 600)), head=int(spec.get("head", 0)),
                    body=int(spec.get("body", 0)), babies=int(spec.get("babies", 0)))
    if not (0 <= person.head < 50 and 0 <= person.body < 50):
        raise pi.PictureError(T("people_pictures.numbered", "Hair and face and outfit pictures are numbered 0 to "
                                "49."))
    if view == "portrait":
        return portrait_plan(art, person, int(spec.get("expression", 0)))
    if view in ("event", "selected"):
        return event_plan(art, person, facing_you=view == "selected")
    if view in TREE_VIEWS:
        return tree_plan(art, person, child=view == "tree_child")
    house = HouseView(pose=int(spec.get("pose", STANDING_POSE)), direction=int(spec.get("direction", 0)),
                      head_turn=int(spec.get("head_turn", FRONT_HEAD)), shadow=bool(spec.get("shadow", True)),
                      ghost=bool(spec.get("ghost", False)), carried=int(spec.get("carried", -1)),
                      animation=int(spec.get("animation", NO_ANIMATION)))
    return house_plan(art, person, house)


def spec_tones(spec: dict) -> tuple[int, int]:
    """(the family member's tone, the babies' tone), 0 for the game's own: "tone" and "baby_tone" (TONE_SAME:
    the family member's).  The store's outfit is never toned."""
    if spec.get("view", "house") == "outfit":
        return GAMES_OWN, GAMES_OWN
    tone = tone_value(spec.get("tone", GAMES_OWN))
    baby = spec.get("baby_tone", TONE_SAME)
    return tone, tone if baby == TONE_SAME else tone_value(baby)


def render(art: Art, spec: dict) -> pi.Image:
    """A picture from a spec (plan_for), in its tones (spec_tones)."""
    return render_plan(art, plan_for(art, spec), *spec_tones(spec))
