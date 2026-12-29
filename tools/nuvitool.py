#!/usr/bin/env python3
"""nuvitool.py: monitor, control, back up and flash a Garmin nuvi 250, as a window or from the terminal.

Without options it opens the window. Every button runs one of the options below, so both
do the same. Linux only: it needs pyusb and Pillow, udisks2 for the storage options, and osmium
for maps of more than one region.
"""
import argparse, contextlib, hashlib, os, re, shutil, signal, struct, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maps
import monitor
import preboot_v8

ROOT = Path(__file__).resolve().parent.parent
NOTICE = ("Built for and tested on ONE model only: nüvi 250, hardware ID 0660 (006-B0660-00), firmware 5.10. "
          "Other nüvis are not supported until someone contributes and tests them. "
          "Firmware for the wrong model can leave a device unable to start. Use it at your own risk.")
HWID = "0660"
IMAGE_SIZE, IMAGE_ID = 5744128, 0x383AF8        # 0x383af8: u16 hardware ID, u16 version
BROKEN = {"ec382ee13e7d0e805330aa92d5337e631ae156f754657b44bc81e8c4637699c7": "it crashes at startup"}
TESTED = {
    "60c5ed341fb1949e591f745a4350d40cba2310b885e98583f41d67c7c19e46bf": "stock 5.10",
    "9714fdb24c791fe7f2abcea60adc27c8a555310a8dc2149b080b892a8f724565": "stock 5.10, marked 5.99",
    "c56e18e668be57ce0ae125395fd14533d4eedb2c1729e1ae2bcc0757d002b813": "short warning screen",
    "4a012b02ea6eb9352f016d315e92da868104e21b8f602b993922a13c5d8ed1b5": "live link",
    "9467db27f5a299fc7055a923c62f1573bd03f08b2475bc52fd9647f24605dcd4": "live link, storage command",
    "dea8fd0c55d53204a2208aad54e3ec994e7c2f3b471669430dfc276301c74dd5": "live link, storage command, startup status",
    "3516a4a704f40c1b6fe2ef4f2c44b72a0bf6fe17ff099c25e70a41f43da437fe": "live link, storage command, startup status, Service row in Settings",
    "07d7086aadef9b7474c51a9b8d7d7910fafa41aa1ebd6081c8ba67e71485caa5": "live link, storage command, startup status, Service row, remote control, GPS year fix",
    "fced986e3cf612afe52bf8348b6370cbe9f814b14eba1d6738ecc93bd945c9c9": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start",
    "e8c140a234ffbd7eac3a1bd89c3aee24dc4f38e536ab963d4be1467945c815dc": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, clock only from a fix",
    "1aee391471c1c22058a8734b9af1ce253c905e74dc56c1f3a398b46c6179f3ed": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, clock only from a fix, touch display for the PC",
    "e3d3aecfe2afaf7bc1a1c7f58d5d8e81848144b4e090e604a83c89a0cb842935": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, clock only from a fix, touch display for the PC, programs from the PC",
    "ffc2fbbea8692f81b5e09fa61829dfb8a939ad468c8d66b2e277c19480bd4eb8": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, GPS corrects a slow clock without a fix, touch display for the PC, programs from the PC",
    "fba29ca6f9143adeb18389cac229f4df965c2107d3005ed2e842f2645337041a": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, GPS corrects a slow clock without a fix, touch display for the PC, programs from the PC and from the storage",
    "47db356daba298f8d3d7d820682a539e01777a489db7515ba12b7abdb8e34670": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, GPS corrects a slow clock without a fix, touch display for the PC, programs from the PC and from the storage, faster map",
    "43f98d048119d91b9e75cb96f418f163107563c9372c54ede29a5bd2d64afd67": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, GPS corrects a slow clock without a fix, touch display for the PC, programs from the PC, faster map, drive recorder and game in Tools",
    "0d8bb3e51c6c7b0b6f2a177360e576cbcd62db79c255810689ef7c89f162f0cf": "live link, storage command, startup status, Service row, remote control, GPS year fix, faster start, GPS corrects a slow clock without a fix, touch display for the PC, programs from the PC, faster map, drive recorder and the programs in Garmin/Apps in Tools, satellite page without the 7 days",
}
SD_SCRIPT = b"rrgn,14,1:/rgn14.bin\nrrgn,41,1:/rgn41.bin\n"     # copies firmware to the card, writes nothing
STOCK, LDR = ROOT / "stock/firmware.bin", ROOT / "stock/Ldr.bin"     # Garmin's, from the owner's own nuvi
STOCK_SHA = "60c5ed341fb1949e591f745a4350d40cba2310b885e98583f41d67c7c19e46bf"
LDR_SHA = "21d62491662401d82ba08140cfad19ebb8a6704a94865b1e8102bfda38a5cace"
FLASH_STEPS = """1. Turn the nüvi off, unplug the USB cable and take the SD card out.
2. Start the flash here. The tool waits for the nüvi.
3. Slide the power switch and HOLD it. While holding, plug the cable in.
4. Keep holding for 20 seconds. The write starts by itself and takes about 40 seconds.
   Longer than about 30 seconds without a cable opens the touch calibration instead.
5. Leave the cable in until the tool has turned the nüvi off. Then unplug it and turn it on.
Stuck at LOADER LOADING...? SD card out, plug the cable in, use "Turn off" (--power-off)."""


# ---- USB: which mode is the nuvi in ----

@contextlib.contextmanager
def session():
    """The device as 091e:0003 and its product data: (device, hardware ID, text)."""
    import usb.core, usb.util
    dev = usb.core.find(idVendor=0x091E, idProduct=0x0003)
    if dev is None:
        sys.exit("The nüvi is not connected in running or flashing mode.")
    driver = False
    try:
        for i in range(30):                      # right after plug-in, access rights may still be missing
            try:
                driver = driver or dev.is_kernel_driver_active(0)
                if driver and dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
                usb.util.claim_interface(dev, 0)
                break
            except usb.core.USBError as e:
                if e.errno != 13 or i == 29:
                    raise
                time.sleep(0.1)
        for _ in range(3):
            dev.write(3, monitor.pkt(5, 0), 1000)
        dev.write(3, monitor.pkt(0xFE, 0x14), 1000)
        bufs, end, product = {0x82: bytearray(), 0x81: bytearray()}, time.time() + 4, b""
        while time.time() < end and not product:
            for ep, size in ((0x82, 64), (0x81, 4096)):
                with contextlib.suppress(usb.core.USBTimeoutError):
                    bufs[ep] += bytes(dev.read(ep, size, 100))
                for pid, d in monitor.take(bufs[ep]):
                    if pid == 0xFF and len(d) >= 4:
                        product = d
        yield dev, struct.unpack_from("<H", product)[0] if product else None, product[4:].split(b"\0")[0].decode("latin1")
    except usb.core.USBError as e:
        sys.exit(f"USB error: {e}" + ("\nNo permission. Add the udev rule from https://github.com/vuksavic/nuvi-kit/wiki/Getting-started." if e.errno == 13 else ""))
    finally:
        usb.util.dispose_resources(dev)
        if driver:
            with contextlib.suppress(usb.core.USBError):
                dev.attach_kernel_driver(0)


