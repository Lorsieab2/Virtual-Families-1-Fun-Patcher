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
// at the same x and a child's are each centred where the name was. The two lines sit where the one line sat, one half
// line above and below it: a child's second line then ends 80 pixels below its frame's top, where the next row's frame
// starts (frames are 74 high, rows 80 apart), so it never runs over the next row's portrait; the first line covers the
// bottom 9 pixels of the child's own portrait. A name with no space is drawn on one line, as before. Every name is
// drawn whole: a short form (a long name with Render Unicode with In-Game Fonts or Use Unicode Font) is its whole name
// (TextFullName), and the text DLL fits only the game's own call sites, so these lines are never cut with "...".
typedef void (__thiscall *TreeDrawFn)(void *window, const char *text, int x, int y, unsigned colour, void *font);
typedef int (__thiscall *TreeHeightFn)(void *font, const char *text);
static const TreeDrawFn TreeDrawLeft = (TreeDrawFn)0x409CC0;
static const TreeDrawFn TreeDrawCentred = (TreeDrawFn)0x409D20;
static const TreeHeightFn TreeFontHeight = (TreeHeightFn)0x4023F0;   // ldwFont::GetHeight(NULL): the line height
static const unsigned TreeParent1Call = 0x439C74, TreeParent2Call = 0x439DB3, TreeChildCall = 0x439F49;

static void TreeDrawName(TreeDrawFn draw, void *window, const char *text, int x, int y, unsigned colour, void *font) {
    if (!text) { draw(window, text, x, y, colour, font); return; }
    if (TextFullName) {
        const char *whole = TextFullName(text);
        if (whole) text = whole;
    }
    static char first[VF1_NAME_BOX_BYTES + 32];
    int n = 0;
    while (text[n] && text[n] != ' ' && n < (int)sizeof first - 1) { first[n] = text[n]; ++n; }
    first[n] = 0;
    const char *rest = text + n;
    while (*rest == ' ') ++rest;
    void *f = font ? font : *(void **)((char *)*(void **)window + 0x5C);   // the window's font, as the draw takes it
    int h = f ? TreeFontHeight(f, 0) : 0;
    if (text[n] != ' ' || !*rest || h <= 0) { draw(window, text, x, y, colour, font); return; }
    int top = y - h / 2;
    draw(window, first, x, top, colour, font);
    draw(window, rest, x, top + h, colour, font);
}

static void __fastcall TreeParentName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                      void *font) {
    TreeDrawName(TreeDrawLeft, window, text, x, y, colour, font);
}
static void __fastcall TreeChildName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                     void *font) {
    TreeDrawName(TreeDrawCentred, window, text, x, y, colour, font);
}

// For the tests (tests/test_tree_names.py): whether the three calls were retargeted.
extern "C" __declspec(dllexport) volatile int VF1Fun_TreeNames = 0;

static void InstallTreeNames() {
    static const unsigned char height[] = { 0x56, 0x8B, 0x71, 0x04, 0x85, 0xF6 };   // ldwFont::GetHeight's start
    if (!BytesAre(0x4023F0, height, sizeof height)) return;
    int done = 0;
    done += RetargetCall(TreeParent1Call, 0x409CC0, (void *)&TreeParentName);
    done += RetargetCall(TreeParent2Call, 0x409CC0, (void *)&TreeParentName);
    done += RetargetCall(TreeChildCall, 0x409D20, (void *)&TreeChildName);
    VF1Fun_TreeNames = done;
}
