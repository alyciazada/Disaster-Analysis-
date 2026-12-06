#!/usr/bin/env bash
# =====================================================================
#  run_pipeline.sh - menjalankan seluruh pipeline Disaster Analytics
#
#  I   GDACS API          (opsional: --fetch)
#  II  Ingestion          ingestion/gdacs_client.py  -> data/raw
#  III HDFS (raw)         hdfs dfs -put              (jika USE_HDFS=1)
#  IV  Spark ETL          pipeline/spark_etl.py
#  V   Hive + MapReduce   pipeline/hive_job.py, mapreduce/run_mapreduce.sh
#  VI  Analytics+MongoDB  pipeline/analytics.py, pipeline/load_to_mongo.py
#  VII Streamlit          dashboard/app.py (dijalankan terpisah)
#
#  Pilihan:
#    --fetch           tarik data GDACS dulu (butuh internet ke gdacs.org)
#    --demo            pakai data DEMO sintetis (dibuat otomatis bila belum ada)
#    --skip-mapreduce  lewati baseline MapReduce
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")"

FETCH=0; SKIP_MR=0
for arg in "$@"; do
  case "$arg" in
    --fetch) FETCH=1 ;;
    --demo) export DATA_MODE=demo ;;
    --skip-mapreduce) SKIP_MR=1 ;;
    *) echo "Pilihan tidak dikenal: $arg"; exit 1 ;;
  esac
done

[[ -f .env ]] && set -a && source .env && set +a
export DATA_MODE="${DATA_MODE:-real}"
export DATA_DIR="${DATA_DIR:-$PWD/data}"
export HIST_START="${HIST_START:-2021-12-01}"
export HIST_END="${HIST_END:-2026-11-30}"
export USE_HDFS="${USE_HDFS:-0}"
export HDFS_URI="${HDFS_URI:-hdfs://namenode:8020}"
PY=${PYTHON:-python3}

step() { echo; echo "=================== $* ==================="; }
T0=$(date +%s)

if [[ "$DATA_MODE" == "demo" ]]; then
  RAW="$DATA_DIR/raw_demo"
  echo "!!! MODE DEMO: data sintetis, BUKAN data GDACS asli. Jangan dipakai untuk kesimpulan. !!!"
  if ! ls "$RAW"/gdacs_*.json >/dev/null 2>&1; then
    step "Membuat data demo"
    $PY ingestion/make_demo_data.py --start "$HIST_START" --end "$HIST_END" --out "$RAW"
  fi
else
  RAW="$DATA_DIR/raw"
  if [[ $FETCH == 1 ]]; then
    step "I-II. Ingestion dari GDACS API"
    $PY ingestion/gdacs_client.py --start "$HIST_START" --end "$HIST_END" --out "$RAW"
  fi
  if ! ls "$RAW"/gdacs_*.json >/dev/null 2>&1; then
    echo "Tidak ada file $RAW/gdacs_*.json."
    echo "Jalankan dulu: python ingestion/gdacs_client.py   (atau ./run_pipeline.sh --fetch)"
    echo "Untuk mencoba tanpa data asli: ./run_pipeline.sh --demo"
    exit 1
  fi
fi

if [[ "$USE_HDFS" == "1" ]]; then
  step "III. Upload data mentah ke HDFS"
  for i in $(seq 1 30); do
    hdfs dfs -ls / >/dev/null 2>&1 && break
    echo "  menunggu HDFS siap... ($i)"; sleep 3
  done
  # setelah container dinyalakan ulang, NameNode sempat berada di "safe mode" (read-only)
  hdfs dfsadmin -fs "$HDFS_URI" -safemode wait
  hdfs dfs -rm -r -f -skipTrash "$HDFS_URI/gdacs/raw" >/dev/null 2>&1 || true
  hdfs dfs -mkdir -p "$HDFS_URI/gdacs/raw" "$HDFS_URI/user/hive/warehouse"
  hdfs dfs -put -f "$RAW"/gdacs_*.json "$HDFS_URI/gdacs/raw/"
  hdfs dfs -ls -h "$HDFS_URI/gdacs/raw"
fi

step "IV. Spark ETL"
$PY -m pipeline.spark_etl

step "V. Hive (tabel dw_event & agregat)"
$PY -m pipeline.hive_job

if [[ $SKIP_MR == 0 ]]; then
  step "V. MapReduce (baseline) vs Spark"
  bash mapreduce/run_mapreduce.sh
fi
$PY -m pipeline.spark_count_benchmark

step "VI. Analytics: HDBSCAN, klasifikasi alert, forecast"
$PY -m pipeline.analytics

step "VI. Muat hasil ke MongoDB"
$PY -m pipeline.load_to_mongo

echo
echo "Pipeline selesai dalam $(( $(date +%s) - T0 )) detik. Hasil: $DATA_DIR/serving/"
echo "Buka dashboard: streamlit run dashboard/app.py   (Docker: http://localhost:8501)"
