#!/usr/bin/env python3
"""sky_data.py: writes sky_data.h for sky.c. You only need it for other years or more stars.

  pip install ephem; python3 mods/apps/sky_data.py

Stars, lines and names: d3-celestial, (c) 2015 Olaf Frohn, BSD 3-Clause, https://github.com/ofrohn/d3-celestial
Sun, Moon and planets: calculated with PyEphem. The processor of the nuvi has no floating point, so everything is a
direction (x, y, z) in units of 1/32767: x to the spring point, z to the celestial north pole, for the equator of 2031."""
import json
import math
import unicodedata
import urllib.request
from pathlib import Path

import ephem

SOURCE = "https://raw.githubusercontent.com/ofrohn/d3-celestial/master/data/"
FIRST, DAYS, FAINTEST = ephem.Date("2026/12/1"), 3700, 5.0
BODIES = [("SUN", ephem.Sun, 4), ("MOON", ephem.Moon, 1), ("MERCURY", ephem.Mercury, 4), ("VENUS", ephem.Venus, 4), ("MARS", ephem.Mars, 8),
          ("JUPITER", ephem.Jupiter, 16), ("SATURN", ephem.Saturn, 16)]


def load(name):
    with urllib.request.urlopen(SOURCE + name) as r:
        return json.load(r)


def vector(ra, dec):
    return math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)


def short(v):
    return [round(32767 * x) for x in v]


def fixed(ra, dec):
    """Degrees of the year 2000 -> direction for the equator of 2031."""
    e = ephem.Equatorial(ephem.Equatorial(math.radians(ra), math.radians(dec), epoch=ephem.J2000), epoch=ephem.Date("2031/12/1"))
    return short(vector(e.ra, e.dec))


def body(kind, day):
    b = kind(ephem.Date(FIRST + day), epoch=ephem.Date(FIRST + day))
    return vector(b.g_ra, b.g_dec)


def between(a, b, c, d, t):
    """The same curve as in sky.c"""
    return [q + t * (r - p + t * (2 * p - 5 * q + 4 * r - s + t * (3 * (q - r) + s - p))) / 2 for p, q, r, s in zip(a, b, c, d)]


def plain(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().upper().replace("'", "")


def main():
    names, rows = load("starnames.json"), []
    for f in load("stars.6.json")["features"]:
        if (mag := f["properties"]["mag"]) <= FAINTEST:
            color = float(f["properties"]["bv"] or 0.5)
            name = plain(names.get(str(f["id"]), {}).get("name", "")) if mag < 2.6 else ""
            rows.append((mag, fixed(*f["geometry"]["coordinates"]), 0 if color < 0 else 1 if color < 0.6 else 2 if color < 1.2 else 3, name))
    rows.sort(key=lambda r: r[0])
    out = ["/* Made by sky_data.py. Stars, lines and names: d3-celestial, (c) 2015 Olaf Frohn, BSD 3-Clause, see sky_data.LICENSE. */"]
    put = lambda kind, name, numbers: out.append(f"static const {kind} {name}[] = {{{','.join(map(str, numbers))}}};")
    out.append(f"enum {{ STARS = {len(rows)}, FIRST_DAY = {round(FIRST - ephem.Date('1989/12/31'))}, DAYS = {DAYS} }};")
    put("short", "star_at", [x for r in rows for x in r[1]])
    put("unsigned char", "star_light", [max(0, min(255, round(r[0] * 10) + 20)) for r in rows])
    put("unsigned char", "star_color", [r[2] for r in rows])
    named = [(i, r[3]) for i, r in enumerate(rows) if r[3]]
    put("short", "named_star", [i for i, _ in named])
    out.append("static const char *const star_name[] = {" + ",".join(f'"{n}"' for _, n in named) + "};")
    out.append(f"enum {{ NAMED = {len(named)} }};")

    lines = []                                                          # 4 numbers per point, the last one is 1 where a line starts
    for f in load("constellations.lines.json")["features"]:
        for line in f["geometry"]["coordinates"]:
            for i, p in enumerate(line):
                lines += fixed(*p) + [int(i == 0)]
    put("short", "line_at", lines)
    figures = [(fixed(*f["geometry"]["coordinates"]), plain(f["properties"]["la"])) for f in load("constellations.json")["features"]]
    put("short", "figure_at", [x for v, _ in figures for x in v])
    out.append("static const char *const figure_name[] = {" + ",".join(f'"{n}"' for _, n in figures) + "};")
    out.append(f"enum {{ POINTS = {len(lines) // 4}, FIGURES = {len(figures)}, BODIES = {len(BODIES)} }};")

    table, start = [], []
    for name, kind, step in BODIES:                                     # one more at the front and two at the end, for the curve
        at = [body(kind, d) for d in range(-step, DAYS + 3 * step, step)]
        worst = 0
        for k in range(400):
            day = DAYS * (k + 0.37) / 401
            i, t = int(day // step), day % step / step
            v, w = between(*(short(x) for x in at[i:i + 4]), t), body(kind, day)
            size = math.sqrt(sum(x * x for x in v))
            worst = max(worst, math.degrees(math.acos(min(1, sum(x * y for x, y in zip(v, w)) / size))))
        print(f"{name}: at most {worst:.3f} degrees off")
        assert worst < 0.25
        start.append(len(table) // 3)
        table += [x for v in at for x in short(v)]
    put("short", "body_at", table)
    put("short", "body_start", start)
    put("unsigned char", "body_step", [s for _, _, s in BODIES])
    out.append("static const char *const body_name[] = {" + ",".join(f'"{n}"' for n, _, _ in BODIES) + "};")
    put("short", "sine", [round(32767 * math.sin(math.pi / 2 * i / 256)) for i in range(258)])
    midnight = ephem.Observer()
    midnight.lon, midnight.lat, midnight.date = "0", "0", "1989/12/31"
    out.append(f"#define SIDEREAL_ZERO {round(midnight.sidereal_time() / math.tau * 2 ** 32)}u    /* Greenwich, 1989-12-31, 2^32 is a full turn */")
    file = Path(__file__).with_name("sky_data.h")
    file.write_text("\n".join(out) + "\n")
    print(f"{file.name}: {len(rows)} stars, {len(named)} with names, {len(figures)} constellations, {file.stat().st_size // 1000} kB")


if __name__ == "__main__":
    main()
