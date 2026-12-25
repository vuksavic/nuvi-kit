# Firmware files

## GUPDATE.GCD

Garmin's update container. `python3 tools/gcd_tool.py info FILE` shows what is inside and checks it.

- It starts with `GARMIN` and a u16 version. Records follow from offset 8: u16 ID, u16 length, data, all little-endian.

| Record | Meaning |
|---|---|
| `0x0001` | checkpoint: all bytes of the file up to here sum to 0 mod 256 |
| `0x0002` | filler |
| `0x0003` | part number, 6 bits per character |
| `0x0005` | copyright |
| `0x0006`, `0x0007` | descriptor types and values: hardware ID, version, XOR byte, length |
| `0x0008` | boot file (`boot.bin`), identical to `Ldr.bin` |
| `0x02bd` | main firmware (`fw_all`) |
| `0xffff` | end |

- **Hardware ID:** field 9 of each descriptor, `94 02` for 0660 and `42 03` for 0834. Its place varies, because the
  `0x0006` record before the descriptor decides which fields follow and how long they are.
- The part number in the container is the same for both, so it does not tell them apart.
- The XOR byte is 0, and the parts are plain, uncompressed code and data. We searched 5.10 for the signature checks of
  later Garmin models and found none.

## Main firmware

| | |
|---|---|
| Size | 5,744,128 bytes in a region of 7,208,960. The rest is empty (`0xff`) |
| Load address | `0x10040000`, so file offset = address - `0x10040000` |
| Stock 5.10 SHA-256 | starts with `60c5ed341fb1` |
| Hardware ID and version | u16 pair at `0x383af8` (660, 510) |
| Version text | UTF-16 at `0x383b1e`, after "Software Version" at `0x383afc` |
| Checksum | all bytes sum to 0 mod 256, the last byte makes it fit |

An image with a wrong sum still started after a USB flash. We keep the sum right anyway.

| Offsets | Content |
|---|---|
| `0x000000`-`0x1f9000` | code, about 9,800 functions, nearly all Thumb |
| `0x1f9000` to the end | data: strings, translations, fonts, pictures, sounds, tables. 64% of the image |
| `0x49bc7c` | table of 2,041 pointers to the UI string names |

## Boot file

`boot.bin` is 344,440 bytes, also linked for `0x10040000`. It has two parts:

- First part: LOADER, with the script commands, the GCD reader and USB.
- Second part, from file offset `0x29758`: the boot block, which runs at `0x10000000` and handles the power switch.

LOADER's texts name its commands around `0x16428`, and the script reader is near `0x16538`.

## Versions

| Compared | What changed, judging by the texts |
|---|---|
| 3.40 to 5.10 (0660) | second map file, Ogg Vorbis voices, brand vehicles (BMW Mini, Harley-Davidson, Suzuki, Land Rover), Europcar points of interest |
| 5.00 to 5.10 (0834) | second map on the SD card (`gmapsup1.img`), nothing else visible |

Version 5.10 was Garmin's last one for this model.
