"""
Memuat hasil pipeline untuk dashboard.
Urutan sumber: 1) MongoDB (jika MONGO_URI ada & bisa dihubungi)  2) file di data/serving/.
Di Streamlit Community Cloud biasanya dipakai opsi 2 (folder data/serving ikut di-push ke GitHub),
atau MongoDB Atlas lewat st.secrets["MONGO_URI"].
"""
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

SERVING = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent.parent / "data")) / "serving"
TABLES = ["events", "monthly_counts", "cluster_profiles", "forecast", "forecast_metrics",
          "alert_confusion", "agg_country", "agg_alert", "agg_type_year", "agg_monthly"]
METAS = ["run_info", "alert_model", "benchmark"]


def _mongo_uri():
    try:
        if "MONGO_URI" in st.secrets:
            return st.secrets["MONGO_URI"]
    except Exception:  # noqa: BLE001  (tidak ada secrets.toml)
        pass
    return os.getenv("MONGO_URI", "")


def _from_mongo(uri):
    from pymongo import MongoClient
    client = MongoClient(uri, serverSelectionTimeoutMS=2500)
    client.admin.command("ping")
    db = client[os.getenv("MONGO_DB", "disaster_analytics")]
    if db["events"].estimated_document_count() == 0:
        raise RuntimeError("MongoDB kosong")
    data = {t: pd.DataFrame(list(db[t].find({}, {"_id": 0}))) for t in TABLES}
    for m in METAS:
        doc = db["meta"].find_one({"_id": m})
        data[m] = doc["doc"] if doc else {}
    return data


def _from_files():
    data = {}
    for t in TABLES:
        f = SERVING / f"{t}.parquet"
        data[t] = pd.read_parquet(f) if f.exists() else pd.DataFrame()
    for m in METAS:
        f = SERVING / f"{m}.json"
        data[m] = json.loads(f.read_text()) if f.exists() else {}
    return data


@st.cache_data(ttl=600, show_spinner="Memuat data hasil pipeline...")
def load_all():
    uri = _mongo_uri()
    if uri:
        try:
            d = _from_mongo(uri)
            d["_source"] = "MongoDB"
            return d
        except Exception as e:  # noqa: BLE001
            print(f"[dashboard] MongoDB tidak tersedia ({e}); pakai data/serving/")
    d = _from_files()
    d["_source"] = "file data/serving/"
    return d
