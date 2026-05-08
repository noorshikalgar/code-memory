from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .constants import MEMORY_DIR
from .errors import CodeMemoryError

SESSIONS_DIR = "sessions"
ACTIVE_FILE = "active-session.txt"
MAX_EVENTS_BEFORE_SUMMARY = 12
MAX_EVENT_CHARS = 2000
MAX_SUMMARY_CHARS = 6000


class SessionError(CodeMemoryError):
    pass


def sessions_root(project_root: Path) -> Path:
    path = project_root / MEMORY_DIR / SESSIONS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def active_session_path(project_root: Path) -> Path:
    return project_root / MEMORY_DIR / ACTIVE_FILE


def normalize_session_name(name: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9_.-]+", "-", name.strip()).strip("-")
    if not normalized:
        raise SessionError("Session name cannot be empty.")
    return normalized


def session_path(project_root: Path, name: str) -> Path:
    return sessions_root(project_root) / f"{normalize_session_name(name)}.json"


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_session_data(name: str) -> dict[str, Any]:
    return {
        "name": normalize_session_name(name),
        "created_at": now(),
        "updated_at": now(),
        "summary": "",
        "events": [],
    }


def create_session(project_root: Path, name: str, activate: bool = True) -> dict[str, Any]:
    path = session_path(project_root, name)
    if path.exists():
        raise SessionError(f"Session already exists: {normalize_session_name(name)}")
    data = new_session_data(name)
    write_session(path, data)
    if activate:
        set_active_session(project_root, data["name"])
    return data


def load_session(project_root: Path, name: str) -> dict[str, Any]:
    path = session_path(project_root, name)
    if not path.exists():
        raise SessionError(f"Session not found: {normalize_session_name(name)}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_session(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = now()
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def list_sessions(project_root: Path) -> list[dict[str, Any]]:
    active = get_active_session(project_root)
    rows = []
    for path in sorted(sessions_root(project_root).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append(
            {
                "name": data["name"],
                "active": data["name"] == active,
                "events": len(data.get("events", [])),
                "updated_at": data.get("updated_at", ""),
                "summary": bool(data.get("summary")),
            }
        )
    return rows


def set_active_session(project_root: Path, name: str) -> None:
    path = session_path(project_root, name)
    if not path.exists():
        raise SessionError(f"Session not found: {normalize_session_name(name)}")
    active_session_path(project_root).parent.mkdir(parents=True, exist_ok=True)
    active_session_path(project_root).write_text(normalize_session_name(name), encoding="utf-8")


def get_active_session(project_root: Path) -> str | None:
    path = active_session_path(project_root)
    if not path.exists():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def clear_active_session(project_root: Path) -> None:
    path = active_session_path(project_root)
    if path.exists():
        path.unlink()


def get_or_create_active_session(project_root: Path, requested: str | None = None) -> dict[str, Any] | None:
    name = requested or get_active_session(project_root)
    if not name:
        return None
    path = session_path(project_root, name)
    if not path.exists():
        return create_session(project_root, name, activate=True)
    return load_session(project_root, name)


def append_event(project_root: Path, name: str, event: dict[str, Any]) -> dict[str, Any]:
    data = load_session(project_root, name)
    event = event.copy()
    event["timestamp"] = event.get("timestamp") or now()
    data.setdefault("events", []).append(trim_event(event))
    if len(data["events"]) > MAX_EVENTS_BEFORE_SUMMARY:
        summarize_session_data(data)
    write_session(session_path(project_root, name), data)
    return data


def summarize_session_data(data: dict[str, Any]) -> dict[str, Any]:
    events = data.get("events", [])
    if not events:
        return data
    kept = events[-4:]
    summarized = events[:-4]
    summary_lines = [data.get("summary", "").strip(), "## Rolled Up Events"]
    for event in summarized:
        summary_lines.append(format_event_summary(event))
    summary = "\n".join(line for line in summary_lines if line).strip()
    if len(summary) > MAX_SUMMARY_CHARS:
        summary = summary[-MAX_SUMMARY_CHARS:]
    data["summary"] = summary
    data["events"] = kept
    return data


def session_context(project_root: Path, name: str | None, max_events: int = 6) -> str:
    if not name:
        return "No active session."
    data = load_session(project_root, name)
    lines = [f"# Active Session: {data['name']}"]
    if data.get("summary"):
        lines.extend(["", "## Summary", data["summary"].strip()])
    events = data.get("events", [])[-max_events:]
    if events:
        lines.extend(["", "## Recent Events"])
        for event in events:
            lines.append(format_event_summary(event))
    return "\n".join(lines)


def format_event_summary(event: dict[str, Any]) -> str:
    task = event.get("task", "")
    response = event.get("response", "")
    tools = event.get("tool_count", 0)
    applied = event.get("applied", False)
    return f"- {event.get('timestamp', '')}: task={task!r}; tools={tools}; applied={applied}; result={str(response)[:240]}"


def trim_event(event: dict[str, Any]) -> dict[str, Any]:
    trimmed = {}
    for key, value in event.items():
        if isinstance(value, str) and len(value) > MAX_EVENT_CHARS:
            trimmed[key] = value[:MAX_EVENT_CHARS] + "\n... truncated"
        else:
            trimmed[key] = value
    return trimmed
