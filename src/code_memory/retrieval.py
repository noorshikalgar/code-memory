from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .constants import DEFAULT_MAX_CHUNKS, DEFAULT_MAX_LINES, MEMORY_DIR
from .storage import ensure_memory, read_json, safe_summary_name


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z0-9_./-]+", text) if len(token) > 1]


def score_file(task: str, item: dict[str, Any], symbols: list[dict[str, Any]]) -> int:
    task_lower = task.lower()
    tokens = tokenize(task)
    path = item["path"].lower()
    filename = Path(path).name
    summary = item.get("summary", "").lower()
    score = 0

    if filename in task_lower:
        score += 80
    if path in task_lower:
        score += 100
    for part in Path(path).parts:
        if part.lower() in tokens:
            score += 16
    for token in tokens:
        if token in filename:
            score += 24
        if token in path:
            score += 10
        if token in summary:
            score += 8
    for symbol in symbols:
        if symbol["path"] != item["path"]:
            continue
        symbol_name = symbol["name"].lower()
        if symbol_name in task_lower:
            score += 70
        elif any(token in symbol_name for token in tokens):
            score += 18
    return score


def score_symbol(task: str, symbol: dict[str, Any]) -> int:
    task_lower = task.lower()
    tokens = tokenize(task)
    name = symbol["name"].lower()
    path = symbol["path"].lower()
    score = 0
    if name in task_lower:
        score += 100
    for token in tokens:
        if token in name:
            score += 24
        if token in path:
            score += 8
    return score


def score_chunk(task: str, chunk: dict[str, Any], file_score: int) -> int:
    tokens = tokenize(task)
    text = chunk.get("text", "").lower()
    path = chunk["path"].lower()
    score = file_score // 3
    for token in tokens:
        if token in path:
            score += 10
        score += min(text.count(token), 5) * 6
    return score


def retrieve_context(
    project_root: Path,
    task: str,
    max_lines: int = DEFAULT_MAX_LINES,
    max_chunks: int = DEFAULT_MAX_CHUNKS,
) -> dict[str, Any]:
    memory = ensure_memory(project_root)
    files = read_json(memory / "file-index.json", [])
    symbols = read_json(memory / "symbol-index.json", [])
    chunks = read_json(memory / "chunk-index.json", [])
    file_scores = {item["path"]: score_file(task, item, symbols) for item in files}

    ranked_files = sorted(files, key=lambda item: (file_scores[item["path"]], -item["line_count"], item["path"]), reverse=True)
    relevant_files = [item | {"score": file_scores[item["path"]]} for item in ranked_files if file_scores[item["path"]] > 0][:8]
    if not relevant_files:
        relevant_files = [item | {"score": 0} for item in ranked_files[:5]]

    ranked_symbols = sorted(symbols, key=lambda item: (score_symbol(task, item), item["path"], item["line"]), reverse=True)
    relevant_symbols = [item | {"score": score_symbol(task, item)} for item in ranked_symbols if score_symbol(task, item) > 0][:12]

    summary_paths = [memory / "summaries" / safe_summary_name(item["path"]) for item in relevant_files[:5]]
    summaries = []
    for path in summary_paths:
        if path.exists():
            summaries.append(path.read_text(encoding="utf-8").strip())

    ranked_chunks = sorted(
        chunks,
        key=lambda item: score_chunk(task, item, file_scores.get(item["path"], 0)),
        reverse=True,
    )
    relevant_chunks: list[dict[str, Any]] = []
    used_lines = 0
    for chunk in ranked_chunks:
        chunk_score = score_chunk(task, chunk, file_scores.get(chunk["path"], 0))
        if chunk_score < 20:
            continue
        if len(relevant_chunks) >= max_chunks:
            break
        if used_lines + chunk["line_count"] > max_lines:
            continue
        relevant_chunks.append(chunk | {"score": chunk_score})
        used_lines += chunk["line_count"]

    return {
        "task": task,
        "project_map": (memory / "project-map.md").read_text(encoding="utf-8") if (memory / "project-map.md").exists() else "",
        "relevant_files": relevant_files,
        "relevant_symbols": relevant_symbols,
        "summaries": summaries,
        "relevant_chunks": relevant_chunks,
        "budget": {"max_lines": max_lines, "max_chunks": max_chunks, "used_chunk_lines": used_lines},
        "memory_dir": str(project_root / MEMORY_DIR),
    }


def format_context_markdown(context: dict[str, Any]) -> str:
    lines = [
        "# Code Memory Context Pack",
        "",
        "## Task",
        context["task"],
        "",
        "## Context Budget",
        f"- Max raw code lines: {context['budget']['max_lines']}",
        f"- Max chunks: {context['budget']['max_chunks']}",
        f"- Used raw code lines: {context['budget']['used_chunk_lines']}",
        "",
        "## Relevant Files",
    ]
    for item in context["relevant_files"]:
        lines.append(f"- `{item['path']}` score={item['score']} lines={item['line_count']} - {item.get('summary', '')}")

    lines.extend(["", "## Relevant Symbols"])
    for symbol in context["relevant_symbols"]:
        lines.append(f"- `{symbol['name']}` ({symbol['type']}) in `{symbol['path']}:{symbol['line']}` score={symbol['score']}")

    lines.extend(["", "## Summaries"])
    lines.extend(context["summaries"] or ["No summaries selected."])

    lines.extend(["", "## Highly Relevant Code Chunks"])
    if not context["relevant_chunks"]:
        lines.append("No raw code chunks met the relevance threshold.")
    for chunk in context["relevant_chunks"]:
        lines.extend(
            [
                f"### `{chunk['path']}:{chunk['start_line']}-{chunk['end_line']}` score={chunk['score']}",
                "",
                "```text",
                chunk["text"],
                "```",
                "",
            ]
        )

    lines.extend(["", "## Project Map", context["project_map"].strip()])
    return "\n".join(lines).rstrip() + "\n"
