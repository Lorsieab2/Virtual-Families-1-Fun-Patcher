"""My custom events also come by themselves (settings.ini [MoreEvents] CustomNatural): the player's own events join More
Events' natural draw, each as likely as its Draw weight: says. Emulated (tests/popup_emu.py): vf1fun.dll's own draw and
popup with the vanilla game's own dialog and fonts; then the check box in Custom Events' Settings... window, what the
patcher writes, and the library's two settings."""
from __future__ import annotations

import json
import re
import sys

import pytest

from conftest import MANIFEST, ROOT

import vf1_custom_events as ce
import vf1_patcher as vp
import vf1_patcher_gui as gui

sys.path.insert(0, str(ROOT / "tests"))
SETTINGS = "C:\\Game\\settings.ini"
COMPILED = f"C:\\Game\\{ce.COMPILED_NAME}"
POPUP, EMAIL = 2, 1
EVENTS = """\
Event: Light
Text: A light one.

Event: Heavy
Version: 3
Draw weight: 10000
Text: {name} has a visitor.
Choice: Hello
    Result: Hello.
    Money: +50

Event: Picked Only
Version: 3
Natural: no
Text: Never by itself.

Event: Letter
Version: 3
Kind: email
Draw weight: 9000
Text: A letter.

Event: Needs Presentation
Version: 3
Draw weight: 5
Text: Not now.
Choice: Fine
    Result: Fine.
Choice: Ask
    Outcome: 1
    If: presentation available
    Result: Dressed.
    Outcome: 1
    Result: Plain.
"""
HARNESS = r'''
static void __cdecl TEvent(int, int, int, int) {}
extern "C" __declspec(dllexport) int __cdecl T_Start(int natural, int percent) {
    LogsEvent = &TEvent;
    gMoreEventsOn = true;
    gMeCustomNatural = natural != 0;
    gMeReplacePercent = (unsigned)percent;
    LoadCustomEvents();
    return gCustomEventCount;
}
extern "C" __declspec(dllexport) void __cdecl T_Written(int index) { gCustomEvents[index].written = true; }
extern "C" __declspec(dllexport) unsigned __cdecl T_Weights(int email, int person) { return CeNaturalWeights(email != 0, person); }
extern "C" __declspec(dllexport) int __cdecl T_At(int email, int person, unsigned at) {
    int found = -1;
    CeNaturalWeights(email != 0, person, at, &found);
    return found;
}
extern "C" __declspec(dllexport) int __cdecl T_Natural(int kind, unsigned seed) {
    gCeSeed = seed;
    gCePlay.event = -1;
    return MeReplaceNatural(kind, (void *)0x5000) ? 1 : 0;
}
extern "C" __declspec(dllexport) int __cdecl T_Event() { return gCePlay.event; }
'''


@pytest.fixture(scope="module")
def dll(tmp_path_factory):
    pytest.importorskip("unicorn")
    import popup_emu
    return popup_emu.build(tmp_path_factory.mktemp("custom_natural"), HARNESS)


def start(dll, natural=1, percent=100, events=EVENTS):
    import popup_emu
    e = popup_emu.PopupEmu(dll)
    e.counted = []
    e.seam(0x491630, lambda e: (1, 0))                                       # the added events' day test: day
    e.seam(0x413210, lambda e: (e.counted.append((e.arg(0), e.arg(1))) or 0, 8))
    parsed = ce.parse(events, "t.txt")
    assert [ev.problems for ev in parsed] == [[]] * len(parsed)
    # the patcher asks for an outcome that can always come: here the last answer has none now
    e.files_on_disk[COMPILED] = re.sub(rb"(\r\nO[^\r]*Plain\.)", rb"\1\t5", ce.compile_events(parsed)[0])
    e.dll_call("P_Load", e.wide(SETTINGS))
    assert e.dll_call("T_Start", natural, percent) == len(parsed)
    return e


