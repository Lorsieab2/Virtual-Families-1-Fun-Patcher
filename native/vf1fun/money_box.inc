// ---------------------------------------------------------------- the money box
// The house's bar (0x440A69, a text control) and the store's (0x448EA0, drawn at x 690) show the money with its cents
// (CMoney's text, 0x4228B0) in a box 92 pixels wide: "4000000000.00", the most money there is, ran out of it (the owner, 2026-12-28).
// An amount too wide for the box is shown without its cents; every other amount as before.
typedef void (__thiscall *MoneyTextFn)(void *money, char *out, int size, int cents);
static const MoneyTextFn MoneyText = (MoneyTextFn)0x4228B0;
static const int kMoneyBoxRoom = 92;     // from the text's left to the box's right edge

static void __fastcall MoneyInBox(void *money, void *, char *out, int size, int cents) {
    MoneyText(money, out, size, cents);
    void *window = ((GameWindowGetFn)kGameWindowGet)();
    void *font = window ? ((WindowFontFn)kWindowFont)(window) : 0;
    if (!font || DetailsWidth(font, out, 1.0f) <= kMoneyBoxRoom) return;
    int n = 0;
    while (out[n]) ++n;
    // the last two digits and the point before them (the game's text 2, a point unless translated: 0x4226E4)
    if (n > 3 && !(out[n - 3] >= '0' && out[n - 3] <= '9')) out[n - 3] = 0;
}

// For the tests (tests/test_money_box.py): how many of the two calls were retargeted.
extern "C" __declspec(dllexport) volatile int VF1Fun_MoneyBox = 0;

static void InstallMoneyBox() {
    VF1Fun_MoneyBox = RetargetCall(0x440A69, 0x4228B0, (void *)&MoneyInBox)
                    + RetargetCall(0x448EA0, 0x4228B0, (void *)&MoneyInBox);
}
