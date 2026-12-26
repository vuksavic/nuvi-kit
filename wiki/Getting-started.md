# Getting started

> **Only for the nüvi 250 with hardware ID 0660** (`006-B0660-00`), firmware 5.10. Firmware for the
> wrong model can leave a device unable to start. Use it at your own risk.

## 1. Install

Linux only. You need Python 3 with tkinter, `pyusb` and `Pillow`, plus `udisks2` for the storage options.
Maps of more than one region also need `osmium` (`pip install osmium`).

For access without root, put this line into `/etc/udev/rules.d/99-garmin-usb.rules` and plug the nüvi in again:

```
SUBSYSTEM=="usb", ATTRS{idVendor}=="091e", MODE="0666"
```

It lets every user of the PC access Garmin devices. Then check the tool itself, no nüvi needed:

```sh
python3 tools/nuvitool.py --test        # must say ok
```

## 2. Check your model

Look for `006-B0660-00` in `Garmin/GarminDevice.xml` on the nüvi's drive, or plug it in and run:

```sh
python3 tools/nuvitool.py --mode        # storage, running or flashing
python3 tools/nuvitool.py --status      # in storage mode: shows the firmware
```

A second nüvi 2xx has hardware ID **0834**, and its firmware 5.10 looks almost the same. Never flash the firmware of one
to the other.

## 3. Things you can do without flashing

- Copy your own vehicle or startup picture: [Vehicles and startup picture](Vehicles-and-splash.md)
- Open Garmin's hidden service menu: [Hidden features](Hidden-features.md)
- Use the live link (screenshots, clock, health check): open the service menu **on battery**, then plug the
  cable in. See [USB modes](USB-modes-and-live-link.md).

## 4. Make your own backup

Copy everything from the nüvi's drive to your PC, above all `Garmin/GUPDATE.GCD` if it is there. The
drive also holds your personal map unlock codes (`*.unl`, `*.gma`), so do not share the copy.

## 5. Make the modified firmware

The firmware belongs to Garmin, so we share only patches, and you apply them to your own copy.

1. Get stock firmware 5.10 for hardware ID 0660, from one of these:
   - `GUPDATE.GCD`. Ours was in the `Garmin` folder of the nüvi itself. It includes `Ldr.bin`, which the SD card
     method needs.
   - `rgn14.bin`, a dump that the nüvi writes to an SD card. See
     [Flashing and recovery](Flashing-and-recovery.md). Making it needs `Ldr.bin`.
2. Import it. The tool checks model and version by SHA-256:

   ```sh
   python3 tools/nuvitool.py --import GUPDATE.GCD
   ```
3. List the patches and apply one:

   ```sh
   python3 tools/nuvitool.py --patch
   python3 tools/nuvitool.py --patch touch      # writes pulls/firmware_touch.bin
   ```

Keep the result to yourself: it is Garmin's firmware with our changes. What each patch does is in
[Patches](Patches.md).

## 6. Flash it

Read [Flashing and recovery](Flashing-and-recovery.md) to the end first, then:

```sh
python3 tools/nuvitool.py --flash pulls/firmware_touch.bin
```

After that the nüvi keeps its menus while it is plugged in, and the live link is there at once.
