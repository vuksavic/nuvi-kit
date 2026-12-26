#!/usr/bin/env python3
"""apps_test.py [FOLDER]: checks sky.c, creature.c and panel.c in an emulator. With a folder it also saves pictures of them there."""
import struct
import sys
from pathlib import Path

import emulate
import live
import panel as pc_side

UTC = 1798286400                                                # 2026-12-26 12:00
SAVES = ["0:/Garmin/Apps/creature1.sav", "0:/Garmin/Apps/creature2.sav"]
FIELDS = "magic number born seen meters rest climbed night food height lat lon known color petted places".split()
SHAPE = "<8I5i3I"

# Unix time, latitude, longitude, course, what is there, and where on the screen. Calculated with PyEphem, not with our own tables.
SKY = [
    (1994874164, -34.065, 15.834, 0, 6, 164, 56), (1994874164, -34.065, 15.834, 0, 100, 145, 99), (1994874164, -34.065, 15.834, 0, 101, 139, 133),
    (1994874164, -34.065, 15.834, 0, 109, 163, 76), (1803325508, 16.344, -155.541, 0, 3, 119, 147), (1803325508, 16.344, -155.541, 0, 6, 33, 113),
    (1803325508, 16.344, -155.541, 0, 102, 198, 90), (1803325508, 16.344, -155.541, 0, 104, 130, 90), (2048726798, 6.602, -110.356, 276, 5, 126, 114),
    (2048726798, 6.602, -110.356, 276, 104, 72, 35), (1877117576, -3.074, 49.786, 118, 1, 96, 115), (1877117576, -3.074, 49.786, 118, 102, 110, 193),
    (1877117576, -3.074, 49.786, 118, 104, 153, 137), (2005601682, -45.289, 152.449, 7, 0, 83, 42), (2005601682, -45.289, 152.449, 7, 1, 154, 51),
    (2005601682, -45.289, 152.449, 7, 3, 137, 44), (2005601682, -45.289, 152.449, 7, 100, 109, 85), (2005601682, -45.289, 152.449, 7, 101, 114, 119),
    (2005601682, -45.289, 152.449, 7, 109, 123, 59), (2113600173, 36.041, -121.935, 0, 1, 102, 161), (1940906025, 36.41, 115.838, 242, 0, 130, 104),
    (1940906025, 36.41, 115.838, 242, 2, 141, 123), (1940906025, 36.41, 115.838, 242, 3, 151, 136), (1940906025, 36.41, 115.838, 242, 6, 116, 83),
    (1940906025, 36.41, 115.838, 242, 100, 164, 83), (1940906025, 36.41, 115.838, 242, 109, 135, 85), (2025464923, 28.447, 135.615, 202, 2, 202, 106),
    (2025464923, 28.447, 135.615, 202, 102, 83, 95), (1934758615, -60.335, -1.832, 0, 4, 119, 69), (1934758615, -60.335, -1.832, 0, 5, 79, 88),
    (1934758615, -60.335, -1.832, 0, 101, 154, 163), (2015071627, 9.623, 12.209, 0, 0, 168, 138), (2015071627, 9.623, 12.209, 0, 4, 76, 140),
    (2015071627, 9.623, 12.209, 0, 5, 60, 135), (1811642918, 52.546, 65.15, 143, 2, 207, 98), (1860099201, -26.794, 96.227, 22, 4, 105, 76),
]


