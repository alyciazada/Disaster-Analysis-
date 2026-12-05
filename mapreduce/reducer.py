#!/usr/bin/env python3
"""MapReduce (Hadoop Streaming) - reducer.
Input  : key<TAB>1, sudah terurut per key (shuffle & sort oleh Hadoop / `sort`)
Output : event_type<TAB>year_month<TAB>jumlah
"""
import sys

current, total = None, 0
for line in sys.stdin:
    key, _, val = line.rstrip("\n").partition("\t")
    if key != current:
        if current is not None:
            print("\t".join(current.split("|")) + f"\t{total}")
        current, total = key, 0
    total += int(val or 0)
if current is not None:
    print("\t".join(current.split("|")) + f"\t{total}")
