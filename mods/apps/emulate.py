"""Runs a program from this folder in an emulator, with a pretended clock, GPS, finger and storage. Needs unicorn, no firmware.
The programs call the functions of the firmware by address, see nuvi.h. Here Python answers them."""
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import live

OWNER, SCREENS, STOP, STACK = 0x11E82000, (0x11F69FA0, 0x11FB4FE0), 0x11FF0000, 0x11E00000
GARMIN = 631065600                                              # 1989-12-31 in Unix time


def run(code, args=(), utc=0, zone=3600, gps=lambda s: None, touches=(), files=None, full=False, pc=None):
    """gps(s) -> None or (latitude, longitude, m/s, course in degrees, elevation). touches: (s, state, x, y), states as in nuvi.h.
    files: {path: bytes}, changed by the program. full: the storage takes no more.
    pc(s) -> bytes that the PC writes into the program memory for panel.c, or None. -> result, [(s, picture)]"""
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_CPU_ARM_926
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.ctl_set_cpu_model(UC_CPU_ARM_926)
    uc.mem_map(0x10000000, 0x2000000)
    uc.mem_write(live.PROGRAM, code)
    uc.mem_write(0x10932C60, struct.pack("<I", SCREENS[0]))
    uc.mem_write(0x109301B4, b"\xff" * 240)
    files = {} if files is None else files
    ms, pictures, waiting, handles = [1000], [], sorted(touches), {}
    word = lambda at: struct.unpack("<I", uc.mem_read(at, 4))[0]

    def path(at):
        s = b""
        while (c := bytes(uc.mem_read(at, 2))) != b"\0\0":
            s, at = s + c, at + 2
        return s.decode("utf-16le")

    def firmware(uc, a, size, _):
        r = [uc.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
        s, answer = (ms[0] - 1000) / 1000, 0
        now = gps(s)
        put = lambda data, at=r[0]: uc.mem_write(at, data)
        if a == 0x10235138:
            answer = ms[0]
        elif a == 0x10235278:
            ms[0] += max(1, r[0])
            s = (ms[0] - 1000) / 1000
            if waiting and waiting[0][0] <= s:                  # one at a time, as the panel does it
                n = word(OWNER + 8)
                uc.mem_write(OWNER + 16 + 6 * (n & 7), struct.pack("<3H", *waiting.pop(0)[1:]))
                uc.mem_write(OWNER + 8, struct.pack("<I", n + 1))
            uc.mem_write(0x1092FEBA, struct.pack("<H", 3 if gps(s) else 1))
            if pc and (data := pc(s)):
                uc.mem_write(live.PROGRAM + 0x2FE000, data)
        elif a == 0x100DF6F4:
            screen = word(0x10932C60)
            pictures.append((s, bytes(uc.mem_read(screen, 153600))))
            uc.mem_write(0x10932C60, struct.pack("<I", sum(SCREENS) - screen))
            ms[0] += 15
        elif a in (0x100D488E, 0x100D4864, 0x100D4322):         # speed, heading, elevation
            i = (0x100D488E, 0x100D4864, 0x100D4322).index(a)
            put(struct.pack("<f", (now[2], math.radians(now[3]), now[4])[i] if now else 0))
            answer = int(now is not None)
        elif a == 0x100D43B0:
            if now:
                put(struct.pack("<2d", *map(math.radians, now[:2])))
            answer = int(now is None)
        elif a == 0x1017CBAC:
            put(struct.pack("<I", int(utc - GARMIN + s)))
            answer = 1
        elif a == 0x1017C2B8:
            put(struct.pack("<I", (word(r[0]) + zone) & 0xFFFFFFFF))
        elif a == 0x100C60C6:                                   # open: path, mode, where the handle goes
            name = path(r[0])
            assert r[1] in (1, 0x1A), hex(r[1])
            if r[1] == 1 and name not in files or r[1] != 1 and full == "closed":
                answer = 4
            else:
                if r[1] != 1:
                    files[name] = b""
                handles[len(handles) + 0x7000] = [name, 0]
                put(struct.pack("<I", len(handles) - 1 + 0x7000), r[2])
        elif a == 0x100C5F94:
            name, at = handles[r[0]]
            data = files[name][at:at + r[2]]
            put(data, r[1])
            handles[r[0]][1] += len(data)
            answer = len(data)
        elif a == 0x100C6FFA:
            data = bytes(uc.mem_read(r[1], r[2]))[:3 if full else None]
            files[handles[r[0]][0]] += data
            answer = len(data)
        elif a == 0x100C5F34:
            assert handles[r[0]], "closed twice"
            handles[r[0]] = None
        else:
            raise AssertionError(f"unknown firmware function {a:#x}")
        uc.reg_write(UC_ARM_REG_R0, answer)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, firmware, begin=0x10000000, end=live.PROGRAM - 1)
    for i, v in enumerate((*args, 0, 0, 0, 0)[:4]):
        uc.reg_write(UC_ARM_REG_R0 + i, v)
    for register, value in ((UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, STOP | 1), (UC_ARM_REG_R4, 0x1234)):
        uc.reg_write(register, value)
    uc.emu_start(live.PROGRAM | 1, STOP)
    assert uc.reg_read(UC_ARM_REG_SP) == STACK and uc.reg_read(UC_ARM_REG_R4) == 0x1234, "registers not restored"
    assert uc.mem_read(OWNER, 4) == bytes(4), "the screen was not given back"
    assert not any(handles.values()), "a file is still open"
    return struct.unpack("<i", struct.pack("<I", uc.reg_read(UC_ARM_REG_R0)))[0], pictures


def image(picture):
    from PIL import Image
    im = Image.new("RGB", (320, 240))
    im.putdata([(p >> 11 << 3, (p >> 5 & 63) << 2, (p & 31) << 3) for p in struct.unpack("<76800H", picture)])
    return im


def sheet(pictures, path, columns=3):
    """Several pictures side by side."""
    from PIL import Image
    rows = -(-len(pictures) // columns)
    im = Image.new("RGB", (330 * columns, 250 * rows), "white")
    for i, p in enumerate(pictures):
        im.paste(image(p), (330 * (i % columns), 250 * (i // columns)))
    im.save(path)
