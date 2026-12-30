"""Up to seven answers on a page of a custom event (IG_MAX_CHOICES), popup or e-mail: laid out by the popup's own code in
the game's own dialog, with the game's fonts and picture sizes (tests/popup_emu.py), whatever the answers' words, the
portrait and the text.

* nothing overlaps, nothing leaves the panel, and the panel stays on the 600 px screen;
* a page of more than four answers that leaves the text too little room gives up the portrait, then puts the answers'
  words into the text and A, B, C... on the buttons; the person is still the event's;
* a page of up to four answers is laid out as before, never lettered, and gives up the portrait only when its answers
  would sit on the text;
* the keys 1 to 7 pick an answer, and Enter and Esc press OK, only while those buttons show."""
from __future__ import annotations

import itertools
import sys

import pytest

from conftest import ROOT

import vf1_custom_events as ce

sys.path.insert(0, str(ROOT / "tests"))
SETTINGS = "C:\\Game\\settings.ini"
COMPILED = f"C:\\Game\\{ce.COMPILED_NAME}"
SCREEN = 600
SHORT = "Answer"
THREE_LINES = "Pack the whole house in"
LONG_TEXT = "The road is long and the sky is wide. " * 60
PORTRAIT = 170                                        # px: taller than any family member at home stands

HARNESS = r'''
static void __cdecl TEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) int __cdecl T_Start() {
    LoadCustomEvents();
    return gCustomEventCount;
}
extern "C" __declspec(dllexport) void __cdecl T_Play(int index) { PlayCustomEvent((void *)0x5000, index); }
extern "C" __declspec(dllexport) int __cdecl T_Mail(int index) {
    return CePlay((void *)0x5000, index, 0, true, 0) ? 1 : 0;
}
'''


def label(k: int, long: bool) -> str:
    """Answer k's words: one line, or as long as the format lets them be."""
    return (f"{k + 1} WWWW WWWW WWWW WWWW WWWW WWWW WWWW WWWW WWWW WWWW WWWW WWWW"[:60] if long else f"{SHORT} {k + 1}")


def event(title: str, counts, long=False, text="Hello {name}.") -> str:
    """An event with a page of counts[0] answers, whose first leads to a page of counts[1], ..."""
    out = [f"Event: {title}", "Version: 3"]
    for p, count in enumerate(counts):
        out += [f"Page: P{p}"] * bool(p) + [f"Text: {text}"]
        for k in range(count):
            out += [f"Choice: {label(k, long)}", f"    Result: Picked {k + 1}."]
            if k == 0 and p + 1 < len(counts):
                out.append(f"    Next: P{p + 1}")
    return "\n".join(out) + "\n"


@pytest.fixture(scope="module")
def dll(tmp_path_factory):
    pytest.importorskip("unicorn")
    import popup_emu
    return popup_emu.build(tmp_path_factory.mktemp("custom_answers"), HARNESS)


def start(dll, *events: str, portrait=0):
    import popup_emu
    e = popup_emu.PopupEmu(dll, portrait=portrait)
    parsed = ce.parse("\n".join(events), "t.txt")
    assert [ev.problems for ev in parsed] == [[]] * len(events)
    e.files_on_disk[COMPILED] = ce.compile_events(parsed)[0]
    e.dll_call("P_Load", e.wide(SETTINGS))
    assert e.dll_call("T_Start") == len(events)
    return e


def play(e, index: int, *clicks, mail=False) -> list[dict]:
    left = list(clicks)
    e.frames.clear()
    e.turns = lambda popup: left.pop(0) if left else "end"
    e.dll_call("T_Mail" if mail else "T_Play", index)
    return list(e.frames)


def check(f: dict) -> None:
    """Frame `f`: every answer under the one before, under the text, inside the panel; the panel on the screen."""
    assert 0 <= f["top"] < f["bottom"] <= SCREEN, f
    assert f["top"] < f["text_top"]
    text_bottom = f["text_top"] + min(f["box"], f["lines"] * f["line_height"])
    below = text_bottom
    for a in f["answers"]:
        assert a["top"] >= below, (a, below, f)
        below = a["top"] + a["height"]
    assert below <= f["bottom"], f
    assert f["arrows"] == (f["lines"] > f["visible"])                   # a text longer than its box scrolls
    if f["choices"] > 4:
        assert f["box"] >= 76, f


