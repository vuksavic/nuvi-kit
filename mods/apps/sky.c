/* The sky above you, now: stars, constellations, Sun, Moon and planets. Hold it over your head, the top is where the car drives,
   or north while it stands. Tap something for its name, direction and height in degrees. Drag sideways to turn the time by hours,
   up and down by days. First number: seconds until it ends by itself, 0 for never. Returns what was tapped last, see pick(). */
#include "nuvi.h"
#include "font.h"
#include "arm.h"
#include "sky_data.h"

enum { CX = 120, CY = 112, R = 106, NOTHING = -1, DAY = 86400 };
struct place { unsigned magic, lat, lon, check; };              /* a full turn is 2^32 */
#define PLACE L"0:/Garmin/Apps/place.sav"
#define MAGIC 0x59414c50

static int st, ct, sp, cp, sh, ch;                              /* sine and cosine of star time, latitude, heading */
static int bodies[BODIES][3], dated;                            /* dated: the tables cover this day */

static int sin_of(unsigned a) { /* of 32767 */
    unsigned r = a >> 30 & 1 ? ~(a << 2) : a << 2;
    int i = r >> 24, f = r >> 16 & 255, v = (sine[i] * (256 - f) + sine[i + 1] * f) >> 8;
    return a >> 31 ? -v : v;
}
static int cos_of(unsigned a) { return sin_of(a + 0x40000000); }

static unsigned high(unsigned a, unsigned b) { return (unsigned long long)a * b >> 32; }

static unsigned turn(unsigned digits, int power, int negative) { /* radians: digits x 2^(power - 31) */
    unsigned a = high(digits, 683565276);                       /* 2^32 / 2 pi */
    a = power + 1 >= 0 ? a << (power + 1) : power < -32 ? 0 : a >> -(power + 1);
    return negative ? -a : a;
}
static unsigned turn_double(const double *d) {
    const unsigned __attribute__((may_alias)) *w = (const void *)d;
    return turn(0x80000000 | (w[1] & 0xfffff) << 11 | w[0] >> 21, (int)(w[1] >> 20 & 2047) - 1023, w[1] >> 31);
}
static int bits_of(const float *f) { return *(const int __attribute__((may_alias)) *)f; }
static unsigned turn_float(const float *f) {
    unsigned w = bits_of(f);
    return turn(0x80000000 | (w & 0x7fffff) << 8, (int)(w >> 23 & 255) - 127, w >> 31);
}

static unsigned root(unsigned n) {
    unsigned r = 0;
    for (unsigned b = 1 << 15; b; b >>= 1)
        if ((r | b) * (r | b) <= n)
            r |= b;
    return r;
}

/* A direction in the sky -> v[0] right, v[1] top (both on the screen), v[2] up, v[3] east, v[4] north */
static void look(int x, int y, int z, int *v) {
    int south = (x * ct + y * st) >> 15, east = (y * ct - x * st) >> 15;
    int north = (z * cp - south * sp) >> 15;
    v[2] = (south * cp + z * sp) >> 15;
    v[0] = -((east * ch - north * sh) >> 15);                   /* the sky from below: east is left when north is on top */
    v[1] = (north * ch + east * sh) >> 15;
    v[3] = east, v[4] = north;
}
static int spot(const int *v, int *x, int *y) { /* 0 below the horizon */
    if (v[2] <= 0)
        return 0;
    *x = CX + v[0] * R / (32768 + v[2]), *y = CY - v[1] * R / (32768 + v[2]);
    return 1;
}

static void disc(int x, int y, int r, unsigned color) {
    for (int j = -r; j <= r; j++) {
        int half = root(r * r + r - j * j);
        box(x - half, y + j, 2 * half + 1, 1, color);
    }
}
static void ring(int x, int y, int r, unsigned color) {
    for (unsigned a = 0; a < 64; a++)
        box(x + sin_of(a << 26) * r / 32767, y + cos_of(a << 26) * r / 32767, 1, 1, color);
}
static void line(int x, int y, int to_x, int to_y, unsigned color) {
    int dx = to_x > x ? to_x - x : x - to_x, dy = to_y > y ? to_y - y : y - to_y, e = dx - dy;
    for (;;) {
        if (x >= 0 && x < 320 && y >= 0 && y < 240)
            BACK_BUFFER[y * 320 + x] = color;
        if (x == to_x && y == to_y)
            return;
        int twice = 2 * e;
        if (twice > -dy) e -= dy, x += to_x > x ? 1 : -1;
        if (twice < dx) e += dx, y += to_y > y ? 1 : -1;
    }
}
static unsigned mix(int r, int g, int b) { return (r & 0xf8) << 8 | (g & 0xfc) << 3 | b >> 3; }

