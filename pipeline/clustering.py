"""
clustering.py - Analisis spasial dengan HDBSCAN (pengganti K-Means++).

Kenapa HDBSCAN:
 - tidak perlu menentukan k (jumlah zona muncul dari kepadatan data)
 - zona boleh berbentuk tidak membulat (mis. sabuk cincin api)
 - titik terpencil diberi label -1 (noise), tidak dipaksa masuk zona

MLlib tidak punya HDBSCAN, jadi data tiap jenis bencana diambil ke driver
(df.toPandas()) lalu di-cluster dengan scikit-learn, kemudian cluster_id
ditulis kembali ke DataFrame Spark.

Metrik jarak: haversine pada (lat, lon) dalam radian -> jarak di permukaan bumi.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN
from sklearn.metrics import silhouette_score
from sklearn.neighbors import BallTree

EARTH_KM = 6371.0


def _min_cluster_size(n, base):
    # jenis bencana yang jarang (mis. Gunung Api) tetap bisa membentuk zona
    return int(max(5, min(base, n // 10)))


def cluster_type(pdf: pd.DataFrame, base_min_size=20, max_fit=15000, seed=42):
    """pdf berisi kolom lat, lon. Mengembalikan (labels, info)."""
    n = len(pdf)
    X = np.radians(pdf[["lat", "lon"]].to_numpy())
    mcs = _min_cluster_size(n, base_min_size)
    if n < max(10, mcs * 2):
        return np.full(n, -1), {"n": n, "min_cluster_size": mcs, "n_clusters": 0,
                                 "noise_ratio": 1.0, "silhouette": None, "fit_sample": n}

    rng = np.random.default_rng(seed)
    fit_idx = np.arange(n) if n <= max_fit else np.sort(rng.choice(n, max_fit, replace=False))
    model = HDBSCAN(min_cluster_size=mcs, min_samples=max(5, mcs // 2),
                    metric="haversine", cluster_selection_method="eom")
    fit_labels = model.fit_predict(X[fit_idx])

    labels = np.full(n, -1)
    labels[fit_idx] = fit_labels
    if len(fit_idx) < n:
        # titik di luar sampel: ikut label tetangga terdekat yang sudah di-cluster
        rest = np.setdiff1d(np.arange(n), fit_idx)
        tree = BallTree(X[fit_idx], metric="haversine")
        _, nn = tree.query(X[rest], k=1)
        labels[rest] = fit_labels[nn[:, 0]]

    labels = _relabel_by_size(labels)
    k = int(labels.max() + 1) if (labels >= 0).any() else 0
    sil = None
    mask = labels >= 0
    if k >= 2 and mask.sum() > k:
        sil = float(silhouette_score(X[mask], labels[mask], metric="haversine",
                                     sample_size=min(5000, int(mask.sum())), random_state=seed))
    return labels, {"n": n, "min_cluster_size": mcs, "n_clusters": k,
                    "noise_ratio": float((labels < 0).mean()), "silhouette": sil,
                    "fit_sample": int(len(fit_idx))}


def _relabel_by_size(labels):
    """Zona 0 = zona terbesar, dst. Noise tetap -1."""
    out = labels.copy()
    ids = pd.Series(labels[labels >= 0]).value_counts().index
    for new, old in enumerate(ids):
        out[labels == old] = new
    return out


def profile_clusters(pdf: pd.DataFrame) -> pd.DataFrame:
    """Profil tiap zona: jumlah kejadian, pusat, radius, negara dominan, rata-rata alert."""
    rows = []
    for (t, cid), g in pdf.groupby(["event_type", "cluster_id"]):
        v = g[["x", "y", "z"]].mean().to_numpy()
        norm = np.linalg.norm(v) or 1.0
        x, y, z = v / norm
        clat, clon = np.degrees(np.arcsin(z)), np.degrees(np.arctan2(y, x))
        d = _haversine_km(clat, clon, g["lat"].to_numpy(), g["lon"].to_numpy())
        top = g["country_main"].value_counts()
        rows.append({
            "event_type": t, "cluster_id": int(cid),
            "zone_label": "Noise (tersebar)" if cid < 0 else f"Zona {int(cid) + 1}",
            "n_events": int(len(g)),
            "center_lat": float(clat), "center_lon": float(clon),
            "radius_km_median": float(np.median(d)),
            "dominant_country": top.index[0] if len(top) else "-",
            "dominant_share": float(top.iloc[0] / len(g)) if len(top) else 0.0,
            "avg_alert_score": float(g["alert_score"].mean()),
            "n_red": int((g["alert_level"] == "Red").sum()),
            "first_year": int(g["year"].min()), "last_year": int(g["year"].max()),
        })
    return pd.DataFrame(rows)


def _haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))
