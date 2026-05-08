from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .constants import DEFAULT_CHUNK_LINES, IGNORE_DIRS, SUPPORTED_EXTENSIONS
from .storage import ensure_memory, safe_summary_name, write_json
from .summarizer import summarize_file
from .symbols import extract_symbols


def should_ignore(path: Path) -> bool:
    return any(part in IGNORE_DIRS for part in path.parts)


def iter_source_files(project_root: Path) -> list[Path]:
    files: list[Path] = []
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(project_root)
        if should_ignore(relative):
            continue
        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(path)
    return sorted(files)


def chunk_text(relative_path: str, text: str, chunk_lines: int = DEFAULT_CHUNK_LINES) -> list[dict[str, Any]]:
    lines = text.splitlines()
    chunks: list[dict[str, Any]] = []
    if not lines:
        return chunks
    for start in range(0, len(lines), chunk_lines):
        end = min(start + chunk_lines, len(lines))
        chunks.append(
            {
                "path": relative_path,
                "start_line": start + 1,
                "end_line": end,
                "text": "\n".join(lines[start:end]),
            }
        )
    return chunks


def write_chunks(memory: Path, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    chunk_index: list[dict[str, Any]] = []
    chunks_dir = memory / "chunks"
    for number, chunk in enumerate(chunks, start=1):
        safe_file = chunk["path"].replace("\\", "__").replace("/", "__")
        chunk_path = chunks_dir / f"{safe_file}__{chunk['start_line']}-{chunk['end_line']}.md"
        content = (
            f"# {chunk['path']}:{chunk['start_line']}-{chunk['end_line']}\n\n"
            "```text\n"
            f"{chunk['text']}\n"
            "```\n"
        )
        chunk_path.write_text(content, encoding="utf-8")
        chunk_index.append(
            {
                "id": number,
                "chunk_path": str(chunk_path.relative_to(memory.parent)).replace("\\", "/"),
                "path": chunk["path"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"],
                "line_count": chunk["end_line"] - chunk["start_line"] + 1,
                "text": chunk["text"],
            }
        )
    return chunk_index


def build_project_map(file_index: list[dict[str, Any]], symbols: list[dict[str, Any]]) -> str:
    by_ext = Counter(item["extension"] or "[none]" for item in file_index)
    top_dirs = Counter((Path(item["path"]).parts[0] if len(Path(item["path"]).parts) > 1 else ".") for item in file_index)
    lines = [
        "# Project Map",
        "",
        "## Files",
        f"- Total indexed files: {len(file_index)}",
        f"- Total symbols: {len(symbols)}",
        "",
        "## File Types",
    ]
    for ext, count in sorted(by_ext.items()):
        lines.append(f"- `{ext}`: {count}")
    lines.extend(["", "## Top Folders"])
    for folder, count in sorted(top_dirs.items()):
        lines.append(f"- `{folder}`: {count}")
    lines.extend(["", "## Indexed Files"])
    for item in file_index:
        lines.append(f"- `{item['path']}` ({item['line_count']} lines): {item['summary']}")
    return "\n".join(lines) + "\n"


ProgressCallback = Callable[[int, int, str], None]


def scan_project(project_root: Path, progress: ProgressCallback | None = None) -> dict[str, Any]:
    project_root = project_root.resolve()
    memory = ensure_memory(project_root)
    for directory in (memory / "chunks", memory / "summaries"):
        for old_file in directory.glob("*"):
            if old_file.is_file():
                old_file.unlink()

    file_index: list[dict[str, Any]] = []
    symbol_index: list[dict[str, Any]] = []
    all_chunks: list[dict[str, Any]] = []

    source_files = iter_source_files(project_root)
    for index, path in enumerate(source_files, start=1):
        relative_path = str(path.relative_to(project_root)).replace("\\", "/")
        if progress:
            progress(index, len(source_files), relative_path)
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        summary = summarize_file(relative_path, text)
        (memory / "summaries" / safe_summary_name(relative_path)).write_text(summary, encoding="utf-8")

        compact_summary = " ".join(line.strip("- ") for line in summary.splitlines() if line.startswith("- "))[:280]
        file_index.append(
            {
                "path": relative_path,
                "extension": path.suffix.lower(),
                "line_count": len(lines),
                "summary_path": f".code-memory/summaries/{safe_summary_name(relative_path)}",
                "summary": compact_summary,
            }
        )
        symbol_index.extend(extract_symbols(relative_path, text))
        all_chunks.extend(chunk_text(relative_path, text))

    chunk_index = write_chunks(memory, all_chunks)
    write_json(memory / "file-index.json", file_index)
    write_json(memory / "symbol-index.json", symbol_index)
    write_json(memory / "chunk-index.json", chunk_index)
    project_map = build_project_map(file_index, symbol_index)
    (memory / "project-map.md").write_text(project_map, encoding="utf-8")
    return {"files": len(file_index), "symbols": len(symbol_index), "chunks": len(chunk_index), "memory": memory}
