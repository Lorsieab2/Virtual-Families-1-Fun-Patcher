"""Picture Studio (Tools tab -> "Picture Studio..."): the family in a save, and family members you make
yourself, drawn exactly as Virtual Families draws them, saved as transparent PNG pictures.

Laid out as the Fish and Plant Tycoon patcher's Picture Studio (src/picture_studio.py):

* "From my save": the save folder and the family (read only); the family members, at home and those who
  left home, then the outfits in the store and the tool tray, each drawn as the game draws them now (their
  age, hair and face, outfit, a baby on the way); "Save PNG...", "Save all in this group..." and "Save the whole
  family..." (everyone, a folder for each group), as the Virtual Villagers patcher's three.
* "Make your own": a family member from parts (gender, age, hair and face 0-49, outfit 0-49), in the
  house (every pose, direction and head turn, a shadow, as a ghost, carrying something), as the
  portrait, the random event picture, the house screen's picture of the selected family member or in the family
  tree (as a parent or a child), or an outfit as the store shows it; the pictures as this game folder has them, the
  stock game's or the patcher's own; in any skin tone (Skin Tones' ten, whether or not the patch is on).
* "Everything" (the Virtual Villagers patcher's name for the tab): every picture the game has (vf1_game_art), by
  category, with the count of pictures beside each line and a horizontal scroll bar; Find and Show; Save PNG and
  VV's "Save all of this..." (the picked one's group) and "Save all..." (the category chosen beside it, or every
  category: "Virtual Families - <category>"), then "Save all in this group..." and "Save all shown...".
* From my save also lists everyone only in the family tree, and starts at the tone the Skin Tones file keeps.
* Every picture is offered for everyone, always: From my save draws each family member in every view (a way the
  game never draws them in this save is marked so and drawn from what the save has); a choice a picture does not
  use is grayed out with the reason under the choices, never hidden.
* PNGs: transparent, cut to the drawn pixels with a small margin (or none), at the game's size, 2x or 4x
  (crisp), or any width and height (smooth).

* "My pictures" (vf1_my_pictures_tab, vf1_my_pictures): yours in place of one of the game's pictures -- from a
  picture file, text in the game's fonts or another tab's picture, fitted to its size -- kept in the patcher's own
  "My Pictures" folder and put into a modded game folder (its original kept, and put back) only when asked.

The pictures come from the player's own game folder, copied once into "Picture Studio Pictures" beside the
patcher and read from there, as the Virtual Villagers patcher's Picture Studio does (picture_source; "Find game..."
copies them again); no game art ships with the patcher. The art source is one object, pp.Art(folder, look), with
`folder` the copy: an HD source can be one more folder later, never a second renderer. Saves and game folders are
only read. Nothing is written but the PNGs the player saves, the copy and, on My pictures, the pictures kept and
the ones put into (or back in) a modded game folder (never the copy; the copy is made again after).
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import scroll_both
import vf1_game_art as ga
import vf1_long_paths as lp
import vf1_people_pictures as pp
import vf1_picture_image as pi
from vf1_scrollbars import FlowRow, horizontal_bar, open_page_window, window_page, wrap_to_width
from vf1_window_text import E, T, W

TITLE = W("picture_maker.title", "Picture Studio")
PREVIEW = 300                         # the preview's side, in pixels (the Virtual Villagers patcher's)
CHECK = W("picture_maker.check", "Not checked against the game")
SAVE_LOCATIONS = (pp.THE_FAMILY, pp.LEFT_HOME, pp.STORE_AND_TRAY)
# The tabs (My pictures tells the first three apart by their place: vf1_my_pictures_tab.OTHER_TABS)
TAB_SAVE = W("picture_maker.tab_save", "From my save")
TAB_CUSTOM = W("picture_maker.tab_custom", "Make your own")
TAB_ALL = W("picture_maker.tab_all", "Everything")   # the Virtual Villagers patcher's name for the tab
ALL_CATEGORIES = W("picture_maker.every_category", "Every category")
# Everything: which pictures the list shows (read by their place in the list: shown_arts).
SHOW_CHOICES = (W("picture_maker.show_every", "Every picture"),
                W("picture_maker.show_shown", "Only pictures the game shows"),
                W("picture_maker.show_unused", "Only unused pictures"),
                W("picture_maker.show_unchecked", "Only pictures not checked against the game"),
                W("picture_maker.show_patchers", "Only the patcher's own pictures"))
CATEGORY_RANK = {c: k for k, c in enumerate(ga.CATEGORY_ORDER)}


def quick_shrink(image: pi.Image, side: int) -> pi.Image:
    """Every k-th pixel of every k-th row, k the smallest whole step that fits `side` (the preview only; the
    saved PNGs are never shrunk this way)."""
    k = -(-max(image.width, image.height) // side)
    w, h = -(-image.width // k), -(-image.height // k)
    out = pi.Image(w, h)
    stride = image.width * 4
    for y in range(h):
        row = image.data[y * k * stride:(y * k + 1) * stride]
        line = bytearray(w * 4)
        for c in range(4):
            line[c::4] = row[c::4 * k][:w]
        out.data[y * w * 4:(y + 1) * w * 4] = line
    return out


def art_folder(target: Path, art) -> Path:
    """Where Save all puts a picture: a folder for each part of its category."""
    folder = Path(target)
    for part in art.category.split("/"):
        folder = folder / pi.safe_file_name(part)
    return folder


def save_arts(files, arts, target: Path, options: dict, progress=None) -> tuple[int, list[str], int]:
    """Every picture in `arts` drawn and saved as a PNG under `target` (a folder per category); returns (saved,
    the ones not saved with why, how many were blank).  `progress(done, total)` returning False stops it."""
    saved, failed, blank = 0, [], 0
    total = len(arts)
    last_sheet = None
    for k, art in enumerate(arts):
        if progress is not None and not progress(k, total):
            break
        if not art.layers:
            failed.append(T("picture_maker.no_such_picture", "{picture}: the game folder has no such picture",
                            picture=f"{art.category}/{art.title}"))
            continue
        sheets = {getattr(layer, "file", None) for layer in art.layers}
        if last_sheet is not None and not (sheets & last_sheet):
            files.forget()                         # the big sheets are let go once their cells are saved
        last_sheet = sheets
        try:
            image = ga.draw(files, art)
            if image.bbox() is None:
                blank += 1
            folder = art_folder(target, art)
            folder.mkdir(parents=True, exist_ok=True)
            pi.save_png(image, pi.unique_path(folder, pi.safe_file_name(art.title)), **options)
            saved += 1
        except (OSError, pi.PictureError) as exc:
            failed.append(f"{art.category}/{art.title}: {exc}")
    if progress is not None:
        progress(total, total)
    return saved, failed, blank


def export_options(size: str, width: str = "", height: str = "", margin: bool = True) -> dict:
    """picture_image.export's options from the window's choices: "1x" / "2x" / "4x", or "custom" with a
    width and/or height in pixels."""
    options: dict = {"margin": pi.MARGIN if margin else 0}
    if size == "custom":
        def number(text: str) -> int:
            text = str(text or "").strip()
            if not text:
                return 0
            if not text.isdigit() or int(text) <= 0:
                raise pi.PictureError(T("picture_maker.whole_number", "A width or height is a whole number of "
                                        "pixels, 1 or more."))
            return int(text)
        options["size"] = (number(width), number(height))
    else:
        options["scale"] = dict(pi.SIZES).get(size, 1)
    return options


# ------------------------------------------------------------------ where the pictures are read from
# The Virtual Villagers patcher's way (vv_picture_image.py picture_source and build_cache, :903-1142, and its
# Everything tab's copy), as the Virtual Families 2 patcher ports it: the pictures are copied once from the game
# folder (only read) into "Picture Studio Pictures" beside the patcher, and read from there.
NOT_A_GAME_FOLDER = W("picture_maker.not_a_game_folder", "{folder} is not a Virtual Families game folder: its Images "
                      "folder does not have every picture the game draws family members with.")
NONE_FOUND = W("picture_maker.none_found", "The pictures come from your own copy of Virtual Families, and none was "
               "found yet: click \"Find game...\" and pick its game folder (the one with the Images folder).")
NOT_COPIED = W("picture_maker.not_copied", "The pictures could not be copied: {why} They are read from the game "
               "folder while this window is open.")
EVERYTHING_KIND = " (Everything)"
# The two files beside the exe the Everything tab draws (vf1_art_house.LSMAP, vf1_art_sheets: icon.bmp).
EVERYTHING_ROOT_FILES = ("Assets/lsmap.dat", "icon.bmp")


@dataclass(frozen=True)
class Source:
    """Where the pictures are read from: `folder` is the copy in Picture Studio Pictures (made from `copied_from`),
    or the game folder itself when no copy could be made (`problem` says why), or None."""
    folder: Path | None
    copied_from: str = ""
    problem: str = ""


def is_game_folder(folder) -> bool:
    """A Virtual Families game folder: its Images has every picture the game draws family members with (and its
    Assets the drawing table, animpts.dat)."""
    return folder is not None and not pp.Art(folder).problem()


def game_folder_problem(folder: Path | None) -> str:
    return pp.Art(folder).problem()


def _files_under(folder: Path, sub: str) -> list[str]:
    """Every file under folder/sub, as paths relative to `folder` with "/" (only read)."""
    root = Path(folder).joinpath(*sub.split("/"))
    out = []
    if root.is_dir():
        for dirpath, _dirs, names in lp.walk(root):                # never into a link (a junction loops)
            for name in names:
                out.append((Path(dirpath) / name).relative_to(folder).as_posix())
    return sorted(out, key=str.casefold)


def people_required() -> list[str]:
    return [f"Images/{name}" for name in pp.required_files()] + [pp.ANIMPTS.as_posix()]


def people_files(folder: Path) -> list[str]:
    """What the people tabs and the Text tab read from a game folder, beyond people_required(): the stock pictures
    the patcher keeps for the ones it replaced (the "Stock game" look), the font pictures and the game's exe (the
    fonts' glyph tables are in it: vf1_game_fonts.Fonts)."""
    import vf1_game_fonts as gf
    originals = pp.ORIGINALS.as_posix()
    names = people_required() + [f"{originals}/Images/{name}" for name in pp.required_files()]
    names += [f"Images/{name}.png" for name in gf.GAME_FONTS + gf.UNUSED_FONTS] + [gf.EXE_NAME]
    return names


