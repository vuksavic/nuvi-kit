# USB modes and live link

| USB ID | Mode | Speaks |
|---|---|---|
| `091e:2294` | storage | normal USB drive |
| `091e:0003`, name "nüvi 250" | live link of the running firmware | Garmin packets |
| `091e:0003`, name "nüvi 2xx" | flashing mode or LOADER | Garmin packets, little more than flashing |

**Never start a flasher on the live link.** Our flasher checks the name and stops.

## Getting the live link

- **Stock:** open the service menu on battery ([how](Hidden-features.md)), then plug in. Exit returns to the menus and
  the link stays up. Confirmed.
- **Our firmware:** plug in.

Linux binds its `garmin_gps` driver and offers `/dev/ttyUSB0`. Our tools take the device over and give it back.

## What decides the mode

- Cable state: byte `0x10933428`. 10 is a PC, 9 another source, 11 not known yet. Three equal samples are needed
  (`0x100e0312`).
- Event `0x130` in `0x1005673e` handles a change. With state 9 or in diagnostics it starts USB without a
  restart (`0x100ed048`). With state 10 it restarts with reason `0xb` (`0x100ed008`).
- The state comes from the voltage on the ID pin of the USB socket (table `0x103c40f4`). Diagnostics shows voltage and name, 3.30 V and
  "USB Type-B" with a normal cable. The other names: USB Type-A 0 to 0.11 V, GXM30 0.19 to 0.41, OEM Mount 0.49 to 0.71, Serial Master
  0.79 to 1.01, Serial Slave 1.39 to 1.60, Power Cable 1.99 to 2.20, USB Factory 2.59 to 2.80. "USB Factory" is state 9, so such a cable
  should give the live link on the stock firmware (not tried). We found no code that uses the serial states.
- `0x10b41b0d` is 1, storage, only after reason `0xb`. Otherwise the firmware speaks Garmin packets.

What we saw on the unit:

- With our firmware, starting with the cable in goes to the menu. Stock goes to storage. The check at `0x10093098` seems to run
  before the cable state is known. The storage command exists for this reason.
- The storage command takes about 2.3 seconds, and the link comes back about 17 seconds after an eject.
- With the live link up, the power switch shows "Charging Battery. Slide the Power key to turn on." The link survives.

## Packets

Endpoints: bulk out `0x03`, bulk in `0x81`, interrupt in `0x82`. "Data available" comes on `0x82`, the data on `0x81`.

```
u8 type   0 = USB layer, 0x14 = application
u8[3]     0
u16 id
u8[2]     0
u32 length
data
```

1. Send type 0, ID 5 (start session). The nüvi answers with ID 6 and its unit ID, which is **private**.
2. Send type `0x14`, ID `0xfe`. The answer `0xff` holds u16 product ID (660), u16 version and the name. `0xfd` lists
   protocols, `0xf8` more names.
3. Commands are packet `0x0a` with a u16.

This is Garmin's documented device interface, with many additions. All of them: [USB packets](USB-packets.md).

In flashing mode, asking for the product once a second keeps the session open. Without traffic it ends after about 12
seconds.

## Screenshots

| Step | Send | Answer |
|---|---|---|
| name | `0x36b` + u16 image | `0x36c` text |
| size | `0x36f` + u16 image | `0x370`: from byte 4 u16 height, width, bytes per row |
| open | `0x371` + u16 image | `0x372` handle, 0 = refused |
| read | `0x374` + handle | `0x375` handle + pixels, RGB565 |
| close | `0x373` + handle | |

Image 0 is the screen, image 1 the startup picture. Always close, also after an error. Asking for 8 pieces ahead
takes 0.47 s per picture, one at a time takes 1.3 s, and so do 16.

**`0x375` and `0x377` in the other direction write pictures.** Never send them.

## In diagnostics

While the service page is open, the nüvi sends two packets about once a second without being asked:

| Packet | Content |
|---|---|
| `0x27` | s16, temperature 1 in °C |
| `0x28` | two u16: unknown, then VMAX in mV |

`--health` logs them. After you leave diagnostics it can take several seconds until it opens again.

## The nüvi as a display (patch `display`)

