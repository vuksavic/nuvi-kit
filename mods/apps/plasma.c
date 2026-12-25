/* Moving colors for a number of seconds (default 10, at most 60). Returns the number of pictures shown. */
#include "nuvi.h"

int app(int seconds, int b, int c, int d) {
    static unsigned char wave[256];
    int frames = 0;
    if (seconds < 1 || seconds > 60)
        seconds = 10;
    for (int i = 0; i < 128; i++) { /* two parabolas, close enough to a sine */
        int v = (i * (128 - i) * 31) >> 11; /* 0 to 62 */
        wave[i] = 64 + v;
        wave[i + 128] = 64 - v;
    }
    for (unsigned start = TICK(); TICK() - start < seconds * 1000u; frames++) {
        unsigned t = (TICK() - start) >> 4;
        u16 *p = BACK_BUFFER;
        for (unsigned y = 0; y < 240; y++) {
            unsigned row = wave[(y + t) & 255] + wave[(y * 2 - t) & 255];
            for (unsigned x = 0; x < 320; x++) {
                unsigned v = row + wave[(x + 2 * t) & 255] + wave[(x + y + t) & 255];
                *p++ = wave[v & 255] >> 2 << 11 | wave[(v + 85) & 255] >> 2 << 6 | wave[(v + 170) & 255] >> 2;
            }
        }
        SHOW();
        SLEEP(1);
    }
    return frames;
}
