// The in-game popup's line breaking and answer room (ingame_popup.inc), with no game calls in it: the width of a run
// of the game's bytes comes from `measure` (in the game, the game's own counted text draw in its own font), so
// tests/test_ingame_popup.py builds this file into a small program and checks it with long translated answers.
#pragma once

typedef int (*IgMeasureFn)(void *ctx, const char *s, int n);

// The bytes of one character at s (n left): a whole UTF-8 sequence, else one byte (a cp1252 byte of the text rule).
static int IgCharBytesAt(const char *s, int n) {
    unsigned char c = (unsigned char)s[0];
    int len = c >= 0xF0 && c <= 0xF4 ? 4 : c >= 0xE0 ? (c <= 0xEF ? 3 : 1) : c >= 0xC2 && c <= 0xDF ? 2 : 1;
    if (len > n) return 1;
    for (int i = 1; i < len; ++i)
        if (((unsigned char)s[i] & 0xC0) != 0x80) return 1;
    return len;
}

// A byte that only closes or punctuates what comes before it: a closing quote (straight, or Windows-1252's 0x92 /
// 0x94), a closing bracket, a stop, a comma ... A line never starts with a run of them alone (IgGluedAt).
static bool IgClosingByte(unsigned char c) {
    return c == '"' || c == '\'' || c == ')' || c == ']' || c == '.' || c == ',' || c == ';' || c == ':' ||
           c == '!' || c == '?' || c == 0x92 || c == 0x94 || c == 0x85;
}

// True when the space at text[s] must not end a line: what follows it up to the next space or line end is only
// closing marks (or UTF-8's closing quotes and ellipsis: E2 80 99 / 9D / A6). Then the mark stays on the line with
// the word before it (the owner, 2026-12-08: a letter's closing quote was left alone on a line).
static bool IgGluedAt(const char *text, int s, int end) {
    int i = s + 1;
    if (i >= end || text[i] == ' ') return false;
    while (i < end && text[i] != ' ') {
        unsigned char c = (unsigned char)text[i];
        if (c == 0xE2 && i + 2 < end && (unsigned char)text[i + 1] == 0x80 &&
            ((unsigned char)text[i + 2] == 0x99 || (unsigned char)text[i + 2] == 0x9D || (unsigned char)text[i + 2] == 0xA6)) {
            i += 3;
            continue;
        }
        if (!IgClosingByte(c)) return false;
        ++i;
    }
    return true;
}

// Wraps `text` at `width` (at spaces; a word wider than the line is broken between characters; '\n' a new line).
// Each line's first byte and byte count go to starts / lens (when given; at most `max`). Returns the line count
// (at most `max`). Nothing is ever dropped: every non-space byte is on a line. It stops at the `max`-th line: what
// follows changes neither the count nor any stored line (a panel's size is measured with a cap, IgHintAdd: a long
// event's text is never measured past what the screen can show).
static int IgWrapText(const char *text, int width, IgMeasureFn measure, void *ctx, int *starts, int *lens, int max) {
    if (max < 1) return 0;
    int count = 0, n = 0;
    while (text[n]) ++n;
    if (width < 16) width = 16;
    for (int p = 0; p <= n;) {
        int end = p;
        while (end < n && text[end] != '\n') ++end;         // a paragraph: p..end
        int q = p;
        if (q == end) {                                       // an empty line
            if (starts && count < max) { starts[count] = q; lens[count] = 0; }
            if (++count >= max) return max;
        }
        while (q < end) {
            int best = -1;                                    // the longest fit ending at a space (or the end)
            for (int s = q; s <= end; ++s) {
                if (s < end && (text[s] != ' ' || IgGluedAt(text, s, end))) continue;   // a mark keeps its word
                if (measure(ctx, text + q, s - q) <= width) best = s; else break;
            }
            int len;
            if (best > q) {
                len = best - q;
            } else {                                          // the first word does not fit: break it
                len = 0;
                while (q + len < end && text[q + len] != ' ') {
                    int c = IgCharBytesAt(text + q + len, end - q - len);
                    if (len > 0 && measure(ctx, text + q, len + c) > width) break;
                    len += c;
                }
                if (len == 0) len = 1;
            }
            if (starts && count < max) { starts[count] = q; lens[count] = len; }
            if (++count >= max) return max;
            q += len;
            while (q < end && text[q] == ' ') ++q;           // the spaces a line break takes
        }
        p = end + 1;
    }
    return count < max ? count : max;
}