def sky():
    code, pictures = live.compile_app(emulate.HERE / "sky.c"), []
    for utc, lat, lon, course, what, x, y in SKY:
        found, shown = emulate.run(code, (1,), utc, 0, lambda s: (lat, lon, 20 if course else 0, course, 0), [(0.3, 0, x, y), (0.35, 2, x, y)])
        assert found == what, (utc, lat, lon, what, found)
    pictures.append(shown[-1][1])
    # no GPS: it guesses. With GPS it keeps the place for the next time, once
    files = {}
    emulate.run(code, (12,), UTC, gps=lambda s: (48.2, 16.4, 0, 0, 0), files=files)
    place = files["0:/Garmin/Apps/place.sav"]
    lat, lon = struct.unpack_from("<2i", place, 4)
    assert abs(lat / 2 ** 32 * 360 - 48.2) < 1e-4 and abs(lon / 2 ** 32 * 360 - 16.4) < 1e-4
    for files in ({}, {"0:/Garmin/Apps/place.sav": place}, {"0:/Garmin/Apps/place.sav": b"x" * 16}):
        pictures.append(emulate.run(code, (1,), UTC + 30000, files=files)[1][-1][1])
    assert len(set(pictures[1:])) == 2 and pictures[1] == pictures[3], "a broken file must count as none"
    # years outside of the tables, the wrong year 2007, dragging far away, X
    for utc in (UTC - 86400 * 7000, UTC + 86400 * 4000, emulate.GARMIN):
        emulate.run(code, (1,), utc, touches=[(0.3, 0, 100, 100), (0.4, 1, 230, 239), (0.5, 2, 0, 0), (0.6, 0, 60, 60), (0.7, 2, 60, 60)])
    _, shown = emulate.run(code, (0,), UTC, touches=[(0.5, 0, 300, 10)])
    assert shown[-1][0] < 1
    return pictures[:3]


def fields(files):
    return max((dict(zip(FIELDS, struct.unpack_from(SHAPE, b))) for b in files.values()), key=lambda c: c["number"])


def changed(files, **new):
    b = bytearray(max(files.values(), key=lambda b: struct.unpack_from("<I", b, 4)))
    struct.pack_into(SHAPE, b, 0, *(fields(files) | new).values())
    n = 0x9E3779B9
    for w in struct.unpack_from(f"<{len(b) // 4 - 1}I", b):
        n = (n << 5 | n >> 27) & 0xFFFFFFFF ^ w
    return {SAVES[0]: bytes(b[:-4]) + struct.pack("<I", n)}


here = lambda speed=0, climb=0, lat=48.2: lambda s: (lat + speed * s / 111320, 16.4, speed, 0, 100 + climb * s)


def creature():
    code, pictures = live.compile_app(emulate.HERE / "creature.c"), []

    def drive(seconds, gps=lambda s: None, files=None, utc=UTC, touches=(), **more):
        eaten, shown = emulate.run(code, (seconds,), utc, gps=gps, touches=touches, files=files, **more)
        pictures.append(shown[-1][1])
        return eaten
    files = {}
    assert drive(2, files=files) == 0 and fields(files)["food"] == 60
    # 70 s at 20 m/s, 2 m higher each second: it hatches. New places, and the height in steps
    eaten = drive(70, here(20, 2), files)
    c = fields(files)
    assert 1370 <= eaten <= 1400 and c["meters"] == eaten and 120 <= c["climbed"] <= 140 and c["places"] in (1, 2), (eaten, c)
    end = c["lat"] / 2 ** 32 * 360
    # standing: the noise of the GPS is no way, no height and no place
    assert drive(20, lambda s: (end + s % 3 * 1e-5, 16.4, 0.3, 0, 100 + s % 7), files) == eaten and fields(files)["climbed"] == c["climbed"]
    # wrong readings: too fast, no number
    for wrong in (900.0, float("nan"), float("inf"), -5.0):
        assert drive(3, lambda s: (end, 16.4, wrong, 0, wrong), dict(files)) == eaten
    # moved by 1 degree while the program was closed: 111 km. And no position is no journey
    moved = drive(3, here(lat=end + 1), dict(files)) - eaten
    assert 110500 < moved < 112000, moved
    assert drive(3, files=dict(files)) == eaten
    # east at 60 degrees north a degree is half as long, also across the date line
    far = changed(files, lat=round(60 / 360 * 2 ** 32), lon=round(179.5 / 360 * 2 ** 32))
    assert 55000 < drive(3, lambda s: (60, -179.5, 0, 0, 0), far) - eaten < 56500
    # hunger: 4 days take 48, and it never gets less than nothing. A clock that went back does no harm
    late = lambda days: (lambda f: drive(1, files=f, utc=UTC + days * 86400, touches=[(0.5, 0, 160, 120)]) and fields(f)["food"])(changed(files, seen=UTC - emulate.GARMIN, food=80))
    assert late(4) == 32 and late(400) == 0 and late(-400) == 80, (late(4), late(400), late(-400))
    # one of the two files broken: the other one counts. Both broken: a new egg
    both = dict(files)
    newest = max(both, key=lambda n: struct.unpack_from("<I", both[n], 4))
    assert len(both) == 2
    both[newest] = both[newest][:-1] + b"?"
    assert drive(1, files=both) > 0
    assert drive(1, files={n: b"?" * 2000 for n in SAVES}) == 0
    # the storage is full or cannot be written: it goes on
    for full in (True, "closed"):
        kept = dict(files)
        assert drive(5, here(20, lat=end), kept, full=full) > eaten and drive(1, files=kept) == eaten
    return pictures[1:2]


