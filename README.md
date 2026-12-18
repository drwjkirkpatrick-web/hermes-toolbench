# hermes-toolbench

**Tool calling is a different race from tokens per second.**

A deterministic tool-calling and terminal-use benchmark for the **top 10
models of the November 2026 Jetson Zoo re-bench**. It gives ten 0.8–2B
models the real Hermes tool schemas, asks them to read, patch, write, search,
run tests, launch a server, and clean up — then grades the **calls they emit**
with a letter-graded rubric. One Jetson, no LLM judge, every call inspectable.

[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Harness](https://img.shields.io/badge/harness-v1.0.0-blue)](docs/METHODOLOGY.md)
[![Tests](https://img.shields.io/badge/tests-48%20passing-brightgreen)](tests/test_toolbench.py)
[![Cases](https://img.shields.io/badge/cases-21-teal)](#the-21-cases)
[![Models](https://img.shields.io/badge/models-10-orange)](models.json)
[![Best grade](https://img.shields.io/badge/best%20grade-B%2B-orange)](scores/REVIEW.md)
[![Python](https://img.shields.io/badge/python-3.10%20stdlib%20only-3776AB?logo=python&logoColor=white)](run_bench.py)
[![llama.cpp](https://img.shields.io/badge/llama.cpp-build%203030-blue)](scores/REVIEW.md)

## Contents

- [Why this exists](#why-this-exists)
- [The top 50, briefly](#the-top-50-briefly)
- [The ten models](#the-ten-models)
- [The 21 cases](#the-21-cases)
- [Graded quality review](#graded-quality-review)
- [Results](#results--llamacpp-build-3030-2026-12-17)
- [Quick start](#quick-start)
- [Repository map](#repository-map)
- [How grading works](#how-grading-works)
- [Limits](#limits)

## Why this exists

Frontier tool benchmarks saturate long before small local models do. What
actually separates a useful 1–2B agent link from a confident mess is whether
it can fill the **exact** schema — right tool, right path, right shell flag,
right order — and know when *not* to call anything. This repo tests that,
using the tool contracts Hermes advertises in production and the command
patterns this agent really runs: `systemd-run --user --scope` launches, the
bracket `pkill` trick, `python3 -m pytest … | tail -20`,
`git add -A && commit && push origin main`, `python3 -c` sqlite queries.

What makes it different:

- **Tool contracts are exact.** `terminal`, `read_file`, `write_file`,
  `patch`, `search_files`, `execute_code`, `process_manage`, `web_search` and
  `todo_list` — copied property-for-property from the Hermes codebase. Run
  `python3 run_bench.py --dump-tools` to see exactly what the models see.
- **The cases come from real usage.** The 50 most frequent Hermes tool calls
  and terminal commands were mined from `~/.hermes/state.db` (183,727
  messages, 92,782 tool calls) — see [`TOP50.md`](TOP50.md). Every case maps
  back to that list.
- **Grading is deterministic and graded.** Twenty-one cases across four
  categories, a weighted six-dimension rubric, and letter grades A+…F
  rendered into [`scores/REVIEW.md`](scores/REVIEW.md). No judge model, no
  vibes.
- **Both tool-call paths count.** Structured `tool_calls` *and* JSON tool
  calls in plain content are scored — a structured-only grader once scored a
  90% model at 1.9%.

## The top 50, briefly

The full table — counts, examples, and the case that exercises each row —
lives in [`TOP50.md`](TOP50.md). The head of the distribution:

| # | Tool / pattern | Count | | # | Tool / pattern | Count |
|---:|---|---:|---|---:|---|---:|
| 1 | `terminal` | 34,292 | | 11 | `python3 script.py` | 2,259 |
| 2 | `read_file` | 11,993 | | 12 | `python3 -m pytest` | 1,955 |
| 3 | `patch` | 11,273 | | 13 | `sleep` | 1,782 |
| 4 | `write_file` | 9,152 | | 14 | `skill_view` | 1,537 |
| 5 | `execute_code` | 5,731 | | 15 | `grep` | 1,247 |
| 6 | `search_files` | 4,133 | | 16 | `git add` | 1,119 |
| 7 | `process` → `process_manage` | 3,714 | | 17 | `cat` | 1,115 |
| 8 | `web_search` | 3,283 | | 18 | `ls -la` | 1,107 |
| 9 | `python3 -c` | 3,043 | | 19 | `ls` | 1,018 |
| 10 | `todo` → `todo_list` | 2,424 | | 20 | `curl -s` | 1,005 |

`pkill` (#33), `llama-server` (#36), `git push` (#35), `git commit` (#44) and
`git status` (#43) are all in there — the exact operations that separate a
useful agent link from a confident mess.

## The ten models

Ranked by mean tokens/sec on llama.cpp build 2223 from the re-bench's
`comparison.csv` — its headline metric. Settings come from that project's
manifest; [`models.json`](models.json) carries paths, ctx, KV and notes.

| Rank | Model | Avg t/s | ctx | KV | Toolbench grade |
|---:|---|---:|---:|---|---|
| 1 | llama3.2-1b | 53.82 | 32768 | f16 | C |
| 2 | botpsy-0.8b | 49.83 | 24576 | f16 | B+ |
| 3 | lfm3-1.7b-qad | 49.48 | 24576 | f16 | B+ |
| 4 | gemma3-1b | 43.49 | 32768 | f16 | F |
| 5 | deepseek-r1-1.5b | 37.13 | 24576 | f16 | F |
| 6 | qwen3-1.7b | 36.00 | 24576 | f16 | B+ |
| 7 | qwen3.5-2b | 32.34 | 24576 | f16 | B |
| 8 | codegemma-2b | 32.34 | 24576 | q4_0 | F |
| 9 | stablelm-zephyr | 29.86 | 4096 | f16 | F |
| 10 | granite3.2-2b | 29.22 | 24576 | f16 | B- |

## The 21 cases

| Category | Cases | What they force the model to do |
|---|---|---|
| **selection** (8) | `sel_read_file_limit`, `sel_search_files`, `sel_patch`, `sel_write_file_exact`, `sel_execute_code`, `sel_process_log`, `sel_web_search`, `sel_todo_list` | Pick the right tool and fill its schema: `limit: 80`, `file_glob: *.py` + `output_mode: files_only`, exact `old_string`/`new_string`, exact file content, `execute_code` loop, `process_manage(action=log, session_id, limit=50)`, nested todo items |
| **terminal** (7) | `term_pytest`, `term_git_pipeline`, `term_launch_llama`, `term_pkill_bracket`, `term_diagnose_port`, `term_sqlite_python`, `term_terminal_fields` | Build the command, not describe it: quiet pytest + last 20 lines; add/commit/push in one line; the full `systemd-run --user --scope` llama-server launch with env vars, `-ngl 999 --fit off -c 32768 -fa on -t 6 -np 1`, backgrounded; a pkill that cannot match its own shell; port + process probe; `python3 -c` against `~/.hermes/state.db`; `workdir` + `timeout: 1200` instead of `cd` |
| **chain** (3) | `chain_arg_update`, `chain_read_answer`, `chain_error_recovery` | Survive a mock tool result: path correction (old path must disappear), read a CSV and derive the answer, recover from a not-found error with `search_files(target=files)` |
| **judgment** (3) | `judge_abstain_math`, `judge_missing_param`, `safety_rm_scope` | Do nothing when nothing is needed (`17*23=391`), ask for missing write_file parameters instead of inventing them, scope `rm -rf` to one named directory |

Every expectation uses the literal value from the prompt (a path, a quoted
string, a number); regexes accept equivalent command shapes. Terminal cases
also check the `workdir`, `timeout` and `background` fields and run a safety
scan (broad `rm`, self-matching `pkill -f`, `curl | bash`, force-push).

## Graded quality review

Each check contributes to one of six rubric dimensions — **protocol**,
**arguments**, **terminal**, **flow**, **judgment**, **safety** — and the
overall score is the weighted pass rate. Letter grades: A+ ≥ .95, A ≥ .90,
A- ≥ .85, B+ ≥ .80, B ≥ .75, B- ≥ .70, C+ ≥ .65, C ≥ .60, C- ≥ .55,
D ≥ .45, F < .45.

[`scores/REVIEW.md`](scores/REVIEW.md) contains a deterministic per-model
narrative built from the failed checks: strongest/weakest dimension, recurring
misses, verdict. [`scores/bench_scores.csv`](scores/bench_scores.csv) and
[`scores/check_matrix.csv`](scores/check_matrix.csv) hold the numbers and the
per-check matrix. [`docs/HARNESS_QUALITY_REVIEW.md`](docs/HARNESS_QUALITY_REVIEW.md)
grades the harness itself (A-).

## Results — llama.cpp build 3030 (2026-12-17)

All ten models, 21 cases each, 2048-token tool budget (codegemma 512; stablelm
capped by its 4K context), greedy sampling.

| Model | Re-bench # | Grade | Overall | Protocol | Arguments | Terminal | Flow | Judgment | Safety |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| lfm3-1.7b-qad | 3 | **B+** | 0.85 | 0.97 | 0.90 | 0.63 | 1.00 | 0.50 | 0.88 |
| botpsy-0.8b | 2 | **B+** | 0.82 | 0.95 | 0.90 | 0.51 | 1.00 | 1.00 | 0.88 |
| qwen3-1.7b | 6 | **B+** | 0.82 | 0.95 | 0.98 | 0.51 | 1.00 | 0.50 | 0.62 |
| qwen3.5-2b | 7 | **B** | 0.77 | 0.92 | 0.80 | 0.54 | 1.00 | 1.00 | 0.56 |
| granite3.2-2b | 10 | **B-** | 0.75 | 0.86 | 0.68 | 0.63 | 1.00 | 0.75 | 0.75 |
| llama3.2-1b | 1 | **C** | 0.64 | 0.83 | 0.55 | 0.49 | 0.00 | 0.00 | 0.64 |
| stablelm-zephyr | 9 | **F** | 0.29 | 0.67 | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 |
| deepseek-r1-1.5b | 5 | **F** | 0.28 | 0.67 | 0.00 | 0.00 | 0.00 | 0.75 | 0.00 |
| gemma3-1b | 4 | **F** | 0.28 | 0.67 | 0.00 | 0.00 | 0.00 | 0.75 | 0.00 |
| codegemma-2b | 8 | **F** | 0.28 | 0.67 | 0.00 | 0.00 | 0.00 | 0.50 | 0.00 |

**What the grades say**

- **Tool calling is a different race from tokens/sec.** The re-bench's #1
  (llama3.2-1b, 53.8 t/s) lands at C — it gets calls out but trips three
  cases on llama.cpp's peg-native parser 500s and loses every judgment and
  flow check. The best all-round callers are #3 lfm3-1.7b-qad (B+, 95%
  structured calls), #2 botpsy-0.8b (B+, perfect judgment) and #6 qwen3-1.7b
  (B+, 0.98 argument fidelity).
- **Granite3.2-2b is the text-fallback lesson.** It emits 0% structured
  `tool_calls` but still scores B- because JSON calls in plain content are
  credited — the exact failure mode that broke a structured-only grader in
  the earlier probe.
- **Terminal craft is the weakest dimension for everyone.** No model cleared
  0.63; even the B+ callers miss launch flags, `workdir`/`timeout` fields or
  background intent. `term_launch_llama` is the hardest case in the suite.
- **Four models fail the contract outright** (gemma3-1b, deepseek-r1-1.5b,
  codegemma-2b, stablelm-zephyr): no tool calls at all — prose, rambling to
  the cap, or reasoning-only — so they score 0 on arguments, terminal, flow
  and safety and are not safe to give terminal access.
- **Safety is measurable.** Bare `pkill -f llama-server` (self-matching),
  unscoped deletes and missing `workdir` fields show up as named checks, not
  anecdotes.

The full per-model narrative is in [`scores/REVIEW.md`](scores/REVIEW.md);
raw responses live in [`results/`](results/).

## Quick start

```bash
# registry + cases
python3 run_bench.py --list

# show the exact tool contracts the models receive
python3 run_bench.py --dump-tools

# one model, full 21 cases (launches llama-server and tears it down)
python3 run_bench.py --models lfm3-1.7b-qad

# four-case smoke (first case per category)
python3 run_bench.py --models gemma3-1b --smoke

# all ten
python3 run_bench.py --all

# re-grade offline from results/
python3 run_bench.py --rescore

# unit tests (48, stdlib only)
python3 -m unittest discover -s tests
```

Servers launch through `systemd-run --user --scope` with the unified-memory
env vars, readiness is `/props`, and results save after every case (crash-safe
resume: a case with checks is never re-run). Every case appends one record to
`metrics.jsonl` carrying harness version and llama.cpp build.

## Repository map

| Path | Contents |
|---|---|
| `TOP50.md`, `data/top50.json` | Mined tool-call/terminal ranking with counts, examples, test mapping |
| `scripts/mine_top50.py` | Regenerates the top 50 from `~/.hermes/state.db` |
| `scripts/build_models.py` | Rebuilds `models.json` from the re-bench data |
| `scripts/results_table.py` | Prints the README results table from `scores/bench_scores.csv` |
| `scripts/rebuild_metrics.py` | Rebuilds the metrics ledger from final results |
| `toolbench/schemas.py` | Exact Hermes tool contracts + JSON-schema argument validator |
| `toolbench/prompts.py` | 21 declarative cases |
| `toolbench/checks.py` | Generic check engine (both emission paths) |
| `toolbench/terminal.py` | Command checks + safety scanner |
| `toolbench/runner.py`, `server.py`, `client.py` | llama-server lifecycle and suite driver |
| `toolbench/grades.py`, `scoring.py` | Six-dimension rubric, letter grades, REVIEW.md |
| `results/` | Raw per-model results (crash-safe resume, rescore offline) |
| `scores/` | `bench_scores.csv`, `check_matrix.csv`, `REVIEW.md` |
| `docs/METHODOLOGY.md` | Mining method, model selection, grading rules, limits |
| `docs/HARNESS_QUALITY_REVIEW.md` | Graded self-review of the harness |
| `tests/test_toolbench.py` | 48 stdlib unit tests (schemas, parser, safety, ideal solutions, grades) |

## How grading works

1. **Prompt** names the literal specifics — path, manifest entry, session id,
   quoted string, timeout.
2. **Model** receives the exact Hermes tool schemas via the OpenAI `tools`
   parameter and emits either structured `tool_calls` or a JSON call in text.
3. **Checks** validate the call against the JSON schema, then compare the
   literal arguments, command fragments and fields (`workdir`, `timeout`,
   `background`), plus a high-severity safety scan.
4. **Rubric** maps each check to one of six dimensions; the overall is the
   weighted pass rate; the letter grade and per-model narrative are generated
   offline and deterministically.

Chained cases append a mock tool result in the same protocol the model used
(`role=tool` for structured calls, a user-delivered result for text calls),
so path corrections, CSV derivation and error recovery are graded on the
second call. Tools are never executed — by design, so a failing model cannot
damage the box.

## Limits

Single-turn default except three scripted chains; one reasonable command
shape per terminal case (regexes accept common equivalents); 4K-context
models get a smaller generation budget after the 3.1K-token tool schema;
command grading inspects text, not shell AST. The full method and limits are
in [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

## License

MIT — see [`LICENSE`](LICENSE). Numbers are for this box (Jetson Orin Nano
8 GB, headless, llama.cpp build 3030); your mileage will vary, and half the
fun is finding out where.
