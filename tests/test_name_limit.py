"""One limit for every name box: patcher/vf1_text.NAME_BOX_BYTES (1,200 bytes as stored, the LDW engine's own cap, with
NO separate character cap), the short form in the save and the whole name in the save's Names file (patcher/vf1_names.py,
native/vf1text/names.inc).

The game's side is proved with the REAL vf1text.dll and vf1font.dll on the REAL vanilla executable in Unicorn
(tests/names_emu.py): every name box is set up from its own call site, typed into at the limit and one past it, and
read back by the game's own instructions from each GetText call to the end of the copy that follows it, with guard
bytes around every buffer the game writes."""
import os
import random
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_names
import vf1_text

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
UNICODE_KEY = 0x40000000
BOX = vf1_text.NAME_BOX_BYTES
FOUR = BOX // 4          # the worst case: four-byte characters that fill a box exactly
SAMPLE = 300             # the length of the sample names below (not a limit)

# (SetEditable call site, the stock limit it passes, what the box is)
NAME_BOXES = [
    (0x41BB4F, 0x14, "slot menu, slot 1"), (0x41BBEF, 0x14, "slot menu, slot 2"),
    (0x41BC91, 0x14, "slot menu, slot 3"), (0x41BD36, 0x14, "slot menu, slot 4"),
    (0x41BDF0, 0x14, "slot menu, slot 5"), (0x41BF15, 0x14, "slot menu, New Player"),
    (0x41C67C, 0x14, "the first family's name"), (0x435AFB, 0x12, "adoption"), (0x437955, 0x12, "a new baby"),
    (0x44A6DE, 0x12, "renaming a family member"),
]
NOT_NAMES = [(0x4172A8, 0x50, "a Job / Likes dialog's 80-byte field"), (0x43F1B0, 0x14, "the animation tool"),
             (0x43F200, 0x1F, "the animation tool")]


def build_env():
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("names_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_text.bat")], capture_output=True, text=True,
                       env=dict(build_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return out


@pytest.fixture(params=["vf1text.dll", "vf1font.dll"])
def dll(request, built):
    return built / request.param


def make_world(dll, vanilla_dir, fs=None, gdi=False):
    import names_emu
    # vf1font.dll draws every letter with Windows: its GDI calls are made by the real GDI (text_emu.RealGdi); so does
    # vf1text.dll for a letter no shipped sheet has (Cuneiform, Japanese), when a test draws one (gdi=True)
    w = names_emu.NamesWorld(vanilla_dir / "Virtual Families.exe", dll, vanilla_dir, install=True,
                             real_gdi=gdi or dll.name == "vf1font.dll")
    assert w.installed == 1
    if fs:
        w.fs.update(fs)
    w.set_slot(2)
    return w


@pytest.fixture
def world(dll, vanilla_dir):
    return make_world(dll, vanilla_dir)


def name_box(w, site=0x435AFB, limit=0x12):
    ctl, impl = w.control()
    w.set_editable_from(site, ctl, limit)
    w.e.write(impl + 0x25, b"\x01")           # being typed into
    w.e.write(impl + 0x2C, b"\x01")           # shown
    return ctl, impl


def names_in(w, slot):
    data = w.fs.get(w.names_file(slot))
    return vf1_names.parse(data) if data is not None else []


# --------------------------------------------------------------------------- the constant
def test_the_limit_is_one_constant_in_one_place():
    assert (BOX, vf1_text.NAME_MARK) == (1200, "...")
    assert not hasattr(vf1_text, "NAME_LETTERS") and not hasattr(vf1_names, "NAME_LETTERS"), "no character cap"
    r = subprocess.run(["python", str(ROOT / "scripts" / "build_vf1_text_tables.py"), "--check"], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stdout
    inc = (ROOT / "native" / "vf1text" / "extenders.inc").read_text(encoding="utf-8")
    assert f"#define VF1_NAME_BOX_BYTES {BOX} " in inc and "VF1_NAME_LETTERS" not in inc
    for src in (ROOT / "native").rglob("*.*"):
        if src.suffix in (".c", ".cpp", ".inc", ".h"):
            assert "VF1_NAME_LETTERS" not in src.read_text(encoding="utf-8", errors="replace"), src.name
    # nothing else in the DLL sources spells the number
    for src in (ROOT / "native" / "vf1text").glob("*.*"):
        if src.name != "extenders.inc":
            text = src.read_text(encoding="utf-8")
            assert "1200" not in text and " 300" not in text.replace("0x300", ""), src.name


def test_the_engine_caps_every_box_at_1200_bytes(vanilla_dir):
    """The ceiling: SetEditable 0x40D370 clamps the limit to 0x4B0 (cmp edx, 0x4B0 / mov edx, 0x4B0 at 0x40D3B3)."""
    import pefile
    import vf1_patcher
    pe = pefile.PE(str(vanilla_dir / vf1_patcher.VANILLA_EXE), fast_load=True)
    assert pe.get_data(0x40D3B3 - pe.OPTIONAL_HEADER.ImageBase, 13) == bytes.fromhex("81FAB00400007C05BAB0040000")
    assert 0x4B0 == BOX


# --------------------------------------------------------------------------- the boxes
def test_installs_every_site(world):
    assert world.e.r32(world.e.dll_export("VF1Text_Installed")) == 0x3FF


@pytest.mark.parametrize("site,limit,what", NAME_BOXES)
def test_every_name_box_takes_the_limit_and_refuses_one_more(dll, vanilla_dir, site, limit, what):
    w = make_world(dll, vanilla_dir)
    ctl, impl = name_box(w, site, limit)
    assert w.e.r32(impl + 0x28) == BOX, what
    buf, size = w.news[-1]
    assert size == BOX + 1 and w.box_buffer(impl) == buf
    w.type_text(impl, "a" * BOX)
    assert w.box_bytes(impl) == b"a" * BOX, "1,200 plain letters: no character cap before the byte cap"
    w.type_text(impl, "b")
    assert w.box_bytes(impl) == b"a" * BOX, "the 1,201st byte is refused"
    # 300 four-byte characters fill the whole buffer exactly; the next one is refused
    ctl, impl = name_box(w, site, limit)
    w.type_text(impl, "\U0001F600" * FOUR)
    assert w.box_bytes(impl) == ("\U0001F600" * FOUR).encode()
    w.press(impl, UNICODE_KEY | 0xE9)
    w.press(impl, ord("x"))
    assert len(w.box_bytes(impl)) == BOX
    assert w.guards_intact(), "nothing was written past a buffer"


def test_the_byte_cap_stops_heavy_characters_first(world):
    w = world
    ctl, impl = name_box(w)
    family = "\U0001F469\u200D\U0001F469\u200D\U0001F467"      # 18 bytes, one character
    w.type_text(impl, family * 70)                             # typed a code point at a time, as SDL posts them
    got = w.box_bytes(impl)
    # 66 whole (1,188 bytes), then the 67th's code points while they fit: woman, joiner, woman (1,199 bytes)
    assert got == (family * 66 + "\U0001F469‍\U0001F469").encode()
    w.type_text(impl, "abc")
    assert w.box_bytes(impl) == got + b"a"                    # exactly 1,200 bytes: nothing more fits
    assert w.guards_intact()


def test_combining_marks_count_only_as_bytes(world):
    """No character cap: a letter with marks goes in whole while its bytes fit, and the 1,201st byte is refused."""
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "a" * (BOX - 6) + "e\u0301\u0302")             # 2 + 2 + 2 more bytes: 1,200 exactly
    assert vf1_text.decode(w.box_bytes(impl)) == "a" * (BOX - 6) + "e\u0301\u0302" and len(w.box_bytes(impl)) == BOX - 1
    w.type_text(impl, "z")
    assert len(w.box_bytes(impl)) == BOX
    w.type_text(impl, "y")
    assert len(w.box_bytes(impl)) == BOX and w.guards_intact()


def test_backspace_removes_one_whole_character(world):
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "Ana e\u0301\U0001F44D\U0001F3FD\U0001F1EF\U0001F1F5")
    for expect in ("Ana e\u0301\U0001F44D\U0001F3FD", "Ana e\u0301", "Ana ", "Ana"):
        w.press(impl, 8)
        assert vf1_text.decode(w.box_bytes(impl)) == expect


