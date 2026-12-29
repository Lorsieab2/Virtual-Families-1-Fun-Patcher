// ---------------------------------------------------------------- the Family Tree screen: last names on a second line
// Owner 2026-12-08: "Can you put the last names on a new line below the last name in family trees?" (below the first
// name). The Family Tree screen's family row 0x439BA0 draws each name on one line in theStringManager's first font
// (SegoeUiBold18, 18 pixels high):
//   0x439C74  the first parent: DrawString 0x409CC0(text, x, y, colour, font), left-aligned at the portrait's right
//   0x439DB3  the second parent: the same (vf1revive.dll runs this block once more for a late spouse; it is the same
//             call, so that name is split too)
//   0x439F49  each child: the centred draw 0x409D20(text, centre, y, colour, font)
// Each call is retargeted to a function that draws the first word on one line and the rest of the name (a hyphenated
// or multi-word last name stays together) on the line below, each with the same stock draw, so a parent's lines start
// at the same x and a child's are each centred where the name was. A parent's two lines sit around the one line, 14
// pixels apart (the letters of a line fill 14 of its 18), inside the 32-pixel plate. A name with no space is drawn on
// one line, as before. Every name is drawn whole: a short form (a long name with Render Unicode with In-Game Fonts or
// Use Unicode Font) is its whole name (TextFullName), and the text DLL fits only the game's own call sites, so these
// lines are never cut with "...".
//
// A child's plate holds one line (its inside is rows 53..70 of familytree_childframe.png, 74 rows), and the portrait,
// drawn after the name, covered the first line's letters (the owner, 2026-12-28: "vf1 visual bugs", the children's names
// half hidden by their portraits). So under a child whose name takes two lines the plate is drawn 7 pixels taller, down
// to row 79 (the next row's frame starts at 80), and the lines are at rows 49 and 62, below the portrait's own last row
// (46). The taller plate is the same picture drawn in slices, each held to its rows by the window's clip
// rectangle: the rows above its lower edge as they are, rows 66..68 (the plate's plain inside) twice more, then its
// lower edge. 0x439F16 draws the frame (ldwImageManager 0x44F960); for a child who has died 0x43A01D shades it
// (0x409A80), in the same slices, so the shade covers the taller plate too.
typedef void (__thiscall *TreeDrawFn)(void *window, const char *text, int x, int y, unsigned colour, void *font);
typedef int (__thiscall *TreeHeightFn)(void *font, const char *text);
static const TreeDrawFn TreeDrawLeft = (TreeDrawFn)0x409CC0;
static const TreeDrawFn TreeDrawCentred = (TreeDrawFn)0x409D20;
static const TreeHeightFn TreeFontHeight = (TreeHeightFn)0x4023F0;   // ldwFont::GetHeight(NULL): the line height
static const unsigned TreeParent1Call = 0x439C74, TreeParent2Call = 0x439DB3, TreeChildCall = 0x439F49;
static const unsigned TreeFrameCall = 0x439F16, TreeShadeCall = 0x43A01D;
typedef void (__thiscall *TreeFrameFn)(void *images, int id, int x, int y, float scale, int alpha);
typedef void (__thiscall *TreeShadeFn)(void *window, void *surface, int x, int y, unsigned colour, float a, float b);
typedef void *(__cdecl *TreeWindowFn)();
struct TreeRect { int left, top, right, bottom; };
typedef void (__thiscall *TreeClipFn)(void *window, TreeRect clip);
static const TreeFrameFn TreeDrawFrame = (TreeFrameFn)0x44F960;
static const TreeShadeFn TreeDrawShade = (TreeShadeFn)0x409A80;
static const TreeWindowFn TreeWindow = (TreeWindowFn)0x4080B0;        // ldwGameWindow::Get
static const TreeClipFn TreeSetClip = (TreeClipFn)0x408410;           // {left, top, right, bottom}, right/bottom outside

// The name's last name (after its first run of spaces) and its first word's length, or 0 when it is one word.
static const char *TreeLastName(const char *text, int *first) {
    int n = 0;
    while (text[n] && text[n] != ' ') ++n;
    *first = n;
    const char *rest = text + n;
    while (*rest == ' ') ++rest;
    return *rest ? rest : 0;
}

static const char *TreeWhole(const char *text) {
    const char *whole = TextFullName ? TextFullName(text) : 0;
    return whole ? whole : text;
}

