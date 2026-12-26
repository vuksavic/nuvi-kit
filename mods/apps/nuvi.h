/* What a program on the nüvi can use. Addresses are for HWID 0660, v5.10. Needs the patch "apps".
   Run it with: nuvitool.py --app FILE.c [up to 4 numbers]
   The menus wait while a program runs, so it has to return. Call SLEEP often, or the other tasks starve.
   There is no C library. Global variables start with their values at each upload. */
typedef unsigned short u16;

#define TICK()      (((unsigned (*)(void))0x10235139)())        /* milliseconds since the start */
#define SLEEP(ms)   (((void (*)(int))0x10235279)(ms))
#define BACK_BUFFER (*(u16 *volatile *)0x10932c60)              /* 320x240 pixels, RGB 5-6-5, not visible yet */
#define SHOW()      (((void (*)(void *))0x100df6f5)(BACK_BUFFER)) /* show it, and draw into the other one from now on */

/* The clock. LOCAL_DATE writes only these 4 bytes. Both give 0 if the clock chip is unreadable. */
struct date { unsigned char month, day; u16 year; };
#define LOCAL_DATE  ((int (*)(struct date *))0x1006d5ad)
#define UTC_SECONDS ((int (*)(unsigned *))0x1017cbad)           /* since 1989-12-31 */
#define TO_LOCAL(s) (((void (*)(unsigned *, unsigned *, int, int))0x1017c2b9)(s, s, 0x28, 1)) /* the same seconds in local time */

/* GPS. Speed, heading and elevation give 0 while there is no position. These are the ones the satellite page uses. */
#define GPS_SPEED     ((int (*)(float *))0x100d488f)            /* meters per second */
#define GPS_HEADING   ((int (*)(float *))0x100d4865)            /* radians, 0 is north */
#define GPS_ELEVATION ((int (*)(float *))0x100d4323)            /* meters */
#define GPS_POSITION  ((int (*)(double *))0x100d43b1)           /* 1 while there is NONE. Latitude and longitude in radians */
#define GPS_STATE     (*(volatile u16 *)0x1092feba)             /* 3 and higher: position known */

static inline int gps_satellites(void) { /* how many it receives */
    int n = 0;
    for (volatile unsigned char *s = (void *)0x109301b4; s < (unsigned char *)0x109301b4 + 12 * 20; s += 20)
        n += s[0] != 0xff && *(volatile int *)(s + 12) > 0;     /* number of the satellite, strength (a float) */
    return n;
}

/* Files, as the firmware uses them for its own. Paths are like L"0:/Garmin/Apps/x.sav", 1: is the SD card.
   mode 1 reads, 0x1a makes a new file or empties the old one. OPEN_FILE gives 0 if it worked, the others the number of bytes.
   Writing is emulated only, it has not run on a unit yet. */
#define OPEN_FILE  ((int (*)(const u16 *, int, void **))0x100c60c7)
#define READ_FILE  ((int (*)(void *, void *, int))0x100c5f95)
#define WRITE_FILE ((int (*)(void *, const void *, int))0x100c6ffb)
#define CLOSE_FILE ((int (*)(void *))0x100c5f35)

static inline int load_file(const u16 *path, void *to, int size) { /* 1 if it has at least this size */
    void *file;
    if (OPEN_FILE(path, 1, &file))
        return 0;
    int n = READ_FILE(file, to, size);
    CLOSE_FILE(file);
    return n == size;
}

static inline int save_file(const u16 *path, const void *from, int size) {
    void *file;
    if (OPEN_FILE(path, 0x1a, &file))
        return 0;
    int n = WRITE_FILE(file, from, size);
    return !CLOSE_FILE(file) && n == size;
}

int app(int a, int b, int c, int d) __attribute__((section(".start")));

/* The processor cannot divide, so the compiler calls these. They give the quotient and, in the upper half, the remainder. */
unsigned long long __aeabi_uidivmod(unsigned n, unsigned by) {
    unsigned quotient = 0, rest = 0;
    for (int i = 31; i >= 0; i--) {
        rest = rest << 1 | (n >> i & 1);
        if (by && rest >= by)
            rest -= by, quotient |= 1u << i;
    }
    return (unsigned long long)rest << 32 | quotient;
}
unsigned __aeabi_uidiv(unsigned n, unsigned by) { return __aeabi_uidivmod(n, by); }
long long __aeabi_idivmod(int n, int by) {
    unsigned long long r = __aeabi_uidivmod(n < 0 ? -(unsigned)n : n, by < 0 ? -(unsigned)by : by);
    int quotient = r, rest = r >> 32;
    return (unsigned long long)(unsigned)(n < 0 ? -rest : rest) << 32 | (unsigned)((n ^ by) < 0 ? -quotient : quotient);
}
int __aeabi_idiv(int n, int by) { return __aeabi_idivmod(n, by); }

/* Touches. The patch "display" keeps them for whoever owns the screen, see struct pc in mods/firmware/boot.c.
   Call own_screen() at least every 3 s, and leave_screen() before app() returns. */
struct touch { u16 state, x, y; };                              /* 0 down, 1 move, 2 and 3 up, 4 still down */
struct owner { unsigned magic, last, in, out; struct touch touch[8]; };
#define OWNER ((volatile struct owner *)0x11e82000)

static inline void own_screen(void) {
    if (OWNER->magic != 0x4e524353)
        OWNER->in = OWNER->out = 0;
    OWNER->last = TICK();
    OWNER->magic = 0x4e524353;
}

static inline void leave_screen(void) {
    OWNER->magic = 0;
}

static inline int next_touch(struct touch *t) { /* 0 if there is none */
    /* The touch panel reports one movement, then waits for this. The menus do it (0x100781e0), but they stand still now. */
    *(volatile unsigned char *)0x10836401 = 1;
    if (OWNER->out == OWNER->in)
        return 0;
    volatile struct touch *from = &OWNER->touch[OWNER->out & 7];
    t->state = from->state, t->x = from->x, t->y = from->y;
    OWNER->out++;
    return 1;
}

static inline void box(int x, int y, int w, int h, unsigned color) { /* cut off at the edges of the screen */
    int right = x + w > 320 ? 320 : x + w, bottom = y + h > 240 ? 240 : y + h;
    for (int j = y < 0 ? 0 : y; j < bottom; j++)
        for (int i = x < 0 ? 0 : x; i < right; i++)
            BACK_BUFFER[j * 320 + i] = color;
}
