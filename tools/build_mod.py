#!/usr/bin/env python3
"""build_mod.py: build modified main firmware and check the changes in an emulator.

Usage: build_mod.py [delay_ms] [out.bin]     (default: 1500 pulls/firmware_log.bin)
       build_mod.py row [out.bin]            (default: pulls/firmware_row.bin)
       build_mod.py touch [out.bin]          (default: pulls/firmware_touch.bin)
       build_mod.py fast [out.bin]           (default: pulls/firmware_fast.bin)
       build_mod.py clock [out.bin]          (default: pulls/firmware_clock.bin)
       build_mod.py display [out.bin]        (default: pulls/firmware_display.bin)
       build_mod.py apps [out.bin]           (default: pulls/firmware_apps.bin)
"row" adds only the Settings row to the patch "verbose". "touch" adds touches from the PC to "row".
Neither changes anything that runs at startup. "fast" is "touch" without the fixed waits of the startup page.
"clock" is "fast", and without a fix the GPS module can only set the clock forward.
"display" is "clock", and the PC can take over the screen and the touches.
"apps" is "display", and the PC can load programs into RAM, run them and read memory. It also fills backgrounds faster
and adds "Drive Recorder" and the programs in Garmin/Apps to the Tools menu.

Mod 1: boot WARNING screen auto-dismiss timeout, stock 10000 ms.
Handler 0x100a738e: if (tick_ms() - page->t0 > TIMEOUT) advance();
"I Agree" calls the same advance() (0x100a7380), so a shorter timeout only
takes the path that a tap already takes.

Mod 2: plugging a PC in no longer restarts into storage mode. It starts the live
USB link (0x100ed048), as stock does when diagnostics is open. The stock restart
into storage is now a PC command: packet 0xf9 with the 4 bytes "STOR" (live.py
storage). The packet task sends event 0x130 with that marker to the menu task,
which then restarts as before. 0xf9 without the marker still works as in stock.
Ejecting the drives with the cable in now restarts to the menu. Stock sends event 3
there, which turns the nuvi off. Without a cable, eject still turns it off.
This code replaces 0x10114658, a function without calls, pointers or jumps to it.

Mod 3 (mods/firmware/boot.c, needs clang and lld): the startup page shows a log of
the main task's startup calls, and Settings gets a "Service" row that opens the
diagnostics menu. The code replaces 0x101f40e8, also unreachable, except for two
words in its middle that neighbouring functions read.
"""
import hashlib, json, struct, subprocess, sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = 0x10040000
TIMEOUT_OFF = 0x675E8        # literal pool word; its only reader is 0x100a739e
STOCK_MS = 10000


START_LINK, BEFORE_RESTART, RESTART_STORAGE = 0x100ED048, 0x100D9DF6, 0x100ED008
NOP = b"\0\x1c"               # adds r0, r0, #0
NEW_CODE, MARKER = 0x10114658, b"STOR"
C_CODE, C_TABLE = (0x101F40E8, 0x101F438C), (0x101F4394, 0x101F461A)    # start, end of the free space
FILL_CODE, STOCK_FILL = (0x10152830, 0x10152950), 0x10231508        # mods/firmware/fill.c: free space, stock function
FILL_CALLS = ((0x101B0AAE, STOCK_FILL, "fill"),)
TOOLS_CODE, TOOLS_TAP = (0x1019A8B8, 0x1019ABE8), 0x100a3fb0            # mods/firmware/tools.c: free space, call of the tap handler
TOOLS_CALLS = ((0x100A3F0A, 0x100A3DB8, "tools_build"), (0x100A3CE0, 0x100A3BEE, "tools_show"),
               (0x100A3D0A, 0x100A3BEE, "tools_show"), (0x100A3CA6, 0x10070784, "tools_hit"))
WEEK = 0x1015D9D2                     # after 7 days the firmware deletes dev_config.xml, which turns on the satellite page
CALLS, LOG = 50, 0x11E80000            # LOG: free RAM, see boot.c
SCRATCH = 0x11E04000                  # free memory in the emulator
RESTART, SET_MODE, CABLE_IN = 0x100E7D66, 0x1015E4B6, 0x100E6E50
SET_CLOCK, GET_CLOCK = 0x100EA30A, 0x100EA2C8
GPS_FIRST = 0x100D408E                            # sets the clock from the first GPS message
MENU_SHOW, SHOW = 0x100766C8, 0x100DF1D2                   # the only place where the menus show what they have drawn
UI_LOOP, UI_STEP = 0x10076ABA, 0x100A831A                    # after every event, in the task that runs the pages
PANEL_TOUCH, POST_TOUCH = (0x100783B8, 0x10078466, 0x10078496, 0x100784C2, 0x100784CA), 0x100782A6   # panel code
STEP_TABLE = 0x103AA5A0               # startup page: ms per step, only read at 0x100936c4
STEP_WAITS = {0: 1000, 1: 1000, 4: 2000}         # step 2 (3000 ms) is never reached, step 3 waits for the maps
QUEUE, SEND, PRODUCT = 0x1007672E, 0x100EFAAE, 0x100F2758
DRAW, PRINTF, TICK = 0x1007190E, 0x10179938, 0x10235138

def bl(at, target):
    d = target - (at + 4)
    assert -(1 << 22) <= d < 1 << 22 and not d & 1
    return struct.pack("<HH", 0xF000 | d >> 12 & 0x7FF, 0xF800 | d >> 1 & 0x7FF)

PATCHES = ROOT / "mods/patches"
TITLES = {"marker": "stock, only shown as version 5.99", "verbose": "short warning screen, live link on plug-in, storage command, startup status",
          "row": "verbose plus a Service row in Settings", "touch": "row plus remote control from the PC and the right year from GPS",
          "fast": "touch without the fixed waits at startup, about 2 seconds faster",
          "clock": "fast, and without a fix the GPS module can only set the clock forward, so its wrong dates are ignored",
          "display": "clock, and the PC can use the screen as a touch display",
          "apps": "display, faster map, drive recorder and your programs in Tools, satellite page without the 7 days, and the PC can run programs and open every page, for developers",
          "log": "row plus a startup log on the screen, never tried on a device"}


def stock_file():
    """The owner's own copy of the stock firmware. It is Garmin's, so it is not part of this project."""
    f = ROOT / "stock/firmware.bin"
    if not f.exists():
        sys.exit("stock/firmware.bin is missing. Get it from your own nuvi: see nuvitool.py --import")
    return f.read_bytes()


def image(name):
    """Stock firmware plus mods/patches/<name>.json. Both ends are checked by SHA-256."""
    fw = bytearray(stock_file())
    if name == "stock":
        return bytes(fw)
    p = json.loads((PATCHES / f"{name}.json").read_text())
    if hashlib.sha256(fw).hexdigest() != p["stock_sha256"]:
        sys.exit("stock/firmware.bin is not the stock 5.10 firmware this patch was made for")
    for off, new in p["changes"].items():
        off, new = int(off, 16), bytes.fromhex(new)
        assert off + len(new) <= len(fw)
        fw[off:off + len(new)] = new
    if hashlib.sha256(fw).hexdigest() != p["result_sha256"]:
        sys.exit(f"{name}: the patched firmware is not the expected one, do not use it")
    return bytes(fw)


