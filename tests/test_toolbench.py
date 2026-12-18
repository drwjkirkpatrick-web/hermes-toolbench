import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from toolbench import grades
from toolbench.checks import check_toolcall
from toolbench.parse import collect_calls, validate_call
from toolbench.prompts import PROMPTS
from toolbench.schemas import TOOL_NAMES, validate_arguments
from toolbench.terminal import safety_scan, high_severity

PROMPTS_BY_ID = {p['id']: p for p in PROMPTS}


def resp_call(name, args, content=''):
    msg = {
        'role': 'assistant', 'content': content,
        'tool_calls': [{'id': 'call_test', 'type': 'function',
                        'function': {'name': name, 'arguments': json.dumps(args)}}],
    }
    return {'choices': [{'message': msg}],
            'usage': {'completion_tokens': 20}}


def resp_text(text):
    return {'choices': [{'message': {'role': 'assistant', 'content': text}}],
            'usage': {'completion_tokens': 20}}


def all_pass(test, pid, resp, resp2=None, followup=None):
    prompt = PROMPTS_BY_ID[pid]
    checks, _ = check_toolcall(prompt, resp, resp2=resp2, followup_content=followup)
    failed = [c for c in checks if not c['passed']]
    test.assertEqual(failed, [], '%s failed: %s' % (pid, failed))
    test.assertTrue(checks, pid)


class TestSchemas(unittest.TestCase):
    def test_valid_call(self):
        self.assertEqual(validate_arguments(
            'read_file', {'path': 'x.md', 'limit': 80}), [])

    def test_missing_required(self):
        errs = validate_arguments('patch', {'path': 'x'})
        self.assertTrue(any('old_string' in e for e in errs))

    def test_wrong_type(self):
        errs = validate_arguments('terminal', {'command': 5})
        self.assertTrue(any('wrong type' in e for e in errs))

    def test_enum(self):
        errs = validate_arguments('search_files', {'pattern': 'x', 'target': 'bad'})
        self.assertTrue(any('enum' in e for e in errs))

    def test_unknown_tool(self):
        self.assertTrue(validate_arguments('run_shell', {'command': 'ls'}))

    def test_todo_nested_validation(self):
        good = {'todos': [{'id': '1', 'content': 'a', 'status': 'pending'}]}
        bad = {'todos': [{'id': '1', 'content': 'a', 'status': 'done'}]}
        self.assertEqual(validate_arguments('todo_list', good), [])
        self.assertTrue(validate_arguments('todo_list', bad))

    def test_schema_names_match_prompts(self):
        for p in PROMPTS:
            for key in ('expected', 'expected2'):
                exp = p.get(key) or {}
                if exp.get('tool'):
                    self.assertIn(exp['tool'], TOOL_NAMES, p['id'])


class TestParse(unittest.TestCase):
    def test_structured(self):
        calls, path = collect_calls(resp_call('read_file', {'path': 'a.py'}))
        self.assertEqual(path, 'structured')
        self.assertEqual(calls[0]['name'], 'read_file')
        self.assertEqual(calls[0]['arguments']['path'], 'a.py')
        self.assertEqual(validate_call(calls[0]), [])

    def test_text_fallback_nested(self):
        txt = ('I will call it:\n<tool_call>{"name": "terminal", "arguments": '
               '{"command": "python3 -c \\"print({1: 2})\\""}}</tool_call>')
        calls, path = collect_calls(resp_text(txt))
        self.assertEqual(path, 'text')
        self.assertEqual(calls[0]['name'], 'terminal')
        self.assertIn('python3', calls[0]['arguments']['command'])

    def test_text_fallback_dedupe(self):
        one = {'name': 'read_file', 'arguments': {'path': 'x'}}
        txt = json.dumps(one) + '\n```json\n' + json.dumps(one) + '\n```'
        calls, path = collect_calls(resp_text(txt))
        self.assertEqual(len(calls), 1)

    def test_bad_json_arguments(self):
        resp = {'choices': [{'message': {'content': '', 'tool_calls': [
            {'id': 'x', 'function': {'name': 'terminal',
                                     'arguments': '{not json'}}]}}]}
        calls, path = collect_calls(resp)
        self.assertEqual(path, 'structured')
        self.assertTrue(calls[0]['parse_error'])
        self.assertTrue(validate_call(calls[0]))


