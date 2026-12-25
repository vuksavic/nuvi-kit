#!/usr/bin/env python3
"""live.py: talk to the running nuvi over USB while its menus stay usable.

  live.py info             product, versions, protocols
  live.py gps [SECONDS]    live position records, default 10 s
  live.py shot [FILE.png]  screenshot, default pulls/shots/<time>.png
  live.py splash [FILE.png]  the stored splash screen, default pulls/shots/splash_<time>.png
  live.py storage          restart the nuvi into storage mode (needs our firmware, build_mod.py)
  live.py report [FILE]    hardware, software parts, clock and GPS state, default pulls/report_<time>.txt
                           (without unit ID and position, so it can be shared)
  live.py health [SEC]     temperature and voltage about once a second, default 10 s, 0 = until Ctrl-C.
                           Saves pulls/health_<time>.csv and a picture of the service page, which
                           also shows battery state and charge current. Opens that page meanwhile.
  live.py tap X Y [SEC]    touch the screen, 0-319 and 0-239, held for SEC seconds (needs touch firmware)
  live.py clock [set]      compare the clock with this PC, set: copy the PC's time (both UTC)
  live.py bright PERCENT   backlight, 7 to 100 like the nuvi's own setting; the nuvi may set its own value again
  live.py sound [HZ] [SEC] play a tone, 20-20000 Hz, default 470 Hz for 2 s
  live.py menu on|off      open or leave the hidden diagnostics menu
  live.py calibrate        open the touch calibration; tapping the dots replaces the stored one
  live.py test             self-check, no device needed

Needs the live link: open the hidden diagnostics menu on battery (wiki/Hidden-features.md),
then plug the cable in. Exit returns to the normal menus and the link stays up.
The nuvi shows up as 091e:0003, the same USB id as
flashing mode, so this tool stops when the product data has no "nüvi 250".

Only storage, menu, health, calibrate, clock set, bright, sound and tap change anything: the clock, the mode,
the page shown, the backlight, or whatever the tap hits. Image commands 0x375 and 0x377 write to the nuvi and are never sent.
On Linux the garmin_gps driver also offers the link as /dev/ttyUSB0 (gpsd can use
it); the driver is detached while this runs and attached again afterwards.
"""
import math, struct, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from monitor import describe, pkt, scan, take

ROOT = Path(__file__).resolve().parent.parent
APP = 20                                  # application layer packet type
CMND, PRODUCT, PVT = 0x0A, 0xFE, 0x33
START_PVT, STOP_PVT = 49, 50
FIX = {0: "unusable", 1: "no fix", 2: "2D", 3: "3D", 4: "2D differential", 5: "3D differential"}


class Link:
    def __init__(self):
        import usb.core, usb.util
        self.usb = usb
        self.dev = usb.core.find(idVendor=0x091E, idProduct=0x0003)
        if self.dev is None:
            sys.exit("no live link: open diagnostics on battery, then plug the cable in")
        self.driver = self.dev.is_kernel_driver_active(0)
        if self.driver:
            self.dev.detach_kernel_driver(0)
        self.bufs = {0x81: bytearray(), 0x82: bytearray()}
        self.queue = []

    def __enter__(self):
        try:
            self.usb.util.claim_interface(self.dev, 0)
            for _ in range(3):
                self.dev.write(3, pkt(5, 0), 1000)
            self.product = describe(0xFF, self.ask(PRODUCT, b"", 0xFF))
            if "nüvi 250" not in self.product:
                sys.exit(f"not the running firmware (flashing mode?): {self.product}")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        self.usb.util.dispose_resources(self.dev)
        if self.driver:
            try:
                self.dev.attach_kernel_driver(0)
            except self.usb.core.USBError as e:
                print(f"garmin_gps driver not attached again: {e}", file=sys.stderr)

    def send(self, pid, data=b""):
        self.dev.write(3, struct.pack("<B3xHxxI", APP, pid, len(data)) + data, 1000)

    def read(self, ep, size, ms):
        try:
            d = bytes(self.dev.read(ep, size, ms))
        except self.usb.core.USBTimeoutError:
            d = b""
        self.bufs[ep] += d
        self.queue += [x for x in take(self.bufs[ep]) if x[0] != 2]
        return d

    def packets(self, seconds):
        """The nuvi announces data on 0x82 (Data_Available), then sends it on 0x81 up to an empty read."""
        end = time.time() + seconds
        while time.time() < end:
            if not self.queue:
                self.read(0x82, 64, 100)
                while self.read(0x81, 4096, 20):
                    pass
            while self.queue:                    # kept across calls, so ask() loses nothing
                yield self.queue.pop(0)

    def ask(self, pid, data, want, seconds=5):
        self.send(pid, data)
        return self.wait(want, seconds)

    def wait(self, want, seconds=5):
        for p, d in self.packets(seconds):
            if p == want:
                return d
        sys.exit(f"no answer {want:#x}")


