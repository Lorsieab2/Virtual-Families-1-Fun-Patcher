// details_names.inc -- included by vf1fun.cpp after clipboard.inc.
//
// SETTING FullNamesOnDetailsScreen (on by default): FULL NAMES ON THE DETAILS SCREEN (the Virtual Villagers Fun
// Patcher's "Full Names on the Details Screen", vv*_details_full_names).
//
// The stock bug (VERIFIED, emulated: tests/test_details_names.py runs the game's own code). The Details screen
// (theVillagerScene) shows the member's name in an editable box made at 0x44A69E for 21 spaces: 105 pixels in
// SegoeUiBold18, centred on x = 128 (76..181), on the green name plate under the mirror (VD_BG_2.jpg, x 34..218).
// The box is filled with the member's name (SetText 0x44BC78 when the screen opens, 0x44BD68 when another member is
// picked). The text box's Draw (0x40D140) deletes bytes from the end of an editable box's OWN text until it fits
// (0x40D2A9..0x40D2C5), and the screen copies the box back into the member when it closes (Done, GetText 0x44BDDE)
// and before another member is picked (GetText 0x44BCE1): GetText(local, 0x13), then FamilyTree::ChangeName and
// strncpy(member + 0x2A44, local, 0x19). So merely opening the screen cut, for good, every name wider than 105
// pixels ("Bartholomew Christopher" became "Bartholomew"; an 18-byte "Mmmmmmmmm Wwwwwwww" became "Mmmmmmm"), and
// every name longer than 18 bytes (Spawn Child and Adopt Outside Child store up to 24). Adoption's box is made for
// 15 "w" (0x435AB4), wider than this one, so the stock game's own adopted names could be cut too; Last Names makes
// names up to 18 bytes.
//
// With Render Unicode with In-Game Fonts or Use Unicode Font installed (vf1text.dll / vf1font.dll) the name was
// already kept whole (names.inc: a box whose text is unchanged gives "" at those two GetText calls); this patch makes
// the box wider there and asks that DLL (VF1Text_DrawWholeName) to draw this box's name whole, never with "...".
//
// The patch:
//   * always: the box is as wide as the name plate allows, 177 pixels centred where it was (40..217). The game's own
//     constructor makes the box; the call at 0x44A69E goes through DetailsMakeBox, which widens the box's rectangle
//     (+8 left, +0x10 right) afterwards. Its typing limit (+0x28, from the 21 spaces) is unchanged.
//   * the whole name is drawn, never shortened with "..." (owner, 2026-12-07: "put the whole name in the details
//     screen. i dont care if it overflows visually"). A name that fits is centred as before; a wider one starts at the
//     box's left edge and runs past its right edge, in the game's own font, and the caret follows its end.
//   * with neither Unicode setting installed, the same three things the text DLL does for this one box:
//     - its Draw never cuts the box's own text: a name wider than the box is drawn by the stock Draw with the box's
//       cut test switched off for that one draw (editable +0x24 cleared, left-justified +0x40 = 0 with no inset
//       +0x44), then those three are put back;
//     - the two fills (0x44BC78, 0x44BD68) note the text the box was given, and its typing limit becomes 18 bytes
//       (what GetText 0x13 keeps), so nothing typed is lost when the screen closes;
//     - the two GetText calls (0x44BCE1, 0x44BDDE) give "" while the box still holds exactly the text it was given:
//       the game then skips both copies (0x44BCE6 / 0x44BDE3: cmp byte [esp+8], 0; je), so the name, the Family
//       Tree's copy and the save stay exactly as they were. A changed name is stored as before.
// Every call site is checked (E8 and its stock target) and the Draw's first 6 bytes before anything is written;
// anything different (another build, a site another patch took) installs nothing of that part.

static const unsigned kDetailsMakeBoxCall = 0x44A69E;            // call 0x40DBC0 (ldwTextControl's constructor)
static const unsigned kDetailsFillCalls[2] = { 0x44BC78, 0x44BD68 };   // call 0x40D700 (ldwTextControl::SetText)
static const unsigned kDetailsKeepCalls[2] = { 0x44BCE1, 0x44BDDE };   // call 0x40D740 (ldwTextControl::GetText)
static const unsigned kTextControlCtor = 0x40DBC0, kTextSetText = 0x40D700, kTextGetText = 0x40D740;
static const unsigned kTextBoxDraw = 0x40D140, kTextBoxDrawOn = 0x40D146;
static const unsigned kTextGetWidth = 0x402320, kGameWindowGet = 0x4080B0, kWindowFont = 0x408400;
static const int kDetailsBoxWidth = 177;   // the name plate (x 34..218) less a margin, centred where the box was
static const int kDetailsTypedBytes = 0x12;   // GetText(local, 0x13) keeps 18 bytes

