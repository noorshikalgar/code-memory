from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.scanner import scan_project
from code_memory.storage import read_json


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_scan_creates_indexes_and_summaries(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    result = scan_project(project)
    memory = project / ".code-memory"

    assert result["files"] >= 5
    assert (memory / "project-map.md").exists()
    assert (memory / "file-index.json").exists()
    assert (memory / "summaries" / "src__App.tsx.md").exists()

    files = read_json(memory / "file-index.json", [])
    assert any(item["path"] == "src/App.tsx" for item in files)


def test_scan_extracts_symbols(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    scan_project(project)
    symbols = read_json(project / ".code-memory" / "symbol-index.json", [])
    names = {symbol["name"] for symbol in symbols}

    assert {"App", "UserBadge", "loadUser", "UserRepository", "BuildPlanner", "normalize_task", "SessionService"} <= names


def test_scan_chunks_files(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    large = project / "src" / "large.ts"
    large.write_text("\n".join(f"export const value{i} = {i};" for i in range(170)), encoding="utf-8")

    scan_project(project)
    chunks = read_json(project / ".code-memory" / "chunk-index.json", [])
    large_chunks = [chunk for chunk in chunks if chunk["path"] == "src/large.ts"]

    assert len(large_chunks) == 3
    assert large_chunks[0]["start_line"] == 1
    assert large_chunks[-1]["end_line"] == 170
