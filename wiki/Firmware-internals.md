# Firmware internals

All addresses are for hardware ID 0660, version 5.10. Subtract `0x10040000` for the file offset; pointers to Thumb
functions have bit 0 set.

## Memory

| Address | Content |
|---|---|
| `0x10000000` | boot block |
| `0x10040000` to `0x10720000` | main firmware, **read-only** at runtime (set up at `0x100e2adc`) |
| up to `0x11d60964`, some to `0x11d6d758` | variables |
| `0x10d42d90`-`0x11542d90` | heap, 8 MB, inside the above |
| `0x11d6d758` to `0x11f00000` | free and writable, about 1.5 MB |
| from `0x11f00000` | page tables |

## Pages

Every screen is one handler function that switches on an event code.

| | |
|---|---|
| Event code | `0x1082bfc0` + 4 |
| Current page | pointer at `0x1082bf30`, its data at +`0xc`, its handler at +8 |
| Change page | `0x10076d50(n, handler, arg)` |
| Send an event to the menu task | `0x10076720` |

| Event | Meaning |
|---|---|
| `0x9b` | create |
| `0x73` | draw |
| `0x38` | touch, for pages |
| `0x3a` | raw touch, from the panel |
| `0x12f` | timer |
| `0x130` | cable or storage change |
| `0x147` | camera button |

The menu task takes its events at `0x10076a68` and hands each one to the page at `0x100768e0`. A page opens when the finger leaves
the screen, and on our unit it was visible 56 to 114 ms later (once 259 ms). One draw takes 28 to 45 ms. The main menu
draws itself again every second, even if nothing changed.

In the main menu, two functions run two thirds of the instructions of a draw:

- `0x102340a8(target, bytes, source)` unpacks pictures, each time they are drawn (38%).
- `0x1022feb0` blends a picture through its mask: picture + mask x target / 128 (28%). A faster version saved
  1 to 4 ms per draw with the same pixels. During its test our unit left USB, we do not know why, so it is in no patch.

## Tasks

The kernel keeps a record for each task, 35 on our unit. To find them, search RAM for `0xed1a247` (the upper 4 bits vary).

| Offset | Content |
|---|---|
| +0 | next task, `0xffffffff` if this one waits |
| +`0xc` | saved stack pointer. The stack starts with CPSR, the program counter, r4 to r12, sp and lr |
| +`0x10` | priority, a lower number goes first |
| +`0x18` | the mark `0xed1a247` |

`0x102343e8(task, priority)` changes a priority. The menu task has `0x5c`. The drive task has `0x49`, and `0x67` while it prepares
a drive.

## Useful functions

| Address | Job |
|---|---|
| `0x10235138` | milliseconds |
| `0x1016e1ce` | text for a string index |
| `0x10179938` | formatted print, UTF-16 |
| `0x1007190e` | draw a text box. Flags: bits 19-20 horizontal, byte +`0xf` bits 1-2 vertical |
| `0x10234768` | set a task's event flag |
| `0x100efaae` | send a USB packet |
| `0x1015db28` | raise a system event |
| `0x1014bf22`, `0x1014bb78`, `0x1014be48` | read, write and delete a stored setting |
| `0x1015eb8a` | request a system mode |
| `0x100e7d66` | restart with a reason |
| `0x100ea30a` | set the clock chip, seconds since 1989-12-31 |
| `0x100df25a` | backlight, 0 to 100 |
| `0x1006d5ac` | local date (u8 month, u8 day, u16 year), 0 if the clock chip is unreadable. `0x1017cbac` gives the seconds since 1989-12-31 in UTC, `0x1017c2b8(s, s, 0x28, 1)` turns them into local time |
| `0x10161d70`, `0x10161df0` | tone on (Hz, duration), off |
| `0x100782a6` | post a touch |

## Screen

From the code. 320x240 pixels of 16 bits (RGB 5-6-5), 640 bytes per row, in two buffers: `0x11f69fa0` and `0x11fb4fe0` (list at
`0x103c4070`).

- `0x10932c60` points to the buffer that the menus draw into. The other one is on the screen.
- `0x100765a6` draws all pages. At `0x100766c8` it calls `0x100df1d2`, which goes on to `0x100df6f4`: show this buffer and
  draw into the other one from now on.
- The touch panel code `0x1007831a` calls `0x100782a6` in five places to post a touch.

The patch `display` replaces the call at `0x100766c8` and those five. While the PC draws, the menus go on in the hidden
buffer and the touches wait for the PC.

## System modes

The byte at `0x10d3fb16`. 0 is normal, 3 is diagnostics. Only 0 and 1 are saved, so diagnostics should not survive a
restart.

