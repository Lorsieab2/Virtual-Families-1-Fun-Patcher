// sliders.inc -- the Difficulty Sliders (the owner, 2026-11-29: the Virtual Villagers Fun Patcher's 0.1x-10x sliders,
// for Virtual Families 1). Included by vf1fun.cpp right after features.inc.
//
// THE NUMBERS. Each slider is a row of its own in settings.ini [Patches] (off by default, on in Owner's Defaults)
// and a number in settings.ini [Sliders], written by the patcher (patcher/vf1_sliders.py, multiplier_text): "2",
// "0.5", "10" -- digits, then at most one '.' and one digit. SliderTenths() reads it as TENTHS within 1..100 (0.1x to
// 10x); a missing or unreadable number is 10, 1x. A row that is off is 1x too. At 1x a slider installs nothing at
// all: the game is exactly the normal game. The bank's rate is a whole percent, 1 to 11 (the game's own 10% when
// the row is off or the number is missing or out of range).
//
// THE CHANCES. Every fraction a slider adds is drawn from its own xorshift32 numbers, seeded at start: the game's
// rand (GetRandom 0x403650) is never called more or less often than in the normal game, so every other roll of the
// game is unchanged. A retargeted roll calls GetRandom exactly once, as the game did, and only reshapes its result.
//
//   SliderScale(x, t)   x times t/10 ON AVERAGE: x * t / 10, and one more with the chance of the rest in ten (3 food at
//                       0.5x: 1 food half the time, else 2). Capped at 0x7FFFFFFF. Never below 0.
//   SliderRollLow(r, t) a roll r of GetRandom(M) for a test that passes when the roll is LOW (r < T): (10 r + u) / t,
//                       u one of 0..9 at random. 10 r + u is spread evenly over 0..10M - 1, so the roll is below T
//                       exactly T * t times in 10M: t/10 times the normal chance (always, once that reaches it).
//
// THE SITES. Every site is checked against the vanilla bytes first; a slider whose sites do not all hold what the
// vanilla game holds (another program changed them) installs nothing at all. No other patcher DLL writes these sites
// (tests/test_difficulty_sliders.py checks the sources).

static const unsigned kSliderOne = 10u, kSliderMinimum = 1u, kSliderMaximum = 100u;
static unsigned gSliderPrices = 10, gSliderSickness = 10, gSliderFoodEaten = 10, gSliderCareerProgress = 10,
                gSliderSalary = 10, gSliderFoodGain = 10, gSliderAgeSpeed = 10, gSliderPractice = 10,
                gSliderEvents = 10, gSliderCollectibles = 10;
static int gSliderInterest = 0;                 // the bank's starting rate in percent, 1..11; 0 = the game's 10%
static unsigned gSliderSeed = 0x9E3779B9u;

static unsigned SliderNext() {                   // xorshift32: the slider's own numbers, never the game's rand
    unsigned x = gSliderSeed;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    gSliderSeed = x;
    return x;
}

// The tenths `text` holds ("2" -> 20, "0.5" -> 5), kept within 1..100; `fallback` when no digit comes first.
static unsigned SliderParseTenths(const wchar_t *text, unsigned fallback) {
    unsigned whole = 0, tenth = 0;
    int digits = 0, i = 0;
    while (text[i] == L' ' || text[i] == L'\t') ++i;
    for (; text[i] >= L'0' && text[i] <= L'9'; ++i, ++digits)
        if (whole < 100000u) whole = whole * 10u + (unsigned)(text[i] - L'0');
    if (text[i] == L'.') {
        ++i;
        if (text[i] >= L'0' && text[i] <= L'9') { tenth = (unsigned)(text[i] - L'0'); ++digits; }
    }
    if (digits == 0) return fallback;
    unsigned tenths = whole * 10u + tenth;
    return tenths < kSliderMinimum ? kSliderMinimum : (tenths > kSliderMaximum ? kSliderMaximum : tenths);
}

// A slider's tenths: 10 (1x) unless its row is on and settings.ini [Sliders] holds a number.
static unsigned SliderTenths(const wchar_t *row, const wchar_t *key) {
    if (!SettingOn(row, false)) return kSliderOne;
    wchar_t s[32];
    GetPrivateProfileStringW(L"Sliders", key, L"", s, 32, SettingsPath);
    return SliderParseTenths(s, kSliderOne);
}

static unsigned __cdecl SliderScale(unsigned x, unsigned tenths) {
    unsigned long long product = (unsigned long long)x * tenths;
    unsigned long long whole = product / 10u;
    if (SliderNext() % 10u < (unsigned)(product % 10u)) ++whole;
    return whole > 0x7FFFFFFFull ? 0x7FFFFFFFu : (unsigned)whole;
}

