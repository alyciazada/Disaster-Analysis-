"""
load_to_mongo.py - memuat semua hasil di data/serving/ ke MongoDB (tahap VI).
Setiap file parquet -> 1 collection; setiap file json -> 1 dokumen di collection `meta`.
Jika MONGO_URI kosong / MongoDB tidak bisa dihubungi, langkah ini dilewati
(dashboard tetap bisa membaca data/serving/ secara langsung).
"""
import json
import sys

import pandas as pd

from pipeline import config


def run():
    if not config.MONGO_URI:
        print("[MONGO] MONGO_URI kosong -> dilewati (dashboard akan membaca data/serving/)")
        return
    from pymongo import MongoClient
    try:
        client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
    except Exception as e:  # noqa: BLE001
        print(f"[MONGO] tidak bisa terhubung ({e}) -> dilewati")
        return
    db = client[config.MONGO_DB]

    for f in sorted(config.SERVING_DIR.glob("*.parquet")):
        df = pd.read_parquet(f)
        for c in df.select_dtypes(include=["datetimetz", "datetime"]).columns:
            df[c] = pd.to_datetime(df[c]).dt.tz_localize(None)
        df = df.astype(object).where(pd.notna(df), None)
        coll = db[f.stem]
        coll.delete_many({})
        if len(df):
            coll.insert_many(df.to_dict("records"))
        print(f"[MONGO] {f.stem}: {len(df):,} dokumen")

    meta = db["meta"]
    for f in sorted(config.SERVING_DIR.glob("*.json")):
        doc = json.loads(f.read_text())
        meta.replace_one({"_id": f.stem}, {"_id": f.stem, "doc": doc}, upsert=True)
        print(f"[MONGO] meta/{f.stem}")
    db["events"].create_index([("event_type", 1), ("year", 1)])
    print(f"[MONGO] selesai -> database '{config.MONGO_DB}'")


if __name__ == "__main__":
    sys.exit(run())
