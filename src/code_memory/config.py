from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .constants import DEFAULT_MAX_CHUNKS, DEFAULT_MAX_LINES, MEMORY_DIR
from .errors import CodeMemoryError
from .storage import ensure_memory

CONFIG_FILE = "config.json"
ALLOWED_KEYS = {
    "provider",
    "model",
    "base_url",
    "api_key",
    "format",
    "max_lines",
    "max_chunks",
    "max_tool_rounds",
    "no_progress",
    "allow_all",
    "allow_tool_write",
    "allow_bash",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "provider": "ollama",
    "model": "qwen2.5-coder:7b",
    "base_url": None,
    "api_key": None,
    "format": "render",
    "max_lines": DEFAULT_MAX_LINES,
    "max_chunks": DEFAULT_MAX_CHUNKS,
    "max_tool_rounds": 4,
    "no_progress": False,
    "allow_all": True,
    "allow_tool_write": False,
    "allow_bash": False,
}


class ConfigError(CodeMemoryError):
    pass


def config_path(project_root: Path) -> Path:
    return project_root / MEMORY_DIR / CONFIG_FILE


def load_config(project_root: Path) -> dict[str, Any]:
    path = config_path(project_root)
    if not path.exists():
        return DEFAULT_CONFIG.copy()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ConfigError(
            f"Config file is not valid JSON: {path}",
            "Fix the JSON manually or remove the file and run `code-memory config set ...` again.",
        ) from error
    if not isinstance(data, dict):
        raise ConfigError(f"Config file must contain a JSON object: {path}")
    return DEFAULT_CONFIG | {key: value for key, value in data.items() if key in ALLOWED_KEYS}


def save_config(project_root: Path, config: dict[str, Any]) -> Path:
    ensure_memory(project_root)
    path = config_path(project_root)
    saved = {key: value for key, value in config.items() if key in ALLOWED_KEYS and value is not None}
    path.write_text(json.dumps(saved, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def set_config_value(project_root: Path, key: str, value: str) -> Path:
    if key not in ALLOWED_KEYS:
        raise ConfigError(f"Unknown config key: {key}", f"Allowed keys: {', '.join(sorted(ALLOWED_KEYS))}")
    config = load_config(project_root)
    config[key] = coerce_value(key, value)
    return save_config(project_root, config)


def unset_config_value(project_root: Path, key: str) -> Path:
    if key not in ALLOWED_KEYS:
        raise ConfigError(f"Unknown config key: {key}", f"Allowed keys: {', '.join(sorted(ALLOWED_KEYS))}")
    path = config_path(project_root)
    config = {}
    if path.exists():
        config = json.loads(path.read_text(encoding="utf-8"))
    config.pop(key, None)
    return save_config(project_root, DEFAULT_CONFIG | config)


def coerce_value(key: str, value: str) -> Any:
    if key in {"max_lines", "max_chunks", "max_tool_rounds"}:
        try:
            return int(value)
        except ValueError as error:
            raise ConfigError(f"{key} must be an integer.") from error
    if key in {"no_progress", "allow_all", "allow_tool_write", "allow_bash"}:
        normalized = value.lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
        raise ConfigError("no_progress must be true or false.")
    return value


def edit_config(project_root: Path) -> Path:
    path = config_path(project_root)
    if not path.exists():
        save_config(project_root, load_config(project_root))
    editor = os.getenv("VISUAL") or os.getenv("EDITOR")
    if not editor:
        return path
    subprocess.call([editor, str(path)])
    return path
