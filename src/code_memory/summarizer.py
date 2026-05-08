from __future__ import annotations

from pathlib import Path


def summarize_file(relative_path: str, text: str) -> str:
    lines = text.splitlines()
    ext = Path(relative_path).suffix.lower()
    non_empty = [line.strip() for line in lines if line.strip()]
    imports = [line for line in non_empty if line.startswith(("import ", "from ", "export "))]
    headings = [line.lstrip("# ").strip() for line in non_empty if line.startswith("#")]
    first_content = non_empty[:3]

    parts = [
        f"# {relative_path}",
        "",
        f"- Type: `{ext or 'unknown'}`",
        f"- Lines: {len(lines)}",
    ]
    if imports:
        parts.append(f"- Key imports/exports: {', '.join(imports[:5])}")
    if headings:
        parts.append(f"- Markdown headings: {', '.join(headings[:5])}")
    if first_content:
        preview = " ".join(first_content)
        if len(preview) > 240:
            preview = preview[:237] + "..."
        parts.append(f"- Preview: {preview}")
    return "\n".join(parts) + "\n"
