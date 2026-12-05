"""The patcher's events in the GAME'S OWN popup and the computer's own mail (native/vf1fun/ingame_popup.inc,
event_mail.inc), as the Virtual Villagers patcher shows its island events (VVFP-ref origin/main:
native/vvfp_more_island_events/adv_vv345.inc, native/shared/vvfp_multi_answer.h, native/shared/one_popup.h,
native/vvfp_scrolling_popups/vvfp_scrolling_popups.c).

Pinned here: every address and stock byte the two files rely on, read from the vanilla executable; the game's own
Random Event dialog constructor 0x41A970 run in Unicorn (tests/ui_emu.py) with an event object built the way
ingame_popup.inc builds its own, so what the DLL reads from the dialog (its buttons, its text box, its panel, the
"ok to show" byte) is what the game really makes; the e-mail file's format; and the owner's font rule (2026-12-05:
every event is drawn in the game's own fonts, never a Windows font).
"""
from __future__ import annotations

import json
import os
import re
import struct
from pathlib import Path

import pytest

from conftest import ROOT

NATIVE = ROOT / "native" / "vf1fun"
POPUP = (NATIVE / "ingame_popup.inc").read_text(encoding="utf-8")
MAIL = (NATIVE / "event_mail.inc").read_text(encoding="utf-8")
MORE = (NATIVE / "more_events.inc").read_text(encoding="utf-8")
CUSTOM = (NATIVE / "custom_events.inc").read_text(encoding="utf-8")
EVENTS = (NATIVE / "events.inc").read_text(encoding="utf-8")
CPP = (NATIVE / "vf1fun.cpp").read_text(encoding="utf-8")


def _exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    game = Path(os.environ["VF1_VANILLA_DIR"])
    if not (game / "Virtual Families.exe").is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return game


@pytest.fixture(scope="module")
def image():
    import pefile
    pe = pefile.PE(str(_exe() / "Virtual Families.exe"), fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    mapped = pe.get_memory_mapped_image()
    return lambda a, n: bytes(mapped[a - base:a - base + n])


def _hex_bytes(text: str) -> bytes:
    return bytes(int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})\b", text))


# ===================================================================== the game's own code, as the files rely on it
def test_every_popup_site_holds_the_stock_bytes_the_dll_checks(image):
    sites = re.findall(r"\{ (0x[0-9A-F]{6}), \{ ([^}]*) \}, (\d+) \}", POPUP.split("IgSites[] = {", 1)[1].split("};", 1)[0])
    assert len(sites) == 9
    for address, raw, n in sites:
        want = _hex_bytes(raw)
        assert len(want) == int(n) and image(int(address, 16), len(want)) == want, address
    table = re.search(r"stockVtable\[\] = \{([^}]*)\}", POPUP).group(1)
    stock = [int(x, 16) for x in re.findall(r"0x([0-9A-F]+)", table)]
    assert struct.unpack("<13I", image(0x4B5A70, 52)) == tuple(stock)


def test_every_mail_site_holds_the_stock_bytes_the_dll_checks(image):
    body = MAIL.split("static bool EvMailStock() {", 1)[1].split("\n}\n", 1)[0]
    for name, address in (("push", 0x424500), ("has", 0x424030), ("pop", 0x423FA0)):
        want = _hex_bytes(re.search(name + r"\[\] = \{([^}]*)\}", body).group(1))
        assert image(address, len(want)) == want, name

    def call_target(site):
        raw = image(site, 5)
        assert raw[0] == 0xE8
        return (site + 5 + struct.unpack("<i", raw[1:])[0]) & 0xFFFFFFFF
    assert call_target(0x44507D) == 0x41B3A0     # opening a type-1 mail: FireEmailEvent
    assert call_target(0x44531D) == 0x424500     # the island-event check queues the game's own e-mail
    assert call_target(0x445353) == 0x41B360     # ... or shows a Popup Event at once
    assert image(0x44531C, 1) == b"\x55"          # push ebp: the type (1)
    assert call_target(0x444FFD) == 0x423FA0     # dropping someone on the computer takes the first mail
    assert "{ 0x44507D, 0xE8, 0x41B3A0 }" in MAIL and "{ 0x44531D, 0xE8, 0x424500 }" in MAIL


