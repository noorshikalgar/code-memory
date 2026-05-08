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
code-memory read src/userService.ts
code-memory update-summary src/userService.ts
code-memory remember --task "Refactor loader" --files "src/userService.ts" --note "Simplified user loading"
```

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
