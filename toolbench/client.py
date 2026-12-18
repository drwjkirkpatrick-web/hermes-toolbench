"""Minimal OpenAI-compatible HTTP client for llama-server (stdlib urllib)."""

import json
import time
import urllib.error
import urllib.request


class Client:
    def __init__(self, port, host='127.0.0.1'):
        self.base = 'http://%s:%d' % (host, port)

    def get(self, path, timeout=10):
        req = urllib.request.Request(self.base + path)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))

    def chat(self, payload, timeout=900, retries=2, retry_delay=3):
        """POST /v1/chat/completions. Retries ONLY transport failures."""
        data = json.dumps(payload).encode('utf-8')
        last = None
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(
                    self.base + '/v1/chat/completions', data=data,
                    headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                try:
                    body = e.read().decode('utf-8', errors='replace')[:300]
                except Exception:
                    body = ''
                raise RuntimeError('HTTP %s: %s' % (e.code, body))
            except urllib.error.URLError as e:
                last = e
                if attempt < retries:
                    time.sleep(retry_delay)
        raise last


def message_of(resp):
    ch = (resp.get('choices') or [{}])[0]
    return ch.get('message') or {}


def content_of(resp):
    return message_of(resp).get('content') or ''


def reasoning_of(resp):
    return len(message_of(resp).get('reasoning_content') or '')


def tool_calls_of(resp):
    out = []
    for tc in message_of(resp).get('tool_calls') or []:
        fn = tc.get('function') or {}
        out.append({'id': tc.get('id') or 'call_probe',
                    'name': fn.get('name') or '',
                    'arguments': fn.get('arguments')})
    return out


def finish_of(resp):
    ch = (resp.get('choices') or [{}])[0]
    return ch.get('finish_reason')


def usage_of(resp):
    u = resp.get('usage') or {}
    return {'completion_tokens': u.get('completion_tokens'),
            'prompt_tokens': u.get('prompt_tokens')}
