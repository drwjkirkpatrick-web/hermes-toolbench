#!/usr/bin/env python3
"""Rebuild metrics.jsonl from results/*.json (one ledger row per final case).

Run after resuming from a crashed/partial sweep so the ledger has no
duplicate or stale-budget rows from aborted attempts.
"""
import glob
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for path in sorted(glob.glob(os.path.join(ROOT, 'results', '*.json'))):
    rec = json.load(open(path))
    for pr in rec.get('prompts', []):
        if not pr.get('checks'):
            continue
        rows.append({
            'ts': time.strftime('%Y-%m-%dT%H:%M:%S'),
            'harness': 'hermes-toolbench',
            'harness_version': pr.get('harness_version') or rec.get('harness_version'),
            'build': pr.get('build') or rec.get('build'),
            'model': rec['model'],
            'prompt_id': pr['id'],
            'category': pr.get('category'),
            'score': pr.get('score'),
            'ctx': rec.get('ctx'),
            'kv': rec.get('kv'),
            'checks_passed': sum(1 for c in pr['checks'] if c['passed']),
            'checks_total': len(pr['checks']),
            'tokens': pr.get('tokens'),
            'wall_s': pr.get('wall_s'),
            'tps': pr.get('tps'),
            'finish': pr.get('finish'),
            'reasoning_chars': pr.get('reasoning_chars', 0),
            'error': pr.get('error'),
        })
with open(os.path.join(ROOT, 'metrics.jsonl'), 'w') as f:
    for r in rows:
        f.write(json.dumps(r) + '\n')
print('wrote %d metric rows' % len(rows))
