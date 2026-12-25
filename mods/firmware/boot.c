/* Startup log and "Service" row in Settings, built into the firmware by tools/build_mod.py.
   Addresses are for HWID 0660, v5.10. Thumb functions have bit 0 set. */
typedef unsigned short u16;

#define TICK      ((unsigned (*)(void))0x10235139)
#define PRINTF    ((int (*)(u16 *, int, const u16 *, ...))0x10179939)
#define DRAW      ((void (*)(int, int, int, int))0x1007190f)
#define SETTINGS  ((int (*)(const u16 **, void *const **))0x100a3bbd)
#define OPEN_PAGE ((void (*)(int, void *, int))0x10076d51)
#define SET_MODE  ((void (*)(int))0x1015eb8b)
#define SEND      ((int (*)(void *, int, int, const void *))0x100efaaf)
#define SEND_PRODUCT ((void (*)(void *, int))0x100f2759)
#define POST_TOUCH ((void (*)(int, const unsigned *, const u16 *))0x100782a7) /* what the touch panel code calls */
#define SET_CLOCK ((int (*)(unsigned))0x100ea30b)
#define PAGE_DATA (*(char **)(*(char **)0x1082bf30 + 0xc))
#define MAP_STATE (*(unsigned char *)0x10b68e0c)  /* what 0x101148fe returns: 3 loading, 4 done */
#define MAP_PART  (*(u16 *)0x10b68e14)
#define TASKS     ((const unsigned char (*)[4])0x10d41e64) /* the 10 entries 0x1015feca waits for */

#ifndef ROW_ONLY /* build_mod.py row: leave out everything that runs at startup */
enum { CALLS = 50, LINES = 14, SLOW_MS = 10 };

/* The functions the main task calls at startup, filled in by build_mod.py. The firmware image is
   READ-ONLY at runtime: writing here faults. */
__attribute__((section(".calls"))) void *const volatile boot_calls[CALLS] = {0}; /* volatile: not zero in the image */

/* Free RAM: mapped writable, above the last variable (0x11d6d758) and the heap, below the page
   tables (0x11f00000). Nothing clears it, so it holds garbage until boot_first ran. */
#define LOG ((struct { unsigned magic, n, ms[CALLS]; } *)0x11e80000)
#define MAGIC 0x4c4f4721

/* Every hooked call lands here with the caller's registers: note the time, go to the real function. */
__attribute__((naked)) void boot_first(void) {
    __asm__("push {r0, r1}\n ldr r0, =0x11e80000\n ldr r1, =0x4c4f4721\n str r1, [r0]\n"
            "movs r1, #0\n str r1, [r0, #4]\n pop {r0, r1}\n b boot_step\n");
}

__attribute__((naked)) void boot_step(void) {
    __asm__("push {r0-r4, lr}\n ldr r0, =0x10235139\n blx r0\n"
            "ldr r4, =0x11e80000\n ldr r1, [r4, #4]\n lsls r2, r1, #2\n adds r3, r2, r4\n"
            "str r0, [r3, #8]\n adds r1, #1\n str r1, [r4, #4]\n"
            "ldr r3, =boot_calls\n ldr r3, [r3, r2]\n mov r12, r3\n"
            "ldr r0, [sp, #20]\n mov lr, r0\n pop {r0-r4}\n add sp, #4\n bx r12\n .ltorg\n");
}

static unsigned took(unsigned i, unsigned now) {
    return (i + 1 < LOG->n ? LOG->ms[i + 1] : now) - LOG->ms[i];
}

/* Replaces the call that starts each redraw of the startup page. */
void boot_draw(int a, int b, int c, int d) {
    char *page = PAGE_DATA;
    u16 *out = (u16 *)(page + 0x18), *end = (u16 *)(page + 0x400);
    unsigned now = TICK(), n = LOG->magic == MAGIC && LOG->n <= CALLS ? LOG->n : 0, i = n, lines = 0, wait = 0;
    for (int t = 0; t < 10; t++)
        if (TASKS[t][0] == 8 || !TASKS[t][1])
            wait |= 1 << t;
    if (page[0x419] > 1)
        page[0x10] = 0; /* from step 2 on: no splash picture behind the log */
    PRINTF(out, end - out, L"%6d  step %d  maps %d/%d  wait %X", now, page[0x419], MAP_STATE, MAP_PART, wait);
    /* the last LINES calls that took a while, and the one running now */
    while (i && lines < LINES)
        if (--i == n - 1 || took(i, now) >= SLOW_MS)
            lines++;
    for (; i < n; i++) {
        while (*out)
            out++;
        if (i == CALLS - 1)
            PRINTF(out, end - out, L"\n%6d  all %d done", LOG->ms[i], CALLS);
        else if (i == n - 1 || took(i, now) >= SLOW_MS)
            PRINTF(out, end - out, L"\n%6d %6d  %X", LOG->ms[i], took(i, now), (int)boot_calls[i] - 1);
    }
    DRAW(a, b, c, d);
}

#endif

/* Settings list: the 7 stock rows, Service, then the stock optional row. */
static const u16 labels[] = {852, 847, 797, 857, 760, 714, 770, 1879, 0x27f};
static void *const pages[] = {
    (void *)0x1009e65b, (void *)0x1009e151, (void *)0x1009ddbd, (void *)0x1009ea03, (void *)0x1009ab03,
    (void *)0x100997bd, (void *)0x1009c92b, 0, (void *)0x1009d4fd};

int settings_list(const u16 **label, void *const **page) {
    int n = SETTINGS(label, page);
    *label = labels;
    *page = pages;
    return n + 1;
}

void settings_open(int how, void *page, int arg) {
    if (page)
        OPEN_PAGE(how, page, arg);
    else
        SET_MODE(3); /* what the 5 s hold on the main menu does */
}

#ifdef TOUCH
/* Touches from the PC: packet 0xf9 with these 10 bytes. Runs only when such a packet arrives, in place
of the stock answer to an 0xf9 that is not the storage command. Answers 0xf9 with one byte, 1 = done. */
struct touch {
    unsigned magic;
    u16 state, x, y; /* 0 down, 1 move, 2 up, 3 up after a move, 4 still down */
};
struct packet {
    unsigned id, length;
    const struct touch *data;
    char sender[];
};

void usb_touch(char *sender, int id) {
    const struct packet *p = (const struct packet *)(sender - sizeof(struct packet));
    const struct touch *t = p->data;
    if (p->length != 10 || t->magic != 0x43554f54) { /* "TOUC" */
        SEND_PRODUCT(sender, id);
        return;
    }
    char *page = *(char **)0x1082bf30;
    unsigned raw[2] = {0, 0};
    /* The calibration page reads the raw values, so it would store a wrong calibration. */
    char ok = t->state <= 4 && t->x < 320 && t->y < 240 && page && *(unsigned *)(page + 8) != 0x100a30db;
    if (ok)
        POST_TOUCH(t->state, raw, &t->x);
    SEND(sender, 0xf9, 1, &ok);
}

/* GPS sends the week number modulo 1024 and this firmware takes it as 1999 to 2019. Called where the first
fix sets the clock, with seconds since 1989-12-31. Right until November 2038. */
int gps_clock(unsigned t) {
    if (t < 946771200) /* 2020-01-01 */
        t += 1024 * 7 * 86400;
    return SET_CLOCK(t);
}
#endif