@pytest.mark.parametrize("mail", [False, True], ids=["popup", "e-mail"])
@pytest.mark.parametrize("portrait", [0, PORTRAIT])
def test_every_count_of_answers_fits(dll, mail, portrait):
    cases = list(itertools.product(range(8), (False, True), ("Hello {name}.", LONG_TEXT)))
    e = start(dll, *[event(f"E{i}", [n], long, text) for i, (n, long, text) in enumerate(cases)], portrait=portrait)
    for i, (n, long, text) in enumerate(cases):
        first, *rest = play(e, i, *([1] if n == 0 else [n + 1, 1]), mail=mail)
        assert first["choices"] == n and first["ok"] == (n == 0) and first["email"] == mail, cases[i]
        assert first["person"] == 0                                     # {name} and the effects keep the person
        check(first)
        words = [a["words"] for a in first["answers"]]
        if words and words[0] == "A":                                   # their words are in the text, in order
            assert n > 4 and words == list("ABCDEFG"[:n])
            assert first["text"].endswith("".join(f"\n{chr(65 + k)}: {label(k, long)}" for k in range(n)))
        else:
            assert words == [label(k, long) for k in range(n)]
        if n:
            assert rest[0]["text"].startswith(f"Picked {n}.") and rest[0]["ok"]     # the button clicked is the answer
            check(rest[0])
        if n <= 4 and not mail:
            assert words == [label(k, long) for k in range(n)]
            assert first["portrait"] == (not (n == 4 and long and portrait)), cases[i]


def test_many_answers_give_up_the_portrait_before_their_words(dll):
    e = start(dll, event("One line", [7], text=LONG_TEXT), event("Long", [7], True, LONG_TEXT), event("Four", [4]),
              portrait=PORTRAIT)
    one, long, four = (play(e, k)[0] for k in range(3))
    assert not one["portrait"] and [a["words"] for a in one["answers"]] == [label(k, False) for k in range(7)]
    assert not long["portrait"] and four["portrait"]
    e = start(dll, event("Room for it", [5]), portrait=0)
    assert play(e, 0)[0]["portrait"]                                    # kept while everything fits


def test_a_later_page_of_many_answers_has_its_room(dll):
    e = start(dll, event("Grows", [2, 7]), event("Grows long", [1, 7], True, LONG_TEXT), event("As before", [2, 4]),
              event("Alone", [2]), portrait=PORTRAIT)
    for k in range(2):
        first, second = play(e, k, 2)
        assert first["choices"] == 2 - k and second["choices"] == 7
        check(first)
        check(second)
        assert second["text"].startswith("Picked 1.\n\n")
    # without such a page the panel is the first page's alone, as it always was
    small, alone = play(e, 2)[0], play(e, 3)[0]
    assert [small[k] for k in ("top", "bottom", "text_top", "box")] == [alone[k] for k in ("top", "bottom", "text_top",
                                                                                           "box")]


TALLEST = 558                                         # px: the last step of the panel's art on a 600 px screen


def test_a_text_that_does_not_fit_gets_a_taller_panel_before_the_arrows(dll):
    """The panel's art grows in steps, and could come out a line too short for the words it was measured for."""
    line = "A line of a letter goes here and fills the box. "
    sizes = (1, 2, 3, 4, 5, 6, 8, 10, 14)
    # a few words: the panel is as tall as it always was, for 0 to 7 answers
    stock = {(False, 0): [238, 238, 302, 366, 366, 430, 494, 558], (True, 0): [238, 238, 302, 366, 430, 494, 558, 558],
             (False, 120): [366, 366, 430, 430, 494, 558, 494, 558]}
    for (mail, portrait), heights in stock.items():
        e = start(dll, *[event(f"E{n} {k}", [n], text=line * k if k else "Hi.") for n in range(8) for k in (0, *sizes)],
                  portrait=portrait)
        for n in range(8):
            pages = [play(e, n * (len(sizes) + 1) + k, mail=mail)[0] for k in range(len(sizes) + 1)]
            assert pages[0]["bottom"] - pages[0]["top"] == heights[n] and not pages[0]["arrows"], (mail, portrait, n)
            for f in pages:
                check(f)
                assert not f["arrows"] or f["bottom"] - f["top"] == TALLEST, (mail, portrait, n, f)


