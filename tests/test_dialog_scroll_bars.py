"""Both scroll bars on every Windows dialog vf1fun.dll makes inside the game (the owner, 2026-12-12: "I hope all
windows that use the windows dialogs have scroll bars, horizontal and vertical too. regardless if they need it").

* native/common/scroll_both.h is the Virtual Villagers patcher's native/shared/scroll_both.h byte for byte, as
  data/scroll_both_source.json records it (never edited here);
* every dialog procedure handed to DialogBoxIndirectParamW calls scroll_both_attach at WM_INITDIALOG (or hands
  its messages to a procedure that does); plain MessageBoxes and the game's own popups are not dialogs of ours;
* the resizable picker (resizable.inc) never lays its controls out below the template's size: the bars reach the
  rest;
* built for real (MSVC, the toolchain native/build.bat uses), every page's template opens with both bars shown and
  grayed at its opening size, a sizing border, and shrunk to its smallest size the vertical bar comes alive and
  scrolling to the end brings Close (or Cancel) into view; and on a smaller screen (a work area made up for
  scroll_both.h, where this screen's is taller: 1040, 816, 768, 720 and 600 pixels, and each page's own edges --
  1 px shorter than the page, shorter by exactly its bottom margin, and by 1 px more -- so the edges are checked
  whatever this screen is; the Virtual Villagers patcher's dialog_kit_harness.c checks), a page taller than it opens
  as tall as the work area and wholly inside it, title bar too: with a control cut off, the vertical bar is live
  and its last control reachable; with only the empty bottom margin cut (every control in view, and scroll_both.h
  never counts the margin as content), the bar is shown grayed. One that fits opens exactly as here."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

NATIVE = ROOT / "native" / "vf1fun"
HEADER = ROOT / "native" / "common" / "scroll_both.h"
RECORD = json.loads((ROOT / "data" / "scroll_both_source.json").read_text(encoding="utf-8"))
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")


def _sources():
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(NATIVE.iterdir())
            if p.suffix in (".cpp", ".inc", ".h")}


def _proc_body(text, name):
    """The text of `name`'s definition (a CALLBACK dialog procedure), up to the next top-level closing brace."""
    m = re.search(r"CALLBACK\s+" + re.escape(name) + r"\s*\(\s*HWND\s+(\w+)[^)]*\)\s*\{", text)
    if not m:
        return None, None
    depth, i = 1, m.end()
    while depth and i < len(text):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return m.group(1), text[m.end():i]


def _find_proc(sources, name, first=None):
    # the calling file first: two namespaces each have a procedure named Proc
    for text in ([sources[first]] if first else []) + list(sources.values()):
        hwnd, body = _proc_body(text, name)
        if body is not None:
            return hwnd, body
    return None, None


def _dialog_procs(sources):
    """(file, procedure) for every DialogBoxIndirectParamW call; procedures in a namespace are named bare."""
    found = []
    for file, text in sources.items():
        for m in re.finditer(r"DialogBoxIndirectParamW\s*\([^,]+,[^,]+\.Get\(\)\s*,[^,]+,\s*([\w:]+)\s*,", text):
            found.append((file, m.group(1).split("::")[-1]))
    return found


def _attaches(sources, name, seen=(), file=None):
    hwnd, body = _find_proc(sources, name, file)
    assert body is not None, f"{name}: its definition was not found"
    init = re.search(r"case WM_INITDIALOG\b(.*?)(?:\n    case |\Z)", body, re.S)
    if init and f"scroll_both_attach({hwnd})" in init.group(1):
        return True
    # a procedure that hands every message to another (PickEventWindowProc -> PickEventProc)
    for other in re.findall(r"return\s+(\w+Proc)\s*\(\s*" + re.escape(hwnd) + r"\s*,", body):
        if other not in seen and other != name and _attaches(sources, other, seen + (name,), file):
            return True
    return False


