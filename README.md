# 🌏 Disaster Analytics

localhost:8501 

**Analisis Big Data untuk Pemantauan dan Pemetaan Bencana Global**, berbasis data
[GDACS](https://www.gdacs.org) (Global Disaster Alert and Coordination System).

Pipeline batch end-to-end: **GDACS API → Ingestion → HDFS → Spark ETL → Hive + MapReduce →
Analytics (HDBSCAN, MLlib) → MongoDB → Dashboard Streamlit**. Semuanya dijalankan oleh satu perintah
`run_pipeline.sh` dan dikemas dengan Docker Compose.

| Jenis bencana | Kode GDACS |
|---|---|
| Gempa Bumi | EQ |
| Siklon Tropis | TC |
| Banjir | FL |
| Gunung Api | VO |
| Kekeringan | DR |
| Kebakaran Hutan | WF |

**Yang di-forecast:** jumlah event per bulan untuk tiap jenis bencana, selama 6 bulan ke depan
(Desember 2026 sampai Mei 2027). Yang diprediksi adalah frekuensi kejadian, bukan bencana tertentu.
Data histori: 5 tahun terakhir, 1 Desember 2021 sampai 30 November 2026 (60 bulan).

---

## ⚡ Mulai cepat (Docker)

```bash
# 1. ambil data asli GDACS (di laptop, butuh internet), sekitar 7–20 menit
python ingestion/gdacs_client.py

# 2. nyalakan HDFS, MongoDB, dan dashboard
docker compose up -d --build

# 3. jalankan seluruh pipeline
docker compose run --rm pipeline

# 4. buka dashboard
#    http://localhost:8501  (HDFS UI: http://localhost:9870)
```

Belum punya data? Coba dulu dengan **data demo sintetis**: `docker compose run --rm pipeline --demo`.
Dashboard akan menampilkan peringatan **MODE DEMO** supaya tidak tertukar dengan data asli.

📘 **Panduan lengkap langkah demi langkah** (lokal, Docker, pipeline, push ke GitHub, deploy ke
Streamlit Cloud): [`docs/PANDUAN.md`](docs/PANDUAN.md)

---

## 🗂️ Struktur repo

```
.
├── ingestion/
│   ├── gdacs_client.py        # II. tarik data GDACS per jenis & per bulan -> data/raw/
│   └── make_demo_data.py      #     data DEMO sintetis (untuk uji coba saja)
├── pipeline/
│   ├── config.py              # semua pengaturan (bisa diubah lewat .env)
│   ├── spark_session.py       # SparkSession + Hive metastore
│   ├── spark_etl.py           # IV. cleaning, dedup, fitur waktu, koordinat 3D
│   ├── hive_job.py            # V.  jalankan hive/dw_tables.hql + ekspor agregat
│   ├── spark_count_benchmark.py # V. hitungan yang sama dengan MapReduce, untuk perbandingan
│   ├── clustering.py          # VI. HDBSCAN (haversine) + profil zona
│   ├── alert_classifier.py    # VI. RandomForest MLlib: prediksi Green/Orange/Red
│   ├── forecast.py            # VI. GBTRegressor MLlib: forecast Des 2026 – Mei 2027
│   ├── analytics.py           # VI. orkestrasi analytics, tulis hasil ke data/serving/
│   └── load_to_mongo.py       # VI. muat hasil ke MongoDB
├── hive/dw_tables.hql         # tabel dw_event & dw_agg_* (HiveQL)
├── mapreduce/                 # mapper.py, reducer.py, run_mapreduce.sh (Hadoop Streaming)
├── dashboard/                 # VII. Streamlit: app.py, theme.py (palet PPT), data_loader.py
├── data/serving/              # hasil akhir (ikut di-push, dipakai Streamlit Cloud)
├── docker/                    # konfigurasi Hadoop
├── Dockerfile, docker-compose.yml, run_pipeline.sh
├── requirements.txt           # dashboard saja (dipakai Streamlit Cloud)
└── requirements-pipeline.txt  # pipeline (Spark, scikit-learn)
```

## 🧠 Metode singkat

| Tahap | Isi |
|---|---|
| Preprocessing (Spark) | dedup per ID kejadian (episode terakhir, alert tertinggi), parsing tanggal → tahun/bulan, koordinat dari `geometry` (lon, lat), alert → angka (Green=1, Orange=2, Red=3), buang baris tanpa koordinat/tanggal, lat/lon → koordinat 3D (x, y, z) |
| Hive | `dw_event` (fakta) + `dw_agg_monthly`, `dw_agg_type_year`, `dw_agg_alert`, `dw_agg_country` |
| MapReduce | jumlah kejadian per jenis per bulan dengan Hadoop Streaming; waktu & hasil dibandingkan dengan Spark |
| Clustering | **HDBSCAN** per jenis bencana, jarak **haversine** pada (lat, lon) radian, `min_cluster_size` 20 (disesuaikan untuk jenis yang jarang), noise = −1. Dijalankan di job Spark via `toPandas()` karena MLlib tidak punya HDBSCAN; `cluster_id` ditulis balik ke Hive (`dw_event_clustered`) |
| Klasifikasi alert | RandomForestClassifier (MLlib) dengan bobot kelas |
| Forecast | GBTRegressor (MLlib), fitur lag 1/2/3/6/12, rata-rata bergerak, musim, tren; prediksi rekursif; backtest 12 bulan vs baseline naive musiman; rentang = ±1,96 × RMSE backtest |
| Deteksi peningkatan | bulan dengan jumlah ≥ rata-rata 12 bulan sebelumnya + 2 SD |

> Catatan: clustering tidak dipakai sebagai input forecast. Keduanya analisis terpisah.

## 📊 Dashboard (5 tab)

1. **Ringkasan & Tren**: total kejadian, grafik per bulan/tahun, penanda periode meningkat
2. **Peta & Zona**: peta dunia titik kejadian berwarna per zona HDBSCAN + profil zona
3. **Alert & Negara**: komposisi Hijau/Oranye/Merah, peringkat negara, evaluasi model klasifikasi
4. **Forecast**: garis histori + prediksi dengan rentang kesalahan, tabel prediksi, akurasi backtest
5. **Pipeline**: diagram arsitektur, Spark vs MapReduce, info run