def test_the_string_table_has_ids_with_no_entry_to_borrow(image):
    """0x450230 fills the slot of each id 0..0x675 from the exe's own table (0x4F5618, 0x66C entries of 16 bytes,
    the id first) and leaves the others empty: those are the ids IgFreeStringId may borrow for the constructor."""
    assert image(0x450230, 5) == b"\xb9\x18\x56\x4f\x00"                    # mov ecx, 0x4F5618
    assert image(0x450241, 5) == b"\x3d\x6c\x06\x00\x00"                    # cmp eax, 0x66C
    assert image(0x45024A, 7) == b"\x89\x0c\x95\x40\xe8\x56\x00"            # mov [edx*4 + 0x56E840], ecx
    assert image(0x450254, 6) == b"\x81\xfa\x76\x06\x00\x00"                # cmp edx, 0x676
    ids = {struct.unpack("<I", image(0x4F5618 + 16 * i, 4))[0] for i in range(0x66C)}
    free = [i for i in range(1, 0x676) if i not in ids]
    assert len(free) >= 1 and max(free) == 0x674
    assert "IgStringIds = 0x675;" in POPUP and "for (int id = IgStringIds; id >= 1; --id)" in POPUP


def test_the_art_is_the_games_own(image):
    """The answers are the dialog's own ultra_wide_button.png; the scroll arrows the family tree's own."""
    import vf1_game_art as ga
    assert ga.TABLE[0x22][0] == "ultra_wide_button.png"
    assert ga.TABLE[0xC7][0] == "arrowup.png" and ga.TABLE[0xC8][0] == "arrowdown.png"
    assert "IgAnswerImage = 0x22;" in POPUP and "IgArrowUpImage = 0xC7, IgArrowDownImage = 0xC8;" in POPUP


# ===================================================================== the game's own dialog, run
class _Event:
    """An event object as ingame_popup.inc builds its own: a vtable of 17 entries, each a stub the test answers."""

    def __init__(self, emu, email: bool, person: int, text_id: int):
        self.emu, self.asked, self.at_text = emu, [], None
        self.obj = emu.alloc(0x10)
        vt = emu.alloc(17 * 4)
        emu.w32(self.obj, vt)
        stubs = emu.alloc(17 * 4)
        answers = {2: (0, 0), 3: (text_id, 0), 4: (1 if person else 0, 0), 5: (1 if email else 0, 0),
                   6: (0, 0), 7: (0, 0), 8: (person, 0), 9: (0, 0), 10: (0, 0), 11: (0, 4), 16: (0, 0)}
        for k in range(17):
            stub = stubs + 4 * k
            emu.u.mem_write(stub, b"\xC3")
            emu.w32(vt + 4 * k, stub)
            value, clean = answers.get(k, (0, 0))
            emu.hooks[stub] = self._answer(k, value, clean)
            from unicorn import UC_HOOK_CODE
            emu.u.hook_add(UC_HOOK_CODE, emu._code, begin=stub, end=stub)

    def _answer(self, k, value, clean):
        def run():
            self.asked.append(k)
            if k == 3:
                from unicorn.x86_const import UC_X86_REG_ECX
                self.at_text = self.dialog_now()
            self.emu._return(value, clean)
        return run

    def dialog_now(self):
        d = self.dialog
        return {f: self.emu.r32(d + f) for f in (0x14, 0x18, 0x1C, 0x20, 0x84C, 0x850, 0x854, 0x858, 0x85C, 0x860, 0x864, 0x868)}


@pytest.fixture(scope="module")
def emu_class():
    import ui_emu
    return ui_emu


def _stand_ins(emu):
    """What the constructor reads that ui_emu.py does not stand in for: the game's screen object (0x50025C: its
    +0x24 is asked for the screen's mode; 0 here)."""
    zero = emu.alloc(4)
    emu.u.mem_write(zero, b"\x31\xC0\xC3")                         # xor eax, eax; ret
    vt = emu.alloc(64 * 4)
    for k in range(64):
        emu.w32(vt + 4 * k, zero)
    screen = emu.alloc(0x100)
    emu.w32(screen, vt)
    emu.w32(0x50025C, screen)