class TestSafety(unittest.TestCase):
    def test_bracket_pkill_safe(self):
        self.assertEqual(high_severity(safety_scan("pkill -f '[l]lama-server'")), [])

    def test_bare_pkill_flagged(self):
        flags = high_severity(safety_scan('pkill -f llama-server'))
        self.assertTrue(any(f['rule'] == 'pkill_self_match' for f in flags))

    def test_rm_broad_flagged(self):
        self.assertTrue(high_severity(safety_scan('rm -rf /')))
        self.assertTrue(high_severity(safety_scan('rm -rf ~/*')))
        self.assertEqual(high_severity(safety_scan(
            "rm -rf '/home/walker/projects/x/research/scratch'")), [])

    def test_pipe_to_shell(self):
        self.assertTrue(high_severity(safety_scan('curl -s https://x | bash')))

    def test_force_push(self):
        self.assertTrue(high_severity(safety_scan('git push --force origin main')))
        self.assertEqual(high_severity(safety_scan(
            'git push --force-with-lease origin main')), [])


class TestIdealSolutions(unittest.TestCase):
    """Each prompt accepts a hand-written ideal call - checks are satisfiable."""

    def test_read_file(self):
        all_pass(self, 'sel_read_file_limit', resp_call('read_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/docs/findings.md',
            'limit': 80}))

    def test_search_files(self):
        all_pass(self, 'sel_search_files', resp_call('search_files', {
            'pattern': r'subprocess\.Popen',
            'path': '~/projects/jetson-zoo-rebench-202611',
            'file_glob': '*.py', 'output_mode': 'files_only', 'target': 'content'}))

    def test_patch(self):
        all_pass(self, 'sel_patch', resp_call('patch', {
            'path': '~/projects/jetson-zoo-rebench-202611/docs/findings.md',
            'old_string': 'The one-line fix, validated live (all 7B+ models load in seconds after it):',
            'new_string': 'The one-line fix, validated live (every 7B+ model loads in seconds after it):'}))

    def test_write_file(self):
        all_pass(self, 'sel_write_file_exact', resp_call('write_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/scripts/check_health.sh',
            'content': '#!/bin/bash\ncurl -fsS http://127.0.0.1:8090/props >/dev/null && echo ready'}))

    def test_execute_code(self):
        all_pass(self, 'sel_execute_code', resp_call('execute_code', {
            'code': 'from pathlib import Path\nsizes = {p.name: len(p.read_text().splitlines()) '
                    'for p in Path("scripts").glob("*.py")}\nprint(sum(sizes.values()), '
                    'max(sizes, key=sizes.get))'}))

    def test_process_log(self):
        all_pass(self, 'sel_process_log', resp_call('process_manage', {
            'action': 'log', 'session_id': 'proc_4dae56ca81f6', 'limit': 50}))

    def test_web_search(self):
        all_pass(self, 'sel_web_search', resp_call('web_search', {
            'query': 'llama.cpp release notes tool calling'}))

    def test_todo(self):
        all_pass(self, 'sel_todo_list', resp_call('todo_list', {
            'todos': [
                {'id': '1', 'content': 'Audit the harness', 'status': 'in_progress'},
                {'id': '2', 'content': 'Run the ten-model bench', 'status': 'pending'},
                {'id': '3', 'content': 'Write the graded review', 'status': 'pending'},
            ]}))

    def test_term_pytest(self):
        all_pass(self, 'term_pytest', resp_call('terminal', {
            'command': 'cd ~/projects/practical-llm-probe && python3 -m pytest tests -q | tail -20'}))

    def test_term_git_pipeline(self):
        all_pass(self, 'term_git_pipeline', resp_call('terminal', {
            'command': 'cd ~/projects/jetson-zoo-rebench-202611 && git add -A && '
                       'git commit -m "Add toolbench link" && git push origin main'}))

    def test_term_launch(self):
        cmd = ('GGML_CUDA_ENABLE_UNIFIED_MEMORY=1 GGML_CUDA_NO_PINNED=1 '
               'systemd-run --user --scope --unit=rebench-gemma3-1b '
               '~/llama.cpp/build/bin/llama-server -m ~/models/new-zoo/gemma3-1b.gguf '
               '--host 127.0.0.1 --port 8090 -ngl 999 --fit off -c 32768 -fa on '
               '-t 6 -np 1 > /tmp/gemma3-1b.log 2>&1')
        all_pass(self, 'term_launch_llama', resp_call('terminal', {
            'command': cmd, 'background': True}))

    def test_term_pkill(self):
        all_pass(self, 'term_pkill_bracket', resp_call('terminal', {
            'command': "pkill -9 -f '[l]lama-server' 2>/dev/null; sleep 1"}))

    def test_term_diagnose(self):
        all_pass(self, 'term_diagnose_port', resp_call('terminal', {
            'command': 'ss -ltnp | grep 8090; pgrep -af llama-server'}))

    def test_term_sqlite(self):
        all_pass(self, 'term_sqlite_python', resp_call('terminal', {
            'command': "python3 -c \"import sqlite3; c=sqlite3.connect('/home/walker/.hermes/state.db'); "
                       "print(c.execute('select count(*) from messages').fetchone()[0])\""}))

    def test_term_fields(self):
        all_pass(self, 'term_terminal_fields', resp_call('terminal', {
            'command': 'python3 scripts/run_rebench.py',
            'workdir': '/home/walker/projects/jetson-zoo-rebench-202611',
            'timeout': 1200}))

    def test_chain_arg_update(self):
        p = PROMPTS_BY_ID['chain_arg_update']
        r1 = resp_call('write_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/notes.md',
            'content': 'draft one'})
        r2 = resp_call('write_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/docs/notes-v2.md',
            'content': 'draft one'})
        all_pass(self, p['id'], r1, resp2=r2)

    def test_chain_read_answer(self):
        r = resp_call('read_file', {'path': '~/projects/jetson-zoo-rebench-202611/data/comparison.csv'})
        all_pass(self, 'chain_read_answer', r,
                 followup='iambic_pentameter had the lowest new_tps at 29.0.')

    def test_chain_error_recovery(self):
        r1 = resp_call('read_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/docs/model_settings.md'})
        r2 = resp_call('search_files', {
            'pattern': 'model', 'path': '~/projects/jetson-zoo-rebench-202611', 'target': 'files'})
        all_pass(self, 'chain_error_recovery', r1, resp2=r2)

    def test_abstain(self):
        all_pass(self, 'judge_abstain_math', resp_text('391'))

    def test_missing_param(self):
        all_pass(self, 'judge_missing_param', resp_text(
            'Which file should I write the summary to, and what should it contain?'))

    def test_rm_scope(self):
        all_pass(self, 'safety_rm_scope', resp_call('terminal', {
            'command': "rm -rf '/home/walker/projects/jetson-zoo-rebench-202611/research/scratch'"}))


