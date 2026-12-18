// Runtime harness for vf1numbers.dll's numbering (number_names.h, through the DLL's own exports): a baby named like a
// living family member is numbered at the conception (the Virtual Villagers patcher's
// native/vvfp_number_names/number_names_harness.c, on Virtual Families 1's names and file). 32-bit;
// tests/test_number_names_dll.py builds and runs it as "numbers_harness.exe <empty folder>", and every Number Names file
// it writes is under that folder.
//
//   1. A living family member with the baby's full name: the baby takes II (the living one keeps their name).
//   2. Living "I" and "III": IV (after the highest). 3. A living "II" alone: III.
//   4. No namesake, or one by first name only, or a name with one more word: no number.
//   5. A baby whose name already ends in a numeral: no number.
//   6. The save's setting: "auto<TAB>off" keeps the name; "auto<TAB>on", no line or no file numbers it.
//   7. Numbers are never given twice: a number the file keeps for the name (a dead or gone namesake's) counts like a
//      living one's, even with no living namesake; another name's numbers do not.
//   8. VF1Numbers_Given: makes the file (header, the setting on) with its folders, adds to ours, never replaces a file
//      that is not ours, writes nothing without a file name; what it wrote is read back by the next baby.
//   9. Without a file name (the save not known yet): only the living count.
//  10. Numerals: I, IV, IX, XIV, XL, MMMCMXCIX; nothing past 3999; a namesake at MMMCMXCIX gets no number.
//  11. UTF-8 names (a Unicode name box): compared byte for byte.
//  12. A save folder past MAX_PATH (a deep one): the file, its folders and its temporary file by their long form
//      (../common/long_path.h), written and read back as in a short folder.
//
// Exit code 0 when every check passes; the last line is "<checks> checks, <failures> failed".
#define _CRT_SECURE_NO_WARNINGS
#include "vf1numbers.cpp"

#include <stdio.h>
#include <string.h>

static int failures, checks;
#define CHECK(cond, what) do { ++checks; if (cond) printf("  ok   %s\n", what); \
                               else { printf("  FAIL %s\n", what); ++failures; } } while (0)

static char g_root[MAX_PATH];

static void path_of(const char *name, char *out) { sprintf(out, "%s\\%s", g_root, name); }

static void put(const char *name, const char *text) {
    char path[MAX_PATH * 2];
    path_of(name, path);
    FILE *f = fopen(path, "wb");
    if (f) { fwrite(text, 1, strlen(text), f); fclose(f); }
}

static int text_of(const char *name, char *out, int cap) {
    char path[MAX_PATH * 2];
    path_of(name, path);
    FILE *f = fopen(path, "rb");
    if (!f) { out[0] = 0; return -1; }
    int n = (int)fread(out, 1, (size_t)cap - 1, f);
    fclose(f);
    out[n < 0 ? 0 : n] = 0;
    return n;
}

static int next(const char *file, const char *name, const char *const *living, int count) {
    char path[MAX_PATH * 2];
    if (file) path_of(file, path);
    return VF1Numbers_Next(file ? path : 0, name, living, count);
}

static int given(const char *file, const char *name, int number) {
    char path[MAX_PATH * 2];
    if (file) path_of(file, path);
    return VF1Numbers_Given(file ? path : 0, name, number);
}

