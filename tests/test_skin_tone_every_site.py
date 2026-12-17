"""Every picture of a person in Virtual Families 1 shows that person's set skin tone (the owner, 2026-12-08: "everyone
gets whatever skin tone they're set to"; 2026-12-09: babies, villagers in events, marriage proposals, the parents on a
child's details). A Default/Base Game person (stored 15) is the game's own art, untouched, at every site.

* the game's every direct draw of a person goes through one of vf1skin.dll's hooked entries (a call-graph guard on
  the vanilla exe: a new caller of a people-drawing primitive fails here until it is audited);
* each site, through the shipped DLL under emulation with the game's own code, toned for a toned person and the
  game's own for a Default person -- the house (grown-up and child), the held babies, the portrait (Details, Adoption,
  the marriage proposal's suitor), the event popup's picture (the island events and the patcher's own popups, the
  scene's selected person), the Family Tree; and someone drawn after they have left the house (died, moved out, the
  candidate the adoption or proposal scene has hidden) keeps their tone without being given one;
* the Clothing and Hairstyles page's options, in a harness built with MSVC that includes native/vf1fun/vf1fun.cpp:
  the picked family member's tone through VF1Skin_TonePicture, the game's own sheet for Default, no tone, or no
  Skin Tones.

VF1_SKIN_PICTURES (optional): a folder for the by-eye pictures, each site toned (Ebony) beside Default."""
from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import pytest

from test_family_history import VCVARS, vanilla_exe  # noqa: E402
from test_skin_tone_draw import (BODY, HEAD, SHEETS, _bundles, _compare, _emu, _expecting, _tree, art,  # noqa: F401,E402
                                 built)

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native"
EBONY, DEFAULT = 10, 15
PRESENT = 0x13574
GRASS = (104, 142, 78)


# ===================================================================== the call graph (vanilla exe, only read)
def _direct_calls(exe: Path, targets) -> dict[int, list[int]]:
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(exe), fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    text = next(s for s in pe.sections if s.Name.startswith(b".text"))
    data, va = text.get_data(), base + text.VirtualAddress
    hits = {t: [] for t in targets}
    for i in range(len(data) - 5):
        if data[i] == 0xE8:
            t = (va + i + 5 + struct.unpack_from("<i", data, i + 1)[0]) & 0xFFFFFFFF
            if t in hits:
                hits[t].append(va + i)
    return hits


# The entries vf1skin.dll notes a person at, and every direct call of each in the game.
HOOKED_CALLERS = {
    0x486B60: [0x436365, 0x43813B, 0x44B8EF],    # the portrait: Adoption, the marriage proposal, Details
    0x486D20: [0x419DB5, 0x440B12],              # the event popup's picture; the scene's selected person
    0x48B4D0: [0x44CBF9, 0x44CD8F, 0x44EB94],    # the person in the house (scene lists)
    0x48A100: [0x48B7DE, 0x48B9F9],              # the held babies (both retargeted)
    0x439790: [0x439CC6, 0x439E01],              # the Family Tree's parents (both retargeted)
    0x439930: [0x439FA0],                        # the Family Tree's child (retargeted)
}
# The game's primitives that draw a head or a body, and where any of their callers may be: inside a hooked entry, the
# tree's own helper (called only from the hooked tree draws), the developer's AlignVillager scene (never opened by the
# game), or the world's object draw 0x44ED70 (items and pets, never a person: its image is the object's own).
PRIMITIVES = (0x4514A0, 0x451430, 0x451540, 0x4099E0, 0x4099A0, 0x4099F0)
ALLOWED = (
    (0x486B60, 0x486D20, "the portrait"),
    (0x486D20, 0x487000, "the event picture"),
    (0x48B4D0, 0x48BC60, "the person in the house"),
    (0x439040, 0x439790, "the tree's helper, called only by the hooked tree draws"),
    (0x43B080, 0x43D000, "AlignVillager"),
    (0x43F3F0, 0x43F600, "AlignVillager"),
    (0x44ED70, 0x44EDE0, "the world's object draw"),
)


def test_every_direct_draw_of_a_person_goes_through_a_hooked_entry():
    exe = vanilla_exe()
    calls = _direct_calls(exe, list(HOOKED_CALLERS) + list(PRIMITIVES) + [0x439040, 0x44ED70])
    for target, sites in HOOKED_CALLERS.items():
        assert calls[target] == sites, hex(target)
    for prim in PRIMITIVES:
        for site in calls[prim]:
            assert any(lo <= site < hi for lo, hi, _ in ALLOWED), f"{site:#x} calls {prim:#x}: audit it"
    assert all(0x439790 <= s < 0x439B40 for s in calls[0x439040]) and len(calls[0x439040]) == 6          # DrawParent and DrawChild only
    # the object draw's two callers are the scene list's items (0x42FDD0) and pets (0x434550), never a person
    assert len(calls[0x44ED70]) == 6


