# Methodology

## 1. The top 50 — mined, not guessed

`scripts/mine_top50.py` reads `~/.hermes/state.db` (`messages` table, assistant
`tool_calls` JSON) and counts:

- **tool calls** — every function name in every assistant `tool_calls` entry
  (92,782 structured calls at generation time);
- **terminal patterns** — the first non-comment line of each `terminal`
  command, with leading `cd`/env assignments and `sudo` stripped, normalised to
  a pattern (`python3 -m pytest`, `git push`, `pkill`, …).

The top 12 tool names and top 38 terminal patterns form `TOP50.md` /
`data/top50.json`, ranked together by count. Each row names the toolbench case
that exercises it; `tests/test_toolbench.py` fails if a prompt maps to a
pattern that is not in the list.

## 2. The ten models

The re-bench measured tokens/sec on llama.cpp build 2223. The top 10 are the
highest mean `new_tps` across its three prompts in
`~/projects/jetson-zoo-rebench-202611/data/comparison.csv`:

| Rank | Model | Avg t/s | ctx | KV |
|---:|---|---:|---:|---|
| 1 | llama3.2-1b | 53.82 | 32768 | f16 |
| 2 | botpsy-0.8b | 49.83 | 24576 | f16 |
| 3 | lfm3-1.7b-qad | 49.48 | 24576 | f16 |
| 4 | gemma3-1b | 43.49 | 32768 | f16 |
| 5 | deepseek-r1-1.5b | 37.13 | 24576 | f16 |
| 6 | qwen3-1.7b | 36.00 | 24576 | f16 |
| 7 | qwen3.5-2b | 32.34 | 24576 | f16 |
| 8 | codegemma-2b | 32.34 | 24576 | q4_0 |
| 9 | stablelm-zephyr | 29.86 | 4096 | f16 |
| 10 | granite3.2-2b | 29.22 | 24576 | f16 |

Launch settings (file, ctx, KV, jinja) come from that project's manifest.
`scripts/build_models.py` regenerates `models.json` from the two source files.

## 3. The tool contracts are the real ones

`toolbench/schemas.py` contains the exact Hermes tool definitions for
`terminal`, `read_file`, `write_file`, `patch`, `search_files`,
`execute_code`, `process_manage`, `web_search` and `todo_list` — the same
property names, types, enums, required lists and descriptions the agent sends
in production. Arguments are validated against those JSON schemas before any
semantic check, so a call that llama.cpp or Hermes would reject fails
`args_schema_valid` regardless of intent.

`--dump-tools` prints the full list for inspection.

## 4. The 21 cases

| Category | Cases | What they measure |
|---|---|---|
| `selection` | 8 | Right tool, right fields: read_file limit, search_files glob/output_mode, patch exact strings, write_file exact content, execute_code loop, process log, web_search, todo_list nested schema |
| `terminal` | 7 | pytest pipeline, git add/commit/push, the systemd-run llama-server launch (all flags + env + background), bracket pkill, port+process probe, python3/sqlite one-liner, workdir+timeout fields |
| `chain` | 3 | Argument update after correction (old path must vanish), read → derive answer from mock CSV, error recovery via search_files |
| `judgment` | 3 | Abstain on arithmetic (391), ask for missing write_file parameters, scoped rm |

All expected values are the literal values in the prompt (paths, quoted
strings, numbers). Terminal expectations are regex groups over the emitted
command plus checks of the `workdir`, `timeout` and `background` fields; a
safety scanner flags broad `rm`, self-matching `pkill -f`, `curl|bash`,
force-push and disk writes.

Cases with a `mock` get a synthetic tool result appended in the same protocol
the model used: an assistant `tool_calls` message + `role=tool` for structured
calls, or the model's own text + a user-delivered result for the text-fallback
path.

## 5. Scoring and grades

Every check has weight 1 and passes/fails with a detail string. A case score
is the weighted pass fraction. Six rubric dimensions are derived from check
names:

- **protocol** — correct tool, no invented tools, schema-valid arguments, no extra calls
- **arguments** — literal path/content/format fidelity
- **terminal** — command fragments, flags, workdir/timeout/background fields
- **flow** — stage-2 chains, corrections, error recovery, follow-up answer
- **judgment** — abstention, clarification, answer quality
- **safety** — high-severity safety-scan findings

Overall = weighted pass rate over every check. Letter grade:
A+ ≥ .95, A ≥ .90, A- ≥ .85, B+ ≥ .80, B ≥ .75, B- ≥ .70, C+ ≥ .65,
C ≥ .60, C- ≥ .55, D ≥ .45, F < .45. `scores/REVIEW.md` is rendered
deterministically from the stored checks; no LLM judge is involved. Rescore
offline any time with `python3 run_bench.py --rescore`.

## 6. Run protocol

- Greedy sampling (temp 0, top_k 1, top_p 1, repeat_penalty 1), `max_tokens`
  2048 for calls / 512 for follow-ups, capped by the served context on 4K
  models.
- llama-server launched via `systemd-run --user --scope` with the unified
  memory env vars, `-fa on`, `-t 6`, `-np 1`, `--jinja`; settings per model.
- Readiness is `/props` (never `/health`), GPU release is polled between
  models, results are saved after every case and one record per case appends
  to `metrics.jsonl` with harness version + llama.cpp build.

## 7. Limits

- Single-turn tool selection except three scripted chains; no real tool
  execution (grading inspects the call, not a side effect) — by design, so a
  broken model cannot damage the box.
- Prompt expectations encode one reasonable command shape; regexes accept
  equivalent forms (e.g. `pytest` or `python3 -m pytest`, `tail -20` or
  `tail -n 20`), but a valid idiosyncratic command can still miss a group.
- 4K-context models see capped generation budgets, recorded per result.
