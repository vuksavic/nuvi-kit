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

## Where the time goes

Measured on our unit from restart, with an SD card in. A cold start may differ.

| Seconds | What happens |
|---|---|
| 0 to 0.6 | 54 startup calls of the main task |
| 3.0 | the maps are loaded for the first time |
| 3.3 to 4.9 | the drive task reads two pages of each of the 11,968 flash blocks |
| 4.8 to 10.8 | **the main task goes through the language files** |
| 10.9 | the maps are loaded again, now with the drive and the card |
| 25.0 | startup page ends (15.9 without the card) |

## Remove language files (confirmed)

At every start the firmware opens all `.gtt` files in `Garmin/Text` to list the languages (`0x1016e58e`), even if yours needs none
of them. Our unit had 24. Without them that step took 1.7 seconds instead of 6.0. American English is built in.

1. Set the language you want in Settings.
2. Connect the nüvi in storage mode and copy the whole folder `Garmin/Text` to your PC. Check that the copies are complete.
3. Delete the `.gtt` files on the nüvi, but keep the one of your language. For American English you need none.
4. Eject the nüvi.

You can only choose languages whose files are there. To get the others back, copy the files into `Garmin/Text` again.
We tried this with American English only.

## Ideas for a faster start

- The patch `fast` sets the waits of steps 0, 1 and 4 to 0. In the emulator, with the maps already loaded, that saves 3 to
  4 seconds. On our unit the time from restart to main menu fell from 22.2 to 20.1 seconds (one start each, without an SD
  card, timed with screenshots over USB).
- Remove the language files you do not need, see below. This works without a changed firmware.
- An SD card with a 477 MB map (`gmapsupp.img`) made the start 9 seconds longer on our unit.

Anything here runs at every start. If it crashes, only flashing mode is left, so test it in the emulator first.