def test_the_draw_weights_are_exact(dll):
    e = start(dll)
    assert e.dll_call("T_Weights", 0, 0) == 10001                          # neither Natural: no nor the one that can't
    assert e.dll_call("T_Weights", 1, 0) == 9000
    popups = [e.dll_call("T_At", 0, 0, at) for at in (0, 1, 5000, 9999, 10000)]
    assert len(set(popups)) == 2 and {popups.count(k) for k in set(popups)} == {1, 4}
    assert e.dll_call("T_At", 1, 0, 0) == e.dll_call("T_At", 1, 0, 8999) not in popups
    # nobody home, and an event written in the game: none
    assert e.dll_call("T_Weights", 0, 0xFFFFFFFF) == 0
    for k in set(popups):
        e.dll_call("T_Written", k)
    assert e.dll_call("T_Weights", 0, 0) == 0


@pytest.mark.parametrize("kind, title, words", ((POPUP, "Heavy", "Maria has a visitor."),
                                                (EMAIL, "Letter", "From: Your Neighbors\nTo: The Miller Family\n\n")))
def test_it_comes_by_itself_free_and_counted(dll, kind, title, words):
    e = start(dll)
    clicks = [2, 1] if kind == POPUP else [1]
    e.turns = lambda popup: clicks.pop(0) if clicks else "end"
    came = 0
    for seed in range(1, 40):
        del e.frames[:], e.counted[:], e.boxes[:]
        if e.dll_call("T_Natural", kind, seed * 7919) and e.dll_call("T_Event") != 0xFFFFFFFF:
            came = 1
            break
        clicks[:] = [2, 1] if kind == POPUP else [1]
    assert came and e.frames[0]["title"] == title and e.frames[0]["text"].startswith(words)
    assert e.frames[0]["email"] == (kind == EMAIL)
    assert e.counted == [(4, 1), (5, 1)] and e.boxes == []                   # the two counts; no question
    assert e.money == 10000 + (50 if kind == POPUP else 0)                    # free


def test_off_or_under_the_chance_no_custom_event_comes(dll):
    for natural, percent in ((0, 100), (1, 0)):
        e = start(dll, natural, percent)
        for seed in range(1, 12):
            e.turns = lambda popup: "end"
            e.dll_call("T_Natural", POPUP, seed * 7919)
            assert e.dll_call("T_Event") == 0xFFFFFFFF
        if not percent:
            assert e.frames == []


# ---------------------------------------------------------------- the patcher
def test_the_settings_file(workdir, vanilla_unchanged):
    from test_engine import apply, ini
    out = workdir / "out"
    apply(workdir, game_dir=vanilla_unchanged, output_dir=out, enable=["CustomEvents", "MoreEvents"])
    assert "CustomNatural" not in vp.read_ini_section(ini(out), "MoreEvents")       # not given: left out (off)
    apply(workdir, output_dir=out, enable=["CustomEvents", "MoreEvents"], custom_events_natural="on",
          more_events_replace_percent=50)
    assert vp.read_ini_section(ini(out), "MoreEvents") == {"ReplacePercent": "50", "CustomNatural": "1"}
    apply(workdir, output_dir=out, enable=["CustomEvents", "MoreEvents"])            # kept
    assert vp.read_ini_section(ini(out), "MoreEvents") == {"ReplacePercent": "50", "CustomNatural": "1"}
    apply(workdir, output_dir=out, enable=["CustomEvents", "MoreEvents"], custom_events_natural="off")
    assert vp.read_ini_section(ini(out), "MoreEvents")["CustomNatural"] == "0"
    parse = vp.build_parser().parse_args
    assert parse(["apply", "--output-dir", "x", "--custom-events-natural", "on"]).custom_events_natural == "on"
    assert parse(["apply", "--output-dir", "x"]).custom_events_natural is None


def test_missing_is_off_in_the_game():
    src = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8")
    assert 'GetPrivateProfileIntW(L"MoreEvents", L"CustomNatural", 0, SettingsPath) == 1' in src
    assert "static bool gMeCustomNatural = false;" in src


