# nuvi-kit

Tools, patches and a wiki for the **Garmin nüvi 250** from 2007. Garmin stopped updating it after firmware 5.10. This
kit controls it from a Linux PC and changes its firmware.

> **Only for the nüvi 250 with hardware ID 0660** (`006-B0660-00`), firmware 5.10, and tested on a
> single unit. Firmware for the wrong model can leave a device unable to start, so do not try it on another nüvi. Use it
> at your own risk.

## What you can do

**Without flashing anything**

- your own vehicle and startup picture
- screenshots, clock, brightness, sound test, temperature and voltage log, service report
- open Garmin's hidden service menu
- a current map of the countries you pick, made from OpenStreetMap, for the SD card
- a second map that you draw yourself, with an [invented island](https://github.com/vuksavic/nuvi-kit/wiki/Creative) as the example (not tried on a device yet)

**With the modified firmware** (the names are [patches](https://github.com/vuksavic/nuvi-kit/wiki/Patches))

- the menus stay usable while the nüvi is plugged into the PC
- remote control: see the screen in a window and click to touch it
- the startup warning closes after 1.5 seconds instead of 10
- a "Service" row in Settings
- GPS no longer sets the year 2007 (tested in an emulator only)
- a start that is about 2 seconds shorter (`fast`)
- the PC draws on the nüvi's screen and gets the touches (`display`)
- your own programs in the Tools menu, from the internal storage or an SD card (`apps`, the SD card is not tried on a device yet).
  Examples in C are in `mods/apps`, one in TypeScript is in `mods/pocketjs`
- [for fun](https://github.com/vuksavic/nuvi-kit/wiki/Creative): the sky above you, a creature that eats kilometers, and a cockpit, music and departures panel for the desk
  (`apps`, tested in an emulator only)
- a faster map and Garmin's hidden drive recorder (`apps`)

## Start

```sh
pip install pyusb Pillow osmium        # tkinter and udisks2 come from your distribution, osmium is only for maps
python3 tools/nuvitool.py --test       # must say ok
python3 tools/nuvitool.py              # opens the window
```

Then follow [Getting started](https://github.com/vuksavic/nuvi-kit/wiki/Getting-started). Before you flash, read
[Flashing and recovery](https://github.com/vuksavic/nuvi-kit/wiki/Flashing-and-recovery).

## Wiki

The [**wiki**](https://github.com/vuksavic/nuvi-kit/wiki) explains the tool, the hidden features and how to recover from a bad flash. For
developers it documents the firmware, the USB packets and what we tried, including what failed.

## No Garmin files

This kit contains no firmware. The files in `mods/patches/` hold only the bytes we changed, and you apply them to the stock
firmware from your own nüvi. Do not add images, dumps, decompiled code or artwork from Garmin to this repository, and do
not share the firmware you build. `.gitignore` keeps the usual ones out.

## Contributing

- Say which hardware ID and firmware version you used, and whether you saw it on a device or only in the emulator.
- Never paste unit IDs, positions, unlock codes, `update.log` or `last_id.bin`. `nuvitool.py --report` is safe to share.
- Run the self-checks:

```sh
for t in live nuvi srf monitor gcd_tool maps panel; do python3 tools/$t.py test; done; python3 tools/nuvitool.py --test
python3 mods/apps/apps_test.py                              # needs clang, lld and pip install unicorn
python3 tools/fw.py test; python3 tools/packets.py test; python3 tools/movie.py test   # these need your imported stock firmware
```

To add another nüvi, start with [Other models](https://github.com/vuksavic/nuvi-kit/wiki/Other-models).

## License

[GPL-3.0](LICENSE): use, change and share it, and keep shared versions open under the same license.

The maps you build contain data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the ODbL. Keep that
credit if you share a map.

Not connected to Garmin. Garmin and nüvi are trademarks of Garmin Ltd. or its subsidiaries.
