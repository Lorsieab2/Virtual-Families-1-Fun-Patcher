// ---------------------------------------------------------------- In-game event popups (ingame_popup.inc)
// The patcher's own Random Events (More Events, Custom Events) show in the GAME'S OWN Random Event popup, the way the
// Virtual Villagers patcher shows its island events in each game's own island-event dialog (VVFP repository:
// native/vvfp_more_island_events/adv_vv345.inc -- a fake event object handed to the game's own dialog, the text through
// a borrowed string id --, native/shared/vvfp_multi_answer.h -- answers past two as real buttons made exactly as the
// dialog makes its own, one column, ids 4 and up, the dialog's virtual table copied with two entries of its own --,
// native/vvfp_scrolling_popups/vvfp_scrolling_popups.c -- the panel capped to the screen, the text scrolled, the
// wheel from an SDL event watch -- and native/shared/one_popup.h -- one popup per event: the answer's outcome replaces
// the text in the same popup, another question brings its answers again, the game's own OK ends the event).
//
// THE GAME'S POPUP (every address read from the stock executable; tests/test_ingame_popup.py pins them):
//   CIslandEventDlg, 0x86C bytes, vtable 0x4B5A70 (13 entries): its constructor 0x41A970 thiscall(dlg; event) ret 4 asks
//   the event (a 0xC-byte object whose vtable the game's 71 events share the shape of):
//     +0x08 the title's string id, +0x0C the text's, +0x10 "two choices", +0x14 "an e-mail" (the e-mail look:
//     dlgemailgrid.png, no portrait), +0x18 / +0x1C the choices' ids, +0x20 the person (a villager record: the
//     portrait), +0x24 a second person, +0x28 the portrait's pose, +0x2C(c) a result's id, +0x40 a name for the text;
//   and with "two choices" it needs the person (else +0x4C stays 0: the game does not show it). It makes OK
//   (+0x868, btn_green.png, id 1) and the two answers (+0x860 / +0x864, ultra_wide_button.png, ids 2 / 3), measures
//   the text with the word wrapper 0x409D70 and sizes the panel to it (the sizer 0x40E140, centered). The
//   presenter (the chooser 0x41B1F0) then runs it modally, 0x401B10 thiscall(dlg; scene, 0) ret 8 -- the game's loop
//   runs only the dialog, so the family waits as for any Random Event -- and destroys it, 0x419CA0. Each frame the
//   dialog's +0x18 (0x40E2F0) draws the panel and jumps to its body draw +0x30 (0x419D70: the portrait, the title from
//   the pointer at +0x54, the text +0x58 at +0x854 / +0x858, +0x85C wide, in the font +0x82C and colour +0x834), then
//   the buttons draw; a click is message 8 with the button's id to the dialog's +0x0C (0x41B0A0); 0x40E3B0 closes it.
//
// HOW THIS DLL USES IT (no byte of the executable changes; nothing is installed until a popup is shown):
//   * the event is this DLL's own object, its vtable this DLL's: the ids it gives are 0 (the game's empty string)
//     except the text's, a string id borrowed for the constructor's measure only (an id the string table has no entry
//     for, pointed at this DLL's entry while the constructor runs and given back at once, as VV's borrowed ids): its
//     text is blank lines worth the room the event needs -- its first page with its buttons, capped to the screen --
//     so the game itself sizes and centres the panel, with its own art;
//   * the dialog gets a copy of its vtable with two entries of this DLL's: the body draw (+0x30: the game's own draws
//     the portrait and the title, then this DLL draws the visible lines of the text with the game's own text draw
//     0x409450, in the dialog's font and colour) and the click handler (+0x0C);
//   * a text taller than its box scrolls: the family tree's own arrow buttons (arrowup.png / arrowdown.png, ids 20 / 21)
//     beside it, and the mouse wheel (an SDL event watch while the popup is up). Nothing is ever cut: every line is
//     reachable. A word wider than the box is broken between characters (the game's wrapper would loop for ever);
//   * keys: 1 to 7 pick an answer while answers show, Enter and Esc press OK while OK shows (the same event watch; taken
//     at the next draw);
//   * up to seven answers, one column, as the game places its two (1.5 button heights apart); answers 3 to 7 are
//     buttons made exactly as the constructor makes its own (ids 4 to 8). A page of more than four answers that leaves
//     the text's box too short is laid out again without the portrait, and if that is not enough, its buttons say A,
//     B, C... and the answers' words follow the text (IgLetter). An answer is only noted in the click; the
//     buttons are taken off and the outcome put in at the next draw (never add or take buttons inside a click, VV's
//     rule). OK ends the event.
//   * every game call made from here first checks the bytes this file relies on (IgReady): anything not stock and
//     no popup is shown -- the caller then lets the game's own event happen, or gives the money back.

struct IgContent;
typedef bool (*IgAnswerFn)(int k, IgContent *next);   // the answer's outcome: false = the event ends at once
typedef bool (*IgPageFn)(int k, IgContent *page);     // the event's page `k` of many answers: false = no more

// The text's room: a result and the next page's text together, each up to CE_MAX_TEXT (20,000) letters of 4 bytes
// (160,002), and the rest for the names put in; a line for every one of those letters.
enum { IG_TEXT_BYTES = 262144, IG_LABEL_BYTES = 512, IG_TITLE_BYTES = 512, IG_MAX_CHOICES = 7, IG_MAX_LINES = 40960,
       IG_MAX_HINTS = 40, IG_DLG_BYTES = 0x900 };
enum { IG_ID_OK = 1, IG_ID_CHOICE = 2, IG_ID_UP = 20, IG_ID_DOWN = 21 };
static_assert(IG_ID_CHOICE + IG_MAX_CHOICES <= IG_ID_UP);   // no two buttons share an id
// An event with a page of more answers than this makes room for them (IgRun); every other event as it always was.
enum { IG_FEW_CHOICES = 4 };
// An answer's label: as many lines as it needs (never cut); its room from the button's sides; the answer button's
// width before the dialog is made (ultra_wide_button.png; the real width is read from the button when laid out).
enum { IG_LABEL_LINES = 32, IG_LABEL_PAD = 12, IG_ANSWER_WIDTH = 405 };
// The text's box is never laid out shorter than this (both scroll arrows, 34 px each, and a little between) or three
// lines, whichever is taller.
enum { IG_MIN_BOX = 76 };
// A title wider than the text's box: wrapped into at most this many lines (60 letters at most: never near it).
enum { IG_TITLE_LINES = 16 };

#include "ingame_wrap.h"

struct IgContent {
    char text[IG_TEXT_BYTES];                     // the game's bytes (the patcher's one text rule), '\n' a new line
    int choices;                                  // 0: OK
    bool okAnswers;                               // with no labelled choices: OK is the page's one answer (0)
    char labels[IG_MAX_CHOICES][IG_LABEL_BYTES];
};

// ---- the game's functions and fields
typedef void *(__thiscall *IgCtorFn)(void *dlg, void *event);
typedef void (__thiscall *IgModalFn)(void *dlg, void *scene, int flag);
typedef void (__thiscall *IgThisFn)(void *self);
typedef void (__thiscall *IgControlFn)(void *dlg, void *control);
typedef int (__thiscall *IgDrawNFn)(void *impl, const char *text, int bytes, int x, int y, int measureOnly,
                                    unsigned colour, void *font);
