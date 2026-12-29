"""The patcher's own window text, in the translation chosen in the Translations window (else English).

Every word the patcher's windows show (the main window, its tabs, every Settings... and Tools tab window, the message
boxes, the patch names and descriptions, the buttons and status lines) is looked up here, as the Virtual Families 2
patcher looks up its preview pane's words (vf2_translations.patcher_text, its `patch/preview.<name>` lines):

* ``W(name, english)`` declares a line where it is written (a module constant, a table's entry) and gives back its
  English unchanged: a ``Text``, a ``str`` equal to the English byte for byte, that remembers its name.
* ``T(text)`` (a ``Text``) or ``T(name, english)`` gives the line in the chosen translation, else the English.
  ``T(..., count=3, folder=...)`` then fills the line's ``{count}``, ``{folder}`` ... (and its choices,
  ``{count: one=... other=...}``, docs/translations.md).

A line is the Translations template's ``patch/window.<name>~<hash of its English>`` (data/vf1_window_strings.json,
written by tools/vf1_window_strings.py from every W and T call; vf1_translation_strings.window_entries). With no
translation chosen, or one without the line, or one whose English has changed since, the English is shown, exactly as
before the windows were translatable.

The translation is read when the patcher starts (load_chosen) and again when the Translations window changes the
choice (reload): a window opened after that is in the new language; the main window is the next time the patcher
opens.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path

import translation_format as tfmt
from vf1_long_paths import shown_path

SOURCE = "patch"
PREFIX = "window."
# A line's room in the template (UTF-8 bytes): three times its English, 80 to 1000 (vf1tr.dll's longest line, which
# reads every "patch/" line of a translation file too). A window line's English is at most MAX_ENGLISH, so its room is
# always at least 1.6 times it (the long-translation test).
ROOM_MIN = 80
ROOM_MAX = 1000
MAX_ENGLISH = 600
_VARIABLE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
# The modules that make the patcher's windows: every W and T call in them is a line of the template, and none of
# them may hand a window a word that does not pass through T (tests/test_window_text.py).
WINDOW_MODULES = (
    "vf1_patcher_gui.py", "vf1_backup_details_window.py", "vf1_close_check.py", "vf1_family_tree_window.py",
    "vf1_game_mechanics.py", "vf1_game_text.py", "vf1_member_info.py", "vf1_my_pictures_tab.py",
    "vf1_picture_maker.py", "vf1_relationships.py", "vf1_scrollbars.py", "vf1_translations_window.py",
    "vf1_tree_editor_tools.py", "vf1_unicode_font.py",
    # back-end modules whose words a window shows
    "vf1_translations.py", "vf1_translations_github.py", "vf1_my_pictures.py", "vf1_people_pictures.py",
    "vf1_backup_details.py", "vf1_game_mechanics_family.py",
    "vf1_log_tools.py", "vf1_save_backup.py", "vf1_short_names.py", "vf1_rename_family.py", "vf1_last_names.py", "vf1_copy_slot.py",
    "vf1_delete_slot.py", "vf1_move_slot.py", "vf1_revive_backfill.py", "vf1_retro_renames.py",
    "vf1_tree_last_names.py", "vf1_family_tree.py", "vf1_genealogy.py", "vf1_cut_names.py", "vf1_missing_joins.py",
    "vf1_number_names.py", "vf1_reconcile.py", "vf1_reconcile_view.py", "vf1_answered_questions.py",
    "vf1_game_speed.py", "vf1_skin_tones.py", "vf1_sliders.py", "vf1_custom_events.py",
    "vf1_custom_event_library.py", "vf1_save_folder_window.py", "vf1_save_folder.py",
    "vf1_custom_stuff_window.py", "vf1_custom_stuff.py",
)
# A patch's description in the manifest is shown whole but translated a sentence group at a time: each part at most
# MAX_ENGLISH (manifest_parts), so no line of a translation is longer than vf1tr.dll takes.
SENTENCE_END = re.compile(r"(?<=[.!?:)])\s+(?=[A-Z(\"'])")
CLAUSE_ENDS = (re.compile(r"(?<=;)\s+"), re.compile(r"(?<=:)\s+"), re.compile(r"(?<=,)\s+"))

_lock = threading.Lock()
_words: dict[str, str] = {}
_code = "en"


class Text(str):
    """A window line's English (W): the English itself, plus the name it is translated by."""
    __slots__ = ("name",)

    def __new__(cls, name: str, english: str):
        self = super().__new__(cls, english)
        self.name = name
        return self

    def __reduce__(self):
        return (Text, (self.name, str(self)))


def key_of(name: str, english: str) -> str:
    """The line's key in a translation file: patch/window.<name>~<hash>."""
    return tfmt.make_key(SOURCE, PREFIX + name, english)


def room_of(english: str) -> int:
    return min(ROOM_MAX, max(ROOM_MIN, 3 * len(english.encode("utf-8"))))


def W(name: str, english: str) -> Text:
    """Declares a window line; its English, unchanged (see T)."""
    return Text(name, english)


