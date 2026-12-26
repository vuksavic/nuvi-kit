#!/usr/bin/env python3
"""panel.py: numbers of this PC for mods/apps/panel.c on the nuvi. nuvitool.py --panel uses it.

  panel.py test            self-check, no device needed

The departures are the next timers of systemd, or the lines of a text file, read again when it changes:
  14:30 Dentist | bring the form
Everything goes only to the nuvi, over the USB cable."""
import array, cmath, json, math, re, shutil, struct, subprocess, sys, threading, time, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OFFSET, MAGIC, BANDS, ROWS, CHARS, RATE, WINDOW = 0x2FE000, 0x4C4E4150, 16, 7, 26, 22050, 1024
SHAPE = f"<2I8B2H{BANDS}s{ROWS * CHARS}s2x"


def pack(number, clock, cpu, free, heat, disk, down, up, bands, rows, leave=0):
    percent = lambda v: max(0, min(100, round(v)))
    lines = b"".join(r.encode("ascii", "replace")[:CHARS].ljust(CHARS) for r in (rows + [""] * ROWS)[:ROWS])
    return struct.pack(SHAPE, MAGIC, number & 0xFFFFFFFF, *clock, percent(cpu), percent(free), percent(heat), percent(disk), leave,
                       min(65535, round(down)), min(65535, round(up)), bytes(percent(b) for b in bands), lines)


def plain(text):
    """The nuvi's font for programs has capital letters, digits and - . / : ?"""
    text = unicodedata.normalize("NFKD", text.replace("đ", "dj").replace("Đ", "Dj").replace("ß", "ss").replace("ł", "l"))
    text = re.sub(r"[_@,;]", " ", text.encode("ascii", "ignore").decode().upper())
    return re.sub(r" +", " ", re.sub(r"[^-./0-9:?A-Z ]", "", text)).strip()


def row(when, name, note):
    return f"{when:5.5} {plain(name):12.12} {plain(note):7.7}"


def from_file(path):
    rows = []
    for line in Path(path).read_text("utf-8", "replace").splitlines():
        m = re.match(r"\s*(\d{1,2}:\d\d)\s+([^|]+)(?:\|(.*))?", line)
        if m:
            rows.append((m[1].zfill(5), m[2], m[3] or ""))
    now = time.strftime("%H:%M")
    rows.sort(key=lambda r: (r[0] < now, r[0]))                 # what is over today comes last
    return [row(*r) for r in rows[:ROWS]]


def from_timers():
    found = []
    for scope, note in (("--system", "SYSTEM"), ("--user", "USER")):
        try:
            r = subprocess.run(["systemctl", scope, "list-timers", "--output=json"], capture_output=True, text=True, timeout=5)
            found += [(t["next"], t["unit"].removesuffix(".timer"), note) for t in json.loads(r.stdout or "[]") if t.get("next")]
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            continue
    soon = time.time() + 600
    return [row(time.strftime("%H:%M", time.localtime(at / 1e6)), name, "BOARDS" if at / 1e6 < soon else note) for at, name, note in sorted(found)[:ROWS]]


