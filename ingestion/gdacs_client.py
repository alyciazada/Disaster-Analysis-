"""
gdacs_client.py  -  Tahap II (Ingestion) di rancangan arsitektur.

Menarik data kejadian bencana dari GDACS API per jenis bencana dan per bulan,
lalu menyimpan JSON mentah (GeoJSON) ke folder data/raw/.

Cara pakai (cukup Python 3.8+, tanpa install library tambahan):
    python gdacs_client.py
    python gdacs_client.py --start 2021-12-01 --end 2026-11-30 --types EQ TC FL VO DR WF
"""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
EVENT_TYPES = ["EQ", "TC", "FL", "VO", "DR", "WF"]  # sesuai PPT slide Dataset
ALERT_LEVELS = "green;orange;red"                   # ambil semua tingkat peringatan
PAGE_SIZE = 100                                     # maksimum yang diizinkan API


def month_ranges(start: date, end: date):
    """Bagi rentang tanggal menjadi potongan per bulan (agar tiap request kecil)."""
    cur = start.replace(day=1)
    while cur <= end:
        nxt = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield max(cur, start), min(nxt - timedelta(days=1), end)
        cur = nxt


def get_page(event_type, d_from, d_to, page, retries=4):
    """Ambil satu halaman (maks 100 event). Kembalikan list features."""
    params = {
        "eventlist": event_type,
        "alertlevel": ALERT_LEVELS,
        "fromDate": d_from.isoformat(),
        "toDate": d_to.isoformat(),
        "pageSize": PAGE_SIZE,
        "pageNumber": page,
    }
    url = BASE_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "gdacs-client/1.0"})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read().decode("utf-8").strip()
                if not body:
                    return []
                return json.loads(body).get("features", []) or []
                except urllib.error.HTTPError as e:
            if e.code in (204, 404):
                return []
            detail = e.read().decode("utf-8", errors="replace")
            err = f"HTTP {e.code}: {detail[:500]}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            err = repr(e)
        wait = 2 ** attempt
        print(f"    ! {event_type} {d_from} page {page}: {err}, coba lagi {wait}s")
        time.sleep(wait)
    raise RuntimeError(f"Gagal ambil {url}")


def fetch_type(event_type, start, end, out_dir: Path):
    """Tarik semua event satu jenis bencana, simpan 1 file GeoJSON mentah."""
    features, seen, log = [], set(), []
    for m_from, m_to in month_ranges(start, end):
        page, n_month = 1, 0
        while True:
            batch = get_page(event_type, m_from, m_to, page)
            for f in batch:
                p = f.get("properties", {})
                key = (p.get("eventtype"), p.get("eventid"), p.get("episodeid"))
                if key not in seen:          # event bisa muncul di 2 bulan; simpan sekali
                    seen.add(key)
                    features.append(f)
                    n_month += 1
            if len(batch) < PAGE_SIZE:
                break
            page += 1
            time.sleep(0.3)
        log.append({"type": event_type, "month": m_from.strftime("%Y-%m"), "new_events": n_month})
        print(f"  {event_type} {m_from:%Y-%m}: {n_month} event")
        time.sleep(0.3)                      # sopan ke server GDACS

    out = out_dir / f"gdacs_{event_type}_{start:%Y%m%d}_{end:%Y%m%d}.json"
    out.write_text(json.dumps({"type": "FeatureCollection",
                               "metadata": {"source": BASE_URL, "eventtype": event_type,
                                            "fromDate": str(start), "toDate": str(end),
                                            "alertlevel": ALERT_LEVELS,
                                            "count": len(features)},
                               "features": features}, ensure_ascii=False), encoding="utf-8")
    print(f"=> {out}  ({len(features)} event)\n")
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-12-01")
    ap.add_argument("--end", default="2026-11-30")   # bulan penuh terakhir sebelum forecast Des 2026
    ap.add_argument("--types", nargs="+", default=EVENT_TYPES)
    ap.add_argument("--out", default="data/raw")
    a = ap.parse_args()

    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_logs = []
    for t in a.types:
        print(f"Menarik {t} {start} s/d {end} ...")
        all_logs += fetch_type(t, start, end, out_dir)

    # ringkasan jumlah event per bulan per jenis (untuk cek cepat)
    summary = out_dir / "fetch_summary.csv"
    with summary.open("w", encoding="utf-8") as fh:
        fh.write("type,month,new_events\n")
        for r in all_logs:
            fh.write(f"{r['type']},{r['month']},{r['new_events']}\n")
    print(f"Selesai. Ringkasan: {summary}")


if __name__ == "__main__":
    main()