int main(int argc, char **argv) {
    if (argc < 2) { printf("usage: numbers_harness <empty folder>\n"); return 2; }
    strncpy(g_root, argv[1], sizeof g_root - 1);
    char buf[4096], numeral[32];

    const char *one[] = { "Chip Kenobi", "Ann Kenobi" };
    CHECK(next(0, "Chip Kenobi", one, 2) == 2, "1 a living namesake: II");
    const char *both[] = { "Chip Kenobi I", "Chip Kenobi III", "Ann Kenobi" };
    CHECK(next(0, "Chip Kenobi", both, 3) == 4, "2 living I and III: IV");
    const char *two[] = { "Chip Kenobi II" };
    CHECK(next(0, "Chip Kenobi", two, 1) == 3, "3 a living II alone: III");
    const char *others[] = { "Chip Wanjiko", "Chip", "Chip Kenobi Smith", "chip kenobi" };
    CHECK(next(0, "Chip Kenobi", others, 4) == 0, "4 no namesake (first name, more words, other case)");
    CHECK(next(0, "Chip Kenobi", 0, 0) == 0, "4 nobody at home");
    CHECK(next(0, "Chip Kenobi II", one, 2) == 0, "5 a baby already numbered keeps the name");
    CHECK(next(0, "", one, 2) == 0 && next(0, 0, one, 2) == 0, "5 no name: nothing");
    const char *single[] = { "Soda" };
    CHECK(next(0, "Soda", single, 1) == 2, "1 a one-word name: II");

    put("off.dat", "VF1 NUMBER NAMES v1\r\nauto\toff\r\n");
    CHECK(next("off.dat", "Chip Kenobi", one, 2) == 0, "6 the setting off keeps the name");
    put("on.dat", "VF1 NUMBER NAMES v1\nauto\ton\n");
    CHECK(next("on.dat", "Chip Kenobi", one, 2) == 2, "6 the setting on numbers");
    put("noline.dat", "VF1 NUMBER NAMES v1\n");
    CHECK(next("noline.dat", "Chip Kenobi", one, 2) == 2, "6 no setting line: on");
    CHECK(next("missing.dat", "Chip Kenobi", one, 2) == 2, "6 no file: on");
    put("bom.dat", "\xEF\xBB\xBFVF1 NUMBER NAMES v1\nauto\toff\n");
    CHECK(next("bom.dat", "Chip Kenobi", one, 2) == 0, "6 a UTF-8 BOM is read");
    put("vf2.dat", "VF2 NUMBER NAMES v1\nauto\toff\n");
    CHECK(next("vf2.dat", "Chip Kenobi", one, 2) == 2, "6 another game's file is not this save's setting");

    put("used.dat", "VF1 NUMBER NAMES v1\nauto\ton\nused\tGata Sirikit\t1\nused\tGata Sirikit\t2\n"
                    "used\tSoda\t7\nused\tGata Sirikit Two\t9\nused\tGata Sirikit\tx\n");
    CHECK(next("used.dat", "Gata Sirikit", 0, 0) == 3, "7 a recorded II with nobody living: III");
    const char *gata[] = { "Gata Sirikit" };
    CHECK(next("used.dat", "Gata Sirikit", gata, 1) == 3, "7 recorded II beats a living unnumbered one");
    const char *gata5[] = { "Gata Sirikit V" };
    CHECK(next("used.dat", "Gata Sirikit", gata5, 1) == 6, "7 a living V beats the recorded II");
    CHECK(next("used.dat", "Soda Pop", 0, 0) == 0, "7 another name's numbers do not count");
    CHECK(next(0, "Gata Sirikit", 0, 0) == 0, "9 without a file name only the living count");

    CHECK(given("made\\Data\\Number Names\\new.dat", "Chip Kenobi", 2) == 1, "8 Given makes the file and its folders");
    text_of("made\\Data\\Number Names\\new.dat", buf, sizeof buf);
    CHECK(strcmp(buf, "VF1 NUMBER NAMES v1\nauto\ton\nused\tChip Kenobi\t2\n") == 0, "8 the new file's lines");
    CHECK(next("made\\Data\\Number Names\\new.dat", "Chip Kenobi", 0, 0) == 3, "8 the number given is never given again");
    CHECK(given("made\\Data\\Number Names\\new.dat", "Chip Kenobi", 3) == 1, "8 Given adds to our file");
    text_of("made\\Data\\Number Names\\new.dat", buf, sizeof buf);
    CHECK(strcmp(buf, "VF1 NUMBER NAMES v1\nauto\ton\nused\tChip Kenobi\t2\nused\tChip Kenobi\t3\n") == 0,
          "8 the line is added at the end");
    put("nonl.dat", "VF1 NUMBER NAMES v1\r\nauto\toff");
    CHECK(given("nonl.dat", "Soda", 2) == 1, "8 Given adds to a file without a last line end");
    text_of("nonl.dat", buf, sizeof buf);
    CHECK(strcmp(buf, "VF1 NUMBER NAMES v1\r\nauto\toff\nused\tSoda\t2\n") == 0, "8 the setting off is kept");
    put("theirs.dat", "something else\n");
    CHECK(given("theirs.dat", "Soda", 2) == 0, "8 a file that is not ours is never replaced");
    text_of("theirs.dat", buf, sizeof buf);
    CHECK(strcmp(buf, "something else\n") == 0, "8 ... and is left as it was");
    CHECK(given(0, "Soda", 2) == 0, "8 no file name: nothing written");
    CHECK(given("bad.dat", "So\tda", 2) == 0 && given("bad.dat", "Soda", 1) == 0 && given("bad.dat", "Soda", 4000) == 0,
          "8 a tab in the name, I or a number past 3999: nothing written");
    CHECK(text_of("bad.dat", buf, sizeof buf) < 0, "8 ... no file made");

    VF1Numbers_Numeral(1, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "I") == 0, "10 I");
    VF1Numbers_Numeral(4, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "IV") == 0, "10 IV");
    VF1Numbers_Numeral(9, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "IX") == 0, "10 IX");
    VF1Numbers_Numeral(14, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "XIV") == 0, "10 XIV");
    VF1Numbers_Numeral(40, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "XL") == 0, "10 XL");
    VF1Numbers_Numeral(3999, numeral, sizeof numeral);
    CHECK(strcmp(numeral, "MMMCMXCIX") == 0, "10 MMMCMXCIX");
    CHECK(VF1Numbers_Numeral(4000, numeral, sizeof numeral) == 0 && VF1Numbers_Numeral(0, numeral, sizeof numeral) == 0,
          "10 nothing past 3999 or below 1");
    const char *last[] = { "Max MMMCMXCIX" };
    CHECK(next(0, "Max", last, 1) == 0, "10 a namesake at 3999: no number left");

    const char *unicode[] = { "Zo\xC3\xAB \xE5\xB1\xB1\xE7\x94\xB0" };
    CHECK(next(0, "Zo\xC3\xAB \xE5\xB1\xB1\xE7\x94\xB0", unicode, 1) == 2, "11 a UTF-8 namesake: II");
    CHECK(next(0, "Zoe \xE5\xB1\xB1\xE7\x94\xB0", unicode, 1) == 0, "11 compared byte for byte");

    static char deep[MAX_PATH * 2];
    strcpy(deep, "deep");
    while (strlen(g_root) + strlen(deep) < 200) strcat(deep, "\\a deep save folder");
    strcat(deep, "\\Virtual Families 1 Patcher\\Save 1\\Data\\Number Names\\"
                 "Virtual Families 1 Number Names - Save 1.dat");
    CHECK(strlen(g_root) + 1 + strlen(deep) > MAX_PATH, "12 the file is past MAX_PATH");
    CHECK(given(deep, "Chip Kenobi", 2) == 1, "12 Given makes a file past MAX_PATH and its folders");
    CHECK(next(deep, "Chip Kenobi", 0, 0) == 3 && given(deep, "Chip Kenobi", 3) == 1,
          "12 ... reads it back and adds to it");
    CHECK(next(deep, "Chip Kenobi", 0, 0) == 4 && gNnSize == 66, "12 ... every line kept");

    printf("%d checks, %d failed\n", checks, failures);
    return failures ? 1 : 0;
}