# ===================================================================== each site, under emulation
def _picture(emu, np, blits, size=420, origin=(1790, 1790)):
    """The draws on grass by the game's own pixel loop (see-through by a hair, so no draw is SDL's own blit)."""
    blits = [dict(b, alpha=min(b["alpha"], 0.999)) for b in blits]
    return np.frombuffer(emu.picture(GRASS, blits, size, size, origin), np.uint8).reshape(size, size, 3)


def _save(np, name, panels):
    """Panels side by side, cropped to what was drawn, 3x; to VF1_SKIN_PICTURES when set."""
    out = os.environ.get("VF1_SKIN_PICTURES")
    if not out:
        return
    image = pytest.importorskip("PIL.Image")
    drawn = np.zeros(panels[0].shape[:2], bool)
    for p in panels:
        drawn |= (p != np.array(GRASS, np.uint8)).any(-1)
    ys, xs = np.nonzero(drawn)
    if not len(ys):
        return
    y0, y1, x0, x1 = max(ys.min() - 4, 0), ys.max() + 5, max(xs.min() - 4, 0), xs.max() + 5
    picture = np.concatenate([p[y0:y1, x0:x1] for p in panels], 1)
    Path(out).mkdir(parents=True, exist_ok=True)
    image.fromarray(picture).resize((picture.shape[1] * 3, picture.shape[0] * 3), image.NEAREST).save(
        Path(out) / f"{name}.png")


def _stock_everywhere(emu, stock, drawn):
    """`drawn` is the game's own draw: the same blits, none of them a toned copy."""
    assert len(drawn) == len(stock)
    for was, now in zip(stock, drawn):
        assert now["file"] == was["file"] and now["rect"] == was["rect"] and now["surface"] not in emu.made


SITES = {
    "house_grownup": (lambda e: e.draw_house(), dict(female=True, age=600)),
    "house_child": (lambda e: e.draw_house(0.999), dict(female=False, age=200)),
    "portrait": (lambda e: e.draw_portrait(), dict(female=True, age=600)),
    "event_picture": (lambda e: e.draw_event_portrait(), dict(female=False, age=600)),
}


@pytest.mark.parametrize("site", list(SITES))
def test_each_site_tones_a_toned_person_and_leaves_a_default_person_the_games_own(vanilla_dir, built, art, site):
    np = art[0]
    draw, who = SITES[site]
    emu = _emu(vanilla_dir, built, art)
    emu.villager(head=HEAD, body=BODY, pose=0, **who)
    emu.name(0, "Ebo")
    stock = draw(emu)
    assert emu.install() == 1
    assert emu.set_tone(0, DEFAULT) == 1
    plain = draw(emu)
    _stock_everywhere(emu, stock, plain)
    assert emu.set_tone(0, EBONY) == 1
    toned = draw(emu)
    swapped = _compare(emu, art, stock, toned, SHEETS, EBONY)
    assert swapped
    if site.startswith("house"):
        fx, fy = emu.feet()
        origin = (fx - 210, fy - 330)
    else:
        origin = (1790, 1790)
    _save(np, f"site_{site}", [_picture(emu, np, toned, origin=origin), _picture(emu, np, plain, origin=origin)])


@pytest.mark.parametrize("draw", ["portrait", "event_picture"])
def test_someone_no_longer_in_the_house_keeps_their_tone(vanilla_dir, built, art, draw):
    """The portrait and the event picture draw a person by their record: one who has died or moved out, or the
    candidate the adoption or proposal scene has hidden (present byte 0), is still drawn in their own tone, and a
    Default/Base Game one the game's own; drawing them never gives anyone a tone."""
    import picture_emu as pe
    np = art[0]
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=True, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Ebo")
    drawn = emu.draw_portrait if draw == "portrait" else emu.draw_event_portrait
    stock = drawn()
    assert emu.install() == 1 and emu.set_tone(0, EBONY) == 1
    emu.u.mem_write(pe.VILLAGER0 + PRESENT, b"\0")
    people = emu.status()["entries"]
    toned = drawn()
    assert _compare(emu, art, stock, toned, SHEETS, EBONY)
    assert emu.status()["entries"] == people
    emu.u.mem_write(pe.VILLAGER0 + PRESENT, b"\1")
    assert emu.set_tone(0, DEFAULT) == 1
    emu.u.mem_write(pe.VILLAGER0 + PRESENT, b"\0")
    _stock_everywhere(emu, stock, drawn())
    _save(np, f"site_{draw}_left_the_house", [_picture(emu, np, toned), _picture(emu, np, stock)])


