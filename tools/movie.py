#!/usr/bin/env python3
"""Make a movie for the nüvi's own store demo player (page 8). Needs ffmpeg.

    movie.py make VIDEO OUT.srf [FPS]   pictures per second: 10, 5 (default), 2 or 1
    movie.py info FILE.srf
    movie.py test                       plays a made-up movie with the firmware's own code in the emulator

The file is an .srf like the vehicles (see srf.py), stored as Garmin/Demo/demo.srf. Records the player uses:
9 = sound, a whole WAV file (PCM or IMA ADPCM, mono), once. Then for each picture:
8 = u32 0, u8 time to show in 0.1 s, 3 zero bytes; 0 = image header; 1 = RGB565 pixels, 320x240.
At the end the player starts again. The first 16 bytes may also be "GDEMO         01", but then the nüvi goes into
store demo mode by itself at the start. This tool never writes that.
"""
import struct
import subprocess
import sys

import srf

W, H = 320, 240
SIZE = W * H * 2


def rec(tag, d):
    return struct.pack("<II", tag, len(d)) + d


def frame(pixels, tenths):
    assert len(pixels) == SIZE and 1 <= tenths <= 255
    return (rec(8, struct.pack("<II", 0, tenths)) + rec(0, struct.pack("<IHHHHI", 0, H, W, 0x810, W * 2, 0)) + rec(1, pixels))


def write(f, wav, frames, tenths):
    """Frames one by one, a movie can be larger than the memory. Returns the number of pictures."""
    head = srf.MAGIC + (rec(9, wav) if wav else b"")
    f.write(head)
    total, n = sum(head), 0
    for p in frames:
        part = frame(p, tenths)
        f.write(part)
        total += sum(part)
        n += 1
    end = b"\xff" * 15
    f.write(end + bytes([-(total + sum(end)) & 0xFF]))
    return n


