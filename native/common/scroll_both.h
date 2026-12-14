/* scroll_both.h -- a Win32 window or dialog with BOTH scroll bars, ALWAYS shown, and content that really scrolls.

   The rule (the owner, 2026-12-12): every window, dialog and popup shows a horizontal and a vertical scroll bar,
   whether or not it needs them, and its content scrolls both ways when it does not fit.  The plain Windows
   MessageBox (Yes / No / OK) is left as it is.

   Header-only, only <windows.h> (user32), no names from any one game: Virtual Villagers, Virtual Families and Fish
   and Plant Tycoon copy this file byte for byte.  Include it after <windows.h>.

   HOW TO USE

     In a dialog procedure, at WM_INITDIALOG (any time before the window is shown):

         scroll_both_attach(window);

     That is all.  It
       * adds WS_HSCROLL | WS_VSCROLL and shows both bars; a bar is drawn disabled (grayed) while the content fits
         that way (SIF_DISABLENOSCROLL), never hidden;
       * makes a top-level window resizable (a sizing border and a Maximize box); its smallest size is a third of
         its opening size, never under 240 x 160 pixels, and a window shrunk below its content scrolls;
       * grows the window by the bars' own width and height (and the sizing border), so the client area -- and
         everything the template laid out in it -- keeps its size and nothing is covered by a bar (never past the
         monitor's work area: there the content overflows and the bars come alive, and the window -- centered on
         where it opened as far as it can be -- is moved wholly inside the work area, so its title bar is never
         above the top edge; a window that fits keeps its place);
       * measures the content as the union of the window's visible child controls (plus the template's own margin
         on the right and at the bottom), and scrolls the child controls with ScrollWindowEx(SW_SCROLLCHILDREN);
       * mouse wheel scrolls up and down; Shift + wheel, and a tilt wheel or a touchpad's sideways swipe
         (WM_MOUSEHWHEEL), scroll sideways; dragging the thumbs and clicking the arrows and the track work;
       * a control that the keyboard moves the focus to (Tab, Shift+Tab, an arrow key in a group, a mnemonic or
         an accelerator) is scrolled into view; the tab order, the default button, Esc and Enter are unchanged
         (the dialog manager still owns them).  Nothing else moves the content to the focus: when the window is
         activated again (Alt+Tab back, another window closing) Windows gives the focus back to the control that
         had it, and a mouse click focuses the control clicked -- the scroll position stays where it was;
       * a resize keeps the scroll position: the window's own WM_SIZE layout runs with the content at its origin,
         then the bars are measured again;
       * the window's owner, its other styles and its dialog procedure are untouched.  A window that lays its
         controls out again in WM_SIZE should never squeeze them below their opening size (lay out at the larger
         of the client size and the opening size): the bars reach the rest.

     A window that moves, shows or hides controls after it opened calls scroll_both_refresh(window) afterwards
     (WM_COMMAND, WM_SIZE and the first WM_SHOWWINDOW refresh on their own).

     A window drawing its content itself in WM_PAINT (not in child controls) reads scroll_both_offset() and draws
     shifted by it.

   The subclass is undone at WM_NCDESTROY.  Calling scroll_both_attach twice is harmless. */
#ifndef SCROLL_BOTH_H
#define SCROLL_BOTH_H

#include <windows.h>

#ifdef _MSC_VER
#pragma warning(push)
#pragma warning(disable : 4505)   /* a window uses only part of the header */
#endif

#define SCROLL_BOTH_OLD_PROC L"ScrollBothOldProc"
#define SCROLL_BOTH_BUSY L"ScrollBothBusy"
#define SCROLL_BOTH_CHILD_PROC L"ScrollBothChildProc"
#define SCROLL_BOTH_MIN L"ScrollBothMinSize"
#define SCROLL_BOTH_STYLES (WS_HSCROLL | WS_VSCROLL)