def test_the_header_is_vvs_byte_for_byte():
    data = HEADER.read_bytes()
    entry = RECORD["files"]["scroll_both.h"]
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["folder"] == "native/common"
    assert hashlib.sha256(data).hexdigest() == entry["sha256"]
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    assert blob == entry["git_blob"]
    assert b"\r\n" not in data                      # kept with LF line ends (.gitattributes -text)
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "native/common/scroll_both.h -text" in attributes


def test_vf1fun_includes_the_header_once():
    text = (NATIVE / "vf1fun.cpp").read_text(encoding="utf-8")
    assert text.count('#include "../common/scroll_both.h"') == 1
    assert text.index('#include "../common/scroll_both.h"') > text.index("#include <windows.h>")


def test_every_dialog_attaches_both_scroll_bars():
    sources = _sources()
    procs = _dialog_procs(sources)
    # 24 dialogs today (the Upgrades Menu, its pages and their windows); a new one must attach the bars too
    assert len(procs) >= 24, procs
    missing = [f"{file}: {name}" for file, name in procs if not _attaches(sources, name, file=file)]
    assert not missing, "dialogs without scroll_both_attach at WM_INITDIALOG:\n" + "\n".join(missing)


def test_dialogs_are_made_only_through_dialogboxindirectparamw():
    # a CreateDialog* window would be missed by the check above
    for file, text in _sources().items():
        assert not re.search(r"\bCreateDialog\w*\s*\(", text), file
        assert not re.search(r"\bDialogBox(?:Param)?[AW]?\s*\(", text), file


def test_the_resizable_picker_never_lays_out_below_the_template():
    text = (NATIVE / "resizable.inc").read_text(encoding="utf-8")
    layout = text[text.index("static void RzLayout("):]
    layout = layout[:layout.index("RzCapture(dialog, s);")]
    assert "if (w < s->w0) w = s->w0;" in layout
    assert "if (h < s->h0) h = s->h0;" in layout


def test_the_clothing_canvas_keeps_its_own_wheel():
    text = (NATIVE / "appearance_page.inc").read_text(encoding="utf-8")
    canvas = text[text.index("static LRESULT CALLBACK CanvasProc("):text.index("static INT_PTR CALLBACK Proc(")]
    assert "WM_MOUSEWHEEL" in canvas and "WM_APP + 1" in canvas
    assert "case WM_APP + 1:" in text


