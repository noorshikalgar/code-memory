# Agent Guide

Use `code-memory` as a local, paste-friendly project memory layer.

## Recommended Workflow

1. Run `code-memory scan .` before asking a small model to work on the repo.
2. Run `code-memory context "<task>" --format markdown --max-lines 200 --max-chunks 4`.
3. Paste the context pack into the coding model.
4. After completing the task, run:

```bash
code-memory remember --task "<task>" --files "file1,file2" --note "<what changed>"
```

## Local Agent Mode

Set project-local defaults first when you use the same local server repeatedly:

```bash
code-memory config set provider lm-studio
code-memory config set model qwen/qwen3.5-9b
code-memory config set base_url http://localhost:1234/v1
```

Use named sessions for multi-step work:

```bash
code-memory session new auth-refactor
code-memory agent "inspect auth flow"
code-memory session show
```

Sessions are local to `.code-memory/sessions/`. Older events are summarized when the session gets long, keeping recent context plus a compact rolling summary.

For a local model workflow, run:

```bash
code-memory agent "<task>"
```

This retrieves context, sends it to the local model, and prints a proposed unified diff patch. It is a dry run by default.
Agent output is rendered Markdown by default. Use `--format markdown` when stdout should be pasted or redirected cleanly.

The agent can use local tools. Project config defaults to `allow_all: true`, so read, write, and bash tools are enabled unless the user disables them with config or one-run CLI flags.

To apply the model's patch:

```bash
code-memory agent "<task>" --provider ollama --model qwen2.5-coder:7b --apply
```

To use LM Studio:

```bash
code-memory agent "<task>" --provider lm-studio --model local-model --base-url http://localhost:1234/v1
```

If auth is enabled, use `--api-key <key>` or set `LM_STUDIO_API_KEY`.

Use `--test "<command>"` with `--apply` when the project has a reliable test command.
Use `--no-progress` for scripts or logs that need quiet output.

## How To Read Context Packs

Prefer the sections in this order:

- Relevant files
- Relevant symbols
- Summaries
- Highly relevant code chunks
- Project map

The tool intentionally avoids loading the whole repo. If the context pack looks thin, ask for a more specific task or raise `--max-lines` and `--max-chunks`.

## Current Limits

- No embeddings or vector database yet.
- Summaries are static heuristics, not LLM-written.
- Symbol extraction is conservative regex matching.
- Chunk ranking is keyword-based.

These limits are deliberate for the first version: the memory is inspectable, portable, and easy to extend.
