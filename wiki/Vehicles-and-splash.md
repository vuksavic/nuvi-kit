# Vehicles and startup picture

Neither needs flashing. Both are confirmed on a real unit.

## Your own vehicle

The vehicle page lists every `.srf` file in `Garmin/Vehicle/` on the drive. The brand vehicles of special editions are
ordinary files too.

1. Copy a vehicle from your nüvi's `Garmin/Vehicle/` folder to the PC.
2. Turn it into pictures: `nuvitool.py --vehicle-to-png car_blue.srf car`. This gives `car_0.png` and `car_1.png`.
3. Change the pictures. Keep their size and the place of each frame.
4. Turn them back: `nuvitool.py --vehicle-from-png car_blue.srf car my_car.srf`.
5. In storage mode: `nuvitool.py --push my_car.srf`, then `--release`.
6. Pick it on the nüvi in the vehicle settings.

A recolored Garmin vehicle is still Garmin's artwork, so do not publish it.

### The .srf format

- Starts with `GARMIN BITMAP 01`. Records follow: u32 tag, u32 length, data.

| Tag | Content |
|---|---|
| 0 | picture header: u32 0, u16 height, u16 width, u16 format, u16 bytes per row, u32 0 |
| 11 | mask, one byte per pixel: 0 is solid, 128 is transparent |
| 1 | pixels, RGB565 |

- A vehicle has two pictures with 36 frames each, one frame per 10 degrees: 80x80 (2880x80) and 70x70 (2520x70).
- `0xff` fills the rest. The last byte makes the sum of all bytes 0 mod 256.

`--push` checks frame sizes and checksum before it copies.

## Your own startup picture

A ready one is in `mods/splash/back_on_the_road.jpg`. `make.py` next to it draws it, so you can change text and colors.

1. In storage mode: `nuvitool.py --push picture.jpg`. The tool crops and scales it to 320x180 and saves it as a simple JPEG.
2. `--release`, then on the nüvi: Tools, Picture Viewer, open the picture and tick the startup picture box.

There are two places for it: 0 is Garmin's logo, 1 is yours. Ticking writes only place 1 (`0x100a7226`). Unticking copies
Garmin's logo back (`0x10093474`), so you cannot lose the original.

`nuvitool.py --splash` saves the current one to the PC.