typedef int (__thiscall *IgHeightFn)(void *font, const char *text);
typedef void *(__cdecl *IgWindowFn)();
typedef int (__thiscall *IgWindowSizeFn)(void *window);
typedef int (__thiscall *IgIntFn)(void *self);
typedef void (__thiscall *IgSetPosFn)(void *self, int x, int y);
typedef void (__thiscall *IgDeleteFn)(void *self, int flags);

static const IgCtorFn IgDialogCtor = (IgCtorFn)0x41A970;
static const IgModalFn IgDialogModal = (IgModalFn)0x401B10;
static const IgThisFn IgDialogDtor = (IgThisFn)0x419CA0;
static const IgThisFn IgDialogBody = (IgThisFn)0x419D70;
static const IgThisFn IgDialogClose = (IgThisFn)0x40E3B0;
static const IgControlFn IgRemoveControl = (IgControlFn)0x40C530;
static const IgDrawNFn IgDrawN = (IgDrawNFn)0x409450;
static const IgHeightFn IgFontHeight = (IgHeightFn)0x4023F0;
static const IgWindowFn IgWindow = (IgWindowFn)0x4080B0;
static const IgWindowSizeFn IgWindowHeight = (IgWindowSizeFn)0x408300;
static void **const IgStringSlots = (void **)0x56E840;    // the string table's entry per id (1..0x675)
static const int IgStringIds = 0x675;
static const unsigned IgDialogVtable = 0x4B5A70;
static const int IgDialogSlots = 13;
static const int IgAnswerImage = 0x22;                    // ultra_wide_button.png: the dialog's own answers
static const int IgArrowUpImage = 0xC7, IgArrowDownImage = 0xC8;   // the family tree's scroll arrows
static unsigned *const IgLabelColour = (unsigned *)0x4EAE5C;        // the dialog's button label colour

// The stock bytes every piece starts with (all of them, or no popup).
struct IgSite { unsigned address; unsigned char bytes[8]; int n; };
static const IgSite IgSites[] = {
    { 0x41A970, { 0x6A, 0xFF, 0x68, 0x29, 0xED, 0x4A, 0x00 }, 7 },   // the constructor
    { 0x401B10, { 0x53, 0x8A, 0x5C, 0x24, 0x0C, 0x56, 0x57 }, 7 },   // the modal run
    { 0x419CA0, { 0x6A, 0xFF, 0x68, 0xD8, 0xEC, 0x4A, 0x00 }, 7 },   // the destructor
    { 0x419D70, { 0x56, 0x57, 0x8B, 0xF1, 0xE8, 0x37, 0xE3 }, 7 },   // the body draw
    { 0x40E3B0, { 0x80, 0x79, 0x40, 0x00, 0x74, 0x05 }, 6 },         // close
    { 0x409450, { 0x83, 0xEC, 0x4C, 0x8B, 0x44, 0x24, 0x68 }, 7 },   // the counted text draw (vf1text may hook it)
    { 0x4023F0, { 0x56, 0x8B, 0x71, 0x04, 0x85, 0xF6 }, 6 },         // the font's height
    { 0x44FDD0, { 0x81, 0xEC, 0x80, 0x00, 0x00, 0x00 }, 6 },         // the formatter the text id goes through
    { 0x41AB71, { 0xC7, 0x86, 0x5C, 0x08, 0x00, 0x00, 0xB0, 0x01 }, 8 },   // the text box: 0x1B0 wide
};

static bool IgSiteBytes(const IgSite &s) {
    if (IsBadReadPtr((const void *)s.address, (UINT_PTR)s.n)) return false;
    return memcmp((const void *)s.address, s.bytes, (size_t)s.n) == 0;
}

// vf1text.dll may have put a jump at the text draw's first bytes (its DrawStringN): that is the text draw too.
static bool IgReady() {
    static int ready = -1;
    if (ready >= 0) return ready == 1;
    bool ok = true;
    for (const IgSite &s : IgSites) {
        if (s.address == 0x409450 && !IgSiteBytes(s) && *(const unsigned char *)s.address == 0xE9) continue;
        if (!IgSiteBytes(s)) ok = false;
    }
    static const unsigned stockVtable[] = { 0x41B080, 0x440750, 0x440750, 0x41B0A0, 0x401C60, 0x401C90, 0x40E2F0,
                                            0x44CDA0, 0x40E220, 0x40E200, 0x40E0C0, 0x419D60, 0x419D70 };
    for (int k = 0; ok && k < IgDialogSlots; ++k)
        if (((const unsigned *)IgDialogVtable)[k] != stockVtable[k]) ok = false;
    ready = ok ? 1 : 0;
    return ok;
}

// ---- the popup's state
struct IgHint { int lines, choices; int labelLines[IG_MAX_CHOICES]; };
static struct {
    bool active;
    void *dlg, *scene;
    bool email;
    int person;
    char title[IG_TITLE_BYTES];
    int titleLines;                          // 1: the game draws the title; more: wrapped, drawn by IgDrawTitle
    int titleStart[IG_TITLE_LINES], titleBytes[IG_TITLE_LINES];
    IgContent shown;                        // the content now (its text drawn by this file)
    IgContent next;                          // the answer's outcome, filled by the client
    IgAnswerFn answer;
    IgHint hints[IG_MAX_HINTS];              // the event's texts (each with its answers) the panel is sized for
    int hintCount;
    int hintLineCap;                         // a hint's lines are counted up to this: past it, the panel is the screen's
    // the layout
    void *impl, *font;
    unsigned colour;
    void *labelFont;                         // the answers' font (the game's buttons') and its line height
    int labelHeight;
    // the answers whose labels take more than one line: drawn by this file over their buttons (IgDialogOver)
    int labelLines[IG_MAX_CHOICES], labelX[IG_MAX_CHOICES], labelY[IG_MAX_CHOICES], labelW[IG_MAX_CHOICES];
    int labelStart[IG_MAX_CHOICES][IG_LABEL_LINES], labelBytes[IG_MAX_CHOICES][IG_LABEL_LINES];
    // their art: as tall as the answer (artH), drawn by IgDialogOver from the image the button gave up (tallGrid)
    int artH[IG_MAX_CHOICES];
    void *tallGrid[IG_MAX_CHOICES];
    int lineHeight, wrapFull, textX, textTop, textWidth, boxHeight;
    int lineStart[IG_MAX_LINES], lineBytes[IG_MAX_LINES], lineCount, firstLine, visibleLines;
    void *extra[IG_MAX_CHOICES];             // answers this file made (3 and on; all of them when the game made none)
    void *arrows[2];
    bool arrowsOn, choicesOn, okOn;
    int pendingAnswer;                       // -1 none
    int pendingScroll;                       // lines (arrows)
    volatile LONG wheel;                     // notches (SDL), up positive
    volatile LONG key;                       // the button id a pressed key stands for (0: none), for the next draw
    bool closeNow;
    int borrowedId;
    int shrink;                              // px the room is cut by: the panel came out past the screen's bottom
    int grow;                                // px more than measured: the first page's text did not fit (IgBuildFit)
    struct { int id, unused; const char *text, *override; } entry;   // the borrowed id's entry (the table's layout)
    char placeholder[2048];
} gIg;

