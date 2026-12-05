#!/usr/bin/env python3
"""MapReduce (Hadoop Streaming) - mapper.
Input  : baris TSV  event_type<TAB>year_month<TAB>event_id   (keluaran Spark ETL)
Output : event_type|year_month<TAB>1
"""
import sys

for line in sys.stdin:
    parts = line.rstrip("\n").split("\t")
    if len(parts) >= 2 and parts[0]:
        print(f"{parts[0]}|{parts[1]}\t1")
