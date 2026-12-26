# Design: OpenStreetMap maps in nuvitool

Status: approved on 2026-12-26. Items marked *(call)* were decided by the author of this document, not by the owner.

## Intent

An owner of a nüvi 250 picks countries from a list, and nuvitool turns them into one map file for the nüvi. The tool is
meant to be distributed, so it fetches everything it needs by itself: the list of countries, the map data, the compilers
and, if missing, Java. The build itself was already worked out by hand in the separate `nuvi-maps` folder for Serbia,
Croatia and Hungary. This makes it available to everyone, for any region.

## Goals

- Pick one or more regions in the window or the terminal, start one action, get `maps/gmapsupp.img`.
- The map has routing across the borders of the picked countries and address search.
- Copy the map to the SD card.
- An interrupted download continues. Everything downloaded is reused for the next build.

## Non-goals

- Custom map styles, contour lines, or picking an area smaller than a Geofabrik region.
- Copying to the internal storage. It is 1.5 GB and holds Garmin's own map.
- Automatic updates, and Windows or macOS.

## Must not happen

- An existing map on the card is deleted or damaged.
- A half-finished or unchecked map is copied to the card.
- Map data, compilers or Java end up in the git repository.
- The rest of nuvitool stops working because Java or `osmium` is missing.

## Approaches

1. **Merge the countries, compile one map. Picked by the owner**, with an automatic Java download. Needs the Python
   package `osmium`. A changed selection compiles everything again.
2. Compile each country separately. No merge, and one country can be updated alone. Routes would probably stop at
   borders, and the wiki knows only two map file names.
3. Approach 1 in a Docker container. No Java or `osmium` to install, but Docker is a bigger requirement than all others
   together. The Java download removes its main advantage.

Java itself cannot be avoided: mkgmap and splitter are Java programs, and we know no maintained open-source replacement.

## What we measured

| Check | Result |
| --- | --- |
| splitter with two overlapping extracts, not merged | fails: `Node ids are not sorted` |
| the same after merging with `osmium` | works, 39,556 duplicates removed, none left in the tiles |
| Temurin 21 with splitter r654 and mkgmap r4924 | works: Kosovo and Montenegro, 44 MB map, 44 s in mkgmap |
| Serbia, Croatia and Hungary, 781 MB of extracts | 477 MB map, 2:21 min in splitter, 4:32 min in mkgmap |
| style and Cyrillic table generated from the mkgmap download | identical to the files in `nuvi-maps` |
| MD5 of a Geofabrik `-latest` file | can differ for a while after the nightly update. The dated file and its own `.md5` agree |

The two-country map was not tried on a nüvi.

## Using it

The window gets a tab **Maps**. It works in every USB mode, also without a nüvi.

```
Search [ser        ]  [Refresh list]
  Europe                    Selected                [Remove]
    Serbia                    Serbia   245 MB
                              Croatia  203 MB
SD card folder (optional) [                    ] [Choose...]
[ ] Download newer map data
[Build map]  [Copy to SD card]
The first build also downloads 2.9 GB, once.
```

- The list is a tree: continent, country, and smaller regions where Geofabrik has them. Double click or Enter adds one.
- Geofabrik's list has no sizes, so the size is asked for when a region is added, without blocking the window. *(call)*
- If a card folder is set, **Build map** copies the finished map to it. **Copy to SD card** copies the last map again.

| Option | Does |
| --- | --- |
| `--map-list [TEXT]` | lists region IDs and names, filtered by TEXT |
| `--map REGION...` | downloads, compiles and checks `maps/gmapsupp.img` |
| `--map-copy CARD` | copies the last map to the card |
| `--card CARD` | with `--map`: also copy it when done |
| `--map-refresh` | with `--map`: download extracts again if Geofabrik has newer ones, with `--map-list`: a newer list |

Unknown region IDs are refused before any download, with similar IDs as a hint.

## Parts

- `tools/maps.py`, new: regions, downloads, build, check, copy, and `maps.py test`. Same form as the other tools.
- `tools/nuvitool.py`: the options and the tab. As everywhere in the window, buttons run the options.
- `.gitignore`: `maps/`. README and `wiki/Using-nuvitool.md`: a section on maps, the `osmium` package, and the credit
  "© OpenStreetMap contributors, ODbL".

