// ---------------------------------------------------------------- resizable dialogs
// The Virtual Villagers patcher's dialog kit (VVFP-ref origin/main native/shared/vvfp_dialog_kit.h, vk_dialog_hook),
// the part a list-and-text picker needs: a dialog procedure calls ResizeHook first, and then
//
//   * the window gets a sizing frame and Maximize / Minimize, and a taskbar button of its own (a minimized dialog is
//     always found again, and the game behind it is never minimized);
//   * the smallest size is the template's own (WM_GETMINMAXINFO), where everything was laid out to fit;
//   * resizing moves every control into the same share of the larger window: a control's slot is its rectangle
//     scaled by the window's growth. Lists, multi-line text and group boxes fill their slot; buttons and check boxes
//     keep their size in the middle of their slot; a one-line text fills its slot across. Slots of controls that did
//     not overlap never overlap, so nothing covers anything else.
//
// The positions are taken the first time the window is resized, so controls a dialog moves while it opens count.
enum { RZ_FIX = 0, RZ_X = 1, RZ_Y = 2, RZ_MAX_ITEMS = 64 };
static const DWORD kResizeStyles = WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX;
static const wchar_t kResizeProp[] = L"VF1FunResize";

struct RzItem { HWND window; RECT rect; unsigned flags; };
struct RzState { int w0, h0, minW, minH; bool captured; int count; RzItem items[RZ_MAX_ITEMS]; };

static int RzScale(int value, int num, int den) {
    if (den <= 0) return value;
    long long v = (long long)value * num;
    return (int)(v >= 0 ? (v + den / 2) / den : -((-v + den / 2) / den));
}

// Where a control captured at `r` goes when the client grows from w0 x h0 to w x h (vk_place).
static void RzPlace(const RECT &r, unsigned flags, int w0, int h0, int w, int h, RECT *out) {
    int L = RzScale(r.left, w, w0), R = RzScale(r.right, w, w0);
    int T = RzScale(r.top, h, h0), B = RzScale(r.bottom, h, h0);
    int cw = r.right - r.left, ch = r.bottom - r.top;
    if (flags & RZ_X) { out->left = L; out->right = R; }
    else { out->left = (L + R - cw) / 2; if (out->left < L) out->left = L; out->right = out->left + cw; }
    if (flags & RZ_Y) { out->top = T; out->bottom = B; }
    else { out->top = (T + B - ch) / 2; if (out->top < T) out->top = T; out->bottom = out->top + ch; }
}

// What kind of control `child` is for the layout (vk_classify).
static unsigned RzClassify(HWND dialog, HWND child, const RECT &r) {
    wchar_t cls[40];
    LONG style = GetWindowLongW(child, GWL_STYLE);
    RECT twoLines = { 0, 0, 4, 15 };
    MapDialogRect(dialog, &twoLines);
    if (!GetClassNameW(child, cls, 40)) return RZ_FIX;
    if (!lstrcmpiW(cls, L"Button")) return (style & BS_TYPEMASK) == BS_GROUPBOX ? RZ_X | RZ_Y : RZ_FIX;
    if (!lstrcmpiW(cls, L"ListBox")) return RZ_X | RZ_Y;
    if (!lstrcmpiW(cls, L"Edit")) return (style & ES_MULTILINE) ? RZ_X | RZ_Y : RZ_X;
    if (!lstrcmpiW(cls, L"Static")) {
        LONG type = style & SS_TYPEMASK;
        if (type == SS_LEFT || type == SS_CENTER || type == SS_RIGHT || type == SS_LEFTNOWORDWRAP || type == SS_SIMPLE)
            return RZ_X | ((r.bottom - r.top) > twoLines.bottom ? RZ_Y : 0u);
    }
    return RZ_FIX;
}

static void RzCapture(HWND dialog, RzState *s) {
    s->count = 0;
    for (HWND child = GetWindow(dialog, GW_CHILD); child && s->count < RZ_MAX_ITEMS;
         child = GetWindow(child, GW_HWNDNEXT)) {
        RzItem &it = s->items[s->count++];
        GetWindowRect(child, &it.rect);
        MapWindowPoints(0, dialog, (POINT *)&it.rect, 2);
        it.window = child;
        it.flags = RzClassify(dialog, child, it.rect);
    }
    s->captured = true;
}

static void RzLayout(HWND dialog, RzState *s, int w, int h) {
    if (!s->captured) RzCapture(dialog, s);
    HDWP batch = BeginDeferWindowPos(s->count);
    for (int i = 0; i < s->count; ++i) {
        const RzItem &it = s->items[i];
        if (!IsWindow(it.window)) continue;
        RECT r;
        RzPlace(it.rect, it.flags, s->w0, s->h0, w, h, &r);
        if (batch) batch = DeferWindowPos(batch, it.window, 0, r.left, r.top, r.right - r.left, r.bottom - r.top,
                                          SWP_NOZORDER | SWP_NOACTIVATE);
        else SetWindowPos(it.window, 0, r.left, r.top, r.right - r.left, r.bottom - r.top, SWP_NOZORDER | SWP_NOACTIVATE);
    }
    if (batch) EndDeferWindowPos(batch);
    InvalidateRect(dialog, 0, TRUE);
}

// Call first in a dialog procedure; true = handled, *result the answer (vk_dialog_hook).
static bool ResizeHook(HWND dialog, UINT message, WPARAM wp, LPARAM lp, INT_PTR *result) {
    *result = 0;
    RzState *s;
    switch (message) {
    case WM_INITDIALOG: {
        LONG style = GetWindowLongW(dialog, GWL_STYLE);
        if ((style & kResizeStyles) != kResizeStyles) {   // the frame added, the client size kept
            RECT want;
            GetClientRect(dialog, &want);
            SetWindowLongW(dialog, GWL_STYLE, style | kResizeStyles);
            AdjustWindowRectEx(&want, style | kResizeStyles, FALSE, GetWindowLongW(dialog, GWL_EXSTYLE));
            SetWindowPos(dialog, 0, 0, 0, want.right - want.left, want.bottom - want.top,
                         SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        }
        SetWindowLongW(dialog, GWL_EXSTYLE, GetWindowLongW(dialog, GWL_EXSTYLE) | WS_EX_APPWINDOW);
        s = (RzState *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *s);
        if (!s) return false;
        RECT client, window;
        GetClientRect(dialog, &client);
        GetWindowRect(dialog, &window);
        s->w0 = client.right;
        s->h0 = client.bottom;
        s->minW = window.right - window.left;
        s->minH = window.bottom - window.top;
        if (!SetPropW(dialog, kResizeProp, s)) HeapFree(GetProcessHeap(), 0, s);
        return false;                                   // the dialog's own WM_INITDIALOG runs
    }
    case WM_GETMINMAXINFO:
        if ((s = (RzState *)GetPropW(dialog, kResizeProp)) != 0) {
            MINMAXINFO *m = (MINMAXINFO *)lp;
            m->ptMinTrackSize.x = s->minW;
            m->ptMinTrackSize.y = s->minH;
            return true;
        }
        return false;
    case WM_SIZE:
        if ((s = (RzState *)GetPropW(dialog, kResizeProp)) != 0 && wp != SIZE_MINIMIZED) {
            int w = LOWORD(lp), h = HIWORD(lp);
            if (s->captured || w != s->w0 || h != s->h0) RzLayout(dialog, s, w, h);
        }
        return false;
    case WM_NCDESTROY:
        if ((s = (RzState *)RemovePropW(dialog, kResizeProp)) != 0) HeapFree(GetProcessHeap(), 0, s);
        return false;
    }
    return false;
}
