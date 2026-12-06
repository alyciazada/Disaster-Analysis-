"""Pembuat SparkSession yang sama untuk semua job (local[*], dengan dukungan Hive)."""
import os
from pyspark.sql import SparkSession

from pipeline import config


def get_spark(app_name: str, hive: bool = True) -> SparkSession:
    b = (SparkSession.builder.appName(app_name)
         .master(os.getenv("SPARK_MASTER", "local[*]"))
         .config("spark.driver.memory", os.getenv("SPARK_DRIVER_MEMORY", "3g"))
         .config("spark.sql.session.timeZone", "UTC")
         # data GDACS kadang kotor: nilai tidak valid -> NULL (bukan error), seperti Spark 3
         .config("spark.sql.ansi.enabled", "false")
         .config("spark.sql.shuffle.partitions", os.getenv("SPARK_SHUFFLE_PARTITIONS", "8"))
         .config("spark.sql.warehouse.dir", config.WAREHOUSE_PATH)
         .config("spark.ui.showConsoleProgress", "false"))
    if config.USE_HDFS:
        b = b.config("spark.hadoop.fs.defaultFS", config.HDFS_URI)
    if hive:
        # Hive metastore lokal (Derby) disimpan di data/metastore_db, data tabel di warehouse (HDFS)
        b = (b.config("spark.hadoop.javax.jdo.option.ConnectionURL",
                      f"jdbc:derby:;databaseName={config.METASTORE_DIR};create=true")
             .config("spark.sql.catalogImplementation", "hive")
             .enableHiveSupport())
    spark = b.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def drop_table_clean(spark: SparkSession, db: str, table: str) -> None:
    """DROP TABLE + hapus folder sisa di warehouse.
    Mencegah error LOCATION_ALREADY_EXISTS jika metastore & isi HDFS tidak sinkron
    (misal metastore_db dihapus tetapi HDFS masih menyimpan tabel lama, atau sebaliknya)."""
    spark.sql(f"DROP TABLE IF EXISTS {db}.{table}")
    jvm = spark.sparkContext._jvm
    path = jvm.org.apache.hadoop.fs.Path(f"{config.WAREHOUSE_PATH}/{db}.db/{table}")
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    if fs.exists(path):
        fs.delete(path, True)
