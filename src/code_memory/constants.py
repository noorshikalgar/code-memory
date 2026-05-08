from __future__ import annotations

from pathlib import Path

MEMORY_DIR = ".code-memory"
SUPPORTED_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".py", ".md", ".json"}
IGNORE_DIRS = {"node_modules", ".git", "dist", "build", ".next", ".venv", MEMORY_DIR}
DEFAULT_CHUNK_LINES = 80
DEFAULT_MAX_LINES = 220
DEFAULT_MAX_CHUNKS = 4

INDEX_FILES = {
    "file": "file-index.json",
    "symbol": "symbol-index.json",
    "chunk": "chunk-index.json",
}


def memory_path(project_root: Path) -> Path:
    return project_root / MEMORY_DIR