extern "C" __declspec(dllexport) volatile unsigned VF1Fun_DetailsNames = 0;   // 1 the wider box; 2 + the full names

static unsigned char *gDetailsImpl;                 // the box's ldwTextControlImpl
static char gDetailsGiven[64];                      // the text the box was given by the screen
static int gDetailsGivenOk;

typedef void *(__thiscall *TextCtorFn)(void *ctl, void *scene, int x, int y, const char *text, int justify, void *font,
                                       float scale);
typedef void (__thiscall *TextSetFn)(void *ctl, const char *text);
typedef void (__thiscall *TextGetFn)(void *ctl, char *buffer, int size);
typedef int (__thiscall *TextWidthFn)(void *font, const char *text, float scale);
typedef void *(__cdecl *GameWindowGetFn)();
typedef void *(__thiscall *WindowFontFn)(void *window);

// A `call` at `site` whose target is `stock`: retarget it to `to`.
static bool RedirectCall(unsigned site, unsigned stock, void *to) {
    const unsigned char *p = (const unsigned char *)site;
    if (p[0] != 0xE8) return false;
    unsigned target = site + 5 + *(const int *)(site + 1);
    if (target == (unsigned)to) return true;      // already
    if (target != stock) return false;
    unsigned char patch[5] = { 0xE8 };
    *(int *)(patch + 1) = (int)((unsigned)to - (site + 5));
    return WriteCode(site, patch, 5);
}

// 0x44A69E: the game's own constructor makes the box; then its rectangle is widened about its own centre.
static void *__fastcall DetailsMakeBox(void *ctl, void *, void *scene, int x, int y, const char *text, int justify,
                                       void *font, float scale) {
    void *made = ((TextCtorFn)kTextControlCtor)(ctl, scene, x, y, text, justify, font, scale);
    unsigned char *impl = ctl ? *(unsigned char **)((unsigned char *)ctl + 0x10) : 0;
    if (impl) {
        int left = *(int *)(impl + 8), right = *(int *)(impl + 0x10);
        if (right - left < kDetailsBoxWidth) {
            int wide = (left + right - kDetailsBoxWidth) / 2;
            *(int *)(impl + 8) = wide;
            *(int *)(impl + 0x10) = wide + kDetailsBoxWidth;
        }
        gDetailsImpl = impl;
        if (VF1Fun_DetailsNames != 2 && TextDrawWholeName) TextDrawWholeName(impl);   // a Unicode text DLL draws it
    }
    return made;
}

// ---------------------------------------------------------------- with neither Unicode setting installed
static bool IsDetailsBox(unsigned char *impl) {
    return impl && impl == gDetailsImpl && *(unsigned *)impl == kTextControlVtable;
}

static void __fastcall DetailsFill(void *ctl, void *, const char *text) {
    ((TextSetFn)kTextSetText)(ctl, text);
    unsigned char *impl = *(unsigned char **)((unsigned char *)ctl + 0x10);
    const char *now = impl ? *(const char **)(impl + 0x30) : 0;
    gDetailsGivenOk = 0;
    if (!impl || !now) return;
    gDetailsImpl = impl;
    if (strlen(now) < sizeof gDetailsGiven) {
        strcpy_s(gDetailsGiven, sizeof gDetailsGiven, now);
        gDetailsGivenOk = 1;
    }
    if (*(int *)(impl + 0x28) > kDetailsTypedBytes) *(int *)(impl + 0x28) = kDetailsTypedBytes;   // its buffer stays
}

static void __fastcall DetailsKeep(void *ctl, void *, char *buffer, int size) {
    unsigned char *impl = *(unsigned char **)((unsigned char *)ctl + 0x10);
    const char *now = impl ? *(const char **)(impl + 0x30) : 0;
    if (size > 0 && gDetailsGivenOk && IsDetailsBox(impl) && now && strcmp(now, gDetailsGiven) == 0) {
        memset(buffer, 0, (size_t)size);           // "": the game keeps the stored name
        return;
    }
    ((TextGetFn)kTextGetText)(ctl, buffer, size);
}

__declspec(naked) static void BoxDrawStock() {
    __asm {
        sub esp, 0x34
        push esi
        mov esi, ecx
        push kTextBoxDrawOn
        ret
    }
}

