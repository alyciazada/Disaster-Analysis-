#!/usr/bin/env bash
# run_mapreduce.sh - Tahap V (MapReduce): baseline pembanding terhadap Spark.
# Menghitung jumlah kejadian per jenis bencana per bulan dengan Hadoop Streaming,
# mencatat waktunya ke data/serving/benchmark_mapreduce.json.
#
#  - USE_HDFS=1 dan perintah `mapred` tersedia  -> Hadoop Streaming sungguhan (baca/tulis HDFS)
#  - selain itu                                  -> simulasi streaming lokal: cat | mapper | sort | reducer
set -euo pipefail
cd "$(dirname "$0")/.."

DATA_DIR="${DATA_DIR:-data}"
SERVING="$DATA_DIR/serving"
HDFS_URI="${HDFS_URI:-hdfs://namenode:8020}"
mkdir -p "$SERVING"
OUT_LOCAL="$SERVING/mapreduce_counts.tsv"

start=$(date +%s.%N)
if [[ "${USE_HDFS:-0}" == "1" ]] && command -v mapred >/dev/null 2>&1; then
  MODE="hadoop-streaming"
  STREAMING_JAR=$(ls "$HADOOP_HOME"/share/hadoop/tools/lib/hadoop-streaming-*.jar | head -1)
  hdfs dfs -rm -r -f -skipTrash "$HDFS_URI/gdacs/mapreduce_out" >/dev/null 2>&1 || true
  hadoop jar "$STREAMING_JAR" \
    -D mapreduce.framework.name=local \
    -D mapreduce.job.reduces=1 \
    -files mapreduce/mapper.py,mapreduce/reducer.py \
    -mapper "python3 mapper.py" -reducer "python3 reducer.py" \
    -input "$HDFS_URI/gdacs/processed/events_tsv" \
    -output "$HDFS_URI/gdacs/mapreduce_out"
  hdfs dfs -cat "$HDFS_URI/gdacs/mapreduce_out/part-*" > "$OUT_LOCAL"
else
  MODE="local-streaming-simulation"
  cat "$DATA_DIR"/processed/events_tsv/part-* \
    | python3 mapreduce/mapper.py | LC_ALL=C sort | python3 mapreduce/reducer.py > "$OUT_LOCAL"
fi
end=$(date +%s.%N)
secs=$(python3 -c "print(round($end - $start, 3))")
rows=$(wc -l < "$OUT_LOCAL" | tr -d ' ')

cat > "$SERVING/benchmark_mapreduce.json" <<EOF
{"engine": "MapReduce", "mode": "$MODE", "seconds": $secs, "rows": $rows}
EOF
echo "[MAPREDUCE] mode=$MODE  waktu=${secs}s  baris hasil=$rows  -> $OUT_LOCAL"
