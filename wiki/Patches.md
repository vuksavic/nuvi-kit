# Patches

Files in `mods/patches/` hold only the bytes we changed, plus the SHA-256 of the stock image and of the
result. `nuvitool.py --patch` checks both, so a wrong base or a damaged patch cannot give you a firmware.

| Name | Contains | State |
|---|---|---|
| `marker` | stock, shown as 5.99 | runs on our unit |
| `verbose` | marker, short warning, live link, storage command, startup status | runs on our unit |
| `row` | verbose, plus a "Service" row in Settings | runs on our unit |
| `touch` | row, plus remote control and the GPS year fix | runs on our unit, year fix not yet seen with a real GPS fix |
| `fast` | touch, without the fixed waits of the startup page | runs on our unit, about 2 seconds faster |
| `clock` | fast, and without a fix the GPS module can only set the clock forward | confirmed on our unit as part of `apps` |
| `display` | clock, and the PC can use the nüvi as a touch display | picture and touch confirmed on our unit, with the older `clock` |
| `apps` | display, and the PC can run programs, open every page and read memory. The Tools menu gets a drive recorder and lists your programs on the storage and the SD card. The satellite page has no time limit. The map draws faster. For developers | confirmed on our unit: programs from the PC and from the storage, memory reading, two hidden pages, faster map, program list from the internal storage |
| `log` | row, with a startup log on the screen | **emulated only, never flashed** |

Each patch is complete and applies to the stock image. Do not stack them.

## What changes

**Short warning.** The "do not operate while driving" page closes by itself after 10,000 ms. The word at file offset
`0x675e8` holds that number and only the timer at `0x100a738e` reads it. We set 1,500. The timer calls the same
function as "I Agree" (`0x100a7380`).

**Live link on plug-in.** Stock restarts into storage mode when a PC is connected. The code already has a second
way: with the service menu open it starts USB without a restart (`0x100ed048`). We send every plug-in down that way.

**Storage command.** Because plugging in no longer opens storage, packet `0xf9` with the four bytes `STOR` does.

**Eject returns to the menu.** Stock turns off on eject with the cable in (event 3 at `0x100ed1d6`). We restart with
reason 0. Without a cable it still turns off.

**Startup status.** The startup page shows milliseconds, step, start reason and cable state.

**Service row.** Settings gets one more row that requests system mode 3, the service menu. Stock opens it only by a
hidden 5-second touch. The list comes from `0x100a3bbc` (labels `0x103b0bac`, handlers `0x103b0bbc`).

**Remote control.** Packet `0xf9` with `TOUC`, u16 state, u16 x, u16 y calls `0x100782a6`, the function the
touch panel code uses. States: 0 down, 1 move, 2 up, 3 up after a move, 4 still down. The nüvi answers with 1 or 0.
It refuses points off the screen and everything on the calibration page, which would store a wrong calibration.
Stock has no packet for touches.

**GPS year fix.** See [Clock and GPS](Clock-and-GPS.md).

**Startup log.** Hooks 50 of the main task's 52 startup calls and shows the slow ones. An error in these hooks keeps
the nüvi from starting, so treat it as risky.

## Where the code goes

The image has no spare room, so we replace functions that nothing can reach:

| Address | Used for |
|---|---|
| `0x10114658` | live link, storage, eject (100 bytes) |
| `0x10070b28` | startup status |
| `0x101f40e8`-`0x101f438c` and `0x101f4394`-`0x101f461a` | C code from `mods/firmware/boot.c` |
| `0x10152830`-`0x10152950` | `mods/firmware/fill.c`, the faster map background |
| `0x1019a8b8`-`0x1019abe8` | `mods/firmware/tools.c`, the added Tools entries |

Before you reuse other space:

- **The image is read-only at runtime.** Our first startup log wrote into it, and the nüvi turned off right after the
  logo at every start. Use RAM instead: `0x11e80000` is free and writable.
- `0x101f438c`-`0x101f4393` lies inside an unused function, but neighbours read it as data. Check loads as well as
  calls and pointers.

## Make a change

You need `clang`, `lld`, `llvm`, `capstone` and `unicorn`, and your imported stock firmware.

1. Change `mods/firmware/boot.c` or `tools/build_mod.py`. `patch()` checks the old bytes before it replaces them.
2. Build it: `python3 tools/nuvitool.py --build touch`.
   The build runs the firmware's own code in an emulator, with the real memory protection, and compares stock and
   patched behavior. Add a check for your change there. It then writes the image to `pulls/` and updates the patch file.
3. Prefer code that runs only after a tap or a packet. If that fails, the nüvi still starts.
4. Flash it, and test it on the device.
5. Add the image's SHA-256 to `TESTED` in `nuvitool.py`, or to `BROKEN` if it failed.

`verbose` has no build of its own any more. It is an earlier image kept as a patch file.
