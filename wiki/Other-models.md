# Other models

We have not tried any of this on another nüvi. Start with the steps that only read.

## Look, don't write

1. `nuvitool.py --mode` and `--monitor` only read.
2. Copy the whole drive to your PC.
3. `gcd_tool.py info GUPDATE.GCD` shows the hardware ID and parts of your update file.
4. Compare: does the main firmware have a u16 pair of hardware ID and version, and a text "Software Version"?

## Before the first flash

- Know the way back. Find out how your model enters flashing mode **with a broken main firmware**.
- Have the right stock image, and check its hardware ID twice.
- Flash the unchanged stock image first. If that works, the method works.

## What to change in the kit

| File | What |
|---|---|
| `tools/nuvitool.py` | `HWID`, `IMAGE_SIZE`, `IMAGE_ID`, `STOCK_SHA`, `LDR_SHA`, `TESTED` at the top |
| `tools/preboot_v8.py` | `HWID` |
| `tools/fw.py`, `tools/build_mod.py` | load address and **every** patch address. They fit only 0660 v5.10 |
| `tools/packets.py` | dispatcher addresses |

Do not remove the hardware ID checks. Add your model next to 0660.

## What we know about relatives

| Model | Known |
|---|---|
| nüvi 2xx, hardware ID 0834 | same version numbers, different image. It contains map drawing debug texts that 0660 lacks |
| nüvi 2x5W | loads at `0x60000`, main table of texts at `0x2db140` with 8,779 entries (not checked, the same method was wrong for 0660) |
| nüvi 24x5, 25x5 | storage mode only: no Garmin packets, so no live link |