/* ---- small pieces ------------------------------------------------------------------------------------------- */

static LRESULT scroll_both_call(WNDPROC old, HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    if (old == NULL) {
        return IsWindowUnicode(window) ? DefWindowProcW(window, message, wparam, lparam)
                                       : DefWindowProcA(window, message, wparam, lparam);
    }
    return IsWindowUnicode(window) ? CallWindowProcW(old, window, message, wparam, lparam)
                                   : CallWindowProcA(old, window, message, wparam, lparam);
}

static LONG_PTR scroll_both_get_proc(HWND window) {
    return IsWindowUnicode(window) ? GetWindowLongPtrW(window, GWLP_WNDPROC) : GetWindowLongPtrA(window, GWLP_WNDPROC);
}

static LONG_PTR scroll_both_set_proc(HWND window, LONG_PTR proc) {
    return IsWindowUnicode(window) ? SetWindowLongPtrW(window, GWLP_WNDPROC, proc)
                                   : SetWindowLongPtrA(window, GWLP_WNDPROC, proc);
}

/* The current scroll position along `bar` (SB_HORZ / SB_VERT), in pixels. */
static int scroll_both_pos(HWND window, int bar) {
    SCROLLINFO info;
    info.cbSize = sizeof info;
    info.fMask = SIF_POS;
    if (!GetScrollInfo(window, bar, &info)) {
        return 0;
    }
    return info.nPos;
}

/* How far the content is scrolled: subtract from a content coordinate to get a client coordinate. */
static POINT scroll_both_offset(HWND window) {
    POINT p;
    p.x = scroll_both_pos(window, SB_HORZ);
    p.y = scroll_both_pos(window, SB_VERT);
    return p;
}

/* Moves the content along `bar` to `pos` (clamped), the child controls with it. */
static void scroll_both_to(HWND window, int bar, int pos) {
    SCROLLINFO info;
    int last, delta;
    info.cbSize = sizeof info;
    info.fMask = SIF_ALL;
    if (!GetScrollInfo(window, bar, &info)) {
        return;
    }
    last = info.nMax - (int)info.nPage + 1;
    if (pos > last) {
        pos = last;
    }
    if (pos < 0) {
        pos = 0;
    }
    delta = info.nPos - pos;
    if (delta == 0) {
        return;
    }
    info.fMask = SIF_POS | SIF_DISABLENOSCROLL;
    info.nPos = pos;
    SetScrollInfo(window, bar, &info, TRUE);
    ScrollWindowEx(window, bar == SB_HORZ ? delta : 0, bar == SB_VERT ? delta : 0, NULL, NULL, NULL, NULL,
                   SW_SCROLLCHILDREN | SW_INVALIDATE | SW_ERASE);
    UpdateWindow(window);
}

/* The content's size in pixels: the furthest right and bottom edges of the visible child controls (in content
   coordinates), plus the template's own margin -- the nearest control's distance from the left and top edges. */
static void scroll_both_extent(HWND window, int *width, int *height) {
    HWND child;
    POINT at = scroll_both_offset(window);
    int right = 0, bottom = 0, left = -1, top = -1;
    for (child = GetWindow(window, GW_CHILD); child != NULL; child = GetWindow(child, GW_HWNDNEXT)) {
        RECT rc;
        /* WS_VISIBLE, not IsWindowVisible: at WM_INITDIALOG the window itself is not shown yet */
        if (!(GetWindowLongW(child, GWL_STYLE) & WS_VISIBLE)) {
            continue;
        }
        GetWindowRect(child, &rc);
        MapWindowPoints(NULL, window, (POINT *)&rc, 2);
        OffsetRect(&rc, at.x, at.y);
        if (rc.right > right) {
            right = rc.right;
        }
        if (rc.bottom > bottom) {
            bottom = rc.bottom;
        }
        if (left < 0 || rc.left < left) {
            left = rc.left;
        }
        if (top < 0 || rc.top < top) {
            top = rc.top;
        }
    }
    *width = right + (left > 0 ? left : 0);
    *height = bottom + (top > 0 ? top : 0);
    /* every control inside the client area: only the margin would be past its edge, and that is not content */
    {
        RECT client;
        GetClientRect(window, &client);
        if (right - at.x <= client.right && *width - at.x > client.right) {
            *width = client.right + at.x;
        }
        if (bottom - at.y <= client.bottom && *height - at.y > client.bottom) {
            *height = client.bottom + at.y;
        }
    }
}

