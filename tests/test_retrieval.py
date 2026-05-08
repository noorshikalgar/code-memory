from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.retrieval import format_context_markdown, retrieve_context
from code_memory.scanner import scan_project


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_retrieval_scores_filename_and_symbol_matches(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    scan_project(project)

    context = retrieve_context(project, "Change loadUser in userService", max_lines=80, max_chunks=2)

    assert context["relevant_files"][0]["path"] == "src/userService.ts"
    assert any(symbol["name"] == "loadUser" for symbol in context["relevant_symbols"])
    assert context["budget"]["used_chunk_lines"] <= 80
    assert len(context["relevant_chunks"]) <= 2


def test_context_markdown_is_paste_ready(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    scan_project(project)

    context = retrieve_context(project, "Update SessionService token", max_lines=60, max_chunks=1)
    markdown = format_context_markdown(context)

    assert "# Code Memory Context Pack" in markdown
    assert "## Task" in markdown
    assert "SessionService" in markdown
    assert "## Highly Relevant Code Chunks" in markdown
