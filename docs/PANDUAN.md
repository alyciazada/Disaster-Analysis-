# 📘 Panduan Langkah demi Langkah — Disaster Analytics

Panduan ini urut dari nol sampai dashboard online. Ikuti bagian yang kamu butuhkan:

| Bagian | Isi |
|---|---|
| [0. Persiapan](#0-persiapan) | software yang perlu di-install |
| [1. Ambil data GDACS](#1-ambil-data-gdacs-di-laptop) | menjalankan `gdacs_client.py` |
| [2. Jalankan dengan Docker Compose](#2-jalankan-dengan-docker-compose-direkomendasikan) | cara utama (HDFS + Spark + Hive + MapReduce + MongoDB) |
| [3. Jalankan lokal tanpa Docker](#3-jalankan-lokal-tanpa-docker-opsional) | alternatif ringan (macOS / Linux / WSL) |
| [4. Mode demo](#4-mode-demo-tanpa-data-asli) | mencoba tanpa data asli |
| [5. Buat & push repo GitHub](#5-buat-repo-github-dan-push) | upload kode ke GitHub |
| [6. Deploy ke Streamlit Cloud](#6-deploy-dashboard-ke-streamlit-community-cloud) | dashboard online gratis |
| [7. Penjelasan tiap tahap](#7-penjelasan-tiap-tahap-pipeline) | untuk laporan / presentasi |
| [8. Troubleshooting](#8-troubleshooting) | kalau ada error |

---

## 0. Persiapan

Install:

1. **Git**: https://git-scm.com/downloads
2. **Python 3.11 atau 3.12**: https://www.python.org/downloads/ (Windows: centang *Add Python to PATH*)
3. **Docker Desktop**: https://www.docker.com/products/docker-desktop/
   - Windows: aktifkan WSL 2 saat instalasi.
   - Buka Docker Desktop → Settings → Resources → beri **RAM minimal 6 GB** (disarankan 8 GB).
4. (Opsional, hanya untuk mode lokal tanpa Docker) **Java 17**: https://adoptium.net

Cek di terminal (Windows: PowerShell, macOS/Linux: Terminal):

```bash
git --version
python --version        # macOS/Linux mungkin: python3 --version
docker --version
docker compose version
```

Ekstrak zip repo ini, lalu masuk ke foldernya:

```bash
cd disaster-analytics
```

> Semua perintah di panduan ini dijalankan dari dalam folder `disaster-analytics`.

---

## 1. Ambil data GDACS di laptop

Script `ingestion/gdacs_client.py` hanya butuh Python bawaan (tanpa install library).
Ia menarik data per jenis bencana dan per bulan untuk **5 tahun terakhir**: 2021-12-01 sampai 2026-11-30 (60 bulan).

```bash
python ingestion/gdacs_client.py
```

- Waktu: kira-kira **7–20 menit** (ada jeda kecil antar-request supaya sopan ke server GDACS).
- Hasil: `data/raw/gdacs_EQ_20211201_20261130.json`, `..._TC_...`, `..._FL_...`, `..._VO_...`,
  `..._DR_...`, `..._WF_...` dan `data/raw/fetch_summary.csv` (jumlah event per bulan, untuk cek cepat).
- Kalau terputus di tengah jalan, jalankan ulang saja. Bisa juga per jenis:
  `python ingestion/gdacs_client.py --types EQ TC`

Cek cepat hasilnya:

```bash
# macOS/Linux
head data/raw/fetch_summary.csv
# Windows PowerShell
Get-Content data/raw/fetch_summary.csv -Head 10
```

---

## 2. Jalankan dengan Docker Compose (direkomendasikan)

Stack yang dijalankan:

| Service | Isi | Alamat |
|---|---|---|
| `namenode`, `datanode` | HDFS (Hadoop 3.4.1) | http://localhost:9870 |
| `mongo` | MongoDB 7 | `localhost:27017` |
| `pipeline` | Spark 4 + Hive metastore + Hadoop Streaming + scikit-learn | dijalankan sekali pakai |
| `dashboard` | Streamlit | http://localhost:8501 |

### 2.1 Build image dan nyalakan layanan

```bash
docker compose up -d --build
```

Build pertama sekitar 5–10 menit (download Hadoop, Spark, dll). Cek statusnya:

```bash
docker compose ps
```

`namenode`, `datanode`, `mongo`, `dashboard` harus berstatus **Up**.

### 2.2 Jalankan pipeline

```bash
docker compose run --rm pipeline
```

Urutan yang terjadi (lihat log di terminal):

1. **III** upload `data/raw/*.json` ke HDFS `/gdacs/raw`
2. **IV** Spark ETL → `hdfs:///gdacs/processed/events` (Parquet) + `events_tsv`
3. **V** Hive: membuat `disaster.dw_event` dan tabel agregat `dw_agg_*`
4. **V** MapReduce (Hadoop Streaming) vs Spark → `data/serving/benchmark.json`
5. **VI** HDBSCAN, klasifikasi alert, forecast → `data/serving/*.parquet`
6. **VI** semua hasil dimuat ke MongoDB (database `disaster_analytics`)

Dengan data asli butuh sekitar 3–10 menit tergantung laptop.

Pilihan tambahan:

```bash
docker compose run --rm pipeline --fetch           # tarik data GDACS dulu dari dalam container
docker compose run --rm pipeline --skip-mapreduce  # lewati MapReduce
docker compose run --rm pipeline --demo            # pakai data demo (lihat bagian 4)
```

### 2.3 Buka dashboard

- Dashboard: **http://localhost:8501**
- HDFS: http://localhost:9870 → menu *Utilities → Browse the file system* → `/gdacs`

Kalau dashboard sudah terbuka sebelum pipeline selesai, tekan **R** (rerun) atau tunggu 10 menit (cache).
Atau restart: `docker compose restart dashboard`.

### 2.4 Cek isi Hive & MongoDB (untuk demo ke dosen)

```bash
# Query Hive (HiveQL) lewat Spark SQL
docker compose run --rm --entrypoint python3 pipeline -c "
from pipeline.spark_session import get_spark
s = get_spark('cek')
s.sql('SHOW TABLES IN disaster').show()
s.sql('SELECT event_type, SUM(n_events) total FROM disaster.dw_agg_monthly GROUP BY event_type').show()
"

# Isi MongoDB
docker compose exec mongo mongosh disaster_analytics --eval "db.getCollectionNames()"
docker compose exec mongo mongosh disaster_analytics --eval "db.forecast.find({kind:'prediksi'}).limit(6)"
```

### 2.5 Mematikan

```bash
docker compose down        # matikan semua container (hasil di data/serving tetap ada)
docker compose down -v     # + hapus volume MongoDB
```

> Data HDFS sengaja tidak disimpan permanen. Setiap `run pipeline`, data mentah di-upload ulang
> dari folder `data/raw`, jadi aman.

---

## 3. Jalankan lokal tanpa Docker (opsional)

Untuk **macOS, Linux, atau WSL** (di Windows biasa lebih mudah pakai Docker).
Mode ini tidak memakai HDFS (file disimpan di folder `data/`), dan MapReduce dijalankan sebagai
simulasi streaming (`cat | mapper | sort | reducer`). Hive tetap jalan (metastore Derby lokal).

```bash
java -version                      # harus 17 atau lebih baru
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-pipeline.txt

./run_pipeline.sh                  # data asli di data/raw
# atau: ./run_pipeline.sh --demo

streamlit run dashboard/app.py     # buka http://localhost:8501
```

Kalau ingin hasil juga masuk MongoDB lokal, isi `MONGO_URI=mongodb://localhost:27017` di file `.env`
(salin dari `.env.example`). Kalau kosong, langkah MongoDB dilewati dan dashboard membaca `data/serving/`.

---

## 4. Mode demo (tanpa data asli)

```bash
docker compose run --rm pipeline --demo
# atau lokal: ./run_pipeline.sh --demo
```

- Membuat data **sintetis** di `data/raw_demo/` (bentuknya meniru GeoJSON GDACS, isinya acak).
- Dashboard menampilkan banner oranye **MODE DEMO**.
- ⚠️ Jangan pakai angka mode demo untuk laporan. Setelah data asli siap, jalankan ulang pipeline
  **tanpa** `--demo` supaya `data/serving/` tertimpa hasil asli.

---

## 5. Buat repo GitHub dan push

### 5.1 Buat repo kosong di GitHub

1. Login ke https://github.com → klik **+** (kanan atas) → **New repository**
2. Repository name: `disaster-analytics`
3. Pilih **Public** (Streamlit Cloud gratis paling mudah dengan repo public; private juga bisa)
4. **Jangan** centang *Add a README* / *.gitignore* (repo ini sudah punya)
5. Klik **Create repository**, salin URL-nya, misal `https://github.com/USERNAME/disaster-analytics.git`

### 5.2 Set identitas Git (sekali saja per laptop)

```bash
git config --global user.name "Nama Kamu"
git config --global user.email "email-github-kamu@example.com"
```

### 5.3 Commit dan push

```bash
git init
git add .
git commit -m "Disaster Analytics: pipeline GDACS + dashboard Streamlit"
git branch -M main
git remote add origin https://github.com/USERNAME/disaster-analytics.git
git push -u origin main
```

Saat diminta login, pakai akun GitHub. Kalau diminta *password*, masukkan **Personal Access Token**
(GitHub → Settings → Developer settings → Personal access tokens → *Generate new token (classic)*,
centang `repo`), bukan password akun.

Yang ikut ter-push:
- semua kode, Docker, panduan
- **`data/serving/`** (hasil akhir pipeline, ukurannya kecil) → dipakai dashboard di Streamlit Cloud

Yang **tidak** ikut (diatur `.gitignore`): `data/raw/`, `data/raw_demo/`, `data/processed/`,
metastore Hive, `.env`.

### 5.4 Update berikutnya

```bash
git add .
git commit -m "Update hasil pipeline"
git push
```

---

## 6. Deploy dashboard ke Streamlit Community Cloud

Streamlit Cloud hanya menjalankan **dashboard** (bukan Spark/HDFS). Dashboard membaca hasil
pipeline dari folder `data/serving/` yang sudah kamu push.

1. Pastikan sudah menjalankan pipeline dengan **data asli** dan `data/serving/` sudah di-push (bagian 5).
2. Buka https://share.streamlit.io → **Continue with GitHub** → izinkan akses.
3. Klik **Create app** → **Deploy a public app from GitHub**.
4. Isi:
   - Repository: `USERNAME/disaster-analytics`
   - Branch: `main`
   - Main file path: `dashboard/app.py`
   - App URL: bebas, misal `disaster-analytics-its`
5. Klik **Advanced settings** → Python version **3.12** → Save.
6. Klik **Deploy**. Tunggu 2–5 menit. Streamlit Cloud otomatis memakai `requirements.txt`
   (ringan: streamlit, pandas, plotly, pyarrow, pymongo) dan tema dari `.streamlit/config.toml`.

Setiap kali kamu `git push` hasil baru, app otomatis ter-update.

**Opsional: pakai MongoDB Atlas** (kalau ingin dashboard online membaca dari MongoDB):
1. Buat cluster gratis di https://www.mongodb.com/atlas, buat user database, di *Network Access*
   tambahkan `0.0.0.0/0`.
2. Muat hasil pipeline ke Atlas dari laptop:
   ```bash
   docker compose run --rm -e MONGO_URI="mongodb+srv://USER:PASS@cluster0.xxxxx.mongodb.net" \
     --entrypoint python3 pipeline -m pipeline.load_to_mongo
   ```
3. Di Streamlit Cloud → app → **Settings → Secrets**, isi:
   ```toml
   MONGO_URI = "mongodb+srv://USER:PASS@cluster0.xxxxx.mongodb.net"
   ```
   Jangan pernah menaruh password di kode atau commit `.streamlit/secrets.toml`.

---

## 7. Penjelasan tiap tahap pipeline

| No | Tahap (sesuai PPT) | File | Keluaran |
|---|---|---|---|
| I | GDACS API | `https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH` | GeoJSON |
| II | Ingestion | `ingestion/gdacs_client.py` | `data/raw/gdacs_<JENIS>_*.json` |
| III | HDFS (raw) | `run_pipeline.sh` (`hdfs dfs -put`) | `/gdacs/raw` |
| IV | Spark ETL | `pipeline/spark_etl.py` | `/gdacs/processed/events` (1 baris = 1 kejadian) |
| V | Hive | `hive/dw_tables.hql`, `pipeline/hive_job.py` | `disaster.dw_event`, `dw_agg_*` |
| V | MapReduce | `mapreduce/mapper.py`, `reducer.py`, `run_mapreduce.sh` | perbandingan waktu & hasil vs Spark |
| VI | Analytics | `pipeline/analytics.py` (+ `clustering.py`, `alert_classifier.py`, `forecast.py`) | `data/serving/*.parquet` |
| VI | MongoDB | `pipeline/load_to_mongo.py` | database `disaster_analytics` |
| VII | Streamlit | `dashboard/app.py` | dashboard 5 tab |

### Kenapa HDBSCAN, bukan K-Means++?

Di PPT tertulis keterbatasan K-Means: *"zona diasumsikan membulat dan semua kejadian wajib masuk zona"*.
HDBSCAN mengatasi keduanya:
- jumlah zona tidak perlu ditentukan (tidak perlu elbow);
- zona boleh berbentuk memanjang (misal sabuk Cincin Api Pasifik);
- titik terpencil diberi label **−1 (noise)**, tidak dipaksa masuk zona.

Pengaturan: jarak **haversine** pada (lat, lon) dalam radian, `min_cluster_size = 20`
(untuk jenis yang jarang seperti Gunung Api diturunkan otomatis, minimal 5). Kualitas zona dilaporkan
dengan silhouette score (tanpa noise). Karena Spark MLlib tidak punya HDBSCAN, data tiap jenis diambil
ke driver dengan `toPandas()` lalu di-cluster dengan scikit-learn; `cluster_id` ditulis kembali ke
Spark/Hive (`disaster.dw_event_clustered`). Jika titik sangat banyak (> 15.000), HDBSCAN di-fit pada
sampel dan sisanya diberi label tetangga terdekat.

### Forecast

- Target: jumlah event per bulan per jenis, Desember 2026 – Mei 2027.
- Model: `GBTRegressor` (Spark MLlib), satu model untuk semua jenis (jenis jadi fitur one-hot).
- Fitur: lag 1, 2, 3, 6, 12 bulan; rata-rata 3 & 12 bulan; musim (sin/cos bulan); tren.
- Evaluasi: backtest 12 bulan terakhir (Des 2025 – Nov 2026), dibandingkan baseline
  *naive musiman* (nilai bulan yang sama tahun lalu). Metrik MAE & RMSE ada di tab Forecast.
- Rentang kesalahan: prediksi ± 1,96 × RMSE backtest (dipotong di 0).
- Catatan histori 5 tahun (60 bulan): karena fitur memakai lag 12 bulan, 12 bulan pertama hanya
  dipakai sebagai lag. Model final belajar dari 48 bulan × 6 jenis; model backtest dari 36 bulan × 6 jenis.
  Rentang tahun bisa diubah lewat `HIST_START` di `.env` (dan `--start` saat menarik data).

---

## 8. Troubleshooting

| Masalah | Solusi |
|---|---|
| `port is already allocated` (8501/9870/27017) | tutup aplikasi lain yang memakai port itu, atau ubah port kiri di `docker-compose.yml`, misal `"8502:8501"` |
| Pipeline mati / `OutOfMemoryError` | naikkan RAM Docker Desktop; atau `SPARK_DRIVER_MEMORY=2g docker compose run --rm pipeline` |
| `Tidak ada file data/raw/gdacs_*.json` | jalankan dulu `python ingestion/gdacs_client.py` (bagian 1) |
| `Name node is in safe mode` | tunggu 30 detik lalu jalankan ulang; `run_pipeline.sh` sudah menunggu otomatis (`hdfs dfsadmin -safemode wait`) |
| `menunggu HDFS siap...` terus | `docker compose logs namenode`; coba `docker compose restart namenode datanode` |
| `run_pipeline.sh: $'\r': command not found` (Windows) | file berubah ke format CRLF. Jalankan `git config --global core.autocrlf input`, lalu clone/ekstrak ulang |
| Log Spark menampilkan `FileNotFoundException ... gdacs_*.json` di awal ETL | normal (Spark mengecek folder metadata), selama baris `[ETL] baris mentah ...` muncul |
| Dashboard: "Belum ada hasil pipeline" | pipeline belum dijalankan atau gagal; cek `data/serving/` berisi file `.parquet` |
| Streamlit Cloud error `ModuleNotFoundError` | pastikan `requirements.txt` ada di root repo dan Main file path `dashboard/app.py` |
| Dashboard online masih MODE DEMO | jalankan pipeline dengan data asli, lalu `git add data/serving && git commit && git push` |
