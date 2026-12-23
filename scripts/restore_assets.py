"""Restore public BIO-GEN dependencies without reading or modifying research cases."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "data/reference"
TRAIN = ROOT / "data/training/plant-parts-v1"
LOTUS = REF / "lotus"
CACHE = ROOT / "data/downloads"
STATE = CACHE / "verified.json"
MIRROR = os.getenv("BIOGEN_ASSET_CACHE")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path, algorithm="sha256"):
    with path.open("rb") as f:
        return hashlib.file_digest(f, algorithm).hexdigest()


def local(name):
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"Path outside checkout: {name}")
    return path


def stamp(path):
    st = path.stat()
    return [st.st_size, st.st_mtime_ns]


def download(url, path, size, checksum, algorithm="sha256"):
    """Reuse verified files, resume interrupted transfers and publish atomically."""
    key = str(path.relative_to(ROOT))
    def valid(p):
        return p.is_file() and (size is None or p.stat().st_size == size) and digest(p, algorithm) == checksum
    if path.exists() and (verified.get(key) == [checksum, stamp(path)] or valid(path)):
        verified[key] = [checksum, stamp(path)]
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    if MIRROR:
        cached = Path(MIRROR) / key
        if cached.is_file() and cached.resolve() != path and valid(cached):
            shutil.copyfile(cached, partial)
    for attempt in range(4):
        if valid(partial):
            break
        offset = partial.stat().st_size if partial.exists() else 0
        if size is None or offset >= size:
            offset = 0
        print(f"Fetching {path.name} from byte {offset:,} (attempt {attempt+1})", flush=True)
        try:
            with requests.get(url, stream=True, timeout=(30, 150),
                              headers={"Range": f"bytes={offset}-"} if offset else {}) as r:
                r.raise_for_status()
                if r.status_code == 206:
                    if not r.headers.get("Content-Range","").startswith(f"bytes {offset}-"):
                        raise ValueError("Incorrect download range")
                elif r.status_code == 200:
                    offset = 0
                else:
                    raise ValueError(f"Unexpected HTTP status {r.status_code}")
                with partial.open("ab" if offset else "wb") as f:
                    for chunk in r.iter_content(1024*1024):
                        f.write(chunk)
                        if f.tell() > (size or 80*1024**2):
                            raise ValueError(f"Oversized asset: {path.name}")
                        if f.tell()//(1024**2) % 100 == 0:
                            print(f"{path.name}: {f.tell()//(1024**2)} MiB", flush=True)
        except requests.RequestException as exc:
            if attempt == 3:
                raise RuntimeError(f"Could not fetch {path.name}. Check connectivity and retry setup.") from exc
            time.sleep(2**attempt)
    if not valid(partial):
        raise ValueError(f"Checksum or size mismatch for {path.name}. Retry setup.")
    partial.replace(path)
    verified[key] = [checksum, stamp(path)]


def run(script, *args):
    subprocess.run([sys.executable, "-u", str(ROOT / "scripts" / script), *args],
                   cwd=ROOT, check=True)


def restore_audit():
    manifest = REF / "plantorgans-validation.json"
    spec = load(manifest)
    out = TRAIN / "farmai-audit"
    out.mkdir(exist_ok=True)
    base = spec["source"] + "/resolve/" + spec["revision"] + "/"
    def prepare(item):
        for kind in ("image", "mask"):
            origin = item["source_"+kind].removeprefix("./")
            raw = CACHE / "plantorgans" / Path(origin).name
            target = out / Path(item[kind]).name
            key = str(target.relative_to(ROOT))
            expected = item[kind+"_sha256"]
            if target.exists() and verified.get(key) == [expected,stamp(target)]:
                continue
            download(base+origin,raw,None,expected)
            with Image.open(raw) as im:
                if kind == "image":
                    im.convert("RGB").resize((512,512), Image.Resampling.BILINEAR).save(target,quality=95)
                else:
                    im.resize((512,512), Image.Resampling.NEAREST).save(target)
            verified[key] = [expected,stamp(target)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(prepare,spec["samples"]))
    shutil.copyfile(manifest, out / "manifest.json")


def index_ready():
    db = LOTUS / "lotus.sqlite3"
    if not db.is_file():
        return False
    try:
        with sqlite3.connect(db.as_uri()+"?mode=ro", uri=True) as con:
            counts = [con.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
                      for table in ("occurrences","structures")]
        return counts == [674454,227298]
    except sqlite3.DatabaseError:
        return False


def main():
    global verified
    CACHE.mkdir(parents=True,exist_ok=True)
    verified = load(STATE) if STATE.exists() and "--verify" not in sys.argv else {}
    items = load(REF / "plant-part-assets.json")
    tasks = [(a["url"],local(a["path"]),a["bytes"],a["sha256"]) for a in items]
    for f in load(LOTUS/"release.json")["files"]:
        if f["key"].endswith(".csv.gz"):
            tasks.append((f["links"]["self"],LOTUS/Path(f["key"]).name,
                          f["size"],f["checksum"].split(":")[1],"md5"))
    print("Checking models, LOTUS and plant datasets (about 2.5 GB on first run).",flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda args: download(*args), tasks))
    leaf = ROOT / "tests/fixtures/leaf-231.jpg"
    row = next(r for r in load(ROOT/"models/photo-identity/splits.json")
               if r["split"]=="test" and r["species"]=="Murraya koenigii")
    if digest(leaf)!=row["sha256"]:
        raise ValueError("Unexpected held-out photo. Restore tests/fixtures/leaf-231.jpg from Git.")
    dest = local(row["path"])
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists() or digest(dest)!=row["sha256"]:
        shutil.copyfile(leaf,dest)
    restore_audit()
    if not index_ready():
        run("index_lotus.py")
        if not index_ready():
            raise ValueError("Incomplete LOTUS index")
    fingerprint = [digest(REF/"plant-part-assets.json")] + [
        digest(ROOT/"scripts"/s) for s in ("extract_plant_part_data.py","train_turmeric_quality.py","train_organ_check.py")]
    rebuild = verified.get("partitions") != fingerprint
    if (rebuild or not (TRAIN/"herbarium-counts.json").is_file()
            or len(list((TRAIN/"bark").rglob("*.jpg"))) < 257
            or len(list((TRAIN/"herbarium/Annotations").glob("*.xml"))) < 201):
        run("extract_plant_part_data.py")
        rebuild = True
    for file, script, count in [("turmeric-splits.json","train_turmeric_quality.py",1063),
                                ("organ-crop-splits.json","train_organ_check.py",2193)]:
        path = TRAIN/file
        if rebuild or not path.exists() or verified.get(file)!=digest(path):
            run(script,"--splits-only")
            rebuild = True
        if len(load(path)) != count:
            raise ValueError(f"Incomplete {file}")
        verified[file] = digest(path)
    verified["partitions"] = fingerprint
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(verified),encoding="utf-8")
    temp.replace(STATE)
    print("BIO-GEN assets ready.",flush=True)


if __name__ == "__main__":
    main()