## Texts

- Texts are used by **index** into a table of 2,041 pointers at file offset `0x49bc7c`. It points to names like
  `TXT_Calculator_STR_M`. The English texts follow in the same order from about `0x4ca988`.
- That is why no code points to a text directly. `fw.py str` finds the index and the places that load it.
- An index alone is weak evidence, because small numbers appear everywhere. Check the disassembly.
- Translations on the drive (`.gtt`) are XML files that use the names.

## Menus

**Tools** has seven entries at `0x370b18`, each `{u16 id, u16 text, u16 icon, u16 0}`: Settings, Help, Picture Viewer,
Calculator, Currency Converter, Unit Converter, World Clock. The builder `0x100a3db8` adds all of them without any check.
The screen shows four at a time, and the others are behind the down arrow.

| Entry | Page |
|---|---|
| Picture Viewer | `0x1008a618` |
| Calculator | `0x10079b50` |
| Currency Converter | `0x1007abf4` |
| Unit Converter | `0x100902ee` |
| World Clock | `0x100a6a7c` |

**Settings** gets its rows from `0x100a3bbc`. Display settings are at `0x100997bc`, System settings at `0x1009e65a`.

## Map drawing

- The map task `0x10131fae` waits for flags. `0x200` means draw.
- `0x10132188` requests a redraw at once, without looking at the time.
- `0x1012d40c` draws and calls the layer renderer `0x10135032`. The only timer there (`0x10134f84`, 500 ms) shows
  partial pictures during a long draw.
- We found no limit on the redraw rate. How long a draw takes depends on map density, detail level and storage speed.
- The background fill `0x10231508` sets every pixel alone, through a pattern of 32 rows with two colors. It took about 16 ms of
  each redraw. `mods/firmware/fill.c` (patch `apps`) lets it draw 32 rows and copies the rest. Measured on our unit, median of
  about 50 redraws: 52 to 43 ms with few roads, 78 to 67 ms for a city.
- `0x1015eb58` reads the flag at `0x10d3fb14`. With it set, the map shows how long each draw took. See
  [Hidden features](Hidden-features.md#map-drawing-time-confirmed).

**Where the time goes.** One map redraw without a position took 700 to 730 ms on our unit, for all of Europe and also zoomed in on a city. We sampled the map task
each millisecond during two redraws near that city (1,468 samples):

| Work | Share |
|---|---|
| memory allocator (`0x101ab000` to `0x101ae1ff`) | 37 % |
| reading files and flash | 19 % |
| everything else, spread over many functions | 45 % |

The 43 to 78 ms above come from other views and another program. Why they are so much lower is not known.

## Processor and memory speed

Measured on our unit with a program in RAM (2026-12-27):

- About 195 MHz, instruction cache 16 KB and data cache 8 KB, both on. The registers fit a TI OMAP 5912 (guess), whose limit is 192 MHz.
- The page table is at `0x11f00000`. Normal RAM is cached and buffered.
- The megabyte `0x11f00000` is neither cached nor buffered. It holds the page table, both screen buffers (`0x11f69fa0`, `0x11fb4fe0`) and other data.
- All 76,800 pixels one by one: 12.8 ms to read and 19.9 ms to read and write in a screen buffer, 2.5 and 3.9 ms in normal RAM.
- The map task draws into a picture from the heap, so in normal RAM. The slow memory costs time when pages draw into the screen buffer.
- Tried in RAM: only the whole pages of the two screen buffers cached with write-through, through a second level table. Memory and cache stayed equal after the draws. The
  last step of a page (`0x100765a6`) went from 9 to 4 ms. The page draw itself (main menu 39 ms, map page 56 ms) and the map task did not change. Not in any patch. The rest
  of that megabyte may be written by hardware and must stay uncached.
- `0x20000000` is mapped too, uncached. On an OMAP 5912 that is 250 KB of internal memory. Whether the firmware uses it is unknown.

## Where to look

Estimated from the texts found in each area.

| Offsets | Area |
|---|---|
| `0x000000`-`0x01ffff`, `0x120000` | guidance phrases |
| `0x030000`-`0x06ffff` | pages and page framework |
| `0x0a0000` | flash storage, USB drive |
| `0x0b0000` | updater, GPS chip flashing |
| `0x0e0000`-`0x10ffff` | navigation, tracks, position |
| `0x120000`-`0x13ffff` | map drawing |
| `0x150000` | demo, sound and picture packages |
| `0x180000`-`0x1dffff` | map file readers (TRE, RGN, LBL, NOD, NET, MDR, TYP, DEM) |