def _construct(ui_emu, email: bool, with_person: bool):
    emu = ui_emu.UiEmu(_exe())
    _stand_ins(emu)
    person = emu.alloc(0x14700) if with_person else 0
    ev = _Event(emu, email, person, 0x675)
    dialog = emu.alloc(0x900)
    ev.dialog = dialog
    emu.call(0x41A970, (ev.obj,), ecx=dialog)
    return emu, ev, dialog


@pytest.mark.parametrize("email", [False, True])
def test_the_games_own_dialog_takes_the_dlls_event(emu_class, email):
    """The constructor asks the event exactly the entries ingame_popup.inc gives, asks the text's id only once its
    buttons and its text box are made (IgEvTextId reads them then), and shows it (+0x4C) with a person."""
    emu, ev, d = _construct(emu_class, email, True)
    assert emu.r32(d) == 0x4B5A70                                  # the game's CIslandEventDlg
    assert emu.u.mem_read(d + 0x4C, 1)[0] == 1                     # shown
    assert 3 in ev.asked and 4 in ev.asked and 8 in ev.asked       # the text, "two choices", the person
    assert set(ev.asked) <= set(range(17))
    at = ev.at_text
    assert at[0x860] and at[0x864] and at[0x868]                   # both answers and OK exist when +0x0C is asked
    assert at[0x85C] == 0x1B0                                      # the text box: 0x1B0 wide (IgSites pins it)
    for f in (0x860, 0x864, 0x868):                                # the same buttons stay
        assert emu.r32(d + f) == at[f]
    assert emu.r32(d + 0x854) + emu.r32(d + 0x85C) <= emu.r32(d + 0x1C)   # the text box inside the panel
    assert emu.r32(d + 0x838) != 0                                 # the person (the portrait)
    assert emu.r32(d + 0x854) > emu.r32(d + 0x14)                  # the text inside the panel
    assert emu.r32(d + 0x858) > emu.r32(d + 0x850)                 # below the title
    assert emu.r32(d + 0x82C) != 0                                 # the font the dialog draws its text in


def test_without_a_person_the_game_makes_ok_alone(emu_class):
    """No person: "two choices" is false (ingame_popup.inc IgEvChoices) and the game still shows it, with OK only;
    this file then makes every answer itself."""
    emu, ev, d = _construct(emu_class, False, False)
    assert emu.u.mem_read(d + 0x4C, 1)[0] == 1
    assert emu.r32(d + 0x868) != 0 and emu.r32(d + 0x860) == 0 and emu.r32(d + 0x864) == 0
    # the game puts the text on the title's line here: IgRun moves it two lines below the title
    assert emu.r32(d + 0x858) == emu.r32(d + 0x850)
    assert "if (gIg.textTop < *(int *)(d + 0x850) + 2 * gIg.lineHeight)" in POPUP


# ===================================================================== the structure the files keep
def test_the_popup_is_the_games_own_and_runs_modally_like_the_games():
    run = POPUP.split("static bool IgRun(", 1)[1].split("\n}\n", 1)[0]
    assert run.index("IgStringSlots[gIg.borrowedId] = &gIg.entry;") < run.index("IgConstruct()")
    assert "IgStringSlots[gIg.borrowedId] = 0;" in POPUP.split("static bool IgConstruct()", 1)[1].split("\n}\n", 1)[0]
    assert run.index("gIgDialogVtable[3] = (void *)&IgDialogMessage;") < run.index("IgModal();")
    assert run.index("IgModal();") < run.index("IgDialogDtor(gIgDialog);")
    # all sites or none: nothing is shown unless every stock byte holds
    assert "!IgReady()" in run
    # answers are never added or taken inside a click (VV's rule): the click only notes it
    click = POPUP.split("static bool __fastcall IgDialogMessage(", 1)[1].split("\n}\n", 1)[0]
    assert "AddControl" not in click and "IgRemoveControl" not in click and "IgTakeButtonsOff" not in click
    assert "gIg.pendingAnswer = param - IG_ID_CHOICE;" in click
    draw = POPUP.split("static void __fastcall IgDialogDraw(", 1)[1].split("\n}\n", 1)[0]
    assert draw.index("IgTakeButtonsOff();") < draw.index("IgLayout();")
    # a word wider than the box is broken between characters (the game's own wrapper would loop for ever)
    assert "the first word does not fit: break it" in POPUP and "0x409D70" not in POPUP.split("// ---- text", 1)[1]


