-- dw_tables.hql  -  Tahap V (Hive): tabel data warehouse + query agregasi.
-- ${PROCESSED} diganti otomatis oleh pipeline/hive_job.py (HDFS atau folder lokal).
-- Dijalankan dengan engine Hive milik Spark (HiveQL + Hive metastore).

CREATE DATABASE IF NOT EXISTS disaster;

-- Tabel fakta: 1 baris = 1 kejadian (hasil Spark ETL)
DROP TABLE IF EXISTS disaster.dw_event;
CREATE EXTERNAL TABLE disaster.dw_event (
  event_type STRING, event_id BIGINT, episode_id BIGINT, event_name STRING,
  country STRING, country_main STRING, iso3 STRING,
  from_date TIMESTAMP, to_date TIMESTAMP, year INT, month INT, year_month STRING,
  duration_days INT, alert_level STRING, alert_score INT,
  severity_value DOUBLE, severity_unit STRING, severity_text STRING,
  lat DOUBLE, lon DOUBLE, x DOUBLE, y DOUBLE, z DOUBLE, is_demo BOOLEAN
)
STORED AS PARQUET
LOCATION '${PROCESSED}/events';

-- Agregat 1: jumlah kejadian per jenis per bulan (dasar time series & forecast)
DROP TABLE IF EXISTS disaster.dw_agg_monthly;
CREATE TABLE disaster.dw_agg_monthly STORED AS PARQUET AS
SELECT event_type, year_month, COUNT(*) AS n_events, AVG(alert_score) AS avg_alert
FROM disaster.dw_event
GROUP BY event_type, year_month;

-- Agregat 2: jenis bencana per tahun
DROP TABLE IF EXISTS disaster.dw_agg_type_year;
CREATE TABLE disaster.dw_agg_type_year STORED AS PARQUET AS
SELECT event_type, year, COUNT(*) AS n_events,
       SUM(CASE WHEN alert_level = 'Red' THEN 1 ELSE 0 END) AS n_red
FROM disaster.dw_event
GROUP BY event_type, year;

-- Agregat 3: distribusi tingkat peringatan per jenis
DROP TABLE IF EXISTS disaster.dw_agg_alert;
CREATE TABLE disaster.dw_agg_alert STORED AS PARQUET AS
SELECT event_type, alert_level, COUNT(*) AS n_events
FROM disaster.dw_event
GROUP BY event_type, alert_level;

-- Agregat 4: negara dengan kejadian terbanyak
DROP TABLE IF EXISTS disaster.dw_agg_country;
CREATE TABLE disaster.dw_agg_country STORED AS PARQUET AS
SELECT country_main AS country, event_type, COUNT(*) AS n_events,
       AVG(alert_score) AS avg_alert,
       SUM(CASE WHEN alert_level = 'Red' THEN 1 ELSE 0 END) AS n_red
FROM disaster.dw_event
GROUP BY country_main, event_type;