static void *gIgEventVtable[17];
static void *gIgDialogVtable[IgDialogSlots];
static __declspec(align(16)) unsigned char gIgDialog[IG_DLG_BYTES];
static struct { void **vtable; void *a, *b; } gIgEvent;

// ---- text: the game's bytes, wrapped
// A wide text as the game's bytes by the patcher's one text rule (text_rule.inc), '\r' dropped. Returns the bytes.
// The whole string is encoded at once (the rule looks at the mixed bytes as a whole).
static int IgBytes(const wchar_t *w, char *out, int cap) {
    out[0] = 0;
    if (!w || cap < 1) return 0;
    size_t len = wcslen(w);
    unsigned *cps = (unsigned *)malloc((len + 1) * sizeof(unsigned));
    unsigned char *enc = (unsigned char *)malloc(4 * len + 4);
    if (!cps || !enc) { free(cps); free(enc); return 0; }
    int n = 0;
    for (size_t i = 0; w[i]; ++i) {
        unsigned c = w[i];
        if (c >= 0xD800 && c <= 0xDBFF && w[i + 1] >= 0xDC00 && w[i + 1] <= 0xDFFF) {
            c = 0x10000 + ((c - 0xD800) << 10) + (w[i + 1] - 0xDC00);
            ++i;
        } else if (c >= 0xD800 && c <= 0xDFFF) {
            continue;
        }
        if (c == L'\r') continue;
        if (c == L'\t') c = L' ';
        cps[n++] = c;
    }
    int bytes = EncodeStored(cps, n, enc);
    if (bytes > cap - 1) {                   // never in practice (IG_TEXT_BYTES); a cut never splits a character
        bytes = cap - 1;
        while (bytes > 0 && (enc[bytes] & 0xC0) == 0x80) --bytes;
    }
    memcpy(out, enc, (size_t)bytes);
    out[bytes] = 0;
    free(cps);
    free(enc);
    return bytes;
}

static int IgMeasureIn(void *font, const char *s, int n) {
    return n > 0 ? IgDrawN(gIg.impl, s, n, 0, 0, 1, gIg.colour, font) : 0;
}

// Wraps `text` at `width` into gIg's lines (ingame_wrap.h: at spaces; a word wider than the line is broken between
// characters). Returns the line count. `store` false: only counts.
static int IgWrap(const char *text, int width, bool store) {
    return IgWrapText(text, width, &IgMeasureIn, gIg.font, store ? gIg.lineStart : 0, store ? gIg.lineBytes : 0,
                      IG_MAX_LINES);
}

// An answer's label wrapped at the room its button gives (in the buttons' own font): its line count; the lines go to
// answer k's (k < 0: only counted).
static int IgLabelWrap(const char *label, int buttonWidth, int k) {
    int room = buttonWidth - 2 * IG_LABEL_PAD;
    if (!label[0]) return 1;
    return IgWrapText(label, room, &IgMeasureIn, gIg.labelFont, k >= 0 ? gIg.labelStart[k] : 0,
                      k >= 0 ? gIg.labelBytes[k] : 0, IG_LABEL_LINES);
}

// ---- the event object the dialog asks
static int __fastcall IgEvZero(void *, void *) { return 0; }
static int __fastcall IgEvZeroArg(void *, void *, int) { return 0; }
static void __fastcall IgEvNothing(void *, void *) {}
static void __fastcall IgEvNothingArg(void *, void *, int) {}
static void *__fastcall IgEvDelete(void *self, void *, int) { return self; }   // this DLL's object: never freed
static bool __fastcall IgEvFalse(void *, void *) { return false; }
static bool __fastcall IgEvEmail(void *, void *) { return gIg.email; }
static void *__fastcall IgEvPerson(void *, void *) { return gIg.person >= 0 ? (void *)Villager(gIg.person) : 0; }
// "two choices" only with a person (the game needs one for its answers): without one the game makes OK alone and
// this file makes every answer itself.
static bool __fastcall IgEvChoices(void *, void *) { return gIg.person >= 0; }

// The height a wrapped title adds under the game's one title line (0: the game's own title).
static int IgTitleExtra() { return gIg.titleLines > 1 ? (gIg.titleLines - 1) * gIg.lineHeight : 0; }

// The room a hint takes below its text (ingame_wrap.h IgAnswersRoom: each answer as tall as its label needs).
static int IgHintBottom(const IgHint &hint, int bh, int okh) {
    int slots[IG_MAX_CHOICES];
    for (int k = 0; k < hint.choices && k < IG_MAX_CHOICES; ++k)
        slots[k] = IgAnswerSlot(hint.labelLines[k], gIg.labelHeight, bh);
    return IgAnswersRoom(slots, hint.choices, bh, okh);
}

// +0x0C, asked by the constructor after it made its buttons and put the text's top at +0x858: the borrowed id, whose
// text is blank lines worth the panel the event needs (its first page with its answers, IgRun), capped to the screen.
static int __fastcall IgEvTextId(void *, void *) {
    unsigned char *d = (unsigned char *)gIg.dlg;
    void *answerButton = *(void **)(d + 0x860), *ok = *(void **)(d + 0x868);
    int bh = answerButton ? ((IgIntFn)(*(void ***)answerButton)[4])(answerButton) : 37;
    int okh = ok ? ((IgIntFn)(*(void ***)ok)[4])(ok) : 36;
    int top = *(int *)(d + 0x858);           // relative to the panel here (the constructor centers it after)
    if (top < 2 * gIg.lineHeight + 0x10) top = 2 * gIg.lineHeight + 0x10;   // no person: below the title (IgRun)
    int screen = IgWindowHeight(IgWindow());
    int need = 0;
    for (int k = 0; k < gIg.hintCount; ++k) {
        // a wrapped title's lines push everything under it down: the panel is that much taller (still capped)
        int h = top + IgTitleExtra() + gIg.hints[k].lines * gIg.lineHeight + IgHintBottom(gIg.hints[k], bh, okh);
        if (h > need) need = h;
    }
    need += gIg.grow;
    int cap = screen - 24;
    if (need > cap) need = cap;
    need -= gIg.shrink;                      // the second build (IgRun): the game measures its lines a little taller
    // the constructor adds 4 button heights to the text it measures (two answers), or 2 OK heights and 0x14 (OK alone)
    int room = need - top - (gIg.person >= 0 ? 4 * bh : 2 * okh + 0x14);
    int lines = room > 0 && gIg.lineHeight > 0 ? room / gIg.lineHeight : 0;
    int n = 0;
    for (int k = 0; k < lines && n + 3 < (int)sizeof gIg.placeholder; ++k) {
        if (k) gIg.placeholder[n++] = '\n';
        gIg.placeholder[n++] = '.';
    }
    gIg.placeholder[n] = 0;
    return gIg.borrowedId;
}

