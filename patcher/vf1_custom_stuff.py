"""Custom Stuff (Virtual Families): the player's own first names, last names, and likes and dislikes, added to the
game's own.

The owner's rule (the Virtual Villagers Fun Patcher's Custom Stuff, 2026-11-19): "normal vanilla stuff = fallback.
custom stuff = additions that should be treated like normal game additions, no special treatment."  Nothing here ever
replaces one of the game's own names, and nothing is written into an executable or a save:

  * THE LIBRARY is the player's, beside the patcher: "Custom Stuff\\First Names - Male.txt", "First Names -
    Female.txt", "Last Names.txt" and "Likes and Dislikes.txt" (UTF-8, one a line; a line starting with '#' is a
    note).  The Custom Stuff window (vf1_custom_stuff_window.py) edits it.  The files are the Virtual Villagers
    patcher's too.
  * THE GAME'S COPY: after every patch, and whenever the window saves, the names that pass check_entries are written
    to "<patched game>\\Virtual Families 1 Patcher Files\\Custom Stuff\\" under the same names (planned_files;
    the patch run's own backup keeps the old ones).  A list this patcher has no file for yet, as in a newly unzipped
    one, starts with the names the game already has (adopt_names), and never empties them.
    vf1custom.dll reads them as the game opens.
  * LIKES AND DISLIKES: a line is the player's word and, for one that does something, "= " and one of the game's own
    words whose effect it has ("racing = running"); in the game's copy that word is its number in the game's list
    ("racing = 29"). vf1likes.dll gives and shows them, and keeps who has which beside the save.

A name is checked the same way here and in the companion (custom_names.h, cn_name_of): one word, no '%', comma, tab or
control letter, not only Roman-numeral letters (Number Duplicate Names' numerals), at most FIRST_MAX / LAST_MAX bytes
as the game stores it.  Here it is also refused when the game already has it (every name is then exactly as likely as
every other) or the list holds it twice.  A like or dislike is a short text of at most LIKE_MAX letters of the game's
own fonts (custom_likes.h, ClWordOf), with no '%', comma or '='.
"""
from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import vf1_text
from vf1_window_text import T
HERE = Path(__file__).resolve().parent
LIBRARY_DIR = HERE / "Custom Stuff"
PATCHER_FILES = "Virtual Families 1 Patcher Files"
GAME_SUBFOLDER = "Custom Stuff"
GAME_NAME = "Virtual Families"
DLL_NAME = "vf1custom.dll"
LIKES_DLL_NAME = "vf1likes.dll"

NAME_KINDS = ("male", "female", "last")
KINDS = (*NAME_KINDS, "likes")
FILE_NAMES = {
    "male": "First Names - Male.txt",
    "female": "First Names - Female.txt",
    "last": "Last Names.txt",
    "likes": "Likes and Dislikes.txt",
}
FIRST_MAX = 10          # bytes of a first name, as the game stores it (custom_names.h CN_FIRST_MAX)
LAST_MAX = 12           # bytes of a last name (CN_LAST_MAX)
LIST_MAX = 1000         # names a list may hold (CN_LIST_MAX)
LIKE_MAX = 16           # letters of a like or dislike (custom_likes.h CL_TEXT_MAX)
NUMERAL = re.compile(r"^[IVXLCDM]+$")

# The game's own likes and dislikes that do something, by their place in its list
# (vf1_game_mechanics_family.LIKE_WORDS): the ones an action asks for (the table 0x482120 fills: a like of it makes
# that action 3 times as likely, a dislike 4 times less) or other code of the game does (home improvements and
# furniture, running, jokes, ...).
LIKE_EFFECTS = (
    0, 2, 3, 7, 13, 14, 15, 21, 22, 23, 25, 28, 29, 30, 31, 32, 33, 37, 38, 39, 40, 45, 47, 48, 49, 51, 52, 54, 55, 56,
    57, 58, 59, 63, 64, 66, 68, 69, 70, 72, 73, 74, 75, 77, 79, 80, 81, 86, 87, 95, 99, 101, 102, 103, 104, 105,
    106,
)