@pytest.mark.parametrize("site,limit,what", NOT_NAMES)
def test_other_boxes_keep_their_stock_limit(world, site, limit, what):
    w = world
    ctl, impl = w.control()
    w.set_editable_from(site, ctl, limit)
    assert w.e.r32(impl + 0x28) == limit, what
    w.e.write(impl + 0x25, b"\x01")
    w.type_text(impl, "x" * (limit + 5))
    assert w.box_bytes(impl) == b"x" * limit


# --------------------------------------------------------------------------- typing: a mark after a refused letter
def test_a_mark_typed_after_a_refused_character_is_refused_too(world):
    """The box has room for 3 bytes. A four-byte emoji is refused; a combining acute (2 bytes) that would fit must not
    land on the box's last letter: it belongs to the refused emoji."""
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "a" * (BOX - 3))
    w.type_text(impl, "\U0001F600")                      # 4 bytes: refused
    assert len(w.box_bytes(impl)) == BOX - 3
    w.type_text(impl, "\u0301")                          # would fit (2 bytes), but it marks the refused emoji
    assert len(w.box_bytes(impl)) == BOX - 3
    w.type_text(impl, "\U0001F3FD")                      # an emoji skin tone: also an extender, also refused
    assert len(w.box_bytes(impl)) == BOX - 3
    w.type_text(impl, "b")                                # a letter is typed again; it clears the refusal
    assert w.box_bytes(impl).endswith(b"ab") or w.box_bytes(impl)[-1:] == b"b"
    w.type_text(impl, "\u0301")                          # now a mark of an accepted letter
    assert vf1_text.decode(w.box_bytes(impl)).endswith("b\u0301")
    assert w.guards_intact()


def test_a_character_joined_to_a_refused_joiner_is_refused_too(world):
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "a" * (BOX - 4))
    w.press(impl, UNICODE_KEY | 0x1F600)                  # 4 bytes: fits
    w.type_text(impl, "\u200d")                          # a joiner (3 bytes): refused
    assert len(w.box_bytes(impl)) == BOX
    w.press(impl, 8)                                      # Backspace clears the refusal and removes the emoji
    assert len(w.box_bytes(impl)) == BOX - 4
    w.type_text(impl, "\U0001F600\u200d\u2764")        # emoji fits, joiner refused (3 > 0 left), heart joins it: refused
    assert vf1_text.decode(w.box_bytes(impl)).endswith("a\U0001F600") and len(w.box_bytes(impl)) == BOX


def test_a_wide_character_is_refused_in_a_box_that_is_not_a_name_box_but_a_name_box_scrolls(dll, vanilla_dir):
    """A box that is not a name box never gets wider than its byte limit times the widest plain letter. Here the
    font's letter spacing is 100 pixels, so two wide characters (6 bytes, inside the 6-byte limit) are wider than
    six of the widest plain letters: the second is refused. A name box takes both (it scrolls)."""
    w = make_world(dll, vanilla_dir, gdi=True)
    font = w.impl("SegoeUiBold18")
    w.e.w32(font + 8, 100)                                # spacing
    ctl, impl = w.control()
    w.set_editable_from(0x43F1B0, ctl, 6)                 # the animation tool's box, here with a 6-byte limit
    w.e.write(impl + 0x25, b"\x01")
    w.e.write(impl + 0x2C, b"\x01")
    w.type_text(impl, "\u65e5")                          # one wide character: narrower than six plain letters
    assert w.box_bytes(impl) == "\u65e5".encode()
    w.type_text(impl, "\u65e5")                          # two would be wider than the widest stock text: refused
    assert w.box_bytes(impl) == "\u65e5".encode()
    w.type_text(impl, "ab")                               # plain letters are not wide characters: they follow the stock rule
    assert w.box_bytes(impl) == "\u65e5".encode() + b"ab"
    ctl, impl = name_box(w)
    w.type_text(impl, "\u65e5" * 5)
    assert vf1_text.decode(w.box_bytes(impl)) == "\u65e5" * 5, "a name box scrolls instead"
    assert w.guards_intact()


# --------------------------------------------------------------------------- the per-character write rule
def test_a_box_stores_what_the_write_rule_stores(world):
    """A Windows-1252 letter is its one byte, any other letter UTF-8, in one string (vf1_text.encode)."""
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "Zo\u00eb \u65e5\u672c \u20ac\u201c\U0001F600")
    assert w.box_bytes(impl) == vf1_text.encode("Zo\u00eb \u65e5\u672c \u20ac\u201c\U0001F600")
    assert w.box_bytes(impl)[:3] == b"Zo\xeb"


def test_typing_never_turns_two_letters_into_one(world):
    """A Windows-1252 "A tilde" then "copyright" would read back as the UTF-8 sequence of e acute: the box then keeps
    every non-ASCII letter as UTF-8 (the rule), and a backspace puts the rest back to bytes."""
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "\u00c3")
    assert w.box_bytes(impl) == b"\xc3"
    w.type_text(impl, "\u00a9")
    assert w.box_bytes(impl) == "\u00c3\u00a9".encode("utf-8") and vf1_text.decode(w.box_bytes(impl)) == "\u00c3\u00a9"
    w.press(impl, 8)
    assert w.box_bytes(impl) == b"\xc3", "the remaining letter is a byte again"
    w.type_text(impl, "\u00e9")
    assert w.box_bytes(impl) == b"\xc3\xe9" and vf1_text.decode(w.box_bytes(impl)) == "\u00c3\u00e9"
    assert w.guards_intact()


def test_the_limit_counts_bytes_as_stored(world):
    w = world
    ctl, impl = name_box(w)
    w.type_text(impl, "\u00e9" * BOX)                    # a Windows-1252 letter is one byte: 1,200 of them fit
    assert w.box_bytes(impl) == b"\xe9" * BOX
    w.type_text(impl, "\u00e9")
    w.type_text(impl, "\u65e5")
    assert w.box_bytes(impl) == b"\xe9" * BOX and w.guards_intact()
    ctl, impl = name_box(w)
    w.type_text(impl, "\u65e5" * 401)                    # three bytes each: 400 fit
    assert w.box_bytes(impl) == "\u65e5".encode() * 400 and w.guards_intact()


def test_a_save_written_before_the_rule_still_shows_the_whole_name(dll, vanilla_dir):
    """An older save keeps a short form with its accented letters as UTF-8 ("Zoe" with e diaeresis = C3 AB); the
    Names file is UTF-8 text. The rule now stores that letter as one byte, but the older bytes are matched too."""
    full = "Zo\u00eb Ch\u00e2telet de la Haute-Marne"
    short = "Zo\u00eb Ch\u00e2telet..."
    w = make_world(dll, vanilla_dir, gdi=True)
    w.fs[w.names_file(2)] = vf1_names.render([vf1_names.Entry(short, 24, full)])
    w2 = make_world(dll, vanilla_dir, fs=w.fs, gdi=True)
    old = short.encode("utf-8")                          # the older bytes
    new = vf1_text.encode(short)                         # the rule's bytes
    assert old != new
    assert w2.draw(old) == w2.draw(new)
    full_old = w2.e.call(w2.e.dll_export("VF1Text_FullName"), (w2.cstr(old),))
    full_new = w2.e.call(w2.e.dll_export("VF1Text_FullName"), (w2.cstr(new),))
    assert vf1_text.decode(w2.e.read(full_old, 100).split(b"\0", 1)[0]) == full
    assert vf1_text.decode(w2.e.read(full_new, 100).split(b"\0", 1)[0]) == full


# --------------------------------------------------------------------------- the game's copies
LONG = "Alexandrina Maximiliana Theodora Wilhelmina " * 7          # 308 characters
MEMBER = (LONG[:SAMPLE - 1] + "Z")
FULL = LONG[:SAMPLE].strip()               # 299 characters


def member_text_cases():
    return [
        ("fits exactly (18 bytes)", "a" * 18),
        ("one past the field (19 bytes)", "a" * 19),
        ("300 plain characters", MEMBER),
        ("300 four-byte characters (1,200 bytes)", "\U0001F600" * FOUR),
        ("300 accented characters", "\u00e9" * SAMPLE),
        ("1,200 plain characters (the byte cap)", "a" * BOX),
        ("Windows-1252 letters beside Japanese", "Zo\u00eb \u65e5\u672c\u8a9e\u306e\u9577\u3044\u540d\u524d\u30c6\u30ad\u30b9\u30c8"),
        ("a lead-byte letter before a continuation-like one", "\u00c3\u00a9 " * 12),
        ("Windows-1252 letters only, more than the field", "\u00c9milie-Fran\u00e7oise \u00c0 \u00c7a Va Tr\u00e8s Bien"),
    ]