def test_up_to_four_answers_and_the_text_scrolls_never_cut():
    assert "IG_MAX_CHOICES = 4" in POPUP
    assert "IgMakeButton(IG_ID_CHOICE + k, IgAnswerImage)" in POPUP
    assert "IgMakeButton(IG_ID_UP, IgArrowUpImage)" in POPUP and "IgMakeButton(IG_ID_DOWN, IgArrowDownImage)" in POPUP
    assert '"SDL_AddEventWatch"' in POPUP and "0x403u" in POPUP                   # the mouse wheel
    assert "IG_TEXT_BYTES = 65536" in POPUP and "IG_MAX_LINES = 8192" in POPUP


def test_every_event_uses_the_in_game_popup():
    assert '#include "ingame_popup.inc"' in CPP and '#include "event_mail.inc"' in CPP
    assert CPP.index('#include "ingame_popup.inc"') < CPP.index('#include "custom_events.inc"')
    assert CPP.index('#include "outfits.inc"') < CPP.index('#include "event_mail.inc"')
    assert "IgRun(scene, gCeTitle, &gCeFirst, person, false, CeAnswer)" in CUSTOM
    assert "IgRun(scene, gMeTitle, &gMeFirst, person, e.kind == ME_EMAIL, MeAnswer)" in MORE
    handler = CPP.split("static bool __fastcall StoreHandleMessage(", 1)[1].split("\n}\n", 1)[0]
    assert handler.index("ShowUpgrades();") < handler.index("FirePickedEvent(scene, picked);")
    assert handler.index("ShowUpgrades();") < handler.index("PlayCustomEvent(scene, picked);")
    assert handler.count("LeaveFullscreen") == 1                    # only the Upgrades menu's own windows


def test_picked_emails_wait_on_the_computer_and_survive_save_and_load():
    picked = EVENTS.split("static void FirePickedEvent(void *scene, int index) {", 1)[1].split("\n}\n", 1)[0]
    assert "EvMailQueue(EV_MAIL_GAME, index, cost)" in picked
    more = MORE.split("static void MePlayPicked(int k, void *scene) {", 1)[1].split("\n}\n", 1)[0]
    assert more.index("EvMailQueue(EV_MAIL_MORE, k, cost)") < more.index("MeCountEvent();")
    features = (NATIVE / "features.inc").read_text(encoding="utf-8")
    assert "EventMailAfterLoad(state, slot);" in features and "EventMailAfterSave(state, slot);" in features
    assert "EventMailReset();" in features
    assert '"Virtual Families 1 Patcher Data\\\\Event Mail"' in MAIL
    assert "InstallEventMail();" in CPP and CPP.index("InstallMoreEvents();") < CPP.index("InstallEventMail();")