# The game's own first names: what a custom one may not repeat, and the style the AI prompt shows.
STOCK_MALE = (
    "Ajax", "Alex", "Amaretto", "Apollo", "Archie", "Arrow", "Astro", "Atom", "Beamer", "Bin", "Bistro", "Bit",
    "Bluff", "Boeing", "Bonzo", "Bono", "Bosh", "Bot", "Buck", "Bug", "Buzz", "Camino", "Chad", "Chip", "Click",
    "Cirrus", "Colonel", "Comet", "Cosmo", "Cooper", "Crimson", "Cursor", "Cyber", "Dante", "Doc", "Droopy", "Duke",
    "Dynamite", "Epsilon", "Excel", "Flicker", "Floppy", "Font", "Friday", "Fulcrum", "Garry", "Gemini", "Gigo",
    "Glitch", "Greco", "Habit", "Hacker", "Hal", "Harry", "Havoc", "Hippo", "Hiro", "Hobbit", "Hobo", "Homer", "Hoot",
    "Hopi", "Hub", "Hubby", "Humph", "Ice", "Idol", "Inch", "Ink", "Input", "Jerry", "Jester", "Jet", "Jumbo",
    "Junior", "Kel", "Kita", "Lagos", "Legend", "Leo", "Lex", "Limbo", "Link", "Logic", "Login", "Logo", "Load",
    "Loot", "Loyal", "Lucky", "Lux", "Kin", "Kudos", "Linux", "Maestro", "Metro", "Micro", "Macro", "Mago", "Malibu",
    "Master", "Max", "Merlino", "Moss", "Nap", "Nero", "Nobel", "Nomad", "Nugget", "Oslo", "Omicron", "Opus", "Orbit",
    "Otto", "Peanut", "Phantom", "Piccolo", "Ping", "Pismo", "Pod", "Ponto", "Pop", "Rialto", "Rio", "Rudi", "Sam",
    "Saffron", "Seven", "Snap", "Spider", "Spot", "Unix", "Tech", "Tiny", "Toby", "Token", "Tom", "Tonic", "Tux",
    "Typo", "Uolle", "Vector", "Vulcano", "Yodo", "Yogi", "Yuri", "Wired", "Zak", "Zest", "Ziggy", "Zip", "Zif",
    "Zulu",
)
STOCK_FEMALE = (
    "Ada", "Adware", "Ata", "Atlas", "Adope", "Alfa", "Alina", "Aspen", "Asta", "Atara", "Aurora", "Eudora", "Eva",
    "Babette", "Baci", "Basilia", "Becky", "Bib", "Bitmap", "Beta", "Betty", "Bijou", "Bliss", "Blondie", "Bonny",
    "Boots", "Bubbles", "Burca", "Callie", "Camden", "Candy", "Capadocia", "Carrera", "Chaka", "City", "Cocoa",
    "Cookie", "Corona", "Dakota", "Decibel", "Decimal", "Deb", "Diskette", "Dollar", "Dora", "Electra", "Elsa",
    "Emma", "Etna", "Evita", "Fabula", "Fate", "Flash", "Frau", "Freckles", "Gaga", "Galatia", "Gallia", "Gemma",
    "Geometry", "Giga", "Gipsi", "Global", "Happi", "Icona", "Inky", "Iota", "Java", "Jet", "Jpeg", "Jura", "Kaiser",
    "Kara", "Karma", "Laila", "Libra", "Logica", "Lola", "Luna", "Luce", "Lutetia", "Magica", "Mafalda", "Meteora",
    "Mime", "Montana", "Mysti", "Nappa", "Odessa", "Omega", "Opali", "Oriona", "Pacifica", "Pam", "Pan", "Papiri",
    "Paprika", "Pasha", "Peni", "Pepper", "Peta", "Pinki", "Pixel", "Pixie", "Portal", "Primary", "Prisma", "Proxy",
    "Puma", "Purple", "Ribbons", "Ro", "Roxy", "Rubella", "Rupee", "Rusty", "Samba", "Sampi", "Siberia", "Sigma",
    "Skye", "Smiley", "Sonoma", "Sprite", "Spell", "Stella", "Star", "Sumatra", "Sunny", "Taffy", "Tilde", "Tiny",
    "Twinkle", "Utopia", "Vanilla", "Vegas", "Verona", "Veronica", "Vesta", "Vista", "Viva", "Webby", "Wifi", "Wiki",
    "Wizzy", "Yotta", "Zappa", "Zebi", "Zebra", "Zest", "Zia", "Zodiac", "Zoe",
)


