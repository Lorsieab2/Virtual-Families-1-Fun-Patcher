// tests/test_ingame_popup.py: native/vf1fun/ingame_wrap.h (the in-game popup's line breaking and answer room) with a
// stand-in for the game's text measure: every character 7 px wide, a space 4 px.
// stdin: the room's width on the first line, then the answer's bytes (UTF-8) to the end.
// stdout: "count N", each line as "line START BYTES WIDTH", then "slot S" (line height 18, button 37) and
// "room R" (two answers: this one and a one-line one; OK 36), "tops A B" (a 500 px panel), then "roomgap R" and
// "topsgap A B" with the answers 8 px apart, "art TOP MID BOTTOM" (the 37 px button art drawn as tall as the slot),
// "counted" / "capped" (the lines only counted), and "lift L S" (IgLift: the room under the text in a 200 px box).
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <string.h>
#include "../../native/vf1fun/ingame_wrap.h"

static long gMeasures;   // how many times the text was measured

static int Measure(void *, const char *s, int n) {
    ++gMeasures;
    int w = 0;
    for (int i = 0; i < n;) {
        int c = IgCharBytesAt(s + i, n - i);
        w += s[i] == ' ' ? 4 : 7;
        i += c;
    }
    return w;
}

int main() {
    static char buf[65536];
    int width = 0;
    if (scanf("%d", &width) != 1) return 2;
    int ch = getchar();                       // the end of the first line
    while (ch == '\r') ch = getchar();
    size_t n = fread(buf, 1, sizeof buf - 1, stdin);
    buf[n] = 0;
    static int starts[64], lens[64];
    int lines = IgWrapText(buf, width, &Measure, 0, starts, lens, 64);
    printf("count %d\n", lines);
    for (int i = 0; i < lines; ++i) printf("line %d %d %d\n", starts[i], lens[i], Measure(0, buf + starts[i], lens[i]));
    int slots[2] = { IgAnswerSlot(lines, 18, 37), IgAnswerSlot(1, 18, 37) };
    printf("slot %d\n", slots[0]);
    printf("room %d\n", IgAnswersRoom(slots, 2, 37, 36));
    int tops[2];
    IgAnswerTopsGap(slots, 2, 37, 500, tops, 37 / 2);   // the game's own spacing: half a button apart (IgLayout)
    printf("tops %d %d\n", tops[0], tops[1]);
    // the tighter spacing (IgLayout, when the text's box would be too short): 8 px apart
    printf("roomgap %d\n", IgAnswersRoomGap(slots, 2, 37, 36, 8));
    IgAnswerTopsGap(slots, 2, 37, 500, tops, 8);
    printf("topsgap %d %d\n", tops[0], tops[1]);
    // the button's art (37 px) drawn as tall as this answer
    int top = 0, mid = 0, bottom = 0;
    IgArtSlices(37, slots[0], &top, &mid, &bottom);
    printf("art %d %d %d\n", top, mid, bottom);
    // the lines only counted (a panel's hint, IgHintAdd): all of them, then up to 3, with the measures each took
    gMeasures = 0;
    int all = IgWrapText(buf, width, &Measure, 0, 0, 0, 100000);
    long allMeasures = gMeasures;
    gMeasures = 0;
    int capped = IgWrapText(buf, width, &Measure, 0, 0, 0, 3);
    printf("counted %d %ld\n", all, allMeasures);
    printf("capped %d %ld\n", capped, gMeasures);
    // the answers under the text (IgLift): this text in a 200 px box of 18 px lines, then the same box scrolling
    printf("lift %d %d\n", IgLift(false, 200, lines, 18), IgLift(true, 200, lines, 18));
    // the same bytes as an event's title, `width` the text's width: "titlelines N", then each line as
    // "tline START BYTES WIDTH X X_EMAIL" (centered on 256, or at the text's left, 40, for an e-mail)
    static int ts[64], tl[64];
    int titleLines = IgTitleLines(buf, width, &Measure, 0, ts, tl, 64);
    printf("titlelines %d\n", titleLines);
    for (int i = 0; titleLines > 1 && i < titleLines; ++i) {
        int w = Measure(0, buf + ts[i], tl[i]);
        printf("tline %d %d %d %d %d\n", ts[i], tl[i], w, IgTitleLineX(false, 40, 256, w), IgTitleLineX(true, 40, 256, w));
    }
    return 0;
}
