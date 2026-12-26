/* A creature that lives on kilometers. It eats the distance you drive, climbs with you, remembers new places and sleeps when parked.
   It hatches after the first kilometer and grows with the distance. What you do shapes it: climbing gives horns, driving at night
   stars, many places spots. If it gets hungry it only naps, it never dies. Tap it to pet it.
   It notices when the nüvi was moved while its program was closed, as the crow flies. Saves itself in Garmin/Apps.
   First number: seconds until it ends by itself, 0 for never. Returns the distance it has eaten in meters. */
#include "nuvi.h"
#include "font.h"
#include "arm.h"

enum { STANDING = 70, FULL = 100, DAY = 86400, PLACES = 256, SAVE_MS = 120000, FASTEST = 7000 }; /* cm/s */
enum { EGG, BABY, KID, GROWN, ELDER };
struct creature {
    unsigned magic, number;                                     /* number: of the save, the higher one is newer */
    unsigned born, seen;                                        /* UTC, 0 if the clock was not set */
    unsigned meters, rest, climbed, night;                      /* rest in cm/s x ms, night in meters */
    int food, height, lat, lon, known;                          /* food 0 to 100, height in meters, a full turn is 2^32 */
    unsigned color, petted, places, place[PLACES], check;       /* place: squares of about 2.4 km */
};
#define MAGIC 0x4c494b32
static const u16 *const files[2] = {L"0:/Garmin/Apps/creature1.sav", L"0:/Garmin/Apps/creature2.sav"};
static struct creature me, other;

static unsigned sum(const struct creature *c) {
    unsigned n = 0x9e3779b9;
    for (const unsigned *w = &c->magic; w < &c->check; w++)
        n = (n << 5 | n >> 27) ^ *w;
    return n;
}
static int load(void) { /* two files in turn, so that a crash while writing costs at most the last minutes */
    int found = 0;
    for (int i = 0; i < 2; i++)
        if (load_file(files[i], &other, sizeof other) && other.magic == MAGIC && other.check == sum(&other) && (!found || (int)(other.number - me.number) > 0))
            me = other, found = 1;
    return found;
}
static int save(void) {
    me.number++;
    me.check = sum(&me);
    return save_file(files[me.number & 1], &me, sizeof me);
}

static int bits_of(const float *f) { return *(const int __attribute__((may_alias)) *)f; }
static int scaled(const float *f, unsigned by) { /* float x by, rounded down. 0 if it is over 100,000 or no number */
    int w = bits_of(f), shift = 150 - (w >> 23 & 255);
    unsigned m = (w & 0x7fffff) | 0x800000;
    if (shift < 7 || shift > 55)
        return 0;
    unsigned long long n = (unsigned long long)m * by >> shift;
    return w < 0 ? -(int)n : (int)n;
}
static int turn(const double *d) { /* radians */
    const unsigned __attribute__((may_alias)) *w = (const void *)d;
    int power = (int)(w[1] >> 20 & 2047) - 1023;
    unsigned a = (unsigned long long)(0x80000000 | (w[1] & 0xfffff) << 11 | w[0] >> 21) * 683565276 >> 32;
    a = power >= -1 ? a << (power + 1) : power < -32 ? 0 : a >> -(power + 1);
    return w[1] >> 31 ? -a : a;
}
static unsigned root(unsigned n) {
    unsigned r = 0;
    for (unsigned b = 1 << 15; b; b >>= 1)
        if ((r | b) * (r | b) <= n)
            r |= b;
    return r;
}
static int part_of_equator(int lat) { /* the cosine of the latitude x 256: 1 - x^2/2 + x^4/24 */
    int x = lat >> 16, r = x * 25736 >> 16, q = r * r >> 12;    /* r: radians x 4096 */
    int c = 4096 - q / 2 + (q * q >> 12) / 24 - ((q * q >> 12) * q >> 12) / 720;
    return c < 0 ? 0 : c >> 4;
}
static int apart(int lat, int lon) { /* meters from the last known position, straight */
    int y = (lat - me.lat) >> 12, x = (lon - me.lon) >> 12;     /* 38.2 m */
    if (x > 32000 || x < -32000 || y > 32000 || y < -32000)
        return 1200000;
    x = x * part_of_equator(lat) >> 8;
    return root(x * x + y * y) * 382 / 10;
}

