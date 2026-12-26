# Open questions and ideas

## Questions

- Does the year fix work with a real GPS fix?
- Why does the start after a boot block flash hang at `LOADER LOADING...`? Turning it off over USB helps, but the cause is
  unknown.
- Why does the clock chip lose its time when our unit is fully off? The effect is explained in [Clock and GPS](Clock-and-GPS.md).
  The old battery is one suspect. The clock being 632 seconds ahead once is still unexplained.
- Region 41 is the flash copy of the settings ([The device](The-device.md)). Why can nothing read it? Older versions of settings may still be in it.
- What is sensor channel 8 connected to? The firmware ignores it.
- Which power switch direction counts for flashing mode?
- What do the 9 seconds that an SD card with a map adds to the start go to? See [Startup](Startup.md).
- The fonts `Garmin/ExtData/006-D0952-01.bin` to `-04.bin` are `DFHeiW5-A`, `DFPHSGothic-W3`, `DFKGothic-Md` and `DFPHeiMedium-UN` (`0x10400cc8`,
  `0x104dba40`). By their names: Chinese, Japanese, Korean, Chinese. We have none of them. Which one is for simplified Chinese?
- Does dragging work in the PC display mode (`--desk`)? The code for it is in, but we have not tried it.

## Not tried yet

| Idea | What we know |
|---|---|
| Faster start | the patch `fast` saves 2 seconds. Removing language files saves 4 more. See [Startup](Startup.md) |
| Send and read favorites and routes over USB | the commands answer. Our unit had 0 records, so the format is unchecked |
| Read files without storage mode | packet `0x59` reads files from the map region by name |
| GPS simulator from the PC | the log player reads positions from a file, see [Hidden features](Hidden-features.md). The patch `apps` can open its page |
| Two maps at once | the code names `gmapsupp.img` and `gmapsup1.img`. `--map-own` makes the second one |
| Files from own programs | the functions are known, see [USB modes](USB-modes-and-live-link.md). The creature in `mods/apps` uses them, only in the emulator so far |
| Own help pages | plain text files in `Garmin/Help`, see [Hidden features](Hidden-features.md) |
| Live link on stock firmware | a cable with 2.59 to 2.80 V on the ID pin, see [USB modes](USB-modes-and-live-link.md) |
| Stored language list | the firmware uses it only if the fourth word of region 34 is 1. Ours is 0, and we found no code that sets it, so it reads all files at each start |
| Hardware keys | packet `0x6f` presses them |

## Bigger

- **More apps.** C programs and [PocketJS](PocketJS.md) apps run, one at a time, while the menus wait. They can read
  speed, position and satellites, but we have not checked the values with a real GPS fix yet.
- **New pages.** The page framework is understood well enough to add a row and open an existing page. A page that runs on the
  nüvi alone has not been built. With the patch `display` the PC draws the page instead.
- **Repairs.** The battery of our unit is old and nearly dead, which made several tests harder.