def stored_for(name, room, taken=None):
    return vf1_names.short_form(name, room, dict(taken or {}))


def check_names_file(w, slot, stored, name, room):
    entries = names_in(w, slot)
    if stored == name:
        assert all(e.full != name for e in entries)
    else:
        assert vf1_names.Entry(stored, room, name) in entries


@pytest.mark.parametrize("label,name", member_text_cases())
def test_adoption_stores_the_short_form_and_the_whole_name(world, label, name):
    """0x43681A..0x43684D: GetText(local, 0x13), then strncpy(villager + 0x2A44, local, 0x19)."""
    import kids_emu as K
    w = world
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, name)
    assert vf1_text.decode(w.box_bytes(impl)) == name
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    villager = w.e.alloc(0x2C00, fill=0xCC)
    base = w.frame()
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: villager,
                                       K.UC_X86_REG_EDI: 7}, esp=base)
    expect = stored_for(name, 18)
    raw = vf1_text.encode(expect)
    assert w.e.read(base + 0x14, 0x13) == raw + b"\0" * (0x13 - len(raw))      # GetText's local, zero-padded
    assert w.e.read(base + 0x14 + 0x13, 0x40) == b"\xCC" * 0x40, "nothing past the 0x13-byte local"
    field = w.e.read(villager + 0x2A44, 0x19)
    assert field == raw + b"\0" * (0x19 - len(raw))
    assert w.e.read(villager, 0x2A44) == b"\xCC" * 0x2A44
    assert w.e.read(villager + 0x2A44 + 0x19, 0x100) == b"\xCC" * 0x100
    assert len(raw) <= 18 and vf1_text.encode(vf1_text.decode(raw)) == raw       # stored by the write rule
    check_names_file(w, 2, expect, name, 18)
    assert w.guards_intact()


@pytest.mark.parametrize("label,name", member_text_cases())
def test_a_new_baby_stores_the_short_form(world, label, name):
    """0x438291..0x4382BF: GetText(local, 0x13), then strncpy(villager + 0x2A44, local, 0x19)."""
    import kids_emu as K
    w = world
    ctl, impl = name_box(w, 0x437955, 0x12)
    w.type_text(impl, name)
    dlg = w.e.alloc(0x40)
    w.e.w32(dlg + 0x14, ctl)
    villager = w.e.alloc(0x2C00, fill=0xCC)
    base = w.frame()
    w.run_window(0x438291, 0x4382BF, {K.UC_X86_REG_EBX: dlg, K.UC_X86_REG_EBP: villager}, esp=base)
    raw = vf1_text.encode(stored_for(name, 18))
    assert w.e.read(base + 0x18, 0x13) == raw + b"\0" * (0x13 - len(raw))
    assert w.e.read(base + 0x18 + 0x13, 0x40) == b"\xCC" * 0x40
    assert w.e.read(villager + 0x2A44, 0x19) == raw + b"\0" * (0x19 - len(raw))
    assert w.e.read(villager + 0x2A44 + 0x19, 0x100) == b"\xCC" * 0x100
    check_names_file(w, 2, vf1_text.decode(raw), name, 18)


@pytest.mark.parametrize("start,stop", [(0x44BCD2, 0x44BD13), (0x44BDCF, 0x44BE10)])
@pytest.mark.parametrize("label,name", member_text_cases())
def test_renaming_a_member_stores_the_short_form(world, start, stop, label, name):
    """GetText(local, 0x13), FamilyTree::ChangeName(villager, local) (copies at most 0x19, 0x481C3A), then
    strncpy(villager + 0x2A44, local, 0x19)."""
    import kids_emu as K
    w = world
    ctl, impl = name_box(w, 0x44A6DE, 0x12)
    w.type_text(impl, name)
    dlg = w.e.alloc(0x200)
    w.e.w32(dlg + 0x128, ctl)
    villager = w.e.alloc(0x2C00, fill=0xCC)
    base = w.frame()
    regs = {K.UC_X86_REG_ESI: dlg, K.UC_X86_REG_EAX: villager}
    if start == 0x44BDCF:
        regs[K.UC_X86_REG_ECX] = 0
    w.run_window(start, stop, regs, esp=base)
    raw = vf1_text.encode(stored_for(name, 18))
    assert w.e.read(base + 8, 0x13) == raw + b"\0" * (0x13 - len(raw))
    assert w.e.read(base + 8 + 0x13, 0x40) == b"\xCC" * 0x40
    assert w.change_names == [raw]
    assert w.e.read(villager + 0x2A44, 0x19) == raw + b"\0" * (0x19 - len(raw))
    assert w.e.read(villager + 0x2A44 + 0x19, 0x100) == b"\xCC" * 0x100
    assert w.e.read(villager, 0x2A44) == b"\xCC" * 0x2A44


FAMILY_CASES = [("fits exactly (19 bytes)", "b" * 19), ("one past the field (20 bytes)", "b" * 20),
                ("300 characters", LONG[:SAMPLE]), ("1,200 bytes", "\U0001F600" * FOUR),
                ("1,200 plain characters", "a" * BOX)]


@pytest.mark.parametrize("label,name", FAMILY_CASES)
def test_the_first_family_name_stores_the_short_form(world, label, name):
    """0x41C71F..0x41C74C: GetText(gs + 0x1B12C, 0x14), then strcpy(gs + 0x1B192, gs + 0x1B12C)."""
    import kids_emu as K
    w = world
    ctl, impl = name_box(w, 0x41C67C, 0x14)
    w.type_text(impl, name)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x4C, ctl)
    w.e.write(w.gs + 0x1B100, b"\xCC" * 0x200)
    base = w.frame()
    w.run_window(0x41C71F, 0x41C74C, {K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: w.gs}, esp=base)
    raw = vf1_text.encode(stored_for(name, 19))
    assert len(raw) <= 19
    after = w.e.read(w.gs + 0x1B100, 0x200)
    fam = 0x1B12C - 0x1B100
    menu = 0x1B192 - 0x1B100
    assert after[fam:fam + 0x14] == raw + b"\0" * (0x14 - len(raw))
    assert after[menu:menu + len(raw) + 1] == raw + b"\0"
    assert after[:fam] == b"\xCC" * fam
    assert after[fam + 0x14:menu] == b"\xCC" * (menu - fam - 0x14)
    assert after[menu + len(raw) + 1:] == b"\xCC" * (0x200 - menu - len(raw) - 1), "nothing past slot 1's 21 bytes"
    check_names_file(w, 1, vf1_text.decode(raw), name, 19)


@pytest.mark.parametrize("slot,start,stop,setup",
                         [(1, 0x41C1AE, 0x41C1DE, 0x41BB4F), (2, 0x41C1FA, 0x41C22E, 0x41BBEF),
                          (3, 0x41C24A, 0x41C27E, 0x41BC91), (4, 0x41C29A, 0x41C2CE, 0x41BD36),
                          (5, 0x41C2E7, 0x41C316, 0x41BDF0)])
@pytest.mark.parametrize("label,name", FAMILY_CASES)
def test_new_player_in_each_slot_stores_the_short_form(world, slot, start, stop, setup, label, name):
    """GetText(gs + 0x1B192 + 0x15 (k - 1), 0x14), then strcpy(gs + 0x1B12C, it)."""
    import kids_emu as K
    w = world
    ctl, impl = name_box(w, setup, 0x14)
    w.type_text(impl, name)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x4C, w.gs)
    w.e.write(w.gs + 0x1B100, b"\xCC" * 0x200)
    base = w.frame()
    w.run_window(start, stop, {K.UC_X86_REG_ESI: dlg, K.UC_X86_REG_EDI: ctl, K.UC_X86_REG_EBX: 0}, esp=base)
    raw = vf1_text.encode(stored_for(name, 19))
    after = w.e.read(w.gs + 0x1B100, 0x200)
    menu = 0x1B192 + 0x15 * (slot - 1) - 0x1B100
    fam = 0x1B12C - 0x1B100
    assert after[menu:menu + 0x14] == raw + b"\0" * (0x14 - len(raw))
    assert after[fam:fam + len(raw) + 1] == raw + b"\0"
    keep = set(range(menu, menu + 0x14)) | set(range(fam, fam + len(raw) + 1))
    assert all(after[i] == 0xCC for i in range(0x200) if i not in keep), "nothing else of theGameState"
    check_names_file(w, slot, vf1_text.decode(raw), name, 19)


