# Image untuk pipeline (Spark + Hadoop client + MapReduce) dan dashboard Streamlit
FROM apache/hadoop:3.4.1 AS hadoop

FROM eclipse-temurin:17-jre-noble
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-pip procps \
 && rm -rf /var/lib/apt/lists/*

# Hadoop client (perintah hdfs, hadoop, mapred + jar Hadoop Streaming)
COPY --from=hadoop /opt/hadoop /opt/hadoop
ENV HADOOP_HOME=/opt/hadoop \
    HADOOP_CONF_DIR=/app/docker/hadoop-conf \
    PATH=$PATH:/opt/hadoop/bin \
    PYSPARK_PYTHON=python3 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt requirements-pipeline.txt ./
RUN pip3 install --no-cache-dir --break-system-packages -r requirements-pipeline.txt
COPY . .
RUN chmod +x run_pipeline.sh mapreduce/*.sh mapreduce/*.py

EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