@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    monkeypatch.setattr(ce, "default_folder", lambda: tmp_path / "Custom Events")
    window = gui.VF1PatcherGUI(root)
    window.manifest_var.set(str(MANIFEST))
    assert window.load_manifest_settings()
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def _labels(widget):
    out = [widget.cget("text")] if widget.winfo_class() == "TLabel" else []
    return out + [t for child in widget.winfo_children() for t in _labels(child)]


def test_the_check_box(app, tmp_path):
    assert app.custom_natural_var.get() is True                                    # on by default
    app.setting_vars["MoreEvents"].set(False)
    dialog = app.open_custom_events_window()
    assert dialog.natural_check.cget("text") == "My custom events also come by themselves"
    assert str(dialog.natural_check.cget("state")) == "disabled" and "Needs More Events." in _labels(dialog)
    dialog.close()
    app.setting_vars["MoreEvents"].set(True)
    dialog = app.open_custom_events_window()
    assert str(dialog.natural_check.cget("state")) == "normal" and "Needs More Events." not in _labels(dialog)
    dialog.natural_check.invoke()                                                  # kept at once
    dialog.close()
    assert json.loads((tmp_path / "local.json").read_text(encoding="utf-8"))["custom_events_natural"] is False
    assert gui.load_custom_events_natural() is False
    app.select_owners_defaults()
    assert app.custom_natural_var.get() is True and gui.load_custom_events_natural() is True
    app.custom_natural_var.set(False)
    app.select_default_settings()
    assert app.custom_natural_var.get() is True


def test_the_gui_hands_it_to_the_patcher(tmp_path):
    def given(**kw):
        return gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), output_dir=str(tmp_path),
                                         **kw).custom_events_natural
    assert (given(), given(custom_events_natural=True), given(custom_events_natural=False)) == (None, "on", "off")


def test_a_weight_out_of_range_is_refused():
    [ev] = ce.parse("Event: A\nVersion: 3\nDraw weight: 12\nText: a\n", "t.txt")
    assert ev.draw_weight == 12 and ev.problems == []
    ev.draw_weight = 0                                                             # as the library's box sets a wrong one
    ce._check(ev)
    assert ev.problems == ["Draw weight: write a whole number from 1 to 10,000"]


def test_no_text_says_that_every_risky_event_asks_first():
    """Only an event that is picked asks "at your own risk"; one that comes by itself does not, and the check
    box's own note says so."""
    import vf1_custom_event_library as lib
    note, health = str(gui.CUSTOM_EVENTS_NATURAL_NOTE), 'lowers health, sets the food to 0 or changes a family member'
    assert health in note and "can then come up without asking" in note
    assert "sets health to 0 (a death)" in note
    assert '"Natural: no" in its file keeps it out' in note
    native = (ROOT / "native" / "vf1fun" / "custom_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    hints = native.split("static const wchar_t *CeKindHint(int code) {", 1)[1].split("\n}\n", 1)[0]
    words = native.split("static void CeDescribe(const CeEvent &ev, CeBuf &b) {", 1)[1].split("\n}\n", 1)[0]
    texts = ["".join(re.findall(r'L"((?:[^"\\]|\\.)*)"', m)).replace('\\"', '"')
             for m in re.findall(r'TR\(((?:\s*L"(?:[^"\\]|\\.)*")+)\)', hints + words)]
    texts += [str(lib.HELP_TEXT), str(lib.CHANGES_FAMILY), *map(str, lib.RISKY.values())]
    texts += ce.compile_events(ce.parse("Event: A\nText: a\nHealth: -5\n", "t.txt"))[1]
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    texts += [p["description"] for p in manifest["settings"] if p["id"] == "CustomEvents"]
    asking = [t for t in texts if re.search(r"asks? [\"'](Do this )?at your own risk", t)]
    assert len(asking) == 6 + 2 + 5 + 1 + 1    # hints, the list's words, HELP_TEXT and RISKY, the report, the setting
    for text in asking:
        assert re.search(r"at your own risk\??[\"'] (first )?when you pick ", text), text
