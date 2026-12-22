"""Perhitungan Cek Sekitarku (tanpa kode tampilan)."""
import numpy as np
import pandas as pd


def find_nearby(events, lat, lon, radius_km):
    """Event dengan jarak haversine <= radius_km, urut dari yang terdekat."""
    e = events.dropna(subset=["lat", "lon"])
    e = e[e["lat"].between(-90, 90) & e["lon"].between(-180, 180)]
    p1, p2 = np.radians(lat), np.radians(e["lat"].to_numpy())
    dlon = np.radians(e["lon"].to_numpy() - lon)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlon / 2) ** 2
    d = 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    return e.assign(jarak_km=d)[d <= radius_km].sort_values("jarak_km")


def month_history(near, month, start, end):
    """Per jenis: jumlah tahun yang punya kejadian pada bulan pilihan, dan total periode."""
    total = sum(p.month == month for p in pd.period_range(start, end, freq="M"))
    m = near[(near["from_date"].dt.month == month)
             & near["from_date"].between(pd.Timestamp(start), pd.Timestamp(end) + pd.Timedelta(days=1))]
    return m.groupby("jenis")["from_date"].apply(lambda s: s.dt.year.nunique()).to_dict(), total


def circle(lat, lon, radius_km, n=90):
    """Titik-titik lingkaran radius di permukaan bumi."""
    b, d = np.linspace(0, 2 * np.pi, n), radius_km / 6371.0
    p1 = np.radians(lat)
    p2 = np.arcsin(np.sin(p1) * np.cos(d) + np.cos(p1) * np.sin(d) * np.cos(b))
    l2 = np.radians(lon) + np.arctan2(np.sin(b) * np.sin(d) * np.cos(p1), np.cos(d) - np.sin(p1) * np.sin(p2))
    return np.degrees(p2), np.degrees(l2)