static void IgBuildEventVtable() {
    void **v = gIgEventVtable;
    v[0] = (void *)&IgEvDelete;          // the deleting destructor
    v[1] = (void *)&IgEvFalse;           // CanFire: never drawn by the game's chooser (it is in no list)
    v[2] = (void *)&IgEvZero;            // the title's id: the game's empty string (this file puts the title)
    v[3] = (void *)&IgEvTextId;          // the text's id: the borrowed one (the panel's size)
    v[4] = (void *)&IgEvChoices;           // "two choices": the answers' layout (the person is needed)
    v[5] = (void *)&IgEvEmail;           // the e-mail look
    v[6] = (void *)&IgEvZero;            // the answers' ids
    v[7] = (void *)&IgEvZero;
    v[8] = (void *)&IgEvPerson;          // the portrait
    v[9] = (void *)&IgEvZero;            // no second person
    v[10] = (void *)&IgEvZero;           // the pose
    v[11] = (void *)&IgEvZeroArg;        // a result's id (ret 4)
    v[12] = (void *)&IgEvNothingArg;     // the game's own answer / OK steps: never called (this file's click handler)
    v[13] = (void *)&IgEvNothing;
    v[14] = (void *)&IgEvNothingArg;
    v[15] = (void *)&IgEvZero;
    v[16] = (void *)&IgEvZero;           // +0x40: no extra name
}

// ---- buttons
static int IgButtonHeight(void *b) { return b ? ((IgIntFn)(*(void ***)b)[4])(b) : 0; }
static int IgButtonWidth(void *b) { return b ? ((IgIntFn)(*(void ***)b)[3])(b) : 0; }
static void IgButtonPos(void *b, int x, int y) { if (b) ((IgSetPosFn)(*(void ***)b)[1])(b, x, y); }

static void *IgMakeButton(int id, int image) {
    void *b = GameNew(0x14);
    if (!b) return 0;
    ldwPoint origin = { 0, 0 };
    ButtonCtor(b, id, GetImageGrid(GraphicsGet(), image), origin, gIg.dlg, false);
    return b;
}

static void IgDeleteButton(void *&b) {
    if (!b) return;
    IgRemoveControl(gIg.dlg, b);
    ((IgDeleteFn)(*(void ***)b)[0])(b, 1);
    b = 0;
}

static void *IgAnswerButton(int k) {
    unsigned char *d = (unsigned char *)gIg.dlg;
    if (k == 0 && *(void **)(d + 0x860)) return *(void **)(d + 0x860);
    if (k == 1 && *(void **)(d + 0x864)) return *(void **)(d + 0x864);
    return k < IG_MAX_CHOICES ? gIg.extra[k] : 0;
}

static int IgPanelWidth() { return *(int *)((unsigned char *)gIg.dlg + 0x1C) - *(int *)((unsigned char *)gIg.dlg + 0x14); }
static int IgPanelHeight() { return *(int *)((unsigned char *)gIg.dlg + 0x20) - *(int *)((unsigned char *)gIg.dlg + 0x18); }
static int IgPanelTop() { return *(int *)((unsigned char *)gIg.dlg + 0x18); }
static int IgPanelLeft() { return *(int *)((unsigned char *)gIg.dlg + 0x14); }

// ---- a wrapped answer's art ("Text must fit": every line of an answer sits inside the game's own button image)
// A button (0x4019F0) keeps its look in its object at +0x10: the box +0x10..+0x1C (left, top, right, bottom, from the
// panel; the click and hover test 0x401710 reads it, the image's pixels untested: the dialog's buttons are made
// without that), the state +0x30 (0 up, 1 over, 2 down: the image's frame, 0x401510), the image grid +0x3C. With no
// grid the button draws no image (0x4011D0) and measures its box (0x401440, 0x401480). A wrapped answer's button is
// made the whole answer tall and gives its grid to IgDialogOver, which draws the image that tall (IgArtSlices).
typedef void (__thiscall *IgCellRectFn)(void *grid, int frame, int *rect);
static const IgCellRectFn IgCellRect = (IgCellRectFn)0x40B120;            // a frame's rectangle in the grid's image
struct IgSdlRect { int x, y, w, h; };
typedef int (__cdecl *IgBlitFn)(void *src, const IgSdlRect *srcRect, void *dst, IgSdlRect *dstRect);

static unsigned char *IgButtonLook(void *b) { return b ? *(unsigned char **)((unsigned char *)b + 0x10) : 0; }

// Gives every wrapped answer's button its image back: before it is moved (0x401060 sizes a button with no image by
// its text), measured, taken off or deleted.
static void IgArtRestore() {
    for (int k = 0; k < IG_MAX_CHOICES; ++k) {
        if (!gIg.tallGrid[k]) continue;
        unsigned char *look = IgButtonLook(IgAnswerButton(k));
        if (look && !*(void **)(look + 0x3C)) *(void **)(look + 0x3C) = gIg.tallGrid[k];
        gIg.tallGrid[k] = 0;
    }
}

// Answer k's button image, gIg.artH[k] tall at (x, y) on the screen, in the button's frame now (up, over or down):
// its rounded top, its middle row repeated, its rounded bottom, with the game's own blit (SDL_UpperBlit, as 0x4045C0)
// onto the screen the game draws to (the draw object's +0x30). Through the game's own import slot, read at each call
// (as 0x4045C0 calls it), so HD Graphics, which follows the game's blits there, draws this art too.
static void IgDrawTallArt(int k, int x, int y) {
    void *grid = gIg.tallGrid[k];
    unsigned char *look = IgButtonLook(IgAnswerButton(k));
    if (!grid || !look || !gIg.impl) return;
    IgBlitFn blit = *(IgBlitFn const *)0x4B2244u;   // the game's SDL_UpperBlit import
    void *image = *(void **)((unsigned char *)grid + 4);
    void *src = image ? *(void **)image : 0;                                  // 0x40B6C0
    void *dst = *(void **)((unsigned char *)gIg.impl + 0x30);
    if (!blit || !src || !dst) return;
    int frame = *(int *)(look + 0x30);
    if (frame < 0 || frame > 2) frame = 0;
    int cell[4] = { 0, 0, 0, 0 };
    IgCellRect(grid, frame, cell);
    int cw = cell[2] - cell[0], ch = cell[3] - cell[1];
    if (cw <= 0 || ch <= 0) return;
    int top = 0, mid = 0, bottom = 0;
    IgArtSlices(ch, gIg.artH[k], &top, &mid, &bottom);
    IgSdlRect s = { cell[0], cell[1], cw, top }, d = { x, y, cw, top };
    blit(src, &s, dst, &d);
    for (int i = 0; i < mid; ++i) {
        IgSdlRect ms = { cell[0], cell[1] + top, cw, 1 }, md = { x, y + top + i, cw, 1 };
        blit(src, &ms, dst, &md);
    }
    if (bottom > 0) {
        IgSdlRect bs = { cell[0], cell[1] + top + 1, cw, bottom }, bd = { x, y + top + mid, cw, bottom };
        blit(src, &bs, dst, &bd);
    }
}

// Takes every answer and OK off the panel (never inside a click: called from the draw and after the constructor).
static void IgTakeButtonsOff() {
    IgArtRestore();
    for (int k = 0; k < IG_MAX_CHOICES; ++k) {
        void *b = IgAnswerButton(k);
        if (b) IgRemoveControl(gIg.dlg, b);
    }
    void *ok = *(void **)((unsigned char *)gIg.dlg + 0x868);
    if (ok) IgRemoveControl(gIg.dlg, ok);
    gIg.choicesOn = gIg.okOn = false;
}