static void set_time(unsigned utc, const struct place *here, unsigned heading) {
    int day = (int)(utc / DAY) - FIRST_DAY, second = utc % DAY;
    unsigned star_time = SIDEREAL_ZERO + utc / DAY * 11759231u + second * 49846u + here->lon;
    st = sin_of(star_time), ct = cos_of(star_time), sp = sin_of(here->lat), cp = cos_of(here->lat), sh = sin_of(heading), ch = cos_of(heading);
    dated = day >= 0 && day < DAYS;
    for (int b = 0; dated && b < BODIES; b++) {
        int step = body_step[b], t = (day % step * 2700 + second / 32) * 4096 / (step * 2700);
        const short *at = &body_at[(body_start[b] + day / step) * 3];
        for (int i = 0; i < 3; i++) { /* a curve through four days */
            int p = at[i], q = at[i + 3], r = at[i + 6], s = at[i + 9];
            int k = (3 * (q - r) + s - p) * t >> 12;
            k = (2 * p - 5 * q + 4 * r - s + k) * t >> 12;
            bodies[b][i] = q + ((r - p + k) * t >> 13);
        }
    }
}
static void look_body(int b, int *v) {
    look(bodies[b][0], bodies[b][1], bodies[b][2], v);
    if (b == 1)
        v[2] -= 543;                                            /* we stand 1/60 of the way to the Moon off the middle of the Earth */
}

static void draw_moon(int x, int y, const int *moon, const int *sun) {
    int dot = 0, r = 7, a, b;
    for (int i = 0; i < 3; i++)
        dot += bodies[0][i] * bodies[1][i] >> 15;
    a = sun[0] - (moon[0] * dot >> 15), b = -(sun[1] - (moon[1] * dot >> 15)); /* the way to the Sun on the screen */
    a >>= 4, b >>= 4;
    int size = root(a * a + b * b);
    for (int j = -r; j <= r; j++)
        for (int i = -r; i <= r; i++) {
            if (i * i + j * j > r * r + r || !size)
                continue;
            int along = (i * a + j * b) * 64 / size, across = (j * a - i * b) / size, edge = (r * r + 6 - across * across) * 4096;
            int lit = along > (edge > 0 ? (dot >> 5) * (int)root(edge) >> 10 : 0);
            box(x + i, y + j, 1, 1, lit ? 0xffbb : 0x3a09);
        }
}

static void draw_sky(int with_lines) {
    static const u16 colors[4] = {0xaeff, 0xffff, 0xff36, 0xfd8c}, body_color[BODIES] = {0xffe0, 0, 0xbdd7, 0xffff, 0xfb08, 0xff16, 0xf6ac};
    int v[5], w[5], x, y, sun[5] = {0, 0, -32767}, bright;
    if (dated)
        look_body(0, sun);
    bright = sun[2] < -10000 ? 0 : sun[2] > 2000 ? 256 : (sun[2] + 10000) * 256 / 12000; /* dark from 18 degrees below the horizon */
    unsigned sky = mix(4 + (70 * bright >> 8), 8 + (130 * bright >> 8), 28 + (190 * bright >> 8));
    box(0, 0, 320, 240, 0x0000);
    disc(CX, CY, R, sky);
    ring(CX, CY, R + 1, 0x7bef);

    if (with_lines)
        for (int i = 1; i < POINTS; i++) {
            const short *p = &line_at[i * 4], *q = p - 4;
            int a, b;
            if (p[3])
                continue;
            look(q[0], q[1], q[2], v), look(p[0], p[1], p[2], w);
            if (spot(v, &x, &y) && spot(w, &a, &b))
                line(x, y, a, b, mix(40 + (60 * bright >> 8), 60 + (100 * bright >> 8), 110 + (110 * bright >> 8)));
        }
    for (int i = 0; i < STARS; i++) { /* the brightest first */
        int light = star_light[i];                              /* magnitude x 10 + 20 */
        if (light > 70 - (60 * bright >> 8))                    /* daylight hides the faint ones */
            break;
        look(star_at[i * 3], star_at[i * 3 + 1], star_at[i * 3 + 2], v);
        if (!spot(v, &x, &y))
            continue;
        unsigned c = colors[star_color[i]];
        if (light < 25)
            disc(x, y, 1, c), box(x - 2, y, 5, 1, c), box(x, y - 2, 1, 5, c);
        else if (light < 38)
            disc(x, y, 1, c);
        else if (light < 50)
            box(x, y, 2, 2, c);
        else
            box(x, y, 1, 1, light < 60 ? c : (c >> 1 & 0x7bef));
    }
    for (int b = BODIES - 1; dated && b >= 0; b--) {
        look_body(b, v);
        if (!spot(v, &x, &y))
            continue;
        if (b == 0)
            disc(x, y, 8, body_color[0]);
        else if (b == 1)
            draw_moon(x, y, v, sun);
        else
            disc(x, y, 2, body_color[b]), ring(x, y, 5, body_color[b]);
    }
    for (int i = 0; i < 4; i++) { /* the four directions: right, top on the screen as in look() */
        static const signed char way[4][2] = {{0, 1}, {1, 0}, {0, -1}, {-1, 0}};
        int right = -(way[i][0] * ch - way[i][1] * sh), top = way[i][1] * ch + way[i][0] * sh;
        text(CX + right * (R - 9) / 32767 - 5, CY - top * (R - 9) / 32767 - 7, 2, i == 0 ? "N" : i == 1 ? "E" : i == 2 ? "S" : "W", i ? 0x9d5b : 0xfb08);
    }
}

