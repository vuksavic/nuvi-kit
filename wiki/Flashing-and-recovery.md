# Flashing and recovery

## Rules

1. **Write only region 14**, the main firmware. A bad flash is repaired through the bootloader, so never
   write that one. `nuvitool.py` only writes region 14, but `preboot_v8.py` takes any region number.
2. **Never put a `GUPDATE.GCD` on the internal storage to flash it.** On our unit that path hung in the middle and
   left the main firmware erased.
3. **Never flash firmware for another hardware ID**, not even 0834 with the same version number.
4. Charge the battery first, and leave the cable in until the tool says it is finished.
5. Do not pipe the flasher into `head` or similar. That kills it in the middle of the write.
6. Change one thing at a time.

There is no signature check. The bootloader accepts any image for the right region, including a broken one.

## Flash

```sh
python3 tools/nuvitool.py --flash pulls/firmware_touch.bin
```

1. Turn the nüvi off, unplug the USB cable and take the SD card out.
2. Start the command. It waits for the nüvi.
3. Slide the power switch and **hold it**. While holding, plug the cable in.
4. Keep holding for 20 seconds. The write starts by itself and takes about 40 seconds.
5. Leave the cable in until the tool has turned the nüvi off. Then unplug it and turn it on.

The log must show `STATUS 0x004a: 00 00` right after the start. Without it the tool sends no data.

If the nüvi starts normally instead, nothing was written: unplug it, turn it off and repeat from step 3.

## When something goes wrong

| What you see | What to do |
|---|---|
| `LOADER LOADING...` and the switch does nothing | SD card out, plug the cable in, `nuvitool.py --power-off`. Then start normally. Seen after three of three flashes from the boot block, which is why `--flash` now turns the nüvi off itself (tried on a simulated device only) |
| Garmin logo, then it turns off | the main firmware crashes. Flash a good image, holding the switch as above |
| `INTERRUPTED` | the image is incomplete. Run the same command again |
| `SYSTEM SOFTWARE MISSING` | region 14 is erased. The nüvi then goes to flashing mode by itself. Flash a good image |
| dots to tap appear | you held the switch for about 30 seconds. Tap them precisely: this is the touch calibration and it is stored |
| update screen again and again | a `GUPDATE.GCD` on the drive has another version than the firmware. See below |
| "software is older than current, continue?" | the same version check. Get to storage mode and delete the `GUPDATE.GCD` |

A good image to go back to is the stock firmware (`stock/firmware.bin` after `--import`) or
`--patch marker`.

### The endless update loop

At startup the firmware compares its own version with a `Garmin/GUPDATE.GCD` on the drive. If they differ, it starts
an update. We once built a GCD that said 5.20 but contained an image that said 5.10, so it updated forever and
finally hung. The way out was to flash an image with a *higher* version (5.99) over USB, start it, and delete the
file. That is why our images say 5.99.

If you build a GCD anyway: the version is in the GCD descriptor and twice in the image (`0x383af8` as a number,
`0x383b1e` as text). All three must match.

## Ways into flashing mode

| Way | State |
|---|---|
| **Hold the power switch**, plug in the cable | confirmed, works even when the main firmware is broken |
| **SD card script**, starts LOADER | confirmed, but needs a main firmware that starts |
| main firmware erased | confirmed, goes there by itself |
| finger on the screen while plugging in | worked about half the time on 2026-12-19, and never since. In the code only the switch counts |

In the code, the boot block checks the switch every 300 ms (`0x100150ec`). After 6 checks it starts USB, after 100
checks (30 s) it gives up and opens the touch calibration. We have not written down which direction of the
switch counts.

Flashing mode and the live link use the same USB ID, `091e:0003`. Tell them apart by the name: flashing mode
says "nüvi **2xx**", the running firmware "nüvi **250**". `--flash` checks this.

## The SD card script

LOADER can run a small script from an SD card. We use it to copy the firmware to the card.

```sh
python3 tools/nuvitool.py --sd-arm /path/to/card      # needs Ldr.bin from --import
```

1. Put the card in, unplug USB and start on battery. The nüvi stops at LOADER.
2. Wait several minutes.
3. Put the card into the PC: `--sd-backup /path/to/card`, then `--sd-disarm /path/to/card`.

What `--sd-arm` writes to `Garmin/Updater/0660/`:

- `Ldr.bin`: the boot file from Garmin's update
- an empty `update.log`
- `update.txt` with `rrgn,14,1:/rgn14.bin` and `rrgn,41,1:/rgn41.bin`

Things to know:

- The script must be **plain ASCII**. UTF-16 gives "Invalid line" in `update.log`.
- LOADER writes `last_id.bin` after a run. With it on the card, the next start is normal. It holds the
  **chip ID of your nüvi**, so a copy from another unit does not work, and it is private. `update.log` contains your
  unit ID.
- `rrgn` reads a region. It worked for 14 (7,208,960 bytes, the first 5,744,128 are the image). Region 41 gave "Error".
- `xrgn` (write), `ergn` (erase), `copy`, `copydir`, `reboot`, `del`, `fftl` and `chksum` exist too. Not tried.
- The main firmware starts `Ldr.bin`, the bootloader does not. After a firmware that crashes at startup, this way is gone.

## The write protocol

Garmin USB packets, application layer (type `0x14`):

| Packet | Data | Meaning |
|---|---|---|
| `0x4b` RgnStart | u16 region | erases and opens the region |
| `0x4a` RgnStatus | u16 | answer, `00 00` is good |
| `0x24` RgnData | u32 offset, then bytes | 512 bytes per packet work, about 165 kB/s. 2,048 worked too, at twice the speed (one flash, read back and compared) |
| `0x2d` RgnCmplt | u16 region | finished |
| `0x3a9` RgnProgress | | may appear |
| `0x0a` with u16 `8` | | turn off |

We learned this from Garmin's own `Updater.exe`. A396, the protocol for it, is missing from the
list that flashing mode sends (`P000 L001 A010`). It works anyway. A flash started from LOADER restarts the nüvi by itself. One from the boot block does not.

RgnCmplt gave no visible answer in our logs, so the tool cannot prove that the last step succeeded. It only checks that
the nüvi still answers.