static void blob(int x, int y, int w, int h, unsigned color) { /* an ellipse with these half axes */
    if (w > 0 && h > 0)
        for (int j = -h; j <= h; j++) {
            int half = root((h * h - j * j) * 256) * w / (h * 16);
            box(x - half, y + j, 2 * half + 1, 1, color);
        }
}
static const signed char dots[8][2] = {{-9, -6}, {8, -9}, {-3, -11}, {11, -3}, {-12, 1}, {4, -8}, {13, 3}, {-7, -10}}; /* sixteenths of the body */
static unsigned dim(unsigned c) { return c >> 1 & 0x7bef; }

static int age(void) { return me.meters < 1000 ? EGG : me.meters < 50000 ? BABY : me.meters < 500000 ? KID : me.meters < 5000000 ? GROWN : ELDER; }

static int visit(int lat, int lon) { /* 1 for a place it has not seen. The square follows the latitude only roughly, that is enough */
    unsigned square = (unsigned)(lat >> 18 & 0x3fff) << 14 | (lon >> 18 & 0x3fff);
    square |= 1u << 31;
    for (int i = 0; i < PLACES; i++)
        if (me.place[i] == square)
            return 0;
    me.place[me.places++ % PLACES] = square;
    return 1;
}

struct mood { int asleep, happy, scared, climbing, chewing, night, hop; };

