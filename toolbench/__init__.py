"""hermes-toolbench: tool-calling and terminal-use grading harness

Tests the top 10 models from the November 2026 Jetson Zoo re-bench against the
exact tool contracts the Hermes agent uses in practice: terminal, read_file,
write_file, patch, search_files, execute_code, process_manage, web_search and
todo_list. Every case scores the emitted call - tool name, JSON arguments,
literal values, command construction, safety and sequencing - with no LLM judge.

Design rules carried over from practical-llm-probe and the zoo re-bench:
  - tool schemas are the real Hermes schemas (names, properties, required,
    enums, descriptions), so a model is tested on the contract it would meet
    in production;
  - both emission paths are credited: OpenAI `tool_calls` and JSON tool-call
    text in ordinary content (brace-balanced fallback);
  - argument checks use the literal values the prompt supplies (paths, strings,
    numbers), with contains/regex checks only where rewordings are legitimate;
  - terminal commands are graded structurally (required fragments, required
    flags, workdir/timeout fields, background intent) plus a safety scan;
  - results save after EVERY case (crash-safe resume), metrics.jsonl gets one
    record per case, and every record carries harness version + llama.cpp build;
  - servers launch through systemd-run --user --scope (escapes the Hermes
    worker-scope ~5 GB memcg cap), readiness = /props, GPU release is polled.
"""

HARNESS_NAME = 'hermes-toolbench'
HARNESS_VERSION = '1.0.0'

# Greedy protocol (BFCL-style) with enough room for short reasoning preambles.
SAMPLING_TOOL = {'temperature': 0.0, 'top_k': 1, 'top_p': 1.0,
                 'repeat_penalty': 1.0}

MAX_TOKENS = {
    'toolcall': 2048,   # ample for reasoning preambles (zoo/probe directive)
    'followup': 512,    # short answer after a mock tool result
}

DEFAULT_PORT = 8099
CATEGORIES = ['selection', 'terminal', 'chain', 'judgment']