def kind_label(kind: str) -> str:
    return {"male": T("custom_stuff.kind.male", "male first names"),
            "female": T("custom_stuff.kind.female", "female first names"),
            "last": T("custom_stuff.kind.last", "last names"),
            "likes": T("custom_stuff.kind.likes", "likes and dislikes")}[kind]


def stock_entries(kind: str) -> tuple[str, ...]:
    """The game's own names of ``kind`` (for last names, the Last Names patch's own list: the game has none)."""
    if kind == "male":
        return STOCK_MALE
    if kind == "female":
        return STOCK_FEMALE
    if kind == "likes":
        import vf1_game_mechanics_family
        return vf1_game_mechanics_family.LIKE_WORDS
    import vf1_last_names
    return vf1_last_names.POOL


def effect_words() -> dict[str, int]:
    """The game's own likes and dislikes that do something, in its order: word -> its number."""
    words = stock_entries("likes")
    return {words[n]: n for n in LIKE_EFFECTS}


def split_like(entry: str) -> tuple[str, str]:
    """A like line's (word, the game's word whose effect it has; "" for none). The game's copy has the word's number."""
    word, _, effect = (part.strip() for part in entry.partition("="))
    if effect.isascii() and effect.isdigit() and int(effect) in LIKE_EFFECTS:
        return word, stock_entries("likes")[int(effect)]
    return word, next((w for w in effect_words() if w.casefold() == effect.casefold()), effect)


def join_like(word: str, effect: str = "") -> str:
    return f"{word} = {effect}" if effect else word


# ---- checking ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Checked:
    line: int               # 1-based line in the text
    text: str               # the name, trimmed
    problem: str = ""       # why it is refused ("" when kept)
    note: str = ""          # a warning for a kept name
    effect: str = ""        # a like: the game's word whose effect it has ("": purely cosmetic)

    @property
    def ok(self) -> bool:
        return not self.problem


def stored(text: str) -> tuple[bytes, bool]:
    """(the bytes the game keeps, whether only a Unicode font setting shows them), by the patcher's one rule for the
    game's text (vf1_text.encode), as custom_names.h's cn_name_of: a Windows-1252 letter is one byte and any other
    UTF-8; all UTF-8 when the mix would read back as other letters."""
    data = vf1_text.encode(text)
    all_utf8 = not text.isascii() and data == text.encode("utf-8")
    return data, all_utf8 or any(ord(ch) > 0xFF for ch in text)


def _letter_problem(text: str, phrase: bool = False) -> str:
    for ch in text:
        code = ord(ch)
        if ch == " " and not phrase:
            return T("custom_stuff.problem.words", "is more than one word (a name is one word)")
        if ch == "\t":
            return T("custom_stuff.problem.tab", "has a tab")
        if code < 0x20 or 0x7F <= code <= 0xA0:
            return T("custom_stuff.problem.control", "has a control letter or a non-breaking space")
        if 0xD800 <= code <= 0xDFFF:
            return T("custom_stuff.problem.broken", "has a broken letter")
        if ch == "%":
            return T("custom_stuff.problem.percent", "has %, which the game reads as an instruction")
        if ch == ",":
            return T("custom_stuff.problem.comma", "has a comma (the game separates its names with commas)")
    if "..." in text or "\u2026" in text:
        return T("custom_stuff.problem.dots", "has \"...\", which marks a name the game had to cut short")
    return ""