No file from mkgmap is copied into the repository. The style is mkgmap's default plus our three lines for Serbian
cities. The Cyrillic table is generated from the one inside `mkgmap.jar`. Both are made at build time.

### Files on disk

```
maps/tools/    Java (only if needed), mkgmap, splitter
maps/data/     regions.json, bounds.zip (2.6 GB), sea.zip (0.35 GB)
maps/osm/      one extract per region
maps/work/     temporary, emptied after every build
maps/gmapsupp.img
```

Someone who already has `bounds.zip` and `sea.zip` can put them into `maps/data/`, and they are not downloaded again.

### Downloads

| What | From | Checked by |
| --- | --- | --- |
| region list | `download.geofabrik.de/index-v1-nogeom.json` | it parses and has regions |
| extracts | the dated URL that `-latest` redirects to | its `.md5` |
| mkgmap r4924, splitter r654 | `mkgmap.org.uk/download` | SHA-256 in our source |
| bounds, sea | `thkukuk.de/osm/data`, `-latest.zip` | every file in the zip is read once |
| Temurin 21 JRE, x64 or aarch64 | `api.adoptium.net` | SHA-256 from the same API |

- All use HTTPS and the standard library. A download goes to a `.part` file and is renamed only after its check.
- `bounds` and `sea` change often. A download is only continued if the server confirms that it is still the same file
  (`If-Range`), otherwise it starts again.
- mkgmap and splitter versions are fixed, because the options, style and table were tested with them. *(call)*
- Archives are unpacked with protection against paths outside the target folder.
- An installed Java is used if it is version 8 or newer.

### Build

1. Check the regions. If a region and one that contains it are both picked, the smaller one is dropped, with a message.
2. Check for `osmium` (only needed for more than one region) and enough free space: missing downloads plus 3.5 times the size of the extracts. Stop here with
   the numbers if it does not fit. *(call: the factor comes from the three-country build, which needed 3.4)*
3. Download what is missing.
4. Merge. An object in several extracts is written once, in its newest version. One region skips this step.
5. Run splitter, then mkgmap, with the options from `nuvi-maps/build.sh`. Java may use half of the memory. Files that
   the next step does not need are deleted right away.
6. Check the result, then move it to `maps/gmapsupp.img`. A failed build leaves the previous map in place.

The map name lists the regions, shortened if needed, plus year and month. Labels use code page 1252, so other alphabets
are written in Latin letters. The Serbian table is used if Serbia, Montenegro, Bosnia and Herzegovina or Kosovo is
picked, otherwise mkgmap's own. A map has only one table, so Serbia plus Bulgaria uses the Serbian one. *(call)*

The check replaces the fixed names and numbers of `nuvi-maps/check.py`: valid image header, as many tiles as splitter
made, routing data and a search index present. It prints the size and the covered area.

### Copying to the card

- The folder is checked with the existing `card()`, which refuses the nüvi's internal storage.
- The map goes to `Garmin/gmapsupp.img`. A map that is already there is kept as
  `Garmin/gmapsupp-DATE_TIME.img.old`. The tool never deletes one. *(call)*
- The new map is written under a temporary name, read back and compared, and only then are the names switched. If the
  card is too full, nothing changes and the message lists the old maps on it.
- Maps of 4 GiB or more are refused, because FAT32 cannot hold them. Above 477 MB the tool says that we have not tried a
  map this large on a nüvi.

### Errors and stopping

- **Stop** ends the Java program too, removes `maps/work/` and keeps partial downloads.
- Messages say what to do next: no `osmium`, no network, disk full, Java out of memory (pick fewer regions). The complete
  output of splitter and mkgmap is kept in `pulls/logs/`.
- Without a network, a build works if everything it needs was downloaded before.

## Tests

`maps.py test` needs no network, Java or nüvi: region search and dropping of contained regions, the Serbian table
(`Београд` gives `Beograd`), a continued and a changed download against a local server, a wrong checksum, and copying:
the old map is kept, a full card changes nothing, the internal storage is refused.

Before release, by hand: a build from an empty `maps/` folder without Java installed, and on a nüvi a route across a
border and an address search.

## Left to the builder

Function names, message wording, the exact layout of the tab, and how progress of splitter and mkgmap is shown.
