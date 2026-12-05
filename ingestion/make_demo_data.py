"""
make_demo_data.py  -  Data DEMO / SINTETIS (BUKAN data GDACS asli).

Gunanya hanya untuk mencoba pipeline & dashboard tanpa koneksi ke gdacs.org.
Bentuk file meniru GeoJSON GDACS (FeatureCollection) supaya Spark ETL bisa membacanya,
tetapi SEMUA angka di dalamnya acak. Setiap file diberi penanda:
    metadata.demo = true   dan   properties.is_demo = true
Dashboard otomatis menampilkan peringatan "MODE DEMO" bila data ini yang dipakai.

Jangan pakai hasil demo untuk laporan/kesimpulan final project.

    python ingestion/make_demo_data.py --out data/raw_demo
"""
import argparse
import json
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

# pusat "hotspot" per jenis bencana (lat, lon, sebaran derajat, bobot, negara)
HOTSPOTS = {
    "EQ": [(-2, 120, 6, 3, "Indonesia"), (36, 140, 4, 2, "Japan"), (-20, -70, 6, 2, "Chile"),
           (38, 30, 4, 1, "Turkey"), (14, -90, 4, 1, "Guatemala"), (-18, 178, 4, 1, "Fiji")],
    "TC": [(18, 130, 8, 3, "Philippines"), (20, -70, 8, 2, "United States"),
           (-15, 60, 8, 1, "Madagascar"), (17, 88, 5, 1, "India"), (-18, 150, 6, 1, "Australia")],
    "FL": [(23, 88, 5, 3, "Bangladesh"), (-3, 110, 6, 2, "Indonesia"), (5, 20, 10, 2, "Nigeria"),
           (30, 112, 6, 2, "China"), (-10, -55, 8, 1, "Brazil")],
    "VO": [(-7, 110, 3, 2, "Indonesia"), (14, 121, 2, 1, "Philippines"), (64, -19, 1, 1, "Iceland"),
           (38, 15, 1, 1, "Italy"), (-1, -78, 2, 1, "Ecuador")],
    "DR": [(8, 40, 8, 2, "Ethiopia"), (-20, 25, 8, 1, "Botswana"), (35, -110, 8, 1, "United States"),
           (-25, 135, 8, 1, "Australia")],
    "WF": [(38, -120, 5, 2, "United States"), (-33, 147, 5, 2, "Australia"), (40, 22, 4, 1, "Greece"),
           (55, -115, 6, 1, "Canada"), (-10, -60, 8, 1, "Brazil")],
}
# rata-rata kejadian per bulan dan pola musiman (12 faktor Jan..Des)
BASE_RATE = {"EQ": 30, "TC": 5, "FL": 12, "VO": 2, "DR": 1, "WF": 6}
SEASON = {
    "EQ": [1] * 12,
    "TC": [.3, .2, .3, .4, .7, 1, 1.4, 1.8, 2, 1.6, 1, .5],
    "FL": [.6, .5, .6, .8, 1, 1.4, 1.8, 1.7, 1.3, 1, .8, .6],
    "VO": [1] * 12,
    "DR": [1, 1, 1, 1.1, 1.2, 1.3, 1.3, 1.2, 1, 1, 1, 1],
    "WF": [.5, .6, .8, 1, 1.2, 1.5, 1.9, 1.9, 1.3, .9, .6, .5],
}
SEVERITY = {"EQ": ("Magnitude", "M", 4.5, 7.8), "TC": ("Wind speed", "km/h", 60, 260),
            "FL": ("Severity", "", 1, 3), "VO": ("VEI", "", 1, 4), "DR": ("Severity", "", 1, 3),
            "WF": ("Burned area", "ha", 100, 90000)}


def month_iter(start, end):
    cur = start.replace(day=1)
    while cur <= end:
        yield cur
        cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)


def poisson(lam, rng):
    # algoritma Knuth, cukup untuk lam kecil-menengah
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def make_type(t, start, end, rng, next_id):
    feats = []
    spots = HOTSPOTS[t]
    weights = [s[3] for s in spots]
    n_months = sum(1 for _ in month_iter(start, end))
    for i, m in enumerate(month_iter(start, end)):
        trend = 1 + 0.25 * i / max(n_months - 1, 1)          # tren naik pelan
        lam = BASE_RATE[t] * SEASON[t][m.month - 1] * trend
        n = poisson(lam, rng)
        if rng.random() < 0.04:                                 # sesekali lonjakan
            n = int(n * 2.2) + 2
        for _ in range(n):
            lat0, lon0, sd, _, country = rng.choices(spots, weights)[0]
            if rng.random() < 0.12:                             # titik tersebar (noise)
                lat, lon, country = rng.uniform(-55, 65), rng.uniform(-180, 180), ""
            else:
                lat, lon = rng.gauss(lat0, sd / 2), rng.gauss(lon0, sd / 2)
            lat = max(-89.9, min(89.9, lat))
            lon = ((lon + 180) % 360) - 180
            day = rng.randint(1, 28)
            d0 = datetime(m.year, m.month, day, rng.randint(0, 23), rng.randint(0, 59))
            d1 = d0 + timedelta(days=rng.randint(0, 20 if t in ("FL", "WF", "TC") else 2))
            if t == "DR":
                d1 = d0 + timedelta(days=rng.randint(60, 240))
            alert = rng.choices(["Green", "Orange", "Red"], [0.82, 0.13, 0.05])[0]
            label, unit, lo, hi = SEVERITY[t]
            sev = round(rng.uniform(lo, hi), 1)
            eid = next_id()
            feats.append({
                "type": "Feature",
                "bbox": [lon - .5, lat - .5, lon + .5, lat + .5],
                "geometry": {"type": "Point", "coordinates": [round(lon, 4), round(lat, 4)]},
                "properties": {
                    "eventtype": t, "eventid": eid, "episodeid": 1,
                    "eventname": f"DEMO-{t}-{eid}", "name": f"DEMO {t} {eid}",
                    "alertlevel": alert, "alertscore": {"Green": 1, "Orange": 2, "Red": 3}[alert],
                    "country": country, "iso3": "",
                    "fromdate": d0.strftime("%Y-%m-%dT%H:%M:%S"),
                    "todate": d1.strftime("%Y-%m-%dT%H:%M:%S"),
                    "istemporary": "false",
                    "affectedcountries": [{"iso3": "", "countryname": country}] if country else [],
                    "severitydata": {"severity": sev, "severitytext": f"{label} {sev} {unit}".strip(),
                                     "severityunit": unit},
                    "is_demo": True,
                },
            })
    return feats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2016-01-01")
    ap.add_argument("--end", default="2026-11-30")
    ap.add_argument("--out", default="data/raw_demo")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    counter = [900000]

    def next_id():
        counter[0] += 1
        return counter[0]

    for t in HOTSPOTS:
        feats = make_type(t, start, end, rng, next_id)
        f = out / f"gdacs_{t}_{start:%Y%m%d}_{end:%Y%m%d}.json"
        f.write_text(json.dumps({
            "type": "FeatureCollection",
            "metadata": {"source": "DEMO SINTETIS - bukan data GDACS", "eventtype": t,
                         "fromDate": str(start), "toDate": str(end), "demo": True,
                         "count": len(feats)},
            "features": feats}), encoding="utf-8")
        print(f"[DEMO] {f}  ({len(feats)} event sintetis)")


if __name__ == "__main__":
    main()
