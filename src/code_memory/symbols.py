from __future__ import annotations

import re
from typing import Any

PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("python_function", "function", re.compile(r"^\s*def\s+([A-Za-z_][\w]*)\s*\(")),
    ("python_class", "class", re.compile(r"^\s*class\s+([A-Za-z_][\w]*)\s*[\(:]")),
    ("js_function", "function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(")),
    ("js_class", "class", re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_$][\w$]*)\b")),
    ("js_const_function", "function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(?[^=]*?\)?\s*=>")),
    ("react_component", "react_component", re.compile(r"^\s*(?:export\s+default\s+)?function\s+([A-Z][A-Za-z0-9_]*)\s*\(")),
    ("react_const_component", "react_component", re.compile(r"^\s*(?:export\s+)?const\s+([A-Z][A-Za-z0-9_]*)\s*=\s*(?:\([^)]*\)|[A-Za-z0-9_{},\s]+)\s*=>")),
    ("angular_component", "angular_component", re.compile(r"^\s*@Component\s*\(")),
    ("angular_service", "angular_service", re.compile(r"^\s*@Injectable\s*\(")),
    ("angular_module", "angular_module", re.compile(r"^\s*@NgModule\s*\(")),
    ("export_named", "export", re.compile(r"^\s*export\s+(?:const|let|var|type|interface|enum)\s+([A-Za-z_$][\w$]*)\b")),
]


def extract_symbols(relative_path: str, text: str) -> list[dict[str, Any]]:
    symbols: list[dict[str, Any]] = []
    pending_angular: tuple[str, int] | None = None
    lines = text.splitlines()

    for index, line in enumerate(lines, start=1):
        for _, symbol_type, pattern in PATTERNS:
            match = pattern.search(line)
            if not match:
                continue
            if symbol_type.startswith("angular_"):
                pending_angular = (symbol_type, index)
                continue
            name = match.group(1)
            symbols.append({"name": name, "type": symbol_type, "path": relative_path, "line": index})

        if pending_angular:
            class_match = re.search(r"\bclass\s+([A-Za-z_$][\w$]*)\b", line)
            if class_match:
                symbol_type, line_number = pending_angular
                symbols.append(
                    {
                        "name": class_match.group(1),
                        "type": symbol_type,
                        "path": relative_path,
                        "line": line_number,
                    }
                )
                pending_angular = None

    deduped: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    for symbol in symbols:
        key = (symbol["name"], symbol["type"], symbol["path"], symbol["line"])
        deduped[key] = symbol
    return list(deduped.values())
