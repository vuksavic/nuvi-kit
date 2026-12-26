# Playing with it

Four things that Garmin did not plan. **None of them ran on a nüvi yet.** The programs ran in an emulator with a pretended clock,
GPS, finger and storage (`mods/apps/apps_test.py`), and the island map was only compiled and searched for its names.

## An island that does not exist

`mods/worlds/nemo.py` draws an island at Point Nemo in the South Pacific, the place in the sea that is farthest from any land. It has
six towns, roads, house numbers, lakes and a roundabout called The Point.

```sh
python3 mods/worlds/nemo.py nemo.osm nemo.png
python3 tools/nuvitool.py --map-own nemo.osm --card /run/media/me/CARD
```

`--map-own` compiles any OpenStreetMap file up to 100 MB, for example one drawn in JOSM. It writes `gmapsup1.img`, and your real map stays
`gmapsupp.img`. The firmware has both names in its code, so it should load both. Remove `Garmin/gmapsup1.img` from the card to get rid
of the island. The search looks near your position first, so set one on the island, or search for the town Nowhere. Turn the GPS off
or use the simulator to drive there.

## The sky above you

`mods/apps/sky.c` shows the stars, constellations, planets, Sun and Moon above your position, now. While you drive, your direction is at
the top. East is on the left, as when you look up.

- Tap a star, planet or constellation: its name, direction and height above the horizon in degrees.
- Drag sideways: hours. Drag up or down: days. **NOW** goes back.
- **LINES** hides the constellations.
- Without GPS it uses the last position it saw, and before the first one a guess from the time zone. It says so.

The tables reach from December 2026 to January 2037. `mods/apps/sky_data.py` makes new ones (`pip install ephem`). In 36 random times and
places the objects were at most 1.4 pixels from where PyEphem puts them.

## A creature that lives on kilometers

`mods/apps/creature.c` starts as an egg and hatches after the first kilometer. It grows at 50, 500 and 5,000 km.

- It eats the distance you drive, and gets hungry in about 8 days. It never dies, it only looks sad.
- It sleeps after a minute without driving. Tap it to pet it.
- How you drive shapes it: climbing 1,000 m gives horns, 50 km at night stars, every 20 new places a spot.
- It eats only while its program is open, and then the map is not visible. When you open it somewhere else, it also gets the straight
  distance from its last position.
- It saves itself every 2 minutes and at X, in `Garmin/Apps/creature1.sav` and `creature2.sav` in turn. Both files hold your last
  position and about 256 places, so do not share them. Delete both to start with a new egg.

## A panel for the desk

`nuvitool.py --panel` loads `mods/apps/panel.c` and sends it numbers of this PC, 20 times a second at most. Tap to change the face:

1. **Cockpit:** a busy processor lifts the nose, downloads and uploads tilt the horizon. Free memory is the fuel, the temperature the
   engine, the disk the cargo. Warnings: `STALL` over 90 % load, `LOW FUEL` under 12 % free memory, `ENGINE FIRE` over 96 °C.
2. **Music:** what the PC plays, as 16 bars. Needs `parec`. It listens to the output, not to a microphone.
3. **Departures:** the next timers of systemd, or your own list with `--panel day.txt`:

```
09:15 Coffee | hot
14:30 Dentist | on time
```

The list is read again every 20 seconds. The time must come first, and only 12 letters of the name and 7 of the note fit. X on the nüvi
or Ctrl-C ends it. Nothing leaves the PC except over the USB cable.

## Start the programs

The sky and the creature need the firmware with the patch `apps`, and clang and lld on the PC.

```sh
python3 tools/nuvitool.py --app mods/apps/sky.c 60       # over USB, for 60 seconds
python3 tools/nuvitool.py --push mods/apps/sky.c         # in storage mode: into the Tools menu
```

**Try a new program with `--app` first.** It is gone after a restart. The creature writes files on the internal storage, and the sky writes
one when it has a position. We found the firmware's functions for that in its code, and they have not run on a unit from our programs. Copy
the whole drive of the nüvi to the PC in storage mode before the first try.

## Check your own program without a nüvi

```sh
pip install unicorn
python3 mods/apps/apps_test.py pictures       # an existing folder: also saves pictures there
```

`emulate.run()` in `mods/apps/emulate.py` runs any program of this folder and returns its result and all its pictures.
