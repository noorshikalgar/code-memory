from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constants import INDEX_FILES, MEMORY_DIR


def ensure_memory(project_root: Path) -> Path:
    memory = project_root / MEMORY_DIR
    (memory / "summaries").mkdir(parents=True, exist_ok=True)
    (memory / "chunks").mkdir(parents=True, exist_ok=True)
    for name in ("project-map.md", "current-task.md", "decisions.md"):
        path = memory / name
        if not path.exists():
            title = name.removesuffix(".md").replace("-", " ").title()
            path.write_text(f"# {title}\n\n", encoding="utf-8")
    for filename in INDEX_FILES.values():
        path = memory / filename
        if not path.exists():
            path.write_text("[]\n", encoding="utf-8")
    return memory


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (candidate / MEMORY_DIR).exists():
            return candidate
    return current


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def safe_summary_name(relative_path: str) -> str:
    return relative_path.replace("\\", "__").replace("/", "__") + ".md"


def append_markdown(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    separator = "" if existing.endswith("\n") else "\n"
    path.write_text(existing + separator + text.rstrip() + "\n", encoding="utf-8")