static void scroll_both_range(HWND window, int bar, int content, int page) {
    SCROLLINFO info;
    info.cbSize = sizeof info;
    info.fMask = SIF_RANGE | SIF_PAGE | SIF_DISABLENOSCROLL;
    info.nMin = 0;
    info.nMax = content > 0 ? content - 1 : 0;
    info.nPage = (UINT)(page > 0 ? page : 1);
    SetScrollInfo(window, bar, &info, TRUE);
}

/* Measures the content again and sets both bars; the content follows if the position had to move. */
static void scroll_both_refresh(HWND window) {
    RECT client;
    int width, height, x0, y0, x1, y1;
    if (window == NULL || GetPropW(window, SCROLL_BOTH_OLD_PROC) == NULL || GetPropW(window, SCROLL_BOTH_BUSY)) {
        return;
    }
    SetPropW(window, SCROLL_BOTH_BUSY, (HANDLE)1);
    x0 = scroll_both_pos(window, SB_HORZ);
    y0 = scroll_both_pos(window, SB_VERT);
    scroll_both_extent(window, &width, &height);
    GetClientRect(window, &client);
    scroll_both_range(window, SB_HORZ, width, client.right);
    scroll_both_range(window, SB_VERT, height, client.bottom);
    /* SetScrollInfo clamped the position into the new range: the controls follow it */
    x1 = scroll_both_pos(window, SB_HORZ);
    y1 = scroll_both_pos(window, SB_VERT);
    if (x1 != x0 || y1 != y0) {
        ScrollWindowEx(window, x0 - x1, y0 - y1, NULL, NULL, NULL, NULL, SW_SCROLLCHILDREN | SW_INVALIDATE | SW_ERASE);
    }
    RemovePropW(window, SCROLL_BOTH_BUSY);
}

/* Scrolls just enough that `child` (a control of `window`, or a control inside one) is in view. */
static void scroll_both_show(HWND window, HWND child) {
    RECT rc, client;
    POINT at;
    if (child == NULL || window == NULL) {
        return;
    }
    while (GetParent(child) != NULL && GetParent(child) != window) {
        child = GetParent(child);
    }
    if (GetParent(child) != window) {
        return;
    }
    GetWindowRect(child, &rc);
    MapWindowPoints(NULL, window, (POINT *)&rc, 2);
    GetClientRect(window, &client);
    at = scroll_both_offset(window);
    if (rc.right > client.right) {
        at.x += rc.right - client.right;
        rc.left -= rc.right - client.right;
    }
    if (rc.left < 0) {
        at.x += rc.left;
    }
    if (rc.bottom > client.bottom) {
        at.y += rc.bottom - client.bottom;
        rc.top -= rc.bottom - client.bottom;
    }
    if (rc.top < 0) {
        at.y += rc.top;
    }
    scroll_both_to(window, SB_HORZ, at.x);
    scroll_both_to(window, SB_VERT, at.y);
}

/* ---- the bars' messages --------------------------------------------------------------------------------- */

