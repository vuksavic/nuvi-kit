/* A brick game. Drag the paddle with a finger. The red corner ends it. Returns the score.
   First number: seconds until it ends by itself (default 600, at most 3600). Second: 1 plays alone, for a test. */
#include "nuvi.h"

enum { COLUMNS = 10, ROWS = 5, W = 32, H = 12, TOP = 36, PADDLE = 60, PADDLE_Y = 218, BALL = 6, ONE = 256 };

static void number(int x, int y, unsigned n, unsigned color) { /* right aligned, digits of 3x5 dots */
    static const u16 dots[10] = {0x7b6f, 0x2492, 0x73e7, 0x79e7, 0x49ed, 0x79cf, 0x7bcf, 0x4927, 0x7bef, 0x79ef};
    do {
        for (int i = 0; i < 15; i++)
            if (dots[n % 10] >> i & 1)
                box(x + i % 3 * 3, y + i / 3 * 3, 3, 3, color);
        x -= 12;
        n /= 10;
    } while (n);
}

int app(int seconds, int alone, int c, int d) {
    static const u16 colors[ROWS] = {0xf9a6, 0xfd20, 0xffe0, 0x4fe9, 0x3d9f};
    static char gone[ROWS][COLUMNS];
    int paddle = 130, x = 160 * ONE, y = 150 * ONE, vx = 25, vy = 32, score = 0, lives = 3, left = ROWS * COLUMNS, waiting = 1;
    unsigned start = TICK(), before = start;
    struct touch t;
    if (seconds < 1 || seconds > 3600)
        seconds = 600;
    while (lives && TICK() - start < seconds * 1000u) {
        own_screen();
        while (next_touch(&t)) {
            if (t.state == 0 && t.x > 280 && t.y < 28)
                goto end;
            paddle = t.x - PADDLE / 2;
            waiting = 0;
        }
        if (alone)
            paddle = x / ONE - PADDLE / 2 + (score & 15), waiting = 0;
        paddle = paddle < 0 ? 0 : paddle > 320 - PADDLE ? 320 - PADDLE : paddle;

        unsigned now = TICK(), ms = now - before;
        before = now;
        for (ms = ms > 60 ? 60 : ms; ms && !waiting; ms--) { /* 1 ms per step, so the ball never jumps over a brick */
            x += vx, y += vy;
            int px = x / ONE, py = y / ONE;
            if (px < 0) x = 0, vx = -vx;
            if (px > 320 - BALL) x = (320 - BALL) * ONE, vx = -vx;
            if (py < 28) y = 28 * ONE, vy = -vy;
            if (vy > 0 && py + BALL >= PADDLE_Y && py < PADDLE_Y && px + BALL > paddle && px < paddle + PADDLE) {
                vy = -vy;
                vx = (px + BALL / 2 - paddle - PADDLE / 2) * 3 / 2; /* the edges of the paddle send it sideways */
            }
            if (py > 240) {
                lives--, waiting = 1;
                x = 160 * ONE, y = 150 * ONE, vx = 25, vy = vy < 0 ? -vy : vy;
            }
            int row = (py + BALL / 2 - TOP), column = (px + BALL / 2) / W;
            if (row >= 0 && row < ROWS * H && column < COLUMNS && !gone[row / H][column]) {
                gone[row / H][column] = 1;
                vy = -vy, score++;
                if (!--left) { /* next round, faster */
                    for (int i = 0; i < ROWS * COLUMNS; i++)
                        ((volatile char *)gone)[i] = 0;
                    left = ROWS * COLUMNS, vy = vy * 5 / 4;
                    x = 160 * ONE, y = 150 * ONE, waiting = 1;
                }
            }
        }

        box(0, 0, 320, 240, 0x0841);
        box(0, 0, 320, 26, 0x2124);
        box(290, 0, 30, 26, 0xc800);
        number(60, 6, score, 0xffff);
        for (int i = 0; i < lives; i++)
            box(130 + i * 16, 9, 10, 8, 0xf9a6);
        for (int r = 0; r < ROWS; r++)
            for (int i = 0; i < COLUMNS; i++)
                if (!gone[r][i])
                    box(i * W + 1, TOP + r * H + 1, W - 2, H - 2, colors[r]);
        box(paddle, PADDLE_Y, PADDLE, 8, 0xffff);
        box(x / ONE, y / ONE, BALL, BALL, 0xffe0);
        SHOW();
        SLEEP(5);
    }
end:
    leave_screen();
    return score == 1 ? 0 : score; /* 1 would open the service menu, when the game was started from the Service row */
}