def _like_problem(text: str) -> str:
    if "=" in text:
        return T("custom_stuff.problem.equals", "has more than one = (one goes before the effect)")
    if len(text) > LIKE_MAX:
        return T("custom_stuff.problem.long", "is longer than {limit} letters", limit=LIKE_MAX)
    codes = [ord(ch) for ch in text]
    if any(code > 0xFF for code in codes) or any(a >= 0xC0 and 0x80 <= b < 0xC0 for a, b in zip(codes, codes[1:])):
        return T("custom_stuff.problem.like_letters", "uses letters the game's own fonts do not have")
    return ""


def entry_problem(kind: str, text: str) -> tuple[str, str]:
    """(problem, note) for one name, like or dislike, without looking at the rest of the list."""
    if not text:
        return T("custom_stuff.problem.empty", "is empty"), ""
    problem = _letter_problem(text, kind == "likes")
    if problem:
        return problem, ""
    if kind == "likes":
        return _like_problem(text), ""
    if NUMERAL.match(text):
        return T("custom_stuff.problem.numeral", "is only Roman-numeral letters (they number people who share a "
                                                 "name)"), ""
    data, needs_unicode = stored(text)
    if kind == "last" and needs_unicode:
        return T("custom_stuff.problem.last_letters", "uses letters the game's own fonts do not have (last names keep "
                                                      "to those)"), ""
    limit = LAST_MAX if kind == "last" else FIRST_MAX
    if len(data) > limit:
        if len(data) == len(text):
            return T("custom_stuff.problem.long", "is longer than {limit} letters", limit=limit), ""
        return T("custom_stuff.problem.long_bytes", "is too long ({size} bytes; {limit} fit, and a letter outside the "
                                                    "game's own fonts takes 2 to 4)", size=len(data), limit=limit), ""
    if needs_unicode:
        return "", T("custom_stuff.note.unicode", "is given only with \"Render Unicode with In-Game Fonts\" or \"Use "
                                                  "Unicode Font\" on: the game's own fonts do not have its letters")
    return "", ""


def check_entries(kind: str, text: str) -> list[Checked]:
    """Every name of ``text`` (one a line; notes and empty lines skipped), with why each refused one is refused."""
    stock = {s.casefold() for s in stock_entries(kind)}
    effects = effect_words() if kind == "likes" else {}
    seen: set[str] = set()
    out: list[Checked] = []
    for number, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        entry = raw.strip(" \t\r\ufeff")
        if not entry or entry.startswith("#"):
            continue
        effect = ""
        if kind == "likes" and entry.count("=") == 1:
            entry, effect = split_like(entry)
        problem, note = entry_problem(kind, entry)
        if not problem and effect and effect not in effects:
            problem = T("custom_stuff.problem.effect", "has the effect \"{effect}\", which is not one of the game's "
                                                       "likes and dislikes that do something", effect=effect)
        key = entry.casefold()
        if not problem and key in stock:
            problem = T("custom_stuff.problem.stock", "is already one of the game's own")
        if not problem and key in seen:
            problem = T("custom_stuff.problem.twice", "is in the list twice")
        if not problem and len(seen) >= LIST_MAX:
            problem = T("custom_stuff.problem.many", "is past the {limit} a list may hold", limit=LIST_MAX)
        if not problem:
            seen.add(key)
        out.append(Checked(number, entry, problem, "" if problem else note, effect))
    return out


def kept_entries(kind: str, text: str) -> list[str]:
    """The lines that pass, as the player's own list has them (a like with its effect's word)."""
    return [join_like(c.text, c.effect) for c in check_entries(kind, text) if c.ok]


def game_entries(kind: str, text: str) -> list[str]:
    """The same as the game's copy has them (a like with its effect's number)."""
    numbers = effect_words() if kind == "likes" else {}
    return [join_like(c.text, str(numbers[c.effect]) if c.effect else "") for c in check_entries(kind, text) if c.ok]


# ---- the library -------------------------------------------------------------------------------------------