def test_the_example_e_mail_is_read_without_arrows(dll):
    text = (ROOT / "release" / "Custom Events" / "Example Custom Event (example, off).txt").read_text(encoding="utf-8")
    e = start(dll, text[text.index("Event: The Mystery Parcel"):].replace("Enabled: no", "Enabled: yes"))
    first, later = play(e, 0, 4, mail=True)                              # Send it back
    assert first["choices"] == 3 and first["lines"] == 5 and later["choices"] == 2
    for f in (first, later):
        check(f)
        assert not f["arrows"] and f["lines"] <= f["visible"]


def test_letters_when_even_close_together_the_words_leave_no_room(dll):
    """Seven answers of three lines each: their words follow the text, and scroll with it."""
    e = start(dll, event("Letters", [7], True), event("Later", [1, 7], True))
    [first, *_] = play(e, 0)
    check(first)
    assert [a["words"] for a in first["answers"]] == list("ABCDEFG") and first["arrows"] and first["lines"] > 20
    assert first["text"].startswith("Hello Maria.\n\nA: 1 WWWW") and first["person"] == 0
    [_, second, picked] = play(e, 1, 2, 8)
    check(second)
    assert [a["words"] for a in second["answers"]] == list("ABCDEFG")
    assert picked["text"].startswith("Picked 7.") and picked["ok"]


def test_the_scroll_arrows_have_their_own_ids(dll):
    e = start(dll, event("Seven", [7], text=LONG_TEXT))
    down = play(e, 0, 21, 21, 20, 7)                                    # down, down, up, then answer 6 (id 7)
    assert [f["first"] for f in down[:4]] == [0, 3, 6, 3] and down[4]["text"].startswith("Picked 6.")


ENTER, ESCAPE, PAD_ENTER, KEY_1, PAD_1 = 40, 41, 88, 30, 89                 # SDL scan codes


@pytest.mark.parametrize("mail", (False, True), ids=("popup", "email"))
@pytest.mark.parametrize("first", (KEY_1, PAD_1), ids=("row", "pad"))
def test_the_number_keys_pick_an_answer(dll, first, mail):
    e = start(dll, event("Seven", [7]), event("Two", [2, 7]))
    for k in range(7):
        frames = play(e, 0, ("key", first + k, 0), ("key", ENTER, 0), mail=mail)
        assert len(frames) == 2 and frames[1]["text"].startswith(f"Picked {k + 1}."), k
    # a page of two answers: 3 to 7 do nothing; the next page's answers have their own keys
    frames = play(e, 1, ("key", first + 2, 0), ("key", first + 6, 0), ("key", first, 0), ("key", first + 6, 0),
                  mail=mail)
    assert [f["choices"] for f in frames[:4]] == [2, 2, 2, 7] and frames[4]["text"].startswith("Picked 7.")


@pytest.mark.parametrize("key", (ENTER, ESCAPE, PAD_ENTER))
def test_enter_and_esc_press_ok_and_never_answer(dll, key):
    e = start(dll, event("Seven", [7]))
    frames = play(e, 0, ("key", key, 0), 2, ("key", KEY_1, 0), ("key", key, 0))
    assert [f["choices"] for f in frames] == [7, 7, 0, 0]                 # a question stays; 1 does nothing on OK
    assert frames[2]["ok"] and frames[2]["text"].startswith("Picked 1.")   # and the key closed it


def test_a_held_key_and_other_keys_do_nothing(dll):
    e = start(dll, event("Seven", [7]))
    frames = play(e, 0, ("key", KEY_1, 1), ("key", 44, 0), ("key", KEY_1 + 7, 0), ("key", PAD_1 + 7, 0), 2,
                  ("key", ENTER, 1), 1)
    assert [f["choices"] for f in frames] == [7] * 5 + [0, 0]