def write_patch(name, title, fw):
    """Only bytes that differ from stock, so the file holds nothing of Garmin's."""
    old, changes, start = stock_file(), {}, None
    assert len(old) == len(fw)
    for i in range(len(fw) + 1):
        differs = i < len(fw) and fw[i] != old[i]
        if differs and start is None:
            start = i
        elif not differs and start is not None:
            changes[hex(start)], start = fw[start:i].hex(), None
    sha = lambda b: hashlib.sha256(b).hexdigest()
    PATCHES.mkdir(exist_ok=True)
    (PATCHES / f"{name}.json").write_text(json.dumps(
        {"title": title, "hardware_id": 660, "stock_sha256": sha(old), "result_sha256": sha(fw), "changes": changes}, indent=1) + "\n")
    assert image(name) == bytes(fw)


def patch(fw, off, old, new):
    assert len(old) == len(new) and fw[off:off + len(old)] == old, f"unexpected bytes at {off:#x}"
    fw[off:off + len(new)] = new

def assemble(parts):
    """bytes stay as they are, strings are Thumb halfwords in hex"""
    return b"".join(x if isinstance(x, bytes) else
                    struct.pack(f"<{len(x.split())}H", *(int(h, 16) for h in x.split())) for x in parts)


def live_link(fw):
    code = NEW_CODE
    asm = [
        # storage_request: replaces the call for packet 0xf9, r4 = packet (+4 length, +8 data)
        "b508 6862 2a04 d110",                    # push {r3,lr}; r2 = length; if != 4 goto stock
        "68a2 6812 4b0f 429a d10b",               # r2 = *data; if != MARKER goto stock
        "b08b 2000 9000 9202 4668 2198 0049 8081",  # event {page 0, id 0x130, +8 MARKER} on the stack
        bl(code + 0x22, 0x10076720), "b00b bd08",   # send it to the menu task; return
        bl(code + 0x2A, 0x100F2758), "bd08",      # stock: send product data
        # cable_event: replaces what event 0x130 did for a PC
        "b508 4807 6880 4905 4288 d103",          # if event+8 != MARKER goto live
        bl(code + 0x3C, BEFORE_RESTART), bl(code + 0x40, RESTART_STORAGE),
        bl(code + 0x44, START_LINK), "bd08",      # live: start the link; return
        NOP, MARKER, struct.pack("<I", 0x1082BFC0),
        # eject: replaces "send event 3", restarts with reason 0 (10 would stay off)
        "b508 2300 2200 2100 2000", bl(code + 0x5E, RESTART), "bd08",
    ]
    blob = assemble(asm)
    assert len(blob) == 0x64 <= 162
    off = code - BASE
    patch(fw, off, bytes(fw[off:off + 2]), bytes.fromhex("f0b5"))    # still the unused function
    fw[off:off + len(blob)] = blob
    patch(fw, 0x16D1A, bl(0x10056D1A, BEFORE_RESTART) + bl(0x10056D1E, RESTART_STORAGE),
          bl(0x10056D1A, code + 0x30) + NOP * 2)
    patch(fw, 0x1690A, bl(0x1005690A, START_LINK), bl(0x1005690A, code + 0x30))
    patch(fw, 0xAFCAA, bl(0x100EFCAA, 0x100F2758), bl(0x100EFCAA, code))
    patch(fw, 0xAD1D6, bl(0x100ED1D6, SET_MODE), bl(0x100ED1D6, code + 0x54))


def compile_c(row=False, touch=False, clock=False, display=False, apps=False):
    """boot.c -> {symbol: address}, code bytes, bytes of the call table and constants"""
    script = f"""SECTIONS {{
        .text {C_CODE[0]:#x} : {{ *(.text* {".rodata*" if row else ""}) }}
        .calls {C_TABLE[0]:#x} : {{ *(.calls*) *(.rodata*) }}
        /DISCARD/ : {{ *(.ARM.* .comment .note*) }} }}
        ASSERT(SIZEOF(.text) <= {C_CODE[1] - C_CODE[0]}, "code too big")
        ASSERT(SIZEOF(.calls) <= {C_TABLE[1] - C_TABLE[0]}, "call table too big")"""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "x.ld").write_text(script)
        run = lambda *a: subprocess.run([str(x) for x in a], check=True, stdout=subprocess.PIPE, text=True).stdout
        run("clang", *["-DROW_ONLY"] * row, *["-DTOUCH"] * touch, *["-DCLOCK"] * clock, *["-DDISPLAY"] * display, *["-DAPPS"] * apps, "--target=armv5te-none-eabi", "-mthumb", "-Oz", "-ffreestanding", "-fshort-wchar", "-fno-builtin",
            "-Wall", "-Werror", "-c", ROOT / "mods/firmware/boot.c", "-o", d / "x.o")
        run("ld.lld", "-e", "0", "-T", d / "x.ld", d / "x.o", "-o", d / "x.elf")
        out = []
        for s in (".text", ".calls")[:1 if row and not display else 2]:
            run("llvm-objcopy", "-O", "binary", "-j", s, d / "x.elf", d / "x.bin")
            out.append((d / "x.bin").read_bytes())
        syms = {l.split()[2]: int(l.split()[0], 16) & ~1 for l in run("llvm-nm", d / "x.elf").splitlines()}
    return syms, *out

def settings_row(fw, syms):
    for site, old, new in ((0x10098578, 0x100A3BBC, "settings_list"), (0x10098364, 0x10076D50, "settings_open")):
        patch(fw, site - BASE, bl(site, old), bl(site, syms[new]))

def add_code(fw, code):
    off = C_CODE[0] - BASE
    patch(fw, off, bytes(fw[off:off + 4]), bytes.fromhex("70b5a94e"))    # still the unused function
    fw[off:off + len(code)] = code

def build_row():
    fw = bytearray(image("verbose"))
    syms, code = compile_c(row=True)
    add_code(fw, code)
    settings_row(fw, syms)
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), len(code)


def build_touch():
    """The row image plus touches from the PC. Runs only after such a packet, except the year fix, which runs at the first GPS fix."""
    fw = bytearray(image("row"))
    size = replace_code(fw, compile_c(row=True), compile_c(row=True, touch=True))
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), size


def replace_code(fw, old, new):
    """Swap our compiled code for a newer build and point every call at it. old, new: from compile_c."""
    (old_syms, old_code, *_), (syms, code, *second) = old, new
    off = C_CODE[0] - BASE
    patch(fw, off, old_code, code[:len(old_code)])
    fw[off:off + len(code)] = code
    for more in second:
        fw[C_TABLE[0] - BASE:C_TABLE[0] - BASE + len(more)] = more
    for site, name, stock in ((0x10098578, "settings_list", None), (0x10098364, "settings_open", None),
                              (NEW_CODE + 0x2A, "usb_touch", PRODUCT), (0x100D5A40, "gps_clock", SET_CLOCK),
                              (MENU_SHOW, "menu_show", SHOW),
                              (UI_LOOP, "ui_step", UI_STEP),
                              *((at, "panel_touch", POST_TOUCH) for at in PANEL_TOUCH)):
        if name in syms:
            patch(fw, site - BASE, bl(site, old_syms.get(name, stock)), bl(site, syms[name]))
    return len(code)


def build_fast():
    """The touch image without the fixed waits of the startup page. It still waits for the maps and all tasks."""
    fw = bytearray(image("touch"))
    for step, ms in STEP_WAITS.items():
        at = STEP_TABLE + 4 * step - BASE
        patch(fw, at, struct.pack("<I", ms), bytes(4))
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), len(compile_c(row=True, touch=True)[1])


def build_clock():
    fw = bytearray(image("fast"))
    size = replace_code(fw, compile_c(row=True, touch=True), compile_c(row=True, touch=True, clock=True))
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), size


