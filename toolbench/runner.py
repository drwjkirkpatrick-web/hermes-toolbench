"""Suite driver: one model at a time, one llama-server per model.

Results save to results/<model>.json after EVERY prompt (crash-safe resume),
and every prompt appends one record to metrics.jsonl. Every record carries
harness_version + llama.cpp build so eras are never silently cross-compared.
"""

import json
import os
import time

from . import (HARNESS_NAME, HARNESS_VERSION, MAX_TOKENS, SAMPLING_TOOL)
from . import checks as chk
from . import server as srv
from .client import Client, content_of, finish_of, reasoning_of, usage_of
from .parse import collect_calls
from .prompts import PROMPTS
from .schemas import HERMES_TOOLS

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(_ROOT, 'results')
METRICS = os.path.join(_ROOT, 'metrics.jsonl')
os.makedirs(RESULTS, exist_ok=True)

REQ_TIMEOUT = 600


def score_of(checks):
    total = sum(c.get('weight', 1.0) for c in checks)
    if not total:
        return 0.0
    return round(sum(c['weight'] for c in checks if c['passed']) / total, 4)


def prompt_ctx_need(prompt):
    chars = sum(len(m.get('content') or '') for m in prompt['messages'])
    chars += len(json.dumps(HERMES_TOOLS))
    return chars // 4 + MAX_TOKENS['toolcall'] + MAX_TOKENS['followup'] + 256


def _payload_base(entry, messages, mt):
    payload = {'model': entry['name'], 'messages': messages,
               'max_tokens': mt, 'stream': False}
    payload.update(SAMPLING_TOOL)
    if entry.get('chat_template_kwargs'):
        payload['chat_template_kwargs'] = entry['chat_template_kwargs']
    return payload


def run_prompt(client, entry, prompt):
    messages = [dict(m) for m in prompt['messages']]
    max_tok = entry.get('max_tokens_toolcall', MAX_TOKENS['toolcall'])

    def chat_stage(msgs, mt):
        payload = _payload_base(entry, msgs, mt)
        payload['tools'] = HERMES_TOOLS
        payload['tool_choice'] = 'auto'
        return client.chat(payload, timeout=REQ_TIMEOUT)

    t0 = time.time()
    resp = chat_stage(messages, max_tok)
    content = content_of(resp)
    followup_content = None
    followup_error = None
    stage2 = None
    resp_f = None
    resp_s = None
    calls, call_path = collect_calls(resp)

    if prompt.get('mock') and calls:
        msgs_f = [dict(m) for m in messages]
        if call_path == 'structured':
            asst = resp['choices'][0]['message']
            msgs_f.append({'role': 'assistant', 'content': asst.get('content') or '',
                           'tool_calls': asst.get('tool_calls')})
            tc_id = (asst.get('tool_calls') or [{}])[0].get('id') or 'call_probe'
            msgs_f.append({'role': 'tool', 'tool_call_id': tc_id,
                           'content': prompt['mock']})
        else:
            msgs_f.append({'role': 'assistant', 'content': content})
            msgs_f.append({'role': 'user',
                           'content': 'The tool returned:\n%s\n\nNow answer my original question.' % prompt['mock']})
        try:
            resp_f = chat_stage(msgs_f, MAX_TOKENS['followup'])
            followup_content = content_of(resp_f)
        except Exception as e:
            followup_error = str(e)[:200]
        if followup_content is not None and prompt.get('second_user'):
            msgs_s = msgs_f + [{'role': 'assistant', 'content': followup_content or ''},
                               {'role': 'user', 'content': prompt['second_user']}]
            try:
                resp_s = chat_stage(msgs_s, max_tok)
            except Exception as e:
                followup_error = str(e)[:200]

    if resp_s is not None:
        stage2 = resp_s
    elif prompt.get('expected2') and not prompt.get('second_user') and resp_f is not None:
        stage2 = resp_f

    wall = time.time() - t0
    checks, path = chk.check_toolcall(prompt, resp, resp2=stage2,
                                     followup_content=followup_content)
    usage = usage_of(resp)
    emitted = []
    for c in calls:
        emitted.append({'name': c['name'], 'arguments': c.get('arguments')})
    return {
        'content': content,
        'followup_content': followup_content,
        'stage2_content': content_of(stage2) if stage2 else None,
        'followup_error': followup_error,
        'call_path': path,
        'emitted_calls': emitted,
        'checks': checks,
        'finish': finish_of(resp),
        'reasoning_chars': reasoning_of(resp),
        'tokens': usage['completion_tokens'],
        'wall_s': round(wall, 1),
        'tps': round(usage['completion_tokens'] / wall, 2) if usage['completion_tokens'] and wall > 0 else None,
    }


def _append_metrics(rec, pr):
    m = {'ts': time.strftime('%Y-%m-%dT%H:%M:%S'),
         'harness': HARNESS_NAME, 'harness_version': HARNESS_VERSION,
         'build': rec.get('build'), 'model': rec['model'],
         'prompt_id': pr['id'], 'category': pr['category'],
         'score': pr.get('score'), 'ctx': rec.get('ctx'), 'kv': rec.get('kv'),
         'checks_passed': sum(1 for c in pr.get('checks', []) if c['passed']),
         'checks_total': len(pr.get('checks', [])),
         'tokens': pr.get('tokens'), 'wall_s': pr.get('wall_s'),
         'tps': pr.get('tps'), 'finish': pr.get('finish'),
         'reasoning_chars': pr.get('reasoning_chars', 0),
         'error': pr.get('error')}
    with open(METRICS, 'a') as f:
        f.write(json.dumps(m) + '\n')


