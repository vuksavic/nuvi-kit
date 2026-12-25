#!/usr/bin/env python3
"""test.py DASH.bin [PICTURE.png]: run the dashboard in an emulator, tap its buttons and check what it asks the firmware for."""
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import UC_CPU_ARM_926, UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP

PROGRAM, TOP, SCREEN, OWNER, STACK = 0x11651000, 0x11950000, 0x11F69FA0, 0x11E82000, 0x11E00000
TICK, SLEEP, SHOW, LOCAL_TIME, BACKLIGHT, BRIGHTNESS = 0x10235138, 0x10235278, 0x100DF6F4, 0x1006D5AC, 0x100DF25A, 0x10932C58
u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.ctl_set_cpu_model(UC_CPU_ARM_926)
u.mem_map(0x10000000, 0x2000000)
u.mem_write(PROGRAM, open(sys.argv[1], "rb").read())
u.mem_write(TOP, b"\xa5" * 0x1000)
u.mem_write(0x10932C60, struct.pack("<I", SCREEN))
u.mem_write(BRIGHTNESS, struct.pack("<I", 80))
ms, frame, shown, lights, pictures = 0, 0, [], [], []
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
        if frame in TOUCH:
            n, = struct.unpack("<I", u.mem_read(OWNER + 8, 4))
            u.mem_write(OWNER + 16 + 6 * (n & 7), struct.pack("<3H", *TOUCH[frame]))
            u.mem_write(OWNER + 8, struct.pack("<I", n + 1))
        if frame in (20, 32, 80):
            pictures.append(bytes(u.mem_read(SCREEN, 153600)))
    elif at == SHOW:
        shown.append(frame)
    elif at == LOCAL_TIME:
        u.mem_write(r0, struct.pack("<BBHHBB", 12, 25, 2026, 9, 5, ms // 1000 % 60))
        answer = 1
    elif at == BACKLIGHT:
        lights.append(r0)
        u.mem_write(BRIGHTNESS, struct.pack("<I", r0))
    u.reg_write(UC_ARM_REG_R0, answer)
    u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)


for f in (TICK, SLEEP, SHOW, LOCAL_TIME, BACKLIGHT):
    u.hook_add(UC_HOOK_CODE, firmware, begin=f, end=f)
u.reg_write(UC_ARM_REG_CPSR, 0x3F)
for register, value in ((UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, 0x11F00001), (UC_ARM_REG_R4, 0x1234), (UC_ARM_REG_R0, 20)):
    u.reg_write(register, value)
u.emu_start(PROGRAM | 1, 0x11F00000)
taps, = struct.unpack("<i", struct.pack("<I", u.reg_read(UC_ARM_REG_R0)))
if len(sys.argv) > 2:
    from PIL import Image
    sheet = Image.new("RGB", (330 * len(pictures), 240), "white")
    for k, p in enumerate(pictures):
        i = Image.new("RGB", (320, 240))
        i.putdata([((v >> 11) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for v in struct.unpack("<76800H", p)])
        sheet.paste(i, (330 * k, 0))
    sheet.save(sys.argv[2])
print(f"{frame} frames, {len(shown)} drawn, brightness {lights}, {taps} taps")
assert taps == 1, "a negative number is the line of a Rust panic"
assert lights == [90, 80, 70], "plus, minus, minus. The finger that slid off must not count"
assert 100 <= frame <= 106, "Close did not end it"
assert len(shown) < frame / 3, "it draws although nothing changed"
assert u.reg_read(UC_ARM_REG_SP) == STACK and u.reg_read(UC_ARM_REG_R4) == 0x1234, "registers not restored"
assert bytes(u.mem_read(TOP, 0x1000)) == b"\xa5" * 0x1000, "wrote above its memory"
assert u.mem_read(OWNER, 4) == bytes(4), "the screen was not given back"
print("test: ok")