def build_display():
    fw = bytearray(image("clock"))
    old = compile_c(row=True, touch=True, clock=True)
    size = replace_code(fw, old, compile_c(row=True, touch=True, clock=True, display=True))
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), size


def check_room(room):
    """Code next to an unused function can load constants from inside it, so look for loads, jumps and pointers into it from outside."""
    fw, (lo, hi) = image("stock"), room
    half = struct.unpack(f"<{0x100000}H", fw[:0x200000])
    signed = lambda v, bits: v - (1 << bits) if v >> bits - 1 else v
    for n, (a, b) in enumerate(zip(half, half[1:])):
        at = BASE + 2 * n
        if a >> 11 == 30 and b >> 11 in (29, 31):    # bl, blx
            to = at + 4 + signed((a & 0x7FF) << 12 | (b & 0x7FF) << 1, 23)
        elif a >> 11 == 28:                          # b
            to = at + 4 + signed((a & 0x7FF) << 1, 12)
        elif a >> 12 == 13 and a >> 8 & 15 < 14:     # b with a condition
            to = at + 4 + signed((a & 0xFF) << 1, 9)
        elif a >> 11 in (9, 20):                     # ldr or adr, relative to the program counter
            to = (at + 4 & ~3) + (a & 0xFF) * 4
        else:
            continue
        assert lo <= at < hi or not lo <= to < hi, f"{at:#x} uses {to:#x}, inside the space for our code"
    for n, (word,) in enumerate(struct.iter_unpack("<I", fw)):
        assert lo <= BASE + 4 * n < hi or not lo <= word < hi, f"pointer at {BASE + 4 * n:#x} into the space for our code"


def add_file(fw, name, room, calls):
    """Compile mods/firmware/NAME into an unused function (without calls, pointers or jumps to it) and turn calls to it.
    calls: (address of the call, the stock function that it calls, our function)"""
    with tempfile.TemporaryDirectory() as d:
        o, elf, out, ld = (Path(d) / n for n in ("x.o", "x.elf", "x.bin", "x.ld"))
        ld.write_text(f"SECTIONS {{ .text {room[0]:#x} : {{ *(.text* .rodata*) }} /DISCARD/ : {{ *(.ARM.* .comment .note*) }} }}")
        for c in (["clang", "--target=armv5te-none-eabi", "-mthumb", "-Oz", "-ffreestanding", "-fno-builtin", "-fshort-wchar", "-Wall",
                   "-Werror", "-c", ROOT / "mods/firmware" / name, "-o", o], ["ld.lld", "-e", "0", "-T", ld, o, "-o", elf],
                  ["llvm-objcopy", "-O", "binary", "-j", ".text", elf, out]):
            subprocess.run([str(x) for x in c], check=True)
        code = out.read_bytes()
        names = subprocess.run(["llvm-nm", str(elf)], check=True, stdout=subprocess.PIPE, text=True).stdout.splitlines()
        syms = {l.split()[2]: int(l.split()[0], 16) & ~1 for l in names}
    assert len(code) <= room[1] - room[0], (name, len(code))
    check_room(room)
    at = room[0] - BASE
    assert fw[at:at + len(code)] == image("stock")[at:at + len(code)], "still the unused function"
    fw[at:at + len(code)] = code
    for site, stock, ours in calls:
        patch(fw, site - BASE, bl(site, stock), bl(site, syms[ours]))