# --------------------------------------------------------------------------- the short form
def test_short_forms_are_unique_and_match_the_patcher(world):
    """Names sharing their start get "...", "2...", "3..."; the DLL's rule is vf1_names.short_form."""
    w = world
    rng = random.Random(7)
    taken: dict[str, str] = {}
    names = [LONG[:40] + str(k) for k in range(4)] + ["Zoë " * 30, "日本" * 40, "a" * 18, "b" * 19,
                                                       LONG[:40] + "0"]
    names += ["".join(rng.choice("ab é日😀") for _ in range(rng.randint(10, 60))) for _ in range(20)]
    for name in names:
        ctl, impl = name_box(w)
        w.type_text(impl, name)
        stored = stored_for(name, 18, taken)
        import kids_emu as K
        dlg = w.e.alloc(0x100)
        w.e.w32(dlg + 0x54, ctl)
        villager = w.e.alloc(0x2C00)
        base = w.frame()
        w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg,
                                           K.UC_X86_REG_ESI: villager, K.UC_X86_REG_EDI: 0}, esp=base)
        assert vf1_text.decode(w.e.read(villager + 0x2A44, 0x19).split(b"\0", 1)[0]) == stored, name
        if stored != name:
            taken.setdefault(stored, name)
    entries = names_in(w, 2)
    assert {e.short: e.full for e in entries} == taken
    shorts = [e.short for e in entries]
    assert len(shorts) == len(set(shorts))
    assert LONG[:15] + "..." in shorts and LONG[:14] + "2..." in shorts


def test_the_same_name_again_keeps_its_short_form(world):
    w = world
    import kids_emu as K
    out = []
    for _ in range(2):
        ctl, impl = name_box(w, 0x44A6DE, 0x12)
        w.type_text(impl, LONG)
        dlg = w.e.alloc(0x200)
        w.e.w32(dlg + 0x128, ctl)
        villager = w.e.alloc(0x2C00)
        w.run_window(0x44BCD2, 0x44BD13, {K.UC_X86_REG_ESI: dlg, K.UC_X86_REG_EAX: villager}, esp=w.frame())
        out.append(w.e.read(villager + 0x2A44, 0x19))
    assert out[0] == out[1]
    assert len(names_in(w, 2)) == 1


def test_a_rename_box_opens_with_the_whole_name(world):
    w = world
    w.fs[w.names_file(2)] = vf1_names.render([vf1_names.Entry("Alexandrina Ma...", 18, FULL)])
    ctl, impl = w.control()
    w.set_text(ctl, b"Alexandrina Ma...")
    w.set_editable_from(0x44A6DE, ctl, 0x12)
    assert vf1_text.decode(w.box_bytes(impl)) == FULL
    # and SetText on a box that is already a name box
    w.set_text(ctl, b"Alexandrina Ma...")
    assert vf1_text.decode(w.box_bytes(impl)) == FULL
    assert w.guards_intact()


# --------------------------------------------------------------------------- opening and closing never changes a name
# The live test (2026-11-01, a build before the one limit): merely opening the Details screen of a member whose stored
# name (20 bytes, five Cuneiform signs from Spawn Child) was longer than the rename box's GetText room (18 bytes) cut
# it to 16 bytes in the save. The member field holds 24 bytes; the game reads the box back into a 20-byte local.
CUNEIFORM5 = "\U0001208D" * 5                                   # 20 bytes
STORED_MEMBER_NAMES = [
    ("a 23-letter name from Spawn Child", "Bartholomew Christopher"),
    ("24 plain letters (the field's full size)", "W" * 24),
    ("five Cuneiform signs (20 bytes)", CUNEIFORM5),
    ("eight Japanese letters (24 bytes)", "山田花子太郎次郎"),
    ("18 bytes", "Zoë Château-Mont"[:16]),
]


def open_details(w, villager, ctl):
    """The Details screen's own open (0x44BC56..0x44BC7D): the member (0x423660 -> +0x1B308, 0x489900) and
    SetText(villager + 0x2A44) from 0x44BC78."""
    import kids_emu as K
    dlg = w.e.alloc(0x200)
    w.e.w32(dlg + 0x128, ctl)
    w.e.seam(0x423660, lambda em: (w.gs, 0))
    w.e.seam(0x489900, lambda em: (villager, 4))
    w.run_window(0x44BC56, 0x44BC7D, {K.UC_X86_REG_ESI: dlg}, esp=w.frame())
    return dlg


def close_details(w, start, stop, dlg, villager):
    import kids_emu as K
    regs = {K.UC_X86_REG_ESI: dlg, K.UC_X86_REG_EAX: villager}
    if start == 0x44BDCF:
        regs[K.UC_X86_REG_ECX] = 0
    base = w.frame()
    w.run_window(start, stop, regs, esp=base)
    return base


def details_box(w):
    ctl, impl = w.control()
    w.set_editable_from(0x44A6DE, ctl, 0x12)
    w.e.write(impl + 0x2C, b"\x01")
    w.e.w32(impl + 0x10, 160)                      # a box narrower than these names
    return ctl, impl


@pytest.mark.parametrize("start,stop", [(0x44BCD2, 0x44BD13), (0x44BDCF, 0x44BE10)])
@pytest.mark.parametrize("label,name", STORED_MEMBER_NAMES)
def test_opening_and_closing_details_keeps_a_stored_name(dll, vanilla_dir, start, stop, label, name):
    w = make_world(dll, vanilla_dir, gdi=True)
    raw = name.encode()
    assert len(raw) <= 24
    villager = w.e.alloc(0x2C00, fill=0xCC)
    w.e.write(villager + 0x2A44, raw + b"\0" * (0x19 - len(raw)))
    before = w.e.read(villager, 0x2C00)
    files = dict(w.fs)
    ctl, impl = details_box(w)
    dlg = open_details(w, villager, ctl)
    assert w.box_bytes(impl) == raw, "the box opens with the whole stored name"
    for typing in (0, 1, 0):                        # drawn as shown and while it has the caret
        w.e.write(impl + 0x25, bytes([typing]))
        w.draw_box(impl)
    assert w.box_bytes(impl) == raw, "drawing never cuts the box's text"
    base = close_details(w, start, stop, dlg, villager)
    assert w.e.read(base + 8, 0x13) == b"\0" * 0x13, "GetText gives the game nothing to copy"
    assert w.e.read(base + 8 + 0x13, 0x40) == b"\xCC" * 0x40
    assert w.change_names == [], "FamilyTree::ChangeName is not called"
    assert w.e.read(villager, 0x2C00) == before, "the member's record is unchanged, byte for byte"
    assert w.fs == files, "no Names file is written"
    assert w.guards_intact()


@pytest.mark.parametrize("label,name", [("a sidecar long name", FULL),
                                        ("a sidecar Japanese name", "日本語の名前" * 20)])
def test_opening_and_closing_details_keeps_a_sidecar_name(dll, vanilla_dir, label, name):
    w = make_world(dll, vanilla_dir, gdi=True)
    short = vf1_names.short_form(name, 24, {})
    w.fs[w.names_file(2)] = vf1_names.render([vf1_names.Entry(short, 24, name)])
    files = dict(w.fs)
    villager = w.e.alloc(0x2C00, fill=0xCC)
    raw = short.encode()
    w.e.write(villager + 0x2A44, raw + b"\0" * (0x19 - len(raw)))
    before = w.e.read(villager, 0x2C00)
    ctl, impl = details_box(w)
    dlg = open_details(w, villager, ctl)
    assert vf1_text.decode(w.box_bytes(impl)) == name, "the box opens with the whole name"
    w.draw_box(impl)
    close_details(w, 0x44BCD2, 0x44BD13, dlg, villager)
    assert w.change_names == []
    assert w.e.read(villager, 0x2C00) == before
    assert w.fs == files
    assert w.guards_intact()


