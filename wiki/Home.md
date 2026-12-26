# nuvi-kit wiki

How to use the kit and how the firmware of the nüvi 250 works, failed attempts included. Everything here is about hardware ID
0660 with firmware 5.10.

## If you own a nüvi 250

1. [Getting started](Getting-started.md): check your model, install the tool, first safe steps
2. [Using nuvitool](Using-nuvitool.md): every button and option
   - [Playing with it](Creative.md): an invented island, the sky above you, a creature, a panel for the desk
3. [Flashing and recovery](Flashing-and-recovery.md): **read this before you flash anything**
4. [Hidden features](Hidden-features.md): what the stock firmware can already do
5. [Vehicles and startup picture](Vehicles-and-splash.md): your own car and splash, no flashing needed

## How it works

- [The device](The-device.md): hardware, storage, flash regions
- [Firmware files](Firmware-files.md): the GCD container, images, checksums, versions
- [Patches](Patches.md): what our firmware changes, and how to add a change
- [Startup](Startup.md): what happens before the menu appears
- [Firmware internals](Firmware-internals.md): addresses, pages, events, strings, menus, map drawing
- [USB modes and live link](USB-modes-and-live-link.md): storage, live link, flashing mode, the protocol
- [USB packets](USB-packets.md): all 97 packets and 67 commands
- [PocketJS](PocketJS.md): apps written in TypeScript
- [Clock and GPS](Clock-and-GPS.md): the year 2007 bug, live position

## Working on it

- [Reverse engineering guide](Reverse-engineering.md): tools, method, and what we got wrong
- [Other models](Other-models.md): what it takes to support another nüvi
- [Open questions and ideas](Open-questions.md)
- [History](History.md): what happened when, including the dead ends
- [References](References.md)

## How sure are we?

| Word | Meaning |
|---|---|
| **confirmed** | seen on a real unit |
| **emulated** | the firmware's own code did this in an emulator, not yet on a unit |
| **from the code** | read in the disassembly or decompile, not run |
| **guess** | fits what we saw, not checked |

We had one unit to test on. The code is fully decompiled, but only a few dozen of its roughly 9,800 functions
have a confirmed purpose. Expect mistakes, and please report them.

This project is not connected to Garmin. It contains no Garmin files, and this wiki leaves out ways
around the map unlock codes.
