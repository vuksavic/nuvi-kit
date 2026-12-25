/* Garmin's test display on the map: the drawing time, top right behind the plus button. 1 = on, 0 = off.
   Any other number only reads it. Returns the old state. A restart turns it off. */
#include "nuvi.h"

int app(int on, int b, int c, int d) {
    volatile unsigned char *flag = (volatile unsigned char *)0x10d3fb14;
    int old = *flag;
    if (on == 0 || on == 1)
        *flag = on;
    return old;
}
