from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.cli import main
from code_memory.llm import LocalProvider


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


class DummyProvider(LocalProvider):
    def complete(self, messages):
        return "Configured provider response."


def test_config_set_and_view(tmp_path: Path, monkeypatch, capsys) -> None:
    project = copy_fixture(tmp_path)
    monkeypatch.chdir(project)

    assert main(["config", "set", "provider", "lm-studio"]) == 0
    assert main(["config", "set", "model", "qwen/qwen3.5-9b"]) == 0
    assert main(["config", "set", "base_url", "http://localhost:1234/v1"]) == 0
    assert main(["config", "view", "--format", "json"]) == 0
    captured = capsys.readouterr()

    assert '"provider": "lm-studio"' in captured.out
    assert '"model": "qwen/qwen3.5-9b"' in captured.out
    assert '"base_url": "http://localhost:1234/v1"' in captured.out


def test_agent_uses_config_defaults(tmp_path: Path, monkeypatch, capsys) -> None:
    project = copy_fixture(tmp_path)
    monkeypatch.chdir(project)
    calls = {}

    def fake_build_provider(provider, model, base_url, api_key):
        calls["provider"] = provider
        calls["model"] = model
        calls["base_url"] = base_url
        calls["api_key"] = api_key
        return DummyProvider()

    monkeypatch.setattr("code_memory.cli.build_provider", fake_build_provider)

    main(["config", "set", "provider", "lm-studio"])
    main(["config", "set", "model", "qwen/qwen3.5-9b"])
    main(["config", "set", "base_url", "http://localhost:1234/v1"])
    capsys.readouterr()

    code = main(["agent", "explain app service", "--no-progress", "--format", "markdown"])
    captured = capsys.readouterr()

    assert code == 0
    assert calls == {
        "provider": "lm-studio",
        "model": "qwen/qwen3.5-9b",
        "base_url": "http://localhost:1234/v1",
        "api_key": None,
    }
    assert "Configured provider response." in captured.out


def test_config_view_hides_api_key(tmp_path: Path, monkeypatch, capsys) -> None:
    project = copy_fixture(tmp_path)
    monkeypatch.chdir(project)

    assert main(["config", "set", "api_key", "secret-key"]) == 0
    capsys.readouterr()
    assert main(["config", "view", "--format", "json"]) == 0
    captured = capsys.readouterr()

    assert "secret-key" not in captured.out
    assert '"api_key": "<hidden>"' in captured.out
