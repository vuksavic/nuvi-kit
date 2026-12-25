# Open questions and ideas

## Questions

- Does the year fix work with a real GPS fix?
- Why does the start after a boot block flash hang at `LOADER LOADING...`? Turning it off over USB helps, but the cause is
  unknown.
- Does the automatic power-off after a flash work on a real unit?
- Why was the clock 632 seconds ahead after a flash?
- Is the bootloader region 5 or 8?
- How can region 41, the settings, be backed up? LOADER refuses.
- Which sensor channel is which? How is the battery measured?
- What are the 121 records of command `0x0f`, and regions 13, 34 and 45?
- Which power switch direction counts for flashing mode?

## Not tried yet

| Idea | What we know |
|---|---|
| Faster start | 7 seconds of fixed waits in a table. See [Startup](Startup.md) |
| Send and read favorites and routes over USB | the commands answer. Our unit had 0 records, so the format is unchecked |
| Read files without storage mode | packet `0x59` reads files from the map region by name |
| Map speed test | a debug flag seems to record drawing time |
| GPS simulator from the PC | a simulator exists. An input for positions has not been looked for |
| Hardware keys | packet `0x6f` presses them |

## Bigger

- **Own programs on the nüvi**, for example a small JavaScript engine such as PocketJS. There is about 1.5 MB of free RAM
  and a heap of 8 MB. Loading code from the drive is unsolved.
- **New pages.** The page framework is understood well enough to add a row and open an existing page. A page of our own has
  not been built.
- **Repairs.** The battery of our unit is old and nearly dead, which made several tests harder.