def test_a_changed_details_name_is_still_stored(world):
    """Only an unchanged name is kept as it was: a typed change is stored as before (its short form here)."""
    w = world
    villager = w.e.alloc(0x2C00, fill=0xCC)
    raw = b"Bartholomew Christopher"
    w.e.write(villager + 0x2A44, raw + b"\0" * (0x19 - len(raw)))
    ctl, impl = details_box(w)
    dlg = open_details(w, villager, ctl)
    w.e.write(impl + 0x25, b"\x01")
    w.press(impl, 8)
    w.type_text(impl, "s")
    edited = "Bartholomew Christophes"
    assert vf1_text.decode(w.box_bytes(impl)) == edited
    close_details(w, 0x44BCD2, 0x44BD13, dlg, villager)
    stored = vf1_text.encode(vf1_names.short_form(edited, 18, {}))
    assert w.change_names == [stored]
    assert w.e.read(villager + 0x2A44, 0x19) == stored + b"\0" * (0x19 - len(stored))
    check_names_file(w, 2, vf1_text.decode(stored), edited, 18)


# The other name boxes: each GetText room equals what its field keeps, so a stored name at the field's full size, or
# a short form standing for a sidecar name, comes back unchanged.
OTHER_BOX_WINDOWS = [
    ("the first family's name", 0x41C67C, 0x14, 19, 1),
    ("slot menu, slot 3", 0x41BC91, 0x14, 19, 3),
    ("adoption", 0x435AFB, 0x12, 18, 2),
    ("a new baby", 0x437955, 0x12, 18, 2),
]


def read_back(w, what, ctl, slot):
    """Run the game's own GetText call and the copy after it for this box; the bytes it stores."""
    import kids_emu as K
    if what == "the first family's name":
        dlg = w.e.alloc(0x100)
        w.e.w32(dlg + 0x4C, ctl)
        w.run_window(0x41C71F, 0x41C74C, {K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: w.gs}, esp=w.frame())
        return w.e.read(w.gs + 0x1B192, 0x15).split(b"\0", 1)[0]
    if what.startswith("slot menu"):
        dlg = w.e.alloc(0x100)
        w.e.w32(dlg + 0x4C, w.gs)
        w.run_window(0x41C24A, 0x41C27E, {K.UC_X86_REG_ESI: dlg, K.UC_X86_REG_EDI: ctl, K.UC_X86_REG_EBX: 0},
                     esp=w.frame())
        return w.e.read(w.gs + 0x1B192 + 0x15 * (slot - 1), 0x15).split(b"\0", 1)[0]
    villager = w.e.alloc(0x2C00, fill=0xCC)
    dlg = w.e.alloc(0x100)
    if what == "adoption":
        w.e.w32(dlg + 0x54, ctl)
        w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: villager,
                                           K.UC_X86_REG_EDI: 7}, esp=w.frame())
    else:
        w.e.w32(dlg + 0x14, ctl)
        w.run_window(0x438291, 0x4382BF, {K.UC_X86_REG_EBX: dlg, K.UC_X86_REG_EBP: villager}, esp=w.frame())
    return w.e.read(villager + 0x2A44, 0x19).split(b"\0", 1)[0]


@pytest.mark.parametrize("what,site,limit,room,slot", OTHER_BOX_WINDOWS)
@pytest.mark.parametrize("kind", ["full size", "Cuneiform at full size", "sidecar"])
def test_every_other_name_box_keeps_its_name(dll, vanilla_dir, what, site, limit, room, slot, kind):
    w = make_world(dll, vanilla_dir, gdi=True)
    if kind == "full size":
        stored = "Q" * room
    elif kind == "Cuneiform at full size":
        stored = "\U0001208D" * (room // 4) + "x" * (room % 4)
    else:
        full = "Wilhelmina Theodora Alexandrina of the Long Name"
        stored = vf1_names.short_form(full, room, {})
        w.fs[w.names_file(slot)] = vf1_names.render([vf1_names.Entry(stored, room, full)])
    assert len(vf1_text.encode(stored)) == room or kind == "sidecar"
    files = dict(w.fs)
    ctl, impl = w.control()
    w.set_editable_from(site, ctl, limit)
    w.e.write(impl + 0x2C, b"\x01")
    w.e.w32(impl + 0x10, 120)
    w.set_text(ctl, vf1_text.encode(stored))
    for typing in (0, 1):
        w.e.write(impl + 0x25, bytes([typing]))
        w.draw_box(impl)
    assert read_back(w, what, ctl, slot) == vf1_text.encode(stored)
    assert w.fs == files
    assert w.guards_intact()


# --------------------------------------------------------------------------- drawing
def fitted(w, name, room, font="SegoeUiBold18"):
    """The whole name fitted into the width of `room` W's, with an ellipsis (names.inc FittedName)."""
    width = w.width(b"W" * room, font)
    if w.width(name.encode(), font) <= width:
        return name
    head = ""
    for cluster in vf1_text.clusters(name):
        if w.width((head + cluster + "\u2026").encode(), font) > width:
            break
        head += cluster
    return head.rstrip(" ") + "\u2026"


def with_book(dll, vanilla_dir, entries, slot=2):
    import names_emu
    w = make_world(dll, vanilla_dir)
    w.fs[w.names_file(slot)] = vf1_names.render(entries)
    return w


@pytest.mark.parametrize("font", ["SegoeUiBold18", "SegoeUi33", "SegoeUiBold17", "SegoeUiBold24"])
def test_a_short_form_is_drawn_as_the_whole_name_fitted(dll, vanilla_dir, font):
    full = "Zoë Château-Montclair de la Rivière"
    short = vf1_names.short_form(full, 18, {})
    w = with_book(dll, vanilla_dir, [vf1_names.Entry(short, 18, full)])
    expect = fitted(w, full, 18, font)
    assert w.draw(short.encode(), font) == w.draw(expect.encode(), font)
    assert w.width(short.encode(), font) == w.width(expect.encode(), font)
    line = f"{short} and Sam's baby"
    assert w.draw(line.encode(), font) == w.draw(f"{expect} and Sam's baby".encode(), font)
    short_full = "Bo Li"
    assert w.draw(short_full.encode(), font) == w.draw(b"Bo Li", font)


def test_another_slots_name_is_shown_whole(dll, vanilla_dir):
    """The slot menu draws every slot's family name while another slot is played: a short form is unique across all
    five slots' Names files, so one found in another slot's file is that name."""
    full = "Family Name Of Four Words And More"
    short = vf1_names.short_form(full, 19, {})
    w = with_book(dll, vanilla_dir, [vf1_names.Entry(short, 19, full)], slot=4)
    w.set_slot(2)
    assert w.draw(short.encode()) == w.draw(fitted(w, full, 19).encode())


def test_the_word_wrapper_wraps_the_whole_name(dll, vanilla_dir):
    full = "Maximiliana Theodora Wilhelmina"
    short = vf1_names.short_form(full, 18, {})
    w = with_book(dll, vanilla_dir, [vf1_names.Entry(short, 18, full)])
    text = f"{short} is going to college! Everyone will miss {short} very much."
    expect = text.replace(short, fitted(w, full, 18))
    assert w.wrap(text.encode(), 200) == w.wrap(expect.encode(), 200)


def test_a_long_name_scrolls_in_its_box_and_is_never_cut(world):
    """The stock draw deletes bytes from the end of the box's text until it fits (0x40D2B7): a name box draws the
    end that fits while it is typed into, its start with an ellipsis otherwise, and keeps its text whole."""
    w = world
    ctl, impl = name_box(w)
    w.e.w32(impl + 8, 0)
    w.e.w32(impl + 0x10, 200)          # right edge
    w.e.w32(impl + 0x40, 0)            # left aligned
    w.e.w32(impl + 0x44, 4)
    w.type_text(impl, FULL)
    w.e.write(impl + 0x26, b"\x00")
    blits = w.draw_box(impl)
    assert vf1_text.decode(w.box_bytes(impl)) == FULL, "the box's text is whole"
    tail = FULL
    while w.width(tail.encode()) + 4 > 200:
        tail = tail[1:]
    assert blits == w.draw(tail.encode(), x=4)
    w.e.write(impl + 0x25, b"\x00")    # not typed into: the start, with an ellipsis
    blits = w.draw_box(impl)
    head = ""
    for ch in FULL:
        if w.width((head + ch + "\u2026").encode()) + 4 > 200:
            break
        head += ch
    assert blits == w.draw((head + "\u2026").encode(), x=4)
    assert vf1_text.decode(w.box_bytes(impl)) == FULL
    assert w.guards_intact()


@pytest.mark.parametrize("arrows", [False, True])
def test_a_long_details_name_reopened_shows_its_start_with_the_caret(dll, vanilla_dir, arrows):
    """Live v1.13 (vf1text.dll installed): "Pennella wwwwwwwww" typed and saved with Done, then the Details screen
    reopened (or that member stepped to with the arrows) showed the END of the name ("la wwwwwwwww") with the caret.
    The screen gives its box the caret when it makes it (0x44A6E9), so the caret alone is not typing: a name the box
    was given and the player has not changed is drawn from its start with the ellipsis; typing into it shows its end."""
    import kids_emu as K
    w = make_world(dll, vanilla_dir, gdi=True)
    name = b"Pennella wwwwwwwww"
    members = []
    for stored in (b"Ann", name):
        v = w.e.alloc(0x14000, fill=0xCC)          # 0x44BD55 marks the member at +0x13575
        w.e.write(v + 0x2A44, stored + b"\0" * (0x19 - len(stored)))
        members.append(v)
    picked = [members[1]]
    w.e.seam(0x423660, lambda em: (w.gs, 0))
    w.e.seam(0x489900, lambda em: (picked[0], 4))
    ctl, impl = details_box(w)
    w.e.w32(impl + 8, 0)
    w.e.w32(impl + 0x40, 0)                         # left aligned, 4-pixel inset
    w.e.w32(impl + 0x44, 4)
    w.e.write(impl + 0x25, b"\x01")                # the caret, as the screen gives it
    w.e.write(impl + 0x26, b"\x00")                # its blink off: its line is not text
    dlg = w.e.alloc(0x200)
    w.e.w32(dlg + 0x128, ctl)
    if arrows:                                     # opened on another member, then stepped to: SetText at 0x44BD68
        picked[0] = members[0]
        w.run_window(0x44BC56, 0x44BC7D, {K.UC_X86_REG_ESI: dlg}, esp=w.frame())
        picked[0] = members[1]
        w.run_window(0x44BD3F, 0x44BD6D, {K.UC_X86_REG_ESI: dlg}, esp=w.frame())
    else:                                          # the screen opened again: SetText at 0x44BC78
        w.run_window(0x44BC56, 0x44BC7D, {K.UC_X86_REG_ESI: dlg}, esp=w.frame())
    assert w.box_bytes(impl) == name
    assert w.width(name) + 4 > w.e.r32(impl + 0x10), "wider than the box"
    head = ""
    for ch in name.decode():
        if w.width((head + ch).rstrip(" ").encode() + "…".encode()) + 4 > w.e.r32(impl + 0x10):
            break
        head += ch
    assert w.draw_box(impl) == w.draw((head.rstrip(" ") + "…").encode(), x=4), "its start, with the ellipsis"
    assert w.box_bytes(impl) == name
    w.type_text(impl, "x")                         # now typed into: the end that fits
    w.e.write(impl + 0x26, b"\x00")
    typed = w.box_bytes(impl)
    assert typed != name and len(typed) == len(name) + 1
    tail = typed
    while w.width(tail) + 4 > w.e.r32(impl + 0x10):
        tail = tail[1:]
    assert w.draw_box(impl) == w.draw(tail, x=4)
    assert w.guards_intact()


def test_the_names_file_is_read_again_after_a_restart(dll, vanilla_dir):
    import kids_emu as K
    w = make_world(dll, vanilla_dir)
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, FULL)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    villager = w.e.alloc(0x2C00)
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: villager,
                                       K.UC_X86_REG_EDI: 0}, esp=w.frame())
    stored = w.e.read(villager + 0x2A44, 0x19).split(b"\0", 1)[0]
    w2 = make_world(dll, vanilla_dir, fs=w.fs)
    assert w2.draw(stored) == w2.draw(fitted(w2, FULL, 18).encode())
    full = w2.e.call(w2.e.dll_export("VF1Text_FullName"), (w2.cstr(stored),))
    assert vf1_text.decode(w2.e.cstr(full).encode("latin-1")) == FULL


