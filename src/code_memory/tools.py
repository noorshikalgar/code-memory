from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import IGNORE_DIRS
from .errors import CodeMemoryError


class ToolError(CodeMemoryError):
    pass


@dataclass(frozen=True)
class ToolSettings:
    allow_write: bool = False
    allow_bash: bool = False
    bash_timeout: int = 30
    max_output_chars: int = 12000


TOOL_SPEC = """Available local tools:
- list_dir: {"path": ".", "recursive": false, "limit": 200}
- ls: alias for list_dir
- read_file: {"path": "src/file.py", "start_line": 1, "end_line": 80} or {"path": "src/file.py", "limit": 120}
- file_info: {"path": "src/file.py"}
- search: {"query": "needle", "path": ".", "limit": 50}
- create_file: {"path": "notes.md", "content": "..."} requires --allow-tool-write
- write_file: {"path": "notes.md", "content": "..."} requires --allow-tool-write
- append_file: {"path": "notes.md", "content": "..."} requires --allow-tool-write
- replace_in_file: {"path": "src/file.py", "old": "...", "new": "..."} requires --allow-tool-write
- bash: {"command": "pytest -q"} requires --allow-bash

To call tools, respond with a fenced JSON block:
```json
{"tool": "read_file", "args": {"path": "src/code_memory/agent.py", "start_line": 1, "end_line": 80}}
```
You may also return a JSON array of calls. After tool results, produce the final answer or patch.
"""


def execute_tool(project_root: Path, call: dict[str, Any], settings: ToolSettings) -> dict[str, Any]:
    tool = str(call.get("tool", "")).strip()
    args = call.get("args") or {}
    if not isinstance(args, dict):
        raise ToolError("Tool args must be a JSON object.")

    if tool in {"list_dir", "ls"}:
        return ok(tool, list_dir(project_root, args))
    if tool == "read_file":
        return ok(tool, read_file(project_root, args))
    if tool == "file_info":
        return ok(tool, file_info(project_root, args))
    if tool == "search":
        return ok(tool, search(project_root, args))
    if tool == "create_file":
        require_write(settings)
        return ok(tool, write_file(project_root, args, overwrite=False))
    if tool == "write_file":
        require_write(settings)
        return ok(tool, write_file(project_root, args, overwrite=True))
    if tool == "append_file":
        require_write(settings)
        return ok(tool, append_file(project_root, args))
    if tool == "replace_in_file":
        require_write(settings)
        return ok(tool, replace_in_file(project_root, args))
    if tool == "bash":
        if not settings.allow_bash:
            raise ToolError("bash tool is disabled.", "Re-run with --allow-bash if you trust this task and model.")
        return ok(tool, run_bash(project_root, args, settings))
    raise ToolError(f"Unknown tool: {tool}")


