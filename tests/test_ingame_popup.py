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
import vf1_save_layout as layout  # noqa: E402

NATIVE = ROOT / "native" / "vf1fun"
WRAP = (NATIVE / "ingame_wrap.h").read_text(encoding="utf-8")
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
def _run() -> str:
    """IgRun's body, with the pieces it runs (building the panel until the text fits, taking it over)
    where it first runs them."""
    body = lambda head: POPUP.split(head, 1)[1].split("\n}\n", 1)[0]                      # noqa: E731
    return (body("static bool IgRun(").replace("IgBuildFit()", body("static bool IgBuildFit() {"), 1).replace(
        "IgBuild()", body("static bool IgBuild() {"), 1)
            .replace("IgTakeOver();", body("static void IgTakeOver() {"), 1))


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
    # (with a wrapped title: two lines below its last line)
    assert "int least = *(int *)(d + 0x850) + (gIg.titleLines + 1) * gIg.lineHeight;" in POPUP
    assert "if (gIg.textTop < least) gIg.textTop = least;" in POPUP


# ===================================================================== the structure the files keep
def test_the_popup_is_the_games_own_and_runs_modally_like_the_games():
    run = _run()
    assert run.index("IgStringSlots[gIg.borrowedId] = &gIg.entry;") < run.index("IgConstruct()")
    assert "IgStringSlots[gIg.borrowedId] = 0;" in POPUP.split("static bool IgConstruct()", 1)[1].split("\n}\n", 1)[0]
    assert run.index("gIgDialogVtable[3] = (void *)&IgDialogMessage;") < run.index("IgModal();")
    assert run.index("IgModal();") < run.rindex("IgDialogDtor(gIgDialog);")   # (the first is a too-tall first build's)
    # all sites or none: nothing is shown unless every stock byte holds
    assert "!IgReady()" in run
    # answers are never added or taken inside a click (VV's rule): the click only notes it
    click = POPUP.split("static bool __fastcall IgDialogMessage(", 1)[1].split("\n}\n", 1)[0]
    assert "AddControl" not in click and "IgRemoveControl" not in click and "IgTakeButtonsOff" not in click
    assert "gIg.pendingAnswer = param - IG_ID_CHOICE;" in click
    draw = POPUP.split("static void __fastcall IgDialogDraw(", 1)[1].split("\n}\n", 1)[0]
    assert draw.index("IgTakeButtonsOff();") < draw.index("IgLayout();")
    # a word wider than the box is broken between characters (the game's own wrapper would loop for ever)
    assert "the first word does not fit: break it" in WRAP and "0x409D70" not in POPUP.split("// ---- text", 1)[1]


def test_up_to_seven_answers_and_the_text_scrolls_never_cut():
    """Seven since format version 3; tests/test_custom_event_answers.py runs the layout of every count."""
    assert "IG_MAX_CHOICES = 7" in POPUP
    assert "IgMakeButton(IG_ID_CHOICE + k, IgAnswerImage)" in POPUP
    assert "IgMakeButton(IG_ID_UP, IgArrowUpImage)" in POPUP and "IgMakeButton(IG_ID_DOWN, IgArrowDownImage)" in POPUP
    assert '"SDL_AddEventWatch"' in POPUP and "0x403u" in POPUP                   # the mouse wheel
    assert "IG_TEXT_BYTES = 262144" in POPUP and "IG_MAX_LINES = 40960" in POPUP


def test_every_event_uses_the_in_game_popup():
    assert '#include "ingame_popup.inc"' in CPP and '#include "event_mail.inc"' in CPP
    assert CPP.index('#include "ingame_popup.inc"') < CPP.index('#include "custom_events.inc"')
    assert CPP.index('#include "outfits.inc"') < CPP.index('#include "event_mail.inc"')
    assert "IgRun(scene, gCeTitle, &gCeFirst, email ? -1 : person, email, CeAnswer, CeManyAnswers)" in CUSTOM
    assert "IgRun(scene, gMeTitle, &gMeFirst, person, e.kind == ME_EMAIL, MeAnswer)" in MORE
    handler = CPP.split("static bool __fastcall StoreHandleMessage(", 1)[1].split("\n}\n", 1)[0]
    assert handler.index("ShowUpgrades();") < handler.index("FirePickedEvent(scene, picked);")
    assert handler.index("ShowUpgrades();") < handler.index("PlayCustomEvent(scene, picked);")
    assert handler.count("LeaveFullscreen") == 1                    # only the Upgrades menu's own windows


def test_picked_emails_wait_on_the_computer_and_survive_save_and_load():
    picked = EVENTS.split("static void FirePickedEvent(void *scene, int index) {", 1)[1].split("\n}\n", 1)[0]
    assert "EvMailQueue(EV_MAIL_GAME | (over ? EV_MAIL_OVERRIDE : 0), index, cost)" in picked
    more = MORE.split("static void MePlayPicked(int k, void *scene, bool force) {", 1)[1].split("\n}\n", 1)[0]
    assert more.index("EvMailQueue(EV_MAIL_MORE | (force ? EV_MAIL_OVERRIDE : 0), k, cost)") < more.index("MeCountEvent();")
    features = (NATIVE / "features.inc").read_text(encoding="utf-8")
    assert "EventMailAfterLoad(state, slot);" in features and "EventMailAfterSave(state, slot);" in features
    assert "EventMailReset();" in features
    assert 'vf1_route_sidecar(&route, s, "Event Mail", ".dat")' in MAIL      # native/common/save_route.h
    assert "InstallEventMail();" in CPP and CPP.index("InstallMoreEvents();") < CPP.index("InstallEventMail();")


