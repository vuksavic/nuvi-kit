# Reverse engineering guide

## Start here

```sh
python3 tools/nuvitool.py --import GUPDATE.GCD     # your own stock firmware
python3 tools/fw.py test
python3 tools/fw.py str 'Calculator'               # text name, index, and who uses it
python3 tools/fw.py ref 370b18                     # who points at this file offset
python3 tools/fw.py dis 6738e 673c2                # disassemble, file offsets
python3 tools/packets.py scan 0 100                # which USB packets do something
```

`fw.py` needs `capstone`, `packets.py` and `build_mod.py` need `unicorn`.

## Method

1. **Find an anchor.** A text index, a number you know (10,000 ms), a USB packet number, or a table.
2. **Read the code around it** and follow the callers.
3. **Run it in an emulator.** `emulate()` in `build_mod.py` runs any piece of the firmware with stubs for the rest.
4. **Look at the real device** with the live link before you change anything.
5. **Change one thing**, compare old and new in the emulator, then flash.

## Try a change in RAM first

A change can be tried without flashing, also one that runs at startup. The restart after an eject (`0x100e7d66(0)`, then `0x10233168`)
only jumps back to `0x10040000` in RAM. It does not read the image from flash again. So a change in RAM stays through that restart and is
gone once the nüvi is turned off.

1. Write a program for `nuvitool.py --app` that changes the words. It has to compare each old word first and stop if one differs.
2. The image is write protected. Give the program access to all memory for that moment (CP15 register 3 = `0xffffffff`), then restore it.
3. Clean and drop the caches: `0x1023278c`, then `0x10232ae0`.
4. Read the words back with the live link. Then switch to storage mode and release, if the change is in the startup.

A bad change still freezes the nüvi until you turn it off. Ours froze three times that way, always because of a mistake in our code.
The checksum at the end of the image is not in RAM, so leave it out.

**Unused functions are not always free space.** Code nearby may load its numbers from inside them. We overwrote such numbers at
`0x101150ac`, and the maps froze the start. `check_room()` in `build_mod.py` looks for loads, jumps and pointers into the space. It reads
everything as Thumb code, so it reports jumps in ARM code that do not exist. Look at each one before you allow it.

To see what a task does, save the stacks of all tasks every 250 ms. To see where a draw spends its instructions, run it in the
emulator and fetch each block of RAM from the nüvi when it is first used.

## Decompiling

- Ghidra: import `stock/firmware.bin` as ARM v5T little-endian, **base address `0x10040000`**. Force Thumb where it finds no
  code, and expect about 9,800 functions in the first 2 MB.
- Code is dense up to about `0x1f9000`. "Functions" after that are mostly data.
- `DAT_...` names in the decompile are usually numbers stored next to the code.
- Ghidra 12.2 has no Jython. Use `pyghidra`, with `GHIDRA_INSTALL_DIR` set. Open a project with an absolute path, and use
  `pyghidra.consume_program`.
- `objdump` needs ARM support. `r2 -a arm -b 32` works too.
- Do not publish the decompile. It is made from Garmin's code.

## What we got wrong

| Assumption | Result |
|---|---|
| the image loads at `0x10000000` | `0x10040000`. With the wrong base every pointer is off, and nothing seems to have callers. Most of our early analysis was useless because of this. Test: count how many pointers land on the start of a text |
| the text table has 1,945 entries at `0x49bdfc` | 2,041 at `0x49bc7c`. All indices were 96 too low |
| the warning page is a picture, because its text has no users | a result of the two errors above |
| the Tools are locked for this model | they were never locked, only on the second screen |
| the map has a speed limit to remove | it has none |
| a finger on the screen starts flashing mode | the power switch does |
| the SD script does not work on this unit | the file was UTF-16 instead of ASCII |
| the firmware cannot send positions over USB | it can |
| `last_id.bin` belongs to `Ldr.bin` | it is the chip ID of the unit |
| the image is writable, it is in RAM | it is mapped read-only |
| the start waits 8 s for an SD card | the same with a card. It was the language files |
| the start waits 8 s for the flash scan | the scan takes 1.6 s. We had divided the whole gap by the number of reads instead of timing one |
| 17 % fewer instructions make a draw 17 % faster | 10 % |

If no text and no function seems to have a user, check the load address first.

## USB packets

`packets.py` puts every number through the firmware's own dispatchers and notes which functions it reaches. The rest of the
firmware is replaced by stubs that return 0, then 1.

- It can miss branches that need another value, and numbers that only set a flag.
- **Never try unknown numbers on a device.** Some delete data. Trace first, then send.

## Private data

Dumps, logs and answers can contain the unit ID, the chip ID, positions and map unlock codes. Look for them
before you share anything: `update.log`, `last_id.bin`, `GarminDevice.xml`, `*.unl`, GPS output. `--report` leaves out
the unit ID and position.
