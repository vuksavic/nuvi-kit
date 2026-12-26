#!/usr/bin/env python3
"""maps.py: OpenStreetMap regions as one map for the nuvi. nuvitool.py uses it for its --map options.

  maps.py test             self-check, no device and no internet needed

Geofabrik's extracts of the picked regions are merged, cut into tiles (splitter) and compiled
(mkgmap). Everything is downloaded into maps/ when it is needed for the first time, also Java
if the PC has none. Map data: (c) OpenStreetMap contributors, ODbL.
"""
import contextlib, difflib, fcntl, filecmp, hashlib, http.client, json, mmap, os, platform, re, shutil, struct
import subprocess, sys, tarfile, tempfile, time, urllib.error, urllib.request, zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAPS = ROOT / "maps"
INDEX = "https://download.geofabrik.de/index-v1-nogeom.json"
DATA = {"bounds.zip": "https://www.thkukuk.de/osm/data/bounds-latest.zip",       # for the address search
        "sea.zip": "https://www.thkukuk.de/osm/data/sea-latest.zip"}
JARS = {"mkgmap-r4924": "b2170799b61a95d4fc258e8e4fb4e21396809e0390789178f94c77109f8e0d84",
        "splitter-r654": "87b0ca0e827bef556341f66ec8dd7f48eea2a479d1ff3659caa5d6f0e9a9b68c"}
JAVA = "https://api.adoptium.net/v3/assets/latest/21/hotspot?architecture={}&image_type=jre&os=linux&vendor=eclipse"
SPACE = 3.5                  # working space per byte of extracts, Serbia + Croatia + Hungary needed 3.4
LARGEST = 477282304          # the largest map we had in a nuvi
FAT_MAX = (4 << 30) - 1
RESERVE = 1 << 20
NET_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError)

SERBIAN = {"serbia", "montenegro", "bosnia-herzegovina", "kosovo"}
CYRILLIC = dict(zip("АБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШ",
                    "A B V G D Dj E Z Z I J K L Lj M N Nj O P R S T C U F H C C Dz S".split()))
CYRILLIC |= {c.lower(): l.lower() for c, l in CYRILLIC.items()}
# Settlements are admin_level 9 in Serbia. Belgrade is split per municipality, but the search needs one city.
CITIES = """# Serbia
mkgmap:country=SRB & mkgmap:city!=* & mkgmap:admin_level9 ~ '(Београд|Beograd).*' { set mkgmap:city='Београд' }
mkgmap:country=SRB & mkgmap:city!=* & mkgmap:admin_level9=* { set mkgmap:city='${mkgmap:admin_level9}' }

"""


def mb(n):
    return f"{n / 1e3:.0f} kB" if n < 1e6 else f"{n / 1e6:.0f} MB" if n < 1e9 else f"{n / 1e9:.1f} GB"


# ---- downloads ----

def request(url, **headers):
    return urllib.request.Request(url, headers={"User-Agent": "maps.py", **headers})      # Adoptium refuses Python's own


def size_of(url):
    """(final URL, bytes). Geofabrik's "latest" leads to a file with a date, whose checksum always fits."""
    r = request(url)
    r.method = "HEAD"
    with urllib.request.urlopen(r, timeout=30) as f:
        return f.url, int(f.headers.get("Content-Length") or 0)


def digest(path, kind="sha256"):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, kind).hexdigest()


def whole_zip(path):
    try:
        with zipfile.ZipFile(path) as z:
            return z.testzip() is None
    except (zipfile.BadZipFile, EOFError, OSError):
        return False


def part_of(target):
    return target.with_name(target.name + ".part"), target.with_name(target.name + ".part.json")


