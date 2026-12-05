"""
spark_etl.py  -  Tahap IV (Spark ETL) di rancangan arsitektur.

Input : GeoJSON mentah GDACS (HDFS /gdacs/raw atau data/raw lokal)
Output: 1 baris = 1 kejadian, disimpan sebagai
        - <PROCESSED>/events      (Parquet, dibaca Hive & analytics)
        - <PROCESSED>/events_tsv  (TSV sederhana, input MapReduce)

Langkah (sesuai slide "Data Preprocessing"):
 1. Hapus duplikat berdasarkan ID kejadian (dan episode)
 2. Rapikan tanggal; turunkan fitur tahun dan bulan
 3. Ambil koordinat dari geometry (urutan: longitude, latitude) dan nama negara
 4. Alert level jadi angka: Green=1, Orange=2, Red=3
 5. Tangani data kosong (koordinat dibuang, alert kosong -> Green)
 6. Ubah lat/lon ke koordinat 3D (x, y, z)
"""
import time

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from pipeline import config
from pipeline.spark_session import get_spark

S = T.StringType()
# Semua skalar dibaca sebagai string agar satu nilai aneh tidak membuat seluruh file gagal dibaca.
PROPS = T.StructType([T.StructField(n, S) for n in [
    "eventtype", "eventid", "episodeid", "eventname", "name", "alertlevel", "alertscore",
    "country", "iso3", "fromdate", "todate", "istemporary"]] + [
    T.StructField("affectedcountries", T.ArrayType(T.StructType([
        T.StructField("iso3", S), T.StructField("countryname", S)]))),
    T.StructField("severitydata", T.StructType([
        T.StructField("severity", S), T.StructField("severitytext", S),
        T.StructField("severityunit", S)])),
])
FEATURE = T.StructType([
    T.StructField("bbox", S),
    T.StructField("geometry", T.StructType([T.StructField("type", S), T.StructField("coordinates", S)])),
    T.StructField("properties", PROPS),
])
ROOT = T.StructType([
    T.StructField("metadata", T.StructType([T.StructField("eventtype", S), T.StructField("demo", S)])),
    T.StructField("features", T.ArrayType(FEATURE)),
])


def parse_ts(col):
    """GDACS kadang memakai format berbeda; coba beberapa pola."""
    return F.coalesce(*[F.try_to_timestamp(col, F.lit(p)) for p in
                        ["yyyy-MM-dd'T'HH:mm:ss", "yyyy-MM-dd'T'HH:mm:ss.SSS",
                         "yyyy-MM-dd HH:mm:ss", "dd/MMM/yyyy HH:mm:ss", "yyyy-MM-dd"]])


