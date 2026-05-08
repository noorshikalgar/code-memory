from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from code_memory.tools import ToolError, ToolSettings, execute_tool


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_read_file_supports_line_ranges(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)

    result = execute_tool(project, {"tool": "read_file", "args": {"path": "src/tools.py", "start_line": 1, "end_line": 3}}, ToolSettings())

    assert result["ok"]
    assert "1: class BuildPlanner:" in result["output"]
    assert "3:" in result["output"]
    assert "4:" not in result["output"]


def test_list_dir_and_search(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)

    listing = execute_tool(project, {"tool": "list_dir", "args": {"path": "src"}}, ToolSettings())
    search = execute_tool(project, {"tool": "search", "args": {"query": "SessionService", "path": "src"}}, ToolSettings())

    assert "src/App.tsx" in listing["output"]
    assert "src/app.service.ts" in search["output"]


def test_write_tools_require_opt_in(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)

    with pytest.raises(ToolError):
        execute_tool(project, {"tool": "write_file", "args": {"path": "new.md", "content": "hi"}}, ToolSettings())

    result = execute_tool(
        project,
        {"tool": "write_file", "args": {"path": "new.md", "content": "hi"}},
        ToolSettings(allow_write=True),
    )

    assert result["ok"]
    assert (project / "new.md").read_text(encoding="utf-8") == "hi"


def test_tools_refuse_paths_outside_project(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)

    with pytest.raises(ToolError):
        execute_tool(project, {"tool": "read_file", "args": {"path": "../outside.txt"}}, ToolSettings())