def everything_files(folder: Path) -> list[str]:
    """What the Everything tab reads from a game folder: every file of its Images, and the two beside the exe."""
    return _files_under(folder, "Images") + list(EVERYTHING_ROOT_FILES)


def people_copy() -> Path:
    return pi.cache_root() / pi.GAME_TITLE


def everything_copy() -> Path:
    return pi.cache_root() / pi.EVERYTHING / pi.GAME_TITLE


def copy_problem(exc: pi.CopyFailed) -> str:
    """VV's sentence for a copy that could not be made (vv_picture_studio.py:771-773), with why."""
    if exc.missing:
        shown = ", ".join(exc.missing[:4]) + (" ..." if len(exc.missing) > 4 else "")
        why = T("picture_maker.copy_missing", "{count} file(s) are not in {folder} ({files}).", count=len(exc.missing),
                folder=exc.folder, files=shown)
    else:
        why = T("picture_maker.copy_not_written", "The picture cache could not be written in {folder} ({error}).",
                folder=exc.folder, error=exc.error)
    return T(NOT_COPIED, why=why)


def picture_source(game_folder: Path | None, rebuild: bool = False, everything: bool = False) -> Source:
    """The pictures (VV's picture_source): the copy, when it is whole and was made from this game folder (or no
    game folder is given, or it is not one); else copied now from the game folder; else read from the game folder
    itself, with why. `rebuild`: copied again (Find game..., and after My pictures wrote into the folder).
    `everything`: the Everything tab's copy (every file of Images)."""
    target, kind = (everything_copy(), EVERYTHING_KIND) if everything else (people_copy(), "")
    required = people_required()
    existing = pi.PictureCopy(target, required, kind)
    if is_game_folder(game_folder):
        if existing.ok and not rebuild and pi.same_folder(existing.built_from, game_folder):
            return Source(target, existing.built_from)
        names = everything_files(game_folder) if everything else people_files(game_folder)
        try:
            pi.build_copy(game_folder, names, target, required, kind)
        except pi.CopyFailed as exc:
            return Source(game_folder, "", copy_problem(exc))
        return Source(target, str(game_folder))
    if existing.ok:
        return Source(target, existing.built_from)
    return Source(game_folder)


# Make your own: (spec key, label, choices) -- choices are (value, label) pairs.  tr=E: in English (a file name).
def custom_fields(tr=T) -> list[tuple[str, str, list]]:
    rows = range(50)
    return [
        ("view", tr("picture_maker.field_view", "Picture"), [(k, tr(label)) for k, label in pp.VIEWS]),
        ("female", tr("picture_maker.field_gender", "Gender"), [(True, tr("picture_maker.female", "Female")),
                                                              (False, tr("picture_maker.male", "Male"))]),
        ("age", tr("picture_maker.field_age", "Age"), pp.age_choices(tr)),
        ("head", tr("picture_maker.field_head", "Hair and face"),
         [(k, tr("picture_maker.head_n", "Hair and face {number}", number=k)) for k in rows]),
        ("body", tr("picture_maker.field_body", "Outfit"),
         [(k, tr("picture_maker.outfit_n", "Outfit {number}", number=k)) for k in rows]),
        ("pose", tr("picture_maker.field_pose", "Pose"), pp.pose_choices(tr)),
        ("direction", tr("picture_maker.field_direction", "Direction"), pp.direction_choices(tr)),
        ("head_turn", tr("picture_maker.field_head_turn", "Head turn"), pp.head_turn_choices(tr)),
        ("animation", tr("picture_maker.field_animation", "Animation"), pp.animation_choices(tr)),
        ("expression", tr("picture_maker.field_expression", "Expression"), pp.expression_choices(tr)),
        ("babies", tr("picture_maker.field_babies", "Babies on the way"),
         [(0, tr("picture_maker.babies_none", "None")), (1, tr("picture_maker.babies_one", "One")),
          (2, tr("picture_maker.babies_twins", "Twins")), (3, tr("picture_maker.babies_triplets", "Triplets"))]),
        ("carried", tr("picture_maker.field_carried", "Carrying"), pp.carried_choices(tr)),
        ("shadow", tr("picture_maker.field_shadow", "Shadow"), [(True, tr("picture_maker.shadow", "Shadow")),
                                                              (False, tr("picture_maker.no_shadow", "No shadow"))]),
        ("ghost", tr("picture_maker.field_ghost", "Ghost"),
         [(False, tr("picture_maker.alive", "Alive")),
          (True, tr("picture_maker.ghost_rising", "Ghost (as the game draws one rising)"))]),
        ("look", tr("picture_maker.field_look", "Pictures"), [(k, tr(label)) for k, label in pp.LOOKS]),
        ("tone", tr("picture_maker.field_tone", "Skin tone"), pp.tone_choices(tr=tr)),
        ("baby_tone", tr("picture_maker.field_baby_tone", "Baby's skin tone"), pp.baby_tone_choices(tr=tr)),
    ]


CUSTOM_DEFAULTS = {"view": "house", "female": True, "age": 18 * 20, "head": 0, "body": 0,
                   "pose": pp.STANDING_POSE, "direction": 0, "head_turn": pp.FRONT_HEAD, "expression": 0,
                   "babies": 0, "carried": -1, "shadow": True, "ghost": False, "look": "game",
                   "animation": pp.NO_ANIMATION, "tone": pp.GAMES_OWN, "baby_tone": pp.TONE_SAME}
# Which fields each picture uses (the others are grayed out).
_SCREEN = {"view", "female", "age", "head", "body", "look", "tone"}
USES = {
    "house": {"view", "female", "age", "head", "body", "pose", "direction", "head_turn", "babies", "carried",
              "animation", "shadow", "ghost", "look", "tone", "baby_tone"},
    "portrait": {"view", "female", "age", "head", "body", "expression", "look", "tone"},
    "event": _SCREEN,
    "selected": _SCREEN,
    "tree_parent": _SCREEN - {"age"},          # the family tree keeps no age: never smaller, never older
    "tree_child": _SCREEN - {"age"},
    "outfit": {"view", "female", "body", "look"},
}
# From my save: the drawing choices for a family member (the save keeps no pose and nothing carried).
SAVED_FIELDS = ("view", "pose", "direction", "head_turn", "animation", "carried", "expression", "shadow", "ghost",
                "look", "tone", "baby_tone")
TREE_NOTE = W("picture_maker.tree_note", "The family tree's own frame round the picture is not drawn.")
# Why a choice is grayed out for the picked picture (shown under the choices, never hidden).
_HOUSE_ONLY = {"pose", "direction", "head_turn", "animation", "babies", "carried", "shadow", "ghost", "baby_tone"}


def grey_reasons(spec: dict, enabled: set, keys) -> str:
    """One short line naming each grayed-out choice in `keys` (not in `enabled`) and why."""
    labels = {k: label for k, label, _choices in custom_fields()}
    view = spec.get("view", "house")
    set_by_animation = animation_greys(spec)
    groups: dict[str, list[str]] = {}
    for key in keys:
        if key in enabled or key == "view":
            continue
        if key in set_by_animation:
            why = T("picture_maker.why_animation", "the animation sets it")
        elif view == "outfit":
            why = T("picture_maker.why_outfit", "the outfit picture is the outfit alone")
        elif key == "age" and view in pp.TREE_VIEWS:
            why = T("picture_maker.why_tree_age", "the family tree keeps no age")
        elif key in _HOUSE_ONLY:
            why = T("picture_maker.why_house", "only the house draws it")
        elif key == "expression":
            why = T("picture_maker.why_portrait", "only the portrait has it")
        else:
            why = T("picture_maker.why_unused", "this picture does not use it")
        groups.setdefault(why, []).append(labels.get(key, key))
    if not groups:
        return ""
    return T("picture_maker.grayed_out", "Grayed out: {reasons}.",
             reasons="; ".join(f"{', '.join(names)} ({why})" for why, names in groups.items()))


def view_note(spec: dict) -> str:
    """What the window says about the picked picture's view."""
    view = spec.get("view", "house")
    if view in pp.TREE_VIEWS:
        return T(TREE_NOTE)
    if view == "selected" and pp.event_scale(int(spec.get("age", 0)), True) == 1.0:
        return T("picture_maker.full_size", "The house screen draws a family member this small at full size, not at "
                 "75%.")
    return ""


def tone_note(art: pp.Art, spec: dict) -> str:
    """The skin tone's note: the sheets the Skin Tones patch would draw as they are (not its own masks' files)."""
    tone, baby = pp.spec_tones(spec)
    if not (tone or any(pp.baby_tones(baby, 3))):
        return ""
    try:
        untoned = pp.untoned_sheets(art, pp.plan_for(art, spec))
    except (OSError, pi.PictureError):
        return ""
    if not untoned:
        return ""
    return T("picture_maker.tone_note", "Skin Tones draws {files} as it is (it is not the game's own picture the "
             "patch's skin mask was made from), so the picture does too.",
             files=", ".join(f"Images\\{n}" for n in untoned))


