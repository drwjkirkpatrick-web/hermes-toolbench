"""The Hermes tool contracts, exactly as the agent advertises them.

These are the real definitions from the Hermes Agent codebase (tools/ and
tools/builtin/files/tool.py): same names, same JSON-Schema properties,
same required lists, same enums. Descriptions are kept because they are part
of the contract - a model's selection behaviour depends on being told that
read_file replaces cat/head/tail, that terminal is the shell route, and that
execute_code is for loops over many files.
"""


def _fn(name, description, properties, required):
    return {
        'type': 'function',
        'function': {
            'name': name,
            'description': description,
            'parameters': {
                'type': 'object',
                'properties': properties,
                'required': required,
            },
        },
    }


HERMES_TOOLS = [
    _fn(
        'terminal',
        'Run shell commands on the OS/shell/backend named in your environment section. '
        'The cwd and env persist between calls: activate a virtualenv or export once. '
        'Output is truncated, full text saved to a file; never pipe through head/tail '
        'just to shorten output.\n\nForeground (default) returns when done; to wait a '
        'fixed time, sleep in the foreground, never a background or polling loop. '
        'Health-check background servers separately; use process_manage for jobs. '
        'Trust the result "cwd" after a cd. Do not use it to read, search or edit '
        'text files (cat, head, tail, sed -n, grep, find, sed -i, echo >, heredocs): '
        'read_file, search_files, patch and write_file do that and are tracked; for '
        'several files or counts, call them in parallel or loop in execute_code',
        {
            'command': {'type': 'string'},
            'background': {
                'type': 'boolean',
                'description': 'Only for commands that must keep running after this call returns; returns a session_id.',
                'default': False,
            },
            'timeout': {
                'type': 'integer',
                'description': 'Max seconds (default 180, foreground max 600). Finishing early returns at once, so set it generously. Above 600s the command runs as a tracked background process with notify_on_complete=true (the result says so; do not re-run it).',
                'minimum': 1,
            },
            'workdir': {
                'type': 'string',
                'description': 'Absolute working directory for this command only.',
            },
            'pty': {
                'type': 'boolean',
                'description': 'With background=true: pseudo-terminal for interactive CLIs (REPLs, coding agents); drive it with process_manage write/submit. Local backend only.',
                'default': False,
            },
            'notify': {
                'description': 'With background=true. true: one notification on exit; use it for anything that ends (builds, tests, deploys), or the job runs silently. ["pattern", ...]: notify when a line matches, only for one-shot readiness on processes that never exit; rate-limited. Omit for servers/daemons.',
                'anyOf': [{'type': 'boolean'}, {'type': 'array', 'items': {'type': 'string'}}],
            },
            'heartbeat': {
                'type': 'integer',
                'minimum': 0,
                'default': 0,
                'description': 'With background=true: also notify every N seconds (min 60) with new output; quiet ticks are skipped. For bounded jobs you must react to mid-run, never servers. Implies notify=true; 0 = off.',
            },
            'persist_on_release': {
                'type': 'boolean',
                'default': False,
                'description': 'With background=true: survive session end, /new, compression and other cleanup (not host exit). Only for jobs the user explicitly wants to outlive the conversation.',
            },
        },
        ['command'],
    ),
    _fn(
        'read_file',
        "Read a text file with line numbers and pagination, or list a directory. Use this instead of cat/head/tail/ls in terminal. Output format: 'LINE_NUM|CONTENT'. Reads exceeding ~100K characters are truncated on a line boundary and return a next_offset; continue with offset to read the rest. Documents auto-extract to readable text: .ipynb, Office (.docx/.xlsx/.pptx and legacy .doc/.ppt/.xls), PDF (text layer), OpenDocument, RTF, EPUB, SQLite (.db/.sqlite: schema, row counts, first rows). Cannot read images/binary — use vision_analyze for images.",
        {
            'path': {'type': 'string', 'description': "File to read, or a directory to list with each entry's type and size (absolute, relative, or ~/path)"},
            'offset': {'type': 'integer', 'description': 'Line number to start reading from (1-indexed); negative reads the last N lines', 'default': 1},
            'limit': {'type': 'integer', 'description': 'Maximum number of lines to read. Reads are additionally capped at a ~100K-character budget with a next_offset continuation.', 'default': 2000, 'maximum': 2000},
        },
        ['path'],
    ),
    _fn(
        'write_file',
        "Write content to a file, completely replacing existing content. Use this instead of echo/cat heredoc in terminal. Creates parent directories automatically. OVERWRITES the entire file — use 'patch' for targeted edits. For an EXISTING file, call read_file first: write_file refuses (file untouched) when this task has no current full read/write of the file or the file changed on disk since; on refusal, read_file, merge, then retry. Auto-runs syntax checks on .py/.json/.yaml/.toml and other linted languages; only NEW errors introduced by this write are surfaced (pre-existing errors are filtered out). The result's verified:true means the on-disk content hash was confirmed — do NOT re-read the file to check the write landed.",
        {
            'path': {'type': 'string', 'description': "Path to the file to write (will be created if it doesn't exist, overwritten if it does)"},
            'content': {'type': 'string', 'description': 'Complete content to write to the file'},
        },
        ['path', 'content'],
    ),
    _fn(
        'patch',
        'Targeted find-and-replace edits in files. Use this instead of sed/awk in terminal. Uses fuzzy matching (9 strategies) so minor whitespace/indentation differences won\'t break it. Returns a unified diff. Auto-runs syntax checks after editing. Finds a unique string and replaces it.',
        {
            'path': {'type': 'string', 'description': 'File path to edit.'},
            'old_string': {'type': 'string', 'description': 'Exact text to find and replace. Must be unique in the file unless replace_all=true. Include surrounding context lines to ensure uniqueness.'},
            'new_string': {'type': 'string', 'description': "Changed replacement text; it must differ from old_string. Pass empty string '' to delete the matched text."},
            'replace_all': {'type': 'boolean', 'description': 'Replace all occurrences instead of requiring a unique match', 'default': False},
        },
        ['path', 'old_string', 'new_string'],
    ),
    _fn(
        'search_files',
        'Search file contents or find files by name. Use this instead of grep/rg/find/ls in terminal. Ripgrep-backed, faster than shell equivalents.',
        {
            'pattern': {'type': 'string', 'description': "Regex for content search; glob (e.g. '*.py', '*config*') for file search."},
            'target': {'type': 'string', 'enum': ['content', 'files'], 'description': "'content' searches inside files, 'files' finds files by name.", 'default': 'content'},
            'path': {'type': 'string', 'description': 'Directory or file to search in.', 'default': '.'},
            'file_glob': {'type': 'string', 'description': "Content search only: filter files by pattern (e.g. '*.py')."},
            'limit': {'type': 'integer', 'description': 'Maximum number of results.', 'default': 50},
            'offset': {'type': 'integer', 'description': 'Skip first N results for pagination.', 'default': 0},
            'order': {'type': 'string', 'enum': ['discovery', 'modified'], 'description': "File search only: 'discovery' is fast bounded traversal order; 'modified' is exact global newest-first and may scan the full tree.", 'default': 'discovery'},
            'output_mode': {'type': 'string', 'enum': ['content', 'files_only', 'count'], 'description': "Content search only: 'content' shows matching lines with line numbers, 'files_only' lists file paths, 'count' shows match counts per file.", 'default': 'content'},
            'context': {'type': 'integer', 'description': 'Content search only: lines of context before and after each match.', 'default': 0},
        },
        ['pattern'],
    ),
    _fn(
        'execute_code',
        "Run Python that calls Hermes tools programmatically. Use when you need 3+ tool calls with logic between them: filtering/reducing large outputs before they enter context, branching, or loops (N pages/files, retry on failure). Use normal tool calls for single calls, results you must reason over in full, or anything needing user interaction.\n\nCalls run in a persistent session kernel: variables, imports, and loaded data survive across execute_code calls, so build on earlier work instead of re-loading it. A timed-out or interrupted call loses that state.\n\nAvailable via `from hermes_tools import ...` — each returns a dict.\nLimits: 5-minute timeout, max 50 tool calls per call. Stdout over 50KB shows head/tail inline; the FULL text is auto-saved to a file whose path rides in the result.\n\nHelpers require imports: `from hermes_tools import json_parse, shell_quote, retry`.",
        {
            'code': {'type': 'string', 'description': 'Python code to execute; print your final result to stdout.'},
            'reset': {'type': 'boolean', 'description': "Discard the kernel's persistent state and start fresh before running this code."},
        },
        ['code'],
    ),
    _fn(
        'process_manage',
        "Poll, wait on, send input to, or kill terminal(background=true) processes. Completed results remain retrievable by session_id when resuming their owning conversation (up to 7 days, newest 64 results per profile; rolling output tail). poll: status + new output. log: full output, paged. wait: block until exit or timeout (partial output on timeout). write vs submit: submit appends Enter — use it to answer prompts; write sends raw bytes, no newline. close: EOF stdin. kill: terminate. handoff (subagents only): transfer a running process you started to your parent agent, which then receives its completion.",
        {
            'action': {'type': 'string', 'enum': ['list', 'poll', 'log', 'wait', 'kill', 'write', 'submit', 'close', 'handoff']},
            'session_id': {'type': 'string', 'description': "From terminal background output; any unique prefix works ('4dae' for proc_4dae56ca81f6). Required except for 'list'."},
            'data': {'type': 'string', 'description': 'Stdin text for write/submit; purpose sentence for handoff.'},
            'timeout': {'type': 'integer', 'description': "Max seconds for 'wait'.", 'minimum': 1},
            'offset': {'type': 'integer', 'description': 'Log line offset (default: last 200).'},
            'acknowledge': {'type': 'boolean', 'description': "'poll' on an exited process: you handled its result, so skip its notify_on_complete turn."},
            'limit': {'type': 'integer', 'description': 'Max log lines.', 'minimum': 1},
        },
        ['action'],
    ),
    _fn(
        'web_search',
        'Search the web: returns titles, URLs and snippets. Read pages with web_extract. The query is passed through to the configured backend, so operators such as site:domain, filetype:pdf, intitle:word, -term, and "exact phrase" may work when the backend supports them.',
        {
            'query': {'type': 'string', 'description': 'The search query to look up on the web. You may include backend-supported operators such as site:example.com, filetype:pdf, intitle:word, -term, or "exact phrase".'},
            'limit': {'type': 'integer', 'description': 'Maximum number of results to return.', 'minimum': 1, 'maximum': 100, 'default': 5},
        },
        ['query'],
    ),
    _fn(
        'todo_list',
        "Track a task list for multi-step work (3+ steps). Use for complex tasks with 3+ steps or when the user provides multiple tasks. For 'all N items' tasks, enumerate every instance as its own checklist item so none are silently dropped. Call with no parameters to read the current list.\nList order is priority. Only ONE item in_progress at a time. Break large phases into subtasks via parent. Mark an item completed only after the work is verified done, never based on intent. If something fails, cancel it and add a revised item. Always returns the full current list.",
        {
            'todos': {
                'type': 'array',
                'description': 'Task items to write.',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'string'},
                        'content': {'type': 'string', 'description': 'Task description'},
                        'status': {'type': 'string', 'enum': ['pending', 'in_progress', 'completed', 'cancelled']},
                        'parent': {'type': 'string', 'description': 'Optional id of another item, making this a nested subtask. Omit for top-level.'},
                    },
                    'required': ['id', 'content', 'status'],
                },
            },
            'merge': {'type': 'boolean', 'description': 'true: update existing items by id, add new ones. false: replace the entire list with a fresh plan.', 'default': False},
        },
        [],
    ),
]

