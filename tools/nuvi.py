#!/usr/bin/env python3
"""nuvi.py: look at, copy from and add files to the nuvi's internal storage over USB.

  nuvi.py status           mode, firmware, free space, vehicles, screenshots, warnings
  nuvi.py ls [FOLDER]      list a folder
  nuvi.py pull             copy screenshots (as PNG), GPX and diagnostic logs to pulls/<time>/
  nuvi.py push FILE...     add files; the type decides the folder:
                             .srf        Garmin/Vehicle  (structure and checksum are checked)
                             .jpg .jpeg  top folder      (cropped and scaled to 320x180, the splash size)
                             .gpx        Garmin/gpx
                             .gpi        Garmin/Poi
                             .c          Garmin/Apps, compiled: a program for the Tools menu, under its file name
                             .bin        the same, already built (mods/pocketjs/build.sh)
                                         (needs the apps firmware and clang)
  nuvi.py release          eject both volumes: with our firmware the nuvi restarts to the menu,
                           with stock it turns off
  nuvi.py test             self-check, no device needed

Only push writes. It never replaces an existing file, refuses every other file
type (so no GUPDATE.GCD), and compares the copy after a fresh mount.
Everything else mounts read-only. The storage is always unmounted at the end.
Flashing is separate: preboot_v8.py.
"""
import contextlib, io, json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

import monitor

ROOT = Path(__file__).resolve().parent.parent
APPS = Path("Garmin/Apps")
FOLDERS = {".srf": "Garmin/Vehicle", ".jpg": "", ".jpeg": "", ".gpx": "Garmin/gpx", ".gpi": "Garmin/Poi", ".c": "Garmin", ".bin": "Garmin"}
RESERVE = 1 << 20    # leave 1 MiB free, the firmware writes its own files here


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(cmd)}: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def device():
    """The internal storage by its USB name, never by a guessed /dev/sdX."""
    found = [p for p in Path("/dev/disk/by-id").glob("usb-Garmin_nuvi_Flash_*") if "-part" not in p.name]
    if len(found) == 1:
        return str(found[0].resolve())
    modes = [monitor.MODES.get(p, p) for p in monitor.scan().values()]
    sys.exit(f"no single nuvi storage found (USB: {', '.join(modes) or 'no Garmin device'})"
             + ("\non the live link, run: live.py storage" if "0003" in monitor.scan().values() else ""))


@contextlib.contextmanager
def mounted(dev, write=False):
    if subprocess.run(["findmnt", dev], capture_output=True).returncode == 0:
        run("udisksctl", "unmount", "-b", dev)      # e.g. automounted by the desktop
    run("udisksctl", "mount", "-b", dev, "-o", "rw" if write else "ro")
    try:
        yield Path(run("findmnt", "-no", "TARGET", dev))
    finally:
        run("udisksctl", "unmount", "-b", dev)


