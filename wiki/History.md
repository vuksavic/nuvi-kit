# History

Dates are from 2026. Failed attempts are included.

## December 19: backup, first patch, endless loop

- Raw copy of the internal drive, important files and the SD map, with checksums.
- The nüvi's own `GUPDATE.GCD` turned out to be the right 0660 firmware. The one from the internet was for 0834.
- We could take the GCD apart and rebuild it byte for byte. No signature or encryption found.
- First patch: only the version text. Then a GCD marked 5.20 went onto the internal drive, with an image that still said
  5.10. The nüvi **updated itself again and again**, then hung.
- Did not help: other GCDs on the SD card (ignored), the SD script (wrong text encoding, found only on December 25),
  plugging in at other moments.
- Flashing mode answered on USB. With Garmin's `Updater.exe` we worked out the write protocol, and the first own write
  took 39 seconds.

## December 22: recovery and wrong tracks

- The half-finished update had erased the main firmware. We flashed an image marked **5.99**, higher than any update
  file, started it and deleted the bad file. The nüvi was back.
- A night of analysis with the wrong load address, which gave us two wrong results: "the Tools are locked" and "the warning
  page is a picture". A later version of the flasher with automatic resume was written and never proven.

## December 25, afternoon: patches on the device

- Right load address and text table. The warning delay was found, tested in an emulator and flashed: 1.5
  instead of 10 seconds.
- The Tools were never locked.
- The SD script works in plain ASCII, and gives a way into flashing mode and a dump of the main firmware.
- Service menu, then the live link: screenshots, position, information.
- Own vehicle and own startup picture.
- Firmware with live link on plug-in, storage by command, status on the startup page.

| Time | Flashed | Result |
|---|---|---|
| Dec 22 | `marker` | recovered |
| before 15:00 | short warning | works |
| 15:42 | live link | works, but storage was out of reach |
| 15:58 | storage command | works |
| 16:09 | `verbose` | works |
| 16:53 | startup log and Service row | **did not start.** It wrote into the read-only image |
| 17:04 | `verbose` again, from the boot block | recovered |
| 17:23 | `row` | works |
| 18:17 | `touch` | works |
| 19:58 | `fast` | works, and the tool turned the nüvi off by itself |
| 20:10 | `clock` | works, one start was 4 seconds slower |
| 20:24 | `display` | works, the clock was 853 seconds behind afterwards |
| 20:51 | `apps`, first version: programs from the PC | works |
| 21:31 | `apps`, GPS corrects a slow clock without a fix | works, the clock is right after a power-off |
| 21:52 | `apps`, a program from the internal storage | works |
| 22:09 | `apps`, faster map | works |
| 22:21 | `apps`, drive recorder and a game in Tools | works |
| 23:23 | `apps`, all programs of `Garmin/Apps` in Tools | works, read back and compared |

- From the failed flash and the repair we know that LOADER needs a working main firmware, the power switch leads to flashing mode, and a
  stuck LOADER can be turned off over USB. The emulator now protects the image like the device does.
- The touch calibration showed up by accident, after holding the switch too long.

## December 25, evening: a tool for others

- `nuvitool`, a window and command line for all of it. Health check, remote control, clock, brightness and sound test.
- The year 2007 bug was found and fixed in the patch `touch`.
- All USB packets were found by trying every number in an emulator.
- Patch files replaced firmware images, so other owners can use the work. That became this kit.
- Programs in C, among them a brick game, and a dashboard written in TypeScript with PocketJS.

## December 26: where the start time goes

- Measured with changes loaded into RAM, without flashing. The language files took 6 seconds of each start, see [Startup](Startup.md).
- A faster routine for blending pictures saved too little and is in no patch. We stopped the work on speed there.
