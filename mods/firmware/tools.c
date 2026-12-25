/* More entries at the end of the Tools menu: "Drive Recorder" opens the hidden page 92, and every program in Garmin/Apps on the
internal storage and on the SD card gets an entry with its file name. A program is a .bin file, see mods/apps and mods/pocketjs.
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
#define OPEN_DIR  ((int (*)(const u16 *, int, void **))0x100c63b7)
#define NEXT      ((int (*)(void *, struct entry *))0x100c631b)
#define CLOSE_DIR ((void (*)(void *))0x100c61f1)
#define TEXT      ((const u16 *(*)(void *))0x101ad621)  /* locks the memory of a name */
#define UNLOCK    ((void (*)(void *))0x101adc3d)
#define FREE      ((void (*)(void **))0x101ad6c7)
#define CLEAN     ((void (*)(void))0x1023278c) /* data cache to memory */
#define FORGET    ((void (*)(void))0x10232ae0) /* empties the instruction cache */
#define PROGRAM   0x11651000                   /* as in boot.c */
#define PROGRAMS  ((struct program *)0x11e84000)        /* RAM that nothing else uses */
enum { STOCK = 7, PROGRAM_SIZE = 0x2ff000, TAP = 4, MOST = 16, PATH = 64, NAME = 20, FOLDER = 15 };
struct entry { char flags[12]; void *name; };
struct program { u16 path[PATH], name[NAME]; };

static const u16 recorder[] = L"Drive Recorder", folder[] = L"0:/Garmin/Apps/", ending[] = L".bin";

/* Adds the programs of one drive behind the first n -> their new number. */
static int find(int drive, int n) {
    void *dir;
    struct entry e;
    u16 path[FOLDER + 1];
    for (int i = 0; i <= FOLDER; i++)
        path[i] = folder[i];
    path[0] += drive;
    if (OPEN_DIR(path, 1, &dir))
        return n;
    while (n < MOST && !NEXT(dir, &e)) {
        const u16 *file = TEXT(e.name);
        struct program *p = &PROGRAMS[n];
        int length = 0, same = 0;
        while (file[length])
            length++;
        while (same < 4 && length > 4 && (file[length - 4 + same] | (same ? 0x20 : 0)) == ending[same])
            same++;
        if (same == 4 && file[0] != '.' && length < PATH - FOLDER) { /* Macs write ._ files to SD cards */
            for (int i = 0; i < FOLDER; i++)
                p->path[i] = path[i];
            for (int i = 0; i <= length; i++)
                p->path[FOLDER + i] = file[i];
            for (int i = 0; i < NAME; i++)
                p->name[i] = i < length - 4 && i < NAME - 1 ? file[i] : 0;
            n++;
        }
        UNLOCK(e.name);
        FREE(&e.name);
    }
    CLOSE_DIR(dir);
    return n;
}

/* Replaces the calls that fill the four buttons after scrolling. */
void tools_show(void) {
    SHOW();
    struct tools *t = DATA;
    for (int i = 0; i < 4; i++) {
        struct button *b = &t->button[i];
        int n = t->row * 2 + i;
        b->own_text = n >= STOCK && n < t->entries;
        if (b->own_text) {
            b->text = n == STOCK ? recorder : PROGRAMS[n - STOCK - 1].name;
            b->icon = n == STOCK ? 337 : 330; /* route with flags, theater masks */
        }
    }
}

/* Replaces the call that fills the menu when the page opens. */
void tools_build(void) {
    BUILD();
    struct tools *t = DATA;
    t->entries = STOCK + 1 + find(1, find(0, 0));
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
    } else if (!OPEN(PROGRAMS[n - STOCK - 1].path, 1, &file)) {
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
