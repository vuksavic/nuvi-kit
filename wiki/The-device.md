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
| 34 | `0x20000` | nearly empty, starts with the same mark as region 13 |
| 45 | `0x20000` | empty |
| 41 | `0x200000` | unknown. Neither LOADER nor the read function of the firmware can read it |
| 43 | `0x20000` | X-Loader software 2.50 |
| 48 | `0x5d800000` | internal drive, with the flash translation layer (FTL) |
| 49 | `0x5bb5d000` | detailed map |

The firmware has names for more regions (`0x103b05ac`), which our unit does not use: 10 Suppmap, 21 and 22 Suppmap1 and 2, 46 custom POI,
50 and 76 dealer database and POI, 51 store demo, 77 a second map, 245 remote software, 247 GXM30, 248 GTM20. It has no name for
34 and 41.

The bootloader is region 5: all 169,216 used bytes of the region are in Garmin's decrypted boot file. In the
update that file has the stream number 8, which some notes call "region 8". We never write it: it is the way back after a bad flash.

`nuvitool.py --backup FOLDER` copies regions 5, 13, 16, 34 and 45 to the PC (patch `apps`). It only reads. **Keep the copy of
region 13 private**, it holds map unlock codes and favorites. We have not tried to write a backup back.

## Sensors

Packet `0x3f4` reads ten sensor channels. On our unit with the cable in: channel 2 about 3.3 V, channels
4 to 9 between 1.5 and 2.0 V, channels 0, 1 and 3 near 0. We do not know which is which. The service page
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
