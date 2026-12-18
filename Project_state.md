# Project State: hermes-toolbench

> **Last updated:** 2026-12-17
> **Current phase:** maintenance
> **Overall health:** green

## 1. Goal
A deterministic tool-calling and terminal-use benchmark that gives the top 10
Jetson Zoo re-bench models the real Hermes tool contracts and grades the calls
they emit, with a graded quality review.

## 2. Current Status
### Done
- [x] Mined the top 50 Hermes tool calls and terminal commands from `~/.hermes/state.db` (`TOP50.md`, `data/top50.json`, `scripts/mine_top50.py`)
- [x] Top 10 re-bench models selected by mean new-build t/s (`models.json`, `scripts/build_models.py`)
- [x] Exact Hermes tool schemas in `toolbench/schemas.py` + JSON-schema argument validation
- [x] 21 declarative cases across selection / terminal / chain / judgment
- [x] Check engine, terminal safety scanner, six-dimension rubric, letter grades, REVIEW.md writer
- [x] 48 stdlib unit tests passing, including hand-written ideal calls for every case
- [x] llama-server lifecycle via `systemd-run --user --scope`; smoke run verified
- [x] Full 10-model run complete (21 cases each; 2048-token tool budget; codegemma 512; stablelm capped by 4K ctx)
- [x] Graded review generated: lfm3-1.7b-qad B+ 0.849 leads; four models fail the contract
- [x] README results table + key findings filled
- [x] Committed and pushed to `drwjkirkpatrick-web/hermes-toolbench` (main, SHA verified)
- [x] README, METHODOLOGY, LICENSE, Project_state

### In Progress
- none

### Not Started
- [ ] Optional v1.1: longer multi-turn loops, shell AST matching, skill_view/web_extract cases

## 3. Architecture & Key Decisions
| Decision | Rationale | Date |
|---|---|---|
| Test top 10 by re-bench mean t/s | The re-bench's only ranking metric; data-driven from comparison.csv | 2026-12-17 |
| Credit structured and text-fallback calls | BFCL v1 lesson: structured-only grader scored a 90% model at 1.9% | 2026-12-17 |
| 2048-token tool budget | Thinking models burn reasoning before the call (practical-llm-probe directive) | 2026-12-17 |
| Grade the call, never execute it | A failing model cannot damage the box; tests stay pure protocol | 2026-12-17 |
| Six-dimension letter rubric | "Graded quality review" needed more than a pass rate | 2026-12-17 |
| pkill accepts bracket or no -f | `pkill -x llama-server` is safe too; only bare `pkill -f` self-matches | 2026-12-17 |

## 4. Blockers & Risks
- 4K-context `stablelm-zephyr` gets a small generation budget after the 3.1K-token tool schema; recorded in results as a limitation.
- llama.cpp returns HTTP 500 "peg-native format" on some malformed tool calls; counted as a failed case (`request_error`), not dropped.

## 5. Next Step
Optional v1.1 backlog: longer multi-turn loops, shell AST matching, skill_view/web_extract cases.

## 6. Environment & Tooling Notes
- Runtime: `/usr/bin/python3.10`, stdlib only
- llama.cpp: `~/llama.cpp/build/bin/llama-server` (build 3030, e2dd959d)
- Model sources: `~/models/new-zoo/` per `models.json`
- Run: `python3 run_bench.py --all` (port 8099)
- Skill used: project-state-management, github-workflows

## 7. Recent Session Log
- 2026-12-17: Built harness, mined TOP50, 48 tests green, smoke run; full 10-model run completed (lfm3-1.7b-qad B+ 0.849; four F models); results in README/REVIEW.

## 8. References
- Method: `docs/METHODOLOGY.md`
- Self-review: `docs/HARNESS_QUALITY_REVIEW.md`
- Re-bench: `~/projects/jetson-zoo-rebench-202611`
- Probe precedent: `~/projects/practical-llm-probe`
