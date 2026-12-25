/* What a program on the nüvi can use. Addresses are for HWID 0660, v5.10. Needs the patch "apps".
   Run it with: nuvitool.py --app FILE.c [up to 4 numbers]
   The menus wait while a program runs, so it has to return. Call SLEEP often, or the other tasks starve.
   There is no C library and no division by a variable. Global variables start with their values at each upload. */
typedef unsigned short u16;

#define TICK()      (((unsigned (*)(void))0x10235139)())        /* milliseconds since the start */
#define SLEEP(ms)   (((void (*)(int))0x10235279)(ms))
#define BACK_BUFFER (*(u16 *volatile *)0x10932c60)              /* 320x240 pixels, RGB 5-6-5, not visible yet */
#define SHOW()      (((void (*)(void *))0x100df6f5)(BACK_BUFFER)) /* show it, and draw into the other one from now on */

int app(int a, int b, int c, int d) __attribute__((section(".start")));