def make(video, out, fps):
    assert fps in (1, 2, 5, 10), "pictures per second must be 1, 2, 5 or 10"
    ff = ["ffmpeg", "-v", "error", "-i", video]
    kinds = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video],
                           check=True, capture_output=True, text=True).stdout.split()
    wav = b""
    if "audio" in kinds:
        pcm = subprocess.run([*ff, "-vn", "-ac", "1", "-ar", "22050", "-f", "s16le", "-"], check=True, capture_output=True).stdout
        wav = make_wav(pcm)
    fit = f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:-1:-1"
    p = subprocess.Popen([*ff, "-an", "-vf", fit, "-pix_fmt", "rgb565le", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    with open(out, "xb") as f:                                       # never overwrites
        n = write(f, wav, iter(lambda: p.stdout.read(SIZE), b""), 10 // fps)
    assert p.wait() == 0 and n, "ffmpeg failed"
    print(f"{out}: {n} pictures, {n / fps:.1f} s, sound: {'yes' if wav else 'no'}")


def make_wav(pcm, rate=22050):
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(pcm)) + pcm)


def test():
    """The stock player must show every picture for the right time, start again at the end, and read the sound."""
    import io
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                   UC_ARM_REG_SP)
    import build_mod as b
    pics = [struct.pack("<H", c) * (W * H) for c in (0xF800, 0x07E0, 0x001F)]
    pcm = b"".join(struct.pack("<h", (i * 37) % 20000 - 10000) for i in range(5000))
    f = io.BytesIO()
    assert write(f, make_wav(pcm), pics, 2) == 3
    movie = f.getvalue()
    assert sum(movie) % 256 == 0

    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    b.load(uc, b.image("stock"))
    R = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
    BACK, SP, PAGE, DATA, HEAP = 0x11E00000, 0x11E80000, 0x11E10000, 0x11E11000, 0x11F00000
    shown, sounds, heap = [], [], [HEAP]

    def word(a):
        return struct.unpack("<I", uc.mem_read(a, 4))[0]

    def region_read(r):
        assert r[0] == 51, f"read region {r[0]}"
        if r[1] + r[2] > len(movie):
            return 1
        uc.mem_write(r[3], movie[r[1]:r[1] + r[2]])
        return 0

    def alloc(r):
        at = heap[0]
        heap[0] += (r[0] + 15) & ~15
        return at

    def draw(r):
        ptr, h, w, bits, flags, stride = struct.unpack("<IHHBxHH", uc.mem_read(r[1], 14))   # as the reader unpacks it
        shown.append((bytes(uc.mem_read(ptr, SIZE)), h, w, bits, flags, stride, bytes(uc.mem_read(PAGE + 0x40, 1))[0]))
        return 0

    def queue(r):
        sounds.append((r[2], *struct.unpack("<B3xII", uc.mem_read(r[3], 12))))
        return 0

    zero = lambda r: 0
    stubs = {0x100E8D68: region_read, 0x101AD390: alloc, 0x101AD620: lambda r: r[0], 0x1022FA68: draw, 0x1015BEF8: queue,
             **dict.fromkeys((0x1015DB28, 0x1015A2FA, 0x1015A390, 0x1015BF84, 0x1015C22C, 0x1015A9AE, 0x1015A31E, 0x101B0BA8,
                              0x101B0BC4, 0x101B1A70, 0x100F2420, 0x101AD6C6), zero)}

    def hook(u, addr, size, _):
        if addr in stubs:
            u.reg_write(UC_ARM_REG_R0, stubs[addr]([u.reg_read(x) for x in R]) & 0xFFFFFFFF)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)

    def run(at, *args):
        uc.reg_write(UC_ARM_REG_SP, SP)
        uc.reg_write(UC_ARM_REG_LR, BACK | 1)
        for x, v in zip(R, args):
            uc.reg_write(x, v)
        uc.emu_start(at | 1, BACK, count=5_000_000)
        assert uc.reg_read(UC_ARM_REG_PC) == BACK, f"stopped at {uc.reg_read(UC_ARM_REG_PC):#x}"
        return uc.reg_read(UC_ARM_REG_R0)

    uc.mem_write(PAGE, bytes(0x100))
    uc.mem_write(DATA, bytes(0x100))
    uc.mem_write(PAGE + 0xC, struct.pack("<I", DATA))
    uc.mem_write(0x1082BF30, struct.pack("<I", PAGE))
    uc.mem_write(0x10872060, b"\xff" * 4)                            # demo counter of a normal nüvi: off
    run(0x1007C64C)                                                  # open the movie, start the sound
    for _ in range(7):
        run(0x1007C43E)                                              # what the page timer calls
    assert [s[0] for s in shown] == (pics * 3)[:7], "wrong pictures"
    assert {s[1:] for s in shown} == {(H, W, 16, 8, W * 2, 2)}, [s[1:] for s in shown]
    assert len(sounds) == 1
    kind, reg, at, size = sounds[0]
    assert (kind, reg, movie[at:at + size]) == (6, 51, make_wav(pcm))

    source, handle, buf = PAGE + 0x200, PAGE + 0x300, PAGE + 0x400   # the WAV reader on the same record
    uc.mem_write(source, struct.pack("<B3xII", reg, at, size))
    uc.mem_write(0x11D5B9B8, bytes(4))
    run(0x10199BCE)
    assert run(0x1019B2CC, handle) == 0
    assert run(0x1019B374, word(handle), 6) == 0
    assert run(0x1019B2FC, word(handle), source, 3) == 0, "the firmware does not accept the WAV"
    got = b""
    while n := run(0x1019B0F4, word(handle), buf, 2048):
        got += bytes(uc.mem_read(buf, n))
        if len(got) >= len(pcm):
            break
    assert got == pcm, f"sound differs, {len(got)} of {len(pcm)} bytes"
    print("ok: the stock player shows the pictures in order, starts again and reads the sound")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["make"] and len(a) in (3, 4):
        make(a[1], a[2], int(a[3]) if len(a) > 3 else 5)
    elif a[:1] == ["info"] and len(a) == 2:
        for tag, o, n in srf.records(open(a[1], "rb").read()):
            print(f"{o:#10x} tag {tag:2} len {n}")
    elif a == ["test"]:
        test()
    else:
        sys.exit(__doc__)