def mode_of(hwid, text):
    if hwid is None:
        return "unknown"
    if f"{hwid:04d}" != HWID:
        return "unsupported"
    return "flashing" if "2xx" in text else "running"


def mode(_=None):
    ids = set(monitor.scan().values())
    if "2294" in ids:
        print("mode: storage")
    elif "0003" in ids:
        with session() as (_, hwid, text):
            print(f"mode: {mode_of(hwid, text)}")
            print(f"hardware ID {hwid:04d}: {text}" if hwid is not None else "no answer")
            if mode_of(hwid, text) == "unsupported":
                print("WARNING: this is another model. " + NOTICE)
    else:
        print("mode: none")


def power_off(_=None):
    """Garmin's Turn_Off_Pwr. The way out of a stuck LOADER. Writes nothing."""
    import usb.core
    with session() as (dev, hwid, text):
        if mode_of(hwid, text) != "flashing":
            sys.exit(f"This is for flashing mode and LOADER only. The nüvi says: {text or 'nothing'}")
        dev.write(3, struct.pack("<B3xHxxIH", 0x14, 0x0A, 2, 8), 1000)
    end = time.time() + 10
    while time.time() < end:
        if not monitor.scan():
            print("The nüvi turned off. Unplug the cable, then turn it on with a short slide.")
            return
        time.sleep(0.2)
    sys.exit("The nüvi is still on USB. Unplug it and let the battery run empty if the switch does not work.")


# ---- the owner's own stock firmware, and patches for it ----

def sha256(b):
    return hashlib.sha256(b).hexdigest()


def keep(target, data):
    if not target.exists():
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
    print(f"{target.relative_to(ROOT)} is ready")


def import_firmware(a):
    """Stock firmware from an official GUPDATE.GCD, or from the dump LOADER writes to the SD card."""
    b = Path(a.import_).read_bytes()
    ldr = b""
    if b[:6] == b"GARMIN":
        import gcd_tool
        try:
            parts = gcd_tool.parts(b)
        except ValueError as e:
            sys.exit(f"Refused: {e}.")
        ldr, b = parts.get(0x0008, b""), parts.get(0x02BD, b"")
    fw = b[:IMAGE_SIZE]
    if len(fw) < IMAGE_SIZE or struct.unpack_from("<H", fw, IMAGE_ID)[0] != int(HWID):
        sys.exit(f"Refused: this is not firmware for hardware ID {HWID}.")
    if sha256(fw) in TESTED and sha256(fw) != STOCK_SHA:
        sys.exit(f"This is already modified firmware ({TESTED[sha256(fw)]}). The patches need the stock one.")
    if sha256(fw) != STOCK_SHA:
        sys.exit("This is not stock version 5.10, so the patches do not fit it. Keep the file as your backup.")
    keep(STOCK, fw)
    if sha256(ldr) == LDR_SHA:
        keep(LDR, ldr)
    elif not LDR.exists():
        print("Ldr.bin for the SD card is only inside GUPDATE.GCD, import that file too")


def patch(a):
    import json
    import build_mod
    if not a.patch:
        for f in sorted(build_mod.PATCHES.glob("*.json")):
            print(f"{f.stem:8} {json.loads(f.read_text())['title']}")
        return
    name, *out = a.patch
    if len(out) > 1 or not (build_mod.PATCHES / f"{name}.json").exists():
        sys.exit("use --patch NAME [OUT.bin]; --patch alone lists the names")
    out = Path(out[0]) if out else ROOT / "pulls" / f"firmware_{name}.bin"
    fw = build_mod.image(name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(fw)
    print(check_image(out))
    print(f"{out}\nFor your own nuvi only: it contains Garmin's firmware. Share only the patch.")


# ---- flashing ----

def check_image(path):
    """Returns the image's description, or exits if it must not be flashed."""
    b = Path(path).read_bytes()
    if len(b) != IMAGE_SIZE:
        sys.exit(f"Refused: {len(b)} bytes, expected {IMAGE_SIZE}. This is not main firmware for this model.")
    hwid, version = struct.unpack_from("<HH", b, IMAGE_ID)
    if f"{hwid:04d}" != HWID or b[:4] != bytes.fromhex("020000ea"):
        sys.exit(f"Refused: this image is not for hardware ID {HWID}.")
    sha = hashlib.sha256(b).hexdigest()
    if sha in BROKEN:
        sys.exit(f"Refused: {BROKEN[sha]}.")
    known = "tested on a device: " + TESTED[sha] if sha in TESTED else "NOT TESTED on a device"
    text = f"{Path(path).name}: hardware ID {hwid:04d}, version {version / 100:.2f}, {known}"
    if sum(b) & 0xFF and sha not in TESTED:
        text += "\nWARNING: the checksum byte is wrong, the file may be damaged."
    return text + f"\nsha256 {sha}"


def confirm(a):
    print(NOTICE, file=sys.stderr, flush=True)
    typed = a.confirm
    if typed is None:
        if not sys.stdin.isatty():
            sys.exit(f"Not confirmed. Add --confirm {HWID} if this is hardware ID {HWID}.")
        typed = input(f"This replaces the nüvi's main firmware. Type its hardware ID ({HWID}) to continue: ")
    if typed.strip() != HWID:
        sys.exit("Not confirmed, nothing was written.")


def flash(a):
    print(check_image(a.flash))
    confirm(a)
    print(FLASH_STEPS, flush=True)

    def started():                               # from here on, stopping would leave half a firmware
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN)

    end = time.time() + a.wait
    while (left := end - time.time()) > 0:
        rc = preboot_v8.flash(a.flash, wait=left, started=started)
        if rc not in (4, 5):
            break
        print("Nothing was written. Unplug the nüvi and try again, the tool is still waiting.", flush=True)
        seen = monitor.scan()
        while monitor.scan() == seen and seen and time.time() < end:
            time.sleep(0.3)
    else:
        rc = 1
    if rc == 0:
        print("DONE, the firmware is written. Turning the nüvi off, because the next start can hang at LOADER LOADING... otherwise", flush=True)
        try:
            power_off()
        except (Exception, SystemExit) as e:     # the write is complete either way
            print(f"Turning it off failed ({e}). Unplug the cable and turn the nüvi on with a short slide.\n"
                  "If it hangs at LOADER LOADING..., plug it in and use --power-off.")
    elif rc == 6:
        sys.exit("INTERRUPTED: the firmware on the nüvi is incomplete, so it cannot start.\n"
                 "The bootloader is not affected. Run the same flash again and hold the power switch while plugging in.")
    else:
        sys.exit("Nothing was written: " + {1: "no nüvi in flashing mode was found in time.",
                                             3: "the nüvi did not accept the write."}.get(rc, f"code {rc}."))


