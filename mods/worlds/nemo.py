#!/usr/bin/env python3
"""nemo.py OUT.osm [PICTURE.png]: draws an island that does not exist, with roads, addresses and places.

  python3 mods/worlds/nemo.py nemo.osm
  python3 tools/nuvitool.py --map-own nemo.osm --card CARD

It lies at Point Nemo in the South Pacific, the place in the sea that is farthest from any land (about 2,690 km).
Space agencies drop old spacecraft there, Mir among them. The map goes into gmapsup1.img, so your real map stays.
The same SEED always gives the same island. Copy this file to draw another one."""
import math
import random
import sys
from xml.sax.saxutils import quoteattr

SEED, LAT, LON = 250, -48.8767, -123.3933
KM_LAT, KM_LON = 1 / 111.32, 1 / (111.32 * math.cos(math.radians(LAT)))

# name, kind, direction from the middle (degrees, 0 is east), part of the way to the coast, streets, blocks
TOWNS = [("Port Nobody", "town", 265, 0.80, 9, 7), ("Elsewhere", "village", 350, 0.72, 6, 5), ("Far Enough", "village", 50, 0.74, 5, 4),
         ("Little Mir", "town", 100, 0.76, 7, 6), ("Splashdown", "village", 185, 0.78, 6, 5)]
STREETS = {
    "Port Nobody": ["Nobody Street", "Right Street", "Main Street", "Left Street", "Harbour Road", "Recalculating Road", "Short Cut", "Long Way Round",
                    "First Street", "Second First Street", "Third Time Lucky", "Wrong Turn", "U-Turn Avenue", "Lost Lane", "Keep Left", "Keep Right"],
    "Elsewhere": ["Somewhere Street", "Over There", "Not Here Road", "Greener Grass", "Other Side", "Anywhere Avenue", "Hither Lane", "Thither Lane", "Yonder Way", "Whence Street", "Whither Street"],
    "Far Enough": ["Are We There Yet", "Five More Minutes", "Nearly Lane", "Rest Stop Road", "Back Seat Street", "Snack Street", "Window Seat", "Don't Make Me Turn Around", "Finally Street"],
    "Little Mir": ["Mir Avenue", "Kvant Street", "Kristall Street", "Priroda Street", "Spektr Street", "Salyut Street", "Progress Street", "Jules Verne Street",
                   "Kosmos Lane", "Orbit Road", "Apogee Street", "Perigee Street", "Decay Drive"],
    "Splashdown": ["Heat Shield Road", "Parachute Street", "Three G Street", "Nine G Street", "Capsule Court", "Recovery Road", "Blackout Lane", "Drogue Street", "Bob Up Lane", "Float Street", "Ocean View"]}
PLACES = {  # town: (tags, name)
    "Port Nobody": [("tourism=hotel", "Hotel Nemo"), ("amenity=restaurant", "The Krill Grill"), ("amenity=fuel", "Last Fuel For 2690 km"), ("amenity=bank", "Bank of Nowhere"),
                    ("tourism=museum", "Museum of Things That Fell Down"), ("amenity=ferry_terminal", "Ferry To Somewhere (cancelled)")],
    "Elsewhere": [("amenity=cafe", "Cafe Au Lait Wherever"), ("tourism=hotel", "The Other Hotel"), ("amenity=library", "Library of Unwritten Books")],
    "Far Enough": [("amenity=parking", "Far Enough Parking"), ("amenity=fast_food", "Are We Fed Yet"), ("amenity=fuel", "Fuel Enough")],
    "Little Mir": [("tourism=museum", "Mir Memorial"), ("amenity=pub", "The Leaky Coolant Loop"), ("amenity=hospital", "Zero G Clinic"), ("amenity=fuel", "Hypergolic Fuels")],
    "Splashdown": [("amenity=restaurant", "Re-Entry Barbecue"), ("tourism=hotel", "The Soft Landing"), ("shop=supermarket", "Drogue Store")]}


class World:
    def __init__(self):
        self.nodes, self.ways, self.rnd = {}, [], random.Random(SEED)

    def node(self, x, y, **tags):
        self.nodes[len(self.nodes) + 1] = (x, y, tags)
        return len(self.nodes)

    def way(self, nodes, **tags):
        self.ways.append((nodes, tags))

    def at(self, n):
        return self.nodes[n][:2]


def tag(text):
    key, value = text.split("=")
    return {key: value}


def coast(w):
    """Radius of the island in km for a direction."""
    waves = [(k, w.rnd.uniform(-1, 1) * 1.9 / k ** 0.9, w.rnd.uniform(0, 7)) for k in range(2, 24)]

    def radius(angle):
        r = 10.5 + sum(size * math.sin(k * angle + shift) for k, size, shift in waves)
        return r * (1 + 0.25 * abs(math.cos(angle)))
    return radius