def extract_tool_calls(response: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for match in re_json_blocks(response):
        calls.extend(tool_calls_from_json(match))
    if calls:
        return calls
    for data in raw_json_values(response):
        calls.extend(tool_calls_from_value(data))
    return calls


def tool_calls_from_json(text: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    return tool_calls_from_value(data)


def tool_calls_from_value(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "tool" in data:
        return [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict) and "tool" in item]
    return []


def raw_json_values(text: str) -> list[Any]:
    decoder = json.JSONDecoder()
    values = []
    index = 0
    while index < len(text):
        char = text[index]
        if char not in "[{":
            index += 1
            continue
        try:
            value, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            span = balanced_json_span(text, index) or line_json_span(text, index)
            if span:
                value = decode_lenient_json(text[index:span])
                if value is not None:
                    values.append(value)
                    index = span
                    continue
            index += 1
            continue
        values.append(value)
        index += end
    return values


def balanced_json_span(text: str, start: int) -> int | None:
    opening = text[start]
    closing = "]" if opening == "[" else "}"
    stack = [closing]
    in_string = False
    escaped = False
    for index in range(start + 1, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\" and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char in "[{":
            stack.append("]" if char == "[" else "}")
        elif stack and char == stack[-1]:
            stack.pop()
            if not stack:
                return index + 1
    return None


def decode_lenient_json(text: str) -> Any | None:
    candidates = [
        text,
        escape_literal_newlines_in_strings(text),
        repair_missing_closers(escape_literal_newlines_in_strings(text)),
    ]
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def line_json_span(text: str, start: int) -> int | None:
    end = text.find("\n", start)
    if end == -1:
        end = len(text)
    candidate = text[start:end].strip()
    if '"tool"' not in candidate and "'tool'" not in candidate:
        return None
    return start + len(candidate)


def repair_missing_closers(text: str) -> str:
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if escaped:
            escaped = False
            continue
        if char == "\\" and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char in "[{":
            stack.append("]" if char == "[" else "}")
        elif stack and char == stack[-1]:
            stack.pop()
        elif char in "]}":
            # Local models often miss an object close before the final array close.
            while stack and char != stack[-1]:
                insert_at = text.rfind(char)
                if insert_at == -1:
                    break
                text = text[:insert_at] + stack.pop() + text[insert_at:]
            if stack and char == stack[-1]:
                stack.pop()
    while stack:
        text += stack.pop()
    return text


def escape_literal_newlines_in_strings(text: str) -> str:
    output = []
    in_string = False
    escaped = False
    for char in text:
        if escaped:
            output.append(char)
            escaped = False
            continue
        if char == "\\" and in_string:
            output.append(char)
            escaped = True
            continue
        if char == '"':
            output.append(char)
            in_string = not in_string
            continue
        if in_string and char == "\n":
            output.append("\\n")
            continue
        if in_string and char == "\r":
            continue
        output.append(char)
    return "".join(output)


def re_json_blocks(text: str) -> list[str]:
    import re

    return re.findall(r"```json\s*(.*?)```", text, flags=re.DOTALL)


def list_dir(project_root: Path, args: dict[str, Any]) -> str:
    path = resolve_project_path(project_root, str(args.get("path", ".")))
    recursive = bool(args.get("recursive", False))
    limit = int(args.get("limit", 200))
    if not path.exists():
        raise ToolError(f"Path does not exist: {display_path(project_root, path)}")
    if not path.is_dir():
        raise ToolError(f"Path is not a directory: {display_path(project_root, path)}")
    iterator = path.rglob("*") if recursive else path.iterdir()
    rows = []
    for item in sorted(iterator):
        rel = display_path(project_root, item)
        if should_ignore(rel):
            continue
        suffix = "/" if item.is_dir() else ""
        rows.append(f"{rel}{suffix}")
        if len(rows) >= limit:
            rows.append(f"... truncated at {limit} entries")
            break
    return "\n".join(rows) or "(empty)"


def read_file(project_root: Path, args: dict[str, Any]) -> str:
    path = resolve_project_path(project_root, required_str(args, "path"))
    if not path.exists() or not path.is_file():
        raise ToolError(f"File does not exist: {display_path(project_root, path)}")
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = int(args.get("start_line", 1))
    if "end_line" in args:
        end = int(args["end_line"])
    else:
        limit = int(args.get("limit", 120))
        end = start + limit - 1
    start = max(1, start)
    end = min(len(lines), max(start, end))
    numbered = [f"{number}: {lines[number - 1]}" for number in range(start, end + 1)]
    return "\n".join(numbered)


def file_info(project_root: Path, args: dict[str, Any]) -> str:
    path = resolve_project_path(project_root, required_str(args, "path"))
    if not path.exists():
        raise ToolError(f"Path does not exist: {display_path(project_root, path)}")
    stat = path.stat()
    kind = "directory" if path.is_dir() else "file"
    return f"path: {display_path(project_root, path)}\ntype: {kind}\nbytes: {stat.st_size}"


def search(project_root: Path, args: dict[str, Any]) -> str:
    query = required_str(args, "query")
    path = resolve_project_path(project_root, str(args.get("path", ".")))
    limit = int(args.get("limit", 50))
    files = [path] if path.is_file() else [item for item in path.rglob("*") if item.is_file()]
    matches = []
    for file_path in sorted(files):
        rel = display_path(project_root, file_path)
        if should_ignore(rel):
            continue
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if query.lower() in line.lower():
                matches.append(f"{rel}:{line_number}: {line.strip()}")
                if len(matches) >= limit:
                    matches.append(f"... truncated at {limit} matches")
                    return "\n".join(matches)
    return "\n".join(matches) or "(no matches)"


def write_file(project_root: Path, args: dict[str, Any], overwrite: bool) -> str:
    path = resolve_project_path(project_root, required_str(args, "path"))
    if path.exists() and not overwrite:
        raise ToolError(f"File already exists: {display_path(project_root, path)}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(required_str(args, "content"), encoding="utf-8")
    return f"wrote {display_path(project_root, path)}"


def append_file(project_root: Path, args: dict[str, Any]) -> str:
    path = resolve_project_path(project_root, required_str(args, "path"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(required_str(args, "content"))
    return f"appended {display_path(project_root, path)}"


def replace_in_file(project_root: Path, args: dict[str, Any]) -> str:
    path = resolve_project_path(project_root, required_str(args, "path"))
    old = required_str(args, "old")
    new = required_str(args, "new")
    text = path.read_text(encoding="utf-8", errors="replace")
    if old not in text:
        raise ToolError(f"Text to replace was not found in {display_path(project_root, path)}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"replaced text in {display_path(project_root, path)}"


def run_bash(project_root: Path, args: dict[str, Any], settings: ToolSettings) -> str:
    command = required_str(args, "command")
    result = subprocess.run(command, cwd=project_root, shell=True, text=True, capture_output=True, timeout=settings.bash_timeout, check=False)
    output = "\n".join(part for part in [result.stdout, result.stderr] if part)
    return f"exit_code: {result.returncode}\n{truncate(output, settings.max_output_chars)}"


def resolve_project_path(project_root: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    resolved = path if path.is_absolute() else project_root / path
    resolved = resolved.resolve()
    root = project_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ToolError(f"Refusing to access path outside project: {raw_path}")
    return resolved


def required_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise ToolError(f"Missing required string arg: {key}")
    return value


def require_write(settings: ToolSettings) -> None:
    if not settings.allow_write:
        raise ToolError("write tools are disabled.", "Re-run with --allow-tool-write if you want the model to write files directly.")


def should_ignore(relative_path: str) -> bool:
    return any(part in IGNORE_DIRS for part in Path(relative_path).parts)


def display_path(project_root: Path, path: Path) -> str:
    return str(path.relative_to(project_root)).replace("\\", "/")


def ok(tool: str, output: str) -> dict[str, Any]:
    return {"tool": tool, "ok": True, "output": output}


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... truncated at {limit} characters"