def test_after_the_move_the_names_file_is_read_and_written_in_the_saves_own_folder(dll, vanilla_dir):
    """Save 2\\Data\\Names is there (the player's move made it): a whole name is written there, never in the older
    layout, and read back from there after a restart."""
    import kids_emu as K
    w = make_world(dll, vanilla_dir)
    w.dirs.add(w.own_names_file(2).rsplit("\\", 1)[0])
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, FULL)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    villager = w.e.alloc(0x2C00)
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: villager,
                                       K.UC_X86_REG_EDI: 0}, esp=w.frame())
    stored = w.e.read(villager + 0x2A44, 0x19).split(b"\0", 1)[0]
    assert w.own_names_file(2) in w.fs and w.names_file(2) not in w.fs
    assert not any("Patcher Data" in d for d in w.dirs)
    w2 = make_world(dll, vanilla_dir, fs=w.fs)
    full = w2.e.call(w2.e.dll_export("VF1Text_FullName"), (w2.cstr(stored),))
    assert vf1_text.decode(w2.e.cstr(full).encode("latin-1")) == FULL


def test_a_link_on_the_way_keeps_the_names_file_in_the_older_place(dll, vanilla_dir):
    import kids_emu as K
    w = make_world(dll, vanilla_dir)
    w.dirs.add(w.own_names_file(2).rsplit("\\", 1)[0])
    link = w.own_names_file(2).rsplit("\\", 2)[0]       # ...\\Save 2\\Data
    w.route.link(link)
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, FULL)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg,
                                       K.UC_X86_REG_ESI: w.e.alloc(0x2C00), K.UC_X86_REG_EDI: 0}, esp=w.frame())
    assert w.names_file(2) in w.fs and w.own_names_file(2) not in w.fs
    from route_seams import link_line
    assert w.route.notes == [link_line(link, w.names_file(2))]


def test_a_names_helper_file_that_is_a_link_is_never_written_through(dll, vanilla_dir):
    """The Names file's ".tmp" in Save 2\\Data\\Names is a junction (vf1_route_helper): the Names file is still
    written in the save's own place, its temporary file in the older place, never opened through the link, and
    logged in the Python writer's words."""
    import kids_emu as K
    from route_seams import helper_line, helper_link
    w = make_world(dll, vanilla_dir)
    w.dirs.add(w.own_names_file(2).rsplit("\\", 1)[0])
    own_tmp, created = helper_link(w.route, w.dirs.add, w.own_names_file(2))
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, FULL)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg,
                                       K.UC_X86_REG_ESI: w.e.alloc(0x2C00), K.UC_X86_REG_EDI: 0}, esp=w.frame())
    assert w.own_names_file(2) in w.fs and w.names_file(2) not in w.fs
    assert own_tmp not in created and w.names_file(2) + ".tmp" not in w.fs
    assert w.route.notes == [helper_line(own_tmp, w.names_file(2))]


def test_a_deep_save_folder_keeps_the_names_file(dll, vanilla_dir):
    """A save folder (with a cp1252 letter in it, as the game's ANSI path has it) so deep that the game's save path
    stays under MAX_PATH but the slot's Names file and its temporary file are past it (260): the file is written whole
    (its temporary file moved over it) and read again after a restart by its long form (native/common/long_path.h),
    the folder converted from the ANSI code page. (It is in the older layout there, even with the save's own Names
    folder made: the save's own place does not fit MAX_PATH, the router's rule 1.) Before it the ANSI calls failed
    past MAX_PATH: the whole name was never kept, and only its short form showed after a restart."""
    from kids_emu import deep_folder
    import names_emu
    folder = deep_folder(names_emu.SAVES + "Familles réunies", 205)
    save = f"{folder}\\Virtual Families2.ldw"
    older = f"{folder}\\Virtual Families 1 Patcher Data\\Names\\Virtual Families2.ldw.txt"
    own = f"{folder}\\Virtual Families 1 Patcher\\Save 2\\Data\\Names\\Virtual Families2.ldw.txt"
    assert len(save) < 260 < len(older) < len(own), (len(save), len(older))

    def deep_world(fs=None, dirs=()):
        w = make_world(dll, vanilla_dir, fs=fs)
        w.paths[2] = w.cstr(save.encode("latin-1"))
        w.dirs.update(dirs)
        return w

    for name_file, dirs in ((older, ()), (older, (own.rsplit("\\", 1)[0],))):
        w = deep_world(dirs=dirs)
        stored = adopt(w, FULL)
        assert stored != vf1_text.encode(FULL)                 # a short form: the whole name is in the Names file
        assert [k for k in w.fs if k.endswith(".txt")] == [name_file], list(w.fs)
        assert [p.full for p in vf1_names.parse(w.fs[name_file])] == [FULL]
        moves = [c for c in w.e.long_calls if c[0] == "MoveFileExW"]
        assert moves == [("MoveFileExW", name_file + ".tmp", name_file)], w.e.long_calls
        assert not w.e.too_long, w.e.too_long                 # no ANSI call was ever given a path past its limit
        w2 = deep_world(fs=w.fs, dirs=w.dirs)                  # the game started again: the file is read
        assert vf1_text.decode(full_of(w2, stored)) == FULL
        assert ("CreateFileW", name_file) in w2.e.long_calls and not w2.e.too_long, w2.e.too_long


