/* A panel for the desk with three faces: a cockpit that flies your PC, the music as bars, and a departures board.
   Tap to change the face. The PC sends only numbers (nuvitool.py --panel), the nüvi draws and moves everything itself.
   First number: the face to start with, 0 to 2. Second: seconds until it ends by itself, 0 for never. Returns the last face. */
#include "nuvi.h"
#include "font.h"

enum { COCKPIT, MUSIC, BOARD, FACES, BANDS = 16, ROWS = 7, CHARS = 26, SILENT_MS = 4000 };
/* The PC writes this with LOAD, see tools/panel.py. The same layout is there. */
struct data {
    unsigned magic, number;                                     /* number changes with each packet */
    unsigned char hour, minute, second, cpu, free, temperature, disk, quit; /* percent, degrees Celsius. quit: the PC ends the program */
    u16 down, up;                                               /* kB/s */
    unsigned char band[BANDS];                                  /* 0 to 100 */
    char board[ROWS][CHARS];
};
#define DATA ((volatile struct data *)0x1194f000)               /* the end of the memory for programs */
#define MAGIC 0x4c4e4150

static int near(int now, int to, int part) { /* goes there smoothly, and arrives */
    int step = (to - now) / part;
    return step ? now + step : now < to ? now + 1 : now > to ? now - 1 : now;
}
static unsigned mix(int r, int g, int b) { return (r & 0xf8) << 8 | (g & 0xfc) << 3 | b >> 3; }
static int size_of(unsigned kb) { /* 0 to 160: 10 for every doubling */
    int n = 0;
    while (kb >> n && n < 16)
        n++;
    return n * 10;
}
static void clock_text(int x, int y, int size, unsigned color) {
    char s[9], *p = s + 8;
    *p = 0, p = digits(p, DATA->second % 60, 2), *--p = ':', p = digits(p, DATA->minute % 60, 2), *--p = ':', p = digits(p, DATA->hour % 24, 2);
    text(x, y, size, p, color);
}
static void middle(int x, int y, int size, const char *s, unsigned color) { text(x - wide(s, size) / 2, y, size, s, color); }

static void gauge(int x, const char *name, int value, int bad_low, int bad_high) { /* value 0 to 100 */
    char s[8];
    int bad = value < bad_low || value > bad_high;
    s[7] = 0;
    box(x, 172, 72, 66, 0x18e5), middle(x + 36, 178, 1, name, 0x9d5b);
    box(x + 8, 192, 56, 10, 0x0000), box(x + 9, 193, value * 54 / 100, 8, bad ? 0xf904 : 0x57ea);
    middle(x + 36, 212, 2, digits(s + 7, value, 1), bad ? 0xf904 : 0xffff);
}

static void cockpit(unsigned now) {
    static int pitch, bank, speed, load;                        /* x 16 */
    int down = size_of(DATA->down), up = size_of(DATA->up), cpu = DATA->cpu > 100 ? 100 : DATA->cpu, heat = DATA->temperature > 100 ? 100 : DATA->temperature;
    pitch = near(pitch, cpu * 9, 8), bank = near(bank, (up - down) * 16, 10);
    speed = near(speed, (DATA->down + DATA->up) * 16, 4), load = near(load, cpu * 16, 6);
    int shake = cpu > 90 ? (int)(now >> 5 & 3) - 1 : 0;
    for (int x = 0; x < 320; x++) { /* sky and ground. Busy: the nose goes up. Download: it leans left, upload: right */
        int edge = 78 + pitch / 16 + (x - 160) * (bank / 16) / 160 + shake;
        edge = edge < 0 ? 0 : edge > 166 ? 166 : edge;
        for (int y = 0; y < 166; y++)
            BACK_BUFFER[y * 320 + x] = y < edge - 1 ? 0x3cbb : y <= edge ? 0xffff : 0x8a86;
    }
    for (int i = -2; i < 4; i++) { /* the ladder */
        int y = 78 + pitch / 16 - i * 24, w = i & 1 ? 14 : 26;
        if (i && y > 10 && y < 160)
            for (int x = -w; x <= w; x++)
                box(160 + x, y + x * (bank / 16) / 160, 1, 1, 0xffff);
    }
    box(108, 77, 34, 4, 0xffe0), box(178, 77, 34, 4, 0xffe0), box(158, 76, 5, 5, 0xffe0);
    char s[12];
    s[11] = 0;
    box(0, 60, 74, 38, 0x0000), text(6, 64, 1, "KB/S", 0x9d5b), text(6, 77, 2, digits(s + 11, speed / 16, 1), 0xffff);
    box(260, 60, 60, 38, 0x0000), text(266, 64, 1, "CPU", 0x9d5b), text(266, 77, 2, digits(s + 11, load / 16, 1), 0xffff);
    box(0, 166, 320, 74, 0x0841);
    gauge(4, "FUEL:RAM", DATA->free > 100 ? 100 : DATA->free, 12, 101);
    gauge(84, "ENGINE C", heat, -1, 92);
    gauge(164, "CARGO:SSD", DATA->disk > 100 ? 100 : DATA->disk, -1, 92);
    box(244, 172, 72, 66, 0x18e5), middle(280, 178, 1, "LOCAL", 0x9d5b);
    char *p = digits(s + 11, DATA->minute % 60, 2);
    *--p = ':', middle(280, 200, 2, digits(p, DATA->hour % 24, 2), 0xffff);
    const char *warning = heat > 96 ? "ENGINE FIRE" : DATA->free < 12 ? "LOW FUEL" : cpu > 90 ? "STALL" : 0;
    if (warning && now >> 9 & 1)
        box(80, 112, 160, 26, 0xc800), middle(160, 118, 2, warning, 0xffff);
}