def test_someone_gone_with_no_tone_kept_is_the_games_own_and_gets_none(vanilla_dir, built, art):
    """A hidden record nobody kept a tone for (a slot never bound) draws the game's own art; no tone is made for it."""
    import picture_emu as pe
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Nob")
    emu.u.mem_write(pe.VILLAGER0 + PRESENT, b"\0")
    stock = emu.draw_portrait()
    assert emu.install() == 1
    people = emu.status()["entries"]
    _stock_everywhere(emu, stock, emu.draw_portrait())
    _stock_everywhere(emu, emu.draw_event_portrait(), emu.draw_event_portrait())
    assert emu.status()["entries"] == people


@pytest.mark.parametrize("babies", [(EBONY,), (DEFAULT,), (EBONY, DEFAULT), (DEFAULT, EBONY, 3)],
                         ids=lambda b: "-".join(map(str, b)))
def test_held_babies_by_eye(vanilla_dir, built, art, babies):
    """The held babies (single, twins, triplets; Ebony beside Default) by the game's own blitter, each in theirs."""
    np = art[0]
    emu = _emu(vanilla_dir, built, art)
    stock, toned = _expecting(emu, babies)
    _bundles(emu, art, stock, toned, babies)
    fx, fy = emu.feet()
    origin = (fx - 210, fy - 330)
    _save(np, "site_held_babies_" + "-".join(map(str, babies)),
          [_picture(emu, np, toned, origin=origin), _picture(emu, np, stock, origin=origin)])


def test_the_family_tree_toned_and_default(vanilla_dir, built, art):
    """The tree's two parents and a child: an Ebony father, a Default mother, an Ebony child."""
    import picture_emu as pe
    np = art[0]
    emu = _emu(vanilla_dir, built, art)
    emu.villager(female=False, age=600, head=HEAD, body=BODY, pose=0)
    emu.name(0, "Bob")
    for slot, name, female in ((1, "Ann", 1), (2, "Cid", 0)):
        v = pe.VILLAGER0 + slot * 0x145FC
        emu.u.mem_write(v, bytes(emu.u.mem_read(pe.VILLAGER0, 0x145FC)))
        emu.w32(v + 0x2A38, female)
        emu.name(slot, name)
    record = _tree(emu, [(0, "Bob", 0, HEAD, BODY, 0), (1, "Ann", 1, HEAD, BODY, 1), (2, "Cid", 0, HEAD, BODY, 2)])
    sites = ((0x439CC6, record + 4), (0x439E01, record + 0xDC), (0x439FA0, record + 0x1B8))
    stock = [emu.draw_tree_person(site, record, peep) for site, peep in sites]
    assert emu.install() == 1
    for slot, tone in ((0, EBONY), (1, DEFAULT), (2, EBONY)):
        assert emu.set_tone(slot, tone) == 1
    toned = []
    for (site, peep), was, tone in zip(sites, stock, (EBONY, DEFAULT, EBONY)):
        now = emu.draw_tree_person(site, record, peep)
        if tone == DEFAULT:
            _stock_everywhere(emu, was, now)
        else:
            assert _compare(emu, art, was, now, SHEETS, tone), hex(site)
        toned.append(now)
    _save(np, "site_family_tree", [_picture(emu, np, t) for t in toned] + [_picture(emu, np, s) for s in stock])


