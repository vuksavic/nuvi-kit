# Hidden features

All of this is in the stock firmware. Nothing here needs flashing.

## Service menu (confirmed)

On the main menu ("Where to?"), touch and hold the spot **just left of the top right corner** for 5 seconds, about
where the battery icon is. Exactly: x 190-250, y 0-30 of the 320x240 screen. Sliding out cancels it.

From a PC on the live link: `nuvitool.py --service-menu on`. Our firmware also has a "Service" row in Settings.

It shows GPS signal, battery, temperatures, versions, flash regions, and tests for memory, card and sound. Leave it with
Exit. The startup picture appears, but the nüvi does not restart.

**Leave these alone.** They change or write something we have not traced:

- `+/-VCOMDC` and `+/-Contrast`
- `Start RW Test`
- `Clr Chksums`

The hold does not check for the battery icon, so it should also work with a cable in (not tried).

In the code: handler `0x1008d31c`, the 5,000 ms at `0x1008d460`, page `0x100a1c56`.

## Touch calibration (seen by accident)

For taps that land in the wrong place. Turn the nüvi off, then hold the power switch for about 30 seconds without a
cable. Dots appear near the edges.

**Tap them precisely. The result replaces the stored calibration.** The page also appears if none is stored.

`nuvitool.py --calibrate` should open it too (not tried).

## Tools

Picture Viewer, Calculator, Currency Converter, Unit Converter and World Clock are in the Tools menu, behind the down arrow.

## Your own startup picture (confirmed)

Picture Viewer has a checkbox for it. See [Vehicles and startup picture](Vehicles-and-splash.md).

## Screenshots on the device

Settings, Display, Screen Shot. A camera button appears and saves a BMP to `Garmin/scrn/`. From the code, not tried. Over
the live link, `nuvitool.py --screenshot` works on any page and is confirmed.

## GPS simulator and usage modes

Settings, System holds GPS Simulator, Usage Mode and Units. From the code, not tried.

## Features named in the texts

The image contains 2,041 text names for a whole family of devices, and the nüvi 250 uses a fraction of them. So a name in
this table does not prove that the feature works here.

| Theme | Examples |
|---|---|
| Boats | buoys, light characters, IALA regions, depths, tides, anchorages, marinas, VHF bands |
| Trucks | truck stops, scales, washes, parking. Usage modes automobile, truck, bicycle, pedestrian, off road |
| Media | slide show, movie player texts, a full JPEG decoder, Ogg Vorbis |
| Tools | track logging, proximity alerts, safety camera types |
| Theft protection | Garmin Lock, PIN, security location |
| Brands | BMW Mini, Harley-Davidson, Suzuki, Land Rover, car rental companies, Marco Polo and other guides |

The boat vocabulary suggests that the firmware shares its origin with Garmin's chartplotters (guess).