def library_path(kind: str, root: Path | None = None) -> Path:
    return Path(root or LIBRARY_DIR) / FILE_NAMES[kind]


def read_text(path: Path) -> str:
    """A list file's text: UTF-8, or Windows-1252 for a file an old editor saved. Raises OSError."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return vf1_text.decode_bytes(data)


def read_library(kind: str, root: Path | None = None) -> str:
    """The player's list as they wrote it ("" when there is none). Raises OSError when it cannot be read."""
    try:
        return read_text(library_path(kind, root)).replace("\r\n", "\n")
    except (FileNotFoundError, NotADirectoryError):
        return ""


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".tmp-", suffix=".txt", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def write_library(kind: str, text: str, root: Path | None = None) -> Path:
    """Keep the player's list as they wrote it (refused lines too: the window shows why, and they can fix them)."""
    path = library_path(kind, root)
    _atomic_write(path, text if text.endswith("\n") or not text else text + "\n")
    return path


def planned_files(game_folder: Path, root: Path | None = None, kinds=KINDS) -> dict[str, bytes]:
    """What patching ``game_folder`` leaves in its name lists: path in the folder -> content. The player's list, checked
    (an emptied one empties the game's copy, so a name taken out is gone from the game too). A list this patcher has
    no file for, as in a newly unzipped one, or one it cannot read: the game's own copy stays as it is."""
    files: dict[str, bytes] = {}
    for kind in kinds:
        rel = game_file(kind)
        path = Path(game_folder) / rel
        there = path.is_file()
        try:
            text = read_library(kind, root) if library_path(kind, root).is_file() else None
        except OSError:
            text = None
        if text is None:
            if there:
                files[rel] = path.read_bytes()
            continue
        entries = game_entries(kind, text)
        if entries or there:
            files[rel] = ("# Written by the patcher's Custom Stuff window (Tools tab): change your lists there.\n"
                          + "".join(name + "\n" for name in entries)).encode("utf-8")
    return files


def game_file(kind: str) -> str:
    return f"{PATCHER_FILES}/{GAME_SUBFOLDER}/{FILE_NAMES[kind]}"


def adopt_names(folders, root: Path | None = None) -> None:
    """A list this patcher has no file for yet starts with the names a patched game among ``folders`` already has, so
    a newly unzipped patcher goes on with them. A list it has, an empty one too, is never touched."""
    for kind in KINDS:
        if library_path(kind, root).exists():
            continue
        for folder in folders:
            try:
                names = kept_entries(kind, read_text(Path(folder) / game_file(kind)))
                if names:
                    write_library(kind, "\n".join(names), root)
                    break
            except (OSError, ValueError):
                continue


def setting_kinds(settings) -> tuple[str, ...]:
    """The lists a game patched with ``settings`` (the rows' ids) reads."""
    return (NAME_KINDS if "CustomNames" in settings else ()) + (("likes",) if "CustomLikes" in settings else ())


def game_kinds(game_folder: Path) -> tuple[str, ...]:
    """The lists the patched game in ``game_folder`` reads: its companions are there while their rows are on."""
    files = Path(game_folder) / PATCHER_FILES
    return (NAME_KINDS if (files / DLL_NAME).is_file() else ()) + (
        ("likes",) if (files / LIKES_DLL_NAME).is_file() else ())


def apply_library(game_folder: Path, root: Path | None = None) -> Path | None:
    """Copy the checked names of every list into the patched game in ``game_folder`` (planned_files); used from the
    game's next start. A folder without the companion (not a patched game, or the row is off) is left alone (None)."""
    patcher_files = Path(game_folder) / PATCHER_FILES
    kinds = game_kinds(game_folder)
    if not kinds:
        return None
    for rel, data in planned_files(game_folder, root, kinds).items():
        path = Path(game_folder) / rel
        if not path.is_file() or path.read_bytes() != data:
            _atomic_write(path, data.decode("utf-8"))
    return patcher_files / GAME_SUBFOLDER