def full_of(w, stored: bytes) -> bytes:
    p = w.e.call(w.e.dll_export("VF1Text_FullName"), (w.cstr(stored),))
    return w.e.read(p, 4000).split(b"\0", 1)[0]


@pytest.mark.parametrize("data", [b"\xff\xfe garbage\n\tx\t",
                                  b"VF1 Names 1\nnot a mark\t18\tWhole\nAb...\t2\tToo small a room\n"
                                  b"Ok...\t18\tBad\x01control\n"])
def test_a_damaged_names_file_is_read_as_empty(dll, vanilla_dir, data):
    w = make_world(dll, vanilla_dir)
    w.fs[w.names_file(2)] = data
    for stored in (b"not a mark", b"Ab...", b"Ok..."):
        assert full_of(w, stored) == stored
    assert vf1_names.parse(data) == []


# --------------------------------------------------------------------------- the Names file: CRC-32, pending writes
def adopt(w, name):
    """The adoption box given `name`, then the game's own code from its GetText to the copy into the member's field:
    the bytes the game stored."""
    import kids_emu as K
    ctl, impl = name_box(w, 0x435AFB, 0x12)
    w.type_text(impl, name)
    dlg = w.e.alloc(0x100)
    w.e.w32(dlg + 0x54, ctl)
    villager = w.e.alloc(0x2C00, fill=0xCC)
    w.run_window(0x43681A, 0x43684D, {K.UC_X86_REG_ECX: w.gs, K.UC_X86_REG_EBP: dlg, K.UC_X86_REG_ESI: villager,
                                      K.UC_X86_REG_EDI: 7}, esp=w.frame())
    return w.e.read(villager + 0x2A44, 0x19).split(b"\0", 1)[0]


def counter(w, name):
    return w.e.r32(w.e.dll_export(name))


def test_the_dll_writes_version_2_with_a_crc_on_every_record(world):
    w = world
    stored = adopt(w, FULL)
    data = w.fs[w.names_file(2)]
    lines = data.decode("utf-8").split("\n")
    assert lines[0] == "VF1 Names 2" and lines[-1] == "" and len(lines) == 3
    short, room, whole, crc = lines[1].split("\t")
    assert (short, room, whole) == (vf1_text.decode(stored), "18", FULL)
    assert crc == vf1_names.record_crc("\t".join([short, room, whole])) and len(crc) == 8 and crc == crc.upper()
    assert vf1_names.parse(data) == [vf1_names.Entry(short, 18, FULL)]


def test_the_crc_is_the_zlib_one_over_everything_before_the_last_tab():
    import zlib
    assert vf1_names.record_crc("123456789") == "CBF43926"
    e = vf1_names.Entry("Ab...", 18, "Ab\u00e9\u65e5 and more")
    line = vf1_names.render_record(e)
    body, crc = line.rsplit("\t", 1)
    assert body == "Ab...\t18\tAb\u00e9\u65e5 and more" and crc == f"{zlib.crc32(body.encode('utf-8')):08X}"


def test_a_record_that_fails_its_crc_is_skipped(dll, vanilla_dir):
    good = vf1_names.Entry("Alexandrina Ma...", 18, FULL)
    other = vf1_names.Entry("Bartholomew Ch...", 18, "Bartholomew Christopher")
    lines = vf1_names.render([good, other]).decode("utf-8").split("\n")
    assert vf1_names.parse("\n".join(lines).encode()) == [good, other]
    bad = lines[:]
    bad[1] = bad[1][:-1] + ("0" if bad[1][-1] != "0" else "1")                   # one digit of the CRC changed
    cut = lines[:]
    cut[2] = cut[2][:-12]                                                        # a record cut short
    merged = [lines[0], lines[1] + lines[2], ""]                                  # two records run together
    changed = lines[:]
    changed[1] = changed[1].replace("Alexandrina", "Alexandrino")               # the name changed, the CRC did not
    for label, text, kept in (("bad crc", bad, [other]), ("cut short", cut, [good]), ("merged", merged, []),
                              ("changed", changed, [other])):
        data = "\n".join(text).encode("utf-8")
        assert vf1_names.parse(data) == kept, label
        w = make_world(dll, vanilla_dir)
        w.fs[w.names_file(2)] = data
        for e in (good, other):
            stored = vf1_text.encode(e.short)
            expect = e.full if e in kept else e.short
            assert vf1_text.decode(full_of(w, stored)) == expect, (label, e.short)


def test_a_version_1_file_is_still_read_and_the_next_write_makes_it_version_2(dll, vanilla_dir):
    old = b"VF1 Names 1\n" + vf1_text.encode("Alexandrina Ma...") + b"\t18\t" + FULL.encode() + b"\n"
    assert vf1_names.parse(old) == [vf1_names.Entry("Alexandrina Ma...", 18, FULL)]
    w = make_world(dll, vanilla_dir)
    w.fs[w.names_file(2)] = old
    assert vf1_text.decode(full_of(w, b"Alexandrina Ma...")) == FULL
    adopt(w, "Bartholomew Christopher Jones")                                    # a new record: the file is written
    data = w.fs[w.names_file(2)]
    assert data.startswith(b"VF1 Names 2\n")
    entries = vf1_names.parse(data)
    assert [e.short for e in entries][0] == "Alexandrina Ma..." and len(entries) == 2
    assert all(len(line.split("\t")) == 4 for line in data.decode("utf-8").split("\n")[1:-1])


def test_a_record_made_with_no_slot_known_stays_pending_and_is_written_when_the_slot_is_known(world):
    w = world
    w.set_slot(0)                                           # no slot is known yet
    name = "Pendleton Wilhelmina Alexandrina"
    stored = adopt(w, name)
    assert stored.endswith(b"...") and len(stored) <= 18, "a short form is still made (not a plain cut)"
    assert w.names_file(2) not in w.fs and not any(k.endswith(".txt") for k in w.fs), "nothing could be written"
    assert vf1_text.decode(full_of(w, stored)) == name, "the whole name is already shown"
    second = adopt(w, "Pendleton Wilhelmina Alexandra")  # another name starting alike: its own short form
    assert second != stored and second.startswith(b"2...") or second != stored
    w.set_slot(3)                                           # the slot becomes known
    w.ticks += 5000
    w.draw(stored)                                          # the next draw retries
    entries = names_in(w, 3)
    assert [e.full for e in entries][:1] == [name] and len(entries) == 2
    assert counter(w, "VF1Text_NamesFailed") == 0 and not names_in(w, 2)


def test_names_read_from_a_file_are_not_written_back(dll, vanilla_dir):
    """Showing a name, or a save, writes no Names file that holds everything already."""
    w = make_world(dll, vanilla_dir)
    data = vf1_names.render([vf1_names.Entry("Alexandrina Ma...", 18, FULL)])
    for slot in (2, 3):
        w.fs[w.names_file(slot)] = data
    w.write_fails = True                                    # a folder that cannot be written: nothing is even tried
    w.ticks += 5000
    w.draw(b"Alexandrina Ma...")
    w.e.call(w.e.dll_export("VF1Text_FlushNames"))
    assert vf1_text.decode(full_of(w, b"Alexandrina Ma...")) == FULL
    assert counter(w, "VF1Text_NamesWritten") == 0 and counter(w, "VF1Text_NamesFailed") == 0
    w.write_fails = False
    w.e.call(w.e.dll_export("VF1Text_FlushNames"))
    assert counter(w, "VF1Text_NamesWritten") == 0 and w.fs[w.names_file(3)] == data


