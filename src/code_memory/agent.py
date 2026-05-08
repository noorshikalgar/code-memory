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
from .tools import TOOL_SPEC, ToolError, ToolSettings, execute_tool, extract_tool_calls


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
    tool_results: list[dict[str, object]]
    unparsed_tool_request: bool = False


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
    max_tool_rounds: int = 4,
    allow_tool_write: bool = False,
    allow_bash: bool = False,
) -> AgentResult:
    project_root = project_root.resolve()
    memory = ensure_memory(project_root)
    if scan:
        emit(progress, "scan", "Scanning project memory")
        scan_project(project_root)

    emit(progress, "context", "Retrieving focused context")
    context = retrieve_context(project_root, task, max_lines=max_lines, max_chunks=max_chunks)
    prompt = build_agent_prompt(task, format_context_markdown(context), apply=apply, allow_tool_write=allow_tool_write, allow_bash=allow_bash)
    messages = [
        ChatMessage(role="system", content=AGENT_SYSTEM_PROMPT),
        ChatMessage(role="user", content=prompt),
    ]
    tool_settings = ToolSettings(allow_write=allow_tool_write, allow_bash=allow_bash)
    tool_results: list[dict[str, object]] = []
    response = ""
    for round_number in range(max(1, max_tool_rounds + 1)):
        emit(progress, "model", "Calling local model")
        response = provider.complete(messages)
        calls = extract_tool_calls(response)
        if not calls or round_number >= max_tool_rounds:
            break
        emit(progress, "tools", f"Running {len(calls)} tool call(s)")
        round_results = run_tool_calls(project_root, calls, tool_settings)
        tool_results.extend(round_results)
        messages.append(ChatMessage(role="assistant", content=response))
        messages.append(ChatMessage(role="user", content=format_tool_results(round_results)))
    patch = extract_unified_diff(response)
    unparsed_tool_request = not tool_results and looks_like_tool_request(response)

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
        tool_results=tool_results,
        unparsed_tool_request=unparsed_tool_request,
    )


def emit(progress: AgentProgress | None, phase: str, message: str) -> None:
    if progress:
        progress(phase, message)


def build_agent_prompt(task: str, context_pack: str, apply: bool, allow_tool_write: bool = False, allow_bash: bool = False) -> str:
    mode = "The caller may apply your patch automatically." if apply else "Dry-run mode: answer directly for read-only tasks; propose a patch only for change requests."
    tool_mode = []
    if allow_tool_write:
        tool_mode.append("Write tools are enabled. For creating or editing files, call create_file, write_file, append_file, or replace_in_file instead of returning a patch.")
    else:
        tool_mode.append("Write tools are disabled. Do not call create_file, write_file, append_file, or replace_in_file.")
    if allow_bash:
        tool_mode.append("Bash is enabled for trusted shell commands.")
    else:
        tool_mode.append("Bash is disabled. Do not call bash.")
    return f"""Task:
{task}

Mode:
{mode}
{" ".join(tool_mode)}

Context:
{context_pack}

Tools:
{TOOL_SPEC}

Output contract:
1. If this is a read-only task, answer with Markdown and do not include a diff.
2. If this is a change task and write tools are enabled, call the appropriate write tool first, then summarize what changed.
3. If this is a change task and write tools are disabled, briefly explain the intended change and provide exactly one unified diff patch in a fenced diff block.
4. If you need more information, call tools first. Do not guess when a read_file, list_dir, search, or file_info call would answer the question.
4. Tool calls must be fenced JSON blocks with no extra prose when you want the tool to run.
"""


def run_tool_calls(project_root: Path, calls: list[dict[str, object]], settings: ToolSettings) -> list[dict[str, object]]:
    results = []
    for call in calls:
        try:
            results.append(execute_tool(project_root, call, settings))
        except ToolError as error:
            results.append({"tool": call.get("tool", "unknown"), "ok": False, "error": error.format()})
    return results


def format_tool_results(results: list[dict[str, object]]) -> str:
    lines = ["Tool results:"]
    for result in results:
        lines.append(f"\n## {result.get('tool', 'unknown')}")
        if result.get("ok"):
            lines.append("```text")
            lines.append(str(result.get("output", "")))
            lines.append("```")
        else:
            lines.append(str(result.get("error", "Tool failed.")))
    lines.append("\nUse these results to continue. If enough information is available, produce the final answer.")
    return "\n".join(lines)


def looks_like_tool_request(response: str) -> bool:
    return '"tool"' in response or "'tool'" in response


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
