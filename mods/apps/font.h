/* Text for the programs: capital letters, digits and - . / : ? on 5x7 dots. Include nuvi.h first. */

static const unsigned char font[][5] = { /* '-' to 'Z', 5 columns of 7 dots, the lowest bit is on top */
    {8, 8, 8, 8, 8}, {0, 96, 96, 0, 0}, {32, 16, 8, 4, 2},
    {62, 81, 73, 69, 62}, {0, 66, 127, 64, 0}, {66, 97, 81, 73, 70}, {33, 65, 69, 75, 49}, {24, 20, 18, 127, 16},
    {39, 69, 69, 69, 57}, {60, 74, 73, 73, 48}, {1, 113, 9, 5, 3}, {54, 73, 73, 73, 54}, {6, 73, 73, 41, 30},
    {0, 54, 54, 0, 0}, {0}, {0}, {0}, {0}, {2, 1, 81, 9, 6}, {0},
    {126, 17, 17, 17, 126}, {127, 73, 73, 73, 54}, {62, 65, 65, 65, 34}, {127, 65, 65, 34, 28}, {127, 73, 73, 73, 65},
    {127, 9, 9, 9, 1}, {62, 65, 73, 73, 122}, {127, 8, 8, 8, 127}, {0, 65, 127, 65, 0}, {32, 64, 65, 63, 1},
    {127, 8, 20, 34, 65}, {127, 64, 64, 64, 64}, {127, 2, 12, 2, 127}, {127, 4, 8, 16, 127}, {62, 65, 65, 65, 62},
    {127, 9, 9, 9, 6}, {62, 65, 81, 33, 94}, {127, 9, 25, 41, 70}, {70, 73, 73, 73, 49}, {1, 1, 127, 1, 1},
    {63, 64, 64, 64, 63}, {31, 32, 64, 32, 31}, {63, 64, 56, 64, 63}, {99, 20, 8, 20, 99}, {7, 8, 112, 8, 7}, {97, 81, 73, 69, 67}};

__attribute__((unused)) static void text(int x, int y, int size, const char *s, unsigned color) { /* each character is 6 x size wide */
    for (; *s; s++, x += 6 * size)
        for (int i = 0; i < 35 && *s >= '-' && *s <= 'Z'; i++)
            if (font[*s - '-'][i / 7] >> i % 7 & 1)
                box(x + i / 7 * size, y + i % 7 * size, size, size, color);
}

__attribute__((unused)) static char *digits(char *end, unsigned n, int least) { /* writes to the left of end, gives the first character */
    do
        *--end = '0' + n % 10, n /= 10, least--;
    while (n || least > 0);
    return end;
}

__attribute__((unused)) static int wide(const char *s, int size) { /* pixels */
    int n = 0;
    while (s[n])
        n++;
    return n * 6 * size - size;
}
