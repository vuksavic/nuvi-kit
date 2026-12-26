# Hidden features

All of this is in the stock firmware. Where the only way in is our patch `apps`, the section says so.

## Service menu (confirmed)

On the main menu ("Where to?"), touch and hold the spot **just left of the top right corner** for 5 seconds, about
where the battery icon is. Exactly: x 190-250, y 0-30 of the 320x240 screen. Sliding out cancels it.

From a PC on the live link: `nuvitool.py --service-menu on`. Our firmware also has a "Service" row in Settings.

It shows GPS signal, battery, temperatures, versions, flash regions, and tests for memory, card and sound. Leave it with
Exit. The startup picture appears, but the nüvi does not restart.

**Leave these alone.** They change or write something we have not traced:

- `+/-VCOMDC` and `+/-Contrast`
- `Start RW Test`
- `Clr Chksums`

The hold does not check for the battery icon, so it should also work with a cable in (not tried).

In the code: handler `0x1008d31c`, the 5,000 ms at `0x1008d460`, page `0x100a1c56`.

## Crash reports and memory (confirmed)

Open the map, tap the speed field at the lower left for the trip computer, then **hold the speedometer for 5 seconds**. The
area is x 28 to 178 and y 0 to 134 (`0x100a4138`, page `0x1007d788`). `Next` goes through five lists:

| List | Shows |
|---|---|
| Shutdowns | every crash and low battery event, with a date if the clock was set |
| Stacks | a number for each task, probably its free stack |
| TSK Mem. Statistics | the 8 MB heap. Ours used 0.6 MB |
| Nonvol Info | the memory for settings |
| Message Banners | empty on our unit |

Tap a `Data Abort` entry to see all processor registers at the crash and the firmware version. `r15` is the address where it
happened, which helps to find the fault in a broken patch. `Del` removes reports. We have not tried `Reset` in the stack list.

## Erasing all user data (from the code)

A touch in the lower right corner (x over 220, y over 180) while the startup page is visible asks "Do you really want to
erase all user data?" (`0x10093664`). Keep fingers off that corner during a start.

## Satellite page (confirmed)

A tap on the signal bars in the main menu opens a page with a compass and satellites (`0x100871bc`), if the file
`Garmin/dev_config.xml` on the drive or the SD card says so. It also shows position, speed and elevation. The parser is at
`0x1015d840`, and this file worked on the internal drive:

```xml
<?xml version="1.0"?>
<start><dev_flag><gps_page_enable>1</gps_page_enable></dev_flag></start>
```

The parser also knows `prod_str`, `full_map_rgn_num`, `rgnl_map_rgn_num`, `gbl_unit` and `utl_assert_on`. We found no code that
uses the last four. Leave out `prod_str`, because it is stored in the settings for good. After 7 days the firmware deletes the file,
unless the patch `apps` is installed.

## Recording and replaying drives (from the code)

The pages "Logging Control" (`0x1008c898`) and "Play Log" (`0x1008d09c`) record a drive and play it back on the map: GPS,
routes and traffic, from a chosen time. The recordings are folders in `Garmin/Logs`, with `gps.bin` in each. That file has
blocks with a header of 48 bytes that starts with `BEGN`, followed by records of 28 bytes that start with `$$$$`.

Nothing opens these pages. The firmware has a table of all 99 pages at `0x103a5864` (20 bytes each, first the handler), and two
functions that step through it (`0x100780d0`, `0x10078100`). No code calls them either. The patch `apps` opens any page by its
number: 92 is "Logging Control", 93 the list "Select a Log to Playback". Both were opened on our unit. "Start Recording"
is gray without a GPS fix, "Start Playback" without a recorded log.

The recorder keeps its state in setting `0x13b` and goes on after a restart (`0x1015f57a`, from the code).

Pages 91, 94 and 95 read data that another page prepares. Page 91, a drop-down list, crashed the nüvi when it was opened
alone. It restarted by itself to the main menu, but its USB link stayed off until the next start. `nuvitool.py` refuses these
three. Other pages were not checked for this.

## Map drawing time (confirmed)

A test display writes the time of each drawing on the map, top right behind the plus button. It needs the patch `apps`:

