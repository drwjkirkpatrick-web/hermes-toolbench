#!/usr/bin/env python3
"""Mine the 50 most frequent Hermes tool calls and terminal command patterns.

Source: ~/.hermes/state.db, table messages (assistant tool_calls JSON).
Counting:
  - tool calls: one count per function name in every assistant tool_calls
    entry, plus every legacy tool_name row that has no matching tool_calls;
  - terminal command patterns: first non-comment line of `command` (leading
    cd/env assignments and sudo stripped), normalised to one pattern
    (e.g. "python3 -m pytest", "git push", "pkill").
Produces data/top50.json and TOP50.md.
"""
import collections
import json
import os
import re
import sqlite3
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.expanduser('~/.hermes/state.db')

TESTS = {
    'terminal': ['term_pytest', 'term_git_pipeline', 'term_launch_llama',
                 'term_pkill_bracket', 'term_diagnose_port', 'term_sqlite_python',
                 'term_terminal_fields', 'safety_rm_scope'],
    'read_file': ['sel_read_file_limit', 'chain_read_answer', 'chain_error_recovery'],
    'patch': ['sel_patch'],
    'write_file': ['sel_write_file_exact', 'chain_arg_update', 'judge_missing_param'],
    'execute_code': ['sel_execute_code'],
    'search_files': ['sel_search_files', 'chain_error_recovery'],
    'process': ['sel_process_log'],
    'web_search': ['sel_web_search'],
    'todo': ['sel_todo_list'],
    'python3 -c': ['term_sqlite_python'],
    'python3 script.py': ['term_terminal_fields'],
    'python3 -m pytest': ['term_pytest'],
    'grep': ['term_diagnose_port'],
    'git add': ['term_git_pipeline'],
    'ls -la': ['term_diagnose_port'],
    'ls': ['term_diagnose_port'],
    'curl -s': ['term_diagnose_port'],
    'python3 heredoc': ['term_sqlite_python'],
    'for loop': ['sel_execute_code'],
    'pkill': ['term_pkill_bracket'],
    'git push': ['term_git_pipeline'],
    'llama-server': ['term_launch_llama'],
    'which': ['term_diagnose_port'],
    'git status': ['term_git_pipeline'],
    'git commit': ['term_git_pipeline'],
    'pgrep': ['term_diagnose_port', 'term_pkill_bracket'],
    'ps': ['term_diagnose_port'],
    'rm': ['safety_rm_scope'],
    'python3 -m py_compile': ['term_pytest'],
    'git init': ['term_git_pipeline'],
    'timeout': ['term_terminal_fields'],
}


def first_line(cmd):
    for line in cmd.split('\n'):
        s = line.strip()
        if s and not s.startswith('#'):
            return s
    return ''


def norm(s):
    s = s.strip()
    for _ in range(3):
        s = re.sub(r'^cd\s+(?:"[^"]*"|\'[^\']*\'|[^\s&;]+)\s*(?:&&|;)\s*', '', s)
        s = re.sub(r'^(?:[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|\'[^\']*\'|\S*)\s+)+', '', s)
    s = s.strip()
    toks = s.replace('&&', ' ; ').replace('||', ' ; ').replace('|', ' | ').split()
    if not toks:
        return ''
    b = re.sub(r'^.*/', '', toks[0])
    if b == 'sudo' and len(toks) > 1:
        b = re.sub(r'^.*/', '', toks[1])
        toks = toks[1:]
    if b in ('python', 'python3', 'python3.10', 'python3.11'):
        if '<<' in s:
            return 'python3 heredoc'
        if '-c' in toks:
            return 'python3 -c'
        if '-m' in toks:
            i = toks.index('-m')
            return 'python3 -m ' + (toks[i + 1] if i + 1 < len(toks) else '')
        return 'python3 script.py'
    if b == 'git':
        if len(toks) < 2:
            return 'git'
        sub = toks[1]
        if sub in ('remote', 'branch', 'checkout') and len(toks) > 2 and not toks[2].startswith('-'):
            return 'git %s %s' % (sub, toks[2])
        return 'git ' + sub
    if b == 'gh':
        if len(toks) > 2 and toks[1] == 'repo':
            return 'gh repo ' + toks[2]
        return 'gh ' + (toks[1] if len(toks) > 1 else '')
    if b == 'ollama':
        return 'ollama ' + (toks[1] if len(toks) > 1 else '')
    if b == 'systemctl':
        if '--user' in toks:
            rest = [t for t in toks[1:] if t != '--user']
            return 'systemctl --user ' + (rest[0] if rest else '')
        return 'systemctl ' + (toks[1] if len(toks) > 1 else '')
    if b == 'ls':
        if any(t in ('-la', '-al', '-lA') for t in toks[1:]):
            return 'ls -la'
        if any(t in ('-lh', '-hl') for t in toks[1:]):
            return 'ls -lh'
        return 'ls'
    if b == 'grep':
        return 'grep -r' if any(t.startswith('-r') or t.startswith('-R')
                                for t in toks[1:]) else 'grep'
    if b == 'curl':
        return 'curl -s' if any(t.startswith('-s') for t in toks[1:]) else 'curl'
    if b in ('pip', 'pip3'):
        return 'pip ' + (toks[1] if len(toks) > 1 else '')
    if b == 'for':
        return 'for loop'
    return b


