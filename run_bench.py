#!/usr/bin/env python3
"""hermes-toolbench CLI.

  python3 run_bench.py --list
  python3 run_bench.py --dump-tools
  python3 run_bench.py --models llama3.2-1b,gemma3-1b
  python3 run_bench.py --all
  python3 run_bench.py --only sel_read_file_limit,term_pytest --models lfm3-1.7b-qad
  python3 run_bench.py --rescore
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from toolbench import DEFAULT_PORT, CATEGORIES
from toolbench.prompts import PROMPTS
from toolbench.runner import run_model
from toolbench.schemas import HERMES_TOOLS
from toolbench.scoring import rescore


def load_models():
    return json.load(open(os.path.join(ROOT, 'models.json')))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--dump-tools', action='store_true')
    ap.add_argument('--models', help='comma-separated model names')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--only', help='comma-separated prompt ids')
    ap.add_argument('--smoke', action='store_true', help='first prompt in each category')
    ap.add_argument('--rescore', action='store_true')
    ap.add_argument('--port', type=int, default=DEFAULT_PORT)
    args = ap.parse_args()

    if args.dump_tools:
        print(json.dumps(HERMES_TOOLS, indent=2))
        return
    models = load_models()
    if args.list:
        print('Models (top 10 of jetson-zoo-rebench-202611):')
        for m in models:
            print('  %2d. %-18s %6.2f t/s  ctx=%-5s kv=%-4s %s'
                  % (m['rank'], m['name'], m['rebench_avg_tps'], m['ctx'],
                     m['kv'], m['file']))
        print('\nPrompt cases (%d):' % len(PROMPTS))
        for p in PROMPTS:
            print('  %-24s %-10s maps_to=%s' % (p['id'], p['category'],
                                                 ','.join(p.get('maps_to', []))))
        return
    if args.rescore:
        rescore()
        return

    if args.all:
        selected = models
    elif args.models:
        names = [x.strip() for x in args.models.split(',') if x.strip()]
        by_name = {m['name']: m for m in models}
        missing = [n for n in names if n not in by_name]
        if missing:
            sys.exit('unknown model(s): %s' % ', '.join(missing))
        selected = [by_name[n] for n in names]
    else:
        ap.print_help()
        return

    only = None
    if args.smoke:
        seen, only = set(), []
        for p in PROMPTS:
            if p['category'] not in seen:
                seen.add(p['category'])
                only.append(p['id'])
    if args.only:
        only = [x.strip() for x in args.only.split(',') if x.strip()]
    if only:
        unknown = [x for x in only if x not in {p['id'] for p in PROMPTS}]
        if unknown:
            sys.exit('unknown prompt id(s): %s' % ', '.join(unknown))

    for entry in selected:
        print('\n=== %s (rank %s) ===' % (entry['name'], entry['rank']), flush=True)
        rec = run_model(entry, args.port, only_ids=set(only) if only else None)
        if rec.get('error'):
            print('[%s] error: %s' % (entry['name'], rec['error']))
    rescore()


if __name__ == '__main__':
    main()