static void scroll_both_bar(HWND window, int bar, int code) {
    SCROLLINFO info;
    int line = GetSystemMetrics(bar == SB_HORZ ? SM_CXHSCROLL : SM_CYVSCROLL);
    info.cbSize = sizeof info;
    info.fMask = SIF_ALL;
    if (!GetScrollInfo(window, bar, &info)) {
        return;
    }
    switch (code) {
    case SB_LINEUP: scroll_both_to(window, bar, info.nPos - line); break;
    case SB_LINEDOWN: scroll_both_to(window, bar, info.nPos + line); break;
    case SB_PAGEUP: scroll_both_to(window, bar, info.nPos - (int)info.nPage); break;
    case SB_PAGEDOWN: scroll_both_to(window, bar, info.nPos + (int)info.nPage); break;
    case SB_THUMBTRACK:
    case SB_THUMBPOSITION: scroll_both_to(window, bar, info.nTrackPos); break;
    case SB_TOP: scroll_both_to(window, bar, 0); break;
    case SB_BOTTOM: scroll_both_to(window, bar, info.nMax); break;
    default: break;
    }
}

/* A wheel turn: `delta` in WHEEL_DELTA units, positive = up (or, for the sideways wheel, right). */
static void scroll_both_wheel(HWND window, int bar, int delta) {
    int line = GetSystemMetrics(bar == SB_HORZ ? SM_CXHSCROLL : SM_CYVSCROLL);
    int step = delta * 3 * line / WHEEL_DELTA;
    if (step == 0) {
        step = delta > 0 ? 1 : -1;
    }
    scroll_both_to(window, bar, scroll_both_pos(window, bar) + (bar == SB_HORZ ? step : -step));
}

/* Whether `child` took the focus from `from` by the keyboard: from another control of the same top-level window
   (not from nothing, another window or the window itself, as when the window is activated again and Windows
   gives the focus back to the control that had it), with a key down and no mouse button (a click).  The keys
   are the thread's own, as of the message being handled: the dialog manager moves the focus while it handles
   the Tab, the arrow key or the mnemonic. */
static int scroll_both_by_keyboard(HWND child, HWND from) {
    BYTE keys[256];
    HWND top = GetAncestor(child, GA_ROOT);
    int key;
    if (from == NULL || from == top || !IsChild(top, from) || !GetKeyboardState(keys)) {
        return 0;
    }
    if ((keys[VK_LBUTTON] | keys[VK_RBUTTON] | keys[VK_MBUTTON] | keys[VK_XBUTTON1] | keys[VK_XBUTTON2]) & 0x80) {
        return 0;
    }
    for (key = 0; key < 256; ++key) {
        if (keys[key] & 0x80) {
            return 1;
        }
    }
    return 0;
}

/* A child control the keyboard gives the focus to tells its window, which brings it into view. */
static LRESULT CALLBACK scroll_both_child_proc(HWND child, UINT message, WPARAM wparam, LPARAM lparam) {
    WNDPROC old = (WNDPROC)GetPropW(child, SCROLL_BOTH_CHILD_PROC);
    LRESULT answer;
    if (message == WM_NCDESTROY) {
        RemovePropW(child, SCROLL_BOTH_CHILD_PROC);
        if (old != NULL && scroll_both_get_proc(child) == (LONG_PTR)scroll_both_child_proc) {
            scroll_both_set_proc(child, (LONG_PTR)old);
        }
        return scroll_both_call(old, child, message, wparam, lparam);
    }
    answer = scroll_both_call(old, child, message, wparam, lparam);
    if (message == WM_SETFOCUS && scroll_both_by_keyboard(child, (HWND)wparam)) {
        scroll_both_show(GetParent(child), child);
    }
    return answer;
}

/* Every child control not watched yet starts telling its window when it takes the focus. */
static void scroll_both_watch_children(HWND window) {
    HWND child;
    for (child = GetWindow(window, GW_CHILD); child != NULL; child = GetWindow(child, GW_HWNDNEXT)) {
        if (GetPropW(child, SCROLL_BOTH_CHILD_PROC) == NULL) {
            LONG_PTR old = scroll_both_set_proc(child, (LONG_PTR)scroll_both_child_proc);
            if (old != 0) {
                SetPropW(child, SCROLL_BOTH_CHILD_PROC, (HANDLE)old);
            }
        }
    }
}

