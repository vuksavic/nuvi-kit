# USB packets

Found on 2026-12-25 with `python3 tools/packets.py scan`. It runs every number from 0 to 0x1fff through
the firmware's own dispatchers in an emulator. An earlier run up to 0xffff found no packet above 0x4bf.
Result: 97 packets and 67 commands that call something. Numbers that only set a flag are missing from
the scan: commands `0x31` `0x32` `0x54` `0x55` `0x6e` `0x6f` are known from reading the code. A command is packet `0x0A` with a u16.

**Do not send unknown numbers to a device.** Some erase memory, delete data or write files.

"Seen" means the answer was read from a real unit. Everything else comes from the code.

## Reads

| Number | Answer | Content | |
|---|---|---|---|
| command `0x01` | `0x1b`, `0x1f`, `0x0c` | GPS almanac | seen |
| commands `0x03` `0x04` `0x06` `0x07` | `0x1b`, `0x0c` | Garmin's proximity points, routes, tracks, waypoints; 0 records on our unit | seen |
| command `0x02` | `0x11` | position. **Private** | |
| command `0x05` | `0x0e` | clock, UTC | seen |
| command `0x0e` | `0x26` | probably the unit ID. **Private** | seen |
| command `0x0f` | `0x1b`, `0xb3` | GPS clock by temperature: 121 records of 20 bytes, one per degree from -35 to 85 C | seen |
| command `0x31`, stop `0x32` | `0x33` | live position once a second. **Private** | seen |
| command `0x3f` | `0x5f` | map storage state and size | seen |
| command `0x48`, `0x276` | `0x6a`, `0x4b0` | part numbers of flash chips and circuit board | seen |
| command `0x70` | `0x1b`, `0x230` | map unlock codes. **Private** | seen |
| command `0x76` | `0x131` | system mode | seen |
| command `0x96`, `0x97` | `0xb0`, `0xf7` | flash chips, software list | seen |
| command `0x226` | `0x424` | chip ID (registers `0xfffe1800`), the first half is what `last_id.bin` holds. **Private** | seen |
| packet `0x59` | `0x5b`, `0x5a` | a named file from the map region (10) only | |
| packets `0x36b` `0x36f` `0x371` `0x374` `0x373` | `0x36c` `0x370` `0x372` `0x375` | screen and startup picture, see `live.py` | seen |
| packet `0x3d4` + u8 region | `0x3d5` | u32 size of a flash region | seen |
| packet `0x3f4` + u8 channel | `0x3f5` | sensor channel 0 to 9, raw and mV | seen |

Region sizes: 3 `0x3cf8000`, 5 `0x40000`, 13 `0xe0000`, 14 `0x6e0000` (main firmware), 16 `0x40000`,
34, 43 and 45 `0x20000`, 41 `0x200000`, 48 `0x5d800000` (internal storage). Region 8 has size 0.

## Does something

| Number | Effect | |
|---|---|---|
| packet `0x0e` | sets the clock chip, same data as the answer to command `0x05` | used by `live.py clock set` |
| packet `0x0f` + u16 | backlight, 0 to 100 percent, not stored; below 7 is dark | used by `live.py bright` |
| packet `0x21` + u16 | plays a tone of that many Hz until 0 stops it, 1 means 470 Hz | used by `live.py sound` |
| packet `0x2f` + u8 | system mode, 3 opens diagnostics | used by `live.py menu` |
| packet `0x6f` + u32 | presses a hardware key | not tried |
| command `0x68` | touch calibration | used by `live.py calibrate` |
| command `0x08` | turns the unit off | not tried |
| packet `0x3a4` | checksum of a flash region, answer `0x3a5`; also stores it as setting `0x108` | not tried |

## Never send

| Number | Why |
|---|---|
| packets `0x24` `0x2d` `0x4b` | erase and write flash regions (flashing) |
| packets `0x375` `0x377` | write pictures |
| packet `0x230` | replaces map unlock codes |
| packets `0x102` `0x20d`, commands `0x74` `0x98` `0x9b` `0xa2` `0xa6` `0x285` | delete or replace stored data |
| commands `0x27` `0x35` | search the `Garmin_scrn_` screenshots, probably delete them |
| command `0x12`, packet `0x3a2` | write a test file to the storage |

## No effect on this model

Packets `0x4a` `0x85` `0x87` `0x88` `0xfc` `0xff` `0x12c`-`0x130` `0x23a`-`0x23d` `0x23f`-`0x241` `0x386` `0x3a8` `0x3ac`
`0x3ad` `0x3b5` and commands `0x29` `0x2a` `0x2b` `0x53` `0x84` `0x85` only raise an event that nothing handles.
The remaining numbers in the scan's output have not been looked at.

## Commands that only read

Answers read from a real unit:

| Command | Answer | Content |
|---|---|---|
| `0x05` | `0x0e` | u8 month, u8 day, u16 year, u16 hour, u8 minute, u8 second |
| `0x48` | `0x6a`, twice | part numbers of the two flash chips |
| `0x76` | `0x131` | system mode, 0 normal, 3 diagnostics |
| `0x96` | `0xb0`, twice | per flash chip: index, number of 2 KiB pages, three unknown u32 |
| `0x97` | `0xf7` | software list: u16 id, u16 version, u32 flags (bit 0 = missing), three texts |
| `0x276` | `0x4b0` | circuit board part number |
| `0x0f` | `0xb3`, 121 times | i8 temperature in C at byte 0, u32 clock value at 4, u32 average over the satellites in use at 8, f64 current clock value at 12 (from the code) |
| `0x267` | `0x49c` | two i16: raw readings for 0 and 2500 mV of the voltage calibration, both -32768 if there is none (from the code) |
| `0x269` | `0x4c0` | u16 0 to 3, from setting `0x13a`, meaning unknown |
| `0x277`, `0x278` | `0x4b1`, `0x4b2` | u8 each, hardware variant read at startup. The second selects how the screen is set up (from the code) |

**Do not send packet `0x49c` to the nüvi.** It stores a new voltage calibration in region 34.

## Packets we added

Packet `0xf9` is a stock packet that answers with product data. Our firmware gives it extra meanings:

| Data | Effect | Patch |
|---|---|---|
| `STOR` | restart into storage mode | `verbose` and later |
| `TOUC`, u16 state, u16 x, u16 y | touch, answer `0xf9` with 1 or 0 | `touch` and later |
| `SCRN` | write to the screen, get touches | `display` and later |
| `LOAD`, `CALL`, `PEEK` | load and run a program, read memory | `apps` |

The data of the last four is in [USB modes](USB-modes-and-live-link.md).

## How a packet is handled

`0x100efaee` gets every packet, `0x100efefa` every command. Both pass it on to group handlers such as `0x100f132c`
(service commands), `0x100f0cdc` (transfers) and `0x1005423a` (pictures). In memory a packet is u32 ID, u32 length at +4, data
pointer at +8, and the sender at +`0xc`.

Garmin's texts call packet `0x3a4` "Spawn", but it only calculates checksums.
