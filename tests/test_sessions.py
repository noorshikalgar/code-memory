from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.cli import main
from code_memory.llm import LocalProvider
from code_memory.sessions import append_event, load_session, session_context


class DummyProvider(LocalProvider):
    def complete(self, messages):
        return "Session-aware response."


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_session_new_list_show(tmp_path: Path, monkeypatch, capsys) -> None:
    project = copy_fixture(tmp_path)
    monkeypatch.chdir(project)

    assert main(["session", "new", "feature/auth"]) == 0
    assert main(["session", "list", "--format", "markdown"]) == 0
    assert main(["session", "show", "--format", "markdown"]) == 0
    captured = capsys.readouterr()

    assert "feature-auth" in captured.out
    assert "Active Session" in captured.out


def test_agent_records_active_session(tmp_path: Path, monkeypatch, capsys) -> None:
    project = copy_fixture(tmp_path)
    monkeypatch.chdir(project)
    monkeypatch.setattr("code_memory.cli.build_provider", lambda *args: DummyProvider())

    assert main(["session", "new", "work"]) == 0
    capsys.readouterr()
    assert main(["agent", "explain tools", "--no-progress", "--format", "markdown"]) == 0

    data = load_session(project, "work")
    assert data["events"][0]["task"] == "explain tools"
    assert "Session-aware response." in data["events"][0]["response"]


def test_session_rolls_old_events_into_summary(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    from code_memory.sessions import create_session

    create_session(project, "rollup")

    for index in range(14):
        append_event(project, "rollup", {"task": f"task {index}", "response": f"response {index}"})

    data = load_session(project, "rollup")
    assert len(data["events"]) <= 5
    assert "task 0" in data["summary"]
    assert "task 13" in session_context(project, "rollup")