# ===================================================================== the e-mail file
def _fnv(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def mail_file(save_sum: int, natural: int, items, save_size: int = 0) -> bytes:
    """The file event_mail.inc writes (EvMailEncode)."""
    body = b"VF1EMAIL" + struct.pack("<II", 1, 36 + 12 * len(items) + 8) + struct.pack("<Q", save_sum)
    body += struct.pack("<III", natural, len(items), save_size)
    for kind, index, cost in items:
        body += struct.pack("<iii", kind, index, cost)
    return body + struct.pack("<Q", _fnv(body))


def test_the_mail_file_layout_is_the_one_the_dll_writes():
    assert "static const unsigned kMailHead = 36;" in MAIL
    assert 'memcpy(out, "VF1EMAIL", 8);' in MAIL
    enc = MAIL.split("static unsigned EvMailEncode(", 1)[1].split("\n}\n", 1)[0]
    for line in ("OutfitPut32(out + 8, kMailFileVersion);", "OutfitPut32(out + 12, size);",
                 "OutfitPut32(out + 16, (unsigned)saveSum);", "OutfitPut32(out + 24, gMailNatural ? 1u : 0u);",
                 "OutfitPut32(out + 28, (unsigned)gMailCount);", "OutfitPut32(out + 32, saveSize);"):
        assert line in enc
    f = mail_file(0x1122334455667788, 1, [(1, 12, 2000), (2, 3, 0)])
    assert len(f) == 36 + 24 + 8 and f[:8] == b"VF1EMAIL"


def test_the_patchers_slot_tools_know_the_mail_files(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_copy_slot as cs
    import vf1_save as vs
    assert vs.file_owner(Path(f"{layout.DATA}/Event Mail/Virtual Families3.ldw.dat"))[0] == 3
    folder = tmp_path
    (folder / "Virtual Families2.ldw").write_bytes(b"x")
    mail = folder / layout.DATA / "Event Mail"
    mail.mkdir(parents=True)
    (mail / "Virtual Families2.ldw.dat").write_bytes(mail_file(1, 0, [(1, 5, 2000)]))
    assert Path(layout.DATA) / "Event Mail" / "Virtual Families2.ldw.dat" in cs.slot_files(folder, 2)



def test_rename_family_and_game_speed_carry_the_mail_file_along(tmp_path):
    """Our own tools that rewrite a save (Rename Family, Game Speed, Repair Saves & Logs, a paused backup: every one
    goes through vf1_genealogy.children_rekeys) give the Event Mail file the new save's hash and size, as they do the
    Children, Revive and Skin Tones files, so a paid e-mail waiting on the computer is still there after them."""
    import sys
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_genealogy as gen
    import vf1_save as vs
    before, after = b"save before" * 50, b"save after!" * 51
    folder = tmp_path
    mail = folder / layout.DATA / "Event Mail"
    mail.mkdir(parents=True)
    path = mail / "Virtual Families3.ldw.dat"
    data = mail_file(_fnv(before), 1, [(1, 12, 2000), (2, 70, 2000)], len(before))
    path.write_bytes(data)
    assert gen.sidecar_key(data) == (_fnv(before), len(before))
    found = gen.children_rekeys(folder, 3, [(before, after)])
    assert [(p, old) for p, old, _new in found] == [(path, data)]
    new = found[0][2]
    assert gen.sidecar_key(new) == (_fnv(after), len(after))
    assert new[:16] == data[:16] and new[24:32] == data[24:32] and new[36:-8] == data[36:-8]   # the e-mails unchanged
    # another slot's file, or a file for a save the tool did not rewrite, is left alone
    assert gen.children_rekeys(folder, 2, [(before, after)]) == []
    assert gen.children_rekeys(folder, 3, [(b"other", after)]) == []
    for tool in ("vf1_rename_family.py", "vf1_game_speed.py", "vf1_save_backup.py", "vf1_log_tools.py"):
        assert "children_rekeys(" in (ROOT / "patcher" / tool).read_text(encoding="utf-8"), tool


def test_a_mail_file_for_another_save_is_given_back_never_dropped():
    load = MAIL.split("static void EventMailAfterLoad(void *state, int slot) {", 1)[1].split("\n}\n", 1)[0]
    assert "EvMailTake(file, got, saveSum, saveSize, path, slot);" in load
    take = MAIL.split("static void EvMailTake(const unsigned char *file", 2)[2].split("\n}\n", 1)[0]
    assert "if (r == 0) {" in take and "EvMailGiveBackUnmatched(mail, count + badCount, path, slot);" in take
    assert "EvMailGiveBackUnknown(bad, badCount, path, slot);" in take
    back = MAIL.split("static void EvMailPayOwed() {", 1)[1].split("\n}\n", 1)[0]     # tests/test_time_skip.py runs it
    assert back.index("EvMailCanMove(gMailOwed.path)") < back.index("MoneyAdjust(Money, (float)total, false);")
    assert "Message(GameWindow(), s);" in back                     # the player is told
    damaged = take.split("if (r < 0) {", 1)[1].split("return;", 1)[0]          # in EvMailTake since #220
    assert "OutfitMoveAside(path)" in damaged and "gMailLaterWaiting = true;" in damaged   # kept aside, and logged
    assert "EventMailTick();" in (NATIVE / "features.inc").read_text(encoding="utf-8")
    dec = MAIL.split("static int EvMailDecode(", 1)[1].split("\n}\n", 1)[0]
    assert "OutfitGet32(in + 32) == saveSize" in dec               # bound to the save's hash and size
    # only the override mark is known (and a custom event's own: tests/test_custom_event_email.py): an entry with any
    # other mark is given back alone (#220), never the whole file
    base = MAIL.split("static int EvMailBase(int kind) {", 1)[1].split("\n}\n", 1)[0]
    assert "return kind & ~EV_MAIL_OVERRIDE;" in base
    assert "int base = EvMailBase(kind);" in dec and "bad[wrong++]" in dec and "return -1;" not in dec.split(
        "for (unsigned i = 0;", 1)[1]
    assert "more < MoreEventCount()" in dec                        # More Events' mixers can wait too (Good News)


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
        "custom_events.inc (playing)": CUSTOM.split("// ---- the event's popup", 1)[1].split("// ---- the Custom Event window on", 1)[0],
    }
    for name, text in event_code.items():
        bad = WINDOWS_TEXT.findall(_code_only(text))
        assert not bad, (name, bad)
    draw = POPUP.split("static void __fastcall IgDialogDraw(", 1)[1].split("\n}\n", 1)[0]
    assert "IgDrawN(gIg.impl," in draw and "gIg.font)" in draw
    assert "gIg.font = *(void **)(d + 0x82C);" in POPUP                       # the dialog's own font
    assert "IgDrawN = (IgDrawNFn)0x409450;" in POPUP                           # the game's own counted text draw
    assert 'ButtonSetText(b, gIg.labelLines[k] ? "" : gIg.shown.labels[k], colour, colour, colour, font);' in POPUP
    assert "void *font = *(void **)StringsGet();" in POPUP                    # the game's font for the answers
    # a label of more lines: drawn by the game's own text draw, in the same font the button's own label uses
    over = POPUP.split("static void __fastcall IgDialogOver(", 1)[1].split("\n}\n", 1)[0]
    assert "IgDrawN(gIg.impl, s, n, x, y + i * gIg.labelHeight, 0, colour, gIg.labelFont);" in over
    assert "gIg.labelFont = gIg.font;" in POPUP and "gIg.font = *(void **)StringsGet();" in POPUP
    # the patcher's own Windows pages (settings and lists) are no event popup
    pages = set()
    for f in NATIVE.glob("*.*"):
        if f.suffix in (".cpp", ".inc", ".h"):
            pages |= set(re.findall(r"static Template &(\w+)\(\)", f.read_text(encoding="utf-8")))
    assert not [p for p in pages if "Popup" in p], pages


def test_letters_the_game_fonts_lack_come_from_render_unicode_with_in_game_fonts():
    """vf1text.dll (Render Unicode with In-Game Fonts) hooks the same text draw 0x409450 and draws a letter the
    game's font lacks with glyphs made to match it: More Events, Custom Events and Pick an Event require it (a bold Requires: line
    in their descriptions, ticked automatically)."""
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    rows = {s["id"]: s for s in manifest["settings"]}
    for sid in ("MoreEvents", "CustomEvents", "PickAnEvent"):   # the owner (2026-12-05): a hard requirement
        assert "RenderUnicodeInGameFonts" in rows[sid].get("requires", []), sid
    text = (ROOT / "native" / "vf1text" / "vf1text.cpp").read_text(encoding="utf-8")
    assert "{ 0x409450, { 0x83, 0xEC, 0x4C, 0x8B, 0x44, 0x24, 0x68 }, 7, (void *)&DrawStringN }" in text
    # ingame_popup.inc accepts vf1text's jump at the text draw (its DrawStringN is the text draw)
    assert "s.address == 0x409450 && !IgSiteBytes(s) && *(const unsigned char *)s.address == 0xE9" in POPUP


# ===================================================================== long answers: never cut
HARNESS = ROOT / "tests" / "native_harness" / "ingame_wrap_harness.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")