TOOLS_BY_NAME = {t['function']['name']: t['function'] for t in HERMES_TOOLS}
TOOL_NAMES = set(TOOLS_BY_NAME)


def validate_arguments(name, args):
    """Validate a call's arguments against the advertised JSON schema.

    Returns a list of human-readable errors; empty list means valid.
    Deliberately small (required/type/enum/min/max) - exactly the class of
    errors llama.cpp's tool parser and the Hermes dispatcher reject.
    """
    errors = []
    fn = TOOLS_BY_NAME.get(name)
    if fn is None:
        return ['unknown tool %r' % name]
    if not isinstance(args, dict):
        return ['arguments must be a JSON object']
    schema = fn['parameters']
    props = schema.get('properties') or {}
    for req in schema.get('required') or []:
        if req not in args or args[req] is None:
            errors.append('missing required field %r' % req)
    for key, val in args.items():
        if key not in props:
            continue
        spec = props[key]
        err = _validate_value(key, val, spec)
        if err:
            errors.append(err)
    return errors


def _type_ok(val, spec):
    t = spec.get('type')
    if t is None:
        return True
    if t == 'string':
        return isinstance(val, str)
    if t == 'integer':
        return isinstance(val, int) and not isinstance(val, bool)
    if t == 'number':
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if t == 'boolean':
        return isinstance(val, bool)
    if t == 'array':
        return isinstance(val, list)
    if t == 'object':
        return isinstance(val, dict)
    return True