def release():
    """The firmware leaves USB mode once every volume got an eject (0xad634 -> 0xad388)."""
    devs = [device()] + [str(p.resolve()) for p in Path("/dev/disk/by-id").glob("usb-Garmin_nuvi_SD_Card_*")
                         if "-part" not in p.name]
    for d in devs:
        for line in run("lsblk", "-nrpo", "PATH,MOUNTPOINTS", d).splitlines():
            part, *mount = line.split(" ", 1)
            if mount and mount[0]:
                run("udisksctl", "unmount", "-b", part)
    bus, ud = "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2/block_devices/"
    drives = [json.loads(run("busctl", "--json=short", "get-property", bus, ud + Path(d).name, bus + ".Block", "Drive"))["data"]
              for d in devs]
    # The first eject call can time out although the nuvi obeyed it, so only the result on USB counts.
    calls = [subprocess.Popen(["busctl", "call", bus, d, bus + ".Drive", "Eject", "a{sv}", "0"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for d in drives]
    end = time.time() + 60
    while time.time() < end:
        if not monitor.scan():
            print("released: with our firmware the nuvi restarts to the menu (stock: turns off)")
            break
        time.sleep(0.5)
    else:
        sys.exit("still in USB mode after 60 s")
    for c in calls:
        c.kill()


def files(folder):
    return sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def status(m):
    xml = m / "Garmin/GarminDevice.xml"
    text = xml.read_text("utf-8", "replace") if xml.is_file() else ""
    for tag in ("Description", "PartNumber", "SoftwareVersion"):
        v = re.search(rf"<{tag}>([^<]*)", text)
        print(f"{tag:16}", v[1] if v else "unknown")
    u = shutil.disk_usage(m)
    print(f"{'Free':16} {u.free / 1e6:.1f} of {u.total / 1e6:.0f} MB")
    print(f"{'Vehicles':16}", ", ".join(p.stem for p in files(m / "Garmin/Vehicle")) or "none")
    print(f"{'Screenshots':16}", len(files(m / "Garmin/scrn")))
    print(f"{'Pictures':16}", ", ".join(p.name for p in files(m) if p.suffix.lower() in (".jpg", ".jpeg")) or "none")
    for p in files(m / "Garmin"):
        if p.name.lower() == "gupdate.gcd":
            print("WARNING: Garmin/GUPDATE.GCD is on the device. A version mismatch causes an endless update loop.")


def pull(m, out):
    from PIL import Image
    n = 0
    for sub in ("scrn", "gpx", "Diag"):
        for p in files(m / "Garmin" / sub):
            dst = out / sub / p.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if p.suffix.lower() == ".bmp":
                Image.open(p).save(dst.with_suffix(".png"))
            else:
                shutil.copyfile(p, dst)
            n += 1
    print(f"{n} files copied to {out}" if n else "nothing to copy")


def prepare(path):
    """-> (path on the device, bytes); exits on anything that should not go there."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext not in FOLDERS:
        sys.exit(f"{p.name}: refused, only {' '.join(FOLDERS)} files can be pushed")
    if ext in (".c", ".bin"):
        import live
        code = live.compile_app(p)
        if len(code) > live.PROGRAM_SIZE:
            sys.exit(f"{p.name}: refused, the program is larger than 3 MB")
        return APPS / (p.stem[:1].upper() + p.stem[1:] + ".bin"), code
    data = p.read_bytes()
    if ext == ".srf":
        import srf
        try:
            sizes = [i[:2] for i in srf.images(data)]
        except Exception as e:
            sys.exit(f"{p.name}: refused, {e}")
        if sizes != [(2880, 80), (2520, 70)] or sum(data) % 256:
            sys.exit(f"{p.name}: refused, wrong frame sizes {sizes} or bad checksum")
    elif ext in (".jpg", ".jpeg"):
        from PIL import Image, ImageOps
        buf = io.BytesIO()
        ImageOps.fit(ImageOps.exif_transpose(Image.open(p)).convert("RGB"), (320, 180)).save(buf, "JPEG", quality=92)
        data = buf.getvalue()       # Pillow writes baseline JPEG, the safe kind for old decoders
    return Path(FOLDERS[ext]) / p.name, data


def write(m, items):
    if len({str(dst).lower() for dst, _ in items}) != len(items):
        sys.exit("two files would get the same name, nothing written")
    for dst, _ in items:
        if (m / dst).exists():
            sys.exit(f"{dst} already exists on the device, nothing written")
        if not (m / dst).parent.is_dir() and dst.parent != APPS:
            sys.exit(f"folder {dst.parent} is missing on the device, nothing written")
    if sum(len(d) for _, d in items) + RESERVE > shutil.disk_usage(m).free:
        sys.exit("not enough free space, nothing written")
    for dst, data in items:
        (m / dst).parent.mkdir(exist_ok=True)         # Apps is ours, a stock nuvi does not have it
        with (m / dst).open("xb") as f:
            f.write(data)


def push(dev, paths):
    items = [prepare(p) for p in paths]
    with mounted(dev, write=True) as m:
        write(m, items)
    with mounted(dev) as m:        # fresh mount, so this reads the device and not the cache
        bad = [str(dst) for dst, data in items if (m / dst).read_bytes() != data]
    if bad:
        sys.exit(f"VERIFY FAILED: {', '.join(bad)}")
    for dst, data in items:
        print(f"verified {dst} ({len(data)} bytes)")


def test():
    from PIL import Image

    def refused(f, *a):
        try:
            f(*a)
        except SystemExit:
            return True
        return False

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        dev = t / "dev"
        for d in ("Vehicle", "gpx", "Poi", "scrn"):
            (dev / "Garmin" / d).mkdir(parents=True)
        import srf
        (t / "car.srf").write_bytes(srf.sample())
        dst, data = prepare(t / "car.srf")
        assert str(dst) == "Garmin/Vehicle/car.srf" and data == srf.sample()
        if shutil.which("clang") and shutil.which("ld.lld"):
            dst, data = prepare(ROOT / "mods/apps/bricks.c")
            assert str(dst) == "Garmin/Apps/Bricks.bin" and data and len(data) % 2040 == 0
        write(dev, [(dst, data)])
        assert refused(write, dev, [(dst, b"other")]) and (dev / dst).read_bytes() == data   # no overwrite
        (t / "bad.srf").write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        (t / "GUPDATE.GCD").write_bytes(b"x")
        (t / "cut.srf").write_bytes(data[:5000])
        assert all(refused(prepare, t / n) for n in ("bad.srf", "cut.srf", "GUPDATE.GCD"))
        Image.new("RGB", (1000, 400), "red").save(t / "a.jpg")
        dst, data = prepare(t / "a.jpg")
        assert str(dst) == "a.jpg" and Image.open(io.BytesIO(data)).size == (320, 180)
        Image.new("RGB", (320, 240), "blue").save(dev / "Garmin/scrn/1.bmp")
        pull(dev, t / "out")
        assert Image.open(t / "out/scrn/1.png").getpixel((0, 0)) == (0, 0, 255)
    print("ok")


def main(a):
    cmd = a[0] if a else ""
    if cmd == "test":
        test()
    elif cmd == "release" and len(a) == 1:
        release()
    elif cmd == "push" and len(a) > 1:
        push(device(), a[1:])
    elif cmd in ("status", "pull") and len(a) == 1 or cmd == "ls" and len(a) <= 2:
        with mounted(device()) as m:
            if cmd == "status":
                status(m)
            elif cmd == "pull":
                pull(m, ROOT / "pulls" / time.strftime("%Y-%m-%d_%H%M%S"))
            else:
                folder = m / (a[1].lstrip("/") if len(a) > 1 else "")
                if not folder.is_dir():
                    sys.exit(f"no folder {a[1]}")
                for p in sorted(folder.iterdir()):
                    print(f"{'<dir>' if p.is_dir() else p.stat().st_size:>12}  {p.name}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