static int __cdecl SliderRollLow(int r, unsigned tenths) {
    if (r < 0) return r;
    return (int)(((unsigned)r * 10u + SliderNext() % 10u) / tenths);
}

// A store price after every game effect and cheat (Health Plan, Food Club, the Store Cheats' multiplier), and every
// price the Upgrades menu charges after its own rules (Roll the Dice, Pick an Event, the Flea Market page, the Special
// Upgrades, the Services after the career level, Bring Back to Life): x the Prices slider, rounded to the nearest
// dollar (a half up), never below $1 for something that costs anything; free (0) stays free.
static int SliderPrice(int price) {
    if (price <= 0 || gSliderPrices == kSliderOne) return price;
    unsigned long long r = ((unsigned long long)price * gSliderPrices + 5u) / 10u;
    if (r < 1) r = 1;
    return r > 0x7FFFFFFFull ? 0x7FFFFFFF : (int)r;
}

// The family's rate until the Brokerage Account (or the Cheat Upgrades rate) changes it: the slider's, else 10%.
static int SliderInterestBase() { return gSliderInterest ? gSliderInterest : 10; }

// Food a source gives (groceries and organics, the School Fund-raiser, the Food Club's deliveries and its top-up, the
// Cheat Upgrades' + 100 and + 10,000 buttons).
static int SliderFoodGain(int amount) {
    if (amount <= 0 || gSliderFoodGain == kSliderOne) return amount;
    return (int)SliderScale((unsigned)amount, gSliderFoodGain);
}

// ---------------------------------------------------------------- the game's calls, reshaped
typedef void (__thiscall *AddAgeFn)(void *age, int units);
static const AddAgeFn AddAge = (AddAgeFn)0x4897F0;          // CVillager's age += units (only caller 0x489E91)

// CFoodStore::Adjust from the three places a villager eats (0x48BE28 and 0x48BE85 in the per-unit upkeep, 3 food
// each; 0x48E7C7 in a meal plan, half the meal): the food taken is x the Food Eaten slider.
static void __fastcall SliderFoodUse(void *food, void *, int amount) {
    if (amount < 0) amount = -(int)SliderScale((unsigned)-amount, gSliderFoodEaten);
    FoodAdjust(food, amount);
}
// The Money and Food Doublers (the owner, 2026-12-13: the Virtual Villagers patcher's Tech and Food Point Doublers, $500,000
// each on the Special Upgrades page, owned per save in Slot N.ini: features.inc VillageState). VV's scope (the owner,
// 2026-11-17: FOOD is only food gathered from a food source, TECH is the research table's work; purchases, cheats,
// events and rewards are never doubled), in money: the Money Doubler doubles a salary (the two calls below), the Food
// Doubler the food of a food source (the two calls below). A gain only, after the sliders (they stack); a loss and
// every other money or food change stay the game's own.
static int DoubledFood(int amount) {
    if (!gVillage.foodDoubler || amount <= 0) return amount;
    return amount > 0x3FFFFFFF ? 0x7FFFFFFF : amount * 2;
}
static float DoubledPay(float amount) { return gVillage.moneyDoubler && amount > 0 ? amount * 2.f : amount; }

// CFoodStore::Adjust from a food source (the kitchen bag drop 0x446E70; the School Fund-raiser's tail jump 0x419C8A).
static void __fastcall SliderFoodSource(void *food, void *, int amount) {
    FoodAdjust(food, DoubledFood(SliderFoodGain(amount)));
}
// CMoney::Adjust for a salary (the upkeep's salary / 8 every 3 age units, 0x48BDD4; a paid work success, 0x48F657).
static void __fastcall SliderSalaryPay(void *money, void *, float amount, bool earned) {
    if (amount > 0) amount = amount * (float)gSliderSalary / 10.f;
    MoneyAdjust(money, DoubledPay(amount), earned);
}
// UpdateDisease's "does a healthy villager fall ill" roll, GetRandom(1000) < 10 (25 with a sick housemate) at 0x490796.
static int __cdecl SliderSicknessRoll(int n) { return SliderRollLow(GetRandom(n), gSliderSickness); }
// The career work roll 0x48F050, GetRandom(160) < 10 x level + 90 (0x48F060).
// Learning Skills Never Fails (its own patch, the Virtual Villagers patcher's name; the owner, 2026-12-03) wins over
// the slider: the roll is still made (the game's rand is called as often as ever) and always passes (0 < 10 x level
// + 90 at every level).
static bool gPracticeNeverFails;
static int __cdecl SliderPracticeRoll(int n) {
    int roll = SliderRollLow(GetRandom(n), gSliderPractice);
    return gPracticeNeverFails ? 0 : roll;
}
// CCollectableItem::Update's spawn roll, GetRandom(6600) < 3 (3300 with the Lucky Rock), every frame (0x414DF9): the
// Collectible Frequency slider (the owner, 2026-12-03: its own slider, no longer the Event Frequency slider's).
static int __cdecl SliderCollectibleRoll(int n) { return SliderRollLow(GetRandom(n), gSliderCollectibles); }
// AllVillagersTimeflowUpkeep's age step (0x489E91): the units the real time gave, x the Age Timer Speed slider. The
// time used up (the bank, 0x489F0D) stays the game's, so each real second counts once.
static void __fastcall SliderAddAge(void *age, void *, int units) {
    if (units > 0) units = (int)SliderScale((unsigned)units, gSliderAgeSpeed);
    AddAge(age, units);
}
// AdvanceCareer 0x48F590: `imul eax, ebx; add [esi+8], eax` (0x48F600) adds the work success's progress; the jump
// adds it x the Career Progress Speed slider and goes back to 0x48F606. eax, ecx and edx are not read again before
// they are written there; ebx, esi, edi and ebp are kept by the call.
static unsigned __cdecl SliderProgress(unsigned progress) { return SliderScale(progress, gSliderCareerProgress); }
__declspec(naked) static void SliderProgressDetour() {
    __asm {
        imul eax, ebx
        push eax
        call SliderProgress
        add esp, 4
        add dword ptr [esi + 8], eax
        push 0x48F606
        ret
    }
}

