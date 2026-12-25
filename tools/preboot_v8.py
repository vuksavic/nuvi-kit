#!/usr/bin/env python3
"""preboot_v8.py: write a flash region in flashing mode. For this nuvi that is always region 14.
RgnStart(0x4B, u16 region) -> RgnData(0x24, u32 off + bytes) xN -> RgnCmplt(0x2D, u16 region)
Status replies: 0x4A (u16 status), 0x3A9 (progress).
Usage: preboot_v8.py <region> <binfile> [chunk]      (nuvitool.py --flash adds image checks)

flash() returns 0 done, 1 no device, 3 write not accepted, 4 not a 0660 in flashing mode,
5 USB error before the write, 6 USB error during the write (region incomplete: run it again).
"""
import struct, time, sys
from pathlib import Path

HWID = 660
BULK_IN, INT_IN, BULK_OUT = 0x81, 0x82, 0x03

def usb_pkt(pid, data=b"", typ=0x14):
    return bytes([typ,0,0,0]) + struct.pack("<H",pid) + b"\x00\x00" + struct.pack("<I",len(data)) + data

def parse(buf):
    out = []
    while len(buf) >= 12:
        typ = buf[0]; pid = struct.unpack_from("<H", buf, 4)[0]
        size = struct.unpack_from("<I", buf, 8)[0]
        if len(buf) < 12+size: break
        out.append((typ, pid, buf[12:12+size]))
        buf = buf[12+size:]
    return out

def flash(binfile, region=14, chunk_size=512, wait=120, started=lambda: None):
    """started() is called right before the first command that changes the device."""
    import usb.core, usb.util
    print("ARMED v8 (region %d, %s, chunk %d)" % (region, binfile, chunk_size), flush=True)
    dev = None; t0 = time.time()
    while time.time()-t0 < wait:
        dev = usb.core.find(idVendor=0x091e, idProduct=0x0003)
        if dev is not None: break
        time.sleep(0.05)
    if dev is None: print("no preboot"); return 1
    print("FOUND", flush=True)
    writing = False
    try:
        cfg = dev.get_active_configuration()
        try:
            if dev.is_kernel_driver_active(0): dev.detach_kernel_driver(0)
        except Exception: pass
        usb.util.claim_interface(dev, 0)

        def rx(tmo=100):
            data = b""
            try: data += bytes(dev.read(INT_IN, 64, tmo))
            except usb.core.USBError: pass
            try: data += bytes(dev.read(BULK_IN, 1024, 20))
            except usb.core.USBError: pass
            return data

        def drain_and_report():
            b = b""
            for _ in range(3):
                b += rx(80)
            msgs = parse(b)
            for p in msgs:
                if p[1] == 0x0002: continue
                if p[1] == 0x004A:
                    print("  STATUS 0x%04x: %s" % (p[1], p[2].hex(" ")), flush=True)
                elif p[1] == 0x03A9:
                    print("  PROGRESS: %s" % p[2].hex(" "), flush=True)
            return msgs

        # handshake
        for _ in range(3): dev.write(BULK_OUT, usb_pkt(0x0005, b"", 0), 500)
        drain_and_report()
        dev.write(BULK_OUT, usb_pkt(0x00FE, b"", 0x14), 500)
        # The running firmware has the same USB id. Only flashing mode calls itself "nuvi 2xx".
        product = None
        for _ in range(10):
            product = next((p[2] for p in drain_and_report() if p[1] == 0x00FF), None)
            if product is not None: break
        if product is None or b"2xx" not in product or struct.unpack_from("<H", product)[0] != HWID:
            print("ABORT: not in flashing mode (product %s) - nothing sent" % product, flush=True)
            return 4

        # flash
        data = Path(binfile).read_bytes()
        print("flash %d bytes to region %d" % (len(data), region), flush=True)
        started()
        writing = True
        dev.write(BULK_OUT, usb_pkt(0x004B, struct.pack("<H", region)), 500)
        # Send no data unless the device accepted RgnStart (status 00 00, as in every good run).
        status = None
        for _ in range(20):
            status = next((p[2] for p in drain_and_report() if p[1] == 0x004A), None)
            if status is not None: break
        if status != b"\x00\x00":
            print("ABORT: RgnStart not accepted (status %s) - no data sent" % (status.hex(" ") if status is not None else "none"), flush=True)
            return 3
        off = 0
        t_start = time.time()
        n = 0
        while off < len(data):
            chunk = data[off:off+chunk_size]
            dev.write(BULK_OUT, usb_pkt(0x0024, struct.pack("<I", off) + chunk), 1000)
            off += len(chunk)
            n += 1
            if n % 200 == 0:
                drain_and_report()
                el = time.time()-t_start
                print("  %d/%d (%.0f%%) %.1f kB/s" % (off, len(data), 100.0*off/len(data), off/1024/el if el else 0), flush=True)
        drain_and_report()
        dev.write(BULK_OUT, usb_pkt(0x002D, struct.pack("<H", region)), 500)
        print("RgnCmplt sent — watching...", flush=True)
        for _ in range(10):
            msgs = drain_and_report()
            if any(p[1] == 0x004A for p in msgs):
                break
            time.sleep(0.5)
        print("elapsed %.1f s" % (time.time()-t_start), flush=True)
    except usb.core.USBError as e:
        usb.util.dispose_resources(dev)
        print("USB ERROR %s the write: %s" % ("during" if writing else "before", e), flush=True)
        return 6 if writing else 5
    print("all data sent", flush=True)
    try:
        dev.write(BULK_OUT, usb_pkt(0x00FE, b"", 0x14), 500)
        drain_and_report()
        print("session alive after Cmplt", flush=True)
    except usb.core.USBError as e:
        print("device left after Cmplt (may be rebooting): %s" % e, flush=True)
    usb.util.dispose_resources(dev)
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(flash(sys.argv[2], int(sys.argv[1]), int(sys.argv[3]) if len(sys.argv) > 3 else 512))