# ===================================================================== the e-mail file
def _fnv(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def mail_file(save_sum: int, natural: int, items) -> bytes:
    """The file event_mail.inc writes (EvMailEncode)."""
    body = b"VF1EMAIL" + struct.pack("<II", 1, 36 + 12 * len(items) + 8) + struct.pack("<Q", save_sum)
    body += struct.pack("<III", natural, len(items), 0)
    for kind, index, cost in items:
        body += struct.pack("<iii", kind, index, cost)
    return body + struct.pack("<Q", _fnv(body))


def test_the_mail_file_layout_is_the_one_the_dll_writes():
    assert "static const unsigned kMailHead = 36;" in MAIL
    assert 'memcpy(out, "VF1EMAIL", 8);' in MAIL
    enc = MAIL.split("static unsigned EvMailEncode(", 1)[1].split("\n}\n", 1)[0]
    for line in ("OutfitPut32(out + 8, kMailFileVersion);", "OutfitPut32(out + 12, size);",
                 "OutfitPut32(out + 16, (unsigned)saveSum);", "OutfitPut32(out + 24, gMailNatural ? 1u : 0u);",
                 "OutfitPut32(out + 28, (unsigned)gMailCount);"):
        assert line in enc
    f = mail_file(0x1122334455667788, 1, [(1, 12, 2000), (2, 3, 0)])
    assert len(f) == 36 + 24 + 8 and f[:8] == b"VF1EMAIL"


def test_the_patchers_slot_tools_know_the_mail_files(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_copy_slot as cs
    import vf1_save as vs
    assert vs.file_owner(Path(f"{vs.PATCHER_DATA}/Event Mail/Virtual Families3.ldw.dat"))[0] == 3
    folder = tmp_path
    (folder / "Virtual Families2.ldw").write_bytes(b"x")
    mail = folder / vs.PATCHER_DATA / "Event Mail"
    mail.mkdir(parents=True)
    (mail / "Virtual Families2.ldw.dat").write_bytes(mail_file(1, 0, [(1, 5, 2000)]))
    assert Path(vs.PATCHER_DATA) / "Event Mail" / "Virtual Families2.ldw.dat" in cs.slot_files(folder, 2)


# ===================================================================== the owner's font rule
WINDOWS_TEXT = re.compile(r"\b(CreateFont\w*|DrawText\w*|TextOut\w*|ExtTextOut\w*|DialogBox\w*|CreateDialog\w*|"
                          r"SetWindowText\w*|SetDlgItemText\w*|MessageBox\w*|GetDC|SelectObject|HFONT|"
                          r"CreateWindow\w*|Template)\b")


def _code_only(text: str) -> str:
    return re.sub(r"//[^\n]*", "", text)


def test_no_event_text_is_ever_drawn_with_a_windows_font():
    """The owner (2026-12-05): every event popup, stock and ours, in the game's own fonts; no Windows / GDI font
    anywhere in an event. The popup's text is drawn by the game's own text draw 0x409450 in the dialog's own font
    (+0x82C), its answers' words by the game's own button text in the game's font, its title by the game's own body
    draw; the event code has no window, dialog template or GDI text call of its own."""
    event_code = {
        "ingame_popup.inc": POPUP,
        "event_mail.inc": MAIL,
        "more_events.inc (playing)": MORE.split("typedef void (__cdecl *MeLogFn)", 1)[1].split("static void MeGiveBack", 1)[0],
        "custom_events.inc (playing)": CUSTOM.split("// ---- the event's popup", 1)[1].split("// ---- the list on", 1)[0],
    }
    for name, text in event_code.items():
        bad = WINDOWS_TEXT.findall(_code_only(text))
        assert not bad, (name, bad)
    draw = POPUP.split("static void __fastcall IgDialogDraw(", 1)[1].split("\n}\n", 1)[0]
    assert "IgDrawN(gIg.impl," in draw and "gIg.font)" in draw
    assert "gIg.font = *(void **)(d + 0x82C);" in POPUP                       # the dialog's own font
    assert "IgDrawN = (IgDrawNFn)0x409450;" in POPUP                           # the game's own counted text draw
    assert "ButtonSetText(b, gIg.shown.labels[k], colour, colour, colour, font);" in POPUP
    assert "void *font = *(void **)StringsGet();" in POPUP                    # the game's font for the answers
    # the patcher's own Windows pages (settings and lists) are no event popup
    pages = set()
    for f in NATIVE.glob("*.*"):
        if f.suffix in (".cpp", ".inc", ".h"):
            pages |= set(re.findall(r"static Template &(\w+)\(\)", f.read_text(encoding="utf-8")))
    assert not [p for p in pages if "Popup" in p], pages


def test_letters_the_game_fonts_lack_come_from_render_unicode_with_in_game_fonts():
    """vf1text.dll (Render Unicode with In-Game Fonts) hooks the same text draw 0x409450 and draws a letter the
    game's font lacks with glyphs made to match it: More Events and Custom Events require it (a bold Requires: line
    in their descriptions, ticked automatically)."""
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    rows = {s["id"]: s for s in manifest["settings"]}
    for sid in ("MoreEvents", "CustomEvents"):
        assert "RenderUnicodeInGameFonts" in rows[sid].get("requires", []), sid
    text = (ROOT / "native" / "vf1text" / "vf1text.cpp").read_text(encoding="utf-8")
    assert "{ 0x409450, { 0x83, 0xEC, 0x4C, 0x8B, 0x44, 0x24, 0x68 }, 7, (void *)&DrawStringN }" in text
    # ingame_popup.inc accepts vf1text's jump at the text draw (its DrawStringN is the text draw)
    assert "s.address == 0x409450 && !IgSiteBytes(s) && *(const unsigned char *)s.address == 0xE9" in POPUP
