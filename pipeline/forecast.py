"""
forecast.py - Forecast jumlah kejadian per bulan untuk tiap jenis bencana (Spark MLlib).

Target    : jumlah event per bulan per jenis (EQ TC FL VO DR WF), 6 bulan ke depan
            (Desember 2026 - Mei 2027). Yang diprediksi frekuensi, bukan bencana tertentu.
Model     : GBTRegressor (MLlib), satu model gabungan untuk semua jenis.
Fitur     : lag 1,2,3,6,12 bulan; rata-rata bergerak 3 & 12 bulan; musim (sin/cos bulan);
            indeks waktu (tren); jenis bencana (one-hot). Target memakai log1p(jumlah).
Prediksi  : rekursif (prediksi bulan ke-1 dipakai sebagai lag untuk bulan ke-2, dst).
Evaluasi  : backtest 12 bulan terakhir histori dengan cara rekursif yang sama, dibandingkan
            baseline seasonal naive (nilai bulan yang sama tahun lalu).
Rentang   : prediksi ± 1,96 × RMSE backtest per jenis (dipotong di 0).
"""
import math

import numpy as np
import pandas as pd
from pyspark.ml import Pipeline
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor

LAGS = [1, 2, 3, 6, 12]
NUM_FEATS = [f"lag{l}" for l in LAGS] + ["roll3", "roll12", "m_sin", "m_cos", "trend"]
BACKTEST = 12


def month_range(start, periods):
    return pd.period_range(pd.Period(start, "M"), periods=periods, freq="M")


def build_grid(monthly: pd.DataFrame, types, start, end):
    """monthly: event_type, year_month, n -> grid lengkap (bulan tanpa kejadian = 0)."""
    months = pd.period_range(pd.Period(start, "M"), pd.Period(end, "M"), freq="M")
    idx = pd.MultiIndex.from_product([types, months.strftime("%Y-%m")], names=["event_type", "year_month"])
    g = monthly.set_index(["event_type", "year_month"])["n"].reindex(idx, fill_value=0).reset_index()
    return g, months


def _feature_row(y, t, period, n_total):
    """y = array jumlah (skala asli) sampai indeks t-1."""
    ly = np.log1p(np.asarray(y, dtype=float))
    row = {f"lag{l}": ly[t - l] for l in LAGS}
    row["roll3"] = ly[t - 3:t].mean()
    row["roll12"] = ly[t - 12:t].mean()
    row["m_sin"] = math.sin(2 * math.pi * period.month / 12)
    row["m_cos"] = math.cos(2 * math.pi * period.month / 12)
    row["trend"] = t / n_total
    return row


def _training_rows(series, months, upto):
    rows = []
    n_total = len(months)
    for t_type, y in series.items():
        for t in range(12, upto):
            r = _feature_row(y, t, months[t], n_total)
            r.update(event_type=t_type, label=float(np.log1p(y[t])))
            rows.append(r)
    return pd.DataFrame(rows)


def _pipeline():
    return Pipeline(stages=[
        StringIndexer(inputCol="event_type", outputCol="type_idx"),
        OneHotEncoder(inputCols=["type_idx"], outputCols=["type_vec"], dropLast=False),
        VectorAssembler(inputCols=["type_vec"] + NUM_FEATS, outputCol="features"),
        GBTRegressor(labelCol="label", featuresCol="features", maxIter=80, maxDepth=4,
                     stepSize=0.1, subsamplingRate=0.9, seed=42),
    ])


def _recursive(spark, model, series, start_t, steps, all_months):
    """Prediksi rekursif mulai indeks start_t sebanyak steps langkah."""
    hist = {k: list(v[:start_t]) for k, v in series.items()}
    n_total = len(all_months)
    out = []
    for h in range(steps):
        t = start_t + h
        rows = []
        for k, y in hist.items():
            r = _feature_row(y, t, all_months[t], n_total)
            r["event_type"] = k
            rows.append(r)
        pred = model.transform(spark.createDataFrame(pd.DataFrame(rows))).select("event_type", "prediction").toPandas()
        for _, p in pred.iterrows():
            yhat = max(0.0, float(np.expm1(p["prediction"])))
            hist[p["event_type"]].append(yhat)
            out.append({"event_type": p["event_type"], "year_month": all_months[t].strftime("%Y-%m"),
                        "yhat": yhat})
    return pd.DataFrame(out)


def run(spark, monthly: pd.DataFrame, types, hist_start, hist_end, horizon):
    grid, months = build_grid(monthly, types, hist_start, hist_end)
    series = {t: grid.loc[grid.event_type == t, "n"].to_numpy(dtype=float) for t in types}
    n = len(months)
    future = month_range(months[-1] + 1, horizon)
    all_months = months.append(future)

    # ---- 1. backtest: latih s/d n-12, prediksi rekursif 12 bulan terakhir
    bt_model = _pipeline().fit(spark.createDataFrame(_training_rows(series, months, n - BACKTEST)))
    bt = _recursive(spark, bt_model, series, n - BACKTEST, BACKTEST, all_months)
    actual = grid.rename(columns={"n": "actual"})
    bt = bt.merge(actual, on=["event_type", "year_month"])
    bt["naive"] = [series[r.event_type][months.get_loc(pd.Period(r.year_month, "M")) - 12]
                   for r in bt.itertuples()]
    metrics = []
    for t, g in bt.groupby("event_type"):
        err, nerr = g["yhat"] - g["actual"], g["naive"] - g["actual"]
        mae, mae_n = float(err.abs().mean()), float(nerr.abs().mean())
        metrics.append({"event_type": t, "mae": mae, "rmse": float(np.sqrt((err ** 2).mean())),
                        "mae_naive": mae_n, "rmse_naive": float(np.sqrt((nerr ** 2).mean())),
                        "skill_vs_naive": (1 - mae / mae_n) if mae_n > 0 else None,
                        "mean_actual": float(g["actual"].mean()),
                        "backtest_from": g["year_month"].min(), "backtest_to": g["year_month"].max()})
    metrics = pd.DataFrame(metrics)

    # ---- 2. model final: latih dengan seluruh histori, prediksi Des 2026 - Mei 2027
    model = _pipeline().fit(spark.createDataFrame(_training_rows(series, months, n)))
    fc = _recursive(spark, model, series, n, horizon, all_months)
    rmse = metrics.set_index("event_type")["rmse"]
    fc["lower"] = [max(0.0, r.yhat - 1.96 * rmse[r.event_type]) for r in fc.itertuples()]
    fc["upper"] = [r.yhat + 1.96 * rmse[r.event_type] for r in fc.itertuples()]

    hist = grid.rename(columns={"n": "value"}).assign(kind="histori")
    fc_out = fc.rename(columns={"yhat": "value"}).assign(kind="prediksi")
    bt_out = bt[["event_type", "year_month", "yhat"]].rename(columns={"yhat": "value"}).assign(kind="backtest")
    result = pd.concat([hist, bt_out, fc_out], ignore_index=True)
    return result, metrics, grid