// ---------------------------------------------------------------- installation
struct SliderCall { unsigned site; unsigned char opcode; unsigned target; };   // E8 call / E9 jmp rel32

static bool SliderCallHolds(const SliderCall &c, void *replacement) {
    const unsigned char *p = (const unsigned char *)c.site;
    if (p[0] != c.opcode) return false;
    unsigned now = c.site + 5 + *(const int *)(p + 1);
    return now == c.target || now == (unsigned)replacement;
}

// Point every call of `calls` at `replacement`, or none of them (a site not holding its vanilla call).
static bool SliderRetarget(const SliderCall *calls, int n, void *replacement) {
    for (int i = 0; i < n; ++i)
        if (!SliderCallHolds(calls[i], replacement)) return false;
    for (int i = 0; i < n; ++i) {
        int rel = (int)((unsigned)replacement - (calls[i].site + 5));
        WriteCode(calls[i].site + 1, &rel, 4);
    }
    return true;
}

// The Random Event timer (the Event Frequency slider): the first check 900 game seconds after a new family (0x424361 `add eax, 0x384`), then
// 3,600 after each (0x44530E and 0x445340 `add eax, 0xE10`; 0x44505C `add [eax+0x1B14C], 0xE10`). Each wait is
// divided by the slider, rounded, never below 1 game second.
struct SliderImmediate { unsigned at; unsigned stock; };
static const SliderImmediate kEventWaits[] = {
    { 0x424362, 900 }, { 0x44530F, 3600 }, { 0x445341, 3600 }, { 0x445062, 3600 },
};
static unsigned SliderEventWait(unsigned stock, unsigned tenths) {
    unsigned wait = (stock * 10u + tenths / 2u) / tenths;
    return wait < 1u ? 1u : wait;
}
static bool EventWaitsHold() {
    static const unsigned char opcode[] = { 0x05, 0x05, 0x05, 0x81 };   // add eax, imm32 / add dword [eax+..], imm32
    for (int i = 0; i < 4; ++i) {
        const unsigned char *p = (const unsigned char *)kEventWaits[i].at;
        if (*(const unsigned *)p != kEventWaits[i].stock) return false;
        if (p[i == 3 ? -6 : -1] != opcode[i]) return false;
    }
    return true;
}
static void WriteEventWaits(unsigned tenths) {
    for (int i = 0; i < 4; ++i) {
        unsigned wait = SliderEventWait(kEventWaits[i].stock, tenths);
        WriteCode(kEventWaits[i].at, &wait, 4);
    }
}

// Collectible Frequency's tenths (the owner, 2026-12-03: "Event and Collectible Frequency" split in two). A
// settings.ini from before the split has no CollectibleFrequencyMultiplier line in [Patches]: the collectibles then
// keep following the old single slider (EventFrequencyMultiplier's row and EventFrequency's number), as they did, so
// nothing changes until the patcher writes the new line.
static unsigned CollectibleTenths() {
    wchar_t s[8];
    InitSettingsPath();
    GetPrivateProfileStringW(L"Patches", L"CollectibleFrequencyMultiplier", L"?", s, 8, SettingsPath);
    if (s[0] == L'?' && s[1] == 0) return SliderTenths(L"EventFrequencyMultiplier", L"EventFrequency");
    return SliderTenths(L"CollectibleFrequencyMultiplier", L"CollectibleFrequency");
}