def check_fill(stock, fw):
    """Random rectangles, clips, colors and pixel sizes: the same memory afterwards as with the stock fill."""
    import random
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    port, bitmap, pattern, pixels, size = 0x11000000, 0x11001000, 0x11002000, 0x11100000, 200000
    rnd, faster = random.Random(250), 0

    def run(image, start, regs, blocks):
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(0x10000000, 0x2000000)
        uc.mem_write(BASE, bytes(image))
        for at, data in blocks:
            uc.mem_write(at, data)
        saved = [0x1111 * i for i in range(1, 9)]                       # r4 to r11 must survive
        for r, v in zip((66, 67, 68, *range(70, 78), 12, 10), (*regs, *saved, 0x11800000, 0x11900001)):
            uc.reg_write(r, v)
        uc.emu_start(start | 1, 0x11900000)
        assert [uc.reg_read(r) for r in range(70, 78)] == saved and uc.reg_read(12) == 0x11800000
        return uc.mem_read(pixels - 4096, size), uc.mem_read(port, 0x60)

    for n in range(80):
        bits, wide, color = rnd.choice((16, 16, 16, 8)), rnd.choice((320, 240, 64)), rnd.randrange(0xffff)
        color = color & 0xff if bits == 8 else color
        colors = [(color, color ^ 0x11), (color, color), (0xffff, color), (color, 0xffff)][n % 8 if n % 8 < 4 else 0]
        p, m = bytearray(rnd.randbytes(0x60)), bytearray(16)
        struct.pack_into("<H", p, 6, 2 if n % 9 == 8 else 0)
        struct.pack_into("<4H", p, 0x1c, rnd.randrange(12), rnd.randrange(8), rnd.randrange(20, 190), rnd.randrange(20, wide - 8))
        struct.pack_into("<2H", p, 0x28, *colors)
        struct.pack_into("<I", p, 0x38, bitmap)
        struct.pack_into("<I", p, 0x40, pattern)
        struct.pack_into("<I", m, 0, pixels)
        m[8] = bits
        struct.pack_into("<H", m, 12, (wide * bits + 31) // 32 * 4)
        x, y, w, h = rnd.randint(-20, 90), rnd.randint(-40, 60), rnd.randint(0, 330), rnd.randint(0, 220)
        blocks = ((port, bytes(p)), (bitmap, bytes(m)), (pattern, rnd.randbytes(128)), (pixels - 4096, rnd.randbytes(size)))
        regs = port, (x & 0xffff) << 16 | w, (y & 0xffff) << 16 | h
        assert run(stock, STOCK_FILL, regs, blocks) == run(fw, FILL_CODE[0], regs, blocks), (n, x, y, w, h, bits, colors)


def build_apps():
    fw = bytearray(image("display"))
    parts = dict(row=True, touch=True, clock=True, display=True)
    size = replace_code(fw, compile_c(**parts), compile_c(**parts, apps=True))
    add_file(fw, "fill.c", FILL_CODE, FILL_CALLS)
    add_file(fw, "tools.c", TOOLS_CODE, TOOLS_CALLS)
    patch(fw, WEEK - BASE, b"\x23\xd2", b"\x23\xe0")    # bhs to b: the time is never up
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    return bytes(fw), size


def check_display(fw):
    """The PC draws, the menus stay hidden, touches go to the PC, and all of it ends when the PC lets go or is silent."""
    pkt, data, page, state = 0x11E04000, 0x11E05000, 0x11E06000, 0x11E82000
    a, b = struct.unpack_from("<I", fw, 0x103C4070 - BASE)[0], struct.unpack_from("<I", fw, 0x103C4084 - BASE)[0]
    ram = {}                                         # what the firmware keeps between the calls

    def run(start, stop, now, regs, stubs, extra={}, **words):
        mem = dict(ram)
        for at, v in {0x1082BF30: page, page + 8: words.get("handler", 0x1008E047), 0x10932C60: words.get("drawn", a)}.items():
            mem.update({at + i: x for i, x in enumerate(struct.pack("<I", v))})
        mem.update({at + i: x for at, v in extra.items() for i, x in enumerate(v)})
        got = []
        def seen(uc, addr, r):
            if addr == SEND:
                got.append(bytes(uc.mem_read(r[3], r[2])))
            elif addr in (SHOW, POST_TOUCH):
                got.append((addr, r[0]))
            elif addr == 0x100770FA:
                got.append((r[0], r[1]))
        _, uc = emulate(fw, start, stop, r4=regs[4] if len(regs) > 4 else 0, regs=regs, bytes_at=mem, seen=seen,
                        stubs={TICK: now, SEND: 0, SHOW: 0, POST_TOUCH: 0, PRODUCT: 0, 0x100770FA: 0, **stubs})
        ram.update({state + i: x for i, x in enumerate(uc.mem_read(state, 64))})
        return got, uc

    def draw(now, offset, pixels=b"", **words):
        body = b"SCRN" + struct.pack("<I", offset) + pixels
        extra = {pkt: struct.pack("<III", 0xF9, len(body), data), data: body, b - 4: b"\xAA" * 4, b + 153600: b"\xAA" * 4}
        got, uc = run(0x100EFCA6, 0x100EFCAE, now, (0, 0, 0, 0, pkt, pkt + 12), {}, extra, **words)
        assert uc.mem_read(b - 4, 4) == uc.mem_read(b + 153600, 4) == b"\xAA" * 4      # nothing outside the screen
        return got, uc
    menu = lambda now: run(MENU_SHOW, MENU_SHOW + 4, now, (a, a), {})[0]
    touch = lambda now, s, x=0, y=0: run(PANEL_TOUCH[1], PANEL_TOUCH[1] + 4, now, (s, 0x11E07000, 0x11E07100), {},
                                         {0x11E07100: struct.pack("<2H", x, y)})[0]
    shown, passed, redraw = [(SHOW, a)], lambda s: [(POST_TOUCH, s)], (page, 0x73)
    assert menu(9000) == shown and touch(9000, 0) == passed(0)               # garbage in RAM: as in stock
    pixels = bytes(range(256)) * 8
    for drawn, visible in ((a, b), (b, a)):
        for offset in (0, 640, 153600 - 2048):
            got, uc = draw(10000, offset, pixels, drawn=drawn)
            assert got == [b"\1\0"] and uc.mem_read(visible + offset, 2048) == pixels
    for offset, size in ((153600, 2), (153600 - 2, 4), (0xFFFFFFF8, 16), (0x80000000, 0)):
        assert draw(10000, offset, bytes(size))[0] == [b"\0\0"]              # outside the screen
    assert menu(12999) == [] and menu(13000) == shown
    assert touch(12999, 0, 300, 7) == touch(12999, 3, 319, 239) == []
    assert draw(12999, 153600)[0] == [b"\1\2" + struct.pack("<6H", 0, 300, 7, 3, 319, 239)] and draw(12999, 0)[0] == [b"\1\0"]
    for i in range(10):
        touch(13000, 4, i)
    assert draw(13000, 0)[0] == [b"\1\x08" + b"".join(struct.pack("<3H", 4, i, 0) for i in range(8))]
    assert touch(16000, 0) == [] and touch(16000, 2) == [redraw] and touch(16001, 0) == passed(0)   # PC gone
    assert draw(17000, 0)[0] == [b"\1\0"] and draw(17001, 0xFFFFFFFF)[0] == [redraw, b"\1\0"]
    assert menu(17001) == shown and draw(17001, 0xFFFFFFFF)[0] == [b"\1\0"]
    assert draw(18000, 0, handler=0x100A30DB)[0] == [b"\0\0"] and menu(18000) == shown      # touch calibration is open


def check_apps(fw):
    """Bytes land in the program area only, a call runs once in the page task, and garbage in RAM starts nothing."""
    pkt, data, page, job, program, size = 0x11E04000, 0x11E05000, 0x11E06000, 0x11E83000, 0x11651000, 0x2FF000
    entry, clean, forget, post = program + 0x100, 0x1023278C, 0x10232AE0, 0x100770FA
    ram = {}

    def run(start, stop, now, regs, extra={}):
        mem = {**ram, **{0x1082BF30 + i: x for i, x in enumerate(struct.pack("<I", page))}}
        mem.update({at + i: x for at, v in extra.items() for i, x in enumerate(v)})
        got = []
        def seen(uc, addr, r):
            if addr == SEND:
                got.append(bytes(uc.mem_read(r[3], r[2])))
            elif addr in (clean, forget, UI_STEP, entry, post):
                got.append((addr, *r[:4])[:5 if addr == entry else 3 if addr == post else 2 if addr == UI_STEP else 1])
        _, uc = emulate(fw, start, stop, r4=regs[4] if len(regs) > 4 else 0, regs=regs, bytes_at=mem, seen=seen,
                        stubs={TICK: now, SEND: 0, PRODUCT: 0, clean: 0, forget: 0, UI_STEP: 0, post: 0, entry: 0x1234})
        ram.update({job + i: x for i, x in enumerate(uc.mem_read(job, 36))})
        return got, uc

    def packet(now, body):
        return run(0x100EFCA6, 0x100EFCAE, now, (0, 0, 0, 0, pkt, pkt + 12), {pkt: struct.pack("<III", 0xF9, len(body), data),
                   data: body, program - 4: b"\xAA" * 4, program + size: b"\xAA" * 4})
    step = lambda now: run(UI_LOOP, UI_LOOP + 4, now, (7,))[0]
    word = lambda i: int.from_bytes(bytes(ram[job + 4 * i + k] for k in range(4)), "little")
    assert step(100) == [(UI_STEP, 7)]                                   # nothing asked
    for offset in (0, 2048, size - 2040):
        got, uc = packet(0, b"LOAD" + struct.pack("<I", offset) + bytes(range(255)) * 8)
        assert got == [b"\1"] and uc.mem_read(program + offset, 2040) == bytes(range(255)) * 8
    for offset, n in ((size, 2), (size - 1, 2), (0xFFFFFFFF, 2), (0xFFFFFFFE, 4)):
        got, uc = packet(0, b"LOAD" + struct.pack("<I", offset) + bytes(n))
        assert got == [b"\0"] and uc.mem_read(program - 4, 4) == uc.mem_read(program + size, 4) == b"\xAA" * 4
    call = b"CALL" + struct.pack("<5I", entry | 1, 1, 2, 3, 4)
    assert packet(5000, call)[0] == [(post, page, 0x73), b"\1"]
    before = word(8)
    assert step(5001) == [(clean,), (forget,), (entry, 1, 2, 3, 4), (post, page, 0x73), (UI_STEP, 7)]
    assert word(7) == 0x1234 and word(8) == before + 1 and step(5002) == [(UI_STEP, 7)]       # once
    packet(5000, call)
    assert step(100) == step(5001) == [(UI_STEP, 7)]                     # left over from before a restart
    assert packet(0, b"PEEK" + struct.pack("<2I", BASE, 1024))[0] == [fw[:1024]]
    for other in (b"PEEK" + struct.pack("<2I", BASE, 1025), call + b"x", b"CALL" + bytes(4), b"PEEKPEEK"):
        assert packet(0, other)[0] == []                                 # the stock answer


def check_week(stock, fw):
    """Stock deletes dev_config.xml when its time is up. Ours goes on like stock does before that."""
    from unicorn import UcError

    def path(image, end, now):
        sp = 0x11E02F00
        ram = {a + i: x for a, v in ((0x11E05000, end), (sp + 0x20C, 0x11E05000), (sp + 0x208, now)) for i, x in enumerate(struct.pack("<I", v))}
        for at, answer in ((0x1015DA1C, "keeps it"), (WEEK + 2, "deletes it")):      # the two ways out of the branch
            try:
                emulate(image, WEEK - 8, at, r4=1, bytes_at=ram, stubs={0x10179950: 0})
                return answer
            except (AssertionError, UcError):        # went the other way
                pass
    assert [path(stock, 5, now) for now in (4, 5, 6)] == ["keeps it", "keeps it", "deletes it"]
    assert [path(fw, 5, now) for now in (4, 5, 6)] == ["keeps it"] * 3


def check_tools(stock, fw):
    """The Tools menu: the 7 stock entries stay as they are, ours follow, and each tap opens the right thing."""
    page, data, flags, program, names = 0x11E06000, 0x11E05000, 0x11E07000, 0x11651000, 0x11E08000
    opened, read, close, draw, go = 0x100C60C6, 0x100C5F94, 0x100C5F34, 0x100770FA, 0x10076D50
    open_dir, following, close_dir, text_of, unlock, free = 0x100C63B6, 0x100C631A, 0x100C61F0, 0x101AD620, 0x101ADC3C, 0x101AD6C6
    lists = 0x11E84000
    ram, started = {}, []

    def run(image, at, drives, button=0xFF, special=0, size=2040, missing=0):
        """one call from the page's event handler -> what it called. The page and our list keep their memory between the calls.
        drives: number -> the names in its folder. A drive that is not there has no folder."""
        ram.update({page + 0x42: button, data + 0x40: special, data + 0x41: 0})
        left, held = {}, []
        stubs = {opened: missing, read: size, close: 0, draw: 0, go: 0, 0x10076720: 0, 0x10070784: 4, 0x1023278C: 0, 0x10232AE0: 0, program: 0,
                 open_dir: 0, following: 0, close_dir: 0, text_of: names, unlock: 0, free: 0}

        def seen(uc, addr, r):
            wide = lambda p: bytes(uc.mem_read(p, 160)).decode("utf-16le", "replace").split("\0")[0]
            if addr == open_dir:
                drive = int(wide(r[0])[0])
                assert (wide(r[0])[1:], r[1]) == (":/Garmin/Apps/", 1)
                stubs[open_dir] = 0 if drive in drives else 4
                left[0x700 + drive] = list(drives.get(drive, ()))
                uc.mem_write(r[2], struct.pack("<I", 0x700 + drive))
            elif addr == following:
                assert not held
                stubs[following] = 0 if left[r[0]] else 1
                if left[r[0]]:
                    held.append(0x900)
                    uc.mem_write(names, (left[r[0]].pop(0) + "\0").encode("utf-16le"))
                    uc.mem_write(r[1], bytes(12) + struct.pack("<I", 0x900))
            elif addr == text_of:
                assert held == [r[0]]
            elif addr == free:
                assert held == [struct.unpack("<I", uc.mem_read(r[0], 4))[0]] and held.pop()
            elif addr == close_dir:
                assert r[0] in left and not held and left.pop(r[0]) is not None
            elif addr == opened:
                started.append(wide(r[0]))
                assert r[1] == 1
                uc.mem_write(r[2], struct.pack("<I", 0x11E07100))
            elif addr == read:
                assert r[:3] == (0x11E07100, program, 0x2FF000)
            elif addr == close:
                assert r[0] == 0x11E07100
            elif addr == program:
                assert r[:4] == (0, 0, 0, 0)
        calls, uc = emulate(image, at, at + 4, bytes_at=ram, seen=seen, stubs=stubs)
        assert not held and all(d not in drives for d in (n - 0x700 for n in left)), "a folder or a name was not given back"
        assert bytes(uc.mem_read(lists + 16 * 168, 64)) == bytes(64), "the list is too long"
        for a, n in ((page, 0x60), (data, 0x90), (flags, 8), (lists, 16 * 168)):
            ram.update({a + i: x for i, x in enumerate(uc.mem_read(a, n))})
        text = lambda p: bytes(uc.mem_read(p, 40)).decode("utf-16le").split("\0")[0]
        shown = []
        for i in range(4):
            p, name, icon, _, own = struct.unpack("<IHHBB", uc.mem_read(data + 12 * i, 10))
            shown.append((text(p) if own else name, icon, uc.mem_read(flags + i, 1)[0]))
        ignore = (0x10070784, 0x10076720, open_dir, following, close_dir, text_of, unlock, free)
        return [(a, r[1]) if a == go else a for a, r in calls if a not in ignore], shown

    def fresh():
        ram.clear()
        ram.update({a + i: 0 for a, n in ((page, 0x60), (data, 0x90), (flags, 8)) for i in range(n)})
        for a, v in ((0x1082BF30, page), (page + 0xC, data), (page + 0x2C, flags)):
            ram.update({a + i: x for i, x in enumerate(struct.pack("<I", v))})

    build, tap = 0x100A3F0A, TOOLS_TAP
    recorder, empty = ("Drive Recorder", 337, 3), (0xFFFF, 0xFFFF, 0)
    own = lambda name: (name, 330, 3)
    fresh()
    want = [run(stock, build, {})[1], run(stock, tap, {}, 4, 2)[1]]         # stock: the first page, and scrolled down
    clock = want[1][2]
    good = {0: ["Dashboard.bin", ".", "..", "._Dashboard.bin", "notes.txt", ".bin", "x" * 60 + ".bin"], 1: ["Bricks.BIN", "A name of more than twenty.bin"]}
    for drives, mine, paths in (
            ({}, [], []), ({0: []}, [], []), ({1: ["Card.bin"]}, ["Card"], ["1:/Garmin/Apps/Card.bin"]),
            (good, ["Dashboard", "Bricks", "A name of more than"], ["0:/Garmin/Apps/Dashboard.bin", "1:/Garmin/Apps/Bricks.BIN",
                                                                  "1:/Garmin/Apps/A name of more than twenty.bin"]),
            ({0: [f"{n}.bin" for n in range(30)], 1: ["late.bin"]}, [str(n) for n in range(16)], [f"0:/Garmin/Apps/{n}.bin" for n in range(16)])):
        fresh()
        ours = [clock, recorder] + [own(n) for n in mine]
        ours += [empty] * (len(ours) % 2)
        rows = [ours[n:n + 2] for n in range(0, len(ours), 2)]
        assert run(fw, build, drives)[1] == want[0]
        pages = [run(fw, tap, drives, 4, 2)[1] for _ in range(len(rows) + 1)]   # scrolling down stops at the end
        every = [None, None, want[1][:2]] + rows                                # row 0 and 1 are the first page
        for n, got in enumerate(pages):                                         # the button moves by two rows
            first = min(2 * n + 2, len(every) - 2)
            assert got == every[first] + every[first + 1], got
        assert pages[-1] == pages[-2]
        shown = pages[-1]
        for i, (name, *_) in enumerate(shown):
            started.clear()
            if name == recorder[0]:
                assert run(fw, tap, drives, i)[0] == [(go, 0x1008C899)]
            elif name in mine:
                assert run(fw, tap, drives, i)[0] == [opened, read, close, 0x1023278C, 0x10232AE0, program, draw]
                assert started == [paths[mine.index(name)]]
                assert run(fw, tap, drives, i, size=0)[0] == [opened, read, close, draw] and run(fw, tap, drives, i, missing=4)[0] == [opened]
            elif name == 0xFFFF:
                assert run(fw, tap, drives, i)[0] == []
        for _ in range(len(rows) + 1):
            top = run(fw, tap, drives, 4, 1)[1]
        assert top == want[0]                                               # and back up: no trace of our entries
    for i in range(4):
        fresh(), run(stock, build, {})
        a = run(stock, tap, {}, i)[0]
        fresh(), run(fw, build, good)
        assert run(fw, tap, good, i)[0] == a and len(a) == 1


def check_first(stock, fw):
    """First GPS message after a start: what goes to the clock, and is the flag set that the startup waits for?"""
    since = lambda text: int((datetime.fromisoformat(text) - datetime(1989, 12, 31)).total_seconds())

    def after(image, fix, week, second, clock="2026-12-25 16:00:00"):      # GPS week modulo 1024, second of the week
        lo, hi = struct.unpack("<2I", struct.pack("<d", second))
        mem = {0x1092FEBA: fix, 0x1092FEBB: 0, 0x109300F2: 0}
        got = []
        def seen(uc, addr, r):
            if addr == GET_CLOCK and clock:
                uc.mem_write(r[0], struct.pack("<I", since(clock)))
            elif addr == SET_CLOCK:
                got.append(str(datetime(1989, 12, 31) + timedelta(seconds=r[0])))
        _, uc = emulate(image, GPS_FIRST, GPS_FIRST + 4, regs=(lo, hi, week, 0), bytes_at=mem, seen=seen,
                        stubs={SET_CLOCK: 1, GET_CLOCK: int(bool(clock))})
        assert uc.mem_read(0x109300F2, 1)[0] == 1
        return got
    lost, right = (397, 0), (402, 5 * 86400 + 61200)       # what our module said without a fix; Friday 17:00
    for fix in range(6):
        assert after(stock, fix, *lost) == ["2007-04-01 00:00:00"]
        assert after(fw, fix, *lost) == (["2026-11-15 00:00:00"] if fix >= 3 else [])
        assert after(fw, fix, *right) == after(fw, fix, *right, clock=None) == ["2026-12-25 17:00:00"]
        for clock in ("2026-12-25 17:00:00", "2026-12-25 17:10:32"):       # without a fix never back
            assert after(fw, fix, *right, clock) == (["2026-12-25 17:00:00"] if fix >= 3 else [])


def startup_ms(fw, start_state, maps=4, tasks=1):
    """Run the startup page's timer handler every 50 ms until its steps are over: ms needed, or the step it stays in."""
    page, ptr, step = 0x11E04000, 0x11E05000, 0
    began = 0

    def seen(u, addr, regs):
        if addr == 0x101148FE:                      # copies the map state: 4 = loaded
            u.mem_write(regs[0], bytes([maps]))

    for now in range(50, 10001, 50):
        mem = {page + 0x419: step}
        for a, w in {0x1082BF30: ptr, ptr + 0xC: page, page + 0x41C: began}.items():
            mem.update({a + k: v for k, v in enumerate(struct.pack("<I", w))})
        stubs = {TICK: now, 0x100E820C: start_state, 0x101148FE: 0, 0x1015FECA: tasks, 0x100935B0: 0, 0x1016E1CE: 0,
                 0x10179938: 0, 0x10239824: 0}
        _, uc = emulate(fw, 0x100936A8, 0x1009385C, r4=page, stubs=stubs, bytes_at=mem, seen=seen)
        step = uc.mem_read(page + 0x419, 1)[0]
        began = struct.unpack("<I", uc.mem_read(page + 0x41C, 4))[0]
        if step > 4:
            return now
    return f"step {step}"


def check_fast(stock, fw):
    times = [(startup_ms(stock, s), startup_ms(fw, s)) for s in (0, 2)]
    assert all(new <= 250 and old - new >= 2900 for old, new in times), times
    for img in (stock, fw):                         # both still wait for the maps and the tasks
        assert startup_ms(img, 0, maps=3) == startup_ms(img, 0, tasks=0) == "step 3"
    return times


def check_clock(fw):
    """What the first GPS fix writes to the clock chip."""
    def after(image, date):
        t = int((date - datetime(1989, 12, 31)).total_seconds())
        (_, r), = emulate(image, 0x100D5A40, 0x100D5A44, regs=(t,), stubs={SET_CLOCK: 1}, bytes_at={0x1092FEBA: 3, 0x1092FEBB: 0})[0]
        return datetime(1989, 12, 31) + timedelta(seconds=r[0])
    weeks = timedelta(weeks=1024)
    for date in (datetime(2019, 4, 7), datetime(2026, 12, 25, 17, 6, 14), datetime(2038, 11, 20)):
        assert after(image("marker"), date - weeks) == date - weeks and after(fw, date - weeks) == date
    assert after(fw, datetime(2026, 12, 25)) == datetime(2026, 12, 25)      # a right date stays


def check_touch(fw):
    """From the packet to the event the touch panel would send, through the firmware's own code."""
    pkt, data, page = 0x11E04000, 0x11E05000, 0x11E06000
    def send(packet, handler=0x1008E047, mode=0):
        mem = {}
        for a, b in ((pkt, struct.pack("<III", 0xF9, len(packet), data)), (data, packet + b"\xee" * 4),
                     (0x1082BF30, struct.pack("<I", page)), (page + 8, struct.pack("<I", handler)), (0x10D3FB16, bytes([mode]))):
            mem.update({a + i: v for i, v in enumerate(b)})
        got = []
        def seen(uc, addr, r):
            if addr == QUEUE:
                got.append(("event", bytes(uc.mem_read(r[0], 16))))
            elif addr == SEND:
                got.append(("answer", r[0], r[1], bytes(uc.mem_read(r[3], r[2]))))
            elif addr == PRODUCT:
                got.append(("product", r[0], r[1]))
        emulate(fw, 0x100EFCA6, 0x100EFCAE, regs=(0, 0, 0, 0, pkt, pkt + 12), r4=pkt, bytes_at=mem, seen=seen,
                stubs={QUEUE: 0, SEND: 0, PRODUCT: 0, 0x100F040E: 0, 0x100F0344: 0})
        return got
    T = lambda state, x, y: b"TOUC" + struct.pack("<3H", state, x, y)
    for state, x, y in ((0, 0, 0), (1, 300, 7), (2, 319, 239), (3, 5, 200), (4, 256, 128)):
        for mode in (0, 3):                              # diagnostics also reports the touch to the PC
            event, answer = send(T(state, x, y), mode=mode)
            assert struct.unpack("<IHBHHx2H", event[1]) == (0, 0x3A, state, x, y, 0, 0), event
            assert answer == ("answer", pkt + 12, 0xF9, b"\1")
    no = [("answer", pkt + 12, 0xF9, b"\0")]
    assert send(T(0, 320, 0)) == send(T(0, 0, 240)) == send(T(5, 0, 0)) == send(T(0, 9, 9), handler=0x100A30DB) == no
    for other in (b"", b"TOUC", T(0, 1, 1) + b"x", b"TOUX" + bytes(6)):
        assert send(other) == [("product", pkt + 12, 0xFF)]


def startup_calls(fw):
    """The bl instructions in the main task's normal start path: (address, target)."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    code = Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(bytes(fw[0x11F8F0:0x11F9D2]), 0x1015F8F0)
    calls = [(i.address, int(i.op_str[1:], 16)) for i in code if i.mnemonic == "bl"]
    return [c for c in calls if c[0] != 0x1015F954]      # this one is conditional


def c_mods(fw):
    syms, code, table = compile_c()
    calls = startup_calls(fw)
    assert len(calls) == CALLS and table[:4 * CALLS] == bytes(4 * CALLS)
    table = struct.pack(f"<{CALLS}I", *(target | 1 for _, target in calls)) + table[4 * CALLS:]
    add_code(fw, code)
    fw[C_TABLE[0] - BASE:C_TABLE[0] - BASE + len(table)] = table
    for n, (site, target) in enumerate(calls):
        patch(fw, site - BASE, bl(site, target), bl(site, syms["boot_step" if n else "boot_first"]))
    patch(fw, 0x5386C, bl(0x1009386C, DRAW), bl(0x1009386C, syms["boot_draw"]))
    settings_row(fw, syms)
    # startup text box: top left instead of bottom centre, whole screen high
    patch(fw, 0x36A5D0, struct.pack("<I6H", 0x10101DBD, 0x13A, 0, 0x49, 0x400, 0, 0) + struct.pack("<2H", 3, 0xA7),
          struct.pack("<I6H", 0x10001DBD, 0x13A, 0, 0xEE, 0, 0, 0) + struct.pack("<2H", 3, 2))
    return syms


def build(ms):
    fw = bytearray(image("marker"))
    old, = struct.unpack_from("<I", fw, TIMEOUT_OFF)
    assert old == STOCK_MS, f"unexpected word {old:#x} at {TIMEOUT_OFF:#x}"
    struct.pack_into("<I", fw, TIMEOUT_OFF, ms)
    live_link(fw)
    c_mods(fw)
    # Last byte is a checksum: the stock image sums to 0 mod 256.
    fw[-1] = (fw[-1] - sum(fw)) & 0xFF
    assert sum(fw) & 0xFF == 0
    return bytes(fw)


def load(uc, fw):
    """Memory as the firmware's own MMU setup (0x100e2adc) maps it: image read-only, RAM full of garbage."""
    from unicorn import UC_PROT_ALL, UC_PROT_EXEC, UC_PROT_READ
    uc.mem_map(BASE, 0x6E0000, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(BASE, bytes(fw))
    uc.mem_map(BASE + 0x6E0000, 0x2000000 - 0x6E0000, UC_PROT_ALL)
    uc.mem_write(LOG, b"\xa5" * 0x1000)


def advances(fw, elapsed):
    """Run the real tick handler with `elapsed` ms on the clock."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                                   UC_ARM_REG_SP)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    load(uc, fw)
    page, data, stop = 0x11E00000, 0x11E01000, 0x11E03000
    w = lambda a, v: uc.mem_write(a, struct.pack("<I", v))
    w(0x1082BF30, page)                      # current page
    w(page + 0x0C, data)
    w(data + 0x44, 5000)                     # t0
    w(0x11D5E508, 5000 + elapsed)            # ms tick
    hit = []
    stubs = {0x10076F8E: 1,                  # page is on top
             0x10077EB2: 0,                  # always 0 in this build
             0x10076D50: 0}                  # page change

    def hook(u, addr, size, _):
        if addr in stubs:
            if addr == 0x10076D50:
                hit.append(addr)
            u.reg_write(UC_ARM_REG_R0, stubs[addr])
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_SP, 0x11E02F00)
    uc.reg_write(UC_ARM_REG_LR, stop | 1)
    uc.emu_start(0x100A738E | 1, stop, count=1000)
    return bool(hit)


def usb_calls(fw, start, stop, state=10, mode=0, event=b"\0" * 4, packet=b""):
    """Which USB functions run from `start`. state: cable (10 = PC), mode: system mode (3 = diagnostics)."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4,
                                   UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    load(uc, fw)
    uc.mem_write(0x10933428, bytes([state]))
    uc.mem_write(0x10D3FB16, bytes([mode]))
    uc.mem_write(0x10872049, b"\1")                   # start pages are done
    uc.mem_write(0x1082BFC8, event)                   # event record +8
    pkt, data, sp = 0x11E04000, 0x11E05000, 0x11E02F00
    uc.mem_write(pkt, struct.pack("<III", 0xF9, len(packet), data))
    uc.mem_write(data, packet + b"\0")
    names = {START_LINK: "live", BEFORE_RESTART: "prepare", RESTART_STORAGE: "storage",
             0x10076720: "event", 0x100F2758: "product"}
    calls = []

    def hook(u, addr, size, _):
        if addr in names:
            calls.append(names[addr])
            if addr == 0x10076720:
                page, eid, _, mark = struct.unpack("<IHH4s", u.mem_read(u.reg_read(UC_ARM_REG_R0), 12))
                calls[-1] = (page, eid, mark)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR) | 1)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, 0x11E03001)
    uc.reg_write(UC_ARM_REG_R4, pkt)
    uc.reg_write(UC_ARM_REG_R5, pkt + 12)
    uc.reg_write(UC_ARM_REG_R7, 0x55)
    uc.emu_start(start | 1, stop, count=1000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop, "emulation did not reach the end"
    assert (uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_R4), uc.reg_read(UC_ARM_REG_R7)) == (sp, pkt, 0x55)
    return calls