static void draw_creature(int t, const struct mood *m) {
    static const u16 colors[8] = {0x5e7f, 0x7fef, 0xfd6c, 0xfc18, 0xb5ff, 0xffa8, 0x57f4, 0xfbcf};
    unsigned skin = colors[me.color & 7], dark = dim(skin);
    int stage = age(), breath = (t >> (m->asleep ? 6 : 5)) & 15, x = 160;
    breath = breath > 7 ? 15 - breath : breath;                 /* 0 to 7 and back */
    int size = stage == EGG ? 26 : stage == BABY ? 24 : stage == KID ? 34 : 44;
    int jump = m->hop ? (t >> 3 & 31) : 0;
    jump = jump * (31 - jump) / 9;
    int foot = 186, y = foot - size - jump, w = size + (m->asleep ? 6 + breath / 2 : breath / 3), h = size - (m->asleep ? 5 : breath / 3);
    blob(x, foot + 3, w - jump / 3, 4, 0x2965);                 /* shadow */
    if (stage == EGG) {
        int shake = me.meters > 500 && (t >> 9 & 3) == 0 ? (t >> 5 & 1) * 4 - 2 : 0;
        blob(x + shake, foot - 32, 25, 33, dim(skin)), blob(x + shake - 2, foot - 34, 22, 30, 0xf79c);
        for (int i = 0; i < 5; i++)
            blob(x + shake + dots[i][0] * 3 / 2 - 2, foot - 32 + dots[i + 3][0] * 2, 3, 3, skin);
        for (unsigned i = 0; i * 200 < me.meters; i++)          /* cracks */
            box(x + shake - 12 + i * 5, foot - 36 + (i & 1) * 5, 5, 2, 0x4208), box(x + shake - 8 + i * 5, foot - 36, 2, 6, 0x4208);
        return;
    }
    if (me.climbed >= 1000) { /* horns, up to 5 long ones */
        int horns = me.climbed >= 20000 ? 3 : me.climbed >= 5000 ? 2 : 1;
        for (int k = 0; k < horns; k++)
            for (int i = 0; i < 12 + 4 * k; i++)
                for (int side = -1; side < 2; side += 2)
                    blob(x + side * (w / 3 + k * 7 + i / 3), y - h * 7 / 8 + k * 5 - i, 4 - i / 4 > 1 ? 4 - i / 4 : 1, 1, 0xef5b);
    }
    for (int side = -1; side < 2; side += 2) { /* ears, feet, arms */
        blob(x + side * w * 3 / 4, y - h * 3 / 4 + (m->scared ? 6 : 0), w / 5, h / 3, dark);
        blob(x + side * w / 2, foot - jump, w / 4, 4, dark);
        blob(x + side * (w + 1), y + h / 4 - (m->happy ? h / 2 : 0), w / 7 + 1, h / 5, dark);
    }
    blob(x, y, w, h, skin);
    blob(x, y + h / 3, w * 2 / 3, h / 2, (skin >> 1 & 0x7bef) + 0x7bef);
    int spots = me.places > 160 ? 8 : me.places / 20;
    for (int i = 0; i < spots; i++)
        blob(x + dots[i][0] * w / 16, y + dots[i][1] * h / 16, 3 + (i & 1), 3, dark);
    if (me.night >= 50000)
        for (int i = 0; i < 4; i++) {
            int a = x - w / 2 + i * w / 3, b = y + h / 2 + (i & 1) * h / 6;
            if ((t >> 7) + i & 3)
                box(a - 2, b, 5, 1, 0xffe0), box(a, b - 2, 1, 5, 0xffe0);
        }
    int eye = w / 3, look = m->climbing ? -3 : (t >> 10 & 3) - 1, blink = (t & 4095) < 140;
    for (int side = -1; side < 2; side += 2) {
        int ex = x + side * eye, ey = y - h / 5;
        if (m->asleep || blink || m->happy > 1) {
            for (int i = -5; i < 6; i++) /* a closed eye, bent up when it is happy */
                box(ex + i, ey + (m->happy ? i * i / 7 : 3 - i * i / 9), 2, 2, 0x2104);
        } else {
            int r = m->scared ? 8 : 6;
            blob(ex, ey, r, r + 1, 0xffff), blob(ex + (m->climbing ? 0 : look * 2), ey + (m->climbing ? -3 : 1), 3, 4, 0x18c3), box(ex + look, ey - 2, 2, 2, 0xffff);
        }
        blob(x + side * (eye + 8), y + 3, 4, 2, 0xfb2c);
    }
    int my = y + h / 5;
    if (m->asleep)
        box(x - 3, my, 6, 2, 0x4208);
    else if (m->scared)
        blob(x, my + 3, 4, 5, 0x6000);
    else if (m->chewing)
        blob(x, my + 1, 6, 1 + (t >> 7 & 3), 0x6000);
    else
        for (int i = -6; i < 7; i++) /* a smile, or not when it is hungry */
            box(x + i, my + (me.food > 25 ? 3 - i * i / 12 : i * i / 12), 2, 2, 0x4208);
    if (m->asleep)
        for (int i = 0; i < 3; i++) {
            int up = (t / 40 + i * 25) % 75;
            text(x + w + up / 3, y - h / 2 - up, 1 + up / 30, "Z", 0x9d5b);
        }
    if (m->happy)
        for (int i = 0; i < 3; i++) {
            int up = (t / 25 + i * 20) % 60, a = x - 60 + i * 58, b = y - h / 2 - up / 2;
            blob(a - 3, b, 3, 3, 0xf9a6), blob(a + 3, b, 3, 3, 0xf9a6);
            for (int k = 0; k < 6; k++)
                box(a - 5 + k, b + 2 + k, 11 - 2 * k, 1, 0xf9a6);
        }
}

