/* Runs the PocketJS dashboard (src/lib.rs) on the nüvi. Build it with build.sh. app(seconds): 0 runs until Close is tapped. */
#include "../apps/nuvi.h"
typedef unsigned char u8;

#define LOCAL_TIME ((int (*)(struct date *))0x1006d5ad)         /* 0 if the clock chip is unreadable */
#define BACKLIGHT  ((int (*)(int))0x100df25b)                   /* 0 to 100, not stored */
#define BRIGHTNESS (*(volatile int *)0x10932c58)                /* what BACKLIGHT set last */
#define GPS_STATE  (*(volatile u16 *)0x1092feba)                /* 3 and higher: position known */
#define TOP        0x11950000u                                  /* end of the RAM for programs, see boot.c */
#define STACK      0x20000u                                     /* the layout needs more than the task of the menus has */

struct date { u8 month, day; u16 year, hour; u8 minute, second; };
struct device { int hour, minute, second, day, month, year, gps, up, brightness, down, x, y; };
struct wish { int show, close, brightness, taps; };
extern void dash_start(u8 *heap, unsigned size, const struct device *);
extern void dash_frame(const struct device *, u16 *screen, struct wish *);
extern u8 _bss[], _end[];

unsigned menu_stack;
int seconds, result;
unsigned stats[4];                                              /* frames, drawn, ms for drawn frames, worst ms */

/* enter() runs run() on the stack that ends at sp. leave() ends it from any depth. */
__asm__(".text\n.arm\n.type enter, %function\nenter: push {r4-r11, lr}\n ldr r1, =menu_stack\n str sp, [r1]\n mov sp, r0\n bl run\n"
        ".type leave, %function\nleave: ldr r1, =menu_stack\n ldr sp, [r1]\n pop {r4-r11, lr}\n bx lr\n.ltorg\n.thumb\n");
void enter(unsigned sp);
void leave(void) __attribute__((noreturn));

void dash_fail(unsigned line) {
    result = -(int)line;
    leave();
}

static void look(struct device *d) {
    struct date now;
    struct touch t;
    if (LOCAL_TIME(&now)) {
        d->hour = now.hour, d->minute = now.minute, d->second = now.second;
        d->day = now.day, d->month = now.month, d->year = now.year;
    }
    d->gps = GPS_STATE;
    d->up = TICK() / 1000;
    d->brightness = BRIGHTNESS;
    if (next_touch(&t))                                         /* one per frame, so that a quick tap is not lost */
        d->down = t.state != 2 && t.state != 3, d->x = t.x, d->y = t.y;
}

__attribute__((used)) void run(void) {
    static struct device device;
    static struct wish wish;
    unsigned start = TICK();
    u8 *heap = (u8 *)(((unsigned)_end + 63) & ~63u);
    own_screen();
    look(&device);
    dash_start(heap, TOP - STACK - (unsigned)heap, &device);
    while (!wish.close && (!seconds || TICK() - start < seconds * 1000u)) {
        unsigned from = TICK();
        own_screen();
        look(&device);
        dash_frame(&device, BACK_BUFFER, &wish);
        if (wish.brightness)
            BACKLIGHT(wish.brightness);
        if (wish.show)
            SHOW();
        unsigned ms = TICK() - from;
        stats[0]++;
        if (wish.show) {
            stats[1]++, stats[2] += ms;
            if (ms > stats[3]) stats[3] = ms;
        }
        SLEEP(ms < 32 ? 33 - ms : 1);
    }
    result = wish.taps;
}

int app(int a, int b, int c, int d) {
    for (u8 *p = _bss; p < _end; p++)
        *p = 0;
    seconds = a;
    enter(TOP - 64);
    leave_screen();
    return result;
}
