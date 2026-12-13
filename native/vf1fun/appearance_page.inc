// appearance_page.inc -- "Clothing and Hairstyles" page of the Upgrades menu.
//
// Like the Virtual Families 2 store section of the same name, it shows every option: all 50 hairstyles
// (head rows, 0-49) and all 50 outfits (body rows, 0-49) for each gender, drawn from the game's own large
// sprite sheets in its Images folder: female_heads00.png / male_heads00.png (50 rows of 12 frames of
// 56 x 56; the front-facing face is frame 5) and highrez_bodies_final2.png, the big bodies (50 rows of
// 164 x 164; male left, female right). Nothing is shipped: the sheets are read at run time with GDI+
// (part of Windows). Clicking
// an option changes the picked villager's head or body, exactly as Villager Cheats > Change Appearance does
// (CVillager +0x2A60 / +0x2A64), and the Family Tree portrait follows (SyncTreeLook).

#include <algorithm>
using std::min;
using std::max;
#include <gdiplus.h>

enum { ID_AP_LIST = 900, ID_AP_HAIR, ID_AP_OUTFIT, ID_AP_FEMALE, ID_AP_MALE, ID_AP_CANVAS, ID_AP_SCROLL, ID_AP_HINT };

namespace appearance {
using namespace Gdiplus;
static ULONG_PTR gToken;
static Bitmap *gSheet[3];
static const int kHeadCell = 56, kHeadCol = 5, kBodyCell = 164, kPitchHead = 64, kPitchBody = 112;
static bool gOutfits;
static bool gMale;
static int gScroll;  // pixels

static void Start() {
    if (gToken) return;
    GdiplusStartupInput in;
    GdiplusStartup(&gToken, &in, 0);
}
static Bitmap *Sheet(bool outfits, bool male) {
    Bitmap *&b = gSheet[outfits ? 2 : male];  // 0 female heads, 1 male heads, 2 the big bodies (both genders)
    if (!b) {
        wchar_t path[MAX_PATH];
        GetModuleFileNameW(0, path, MAX_PATH);
        wchar_t *slash = wcsrchr(path, L'\\');
        if (slash) *slash = 0;
        wcscat_s(path, MAX_PATH, outfits ? L"\\Images\\highrez_bodies_final2.png"
                                         : (male ? L"\\Images\\male_heads00.png" : L"\\Images\\female_heads00.png"));
        b = new Bitmap(path);
        if (b->GetLastStatus() != Ok) { delete b; b = 0; }
    }
    return b;
}
// Every option is drawn in the picked family member's skin tone (the owner, 2026-12-09: every picture of a person in
// the tone they are set to): vf1skin.dll's VF1Skin_TonePicture puts the option's row of the sheet in that tone exactly
// as the game draws that row (the same masks, only read; only the game's own unchanged sheet). Default/Base Game, no
// tone kept, or Skin Tones not in the game: the game's own sheet, untouched. Kept per row until the tone changes.
static const wchar_t *const kApFiles[3] = { L"female_heads00.png", L"male_heads00.png", L"highrez_bodies_final2.png" };
typedef int (__cdecl *ApTonePictureFn)(const wchar_t *file, int row, int cellHeight, int tone, unsigned *pixels, int width);
static int ApToneOfGame(int slot) {
    int tone = 0, birth = 0;
    return slot >= 0 && SkinGet && SkinGet(slot, &tone, &birth) && tone >= 1 && tone <= 10 ? tone : 0;
}
static ApTonePictureFn ApTonerGame() {
    HMODULE skin = GetModuleHandleW(L"vf1skin.dll");
    return skin ? (ApTonePictureFn)GetProcAddress(skin, "VF1Skin_TonePicture") : 0;
}
static int (*gApToneOf)(int slot) = ApToneOfGame;           // 1..10, else 0 (the game's own skin)
static ApTonePictureFn (*gApToner)() = ApTonerGame;
struct ApToned { Bitmap *bmp; int tone; bool tried; };
static ApToned gApToned[3][50];

// The picture to draw option `row` of sheet `k` (0 female heads, 1 male heads, 2 the big bodies) from, and the top of
// its row in it: the row in `tone`, or the sheet itself.
static Bitmap *ApRow(int k, int row, int tone, int *top) {
    Bitmap *sheet = gSheet[k];
    const int cell = k == 2 ? kBodyCell : kHeadCell;
    *top = row * cell;
    if (!sheet || tone < 1 || tone > 10 || row < 0 || row >= 50) return sheet;
    ApToned &c = gApToned[k][row];
    if (c.tried && c.tone == tone) {
        if (c.bmp) *top = 0;
        return c.bmp ? c.bmp : sheet;
    }
    delete c.bmp;
    c.bmp = 0;
    c.tone = tone;
    c.tried = true;
    ApTonePictureFn toner = gApToner();
    const int w = (int)sheet->GetWidth();
    if (!toner || w <= 0 || (row + 1) * cell > (int)sheet->GetHeight()) return sheet;
    Bitmap *out = new Bitmap(w, cell, PixelFormat32bppARGB);
    bool ok = false;
    Rect from(0, row * cell, w, cell), to(0, 0, w, cell);
    BitmapData src, dst;
    if (out->GetLastStatus() == Ok && sheet->LockBits(&from, ImageLockModeRead, PixelFormat32bppARGB, &src) == Ok) {
        if (out->LockBits(&to, ImageLockModeWrite, PixelFormat32bppARGB, &dst) == Ok) {
            if (dst.Stride == w * 4 && src.Stride >= w * 4) {
                for (int y = 0; y < cell; ++y)
                    memcpy((char *)dst.Scan0 + y * dst.Stride, (const char *)src.Scan0 + y * src.Stride, (size_t)w * 4);
                ok = toner(kApFiles[k], row, cell, tone, (unsigned *)dst.Scan0, w) == 1;
            }
            out->UnlockBits(&dst);
        }
        sheet->UnlockBits(&src);
    }
    if (!ok) { delete out; return sheet; }
    c.bmp = out;
    *top = 0;
    return out;
}

static int Pitch() { return gOutfits ? kPitchBody : kPitchHead; }
static int Columns(HWND canvas) {
    RECT r; GetClientRect(canvas, &r);
    return max(1, (int)(r.right / Pitch()));
}
static int ContentHeight(HWND canvas) {
    int cols = Columns(canvas);
    return ((50 + cols - 1) / cols) * Pitch();
}
static void UpdateScroll(HWND dlg) {
    HWND canvas = GetDlgItem(dlg, ID_AP_CANVAS);
    RECT r; GetClientRect(canvas, &r);
    int total = ContentHeight(canvas);
    int maxScroll = max(0, total - (int)r.bottom);
    gScroll = max(0, min(gScroll, maxScroll));
    SCROLLINFO si = { sizeof si, SIF_RANGE | SIF_PAGE | SIF_POS, 0, total, (UINT)r.bottom, gScroll, 0 };
    SetScrollInfo(GetDlgItem(dlg, ID_AP_SCROLL), SB_CTL, &si, TRUE);
    InvalidateRect(canvas, 0, TRUE);
}
static int PickedVillager(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_AP_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    return sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
}
static void FillList(HWND dlg, int keep) {
    HWND list = GetDlgItem(dlg, ID_AP_LIST);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    for (int i = 0; i < VillagerSlots; ++i) {
        if (!VillagerPresent(i)) continue;
        wchar_t line[VF1_NAME_BOX_BYTES + 200];
        swprintf(line, VF1_NAME_BOX_BYTES + 200, WholeNameFormat(TR(L"%.40ls\t%ls   Hair %d   Outfit %d")),
                 ListNameW(NameW((const char *)(Villager(i) + 0x2A44), 0x19)),
                 *(int *)(Villager(i) + 0x2A38) == 1 ? TR(L"Female") : TR(L"Male"), *Head(i), *Body(i));
        int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        SendMessageW(list, LB_SETITEMDATA, row, i);
        if (i == keep) SendMessageW(list, LB_SETCURSEL, row, 0);
    }
    if (SendMessageW(list, LB_GETCURSEL, 0, 0) < 0) SendMessageW(list, LB_SETCURSEL, 0, 0);
}
// Hairstyles and outfits are locked to the villager's own gender: each gender's heads and bodies are drawn
// from that gender's own sheets, so a row number only means the look shown here for that gender. The
// Female / Male marks only show which set is listed.
static void FollowGender(HWND dlg) {
    int who = PickedVillager(dlg);
    if (who >= 0) gMale = *(int *)(Villager(who) + 0x2A38) != 1;
    CheckRadioButton(dlg, ID_AP_FEMALE, ID_AP_MALE, gMale ? ID_AP_MALE : ID_AP_FEMALE);
}
// The 50 options on `mem` (w x h, already white): `current` the picked one's own (highlighted; -1 none), each in skin
// tone `tone` (1..10; 0 the game's own skin).
static void DrawCells(HDC mem, int w, int h, int current, int tone) {
    Bitmap *sheet = Sheet(gOutfits, gMale);
    const int k = gOutfits ? 2 : (gMale ? 1 : 0);
    {
        Graphics g(mem);
        g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        int cols = max(1, w / Pitch());
        bool same = current >= 0;
        HGDIOBJ oldFont = SelectObject(mem, GetStockObject(DEFAULT_GUI_FONT));
        SetBkMode(mem, TRANSPARENT);
        for (int n = 0; n < 50; ++n) {
            int x = (n % cols) * Pitch(), y = (n / cols) * Pitch() - gScroll;
            if (y + Pitch() < 0 || y > h) continue;
            if (same && n == current) {
                RECT hi = { x, y, x + Pitch() - 2, y + Pitch() - 2 };
                HBRUSH hb = CreateSolidBrush(RGB(255, 214, 120));
                FillRect(mem, &hi, hb);
                DeleteObject(hb);
            }
            if (sheet) {
                int top = 0;
                Bitmap *from = ApRow(k, n, tone, &top);
                if (gOutfits)
                    g.DrawImage(from, Rect(x + 4, y + 4, 96, 96), (gMale ? 0 : 1) * kBodyCell, top, kBodyCell, kBodyCell, UnitPixel);
                else
                    g.DrawImage(from, Rect(x + 8, y + 4, 48, 48), kHeadCol * kHeadCell, top, kHeadCell, kHeadCell, UnitPixel);
            }
            wchar_t num[8];
            swprintf(num, 8, L"%d", n);
            RECT t = { x, y + Pitch() - 16, x + Pitch() - 2, y + Pitch() - 2 };
            DrawTextW(mem, num, -1, &t, DT_CENTER | DT_SINGLELINE);
        }
        SelectObject(mem, oldFont);
    }
}

// Everything is drawn into an off-screen bitmap the size of the box and copied over in one go, so nothing
// can land outside the grid however far it is scrolled (the first version drew straight onto the dialog's
// DC and a scrolled cell could spill over the controls above and below it).
static void Draw(DRAWITEMSTRUCT *d, int who) {
    int w = d->rcItem.right - d->rcItem.left, h = d->rcItem.bottom - d->rcItem.top;
    if (w <= 0 || h <= 0) return;
    HDC mem = CreateCompatibleDC(d->hDC);
    HBITMAP bmp = CreateCompatibleBitmap(d->hDC, w, h);
    HGDIOBJ oldBmp = SelectObject(mem, bmp);
    RECT all = { 0, 0, w, h };
    FillRect(mem, &all, (HBRUSH)GetStockObject(WHITE_BRUSH));
    // the options are the picked family member's own sex's (FollowGender), so they show in that member's skin tone
    const bool same = who >= 0 && (*(int *)(Villager(who) + 0x2A38) != 1) == gMale;
    DrawCells(mem, w, h, same ? (gOutfits ? *Body(who) : *Head(who)) : -1, same ? gApToneOf(who) : 0);
    BitBlt(d->hDC, d->rcItem.left, d->rcItem.top, w, h, mem, 0, 0, SRCCOPY);
    SelectObject(mem, oldBmp);
    DeleteObject(bmp);
    DeleteDC(mem);
}
static void Apply(HWND dlg, int n) {
    int who = PickedVillager(dlg);
    if (who < 0) return;
    if ((*(int *)(Villager(who) + 0x2A38) != 1) != gMale) return;  // gender-locked
    wchar_t text[VF1_NAME_BOX_BYTES + 300];
    swprintf(text, VF1_NAME_BOX_BYTES + 300, WholeNameFormat(TR(L"Change %.40ls's %ls to #%d?")),
             NameW((const char *)(Villager(who) + 0x2A44), 0x19),
             gOutfits ? TR(L"outfit") : TR(L"hairstyle"), n);
    if (!Confirm(dlg, text)) return;
    // The head and body rows are the same 0-49 numbers for both genders (each gender draws them from its own sheet).
    LooksPatcherChange(who);   // Original Looks: the patcher's change, not the game's
    int oldHead = *Head(who), oldBody = *Body(who);
    if (gOutfits) *Body(who) = n; else *Head(who) = n;
    SyncTreeLook(who);
    LastNamesLook(who, oldHead, oldBody);
    LogLook(who, oldHead, oldBody, LOG_EN("Change Appearance"));
    FillList(dlg, who);
    InvalidateRect(GetDlgItem(dlg, ID_AP_CANVAS), 0, TRUE);
}
static WNDPROC gCanvasProc;
// The canvas is a static; its own proc turns a click into the cell clicked (the click position is in the message).
static LRESULT CALLBACK CanvasProc(HWND wnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_LBUTTONUP) {
        SendMessageW(GetParent(wnd), WM_APP, (WPARAM)(short)LOWORD(lp), (LPARAM)(short)HIWORD(lp));
        return 0;
    }
    if (msg == WM_MOUSEWHEEL) {   // the wheel over the pictures scrolls them, not the window's own bars
        SendMessageW(GetParent(wnd), WM_APP + 1, wp, lp);
        return 0;
    }
    return CallWindowProcW(gCanvasProc, wnd, msg, wp, lp);
}
static INT_PTR CALLBACK Proc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG:
        UseNameFont(dlg, ID_AP_LIST);
        Start();
        gCanvasProc = (WNDPROC)SetWindowLongPtrW(GetDlgItem(dlg, ID_AP_CANVAS), GWLP_WNDPROC, (LONG_PTR)CanvasProc);
        gOutfits = false; gScroll = 0;
        { int stop = 70; SendMessageW(GetDlgItem(dlg, ID_AP_LIST), LB_SETTABSTOPS, 1, (LPARAM)&stop); }
        FillList(dlg, -1);
        FollowGender(dlg);
        CheckRadioButton(dlg, ID_AP_HAIR, ID_AP_OUTFIT, ID_AP_HAIR);
        UpdateScroll(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_DRAWITEM:
        if (wp == ID_AP_CANVAS) { Draw((DRAWITEMSTRUCT *)lp, PickedVillager(dlg)); return TRUE; }
        return FALSE;
    case WM_VSCROLL: {
        if ((HWND)lp != GetDlgItem(dlg, ID_AP_SCROLL)) return FALSE;
        SCROLLINFO si = { sizeof si, SIF_ALL };
        GetScrollInfo((HWND)lp, SB_CTL, &si);
        int pos = si.nPos;
        switch (LOWORD(wp)) {
        case SB_LINEUP: pos -= 24; break;
        case SB_LINEDOWN: pos += 24; break;
        case SB_PAGEUP: pos -= si.nPage; break;
        case SB_PAGEDOWN: pos += si.nPage; break;
        case SB_THUMBTRACK: case SB_THUMBPOSITION: pos = si.nTrackPos; break;
        }
        gScroll = pos;
        UpdateScroll(dlg);
        return TRUE;
    }
    case WM_APP: {  // a click on the canvas at (wp, lp)
        HWND canvas = GetDlgItem(dlg, ID_AP_CANVAS);
        int cols = Columns(canvas), px = (int)wp, py = (int)lp;
        int n = ((py + gScroll) / Pitch()) * cols + px / Pitch();
        if (px >= 0 && py >= 0 && px / Pitch() < cols && n >= 0 && n < 50) Apply(dlg, n);
        return TRUE;
    }
    case WM_APP + 1:              // the wheel over the canvas (CanvasProc)
    case WM_MOUSEWHEEL:
        gScroll -= (short)HIWORD(wp) / 120 * 48;
        UpdateScroll(dlg);
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_AP_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            FollowGender(dlg);
            UpdateScroll(dlg);
        } else if (id == ID_AP_HAIR || id == ID_AP_OUTFIT) {
            gOutfits = id == ID_AP_OUTFIT; gScroll = 0;
            UpdateScroll(dlg);
        } else if (id == IDOK || id == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    }
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}
}  // namespace appearance

