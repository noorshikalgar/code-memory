from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.cli import main
from code_memory.ui import Console


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_scan_markdown_output_keeps_progress_on_stderr(tmp_path: Path, capsys) -> None:
    project = copy_fixture(tmp_path)

    code = main(["scan", str(project), "--format", "markdown"])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.startswith("# Scan Complete")
    assert "| Files |" in captured.out
    assert "[....] Scanning project" in captured.err
    assert "[done] Scanning project" in captured.err


def test_scan_can_disable_progress(tmp_path: Path, capsys) -> None:
    project = copy_fixture(tmp_path)

    code = main(["scan", str(project), "--format", "markdown", "--no-progress"])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.startswith("# Scan Complete")
    assert captured.err == ""


def test_status_render_output_is_not_raw_markdown(capsys) -> None:
    code = main(["status", "--format", "render"])
    captured = capsys.readouterr()

    assert code == 0
    assert "code-memory status" in captured.out
    assert "| Field | Value |" not in captured.out


def test_progress_step_marks_keyboard_interrupt_as_cancelled(capsys) -> None:
    console = Console()

    try:
        with console.step("Long task"):
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass

    captured = capsys.readouterr()
    assert "[stop] Long task cancelled" in captured.err
    assert "[fail]" not in captured.err