Confirmed. A full picture takes 0.36 seconds, 10 changed rows 22 ms. In Python, `live.Screen` does all of this:

```python
with live.Link() as link, live.Screen(link) as screen:
    touches = screen.draw(picture)      # a Pillow image; call it at least every 2 seconds
```

| Packet `0xf9` to the nüvi | Meaning |
|---|---|
| `SCRN`, u32 offset, pixels | write pixels at this byte offset. Without pixels it only asks for touches |
| `SCRN`, `0xffffffff` | give the screen back |

The answer is `0xf9`: u8 done, u8 number of touches (8 at most), then u16 state, x and y for each. States are the same as for
remote touches. After 3 seconds without a packet the menus come back at their next redraw, or at the first tap. That tap does
nothing else. Screenshots still show the hidden menus.

**Keep packets under 4,096 bytes, including the 12 bytes of the header.** The receive buffer at `0x10b5ea90` has this size,
and `0x100fc67c` copies into it without a check.

## Programs from the PC (patch `apps`)

`nuvitool.py --app mods/apps/plasma.c` compiles, loads and runs a program. `mods/apps/nuvi.h` lists what it can use. The color
demo showed 327 pictures in 10 seconds on our unit. Memory reading runs at 248 kB/s.

| Packet `0xf9` to the nüvi | Answer | Meaning |
|---|---|---|
| `LOAD`, u32 offset, bytes | u8 done | write into the program area, 3 MB from `0x11651000` |
| `CALL`, u32 function, 4 x u32 | u8 1 | run a function once, in the task of the menus |
| `PEEK`, u32 address, u32 size | the bytes | read memory, 1,024 bytes at most |

The result of the last call is at `0x11e8301c`, the number of finished calls at `0x11e83020`.

A program has full access to the device, including its flash memory, and nothing checks what it does. Run only programs that
you have read. The menus stand still while it runs, and it is gone after a restart.

`mods/apps/bricks.c` is a brick game for the finger. It shows how a program gets touches:

- `own_screen()` in every round of the loop takes the screen and the touches, `leave_screen()` gives them back.
- `next_touch()` returns the waiting touches. The panel code reports one movement and then waits until the menus ask for the
  next (`0x100781e0` sets the byte `0x10836401`). `next_touch()` sets that byte, because the menus stand still.

`mods/apps/nuvi.h` also has the clock and the GPS: speed, heading, elevation, position and the number of satellites received.

It also has files: `load_file(L"0:/Garmin/Apps/x.sav", &data, sizeof data)` and `save_file`. `0:` is the internal storage, `1:` the SD
card. The firmware opens with `0x100c60c6` (mode 1 reads, `0x1a` creates or empties), reads with `0x100c5f94`, writes with `0x100c6ffa`
and closes with `0x100c5f34`. This ran only in the emulator so far.

`LOAD` also works while a program runs. `mods/apps/panel.c` gets its numbers that way, at the end of the program area. See
[Playing with it](Creative.md), also for the emulator that checks programs without a nüvi.

**No screenshot while a program runs.** The screenshot takes a lock that the task of the menus needs. After two requests during
a game our nüvi stopped with "RTL Trap", error `6E5D8009`, and needed the power switch. `nuvitool.py` now refuses.

### Start a program without the PC

The Tools menu lists the `.bin` files in `Garmin/Apps` after its own entries, behind the down arrow. Internal storage comes
first, then the SD card, up to 16 programs. The menu shows the file name without `.bin`, cut after 19 characters.

1. Switch to storage mode: `nuvitool.py --storage`
2. Copy a program: `nuvitool.py --push mods/apps/bricks.c`. This compiles it and stores it as `Garmin/Apps/Bricks.bin`.
3. Restart to the menu: `nuvitool.py --release`

For the SD card, put the same `.bin` files into `Garmin/Apps` on the card with the PC. `--push` never replaces a file. Delete the
old one first if you have a new version. The program gets four zeros as arguments. Nothing runs at startup, so a broken program
cannot keep the nüvi from starting.

**Tools > Drive Recorder** opens the hidden page "Logging Control", see [Hidden features](Hidden-features.md).