@pytest.fixture(scope="module")
def wrap_harness(tmp_path_factory):
    import os
    import subprocess
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("ingame_wrap")
    exe = out / "ingame_wrap_harness.exe"
    bat = out / "build.bat"           # a batch file: cmd.exe /c with quoted arguments mangles the quotes
    bat.write_text(f'@echo off\ncall "{VCVARS}" >nul || exit /b 1\n'
                   f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /W4 /WX /EHsc "{HARNESS}" /Fo"{out}\\\\" /Fe"{exe}" || exit /b 1\n')
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and exe.is_file(), r.stdout + r.stderr
    return exe


def _wrap(exe: Path, width: int, label: str) -> dict:
    import subprocess
    r = subprocess.run([str(exe)], input=f"{width}\n".encode() + label.encode("utf-8"), capture_output=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    out = {"lines": [], "tlines": []}
    for row in r.stdout.decode().splitlines():
        parts = row.split()
        if parts[0] == "line":
            out["lines"].append(tuple(int(v) for v in parts[1:]))
        elif parts[0] == "tline":
            out["tlines"].append(tuple(int(v) for v in parts[1:]))
        elif parts[0] in ("tops", "topsgap", "art", "counted", "capped", "lift"):
            out[parts[0]] = tuple(int(v) for v in parts[1:])
        else:
            out[parts[0]] = int(parts[1])
    return out


# A long translated answer (German, with letters outside ASCII), as a Tr / TR_N translation file could give it for
# More Events' "Go on the Trip ($X)": far wider than the answer button's 405 px.
LONG_ANSWER = ("Wir packen sofort die Koffer, fahren mit der ganzen Familie für eine Woche ans Meer, essen jeden Abend "
               "Fischbrötchen und schicken der Großmutter eine Postkarte (1.500 $)")


def test_a_long_translated_answer_wraps_and_its_answer_grows_never_cut(wrap_harness):
    room = 405 - 2 * 12                                   # IG_ANSWER_WIDTH - 2 * IG_LABEL_PAD
    got = _wrap(wrap_harness, room, LONG_ANSWER)
    data = LONG_ANSWER.encode("utf-8")
    assert got["lines"] and got["lines"][0][0] == 0
    assert len(got["lines"]) == got["count"] >= 3
    pieces = []
    for start, n, width in got["lines"]:
        assert width <= room, (start, n, width)
        piece = data[start:start + n]
        piece.decode("utf-8")                              # no line splits a letter
        pieces.append(piece)
    assert b" ".join(pieces) == data                         # every byte is on a line: nothing is cut
    lines = len(got["lines"])
    assert got["slot"] >= lines * 18 > 37                   # the answer grows to hold every line
    assert got["room"] == got["slot"] + 37 + (2 + 2) * 37 // 2   # and the text box above makes room for it
    # laid out from the bottom: the long answer above the short one, half a button apart, none overlapping
    assert got["tops"][0] + got["slot"] + 37 // 2 == got["tops"][1]
    assert got["tops"][1] + 37 == 500 - 37


def test_one_line_answers_keep_the_games_own_layout(wrap_harness):
    got = _wrap(wrap_harness, 381, "Maybe Next Year")
    assert len(got["lines"]) == 1 and got["slot"] == 37
    assert got["room"] == (3 * 2 + 2) * 37 // 2              # the constructor's own two answers
    assert got["tops"] == (500 - (3 * 2 + 1) * 37 // 2, 500 - (3 * 1 + 1) * 37 // 2)


def test_when_the_text_would_be_squeezed_the_answers_come_closer(wrap_harness):
    """Live #163: four answers (one of two lines) under a tall portrait, the panel capped to the screen, left the text
    one line with the arrows on each other. IgLayout then brings the answers closer (never under 4 px) until the box
    holds three lines or both arrows (IG_MIN_BOX); the last answer keeps the game's button below it."""
    got = _wrap(wrap_harness, 381, "Maybe Next Year")
    assert got["roomgap"] == 2 * 37 + 2 * 8 + 37
    assert got["topsgap"] == (500 - 37 - 37 - 8 - 37, 500 - 37 - 37)
    assert got["topsgap"][1] == got["tops"][1]                # the last answer stays where the game puts it
    layout = POPUP.split("static void IgLayout() {", 1)[1].split("\n}\n", 1)[0]
    assert "int minBox = IgMinBox();" in layout
    assert "static int IgMinBox() { return 3 * gIg.lineHeight > IG_MIN_BOX ? 3 * gIg.lineHeight : IG_MIN_BOX; }" in POPUP
    assert "gap = bh / 2 - (minBox - box + n - 1) / n;" in layout and "if (gap < 4) gap = 4;" in layout
    assert "room = IgAnswersRoomGap(slots, n, bh, okh, gap);" in layout
    assert "IgAnswerTopsGap(slots, n, bh, h, tops, gap);" in layout and "int boxBottom = IgPanelTop() + h - room;" in layout
    assert "IgButtonPos(gIg.arrows[1], x, downY > upBottom ? downY : upBottom);" in layout   # never on the up arrow
    assert "IG_MIN_BOX = 76" in POPUP


def test_a_wrapped_answer_sits_inside_its_buttons_own_art(wrap_harness):
    """"Text must fit": a two-line answer is drawn on the game's own button image made as tall as the answer (its
    rounded top and bottom as they are, its middle row repeated), with the room a one-line button keeps around its
    line; the button itself is that tall too, so every line clicks and lights it."""
    two = "Wir packen sofort die Koffer und fahren mit der ganzen Familie ans Meer"
    got = _wrap(wrap_harness, 381, two)
    assert got["count"] == 2
    assert got["slot"] == 2 * 18 + (37 - 18)                   # each line, and a one-line button's room around it
    top, mid, bottom = got["art"]
    assert (top, bottom) == (18, 18) and top + mid + bottom == got["slot"] and mid == got["slot"] - 36
    one = _wrap(wrap_harness, 381, "Maybe Next Year")
    assert one["art"] == (37, 0, 0)                            # a one-line answer: the game's button as it is
    layout = POPUP.split("static void IgLayout() {", 1)[1].split("\n}\n", 1)[0]
    assert layout.lstrip().startswith("IgArtRestore();")
    assert "*(int *)(look + 0x1C) = *(int *)(look + 0x14) + slots[k];" in layout   # the whole answer clicks
    assert "gIg.tallGrid[k] = *(void **)(look + 0x3C);" in layout and "*(void **)(look + 0x3C) = 0;" in layout
    over = POPUP.split("static void __fastcall IgDialogOver(", 1)[1].split("\n}\n", 1)[0]
    assert "IgDrawTallArt(k, IgPanelLeft() + gIg.labelX[k], IgPanelTop() + gIg.labelY[k]);" in over
    assert "(gIg.artH[k] - lines * gIg.labelHeight) / 2" in over
    art = POPUP.split("static void IgDrawTallArt(int k, int x, int y) {", 1)[1].split("\n}\n", 1)[0]
    # the game's own SDL_UpperBlit import, read at each call (so HD Graphics, which follows the game's blits, sees it)
    assert "*(IgBlitFn const *)0x4B2244u" in art and "IgCellRect(grid, frame, cell);" in art
    assert "GetProcAddress" not in art
    assert "int frame = *(int *)(look + 0x30);" in art                   # up, over or down, as the game draws it
    # the image is given back before the button is moved, measured, taken off or deleted
    off = POPUP.split("static void IgTakeButtonsOff() {", 1)[1].split("\n}\n", 1)[0]
    assert off.lstrip().startswith("IgArtRestore();")
    run = _run()
    assert run.index("IgArtRestore();") < run.index("IgDeleteButton(gIg.extra[k]);")


def test_a_word_wider_than_the_answer_is_broken_between_letters(wrap_harness):
    word = "Lebensversicherungsgesellschaftsangestelltenausweisprüfungsstelle" * 3
    got = _wrap(wrap_harness, 200, word)
    data = word.encode("utf-8")
    assert len(got["lines"]) > 1
    assert b"".join(data[s:s + n] for s, n, _w in got["lines"]) == data
    for s, n, w in got["lines"]:
        assert w <= 200
        data[s:s + n].decode("utf-8")


def test_the_games_title_draw_is_one_centered_line_in_the_dialogs_font(image):
    """The vanilla body draw 0x419D70: the title (the pointer at +0x54) in the dialog's font +0x82C and colour +0x834
    at +0x850, as ONE line, never wrapped: an e-mail's at the text's left (+0x854, 0x409CC0), any other centered on
    +0x84C (0x409D20: x - the width 0x402320 measures / 2). The constructor puts +0x84C at the 512 px content's middle
    (0x100) and +0x854 at its 0x28; the text's box is 0x1B0 wide between them."""
    def at(va, n):
        return image(va, n)
    assert at(0x419DC8, 0x50) == bytes.fromhex(
        "8b862c0800008b8e340800008b9650080000508b8654080000518b4e545250518bcfe8d1fefeffeb278b962c0800008b86340800"
        "008b8e50080000528b964c080000508b46545152508bcfe808fffeff")
    assert at(0x409D41, 5) == bytes.fromhex("e8da85ffff") and at(0x409D53, 4) == bytes.fromhex("d1f9562b")
    assert at(0x41AF02, 0x3D) == bytes.fromhex(
        "8b461c2b46142d00020000992bc28bc88b46202b4618d1f9034e142bc7992bc2d1f8034618018e4c080000018650080000018e5408"
        "0000018658080000")


# CE_MAX_TITLE (60) wide letters: in the game's Segoe UI Bold 18 sixty "W" are 960 px, past the 800 px screen.
LONG_TITLE = "The Great Big Wonderful Weekend When Everybody Came to Visit Us"


def test_a_title_wider_than_the_text_wraps_and_every_line_fits(wrap_harness):
    """The owner's rules ("never drop text for length", "text must fit on screen"): a title wider than the text's box
    is wrapped at that width, every byte on a line, each line centered (or at the text's left for an e-mail) inside
    the 512 px content, so none runs off the screen."""
    got = _wrap(wrap_harness, 200, LONG_TITLE)
    data = LONG_TITLE.encode("utf-8")
    assert got["titlelines"] == len(got["tlines"]) >= 2
    pieces = []
    for start, n, w, x, x_mail in got["tlines"]:
        assert w <= 200
        assert x == 256 - w // 2 and 0 <= x and x + w <= 512          # centered, inside the content
        assert x_mail == 40 and x_mail + w <= 512
        pieces.append(data[start:start + n])
    assert b" ".join(pieces) == data                                   # nothing cut


def test_a_title_that_fits_is_left_to_the_games_own_draw(wrap_harness):
    got = _wrap(wrap_harness, 432, "The Earthquake")
    assert got["titlelines"] == 1 and got["tlines"] == []
    got = _wrap(wrap_harness, 432, "W" * 60)                           # 420 px with the stand-in: it fits
    assert got["titlelines"] == 1


def test_a_wrapped_title_is_drawn_by_the_popup_and_the_panel_makes_room():
    """A wrapped title: the game draws an empty one (+0x54), the popup draws each line with the game's own text draw
    in the dialog's font and colour where the game would (+0x850, one line height apart), the portrait and the text
    move down by the extra lines, and the panel is sized for them (IgEvTextId)."""
    run = _run()
    assert ("gIg.titleLines = IgTitleLines(gIg.title, gIg.wrapFull, &IgMeasureIn, gIg.font, gIg.titleStart, "
            "gIg.titleBytes, IG_TITLE_LINES);") in run
    assert run.index("IgTitleLines(") < run.index("IgConstruct()")
    assert "*(const char **)(d + 0x54) = gIg.titleLines > 1 ? \"\" : gIg.title;" in run
    assert "*(int *)(d + 0x848) += IgTitleExtra();" in run
    assert "gIg.textTop = *(int *)(d + 0x858) + IgTitleExtra();" in run
    assert "int least = *(int *)(d + 0x850) + (gIg.titleLines + 1) * gIg.lineHeight;" in run
    text_id = POPUP.split("static int __fastcall IgEvTextId(", 1)[1].split("\n}\n", 1)[0]
    assert "int h = top + IgTitleExtra() + gIg.hints[k].lines * gIg.lineHeight" in text_id
    draw = POPUP.split("static void __fastcall IgDialogDraw(", 1)[1].split("\n}\n", 1)[0]
    assert draw.index("IgDialogBody(dlg);") < draw.index("IgDrawTitle();")
    title = POPUP.split("static void IgDrawTitle() {", 1)[1].split("\n}\n", 1)[0]
    assert "IgTitleLineX(gIg.email, *(int *)(d + 0x854), *(int *)(d + 0x84C), w)" in title
    assert "IgDrawN(gIg.impl, s, n, x, *(int *)(d + 0x850) + i * gIg.lineHeight, 0, gIg.colour, gIg.font);" in title


def test_long_labels_are_measured_for_the_panel_and_drawn_over_the_buttons():
    """The panel is sized for every answer's lines (IgHintAdd), the layout uses the same wrap (ingame_wrap.h), and the
    lines are drawn after the game draws the buttons: the dialog's +0x1C, which the game's window draw 0x40C760 calls
    after its controls (+0x18 = 0x40E2F0 the panel and body, then each control's +0x18, then +0x1C)."""
    assert '#include "ingame_wrap.h"' in POPUP
    hint = POPUP.split("static void IgHintAdd(const IgContent &c, int most = 0) {", 1)[1].split("\n}\n", 1)[0]
    assert "IgLabelWrap(c.labels[k], IG_ANSWER_WIDTH, -1)" in hint
    layout = POPUP.split("static void IgLayout() {", 1)[1].split("\n}\n", 1)[0]
    assert "IgAnswerSlot(lines, gIg.labelHeight, bh)" in layout and "IgAnswerTopsGap(slots, n, bh, h, tops, gap);" in layout
    assert "IgAnswersRoom(slots, n, bh, okh)" in layout
    assert "gIgDialogVtable[7] = (void *)&IgDialogOver;" in POPUP
    assert "0x44CDA0" in POPUP and "0x40C760" in POPUP


def test_the_panel_never_runs_past_the_screens_bottom():
    """Live #163: the panel's bottom edge went a little past the screen (the game measures the room's blank lines a
    little taller; its panel art, [+0x3C], is made at that size by 0x40E140). The panel is then built once more with
    the room cut by what went past (IgEvTextId's need -= gIg.shrink), the first build destroyed by the game's own
    destructor; and should it still reach past, its bottom (+0x20) comes up to the screen's before anything is laid
    out (IgLayout reads the height from it), so the answers, OK and the text's box always sit on the screen."""
    run = _run()
    assert "for (int build = 0; build < builds; ++build) {" in run and "const int builds = gIg.email || gIg.person < 0 ? 4 : 2;" in run
    assert "int over = shown ? *(int *)(gIgDialog + 0x20) - (IgWindowHeight(IgWindow()) - 4) : 0;" in run
    assert "if (build + 1 >= builds || over <= 0) break;" in run and "gIg.shrink += over;" in run
    loop = run.split("for (int build = 0; build < builds; ++build) {", 1)[1].split("\n    }\n", 1)[0]
    assert loop.index("IgStringSlots[gIg.borrowedId] = &gIg.entry;") < loop.index("IgConstruct()") \
        < loop.index("IgDialogDtor(gIgDialog);") < loop.index("gIg.shrink += over;")
    assert run.index("gIg.shrink = 0;") < run.index("for (int build = 0;")
    text_id = POPUP.split("static int __fastcall IgEvTextId(", 1)[1].split("\n}\n", 1)[0]
    assert text_id.index("if (need > cap) need = cap;") < text_id.index("need -= gIg.shrink;") \
        < text_id.index("int room = need - top")
    clamp = "if (screenBottom > IgPanelTop() + 0x100 && *(int *)(d + 0x20) > screenBottom) *(int *)(d + 0x20) = screenBottom;"
    assert "int screenBottom = IgWindowHeight(IgWindow()) - 4;" in run and clamp in run
    assert run.index("IgConstruct()") < run.index(clamp) < run.index("IgLayout();")
    assert "static int IgPanelHeight() { return *(int *)((unsigned char *)gIg.dlg + 0x20) - " in POPUP


def test_the_window_draw_calls_plus_1c_after_the_controls(image):
    """0x40C760 (the window draw the modal run's +0x14 calls): +0x18, then each control's +0x18, then +0x1C."""
    code = image(0x40C760, 0x30)
    # mov eax,[esi]; mov edx,[eax+18h]; call edx; mov ecx,esi; call 0x40C5C0; mov eax,[esi]; mov edx,[eax+1Ch]
    assert bytes.fromhex("8B068B5018FFD2") in code
    assert bytes.fromhex("8B068B501C") in code
    assert code.index(bytes.fromhex("8B068B5018FFD2")) < code.index(bytes.fromhex("8B068B501C"))
    # the stock dialog's +0x1C is a bare ret
    assert image(0x44CDA0, 1) == b"\xc3"


def test_the_answers_use_the_font_the_games_own_answer_buttons_use(image):
    """VF1's event dialog has one font for its title, its text and its answer buttons: theStringManager's first font
    (0x450530, then [eax]); its answers' labels (0x41AC16, 0x41AC47) and OK's (0x41AA9E) take that font and the
    colour at 0x4EAE5C. This file's answers (all four) take the same (IgLayout's ButtonSetText), and the text the
    dialog's +0x82C, which the constructor sets from the same font (0x41AA44)."""
    import struct as _s
    for at in (0x41AC16, 0x41AC47, 0x41AA9E):
        code = image(at, 5)
        assert code[0] == 0xE8 and at + 5 + _s.unpack("<i", code[1:])[0] == 0x450530, hex(at)
    assert image(0x41AC1B, 7) == bytes.fromhex("8B08A15CAE4E00")              # mov ecx,[eax]; mov eax,[0x4EAE5C]
    assert image(0x41AC4C, 7) == bytes.fromhex("8B08A15CAE4E00")
    assert image(0x41AA44, 6) == bytes.fromhex("898E2C080000")                # mov [esi+0x82C], ecx (the same font)
    layout = POPUP.split("static void IgLayout() {", 1)[1].split("\n}\n", 1)[0]
    assert "void *font = *(void **)StringsGet();" in layout and "unsigned colour = *IgLabelColour;" in layout
    assert "IgLabelColour = (unsigned *)0x4EAE5C;" in POPUP

FONT_CTORS = {0x422060: b"SegoeUiBold18", 0x421FF0: b"SegoeUiBold17", 0x4220F0: b"SegoeUiBold24", 0x421F80: b"SegoeUi33"}


def test_the_event_dialog_draws_everything_in_segoe_ui_bold_18(image, emu_class):
    """Which of the game's four fonts an event uses, read from the stock exe.

    theStringManager (0x450530, [0x570218]) is given the four fonts at 0x422B14..0x422B1B (call 0x450530; mov ecx,
    eax; call 0x44FC90): +0 SegoeUiBold18 (0x422060), +4 SegoeUiBold17 (0x421FF0), +8 SegoeUiBold24 (0x4220F0, also
    made the window's default font through 0x4083F0), +0xC SegoeUi33 (0x421F80). CIslandEventDlg takes +0 for its
    title and text (+0x82C, 0x41AA44) and for its answers' and OK's labels (0x41AC16, 0x41AC47, 0x41AA9E): so an event
    is SegoeUiBold18, not the window's default SegoeUiBold24. Run in Unicorn, the constructor gives the title / text
    and every button the very same font object, the labels the color at 0x4EAE5C (white) in all three states, and the
    text white for a Popup Event and 0xFF804C05 for an Email Event (the e-mail look's only difference here)."""
    assert image(0x422B14, 12) == bytes.fromhex("e817da0200" "8bc8" "e870d10200")
    for at, ctor, offset in ((0x44FD0F, 0x422060, "8906"), (0x44FCE3, 0x421FF0, "894604"),
                             (0x44FD3A, 0x4220F0, "894608"), (0x44FD60, 0x421F80, "89460c")):
        assert image(at, len(offset) // 2) == bytes.fromhex(offset), hex(at)
    for ctor, name in FONT_CTORS.items():
        push = image(ctor + 0x34, 5)                                   # push "<font name>"
        assert push[0] == 0x68 and image(struct.unpack("<I", push[1:])[0], len(name) + 1) == name + b"\0", name
    assert image(0x4EAE5C, 4) == b"\xff\xff\xff\xff"
    for email in (False, True):
        emu, _ev, d = _construct(emu_class, email, True)
        font = emu.r32(d + 0x82C)
        assert font
        for f in (0x860, 0x864, 0x868):
            label = emu.r32(emu.r32(d + f) + 0x10)
            assert emu.r32(label + 0x50) == font, hex(f)               # the same font as the title and the text
            assert {emu.r32(label + k) & 0xFFFFFFFF for k in (0x54, 0x58, 0x5C)} == {0xFFFFFFFF}
        assert emu.r32(d + 0x834) & 0xFFFFFFFF == (0xFF804C05 if email else 0xFFFFFFFF)
    # this file's answers 3 and 4 and the wrapped labels: the same font and color; the text and every outcome: +0x82C
    # and +0x834 as the game set them; the scroll arrows are pictures with no text
    assert "gIg.font = *(void **)(d + 0x82C);" in POPUP and "gIg.colour = *(unsigned *)(d + 0x834);" in POPUP
    assert "IgMakeButton(IG_ID_UP, IgArrowUpImage)" in POPUP and "ButtonSetText(gIg.arrows" not in POPUP


# ===================================================================== nothing measured, read or laid out again
# The owner (2026-12-05, relayed for Virtual Villagers and both Virtual Families games): "when loading all the added
# events + the override toggle in vv the games freeze or get slow". Measured with every added event and 200 custom
# events (500 written, the biggest the format allows): nothing ran per frame, but a long custom event's popup measured
# every page and result to its end, up to 40 times, before it showed (5.6 MB of text measured for one event), and
# Pick an Event read the game's string table 2,556 times to fill its list. These keep each to what is needed.
def _func(text: str, head: str) -> str:
    return text.split(head, 1)[1].split("\n}\n", 1)[0]


def test_a_panels_lines_are_counted_only_as_far_as_the_screen_needs(wrap_harness):
    """IgWrapText stops at its `max`-th line (the count and every stored line are the same), and a hint (IgHintAdd)
    counts at most twice the screen's lines: a hint that tall already gives the panel the screen's height."""
    long_text = "\n".join(LONG_ANSWER for _ in range(40))
    got = _wrap(wrap_harness, 381, long_text)
    lines, measures = got["counted"]
    capped, capped_measures = got["capped"]
    assert lines > 40 and capped == 3
    assert capped_measures * 10 < measures                     # the rest of the text is never measured
    assert got["count"] == 64                                  # stored lines: the first 64, as before
    short = _wrap(wrap_harness, 381, "Maybe Next Year")
    assert short["counted"][0] == short["capped"][0] == 1      # under the cap: the same count
    assert "if (++count >= max) return max;" in WRAP
    ready = _func(POPUP, "static bool IgMeasureReady() {")
    assert "int screen = IgWindowHeight(window);" in ready
    assert "gIg.hintLineCap = screen > 0 ? 2 * (screen / gIg.lineHeight) + 2 : IG_MAX_LINES;" in ready
    hint = _func(POPUP, "static void IgHintAdd(const IgContent &c, int most = 0) {")
    assert "gIg.hintLineCap > 0 ? gIg.hintLineCap : IG_MAX_LINES" in hint
    # the cap never changes the panel: IgEvTextId caps the panel at the screen (cap = screen - 24) before anything
    text_id = _func(POPUP, "static int __fastcall IgEvTextId(")
    assert "int cap = screen - 24;" in text_id and "if (need > cap) need = cap;" in text_id


def test_the_panel_is_sized_for_the_first_page_only():
    """The owner (2026-12-08): "fix the giant white space". The panel was sized for the tallest of every page and
    outcome, so a short letter with a long outcome showed a big gap above its answers. It is now sized for the first
    page and its answers (capped to the screen); a longer outcome scrolls in the same box. No caller measures more,
    but for a later page of more than four answers, which needs the room (IgRun's `many`)."""
    run = _run()
    assert "gIg.hintCount = 0;\n    IgHintAdd(*first);" in run
    for source in (CUSTOM, MORE):
        assert "IgHintAdd(" not in source and "IgHintsBegin(" not in source
    assert "ev.pages[p].choiceCount <= IG_FEW_CHOICES" in _func(CUSTOM, "static bool CeManyAnswers(")
    assert "IG_FEW_CHOICES = 4" in POPUP
    assert "static void CeHints(" not in CUSTOM and "IgHintsBegin" not in POPUP


def test_the_answers_sit_right_under_a_text_shorter_than_its_box(wrap_harness):
    """No gap between the text and its answers (the owner's "buttons sit far below the text"): IgLayout lays the
    answers (or OK) out as for a panel shorter by the room the text leaves in its box (IgLift); a text that fills
    the box, or scrolls, keeps them where the game puts them."""
    one = _wrap(wrap_harness, 381, "Maybe Next Year")             # one 18 px line in a 200 px box
    assert one["lift"] == (200 - 18, 0)
    full = _wrap(wrap_harness, 381, "\n".join("line" for _ in range(20)))   # 20 lines: more than the box holds
    assert full["lift"][0] == 0 and full["lift"][1] == 0
    layout = _func(POPUP, "static void IgLayout() {")
    lift = layout.index("h -= IgLift(scrolls, gIg.boxHeight, gIg.lineCount, gIg.lineHeight);")
    assert layout.index("bool scrolls = gIg.lineCount > gIg.visibleLines;") < lift
    assert lift < layout.index("IgAnswerTopsGap(slots, n, bh, h, tops, gap);")
    assert lift < layout.index("IgButtonPos(ok, (w - IgButtonWidth(ok)) / 2, h - okh - 0x14);")


def test_a_closing_quote_or_stop_never_starts_a_line_alone(wrap_harness):
    """The owner's Report Card Day: the letter's closing quote wrapped onto a line by itself. A run of closing marks
    after a space (a quote, a stop, a bracket; Windows-1252's and UTF-8's closing quotes too) stays on the line with
    the word before it."""
    text = 'The teacher says: "a joy to have in class, sometimes several at once. "'
    for width in range(60, 400, 3):
        got = _wrap(wrap_harness, width, text)
        data = text.encode("utf-8")
        for s, n, _w in got["lines"]:
            line = data[s:s + n].decode("utf-8")
            assert line.strip(" .\",!?)") != "" , (width, line)
    curly = "several at once. ”"
    for width in range(60, 200, 3):
        got = _wrap(wrap_harness, width, curly)
        data = curly.encode("utf-8")
        assert all(data[s:s + n].decode("utf-8").strip(" .”") for s, n, _w in got["lines"]), width
    assert "IgGluedAt(text, s, end)" in WRAP


def test_pick_an_event_reads_each_title_once_for_its_list():
    label = _func(EVENTS, "static void EventLabel(int index, wchar_t *out, int cap) {")
    assert "GetString" not in label and "GameTextW" not in label   # the titles EventTitlesRead read
    titles = _func(EVENTS, "static void EventTitlesRead() {")
    assert titles.count("GetString(StringsGet(), gEventTitleId[i])") == 1
    proc = _func(EVENTS, "static INT_PTR CALLBACK PickEventProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {")
    init = proc.split("case WM_INITDIALOG: {", 1)[1].split("case WM_COMMAND:", 1)[0]
    assert init.index("EventTitlesRead();") < init.index("PickFillList(dlg);")   # the list's labels after the titles
    chosen = _func(EVENTS, "static bool PickChosen(HWND dlg) {")
    assert "gEventTitle[index]" in chosen and "GetString" not in chosen      # the price question: the titles read
    fill = _func(EVENTS, "static void PickFillList(HWND dlg) {")
    assert "EventTitlesRead" not in fill and "GetString" not in fill          # refilled with the titles read once
    # both lists filled in one go, then drawn once (200 lines: 19 ms one by one, 2 ms so)
    for body in (fill, _func(CUSTOM, "static void CeFillList(HWND dlg, int select) {")):
        assert body.index("WM_SETREDRAW, FALSE") < body.index("LB_ADDSTRING") < body.index("WM_SETREDRAW, TRUE")


def test_every_frame_does_no_event_work_once_its_one_time_work_is_done():
    """VF1Fun_Tick (theGame::GameUpdate, every frame): Every Random Event Can Happen and the Content Filters are done
    once and then return at their first line; no file is read there. Custom Events.dat is read once; the popup draws
    only its visible lines and lays its text out only when an answer brings a new page."""
    tick = _func(CPP, 'extern "C" __declspec(dllexport) void __cdecl VF1Fun_Tick() {')
    assert [line.strip() for line in tick.strip().splitlines()] == [
        "ApplyEveryEventCanHappen();   // events.inc: once, as soon as the game's event list exists",
        "ApplyStockContentFilters();   // custom_events.inc: once, as soon as the game's event list exists",
        "FeaturesTick();"]
    every = _func(EVENTS, "static void ApplyEveryEventCanHappen() {")
    assert every.strip().startswith("if (!gEveryEventOn || gEveryEventDone ||")
    filters = _func(CUSTOM, "static void ApplyStockContentFilters() {")
    assert filters.strip().startswith("if (gStockFiltersApplied || !gContentFilters ||")
    load = _func(CUSTOM, "static void LoadCustomEvents() {")
    assert load.strip().startswith("if (gCustomEventsLoaded) return;")
    # one reader (CeLoadFile, called only by LoadCustomEvents) and one writer (CeSaveWritten, only on a written
    # event's OK or Delete)
    assert CUSTOM.count("CreateFileW(") == 2 and "CreateFile" not in MORE
    assert CUSTOM.count("CeLoadFile(path") == 2 and "CeLoadFile(" not in _func(CPP, 'extern "C" __declspec(dllexport) void __cdecl VF1Fun_Tick() {')
    for name in ("static bool MeReplaceNatural(int kind, void *scene) {", "static int MePickPerson(int k) {",
                 "static bool MeNeedsHold(const MeInfo &e) {", "static bool MePersonFits(const MeInfo &e, int i) {"):
        body = _func(MORE, name)
        assert "GetPrivateProfile" not in body and "LoadCustomEvents" not in body and "CreateFile" not in body, name
    draw = _func(POPUP, "static void __fastcall IgDialogDraw(void *dlg, void *) {")
    answer = draw.split("if (gIg.pendingAnswer >= 0) {", 1)[1].split("\n    }\n", 1)[0]
    assert "IgLayout();" in answer and draw.count("IgLayout();") == 1   # only when an answer brings a new page
    assert "IgWrap" not in draw
    assert "for (int i = 0; i < gIg.visibleLines && gIg.firstLine + i < gIg.lineCount; ++i) {" in draw