// An event's title. The game draws it as ONE line (its body draw 0x419D70: centered on the content's middle, or at the
// text's left for an e-mail), however wide: a long title ran past the 800 px screen. A title that fits the text's
// `width` is left to the game (1: its own draw, unchanged); a wider one is wrapped at that width like the text (every
// byte on a line, nothing cut: the owner's "never drop text for length" and "text must fit on screen") and the popup
// draws its lines. Returns the line count.
static int IgTitleLines(const char *title, int width, IgMeasureFn measure, void *ctx, int *starts, int *lens, int max) {
    int n = 0;
    while (title[n]) ++n;
    if (n == 0 || measure(ctx, title, n) <= width) return 1;
    int lines = IgWrapText(title, width, measure, ctx, starts, lens, max);
    return lines > 1 ? lines : 1;
}

// A title line's left: centered on `center` as the game centers its title (x - width / 2), or at `left` (an e-mail).
static int IgTitleLineX(bool email, int left, int center, int lineWidth) {
    return email ? left : center - lineWidth / 2;
}

// How far the answers (or OK) come up from the panel's bottom to sit right under the text: the room its box keeps
// below the last line (a text that fills its box, or scrolls, keeps them where the constructor puts them).
static int IgLift(bool scrolls, int boxHeight, int lineCount, int lineHeight) {
    if (scrolls || lineHeight <= 0) return 0;
    int used = (lineCount > 0 ? lineCount : 1) * lineHeight;
    return boxHeight > used ? boxHeight - used : 0;
}

// An answer's height on the panel: the game's button (bh) for a one-line label, which the button draws itself; a
// label of more lines is drawn by the popup, on the button's own art made as tall as the answer (IgArtSlices), with
// the room above and below its lines that a one-line button keeps around its line.
static int IgAnswerSlot(int lines, int lineHeight, int bh) {
    int need = lines * lineHeight + (bh > lineHeight ? bh - lineHeight : 4);
    return lines <= 1 || need <= bh ? bh : need;
}

// The game's button image (cellH tall) drawn artH tall: its top `top` rows as they are, its middle row repeated `mid`
// times, then its last `bottom` rows, so the rounded ends and the edges keep their look and only the straight middle
// grows. No taller than the image: drawn as it is (mid and bottom 0).
static void IgArtSlices(int cellH, int artH, int *top, int *mid, int *bottom) {
    if (cellH <= 2 || artH <= cellH) {
        *top = cellH > 0 ? cellH : 0;
        *mid = *bottom = 0;
        return;
    }
    *top = cellH / 2;                 // the middle row is the top part's next row
    *bottom = cellH - *top - 1;
    *mid = artH - *top - *bottom;
}

// The room below the text: the answers (the constructor's own spacing: half a button between them, a button and a
// half above the first and a button below the last; two one-line answers are its 4 button heights), or OK alone
// (twice its height and 0x14).
static int IgAnswersRoom(const int *slots, int n, int bh, int okh) {
    if (n <= 0) return 2 * okh + 0x14;
    int sum = 0;
    for (int k = 0; k < n; ++k) sum += slots[k];
    return sum + (n + 2) * bh / 2;                            // one-line answers: (3n + 2) * bh / 2, the game's
}

// The same with `gap` above each answer instead of half a button (a button stays below the last). Used only when the
// panel, capped to the screen, would leave the text's box too short to read or scroll (IgLayout).
static int IgAnswersRoomGap(const int *slots, int n, int bh, int okh, int gap) {
    if (n <= 0) return 2 * okh + 0x14;
    int sum = 0;
    for (int k = 0; k < n; ++k) sum += slots[k] + gap;
    return sum + bh;
}

// Each answer's top (from the panel's top), laid out from the bottom up as the constructor places two, `gap` apart.
static void IgAnswerTopsGap(const int *slots, int n, int bh, int panelHeight, int *tops, int gap) {
    int cursor = panelHeight - bh;
    for (int k = n - 1; k >= 0; --k) {
        tops[k] = cursor - slots[k];
        cursor = tops[k] - gap;
    }
}
