#!/usr/bin/env python3
"""Garmin vehicle files (.srf) to PNG and back.

    srf.py info FILE.srf
    srf.py png FILE.srf OUT        writes OUT_0.png (36 frames 80x80) and OUT_1.png (36 frames 70x70)
    srf.py srf BASE.srf IN OUT.srf reads IN_0.png and IN_1.png, keeps everything else from BASE
    srf.py test [FILE.srf]         round trip must be byte-identical, without FILE on a made-up one

File: "GARMIN BITMAP 01", then records of <u32 tag><u32 length><data>.
Tag 0 is an image header (u32 0, u16 height, u16 width, u16 format, u16 stride, u32 0),
tag 11 its mask (0 opaque, 128 transparent), tag 1 its RGB565 pixels.
0xff padding follows; the last byte makes the sum of all bytes 0 mod 256.
"""
import struct
import sys

from PIL import Image

MAGIC = b"GARMIN BITMAP 01"


def records(a):
    assert a[:16] == MAGIC, "not a Garmin srf file"
    o = 16
    while o + 8 <= len(a):
        tag, n = struct.unpack_from("<II", a, o)
        if tag == 0xFFFFFFFF:
            return
        assert o + 8 + n <= len(a), f"record at {o:#x} is longer than the file"
        yield tag, o + 8, n
        o += 8 + n


def images(a):
    """[(width, height, mask offset, pixel offset)]"""
    out = []
    for tag, o, n in records(a):
        if tag == 0:
            _, h, w, _, stride, _ = struct.unpack_from("<IHHHHI", a, o)
            assert stride == w * 2, "only 16-bit pixels without row padding are supported"
        elif tag == 11:
            assert n == w * h
            mask = o
        elif tag == 1:
            assert n == w * h * 2
            out.append((w, h, mask, o))
    return out


def to_png(a, i):
    w, h, m, p = images(a)[i]
    im = Image.new("RGBA", (w, h))
    px = struct.unpack_from(f"<{w * h}H", a, p)
    im.putdata([((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31,
                 255 - min(a[m + k], 128) * 255 // 128) for k, c in enumerate(px)])
    return im


def replace(a, ims):
    a = bytearray(a)
    for i, ((w, h, m, p), im) in enumerate(zip(images(a), ims, strict=True)):
        assert im.size == (w, h), f"image {i} must be {w}x{h}, got {im.size[0]}x{im.size[1]}"
        old = list(to_png(a, i).getdata())
        for k, new in enumerate(im.convert("RGBA").getdata()):
            if new == old[k]:
                continue  # keeps untouched pixels byte-identical
            r, g, b, t = new
            a[m + k] = 128 - (t * 128 + 127) // 255
            struct.pack_into("<H", a, p + 2 * k,
                             (r * 31 + 127) // 255 << 11 | (g * 63 + 127) // 255 << 5 | (b * 31 + 127) // 255)
    a[-1] = -sum(a[:-1]) & 0xFF
    return bytes(a)


def sample():
    """A valid vehicle file without Garmin's artwork, for the self-checks."""
    a = bytearray(MAGIC)
    for w, h in ((2880, 80), (2520, 70)):
        for tag, d in ((0, struct.pack("<IHHHHI", 0, h, w, 0, w * 2, 0)), (11, bytes(w * h)), (1, b"\x1f\x00" * (w * h))):
            a += struct.pack("<II", tag, len(d)) + d
    a += b"\xff" * 16
    a[-1] = -sum(a[:-1]) & 0xFF
    return bytes(a)


def main(argv):
    if len(argv) < 2 and argv != ["test"]:
        sys.exit(__doc__)
    cmd, a = argv[0], open(argv[1], "rb").read() if len(argv) > 1 else sample()
    if cmd == "info":
        for tag, o, n in records(a):
            print(f"{o:#8x} tag {tag:2} len {n:6}", a[o:o + n] if n <= 16 else "")
        print("sum mod 256:", sum(a) % 256)
    elif cmd == "png":
        for i in range(len(images(a))):
            to_png(a, i).save(f"{argv[2]}_{i}.png")
    elif cmd == "srf":
        out = replace(a, [Image.open(f"{argv[2]}_{i}.png") for i in range(len(images(a)))])
        open(argv[3], "wb").write(out)
    elif cmd == "test":
        ims = [to_png(a, i) for i in range(len(images(a)))]
        assert replace(a, ims) == a, "round trip changed the file"
        ims[0].putpixel((5, 5), (255, 0, 0, 255))
        b = replace(a, ims)
        assert to_png(b, 0).getpixel((5, 5)) == (255, 0, 0, 255) and sum(b) % 256 == 0 and len(b) == len(a)
        print("ok")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