static void draw_world(int t, unsigned way, const struct mood *m) {
    unsigned sky = m->night ? 0x0869 : 0x867e, hill = m->night ? 0x1168 : 0x7e6f, ground = m->night ? 0x1a45 : 0x5d8a;
    box(0, 34, 320, 152, sky);
    if (m->night)
        for (int i = 0; i < 30; i++)
            box(i * 97 % 320, 40 + i * 53 % 80, 1 + (i % 7 == 0), 1 + (i % 7 == 0), (t >> 8) + i & 7 ? 0xffff : 0x7bef);
    else
        for (int i = 0; i < 3; i++) {
            int x = 380 - (int)((way / 40 + t / 200 + i * 150) % 440);
            blob(x, 60 + i * 13, 24, 7, 0xffff), blob(x + 10, 54 + i * 13, 13, 8, 0xffff);
        }
    for (int i = 0; i < 4; i++)
        blob(400 - (int)((way / 8 + i * 130) % 520), 190, 80, 30 + (i & 1) * (m->climbing ? 45 : 16), hill);
    box(0, 186, 320, 22, ground);
    for (int i = 0; i < 9; i++)
        box(330 - (int)((way * 2 + i * 40) % 360), 196 + (i & 1) * 5, 12, 2, m->night ? 0x2b08 : 0x4ce6);
}

static void say(const char *s) {
    if (*s) {
        int w = wide(s, 1) + 12;
        box(160 - w / 2, 40, w, 15, 0xffff), text(166 - w / 2, 44, 1, s, 0x2104);
    }
}