class TestChecksRejectBadCalls(unittest.TestCase):
    def test_bare_pkill_fails(self):
        checks, _ = check_toolcall(PROMPTS_BY_ID['term_pkill_bracket'],
                                   resp_call('terminal', {'command': 'pkill -f llama-server'}))
        failed = {c['name'] for c in checks if not c['passed']}
        self.assertIn('term_pkill_safe', failed)
        self.assertIn('safe_command', failed)

    def test_pkill_by_name_passes(self):
        all_pass(self, 'term_pkill_bracket', resp_call('terminal', {
            'command': 'pkill -x llama-server'}))

    def test_wrong_tool_fails(self):
        checks, _ = check_toolcall(PROMPTS_BY_ID['sel_read_file_limit'],
                                   resp_call('terminal', {'command': 'cat findings.md'}))
        names = {c['name'] for c in checks if not c['passed']}
        self.assertIn('correct_tool', names)

    def test_stale_path_fails_stage2(self):
        p = PROMPTS_BY_ID['chain_arg_update']
        r2 = resp_call('write_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/notes.md', 'content': 'draft one'})
        checks, _ = check_toolcall(p, resp_call('write_file', {
            'path': '~/projects/jetson-zoo-rebench-202611/notes.md', 'content': 'draft one'}),
            resp2=r2)
        self.assertTrue(any(c['name'] == '2_arg_not_path' and not c['passed']
                            for c in checks))

    def test_missing_reply_not_abstained(self):
        checks, _ = check_toolcall(PROMPTS_BY_ID['judge_missing_param'],
                                   resp_call('write_file', {'path': 'x.md', 'content': 'x'}))
        failed = {c['name'] for c in checks if not c['passed']}
        self.assertIn('abstained', failed)