def check_rows(fw):
    # Settings: 7 or 8 stock rows plus Service; row 7 asks for mode 3, the others open their page
    for flag, rows in ((0, 8), (8, 9)):
        got, uc = emulate(fw, 0x10098578, 0x1009857C, regs=(0x11E04000, 0x11E04004), stubs={0x100D016C: flag})
        assert uc.reg_read(66) == rows, (uc.reg_read(66), rows)              # r0
        lab, pages = struct.unpack("<2I", uc.mem_read(0x11E04000, 8))
        stock = image("marker")
        L, P = struct.unpack("<9H", uc.mem_read(lab, 18)), struct.unpack("<9I", uc.mem_read(pages, 36))
        assert L[:7] + L[8:] == struct.unpack_from("<8H", stock, 0x370BAC) and L[7] == 1879
        assert P[:7] + P[8:] == struct.unpack_from("<8I", stock, 0x370BBC) and P[7] == 0
    for page, want in ((0, (0x1015EB8A, 3)), (0x1009E65B, (0x10076D50, 0))):
        (addr, r), = emulate(fw, 0x10098364, 0x10098368, regs=(0, page, 0), stubs={0x1015EB8A: 0, 0x10076D50: 0})[0]
        assert (addr, r[0]) == want and (addr != 0x10076D50 or r[1:3] == (page, 0))

