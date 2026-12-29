#!/usr/bin/env python3
"""packets.py: which USB packets and commands does the firmware understand?

  packets.py scan [FROM TO]    run every number (default 0 to 0x1fff) through the firmware's own
                               dispatchers in an emulator and print what each one reaches
  packets.py test              the known numbers are found

Nothing is sent to a nuvi, because some packets erase memory. Calls into the rest of the firmware are
recorded and skipped, once returning 0 and once returning 1. A branch that needs another value stays
hidden, and so do numbers that only set a flag (command 0x31 for example).
Meanings: https://github.com/vuksavic/nuvi-kit/wiki/USB-packets. Needs unicorn and stock/firmware.bin.
"""
import struct, sys
from multiprocessing import Pool

import build_mod

# dispatcher -> address. They and the group handlers they call run for real.
DISPATCH = {"packet": 0x100EFAEE, "command": 0x100EFEFA, "event": 0x1015DB28}
GROUPS = {0x100F0744, 0x100F2004, 0x100F0CDC, 0x100F12C4, 0x100F1258, 0x100F157A, 0x1005423A, 0x100F0502,
          0x100F1AEA, 0x100F0BC4, 0x100F12AC, 0x100F10D4, 0x100F132C, 0x100D66FC, 0x100F195A, 0x100F1902,
          0x10160524, 0x1015FFF2, 0x1015D2F8}
SEND, EVENTS = 0x100EFAAE, (0x1015DB28, 0x1015E4B6)
UNKNOWN = 0x1EEE                                  # a number nobody handles, for comparison


def run(job):
    kind, numbers, result = job
    from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(build_mod.BASE, 0x2000000)
    uc.mem_write(build_mod.BASE, build_mod.image("stock"))
    uc.mem_map(0xFFF00000, 0x100000)
    packet, data, sp, stop = 0x11E04000, 0x11E05000, 0x11E02F00, 0x11E03000
    calls, last = [], [0]

    def hook(u, at, size, _):
        before, last[0] = last[0], at
        back = u.reg_read(UC_ARM_REG_LR) & ~1
        if before and back == before + 4 and not before <= at < before + 6:         # arrived by a call
            inside = at in GROUPS or at in DISPATCH.values() and at != DISPATCH["event"]
            if inside:
                return
            r0, r1, r2 = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            calls.append(f"answer {r1:#x} ({r2} bytes)" if at == SEND else f"event {r0:#x}" if at in EVENTS else f"{at:#x}")
            u.reg_write(UC_ARM_REG_R0, result)
            u.reg_write(UC_ARM_REG_PC, back | 1)
            last[0] = 0
    uc.hook_add(UC_HOOK_CODE, hook)
    out = {}
    for n in numbers:
        calls.clear()
        last[0] = 0
        uc.mem_write(packet, struct.pack("<III", n if kind == "packet" else 0x0A, 64, data) + bytes(16))
        uc.mem_write(data, bytes(64))
        uc.mem_write(sp - 0x400, bytes(0x500))
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, stop | 1)
        uc.reg_write(UC_ARM_REG_R0, packet if kind == "packet" else n)
        uc.reg_write(UC_ARM_REG_R1, packet)
        try:
            uc.emu_start(DISPATCH[kind] | 1, stop, count=4000)
        except UcError:
            calls.append("(stopped: needs real data)")
        out[n] = list(calls)
    return kind, out


def scan(lo=0, hi=0x2000):
    build_mod.stock_file()                       # stops here if it is missing, a worker would be restarted forever
    jobs = [(kind, [*range(i, min(i + 0x100, hi)), UNKNOWN], result)
            for kind in DISPATCH for result in (0, 1) for i in range(lo, hi, 0x100)]
    found = {kind: {} for kind in DISPATCH}
    with Pool() as pool:
        for kind, out in pool.imap(run, jobs):
            for n, calls in out.items():
                if n != UNKNOWN and calls != out[UNKNOWN]:
                    new = [c for c in calls if c not in out[UNKNOWN]]
                    found[kind].setdefault(n, []).extend(c for c in dict.fromkeys(new) if c not in found[kind].get(n, []))
    return found


if __name__ == "__main__":
    cmd = sys.argv[1:2]
    if cmd == ["scan"] and len(sys.argv) in (2, 4):
        found = scan(*(int(x, 0) for x in sys.argv[2:]))
        for kind in ("packet", "command"):
            for n, calls in sorted(found[kind].items()):
                dead = calls and all(c.startswith("event") and int(c.split()[1], 16) not in found["event"] for c in calls)
                print(f"{kind} {n:#x}: " + ("nothing on this model, " if dead else "") + ", ".join(calls[:12]))
    elif cmd == ["test"]:
        found = scan(0, 0x500)
        assert "answer 0xe (8 bytes)" in found["command"][5] and "0x100a317e" in found["command"][0x68]
        assert "0x100754e2" in found["packet"][0x6F] and 0x0D not in found["packet"]
        assert (len(found["packet"]), len(found["command"])) == (97, 67), [len(x) for x in found.values()]
        print("ok")
    else:
        sys.exit(__doc__)