static void music(unsigned now) {
    static int high[BANDS], top[BANDS], wait[BANDS];
    box(0, 0, 320, 240, 0x0000);
    int loud = 0;
    for (int i = 0; i < BANDS; i++) {
        int to = (DATA->band[i] > 100 ? 100 : DATA->band[i]) * 16;
        high[i] = to > high[i] ? near(high[i], to, 2) : near(high[i], to, 7);
        loud += high[i] / 16;
        if (high[i] >= top[i])
            top[i] = high[i], wait[i] = 14;
        else if (wait[i])
            wait[i]--;
        else
            top[i] = top[i] > 40 ? top[i] - 40 : 0;
        int x = 8 + i * 19, blocks = high[i] / 16 * 20 / 100;
        for (int k = 0; k < blocks; k++) {
            unsigned c = k < 10 ? mix(20 + k * 22, 220, 90) : mix(245, 220 - (k - 10) * 20, 60);
            box(x, 170 - k * 8, 16, 6, c);
            if (k < 7)
                box(x, 184 + k * 6, 16, 3, k < 3 ? c >> 2 & 0x39e7 : c >> 3 & 0x18e3); /* the mirror */
        }
        box(x, 170 - top[i] / 16 * 20 / 100 * 8 - 3, 16, 2, 0xffff);
    }
    if (loud < 8)
        middle(160, 100, 2, "PLAY SOMETHING", now >> 10 & 1 ? 0x9d5b : 0x4a8c);
    clock_text(224, 226, 2, 0x4a8c);
}

static void board(void) {
    static char shown[ROWS][CHARS];
    box(0, 0, 320, 240, 0x0841), box(0, 0, 320, 34, 0xfe40);
    text(8, 10, 2, "DEPARTURES", 0x0000), clock_text(216, 10, 2, 0x0000);
    text(4, 40, 1, "TIME", 0x9d5b), text(76, 40, 1, "DESTINATION", 0x9d5b), text(232, 40, 1, "REMARKS", 0x9d5b);
    for (int r = 0; r < ROWS; r++)
        for (int c = 0; c < CHARS; c++) {
            char to = DATA->board[r][c], *is = &shown[r][c];
            to = to >= '-' && to <= 'Z' ? to : ' ';
            if (*is != to)                                      /* one leaf after the other falls until it fits, at most 1.6 s */
                *is = *is < '-' ? '-' : *is >= 'Z' ? ' ' : *is + 1;
            int x = 4 + c * 12, y = 54 + r * 26;
            char s[2] = {*is, 0};
            box(x, y, 11, 20, *is == to ? 0x2124 : 0x39c7), box(x, y + 10, 11, 1, 0x0000);
            text(x + 1, y + 3, 2, s, c > 18 ? 0xfe40 : 0xffff);
        }
}

int app(int face, int seconds, int c, int d) {
    unsigned start = TICK(), heard = start - SILENT_MS, number = DATA->number;
    struct touch t;
    face = face < 0 || face >= FACES ? 0 : face;
    for (;;) {
        unsigned now = TICK();
        own_screen();
        while (next_touch(&t))
            if (!t.state) {
                if (t.x > 270 && t.y < 34)
                    goto end;
                face = (face + 1) % FACES;
            }
        if (seconds > 0 && now - start >= seconds * 1000u)
            goto end;
        if (DATA->magic == MAGIC && DATA->number != number)
            {
            if (DATA->quit)
                goto end;
            number = DATA->number, heard = now;
        }
        if (now - heard >= SILENT_MS) {
            box(0, 0, 320, 240, 0x0841);
            middle(160, 96, 3, "NO SIGNAL", now >> 9 & 1 ? 0xffff : 0x7bef), middle(160, 134, 1, "PC: NUVITOOL.PY --PANEL", 0x9d5b);
        } else if (face == COCKPIT)
            cockpit(now);
        else if (face == MUSIC)
            music(now);
        else
            board();
        if (face != BOARD || now - heard >= SILENT_MS)
            text(296, 8, 2, "X", 0x9d5b);
        SHOW();
        unsigned ms = TICK() - now;
        SLEEP(ms < 28 ? 33 - ms : 5);
    }
end:
    leave_screen();
    return face;
}
