#!/usr/bin/env python3
"""Build models.json: the top 10 of the Nov 2026 Jetson Zoo re-bench.

Ranking = mean new-build tokens/sec across the three re-bench prompts in
~/projects/jetson-zoo-rebench-202611/data/comparison.csv. Settings come from
that project's data/manifest.json (ctx, kv, jinja flag).
"""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REBENCH = os.path.expanduser('~/projects/jetson-zoo-rebench-202611')


def main():
    rows = list(csv.DictReader(open(os.path.join(REBENCH, 'data', 'comparison.csv'))))
    by_model = {}
    for r in rows:
        if r.get('new_tps'):
            by_model.setdefault(r['model'], {})[r['prompt_id']] = float(r['new_tps'])
    avg = sorted(((sum(v.values()) / len(v), k)
                  for k, v in by_model.items() if len(v) == 3), reverse=True)
    manifest = {m['alias']: m for m in
                json.load(open(os.path.join(REBENCH, 'data', 'manifest.json')))}
    entries = []
    for rank, (tps, name) in enumerate(avg[:10], 1):
        m = manifest[name]
        entry = {
            'name': name,
            'rank': rank,
            'rebench_avg_tps': round(tps, 2),
            'file': m['file'],
            'ctx': m['ctx'],
            'kv': m['kv'],
            'jinja': m.get('jinja', 0),
            'note': 'rebench #%d (%.2f t/s avg, build 2223); source group %s'
                    % (rank, tps, m.get('group', '?')),
            'chat_template_kwargs': ({'enable_thinking': False}
                                     if name == 'deepseek-r1-1.5b' else None),
        }
        if name == 'codegemma-2b':
            # Base code model: no chat tools, rambles to any cap. Bound the
            # probe so it cannot spend 2048 tokens per case.
            entry['max_tokens_toolcall'] = 512
            entry['note'] += '; base code model rambles to the cap, tool budget bounded at 512'
        entries.append(entry)
    out = os.path.join(ROOT, 'models.json')
    with open(out, 'w') as f:
        json.dump(entries, f, indent=2)
    print('wrote', out, 'with', len(entries), 'models')
    for e in entries:
        print(' ', e['rank'], e['name'], e['rebench_avg_tps'], e['ctx'], e['kv'])


if __name__ == '__main__':
    main()
