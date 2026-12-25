# Open questions and ideas

## Questions

- Does the year fix work with a real GPS fix?
- Why does the start after a boot block flash hang at `LOADER LOADING...`? Turning it off over USB helps, but the cause is
  unknown.
- Why is the clock wrong after some flashes? It was 632 seconds ahead once and 853 seconds behind another time, at normal speed.
  Three offsets fit one explanation: after a full power-off the clock goes on from the time when it was last set. Untested, and
  it does not explain the 632 seconds.
- Is the bootloader region 5 or 8?
- How can region 41, the settings, be backed up? LOADER refuses.
- Which sensor channel is which? How is the battery measured?
- What are the 121 records of command `0x0f`, and regions 13, 34 and 45?
- Which power switch direction counts for flashing mode?

## Not tried yet

| Idea | What we know |
|---|---|
| Faster start | the patch `fast` saves 2 seconds. 16 of the remaining 20 pass before USB comes up. See [Startup](Startup.md) |
| Do not set the clock without a GPS fix | the patch `clock` runs, but its effect and its start time need more tests. See [Clock and GPS](Clock-and-GPS.md) |
| Send and read favorites and routes over USB | the commands answer. Our unit had 0 records, so the format is unchecked |
| Read files without storage mode | packet `0x59` reads files from the map region by name |
| Map speed test | a debug flag seems to record drawing time |
| GPS simulator from the PC | the log player reads positions from a file, see [Hidden features](Hidden-features.md). The patch `apps` can open its page |
| Hardware keys | packet `0x6f` presses them |

## Bigger

- **Own programs on the nüvi**, for example a small JavaScript engine such as PocketJS. The firmware reserves 7 MB
  of RAM for voice programs, see [Hidden features](Hidden-features.md). The patch `apps` loads and runs small C programs there.
- **New pages.** The page framework is understood well enough to add a row and open an existing page. A page that runs on the
  nüvi alone has not been built. With the patch `display` the PC draws the page instead.
- **Repairs.** The battery of our unit is old and nearly dead, which made several tests harder.