def patched_copies(folders) -> list[Path]:
    """The patched copies among ``folders`` and the "<game> - Modded" folders in and beside them."""
    found: list[Path] = []
    for folder in folders:
        text = str(folder or "").strip().strip('"')
        if not text:
            continue
        given = Path(text)
        for place in (given, given / "Virtual Families - Modded", given.parent / "Virtual Families - Modded"):
            try:
                if game_kinds(place) and place.resolve() not in found:
                    found.append(place.resolve())
            except OSError:
                continue
    return found


_last_seen: tuple = (None, ())


def last_names(root: Path | None = None) -> tuple[str, ...]:
    """The player's own last names that pass the check, for the patcher's own random last names (read again when the
    file changes; none when it cannot be read)."""
    global _last_seen
    path = library_path("last", root)
    try:
        info = path.stat()
        key = (str(path), info.st_mtime_ns, info.st_size)
        if _last_seen[0] != key:
            _last_seen = (key, tuple(kept_entries("last", read_library("last", root))))
    except OSError:
        return ()
    return _last_seen[1]


# ---- the AI prompt and templates ---------------------------------------------------------------------------
# Both are for an AI chat or a file, and stay in English in every language of the window.

_PLAIN = {"male": "male first names", "female": "female first names", "last": "last names",
          "likes": "likes and dislikes"}


def ai_prompt(kind: str, how_many: int = 40) -> str:
    """A prompt to paste into any AI chat: ``how_many`` new names in the style of the game's own list, one a line,
    within the rules the window checks."""
    stock = ", ".join(stock_entries(kind))
    if kind == "last":
        rules = (f"- One word each, at most {LAST_MAX} letters, letters only (accented letters are fine).\n"
                 "- They are family names that parents pass on to their children.\n")
        listed = "The last names there already (match their style):"
    elif kind == "likes":
        rules = (f"- One word or a very short phrase each, at most {LIKE_MAX} letters, no commas.\n"
                 "- Each must make sense both as \"likes ...\" and as \"dislikes ...\": a thing or an activity in and "
                 "around a family's house.\n"
                 "- Lowercase, like the list below (a name keeps its capital).\n")
        listed = "The game's own likes and dislikes (match their style):"
    else:
        rules = (f"- One word each, at most {FIRST_MAX} letters, letters only (accented letters are fine).\n"
                 "- Easy to read and say, in the same playful style as the list below.\n")
        listed = f"The game's own {_PLAIN[kind]} (match their style):"
    return (f"Please write {how_many} new {_PLAIN[kind]} for family members in the game {GAME_NAME}.\n\n"
            "Rules:\n" + rules +
            f"- Not one of the {'words' if kind == 'likes' else 'names'} in the list below, and none twice.\n"
            "- Kind and family-friendly.\n"
            "- Answer with the list only: one a line, no numbers, no bullets, no extra text.\n\n"
            f"{listed}\n{stock}\n")


def template_text(kind: str) -> str:
    """A ready-to-fill file for ``kind``: what goes in it, then two examples the player replaces."""
    examples = {"male": ("Barnaby", "Tobias"), "female": ("Marigold", "Clementine"),
                "last": ("Appleby", "Fairweather"), "likes": ("board games", "racing = running")}[kind]
    limit = {"last": LAST_MAX, "likes": LIKE_MAX}.get(kind, FIRST_MAX)
    one = "One a line: a word or a short phrase" if kind == "likes" else "One name a line: one word"
    more = ("# To give one an effect, add = and one of the game's own words that do something:\n"
            "# " + ", ".join(effect_words()) + ".\n# Without one it is only shown.\n") if kind == "likes" else ""
    return (f"# Custom Stuff template: {_PLAIN[kind]} for {GAME_NAME}.\n"
            f"# {one}, at most {limit} letters, no % and no commas.\n" + more +
            "# Lines starting with # are notes and are skipped. Replace the examples below with your own,\n"
            "# then use Import... in the Custom Stuff window.\n"
            + "".join(e + "\n" for e in examples))
