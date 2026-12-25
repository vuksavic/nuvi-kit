/* Two more entries at the end of the Tools menu: "Drive Recorder" opens the hidden page 92, "Game" runs the program
Garmin/start.bin from the internal storage. Without that file there is no Game entry.
The page has memory for exactly 7 entries, with their number right behind them. So the stock code keeps handling its 7, and
this code writes ours straight into the four buttons on the screen. */
typedef unsigned short u16;
struct button { const u16 *text; u16 name, icon; char a, own_text, b[2]; };
struct tools { struct button button[4]; char c[0x50]; int entries, row, last_row; };
#define PAGE      (*(char *volatile *)0x1082bf30)
#define DATA      (*(struct tools **)(PAGE + 0xc))
#define BUILD     ((void (*)(void))0x100a3db9)
#define SHOW      ((void (*)(void))0x100a3bef)
#define HIT       ((int (*)(void *))0x10070785)
#define OPEN_PAGE ((void (*)(int, void *, int))0x10076d51)
#define POST_PAGE ((void (*)(char *, int))0x100770fb)
#define OPEN      ((int (*)(const u16 *, int, void **))0x100c60c7)
#define READ      ((int (*)(void *, void *, int))0x100c5f95)
#define CLOSE     ((void (*)(void *))0x100c5f35)
#define CLEAN     ((void (*)(void))0x1023278c) /* data cache to memory */
#define FORGET    ((void (*)(void))0x10232ae0) /* empties the instruction cache */
#define PROGRAM   0x11651000                   /* as in boot.c */
enum { STOCK = 7, PROGRAM_SIZE = 0x2ff000, TAP = 4 };

static const u16 file_name[] = L"0:/Garmin/start.bin";
static const u16 recorder[] = L"Drive Recorder", game[] = L"Game";

/* Replaces the calls that fill the four buttons after scrolling. */
void tools_show(void) {
    SHOW();
    struct tools *t = DATA;
    for (int i = 0; i < 4; i++) {
        struct button *b = &t->button[i];
        int n = t->row * 2 + i;
        b->own_text = n >= STOCK && n < t->entries;
        if (b->own_text) {
            b->text = n == STOCK ? recorder : game;
            b->icon = n == STOCK ? 337 : 330; /* route with flags, theater masks */
        }
    }
}

/* Replaces the call that fills the menu when the page opens. */
void tools_build(void) {
    void *file;
    BUILD();
    struct tools *t = DATA;
    t->entries = STOCK + 1;
    if (!OPEN(file_name, 1, &file)) {
        CLOSE(file);
        t->entries++;
    }
    t->last_row = (t->entries + 1) / 2 - 2;
    tools_show();
}

/* Replaces the call that says what a touch hit. For our entries the stock code gets a result that it ignores; its low byte,
which it stores, stays a tap. */
int tools_hit(void *event) {
    int hit = HIT(event), button = PAGE[0x42], n = DATA->row * 2 + button;
    void *file;
    if (hit != TAP || button > 3 || n < STOCK || n >= DATA->entries)
        return hit;
    if (n == STOCK) {
        OPEN_PAGE(0, (void *)0x1008c899, 0);
    } else if (!OPEN(file_name, 1, &file)) {
        int size = READ(file, (void *)PROGRAM, PROGRAM_SIZE);
        CLOSE(file);
        if (size > 0) {
            CLEAN();
            FORGET();
            ((int (*)(int, int, int, int))(PROGRAM + 1))(0, 0, 0, 0);
        }
        POST_PAGE(PAGE, 0x73); /* draw */
    }
    return 0x100 | TAP;
}
