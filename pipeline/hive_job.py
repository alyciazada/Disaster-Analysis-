"""
hive_job.py  -  Tahap V (Hive): menjalankan hive/dw_tables.hql lalu mengekspor agregat
ke data/serving/ (nanti dimuat ke MongoDB dan dibaca dashboard).
"""
import re
import time

from pipeline import config
from pipeline.spark_session import drop_table_clean, get_spark

HQL = config.ROOT / "hive" / "dw_tables.hql"


def statements(text):
    text = re.sub(r"--[^\n]*", "", text)                     # buang komentar
    text = text.replace("${PROCESSED}", config.PROCESSED_PATH)
    return [s.strip() for s in text.split(";") if s.strip()]


def run():
    t0 = time.time()
    spark = get_spark("gdacs-hive")
    for i, stmt in enumerate(statements(HQL.read_text(encoding="utf-8")), 1):
        print(f"[HIVE] ({i}) {stmt.splitlines()[0][:90]}")
        m = re.match(r"DROP TABLE IF EXISTS (\w+)\.(\w+)$", stmt, re.I)
        if m:                      # drop + bersihkan folder sisa di warehouse
            drop_table_clean(spark, m.group(1), m.group(2))
        else:
            spark.sql(stmt)

    print("[HIVE] tabel di database 'disaster':")
    spark.sql("SHOW TABLES IN disaster").show(truncate=False)

    for tbl in ["dw_agg_monthly", "dw_agg_type_year", "dw_agg_alert", "dw_agg_country"]:
        pdf = spark.table(f"disaster.{tbl}").toPandas()
        pdf.to_parquet(config.SERVING_DIR / f"{tbl.replace('dw_', '')}.parquet", index=False)
        print(f"[HIVE] {tbl}: {len(pdf):,} baris -> serving/{tbl.replace('dw_', '')}.parquet")

    print(f"[HIVE] selesai ({time.time() - t0:.1f}s)")
    spark.stop()


if __name__ == "__main__":
    run()