static UINT scroll_both_refresh_message(void) {
    static UINT message;
    if (message == 0) {
        message = RegisterWindowMessageW(L"ScrollBothRefresh");
    }
    return message;
}

static LRESULT CALLBACK scroll_both_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    WNDPROC old = (WNDPROC)GetPropW(window, SCROLL_BOTH_OLD_PROC);
    LRESULT answer;
    switch (message) {
    case WM_VSCROLL:
    case WM_HSCROLL:
        if (lparam == 0) {          /* the window's own bars; a scroll bar control's messages carry its handle */
            scroll_both_bar(window, message == WM_HSCROLL ? SB_HORZ : SB_VERT, LOWORD(wparam));
            return 0;
        }
        break;
    case WM_MOUSEWHEEL:
        if (GET_KEYSTATE_WPARAM(wparam) & MK_SHIFT) {
            /* Shift + the wheel scrolls sideways: down goes right, as in Tk and most programs (the delta is
               positive for up, so it turns round; the sideways wheel's own delta is already positive = right) */
            scroll_both_wheel(window, SB_HORZ, -GET_WHEEL_DELTA_WPARAM(wparam));
        } else {
            scroll_both_wheel(window, SB_VERT, GET_WHEEL_DELTA_WPARAM(wparam));
        }
        return 0;
    case WM_MOUSEHWHEEL:
        scroll_both_wheel(window, SB_HORZ, GET_WHEEL_DELTA_WPARAM(wparam));
        return TRUE;
    case WM_SIZE:
        if (wparam != SIZE_MINIMIZED && !GetPropW(window, SCROLL_BOTH_BUSY)) {
            /* the window's own layout runs with the content at its origin; the position comes back after */
            POINT at = scroll_both_offset(window);
            SetPropW(window, SCROLL_BOTH_BUSY, (HANDLE)1);
            scroll_both_to(window, SB_HORZ, 0);
            scroll_both_to(window, SB_VERT, 0);
            answer = scroll_both_call(old, window, message, wparam, lparam);
            RemovePropW(window, SCROLL_BOTH_BUSY);
            scroll_both_refresh(window);
            scroll_both_to(window, SB_HORZ, at.x);
            scroll_both_to(window, SB_VERT, at.y);
            return answer;
        }
        break;
    case WM_GETMINMAXINFO: {
        /* after the window's own answer: the shrunk window scrolls instead of stopping at its opening size */
        ULONG_PTR size = (ULONG_PTR)GetPropW(window, SCROLL_BOTH_MIN);
        answer = scroll_both_call(old, window, message, wparam, lparam);
        if (size != 0) {
            MINMAXINFO *m = (MINMAXINFO *)lparam;
            m->ptMinTrackSize.x = LOWORD(size);
            m->ptMinTrackSize.y = HIWORD(size);
        }
        return 0;
    }
    case WM_SHOWWINDOW:
    case WM_COMMAND:
        answer = scroll_both_call(old, window, message, wparam, lparam);
        if (IsWindow(window)) {
            scroll_both_watch_children(window);
            scroll_both_refresh(window);
        }
        return answer;
    case WM_NCDESTROY:
        RemovePropW(window, SCROLL_BOTH_OLD_PROC);
        RemovePropW(window, SCROLL_BOTH_BUSY);
        RemovePropW(window, SCROLL_BOTH_MIN);
        if (old != NULL && scroll_both_get_proc(window) == (LONG_PTR)scroll_both_proc) {
            scroll_both_set_proc(window, (LONG_PTR)old);
        }
        return scroll_both_call(old, window, message, wparam, lparam);
    default:
        if (message != 0 && message == scroll_both_refresh_message()) {
            scroll_both_watch_children(window);
            scroll_both_refresh(window);
            return 0;
        }
        break;
    }
    return scroll_both_call(old, window, message, wparam, lparam);
}

