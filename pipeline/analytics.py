"""
analytics.py - Tahap VI (Analytics): HDBSCAN clustering, klasifikasi alert, deteksi
peningkatan kejadian, dan forecast. Semua hasil ditulis ke data/serving/ (lalu ke MongoDB).
Tabel event + cluster_id juga ditulis balik ke Hive: disaster.dw_event_clustered.
"""
import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from pyspark.sql import functions as F

from pipeline import alert_classifier, clustering, config, forecast
from pipeline.spark_session import drop_table_clean, get_spark

OUT = config.SERVING_DIR


def detect_increase(grid: pd.DataFrame) -> pd.DataFrame:
    """Tandai bulan yang 'meningkat': jumlah >= rata-rata 12 bulan sebelumnya + 2 standar deviasi."""
    parts = []
    for t, g in grid.groupby("event_type"):
        g = g.sort_values("year_month").copy()
        prev = g["n"].shift(1).rolling(12, min_periods=6)
        g["rolling_mean"] = prev.mean()
        g["rolling_std"] = prev.std()
        g["z_score"] = (g["n"] - g["rolling_mean"]) / g["rolling_std"].replace(0, np.nan)
        g["is_increase"] = (g["z_score"] >= 2) & (g["n"] >= g["rolling_mean"] + 2)
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def run():
    t_all = time.time()
    spark = get_spark("gdacs-analytics")
    ev = spark.read.parquet(f"{config.PROCESSED_PATH}/events").cache()
    n_events = ev.count()
    is_demo = bool(ev.filter("is_demo").limit(1).count())
    print(f"[ANALYTICS] {n_events:,} kejadian | mode data: {'DEMO' if is_demo else 'REAL (GDACS)'}")

    # ---------------- 1. HDBSCAN per jenis bencana ----------------
    t0 = time.time()
    cols = ["event_type", "event_id", "lat", "lon", "x", "y", "z", "country_main",
            "alert_level", "alert_score", "year"]
    labelled, cl_info = [], []
    for t in config.EVENT_TYPES:
        pdf = ev.filter(F.col("event_type") == t).select(*cols).toPandas()   # ke driver
        if pdf.empty:
            continue
        labels, info = clustering.cluster_type(pdf, config.HDBSCAN_MIN_CLUSTER_SIZE,
                                               config.HDBSCAN_MAX_FIT)
        pdf["cluster_id"] = labels
        labelled.append(pdf)
        cl_info.append({"event_type": t, **info})
        print(f"[HDBSCAN] {t}: n={info['n']}, zona={info['n_clusters']}, "
              f"noise={info['noise_ratio']:.0%}, silhouette={info['silhouette']}")
    lab = pd.concat(labelled, ignore_index=True)
    profiles = clustering.profile_clusters(lab)
    profiles.to_parquet(OUT / "cluster_profiles.parquet", index=False)

    # tulis balik cluster_id ke Spark / Hive
    cl_sdf = spark.createDataFrame(lab[["event_type", "event_id", "cluster_id"]])
    ev_cl = ev.join(cl_sdf, ["event_type", "event_id"], "left").fillna({"cluster_id": -1})
    ev_cl.write.mode("overwrite").parquet(f"{config.PROCESSED_PATH}/events_clustered")
    spark.sql("CREATE DATABASE IF NOT EXISTS disaster")
    drop_table_clean(spark, "disaster", "dw_event_clustered")
    spark.read.parquet(f"{config.PROCESSED_PATH}/events_clustered") \
        .write.mode("overwrite").saveAsTable("disaster.dw_event_clustered")
    t_cluster = time.time() - t0

    events_pdf = ev_cl.select(
        "event_type", "event_id", "event_name", "country", "country_main", "from_date", "year",
        "month", "year_month", "alert_level", "alert_score", "severity_value", "severity_unit",
        "severity_text", "lat", "lon", "cluster_id").toPandas()
    events_pdf["from_date"] = pd.to_datetime(events_pdf["from_date"])
    events_pdf.to_parquet(OUT / "events.parquet", index=False)

    # ---------------- 2. Klasifikasi alert (MLlib) ----------------
    t0 = time.time()
    alert_metrics, cm = alert_classifier.run(ev)
    (OUT / "alert_model.json").write_text(json.dumps(alert_metrics, indent=2))
    cm.to_parquet(OUT / "alert_confusion.parquet", index=False)
    print(f"[ALERT] akurasi={alert_metrics.get('accuracy')}, f1={alert_metrics.get('f1_weighted')}")
    t_alert = time.time() - t0

    # ---------------- 3. Agregat bulanan + deteksi peningkatan ----------------
    monthly = (ev.groupBy("event_type", "year_month").agg(F.count("*").alias("n")).toPandas())

    # ---------------- 4. Forecast (MLlib GBT) ----------------
    t0 = time.time()
    fc, fc_metrics, grid = forecast.run(spark, monthly, config.EVENT_TYPES,
                                        config.HIST_START, config.HIST_END, config.FORECAST_HORIZON)
    fc.to_parquet(OUT / "forecast.parquet", index=False)
    fc_metrics.to_parquet(OUT / "forecast_metrics.parquet", index=False)
    detect_increase(grid).to_parquet(OUT / "monthly_counts.parquet", index=False)
    print("[FORECAST] backtest 12 bulan:")
    print(fc_metrics[["event_type", "mae", "rmse", "mae_naive"]].round(2).to_string(index=False))
    t_fc = time.time() - t0

    run_info = {
        "data_mode": "demo" if is_demo else "real",
        "n_events": int(n_events),
        "hist_start": config.HIST_START, "hist_end": config.HIST_END,
        "forecast_from": fc.loc[fc.kind == "prediksi", "year_month"].min(),
        "forecast_to": fc.loc[fc.kind == "prediksi", "year_month"].max(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "storage": "HDFS" if config.USE_HDFS else "lokal",
        "clustering": {"algorithm": "HDBSCAN (scikit-learn), metric haversine",
                       "base_min_cluster_size": config.HDBSCAN_MIN_CLUSTER_SIZE, "per_type": cl_info},
        "timings_sec": {"clustering": round(t_cluster, 1), "alert_model": round(t_alert, 1),
                        "forecast": round(t_fc, 1), "total_analytics": round(time.time() - t_all, 1)},
    }
    (OUT / "run_info.json").write_text(json.dumps(run_info, indent=2, default=str))
    print(f"[ANALYTICS] selesai ({time.time() - t_all:.1f}s) -> {OUT}")
    spark.stop()


if __name__ == "__main__":
    run()
