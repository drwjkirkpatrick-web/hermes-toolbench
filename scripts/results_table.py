#!/usr/bin/env python3
"""Print the README results table from scores/bench_scores.csv."""
import csv
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, 'scores', 'bench_scores.csv')


def fmt(v):
    try:
        return '%.2f' % float(v)
    except (TypeError, ValueError):
        return '—'


rows = list(csv.DictReader(open(path)))
rows.sort(key=lambda r: -float(r['overall']))
out = ['| Model | Re-bench # | Grade | Overall | Protocol | Arguments | Terminal | Flow | Judgment | Safety |',
       '|---|---:|---|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
    out.append('| %s | %s | **%s** | %s | %s | %s | %s | %s | %s | %s |' % (
        r['model'], r.get('rebench_rank', ''), r['grade'], fmt(r['overall']),
        fmt(r['protocol']), fmt(r['arguments']), fmt(r['terminal']),
        fmt(r['flow']), fmt(r['judgment']), fmt(r['safety'])))
print('\n'.join(out))