// The numbers, from settings.ini (a row that is off is 1x; the bank's rate 0, the game's 10%).
static void ReadDifficultySliders() {
    gSliderPrices = SliderTenths(L"PricesMultiplier", L"Prices");             // ItemPrice / TechPrice (features.inc)
    gSliderSickness = SliderTenths(L"SicknessMultiplier", L"Sickness");
    gSliderFoodEaten = SliderTenths(L"FoodEatenMultiplier", L"FoodEaten");
    gSliderCareerProgress = SliderTenths(L"CareerProgressMultiplier", L"CareerProgress");
    gSliderSalary = SliderTenths(L"SalaryMultiplier", L"Salary");
    gSliderFoodGain = SliderTenths(L"FoodGainMultiplier", L"FoodGain");
    gSliderAgeSpeed = SliderTenths(L"AgeSpeedMultiplier", L"AgeSpeed");
    gSliderPractice = SliderTenths(L"PracticeSuccessMultiplier", L"PracticeSuccess");
    gPracticeNeverFails = SettingOn(L"LearningSkillsNeverFails", false);
    gSliderEvents = SliderTenths(L"EventFrequencyMultiplier", L"EventFrequency");
    gSliderCollectibles = CollectibleTenths();
    gSliderInterest = 0;
    if (SettingOn(L"BankInterestRate", false)) {
        int rate = GetPrivateProfileIntW(L"Sliders", L"BankInterestRate", 0, SettingsPath);
        if (rate >= 1 && rate <= 11) gSliderInterest = rate;
    }
}

// The food sources' and the salaries' calls (Food Gained / Salary Payouts, and the Doublers). Each is checked against
// the vanilla call first and may be installed again (SliderCallHolds takes a call already pointing at the hook).
static bool InstallFoodSourceSites() {
    static const SliderCall c[] = { { 0x446E70, 0xE8, 0x4221B0 }, { 0x419C8A, 0xE9, 0x4221B0 } };
    return SliderRetarget(c, 2, (void *)&SliderFoodSource);
}
static bool InstallSalarySites() {
    static const SliderCall c[] = { { 0x48BDD4, 0xE8, 0x422740 }, { 0x48F657, 0xE8, 0x422740 } };
    return SliderRetarget(c, 2, (void *)&SliderSalaryPay);
}
// A Doubler owned (a load, a purchase, Owned Upgrades: ApplyVillageEffects): both groups of calls, at any slider. Until
// one is owned the game is the normal game there; once installed they stay (a removed Doubler doubles nothing).
static void InstallDoublerSites() {
    InstallFoodSourceSites();
    InstallSalarySites();
}

// Every slider that is not at 1x, at its sites (the Prices and bank sliders need no site: features.inc, pages.inc and
// the Upgrades menu's prices read their numbers).
static void InstallSliderSites() {
    if (gSliderSickness != kSliderOne) {
        static const SliderCall c[] = { { 0x490796, 0xE8, 0x403650 } };
        SliderRetarget(c, 1, (void *)&SliderSicknessRoll);
    }
    if (gSliderFoodEaten != kSliderOne) {
        static const SliderCall c[] = { { 0x48BE28, 0xE8, 0x4221B0 }, { 0x48BE85, 0xE8, 0x4221B0 },
                                        { 0x48E7C7, 0xE8, 0x4221B0 } };
        SliderRetarget(c, 3, (void *)&SliderFoodUse);
    }
    if (gSliderFoodGain != kSliderOne) InstallFoodSourceSites();
    if (gSliderSalary != kSliderOne) InstallSalarySites();
    if (gSliderPractice != kSliderOne || gPracticeNeverFails) {
        static const SliderCall c[] = { { 0x48F060, 0xE8, 0x403650 } };
        SliderRetarget(c, 1, (void *)&SliderPracticeRoll);
    }
    if (gSliderAgeSpeed != kSliderOne) {
        static const SliderCall c[] = { { 0x489E91, 0xE8, 0x4897F0 } };
        SliderRetarget(c, 1, (void *)&SliderAddAge);
    }
    if (gSliderCareerProgress != kSliderOne) {
        static const unsigned char progress[] = { 0x0F, 0xAF, 0xC3, 0x01, 0x46, 0x08 };   // imul eax, ebx; add [esi+8], eax
        InstallJump(0x48F600, progress, 6, (void *)&SliderProgressDetour);
    }
    if (gSliderEvents != kSliderOne && EventWaitsHold())
        WriteEventWaits(gSliderEvents);
    if (gSliderCollectibles != kSliderOne) {
        static const SliderCall c[] = { { 0x414DF9, 0xE8, 0x403650 } };
        SliderRetarget(c, 1, (void *)&SliderCollectibleRoll);
    }
}

static void InstallDifficultySliders() {
    gSliderSeed ^= GetTickCount() ^ (GetCurrentProcessId() << 16);
    if (gSliderSeed == 0u) gSliderSeed = 0x9E3779B9u;
    ReadDifficultySliders();
    InstallSliderSites();
}