# ===================================================================== the Clothing and Hairstyles page
HARNESS = r'''
#include "@SOURCE@"
using namespace appearance;

static int gFail;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); ++gFail; } } while (0)
static const unsigned kSkin = 0xFFF0C8A0u, kToned = 0xFF402010u;
static int gCalls, gRow, gCell, gTone, gWidth, gAnswer = 1;
static wchar_t gFile[64];
static int __cdecl TonerStub(const wchar_t *file, int row, int cell, int tone, unsigned *px, int width) {
    ++gCalls; gRow = row; gCell = cell; gTone = tone; gWidth = width; wcscpy_s(gFile, 64, file);
    if (gAnswer != 1) return gAnswer;
    for (int i = 0; i < width * cell; ++i) if (px[i] == kSkin) px[i] = kToned;
    return 1;
}
static ApTonePictureFn WithToner() { return TonerStub; }
static ApTonePictureFn NoToner() { return 0; }
static int gGetTone, gGetOk = 1;
static int __cdecl SkinGetStub(int, int *tone, int *birth) { *tone = gGetTone; *birth = 0; return gGetOk; }

static void Forget() {
    for (int k = 0; k < 3; ++k) for (int r = 0; r < 50; ++r) { delete gApToned[k][r].bmp; gApToned[k][r] = ApToned(); }
}
static Bitmap *Plain(int w, int h) {
    Bitmap *b = new Bitmap(w, h, PixelFormat32bppARGB);
    Graphics g(b);
    g.Clear(Color(kSkin));
    return b;
}
// The page's 50 options drawn with tone `tone`; the colour at the middle of option 0's picture.
static unsigned Middle(int tone) {
    BITMAPINFO bi = {};
    bi.bmiHeader.biSize = sizeof bi.bmiHeader; bi.bmiHeader.biWidth = 640; bi.bmiHeader.biHeight = -400;
    bi.bmiHeader.biPlanes = 1; bi.bmiHeader.biBitCount = 32;
    void *bits = 0;
    HDC mem = CreateCompatibleDC(0);
    HBITMAP dib = CreateDIBSection(mem, &bi, DIB_RGB_COLORS, &bits, 0, 0);
    HGDIOBJ old = SelectObject(mem, dib);
    RECT all = { 0, 0, 640, 400 };
    FillRect(mem, &all, (HBRUSH)GetStockObject(WHITE_BRUSH));
    DrawCells(mem, 640, 400, 3, tone);
    GdiFlush();
    int x = appearance::gOutfits ? 4 + 48 : 8 + 24, y = appearance::gOutfits ? 4 + 48 : 4 + 24;
    unsigned c = ((unsigned *)bits)[y * 640 + x] & 0xFFFFFFu;
    SelectObject(mem, old);
    DeleteObject(dib);
    DeleteDC(mem);
    return c;
}
static bool Near(unsigned c, unsigned want) {
    for (int s = 0; s < 24; s += 8) {
        int a = (c >> s) & 0xFF, b = (want >> s) & 0xFF;
        if (a - b > 3 || b - a > 3) return false;
    }
    return true;
}

static int Page() {
    Start();
    gSheet[0] = Plain(6 * 56, 50 * 56);
    gSheet[1] = Plain(6 * 56, 50 * 56);
    gSheet[2] = Plain(2 * 164, 50 * 164);
    gScroll = 0;
    const unsigned skin = kSkin & 0xFFFFFF, toned = kToned & 0xFFFFFF;
    // the heads, a man's: Ebony through VF1Skin_TonePicture on the row the page shows, the whole sheet's width
    appearance::gOutfits = false; gMale = true; gApToner = WithToner;
    CHECK(Near(Middle(10), toned), "male heads Ebony: %06x", Middle(10));
    CHECK(gCalls >= 1 && gTone == 10 && gCell == 56 && gWidth == 336 && !wcscmp(gFile, L"male_heads00.png"),
          "male heads: %d calls, tone %d cell %d width %d %ls", gCalls, gTone, gCell, gWidth, gFile);
    int calls = gCalls;
    Middle(10);
    CHECK(gCalls == calls, "a row is toned once and kept");
    // the game's own skin: no tone (Default/Base Game, none kept) never asks
    CHECK(Near(Middle(0), skin) && gCalls == calls, "no tone: %06x, %d calls", Middle(0), gCalls - calls);
    // another tone toned again
    CHECK(Near(Middle(4), toned) && gTone == 4 && gCalls > calls, "another tone");
    // a woman's heads from her own sheet
    gMale = false;
    CHECK(Near(Middle(7), toned) && !wcscmp(gFile, L"female_heads00.png") && gTone == 7, "female heads %ls", gFile);
    // the outfits from the big bodies
    appearance::gOutfits = true;
    CHECK(Near(Middle(10), toned) && !wcscmp(gFile, L"highrez_bodies_final2.png") && gCell == 164 && gWidth == 328,
          "outfits %ls cell %d width %d", gFile, gCell, gWidth);
    // Skin Tones not in the game (no vf1skin.dll), or the DLL turning a row down: the game's own sheet
    Forget(); gApToner = NoToner; calls = gCalls;
    CHECK(Near(Middle(10), skin) && gCalls == calls, "no vf1skin.dll");
    Forget(); gApToner = WithToner; gAnswer = 0;
    CHECK(Near(Middle(10), skin), "turned down");
    gAnswer = 1; Forget();
    // the tone of the picked family member: 1..10 as kept; Default/Base Game (15), none, or not known: 0
    SkinGet = SkinGetStub;
    gGetTone = 10; CHECK(ApToneOfGame(2) == 10, "Ebony");
    gGetTone = 1; CHECK(ApToneOfGame(2) == 1, "Porcelain");
    gGetTone = 15; CHECK(ApToneOfGame(2) == 0, "Default/Base Game");
    gGetTone = 0; CHECK(ApToneOfGame(2) == 0, "none");
    gGetTone = 10; gGetOk = 0; CHECK(ApToneOfGame(2) == 0, "not known");
    CHECK(ApToneOfGame(-1) == 0, "nobody picked");
    SkinGet = 0; gGetOk = 1; CHECK(ApToneOfGame(2) == 0, "Skin Tones off");
    printf("page: ok\n");
    return gFail ? 1 : 0;
}

int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "page")) return Page();
    return 2;
}
'''