def animation_greys(spec: dict) -> set[str]:
    """The fields an animation sets for itself (grayed out while it is picked): its pose, and its direction when it
    has one of its own (not a walking direction the game picks at random)."""
    animation = spec.get("animation", pp.NO_ANIMATION)
    if animation is None or animation == pp.NO_ANIMATION:
        return set()
    pose, direction = pp.ANIMATIONS[animation]
    return ({"pose"} if pose >= 0 else set()) | ({"direction"} if direction != -2 else set())


def carried_text(spec: dict) -> str:
    """The words under the picture for what is carried and the animation, with the not-checked mark where the
    picture is not the game's own draw."""
    words = []
    if spec.get("view", "house") == "house":
        note = pp.carried_note(spec.get("carried", -1))
        thing = pp.carried_thing(spec.get("carried", -1))
        if thing is not None and not thing.from_game:
            note = f"{T(CHECK)}: {note}"
        if note:
            words.append(note)
        animation = spec.get("animation", pp.NO_ANIMATION)
        if animation is not None and animation != pp.NO_ANIMATION and pp.ANIMATIONS[animation][0] < 0:
            words.append(T("picture_maker.no_own_pose", "{check}: animation {number} has no pose of its own (the game "
                           "never plays it); it is drawn with the pose picked above.", check=T(CHECK),
                           number=animation + 1))
    return " ".join(words)

_open_window: PictureMaker | None = None


def open_window(parent: tk.Misc, *, save_folders=(), game_folders=()) -> PictureMaker:
    """Open (or raise) Picture Studio.  `save_folders` and `game_folders` are the folders offered first; its "?"
    opens its guide in the Virtual Villagers patcher's help window (show_help).  It does not hold the patcher: the
    patcher stays usable while it is open, as the Virtual Villagers patcher's Picture Studio (owner, 2026-12-11)."""
    global _open_window
    try:
        still_open = _open_window is not None and bool(_open_window.window.winfo_exists())
    except tk.TclError:             # its whole Tk is gone, as after the patcher window it belonged to was closed
        still_open = False
    if still_open:
        _open_window.window.deiconify()
        _open_window.window.lift()
        return _open_window
    _open_window = PictureMaker(parent, save_folders=save_folders, game_folders=game_folders)
    return _open_window


