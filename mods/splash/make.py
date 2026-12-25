#!/usr/bin/env python3
"""Draws back_on_the_road.jpg, the 320x180 startup picture. All shapes are drawn here, nothing is copied.

    make.py [OUT.jpg]      needs Pillow and the Noto Sans or DejaVu Sans font
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 8                                     # draw large, then shrink for smooth edges
W, H, HORIZON = 320, 180, 108


def font(size, *names):
    for n in names:
        try:
            return ImageFont.truetype(n, size * S)
        except OSError:
            pass
    sys.exit(f"none of these fonts found: {', '.join(names)}")


def p(*points):
    return [(x * S, y * S) for x, y in points]


def mirror(*points, about=160):
    """The left half of an outline plus its mirror image."""
    return p(*points, *((2 * about - x, y) for x, y in reversed(points)))


def text(d, y, s, f, fill, gap=0):
    widths = [d.textlength(c, f) + gap * S for c in s]
    x = (W * S - sum(widths) + gap * S) / 2
    for c, w in zip(s, widths):
        d.text((x, y * S), c, fill, f, anchor="ls")
        x += w


def picture():
    im = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(im)
    for y in range(HORIZON * S):          # evening sky
        t = max(0, y / S - 50) / (HORIZON - 50)
        d.line([(0, y), (W * S, y)], (int(200 * t ** 2), int(74 * t ** 2.2), int(20 * t ** 2)))
    d.rectangle(p((0, HORIZON), (W, H)), (10, 11, 14))
    d.polygon(mirror((150, HORIZON), (28, H)), (38, 40, 46))
    d.polygon(p((149, HORIZON), (150.2, HORIZON), (33, H), (26, H)), (215, 215, 215))
    d.polygon(p((171, HORIZON), (169.8, HORIZON), (287, H), (294, H)), (215, 215, 215))
    d.polygon(mirror((159.6, HORIZON), (157, H)), (250, 190, 40))

    glow = Image.new("L", im.size)        # light on the road behind the car
    ImageDraw.Draw(glow).ellipse(p((112, 158), (208, 178)), 120)
    im.paste((120, 14, 10), mask=glow.filter(ImageFilter.GaussianBlur(5 * S)))
    d = ImageDraw.Draw(im)

    d.rounded_rectangle(p((124, 152), (137, 170)), 3 * S, (8, 8, 9))                 # tyres
    d.rounded_rectangle(p((183, 152), (196, 170)), 3 * S, (8, 8, 9))
    d.polygon(mirror((144, 118), (136, 135), (128, 138), (122, 144), (121, 160), (125, 165)), (196, 24, 22))     # body
    d.polygon(mirror((145, 117), (143, 119.5)), (232, 62, 52))                        # roof edge
    d.polygon(mirror((146.5, 121), (140.5, 134)), (24, 32, 44))                       # rear window
    d.polygon(p((148, 122), (156, 122), (149, 133), (142.5, 133)), (66, 84, 106))     # reflection
    d.polygon(mirror((135, 136.5), (127, 141), (124.5, 144)), (238, 74, 60))          # boot lid, lit from above
    d.rounded_rectangle(p((130, 138.5), (190, 141)), 1.2 * S, (150, 14, 14))          # spoiler
    d.rounded_rectangle(p((124, 146), (196, 152)), 2 * S, (52, 8, 10))                # light bar
    for x in (125.5, 132, 179.5, 186):
        d.rounded_rectangle(p((x, 147), (x + 8.5, 151)), 1.5 * S, (255, 92, 60))
    d.rounded_rectangle(p((149, 153.5), (171, 160)), 1 * S, (236, 236, 226))          # plate
    text(d, 159, "250", font(6, "NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf"), (30, 30, 36), 0.6)
    d.polygon(mirror((124, 160.5), (128, 166)), (30, 30, 34))                         # bumper
    for x in (134, 180):
        d.ellipse(p((x, 161), (x + 6, 165.5)), (128, 130, 136))                       # exhausts
        d.ellipse(p((x + 1.2, 162), (x + 4.8, 164.8)), (12, 12, 14))

    text(d, 56, "nüvi 250", font(33, "NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf"), (255, 255, 255))
    text(d, 78, "BACK ON THE ROAD", font(10, "NotoSans-SemiBold.ttf", "NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf"), (245, 160, 84), 3)
    return im.resize((W, H), Image.LANCZOS)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("back_on_the_road.jpg")
    picture().save(out, "JPEG", quality=92)
    print(out)