/* What is near this point: 0-6 Sun, Moon and planets, 100 and more a star, 1000 and more a constellation. v gets where it is. */
static int pick(int tx, int ty, int *v) {
    int best = NOTHING, near = 15 * 15, x, y, w[5];
    for (int i = 0; i < BODIES + NAMED + FIGURES; i++) {
        int star = i - BODIES, figure = star - NAMED;
        if ((i == BODIES || figure == 0) && best != NOTHING)    /* a planet wins over a star, a star over a constellation */
            break;
        if (i < BODIES) {
            if (!dated)
                continue;
            look_body(i, w);
        } else {
            const short *at = figure >= 0 ? &figure_at[figure * 3] : &star_at[named_star[star] * 3];
            look(at[0], at[1], at[2], w);
        }
        if (figure == 0)
            near = 45 * 45;
        if (!spot(w, &x, &y))
            continue;
        int d = (x - tx) * (x - tx) + (y - ty) * (y - ty);
        if (d < near) {
            near = d, best = i < BODIES ? i : figure >= 0 ? 1000 + figure : 100 + star;
            for (int k = 0; k < 5; k++)
                v[k] = w[k];
        }
    }
    return best;
}

static int height(int up) { /* degrees */
    int a = 0;
    while (a < 90 && sin_of((a * 2 + 1) * 5965232u) < up)       /* half degrees */
        a++;
    return a;
}

