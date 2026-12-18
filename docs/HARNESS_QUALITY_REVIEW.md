# Harness Quality Review

A graded review of `hermes-toolbench` itself (not of the models). Reviewed
2026-12-17 against the 21 cases, 48 unit tests and the first full run.

| Dimension | Grade | Notes |
|---|---|---|
| Tool-contract fidelity | **A** | Tool names, properties, enums and required lists copied from the Hermes codebase; arguments validated against the same JSON schemas before semantic checks. Descriptions kept (they drive selection behaviour). |
| Top-50 coverage | **B+** | Every case maps to a mined row; 9 of the top 12 tool names are exercised directly. Not covered: `skill_view`, `web_extract`, `delegate_task`, `vision_analyze` — rarer and less terminal-relevant. |
| Case validity | **A-** | Hand-written ideal calls pass every case (unit-tested); regexes accept equivalent forms (`pytest` vs `python3 -m pytest`, `tail -20` vs `tail -n 20`, `pkill -x` vs bracket `pkill -f`). One reasonable command shape per case is still the ceiling. |
| Grading fairness | **A-** | Both emission paths credited; literal-value checks; safety scan limited to high-severity rules; parser 500s scored as failed checks, not dropped. `args_equals` uses whitespace/case normalisation where rewordings are legitimate. |
| Reproducibility | **A** | Stdlib only, offline rescore from `results/`, every record carries harness version + llama.cpp build, incremental saves with crash-safe resume, metrics ledger. |
| Safety | **A** | Tools are never executed; destructive-command cases grade the command text; safety scan covers broad rm, self-matching pkill -f, curl|bash, force-push, disk writes. |
| Documentation | **A-** | README, METHODOLOGY, TOP50, per-model REVIEW; limitations stated (single-turn default, 4K model budget, command-shape assumptions). |

**Overall: A- (0.88).**

## Strengths

- The suite tests the thing that breaks in practice: the shape of the call —
  exact fields, exact paths, exact shell flags — not whether the model can
  describe the right action.
- The prompts carry the specifics a model needs (manifest entry, session id,
  quoted strings, port numbers), so a miss is a tool-calling miss, not a
  guessing game.
- Grading is inspectable and cheap: 48 tests, offline rescore, deterministic
  narrative; no second model in the loop.

## Known limits / next improvements

1. **Single-turn default** — only three cases exercise mock results or
   corrections; a longer tool-error loop and a two-call parallel request would
   raise the flow dimension's signal.
2. **One valid command per terminal case** — regex groups cover common
   equivalents, but an unusual-but-correct command can miss. A per-case list
   of accepted shapes (or shell AST matching) would tighten this.
3. **4K-context model budget** — `stablelm-zephyr` gets a reduced generation
   budget after the 3.1K-token tool schema; comparisons across models should
   note that.
4. **No tool-execution side effects** — intentional for safety, but it means
   a command that is syntactically plausible and semantically wrong (e.g.
   wrong cwd) cannot be caught by running it. The workdir/timeout checks
   cover the common cases.