def spectrum(samples):
    """Loudness of 16 bands from 50 Hz to 10 kHz, for a power of two of samples."""
    n = len(samples)
    a = [s * (0.5 - 0.5 * math.cos(math.tau * i / n)) for i, s in enumerate(samples)]

    def fft(x):
        if len(x) == 1:
            return x
        even, odd = fft(x[::2]), fft(x[1::2])
        odd = [cmath.rect(1, -math.tau * k / len(x)) * o for k, o in enumerate(odd)]
        return [e + o for e, o in zip(even, odd)] + [e - o for e, o in zip(even, odd)]
    power = [abs(c) ** 2 for c in fft(a)[:n // 2]]
    edge = [50 * 200 ** (i / BANDS) * n / RATE for i in range(BANDS + 1)]
    bands = []
    for low, high in zip(edge, edge[1:]):
        first = max(1, int(low))
        bands.append(math.sqrt(max(power[first:max(first + 1, math.ceil(high))])) * (1 + low / 40))      # high tones are weaker in music
    return bands


class Ears(threading.Thread):
    """What the PC plays (not the microphone), as 16 bands from 0 to 100."""

    def __init__(self):
        super().__init__(daemon=True)
        self.bands, self.process = [0] * BANDS, None
        if shutil.which("parec"):
            self.process = subprocess.Popen(["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=40"],
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.start()
        else:
            print("parec is missing (package libpulse or pulseaudio-utils), so there is no music")

    def run(self):
        loudest = 1.0
        while len(data := self.process.stdout.read(2 * WINDOW)) == 2 * WINDOW:
            samples = array.array("h", data)
            if max(map(abs, samples)) < 40:
                self.bands = [0] * BANDS
                continue
            bands = spectrum(samples)
            loudest = max(loudest * 0.995, *bands)                  # quiet music fills the screen too
            self.bands = [max(0, 100 + 20 * math.log10(b / loudest + 1e-9) * 2.2) for b in bands]     # 45 dB

    def close(self):
        if self.process:
            self.process.terminate()
            self.process.wait()


class Numbers:
    def __init__(self):
        self.at, self.cpu, self.net = time.time(), self.read_cpu(), self.read_net()
        self.values = 0, 0, 0, 0, 0, 0
        self.sensor = self.find_sensor()

    def read_cpu(self):
        v = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:9]]
        return sum(v), v[3] + v[4]

    def read_net(self):
        rows = [r.split(":") for r in Path("/proc/net/dev").read_text().splitlines()[2:]]
        real = [r[1].split() for r in rows if (Path("/sys/class/net") / r[0].strip() / "device").exists()]     # no loopback, no VPN
        return sum(int(r[0]) for r in real), sum(int(r[8]) for r in real)

    def find_sensor(self):
        for h in Path("/sys/class/hwmon").glob("hwmon*"):
            if (h / "name").exists() and (h / "name").read_text().strip() in ("k10temp", "coretemp", "zenpower", "cpu_thermal") and (h / "temp1_input").exists():
                return h / "temp1_input"
        return next(Path("/sys/class/thermal").glob("thermal_zone*/temp"), None)

    def read(self):
        """cpu, free memory, temperature, disk in use, kB/s down and up"""
        now = time.time()
        if now - self.at >= 0.5:
            cpu, net, spent = self.read_cpu(), self.read_net(), now - self.at
            busy = 100 * (1 - (cpu[1] - self.cpu[1]) / max(1, cpu[0] - self.cpu[0]))
            mem = dict(line.split()[:2] for line in Path("/proc/meminfo").read_text().splitlines())
            try:
                heat = int(self.sensor.read_text()) / 1000 if self.sensor else 0
            except (OSError, ValueError):
                heat = 0
            disk = shutil.disk_usage(Path.home())
            down, up = (max(0, b - a) / 1000 / spent for a, b in zip(self.net, net))
            self.values = busy, 100 * int(mem["MemAvailable:"]) / int(mem["MemTotal:"]), heat, 100 * disk.used / disk.total, down, up
            self.at, self.cpu, self.net = now, cpu, net
        return self.values


def run(link, board=None):
    """Loads the program, starts it and feeds it until the X on the nuvi or Ctrl-C."""
    import live
    if board:
        Path(board).read_text("utf-8", "replace")               # a wrong file should not only show up on the nuvi
    live.load_app(link, ROOT / "mods/apps/panel.c")
    ears, numbers, number, rows, looked = Ears(), Numbers(), 0, [], 0

    def feed(leave=0):
        nonlocal number, rows, looked
        if time.time() - looked > 20:
            rows, looked = from_file(board) if board else from_timers(), time.time()
        number += 1
        data = pack(number, time.localtime()[3:6], *numbers.read(), ears.bands, rows, leave)
        live.ask_app(link, b"LOAD" + struct.pack("<I", OFFSET) + data)
    try:
        feed()                                                  # before the start: that memory holds anything
        done = live.peek(link, live.JOB + 32, 4)
        if live.ask_app(link, b"CALL" + struct.pack("<5I", live.PROGRAM | 1, 0, 0, 0, 0)) != b"\1":
            sys.exit("the nuvi refused to start the program")
        print("The panel is on. Tap the nüvi to change the face, X or Ctrl-C ends it.", flush=True)
        while True:
            began = time.time()
            feed()
            if number % 20 == 0 and live.peek(link, live.JOB + 32, 4) != done:
                break
            time.sleep(max(0, 0.05 - (time.time() - began)))
    except KeyboardInterrupt:
        feed(1)                                                 # back to the menus
    finally:
        ears.close()


def test():
    import tempfile
    data = pack(7, (9, 5, 1), 33.3, 120, -4, 50, 1e9, 3, [0, 250] + [5] * 14, ["09:05 ČAČAK"])
    assert len(data) == struct.calcsize(SHAPE) == 220 and (len(data) + 20) % 64       # a USB packet must not be a multiple of 64 bytes
    v = struct.unpack(SHAPE, data)
    assert v[1:10] == (7, 9, 5, 1, 33, 100, 0, 50, 0) and v[10:12] == (65535, 3) and v[12][:3] == b"\0\x64\5"
    assert row("09:05", "Đurđevak, čaj_mleko", "ünique?") == "09:05 DJURDJEVAK C UNIQUE?" and len(row("1", "", "")) == CHARS
    for hz in (100, 1000, 6000):
        bands = spectrum([math.sin(math.tau * hz * i / RATE) for i in range(WINDOW)])
        assert abs(bands.index(max(bands)) - BANDS * math.log(hz / 50, 200)) < 1.3, hz
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "board.txt"
        f.write_text("# my day\n00:00 Midnight | late\n23:59 Bed\n9:15 Coffee | hot\nno time here\n", "utf-8")
        got = from_file(f)
        assert len(got) == 3 and "09:15 COFFEE       HOT    " in got and all(len(r) == CHARS for r in got)
    assert all(len(r) == CHARS for r in from_timers()) and len(Numbers().read()) == 6

    import live
    class Nuvi:                                                 # as in the test of live.py. The finger presses X after 45 packets
        def __init__(self):
            self.mem, self.fed, self.started = bytearray(0x2FF000), [], 0
        def send(self, pid, data):
            kind, at = data[:4], struct.unpack_from("<I", data, 4)[0]
            assert (len(data) + 12) % 64
            self.out = b"\1"
            if kind == b"PEEK":
                size = struct.unpack_from("<I", data, 8)[0]
                over = self.started and len(self.fed) > 45
                self.out = struct.pack("<I", over) if at == live.JOB + 32 else bytes(self.mem[at - live.PROGRAM:][:size])
            elif kind == b"LOAD":
                self.mem[at:at + len(data) - 8] = data[8:]
                if at == OFFSET:
                    self.fed.append(data[8:])
            else:
                assert self.fed and struct.unpack("<5I", data[4:]) == (live.PROGRAM | 1, 0, 0, 0, 0)
                self.started = 1
        def packets(self, seconds):
            yield 0xF9, self.out
    n = Nuvi()
    run(n)
    assert 45 < len(n.fed) <= 60 and [struct.unpack_from("<2I", d) for d in n.fed] == [(MAGIC, i + 1) for i in range(len(n.fed))] and not any(d[15] for d in n.fed)
    n, real, sleeps = Nuvi(), time.sleep, []
    def stop(s):                                                # Ctrl-C
        sleeps.append(s)
        if len(sleeps) == 5:
            raise KeyboardInterrupt
    with tempfile.TemporaryDirectory() as d:                    # a file, because waiting for systemctl also sleeps
        f = Path(d) / "board.txt"
        f.write_text("10:00 Test\n")
        try:
            time.sleep = stop
            run(n, f)
        finally:
            time.sleep = real
    assert n.fed[-1][15] == 1 and len(n.fed) == 7, "Ctrl-C must bring the menus back"
    print("ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else sys.exit(__doc__)