static void date_text(unsigned days, char *to) { /* since 1989-12-31 -> "26 DEC" and the year behind the zero */
    static const char names[] = "JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC", lengths[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    int year = 1989, month = 11, day = 30, n;
    for (day += days;; day -= n) {
        n = lengths[month] + (month == 1 && year % 4 == 0);
        if (day < n)
            break;
        if (++month == 12)
            month = 0, year++, day += 0;
    }
    char *p = digits(to + 2, day + 1, 2);
    p[2] = ' ', p[3] = names[month * 3], p[4] = names[month * 3 + 1], p[5] = names[month * 3 + 2], p[6] = 0;
    digits(to + 11, year, 4), to[11] = 0;
}

static unsigned mark(const struct place *p) { return p->magic ^ p->lat ^ p->lon * 3; }

int app(int seconds, int b, int c, int d) {
    static struct place here, kept;
    struct touch t;
    unsigned start = TICK(), drawn = 0, heading = 0, now = 0, local = 0, saved = 0;
    int shift = 0, lines = 1, picked = NOTHING, fresh = 1, down = 0, moved = 0, from_x = 0, from_y = 0, from_shift = 0, where[5] = {0}, fix = 0;
    int clock = UTC_SECONDS(&now);
    local = now, TO_LOCAL(&local);
    if (load_file(PLACE, &kept, sizeof kept) && kept.magic == MAGIC && kept.check == mark(&kept))
        here = kept, saved = 1;
    else                                                        /* no idea yet: 45 north, and the middle of the time zone */
        here.lat = 0x20000000, here.lon = (int)(local - now) / 60 * 2982616;
    for (;;) {
        own_screen();
        while (next_touch(&t)) {
            if (t.state == 0) {
                down = 1, moved = 0, from_x = t.x, from_y = t.y, from_shift = shift;
                if (t.x > 280 && t.y < 40)
                    goto end;
                if (t.x > 236 && t.y >= 40) {
                    if (t.y > 190) lines = !lines, fresh = 1;
                    else if (t.y > 140) shift = 0, picked = NOTHING, fresh = 1;
                    down = 0;
                }
            } else if (down) {
                int dx = t.x - from_x, dy = t.y - from_y;
                if (dx * dx + dy * dy > 64)
                    moved = 1;
                if (moved)
                    shift = from_shift + dx * 240 - dy / 3 * DAY, picked = NOTHING, fresh = 1;
                if (t.state == 2 || t.state == 3) {
                    if (!moved)
                        picked = pick(t.x, t.y, where), fresh = 1;
                    down = 0;
                }
            }
        }
        unsigned ticks = TICK();
        if (seconds > 0 && ticks - start >= seconds * 1000u)
            goto end;
        if (fresh || ticks - drawn >= 5000 || fix != (GPS_STATE >= 3)) {
            double at[2];
            float speed = 0, course;
            fix = GPS_STATE >= 3 && !GPS_POSITION(at);
            if (fix) {
                here.lat = turn_double(&at[0]), here.lon = turn_double(&at[1]);
                if (!saved || here.lat - kept.lat + (1 << 23) > 1 << 24 || here.lon - kept.lon + (1 << 23) > 1 << 24) { /* 0.7 degrees */
                    kept = here, kept.magic = MAGIC, kept.check = mark(&kept), saved = 1;
                    save_file(PLACE, &kept, sizeof kept);
                }
                if (GPS_SPEED(&speed) && bits_of(&speed) > 0x40400000 && GPS_HEADING(&course)) /* 3 m/s */
                    heading = turn_float(&course);
            }
            clock = UTC_SECONDS(&now);
            local = now, TO_LOCAL(&local);
            unsigned utc = now + shift, shown = local + shift;
            set_time(utc, &here, heading);
            draw_sky(lines);

            char s[16], *p;
            int side = 244;
            box(280, 0, 40, 34, 0xc800), text(293, 7, 3, "X", 0xffff);
            date_text(shown / DAY, s);
            text(side, 62, 2, s, clock ? 0xffff : 0xfd20), text(side, 82, 2, s + 7, clock ? 0xffff : 0xfd20);
            s[5] = 0, p = digits(s + 5, shown / 60 % 60, 2), *--p = ':', digits(p, shown / 3600 % 24, 2);
            text(side, 42, 2, s, shift ? 0xffe0 : 0xffff);
            s[7] = 0;
            int lat = (int)high(here.lat + 0x40000000 + 5965232, 360) - 90, lon = (int)high(here.lon + 0x80000000 + 5965232, 360) - 180;
            text(side, 106, 1, fix ? "HERE" : saved ? "LAST PLACE" : "NO GPS:GUESS", fix ? 0x9d5b : 0xfd20);
            s[4] = 0, s[3] = lat < 0 ? 'S' : 'N', text(side, 118, 2, digits(s + 3, lat < 0 ? -lat : lat, 1), 0x9d5b);
            s[5] = 0, s[4] = lon < 0 ? 'W' : 'E', text(side + 40, 118, 1, digits(s + 4, lon < 0 ? -lon : lon, 1), 0x9d5b);
            if (shift)
                box(side, 146, 72, 34, 0x31ec), text(side + 19, 156, 2, "NOW", 0xffff);
            box(side, 194, 72, 28, lines ? 0x31ec : 0x18e5), text(side + 7, 201, 2, "LINES", 0xffff);
            if (picked != NOTHING) {
                int x, y, e = where[3], n = where[4], ae = e < 0 ? -e : e, an = n < 0 ? -n : n;
                const char *name = picked >= 1000 ? figure_name[picked - 1000] : picked >= 100 ? star_name[picked - 100] : body_name[picked];
                if (spot(where, &x, &y))
                    ring(x, y, 10, 0xffe0);
                text(4, 224, 2, name, 0xffe0);
                p = digits(s + 15, height(where[2]), 1), s[15] = 0, *--p = ' ';
                if (ae * 5 > an * 2) *--p = e < 0 ? 'W' : 'E';
                if (an * 5 > ae * 2) *--p = n < 0 ? 'S' : 'N';
                text(240, 224, 2, p, 0xffe0);
            }
            SHOW();
            fresh = 0, drawn = ticks;
        }
        SLEEP(20);
    }
end:
    leave_screen();
    return picked;
}
