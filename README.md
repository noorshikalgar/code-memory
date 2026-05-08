# code-memory

`code-memory` is a local CLI prototype that helps small coding models work on a project without loading the whole repository into context.

It scans supported files, writes memory into `.code-memory/`, and prints task-focused context packs that can be pasted into Qwen, Codex, Claude, or another local coding model. It does not call an LLM yet.

## Install for Development

```bash
pip install -e ".[dev]"
```

## Usage

```bash
code-memory init
code-memory scan .
code-memory status
code-memory ask "change the user service loader" --max-lines 160 --max-chunks 3
code-memory context "update SessionService token" --format markdown
code-memory scan . --format markdown
code-memory status --format render
code-memory read src/userService.ts
code-memory update-summary src/userService.ts
code-memory remember --task "Refactor loader" --files "src/userService.ts" --note "Simplified user loading"
```

## Config

Save project-local defaults so you do not have to repeat provider flags:

```bash
code-memory config set provider lm-studio
code-memory config set model qwen/qwen3.5-9b
code-memory config set base_url http://localhost:1234/v1
code-memory config view
```

Then run:

```bash
code-memory agent "read agent.py and scanner.py and tell me what they do"
```

Useful config commands:

```bash
code-memory config view --format json
code-memory config path
code-memory config edit
code-memory config unset base_url
```

Config is stored in `.code-memory/config.json`. CLI flags still override config for a single run.

## Sessions

Sessions are project-local named memory threads, similar in spirit to tmux sessions:

```bash
code-memory session new auth-refactor
code-memory session list
code-memory session show
code-memory agent "inspect the auth flow"
```

The active session is stored under `.code-memory/sessions/` and receives each agent task, short result, tool count, and apply/test status. When the session grows, older events are rolled into a compact summary and only recent events stay expanded.

Use a specific session for one run:

```bash
code-memory agent "continue the auth work" --session auth-refactor
```

Other controls:

```bash
code-memory session use auth-refactor
code-memory session summarize
code-memory session clear
```

By default, project config includes `allow_all: true`, which enables local write tools and bash for agent runs. Turn it off if you want stricter behavior:

```bash
code-memory config set allow_all false
```

You can also control tool permissions separately:

```bash
code-memory config set allow_tool_write true
code-memory config set allow_bash true
code-memory config set max_tool_rounds 6
```

## Local Agent Mode

`code-memory agent` connects to a local model server, retrieves a context pack, and asks the model to return a unified diff patch.

Dry-run with Ollama:

```bash
code-memory agent "fix the login redirect bug" --provider ollama --model qwen2.5-coder:7b
```

Agent output defaults to rendered Markdown in the terminal and progress is printed to stderr:

```bash
code-memory agent "fix the login redirect bug"
```

Disable progress for scripts:

```bash
code-memory agent "fix the login redirect bug" --no-progress
```

Use raw Markdown when you want to paste, pipe, or save the output:

```bash
code-memory agent "fix the login redirect bug" --format markdown > agent-run.md
```

Agent mode can call local tools when it needs more information. Read-only tools are enabled by default:

- `list_dir` / `ls`
- `read_file` with `start_line`, `end_line`, or `limit`
- `file_info`
- `search`

Write and shell tools are enabled by default through project config `allow_all: true`. For stricter projects, turn that off:

```bash
code-memory config set allow_all false
```

Write-capable tools:

- `create_file`
- `write_file`
- `append_file`
- `replace_in_file`

Shell-capable tool:

- `bash`

All tool paths are contained inside the project root. CLI flags such as `--no-allow-bash` and `--no-allow-tool-write` can disable permissions for one run.

Apply the returned patch:

```bash
code-memory agent "fix the login redirect bug" --provider ollama --model qwen2.5-coder:7b --apply
```

Apply and run tests:

```bash
code-memory agent "fix the login redirect bug" --apply --test "pytest"
```

Use LM Studio or another OpenAI-compatible local server:

```bash
code-memory agent "add signup validation" --provider lm-studio --model local-model --base-url http://localhost:1234/v1
```

If LM Studio has authentication enabled, pass an API key:

```bash
code-memory agent "add signup validation" --provider lm-studio --model local-model --api-key lm-studio
```

You can also set `LM_STUDIO_API_KEY` or `CODE_MEMORY_API_KEY` instead of passing `--api-key`.

Defaults:

- Ollama URL: `http://localhost:11434`
- LM Studio/OpenAI-compatible URL: `http://localhost:1234/v1`
- Default model: `qwen2.5-coder:7b`

Agent mode is safe by default: it prints the model response and proposed patch without applying it. Use `--apply` when you want `code-memory` to validate and apply the unified diff with `git apply`.

Expected failures such as connection refused, unauthorized local servers, missing endpoints, invalid model responses, bad patches, and failing tests are reported as short `Error:` and `Hint:` messages instead of raw tracebacks.

## CLI Output

Commands that produce reusable context can print raw Markdown or render it in the terminal. Progress indicators go to stderr so raw Markdown can be piped or pasted cleanly.

```bash
code-memory scan . --format markdown > scan.md
code-memory context "fix auth" --format markdown > context.md
code-memory agent "fix auth" --format markdown > agent-run.md
code-memory agent "fix auth" --format render
```

Use `--no-progress` on `scan` and `agent` when running in scripts.

## Storage

The scanner writes plain files under `.code-memory/`:

```text
.code-memory/
  project-map.md
  current-task.md
  decisions.md
  file-index.json
  symbol-index.json
  chunk-index.json
  summaries/
  chunks/
```

## What It Indexes

Supported files:

- `.ts`, `.tsx`, `.js`, `.jsx`
- `.py`
- `.md`
- `.json`

Ignored directories:

- `node_modules`, `.git`, `dist`, `build`, `.next`, `.venv`, `.code-memory`

Symbol extraction is regex-based in this prototype. It detects common JavaScript/TypeScript functions, classes, exports, React components, Angular decorated classes, and Python functions/classes.

## Retrieval

Retrieval uses deterministic keyword scoring:

- exact filename/path matches
- symbol name matches
- folder/path matches
- keyword matches
- summary matches

The context budget prefers files, symbols, and summaries first. Raw chunks are included only when their score is high enough and within `--max-lines` and `--max-chunks`.

## Tests

```bash
pytest
```
