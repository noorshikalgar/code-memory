from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, TextIO

from rich.console import Console as RichConsole
from rich.markdown import Markdown


@dataclass
class Console:
    stream: TextIO | None = None
    enabled: bool = True

    def __post_init__(self) -> None:
        if self.stream is None:
            self.stream = sys.stderr

    def info(self, message: str) -> None:
        if self.enabled:
            print(f"[info] {message}", file=self.stream)

    def success(self, message: str) -> None:
        if self.enabled:
            print(f"[done] {message}", file=self.stream)

    def warn(self, message: str) -> None:
        if self.enabled:
            print(f"[warn] {message}", file=self.stream)

    @contextmanager
    def step(self, message: str) -> Iterator[None]:
        if not self.enabled:
            yield
            return
        start = time.monotonic()
        print(f"[....] {message}", file=self.stream)
        try:
            yield
        except KeyboardInterrupt:
            elapsed = time.monotonic() - start
            print(f"[stop] {message} cancelled ({elapsed:.1f}s)", file=self.stream)
            raise
        except Exception:
            elapsed = time.monotonic() - start
            print(f"[fail] {message} ({elapsed:.1f}s)", file=self.stream)
            raise
        else:
            elapsed = time.monotonic() - start
            print(f"[done] {message} ({elapsed:.1f}s)", file=self.stream)


def progress_bar(current: int, total: int, width: int = 24) -> str:
    if total <= 0:
        return "[" + "-" * width + "]"
    filled = min(width, int(width * current / total))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {current}/{total}"


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def render_markdown(markdown: str, stream: TextIO | None = None) -> None:
    console = RichConsole(file=stream or sys.stdout)
    console.print(Markdown(markdown))