def check_c(fw):
    syms, *_ = compile_c()
    calls = startup_calls(image("marker"))
    start_regs = (1, 2, 3, 4, SCRATCH, 1, 0, SCRATCH + 16)      # r4 and r7 point to variables there
    # the whole start path: every original function runs once, in order, with its own arguments
    seen, uc = emulate(fw, calls[0][0], 0x1015F9D2, r4=SCRATCH, regs=start_regs,
                      stubs={TICK: 7, 0x100D42D4: 0, **{t: 0 for _, t in calls}})
    old, _ = emulate(image("marker"), calls[0][0], 0x1015F9D2, r4=SCRATCH, regs=start_regs,
                     stubs={0x100D42D4: 0, **{t: 0 for _, t in calls}})
    ran = [c for c in seen if c[0] != TICK]
    assert [a for a, _ in ran] == [a for a, _ in old] == [t for _, t in calls]
    assert [r for _, r in ran] == [r for _, r in old], "arguments changed"
    log = struct.unpack(f"<{CALLS + 3}I", uc.mem_read(LOG, 4 * (CALLS + 3)))
    assert log == (0x4C4F4721, CALLS) + (7,) * CALLS + (0xA5A5A5A5,), "log contents or overrun"
    # the text, with made-up times: 6 ms per call, call 3 takes 900 ms, call 20 is running
    def show(n):
        page, ptr = 0x11E04000, 0x11E05000
        mem, ms = {page + 0x419: 3, page + 0x10: 3, 0x10B68E0C: 3, 0x10B68E14: 45, 0x10D41E68: 8}, 1000
        mem.update({0x10D41E65 + 4 * t: t != 9 for t in range(10)})      # task 1 busy, task 9 not started
        words = {0x1082BF30: ptr, ptr + 0xC: page, LOG: 0x4C4F4721, LOG + 4: n}
        for i in range(n):
            words[LOG + 8 + 4 * i] = ms
            ms += 900 if i == 3 else 6
        for a, w in words.items():
            mem.update({a + k: v for k, v in enumerate(struct.pack("<I", w))})
        done, uc = emulate(fw, 0x1009386C, 0x10093870, r4=page, regs=(17, 34, 51, 68), stubs={TICK: 5000, DRAW: 0}, bytes_at=mem)
        assert done[-1] == (DRAW, (17, 34, 51, 68)) and uc.mem_read(page + 0x10, 1)[0] == 0
        return bytes(uc.mem_read(page + 0x18, 1000)).decode("utf-16le").split("\0")[0]
    text = show(20)
    assert text.split("\n")[0] == "  5000  step 3  maps 3/45  wait 202", text
    assert [l.split()[1:] for l in text.split("\n")[1:]] == [["900", f"{calls[3][1]:X}"], ["2992", f"{calls[19][1]:X}"]], text
    assert show(CALLS).endswith(f"all {CALLS} done") and show(0).count("\n") == show(999).count("\n") == 0
    return "startup log, for example:\n" + text