// The least the text's box is laid out with: three lines, or both arrows.
static int IgMinBox() { return 3 * gIg.lineHeight > IG_MIN_BOX ? 3 * gIg.lineHeight : IG_MIN_BOX; }

// The answers' words moved into the text, "A: words" a line each, and the buttons A, B, C...: what a page of many
// answers with long words does when even close together they leave the text no box. False: no room in the text.
static bool IgLetter(IgContent &c) {
    size_t used = strlen(c.text), need = 2;
    for (int k = 0; k < c.choices; ++k) need += strlen(c.labels[k]) + 4;
    if (used + need + 1 > IG_TEXT_BYTES) return false;
    char *o = c.text + used;
    if (used) *o++ = '\n';                   // an empty line between the event's words and the answers'
    for (int k = 0; k < c.choices; ++k) {
        if (o != c.text) *o++ = '\n';
        *o++ = (char)('A' + k); *o++ = ':'; *o++ = ' ';
        size_t n = strlen(c.labels[k]);
        memcpy(o, c.labels[k], n);
        o += n;
        c.labels[k][0] = (char)('A' + k);
        c.labels[k][1] = 0;
    }
    *o = 0;
    return true;
}

// Lays out gIg.shown: the text's box under the title, its lines, the arrows when it scrolls, and its answers (or OK)
// as the constructor places them (half a button apart, a button below the last), right under the text (IgLift): a
// text shorter than its box never leaves the answers far below it (the owner, 2026-12-08: "fix the giant white space").
static void IgLayout() {
    IgArtRestore();                          // every button its own image and size before any is measured or moved
    unsigned char *d = (unsigned char *)gIg.dlg;
    void *ok = *(void **)(d + 0x868);
    int n = gIg.shown.choices;
    int w = IgPanelWidth(), h = IgPanelHeight();
    int bh = IgButtonHeight(IgAnswerButton(0));
    int okh = IgButtonHeight(ok);
    if (bh <= 0) bh = 37;
    void *font = *(void **)StringsGet();
    unsigned colour = *IgLabelColour;
    int slots[IG_MAX_CHOICES], tops[IG_MAX_CHOICES];
    void *buttons[IG_MAX_CHOICES];
    for (int k = 0; k < IG_MAX_CHOICES; ++k) gIg.labelLines[k] = 0;
    // the answers' spacing: the game's (half a button) unless the panel, capped to the screen, would leave the text's
    // box too short to read and scroll (live #163: four answers, one of two lines, under a tall portrait left one
    // line, the arrows on each other); then the answers come closer, never under 4 px apart
    int gap = bh / 2;
    int room = IgAnswersRoom(slots, 0, bh, okh);
    if (n > 0) {
        for (int k = 0; k < n; ++k) {
            void *b = IgAnswerButton(k);
            if (!b) b = gIg.extra[k] = IgMakeButton(IG_ID_CHOICE + k, IgAnswerImage);
            buttons[k] = b;
            int bw = b ? IgButtonWidth(b) : IG_ANSWER_WIDTH;
            int lines = IgLabelWrap(gIg.shown.labels[k], bw > 0 ? bw : IG_ANSWER_WIDTH, k);
            slots[k] = IgAnswerSlot(lines, gIg.labelHeight, bh);
            if (lines > 1) gIg.labelLines[k] = lines;   // drawn over the button by IgDialogOver, every line
        }
        room = IgAnswersRoom(slots, n, bh, okh);
        int minBox = IgMinBox();
        if (n > IG_FEW_CHOICES && IgPanelTop() + h - IgAnswersRoomGap(slots, n, bh, okh, 4) - gIg.textTop < minBox
            && IgLetter(gIg.shown)) {
            for (int k = 0; k < n; ++k) {             // one line each now
                IgLabelWrap(gIg.shown.labels[k], IG_ANSWER_WIDTH, k);
                gIg.labelLines[k] = 0;
                slots[k] = bh;
            }
            room = IgAnswersRoom(slots, n, bh, okh);
        }
        int box = IgPanelTop() + h - room - gIg.textTop;
        if (box < minBox) {
            gap = bh / 2 - (minBox - box + n - 1) / n;
            if (gap < 4) gap = 4;
            room = IgAnswersRoomGap(slots, n, bh, okh, gap);
        }
    }
    // the text's box: from its top to the room the buttons keep
    int boxBottom = IgPanelTop() + h - room;
    gIg.boxHeight = boxBottom - gIg.textTop;
    if (gIg.boxHeight < gIg.lineHeight) gIg.boxHeight = gIg.lineHeight;
    gIg.visibleLines = gIg.lineHeight > 0 ? gIg.boxHeight / gIg.lineHeight : 1;
    if (gIg.visibleLines < 1) gIg.visibleLines = 1;
    gIg.textWidth = gIg.wrapFull;
    gIg.lineCount = IgWrap(gIg.shown.text, gIg.textWidth, true);
    bool scrolls = gIg.lineCount > gIg.visibleLines;
    if (scrolls) {
        if (!gIg.arrows[0]) gIg.arrows[0] = IgMakeButton(IG_ID_UP, IgArrowUpImage);
        if (!gIg.arrows[1]) gIg.arrows[1] = IgMakeButton(IG_ID_DOWN, IgArrowDownImage);
        int aw = IgButtonWidth(gIg.arrows[0]), ah = IgButtonHeight(gIg.arrows[0]);
        if (aw <= 0) aw = 47;
        gIg.textWidth = gIg.wrapFull - aw - 6;                // the arrows take the box's right side
        gIg.lineCount = IgWrap(gIg.shown.text, gIg.textWidth, true);
        int x = gIg.textX - IgPanelLeft() + gIg.wrapFull - aw;
        IgButtonPos(gIg.arrows[0], x, gIg.textTop - IgPanelTop());
        int downY = boxBottom - IgPanelTop() - (ah > 0 ? ah : 34);
        int upBottom = gIg.textTop - IgPanelTop() + (ah > 0 ? ah : 34);
        IgButtonPos(gIg.arrows[1], x, downY > upBottom ? downY : upBottom);   // never on the up arrow
        if (!gIg.arrowsOn) {
            if (gIg.arrows[0]) AddControl(gIg.dlg, gIg.arrows[0]);
            if (gIg.arrows[1]) AddControl(gIg.dlg, gIg.arrows[1]);
            gIg.arrowsOn = true;
        }
    } else if (gIg.arrowsOn) {
        if (gIg.arrows[0]) IgRemoveControl(gIg.dlg, gIg.arrows[0]);
        if (gIg.arrows[1]) IgRemoveControl(gIg.dlg, gIg.arrows[1]);
        gIg.arrowsOn = false;
    }
    gIg.firstLine = 0;
    // the answers (or OK) right under a text that does not fill its box: laid out as for a panel that much shorter
    h -= IgLift(scrolls, gIg.boxHeight, gIg.lineCount, gIg.lineHeight);
    if (n > 0) {
        IgAnswerTopsGap(slots, n, bh, h, tops, gap);
        for (int k = 0; k < n; ++k) {
            void *b = buttons[k];
            if (!b) continue;
            // a one-line label is the button's own (the game draws it); a longer one is drawn over the button
            ButtonSetText(b, gIg.labelLines[k] ? "" : gIg.shown.labels[k], colour, colour, colour, font);
            int y = tops[k] + (slots[k] - bh) / 2;            // two one-line answers: the constructor's -3.5 and -2
            int x = (w - IgButtonWidth(b)) / 2;
            gIg.labelW[k] = IgButtonWidth(b);
            gIg.artH[k] = bh;
            if (gIg.labelLines[k]) {
                // a wrapped answer: its button is the whole answer (every line clicks and lights it), its image drawn
                // that tall by IgDialogOver ("Text must fit": no line outside the button's art)
                y = tops[k];
                IgButtonPos(b, x, y);
                unsigned char *look = IgButtonLook(b);
                if (look && *(void **)(look + 0x3C)) {
                    *(int *)(look + 0x1C) = *(int *)(look + 0x14) + slots[k];
                    gIg.tallGrid[k] = *(void **)(look + 0x3C);
                    *(void **)(look + 0x3C) = 0;
                    gIg.artH[k] = slots[k];
                }
            } else {
                IgButtonPos(b, x, y);
            }
            gIg.labelX[k] = x;
            gIg.labelY[k] = y;
            AddControl(gIg.dlg, b);
        }
        gIg.choicesOn = true;
    } else if (ok) {
        IgButtonPos(ok, (w - IgButtonWidth(ok)) / 2, h - okh - 0x14);
        AddControl(gIg.dlg, ok);
        gIg.okOn = true;
    }
}