// raise: the first line's top above y, or -1 to put the two lines' middle at the one line's; tight: how many pixels
// closer than the font's height the lines are.
static void TreeDrawName(TreeDrawFn draw, void *window, const char *text, int x, int y, unsigned colour, void *font,
                         int raise, int tight) {
    if (!text) { draw(window, text, x, y, colour, font); return; }
    text = TreeWhole(text);
    static char first[VF1_NAME_BOX_BYTES + 32];
    int n = 0;
    const char *rest = TreeLastName(text, &n);
    void *f = font ? font : *(void **)((char *)*(void **)window + 0x5C);   // the window's font, as the draw takes it
    int step = (f ? TreeFontHeight(f, 0) : 0) - tight;
    if (!rest || step <= 0) { draw(window, text, x, y, colour, font); return; }
    if (n > (int)sizeof first - 1) n = (int)sizeof first - 1;
    for (int i = 0; i < n; ++i) first[i] = text[i];
    first[n] = 0;
    int top = y - (raise < 0 ? step / 2 : raise);
    draw(window, first, x, top, colour, font);
    draw(window, rest, x, top + step, colour, font);
}

// The taller plate's slices: the frame picture's rows from `top` up to `bottom`, drawn `down` pixels lower.
struct TreeSlice { int top, bottom, down; };
static const TreeSlice TreeSlices[] = { { 0, 69, 0 }, { 69, 72, 3 }, { 72, 75, 6 }, { 75, 81, 7 } };
static bool gTreeTall;          // the child being drawn has the taller plate
static TreeRect gTreeView;      // the screen's own clip rectangle: the child's draws are held to it

// Holds the drawing to one slice of the frame whose top is y; false when none of it is on the screen.
static bool TreeClipSlice(void *window, const TreeSlice &s, int y) {
    TreeRect r = gTreeView;
    if (r.top < y + s.top) r.top = y + s.top;
    if (r.bottom > y + s.bottom) r.bottom = y + s.bottom;
    if (r.top >= r.bottom) return false;
    TreeSetClip(window, r);
    return true;
}

static void __stdcall TreeChildFrame(const char *name, const TreeRect *view, void *images, int id, int x, int y,
                                     float scale, int alpha) {
    int n;
    gTreeTall = name && TreeLastName(TreeWhole(name), &n) != 0;
    void *window = gTreeTall ? TreeWindow() : 0;
    if (!window) { gTreeTall = false; TreeDrawFrame(images, id, x, y, scale, alpha); return; }
    gTreeView = *view;
    for (int i = 0; i < (int)(sizeof TreeSlices / sizeof TreeSlices[0]); ++i)
        if (TreeClipSlice(window, TreeSlices[i], y))
            TreeDrawFrame(images, id, x, y + TreeSlices[i].down, scale, alpha);
    TreeSetClip(window, gTreeView);
}

// 0x439F16 (ecx: the images; 5 arguments): the scene is in esi (its clip rectangle at +8), the generation's record in
// edi and the child's number at [esp+58h] of the caller, which is [esp+70h] here.
__declspec(naked) static void TreeChildFrameHook() {
    __asm {
        mov eax, [esp + 0x70]
        imul eax, eax, 0xD8
        lea eax, [eax + edi + 0x1B8]
        pop edx                         // the return address: three more arguments go under it
        push ecx
        lea ecx, [esi + 8]
        push ecx
        push eax
        push edx
        jmp TreeChildFrame
    }
}

static void __fastcall TreeChildShade(void *window, void *, void *surface, int x, int y, unsigned colour, float a,
                                      float b) {
    if (!gTreeTall) { TreeDrawShade(window, surface, x, y, colour, a, b); return; }
    for (int i = 0; i < (int)(sizeof TreeSlices / sizeof TreeSlices[0]); ++i)
        if (TreeClipSlice(window, TreeSlices[i], y))
            TreeDrawShade(window, surface, x, y + TreeSlices[i].down, colour, a, b);
    TreeSetClip(window, gTreeView);
}

static void __fastcall TreeParentName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                      void *font) {
    TreeDrawName(TreeDrawLeft, window, text, x, y, colour, font, -1, 4);
}
static void __fastcall TreeChildName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                     void *font) {
    TreeDrawName(TreeDrawCentred, window, text, x, y, colour, font, 4, 5);
}

// For the tests (tests/test_tree_names.py): how many of the five calls were retargeted.
extern "C" __declspec(dllexport) volatile int VF1Fun_TreeNames = 0;

static void InstallTreeNames() {
    static const unsigned char height[] = { 0x56, 0x8B, 0x71, 0x04, 0x85, 0xF6 };   // ldwFont::GetHeight's start
    if (!BytesAre(0x4023F0, height, sizeof height)) return;
    int done = 0;
    done += RetargetCall(TreeParent1Call, 0x409CC0, (void *)&TreeParentName);
    done += RetargetCall(TreeParent2Call, 0x409CC0, (void *)&TreeParentName);
    done += RetargetCall(TreeChildCall, 0x409D20, (void *)&TreeChildName);
    done += RetargetCall(TreeFrameCall, 0x44F960, (void *)&TreeChildFrameHook);
    done += RetargetCall(TreeShadeCall, 0x409A80, (void *)&TreeChildShade);
    VF1Fun_TreeNames = done;
}
