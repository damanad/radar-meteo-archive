"""Save public weather radar frames before they disappear, into one tar file per day.

Sources (both public, no login):
  * Meteocat radar as served to ACA's real-time map (aetr.aca.gencat.cat/vecttiles), vector tiles
    over Catalonia: 6-minute rain intensity and the hourly radar-gauge accumulation (every 30 min).
    ACA keeps these for months, so each run also fills any gap in the last 6 hours.
  * AEMET OpenData radar images (needs a free key in AEMET_API_KEY): the national composite
    (every 30 min) and the 15 regional radars (every 10 min). AEMET only serves the latest image,
    so this has to run every 10 minutes.
  * AEMET OpenData hourly rain at its ~850 automatic stations (same key; the last 12 h or so).

Output: work/<YYYY-MM-DD>.tar holding
  aca/<product>/<YYYYMMDDTHHMMSS>/<z>_<x>_<y>.pbf
  aemet/<radar>/<YYYYMMDDTHHMM>.<ext>        (time = AEMET's image time if given, else fetch time)
  aemet/rain_gauges/<YYYYMMDDTHHMM>.json     (time = end of the hour)
and aemet_rain.json in the current directory: the newest hours, for apps (see aemet_rain).

    python capture.py WORKDIR     # WORKDIR may already hold today's tar; new frames are appended
"""
from __future__ import annotations

import gzip
import io
import json
import re
import os
import sys
import tarfile
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

UA = {"User-Agent": "radar-archive/0.1 (public radar frames, research)"}
ACA = "https://aetr.aca.gencat.cat/vecttiles"
ACA_PRODUCTS = {"smc_radar/rain_intensity_6min": 6, "smc_radar_combined/rain_accumulation_01h": 30}
ACA_TILES = [(5, x, y) for x in (15, 16) for y in (11, 12)]
BACKFILL_H = 6
AEMET = "https://opendata.aemet.es/opendata/api/red/radar"
AEMET_STATIONS = "https://opendata.aemet.es/opendata/api/observacion/convencional/todas"
LATE_H = 5                              # stations report up to some hours late: an hour is archived after this
# The OpenData national image (/api/red/radar/nacional) answers 404. AEMET's radar web page offers
# the national composite instead as GeoTIFFs (EPSG:4326, ~2.6 km, uint8 reflectivity classes,
# every 10 min, last ~4 h per download), no key needed.
AEMET_COMPOSITE = "https://www.aemet.es/es/api-eltiempo/radar/download/compo"
# Codes from AEMET OpenData's API spec: Almería, Asturias, Illes Balears, Barcelona, Cáceres, A Coruña,
# Madrid, Málaga, Murcia, Palencia, Las Palmas, Sevilla, Valencia, Vizcaya, Zaragoza.
AEMET_RADARS = ["am", "sa", "pm", "ba", "cc", "co", "ma", "ml", "mu", "vd", "ca", "se", "va", "ss", "za"]
MAGIC = {b"GIF8": "gif", b"\x89PNG": "png", b"\xff\xd8\xff": "jpg", b"II*\x00": "tif", b"MM\x00*": "tif"}

s = requests.Session()
s.headers.update(UA)


def stamps(step_min: int, now: datetime) -> list[datetime]:
    t = now.replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % step_min)
    out = []
    while t >= now - timedelta(hours=BACKFILL_H):
        out.append(t)
        t -= timedelta(minutes=step_min)
    return out


def open_day(work: Path, day: str) -> tuple[Path, set[str]]:
    tar = work / f"{day}.tar"
    names = set()
    if tar.exists():
        with tarfile.open(tar) as tf:
            names = set(tf.getnames())
    return tar, names


def add(work: Path, cache: dict, name: str, data: bytes, when: datetime):
    day = when.strftime("%Y-%m-%d")
    if day not in cache:
        cache[day] = open_day(work, day) + ([],)
    tar, names, new = cache[day]
    if name not in names:
        names.add(name)
        new.append((name, data))


def aca(work: Path, cache: dict, now: datetime) -> int:
    n = 0
    for product, step in ACA_PRODUCTS.items():
        for t in stamps(step, now):
            stamp = t.strftime("%Y%m%dT%H%M%S")
            day = t.strftime("%Y-%m-%d")
            if day not in cache:
                cache[day] = open_day(work, day) + ([],)
            names = cache[day][1]
            for z, x, y in ACA_TILES:
                name = f"aca/{product.replace('/', '_')}/{stamp}/{z}_{x}_{y}.pbf"
                if name in names:
                    continue
                try:
                    r = s.get(f"{ACA}/{product}/{stamp}/{z}/{x}/{y}.pbf", timeout=30)
                except requests.RequestException:
                    continue
                if r.status_code == 200 and r.content:
                    add(work, cache, name, r.content, t)
                    n += 1
                time.sleep(0.2)
    return n