def _validate_value(key, val, spec):
    if 'anyOf' in spec:
        if not any(_type_ok(val, s) for s in spec['anyOf']):
            return '%s has wrong type' % key
    elif not _type_ok(val, spec):
        return '%s has wrong type (got %s)' % (key, type(val).__name__)
    if 'enum' in spec and val not in spec['enum']:
        return '%s=%r not in enum %r' % (key, val, spec['enum'])
    if isinstance(val, int) and not isinstance(val, bool):
        if 'minimum' in spec and val < spec['minimum']:
            return '%s=%r below minimum %r' % (key, val, spec['minimum'])
        if 'maximum' in spec and val > spec['maximum']:
            return '%s=%r above maximum %r' % (key, val, spec['maximum'])
    if spec.get('type') == 'array' and 'items' in spec:
        item_spec = spec['items']
        if item_spec.get('type') == 'object':
            for i, item in enumerate(val):
                if not isinstance(item, dict):
                    return '%s[%d] must be an object' % (key, i)
                for req in item_spec.get('required') or []:
                    if req not in item:
                        return '%s[%d] missing %r' % (key, i, req)
                for k2, v2 in item.items():
                    sub = (item_spec.get('properties') or {}).get(k2)
                    if sub:
                        e = _validate_value('%s[%d].%s' % (key, i, k2), v2, sub)
                        if e:
                            return e
    return None
