#!/usr/bin/env python3
"""gcd_tool.py: look into Garmin's firmware update files (GUPDATE.GCD).

  gcd_tool.py info FILE           records, hardware IDs, parts and checkpoints
  gcd_tool.py extract FILE DIR    write each part to DIR/part_<ID>.bin
  gcd_tool.py test                self-check, no file needed

After "GARMIN" and a u16 version come records: u16 ID, u16 length, data, all little-endian.
Written from Herbert Oppmann's description, https://www.memotech.franken.de/FileFormats/
"""
import struct, sys
from pathlib import Path

CHECKPOINT, TYPES, DESCRIPTOR, END = 0x0001, 0x0006, 0x0007, 0xFFFF
OTHER = {0x0002: "filler", 0x0003: "part number", 0x0005: "copyright", TYPES: "descriptor types"}
SIZES = {0x00: 1, 0x10: 2, 0x20: 4, 0x40: 31, 0x50: 0}             # field type -> bytes in the descriptor
HARDWARE_ID = 9                                                   # field number
PARTS = {0x0008: "boot file, also Ldr.bin", 0x02BD: "main firmware"}


def records(b):
    """(ID, data, offset after the record), up to and including the end record"""
    if b[:6] != b"GARMIN":
        raise ValueError("not a GCD file")
    at = 8
    while True:
        if at + 4 > len(b):
            raise ValueError("the file is cut off")
        kind, n = struct.unpack_from("<HH", b, at)
        at += 4 + n
        if at > len(b):
            raise ValueError("the file is cut off")
        yield kind, b[at - n:at], at
        if kind == END:
            return


def parts(b):
    """{ID: bytes} of everything that is firmware"""
    out = {}
    for kind, data, _ in records(b):
        if kind not in OTHER and kind not in (CHECKPOINT, DESCRIPTOR, END):
            out.setdefault(kind, bytearray()).extend(data)
    return {k: bytes(v) for k, v in out.items()}


def info(b):
    """Hardware IDs, and the offsets of checkpoints where the bytes so far do not sum to 0 mod 256"""
    ids, bad, types, total, done = set(), [], b"", 0, 0
    for kind, data, end in records(b):
        total += sum(b[done:end])
        done = end
        if kind == TYPES:                        # pairs of field number and type, for the next descriptor
            types = data
        elif kind == DESCRIPTOR:
            at = 0
            for field, size in zip(types[::2], types[1::2]):
                if size not in SIZES:
                    break
                if field == HARDWARE_ID:
                    ids.add(int.from_bytes(data[at:at + SIZES[size]], "little"))
                at += SIZES[size]
        elif kind == CHECKPOINT and total & 0xFF:
            bad.append(end)
    return ids, bad


def test():
    def rec(kind, data=b""):
        return struct.pack("<HH", kind, len(data)) + data
    b = b"GARMIN\x64\0" + rec(TYPES, b"\x0a\x10\x15\x20\x09\x10") + rec(DESCRIPTOR, bytes(6) + b"\x94\x02") + rec(0x02BD, b"abc") + rec(0x0008, b"x") + rec(0x02BD, b"def")
    b += rec(CHECKPOINT, bytes([-(sum(b) + 2) & 0xFF]))            # 2: the record's own ID and length
    b += rec(END)
    assert parts(b) == {0x02BD: b"abcdef", 0x0008: b"x"} and info(b) == ({660}, [])
    assert info(b.replace(b"abc", b"abd"))[1]
    for broken in (b[:-3], b"NOTGCD" + b[6:]):
        try:
            parts(broken)
        except ValueError:
            continue
        raise AssertionError(broken)
    print("ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["test"]:
        test()
    elif len(a) == 2 and a[0] == "info":
        b = Path(a[1]).read_bytes()
        ids, bad = info(b)
        print("hardware IDs:", ", ".join(f"{i:04d}" for i in sorted(ids)) or "none found")
        for k, d in parts(b).items():
            print(f"part {k:#06x}: {len(d)} bytes, {PARTS.get(k, 'unknown')}")
        print("checkpoints:", f"WRONG at {', '.join(map(hex, bad))}, the file is damaged" if bad else "ok")
    elif len(a) == 3 and a[0] == "extract":
        out = Path(a[2])
        out.mkdir(parents=True, exist_ok=True)
        for k, d in parts(Path(a[1]).read_bytes()).items():
            (out / f"part_{k:04x}.bin").write_bytes(d)
            print(out / f"part_{k:04x}.bin")
    else:
        sys.exit(__doc__)
