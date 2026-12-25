#!/usr/bin/env python3
"""monitor.py: timestamped log of what the nuvi does on USB.

  monitor.py          passive: reads sysfs only, never opens the device.
                      Safe to run next to preboot_v8.py.
  monitor.py --hold   also opens the device in preboot (091e:0003), keeps the
                      session alive and decodes its packets. Sends only
                      Start_Session and Product_Rqst, never region commands.
                      Do NOT combine with a flasher: only one can own the device.
  monitor.py test     self-check, no device needed

Appends to pulls/logs/monitor.log. Stop with Ctrl-C.
It cannot see anything while the nuvi is off USB (e.g. a LOADER screen with
no cable, or one where the loader does not enumerate).
"""
import struct, sys, time
from pathlib import Path

SYS = Path("/sys/bus/usb/devices")
LOG = Path(__file__).resolve().parent.parent / "pulls/logs/monitor.log"
MODES = {"2294": "MASS STORAGE (normal boot)", "0003": "PREBOOT (flashable) or live link"}
PIDS = {0x02: "Data_Available", 0x06: "Session_Started", 0x4A: "RgnStatus",
        0xFD: "Protocol_Array", 0xFF: "Product_Data", 0x3A9: "RgnProgress"}


def log(msg):
    now = time.time()
    line = time.strftime("%F %T", time.localtime(now)) + f".{int(now * 1000) % 1000:03d}  {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


def scan(root=SYS):
    """{(sysfs name, devnum): product id} for every Garmin device present."""
    found = {}
    for d in root.iterdir():
        try:
            if (d / "idVendor").read_text().strip() == "091e":
                found[d.name, (d / "devnum").read_text().strip()] = (d / "idProduct").read_text().strip()
        except OSError:          # interface dirs, or unplugged mid-read
            pass
    return found


def pkt(pid, typ):
    return struct.pack("<B3xHxxI", typ, pid, 0)


def take(buf):
    """Pop complete packets off a bytearray -> [(pid, data)]; keeps a partial tail."""
    out = []
    while len(buf) >= 12:
        pid, size = struct.unpack_from("<HxxI", buf, 4)
        if len(buf) < 12 + size:
            break
        out.append((pid, bytes(buf[12:12 + size])))
        del buf[:12 + size]
    return out


def describe(pid, d):
    s = f"{PIDS.get(pid, 'pid')} (0x{pid:04x})"
    if pid == 0x06 and len(d) >= 4:
        return f"{s} unit id (hidden)"           # private, and people share logs
    if pid == 0xFF and len(d) >= 4:
        prod, ver = struct.unpack_from("<HH", d)
        text = " | ".join(t.decode("latin1") for t in d[4:].split(b"\0") if t)
        return f"{s} hwid {prod} version {ver / 100:.2f}: {text}"
    if pid == 0xFD:
        return f"{s} " + " ".join(f"{chr(d[i])}{d[i+1] | d[i+2] << 8:03d}" for i in range(0, len(d) - 2, 3))
    return f"{s} {d.hex(' ')}"


def hold():
    """Own the preboot session until the device goes away."""
    import usb.core, usb.util
    dev = usb.core.find(idVendor=0x091E, idProduct=0x0003)
    if dev is None:
        return
    try:
        try:
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
        except (NotImplementedError, usb.core.USBError):
            pass
        for i in range(30):                     # udev may still be setting permissions
            try:
                usb.util.claim_interface(dev, 0)
                break
            except usb.core.USBError as e:
                if e.errno != 13 or i == 29:
                    raise
                time.sleep(0.1)
        for _ in range(3):
            dev.write(0x03, pkt(0x05, 0x00), 500)
        bufs, last, ask = {0x82: bytearray(), 0x81: bytearray()}, {}, 0
        while True:
            if time.time() - ask >= 1:          # 1/s keeps the session open
                dev.write(0x03, pkt(0xFE, 0x14), 500)
                ask = time.time()
            for ep, tmo in ((0x82, 100), (0x81, 20)):
                try:
                    bufs[ep] += bytes(dev.read(ep, 1024 if ep == 0x81 else 64, tmo))
                except usb.core.USBTimeoutError:
                    continue
                for pid, d in take(bufs[ep]):
                    if pid != 0x02 and last.get(pid) != d:   # log changes only
                        last[pid] = d
                        log("  RX " + describe(pid, d))
    except usb.core.USBError as e:
        log(f"  session ended: {e}")
    finally:
        usb.util.dispose_resources(dev)


def watch(holding):
    log("monitor started" + (" (--hold)" if holding else " (passive)"))
    seen, gone_at = {}, None
    while True:
        now = scan()
        for k in seen.keys() - now.keys():
            mode, t = seen.pop(k)
            gone_at = time.time()
            log(f"- LEFT {mode} after {gone_at - t:.1f} s")
        for k in now.keys() - seen.keys():
            mode = f"091e:{now[k]} {MODES.get(now[k], 'UNKNOWN MODE')}"
            gap = f", {time.time() - gone_at:.1f} s after last disconnect" if gone_at else ""
            seen[k] = mode, time.time()
            log(f"+ {mode} on {k[0]}{gap}")
            if holding and now[k] == "0003":
                hold()
        time.sleep(0.1)


def test():
    import tempfile
    b = bytearray(struct.pack("<B3xHxxI", 0, 6, 4) + struct.pack("<I", 123456789))
    body = struct.pack("<HH", 660, 510) + "nüvi 2xx".encode("latin1") + b"\0"
    full = struct.pack("<B3xHxxI", 0x14, 0xFF, len(body)) + body
    b += full[:15]                               # split packet
    first = take(b)
    assert describe(*first[0]).endswith("unit id (hidden)") and len(first) == 1
    b += full[15:]
    assert "hwid 660 version 5.10: nüvi 2xx" in describe(*take(b)[0]) and not b
    assert describe(0xFD, b"P\0\0A\x8c\x01") .endswith("P000 A396")
    assert pkt(0xFE, 0x14) == bytes([0x14, 0, 0, 0, 0xFE, 0, 0, 0, 0, 0, 0, 0])
    with tempfile.TemporaryDirectory() as t:
        for name, vid in (("4-2", "091e"), ("1-1", "8087")):
            (Path(t) / name).mkdir()
            for f, v in (("idVendor", vid), ("idProduct", "0003"), ("devnum", "7")):
                (Path(t) / name / f).write_text(v + "\n")
        (Path(t) / "4-2:1.0").mkdir()
        assert scan(Path(t)) == {("4-2", "7"): "0003"}
    print("ok")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "test":
        test()
    elif arg in ("", "--hold"):
        try:
            watch(arg == "--hold")
        except KeyboardInterrupt:
            log("monitor stopped")
    else:
        sys.exit(__doc__)