```sh
python3 tools/nuvitool.py --app mods/apps/map_timer.c 1     # 0 turns it off
```

On our unit it showed 0.31 when the map opened, and 0.09 and 0.05 after two taps on the plus button. We read that as seconds.
The switch is the byte at `0x10d3fb14`. System event `0x0f` sets it (`0x1015db28`), but we found no code that sends this event.

## Store demo (the movie confirmed)

Garmin's shop units played a movie. The code is still in this firmware:

- Page 8 (`0x1007c872`) plays the movie from flash region 51. Page 9 (`0x1007ca94`) says "Demo Active" and counts down until the
  movie restarts. There is also a text for the setup of "your in-store demo unit".
- `0x100a8214` opens page 9 when the counter at `0x10872060` passes 60. A negative counter means off.
- On our unit the counter is -1 and the version list says `VERDEMO Demo Not Found`, so there is no movie to play. The
  demo starts by itself when a map or demo volume begins with the letters `GDEMO` (`0x10160434`, not tried).

**The movie is the file `Garmin/Demo/demo.srf`**, on the internal storage or the SD card. It has the format of the vehicle files: 16 bytes
`GARMIN BITMAP 01` (or `GDEMO         01`), then records of u32 tag, u32 length, data:

| Tag | Content |
|---|---|
| 9 | sound: a whole WAV file, mono, PCM or IMA ADPCM. Played from the start of the movie |
| 8 | 8 bytes, byte 4 = how long to show the pictures from here on, in 0.1 s |
| 0 or 13 | image header of 16 bytes, as in a vehicle file |
| 1 | the pixels, RGB565, at most 153,600 bytes (320x240) |
| 2 | up to 128 KB, read and not used |
| `0xffffffff` | end, the movie and its sound start again |

`tools/movie.py make VIDEO demo.srf` makes one from any video. `movie.py test` plays a small one with the firmware's own code in the
emulator: right pictures, order, times and sound data. **On our unit a 20 second movie played from the SD card at the full 10 pictures per
second** and started again at the end. A tone in the sound record was heard too. One second at 10 pictures takes 1.5 MB.

**Do not open page 8 on a unit you use: it resets the main settings.** The demo loads shop defaults (`0x1007c300`, `0x10077632`) over the
settings block that is stored as record `0x100c`, including the byte that says the first setup is done. After the next start ours asked for
the locale, as if it were new. The record had been saved with that byte at 0. The other kinds of records in region 13 were still there.
Known bytes of record `0x100c`:

| Byte | Content |
|---|---|
| `0x0c` | brightness in use, 7 to 100. `0x34`, `0x35`, `0xa8` and `0xa9` keep it for day or night, with and without outside power |
| `0x0f` | color mode: 0 day, 1 night, 2 automatic |
| `0x1c` | usage mode: 0 automobile, 5 bicycle, 4 pedestrian |
| `0x22` | safe mode (probably) |
| `0x36` | first setup done |
| `0x78`, `0x79` | volume, muted |
| `0x7a` | time zone |

`live.py page 8` therefore refuses. Save region 13 first if you want to try it another way.

What happened on ours: the file was in `Garmin/Demo` on an SD card. The first time the nüvi asks for the place of
the shop (page 10), because the demo pretends to be there. Press Back until the movie shows. Afterwards our unit had a place stored
in its settings (record `0x118`); we don't know which key stored it. A tap leaves the movie, but also sets the
counter to 0. From then on the demo page can come up when the nüvi is left alone, until it is restarted.

**Restart the nüvi after a tap has closed the movie.** While the counter is 0 or more, page 8 goes on with the state of the old movie. If it
is opened from another place than before, that state points to memory that is used for something else, and the nüvi hangs at "Starting
Demo...". This happened to ours.

Do not use the start
`GDEMO`: then the nüvi should go into demo mode at every start.

## Voice test (from the code)

`0x101911b6` reads `Garmin/Voice/test/test.txt` and hands the text to the voice. It runs instead of one of the normal
announcements (number 14), and only with a voice that can read any text. The voices on our unit are recordings, so it does nothing there.

## Program files (from the code)

The firmware can load machine code from a file. It was made for voices that read out street names.

