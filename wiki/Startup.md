# Startup

## Order of events

1. **Boot block.** Checks the power switch every 300 ms. Once you let go, it verifies the main firmware (`0x1000e156`) and
   starts it. If you keep holding, USB comes up after 6 checks, which is flashing mode, and after 100 checks the main
   firmware starts with parameter 3 and shows the touch calibration.
2. **Main firmware** at `0x10040000`. The main task makes 52 calls (`0x1015f8f0`-`0x1015f9ce`) and waits for 10 other
   tasks (`0x1015feca`, table `0x10d41e64`).
3. **SD card check.** After those calls the main loop looks for `Ldr.bin` on the card (`0x101614e8`, `0x10161642`).
4. **First page.** `0x1007812e` picks it: calibration (`0x100a30da`), diagnostics (`0x100a1c56`) or the startup page
   (`0x10093664`).
5. **Startup page.** Runs in steps. Step 0 waits 1 second, step 1 another second (only if `0x100e820c`
   returns 2) and step 4 waits 2 seconds (table `0x103aa5a0`). Step 2 has 3 seconds in the table, but no code selects it.
   Step 3 waits until the maps are loaded and all tasks are ready.
6. **Warning page** (`0x100a7632`), then the main menu.

On our unit step 3 began at 20.8 s and step 4 at 22.8 s on the counter. We have not checked when the counter starts,
so do not read these as seconds since the switch.

## Why did it start?

The start reason is at `0x10b417a4`, the parameter at `0x10b417a8`. `0x100e7d66(reason)` restarts the firmware.

| Reason | Meaning |
|---|---|
| 0 | normal |
| 10 | after eject without a cable: stays off |
| `0xb` | restart into storage mode |

## Ideas for a faster start

- The patch `fast` sets the waits of steps 0, 1 and 4 to 0. In the emulator, with the maps already loaded, that saves 3 to
  4 seconds. On our unit the time from restart to main menu fell from 22.2 to 20.1 seconds (one start each, without an SD
  card, timed with screenshots over USB).
- Most of the time passes earlier: USB comes up only 16 seconds after the restart. We do not know yet what takes so long.
- Loading maps depends on the maps. Removing maps you do not need may help (guess).
- The patch `log` was made to find the slow calls. It has not run on a device.

Anything here runs at every start. If it crashes, only flashing mode is left, so test it in the emulator first.
