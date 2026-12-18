"""Extract and normalise tool calls from a llama-server response.

Credits BOTH emission paths (the BFCL v1 lesson):
  1. OpenAI-style structured `tool_calls` returned by llama.cpp's tool parser;
  2. tool-call JSON embedded in ordinary content for templates/paths that
     never trigger the parser (brace-balanced scan, accepts
     arguments/parameters/args, dedupes identical calls, handles both bare and
     fenced JSON).
"""

import json
import re

from .client import content_of, tool_calls_of
from .schemas import validate_arguments


def extract_calls_from_text(text):
    """Brace-balanced scan for JSON objects carrying a 'name' key."""
    calls = []
    i, n = 0, len(text or '')
    while i < n:
        c = text.find('{', i)
        if c < 0:
            break
        depth, j, instr, esc = 0, c, False, False
        end = -1
        while j < n:
            ch = text[j]
            if instr:
                if esc:
                    esc = False
                elif ch == '\\':
                    esc = True
                elif ch == '"':
                    instr = False
            else:
                if ch == '"':
                    instr = True
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            j += 1
        if end < 0:
            break
        frag = text[c:end + 1]
        try:
            obj = json.loads(frag)
        except Exception:
            obj = None
        if isinstance(obj, dict) and 'name' in obj:
            args = None
            for k in ('arguments', 'parameters', 'args'):
                if k in obj:
                    args = obj[k]
                    break
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = None
            calls.append({'id': 'call_text',
                          'name': str(obj['name']),
                          'arguments': args if isinstance(args, dict) else {},
                          'raw_arguments': args})
        i = end + 1
    seen, out = set(), []
    for c in calls:
        key = (c['name'], json.dumps(c.get('arguments') or {}, sort_keys=True))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def collect_calls(resp):
    """Returns (calls, path) where path is 'structured' | 'text' | 'none'.

    Each call: {id, name, arguments (dict), raw_arguments, parse_error}.
    """
    structured = tool_calls_of(resp)
    if structured:
        calls = []
        for tc in structured:
            raw = tc.get('arguments')
            parse_error = None
            args = raw
            if isinstance(raw, str):
                try:
                    args = json.loads(raw) if raw.strip() else {}
                except Exception as e:
                    args = {}
                    parse_error = 'arguments JSON did not parse: %s' % str(e)[:120]
            if not isinstance(args, dict):
                parse_error = parse_error or ('arguments is %s, not an object' % type(args).__name__)
                args = {}
            calls.append({'id': tc.get('id') or 'call_probe',
                          'name': tc.get('name') or '',
                          'arguments': args,
                          'raw_arguments': raw,
                          'parse_error': parse_error})
        return calls, 'structured'
    text_calls = extract_calls_from_text(content_of(resp))
    if text_calls:
        for c in text_calls:
            c['parse_error'] = None
        return text_calls, 'text'
    return [], 'none'


def validate_call(call):
    """Schema-level errors for one call (empty list = valid)."""
    if call.get('parse_error'):
        return [call['parse_error']]
    return validate_arguments(call.get('name'), call.get('arguments'))


def call_names(calls):
    return [c['name'] for c in calls]


def _norm(s):
    return re.sub(r'\s+', ' ', str(s)).lower().strip()


def arg_contains(args, key, alternatives):
    val = _norm(args.get(key, ''))
    return any(_norm(a) in val for a in alternatives)


def arg_regex(args, key, pattern):
    return re.search(pattern, str(args.get(key, ''))) is not None
