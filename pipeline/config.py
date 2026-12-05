"""Konfigurasi terpusat. Semua bisa diubah lewat environment variable (.env / docker-compose)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data")).resolve()

# DATA_MODE=real -> data/raw (hasil gdacs_client.py), DATA_MODE=demo -> data/raw_demo
DATA_MODE = os.getenv("DATA_MODE", "real").lower()
RAW_DIR_LOCAL = DATA_DIR / ("raw_demo" if DATA_MODE == "demo" else "raw")

USE_HDFS = os.getenv("USE_HDFS", "0") == "1"
HDFS_URI = os.getenv("HDFS_URI", "hdfs://namenode:8020").rstrip("/")

if USE_HDFS:
    RAW_PATH = f"{HDFS_URI}/gdacs/raw"
    PROCESSED_PATH = f"{HDFS_URI}/gdacs/processed"
    WAREHOUSE_PATH = f"{HDFS_URI}/user/hive/warehouse"
else:
    RAW_PATH = RAW_DIR_LOCAL.as_uri()
    PROCESSED_PATH = (DATA_DIR / "processed").as_uri()
    WAREHOUSE_PATH = (DATA_DIR / "warehouse").as_uri()

METASTORE_DIR = DATA_DIR / "metastore_db"
SERVING_DIR = DATA_DIR / "serving"          # hasil akhir (parquet/json) untuk MongoDB & dashboard
SERVING_DIR.mkdir(parents=True, exist_ok=True)

MONGO_URI = os.getenv("MONGO_URI", "")
MONGO_DB = os.getenv("MONGO_DB", "disaster_analytics")

HIST_START = os.getenv("HIST_START", "2016-01-01")
HIST_END = os.getenv("HIST_END", "2026-11-30")
FORECAST_HORIZON = int(os.getenv("FORECAST_HORIZON", "6"))   # Des 2026 - Mei 2027

HDBSCAN_MIN_CLUSTER_SIZE = int(os.getenv("HDBSCAN_MIN_CLUSTER_SIZE", "20"))
HDBSCAN_MAX_FIT = int(os.getenv("HDBSCAN_MAX_FIT", "15000"))  # batas titik saat fit (sisanya 1-NN)

EVENT_TYPES = ["EQ", "TC", "FL", "VO", "DR", "WF"]
TYPE_NAMES = {"EQ": "Gempa Bumi", "TC": "Siklon Tropis", "FL": "Banjir",
              "VO": "Gunung Api", "DR": "Kekeringan", "WF": "Kebakaran Hutan"}
ALERT_SCORE = {"Green": 1, "Orange": 2, "Red": 3}