static int IgLastFirstLine() {
    int last = gIg.lineCount - gIg.visibleLines;
    return last > 0 ? last : 0;
}

// ---- the dialog's two entries
static bool __fastcall IgDialogMessage(void *dlg, void *, int message, int param) {
    if (dlg != gIg.dlg || message != MessageButtonClicked) return false;
    if (param == IG_ID_OK && gIg.okOn) {
        if (gIg.shown.okAnswers) {
            if (gIg.pendingAnswer < 0) gIg.pendingAnswer = 0;   // the page goes on at the next draw
        } else {
            IgDialogClose(dlg);
        }
        return true;
    }
    if (param >= IG_ID_CHOICE && param < IG_ID_CHOICE + gIg.shown.choices && gIg.choicesOn && gIg.pendingAnswer < 0) {
        gIg.pendingAnswer = param - IG_ID_CHOICE;    // taken at the next draw (no button is added or taken here)
        return true;
    }
    if (param == IG_ID_UP) { gIg.pendingScroll -= 3; return true; }
    if (param == IG_ID_DOWN) { gIg.pendingScroll += 3; return true; }
    return false;
}

// A wrapped title's lines (IgRun gave the game an empty one), with the game's own text draw in the dialog's font and
// colour, where the game draws its one line (+0x850), a line height apart: centered on +0x84C as the game centers it,
// or at the text's left (+0x854) for an e-mail, as the game puts an e-mail's.
static void IgDrawTitle() {
    if (gIg.titleLines <= 1) return;
    unsigned char *d = (unsigned char *)gIg.dlg;
    for (int i = 0; i < gIg.titleLines && i < IG_TITLE_LINES; ++i) {
        const char *s = gIg.title + gIg.titleStart[i];
        int n = gIg.titleBytes[i];
        if (n <= 0) continue;
        int w = IgMeasureIn(gIg.font, s, n);
        int x = IgTitleLineX(gIg.email, *(int *)(d + 0x854), *(int *)(d + 0x84C), w);
        IgDrawN(gIg.impl, s, n, x, *(int *)(d + 0x850) + i * gIg.lineHeight, 0, gIg.colour, gIg.font);
    }
}

static void __fastcall IgDialogDraw(void *dlg, void *) {
    if (dlg != gIg.dlg) { IgDialogBody(dlg); return; }
    int key = (int)InterlockedExchange(&gIg.key, 0);
    if (key) IgDialogMessage(dlg, 0, MessageButtonClicked, key);   // as a click on that button, if it shows now
    if (gIg.pendingAnswer >= 0) {
        int k = gIg.pendingAnswer;
        IgTakeButtonsOff();
        gIg.next.text[0] = 0;
        gIg.next.choices = 0;
        gIg.next.okAnswers = false;
        bool goes = gIg.answer && gIg.answer(k, &gIg.next);
        gIg.pendingAnswer = -1;
        if (!goes) {
            gIg.closeNow = true;
        } else {
            memcpy(&gIg.shown, &gIg.next, sizeof gIg.shown);
            IgLayout();
        }
    }
    if (gIg.closeNow) {
        gIg.closeNow = false;
        IgDialogClose(dlg);
    }
    int wheel = (int)InterlockedExchange(&gIg.wheel, 0);
    int scroll = gIg.pendingScroll - 3 * wheel;
    gIg.pendingScroll = 0;
    if (scroll) {
        gIg.firstLine += scroll;
        if (gIg.firstLine > IgLastFirstLine()) gIg.firstLine = IgLastFirstLine();
        if (gIg.firstLine < 0) gIg.firstLine = 0;
    }
    IgDialogBody(dlg);                       // the game's own: the portrait and the title (its text field is empty)
    IgDrawTitle();                           // a title too wide for one line: its lines
    for (int i = 0; i < gIg.visibleLines && gIg.firstLine + i < gIg.lineCount; ++i) {
        int line = gIg.firstLine + i;
        if (gIg.lineBytes[line] <= 0) continue;
        IgDrawN(gIg.impl, gIg.shown.text + gIg.lineStart[line], gIg.lineBytes[line], gIg.textX,
                gIg.textTop + i * gIg.lineHeight, 0, gIg.colour, gIg.font);
    }
}

// The dialog's +0x1C (the game's own does nothing: 0x44CDA0 ret), which the game's window draw 0x40C760 calls after
// the dialog's controls are drawn (+0x18 the panel and body, then each control, then +0x1C): each answer whose label
// takes more than one line, its button's image as tall as the answer (IgDrawTallArt) and every line centered on it.
static void __fastcall IgDialogOver(void *dlg, void *) {
    if (dlg != gIg.dlg || !gIg.choicesOn) return;
    unsigned colour = *IgLabelColour;
    for (int k = 0; k < gIg.shown.choices && k < IG_MAX_CHOICES; ++k) {
        int lines = gIg.labelLines[k];
        if (lines < 2) continue;
        IgDrawTallArt(k, IgPanelLeft() + gIg.labelX[k], IgPanelTop() + gIg.labelY[k]);
        int y = IgPanelTop() + gIg.labelY[k] + (gIg.artH[k] - lines * gIg.labelHeight) / 2;
        for (int i = 0; i < lines; ++i) {
            const char *s = gIg.shown.labels[k] + gIg.labelStart[k][i];
            int n = gIg.labelBytes[k][i];
            if (n <= 0) continue;
            int x = IgPanelLeft() + gIg.labelX[k] + (gIg.labelW[k] - IgMeasureIn(gIg.labelFont, s, n)) / 2;
            IgDrawN(gIg.impl, s, n, x, y + i * gIg.labelHeight, 0, colour, gIg.labelFont);
        }
    }
}