int app(int seconds, int b, int c, int d) {
    static const char *const stages[] = {"EGG", "BABY", "KID", "GROWN", "ELDER"};
    struct touch t;
    struct mood m = {0};
    unsigned start = TICK(), before = start, read = start - 1000, saved = start, still = start, moment = 0, spoken = 0, now_utc = 0, local = 0, eaten = 0;
    int speed = 0, fix = 0, first_fix = 1, level = 0, last_age, dirty = 0;
    const char *words = "";
    if (!load()) {
        UTC_SECONDS(&now_utc);
        me = (struct creature){.magic = MAGIC, .born = now_utc, .seen = now_utc, .food = 60, .color = now_utc ^ now_utc >> 5 ^ start};
        words = "AN EGG. IT NEEDS A KILOMETER", dirty = 1;
    } else if (UTC_SECONDS(&now_utc) && me.seen && now_utc > me.seen && now_utc - me.seen < 3000u * DAY) {
        unsigned away = now_utc - me.seen;
        int hunger = away / (DAY / 12);                         /* full to empty in about 8 days */
        me.food = me.food > hunger ? me.food - hunger : 0;
        words = me.food < 25 ? "HUNGRY. DRIVE A LITTLE?" : away > DAY ? "THERE YOU ARE" : "HELLO AGAIN";
    } else
        words = "HELLO AGAIN";
    spoken = start, last_age = age();
    for (;;) {
        unsigned now = TICK(), ms = now - before;
        before = now;
        own_screen();
        while (next_touch(&t)) {
            if (t.state)
                continue;
            if (t.x > 270 && t.y < 34)
                goto end;
            if (t.y > 60 && t.y < 200) {
                me.petted++, dirty = 1, moment = now, m.happy = 2;
                words = m.asleep ? "ZZZ... HM?" : me.petted % 5 ? "" : "HIHI", spoken = now;
            }
        }
        if (seconds > 0 && now - start >= seconds * 1000u)
            goto end;

        if (speed >= STANDING && ms < 5000) { /* the speed of the last reading counts for the time since the last round */
            me.rest += speed * ms;
            while (me.rest >= 100000) {
                me.rest -= 100000, me.meters++, eaten++, dirty = 1;
                if (m.night) me.night++;
                if (eaten % 1000 == 0 && me.food < FULL) me.food++;
            }
            still = now;
        }
        if (now - read >= 500) {
            float f = 0;
            double at[2];
            read = now;
            if (UTC_SECONDS(&now_utc))
                me.seen = now_utc;
            local = now_utc, TO_LOCAL(&local);
            int hour = local / 3600 % 24;
            m.night = hour >= 21 || hour < 6;
            fix = GPS_STATE >= 3 && GPS_SPEED(&f);
            speed = fix ? scaled(&f, 100) : 0;
            if (speed < STANDING || speed > FASTEST)            /* over 250 km/h is a wrong reading */
                speed = 0;
            if (fix && !GPS_POSITION(at)) {
                int lat = turn(&at[0]), lon = turn(&at[1]);
                if (first_fix && me.known) { /* moved while the program was closed */
                    unsigned gone = apart(lat, lon);
                    if (gone > 1000) {
                        me.meters += gone, me.food = me.food + gone / 1000 > FULL ? FULL : me.food + gone / 1000;
                        words = gone >= 1200000 ? "SO FAR AWAY" : "WE TRAVELLED WHILE I SLEPT", spoken = now, m.happy = 1, moment = now;
                    }
                }
                first_fix = 0;
                if ((speed || !me.known) && visit(lat, lon) && me.places > 1)
                    words = "OH? I DO NOT KNOW THIS PLACE", spoken = now, m.happy = 1, moment = now;
                me.lat = lat, me.lon = lon, me.known = dirty = 1;
                if (speed && GPS_ELEVATION(&f)) { /* counts steps of 10 m, because the height of a GPS wanders */
                    int height = scaled(&f, 1);
                    if (!level || height < me.height) {
                        if (!level || me.height - height >= 10) me.height = height, m.climbing = 0;
                        level = 1;
                    } else if (height - me.height >= 10) {
                        if (height - me.height < 100) me.climbed += height - me.height, m.climbing = 1;
                        me.height = height;
                    }
                }
            }
        }
        if (m.happy && now - moment > 2500)
            m.happy = 0;
        m.asleep = !m.happy && now - still > 60000;
        m.scared = speed > 3900;                                /* 140 km/h */
        m.chewing = speed && eaten % 1000 < 150;
        m.hop = speed > 0 && age() != EGG;
        if (!speed) m.climbing = 0;
        if (m.scared) words = "TOO FAST", spoken = now;
        if (age() != last_age)
            last_age = age(), words = last_age == BABY ? "IT HATCHED" : "I HAVE GROWN", spoken = now, m.happy = 2, moment = now, saved = now - SAVE_MS;
        if (now - spoken > 5000)
            words = "";
        if (dirty && now - saved >= SAVE_MS)
            save(), saved = now, dirty = 0;

        char s[12], *p, *end = s + 11;
        *end = 0;
        draw_world(now, me.meters * 8 + me.rest / 12500, &m);
        draw_creature(now, &m);
        say(words);
        box(0, 0, 320, 34, 0x2124), box(270, 0, 50, 34, 0xc800), text(287, 7, 3, "X", 0xffff);
        text(8, 10, 2, stages[last_age], 0xffff);
        text(84, 6, 1, "FOOD", 0x9d5b), box(84, 17, 104, 10, 0x0000);
        box(86, 19, me.food, 6, me.food > 25 ? 0x57ea : 0xfd20);
        if (!fix)
            text(200, 13, 1, "NO GPS", 0xfd20);
        box(0, 208, 320, 32, 0x2124);
        p = digits(end, me.meters / 100 % 10, 1), *--p = '.', p = digits(p, me.meters / 1000, 1);
        text(8, 212, 1, "KM EATEN", 0x9d5b), text(8, 223, 2, p, 0xffff);
        text(122, 212, 1, "CLIMBED M", 0x9d5b), text(122, 223, 2, digits(end, me.climbed, 1), 0xffff);
        text(206, 212, 1, "PLACES", 0x9d5b), text(206, 223, 2, digits(end, me.places, 1), 0xffff);
        text(264, 212, 1, "DAYS", 0x9d5b), text(264, 223, 2, digits(end, me.born && me.seen > me.born ? (me.seen - me.born) / DAY : 0, 1), 0xffff);
        SHOW();
        ms = TICK() - now;
        SLEEP(ms < 60 ? 66 - ms : 5);
    }
end:
    if (dirty)
        save();
    leave_screen();
    return me.meters;
}
