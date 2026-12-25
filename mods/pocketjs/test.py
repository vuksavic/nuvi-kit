#!/usr/bin/env python3
"""test.py DASH.bin [PICTURE.png]: run the dashboard in an emulator, tap its buttons and check what it asks the firmware for.
Needs your stock firmware in stock/firmware.bin (nuvitool.py --import), because float.c uses routines from it."""
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import UC_CPU_ARM_926, UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP

PROGRAM, TOP, SCREEN, OTHER, OWNER, STACK = 0x11651000, 0x11950000, 0x11F69FA0, 0x11FB4FE0, 0x11E82000, 0x11E00000
TICK, SLEEP, SHOW, LOCAL_DATE, BACKLIGHT, BRIGHTNESS = 0x10235138, 0x10235278, 0x100DF6F4, 0x1006D5AC, 0x100DF25A, 0x10932C58
UTC_SECONDS, TO_LOCAL = 0x1017CBAC, 0x1017C2B8
GPS_SPEED, FIX = 0x100D488E, 70                              # the frame that gets a position
u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.ctl_set_cpu_model(UC_CPU_ARM_926)
u.mem_map(0x10000000, 0x2000000)
u.mem_write(0x10040000, (Path(__file__).resolve().parents[2] / "stock/firmware.bin").read_bytes())
u.mem_write(PROGRAM, open(sys.argv[1], "rb").read())
u.mem_write(TOP, b"\xa5" * 0x1000)
u.mem_write(0x10932C60, struct.pack("<I", SCREEN))
u.mem_write(BRIGHTNESS, struct.pack("<I", 80))


def floats():
    """float.c against the same sums in Python. A double holds these results exactly, so rounding it to a float is right."""
    here, at = Path(__file__).resolve().parent, 0x11C00000
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["clang", "--target=armv5te-none-eabi", "-marm", "-O2", "-ffreestanding", "-fno-builtin", "-c", here / "float.c", "-o", d + "/o"], check=True)
        subprocess.run(["ld.lld", "-e", "0", f"-Ttext={at:#x}", d + "/o", "-o", d + "/elf"], check=True)
        subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", d + "/elf", d + "/bin"], check=True)
        u.mem_write(at, Path(d + "/bin").read_bytes())
        names = {n: int(a, 16) for a, _, n in (x.split() for x in subprocess.check_output(["llvm-nm", d + "/elf"], text=True).splitlines())}

    def call(name, a, b=0):
        for register, value in ((UC_ARM_REG_R0, a), (UC_ARM_REG_R0 + 1, b), (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, 0x11F00000)):
            u.reg_write(register, value & 0xFFFFFFFF)
        u.emu_start(names["__aeabi_" + name], 0x11F00000)
        return u.reg_read(UC_ARM_REG_R0)

    bits = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]
    value = lambda x: struct.unpack("<f", struct.pack("<I", x))[0]
    signed = lambda x: struct.unpack("<i", struct.pack("<I", x))[0]
    rng = random.Random(1)
    some = [0.0, -0.0, 1.0, -1.0, 0.5, 320.0, 239.5, 255.0, 1 / 3]
    some = [value(bits(x)) for x in some + [rng.uniform(-400, 400) for _ in range(30)] + [rng.choice((-1, 1)) * 2.0 ** rng.uniform(-40, 40) for _ in range(30)]]
    for _ in range(3000):
        x, y = rng.choice(some), rng.choice(some)
        for name, right in (("fadd", x + y), ("fsub", x - y), ("fmul", x * y)):
            got = value(call(name, bits(x), bits(y)))
            assert got == value(bits(right)), (name, x, y, got)
        for name, right in (("fcmpeq", x == y), ("fcmplt", x < y), ("fcmple", x <= y), ("fcmpgt", x > y), ("fcmpge", x >= y), ("fcmpun", False)):
            assert call(name, bits(x), bits(y)) == right, (name, x, y)
        if abs(x) < 2 ** 31:
            assert signed(call("f2iz", bits(x))) == int(x), x
        n = rng.randrange(-2 ** 31, 2 ** 31) >> rng.randrange(32)
        assert value(call("i2f", n)) == value(bits(n)), n
    nan = 0x7FC00000
    assert not any(call(n, nan, bits(1.0)) for n in ("fcmpeq", "fcmplt", "fcmple", "fcmpgt", "fcmpge")) and call("fcmpun", nan) == 1
    print("float.c: 3000 rounds like Python")