def run_model(entry, port, only_ids=None):
    build = srv.build_tag()
    out_path = os.path.join(RESULTS, entry['name'] + '.json')
    rec = None
    if os.path.exists(out_path):
        try:
            rec = json.load(open(out_path))
        except Exception:
            rec = None
    if rec is None:
        rec = {'model': entry['name'], 'file': entry['file'],
               'ctx': entry.get('ctx'), 'kv': entry.get('kv'),
               'rebench_rank': entry.get('rank'),
               'rebench_avg_tps': entry.get('rebench_avg_tps'),
               'build': build, 'harness_version': HARNESS_VERSION,
               'sampling': SAMPLING_TOOL,
               'chat_template_kwargs': entry.get('chat_template_kwargs'),
               'started': time.strftime('%Y-%m-%d %H:%M:%S'),
               'prompts': []}
    rec['build'] = build
    done = {p['id'] for p in rec['prompts'] if p.get('checks')}
    todo = [p for p in PROMPTS
            if (only_ids is None or p['id'] in only_ids) and p['id'] not in done]
    if todo:
        todo_ids = {p['id'] for p in todo}
        rec['prompts'] = [p for p in rec['prompts']
                          if p['id'] not in todo_ids or p.get('checks')]

    def save():
        with open(out_path, 'w') as f:
            json.dump(rec, f, indent=1)

    if not todo:
        print('[%s] all prompts complete (%d)' % (entry['name'], len(done)))
        return rec

    client = Client(port)
    proc, log_path = srv.launch(entry, port)
    try:
        info = srv.wait_ready(client, proc, log_path)
        if not info['ready']:
            rec['error'] = info['error']
            rec['log_tail'] = info.get('log_tail', '')
            save()
            print('[%s] LOAD FAILED: %s' % (entry['name'], info['error']))
            return rec
        rec['alloc_failures'] = info.get('alloc_failures', 0)
        rec['n_ctx_served'] = info.get('n_ctx')
        served = info.get('n_ctx') or entry.get('ctx', 16384)
        worst = max(prompt_ctx_need(p) for p in todo)
        if worst > served:
            rec['ctx_guard'] = ('WARNING worst-case need %d > served ctx %d'
                                % (worst, served))
            print('[%s] CTX GUARD: need %d > ctx %d' % (entry['name'], worst, served))
        # Leave room for the model's answer on tight-context models. A per-model
        # cap in models.json (e.g. the base code model) is honoured.
        budget = max(256, served - (len(json.dumps(HERMES_TOOLS)) // 4) - 700)
        entry = dict(entry)
        base_cap = entry.get('max_tokens_toolcall', MAX_TOKENS['toolcall'])
        entry['max_tokens_toolcall'] = min(base_cap, budget)
        print('[%s] serving (n_ctx=%s, tool max_tokens=%s)'
              % (entry['name'], served, entry['max_tokens_toolcall']), flush=True)
        for idx, p in enumerate(todo):
            t0 = time.time()
            try:
                pr = run_prompt(client, entry, p)
                pr['score'] = score_of(pr['checks'])
            except Exception as e:
                # A llama.cpp tool-parser 500 ("output does not match the
                # expected peg-native format") is a real protocol failure:
                # score every declared expectation as failed and keep the
                # error text, rather than dropping the case from denominators.
                fake = {'choices': [{'message': {'role': 'assistant', 'content': ''}}]}
                try:
                    checks, _ = chk.check_toolcall(p, fake)
                except Exception:
                    checks = []
                checks.append({'name': 'request_error', 'passed': False,
                               'detail': str(e)[:240], 'weight': 1.0})
                pr = {'error': str(e)[:400], 'checks': checks,
                      'score': score_of(checks),
                      'wall_s': round(time.time() - t0, 1)}
            pr['id'] = p['id']
            pr['category'] = p['category']
            pr['harness_version'] = HARNESS_VERSION
            pr['build'] = build
            rec['prompts'].append(pr)
            save()
            _append_metrics(rec, pr)
            npass = sum(1 for c in pr.get('checks', []) if c['passed'])
            print('DONE %-18s %-22s score=%.3f checks=%d/%d fin=%s tps=%s (%.0fs)' % (
                entry['name'], p['id'], pr.get('score', 0), npass,
                len(pr.get('checks', [])), pr.get('finish', '?'),
                pr.get('tps', '?'), pr.get('wall_s', 0)), flush=True)
            # Self-heal: if a prompt errored (server gone), relaunch once.
            if idx < len(todo) - 1 and pr.get('error') and (
                    proc.poll() is not None or not pr.get('checks')):
                srv.kill_server(proc)
                srv.wait_gpu_release(min_s=10, max_s=60)
                try:
                    proc, log_path = srv.launch(entry, port)
                    info = srv.wait_ready(client, proc, log_path)
                    if not info['ready']:
                        rec['error'] = 'relaunch failed: %s' % info['error']
                        save()
                        break
                    print('[%s] server restarted' % entry['name'], flush=True)
                except Exception as e:
                    rec['error'] = 'relaunch error: %s' % e
                    save()
                    break
    finally:
        srv.kill_server(proc)
        srv.wait_gpu_release()
        rec['ended'] = time.strftime('%Y-%m-%d %H:%M:%S')
        save()
    return rec
