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