@pytest.fixture(scope="module")
def page_harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp = tmp_path_factory.mktemp("clothing_page")
    src = tmp / "page_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", (NATIVE / "vf1fun" / "vf1fun.cpp").as_posix()), encoding="utf-8")
    exe = tmp / "page_harness.exe"
    script = tmp / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp}\\\\" /Fe"{exe}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def test_the_clothing_and_hairstyles_page_shows_the_family_members_tone(page_harness):
    run = subprocess.run([str(page_harness), "page"], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0 and "page: ok" in run.stdout, run.stdout + run.stderr


def test_the_page_tones_only_the_picked_members_own_sex():
    """The options are the picked member's own sex's (FollowGender); the tone is theirs, and the other sex's set (only
    shown when nobody is picked) is the game's own."""
    page = (NATIVE / "vf1fun" / "appearance_page.inc").read_text(encoding="utf-8")
    assert "DrawCells(mem, w, h, same ? (gOutfits ? *Body(who) : *Head(who)) : -1, same ? gApToneOf(who) : 0);" in page
    assert 'GetProcAddress(skin, "VF1Skin_TonePicture")' in page and 'GetModuleHandleW(L"vf1skin.dll")' in page
    assert "LoadLibrary" not in page


def test_the_clothing_page_by_eye(vanilla_dir, built, art):
    """What the page draws for an Ebony man: each head option (column 5) and each outfit, VF1Skin_TonePicture's row as
    the page asks for it (the whole sheet's width), beside the game's own."""
    from test_skin_tone_draw import _tone_picture
    np, _recolour, sheet, _mask = art
    emu = _emu(vanilla_dir, built, art)
    assert emu.install() == 1
    heads, bodies = sheet("male_heads00.png"), sheet("highrez_bodies_final2.png")
    rows = []
    for row in (0, 7, 21, 33):
        ok, toned = _tone_picture(emu, "male_heads00.png", row, 56, EBONY, heads)
        assert ok == 1
        was = heads[row * 56:(row + 1) * 56, 5 * 56:6 * 56]
        now = toned[:, 5 * 56:6 * 56]
        assert (was[..., 3] == now[..., 3]).all() and (was != now).any()
        rows.append(np.concatenate([now, was], 1))
    outfits = []
    for row in (0, 12):
        ok, toned = _tone_picture(emu, "highrez_bodies_final2.png", row, 164, EBONY, bodies)
        assert ok == 1
        was, now = bodies[row * 164:(row + 1) * 164, 0:164], toned[:, 0:164]
        assert (was[..., 3] == now[..., 3]).all() and (was != now).any()
        outfits.append(np.concatenate([now, was], 1))
    out = os.environ.get("VF1_SKIN_PICTURES")
    if out:
        image = pytest.importorskip("PIL.Image")
        Path(out).mkdir(parents=True, exist_ok=True)
        for name, parts in (("site_clothing_page_heads", rows), ("site_clothing_page_outfits", outfits)):
            pic = np.concatenate(parts, 0)
            white = np.full(pic.shape[:2] + (3,), 255, np.uint8)
            a = pic[..., 3:4].astype(float) / 255
            flat = (pic[..., :3] * a + white * (1 - a)).astype(np.uint8)
            image.fromarray(flat).resize((flat.shape[1] * 3, flat.shape[0] * 3), image.NEAREST).save(
                Path(out) / f"{name}.png")