def creature_grown():
    code, files = live.compile_app(emulate.HERE / "creature.c"), {}
    emulate.run(code, (1,), UTC, files=files)
    look = lambda seconds, utc=UTC, gps=lambda s: None, **new: emulate.run(code, (seconds,), utc, gps=gps, files=changed(files, **new))
    awake, asleep = (look(63, meters=120000, climbed=2500, places=70, color=1)[1][i][1] for i in (300, -1))
    assert awake != asleep
    # the last meter of an age, and a year of driving
    for meters in (999, 49999, 499999, 4999999, 40000000):
        assert look(3, gps=here(20), meters=meters)[0] > meters
    old = look(5, UTC + 36000, here(20), meters=900000, climbed=26000, places=200, night=90000, color=4)
    return [awake, asleep, old[1][-1][1]]


def panel():
    code, pictures = live.compile_app(emulate.HERE / "panel.c"), []
    rows = [pc_side.row(*r) for r in (("09:15", "Coffee", "hot"), ("11:00", "Point Nemo", "boards"), ("13:37", "Nowhere", "on time"), ("18:00", "Elsewhere", "late"))]
    bands = [90, 100, 84, 70, 75, 60, 66, 50, 42, 55, 38, 30, 34, 20, 12, 6]

    def feed(leave=99, cpu=35, heat=61):
        return lambda s: pc_side.pack(int(s * 20) + 1, (11, 41, int(s)), cpu, 44, heat, 71, 2400, 60, bands, rows, s >= leave)
    tap = lambda s, x=100: (s, 0, x, 120)
    for face in range(3):
        last, shown = emulate.run(code, (face, 3), pc=feed())
        assert last == face
        pictures.append(shown[-1][1])
    assert len(set(pictures)) == 3
    assert len({p for _, p in emulate.run(code, (2, 3), pc=feed())[1][-8:]}) <= 2, "the leaves of the board must come to rest"
    assert emulate.run(code, (0, 2), pc=feed(), touches=[tap(0.5), tap(1)])[0] == 2
    assert emulate.run(code, (2, 2), pc=feed(), touches=[tap(0.5)])[0] == 0
    # the PC says goodbye, X, no PC, garbage in the memory, values that cannot be
    assert emulate.run(code, (0, 0), pc=feed(leave=1))[1][-1][0] < 1.2
    assert emulate.run(code, (0, 0), pc=feed(), touches=[(1, 0, 300, 10)])[1][-1][0] < 1.2
    none = emulate.run(code, (0, 1))[1][-1][1]
    assert emulate.run(code, (0, 1), pc=lambda s: bytes([int(s * 30) & 255]) * 220)[1][-1][1] == none != pictures[0]
    for face in range(3):
        wild = lambda s: struct.pack("<2I", pc_side.MAGIC, int(s * 30)) + b"\xff" * 7 + b"\0" + b"\xff" * 204
        emulate.run(code, (face, 1), pc=wild)
    pictures.append(emulate.run(code, (0, 2), pc=feed(cpu=97, heat=99))[1][-3][1])
    return pictures[:3] + pictures[-1:]


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as pool:
        for name, job in [(f.__name__, pool.submit(f)) for f in (sky, creature, creature_grown, panel)]:
            pictures = job.result()
            if len(sys.argv) > 1:
                emulate.sheet(pictures, Path(sys.argv[1]) / f"{name}.png")
            print(f"{name}: ok")
