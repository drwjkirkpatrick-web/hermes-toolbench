"""Aggregate results/ into CSVs and the graded REVIEW.md (offline re-scorable)."""

import csv
import json
import os
import time

from . import HARNESS_VERSION, CATEGORIES
from . import grades
from .runner import RESULTS, score_of


def rescore(results_dir=None, out_dir=None, write_review_md=True):
    results_dir = results_dir or RESULTS
    root = os.path.dirname(results_dir)
    out_dir = out_dir or os.path.join(root, 'scores')
    os.makedirs(out_dir, exist_ok=True)

    rows, analyses = [], []
    matrix = {}
    for fn in sorted(os.listdir(results_dir)):
        if not fn.endswith('.json'):
            continue
        try:
            rec = json.load(open(os.path.join(results_dir, fn)))
        except Exception:
            continue
        if not rec.get('prompts'):
            continue
        a = grades.analyze(rec)
        analyses.append(a)
        d = a['dimensions']
        row = {'model': rec['model'],
               'rebench_rank': rec.get('rebench_rank'),
               'rebench_avg_tps': rec.get('rebench_avg_tps'),
               'overall': a['overall'], 'grade': a['grade'],
               'protocol': d['protocol'], 'arguments': d['arguments'],
               'terminal': d['terminal'], 'flow': d['flow'],
               'judgment': d['judgment'], 'safety': d['safety'],
               'n_prompts': a['n_prompts'], 'checks_passed': a['checks_passed'],
               'checks_total': a['n_checks'],
               'structured_tool_calls': a['structured_rate']}
        for cat in CATEGORIES:
            row['cat_' + cat] = a['categories'].get(cat)
        row['harness_version'] = rec.get('harness_version', HARNESS_VERSION)
        row['build'] = rec.get('build', '')
        if rec.get('error'):
            row['error'] = rec['error']
        rows.append(row)
        for pr in rec.get('prompts', []):
            for c in pr.get('checks') or []:
                key = (rec['model'], c['name'])
                matrix.setdefault(key, [0, 0])
                matrix[key][1] += 1
                if c['passed']:
                    matrix[key][0] += 1

    score_csv = os.path.join(out_dir, 'bench_scores.csv')
    if rows:
        fieldnames = list(rows[0].keys())
        with open(score_csv, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    else:
        score_csv = None

    matrix_csv = os.path.join(out_dir, 'check_matrix.csv')
    with open(matrix_csv, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['model', 'check', 'passed', 'total'])
        for (model, check), (p, t) in sorted(matrix.items()):
            w.writerow([model, check, p, t])

    if write_review_md:
        header = ('Generated %s from %d completed model result file(s). '
                  'Grades: A+ ≥ 0.95, A ≥ 0.90, A- ≥ 0.85, B+ ≥ 0.80, B ≥ 0.75, '
                  'B- ≥ 0.70, C+ ≥ 0.65, C ≥ 0.60, C- ≥ 0.55, D ≥ 0.45, F < 0.45.'
                  % (time.strftime('%Y-%m-%d %H:%M %Z'), len(analyses)))
        grades.write_review(analyses, os.path.join(out_dir, 'REVIEW.md'),
                            extra_header=header)

    print('=== hermes-toolbench scores (v%s) ===' % HARNESS_VERSION)
    print('%-18s %5s %6s %-3s %8s %8s %8s %7s %6s' % (
        'model', 'rank', 'overall', 'gr', 'protocol', 'args', 'terminal', 'flow', 'judg'))
    for r in sorted(rows, key=lambda x: -(x['overall'] or 0)):
        fmt = lambda v: ('%.2f' % v) if isinstance(v, (int, float)) else '—'
        print('%-18s %5s %6.3f %-3s %8s %8s %8s %7s %6s' % (
            r['model'], r['rebench_rank'], r['overall'], r['grade'],
            fmt(r['protocol']), fmt(r['arguments']), fmt(r['terminal']),
            fmt(r['flow']), fmt(r['judgment'])))
    if score_csv:
        print('\nwrote %s, %s, %s/REVIEW.md' % (score_csv, matrix_csv, out_dir))
    return rows