# ---- SD card: LOADER on the card copies the nuvi's firmware to it and accepts a flash ----

def card(path):
    root = Path(path)
    if not root.is_dir():
        sys.exit(f"No such folder: {root}")
    if (root / "Garmin/GarminDevice.xml").exists():
        sys.exit("Refused: this looks like the nüvi's internal storage, not the SD card.")
    return root, root / "Garmin/Updater" / HWID


def sd_check(a):
    root, u = card(a.sd_check)
    ldr, last = u / "Ldr.bin", u / "last_id.bin"
    armed = ldr.exists() and (u / "update.txt").exists() and not last.exists()
    print("ARMED: the nüvi starts LOADER at the next power-on" if armed else "not armed: normal start")
    for p in (ldr, u / "update.txt", u / "update.log", last, root / "rgn14.bin"):
        print(f"{p.stat().st_size if p.exists() else 'missing':>10}  {p.relative_to(root)}")
    if ldr.exists() and sha256(ldr.read_bytes()) != LDR_SHA:
        print("WARNING: Ldr.bin is not the one this tool was tested with")
    if (root / "Garmin/GUPDATE.GCD").exists():
        print("WARNING: Garmin/GUPDATE.GCD is on the card")
    if (u / "update.log").exists():
        print((u / "update.log").read_bytes().decode("latin1").strip())


def sd_backup(a, path=None):
    root, u = card(path or a.sd_backup)
    out = ROOT / "pulls" / time.strftime("sd_%Y-%m-%d_%H%M%S")
    found = [p for p in (root / "rgn14.bin", u / "update.txt", u / "update.log", u / "last_id.bin") if p.exists()]
    if not found:
        print("nothing to back up")
        return
    out.mkdir(parents=True)
    for p in found:
        shutil.copyfile(p, out / p.name)
        assert (out / p.name).read_bytes() == p.read_bytes(), f"copy of {p.name} differs"
    b = (root / "rgn14.bin").read_bytes() if (root / "rgn14.bin").exists() else b""
    if len(b) > IMAGE_SIZE and struct.unpack_from("<H", b, IMAGE_ID)[0] == int(HWID):
        (out / "firmware.bin").write_bytes(b[:IMAGE_SIZE])
        print("firmware.bin is the nüvi's own firmware, cut to the size --flash needs")
        if sha256(b[:IMAGE_SIZE]) == STOCK_SHA:
            keep(STOCK, b[:IMAGE_SIZE])
    print(out)


def sd_arm(a):
    root, u = card(a.sd_arm)
    if (u / "Ldr.bin").exists() and sha256((u / "Ldr.bin").read_bytes()) != LDR_SHA:
        sys.exit("Refused: the card has a different Ldr.bin.")
    if not (u / "Ldr.bin").exists() and not LDR.exists():
        sys.exit("stock/Ldr.bin is missing. Use --import with the GUPDATE.GCD for your nüvi first.")
    sd_backup(a, a.sd_arm)
    u.mkdir(parents=True, exist_ok=True)
    if not (u / "Ldr.bin").exists():
        shutil.copyfile(LDR, u / "Ldr.bin")
    (u / "update.txt").write_bytes(SD_SCRIPT)
    (u / "update.log").write_bytes(b"")
    (u / "last_id.bin").unlink(missing_ok=True)
    subprocess.run(["sync", "-f", str(u)])
    print("Armed. Eject the card, put it in and turn the nüvi on without the cable. It goes to LOADER and\n"
          "saves its firmware to rgn14.bin. This needs a firmware that still starts. Then plug the cable in to flash.")


def sd_disarm(a):
    _, u = card(a.sd_disarm)
    if not (u / "Ldr.bin").exists():
        sys.exit("There is no Ldr.bin on this card, nothing to disarm.")
    data = (u / "Ldr.bin").read_bytes()
    if sha256(data) != LDR_SHA:
        sys.exit("Refused: the card has a different Ldr.bin.")
    keep(LDR, data)
    (u / "Ldr.bin").unlink()                     # --sd-arm copies it back
    subprocess.run(["sync", "-f", str(u)])
    print("Disarmed. Eject the card. The nüvi starts normally with it.")


# ---- maps ----

def build_map(a):
    root = card(a.card)[0] if a.card else None   # a wrong folder should not show up after the build
    if a.map_own:
        maps.build_own(a.map_own)
    else:
        maps.build(a.map, a.map_refresh)
    if root:
        maps.copy(root, "gmapsup1.img" if a.map_own else "gmapsupp.img")


# ---- the other tools ----

def live(*args):
    import live as tool
    tool.main([str(x) for x in args])


def files(*args):
    import nuvi as tool
    tool.main([str(x) for x in args])


def build(a):
    kind, *out = a.build
    if kind not in ("row", "touch", "fast", "clock", "display", "apps", "log") or len(out) > 1:
        sys.exit("use --build row, touch, fast, clock, display, apps or log, then optionally OUT.bin")
    sys.exit(subprocess.run([sys.executable, ROOT / "tools/build_mod.py", "1500" if kind == "log" else kind, *out]).returncode)


def watch(hold):
    try:
        monitor.watch(hold)
    except KeyboardInterrupt:
        monitor.log("monitor stopped")


def srf(*args):
    import srf as tool
    tool.main(list(args))