floats()
ms, frame, shown, lights, pictures = 0, 0, [], [], []       # pictures: what the screen shows after each SHOW
# frame: touch (state, x, y). A tap on +, one on -, one that slides off the button, one on the counter, then Close.
TOUCH = {30: (0, 270, 190), 33: (2, 270, 190), 40: (0, 50, 190), 43: (2, 50, 190), 45: (0, 50, 190), 47: (2, 50, 190),
         50: (0, 270, 190), 52: (1, 160, 200), 54: (2, 160, 200), 60: (0, 240, 110), 61: (2, 240, 110), 100: (0, 280, 25), 102: (2, 280, 25)}


def firmware(u, at, size, _):
    global ms, frame
    r0 = u.reg_read(UC_ARM_REG_R0)
    answer = 0
    if at == TICK:
        ms += 1
        answer = ms
    elif at == SLEEP:
        ms += r0
        frame += 1
        if frame == FIX:                                    # a position, 63 km/h, 5 of 12 satellites received
            u.mem_write(0x1092FEBA, struct.pack("<H", 3))
            for k in range(12):
                u.mem_write(0x109301B4 + 20 * k, struct.pack("<B11xf", k if k < 7 else 0xFF, 40 if k < 5 else -1))
        if frame in TOUCH:
            n, = struct.unpack("<I", u.mem_read(OWNER + 8, 4))
            u.mem_write(OWNER + 16 + 6 * (n & 7), struct.pack("<3H", *TOUCH[frame]))
            u.mem_write(OWNER + 8, struct.pack("<I", n + 1))
    elif at == SHOW:
        shown.append(frame)
        now, = struct.unpack("<I", u.mem_read(0x10932C60, 4))
        pictures.append(bytes(u.mem_read(now, 153600)))
        u.mem_write(0x10932C60, struct.pack("<I", SCREEN + OTHER - now))
    elif at == LOCAL_DATE:
        u.mem_write(r0, struct.pack("<BBH", 12, 25, 2026))
        answer = 1
    elif at == UTC_SECONDS:
        u.mem_write(r0, struct.pack("<I", 13508 * 86400 + 8 * 3600 + 300 + ms // 1000))    # 2026-12-25 08:05 UTC
        answer = 1
    elif at == TO_LOCAL:                                    # one hour ahead
        u.mem_write(r0, struct.pack("<I", struct.unpack("<I", u.mem_read(r0, 4))[0] + 3600))
    elif at == GPS_SPEED:
        u.mem_write(r0, struct.pack("<f", 17.5 if frame >= FIX else 0))
        answer = int(frame >= FIX)
    elif at == BACKLIGHT:
        lights.append(r0)
        u.mem_write(BRIGHTNESS, struct.pack("<I", r0))
    u.reg_write(UC_ARM_REG_R0, answer)
    u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)


for f in (TICK, SLEEP, SHOW, LOCAL_DATE, UTC_SECONDS, TO_LOCAL, BACKLIGHT, GPS_SPEED):
    u.hook_add(UC_HOOK_CODE, firmware, begin=f, end=f)
u.reg_write(UC_ARM_REG_CPSR, 0x3F)
for register, value in ((UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, 0x11F00001), (UC_ARM_REG_R4, 0x1234), (UC_ARM_REG_R0, 20)):
    u.reg_write(register, value)
u.emu_start(PROGRAM | 1, 0x11F00000)
taps, = struct.unpack("<i", struct.pack("<I", u.reg_read(UC_ARM_REG_R0)))
if len(sys.argv) > 2:
    from PIL import Image
    some = pictures[:3] + pictures[-1:]
    sheet = Image.new("RGB", (330 * len(some), 240), "white")
    for k, p in enumerate(some):
        i = Image.new("RGB", (320, 240))
        i.putdata([((v >> 11) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for v in struct.unpack("<76800H", p)])
        sheet.paste(i, (330 * k, 0))
    sheet.save(sys.argv[2])
print(f"{frame} frames, {len(shown)} drawn, brightness {lights}, {taps} taps")
assert taps == 1, "a negative number is the line of a Rust panic"
assert lights == [90, 80, 70], "plus, minus, minus. The finger that slid off must not count"
assert 100 <= frame <= 106, "Close did not end it"
assert FIX in shown or FIX + 1 in shown, "the speed did not appear"
assert len(shown) < frame / 3, "it draws although nothing changed"
assert u.reg_read(UC_ARM_REG_SP) == STACK and u.reg_read(UC_ARM_REG_R4) == 0x1234, "registers not restored"
assert bytes(u.mem_read(TOP, 0x1000)) == b"\xa5" * 0x1000, "wrote above its memory"
assert u.mem_read(OWNER, 4) == bytes(4), "the screen was not given back"
print("test: ok")
