# Top 50 Hermes tool calls and terminal commands

*Mined from `~/.hermes/state.db` (183,727 messages, 92,782 structured tool calls; generated 2026-12-17).*

Ranked by observed frequency. Tool calls are exact tool names; terminal commands are normalised patterns (first real command line, leading `cd`/env/`sudo` stripped). Each row names the toolbench case that exercises it.

| # | Kind | Tool / command pattern | Count | Exercises |
|---|---|---|---:|---|
| 1 | tool | `terminal` | 34,292 | term_pytest, term_git_pipeline, term_launch_llama, term_pkill_bracket, term_diagnose_port, term_sqlite_python, term_terminal_fields, safety_rm_scope |
| 2 | tool | `read_file` | 11,993 | sel_read_file_limit, chain_read_answer, chain_error_recovery |
| 3 | tool | `patch` | 11,273 | sel_patch |
| 4 | tool | `write_file` | 9,152 | sel_write_file_exact, chain_arg_update, judge_missing_param |
| 5 | tool | `execute_code` | 5,731 | sel_execute_code |
| 6 | tool | `search_files` | 4,133 | sel_search_files, chain_error_recovery |
| 7 | tool | `process` | 3,714 | sel_process_log |
| 8 | tool | `web_search` | 3,283 | sel_web_search |
| 9 | terminal | `python3 -c` | 3,043 | term_sqlite_python |
| 10 | tool | `todo` | 2,424 | sel_todo_list |
| 11 | terminal | `python3 script.py` | 2,259 | term_terminal_fields |
| 12 | terminal | `python3 -m pytest` | 1,955 | term_pytest |
| 13 | terminal | `sleep` | 1,782 | — |
| 14 | tool | `skill_view` | 1,537 | — |
| 15 | terminal | `grep` | 1,247 | term_diagnose_port |
| 16 | terminal | `git add` | 1,119 | term_git_pipeline |
| 17 | terminal | `cat` | 1,115 | — |
| 18 | terminal | `ls -la` | 1,107 | term_diagnose_port |
| 19 | terminal | `ls` | 1,018 | term_diagnose_port |
| 20 | terminal | `curl -s` | 1,005 | term_diagnose_port |
| 21 | terminal | `find` | 901 | — |
| 22 | terminal | `echo` | 892 | — |
| 23 | tool | `web_extract` | 819 | — |
| 24 | terminal | `python3 heredoc` | 768 | term_sqlite_python |
| 25 | tool | `delegate_task` | 701 | — |
| 26 | terminal | `node` | 689 | — |
| 27 | terminal | `for loop` | 605 | sel_execute_code |
| 28 | terminal | `source` | 559 | — |
| 29 | terminal | `sed` | 553 | — |
| 30 | terminal | `mkdir` | 514 | — |
| 31 | terminal | `timeout` | 473 | term_terminal_fields |
| 32 | terminal | `rm` | 436 | safety_rm_scope |
| 33 | terminal | `pkill` | 405 | term_pkill_bracket |
| 34 | terminal | `tail` | 394 | — |
| 35 | terminal | `git push` | 391 | term_git_pipeline |
| 36 | terminal | `llama-server` | 335 | term_launch_llama |
| 37 | terminal | `kill` | 326 | — |
| 38 | terminal | `grep -r` | 319 | — |
| 39 | terminal | `wc` | 309 | — |
| 40 | terminal | `ps` | 287 | term_diagnose_port |
| 41 | terminal | `which` | 287 | term_diagnose_port |
| 42 | terminal | `hermes` | 284 | — |
| 43 | terminal | `git status` | 279 | term_git_pipeline |
| 44 | terminal | `git commit` | 276 | term_git_pipeline |
| 45 | terminal | `export` | 240 | — |
| 46 | terminal | `pgrep` | 237 | term_diagnose_port, term_pkill_bracket |
| 47 | terminal | `head` | 227 | — |
| 48 | terminal | `git log` | 221 | — |
| 49 | terminal | `npm` | 218 | — |
| 50 | terminal | `cp` | 201 | — |

## Notes

- `process` is the legacy tool name for today's `process_manage`.
- `python3 -m pytest` includes older `python -m pytest` invocations that share the pattern after normalisation.
- The full JSON (counts, examples, test mapping) lives in `data/top50.json`; regenerate with `python3 scripts/mine_top50.py`.
