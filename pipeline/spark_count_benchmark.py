"""
spark_count_benchmark.py - hitungan yang SAMA dengan MapReduce (jumlah kejadian per jenis per bulan),
tetapi dengan Spark. Mencatat waktu + memeriksa apakah hasilnya identik dengan MapReduce.
Hasil: data/serving/benchmark.json
"""
import json
import time

import pandas as pd
from pyspark.sql import functions as F

from pipeline import config
from pipeline.spark_session import get_spark


def run():
    spark = get_spark("gdacs-spark-count", hive=False)
    t0 = time.time()
    df = (spark.read.option("sep", "\t").csv(f"{config.PROCESSED_PATH}/events_tsv")
          .toDF("event_type", "year_month", "event_id"))
    res = df.groupBy("event_type", "year_month").agg(F.count("*").alias("n")).toPandas()
    secs = round(time.time() - t0, 3)
    spark.stop()

    bench = [{"engine": "Spark", "mode": "spark-local", "seconds": secs, "rows": len(res)}]
    same = None
    mr_json = config.SERVING_DIR / "benchmark_mapreduce.json"
    mr_tsv = config.SERVING_DIR / "mapreduce_counts.tsv"
    if mr_json.exists() and mr_tsv.exists():
        bench.append(json.loads(mr_json.read_text()))
        mr = pd.read_csv(mr_tsv, sep="\t", names=["event_type", "year_month", "n"], dtype={"year_month": str})
        a = res.sort_values(["event_type", "year_month"]).reset_index(drop=True)
        b = mr.sort_values(["event_type", "year_month"]).reset_index(drop=True)
        same = bool(len(a) == len(b) and (a[["event_type", "year_month"]].values == b[["event_type", "year_month"]].values).all()
                    and (a["n"].astype(int).values == b["n"].astype(int).values).all())
    out = {"results": bench, "identical_output": same, "task": "jumlah kejadian per jenis per bulan"}
    (config.SERVING_DIR / "benchmark.json").write_text(json.dumps(out, indent=2))
    print(f"[BENCH] Spark {secs}s | hasil sama dengan MapReduce: {same}")


if __name__ == "__main__":
    run()