static Template &AppearanceTemplate() {
    static Template t;
    using namespace appearance;
    t.Begin(TR_N(L"Clothing and Hairstyles"), 330, 300);
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 8, 8, 314, 62, ID_AP_LIST, L"");
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 8, 76, 70, 12, ID_AP_HAIR, TR_N(L"Hairstyles"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 82, 76, 60, 12, ID_AP_OUTFIT, TR_N(L"Outfits"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_DISABLED, 190, 76, 60, 12, ID_AP_FEMALE, TR_N(L"Female"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_DISABLED, 254, 76, 60, 12, ID_AP_MALE, TR_N(L"Male"));
    t.Item(STATIC, SS_OWNERDRAW | SS_NOTIFY | WS_BORDER, 8, 92, 300, 176, ID_AP_CANVAS, L"");
    t.Item(0x84, SBS_VERT, 308, 92, 12, 176, ID_AP_SCROLL, L"");
    t.Item(STATIC, SS_LEFT, 8, 274, 230, 20, ID_AP_HINT, TR_N(L"Pick a villager, then click a hairstyle or outfit to give them."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 247, 278, 75, 16, IDOK, TR_N(L"Close"));
    return t;
}
static void ShowAppearance(HWND owner) {
    DialogBoxIndirectParamW(Module, AppearanceTemplate().Get(), owner, appearance::Proc, 0);
}
