# The device

| | |
|---|---|
| Model | nüvi 250, hardware ID **0660** (`0x0294`), `006-B0660-00` |
| Processor | ARM9 (ARMv5T), firmware mostly Thumb code. The register addresses look like a TI OMAP (guess) |
| Screen | 320x240, 16-bit colour (RGB565), resistive touch panel that needs calibration |
| GPS | SiRF GSC3f with its own firmware 3.00 (`006-B0478-00`) |
| Memory chips | the service page shows `1GB+512MB`, which matches the 1.5 GB drive |
| Storage | 1.5 GB internal FAT32 drive, plus an SD slot |
| USB | full speed (12 Mbit/s) on the live link and in flashing mode |

Reading the whole internal drive over USB takes about 40 to 45 minutes (500 to 630 kB/s).

## Flash regions

Sizes were read with packet `0x3d4`, names from the software list (command `0x97`).

| Region | Size | Content |
|---|---|---|
| 3 | `0x3cf8000` | basemap |
| 5 | `0x40000` | bootloader, "Boot Block Software" 5.10 |
| 10 | | map region, readable by file name over USB (from the code) |
| 13 | `0xe0000` | **settings and private data**: touch calibration, saved time, favorites, map unlock codes |
| **14** | `0x6e0000` | **main firmware, the only one we write** |
| 16 | `0x40000` | startup picture |
| 17 | `0x3685000` | voices |
| 34 | `0x20000` | 16 bytes: mark that ties it to region 13, battery voltage calibration (two floats), switch for the language list |
| 45 | `0x20000` | crash report, moved into the settings at the next start. Normally empty |
| 41 | `0x200000` | the flash copy of region 13, see below. LOADER and the normal read function refuse it |
| 43 | `0x20000` | X-Loader software 2.50 |
| 48 | `0x5d800000` | internal drive, with the flash translation layer (FTL) |
| 49 | `0x5bb5d000` | detailed map |

The firmware has names for more regions (`0x103b05ac`), which our unit does not use: 10 Suppmap, 21 and 22 Suppmap1 and 2, 46 custom POI,
50 and 76 dealer database and POI, 51 store demo, 77 a second map, 245 remote software, 247 GXM30, 248 GTM20. It has no name for
34 and 41.

Two more come from the code only. Region 86 (`0x56`) is a stored language list. Region 90 (`0x5a`) can hold a small program that the
firmware loads into RAM (`0x100ea860`) and gives each GPS position (`0x10154abc`), but only inside a rough outline of China and with a
certain kind of map loaded. It is probably the position shift that Chinese maps need. On our unit region 86 cannot be read, and
the first bytes of region 90 are all `0xff`, so there is no such program. Its file would be `Garmin/006B082300.bin`, on the internal
storage or the SD card.

Region 34 of our unit has no voltage calibration. The firmware then uses fixed values: mV = 2.146 * raw + 1276.8.

The bootloader is region 5: all 169,216 used bytes of the region are in Garmin's decrypted boot file. In the
update that file has the stream number 8, which some notes call "region 8". We never write it: it is the way back after a bad flash.

**Region 13 is not flash, it is RAM** at `0x10720000` (from the code). Its flash copy is region 41, which the firmware calls `nvnand`:

- Region 41 is a log. Each flash page holds one page of region 13. Its spare bytes hold the page's place, a growing number, checksums
  of the data and of the tag, and a code that can repair errors (`0x100e5aa4`, `0x100e5b38`).
- At the start `0x100e60d0` reads all tags and puts the newest valid version of each page into RAM.
- `0x100e6878` writes only the pages that changed. When space is short, `0x100e6694` moves the oldest pages and erases their block.
- **It can be read** with the driver's own functions over the live link (patch `apps`, `live.call`), page by page, 1024 pages of 2 KB:
  `0x100e5d54(tag, page)` and then `0x100e5bce(buffer, 2048, page, tag)`. 0 means it worked. An erased page leaves the tag buffer unchanged, so
  fill it first. Both only read. The normal read fails probably because these pages use their own checksums.
- The tag is 20 bytes in RAM: +4 place (u24, in 2 KB of region 13), +8 save number (u32), +12 and +14 checksums, +16 last page of a save.
- **Older versions stay until their block is erased.** Ours held 825 valid pages for 448 places. With the newest version up to a given save
  number for each place, region 13 can be rebuilt as it was after each of the last 189 saves, here about one hour. The newest state was the same as RAM in 447
  of 448 places. Such a copy is as private as region 13.
- A changed setting is first only in RAM. Most changes wake another task that writes them, so a hang can lose the last ones.

The table at `0x103c4dbc` gives the order in flash: 43, 5, 16, 34, 41, 45, 14, 15, with sizes in units of 4 KB. The sizes of the regions we
could read match it.

**Records in region 13.** Each one is u16 length and flags, u16 id, data. `0x1014c074` reads by id, `0x1014bb78` writes. Ours has 74 ids. Known so far, from the
code that uses them:

| Id | Content |
|---|---|
| `0x2` | the firmware version that ran last (second u16). At a start `0x1015f7de` deletes `0x1029` and `0x102a` if it was below 1.12, `0x1020` and `0x1124` to `0x1126` below 2.30, `0x11c9` below 4.10 |
| `0x3` | crash reports |
| `0x117` | file of the vehicle picture |
| `0x118` | shop location of the store demo |
| `0x135` | exchange rates of the currency converter |
| `0x137` | probably the last picture opened in the picture viewer |
| `0x138`, `0x139` | contents of `dev_config.xml` and the time when it expires. `0x13a` is its `prod_str` |
| `0x100c` | most settings, see [Hidden features](Hidden-features.md) |
| `0x1012` | saved time, seconds since 1989-12-31 |
| `0x1042` | favorites, one record each |
| `0x103f` | routes, 14 places |
| `0x101c` | points that belong to routes, one record each |
| `0x101e` | 60 rows of 20 bytes, one per task, probably the stack use on the diagnostics page |
| `0x1020`, `0x1124` to `0x1126` | map profiles 0 to 3, 150 bytes each. Byte 1 is the view (0 north up, 1 track up, 3 3D), byte 2 the map detail (-2 least to 2 most) |
| `0x1104`, `0x1116` to `0x1118` | per map profile, one byte for each kind of map object, 76 kinds, see below. Default at `0x103f9104` |
| `0x1105`, `0x111d` to `0x111f` | the same for 31 kinds of labels, probably the text size. Default at `0x103f923c` |
| `0x1103`, `0x110f` to `0x1111` | per map profile, 140 bytes saved when a map closes. Content not decoded |
| `0x1163` | map unlock codes, private |
| `0x118c` | list of the maps found |
| `0x119c` | proximity alerts and tour guide |

The Map settings page changes view and detail of profile 0 only. The three map descriptions found in the image all use profile 0 as well, so what profiles 1 to 3
are for is open. `0x1012c5b2(option, profile, -1, value, 0, 1)` changes a stored profile (profile 4 means all four). Option `0x2a` sets one of the 76 kinds and `0x2e` one
of the 31. No call with `0x2e` was found, and the one with `0x2a` changes only the open map.

**Kinds of map objects.** The byte is the highest zoom level (`+0x10c4` in the map object, 0 is closest) at which the kind is drawn. 1 means automatic and takes the
level from the table at `0x103f91ee`. The tables at `0x103d08d8` turn a map type into a kind (`0x1011a4c0`: areas, lines, points, each twice, probably day and night).
The names below come from the usual lists of Garmin map types, the numbers from the firmware:

| Kind | Map types | Automatic level |
|---|---|---|
| 8 | lakes and rivers, areas `0x3c`, `0x42` to `0x44`, `0x46` | 25 |
| 9 | city areas `0x01` to `0x03` | 0 |
| 14 to 18 | cities by size, points `0x01` to `0x0d` | 25, 25, 16, 15, 15 |
| 21 | points of interest `0x2a` to `0x30` (food, hotels, shops and so on) | 5 |
| 30 to 32 | contour lines `0x20` to `0x25` | 25 |
| 63 to 65 | motorways and main roads, lines `0x01` to `0x04` | 25 |
| 66 | line `0x05` | 11 |
| 67 | small streets, lines `0x06` to `0x0a`, `0x0c` | 8 |
| 68 | small lakes and streams, areas `0x3f` to `0x41`, line `0x18` | 4 |
| 73 | railway, line `0x14` | 4 |
| 74 | trails, line `0x16` | 6 |
| 75 | parks, areas `0x16` to `0x1a`, `0x20` | 6 |

The default for kinds 9 and 21 is 0, so they need the closest zoom. 41 kinds have no map type. They are for things the firmware draws itself.

`nuvitool.py --backup FOLDER` copies regions 5, 13, 16, 34 and 45 to the PC (patch `apps`). It only reads. **Keep the copy of
region 13 private**, it holds map unlock codes and favorites. We have not tried to write a backup back.

## Sensors

Packet `0x3f4` reads ten sensor channels. On our unit with the cable in: channel 2 about 3.3 V, channels
4 to 9 between 1.5 and 2.0 V, channels 0, 1 and 3 near 0. From the code (`0x100dc7cc`): 0, 1 and 3 are the touch screen, 2 is the USB ID pin, 6 is Temp 1,
7 the second temperature. 4 and 5 use the same two inputs as 0 and 1 but switch the touch screen differently (`0x100e6dc2`): they measure the
resistance of its two layers, 400 and 550 ohm if there is no reading. 9 is the supply voltage of the service page, behind a divider: real
mV = 19360 / 8060 * reading, about 3.5 to 5.2 V. The code ignores 8. The service page
shows two temperatures, supply voltage, battery state and charge current. See
[Hidden features](Hidden-features.md).

VMAX was 4.86 to 4.90 V with the cable in. A single lithium cell never gets that high, so VMAX is probably the
supply voltage.

## Interesting files on the drive

| File | What it is |
|---|---|
| `Garmin/GarminDevice.xml` | model, version, unit ID. **Private** |
| `Garmin/GUPDATE.GCD` | firmware update. Keep a copy, then see the warning in [Flashing](Flashing-and-recovery.md) |
| `Garmin/Vehicle/*.srf` | vehicles |
| `Garmin/scrn/` | screenshots |
| `Garmin/gpx`, `Garmin/Poi` | tracks and favorites, points of interest |
| `RemoteSW/006B047800.bin` | GPS chip firmware |
| `RemoteSW/*.GCD` | firmware for GTM traffic receivers, another product |
| `*.unl`, `*.gma` | map unlock codes. **Private** |