// ---- the mouse wheel and the keys (SDL2's event watch while a popup is up: the game reads neither in a dialog)

// The button a pressed key stands for, by its place on the keyboard (SDL scan codes, the number pad's too): 1 to 7 the
// answers, Enter and Esc OK; 0 any other key.
static int IgKeyButton(int scan) {
    if (scan >= 30 && scan < 30 + IG_MAX_CHOICES) return IG_ID_CHOICE + scan - 30;
    if (scan >= 89 && scan < 89 + IG_MAX_CHOICES) return IG_ID_CHOICE + scan - 89;
    return scan == 40 || scan == 88 || scan == 41 ? IG_ID_OK : 0;
}

typedef int (__cdecl *IgWatchFn)(void *userdata, void *event);
typedef void (__cdecl *IgAddWatchFn)(IgWatchFn filter, void *userdata);
static int __cdecl IgWheelWatch(void *, void *event) {
    const unsigned char *e = (const unsigned char *)event;
    if (gIg.active && e && *(const unsigned *)e == 0x403u)   // SDL_MOUSEWHEEL; y at +20
        InterlockedExchangeAdd(&gIg.wheel, *(const int *)(e + 20));
    if (gIg.active && e && *(const unsigned *)e == 0x300u && !e[13]) {   // SDL_KEYDOWN, not a held key's repeat (+13)
        int button = IgKeyButton(*(const int *)(e + 16));
        if (button) InterlockedExchange(&gIg.key, button);
    }
    return 1;
}

static void IgWheel(bool on) {
    HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
    if (!sdl) return;
    IgAddWatchFn fn = (IgAddWatchFn)GetProcAddress(sdl, on ? "SDL_AddEventWatch" : "SDL_DelEventWatch");
    if (fn) fn(&IgWheelWatch, 0);
}

// ---- running it
static bool IgMeasureReady() {
    void *window = IgWindow();
    if (!window) return false;
    gIg.impl = *(void **)window;
    gIg.font = *(void **)StringsGet();
    gIg.lineHeight = IgFontHeight(gIg.font, 0);
    if (gIg.lineHeight <= 0) gIg.lineHeight = 16;
    gIg.labelFont = gIg.font;                // the game's buttons label in the strings' font (IgLayout's ButtonSetText)
    gIg.labelHeight = gIg.lineHeight;
    gIg.wrapFull = 0x1B0;                    // the constructor's box (checked: IgSites)
    // A hint taller than the screen gives the panel the screen's height (IgEvTextId caps it there), however much
    // taller it is: its lines are counted only up to twice the screen's (a 20,000-letter page is never measured to its
    // end, 40 times, before its popup shows: the owner's "the games freeze or get slow", 2026-12-05).
    int screen = IgWindowHeight(window);
    gIg.hintLineCap = screen > 0 ? 2 * (screen / gIg.lineHeight) + 2 : IG_MAX_LINES;
    if (gIg.hintLineCap > IG_MAX_LINES) gIg.hintLineCap = IG_MAX_LINES;
    return gIg.impl && gIg.font;
}

// Content the panel is sized for; `most` caps its text's lines (0: only as the screen does).
static void IgHintAdd(const IgContent &c, int most = 0) {
    if (gIg.hintCount >= IG_MAX_HINTS) return;
    IgHint &hint = gIg.hints[gIg.hintCount];
    hint.lines = IgWrapText(c.text, gIg.wrapFull, &IgMeasureIn, gIg.font, 0, 0,
                            most > 0 ? most : gIg.hintLineCap > 0 ? gIg.hintLineCap : IG_MAX_LINES);
    if (most > 0 && hint.lines > most) hint.lines = most;
    hint.choices = c.choices < IG_MAX_CHOICES ? c.choices : IG_MAX_CHOICES;
    for (int k = 0; k < hint.choices; ++k) hint.labelLines[k] = IgLabelWrap(c.labels[k], IG_ANSWER_WIDTH, -1);
    ++gIg.hintCount;
}

// An id the string table has no entry for (borrowed for the constructor's measure only), or 0.
static int IgFreeStringId() {
    for (int id = IgStringIds; id >= 1; --id)
        if (!IgStringSlots[id]) return id;
    return 0;
}

static bool IgConstruct() {
    bool built = false;
    __try {
        IgDialogCtor(gIg.dlg, &gIgEvent);
        built = true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        built = false;
    }
    IgStringSlots[gIg.borrowedId] = 0;       // given back at once
    return built;
}