def run():
    t0 = time.time()
    spark = get_spark("gdacs-spark-etl", hive=False)
    src = f"{config.RAW_PATH}/gdacs_*.json"
    print(f"[ETL] membaca {src}")
    raw = spark.read.schema(ROOT).option("multiLine", True).json(src)

    f = (raw.select(F.col("metadata.demo").alias("meta_demo"), F.explode("features").alias("f"))
         .select("meta_demo", "f.bbox", "f.geometry.coordinates", "f.properties.*"))
    n_raw = f.count()

    coords = F.from_json("coordinates", T.ArrayType(T.DoubleType()))
    bbox = F.from_json("bbox", T.ArrayType(T.DoubleType()))
    sev = F.col("severitydata.severity").cast("double")
    alert = F.initcap(F.trim(F.col("alertlevel")))
    country_raw = F.nullif(F.trim(F.col("country")), F.lit(""))
    affected = F.nullif(F.trim(F.get(F.col("affectedcountries"), 0)["countryname"]), F.lit(""))

    df = (f.select(
        F.upper(F.trim("eventtype")).alias("event_type"),
        F.col("eventid").cast("long").alias("event_id"),
        F.coalesce(F.col("episodeid").cast("long"), F.lit(0)).alias("episode_id"),
        F.coalesce(F.col("eventname"), F.col("name")).alias("event_name"),
        F.when(alert.isin("Green", "Orange", "Red"), alert).alias("alert_raw"),
        F.coalesce(country_raw, affected).alias("country"),
        F.nullif(F.trim(F.col("iso3")), F.lit("")).alias("iso3"),
        parse_ts(F.col("fromdate")).alias("from_date"),
        parse_ts(F.col("todate")).alias("to_date"),
        # geometry Point = [lon, lat]; jika bukan Point, pakai titik tengah bbox
        F.coalesce(F.get(coords, 0), (F.get(bbox, 0) + F.get(bbox, 2)) / 2).alias("lon"),
        F.coalesce(F.get(coords, 1), (F.get(bbox, 1) + F.get(bbox, 3)) / 2).alias("lat"),
        sev.alias("severity_value"),
        F.col("severitydata.severityunit").alias("severity_unit"),
        F.col("severitydata.severitytext").alias("severity_text"),
        (F.lower(F.col("meta_demo")) == "true").alias("is_demo"),
    ).filter(F.col("event_type").isin(config.EVENT_TYPES) & F.col("event_id").isNotNull()))

    # --- 5. data kosong: tanpa koordinat / tanggal tidak bisa dipakai -> buang
    df = df.filter(F.col("lat").between(-90, 90) & F.col("lon").between(-180, 180)
                   & F.col("from_date").isNotNull())

    # --- 1. dedup: 1 event bisa punya banyak episode; ambil episode terakhir,
    #        tapi alert = alert tertinggi selama event berlangsung
    score = (F.when(F.col("alert_raw") == "Red", 3).when(F.col("alert_raw") == "Orange", 2)
             .when(F.col("alert_raw") == "Green", 1))
    w_ev = Window.partitionBy("event_type", "event_id")
    df = (df.withColumn("alert_score", F.coalesce(F.max(score).over(w_ev), F.lit(1)))
            .withColumn("rn", F.row_number().over(w_ev.orderBy(F.col("episode_id").desc())))
            .filter("rn = 1").drop("rn", "alert_raw"))

    # --- 4. alert jadi angka & label
    df = df.withColumn("alert_level", F.when(F.col("alert_score") == 3, "Red")
                       .when(F.col("alert_score") == 2, "Orange").otherwise("Green"))

    # --- 3. negara utama (kolom country GDACS bisa berisi beberapa negara dipisah koma)
    df = (df.withColumn("country", F.coalesce(F.col("country"), F.lit("Laut / Tidak diketahui")))
            .withColumn("country_main", F.trim(F.get(F.split("country", ","), 0))))

    # --- 2. tanggal & fitur waktu, batasi ke rentang histori
    df = (df.filter((F.col("from_date") >= F.lit(config.HIST_START))
                    & (F.col("from_date") < F.date_add(F.lit(config.HIST_END), 1)))
            .withColumn("year", F.year("from_date"))
            .withColumn("month", F.month("from_date"))
            .withColumn("year_month", F.date_format("from_date", "yyyy-MM"))
            .withColumn("duration_days",
                        F.greatest(F.datediff(F.coalesce("to_date", "from_date"), "from_date"), F.lit(0))))

    # --- 6. koordinat 3D pada bola satuan (jarak antar titik akurat di skala dunia)
    lat_r, lon_r = F.radians("lat"), F.radians("lon")
    df = (df.withColumn("x", F.cos(lat_r) * F.cos(lon_r))
            .withColumn("y", F.cos(lat_r) * F.sin(lon_r))
            .withColumn("z", F.sin(lat_r)))

    cols = ["event_type", "event_id", "episode_id", "event_name", "country", "country_main", "iso3",
            "from_date", "to_date", "year", "month", "year_month", "duration_days",
            "alert_level", "alert_score", "severity_value", "severity_unit", "severity_text",
            "lat", "lon", "x", "y", "z", "is_demo"]
    df = df.select(*cols).cache()
    n_clean = df.count()

    out = f"{config.PROCESSED_PATH}/events"
    df.coalesce(4).write.mode("overwrite").parquet(out)
    (df.select("event_type", "year_month", "event_id").coalesce(2)
       .write.mode("overwrite").option("sep", "\t").csv(f"{config.PROCESSED_PATH}/events_tsv"))

    print(f"[ETL] baris mentah (feature): {n_raw:,}  ->  kejadian bersih: {n_clean:,}")
    df.groupBy("event_type").count().orderBy("event_type").show()
    print(f"[ETL] tersimpan di {out}  ({time.time() - t0:.1f}s)")
    spark.stop()


if __name__ == "__main__":
    run()
