/* Faster background of the map, and of everything else that is filled with a pattern. Replaces the call of the stock fill
(0x10231508) in 0x101b09d4. The stock fill sets every pixel alone. Its pattern repeats after 32 rows, so here it draws the
first 32 and the rest are copies of them. The picture stays the same. */
typedef unsigned short u16;
struct bitmap { char *pixels; int unused; unsigned char bits; char pad[3]; u16 row_bytes; };
struct port { u16 a[3], style, b[10], top, left, height, width, c[2], color[2]; int d[3]; struct bitmap *to; };
#define FILL ((void (*)(struct port *, unsigned, unsigned))0x10231509)
#define COPY ((void (*)(void *, const void *, unsigned))0x10228538) /* ARM code */

/* across: x in the upper half, width in the lower. down: y and height. */
void fill(struct port *p, unsigned across, unsigned down) {
    int x = (int)across >> 16, y = (int)down >> 16, right = x + (u16)across, bottom = y + (u16)down;
    struct bitmap *to = p->to;
    if (x < p->left)
        x = p->left;
    if (y < p->top)
        y = p->top;
    if (right > p->left + p->width)
        right = p->left + p->width;
    if (bottom > p->top + p->height)
        bottom = p->top + p->height;
    /* style 2 is solid and already fast. Color 0xffff lets the old picture through, which a copy would repeat. */
    if (p->style == 2 || to->bits != 16 || p->color[0] == 0xffff || p->color[1] == 0xffff || right <= x || bottom <= y + 32) {
        FILL(p, across, down);
        return;
    }
    FILL(p, across, (unsigned)y << 16 | 32);
    char *row = to->pixels + (y + 32) * to->row_bytes + 2 * x;
    for (y += 32; y < bottom; y++, row += to->row_bytes)
        COPY(row, row - 32 * to->row_bytes, 2 * (right - x));
}
