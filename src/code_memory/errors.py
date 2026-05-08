from __future__ import annotations


class CodeMemoryError(RuntimeError):
    """Base class for expected, user-facing failures."""

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def format(self) -> str:
        if self.hint:
            return f"Error: {self.message}\nHint: {self.hint}"
        return f"Error: {self.message}"