def road(w, a, b, points=14, **tags):
    """A winding road between two nodes."""
    (ax, ay), (bx, by) = w.at(a), w.at(b)
    length, bend, wave = math.dist((ax, ay), (bx, by)), w.rnd.uniform(-0.07, 0.07), w.rnd.uniform(0.008, 0.02)
    nodes = [a]
    for i in range(1, points):
        t = i / points
        off = length * (bend * math.sin(math.pi * t) + wave * math.sin(math.pi * t) * math.sin(9 * t + ax))
        nodes.append(w.node(ax + (bx - ax) * t - (by - ay) / length * off, ay + (by - ay) * t + (bx - ax) / length * off))
    w.way(nodes + [b], highway="primary", **tags)
    return nodes + [b]


def town(w, name, kind, x, y, columns, rows):
    """A grid of streets -> its nodes."""
    turn, step, names = w.rnd.uniform(-0.4, 0.4), 0.16, list(STREETS[name])
    grid = []
    for r in range(rows):
        grid.append([])
        for c in range(columns):
            u = (c - (columns - 1) / 2) * step + w.rnd.uniform(-0.02, 0.02)
            v = (r - (rows - 1) / 2) * step + w.rnd.uniform(-0.02, 0.02)
            grid[r].append(w.node(x + u * math.cos(turn) - v * math.sin(turn), y + u * math.sin(turn) + v * math.cos(turn)))
    streets = grid + [list(s) for s in zip(*grid)]
    assert len(names) >= len(streets), (name, len(streets))
    for i, (nodes, street) in enumerate(zip(streets, names)):
        middle = i in (rows // 2, rows + columns // 2)
        w.way(nodes, highway="secondary" if middle else "residential", name=street, maxspeed="50")
        number = 1
        for a, b in zip(nodes, nodes[1:]):
            (ax, ay), (bx, by) = w.at(a), w.at(b)
            for t in (0.3, 0.7):
                for side in (0.02, -0.02):
                    w.node(ax + (bx - ax) * t - (by - ay) / step * side, ay + (by - ay) * t + (bx - ax) / step * side,
                           **{"addr:housenumber": str(number + (side < 0)), "addr:street": street, "addr:city": name})
                number += 2
    w.node(x, y, place=kind, name=name, population="0" if kind == "village" else "1")
    for tags, place in PLACES[name]:
        a = w.at(w.rnd.choice(w.rnd.choice(grid)))
        w.node(a[0] + 0.04, a[1] + 0.03, name=place, **tag(tags), **{"addr:city": name})
    half = 0.5 * step
    edge = [w.at(n) for n in grid[0] + [r[-1] for r in grid[1:]] + grid[-1][-2::-1] + [r[0] for r in grid[-2:0:-1]]]
    area = [w.node(x + (px - x) * (1 + half), y + (py - y) * (1 + half)) for px, py in edge]
    w.way(area + area[:1], landuse="residential")
    return [n for row in grid for n in row]


def island():
    w = World()
    radius = coast(w)
    shore = [w.node(radius(a) * math.cos(a), radius(a) * math.sin(a)) for a in (math.tau * i / 360 for i in range(360))]
    w.way(shore + shore[:1], natural="coastline")                       # against the clock: land is on the left

    towns = []
    for name, kind, angle, part, columns, rows in TOWNS:
        a = math.radians(angle)
        towns.append((name, town(w, name, kind, part * radius(a) * math.cos(a), part * radius(a) * math.sin(a), columns, rows)))

    def nearest(nodes, x, y):
        return min(nodes, key=lambda n: math.dist(w.at(n), (x, y)))

    # Nowhere: a roundabout exactly in the middle of nothing
    ring = [w.node(0.09 * math.cos(math.tau * i / 20), 0.09 * math.sin(math.tau * i / 20)) for i in range(20)]
    w.way(ring + ring[:1], highway="primary", junction="roundabout", name="The Point", oneway="yes")
    w.node(0, 0, place="village", name="Nowhere", population="0")
    w.node(0.02, 0, historic="monument", name="Point Nemo: 2690 km to anyone")
    w.node(0.3, 0.16, tourism="hotel", name="Middle Inn", **{"addr:city": "Nowhere"})
    middle = lambda nodes: tuple(sum(w.at(n)[i] for n in nodes) / len(nodes) for i in (0, 1))
    spokes = ["Road To Nowhere", "Elsewhere Road", "Far Enough Road", "Route Zero", "Splashdown Road"]
    for (name, nodes), street in zip(towns, spokes):
        start = nearest(ring, *middle(nodes))
        road(w, start, nearest(nodes, *w.at(start)), name=street, maxspeed="90")
    order = sorted(towns, key=lambda t: math.atan2(*reversed(middle(t[1]))))
    for (name, a), (other, b) in zip(order, order[1:] + order[:1]):
        road(w, nearest(a, *middle(b)), nearest(b, *middle(a)), 24, name="Coast Road", ref="N1", maxspeed="80")

    # dead ends to the shore
    for angle, street, tags, place in ((20, "Edge of the Map Road", "tourism=viewpoint", "Edge of the Map"), (140, "Lighthouse Road", "man_made=lighthouse", "The Light Nobody Sees"),
                                       (225, "Dead End Road", "tourism=viewpoint", "Here Be Dragons"), (310, "Cemetery Road", "tourism=attraction", "Spacecraft Cemetery")):
        a = math.radians(angle)
        x, y = 0.93 * radius(a) * math.cos(a), 0.93 * radius(a) * math.sin(a)
        ways = [n for nodes, t in w.ways if t.get("name") == "Coast Road" for n in nodes]
        end = w.node(x, y)
        road(w, nearest(ways, x, y), end, 8, name=street, maxspeed="50")
        w.node(x + 0.03, y + 0.03, name=place, **tag(tags))

    # a lake and some woods where no road runs
    taken = [w.at(n) for nodes, t in w.ways if "highway" in t for n in nodes]
    for size, tags in ((1.3, {"natural": "water", "name": "Lake Unlikely"}), (1.5, {"natural": "wood", "name": "Wood You Believe It"}), (1.2, {"natural": "wood", "name": "The Woods"}),
                       (1.0, {"natural": "wood", "name": "Out Of The Woods"}), (0.8, {"natural": "water", "name": "Puddle"})):
        for _ in range(4000):
            a, part = w.rnd.uniform(0, math.tau), w.rnd.uniform(0.1, 0.75)
            x, y = part * radius(a) * math.cos(a), part * radius(a) * math.sin(a)
            if min(math.dist((x, y), p) for p in taken) > size * 1.35:
                edge = [w.node(x + r * math.cos(b), y + r * math.sin(b)) for i in range(40) for b in [math.tau * i / 40]
                        for r in [size * (1 + 0.16 * math.sin(3 * b + x) + 0.1 * math.sin(5 * b + y))]]
                w.way(edge + edge[:1], **tags)
                taken += [w.at(n) for n in edge]
                break
        else:
            raise SystemExit(f"no room for {tags['name']}, change SEED")
    return w


def check(w):
    """Everything on land, and one road network that reaches every street."""
    shore = [w.at(n) for n in w.ways[0][0]]

    def inside(x, y):
        hit = False
        for (ax, ay), (bx, by) in zip(shore, shore[1:]):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                hit = not hit
        return hit
    streets = [nodes for nodes, t in w.ways if "highway" in t]
    wet = [w.at(n) for nodes, t in w.ways[1:] for n in nodes if not inside(*w.at(n))]
    assert not wet, f"in the sea, change SEED: {wet[:3]}"
    reached, todo = set(streets[0]), streets[1:]
    while more := [s for s in todo if reached & set(s)]:
        reached.update(*more)
        todo = [s for s in todo if s not in more]
    assert not todo, "a street without connection"


def osm(w):
    spot = lambda x, y: (LAT + y * KM_LAT, LON + x * KM_LON)
    (south, west), (north, east) = spot(-22, -20), spot(22, 20)
    out = ["<?xml version='1.0' encoding='UTF-8'?>", '<osm version="0.6" generator="nemo.py">',
           f'<bounds minlat="{south:.6f}" minlon="{west:.6f}" maxlat="{north:.6f}" maxlon="{east:.6f}"/>']
    tags = lambda t: "".join(f"<tag k={quoteattr(k)} v={quoteattr(v)}/>" for k, v in t.items())
    for i, (x, y, t) in w.nodes.items():
        out.append('<node id="{}" version="1" lat="{:.7f}" lon="{:.7f}">{}</node>'.format(i, *spot(x, y), tags(t)))
    for i, (nodes, t) in enumerate(w.ways, 1):
        out.append(f'<way id="{i}" version="1">' + "".join(f'<nd ref="{n}"/>' for n in nodes) + tags(t) + "</way>")
    return "\n".join(out + ["</osm>\n"])


def picture(w, path):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1100, 900), (150, 190, 225))
    d = ImageDraw.Draw(im)
    p = lambda n: (550 + 30 * w.at(n)[0], 450 - 30 * w.at(n)[1])
    fill = {"coastline": (244, 238, 215), "water": (150, 190, 225), "wood": (190, 215, 160)}
    for nodes, t in w.ways:
        if "natural" in t:
            d.polygon([p(n) for n in nodes], fill[t["natural"]], (90, 110, 130))
    for nodes, t in w.ways:
        if "highway" in t:
            d.line([p(n) for n in nodes], (190, 60, 40) if t["highway"] == "primary" else (120, 120, 120), 3 if t["highway"] == "primary" else 1)
    for i, (x, y, t) in w.nodes.items():
        if "place" in t or t.get("tourism") in ("viewpoint", "attraction") or "man_made" in t:
            d.text((558 + 30 * x, 440 - 30 * y), t["name"], (20, 20, 60))
    im.save(path)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    world = island()
    check(world)
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(osm(world))
    if len(sys.argv) == 3:
        picture(world, sys.argv[2])
    print(f"{sys.argv[1]}: {len(world.nodes)} points, {len(world.ways)} lines")
