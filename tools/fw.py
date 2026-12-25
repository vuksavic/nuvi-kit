#!/usr/bin/env python3
"""fw.py: address/string/xref/disassembly helper for the 0660 v5.10 fw_all image.

  fw.py dis  <file_off> <end_off>   annotated Thumb disassembly
  fw.py str  <regex>                UI string names -> index, literal-pool users
  fw.py ref  <file_off>             literal-pool words that point at an offset
  fw.py test                        self-check

Load base is 0x10040000: file offset = address - 0x10040000.
Reads stock/firmware.bin, which nuvitool.py --import makes from your own nuvi's files.
"""
import re, struct, sys
from collections import defaultdict
from pathlib import Path

BASE = 0x10040000
STR_TABLE, STR_COUNT = 0x49BC7C, 2041    # count is a literal in the loop at 0x12e462
ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / "stock/firmware.bin"
if not STOCK.exists():
    sys.exit("stock/firmware.bin is missing. Get it from your own nuvi: see nuvitool.py --import")
b = STOCK.read_bytes()
W = struct.unpack("<%dI" % (len(b) // 4), b)
XREF = defaultdict(list)
for _i, _w in enumerate(W):
    XREF[_w].append(_i * 4)


def u16(o, m=120):
    s = ""
    while o + 1 < len(b) and len(s) < m and (c := b[o] | b[o + 1] << 8):
        s += chr(c) if 32 <= c < 0x3000 else "\\x%x" % c
        o += 2
    return s


NAMES = [u16(W[STR_TABLE // 4 + i] - BASE) for i in range(STR_COUNT)]


def refs(off):
    return XREF.get(off + BASE, [])


def note(v):
    s = " str:" + NAMES[v] if 255 < v < STR_COUNT else ""
    o = v - BASE
    if 0 <= o < len(b):
        a = b[o:o + 40].split(b"\0")[0]
        if len(a) > 4 and all(32 <= c < 127 for c in a):
            s += " asc:" + a.decode()
    return s


def dis(a, e):
    import capstone
    cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    cs.skipdata = True
    for i in cs.disasm(b[a:e], BASE + a):
        t = ""
        m = re.search(r"\[pc, #(\w+)\]", i.op_str)
        if i.mnemonic == "ldr" and m:
            v = W[(((i.address + 4) & ~3) + int(m[1], 0) - BASE) // 4]
            t = f"  ; ={v:#x}{note(v)}"
        print(f"{i.address - BASE:06x} {i.mnemonic:6} {i.op_str}{t}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "dis":
        dis(int(sys.argv[2], 16), int(sys.argv[3], 16))
    elif cmd == "str":
        for i, s in enumerate(NAMES):
            if re.search(sys.argv[2], s, re.I):
                print(i, s, [hex(r) for r in XREF.get(i, [])] if i > 255 else "")
    elif cmd == "ref":
        print([hex(r) for r in refs(int(sys.argv[2], 16))])
    elif cmd == "test":
        assert all(s.startswith("TXT_") for s in NAMES)
        assert NAMES[915] == "TXT_Warning_body_STR_M" and 0x675FC in XREF[915]
        # Tools menu table: 7 x {id, string, icon, 0}
        t = [struct.unpack_from("<4H", b, 0x370B18 + 8 * i) for i in range(7)]
        assert [e[0] for e in t] == list(range(7))
        assert [NAMES[e[1]] for e in t][2:4] == ["TXT_Picture_Viewer_STR_M", "TXT_Calculator_STR_M"]
        print("ok")
    else:
        sys.exit(__doc__)