static void IgModal() {
    __try {
        IgDialogModal(gIg.dlg, gIg.scene, 0);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

// True when IgRun can show a popup now (checked before an event is counted or charged).
static bool IgCanShow(void *scene, int person) {
    return !gIg.active && scene && IgReady() && (person < 0 || VillagerPresent(person)) && IgFreeStringId() != 0;
}

// The dialog built in gIgDialog, its panel on the screen. False: the game did not make it.
static bool IgBuild() {
    bool shown = false;
    gIg.shrink = 0;
    // The panel grows in steps (its art's rows). An e-mail's, or one without a portrait, may need more than one cut
    // to lose a row: its top went past the screen's.
    const int builds = gIg.email || gIg.person < 0 ? 4 : 2;
    for (int build = 0; build < builds; ++build) {
        memset(gIgDialog, 0, sizeof gIgDialog);
        IgStringSlots[gIg.borrowedId] = &gIg.entry;
        shown = IgConstruct() && gIgDialog[0x4C] == 1;
        // live #163: the game measures the room's blank lines a little taller than this file's line height, so a
        // panel sized to the screen came out past its bottom (its art is made at that size). Built once more with
        // the room cut by what went past, the panel then fits; the text scrolls, nothing is cut.
        int over = shown ? *(int *)(gIgDialog + 0x20) - (IgWindowHeight(IgWindow()) - 4) : 0;
        if (build + 1 >= builds || over <= 0) break;
        __try {
            IgDialogDtor(gIgDialog);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
        gIg.shrink += over;
    }
    return shown;
}

// The built dialog's title, text box and font taken over.
static void IgTakeOver() {
    unsigned char *d = gIgDialog;
    // the title the game draws (a pointer: never copied); a wrapped one is drawn by IgDrawTitle, the game's empty
    *(const char **)(d + 0x54) = gIg.titleLines > 1 ? "" : gIg.title;
    d[0x58] = 0;                                      // the game's text field stays empty: this file draws it
    if (*(void **)(d + 0x838)) *(int *)(d + 0x848) += IgTitleExtra();   // the portrait under a wrapped title
    gIg.colour = *(unsigned *)(d + 0x834);
    gIg.font = *(void **)(d + 0x82C);
    gIg.textX = *(int *)(d + 0x854);
    // the game's own text top (below the portrait's row), moved down by a wrapped title's lines; without a person
    // the game puts it on the title's line (tests/test_ingame_popup.py runs the constructor), so it is never above
    // two lines below the title's last line
    gIg.textTop = *(int *)(d + 0x858) + IgTitleExtra();
    int least = *(int *)(d + 0x850) + (gIg.titleLines + 1) * gIg.lineHeight;
    if (gIg.textTop < least) gIg.textTop = least;
    // and should it still reach past the screen's bottom, the answers, OK and the text's box are laid out in what
    // the screen shows (the text scrolls; nothing is cut)
    int screenBottom = IgWindowHeight(IgWindow()) - 4;
    if (screenBottom > IgPanelTop() + 0x100 && *(int *)(d + 0x20) > screenBottom) *(int *)(d + 0x20) = screenBottom;
}

// Every page's answers leave its text a box under this dialog's title and portrait: many answers the least one, a few
// at least one line (less, and the answers sat on the text; anything more is laid out as it always was).
static bool IgAnswersFit() {
    int bh = IgButtonHeight(IgAnswerButton(0)), okh = IgButtonHeight(*(void **)(gIgDialog + 0x868));
    if (bh <= 0) bh = 37;
    for (int h = 0; h < gIg.hintCount; ++h) {
        const IgHint &hint = gIg.hints[h];
        if (hint.choices < 1) continue;
        int slots[IG_MAX_CHOICES];
        for (int k = 0; k < hint.choices; ++k) slots[k] = IgAnswerSlot(hint.labelLines[k], gIg.labelHeight, bh);
        int box = IgPanelTop() + IgPanelHeight() - IgAnswersRoomGap(slots, hint.choices, bh, okh, 4) - gIg.textTop;
        if (box < (hint.choices > IG_FEW_CHOICES ? IgMinBox() : gIg.lineHeight)) return false;
    }
    return true;
}

// How many px the first page's text needs beyond its box, laid out as IgLayout does (0 or less: it fits, no arrows).
static int IgTextShort() {
    int bh = IgButtonHeight(IgAnswerButton(0)), okh = IgButtonHeight(*(void **)(gIgDialog + 0x868));
    if (bh <= 0) bh = 37;
    const IgHint &hint = gIg.hints[0];
    int slots[IG_MAX_CHOICES];
    for (int k = 0; k < hint.choices; ++k) slots[k] = IgAnswerSlot(hint.labelLines[k], gIg.labelHeight, bh);
    const int below = IgPanelTop() + IgPanelHeight() - gIg.textTop;
    int box = below - IgAnswersRoom(slots, hint.choices, bh, okh);
    if (hint.choices > 0 && box < IgMinBox()) {             // the answers come closer
        box = below - IgAnswersRoomGap(slots, hint.choices, bh, okh, 4);
        if (box > IgMinBox()) box = IgMinBox();
    }
    return hint.lines * gIg.lineHeight - box;
}

// The dialog built and taken over. The panel grows in steps (its art's rows) and can come out a little lower than its
// text needs: it is then built taller, as far as the screen lets it, before the text is given the arrows.
static bool IgBuildFit() {
    gIg.grow = 0;
    if (!IgBuild()) return false;
    IgTakeOver();
    for (int more = 0; more < 4; ++more) {
        const int lacks = IgTextShort();
        if (lacks <= 0 || IgPanelHeight() >= IgWindowHeight(IgWindow()) - 64) break;       // it fits, or no step is left
        __try {
            IgDialogDtor(gIgDialog);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
        gIg.grow += lacks > gIg.lineHeight ? lacks : gIg.lineHeight;
        if (!IgBuild()) return false;
        IgTakeOver();
    }
    return true;
}

// Shows `first` in the game's popup over `scene` (titled `title`, the person's portrait unless an e-mail), and runs it
// to its end: `answer` makes each answer's outcome. False when it could not be shown (nothing happened, the caller
// gives the money back or lets the game's own event come). `many` gives the event's later pages of more than
// IG_FEW_CHOICES answers, one after another, so the panel has room for them (0: it has none).
static bool IgRun(void *scene, const char *title, const IgContent *first, int person, bool email, IgAnswerFn answer,
                  IgPageFn many = 0) {
    if (gIg.active || !scene || !IgReady() || (person >= 0 && !VillagerPresent(person))) return false;
    if (!IgMeasureReady()) return false;
    // The panel is sized for the first page and its answers (capped to the screen): no room is kept empty for a
    // longer outcome (the owner, 2026-12-08: "fix the giant white space"); an outcome longer than the box scrolls.
    gIg.hintCount = 0;
    IgHintAdd(*first);
    for (int k = 0; many && many(k, &gIg.next); ++k) IgHintAdd(gIg.next, (IgMinBox() + gIg.lineHeight - 1) / gIg.lineHeight);
    gIg.borrowedId = IgFreeStringId();
    if (!gIg.borrowedId) return false;
    IgBuildEventVtable();
    gIgEvent.vtable = gIgEventVtable;
    gIgEvent.a = gIgEvent.b = 0;
    gIg.active = true;
    gIg.dlg = gIgDialog;
    gIg.scene = scene;
    gIg.email = email;
    gIg.person = person;
    gIg.answer = answer;
    lstrcpynA(gIg.title, title ? title : "", IG_TITLE_BYTES);
    // a title wider than the text's box is wrapped at its width before the panel is sized (IgEvTextId makes room)
    gIg.titleLines = IgTitleLines(gIg.title, gIg.wrapFull, &IgMeasureIn, gIg.font, gIg.titleStart, gIg.titleBytes, IG_TITLE_LINES);
    memcpy(&gIg.shown, first, sizeof gIg.shown);
    for (int k = 0; k < IG_MAX_CHOICES; ++k) gIg.extra[k] = gIg.tallGrid[k] = 0;
    gIg.arrows[0] = gIg.arrows[1] = 0;
    gIg.arrowsOn = gIg.choicesOn = gIg.okOn = gIg.closeNow = false;
    gIg.pendingAnswer = -1;
    gIg.pendingScroll = 0;
    gIg.wheel = 0;
    gIg.key = 0;
    gIg.placeholder[0] = 0;
    gIg.entry.id = gIg.borrowedId;
    gIg.entry.unused = 0;
    gIg.entry.text = gIg.placeholder;
    gIg.entry.override = 0;
    bool shown = IgBuildFit();
    if (shown && !email && person >= 0 && !IgAnswersFit()) {   // again, without the portrait
        __try {
            IgDialogDtor(gIgDialog);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
        gIg.person = -1;
        shown = IgBuildFit();
    }
    if (shown) {
        unsigned char *d = gIgDialog;
        for (int k = 0; k < IgDialogSlots; ++k) gIgDialogVtable[k] = ((void **)IgDialogVtable)[k];
        gIgDialogVtable[3] = (void *)&IgDialogMessage;
        gIgDialogVtable[7] = (void *)&IgDialogOver;
        gIgDialogVtable[12] = (void *)&IgDialogDraw;
        *(void ***)d = gIgDialogVtable;
        IgTakeButtonsOff();
        IgLayout();
        IgWheel(true);
        IgModal();
        IgWheel(false);
        IgArtRestore();                      // every button as it was made, its image back
        // our buttons first (the game's three are its destructor's), then the game's destructor
        for (int k = 0; k < IG_MAX_CHOICES; ++k) IgDeleteButton(gIg.extra[k]);
        IgDeleteButton(gIg.arrows[0]);
        IgDeleteButton(gIg.arrows[1]);
    }
    if (*(void **)gIgDialog) {
        __try {
            IgDialogDtor(gIgDialog);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
        }
    }
    gIg.active = false;
    gIg.dlg = 0;
    return shown;
}
