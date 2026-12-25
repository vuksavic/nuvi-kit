# PocketJS apps

[PocketJS](https://github.com/pocket-nexus/pocketjs) apps are written in TypeScript with Solid components. Its compiler MicroTS
turns an app into Rust on the PC, so **no JavaScript engine runs on the nüvi**, and it cannot load `.js` files.

`mods/pocketjs` is a dashboard for the whole 320x240 screen: local time, GPS state, time since the start, and buttons for the
brightness. It needs the patch `apps`.

## Build and run

Needs git, bun, clang, lld, llvm and rustup. The comment at the top of `build.sh` has the two rustup commands.

```sh
git clone https://github.com/pocket-nexus/pocketjs
mods/pocketjs/build.sh pocketjs dash.bin
python3 mods/pocketjs/test.py dash.bin           # taps every button in an emulator
python3 tools/nuvitool.py --app dash.bin 60      # runs it for 60 seconds, or until Close
```

`nuvitool.py --push dash.bin` in storage mode puts it behind **Tools > Game** instead, see
[USB modes](USB-modes-and-live-link.md). There it runs until Close.

## How it fits together

| File | Job |
|---|---|
| `app/app.tsx`, `app/app.ts` | the picture and the logic |
| `src/lib.rs` | finds the button under the finger, draws with the PocketJS renderer into the screen buffer |
| `host.c` | calls the firmware: time, GPS state, brightness, touch, show the picture |

- The app gets everything from the nüvi as props (numbers) and sends wishes back as events. A new value needs a line in
  `app.tsx`, in `Device` and `props` in `lib.rs`, and in `struct device` and `look` in `host.c`.
- A button is a view with `onPress` and a `debugName` that ends in `Button`.
- The program switches to its own stack of 128 KB, because the layout uses more than the menu task has.
- If the Rust code panics, the program ends and its result is the line number as a negative number.

## Measured on our unit

| | Dashboard | iPod nano sample of PocketJS |
|---|---|---|
| Program | 1.08 MB | 1.9 MB |
| One redraw | 61 ms, whole screen | 27 ms, 176x132 |
| Frames per second | 29, redrawn only on changes | 30 |

The space for a program is 3 MB, including heap and stack. The sample needed 437 KB of heap and 42 KB of stack in the emulator.