/* Both bars on `window`, always shown, and (a top-level window) a sizing border; see the top of this file. */
static void scroll_both_attach(HWND window) {
    RECT client, outer, work, now;
    MONITORINFO monitor;
    LONG style, added, exstyle;
    int w, h, min_w, min_h, x, y;
    UINT move = SWP_NOMOVE;
    if (window == NULL || GetPropW(window, SCROLL_BOTH_OLD_PROC) != NULL) {
        return;
    }
    SetPropW(window, SCROLL_BOTH_OLD_PROC, (HANDLE)scroll_both_set_proc(window, (LONG_PTR)scroll_both_proc));
    style = GetWindowLongW(window, GWL_STYLE);
    exstyle = GetWindowLongW(window, GWL_EXSTYLE);
    /* resizable (the shrunk window scrolls), unless it is a control inside another window */
    added = SCROLL_BOTH_STYLES | ((style & WS_CHILD) ? 0 : (WS_THICKFRAME | WS_MAXIMIZEBOX));
    /* the client area keeps its size: the window grows by the frame and the bars that were not there yet */
    GetClientRect(window, &client);
    if (style & WS_VSCROLL) {
        client.right += GetSystemMetrics(SM_CXVSCROLL);
    }
    if (style & WS_HSCROLL) {
        client.bottom += GetSystemMetrics(SM_CYHSCROLL);
    }
    outer = client;
    AdjustWindowRectEx(&outer, (style | added) & ~SCROLL_BOTH_STYLES, FALSE, exstyle);
    w = outer.right - outer.left + GetSystemMetrics(SM_CXVSCROLL);
    h = outer.bottom - outer.top + GetSystemMetrics(SM_CYHSCROLL);
    GetWindowRect(window, &now);
    x = now.left;
    y = now.top;
    monitor.cbSize = sizeof monitor;
    if (GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &monitor)) {
        int clamped = 0;
        work = monitor.rcWork;
        if (w > work.right - work.left) {
            w = work.right - work.left;
            clamped = 1;
        }
        if (h > work.bottom - work.top) {
            h = work.bottom - work.top;
            clamped = 1;
        }
        if (clamped && !(style & WS_CHILD)) {
            /* cut to the work area: centered on where it opened, then wholly inside the work area (a window
               centered at its full height would start above the top edge, its title bar out of reach) */
            x = now.left + ((now.right - now.left) - w) / 2;
            y = now.top + ((now.bottom - now.top) - h) / 2;
            if (x + w > work.right) {
                x = work.right - w;
            }
            if (y + h > work.bottom) {
                y = work.bottom - h;
            }
            if (x < work.left) {
                x = work.left;
            }
            if (y < work.top) {
                y = work.top;
            }
            move = 0;
        }
    }
    /* the smallest size: a third of the opening size, never under 240 x 160 (nor over the opening size) */
    min_w = w / 3 > 240 ? w / 3 : (w < 240 ? w : 240);
    min_h = h / 3 > 160 ? h / 3 : (h < 160 ? h : 160);
    SetPropW(window, SCROLL_BOTH_MIN, (HANDLE)(ULONG_PTR)MAKELONG(min_w, min_h));
    SetPropW(window, SCROLL_BOTH_BUSY, (HANDLE)1);
    SetWindowLongW(window, GWL_STYLE, style | added);
    SetWindowPos(window, NULL, x, y, w, h, move | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
    ShowScrollBar(window, SB_BOTH, TRUE);
    RemovePropW(window, SCROLL_BOTH_BUSY);
    scroll_both_watch_children(window);
    scroll_both_refresh(window);
    /* once more after the window's own WM_INITDIALOG has placed its controls */
    PostMessageW(window, scroll_both_refresh_message(), 0, 0);
}
#ifdef _MSC_VER
#pragma warning(pop)
#endif

#endif