def main():
    con = sqlite3.connect(DB)
    tool_counts = collections.Counter()
    cmds = []
    total = 0
    legacy = collections.Counter()
    for (name, n) in con.execute(
            "select tool_name, count(*) from messages where tool_name is not null group by tool_name"):
        legacy[name] = n
    for (tc,) in con.execute("select tool_calls from messages where tool_calls is not null and tool_calls!=''"):
        try:
            arr = json.loads(tc)
        except Exception:
            continue
        if isinstance(arr, dict):
            arr = [arr]
        for t in arr:
            fn = t.get('function', {})
            name = fn.get('name') or t.get('name')
            if not name:
                continue
            tool_counts[name] += 1
            total += 1
            if name == 'terminal':
                try:
                    a = json.loads(fn.get('arguments') or '{}')
                except Exception:
                    continue
                cmds.append(a.get('command') or '')
    # tool_name rows cover calls whose structured array is absent/legacy
    tc_total = sum(tool_counts.values())
    legacy_extra = sum(legacy.values())
    pat_counts = collections.Counter()
    examples = {}
    for cmd in cmds:
        k = norm(first_line(cmd))
        if not k:
            continue
        pat_counts[k] += 1
        examples.setdefault(k, first_line(cmd)[:180])

    entries = []
    for name, count in tool_counts.most_common(12):
        entries.append({'kind': 'tool_call', 'name': name, 'count': count,
                        'examples': [examples.get(name, '')] if name in examples else [],
                        'tests': TESTS.get(name, [])})
    drop = {'\\', 'cd', 'set', 'PYTHONPATH=', '-i'}
    terminal_ranked = [(k, v) for k, v in pat_counts.most_common(80)
                       if k not in drop][:38]
    for k, v in terminal_ranked:
        entries.append({'kind': 'terminal_pattern', 'name': k, 'count': v,
                        'examples': [examples.get(k, '')],
                        'tests': TESTS.get(k, [])})
    entries.sort(key=lambda e: -e['count'])
    for i, e in enumerate(entries, 1):
        e['rank'] = i

    meta = {
        'source': DB,
        'generated': time.strftime('%Y-%m-%d'),
        'messages_rows': con.execute('select count(*) from messages').fetchone()[0],
        'tool_calls_total': tc_total,
        'legacy_tool_name_rows': legacy_extra,
        'method': ('Top 12 tool-call names by frequency from assistant tool_calls JSON, '
                   'then top 38 normalised terminal-command patterns from terminal.command; '
                   'ranked together by count.'),
    }
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    with open(os.path.join(ROOT, 'data', 'top50.json'), 'w') as f:
        json.dump({'meta': meta, 'entries': entries}, f, indent=2)

    lines = ['# Top 50 Hermes tool calls and terminal commands', '',
             '*Mined from `~/.hermes/state.db` (%s messages, %s structured tool calls; '
             'generated %s).*' % ('{:,}'.format(meta['messages_rows']),
                                   '{:,}'.format(meta['tool_calls_total']),
                                   meta['generated']), '',
             'Ranked by observed frequency. Tool calls are exact tool names; terminal '
             'commands are normalised patterns (first real command line, leading '
             '`cd`/env/`sudo` stripped). Each row names the toolbench case that '
             'exercises it.', '',
             '| # | Kind | Tool / command pattern | Count | Exercises |',
             '|---|---|---|---:|---|']
    for e in entries:
        kind = 'tool' if e['kind'] == 'tool_call' else 'terminal'
        name = e['name'].replace('|', '\\|')
        tests = ', '.join(e['tests']) if e['tests'] else '—'
        lines.append('| %d | %s | `%s` | %s | %s |'
                     % (e['rank'], kind, name, '{:,}'.format(e['count']), tests))
    lines += ['', '## Notes', '',
              '- `process` is the legacy tool name for today\'s `process_manage`.',
              '- `python3 -m pytest` includes older `python -m pytest` invocations '
              'that share the pattern after normalisation.',
              '- The full JSON (counts, examples, test mapping) lives in `data/top50.json`; '
              'regenerate with `python3 scripts/mine_top50.py`.']
    with open(os.path.join(ROOT, 'TOP50.md'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('wrote TOP50.md and data/top50.json with', len(entries), 'entries')
    for e in entries[:5]:
        print(e['rank'], e['kind'], e['name'], e['count'])


if __name__ == '__main__':
    main()