def aemet(work: Path, cache: dict, key: str, now: datetime) -> int:
    n, missing = 0, []
    for radar in AEMET_RADARS:
        url = f"{AEMET}/regional/{radar}"
        try:
            resp = s.get(url, params={"api_key": key}, timeout=30)
            if resp.status_code in (401, 403):
                key_rejected(f"HTTP {resp.status_code}")
                return n
            meta = resp.json()
            if meta.get("estado") in (401, 403) or "api key" in str(meta.get("descripcion", "")).lower():
                key_rejected(f"{meta.get('estado')} {meta.get('descripcion')}")
                return n
            if meta.get("estado") == 404:              # AEMET has no current image for it
                missing.append(radar)
                continue
            if meta.get("estado") != 200 or not meta.get("datos"):
                print("aemet", radar, meta.get("estado"), meta.get("descripcion"), flush=True)
                continue
            r = s.get(meta["datos"], timeout=60)
            r.raise_for_status()
        except (requests.RequestException, ValueError) as e:
            print("aemet", radar, "failed", e, flush=True)
            continue
        when = now
        if r.headers.get("Last-Modified"):
            try:
                when = parsedate_to_datetime(r.headers["Last-Modified"]).astimezone(timezone.utc)
            except (TypeError, ValueError):
                pass
        ext = next((e for m, e in MAGIC.items() if r.content.startswith(m)), "bin")
        add(work, cache, f"aemet/{radar}/{when:%Y%m%dT%H%M}.{ext}", r.content, when)
        n += 1
        time.sleep(1.5)                                   # AEMET allows ~50 requests a minute
    if missing:
        print("aemet no current image (404) for:", " ".join(missing), flush=True)
    return n


def rain_table(rows: list[dict]) -> dict:
    """AEMET's observations -> {"hours": [end of each hour, UTC], "stations": {id: [lat, lon, [mm or null, ...]]}}."""
    ends = {r["fint"]: datetime.strptime(r["fint"], "%Y-%m-%dT%H:%M:%S%z").astimezone(timezone.utc)
            for r in rows if r.get("fint")}
    hours = sorted(set(ends.values()))
    stations: dict = {}
    for r in rows:
        if r.get("fint") and isinstance(r.get("prec"), (int, float)) and r.get("lat") is not None and r.get("lon") is not None:
            st = stations.setdefault(r["idema"], [round(r["lat"], 4), round(r["lon"], 4), [None] * len(hours)])
            st[2][hours.index(ends[r["fint"]])] = r["prec"]
    return {"hours": [f"{h:%Y-%m-%dT%H:%MZ}" for h in hours], "stations": stations}


def aemet_rain(work: Path, cache: dict, key: str, now: datetime, live: Path = Path("aemet_rain.json")) -> int:
    """Rain of the last hours at AEMET's stations: all of it to `live`, and each hour, once complete, to the archive."""
    try:
        resp = s.get(AEMET_STATIONS, params={"api_key": key}, timeout=30)
        resp.raise_for_status()
        meta = resp.json()
        if meta.get("estado") != 200 or not meta.get("datos"):
            print("aemet stations", meta.get("estado"), meta.get("descripcion"), flush=True)
            return 0
        r = s.get(meta["datos"], timeout=60)
        r.raise_for_status()
        table = rain_table(json.loads(r.content.decode("latin-1")))
    except (requests.RequestException, ValueError) as e:
        print("aemet stations failed", type(e).__name__, flush=True)      # not the message: it can hold the key
        return 0
    if not table["stations"]:
        return 0
    source = "AEMET OpenData, hourly rain in mm, not validated. © AEMET"
    live.write_text(json.dumps({"source": source, "fetched": f"{now:%Y-%m-%dT%H:%MZ}", **table}, separators=(",", ":")))
    for i, h in enumerate(table["hours"]):
        when = datetime.strptime(h, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        if now - when >= timedelta(hours=LATE_H):
            one = {k: [la, lo, mm[i]] for k, (la, lo, mm) in table["stations"].items() if mm[i] is not None}
            add(work, cache, f"aemet/rain_gauges/{when:%Y%m%dT%H%M}.json", json.dumps(one, separators=(",", ":")).encode(), when)
    return len(table["stations"])


def aemet_composite(work: Path, cache: dict) -> int:
    try:
        # The CDN caches per Accept-Encoding and its gzip copy can be ~1 h old; each download holds
        # ~4 h of frames, so staleness only delays frames, but ask for the less-requested copy.
        r = s.get(AEMET_COMPOSITE, headers={"Accept-Encoding": "identity"}, timeout=60)
        r.raise_for_status()
        tf = tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz")
        n = 0
     
        for m in tf.getmembers():
            hit = re.search(r"radw(\d{12})", m.name)
            if not (m.isfile() and hit):
                continue
            when = datetime.strptime(hit.group(1), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
            # gzip: a raw frame is ~340 KB but mostly empty, gzipped ~6 KB
            data = gzip.compress(tf.extractfile(m).read(), mtime=0)
            add(work, cache, f"aemet/compo/{when:%Y%m%dT%H%M}.tif.gz", data, when)
            n += 1
        return n
    except (requests.RequestException, tarfile.TarError) as e:
        print("aemet composite failed", e, flush=True)
        return 0


def key_rejected(why: str):
    """Leave a marker the workflow turns into a GitHub issue (an email to the owner)."""
    print("AEMET key rejected:", why, flush=True)
    Path("aemet_key_rejected.txt").write_text(why)


def flush(cache: dict) -> list[Path]:
    changed = []
    for day, (tar, names, new) in cache.items():
        if not new:
            continue
        mode = "a" if tar.exists() else "w"
        with tarfile.open(tar, mode) as tf:
            for name, data in new:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mtime = int(time.time())
                tf.addfile(info, io.BytesIO(data))
        changed.append(tar)
        print(day, "+", len(new), "files", flush=True)
    return changed


def main(work: str):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    cache: dict = {}
    print("aca tiles", aca(work, cache, now), flush=True)
    print("aemet composite frames", aemet_composite(work, cache), flush=True)
    key = os.environ.get("AEMET_API_KEY", "").strip()
    print("aemet rain gauges", aemet_rain(work, cache, key, now) if key else "skipped (no AEMET_API_KEY)", flush=True)
    print("aemet images", aemet(work, cache, key, now) if key else "skipped (no AEMET_API_KEY)", flush=True)
    for p in flush(cache):
        print("changed", p.name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "work")