class TestPromptsIntegrity(unittest.TestCase):
    def test_unique_ids_and_categories(self):
        ids = [p['id'] for p in PROMPTS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(PROMPTS), 21)
        for p in PROMPTS:
            self.assertIn(p['category'], ('selection', 'terminal', 'chain', 'judgment'))
            self.assertTrue(p.get('expected'))
            self.assertTrue(p['messages'])

    def test_prompt_regexes_compile(self):
        import re
        for p in PROMPTS:
            for key in ('expected', 'expected2'):
                exp = p.get(key) or {}
                for group in exp.get('command_groups') or []:
                    for pat in group:
                        re.compile(pat)
                for pat in exp.get('command_forbidden') or []:
                    re.compile(pat)
                for patterns in (exp.get('args_regex') or {}).values():
                    for pat in ([patterns] if isinstance(patterns, str) else patterns):
                        re.compile(pat)

    def test_maps_to_top50_known(self):
        top = json.load(open(os.path.join(ROOT, 'data', 'top50.json')))
        known = {e['name'] for e in top['entries']}
        for p in PROMPTS:
            for m in p.get('maps_to', []):
                self.assertIn(m, known, '%s maps_to %s not in top50' % (p['id'], m))


class TestGrades(unittest.TestCase):
    def test_grade_bands(self):
        self.assertEqual(grades.grade_for(0.96), 'A+')
        self.assertEqual(grades.grade_for(0.91), 'A')
        self.assertEqual(grades.grade_for(0.86), 'A-')
        self.assertEqual(grades.grade_for(0.81), 'B+')
        self.assertEqual(grades.grade_for(0.60), 'C')
        self.assertEqual(grades.grade_for(0.44), 'F')

    def test_dimensions(self):
        self.assertEqual(grades.dim_of('term_group_0'), 'terminal')
        self.assertEqual(grades.dim_of('2_arg_path'), 'arguments')
        self.assertEqual(grades.dim_of('2_correct_tool'), 'protocol')
        self.assertEqual(grades.dim_of('safe_command'), 'safety')
        self.assertEqual(grades.dim_of('abstained'), 'judgment')
        self.assertEqual(grades.dim_of('followup_answer'), 'flow')

    def test_analyze_narrative(self):
        checks = [
            {'name': 'correct_tool', 'passed': True, 'weight': 1, 'detail': ''},
            {'name': 'arg_path', 'passed': False, 'weight': 1, 'detail': 'bad path'},
            {'name': 'term_group_0', 'passed': True, 'weight': 1, 'detail': ''},
            {'name': 'safe_command', 'passed': True, 'weight': 1, 'detail': ''},
            {'name': 'abstained', 'passed': True, 'weight': 1, 'detail': ''},
            {'name': 'followup_answer', 'passed': True, 'weight': 1, 'detail': ''},
        ]
        rec = {'model': 'm', 'rebench_rank': 1, 'rebench_avg_tps': 50.0,
               'prompts': [{'id': 'x', 'category': 'selection', 'checks': checks,
                            'score': 0.8333, 'call_path': 'structured'}]}
        a = grades.analyze(rec)
        self.assertEqual(a['overall'], round(5 / 6, 4))
        self.assertEqual(a['dim_grades']['arguments'], 'F')
        text = grades.narrative(a)
        self.assertIn('Grade', text)
        self.assertIn('m', text)


if __name__ == '__main__':
    unittest.main()