class PictureMaker:
    def __init__(self, parent: tk.Misc, *, save_folders=(), game_folders=()) -> None:
        from vf1_tree_editor_tools import tool_fonts
        self.window = tk.Toplevel(parent)
        self.window.title(T(TITLE))
        self.fonts = tool_fonts(self.window)
        screen_w, screen_h = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        # The Virtual Villagers patcher's size (vv_picture_studio.py:218-224), smaller on a small screen.
        width, height = min(1220, screen_w - 60), min(820, screen_h - 110)
        self.window.geometry(f"{width}x{height}")
        self.window.minsize(min(780, width), min(520, height))
        self.window.bind("<Escape>", lambda _e: self.close())
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.save_folders = [Path(f) for f in save_folders]
        self.game_folders = [Path(f) for f in game_folders if f]
        self.game_var = tk.StringVar(master=self.window)
        self.folder_var = tk.StringVar(master=self.window)
        self.slot_var = tk.StringVar(master=self.window)
        self.status_var = tk.StringVar(master=self.window)
        self.size_var = tk.StringVar(master=self.window, value="1x")
        self.width_var = tk.StringVar(master=self.window)
        self.height_var = tk.StringVar(master=self.window)
        self.margin_var = tk.BooleanVar(master=self.window, value=True)
        self.slots: list[pp.Slot] = []
        self.things: list[pp.SavedThing] = []
        self.thing_nodes: dict[str, pp.SavedThing] = {}
        self.shown: dict[str, pi.Image] = {}
        self.arts: dict[str, pp.Art] = {}             # look -> the art of the pictures read now (self.source)
        self.source = Source(None)                    # where the people's pictures are read from
        self.everything_source = Source(None)         # where the Everything tab's are
        self.copy_failed: dict[str, str] = {}         # game folder -> why its pictures could not be copied
        self.everything_failed: dict[str, str] = {}
        self.everything_rebuild = False               # Find game...: the Everything tab copies again when shown
        self.catalogue_folder: Path | None = None
        self.quiet = False                            # tests: messages are kept, not shown
        self.asked: list[str] = []                    # tests: the Yes/No questions asked while quiet
        self.answer = True                            # tests: the reply to them
        self.last_message = ""
        self._build()
        self._fill_games()
        self._fill_folders()

    # ---------------------------------------------------------------- layout
    def _scrolling(self) -> ttk.Frame:
        """The frame everything goes in: it scrolls both ways once the window is smaller than it (scroll bars
        at the right and the bottom, the wheel scrolls up and down), and fills the window when it is bigger."""
        holder = ttk.Frame(self.window)
        holder.pack(fill="both", expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0,
                           background=ttk.Style(self.window).lookup("TFrame", "background") or "#f0f0f0")
        # Both bars always shown (the owner, 2026-12-12), grayed while the page fits.
        down = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=canvas.yview)
        across = scroll_both.AlwaysScrollbar(holder, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        frame = ttk.Frame(canvas, padding=12)
        item = canvas.create_window((0, 0), window=frame, anchor="nw")

        def fit(_event=None) -> None:
            width = max(frame.winfo_reqwidth(), canvas.winfo_width())
            height = max(frame.winfo_reqheight(), canvas.winfo_height())
            canvas.itemconfigure(item, width=width, height=height)
            canvas.configure(scrollregion=(0, 0, width, height))

        def wheel(event) -> None:
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        frame.bind("<Configure>", fit)
        canvas.bind("<Configure>", fit)
        self.window.bind("<MouseWheel>", wheel, add="+")
        self.scroll_canvas = canvas
        return frame

    def _build(self) -> None:
        outer = self._scrolling()
        self.outer = outer
        # One row, as the Virtual Villagers patcher's top row (vv_picture_studio.py:258-273): the save folder and the
        # family, then the game folder with "Find game...", and "?"; it wraps onto a second line when narrow.
        top = FlowRow(outer)
        top.pack(fill="x")
        saves = top.add(ttk.Frame(top))
        ttk.Label(saves, text=T("picture_maker.save_folder", "Save folder:"), font=self.fonts["text"]).pack(side="left")
        self.folder_box = ttk.Combobox(saves, textvariable=self.folder_var, state="readonly", width=34)
        self.folder_box.pack(side="left", padx=(4, 4))
        self.folder_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_slots())
        ttk.Button(saves, text=T("picture_maker.choose", "Choose..."), command=self.choose_save_folder).pack(
            side="left")
        family = top.add(ttk.Frame(top), gap=12)
        ttk.Label(family, text=T("picture_maker.family", "Family:"), font=self.fonts["text"]).pack(side="left")
        self.slot_box = ttk.Combobox(family, textvariable=self.slot_var, state="readonly", width=26)
        self.slot_box.pack(side="left", padx=(4, 0))
        self.slot_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_save_list())
        game = top.add(ttk.Frame(top), gap=12)
        ttk.Label(game, text=T("picture_maker.game_folder", "Game folder:"), font=self.fonts["text"]).pack(
            side="left")
        self.game_box = ttk.Combobox(game, textvariable=self.game_var, width=30)
        self.game_box.pack(side="left", padx=(4, 4))
        self.game_box.bind("<<ComboboxSelected>>", lambda _e: self._game_changed())
        self.game_box.bind("<Return>", lambda _e: self._game_changed())
        self.find_button = ttk.Button(game, text=T("picture_maker.find_game", "Find game..."), command=self.find_game)
        self.find_button.pack(side="left")
        self.help_button = top.add(ttk.Button(top, text="?", width=2, command=self.show_help), gap=12)
        wrap_to_width(ttk.Label(outer, textvariable=self.status_var, foreground="#245a9a", justify="left",
                                font=self.fonts["text"])).pack(fill="x", pady=(6, 0))

        # The PNG sizes in their own box, as the Virtual Villagers patcher's "PNG pictures" (vv_picture_studio.py:
        # 276-285).
        options = ttk.LabelFrame(outer, text=T("picture_maker.png_pictures", "PNG pictures"), padding=(10, 4))
        options.pack(fill="x", pady=(6, 0))
        sizes = FlowRow(options, gap=4)
        sizes.pack(fill="x")
        sizes.add(ttk.Label(sizes, text=T("picture_maker.size", "Size:")))
        for label, value in ((T("picture_maker.game_size", "Game size"), "1x"), ("2x", "2x"), ("4x", "4x")):
            sizes.add(ttk.Radiobutton(sizes, text=label, value=value, variable=self.size_var))
        custom = sizes.add(ttk.Frame(sizes))
        ttk.Radiobutton(custom, text=T("picture_maker.custom_size", "Custom:"), value="custom",
                        variable=self.size_var).pack(side="left")
        ttk.Entry(custom, textvariable=self.width_var, width=6).pack(side="left", padx=(2, 0))
        ttk.Label(custom, text="x").pack(side="left", padx=2)
        ttk.Entry(custom, textvariable=self.height_var, width=6).pack(side="left")
        ttk.Label(custom, text=T("picture_maker.px", "px")).pack(side="left", padx=(2, 0))
        sizes.add(ttk.Checkbutton(sizes, text=T("picture_maker.small_clear_margin", "Small clear margin"),
                                  variable=self.margin_var), gap=12)

        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="both", expand=True, pady=(8, 0))
        self._build_save_tab()
        self._build_custom_tab()
        import vf1_game_text                          # the Text tab (the Tools tab's "Game Text..." opens it)
        vf1_game_text.add_tab(self, self.notebook)
        self._build_all_tab()
        import vf1_my_pictures_tab
        vf1_my_pictures_tab.add_tab(self)
        self.my_pictures.fill()
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._tab_shown())
        self.my_pictures.watch_tabs()
        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(8, 0))
        ttk.Button(bottom, text=T("picture_maker.close", "Close"), command=self.close).pack(side="right")

    def show_help(self) -> tk.Toplevel:
        """The "?" guide, in the Virtual Villagers patcher's help window (vv_picture_studio.py show_help): the title,
        the lines in a read-only text with a scroll bar, Close; Esc closes it."""
        import vf1_how_to_use
        guide = vf1_how_to_use.guide("picture_maker")
        window = tk.Toplevel(self.window)
        window.title(T("picture_maker.how_to_use", "How to use: {title}", title=guide.title))
        window.transient(self.window)
        # The window's page, both scroll bars always shown, and resizable (the owner, 2026-12-12); the text has its own.
        frame = window_page(window, padding=16)
        wrap_to_width(ttk.Label(frame, text=guide.title, font=("Segoe UI", 11, "bold"), justify="left")).pack(
            fill="x", pady=(0, 8))
        ttk.Button(frame, text=T("picture_maker.close", "Close"), command=window.destroy).pack(side="bottom",
                                                                                              anchor="e", pady=(6, 0))
        rows = max(10, min(30, (window.winfo_screenheight() - 200) // 17))
        body, text = scroll_both.scrolled(frame, tk.Text, width=82, height=rows, wrap="word", font=("Segoe UI", 9),
                                          relief="flat", borderwidth=0,
                                          background=ttk.Style(window).lookup("TFrame", "background") or "#f0f0f0")
        body.pack(fill="both", expand=True)
        text.insert("1.0", "\n\n".join(([guide.warning] if guide.warning else []) + list(guide.lines)))
        text.configure(state="disabled")
        window.help_text = text
        window.bind("<Escape>", lambda _e: window.destroy())
        open_page_window(window, frame)
        return window

    def close(self) -> None:
        global _open_window
        if _open_window is self:
            _open_window = None
        if hasattr(self, "text_tab"):
            self.text_tab.close()
        if self.window.winfo_exists():
            self.window.destroy()

    def _preview_pane(self, parent) -> dict:
        pane = ttk.Frame(parent, padding=(10, 0))
        canvas = tk.Canvas(pane, width=PREVIEW, height=PREVIEW, highlightthickness=1, highlightbackground="#c0c0c0",
                           background="#ffffff")
        canvas.pack(anchor="n")
        info = ttk.Label(pane, text="", wraplength=PREVIEW, justify="left", font=self.fonts["text"])
        info.pack(anchor="w", pady=(6, 0))
        return {"pane": pane, "canvas": canvas, "info": info}

    def _combo(self, parent, row: int, key: str, label: str, choices: list, value, on_change) -> dict:
        ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky="w", pady=2)
        box = ttk.Combobox(parent, values=[c[1] for c in choices], state="readonly", width=46)
        box.grid(row=row, column=1, sticky="w", padx=(6, 0), pady=2)
        values = [c[0] for c in choices]
        box.current(values.index(value) if value in values else 0)
        box.bind("<<ComboboxSelected>>", lambda _e: on_change())
        longest = max(len(c[1]) for c in choices)
        if longest > 46:                              # the list opens wide enough for its longest line
            def widen(box=box, longest=longest) -> None:
                try:
                    popdown = box.tk.call("ttk::combobox::PopdownWindow", box)
                    box.tk.call(f"{popdown}.f.l", "configure", "-width", longest + 2)
                except tk.TclError:
                    pass
            box.configure(postcommand=widen)
        return {"box": box, "choices": choices}

    @staticmethod
    def _value(entry: dict):
        index = entry["box"].current()
        choices = entry["choices"]
        return choices[index][0] if 0 <= index < len(choices) else choices[0][0]

    # ---------------------------------------------------------------- From my save
    def _build_save_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text=T(TAB_SAVE))
        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        style = ttk.Style(self.window)
        style.configure("Picture.Treeview", font=self.fonts["text"],
                        rowheight=int(self.fonts["text"].metrics("linespace") * 1.35))
        self.save_tree = ttk.Treeview(left, columns=("what",), show="tree headings", selectmode="browse", height=18,
                                      style="Picture.Treeview")
        self.save_tree.heading("#0", text=T("picture_maker.in_the_save", "In the save"))
        self.save_tree.heading("what", text=T("picture_maker.kind", "Kind"))
        self.save_tree.column("#0", width=380)
        self.save_tree.column("what", width=110, stretch=False)
        scroll = scroll_both.AlwaysScrollbar(left, orient="vertical", command=self.save_tree.yview)
        self.save_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.save_tree.pack(side="left", fill="both", expand=True)
        self.save_hbar = horizontal_bar(self.save_tree)
        self.save_tree.bind("<<TreeviewSelect>>", lambda _e: self._picked_saved())
        right = ttk.Frame(tab)
        right.pack(side="left", fill="y")
        self.save_preview = self._preview_pane(right)
        self.save_preview["pane"].pack(fill="x")
        ways = ttk.Frame(right, padding=(10, 6))
        ways.pack(fill="x")
        fields = {k: (label, choices) for k, label, choices in custom_fields()}
        self.saved_boxes = {}
        for row, key in enumerate(SAVED_FIELDS):
            label, choices = fields[key]
            default = CUSTOM_DEFAULTS[key]
            if key == "view":
                choices = [c if c[0] != "outfit" else ("outfit", T(pp.SAVED_OUTFIT_LABEL)) for c in choices]
            if key == "ghost":
                choices = [(None, T("picture_maker.ghost_as_saved", "As the save has them (a deceased one as a "
                                    "ghost)")), (False, T("picture_maker.alive", "Alive")),
                           (True, T("picture_maker.ghost", "Ghost"))]
                default = None
            if key == "tone":
                choices, default = pp.tone_choices(saved=True), pp.TONE_SAVED
            if key == "baby_tone":
                choices, default = pp.baby_tone_choices(saved=True), pp.TONE_SAVED
            self.saved_boxes[key] = self._combo(ways, row, key, label, choices, default, self._show_saved)
        self.saved_views = list(self.saved_boxes["view"]["choices"])
        self.saved_greys = ttk.Label(ways, text="", wraplength=480, justify="left", foreground="#555555")
        self.saved_greys.grid(row=len(SAVED_FIELDS), column=0, columnspan=2, sticky="w", pady=(6, 0))
        # The three in one row, as the Virtual Villagers patcher's "Save PNG...", "Save all in this group..." and
        # "Save the whole village..." (vv_picture_studio.py:510-513).
        buttons = ttk.Frame(right, padding=(10, 6))
        buttons.pack(fill="x")
        ttk.Button(buttons, text=T("picture_maker.save_png", "Save PNG..."), command=lambda: self.save_png("save")).pack(
            side="left")
        ttk.Button(buttons, text=T("picture_maker.save_group", "Save all in this group..."),
                   command=self.save_all).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text=T("picture_maker.save_family", "Save the whole family..."),
                   command=self.save_family).pack(side="left", padx=(6, 0))

    def _fill_games(self) -> None:
        seen, values = set(), []
        for folder in self.game_folders:
            key = str(folder).casefold()
            if key not in seen and (folder / pp.ANIMPTS).is_file():
                seen.add(key)
                values.append(str(folder))
        self.game_box.configure(values=values)
        if values and not self.game_var.get():
            self.game_var.set(values[0])
        self._game_changed()

    def find_game(self, chosen: str | None = None) -> str:
        """"Find game...": pick a game folder; its pictures are copied into Picture Studio Pictures (the game folder
        is only read), as the Virtual Villagers patcher's find_game (vv_picture_studio.py:748-775): a folder that is
        not the game's is refused, and a copy that cannot be made is said (the pictures are then read from the game
        folder). Returns "" or what was said."""
        if chosen is None:
            chosen = filedialog.askdirectory(parent=self.window, title=T("picture_maker.choose_game_title",
                                                                         "Choose your Virtual Families game folder"))
        if not chosen:
            return ""
        folder = Path(chosen)
        if folder.name.lower() == "images":
            folder = folder.parent
        if not is_game_folder(folder):
            result = T(NOT_A_GAME_FOLDER, folder=folder)
            self._tell("warning", result)
            return result
        self.everything_rebuild = True                # the Everything tab copies from this folder when next shown
        source = picture_source(folder, rebuild=True)
        self.copy_failed.pop(str(folder), None)
        if source.problem:
            self.copy_failed[str(folder)] = source.problem
            self._tell("warning", source.problem)
        self.game_folders.insert(0, folder)
        self.game_var.set(str(folder))
        self._fill_games()                            # _game_changed: the copy just made is used
        return source.problem

    def game_folder(self) -> Path | None:
        """The game folder chosen at the top (only read, but by My pictures; never Picture Studio's own copy)."""
        text = self.game_var.get().strip().strip('"')
        if not text:
            return None
        folder = Path(text)
        return folder.parent if folder.name.lower() == "images" else folder

    def art(self, look: str = "game") -> pp.Art:
        """The pictures as `look` has them, read from where self.source says (the copy, as a rule)."""
        if look not in self.arts:
            self.arts[look] = pp.Art(self.source.folder, look)
        return self.arts[look]

    def _read_source(self) -> None:
        """Where the pictures come from for the game folder chosen (picture_source); a folder whose copy failed is
        read directly, without trying again until Find game..."""
        folder = self.game_folder()
        failed = self.copy_failed.get(str(folder)) if folder is not None else None
        if failed is not None and is_game_folder(folder):
            self.source = Source(folder, "", failed)
        else:
            self.source = picture_source(folder)
            if self.source.problem and folder is not None:
                self.copy_failed[str(folder)] = self.source.problem
        self.arts = {}

    def _game_changed(self) -> None:
        self._read_source()
        self._refresh_pictures()
        if hasattr(self, "my_pictures"):
            self.my_pictures.fill()

    def copy_again(self) -> None:
        """After My pictures wrote into the game folder: its pictures are copied again, so what is drawn is what
        the folder has now."""
        folder = self.game_folder()
        if folder is None or not pi.same_folder(self.source.copied_from, folder):
            return
        self.source = picture_source(folder, rebuild=True)
        if self.source.problem:
            self.copy_failed[str(folder)] = self.source.problem
        self.arts = {}
        self.everything_rebuild = True
        self._refresh_pictures()

    def _status(self) -> None:
        folder = self.game_folder()
        art = self.art()
        words = []
        if folder is not None and not is_game_folder(folder):
            words.append(T(NOT_A_GAME_FOLDER, folder=folder))
        if art.problem():
            if folder is None:
                words.append(T(NONE_FOUND))
        else:
            patched = art.patched_files()
            if patched:
                names = T(pp.PATCHER_ART[patched[0]][1])
                for n in patched[1:]:
                    names = T("picture_maker.and", "{first} and {second}", first=names, second=T(pp.PATCHER_ART[n][1]))
                look = T("picture_maker.patched_pictures", "This game folder has the patcher's own {patches} "
                         "pictures; From my save shows them, as the game does.", patches=names)
            else:
                look = T("picture_maker.stock_pictures", "This game folder has the stock pictures.")
            if self.source.copied_from:
                words.append(T("picture_maker.pictures_copied_from", "Pictures from {folder}, copied into Picture "
                               "Studio Pictures. {look}", folder=self.source.copied_from, look=look))
            else:
                words.append(T("picture_maker.pictures_from", "Pictures from {folder}. {look}", folder=art.folder,
                               look=look))
        if self.source.problem:
            words.append(self.source.problem)
        self.status_var.set(" ".join(words))

    def _refresh_pictures(self) -> None:
        """Everything drawn again from the pictures read now."""
        self._status()
        if hasattr(self, "save_tree"):
            self._show_saved()
            self._show_custom()
        if hasattr(self, "text_tab"):
            self.text_tab.load_fonts(again=True)
        if hasattr(self, "all_tree"):
            self.catalogue = None
            self._all_tab_shown()

    def _fill_folders(self) -> None:
        values = [str(f) for f in self.save_folders]
        self.folder_box.configure(values=values)
        if values and not self.folder_var.get():
            self.folder_box.current(0)
        self._fill_slots()

    def choose_save_folder(self, chosen: str | None = None) -> None:
        if chosen is None:
            chosen = filedialog.askdirectory(parent=self.window, title=T("picture_maker.choose_save_title",
                                                                         "Choose a Virtual Families save folder"))
        if not chosen:
            return
        self.save_folders.insert(0, Path(chosen))
        self.folder_var.set("")
        self._fill_folders()

    def current_folder(self) -> Path | None:
        text = self.folder_var.get()
        return Path(text) if text else None

    def _fill_slots(self) -> None:
        folder = self.current_folder()
        self.slots = pp.save_slots(folder) if folder is not None else []
        self.slot_box.configure(values=[T("picture_maker.save_slot", "Save {number}: {family}", number=s.slot,
                                          family=s.family) for s in self.slots])
        if self.slots:
            self.slot_box.current(0)
        else:
            self.slot_var.set("")
        self._fill_save_list()

    def current_slot(self) -> pp.Slot | None:
        index = self.slot_box.current()
        return self.slots[index] if 0 <= index < len(self.slots) else None

    def _fill_save_list(self) -> None:
        tree = self.save_tree
        tree.delete(*tree.get_children())
        self.things, self.thing_nodes = [], {}
        self.group_locations: dict[str, str] = {}          # a group's node -> its location (save_all)
        self.shown.pop("save", None)                       # the last save's picture is not this one's
        self.save_preview["canvas"].delete("all")
        slot = self.current_slot()
        info = self.save_preview["info"]
        if slot is None:
            info.configure(text=T("picture_maker.pick_save", "Pick a save folder and a family to see who is in it."),
                           foreground="")
            return
        try:
            self.things = pp.saved_things(self.current_folder(), slot.slot)
        except Exception as exc:                 # an unreadable save is said, never raised
            info.configure(text=T("picture_maker.save_not_read", "The save could not be read: {error}", error=exc),
                           foreground="#a01010")
            return
        groups: dict[str, str] = {}
        for thing in self.things:
            parent = groups.get(thing.item.location)
            if parent is None:
                parent = tree.insert("", "end", text=T(thing.item.location), open=True)
                groups[thing.item.location] = parent
                self.group_locations[parent] = thing.item.location
            node = tree.insert(parent, "end", text=thing.item.label, values=(T(thing.item.kind),))
            self.thing_nodes[node] = thing
        if not any(t.person for t in self.things):
            info.configure(text=T("picture_maker.no_members", "This save has no family members to draw (a family is "
                                  "started in the game)."), foreground="")
        else:                                    # nothing picked first, as the Virtual Villagers patcher's
            info.configure(text=T("picture_maker.click_someone", "Click someone to see them as the game draws them."),
                           foreground="")

    def selected_thing(self) -> pp.SavedThing | None:
        selection = self.save_tree.selection()
        return self.thing_nodes.get(selection[0]) if selection else None

    def _picked_saved(self) -> None:
        """A family member picked: every picture is offered for everyone, always (the house, the portrait, the
        random event picture, the house screen's picture, the family tree as a parent and as a child, and their
        outfit); a way the game never draws them in this save is marked so, and drawn from what the save has."""
        thing = self.selected_thing()
        entry = self.saved_boxes["view"]
        if thing is not None and thing.person is not None:
            current = self._value(entry)
            entry["box"].configure(values=[label + (T(pp.NOT_THEIRS_MARK) if pp.saved_view_note(thing, key) else "")
                                           for key, label in self.saved_views])
            keys = [c[0] for c in self.saved_views]
            entry["box"].current(keys.index(current) if current in keys else 0)
        self._show_saved()

    def saved_spec(self, thing: pp.SavedThing) -> dict:
        if thing.outfit is not None:
            return {"view": "outfit", "female": thing.outfit[0], "picture": thing.outfit[1]}
        p = thing.person
        spec = {k: self._value(b) for k, b in self.saved_boxes.items()}
        if spec["ghost"] is None:
            spec["ghost"] = thing.dead          # the save keeps no ghost: the look of one rising
        if spec["view"] in pp.TREE_VIEWS and thing.tree_look(spec["view"]) is not None:
            p = thing.tree_look(spec["view"])   # the tree draws that entry's own sex, head and body
        if spec["tone"] == pp.TONE_SAVED:
            spec["tone"] = thing.tone
        if spec["baby_tone"] == pp.TONE_SAVED:
            spec["baby_tone"] = thing.baby_tones      # each baby on the way in their own tone, as the game draws them
        spec.update({"female": p.female, "age": p.age, "head": p.head, "body": p.body, "babies": p.babies})
        return spec

    def set_saved(self, **values) -> None:
        """Pick values in From my save (the tests)."""
        for key, value in values.items():
            entry = self.saved_boxes[key]
            entry["box"].current([c[0] for c in entry["choices"]].index(value))
        self._show_saved()

    def render_thing(self, thing: pp.SavedThing) -> pi.Image:
        spec = self.saved_spec(thing)
        return pp.render(self.art(spec.get("look", "game")), spec)

    def _show_saved(self) -> None:
        thing = self.selected_thing()
        if thing is None:
            return
        chosen = {k: self._value(b) for k, b in self.saved_boxes.items()}
        uses = (USES[chosen["view"]] | {"ghost"}) - animation_greys(chosen)
        if chosen["view"] not in ("house",):
            uses -= {"ghost"}
        for key, entry in self.saved_boxes.items():
            entry["box"].configure(state="readonly" if thing.person is not None and key in uses else "disabled")
        self.saved_greys.configure(text=grey_reasons(chosen, uses, SAVED_FIELDS) if thing.person is not None
                                   else T("picture_maker.only_outfits", "The outfits in the store and the tool tray "
                                          "are drawn only as outfits."))
        text = thing.item.detail
        if thing.person is not None:
            spec = self.saved_spec(thing)
            extra = " ".join(w for w in (pp.saved_view_note(thing, chosen["view"]), carried_text(spec),
                                         view_note(spec), tone_note(self.art(spec.get("look", "game")), spec)) if w)
            text += f" {extra}" if extra else ""
        if thing.dead and chosen["view"] == "house":
            text += " " + T("picture_maker.deceased_check", "{check}: how the game shows a deceased family member "
                            "when this save is opened (shown here as the ghost the game draws when one dies).",
                            check=T(CHECK))
        if thing.person is not None and chosen["view"] == "house":
            text += " " + T("picture_maker.no_pose_saved", "The save keeps no pose and nothing carried: pick them "
                            "below.")
        self._render_into("save", self.save_preview, lambda: self.render_thing(thing), text, thing.item.label)

    def _render_into(self, which: str, preview: dict, make, text: str, name: str = "") -> None:
        self.window.configure(cursor="watch")
        self.window.update_idletasks()
        try:
            image = make()
        except Exception as exc:
            self.shown.pop(which, None)
            if name:                             # the Virtual Villagers patcher's sentences (vv_picture_studio.py)
                said = T("picture_maker.name_cannot_be_drawn", "{name}: this cannot be drawn ({error}).", name=name,
                         error=exc)
            else:
                said = T("picture_maker.cannot_draw", "This cannot be drawn: {error}", error=exc)
            self._show(preview, None, said)
            return
        finally:
            self.window.configure(cursor="")
        self.shown[which] = image
        self._show(preview, image, text)

    def _show(self, preview: dict, image: pi.Image | None, text: str) -> None:
        canvas = preview["canvas"]
        canvas.delete("all")
        preview["info"].configure(text=text, foreground="" if image is not None else "#a01010")
        if image is None:
            return
        shown = image.cropped(pi.MARGIN)
        if max(shown.width, shown.height) > 2 * PREVIEW:
            shown = quick_shrink(shown, PREVIEW)       # a big picture (the yard, a screen) shown quickly
        factor =max(1, min(4, PREVIEW // max(shown.width, shown.height, 1)))
        board = shown.on_checks()
        photo = board.photo(tk, self.window, max_side=PREVIEW)
        if factor > 1 and max(shown.width, shown.height) * factor <= PREVIEW:
            photo = photo.zoom(factor)
        canvas.create_image(PREVIEW // 2, PREVIEW // 2, image=photo)
        canvas.photo = photo

    # ---------------------------------------------------------------- Make your own
    def _build_custom_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text=T(TAB_CUSTOM))
        left = ttk.Frame(tab, padding=(4, 4))
        left.pack(side="left", fill="both", expand=True)
        self.custom_boxes = {}
        for row, (key, label, choices) in enumerate(custom_fields()):
            self.custom_boxes[key] = self._combo(left, row, key, label, choices, CUSTOM_DEFAULTS[key],
                                                 self._show_custom)
        ttk.Label(left, text=" ".join((
            T("picture_maker.help_ages", "Ages: the game draws everyone under 14 a little smaller each year younger, "
              "and from 45 with the older hair and face pictures; the stage names are the patcher's."),
            T("picture_maker.help_direction", "A walking step's direction picks its column; the direction also puts "
              "what is carried behind (1 and 4) or in front (2 and 3)."),
            T("picture_maker.help_animation", "An animation sets the pose and direction the game gives it, and five "
              "of them draw what is carried (and the babies on the way) 10 or 20 pixels lower."),
            T("picture_maker.help_carrying", "Carrying lists every picture a family member can be drawn holding: the "
              "ones the game shows first, then the ones it never shows."),
            T("picture_maker.help_views", "The random event picture and the house screen's picture of the selected "
              "family member are the game's other whole-body draw (head turned, or facing you at 75%); the family "
              "tree draws a parent full size and a child at 60%, inside its frame's rounded window, from its sex, "
              "hair and face and outfit only."),
            T("picture_maker.help_tones", "Skin tone recolors the skin as the Skin Tones patch does (offered "
              "whether or not the patch is on); Baby's skin tone is the babies on the way's, the one baby the game "
              "draws held (each twin or triplet in their own tone in From my save)."))),
                  wraplength=480, justify="left", foreground="#555555").grid(
            row=len(self.custom_boxes), column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Label(left, text=T("picture_maker.check_help", "{check}: whether the game itself ever shows a given pose "
                               "with a given head turn or a given thing with a given animation (it picks them as "
                               "family members move about).", check=T(CHECK)),
                  wraplength=480, justify="left", foreground="#a05000").grid(
            row=len(self.custom_boxes) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.custom_greys = ttk.Label(left, text="", wraplength=480, justify="left", foreground="#555555")
        self.custom_greys.grid(row=len(self.custom_boxes) + 2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        right = ttk.Frame(tab)
        right.pack(side="left", fill="y")
        self.custom_preview = self._preview_pane(right)
        self.custom_preview["pane"].pack(fill="x")
        buttons = ttk.Frame(right, padding=(10, 6))
        buttons.pack(fill="x")
        ttk.Button(buttons, text=T("picture_maker.save_png", "Save PNG..."),
                   command=lambda: self.save_png("custom")).pack(anchor="w")

    def custom_spec(self) -> dict:
        spec = {k: self._value(b) for k, b in self.custom_boxes.items()}
        spec["picture"] = spec["body"]
        return spec

    def set_custom(self, **values) -> None:
        """Pick values in Make your own (the tests, and the window itself)."""
        for key, value in values.items():
            entry = self.custom_boxes[key]
            entry["box"].current([c[0] for c in entry["choices"]].index(value))
        self._show_custom()

    def _show_custom(self) -> None:
        if not hasattr(self, "custom_boxes"):
            return
        spec = self.custom_spec()
        uses = USES[spec["view"]] - animation_greys(spec)
        for key, entry in self.custom_boxes.items():
            entry["box"].configure(state="readonly" if key in uses else "disabled")
        if hasattr(self, "custom_greys"):
            self.custom_greys.configure(text=grey_reasons(spec, uses, self.custom_boxes))
        note ="" if spec["look"] == "game" else (
            T("picture_maker.stock_note", "Stock pictures (the patcher's backups of the ones it replaced).")
            if spec["look"] == "stock"
            else T("picture_maker.patched_note", "The patcher's own pictures for what is carried."))
        note = " ".join(w for w in (note, carried_text(spec), view_note(spec), tone_note(self.art(spec["look"]), spec))
                        if w)
        self._render_into("custom", self.custom_preview, lambda: pp.render(self.art(spec["look"]), spec), note)

    # ---------------------------------------------------------------- Everything
    def _build_all_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text=T(TAB_ALL))
        self.all_tab = tab
        self.catalogue: ga.Catalogue | None = None
        self.catalogue_files: ga.GameFiles | None = None
        self.all_nodes: dict[str, ga.Art] = {}
        self.all_groups: dict[str, str] = {}           # tree node -> category path
        self.all_pending: dict[str, list] = {}         # a group node's pictures not yet put in the tree
        self.search_var = tk.StringVar(master=self.window)
        self.show_var = tk.StringVar(master=self.window, value=T(SHOW_CHOICES[0]))
        self.whole_var = tk.BooleanVar(master=self.window, value=False)
        self.all_count_var = tk.StringVar(master=self.window)
        self.category_var = tk.StringVar(master=self.window, value=T(ALL_CATEGORIES))
        self.categories: list[str] = []                # the category box's choices after "Every category"
        self.cancel_saving = False
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Label(top, text=T("picture_maker.find_label", "Find:")).pack(side="left")
        search = ttk.Entry(top, textvariable=self.search_var, width=34)
        search.pack(side="left", padx=(4, 8))
        search.bind("<Return>", lambda _e: self._fill_all())
        ttk.Button(top, text=T("picture_maker.find", "Find"), command=self._fill_all).pack(side="left")
        ttk.Label(top, text=T("picture_maker.show", "Show:")).pack(side="left", padx=(12, 4))
        self.show_box = ttk.Combobox(top, textvariable=self.show_var, values=[T(c) for c in SHOW_CHOICES],
                                     state="readonly", width=34)
        self.show_box.pack(side="left")
        self.show_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_all())
        ttk.Label(top, textvariable=self.all_count_var, foreground="#555555").pack(side="left", padx=(12, 0))
        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True, pady=(6, 0))
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        # As the Virtual Villagers patcher's Everything list (vv_picture_studio_everything.py:58-67): the count of
        # pictures beside each line, and a horizontal scroll bar for the long names.
        self.all_tree = ttk.Treeview(left, columns=("count",), show="tree headings", selectmode="browse", height=18,
                                     style="Picture.Treeview")
        self.all_tree.heading("#0", text=T("picture_maker.what_the_game_draws", "What the game draws"))
        self.all_tree.heading("count", text=T("picture_maker.pictures_heading", "Pictures"))
        self.all_tree.column("#0", width=400)
        self.all_tree.column("count", width=70, stretch=False, anchor="e")
        scroll = scroll_both.AlwaysScrollbar(left, orient="vertical", command=self.all_tree.yview)
        self.all_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.all_tree.pack(side="left", fill="both", expand=True)
        self.all_hbar = horizontal_bar(self.all_tree)
        self.all_tree.bind("<<TreeviewOpen>>", lambda _e: self._open_group(self.all_tree.focus()))
        self.all_tree.bind("<<TreeviewSelect>>", lambda _e: self._show_all())
        right = ttk.Frame(body)
        right.pack(side="left", fill="y")
        self.all_preview = self._preview_pane(right)
        self.all_preview["pane"].pack(fill="x")
        buttons = ttk.Frame(right, padding=(10, 6))
        buttons.pack(fill="x")
        ttk.Checkbutton(buttons, text=T("picture_maker.whole_size", "Keep the picture's whole size (do not cut to "
                                        "the drawn pixels)"), variable=self.whole_var).pack(anchor="w")
        # The Virtual Villagers patcher's two rows (vv_picture_studio_everything.py:79-87), then this patcher's own.
        row = ttk.Frame(buttons)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text=T("picture_maker.save_png", "Save PNG..."), command=lambda: self.save_png("all")).pack(
            side="left")
        ttk.Button(row, text=T("picture_maker.save_this", "Save all of this..."), command=self.save_this).pack(
            side="left", padx=(6, 0))
        many = ttk.Frame(buttons)
        many.pack(fill="x", pady=(6, 0))
        self.category_box = ttk.Combobox(many, textvariable=self.category_var, values=[T(ALL_CATEGORIES)],
                                         state="readonly", width=26)
        self.category_box.pack(side="left")
        ttk.Button(many, text=T("picture_maker.save_category", "Save all..."), command=self.save_category).pack(
            side="left", padx=(6, 0))
        ttk.Button(buttons, text=T("picture_maker.save_group", "Save all in this group..."),
                   command=lambda: self.save_every(group=True)).pack(anchor="w", pady=(6, 0))
        ttk.Button(buttons, text=T("picture_maker.save_shown", "Save all shown..."),
                   command=lambda: self.save_every(group=False)).pack(anchor="w", pady=(6, 0))
        self.all_progress = ttk.Label(buttons, text="", wraplength=PREVIEW, justify="left")
        self.all_progress.pack(anchor="w", pady=(6, 0))
        self.cancel_button = ttk.Button(buttons, text=T("picture_maker.stop_saving", "Stop saving"),
                                        command=self._stop_saving, state="disabled")
        self.cancel_button.pack(anchor="w", pady=(4, 0))

    def _tab_shown(self) -> None:
        try:
            if self.notebook.select() == str(self.text_tab.frame):
                self.text_tab.shown()
        except tk.TclError:
            return
        self._all_tab_shown()

    def show_tab(self, which: str) -> None:
        """Bring a tab to the front: "text" (the Tools tab's "Game Text..." opens Picture Studio on it)."""
        frames = {"text": self.text_tab.frame}
        self.notebook.select(frames[which])

    def _all_tab_shown(self) -> None:
        if self.notebook.index(self.notebook.select()) != self.notebook.index(self.all_tab):
            return
        if self._catalogue_stale():
            self.window.configure(cursor="watch")
            self.window.update_idletasks()
            try:
                self._make_catalogue()
            finally:
                self.window.configure(cursor="")
            self._fill_all()

    def _catalogue_stale(self) -> bool:
        return self.catalogue is None or self.everything_rebuild or self.catalogue_folder != self.game_folder()

    def _make_catalogue(self) -> None:
        """The Everything tab's pictures: its own copy in Picture Studio Pictures (every file of the game folder's
        Images, and the two files beside the exe it draws, copied the first time, as the Virtual Villagers patcher's
        Everything tab copies them), else the game folder itself."""
        folder = self.game_folder()
        failed = self.everything_failed.get(str(folder)) if folder is not None else None
        if failed is not None and not self.everything_rebuild and is_game_folder(folder):
            self.everything_source = Source(folder, "", failed)
        else:
            self.everything_source = picture_source(folder, rebuild=self.everything_rebuild, everything=True)
            if self.everything_source.problem and folder is not None:
                self.everything_failed[str(folder)] = self.everything_source.problem
        self.everything_rebuild = False
        self.catalogue_files = ga.GameFiles(self.everything_source.folder)
        self.catalogue = ga.catalogue(self.catalogue_files)
        self.catalogue_folder = folder

    def ensure_catalogue(self) -> ga.Catalogue:
        """The catalogue of the chosen game folder (the tests, and the tab when it is first shown)."""
        if self._catalogue_stale():
            self._make_catalogue()
            self._fill_all()
        return self.catalogue

    def shown_arts(self) -> list:
        if self.catalogue is None:
            return []
        arts = self.catalogue.find(self.search_var.get())
        show = self.show_box.current()                 # the choice, by its place in SHOW_CHOICES
        if show == 1:
            arts = [a for a in arts if a.used and not a.patcher]
        elif show == 2:
            arts = [a for a in arts if not a.used]
        elif show == 3:
            arts = [a for a in arts if not a.checked]
        elif show == 4:
            arts = [a for a in arts if a.patcher]
        return arts

    def _fill_all(self) -> None:
        tree = self.all_tree
        tree.delete(*tree.get_children())
        self.all_nodes, self.all_groups, self.all_pending = {}, {}, {}
        cat = self.catalogue
        info = self.all_preview["info"]
        if cat is None:
            return
        if cat.problems and not cat.arts:
            info.configure(text=" ".join(cat.problems), foreground="#a01010")
            self.all_count_var.set("")
            return
        # The category box (VV's: "Every category", then each top category in the list's order).
        self.categories = sorted(dict.fromkeys(a.category.split("/")[0] for a in cat.arts),
                                 key=lambda c: (CATEGORY_RANK.get(c, 99), c))
        shown = [T(ALL_CATEGORIES)] + self.categories   # named as the list names them
        self.category_box.configure(values=shown, width=max(26, min(40, max(len(c) for c in shown) + 2)))
        if self.category_var.get() not in shown:
            self.category_var.set(T(ALL_CATEGORIES))
        arts = self.shown_arts()
        total = len(cat.arts)
        self.all_count_var.set(T("picture_maker.count", "{count} of {total} pictures", count=len(arts), total=total))
        groups: dict[str, list] = {}
        counts: dict[str, int] = {}                    # category path -> the pictures shown under it
        for art in arts:
            groups.setdefault(art.category, []).append(art)
            parts = art.category.split("/")
            for n in range(1, len(parts) + 1):
                path = "/".join(parts[:n])
                counts[path] = counts.get(path, 0) + 1
        nodes: dict[str, str] = {}

        def node_for(path: str) -> str:
            if path in nodes:
                return nodes[path]
            parent_path, _, name = path.rpartition("/")
            parent = node_for(parent_path) if parent_path else ""
            node = tree.insert(parent, "end", text=name, values=(str(counts.get(path, 0)),), open=False)
            nodes[path] = node
            self.all_groups[node] = path
            return node

        for path in sorted(groups, key=lambda p: (CATEGORY_RANK.get(p.split("/")[0], 99), p.split("/")[1:])):
            node = node_for(path)
            self.all_pending[node] = groups[path]
            tree.insert(node, "end", text="...")          # opened on demand: the tree stays quick
        text = T("picture_maker.pick_picture", "Pick a picture to see it as the game draws it.")
        if cat.problems:
            text += " " + T("picture_maker.not_listed", "Not listed: {problems}", problems=" ".join(cat.problems))
        if self.everything_source.problem:
            text += " " + self.everything_source.problem
        info.configure(text=text, foreground="")
        self.canvas_clear(self.all_preview)

    def canvas_clear(self, preview: dict) -> None:
        preview["canvas"].delete("all")

    def _open_group(self, node: str) -> None:
        arts = self.all_pending.pop(node, None)
        if arts is None:
            return
        tree = self.all_tree
        for child in tree.get_children(node):
            if tree.item(child, "text") == "..." and child not in self.all_groups:
                tree.delete(child)
        for art in arts:
            item = tree.insert(node, "end", text=art.title, values=("1",))
            self.all_nodes[item] = art

    def open_all_groups(self) -> None:
        """Every group opened (the tests)."""
        for node in list(self.all_pending):
            self._open_group(node)

    def selected_art(self):
        selection = self.all_tree.selection()
        return self.all_nodes.get(selection[0]) if selection else None

    def select_art(self, key: str) -> None:
        """Show the picture with this key (the tests)."""
        self.open_all_groups()
        for node, art in self.all_nodes.items():
            if art.key == key:
                self.all_tree.selection_set(node)
                self._show_all()
                return
        raise KeyError(key)

    def _show_all(self) -> None:
        art = self.selected_art()
        if art is None:
            return
        text = f"{art.title}. {art.note()}"
        if not art.layers:
            self.shown.pop("all", None)
            self._show(self.all_preview, None, text + " " + T("picture_maker.nothing_to_draw", "The game folder has "
                                                              "no such picture to draw."))
            return
        files = self.catalogue_files

        def make():
            image = ga.draw(files, art)
            if image.bbox() is None:
                raise pi.PictureError(T("picture_maker.blank", "every pixel of this picture is see-through (it is "
                                        "blank in the game's file)"))
            return image
        self._render_into("all", self.all_preview, make, text)

    def _stop_saving(self) -> None:
        self.cancel_saving = True

    def save_this(self, folder: str | None = None) -> Path | None:
        """"Save all of this...", as the Virtual Villagers patcher's (vv_picture_studio_everything.py:205-210): every
        picture of the thing picked. A Virtual Villagers entry is one thing with all its pictures (a creature's
        frames, a button's states); here each line is one picture, so "this" is every picture of the picked one's own
        group (a button's states, a sheet's cells), as the game folder has them (Find and Show aside), in a new folder
        named after the group."""
        art = self.selected_art()
        if art is None or self.catalogue is None:
            self._tell("info", T("picture_maker.pick_something", "Pick something in the list first."))
            return None
        arts = [a for a in self.catalogue.arts if a.category == art.category]
        return self._save_arts_in(arts, folder, art.category.replace("/", " - "))

    def save_category(self, folder: str | None = None, category: str | None = None) -> Path | None:
        """"Save all...", as the Virtual Villagers patcher's (vv_picture_studio_everything.py:212-219): every picture
        of the category chosen beside it (or of every category), each category in its own folder, in a new folder
        "Virtual Families - <category>" (or "- Everything"). `category`: the category's own (English) name."""
        if category is None:
            place = self.category_box.current()
            category = self.categories[place - 1] if 0 < place <= len(self.categories) else None
        arts = [] if self.catalogue is None else [
            a for a in self.catalogue.arts if category is None or a.category.split("/")[0] == category]
        if not arts:
            self._tell("info", T("picture_maker.nothing_for_this_game", "There is nothing to save for this game "
                                 "yet."))
            return None
        name = f"{pp.GAME_TITLE} - " + (E(TAB_ALL) if category is None else category)
        return self._save_arts_in(arts, folder, name)

    def save_every(self, group: bool, folder: str | None = None) -> Path | None:
        """Save every picture shown (or, with `group`, every picture in the picked group) as PNGs in folders
        named after their categories."""
        if self.catalogue is None:
            self._tell("info", T("picture_maker.game_first", "Choose a game folder first."))
            return None
        arts = self.shown_arts()
        title = E(TAB_ALL)                              # the folder's name stays English
        if group:
            selection = self.all_tree.selection()
            if not selection:
                self._tell("info", T("picture_maker.group_first", "Pick a group (or a picture in it) first."))
                return None
            node = selection[0]
            path = self.all_groups.get(node) or self.all_nodes[node].category
            arts = [a for a in arts if a.category == path or a.category.startswith(path + "/")]
            title = path.replace("/", " - ")
        if not arts:
            self._tell("info", T("picture_maker.nothing_to_save", "There is nothing to save."))
            return None
        return self._save_arts_in(arts, folder, f"{pp.GAME_TITLE} pictures - {title}")

    def _save_arts_in(self, arts, folder: str | None, name: str) -> Path | None:
        """`arts` saved in a new folder `name` (" (2)" when taken, as the Virtual Villagers patcher's _new_folder) in
        the folder picked, a folder for each category."""
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        options["crop"] = not self.whole_var.get()
        if folder is None:
            folder = filedialog.askdirectory(parent=self.window, title=T("picture_maker.save_in", "Save the pictures "
                                                                         "in..."))
        if not folder:
            return None
        try:
            target = self._new_folder(Path(folder), name)
        except OSError as exc:
            self._tell("warning", T("picture_maker.folder_not_made", "The folder could not be made: {error}",
                                    error=exc))
            return None
        self.cancel_saving = False
        saved, failed, blank = save_arts(self.catalogue_files, arts, target, options, self._saving_progress)
        text = T("picture_maker.saved_every", "{count} picture(s) saved in {folder}, in a folder for each category.",
                 count=saved, folder=target)
        if blank:
            text += "\n" + T("picture_maker.saved_blank", "{count} blank picture(s) (every pixel see-through) were "
                             "saved as they are.", count=blank)
        if self.cancel_saving:
            text += "\n" + T("picture_maker.stopped", "Stopped before the end.")
        if failed:
            text += "\n" + T("picture_maker.not_saved", "Not saved:") + "\n" + "\n".join(failed[:10])
        self.cancel_saving = False
        self.cancel_button.configure(state="disabled")
        self.all_progress.configure(text="")
        self._tell("info", text)
        return target

    def _saving_progress(self, done: int, total: int) -> bool:
        """Shown while saving; False stops the saving."""
        if done % 20 == 0 or done == total:
            self.cancel_button.configure(state="normal")
            self.all_progress.configure(text=T("picture_maker.progress", "Saving {done} of {total}...", done=done,
                                               total=total))
            self.window.update()
        return not self.cancel_saving

    # ---------------------------------------------------------------- saving
    def export_choice(self) -> dict:
        return export_options(self.size_var.get(), self.width_var.get(), self.height_var.get(), self.margin_var.get())

    def picture_name(self, which: str) -> str:
        if which == "all":
            art = self.selected_art()
            return pi.safe_file_name(art.title if art else "picture")
        if which == "save":
            thing = self.selected_thing()                  # a file name: in English
            label = (thing.english or thing.item.label) if thing else "picture"
            carried = pp.carried_thing(self._value(self.saved_boxes["carried"]), E)
            if thing is not None and thing.person is not None and carried is not None \
                    and self._value(self.saved_boxes["view"]) == "house":
                label += f" carrying {carried.name}"
            if thing is not None and thing.person is not None:
                spec = self.saved_spec(thing)
                label += self._name_tail(spec)
            return pi.safe_file_name(label)
        names = []
        spec = self.custom_spec()
        english = {k: choices for k, _label, choices in custom_fields(E)}       # a file name: in English
        for key in ("female", "age", "head", "body", "pose", "carried"):
            if key == "carried" and spec["carried"] == -1:
                continue
            if key in USES[spec["view"]]:
                entry = self.custom_boxes[key]
                names.append(english[key][max(0, entry["box"].current())][1])
        return pi.safe_file_name(" - ".join(names) + self._name_tail(spec) if names else "picture")

    @staticmethod
    def _name_tail(spec: dict) -> str:
        """" - <the view>" for anything but the house, and " - <tone>" for a skin tone, for a file name."""
        tail = ""
        if spec.get("view", "house") != "house":
            tail += " - " + dict(pp.VIEWS)[spec["view"]].split(" (")[0]
        tone = pp.spec_tones(spec)[0]
        if tone:
            tail += f" - {pp.tones.tone_name(tone)}"
        return tail

    def save_png(self, which: str, path: str | None = None) -> Path | None:
        image = self.shown.get(which)
        if image is None:
            self._tell("info", T("picture_maker.picture_first", "Pick a picture first."))
            return None
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        if which == "all":
            options["crop"] = not self.whole_var.get()
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.window, title=T("picture_maker.save_title", "Save PNG"),
                                                defaultextension=".png", initialfile=self.picture_name(which) + ".png",
                                                filetypes=[(T("picture_maker.png_picture", "PNG picture"), "*.png")])
        if not path:
            return None
        try:
            return pi.save_png(image, path, **options)
        except (OSError, pi.PictureError) as exc:
            self._tell("warning", T("picture_maker.not_saved_error", "The picture could not be saved: {error}",
                                    error=exc))
            return None

    # "Save all in this group..." and "Save the whole family...": the Virtual Villagers patcher's "Save all in this
    # group..." and "Save the whole village..." (vv_picture_studio.py save_group, save_village, _save_many, _save_items,
    # _new_folder and _village_label, :677-740), step for step and in its order, with its folder and file names.
    @staticmethod
    def _new_folder(folder: Path, name: str) -> Path:
        """folder/name made new, or "name (2)", "name (3)"... when that is taken (vv_picture_studio.py:677-684)."""
        target = Path(folder) / pi.safe_file_name(name)
        n = 2
        while target.exists():
            number = f" ({n})"                  # kept whole: a long name is cut before it, never the number
            target = Path(folder) / (pi.safe_file_name(name, 80 - len(number)) + number)
            n += 1
        target.mkdir(parents=True)
        return target

    def _family_label(self) -> str:
        """The family's name, as the Family box shows it after "Save N: " (vv_picture_studio.py:703-704,
        _village_label), in English: it becomes a folder name. VV falls back to "Save" when no save is picked (never
        reached here: nobody is listed then)."""
        slot = self.current_slot()
        return slot.family if slot is not None else "Save"

    def selected_location(self) -> str | None:
        """The group picked in the list, or the group of the one picked (vv_picture_studio.py:549-554)."""
        selection = self.save_tree.selection()
        if not selection:
            return None
        thing = self.thing_nodes.get(selection[0])
        return thing.item.location if thing is not None else self.group_locations.get(selection[0])

    def save_all(self, folder: str | None = None) -> Path | None:
        """"Save all in this group...": everyone in the group picked, each "<row label>.png", in a new folder
        "<family> - <group>" (vv_picture_studio.py:706-712)."""
        location = self.selected_location()
        if location is None:
            self._tell("info", T("picture_maker.group_in_list_first", "Pick a group in the list (or anyone in it) "
                                 "first."))
            return None
        return self._save_many([t for t in self.things if t.item.location == location], folder,
                               f"{self._family_label()} - {location}", by_group=False)

    def save_family(self, folder: str | None = None) -> Path | None:
        """"Save the whole family...": everyone in From my save, a folder for each group, in a new folder
        "<family> - Virtual Families" (vv_picture_studio.py:714-718; VV's GAMES[self.game] is one of its five games,
        here the one game)."""
        if not self.things:
            self._tell("info", T("picture_maker.family_save_first", "Pick a save with family members in it first."))
            return None
        return self._save_many(self.things, folder, f"{self._family_label()} - {pp.GAME_TITLE}", by_group=True)

    def _save_many(self, things, folder, name: str, by_group: bool) -> Path | None:
        """A bad Custom size is said first; then the folder dialog (Cancel does nothing); a new folder `name` (" (2)"
        when taken); the pictures; the message: how many, where, and up to 10 that were not saved
        (vv_picture_studio.py:720-740). No log line: the Virtual Villagers patcher logs no picture save."""
        try:
            options = self.export_choice()
        except pi.PictureError as exc:
            self._tell("warning", str(exc))
            return None
        if folder is None:
            folder = filedialog.askdirectory(parent=self.window, title=T("picture_maker.save_in", "Save the pictures "
                                                                         "in..."))
        if not folder:
            return None
        try:
            target = self._new_folder(Path(folder), name)
        except OSError as exc:
            self._tell("warning", T("picture_maker.folder_not_made", "The folder could not be made: {error}",
                                    error=exc))
            return None
        saved, failed = self._save_items(things, target, options, by_group)
        text = T("picture_maker.saved_group", "{count} picture(s) saved in {folder}.", count=saved, folder=target)
        if failed:
            text += "\n" + T("picture_maker.not_saved", "Not saved:") + "\n" + "\n".join(failed[:10])
        self._tell("info", text)
        return target

    def _save_items(self, things, target: Path, options: dict, by_group: bool) -> tuple[int, list[str]]:
        """Each picture "<row label>.png" (in English: a file name; " (2)" when taken), drawn with the choices shown,
        with `by_group` in a subfolder for its group (vv_picture_studio.py:686-701). VV makes a group's subfolder
        outside its try, so a subfolder that cannot be made stops its saving with no message; here (the Virtual
        Families patchers' own rule, kept by the owner, 2026-12-11) each of that group's pictures gets a "Not saved"
        line and the rest carry on."""
        saved, failed = 0, []
        folders: dict[str, Path] = {}
        for thing in things:
            try:
                where = target
                if by_group:
                    where = folders.get(thing.item.location)
                    if where is None:
                        where = folders[thing.item.location] = self._new_folder(target, thing.item.location)
                image = self.render_thing(thing)
                pi.save_png(image, pi.unique_path(where, pi.safe_file_name(thing.english or thing.item.label)),
                            **options)
                saved += 1
            except (OSError, pi.PictureError) as exc:
                failed.append(f"{thing.item.label}: {exc}")
        return saved, failed

    def _ask(self, question: str) -> bool:
        """A Yes/No in the patcher's own message box (title "Picture Studio"); No does nothing. Quiet (the tests):
        the question is kept in `asked` and `answer` is the reply."""
        if self.quiet:
            self.asked.append(question)
            return self.answer
        return bool(messagebox.askyesno(T(TITLE), question, parent=self.window))

    def _tell(self, kind: str, text: str) -> None:
        self.last_message = text
        if not self.quiet:
            (messagebox.showwarning if kind == "warning" else messagebox.showinfo)(T(TITLE), text, parent=self.window)