def test_a_pending_record_never_doubles_a_short_form_its_file_has(dll, vanilla_dir):
    """A name stored before the game state exists (no file can be read) may get a short form the slot's file has."""
    w = make_world(dll, vanilla_dir)
    instance = 0x50025C                                     # theGameState*
    state = w.e.r32(instance)
    w.e.w32(instance, 0)
    stored = adopt(w, "Pendleton Wilhelmina Alexandrina")
    assert stored.endswith(b"...")
    w.e.w32(instance, state)
    kept = vf1_names.Entry(vf1_text.decode(stored), 18, "Pendleton Wilhelmina Alexandra")
    data = vf1_names.render([kept])
    w.fs[w.names_file(2)] = data
    w.ticks += 5000
    w.draw(stored)
    w.e.call(w.e.dll_export("VF1Text_FlushNames"))
    assert w.fs[w.names_file(2)] == data, "one record of each short form"
    assert vf1_text.decode(full_of(w, stored)) == kept.full
    other = adopt(w, "Pendleton Wilhelmina Alexandrina")    # typed again: a short form of its own
    assert other != stored and [e.full for e in names_in(w, 2)] == [kept.full, "Pendleton Wilhelmina Alexandrina"]


@pytest.mark.parametrize("where", ["villager", "hidden villager", "tree parent", "tree child", "slot menu"])
def test_a_short_form_is_never_a_name_somebody_already_has(world, where):
    """"Alexandrina Max..." typed as a name fits its field, so no record tells of it: a long name that would shorten to
    it gets another short form, and the typed name still shows as typed."""
    w = world
    typed = b"Alexandrina Max..."
    villager = 0x5B8898 + 0x14640 + 29 * 0x145FC
    tree = 0x5AB908
    at = {"villager": villager + 0x2A44, "hidden villager": villager + 0x2A44, "tree parent": tree + 4 + 0x6C8 + 0xDC,
          "tree child": tree + 4 + 0x6C8 + 0x1B8 + 5 * 0xD8, "slot menu": w.gs + 0x1B192 + 4 * 0x15}[where]
    if where.startswith("tree"):
        w.e.w32(tree, 2)
    if where == "villager":
        w.e.write(villager + 0x13574, b"\1")
    w.e.write(at, typed + b"\0")
    stored = adopt(w, FULL)
    assert stored == b"Alexandrina Ma2..."
    assert vf1_text.decode(full_of(w, stored)) == FULL and full_of(w, typed) == typed
    assert adopt(w, FULL) == stored, "the same name again: the same short form"


def test_a_write_that_failed_is_retried_at_a_draw_not_more_than_every_two_seconds(world):
    w = world
    w.write_fails = True
    name = "Pendleton Wilhelmina Alexandrina"
    stored = adopt(w, name)
    assert w.names_file(2) not in w.fs and counter(w, "VF1Text_NamesFailed") >= 1
    failed = counter(w, "VF1Text_NamesFailed")
    assert vf1_text.decode(full_of(w, stored)) == name, "the record is kept in memory"
    w.write_fails = False
    w.ticks += 500
    w.draw(stored)
    assert w.names_file(2) not in w.fs, "less than 2 seconds since the last try"
    w.ticks += 2500
    w.draw(b"x")                                            # no short form in it: nothing to retry for
    w.draw(stored)
    entries = names_in(w, 2)
    assert [e.full for e in entries] == [name]
    assert counter(w, "VF1Text_NamesWritten") >= 1 and counter(w, "VF1Text_NamesFailed") == failed
    written = len(w.fs[w.names_file(2)])
    w.ticks += 9000
    w.draw(stored)
    assert len(w.fs[w.names_file(2)]) == written, "a written book is not written again"


def test_a_record_is_written_at_once_when_its_slot_is_known(world):
    """Owner, 2026-11-03: a name stored just before the game quits must be in the Names file. With the slot known the
    record is written the moment the name leaves its box, with no draw and no clock moving."""
    w = world
    name = "Pendleton Wilhelmina Alexandrina"
    adopt(w, name)
    assert [e.full for e in names_in(w, 2)] == [name]


def test_the_save_hook_flushes_a_pending_or_failed_record_at_once(world):
    """VF1Text_FlushNames, called by vf1fun.dll's theGameState::Save hook after the game wrote the save: a record
    whose write failed, and one made while no slot was known, are written at once (no 2-second wait, no draw)."""
    w = world
    flush = w.e.dll_export("VF1Text_FlushNames")
    w.write_fails = True
    first = "Pendleton Wilhelmina Alexandrina"
    adopt(w, first)
    assert w.names_file(2) not in w.fs
    w.write_fails = False
    w.e.call(flush)                                         # the game saves right away (the clock has not moved)
    assert [e.full for e in names_in(w, 2)] == [first]
    w.set_slot(0)                                           # no slot known when the next name is stored
    second = "Bartholomew Christopher Jones Esquire"
    adopt(w, second)
    assert [e.full for e in names_in(w, 2)] == [first]
    w.set_slot(2)
    w.e.call(flush)
    assert [e.full for e in names_in(w, 2)] == [first, second]
    written = w.fs[w.names_file(2)]
    w.e.call(flush)                                         # nothing left to write: the file is not touched
    assert w.fs[w.names_file(2)] == written


def test_vf1fun_flushes_the_names_after_every_save():
    fun = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    features = (ROOT / "native" / "vf1fun" / "features.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert 'TextFlushNames = (TextFlushNamesFn)GetProcAddress(text, "VF1Text_FlushNames");' in fun
    save = features[features.index("static bool __fastcall GameStateSave("):]
    save = save[:save.index("\n}\n")]
    after = save[save.index("bool ok = OriginalGameStateSave(state, slot);"):]
    assert "if (ok && slot >= 1 && slot <= 5) {" in after and "if (TextFlushNames) TextFlushNames();" in after


def test_a_failed_write_never_loses_the_records_already_in_the_file(world):
    w = world
    first = adopt(w, "Alexandrina Maximiliana Theodora")
    assert len(names_in(w, 2)) == 1
    before = w.fs[w.names_file(2)]
    w.write_fails = True
    adopt(w, "Bartholomew Christopher Jones")
    assert w.fs[w.names_file(2)] == before, "the old file is untouched by the failed write"
    w.write_fails = False
    w.ticks += 3000
    w.draw(first)
    assert [e.full for e in names_in(w, 2)] == ["Alexandrina Maximiliana Theodora", "Bartholomew Christopher Jones"]


# --------------------------------------------------------------------------- the patcher's side
def test_names_file_round_trip(tmp_path):
    entries = [vf1_names.Entry("Alexandrina Ma...", 18, FULL),
               vf1_names.Entry("日本日本日...", 18, "日本" * 100)]
    path = vf1_names.names_path(tmp_path, 3)
    vf1_names.write(path, entries)
    assert vf1_names.read(path) == entries
    assert path.relative_to(tmp_path).as_posix() == "Virtual Families 1 Patcher Data/Names/Virtual Families3.ldw.txt"


def test_name_problem():
    assert vf1_names.name_problem("a" * BOX) is None, "1,200 plain letters: no character cap"
    assert "1,200" in vf1_names.name_problem("a" * (BOX + 1))
    assert vf1_names.name_problem("\U0001F600" * FOUR) is None
    assert "1,200" in vf1_names.name_problem("\U0001F600" * (FOUR + 1))
    assert "1,200" in vf1_names.name_problem("\U0001F469\u200D\U0001F469\u200D\U0001F467" * 67)
    assert vf1_names.name_problem("a\tb") is not None
    assert vf1_names.name_problem("") is not None


def test_book_store_and_full(tmp_path):
    book = vf1_names.Book(tmp_path)
    short, entry = book.store(1, FULL, 19)
    assert short == vf1_names.short_form(FULL, 19, {}) and entry.full == FULL
    book.add(1, entry)
    book.write_slot(1)
    again = vf1_names.Book(tmp_path)
    assert again.full(1, short) == FULL
    assert again.full(3, short) == FULL, "a family name shows in every slot's menu"
    assert again.store(1, FULL, 19) == (short, None)
    assert again.store(2, "Short", 19) == ("Short", None)
    s2, e2 = again.store(2, FULL[:30] + "x", 19)
    assert s2 != short and s2.endswith("2...")
