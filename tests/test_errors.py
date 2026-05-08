from __future__ import annotations

from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

from code_memory.cli import main
from code_memory.llm import ProviderError, post_json


def test_post_json_turns_unauthorized_into_helpful_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(*args: object, **kwargs: object) -> object:
        raise HTTPError(
            url="http://localhost:1234/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=BytesIO(b'{"error":"unauthorized"}'),
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderError) as error:
        post_json("http://localhost:1234/v1/chat/completions", {"model": "local"}, provider_name="LM Studio")

    assert "HTTP 401" in error.value.message
    assert "--api-key" in (error.value.hint or "")
    assert "LM_STUDIO_API_KEY" in (error.value.hint or "")


def test_post_json_turns_connection_failure_into_helpful_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(*args: object, **kwargs: object) -> object:
        raise URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    with pytest.raises(ProviderError) as error:
        post_json("http://localhost:11434/api/chat", {"model": "qwen"}, provider_name="Ollama")

    assert "Could not connect" in error.value.message
    assert "--base-url" in (error.value.hint or "")


def test_cli_catches_expected_errors(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def fake_urlopen(*args: object, **kwargs: object) -> object:
        raise HTTPError(
            url="http://localhost:1234/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=BytesIO(b""),
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    code = main(["agent", "do a thing", "--provider", "lm-studio", "--model", "local", "--no-scan"])
    captured = capsys.readouterr()

    assert code == 1
    assert "Error:" in captured.err
    assert "Authentication is enabled" in captured.err
    assert "Traceback" not in captured.err


def test_cli_handles_keyboard_interrupt(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def interrupted(*args: object, **kwargs: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr("code_memory.cli.cmd_status", interrupted)

    code = main(["status"])
    captured = capsys.readouterr()

    assert code == 130
    assert "Cancelled by user." in captured.err
    assert "Traceback" not in captured.err