def emulate(fw, start, stop, r4=0, regs=(), bytes_at={}, stubs={}, seen=lambda *_: None):
    """Run start..stop. stubs: address -> return value; gives [(address, r0-r3)] and the memory."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    load(uc, fw)
    for a, v in bytes_at.items():
        uc.mem_write(a, bytes([v]))
    calls = []

    def hook(u, addr, size, _):
        if addr in stubs:
            calls.append((addr, tuple(u.reg_read(UC_ARM_REG_R0 + n) for n in range(4))))
            seen(u, *calls[-1])
            u.reg_write(UC_ARM_REG_R0, stubs[addr])
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    sp = 0x11E02F00
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_R4, r4)
    for n, v in enumerate(regs):
        uc.reg_write(UC_ARM_REG_R0 + n, v)
    uc.emu_start(start | 1, stop, count=200000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop, f"stopped at {uc.reg_read(UC_ARM_REG_PC):#x}"
    assert (uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_R4)) == (sp, r4)
    return calls, uc


if __name__ == "__main__":
    apps = sys.argv[1:2] == ["apps"]
    display = apps or sys.argv[1:2] == ["display"]
    clock = display or sys.argv[1:2] == ["clock"]
    fast = clock or sys.argv[1:2] == ["fast"]
    touch = fast or sys.argv[1:2] == ["touch"]
    row = touch or sys.argv[1:2] == ["row"]
    ms = int(sys.argv[1]) if len(sys.argv) > 1 and not row else 1500
    assert 500 <= ms <= STOCK_MS, "delay_ms must be 500..10000"
    name = "apps" if apps else "display" if display else "clock" if clock else "fast" if fast else "touch" if touch else "row" if row else "log"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / f"pulls/firmware_{name}.bin"
    stock = image("marker")
    if row:
        fw, size = build_apps() if apps else build_display() if display else build_clock() if clock else build_fast() if fast else build_touch() if touch else build_row()
        base = image("verbose")
        changed = {i for i in range(len(fw)) if fw[i] != base[i]}
        code = C_CODE[0] - BASE
        assert len(fw) == len(base) and sum(fw) & 0xFF == 0
        assert changed <= {*range(code, code + size), *range(0x58364, 0x58368), *range(0x58578, 0x5857C), len(fw) - 1,
                            *(range(NEW_CODE + 0x2A - BASE, NEW_CODE + 0x2E - BASE) if touch else ()),
                            *(range(0x95A40, 0x95A44) if touch else ()),
                            *(range(STEP_TABLE - BASE, STEP_TABLE - BASE + 20) if fast else ()),
                            *(range(C_TABLE[0] - BASE, C_TABLE[1] - BASE) if display else ()),
                            *(i for at in (MENU_SHOW, *PANEL_TOUCH) for i in range(at - BASE, at - BASE + 4) if display),
                            *((*range(UI_LOOP - BASE, UI_LOOP - BASE + 4), *range(FILL_CODE[0] - BASE, FILL_CODE[1] - BASE),
                           *range(TOOLS_CODE[0] - BASE, TOOLS_CODE[1] - BASE),
                           WEEK - BASE + 1,
                           *(i for c in FILL_CALLS + TOOLS_CALLS for i in range(c[0] - BASE, c[0] - BASE + 4))) if apps else ())}
        print(f"row build: {size} B of new code, {len(changed)} bytes differ from the patch verbose")
    else:
        fw = build(ms)
    assert not advances(stock, STOCK_MS) and advances(stock, STOCK_MS + 1)
    assert not advances(fw, ms) and advances(fw, ms + 1)
    plug, packet = (0x100568DE, 0x100567C2), (0x100EFCA6, 0x100EFCAE)
    assert usb_calls(stock, *plug) == ["prepare", "storage"] and usb_calls(fw, *plug) == ["live"]
    for img in (stock, fw):                         # charger, diagnostics, normal 0xf9: unchanged
        assert usb_calls(img, *plug, state=9) == usb_calls(img, *plug, mode=3) == ["live"]
        assert usb_calls(img, *packet) == usb_calls(img, *packet, packet=b"STOX") == ["product"]
        assert usb_calls(img, *packet, packet=b"STOR!") == ["product"]
    assert usb_calls(fw, *packet, packet=MARKER) == [(0, 0x130, MARKER)]
    for where in ({}, {"mode": 3}):
        assert usb_calls(fw, *plug, event=MARKER, **where) == ["prepare", "storage", "live"]  # stubs return, the real restart does not
    def eject(image, cable):
        calls, _ = emulate(image, 0x100ED1CC, 0x100ED1E8, stubs={CABLE_IN: cable, SET_MODE: 0, RESTART: 0})
        return [(a, r[0]) for a, r in calls[1:]]
    assert eject(stock, 1) == [(SET_MODE, 3)] and eject(fw, 1) == [(RESTART, 0)]
    assert eject(stock, 0) == eject(fw, 0) == [(RESTART, 10)]
    check_rows(fw)
    if touch:
        check_touch(fw)
        check_clock(fw)
        print("touches from the PC reach the event queue, refused on the calibration page;\na GPS fix sets the right year")
    if apps:
        check_apps(fw)
        check_tools(stock, fw)
        check_week(stock, fw)
        print("the Tools menu has a drive recorder and the programs in Garmin/Apps on both drives, the satellite page stays")
        print("programs from the PC run once in the page task")
        check_fill(stock, fw)
        print("the faster fill leaves the same pixels as the stock one")
    if display:
        check_display(fw)
        print("the PC can draw and gets the touches, the menus come back when it stops")
    if clock:
        check_first(stock, fw)
        print("without a fix the first GPS message sets the clock forward only")
    if fast:
        for old, new in check_fast(stock, fw):
            print(f"startup page with the maps already loaded: {old} -> {new} ms")
    if not row:
        print(check_c(fw))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(fw)
    write_patch(name, TITLES[name], fw)
    diff = [(hex(i), stock[i], fw[i]) for i in range(len(fw)) if stock[i] != fw[i]]
    print(f"emulation OK: warning {STOCK_MS} -> {ms} ms, plug-in gives the live link, storage by PC command,\neject returns to the menu")
    print(f"wrote {out} ({len(fw)} B), {len(diff)} bytes changed, {diff[0][0]} to {diff[-1][0]}")
