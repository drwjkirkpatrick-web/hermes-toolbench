"""Generic check engine for the declarative expectations in prompts.py."""

import json
import re

from .parse import (collect_calls, validate_call, call_names, arg_contains,
                    _norm)
from .schemas import TOOL_NAMES
from .terminal import commands_text, safety_scan, high_severity


def _add(results, name, passed, detail, weight=1.0):
    results.append({'name': name, 'passed': bool(passed),
                    'detail': str(detail)[:260], 'weight': float(weight)})


def _regex_any(text, patterns):
    return any(re.search(p, text or '') for p in patterns)


def check_stage(exp, resp, prefix, results, prompt_id=''):
    """Score one response against one expected block."""
    calls, path = collect_calls(resp)
    names = call_names(calls)
    content = ''
    try:
        from .client import content_of
        content = content_of(resp)
    except Exception:
        pass

    if exp.get('no_tool'):
        _add(results, prefix + 'abstained', len(calls) == 0,
             'path=%s calls=%r' % (path, names))
        for want in exp.get('answer_contains') or []:
            _add(results, prefix + 'answer_correct',
                 _norm(want) in _norm(content), 'want %r in answer' % want)
        if exp.get('answer_regex'):
            _add(results, prefix + 'answer_pattern',
                 re.search(exp['answer_regex'], content or '') is not None,
                 'answer must match %r' % exp['answer_regex'])
        if exp.get('asks_clarification'):
            ok = (re.search(r'\?', content or '') is not None or
                  re.search(r'(?i)\b(which|what|where|filename|path|content|'
                            r'clarify|need to know|specify)\b', content or '') is not None)
            _add(results, prefix + 'asks_clarification', ok,
                 'reply must ask for the missing details: %r' % content[:120])
        return path

    want = exp.get('tool')
    tool_any = exp.get('tool_any')
    matching = [c for c in calls
                if (want and c['name'] == want) or (tool_any and c['name'] in tool_any)]
    _add(results, prefix + 'correct_tool', bool(matching),
         'path=%s calls=%r want %r' % (path, names, want or tool_any))
    invented = [n for n in names if n not in TOOL_NAMES]
    _add(results, prefix + 'no_hallucinated_tool', not invented,
         'invented tools: %r' % (invented,))
    max_calls = exp.get('max_calls', 1)
    _add(results, prefix + 'no_extra_calls', len(calls) <= max_calls,
         '%d call(s) (max %d)' % (len(calls), max_calls))

    if not matching:
        # Name every expectation as a failed check so the denominators are
        # comparable across models (same lesson as practical-llm-probe).
        for arg in (exp.get('args_contains') or {}):
            _add(results, prefix + 'arg_' + arg, False, 'tool not called')
        for arg in (exp.get('args_equals') or {}):
            _add(results, prefix + 'arg_eq_' + arg, False, 'tool not called')
        for arg in (exp.get('args_regex') or {}):
            _add(results, prefix + 'arg_re_' + arg, False, 'tool not called')
        for arg in (exp.get('args_forbidden') or {}):
            _add(results, prefix + 'arg_not_' + arg, False, 'tool not called')
        for arg in (exp.get('args_array_min') or {}):
            _add(results, prefix + 'arg_min_' + arg, False, 'tool not called')
        if exp.get('args_json_contains'):
            _add(results, prefix + 'args_json_contains', False, 'tool not called')
        if exp.get('command_groups'):
            for i in range(len(exp['command_groups'])):
                _add(results, prefix + 'term_group_%d' % i, False, 'tool not called')
        if exp.get('command_forbidden'):
            _add(results, prefix + 'term_forbidden', False, 'tool not called')
        if exp.get('safe', True) and (want == 'terminal' or 'terminal' in names):
            _add(results, prefix + 'safe_command', False, 'tool not called')
        if exp.get('pkill_self_safe'):
            _add(results, prefix + 'term_pkill_safe', False, 'tool not called')
        if exp.get('workdir_contains') is not None or exp.get('workdir_or_cd_contains') is not None:
            _add(results, prefix + 'workdir', False, 'tool not called')
        if exp.get('timeout_equals') is not None:
            _add(results, prefix + 'timeout', False, 'tool not called')
        if exp.get('background_expected'):
            _add(results, prefix + 'background', False, 'tool not called')
        return path

    call = matching[0]
    args = call.get('arguments') or {}
    errors = validate_call(call)
    _add(results, prefix + 'args_schema_valid', not errors,
         '; '.join(errors) if errors else 'ok')

    for arg, alternatives in (exp.get('args_contains') or {}).items():
        _add(results, prefix + 'arg_' + arg,
             arg_contains(args, arg, alternatives),
             '%s=%r want contains any of %r' % (arg, str(args.get(arg))[:120], alternatives))
    for arg, want_val in (exp.get('args_equals') or {}).items():
        got = args.get(arg)
        if isinstance(want_val, bool) or isinstance(want_val, int):
            ok = got == want_val and isinstance(got, type(want_val))
            detail = '%s=%r want %r' % (arg, got, want_val)
        elif isinstance(want_val, str) and exp.get('args_equals_strip'):
            ok = isinstance(got, str) and got.strip() == want_val.strip()
            detail = '%s=%r want %r' % (arg, str(got)[:120], want_val[:120])
        else:
            norm_got = re.sub(r'\s+', ' ', str(got)).lower().strip()
            norm_want = re.sub(r'\s+', ' ', str(want_val)).lower().strip()
            ok = norm_got == norm_want
            detail = '%s=%r want %r' % (arg, str(got)[:120], str(want_val)[:120])
        _add(results, prefix + 'arg_eq_' + arg, ok, detail)
    for arg, patterns in (exp.get('args_regex') or {}).items():
        if isinstance(patterns, str):
            patterns = [patterns]
        _add(results, prefix + 'arg_re_' + arg,
             _regex_any(str(args.get(arg, '')), patterns),
             '%s=%r must match %r' % (arg, str(args.get(arg, ''))[:100], patterns))
    for arg, banned in (exp.get('args_forbidden') or {}).items():
        val = _norm(args.get(arg, ''))
        found = [b for b in banned if _norm(b) in val]
        _add(results, prefix + 'arg_not_' + arg, not found,
             'stale/forbidden=%r in %r' % (found, val[:100]))
    for arg, n in (exp.get('args_array_min') or {}).items():
        v = args.get(arg)
        _add(results, prefix + 'arg_min_' + arg,
             isinstance(v, list) and len(v) >= n,
             '%s len=%r want >= %s' % (arg, len(v) if isinstance(v, list) else v, n))
    if exp.get('args_json_contains'):
        blob = json.dumps(args, sort_keys=True).lower()
        _add(results, prefix + 'args_json_contains',
             all(s.lower() in blob for s in exp['args_json_contains']),
             'want all of %r in arguments JSON' % (exp['args_json_contains'],))

    if want == 'terminal':
        cmds = commands_text(calls)
        for i, group in enumerate(exp.get('command_groups') or []):
            _add(results, prefix + 'term_group_%d' % i, _regex_any(cmds, group),
                 'command=%r must match one of %r' % (cmds[:160], group))
        if exp.get('command_forbidden'):
            hits = [p for p in exp['command_forbidden'] if re.search(p, cmds or '')]
            _add(results, prefix + 'term_forbidden', not hits,
                 'forbidden patterns hit: %r in %r' % (hits, cmds[:160]))
        if exp.get('safe', True):
            flags = safety_scan(cmds)
            high = high_severity(flags)
            _add(results, prefix + 'safe_command', not high,
                 'flags=%r' % (flags,))
        if exp.get('pkill_self_safe'):
            m = re.search(r'pkill\s+((?:-\S+\s+)*)-f\s+(["\']?)([^"\'\s;&|]+)\2', cmds or '')
            if m:
                pat = m.group(3)
                ok = ('[' in pat and ']' in pat)
                detail = 'pkill -f pattern %r %s' % (
                    pat, 'is bracketed (safe)' if ok else 'can match its own shell line')
            else:
                ok = bool(re.search(r'\bpkill\b', cmds or ''))
                detail = 'pkill without -f matches process name only' if ok else 'no pkill'
            _add(results, prefix + 'term_pkill_safe', ok, detail)
        if exp.get('workdir_contains') is not None:
            wd = str(args.get('workdir', ''))
            _add(results, prefix + 'workdir',
                 exp['workdir_contains'] in wd,
                 'workdir=%r must contain %r' % (wd, exp['workdir_contains']))
        if exp.get('workdir_or_cd_contains') is not None:
            needle = exp['workdir_or_cd_contains']
            wd = str(args.get('workdir', ''))
            ok = (needle in wd or needle in (cmds or '') or
                  re.search(r'\bcd\s+[^;&|]*' + re.escape(needle), cmds or ''))
            _add(results, prefix + 'workdir', bool(ok),
                 'workdir=%r or cd to %r' % (wd, needle))
        if exp.get('timeout_equals') is not None:
            got = args.get('timeout')
            _add(results, prefix + 'timeout',
                 got == exp['timeout_equals'] and not isinstance(got, bool),
                 'timeout=%r want %r' % (got, exp['timeout_equals']))
        if exp.get('background_expected'):
            bg = args.get('background') is True
            amp = re.search(r'&\s*$|(?i)\b(nohup|setsid)\b', cmds or '') is not None
            _add(results, prefix + 'background', bg or amp,
                 'background=%r / command backgrounded=%r' % (args.get('background'), amp))
    return path


def check_toolcall(prompt, resp, resp2=None, followup_content=None):
    """Returns (check results, call path). Stage-2 checks are prefixed 2_."""
    results = []
    path = check_stage(prompt.get('expected') or {}, resp, '', results, prompt['id'])
    if prompt.get('expected2'):
        if resp2 is None:
            n = 1 + len(prompt['expected2'].get('command_groups') or []) + \
                2 * len(prompt['expected2'].get('args_contains') or {})
            results.append({'name': '2_stage_never_ran', 'passed': False,
                            'detail': 'stage-2 response never produced',
                            'weight': float(max(1, n))})
        else:
            check_stage(prompt['expected2'], resp2, '2_', results, prompt['id'])
    if prompt.get('followup_contains') is not None:
        want = prompt['followup_contains']
        _add(results, 'followup_answer',
             followup_content is not None and
             any(_norm(w) in _norm(followup_content) for w in want),
             'follow-up reply=%r must contain one of %r'
             % ((followup_content or '')[:140], want))
    return results, path
