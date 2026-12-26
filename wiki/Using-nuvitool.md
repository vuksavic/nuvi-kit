# Using nuvitool

`python3 tools/nuvitool.py` opens the window. Every button runs one of the options below, so the window and
the terminal do the same. Logs of the window's actions are in `pulls/logs/`,
except for the GPS position, which is only shown.

The nüvi is always in one of four modes, and most options need a certain one. `--mode` shows it.

| Mode | How to get there |
|---|---|
| none | not connected or off |
| storage | stock firmware: plug it in. Our firmware: `--storage` |
| running | live link. Our firmware: plug it in. Stock: open the service menu on battery, then plug in |
| flashing | hold the power switch while plugging in; LOADER also counts |

## Any mode

| Option | What it does |
|---|---|
| `--mode` | shows the mode |
| `--monitor` | logs every USB change until Ctrl-C |
| `--hold` | the same, and keeps flashing mode open without writing |

## Running nüvi

| Option | What it does |
|---|---|
| `--info` | product, maps, protocols |
| `--report [FILE]` | hardware, software parts, clock and GPS state. Leaves out unit ID and position |
| `--health [SEC]` | temperature and voltage as a table, plus a picture of the service page. 0 = until Ctrl-C |
| `--clock [set]` | compares the clock with the PC, `set` corrects it |
| `--gps [SEC]` | live position |
| `--screenshot [FILE]`, `--splash [FILE]` | the screen or the startup picture as PNG |
| `--remote` | live screen in a window; click, hold and drag to touch (patch `touch`) |
| `--show PICTURE` | shows a picture on the nüvi until you tap it (patch `display`) |
| `--desk [SEC]` | shows the PC's clock, load and memory on the nüvi (patch `display`) |
| `--panel [FILE]` | a cockpit of the PC, the music and a departures board (patch `apps`, needs clang and lld). See [Playing with it](Creative.md) |
| `--page N` | opens one of the 99 pages, 0 to 98, also hidden ones (patch `apps`). Some need data and may crash the nüvi |
| `--app FILE.c [NUMBER...]` | compiles a program and runs it from RAM (patch `apps`, needs clang and lld). Also takes a built `FILE.bin`, see [PocketJS](PocketJS.md) |
| `--backup FOLDER` | copies the bootloader, the settings and the startup picture to the PC (patch `apps`). Keep the settings file private |
| `--tap X Y [SEC]` | touches the screen, 0-319 and 0-239 (patch `touch`) |
| `--brightness PERCENT` | backlight, 7 to 100. Not stored |
| `--sound [HZ] [SEC]` | plays a tone, default 470 Hz for 2 s |
| `--service-menu on` / `off` | Garmin's hidden diagnostics |
| `--calibrate` | touch calibration. **Replaces the stored one**, so tap precisely |
| `--storage` | restarts into storage mode (patch `verbose` or later) |

## Storage mode

| Option | What it does |
|---|---|
| `--status`, `--ls [FOLDER]` | look around, read-only |
| `--pull` | copies screenshots (as PNG), tracks and logs to `pulls/` |
| `--push FILE...` | adds `.srf`, `.jpg`, `.gpx` or `.gpi`, or a `.c` program for the Tools menu. Never replaces a file, refuses everything else |
| `--release` | ejects. With our firmware and the cable in, the nüvi returns to its menu. Stock turns off |

## Firmware

| Option | What it does |
|---|---|
| `--import FILE` | takes the stock firmware out of your `GUPDATE.GCD` or SD card dump |
| `--patch [NAME] [OUT]` | makes the modified firmware, alone it lists the patches |
| `--check-image FILE` | hardware ID, version, and whether we ran it on a device |
| `--flash FILE` | writes the main firmware, then turns the nüvi off |
| `--power-off` | turns it off from flashing mode or a stuck LOADER |
| `--build KIND` | for developers: compiles the patches again |

`--flash` refuses images for other hardware, known broken ones, and devices that do not report hardware ID
0660 in flashing mode. It asks for the hardware ID first.

## SD card and vehicles

| Option | What it does |
|---|---|
| `--sd-check CARD` | is this card set to start LOADER? |
| `--sd-arm CARD` | the next start goes to LOADER and saves the firmware to the card |
| `--sd-backup CARD` | copies that dump and the logs to `pulls/` |
| `--sd-disarm CARD` | normal start again (not tried on a unit in its current form) |
| `--vehicle-to-png`, `--vehicle-from-png` | see [Vehicles](Vehicles-and-splash.md) |

## Maps

Makes one map with routing and address search from the regions you pick. No nüvi is needed for that. In the window it is the
tab **Maps**.

| Option | What it does |
|---|---|
| `--map-list [TEXT]` | lists the regions and their IDs, all or those with TEXT in the name |
| `--map REGION...` | downloads the regions and makes `maps/gmapsupp.img` |
| `--map-copy CARD` | copies that map to the SD card, as `Garmin/gmapsupp.img` |
| `--card CARD` | together with `--map` or `--map-own`: also copies it when it is done |
| `--map-own FILE` | compiles your own `.osm`, `.osm.gz` or `.osm.pbf` into a second map, `maps/gmapsup1.img`. See [Playing with it](Creative.md) |
| `--map-refresh` | together with `--map`: downloads newer map data. With `--map-list`: a newer list |

```sh
python3 tools/nuvitool.py --map serbia croatia hungary --card /run/media/me/CARD
```

- The first build also downloads 2.9 GB for coastlines and the address search. Later builds reuse everything in `maps/`.
  A download that was interrupted continues the next time.
- The disk needs free space for the downloads plus 3.5 times the size of the regions. The tool checks this first.
- If the PC has no Java, the tool puts a copy into `maps/tools/java`.
- A map that is already on the card is kept as `gmapsupp-DATE_TIME.img.old`. Delete it yourself when you do not need it.
- Names in other alphabets are written in Latin letters. With Serbia, Montenegro, Bosnia and Herzegovina or Kosovo in the map, all
  Cyrillic names follow the Serbian spelling.
- Serbia, Croatia and Hungary together make 477 MB, the largest map we had in our unit. That one was built by hand with
  the same steps. A map from this tool was not tried on a unit yet.

## The single tools

nuvitool uses these, and each also works alone. Run one without arguments for its help.

| Tool | Job |
|---|---|
| `live.py` | live link |
| `nuvi.py` | internal storage |
| `monitor.py` | USB mode changes, packet decoding |
| `preboot_v8.py` | the flasher. The name is from its eighth version |
| `srf.py` | vehicle files |
| `movie.py` | movies for the store demo player, from any video (needs ffmpeg) |
| `gcd_tool.py` | `GUPDATE.GCD` files |
| `build_mod.py` | builds and checks the patches |
| `maps.py` | downloads, builds and copies maps. Only works through nuvitool |
| `fw.py` | strings, references and disassembly |
| `packets.py` | finds every USB packet in an emulator |