HARNESS = r'''
#define WIN32_LEAN_AND_MEAN
#define ISOLATION_AWARE_ENABLED 1
#include <windows.h>
// A smaller screen, made up: while gWorkHeight is not 0, scroll_both.h (vf1fun.cpp's only GetMonitorInfoW caller)
// sees the monitor's work area cut to that height, so every PC checks how a page taller than a small screen opens.
static int gWorkHeight;
static BOOL WINAPI WorkInfo(HMONITOR monitor, LPMONITORINFO info) {
    BOOL ok = GetMonitorInfoW(monitor, info);
    if (ok && gWorkHeight > 0) info->rcWork.bottom = info->rcWork.top + gWorkHeight;
    return ok;
}
#define GetMonitorInfoW WorkInfo
#include "@SOURCE@"
#undef GetMonitorInfoW

struct Page { const char *name; Template &(*get)(); };
static const Page kPages[] = {
    { "Upgrades Menu", UpgradesTemplate }, { "Cheat Upgrades", CheatsTemplate },
    { "Villager Cheats", VillagerCheatsTemplate }, { "Flea Market", FleaMarketTemplate },
    { "Store Cheats", StoreCheatsTemplate }, { "House and Yard", HouseTemplate },
    { "Special Upgrades", PurchasesTemplate }, { "Time Controls", TimeTemplate },
    { "Family", FamilyTemplate }, { "Clothing and Hairstyles", AppearanceTemplate },
    { "Services", ServicesTemplate }, { "Patcher Achievements", AchievementsTemplate },
    { "Revive a Family Member", ReviveTemplate }, { "Pick an Event", PickEventTemplate },
    { "Story / Cheat Upgrades", StoryTemplate }, { "Owned Upgrades", OwnedUpgradesTemplate },
    { "Custom Events: the library", CustomEventsTemplate }, { "Custom Event", CeWriterTemplate },
    { "Answer", CeAnswerTemplate }, { "Not in this game", CeNotHereTemplate }, { "Outcome", CeOutcomeTemplate },
    { "Choose Time Skip Amount", TimeSkipTemplate }, { "Villager Upgrades", DuTemplate },
    { "Change Appearance", DuPickTemplate }, { "Change Appearance for All", DuAllTemplate },
};
static int gFail;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); ++gFail; } } while (0)

static INT_PTR CALLBACK Stand(HWND dlg, UINT msg, WPARAM, LPARAM) {
    if (msg == WM_INITDIALOG) { scroll_both_attach(dlg); return TRUE; }
    return FALSE;
}
static void Pump() {
    MSG m;
    while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
}
static bool Grayed(HWND dlg, LONG which) {
    SCROLLBARINFO i = { sizeof i };
    if (!GetScrollBarInfo(dlg, which, &i)) return false;
    return (i.rgstate[0] & STATE_SYSTEM_UNAVAILABLE) != 0 && !(i.rgstate[0] & STATE_SYSTEM_INVISIBLE);
}
static bool Live(HWND dlg, LONG which) {
    SCROLLBARINFO i = { sizeof i };
    if (!GetScrollBarInfo(dlg, which, &i)) return false;
    return !(i.rgstate[0] & (STATE_SYSTEM_UNAVAILABLE | STATE_SYSTEM_INVISIBLE));
}
// the shown control farthest right and down
static HWND LastControl(HWND dlg) {
    HWND best = 0;
    LONG edge = -1;
    for (HWND c = GetWindow(dlg, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
        if (!(GetWindowLongW(c, GWL_STYLE) & WS_VISIBLE)) continue;
        RECT r; GetWindowRect(c, &r);
        if (r.right + r.bottom > edge) { edge = r.right + r.bottom; best = c; }
    }
    return best;
}

// How far down the deepest shown control reaches, in client pixels (the content at its origin)
static LONG Deepest(HWND dlg) {
    LONG deepest = 0;
    for (HWND c = GetWindow(dlg, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
        if (!(GetWindowLongW(c, GWL_STYLE) & WS_VISIBLE)) continue;
        RECT r; GetWindowRect(c, &r); MapWindowPoints(0, dlg, (POINT *)&r, 2);
        if (r.bottom > deepest) deepest = r.bottom;
    }
    return deepest;
}

// A page on a smaller screen (a work area `height` px tall, made up for scroll_both.h): one taller than that opens
// as tall as the work area and wholly inside it (its title bar too). If a control is cut off, the vertical bar is
// live and the last control is reachable; if only the template's empty bottom margin is cut (every control still
// in view: scroll_both.h never counts the margin as content), the bar is shown grayed. One that fits opens exactly
// as it does on this screen.
static int gSmall;
static void SmallScreen(const Page &p, int height) {
    HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), p.get().Get(), 0, Stand, 0);
    if (!dlg) return;
    RECT full; GetWindowRect(dlg, &full);
    DestroyWindow(dlg);
    gWorkHeight = height;
    dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), p.get().Get(), 0, Stand, 0);
    MONITORINFO mi = { sizeof mi };
    if (dlg) WorkInfo(MonitorFromWindow(dlg, MONITOR_DEFAULTTONEAREST), &mi);
    gWorkHeight = 0;
    CHECK(dlg != 0, "%s: work area %d px tall: CreateDialogIndirectParamW failed", p.name, height);
    if (!dlg) return;
    ++gSmall;
    Pump();
    RECT now; GetWindowRect(dlg, &now);
    LONG fullH = full.bottom - full.top, wantH = fullH < height ? fullH : height;
    CHECK(now.bottom - now.top == wantH, "%s: work area %d px tall: opens %ld px tall, want %ld", p.name, height,
          now.bottom - now.top, wantH);
    if (fullH <= height) {
        CHECK(EqualRect(&now, &full), "%s: work area %d px tall: it fits, yet it moved or changed size", p.name, height);
    } else {
        CHECK(now.left >= mi.rcWork.left && now.top >= mi.rcWork.top && now.right <= mi.rcWork.right
              && now.bottom <= mi.rcWork.bottom,
              "%s: work area %d px tall: window (%ld,%ld,%ld,%ld) not inside the work area (%ld,%ld,%ld,%ld)", p.name,
              height, now.left, now.top, now.right, now.bottom, mi.rcWork.left, mi.rcWork.top, mi.rcWork.right,
              mi.rcWork.bottom);
        RECT client; GetClientRect(dlg, &client);
        LONG deepest = Deepest(dlg);
        if (deepest > client.bottom) {
            CHECK(Live(dlg, OBJID_VSCROLL),
                  "%s: work area %d px tall: a control (to %ld) is cut off by the %ld px client, yet the vertical bar "
                  "is not live", p.name, height, deepest, client.bottom);
        } else {
            CHECK(Grayed(dlg, OBJID_VSCROLL),
                  "%s: work area %d px tall: only the margin is cut (controls to %ld, client %ld), yet the vertical bar "
                  "is not shown grayed", p.name, height, deepest, client.bottom);
        }
        HWND last = LastControl(dlg);
        if (last) {
            SendMessageW(dlg, WM_VSCROLL, SB_BOTTOM, 0);
            Pump();
            RECT end; GetWindowRect(last, &end); MapWindowPoints(0, dlg, (POINT *)&end, 2);
            CHECK(end.bottom <= client.bottom, "%s: work area %d px tall: scrolled to the end, control %d still cut off",
                  p.name, height, GetDlgCtrlID(last));
        }
    }
    DestroyWindow(dlg);
}

int main() {
    for (const Page &p : kPages) {
        HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), p.get().Get(), 0, Stand, 0);
        CHECK(dlg != 0, "%s: CreateDialogIndirectParamW failed", p.name);
        if (!dlg) continue;
        ShowWindow(dlg, SW_SHOWNOACTIVATE);
        Pump();
        LONG style = GetWindowLongW(dlg, GWL_STYLE);
        CHECK((style & (WS_HSCROLL | WS_VSCROLL)) == (WS_HSCROLL | WS_VSCROLL), "%s: not both bars", p.name);
        CHECK((style & WS_THICKFRAME) != 0, "%s: not resizable", p.name);
        RECT work; SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0);
        RECT wr; GetWindowRect(dlg, &wr);
        bool fits = wr.bottom - wr.top < work.bottom - work.top && wr.right - wr.left < work.right - work.left;
        if (fits) {
            CHECK(Grayed(dlg, OBJID_VSCROLL), "%s: the vertical bar is not shown grayed at the opening size", p.name);
            CHECK(Grayed(dlg, OBJID_HSCROLL), "%s: the horizontal bar is not shown grayed at the opening size", p.name);
        }
        HWND out = GetDlgItem(dlg, IDOK) ? GetDlgItem(dlg, IDOK) : GetDlgItem(dlg, IDCANCEL);
        // the smallest size (WM_GETMINMAXINFO clamps the request)
        SetWindowPos(dlg, 0, 0, 0, 1, 1, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
        Pump();
        GetWindowRect(dlg, &wr);
        RECT client; GetClientRect(dlg, &client);
        CHECK(Live(dlg, OBJID_VSCROLL), "%s: the vertical bar is not live at %ldx%ld", p.name,
              wr.right - wr.left, wr.bottom - wr.top);
        CHECK(Live(dlg, OBJID_HSCROLL), "%s: the horizontal bar is not live at %ldx%ld", p.name,
              wr.right - wr.left, wr.bottom - wr.top);
        // the vertical bar dragged to the end: Close/Cancel's row is in view
        SendMessageW(dlg, WM_VSCROLL, SB_BOTTOM, 0);
        Pump();
        RECT b; GetWindowRect(out, &b); MapWindowPoints(0, dlg, (POINT *)&b, 2);
        CHECK(b.bottom <= client.bottom && b.top >= 0,
              "%s: scrolled to the bottom, Close/Cancel is at %ld,%ld-%ld,%ld outside the %ldx%ld client", p.name,
              b.left, b.top, b.right, b.bottom, client.right, client.bottom);
        // the horizontal bar dragged to each end, then Close/Cancel brought into view (as the focus does)
        SendMessageW(dlg, WM_HSCROLL, SB_BOTTOM, 0);
        SendMessageW(dlg, WM_HSCROLL, SB_TOP, 0);
        scroll_both_show(dlg, out);
        Pump();
        GetWindowRect(out, &b); MapWindowPoints(0, dlg, (POINT *)&b, 2);
        CHECK(b.bottom <= client.bottom && b.right <= client.right && b.top >= 0 && b.left >= 0,
              "%s: brought into view, Close/Cancel is at %ld,%ld-%ld,%ld outside the %ldx%ld client", p.name,
              b.left, b.top, b.right, b.bottom, client.right, client.bottom);
        printf("%s: ok at %ldx%ld\n", p.name, wr.right - wr.left, wr.bottom - wr.top);
        DestroyWindow(dlg);
        // common screens' work areas, and this page's own edges, whatever this screen is: cut by 1 px (only the
        // margin, if it has one), cut by exactly its margin (every control just in view), and by 1 px more (the
        // deepest control cut off by 1 px)
        LONG fullH = 0, margin = 0;
        dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), p.get().Get(), 0, Stand, 0);
        if (dlg) {
            GetWindowRect(dlg, &wr); GetClientRect(dlg, &client);
            fullH = wr.bottom - wr.top;
            margin = client.bottom - Deepest(dlg);
            DestroyWindow(dlg);
        }
        int heights[] = { 1040, 816, 768, 720, 600, (int)fullH - 1, (int)(fullH - margin), (int)(fullH - margin - 1) };
        for (int i = 0; i < (int)(sizeof heights / sizeof *heights); ++i) {
            int s = heights[i];
            bool again = false;
            for (int j = 0; j < i; ++j) again = again || heights[j] == s;
            // only smaller than this screen's own (a made-up work area can only cut one), and never below the
            // smallest size scroll_both.h allows
            if (!again && s >= 160 && s < work.bottom - work.top) SmallScreen(p, s);
        }
    }
    printf("small screens: %d checks\n", gSmall);
    printf(gFail ? "FAILED %d\n" : "ALL OK\n", gFail);
    return gFail ? 1 : 0;
}
'''


@pytest.mark.skipif(os.name != "nt" or not VCVARS.is_file(), reason="needs the MSVC toolchain (vcvars32.bat)")
def test_every_page_opens_with_both_bars_and_scrolls_to_close_when_shrunk(tmp_path):
    src = tmp_path / "scroll_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", (NATIVE / "vf1fun.cpp").as_posix()), encoding="utf-8")
    exe = tmp_path / "scroll_harness.exe"
    script = tmp_path / "build.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 "{src}" /Fo"{tmp_path}\\\\" /Fe"{exe}" '
        "/link /BASE:0x10000000 /DYNAMICBASE:NO user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib "
        "/MANIFEST:EMBED \"/MANIFESTDEPENDENCY:type='win32' name='Microsoft.Windows.Common-Controls' "
        "version='6.0.0.0' processorArchitecture='x86' publicKeyToken='6595b64144ccf1df' language='*'\" "
        "|| exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" \
        / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "ALL OK" in run.stdout