def parser():
    p = argparse.ArgumentParser(description=__doc__ + "\n" + NOTICE, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    acts = {}

    def add(flag, run, help, **kw):
        acts[g.add_argument(flag, help=help, dest=flag[2:].replace("-", "_") + "_" * (flag == "--import"), **kw).dest] = run
    yes = {"action": "store_true"}
    add("--gui", lambda a: gui(), "open the window (default)", **yes)
    add("--mode", mode, "none, storage, running or flashing (LOADER counts as flashing)", **yes)
    add("--monitor", lambda a: watch(False), "log every USB mode change until Ctrl-C", **yes)
    add("--hold", lambda a: watch(True), "monitor, and keep flashing mode open without writing", **yes)
    add("--info", lambda a: live("info"), "running nüvi: product, maps and protocols", **yes)
    add("--report", lambda a: live("report", *a.report), "running nüvi: service report without unit ID and position", nargs="*", metavar="FILE")
    add("--health", lambda a: live("health", a.health), "running nüvi: temperature, voltage and a picture of the service page, default 10 s, 0 = until Ctrl-C", nargs="?", const=10, type=float, metavar="SECONDS")
    add("--clock", lambda a: live("clock", *a.clock), "running nüvi: compare the clock with this PC, --clock set corrects it", nargs="*", metavar="set")
    add("--service-menu", lambda a: live("menu", a.service_menu), "running nüvi: open or leave the hidden diagnostics menu", choices=("on", "off"))
    add("--calibrate", lambda a: live("calibrate"), "running nüvi: open the touch calibration", **yes)
    add("--gps", lambda a: live("gps", a.gps), "running nüvi: live position, default 10 s", nargs="?", const=10, type=float, metavar="SECONDS")
    add("--screenshot", lambda a: live("shot", *a.screenshot), "running nüvi: save the screen as PNG", nargs="*", metavar="FILE")
    add("--remote", lambda a: remote(), "running nüvi: live screen in a window, click to touch (touching needs the touch firmware)", **yes)
    add("--brightness", lambda a: live("bright", a.brightness), "running nüvi: backlight, 7 to 100 percent", type=int, metavar="PERCENT")
    add("--sound", lambda a: live("sound", *a.sound), "running nüvi: play a tone, default 470 Hz for 2 seconds", nargs="*", metavar=("HZ", "SECONDS"))
    add("--show", lambda a: live("show", a.show), "running nüvi: show a picture until you tap it (needs the display firmware)", metavar="PICTURE")
    add("--desk", lambda a: live("desk", a.desk), "running nüvi: this PC's clock, load and memory, 0 = until a tap on the lower edge (needs the display firmware)", nargs="?", const=0, type=float, metavar="SECONDS")
    add("--panel", lambda a: live("panel", *[a.panel] if a.panel else []), "running nüvi: a cockpit of this PC, the music and a departures board, tap to change. FILE: lines like 14:30 Dentist | note (needs the apps firmware and clang)", nargs="?", const="", metavar="FILE")
    add("--page", lambda a: live("page", a.page), "running nüvi: open one of the 99 pages, also hidden ones. Some may crash it (needs the apps firmware)", type=int, metavar="N")
    add("--backup", lambda a: live("backup", a.backup), "running nüvi: copy the bootloader, the settings and the startup picture to a folder. Keep it private (needs the apps firmware)", metavar="FOLDER")
    add("--app", lambda a: live("app", *a.app), "running nüvi: compile a C program and run it from RAM (needs the apps firmware and clang)", nargs="+", metavar=("FILE", "NUMBER"))
    add("--tap", lambda a: live("tap", *a.tap), "running nüvi: touch the screen, 0-319 and 0-239, optionally held", nargs="+", metavar=("X", "Y"))
    add("--splash", lambda a: live("splash", *a.splash), "running nüvi: save the startup picture as PNG", nargs="*", metavar="FILE")
    add("--storage", lambda a: live("storage"), "running nüvi: restart into storage mode (needs the modified firmware)", **yes)
    add("--power-off", power_off, "flashing mode or stuck LOADER: turn the nüvi off", **yes)
    add("--status", lambda a: files("status"), "storage mode: firmware, free space, contents", **yes)
    add("--ls", lambda a: files("ls", *a.ls), "storage mode: list a folder", nargs="*", metavar="FOLDER")
    add("--pull", lambda a: files("pull"), "storage mode: copy screenshots, tracks and logs to pulls/", **yes)
    add("--push", lambda a: files("push", *a.push), "storage mode: add .srf, .jpg, .gpx or .gpi files, or a .c program for the Tools menu; never replaces", nargs="+", metavar="FILE")
    add("--release", lambda a: files("release"), "storage mode: eject", **yes)
    add("--check-image", lambda a: print(check_image(a.check_image)), "check a firmware file without flashing", metavar="FILE")
    add("--flash", flash, "write FILE to the main firmware region (14)", metavar="FILE")
    add("--import", import_firmware, "take the stock firmware out of your GUPDATE.GCD or SD card dump (rgn14.bin)", metavar="FILE")
    add("--patch", patch, "make modified firmware from your stock firmware, alone: list the patches", nargs="*", metavar=("NAME", "OUT"))
    add("--build", build, "for developers: compile the patches again, needs clang: row, touch (row plus remote control), fast (touch with a shorter start), clock (fast, GPS sets the clock back only with a fix), display (clock, PC can use the screen), apps (display, PC can run programs) or log (startup log, untested)", nargs="+", metavar=("KIND", "OUT"))
    add("--sd-check", sd_check, "is this card set to start LOADER?", metavar="CARD")
    add("--sd-backup", sd_backup, "copy the firmware dump and logs from the card to pulls/", metavar="CARD")
    add("--sd-arm", sd_arm, "start LOADER at the next power-on", metavar="CARD")
    add("--sd-disarm", sd_disarm, "start normally again", metavar="CARD")
    add("--vehicle-to-png", lambda a: srf("png", *a.vehicle_to_png), "OUT_0.png and OUT_1.png from a vehicle", nargs=2, metavar=("SRF", "OUT"))
    add("--vehicle-from-png", lambda a: srf("srf", *a.vehicle_from_png), "vehicle from IN_0.png and IN_1.png", nargs=3, metavar=("BASE_SRF", "IN", "OUT_SRF"))
    add("--map-list", lambda a: maps.show_list(a.map_list, a.map_refresh), "list the OpenStreetMap regions, all or those with TEXT in the name", nargs="?", const="", metavar="TEXT")
    add("--map", build_map, "make one map of these regions, maps/gmapsupp.img. The first time downloads 2.9 GB more", nargs="+", metavar="REGION")
    add("--map-own", build_map, "make a second map from your own OSM file, maps/gmapsup1.img, see mods/worlds", metavar="FILE")
    add("--map-copy", lambda a: maps.copy(card(a.map_copy)[0]), "copy that map to the SD card. Keeps the map that is there under another name", metavar="CARD")
    add("--test", lambda a: test(), "self-check, no device needed", **yes)
    p.add_argument("--wait", type=float, default=600, metavar="SECONDS", help="how long --flash waits for flashing mode, default 600")
    p.add_argument("--confirm", metavar="ID", help=f"answer --flash's question in advance: {HWID}")
    p.add_argument("--card", metavar="CARD", help="--map and --map-own also copy the finished map to this SD card")
    p.add_argument("--map-refresh", action="store_true", help="--map downloads newer map data, --map-list a newer list")
    return p, acts


def main(argv):
    p, acts = parser()
    a = p.parse_args(argv)
    if not Path("/sys/bus/usb").is_dir():
        sys.exit("This tool only works on Linux for now.")
    for name, run in acts.items():
        v = getattr(a, name)
        if v is not None and v is not False:
            return run(a)
    gui()


# ---- window ----

MODES = {"none": ("Not connected", "gray40"), "storage": ("Storage mode", "#1f5fa8"), "running": ("Running", "#1d7a33"),
         "flashing": ("Flashing mode or LOADER", "#a85a00"), "unknown": ("Connected, mode unknown", "gray40"),
         "unsupported": ("Another model, not supported", "#b00020")}


def gui():
    import queue, threading
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

    class App:
        def __init__(self, root):
            self.root, self.task, self.mode, self.seen, self.buttons, self.probe = root, None, "none", None, [], None
            self.regions, self.sizes, self.loading, self.answers = {}, {}, False, queue.SimpleQueue()
            root.title("nuvitool")
            root.minsize(760, 620)
            tk.Label(root, text=NOTICE, bg="#fff3cd", fg="#4a3800", wraplength=730, justify="left", padx=10, pady=6).pack(fill="x")
            top = ttk.Frame(root, padding=(10, 8))
            top.pack(fill="x")
            self.light = tk.Label(top, font=("TkDefaultFont", 13, "bold"))
            self.light.pack(side="left")
            self.stop = ttk.Button(top, text="Stop", command=self.kill, state="disabled")
            self.stop.pack(side="right")
            self.busy = ttk.Label(top)
            self.busy.pack(side="right", padx=8)
            tabs = ttk.Notebook(root)
            tabs.pack(fill="x", padx=10)
            self.tab_device(self.tab(tabs, "Device"))
            self.tab_service(self.tab(tabs, "Service"))
            self.tab_files(self.tab(tabs, "Files"))
            self.tab_flash(self.tab(tabs, "Flash firmware"))
            self.tab_card(self.tab(tabs, "SD card"))
            self.tab_make(self.tab(tabs, "Create"))
            self.tab_maps(self.tab(tabs, "Maps"))
            tabs.bind("<<NotebookTabChanged>>", lambda e: self.load_regions() if tabs.index("current") == tabs.index("end") - 1 else None)
            self.text = scrolledtext.ScrolledText(root, height=12, state="disabled", wrap="word", font="TkFixedFont")
            self.text.pack(fill="both", expand=True, padx=10, pady=10)
            root.protocol("WM_DELETE_WINDOW", self.close)
            self.show_mode()
            self.poll()

        def tab(self, tabs, name):
            f = ttk.Frame(tabs, padding=10)
            tabs.add(f, text=name)
            return f

        def button(self, parent, text, command, modes=None):
            """modes: when the button works; None means always. command: option list or function."""
            b = ttk.Button(parent, text=text, command=command if callable(command) else lambda: self.run(command))
            self.buttons.append((b, modes))
            return b

        def rows(self, parent, items):
            for i, (text, command, modes, about) in enumerate(items):
                self.button(parent, text, command, modes).grid(row=i, column=0, sticky="ew", pady=2)
                ttk.Label(parent, text=about, wraplength=430, justify="left").grid(row=i, column=1, sticky="w", padx=10)

        def tab_device(self, f):
            left = ttk.Frame(f)
            left.pack(side="left", anchor="n")
            self.rows(left, [
                ("Device info", ["--info"], ("running",), "Product, versions and maps"),
                ("Desk display", ["--desk"], ("running",), "This PC's clock, load and memory on the nüvi, until you press Stop. Needs the display firmware."),
                ("Desk panel", ["--panel"], ("running",), "Cockpit, music and departures of this PC. Tap the nüvi to change. Needs the apps firmware and clang."),
                ("Remote control", ["--remote"], ("running",), "Live screen, click to touch. Needs the touch firmware."),
                ("Screenshot", ["--screenshot"], ("running",), "Saved in pulls/shots"),
                ("Startup picture", ["--splash"], ("running",), "Saves the current one as PNG"),
                ("GPS, 30 seconds", ["--gps", "30"], ("running",), "Shows your position on this screen"),
                ("Storage mode", ["--storage"], ("running",), "Restarts the nüvi, needs the modified firmware"),
                ("Hold flashing mode", ["--hold"], ("flashing",), "Keeps it open, writes nothing"),
                ("Turn off", ["--power-off"], ("flashing",), "The way out of a stuck LOADER"),
                ("Check mode again", self.start_probe, ("running", "flashing", "unknown", "unsupported"), "Asks the nüvi what it is running")])
            self.picture = tk.Label(f)
            self.picture.pack(side="right", anchor="n")

        def tab_service(self, f):
            self.rows(f, [
                ("Service report", ["--report"], ("running",), "Hardware, software parts, clock and GPS state. Leaves out unit ID and position, so you can share it."),
                ("Health check", ["--health"], ("running",), "Temperature and voltage for 10 seconds, battery state in the picture under Device"),
                ("Health log", ["--health", "0"], ("running",), "The same until you press Stop, as a table in pulls/. Shows the service page meanwhile."),
                ("Set clock", ["--clock", "set"], ("running",), "Copies this PC's time. GPS sets the year 2007 again unless the firmware has the year fix."),
                ("Brightness...", self.brightness, ("running",), "Backlight test. The nüvi may set its own value again."),
                ("Sound test", ["--sound"], ("running",), "Plays a tone for 2 seconds"),
                ("Open service menu", ["--service-menu", "on"], ("running",), "Garmin's hidden diagnostics on the nüvi. Some buttons there change settings."),
                ("Leave service menu", ["--service-menu", "off"], ("running",), "Back to the normal menus. Shows the startup picture first, but does not restart."),
                ("Calibrate screen...", self.calibrate, ("running",), "For taps that land in the wrong place"),
                ("Monitor USB", ["--monitor"], None, "Logs every mode change until you press Stop")])

        def brightness(self):
            percent = simpledialog.askinteger("Brightness", "Backlight in percent, 7 to 100:", minvalue=7, maxvalue=100)
            if percent:
                self.run(["--brightness", str(percent)])

        def calibrate(self):
            if messagebox.askokcancel("Calibrate", "The nüvi will show dots to tap. The result replaces the stored calibration, so tap precisely."):
                self.run(["--calibrate"])

        def tab_files(self, f):
            self.rows(f, [
                ("Status", ["--status"], ("storage",), "Firmware, free space, vehicles, pictures"),
                ("List Garmin folder", ["--ls", "Garmin"], ("storage",), "Read-only"),
                ("Copy to PC", ["--pull"], ("storage",), "Screenshots, tracks and logs, into pulls/"),
                ("Add files...", self.push, ("storage",), "Vehicles (.srf), pictures (.jpg), tracks (.gpx), POIs (.gpi). Never replaces a file."),
                ("Eject", ["--release"], ("storage",), "Always do this before unplugging")])

        def path_row(self, parent, label, pick):
            var = tk.StringVar()
            r = ttk.Frame(parent)
            r.pack(fill="x", pady=(0, 6))
            ttk.Label(r, text=label).pack(side="left")
            ttk.Entry(r, textvariable=var).pack(side="left", fill="x", expand=True, padx=6)
            ttk.Button(r, text="Choose...", command=lambda: var.set(pick() or var.get())).pack(side="left")
            return var

        def tab_flash(self, f):
            self.image = self.path_row(f, "Firmware", lambda: filedialog.askopenfilename(
                initialdir=ROOT, filetypes=[("Firmware image", "*.bin")]))
            r = ttk.Frame(f)
            r.pack(fill="x")
            self.button(r, "Check file", lambda: self.need(self.image, "--check-image")).pack(side="left")
            self.button(r, "Flash...", self.flash, ("none", "running", "flashing", "storage", "unknown")).pack(side="left", padx=6)
            ttk.Label(f, text=FLASH_STEPS, justify="left").pack(anchor="w", pady=(8, 0))

        def tab_card(self, f):
            self.card = self.path_row(f, "SD card folder", lambda: filedialog.askdirectory(mustexist=True))
            r = ttk.Frame(f)
            r.pack(fill="x")
            for text, flag in (("Check", "--sd-check"), ("Back up", "--sd-backup"), ("Arm LOADER", "--sd-arm"), ("Disarm", "--sd-disarm")):
                self.button(r, text, lambda flag=flag: self.need(self.card, flag)).pack(side="left", padx=(0, 6))
            ttk.Label(f, justify="left", wraplength=700, text=(
                "An armed card makes the nüvi start LOADER once. LOADER saves the nüvi's own firmware to the card, "
                "which is the backup to make before the first flash, and it also accepts a flash over USB. "
                "It only works while the nüvi's firmware still starts, so it is not a way back after a bad flash. "
                "Put the card in the PC, not in the nüvi, and eject it afterwards.")).pack(anchor="w", pady=(8, 0))

        def tab_make(self, f):
            self.rows(f, [
                ("Import firmware...", self.import_file, None, "First step: your own GUPDATE.GCD, or rgn14.bin from the SD card"),
                ("Make: remote control", ["--patch", "touch"], None, "Your firmware plus live link, storage command, Service row, remote control and the right year from GPS"),
                ("Make: Service row", ["--patch", "row"], None, "The same without remote control and year fix"),
                ("Vehicle to PNG...", self.vehicle_out, None, "Two sheets of 36 pictures to edit"),
                ("PNG to vehicle...", self.vehicle_in, None, "Then add the .srf file under Files")])

        def tab_maps(self, f):
            top = ttk.Frame(f)
            top.pack(fill="x")
            ttk.Label(top, text="Search").pack(side="left")
            self.search = tk.StringVar()
            self.search.trace_add("write", lambda *_: self.show_regions())
            ttk.Entry(top, textvariable=self.search).pack(side="left", fill="x", expand=True, padx=6)
            ttk.Button(top, text="Refresh list", command=lambda: self.load_regions(True)).pack(side="left")
            both = ttk.Frame(f)
            both.pack(fill="x", pady=6)
            both.columnconfigure((0, 2), weight=1, uniform="lists")
            self.tree = ttk.Treeview(both, show="tree", height=8, selectmode="extended")
            self.tree.grid(row=0, column=0, sticky="nsew")
            bar = ttk.Scrollbar(both, command=self.tree.yview)
            bar.grid(row=0, column=1, sticky="ns")
            self.tree["yscrollcommand"] = bar.set
            self.picked = ttk.Treeview(both, columns=("size",), height=8, selectmode="extended")
            self.picked.heading("#0", text="Selected", anchor="w")
            self.picked.heading("size", text="Download", anchor="e")
            self.picked.column("size", width=90, stretch=False, anchor="e")
            self.picked.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
            self.tree.bind("<Double-1>", lambda e: self.add_regions([self.tree.identify_row(e.y)]))
            self.tree.bind("<Return>", lambda e: self.add_regions(self.tree.selection()))
            self.picked.bind("<Double-1>", lambda e: self.drop_regions([self.picked.identify_row(e.y)]))
            self.picked.bind("<Delete>", lambda e: self.drop_regions(self.picked.selection()))
            r = ttk.Frame(both)
            r.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
            ttk.Button(r, text="Add", command=lambda: self.add_regions(self.tree.selection())).pack(side="left")
            ttk.Button(r, text="Remove", command=lambda: self.drop_regions(self.picked.selection())).pack(side="right")
            self.map_card = self.path_row(f, "SD card folder (optional)", lambda: filedialog.askdirectory(mustexist=True))
            r = ttk.Frame(f)
            r.pack(fill="x")
            self.button(r, "Build map", self.build_map).pack(side="left")
            self.button(r, "Copy to SD card", lambda: self.need(self.map_card, "--map-copy")).pack(side="left", padx=6)
            self.newer = tk.BooleanVar()
            ttk.Checkbutton(r, text="Download newer map data", variable=self.newer).pack(side="left", padx=6)
            ttk.Label(f, justify="left", wraplength=700, text=(
                "Makes one map with routing and address search. The first build also downloads 2.9 GB, once. With a card folder "
                "the finished map is copied to it, and a map that is already there is kept under another name. "
                "Map data © OpenStreetMap contributors, ODbL.")).pack(anchor="w", pady=(8, 0))

        def ask(self, kind, f, *a):
            """Runs f in a thread, poll() gets the answer. Only the main thread may touch the window."""
            def work():
                try:
                    self.answers.put((kind, f(*a), None))
                except (Exception, SystemExit) as e:
                    self.answers.put((kind, None, e))
            threading.Thread(target=work, daemon=True).start()

        def load_regions(self, refresh=False):
            if not self.loading and (refresh or not self.regions):
                self.loading = True
                self.ask("regions", maps.regions, refresh)

        def show_regions(self):
            text = self.search.get().strip()
            show = set(maps.find(self.regions, text))
            show |= {a for i in show for a in maps.above(self.regions, i)}
            self.tree.delete(*self.tree.get_children())

            def fill(parent, node):
                for i in sorted((i for i in show if self.above(i) == parent), key=lambda i: self.regions[i]["name"]):
                    fill(i, self.tree.insert(node, "end", i, text=self.regions[i]["name"], open=bool(text)))
            fill(None, "")

        def above(self, i):
            return next(maps.above(self.regions, i), None)

        def add_regions(self, ids):
            for i in ids:
                if i and not self.picked.exists(i):
                    self.picked.insert("", "end", i, text=self.regions[i]["name"], values=(self.sizes.get(i, "..."),))
                    if i not in self.sizes:
                        self.ask("size", lambda i=i: (i, maps.mb(maps.size_of(self.regions[i]["url"])[1])))
            return "break"                       # a double click should not also open the branch

        def drop_regions(self, ids):
            self.picked.delete(*filter(None, ids))

        def build_map(self):
            ids = self.picked.get_children()
            if not ids:
                return messagebox.showinfo("nuvitool", "Add one or more regions first.")
            self.run(["--map", *ids] + (["--card", self.map_card.get()] if self.map_card.get() else [])
                     + ["--map-refresh"] * self.newer.get())

        def take_answers(self):
            while not self.answers.empty():
                kind, answer, error = self.answers.get()
                if kind == "regions":
                    self.loading = False
                if error:
                    self.say(f"{error}\n")
                elif kind == "regions":
                    self.regions = answer
                    self.show_regions()
                else:
                    self.sizes[answer[0]] = answer[1]
                    if self.picked.exists(answer[0]):
                        self.picked.set(answer[0], "size", answer[1])

        def need(self, var, flag):
            if var.get():
                self.run([flag, var.get()])
            else:
                messagebox.showinfo("nuvitool", "Choose a file or folder first.")

        def push(self):
            names = filedialog.askopenfilenames(filetypes=[("nüvi files", "*.srf *.jpg *.jpeg *.gpx *.gpi *.c")])
            if names and messagebox.askokcancel("Add files", "Copy these to the nüvi?\n\n" + "\n".join(Path(n).name for n in names)):
                self.run(["--push", *names])

        def flash(self):
            if not self.image.get():
                return messagebox.showinfo("nuvitool", "Choose a firmware file first.")
            r = subprocess.run([sys.executable, __file__, "--check-image", self.image.get()], capture_output=True, text=True)
            if r.returncode:
                return messagebox.showerror("Firmware refused", r.stderr)
            typed = simpledialog.askstring("Flash firmware", f"{r.stdout}\n{NOTICE}\n\nThis replaces the nüvi's main firmware. "
                                           f"Type the hardware ID of your nüvi to continue ({HWID} is the only supported one):", parent=self.root)
            if typed is not None:
                self.run(["--flash", self.image.get(), "--confirm", typed or "none"])

        def import_file(self):
            name = filedialog.askopenfilename(filetypes=[("Garmin firmware", "*.GCD *.gcd *.bin")])
            if name:
                self.run(["--import", name])

        def vehicle_out(self):
            src = filedialog.askopenfilename(filetypes=[("Vehicle", "*.srf")])
            out = src and filedialog.asksaveasfilename(title="Name for the two pictures, without _0 and _1", initialfile=Path(src).stem)
            if out:
                self.run(["--vehicle-to-png", src, out.removesuffix(".png")])

        def vehicle_in(self):
            base = filedialog.askopenfilename(title="Original vehicle", filetypes=[("Vehicle", "*.srf")])
            png = base and filedialog.askopenfilename(title="Edited picture ending in _0.png", filetypes=[("First picture", "*_0.png")])
            out = png and filedialog.asksaveasfilename(title="Save vehicle as", defaultextension=".srf")
            if out:
                self.run(["--vehicle-from-png", base, png.removesuffix("_0.png"), out])

        def spawn(self, args, path):
            # Output goes to a file, not a pipe: if this window dies, a running flash is not cut off.
            with open(path, "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                return subprocess.Popen([sys.executable, "-u", __file__, *args], stdin=subprocess.DEVNULL,
                                        stdout=f, stderr=subprocess.STDOUT, start_new_session=True)

        def run(self, args):
            if self.task or self.probe:
                return self.say("Busy, wait for the current action to finish.\n")
            logs = ROOT / "pulls/logs"
            logs.mkdir(parents=True, exist_ok=True)
            path = logs / (time.strftime("%Y-%m-%d_%H%M%S") + args[0].replace("--", "_") + ".log")
            private = args[0] == "--gps"             # shows the position, so no log is kept
            if private:
                fd, path = tempfile.mkstemp(prefix="nuvitool_")
                os.close(fd)
            self.say(f"\n> {' '.join(args)}\n")
            self.task = self.spawn(args, path)
            self.args, self.out, self.last = args, open(path, errors="replace"), ""
            if private:
                os.unlink(path)                      # both sides have it open, so it works until they close it
            self.busy["text"] = args[0][2:]
            self.show_mode()

        def writing(self):
            return self.task and self.args[0] == "--flash" and "STATUS 0x004a: 00 00" in self.last

        def kill(self):
            if self.task and not self.writing():
                self.task.send_signal(signal.SIGINT)

        def close(self):
            if self.writing():
                return messagebox.showwarning("nuvitool", "The firmware is being written. Wait until it is done.")
            self.kill()
            self.root.destroy()

        def start_probe(self):
            if not self.task and not self.probe:
                fd, name = tempfile.mkstemp(prefix="nuvitool_")     # unpredictable name, only readable by this user
                os.close(fd)
                self.probe_path = Path(name)
                self.probe = self.spawn(["--mode"], self.probe_path)
                self.show_mode()

        def say(self, s):
            self.text["state"] = "normal"
            for line in s.splitlines(keepends=True):
                if re.match(r" +\d+/\d+ \(", line) and re.match(r" +\d+/\d+ \(", self.text.get("end-2l", "end-1l")):
                    self.text.delete("end-2l", "end-1l")            # progress stays on one line
                self.text.insert("end", line)
            self.text["state"] = "disabled"
            self.text.see("end")

        def show_mode(self):
            text, color = MODES[self.mode]
            self.light.config(text="● " + text, fg=color)
            idle = not self.task and not self.probe
            for b, modes in self.buttons:
                b["state"] = "normal" if idle and (modes is None or self.mode in modes) else "disabled"
            self.stop["state"] = "normal" if self.task and not self.writing() else "disabled"

        def poll(self):
            self.take_answers()
            now = monitor.scan()
            if now != self.seen:
                ids = set(now.values())
                self.mode = "storage" if "2294" in ids else "unknown" if "0003" in ids else "none"
                self.say(time.strftime("%T  ") + ("USB: " + ", ".join(monitor.MODES.get(i, i) for i in ids) if ids else "USB: no nüvi") + "\n")
                self.seen, self.asked = now, False
                self.show_mode()
            if self.mode == "unknown" and not self.asked and not self.task and not self.probe:
                self.asked = True
                self.start_probe()
            if self.probe and self.probe.poll() is not None:
                out = self.probe_path.read_text(errors="replace")
                self.probe_path.unlink()
                self.probe = None
                found = re.search(r"mode: (\w+)", out)
                if found and found[1] in MODES and self.mode != "storage" and self.seen:
                    self.mode = found[1]
                self.say(out)
                self.show_mode()
            if self.task:
                done = self.task.poll()
                new = self.out.read()
                if new:
                    was = self.writing()
                    self.last += new
                    self.say(new)
                    if self.writing() != was:
                        self.busy["text"] = "WRITING, do not unplug"
                        self.show_mode()
                if done is not None:
                    self.out.close()
                    self.say("finished\n" if done == 0 else "stopped\n" if done < 0 or done == 130 else f"failed (code {done})\n")
                    self.task = None
                    self.busy["text"] = ""
                    if done == 0 and self.args[0] in ("--screenshot", "--splash", "--health"):
                        self.show_picture(self.last.strip().splitlines()[-1])
                    self.show_mode()
            self.root.after(200, self.poll)

        def show_picture(self, path):
            from PIL import Image, ImageTk
            self.photo = ImageTk.PhotoImage(Image.open(path))
            self.picture["image"] = self.photo

    root = tk.Tk()
    app = App(root)
    root.mainloop()
    return app


def remote():
    """Live screen. One thread owns the USB link, the window only passes on clicks and shows pictures."""
    import queue, threading
    import tkinter as tk
    import usb.core
    import live as tool
    from PIL import Image, ImageTk
    ZOOM = 2
    root = tk.Tk()
    root.title("nüvi 250")
    root.resizable(False, False)
    screen = tk.Label(root, width=320 * ZOOM, height=240 * ZOOM, image=tk.PhotoImage(width=1, height=1), bg="black", bd=0)
    screen.pack()
    status = tk.Label(root, text="Connecting...", anchor="w", padx=8, pady=4)
    status.pack(fill="x")
    clicks, shown, stop, pointer = queue.Queue(), queue.Queue(), threading.Event(), [0, 0]

    def place(e):
        return [min(max(e.x // ZOOM, 0), 319), min(max(e.y // ZOOM, 0), 239)]
    def press(e):
        pointer[:] = place(e)
        clicks.put((True, *pointer))
    def drag(e):
        pointer[:] = place(e)
    def release(e):
        clicks.put((False, *place(e)))
    screen.bind("<Button-1>", press)
    screen.bind("<B1-Motion>", drag)
    screen.bind("<ButtonRelease-1>", release)

    def work():
        last = None                              # where the finger is now, None = lifted
        moved = False
        def send(link, state, at):
            try:
                tool.touch(link, state, *at)
                return True
            except SystemExit as e:
                shown.put(str(e))
        try:
            with tool.Link() as link:
                shown.put("Click to touch, hold and drag also work.")
                while not stop.is_set():
                    while not clicks.empty():
                        down, *at = clicks.get()
                        if down:
                            last, moved = (at if send(link, 0, at) else None), False
                            time.sleep(0.05)
                        elif last:
                            if max(abs(at[0] - last[0]), abs(at[1] - last[1])) > 10:
                                moved = send(link, 1, at)
                            send(link, 3 if moved else 2, at)
                            last = None
                    if last:
                        at = list(pointer)
                        far = max(abs(at[0] - last[0]), abs(at[1] - last[1])) > 10
                        send(link, 1 if far else 4, at if far else last)
                        if far:
                            last, moved = at, True
                    shown.put(tool.shot(link).resize((320 * ZOOM, 240 * ZOOM), Image.NEAREST))
                if last:
                    send(link, 3 if moved else 2, last)
        except (SystemExit, usb.core.USBError) as e:
            print(e)
            shown.put(f"Stopped: {e}")

    def update():
        while not shown.empty():
            new = shown.get()
            if isinstance(new, str):
                status["text"] = new
            else:
                root.photo = ImageTk.PhotoImage(new)
                screen["image"] = root.photo
        root.after(50, update)
    thread = threading.Thread(target=work)
    signal.signal(signal.SIGINT, lambda *_: root.destroy())
    thread.start()
    update()
    try:
        root.mainloop()
    finally:
        stop.set()                               # the thread lifts the finger and closes the link
        thread.join(10)


def test():
    p, acts = parser()
    assert p.parse_args(["--gps"]).gps == 10 and p.parse_args(["--ls"]).ls == [] and p.parse_args([]).ls is None
    a = p.parse_args(["--map", "serbia", "us/georgia", "--card", "X", "--map-refresh"])
    assert a.map == ["serbia", "us/georgia"] and a.card == "X" and a.map_refresh and p.parse_args(["--map-list"]).map_list == ""
    assert mode_of(660, "nüvi 2xx") == "flashing" and mode_of(660, "nüvi 250") == "running"
    assert mode_of(834, "nüvi 2xx") == "unsupported" and mode_of(None, "") == "unknown"

    def refused(f, *a):
        try:
            f(*a)
        except SystemExit as e:
            return e.code not in (0, None)
        return False
    ns = lambda **k: argparse.Namespace(**{"confirm": None, **k})
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
        d = Path(d)
        good = bytearray(IMAGE_SIZE)
        good[:4] = bytes.fromhex("020000ea")
        struct.pack_into("<HH", good, IMAGE_ID, 660, 599)
        good[-1] = -sum(good) & 0xFF
        (d / "good.bin").write_bytes(good)
        assert "NOT TESTED" in check_image(d / "good.bin") and "WARNING" not in check_image(d / "good.bin")
        (d / "bad.bin").write_bytes(good[:-1] + b"\x55")
        assert "WARNING" in check_image(d / "bad.bin")
        struct.pack_into("<H", good, IMAGE_ID, 834)
        (d / "other.bin").write_bytes(good)
        (d / "short.bin").write_bytes(good[:-4])
        assert refused(check_image, d / "other.bin") and refused(check_image, d / "short.bin")
        assert refused(confirm, ns(confirm="0834")) and not refused(confirm, ns(confirm="0660"))
        global ROOT, LDR, LDR_SHA, STOCK, STOCK_SHA
        real = ROOT, LDR, LDR_SHA, STOCK, STOCK_SHA
        ROOT, LDR, STOCK, LDR_SHA = d, d / "stock/Ldr.bin", d / "stock/firmware.bin", sha256(b"loader")
        c, u = d / "card", d / "card/Garmin/Updater/0660"
        c.mkdir()
        assert refused(sd_arm, ns(sd_arm=c)) and not u.exists()                 # no Ldr.bin yet
        keep(LDR, b"loader")
        for _ in range(2):
            sd_arm(ns(sd_arm=c))
            assert (u / "Ldr.bin").read_bytes() == b"loader" and not (u / "last_id.bin").exists()
            (u / "last_id.bin").write_bytes(b"this nuvi's chip ID")
            sd_disarm(ns(sd_disarm=c))
            assert not (u / "Ldr.bin").exists() and LDR.read_bytes() == b"loader"
        for f in ("good.bin", "other.bin", "short.bin"):
            assert refused(import_firmware, ns(import_=d / f)) and not STOCK.exists()
        STOCK_SHA = sha256((d / "good.bin").read_bytes())
        (d / "rgn14.bin").write_bytes((d / "good.bin").read_bytes() + b"\xff" * 1000)
        import_firmware(ns(import_=d / "rgn14.bin"))
        assert STOCK.read_bytes() == (d / "good.bin").read_bytes()
        ROOT, LDR, LDR_SHA, STOCK, STOCK_SHA = real
        (u / "Ldr.bin").write_bytes(b"x")
        assert refused(sd_arm, ns(sd_arm=c)) and refused(sd_disarm, ns(sd_disarm=c))
        (c / "Garmin/GarminDevice.xml").touch()
        assert refused(sd_check, ns(sd_check=c))
        real_build, built = maps.build, []
        maps.build = lambda *a: built.append(a)
        assert refused(build_map, ns(card=c, map=["serbia"], map_own=None, map_refresh=False)) and not built
        maps.build = real_build
    print("ok")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        sys.exit(130)