- `0x1016b3f0` reads `dllimg.bin` from a voice package to `0x11650584`, at most 3 MB, and calls the address in its first word.
  The second word is the size it needs. The function table for the program is at `0x116503b0`.
- 4 MB from `0x11950654` seem to be reserved for its data.
- Before that, the package needs a `dllinfo.txt` with names and a file `IMGEND.tst`. We saw no signature check, but have not
  followed every step.
- The processor, an ARM926, cannot forbid running code from RAM. `0x10232b04` clears its instruction cache.

A device without such a voice does not use these 7 MB. The patch `apps` puts programs from the PC there.

## Touch calibration (seen by accident)

For taps that land in the wrong place. Turn the nüvi off, then hold the power switch for about 30 seconds without a
cable. Dots appear near the edges.

**Tap them precisely. The result replaces the stored calibration.** The page also appears if none is stored.

`nuvitool.py --calibrate` should open it too (not tried).

## Usage log (decoded)

`Garmin/Diag/sys_log.bin` holds one sample per minute of use: battery state, temperature and voltage, plus the time of every
start. On our unit it goes back to 2008. **It shows when the nüvi was used, so keep it private.**

- Header, 32 bytes: u32 end of the first half in bits, u32 end of the second half, u32 start time, u32 number of samples, u32
  interval (60 s), u32 file size, u16 lowest and u16 highest mV, a zero byte, byte bits per sample (18), byte 1 = first half in use.
- Then a stream of bits, lowest bit first. If the next 3 bits are 7, it is a start marker of 32 bits: time = `(value >> 1) & ~3`, in
  seconds since 1989-12-31 UTC.
- Otherwise a sample: 3 bits state, 8 bits temperature in C (signed), 7 bits voltage, mV = 3500 + n * 1700 / 128.
- States: 0 charging, 1 "NTC Fault" (ours at 40 C and more), 2 on battery, 3 charged, 4 bad battery.

The code is at `0x100e77a8` and `0x100e79d2`.

`batt_log.bin` next to it is the older form, written by an earlier firmware. This one does not name the file. It has no header, only
u16 words. **Keep it private too.**

- Low 4 bits all 1: start marker of two words (u32), time = value >> 2, seconds since 1989-12-31, probably local time.
- Otherwise a sample, about one per minute: bits 0-1 state (2 = on battery), bits 2-8 voltage as above, bits 9-15 temperature, scale unsure.
  The temperature starts at 0 and needs several minutes to settle.

## Help pages (from the code)

The help texts are plain files, `Garmin/Help/<language>/NN_*.gml`, opened by their two digits (`0x10087588`). The format is
like simple HTML. Own text in such a file should show up on the nüvi. We have not tried it.

## Tools

Picture Viewer, Calculator, Currency Converter, Unit Converter and World Clock are in the Tools menu, behind the down arrow.

## Your own startup picture (confirmed)

Picture Viewer has a checkbox for it. See [Vehicles and startup picture](Vehicles-and-splash.md).

## Screenshots on the device

Settings, Display, Screen Shot. A camera button appears and saves a BMP to `Garmin/scrn/` (from the code). Over
the live link, `nuvitool.py --screenshot` works on any page and is confirmed.

## GPS simulator and usage modes

Settings, System holds GPS Simulator, Usage Mode and Units (from the code).

## Features named in the texts

The image contains 2,041 text names for a whole family of devices, and the nüvi 250 uses a fraction of them. A name in this
table does not prove that the feature works here.

| Theme | Examples |
|---|---|
| Aircraft | runways, taxiways, helipads, voice names for terrain and traffic warnings ("pull up", "sink rate") |
| Boats | buoys, light characters, IALA regions, depths, tides, anchorages, marinas, VHF bands |
| Trucks | truck stops, scales, washes, parking. Usage modes automobile, truck, bicycle, pedestrian, off road |
| Media | slide show, movie player texts, a full JPEG decoder, Ogg Vorbis |
| Tools | track logging, proximity alerts, safety camera types |
| Theft protection | Garmin Lock, PIN, security location |
| Brands | BMW Mini, Harley-Davidson, Suzuki, Land Rover, car rental companies, Marco Polo and other guides |

The boat vocabulary suggests that the firmware shares its origin with Garmin's chartplotters (guess).
