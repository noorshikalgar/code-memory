from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .errors import CodeMemoryError
from .llm import ChatMessage, LocalProvider
from .retrieval import format_context_markdown, retrieve_context
from .scanner import scan_project
from .storage import append_markdown, ensure_memory


AGENT_SYSTEM_PROMPT = """You are code-memory agent, a careful local coding assistant.
If the task asks for explanation, reading, review, or analysis, answer directly without a patch.
If the task asks for code changes, return a concise explanation followed by one unified diff patch.
Only edit files that are relevant to the task and present in the context. Do not invent files unless the task clearly requires them.
When returning a patch, use standard unified diff format with paths relative to the project root.
"""


class AgentError(CodeMemoryError):
    pass


AgentProgress = Callable[[str, str], None]


@dataclass(frozen=True)
class AgentResult:
    task: str
    response: str
    patch: str
    applied: bool
    tests_ran: bool
    test_command: str | None
    test_output: str


def run_agent(
    project_root: Path,
    task: str,
    provider: LocalProvider,
    max_lines: int,
    max_chunks: int,
    apply: bool = False,
    test_command: str | None = None,
    scan: bool = True,
    progress: AgentProgress | None = None,
) -> AgentResult:
    project_root = project_root.resolve()
    memory = ensure_memory(project_root)
    if scan:
        emit(progress, "scan", "Scanning project memory")
        scan_project(project_root)

    emit(progress, "context", "Retrieving focused context")
    context = retrieve_context(project_root, task, max_lines=max_lines, max_chunks=max_chunks)
    prompt = build_agent_prompt(task, format_context_markdown(context), apply=apply)
    emit(progress, "model", "Calling local model")
    response = provider.complete(
        [
            ChatMessage(role="system", content=AGENT_SYSTEM_PROMPT),
            ChatMessage(role="user", content=prompt),
        ]
    )
    patch = extract_unified_diff(response)

    applied = False
    tests_ran = False
    test_output = ""
    if apply:
        if not patch:
            raise AgentError(
                "Model did not return a unified diff patch, so nothing was applied.",
                "Try a more specific task or run without --apply to inspect the model response.",
            )
        emit(progress, "apply", "Validating and applying patch")
        apply_patch(project_root, patch)
        applied = True
        if test_command:
            tests_ran = True
            emit(progress, "test", f"Running tests: {test_command}")
            test_output = run_test_command(project_root, test_command)

    emit(progress, "memory", "Updating task memory")
    append_markdown(
        memory / "current-task.md",
        f"## Agent Task\n\nTask: {task}\n\nApplied: {applied}\n\nTest command: {test_command or 'None'}\n",
    )
    if applied:
        append_markdown(memory / "decisions.md", f"## Agent Applied Patch\n\n- Task: {task}\n- Test command: {test_command or 'None'}\n")

    return AgentResult(
        task=task,
        response=response,
        patch=patch,
        applied=applied,
        tests_ran=tests_ran,
        test_command=test_command,
        test_output=test_output,
    )


def emit(progress: AgentProgress | None, phase: str, message: str) -> None:
    if progress:
        progress(phase, message)


def build_agent_prompt(task: str, context_pack: str, apply: bool) -> str:
    mode = "The caller may apply your patch automatically." if apply else "Dry-run mode: answer directly for read-only tasks; propose a patch only for change requests."
    return f"""Task:
{task}

Mode:
{mode}

Context:
{context_pack}

Output contract:
1. If this is a read-only task, answer with Markdown and do not include a diff.
2. If this is a change task, briefly explain the intended change and provide exactly one unified diff patch in a fenced diff block.
"""


def extract_unified_diff(response: str) -> str:
    fenced = re.search(r"```(?:diff|patch)?\s*(diff --git .*?)```", response, flags=re.DOTALL)
    if fenced:
        return fenced.group(1).strip() + "\n"
    direct = re.search(r"(diff --git .*)\Z", response, flags=re.DOTALL)
    if direct:
        return direct.group(1).strip() + "\n"
    return ""


def apply_patch(project_root: Path, patch: str) -> None:
    check = subprocess.run(
        ["git", "apply", "--check", "--ignore-space-change", "--ignore-whitespace", "-"],
        input=patch,
        text=True,
        cwd=project_root,
        capture_output=True,
        check=False,
    )
    if check.returncode != 0:
        raise AgentError(
            "The model returned a patch, but git rejected it during validation.",
            (check.stderr or check.stdout).strip() or "Inspect the patch with a dry run and ask the model to regenerate it.",
        )

    applied = subprocess.run(
        ["git", "apply", "--ignore-space-change", "--ignore-whitespace", "-"],
        input=patch,
        text=True,
        cwd=project_root,
        capture_output=True,
        check=False,
    )
    if applied.returncode != 0:
        raise AgentError(
            "The patch passed validation but failed while applying.",
            (applied.stderr or applied.stdout).strip() or "Check the worktree and retry with a fresh scan.",
        )


def run_test_command(project_root: Path, command: str) -> str:
    result = subprocess.run(
        command,
        cwd=project_root,
        shell=True,
        text=True,
        capture_output=True,
        check=False,
    )
    output = "\n".join(part for part in [result.stdout, result.stderr] if part)
    if result.returncode != 0:
        raise AgentError(
            f"Test command failed with exit code {result.returncode}.",
            output.strip() or "Run the test command manually for details.",
        )
    return output
