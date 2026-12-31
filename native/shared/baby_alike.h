// baby_alike.h -- whether two babies of one birth are identical, the same file in the Virtual Families 1 and 2 Fun
// Patchers. The game's own twins are copies (the same sex, head, body, likes and dislikes); with Fraternal
// Twins/Triplets some are not. Read from the babies themselves, so it holds after a save and load too.
#pragma once

#include <string.h>

#define BABY_LIKES_BYTES 24                  // the two likes, their count's word, the two dislikes and theirs

static bool BabiesAlike(const unsigned char *a, const unsigned char *b, unsigned sex, unsigned head, unsigned body,
                        unsigned likes) {
    return !memcmp(a + sex, b + sex, 4) && !memcmp(a + head, b + head, 4) && !memcmp(a + body, b + body, 4) &&
           !memcmp(a + likes, b + likes, BABY_LIKES_BYTES);
}
