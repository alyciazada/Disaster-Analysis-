"""
alert_classifier.py - Klasifikasi tingkat peringatan (Green/Orange/Red) dengan Spark MLlib.

Fitur: jenis bencana (one-hot), posisi 3D (x,y,z), bulan, log(severity), durasi.
Model: RandomForestClassifier dengan bobot kelas (karena Green jauh lebih banyak).
Evaluasi: split 80/20, akurasi, F1 tertimbang, recall per kelas, confusion matrix.
"""
import math

import pandas as pd
from pyspark.ml import Pipeline
from pyspark.ml.classification import RandomForestClassifier
from pyspark.ml.evaluation import MulticlassClassificationEvaluator
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.sql import functions as F

LABELS = ["Green", "Orange", "Red"]


def run(events_df):
    df = (events_df
          .withColumn("sev_log", F.log1p(F.greatest(F.coalesce("severity_value", F.lit(0.0)), F.lit(0.0))))
          .withColumn("has_sev", F.col("severity_value").isNotNull().cast("double"))
          .withColumn("month_d", F.col("month").cast("double"))
          .withColumn("dur_log", F.log1p(F.col("duration_days").cast("double")))
          .withColumn("label", F.when(F.col("alert_level") == "Red", 2.0)
                      .when(F.col("alert_level") == "Orange", 1.0).otherwise(0.0)))

    counts = {int(r["label"]): r["count"] for r in df.groupBy("label").count().collect()}
    if len(counts) < 2:
        return {"status": "skip", "reason": "hanya ada satu kelas alert"}, pd.DataFrame()
    total = sum(counts.values())
    w = {k: total / (len(counts) * v) for k, v in counts.items()}
    wexpr = F.lit(1.0)
    for k, v in w.items():
        wexpr = F.when(F.col("label") == float(k), F.lit(v)).otherwise(wexpr)
    df = df.withColumn("w", wexpr)

    train, test = df.randomSplit([0.8, 0.2], seed=42)
    feats = ["type_vec", "x", "y", "z", "month_d", "sev_log", "has_sev", "dur_log"]
    pipe = Pipeline(stages=[
        StringIndexer(inputCol="event_type", outputCol="type_idx", handleInvalid="keep"),
        OneHotEncoder(inputCols=["type_idx"], outputCols=["type_vec"]),
        VectorAssembler(inputCols=feats, outputCol="features"),
        RandomForestClassifier(labelCol="label", featuresCol="features", weightCol="w",
                               numTrees=100, maxDepth=8, seed=42),
    ])
    model = pipe.fit(train)
    pred = model.transform(test).cache()

    ev = MulticlassClassificationEvaluator(labelCol="label", predictionCol="prediction")
    metrics = {
        "status": "ok",
        "model": "RandomForestClassifier (Spark MLlib, 100 trees, maxDepth 8, class weight)",
        "n_train": train.count(), "n_test": pred.count(),
        "accuracy": ev.evaluate(pred, {ev.metricName: "accuracy"}),
        "f1_weighted": ev.evaluate(pred, {ev.metricName: "f1"}),
        "class_counts": {LABELS[k]: int(v) for k, v in counts.items()},
    }
    for i, name in enumerate(LABELS):
        if i in counts:
            metrics[f"recall_{name}"] = ev.evaluate(pred, {ev.metricName: "recallByLabel",
                                                          ev.metricLabel: float(i)})
    # kepentingan fitur (one-hot jenis bencana dijumlahkan jadi satu)
    rf = model.stages[-1]
    imp = rf.featureImportances.toArray()
    n_types = len(imp) - (len(feats) - 1)
    names = ["Jenis bencana"] + ["Posisi x", "Posisi y", "Posisi z", "Bulan", "Severity (log)",
                                 "Ada severity", "Durasi (log)"]
    vals = [float(imp[:n_types].sum())] + [float(v) for v in imp[n_types:]]
    metrics["feature_importance"] = {k: v for k, v in zip(names, vals) if not math.isnan(v)}

    cm = (pred.groupBy("label", "prediction").count().toPandas())
    cm["actual"] = cm["label"].astype(int).map(dict(enumerate(LABELS)))
    cm["predicted"] = cm["prediction"].astype(int).map(dict(enumerate(LABELS)))
    pred.unpersist()
    return metrics, cm[["actual", "predicted", "count"]]