def _fill(text: str, values: dict) -> str:
    numbers = {k: v for k, v in values.items() if isinstance(v, int) and not isinstance(v, bool)}
    sexes = {k: v for k, v in values.items() if isinstance(v, str) and v in tfmt.PERSON_KEYS}
    try:
        text = tfmt.evaluate(text, _code, numbers, sexes)
    except (ValueError, IndexError):
        pass
    # A path (or an error quoting one) is shown in its ordinary form, never the \\?\ form the file calls use.
    return _VARIABLE.sub(lambda m: shown_path(values[m.group(1)]) if m.group(1) in values else m.group(0), text)


def _one(name: str | None, english: str) -> str:
    if name is not None and _words:
        try:
            return str(_words.get(key_of(name, english)) or english)
        except ValueError:          # a name no key can have
            return english
    return english


def T(text: str, english: str | None = None, /, **values) -> str:
    """The window line in the chosen translation, else its English; with values, its {name}s filled.

    T(W_constant) or T("name", "English"). A line longer than MAX_ENGLISH (a patch's description) is translated a
    part at a time (part_names). A plain str with no name (english None) is shown as it is: a mistake the tests
    catch."""
    if english is None:
        name = getattr(text, "name", None)
        english = str(text)
    else:
        name = text
    if len(english.encode("utf-8")) <= MAX_ENGLISH:
        shown = _one(name, english)
    else:
        shown = "".join(_one(part, part_english) + space for part, part_english, space in part_names(name, english))
    return _fill(shown, values) if values else shown


def _cut(text: str, where: re.Pattern, last_space: str = "") -> list[tuple[str, str]]:
    pieces: list[tuple[str, str]] = []
    at = 0
    for match in where.finditer(text):
        pieces.append((text[at:match.start()], match.group(0)))
        at = match.end()
    pieces.append((text[at:], last_space))
    return pieces


def parts_of(english: str) -> list[tuple[str, str]]:
    """A long line cut into parts of whole sentences, each at most MAX_ENGLISH bytes: [(part, the space after it)].
    The parts and spaces joined are the English again, byte for byte. A short line is one part."""
    pieces = _cut(english, SENTENCE_END)
    # a sentence longer than MAX_ENGLISH by itself (a long list) is cut after its semicolons, else its colons, else its
    # commas
    for finer in CLAUSE_ENDS:
        pieces = [bit for text, space in pieces
                  for bit in (_cut(text, finer, space) if len(text.encode("utf-8")) > MAX_ENGLISH else [(text, space)])]
    out: list[tuple[str, str]] = []
    for text, space in pieces:
        if out and len((out[-1][0] + out[-1][1] + text).encode("utf-8")) <= MAX_ENGLISH:
            out[-1] = (out[-1][0] + out[-1][1] + text, space)
        else:
            out.append((text, space))
    return out


def part_names(name: str, english: str) -> list[tuple[str, str, str]]:
    """[(the part's name, its English, the space after it)]: <name> alone for a short line, else <name>.1, .2 ..."""
    parts = parts_of(english)
    if len(parts) == 1:
        return [(name, english, "")]
    return [(f"{name}.{n}", text, space) for n, (text, space) in enumerate(parts, 1)]


def E(text: str, english: str | None = None, /, **values) -> str:
    """As T, always in English: for words that are both shown and written to a log or a file (the logs stay English).
    A function that builds such words takes ``tr=T`` (and calls ``tr("name", "English", ...)``) and is called with
    ``tr=E`` for the log."""
    english = str(text) if english is None else english
    return _fill(english, values) if values else english


def setting_label(setting) -> str:
    """A patch's name in the manifest (patcher/manifest.json), as the window shows it."""
    return T(f"setting.{setting.id}.label", setting.label)


def setting_description(setting) -> str:
    """A patch's description in the manifest, as the window shows it."""
    return T(f"setting.{setting.id}.description", setting.description) if setting.description else ""


def use(words: dict[str, str], code: str = "en") -> None:
    """Shows the windows in these words (key -> translation; empty for English)."""
    global _words, _code
    with _lock:
        _words = dict(words)
        _code = code or "en"


def read_file(path: Path | None) -> tuple[dict[str, str], str]:
    """(key -> translation, language code) of a translation file; nothing for None, an unreadable or a too big one."""
    if path is None:
        return {}, "en"
    import vf1_translations
    try:
        if path.stat().st_size > vf1_translations.MAX_FILE:
            return {}, "en"
        tf = tfmt.parse_bytes(path.read_bytes(), "vf1")
    except (OSError, ValueError):
        return {}, "en"
    return tf.translations(), tf.code


def load_chosen(choices: dict[str, str] | None = None, folder: Path | None = None) -> None:
    """Reads the translation chosen in the Translations window (vf1_translations.chosen_path)."""
    import vf1_translations
    use(*read_file(vf1_translations.chosen_path("vf1", choices, folder)))


reload = load_chosen