static int DetailsWidth(void *font, const char *text, float scale) {
    return text[0] ? ((TextWidthFn)kTextGetWidth)(font, text, scale) : 0;
}

// The stock Draw's own cut test (0x40D272..0x40D2B5): where it puts text `w` pixels wide, and whether that ends
// inside the box.
static bool DetailsFits(const unsigned char *impl, int w) {
    int left = *(const int *)(impl + 8), right = *(const int *)(impl + 0x10), inset = *(const int *)(impl + 0x44);
    int x;
    switch (*(const int *)(impl + 0x40)) {
    case 0: x = left + inset; break;
    case 1: x = (right - w - left) / 2 + left; break;
    case 2: x = right - inset - w; break;
    default: return true;
    }
    return x + w <= right;
}

// The stock Draw with its cut test off: the whole text from the box's left edge (left-justified, no inset), past its
// right edge when it is wider. The caret, drawn by the same code at the text's end, follows it.
static void DetailsDrawWhole(unsigned char *impl) {
    unsigned char editable = impl[0x24];
    int justify = *(int *)(impl + 0x40), inset = *(int *)(impl + 0x44);
    impl[0x24] = 0;
    *(int *)(impl + 0x40) = 0;
    *(int *)(impl + 0x44) = 0;
    ((void (__thiscall *)(void *))(void *)&BoxDrawStock)(impl);
    impl[0x24] = editable;
    *(int *)(impl + 0x40) = justify;
    *(int *)(impl + 0x44) = inset;
}

static void __fastcall DetailsBoxDraw(unsigned char *impl) {
    char *text = IsDetailsBox(impl) ? *(char **)(impl + 0x30) : 0;
    if (!text || !text[0] || !impl[0x24] || impl[0x2F]) {
        ((void (__thiscall *)(void *))(void *)&BoxDrawStock)(impl);
        return;
    }
    void *font = *(void **)(impl + 0x3C);
    if (!font) {
        void *window = ((GameWindowGetFn)kGameWindowGet)();
        font = window ? ((WindowFontFn)kWindowFont)(window) : 0;
    }
    if (font && DetailsFits(impl, DetailsWidth(font, text, *(float *)(impl + 0x58)))) {
        ((void (__thiscall *)(void *))(void *)&BoxDrawStock)(impl);   // it fits: centred, as before
        return;
    }
    DetailsDrawWhole(impl);                        // never cut: the whole name, from the left edge
}

static void InstallDetailsNames() {
    static const unsigned char drawStock[] = { 0x83, 0xEC, 0x34, 0x56, 0x8B, 0xF1 };   // sub esp,34h; push esi; mov esi,ecx
    if (!RedirectCall(kDetailsMakeBoxCall, kTextControlCtor, (void *)&DetailsMakeBox)) return;
    VF1Fun_DetailsNames = 1;
    if (UnicodeTextOn()) return;                   // the text DLL keeps and fits the whole name itself
    const unsigned char *fill0 = (const unsigned char *)kDetailsFillCalls[0];
    const unsigned char *fill1 = (const unsigned char *)kDetailsFillCalls[1];
    const unsigned char *keep0 = (const unsigned char *)kDetailsKeepCalls[0];
    const unsigned char *keep1 = (const unsigned char *)kDetailsKeepCalls[1];
    bool stock = BytesAre(kTextBoxDraw, drawStock, sizeof drawStock)
        && fill0[0] == 0xE8 && kDetailsFillCalls[0] + 5 + *(const int *)(fill0 + 1) == kTextSetText
        && fill1[0] == 0xE8 && kDetailsFillCalls[1] + 5 + *(const int *)(fill1 + 1) == kTextSetText
        && keep0[0] == 0xE8 && kDetailsKeepCalls[0] + 5 + *(const int *)(keep0 + 1) == kTextGetText
        && keep1[0] == 0xE8 && kDetailsKeepCalls[1] + 5 + *(const int *)(keep1 + 1) == kTextGetText;
    if (!stock) return;                            // another build or patch: only the wider box
    if (!InstallJump(kTextBoxDraw, drawStock, sizeof drawStock, (void *)&DetailsBoxDraw)) return;
    for (int i = 0; i < 2; ++i) {
        RedirectCall(kDetailsFillCalls[i], kTextSetText, (void *)&DetailsFill);
        RedirectCall(kDetailsKeepCalls[i], kTextGetText, (void *)&DetailsKeep);
    }
    VF1Fun_DetailsNames = 2;
}
