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
#define GET_CLOCK ((int (*)(unsigned *))0x100ea2c9) /* 0 if the clock chip is unreadable */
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

#ifdef APPS
static int start_file(void);
#else
#define start_file() 1
#endif

void settings_open(int how, void *page, int arg) {
    if (page)
        OPEN_PAGE(how, page, arg);
    else if (start_file())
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

#ifdef DISPLAY
/* The PC as the owner of the screen. It writes pixels into the buffer that is shown. The menus keep drawing into the
other one, but are not shown until the PC lets go or stays silent for 3 s. Touches wait here until the PC's next packet. */
#define SCRN      0x4e524353 /* "SCRN" */
#define BUFFERS   ((char *const *)0x103c4070) /* [0] and [5] */
#define DRAWN     (*(char *volatile *)0x10932c60) /* the buffer that the menus draw into */
#define SHOW      ((void (*)(void *, void *))0x100df1d3)
#define COPY      ((void (*)(void *, const void *, unsigned))0x10228538)
#define POST_PAGE ((void (*)(void *, int))0x100770fb)
#define PAGE      (*(char *volatile *)0x1082bf30)
enum { SCREEN = 320 * 240 * 2, HELD = 8 };
struct pc {
    unsigned magic, last, in, out;
    u16 touch[HELD][3];
};
#define PC ((volatile struct pc *)0x11e82000) /* free RAM, see LOG */
#define SECOND __attribute__((section(".calls"), noinline)) /* the space that the startup log uses in its own build */

SECOND static int pc_owns(void) {
    return PC->magic == SCRN && TICK() - PC->last < 3000;
}

static void pc_release(void) {
    PC->magic = 0;
    POST_PAGE(PAGE, 0x73); /* draw, so the menus show up again */
}

/* Replaces the only call that shows what the menus have drawn. */
void menu_show(void *drawn, void *from) {
    if (!pc_owns())
        SHOW(drawn, from);
}

/* Replaces the calls of the touch panel code. */
SECOND void panel_touch(int state, const unsigned *raw, const u16 *at) {
    if (PC->magic != SCRN) {
        POST_TOUCH(state, raw, at);
    } else if (!pc_owns()) {
        if (state == 2 || state == 3) /* the PC is gone: the first tap only brings the menus back */
            pc_release();
    } else if (PC->in - PC->out < HELD) {
        volatile u16 *t = PC->touch[PC->in % HELD];
        t[0] = state, t[1] = at[0], t[2] = at[1];
        PC->in++;
    }
}

/* "SCRN", u32 offset in the screen, pixels. Offset 0xffffffff lets go. The answer: u8 done, u8 n, n touches. */
SECOND static void pc_draw(char *sender, const unsigned *data, unsigned length) {
    u16 answer[1 + 3 * HELD];
    unsigned offset = data[1], n = 0;
    answer[0] = 0;
    length -= 8;
    if (offset == ~0u) {
        if (PC->magic == SCRN)
            pc_release();
        answer[0] = 1;
    } else if (offset <= SCREEN && length <= SCREEN - offset && PAGE && *(unsigned *)(PAGE + 8) != 0x100a30db) {
        if (!pc_owns())
            PC->in = PC->out = 0;
        PC->last = TICK();
        PC->magic = SCRN;
        *(volatile char *)0x10836401 = 1; /* the panel may report the next movement; the menus do this in 0x100781e0 */
        COPY(BUFFERS[DRAWN == BUFFERS[0] ? 5 : 0] + offset, data + 2, length);
        for (; PC->out != PC->in; n++, PC->out++)
            for (int i = 0; i < 3; i++)
                answer[1 + 3 * n + i] = PC->touch[PC->out % HELD][i];
        answer[0] = 1 | n << 8;
    }
    SEND(sender, 0xf9, 2 + 6 * n, answer);
}
#endif

#ifdef APPS
/* Programs from the PC. They live in the RAM that the firmware reserves for the program of a voice, which reads out street
names. Nothing is stored: a restart removes them. */
#define LOAD      0x44414f4c /* "LOAD", u32 offset, bytes. The answer: u8 done */
#define CALL      0x4c4c4143 /* "CALL", u32 function, 4 arguments. The answer: u8 1, before it runs */
#define PEEK      0x4b454550 /* "PEEK", u32 address, u32 size up to 1024. The answer: the bytes */
#define PROGRAM   ((char *)0x11651000)
#define CLEAN     ((void (*)(void))0x1023278c) /* data cache to memory */
#define FORGET    ((void (*)(void))0x10232ae0) /* empties the instruction cache */
#define UI_STEP   ((void (*)(int))0x100a831b)
enum { PROGRAM_SIZE = 0x2ff000 };
struct job {
    unsigned magic, asked;
    unsigned (*run)(unsigned, unsigned, unsigned, unsigned);
    unsigned arg[4], result, done; /* the PC reads the last two with PEEK */
};
#define JOB ((volatile struct job *)0x11e83000) /* free RAM, see LOG */

SECOND static unsigned start(unsigned (*run)(unsigned, unsigned, unsigned, unsigned), const unsigned *arg) {
    CLEAN();
    FORGET();
    unsigned result = run(arg[0], arg[1], arg[2], arg[3]);
    POST_PAGE(PAGE, 0x73); /* draw */
    return result;
}

/* Replaces a call in the loop of the task that runs the pages, because only that task may change pages and draw. */
SECOND void ui_step(int state) {
    if (JOB->magic == CALL) {
        JOB->magic = 0; /* first, so a crash does not repeat after the restart */
        if (TICK() - JOB->asked < 2000) {
            JOB->result = start(JOB->run, (const unsigned *)JOB->arg);
            JOB->done++;
        }
    }
    UI_STEP(state);
}

/* The Service row runs a program from the internal storage, if there is one. The menus keep working when it is missing or
returns 1: then the service menu opens as usual. This already runs in the task of the pages. */
static const u16 start_path[] __attribute__((section(".calls.path"))) = L"0:/Garmin/start.bin";

static int start_file(void) {
    void *file;
    if (((int (*)(const u16 *, int, void **))0x100c60c7)(start_path, 1, &file))
        return 1;
    int size = ((int (*)(void *, void *, int))0x100c5f95)(file, PROGRAM, PROGRAM_SIZE);
    ((void (*)(void *))0x100c5f35)(file);
    return size <= 0 || start((void *)(PROGRAM + 1), (const unsigned *)0x1023de78) == 1; /* 16 zero bytes: no arguments */
}

static int app_packet(char *sender, const unsigned *data, unsigned length) {
    char ok = 1;
    if (data[0] == PEEK && length == 12 && data[2] <= 1024) {
        SEND(sender, 0xf9, data[2], (const void *)data[1]);
        return 1;
    }
    if (data[0] == LOAD) { /* length is at least 8 here */
        length -= 8;
        ok = data[1] <= PROGRAM_SIZE && length <= PROGRAM_SIZE - data[1];
        if (ok)
            COPY(PROGRAM + data[1], data + 2, length);
    } else if (data[0] == CALL && length == 24) {
        COPY((void *)&JOB->run, data + 1, 20);
        JOB->asked = TICK();
        JOB->magic = CALL;
        POST_PAGE(PAGE, 0x73); /* wakes the task */
    } else {
        return 0;
    }
    SEND(sender, 0xf9, 1, &ok);
    return 1;
}
#endif

void usb_touch(char *sender, int id) {
    const struct packet *p = (const struct packet *)(sender - sizeof(struct packet));
    const struct touch *t = p->data;
#ifdef DISPLAY
    if (p->length >= 8 && t->magic == SCRN) {
        pc_draw(sender, (const unsigned *)t, p->length);
        return;
    }
#endif
#ifdef APPS
    if (p->length >= 8 && app_packet(sender, (const unsigned *)t, p->length))
        return;
#endif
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
#ifdef CLOCK
    /* Without a fix this is the time of the GPS module's own clock. It is wrong after the module lost power, and then long
    ago. The nüvi's clock can only be behind: after a power-off it goes on from the time when it was last set. */
    unsigned now;
    if (*(volatile u16 *)0x1092feba < 3 && GET_CLOCK(&now) && t <= now)
        return 1;
#endif
    return SET_CLOCK(t);
}
#endif