def position(d):
    """D800 record -> text"""
    _alt, epe, _eph, _epv, fix, _tow, lat, lon, east, north, _up, _msl, _leap, _days = struct.unpack("<4fHd2d3ffhI", d)
    if fix < 2:
        return f"{FIX.get(fix, fix)}, last known {math.degrees(lat):.5f} {math.degrees(lon):.5f}"
    return (f"{FIX.get(fix, fix)}  {math.degrees(lat):.6f} {math.degrees(lon):.6f}"
            f"  +-{epe:.0f} m  {math.hypot(east, north) * 3.6:.1f} km/h")


AHEAD = 8                                 # 0.5 s per screen; 1 takes 1.3 s and so does 16


def shot(link, index=0, name=b"Screen Shot"):
    """Image 0 is the screen, image 1 the stored splash. Returns a Pillow image."""
    from PIL import Image
    which = struct.pack("<H", index)
    ask = link.ask
    got = ask(0x36B, which, 0x36C).split(b"\0")[0]
    if got != name:
        sys.exit(f"image {index} is {got}, not {name}, stopping")
    props = ask(0x36F, which, 0x370)
    h, w, stride = struct.unpack_from("<HHH", props, 4)
    if not w or stride < w * 2:
        sys.exit(f"not a 16-bit image: {props.hex(' ')}")
    handle = ask(0x371, which, 0x372)
    if handle == bytes(4):
        sys.exit("the nuvi refused to open the image")
    px = b""
    try:
        px = first = ask(0x374, handle, 0x375)[4:]
        left = -(-(stride * h - len(px)) // len(first)) if first else 0        # pieces still to request
        for _ in range(min(AHEAD, left) - 1):
            link.send(0x374, handle)
        for i in range(left, 0, -1):
            if i >= AHEAD or i == left:
                link.send(0x374, handle)
            px += link.wait(0x375)[4:]
        if len(px) < stride * h:
            sys.exit(f"image stopped after {len(px)} of {stride * h} bytes")
    finally:
        link.send(0x373, handle)         # always close, opening may hold the display
    im = Image.new("RGB", (w, h))
    im.putdata([(c >> 11 << 3, (c >> 5 & 63) << 2, (c & 31) << 3)
                for y in range(h) for c in struct.unpack_from(f"<{w}H", px, y * stride)])
    return im


def touch(link, state, x, y):
    """0 down, 1 move, 2 up, 3 up after a move, 4 still down. Needs build_mod.py touch firmware."""
    link.send(0xF9, b"TOUC" + struct.pack("<3H", state, x, y))
    for p, d in link.packets(3):
        if p == 0xF9 and d == b"\1":
            return
        if p == 0xF9:
            sys.exit("touch refused: outside the screen, or the calibration page is open (use a finger there)")
        if p == 0xFF:                    # stock answer to 0xf9
            sys.exit("this firmware does not accept touches from the PC (needs the patch 'touch')")
    sys.exit("no answer to the touch")


def tap(link, x, y, seconds=0):
    touch(link, 0, x, y)
    try:
        time.sleep(0.05)
        end = time.time() + seconds
        while time.time() < end:
            time.sleep(0.25)
            touch(link, 4, x, y)
    finally:
        touch(link, 2, x, y)


def bright(link, percent):
    if not 7 <= percent <= 100:                  # below 7 the screen is dark
        sys.exit("the brightness must be 7 to 100")
    link.send(0x0F, struct.pack("<H", percent))


def sound(link, hz=470, seconds=2):
    if not (20 <= hz <= 20000 and seconds > 0):
        sys.exit("the tone must be 20 to 20000 Hz, for more than 0 seconds")
    try:
        link.send(0x21, struct.pack("<H", hz))
        time.sleep(seconds)
    finally:                                     # it plays until it is told to stop
        link.send(0x21, struct.pack("<H", 0))


def storage(link):
    link.send(0xF9, b"STOR")
    for p, _ in link.packets(2):
        if p == 0xFF:                    # stock answer to 0xf9
            sys.exit("this firmware has no storage command")


def wait_for_storage(seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        if "2294" in scan().values():
            print("storage mode is up")
            return
        time.sleep(0.5)
    sys.exit(f"no storage mode after {seconds} s")


def software(d):
    """Answer to command 0x97: records of u16 id, u16 version, u32 flags, then expected part, actual part, name."""
    out = []
    while len(d) > 8:
        n, version, flags = struct.unpack_from("<HHI", d)
        texts = d[8:].split(b"\0", 3)
        if len(texts) < 4:
            break
        out.append((n, version, flags, *(t.decode("latin1") for t in texts[:3])))
        d = texts[3]
    return out


def report(link):
    """Only commands that read, traced in 0x100efefa and 0x100f132c of the 0660 firmware."""
    def get(cmd, want, count=1):
        link.send(CMND, struct.pack("<H", cmd))
        got = []
        for p, d in link.packets(3):
            if p == want:
                got.append(d)
                if len(got) == count:
                    break
        return got + [b""] * (count - len(got))
    text = lambda d: d.split(b"\0")[0].decode("latin1") or "no answer"
    lines = [link.product.split(": ", 1)[-1].split(" | ")[0]]
    lines.append("circuit board   " + text(get(0x276, 0x4B0)[0]))
    sizes = [struct.unpack_from("<5I", d)[1] * 2048 // 10**6 if len(d) == 20 else 0 for d in get(0x96, 0xB0, 2)]
    for name, mb in zip(get(0x48, 0x6A, 2), sizes):          # pages of 2 KiB; both add up to the storage size
        lines.append(f"flash chip      {text(name)}  {mb} MB")
    mode = get(0x76, 0x131)[0]
    lines.append("system mode     " + ({0: "normal", 3: "diagnostics"}.get(mode[0], str(mode[0])) if mode else "no answer"))
    clock = get(5, 0x0E)[0]
    if len(clock) == 8:
        month, day, year, hour, minute, second = struct.unpack("<BBHHBB", clock)
        lines.append(f"clock           {year}-{month:02}-{day:02} {hour:02}:{minute:02}:{second:02} (wrong until the first GPS fix)")
    link.send(CMND, struct.pack("<H", START_PVT))
    try:
        fix = next((struct.unpack_from("<H", d, 16)[0] for p, d in link.packets(3) if p == PVT), None)
    finally:
        link.send(CMND, struct.pack("<H", STOP_PVT))
    lines.append("GPS             " + FIX.get(fix, "no answer"))
    lines.append("\nid  version  part number   name")
    for n, version, flags, _, part, name in software(get(0x97, 0xF7)[0]):
        if not flags & 1:                                    # bit 0: not installed
            lines.append(f"{n:2}  {version / 100:7.2f}  {part}  {name}")
    return "\n".join(lines)


def set_mode(link, mode):
    """Request a system mode (0 normal, 3 diagnostics). Returns the mode that is active afterwards."""
    link.send(0x2F, bytes([mode]))
    for _ in range(15):                                    # it answers late while the startup page is shown
        time.sleep(1)
        now = get_mode(link)
        if now == mode:
            break
    return now


def get_mode(link):
    link.send(CMND, struct.pack("<H", 0x76))
    return next((d[0] for p, d in link.packets(3) if p == 0x131), None)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def clock_data(t):
    return struct.pack("<BBHHBB", t.month, t.day, t.year, t.hour, t.minute, t.second)


def clock(link, set_it=False):
    def read():
        month, day, year, hour, minute, second = struct.unpack("<BBHHBB", link.ask(CMND, struct.pack("<H", 5), 0x0E))
        return datetime(year, month, day, hour, minute, second)
    def compare():
        nuvi, pc = read(), utc_now()
        off = (nuvi - pc).total_seconds()
        weeks = round(off / 604800)
        text = f"{off:+.0f} s" if abs(off) < 86400 else f"{weeks} weeks {off - weeks * 604800:+.0f} s" if abs(off - weeks * 604800) < 3600 else f"{off / 86400:+.1f} days"
        print(f"nuvi {nuvi} UTC\nPC   {pc:%Y-%m-%d %H:%M:%S} UTC\nthe nuvi is {text} off")
        if weeks < -500:
            print("The date is about 20 years behind. GPS counts only 1024 weeks and this firmware does not know that.")
        return off
    compare()
    if set_it:
        at = utc_now().replace(microsecond=0) + timedelta(seconds=1)
        time.sleep((at - utc_now()).total_seconds())       # the clock has whole seconds, so start on one
        link.send(0x0E, clock_data(at))
        print("setting it")
        if abs(compare()) > 2:
            sys.exit("the nuvi did not take the time")


def readings(packets):
    """(temperature in C, voltage in V) from what the open service page sends. None: no valid value."""
    temp = None
    for p, d in packets:
        if p == 0x27 and len(d) == 2:
            temp = struct.unpack("<h", d)[0]
        elif p == 0x28 and len(d) == 4:
            yield temp, struct.unpack_from("<H", d, 2)[0] / 1000 or None
            temp = None


def health(link, seconds, base):
    was = get_mode(link)
    temps, volts, gone = [], [], False
    base.parent.mkdir(parents=True, exist_ok=True)
    try:
        if was != 3 and set_mode(link, 3) != 3:
            sys.exit("the nuvi did not open its service page")
        next(readings(link.packets(5)), None)              # the page is drawn by now
        shot(link).save(base.with_suffix(".png"))
        with open(base.with_suffix(".csv"), "w") as f:
            print("time,temperature_c,voltage_v", file=f)
            for temp, volt in readings(link.packets(seconds or math.inf)):
                now = time.strftime("%Y-%m-%d %T")
                print(now, "" if temp is None else temp, "" if volt is None else volt, sep=",", file=f, flush=True)
                print(now[11:], "no temperature" if temp is None else f"{temp} C", "no voltage" if volt is None else f"{volt:.2f} V", flush=True)
                temps += [temp] * (temp is not None)
                volts += [volt] * (volt is not None)
    except KeyboardInterrupt:
        pass                                               # a normal way to end a long log
    except link.usb.core.USBError:
        gone = True
    finally:
        if was != 3 and not gone:
            link.send(0x2F, b"\0")
    if gone:
        print("the nuvi left USB, the log ends here")
    if temps:
        print(f"temperature  {min(temps)} to {max(temps)} C")
    if volts:
        print(f"voltage      {min(volts):.2f} to {max(volts):.2f} V (VMAX on the service page)")
    if not temps and not volts:
        sys.exit("no readings arrived")
    print(base.with_suffix(".csv"), base.with_suffix(".png"), sep="\n")


def test():
    assert clock_data(datetime(2026, 12, 25, 17, 6, 14)) == b"\x0c\x19\xea\x07\x11\0\x06\x0e"
    sent = [(0x27, b"\x23\0"), (0x28, b"\0\0\x0c\x13"), (0x0D, b"x"), (0x28, bytes(4)), (0x27, b"\xfb\xff"), (0x28, b"\0\0\x0c\x13")]
    assert list(readings(sent)) == [(35, 4.876), (None, None), (-5, 4.876)]
    two = b"\5\0\xfe\1\x08\0\0\0" + b"006-B0660-00\0" * 2 + b"Boot\0" + b"\x0a\0\0\0\1\0\0\0***\0???\0Missing\0"
    assert software(two) == [(5, 510, 8, "006-B0660-00", "006-B0660-00", "Boot"), (10, 0, 1, "***", "???", "Missing")]
    assert software(two[:-3])[1:] == [] and software(b"") == []
    d = struct.pack("<4fHd2d3ffhI", 0, 5, 0, 0, 3, 0, math.radians(10), math.radians(20), 3, 4, 0, 0, 0, 0)
    assert len(d) == 64 and position(d).startswith("3D  10.000000 20.000000  +-5 m  18.0 km/h")
    pixels = struct.pack("<8H", 0xF800, 0x07E0, 0x001F, 0, 0, 0, 0, 0xF800)     # 3x2, stride 8
    class Fake:                                            # answers requests in order, never more than AHEAD waiting
        ask, wait = Link.ask, Link.wait
        def __init__(self, size):
            self.parts, self.out, self.sent = [pixels[i:i + size] for i in range(0, 16, size)], [], []
        def send(self, pid, data=b""):
            self.sent.append(pid)
            answer = {0x36B: b"Screen Shot\0", 0x36F: struct.pack("<4x3H6x", 2, 3, 8), 0x371: b"\1\0\0\0"}
            if pid == 0x374:
                self.out.append((0x375, b"\1\0\0\0" + self.parts.pop(0)))
                assert len(self.out) <= AHEAD
            elif pid in answer:
                self.out.append(({0x36B: 0x36C, 0x36F: 0x370, 0x371: 0x372}[pid], answer[pid]))
            elif pid == 0xF9:
                self.out.append((0xF9, b"\1") if data[:4] == b"TOUC" and len(data) == 10 else (0xFF, b""))
                self.sent[-1] = data[4]
        def packets(self, _):
            while self.out:
                yield self.out.pop(0)
    for size in (16, 10, 2, 1):
        link = Fake(size)
        im = shot(link)
        assert im.size == (3, 2) and im.getpixel((0, 0)) == (248, 0, 0) and im.getpixel((2, 0)) == (0, 0, 248)
        assert not link.parts and not link.out and link.sent[-1] == 0x373
    link = Fake(16)
    tap(link, 5, 6, 0.3)
    assert link.sent == [0, 4, 4, 2]

    class Log(list):
        def send(self, pid, data):
            self.append((pid, struct.unpack("<H", data)[0]))
    link, wait = Log(), time.sleep
    def ctrl_c(_):
        raise KeyboardInterrupt
    bright(link, 40)
    sound(link, 1000, 0.01)
    time.sleep = ctrl_c
    try:
        sound(link)
    except KeyboardInterrupt:
        pass
    finally:
        time.sleep = wait
    assert link == [(0x0F, 40), (0x21, 1000), (0x21, 0), (0x21, 470), (0x21, 0)]
    for f, args in ((bright, (0,)), (bright, (101,)), (sound, (19,)), (sound, (20001,)), (sound, (470, 0))):
        try:
            f(link, *args)
        except SystemExit:
            continue
        raise AssertionError(args)
    assert len(link) == 5
    print("ok")


def main(a):
    cmd = a[0] if a else ""
    if cmd == "test":
        test()
    elif cmd == "info":
        with Link() as l:
            print(l.product)
            for p, d in l.packets(1):
                if p in (0xF8, 0xFD):
                    print(describe(p, d) if p == 0xFD else d.decode("latin1").replace("\0", " | "))
    elif cmd == "gps":
        with Link() as l:
            l.send(CMND, struct.pack("<H", START_PVT))
            try:
                for p, d in l.packets(float(a[1]) if len(a) > 1 else 10):
                    if p == PVT:
                        print(time.strftime("%T"), position(d), flush=True)
            finally:
                l.send(CMND, struct.pack("<H", STOP_PVT))
    elif cmd == "storage":
        with Link() as l:
            try:
                storage(l)
            except l.usb.core.USBError:
                pass                     # it left USB to restart
        wait_for_storage()
    elif cmd == "report":
        out = Path(a[1]) if len(a) > 1 else ROOT / "pulls" / time.strftime("report_%Y-%m-%d_%H%M%S.txt")
        with Link() as l:
            text = report(l)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n")
        print(f"{text}\n\n{out}")
    elif cmd == "health":
        with Link() as l:
            health(l, float(a[1]) if len(a) > 1 else 10, ROOT / "pulls" / time.strftime("health_%Y-%m-%d_%H%M%S"))
    elif cmd == "clock" and a[1:] in ([], ["set"]):
        with Link() as l:
            clock(l, len(a) > 1)
    elif cmd == "bright" and len(a) == 2:
        with Link() as l:
            bright(l, int(a[1]))
        print(f"asked for {a[1]} % brightness")
    elif cmd == "sound" and len(a) <= 3:
        with Link() as l:
            sound(l, *map(int, a[1:2]), *map(float, a[2:3]))
        print("played the tone")
    elif cmd == "tap" and len(a) in (3, 4):
        with Link() as l:
            tap(l, *map(int, a[1:3]), float(a[3]) if len(a) > 3 else 0)
    elif cmd == "menu" and a[1:] in (["on"], ["off"]):
        with Link() as l:
            mode = set_mode(l, 3 if a[1] == "on" else 0)
        if mode != (3 if a[1] == "on" else 0):
            sys.exit(f"the nuvi did not change its mode (now {mode})")
        print("diagnostics is open" if mode else "back to normal")
    elif cmd == "calibrate":
        with Link() as l:
            l.send(CMND, struct.pack("<H", 0x68))
        print("calibration requested: tap the dots on the nuvi precisely")
    elif cmd in ("shot", "splash"):
        which = (1, b"Splash Screen") if cmd == "splash" else (0, b"Screen Shot")
        stamp = time.strftime("%Y-%m-%d_%H%M%S.png")
        out = Path(a[1]) if len(a) > 1 else ROOT / "pulls/shots" / (stamp if cmd == "shot" else "splash_" + stamp)
        out.parent.mkdir(parents=True, exist_ok=True)
        with Link() as l:
            shot(l, *which).save(out)
        print(out)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