def download(url, target, check):
    """Continues a partial download, but only if the server says that it is still the same file."""
    part, info = part_of(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fails = 0
    while True:
        have = part.stat().st_size if part.exists() and info.exists() else 0
        known = json.loads(info.read_text()) if have else {"size": 0}
        if have and have == known["size"]:
            break
        req = request(url, **({"Range": f"bytes={have}-", "If-Range": known["tag"]} if have and known["tag"] else {}))
        before = have
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    have = before = 0
                size = have + int(r.headers.get("Content-Length") or 0)
                tag = r.headers.get("ETag") or ""
                if not tag or tag.startswith("W/"):
                    tag = r.headers.get("Last-Modified") or ""
                with open(part, "ab" if have else "wb") as f:
                    info.write_text(json.dumps({"tag": tag, "size": size}))
                    shown = time.time()
                    while block := r.read(1 << 18):
                        f.write(block)
                        have += len(block)
                        if time.time() - shown > 1:
                            shown = time.time()
                            progress(have // 10**6, max(size // 10**6, 1), f"MB, {target.name}")
            if have == size or not size:
                break
            error = "the connection was cut"
        except urllib.error.HTTPError as e:
            if e.code != 416 and e.code < 500:
                sys.exit(f"Download failed: {url}: {e}")
            if e.code == 416:                    # the partial file does not fit to the one on the server
                part.unlink()
            error = e
        except NET_ERRORS as e:
            if isinstance(e, OSError) and e.errno == 28:
                sys.exit("The disk is full.")
            error = e
        fails = 0 if have > before else fails + 1
        if fails == 4:
            sys.exit(f"Download failed: {url}: {error}\nRun it again later, it continues where it stopped.")
        print(f"{error}, trying again", flush=True)
        time.sleep(2 * fails)
    print(f"checking {target.name}, {mb(part.stat().st_size)}", flush=True)
    good = check(part)
    info.unlink(missing_ok=True)
    if not good:
        part.unlink()
        sys.exit(f"{target.name} arrived damaged and was deleted. Run it again.")
    part.replace(target)


def progress(done, total, what):
    line = f"  {done}/{total} ({100 * done // total} %) {what}"
    print(f"\r{line}  " if sys.stdout.isatty() else line, end="" if sys.stdout.isatty() and done < total else "\n", flush=True)


def fetch(url):
    with urllib.request.urlopen(request(url), timeout=60) as r:
        return r.read()


# ---- regions ----

def regions(refresh=False):
    """{ID: {name, parent, url}} from Geofabrik, or the copy from last time."""
    file = MAPS / "data/regions.json"
    if refresh or not file.exists():
        try:
            found = {}
            for f in json.loads(fetch(INDEX))["features"]:
                p = f["properties"]
                if url := p.get("urls", {}).get("pbf"):
                    found[p["id"]] = {"name": p["name"], "parent": p.get("parent"), "url": url}
        except NET_ERRORS as e:
            sys.exit(f"The list of regions is not reachable: {e}")
        except (ValueError, KeyError):
            found = {}
        if not found:
            sys.exit("Geofabrik's list of regions has an unknown format.")
        file.parent.mkdir(parents=True, exist_ok=True)
        new = file.with_suffix(".new")
        new.write_text(json.dumps(found))
        new.replace(file)
    return json.loads(file.read_text())


def find(known, text):
    text = text.casefold()
    return sorted((i for i in known if text in i or text in known[i]["name"].casefold()), key=lambda i: known[i]["name"])


def above(known, i):
    """The regions that contain this one, nearest first."""
    while (i := known.get(i, {}).get("parent")) in known:
        yield i


def pick(ids, known):
    for i in ids:
        if i not in known:
            near = find(known, i)[:5] if len(i) > 2 else []
            near = near or difflib.get_close_matches(i, known, 5)
            sys.exit(f"Unknown region: {i}." + (f" Similar: {', '.join(near)}." if near else "") + " --map-list shows all.")
    ids = list(dict.fromkeys(ids))
    out = []
    for i in ids:
        if inside := next((a for a in above(known, i) if a in ids), None):
            print(f"{known[i]['name']} is part of {known[inside]['name']} and is left out")
        else:
            out.append(i)
    return out


def show_list(text, refresh=False):
    known = regions(refresh)
    for i in find(known, text):
        print(f"{i:32} {known[i]['name']}" + "".join(f", {known[a]['name']}" for a in above(known, i)))


def cached(i):
    return max((MAPS / "osm").glob(i.replace("/", "_") + "-" + "[0-9]" * 6 + ".osm.pbf"), default=None)


def newest(i, known):
    """(URL, target file, bytes) of the newest extract."""
    url, size = size_of(known[i]["url"])
    date = re.search(r"-(\d{6})\.osm\.pbf$", url)
    return url, MAPS / "osm" / f"{i.replace('/', '_')}-{date[1] if date else time.strftime('%y%m%d')}.osm.pbf", size


def get_extract(url, target):
    stem = target.name[:-len("YYMMDD.osm.pbf")]
    for p in target.parent.glob(stem + "[0-9]" * 6 + ".osm.pbf.part*"):
        if not p.name.startswith(target.name):
            p.unlink()                           # the rest of an older date can not be continued
    md5 = fetch(url + ".md5").split()[0].decode()
    download(url, target, lambda p: digest(p, "md5") == md5)
    for p in target.parent.glob(stem + "[0-9]" * 6 + ".osm.pbf"):
        if p != target:
            p.unlink()


# ---- the programs ----

def works(java):
    """Java 8 or newer? Some systems have a "java" that only says where to get one."""
    try:
        r = subprocess.run([java, "-version"], capture_output=True, text=True)
    except OSError:
        return False
    v = re.search(r'version "(?:1\.)?(\d+)', r.stderr + r.stdout)
    return r.returncode == 0 and bool(v) and int(v[1]) >= 8


def unpack(archive, folder):
    """Into a new folder that only gets its name when it is complete."""
    tmp = folder.with_name(folder.name + ".new")
    shutil.rmtree(tmp, ignore_errors=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
    else:
        with tarfile.open(archive) as t:
            t.extractall(tmp, filter="data")
    tmp.replace(folder)
    archive.unlink()


def own_java():
    return next((MAPS / "tools/java").glob("*/bin/java"), None)


def find_java():
    java = shutil.which("java")
    return java if java and works(java) else own_java()


def get_java():
    arch = {"x86_64": "x64", "aarch64": "aarch64"}.get(platform.machine())
    if not arch:
        sys.exit("There is no Java download for this kind of PC. Install Java 8 or newer.")
    print("No Java found, downloading a copy into maps/tools/java", flush=True)
    p = json.loads(fetch(JAVA.format(arch)))[0]["binary"]["package"]
    archive = MAPS / "tools/java.tar.gz"
    download(p["link"], archive, lambda f: digest(f) == p["checksum"])
    unpack(archive, MAPS / "tools/java")
    java = own_java()
    if not java or not works(java):
        sys.exit("The downloaded Java does not run on this PC. Install Java 8 or newer.")
    return java


def run_java(java, args, log, step, count=lambda: None):
    """count() gives (done, total) for the progress line."""
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2 >> 20
    with open(log, "ab") as f:
        start = f.tell()
        p = subprocess.Popen([java, f"-Xmx{memory}m", *map(str, args)], stdin=subprocess.DEVNULL, stdout=f, stderr=f)
        try:
            last = None
            while p.poll() is None:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.wait(2)
                if (now := count()) and now != last:
                    progress(*now, step)
                    last = now
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    with open(log, "rb") as f:
        f.seek(start)
        text = f.read().decode("utf-8", "replace")
    failed = re.search(r"Number of (?:MapFailed|Exit)Exceptions: [1-9]", text)
    if p.returncode or failed:
        why = ("Java ran out of memory. Pick fewer or smaller regions." if "OutOfMemoryError" in text else
               "The disk is full." if "No space left" in text else "\n".join(text.strip().splitlines()[-5:]))
        sys.exit(f"{step} failed: {why}\nComplete output: {log}")


# ---- build ----

def merge(files, out):
    """Sorted extracts into one file. Neighbours share objects at the border, the newest version wins."""
    import osmium
    double = 0
    with osmium.SimpleWriter(str(out), overwrite=True) as w:
        for group in osmium.zip_processors(*[osmium.FileProcessor(str(f)) for f in files]):
            same = [o for o in group if o is not None]
            double += len(same) - 1
            w.add(max(same, key=lambda o: o.version))
    print(f"{double} objects were in more than one region")


def serbian_table(text):
    """mkgmap's table for Cyrillic letters is made for Russian. This is the official Serbian spelling, without accents."""
    out = []
    for line in text.splitlines():
        m = re.match(r"U\+([0-9a-fA-F]{4})\s+(\S+)(.*)", line)
        if m and (c := chr(int(m[1], 16))) in CYRILLIC:
            line = f"U+{m[1]} {CYRILLIC[c]:<12}{m[3].strip()}"
        out.append(line)
    return "\n".join(out) + "\n"


def label(names):
    n, date = len(names), time.strftime(" %Y-%m")
    while n > 1 and len("OSM " + ", ".join(names[:n]) + f" +{len(names) - n}" + date) > 50:
        n -= 1
    more = f" +{len(names) - n}" if n < len(names) else ""
    return ("OSM " + ", ".join(names[:n]))[:50 - len(more + date)] + more + date


def check(img, tiles):
    """Tiles, routing and search index of a gmapsupp.img. Returns a summary or exits."""
    with open(img, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
        if len(b) < 0x600 or b[0] or b[0x10:0x16] != b"DSKIMG":
            sys.exit("The result is not a Garmin map.")
        block, off = 1 << (b[0x61] + b[0x62]), b[0x40] * 512
        sizes, blocks = {}, defaultdict(list)
        for i in range(off, struct.unpack_from("<I", b, off + 12)[0], 512):
            if b[i] == 1:
                k = b[i + 1:i + 9].decode("latin1"), b[i + 9:i + 12].decode("latin1")
                if b[i + 0x11] == 0:
                    sizes[k] = struct.unpack_from("<I", b, i + 12)[0]
                blocks[k] += [x for x in struct.unpack_from("<240H", b, i + 0x20) if x != 0xFFFF]
        kinds = Counter(t for _, t in sizes)
        missing = [t for t in tiles if (t, "TRE") not in sizes]
        if missing or not tiles:
            sys.exit(f"The map is incomplete, missing tiles: {', '.join(missing) or 'all'}")
        if not kinds["NOD"] or not kinds["NET"] or not kinds["MDR"]:
            sys.exit("The map has no routing data or no search index.")
        s, w, n, e = 90, 180, -90, -180
        for t in tiles:
            at = blocks[t, "TRE"][0] * block + 0x15
            north, east, south, west = (int.from_bytes(b[at + 3 * i:at + 3 * i + 3], "little", signed=True) * 360 / 2**24
                                        for i in range(4))
            s, w, n, e = min(s, south), min(w, west), max(n, north), max(e, east)
        return f"{mb(len(b))}, {len(tiles)} tiles, latitude {s:.1f} to {n:.1f}, longitude {w:.1f} to {e:.1f}"


@contextlib.contextmanager
def work_folder():
    MAPS.mkdir(exist_ok=True)
    with open(MAPS / ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("Another map is being built.")
        work = MAPS / "work"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        try:
            yield work
        finally:
            shutil.rmtree(work, ignore_errors=True)


def build(ids, refresh=False):
    known = regions()
    ids = pick(ids, known)
    if len(ids) > 1:
        try:
            from osmium import zip_processors    # noqa: F401, new in version 4
        except ImportError:
            sys.exit("More than one region needs the Python package osmium, version 4 or newer:\n  pip install osmium\n"
                     "Some distributions call it python-osmium or python3-pyosmium.")
    with work_folder() as work:
        try:
            files, missing, need = collect(ids, known, refresh)
        except NET_ERRORS as e:
            sys.exit(f"The download server is not reachable: {e}")
        free = shutil.disk_usage(MAPS).free
        print(f"To download: {mb(missing)}. Needed on the disk: {mb(need)}, free: {mb(free)}", flush=True)
        if need > free:
            sys.exit("Not enough free space. Nothing was downloaded.")
        try:
            java = prepare(files)
        except NET_ERRORS as e:
            sys.exit(f"Download failed: {e}")
        compile_map(java, work, ids, known, [f for _, f, _ in files])


def collect(ids, known, refresh):
    """What to use and what is missing: [(URL or None, file, bytes)], bytes to download, bytes needed in total."""
    files = []
    for i in ids:
        have = cached(i)
        if have and not refresh:
            print(f"{known[i]['name']}: using the data of 20{have.name[-14:-8]}")
            files.append((None, have, have.stat().st_size))
        else:
            url, target, size = newest(i, known)
            files.append((None if target.exists() else url, target, size))
    todo = [(f, n) for url, f, n in files if url]
    todo += [(MAPS / "data" / n, size_of(url)[1]) for n, url in DATA.items() if not (MAPS / "data" / n).exists()]
    missing = sum(max(n - (part_of(f)[0].stat().st_size if part_of(f)[0].exists() else 0), 0) for f, n in todo)
    programs = 0 if find_java() and all((MAPS / "tools" / j).exists() for j in JARS) else 250 * 10**6
    return files, missing, int(missing + programs + SPACE * sum(n for _, _, n in files))


def prepare_programs():
    """Downloads mkgmap, splitter and Java if they are missing -> the path of Java."""
    for name, sha in JARS.items():
        if not (MAPS / "tools" / name).exists():
            archive = MAPS / "tools" / f"{name}.zip"
            download(f"https://www.mkgmap.org.uk/download/{name}.zip", archive, lambda p: digest(p) == sha)
            unpack(archive, MAPS / "tools" / name)
    return find_java() or get_java()


def prepare(files):
    java = prepare_programs()
    for url, target, _ in files:
        if url:
            get_extract(url, target)
    for name, url in DATA.items():
        if not (MAPS / "data" / name).exists():
            download(url, MAPS / "data" / name, whole_zip)
    return java


def log_file():
    logs = ROOT / "pulls/logs"
    logs.mkdir(parents=True, exist_ok=True)
    return logs / time.strftime("%Y-%m-%d_%H%M%S_map_programs.log")


def compile_map(java, work, ids, known, files):
    log, splitter = log_file(), MAPS / "tools/splitter-r654/splitter-r654"
    source = files[0]
    if len(files) > 1:
        print("Step 1 of 3: joining the regions", flush=True)
        source = work / "merged.osm.pbf"
        merge(files, source)
    print("Step 2 of 3: cutting into tiles", flush=True)
    tiles = work / "tiles"
    name = label([known[i]["name"] for i in ids])
    run_java(java, ["-jar", splitter / "splitter.jar", "--mapid=63250001", "--max-nodes=1000000", f"--description={name}",
                    f"--output-dir={tiles}", source], log, "splitter")
    if source.parent == work:
        source.unlink()
    numbers = re.findall(r"^mapname: (\d+)", (tiles / "template.args").read_text(), re.M)

    print("Step 3 of 3: compiling", flush=True)
    mkgmap_run(java, work, log, name, numbers, "gmapsupp.img", bool(SERBIAN & set(ids)), [
        f"--bounds={MAPS}/data/bounds.zip", "--location-autofill=is_in,nearest", f"--precomp-sea={MAPS}/data/sea.zip"],
        ["-c", tiles / "template.args"])


def mkgmap_run(java, work, log, name, numbers, result, serbian, options, files):
    """Compiles tiles with these numbers into maps/RESULT."""
    mkgmap = MAPS / "tools/mkgmap-r4924/mkgmap-r4924"
    style, table, out = work / "style", work / "table", work / "out"
    shutil.copytree(mkgmap / "examples/styles/default", style)
    address = style / "inc/address"
    address.write_text(CITIES + address.read_text("utf-8"), "utf-8")
    out.mkdir()
    table.mkdir()
    if serbian:
        letters = "chars/ascii/row04.trans"
        (table / letters).parent.mkdir(parents=True)
        with zipfile.ZipFile(mkgmap / "mkgmap.jar") as z:
            (table / letters).write_text(serbian_table(z.read(letters).decode("utf-8")), "utf-8")
    family = numbers[0][:4]
    run_java(java, [
        "-cp", f"{table}:{mkgmap}/mkgmap.jar:{mkgmap}/lib/*",         # the first table on the path wins
        "uk.me.parabola.mkgmap.main.Main", f"--output-dir={out}", f"--style-file={style}", f"--max-jobs={min(4, os.cpu_count() or 1)}",
        f"--family-id={family}", "--product-id=1", f"--family-name={name}", f"--series-name={name}", f"--description={name}",
        "--copyright-message=OpenStreetMap contributors, ODbL", "--code-page=1252", "--lower-case",
        "--route", "--drive-on=detect,right", "--process-destination", "--process-exits", "--adjust-turn-headings",
        "--index", "--split-name-index", "--housenumbers", f"--road-name-config={mkgmap}/examples/roadNameConfig.txt",
        "--add-pois-to-areas", "--link-pois-to-ways", "--reduce-point-density=4", "--reduce-point-density-polygon=8",
        "--min-size-polygon=8", *options, "--gmapsupp", *files], log, "mkgmap",
        lambda: (len(list(out.glob(f"{family}*.img"))), len(numbers)))
    summary = check(out / "gmapsupp.img", numbers)
    (out / "gmapsupp.img").replace(MAPS / result)
    print(f"{name}: {summary}\n{MAPS / result}")


def build_own(file):
    """A map from any OSM file, for example one drawn by hand -> gmapsup1.img, the second map the nuvi loads from a card.
    The sea comes from the coastline in the file. Places without an address belong to the nearest town."""
    file = Path(file).resolve()
    if not file.is_file() or not file.name.endswith((".osm", ".osm.pbf", ".osm.gz")):
        sys.exit("Use an .osm, .osm.gz or .osm.pbf file.")
    if file.stat().st_size > 100 * 10**6:
        sys.exit("This file is too large to be one tile. Use --map for real regions.")
    name = re.sub(r"[^\w -]", "", file.name.split(".")[0])[:30] or "own"
    with work_folder() as work:
        try:
            java = prepare_programs()
        except NET_ERRORS as e:
            sys.exit(f"Download failed: {e}")
        mkgmap_run(java, work, log_file(), name, ["63260001"], "gmapsup1.img", False, [
            "--location-autofill=nearest", "--generate-sea=multipolygon", "--mapname=63260001", f"--country-name={name}", f"--country-abbr={name[:3].upper()}"], [file])


# ---- SD card ----

def copy(root, name="gmapsupp.img"):
    """The last map to the card. A map that is already there gets another name and is never deleted."""
    img, folder = MAPS / name, root / "Garmin"
    if not img.exists():
        sys.exit("There is no map yet. Build one first.")
    size = img.stat().st_size
    if size > FAT_MAX:
        sys.exit(f"The map has {mb(size)}. A FAT32 card takes less than 4.3 GB per file, so pick fewer regions.")
    if size > LARGEST:
        print(f"Note: the largest map we tried in a nüvi had {mb(LARGEST)}, this one has {mb(size)}.")
    target, new = folder / name, folder / name.replace(".img", ".new")
    if target.exists() and target.stat().st_size == size and filecmp.cmp(img, target, shallow=False):
        print("This map is already on the card.")
        return
    folder.mkdir(exist_ok=True)
    new.unlink(missing_ok=True)
    if shutil.disk_usage(root).free < size + RESERVE:
        old = [f"  {p.name}, {mb(p.stat().st_size)}" for p in sorted(folder.glob("gmapsup*"))]
        sys.exit(f"The card has {mb(shutil.disk_usage(root).free)} free, the map needs {mb(size)}. Nothing was changed."
                 + ("\nMaps on the card, delete one yourself if you do not need it:\n" + "\n".join(old) if old else ""))
    old = None
    try:
        print(f"copying {mb(size)}", flush=True)
        with open(img, "rb") as a, open(new, "wb") as b:
            done, shown = 0, time.time()
            while block := a.read(1 << 20):
                b.write(block)
                done += len(block)
                if time.time() - shown > 1:
                    shown = time.time()
                    progress(done // 10**6, max(size // 10**6, 1), "MB")
            b.flush()
            os.fsync(b.fileno())
            os.posix_fadvise(b.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)       # so that the check reads the card
        print("reading it back", flush=True)
        if digest(new) != digest(img):
            sys.exit("The copy on the card is different. The card may be damaged.")
        if target.exists():
            old = folder / (name[:-4] + time.strftime("-%Y-%m-%d_%H%M%S.img.old"))
            target.rename(old)
        new.rename(target)
    except BaseException as e:
        with contextlib.suppress(OSError):
            if old and old.exists() and not target.exists():
                old.rename(target)
            new.unlink(missing_ok=True)
        if isinstance(e, OSError):
            sys.exit(f"Copying failed: {e}. The card has the same map as before.")
        raise
    subprocess.run(["sync", "-f", str(folder)])
    if old:
        print(f"The map that was on the card is now called {old.name}.")
    print(f"{target}\nEject the card before you take it out.")


# ---- self-check ----

def fake_map(kinds):
    """A minimal image: header, directory, and one block that serves as every file."""
    files = [(b"       D", b"IMG")] + kinds
    b = bytearray(0x400 + 512 * len(files)) + struct.pack("<12x9x") + b"".join(
        int(v * 2**24 / 360).to_bytes(3, "little", signed=True) for v in (43, 21, 42, 20)) + bytes(512)
    b[0x10:0x16], b[0x40], b[0x61] = b"DSKIMG", 2, 9
    first = (0x400 + 512 * len(files)) // 512
    for i, (name, kind) in enumerate(files):
        at = 0x400 + 512 * i
        b[at:at + 12] = b"\1" + name + kind
        struct.pack_into("<I", b, at + 12, first * 512 if i == 0 else 100)
        struct.pack_into("<240H", b, at + 0x20, first, *[0xFFFF] * 239)
    return bytes(b)


def test():
    import http.server, threading
    global MAPS

    def refused(f, *a):
        try:
            f(*a)
        except SystemExit as e:
            return e.code not in (0, None)
        return False
    known = {"europe": {"name": "Europe", "parent": None}, "serbia": {"name": "Serbia", "parent": "europe"},
             "georgia": {"name": "Georgia", "parent": "europe"}, "us/georgia": {"name": "Georgia (US)", "parent": "us"}}
    real = MAPS
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(None):
        d = MAPS = Path(d)
        assert find(known, "SERB") == ["serbia"] and find(known, "us/") == ["us/georgia"]
        assert pick(["serbia", "serbia"], known) == ["serbia"] and pick(["serbia", "europe"], known) == ["europe"]
        assert refused(pick, ["serbja"], known) and pick(["georgia", "us/georgia"], known) == ["georgia", "us/georgia"]
        (d / "osm").mkdir()
        for n in ("georgia-261224", "georgia-261225", "us_georgia-261226"):
            (d / f"osm/{n}.osm.pbf").touch()
        assert cached("georgia").name == "georgia-261225.osm.pbf" and cached("us/georgia").name.startswith("us_") and not cached("serbia")

        table = serbian_table("# x\nU+0402 Dj\nU+0425 Kh  # X\nU+0448 sh\nU+0429 Shch\n").splitlines()
        assert [line.split()[1] for line in table] == ["x", "Dj", "H", "s", "Shch"]
        assert len(CYRILLIC) == 60 and "".join(CYRILLIC.get(c, c) for c in "Београд, Ђорђа, Чачак") == "Beograd, Djordja, Cacak"
        assert label(["Serbia", "Croatia"]).startswith("OSM Serbia, Croatia 20")
        assert len(label(["Serbia"] * 20)) <= 50 and len(label(["x" * 90])) <= 50 and " +" in label(["Serbia"] * 20)

        parts = [(b"63250001", k) for k in (b"TRE", b"NET", b"NOD")] + [(b"00006325", b"MDR")]
        for case, tiles, good in ((parts, ["63250001"], True), (parts[:2] + parts[3:], ["63250001"], False),
                                  (parts[:3], ["63250001"], False), (parts, ["63250001", "63250002"], False), (parts, [], False)):
            (d / "x.img").write_bytes(fake_map(case))
            assert refused(check, d / "x.img", tiles) != good
        (d / "x.img").write_bytes(fake_map(parts))
        assert "latitude 42.0 to 43.0, longitude 20.0 to 21.0" in check(d / "x.img", ["63250001"])

        body, tag, sent = bytes(range(256)) * 5000, ['"a"'], []

        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                start = 0
                if self.headers["Range"] and self.headers["If-Range"] == tag[0]:
                    start = int(self.headers["Range"][6:-1])
                sent.append(len(body) - start)
                self.send_response(206 if start else 200)
                self.send_header("ETag", tag[0])
                self.send_header("Content-Length", str(len(body) - start))
                self.end_headers()
                self.wfile.write(body[start:])

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url, t = f"http://127.0.0.1:{server.server_port}/x", d / "data/x"
        part, info = part_of(t)
        right = lambda p: p.read_bytes() == body
        for have, known_tag, expect in ((0, "", len(body)), (1000, '"a"', len(body) - 1000), (1000, '"old"', len(body)), (len(body), '"a"', None)):
            t.unlink(missing_ok=True)
            sent.clear()
            if have:
                part.write_bytes(body[:have] if known_tag == '"a"' else b"z" * have)
                info.write_text(json.dumps({"tag": known_tag, "size": len(body)}))
            download(url, t, right)
            assert right(t) and sent == ([expect] if expect else []) and not part.exists() and not info.exists()
        t.unlink()
        assert refused(download, url, t, lambda p: False) and not t.exists() and not part.exists()
        server.shutdown()
        server.server_close()

        card = d / "card"
        card.mkdir()
        assert refused(copy, card)                              # no map yet
        names = lambda: sorted(p.name for p in (card / "Garmin").iterdir())
        for content in (b"one", b"one", b"two"):
            (d / "gmapsupp.img").write_bytes(content)
            copy(card)
            assert (card / "Garmin/gmapsupp.img").read_bytes() == content
            assert len(names()) == (2 if content == b"two" else 1)
        assert next((card / "Garmin").glob("*.img.old")).read_bytes() == b"one"
        (d / "gmapsupp.img").write_bytes(b"three")
        before, usage, sha = names(), shutil.disk_usage, digest
        try:
            shutil.disk_usage = lambda p: usage(p)._replace(free=1000)
            assert refused(copy, card)
            shutil.disk_usage = usage
            globals()["digest"] = lambda p: str(p)              # the copy looks different
            assert refused(copy, card)
        finally:
            shutil.disk_usage, globals()["digest"] = usage, sha
        (d / "gmapsup1.img").write_bytes(b"island")
        copy(card, "gmapsup1.img")
        assert names() == sorted(before + ["gmapsup1.img"])      # and the first map is untouched
        assert (card / "Garmin/gmapsupp.img").read_bytes() == b"two"
    MAPS = real
    print("ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else sys.exit(__doc__)
