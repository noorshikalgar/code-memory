from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .agent import run_agent
from .config import config_path, edit_config, load_config, set_config_value, unset_config_value
from .constants import DEFAULT_MAX_CHUNKS, DEFAULT_MAX_LINES
from .errors import CodeMemoryError
from .llm import build_provider
from .retrieval import format_context_markdown, retrieve_context
from .scanner import scan_project
from .sessions import (
    append_event,
    clear_active_session,
    create_session,
    get_active_session,
    get_or_create_active_session,
    list_sessions,
    load_session,
    session_context,
    set_active_session,
    summarize_session_data,
    session_path,
    write_session,
)
from .storage import append_markdown, ensure_memory, find_project_root, read_json
from .summarizer import summarize_file
from .ui import Console, markdown_table, progress_bar, render_markdown


def cmd_init(args: argparse.Namespace) -> int:
    project_root = Path(args.project_path).resolve()
    memory = ensure_memory(project_root)
    print(f"Initialized code-memory at {memory}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    console = Console(enabled=not args.no_progress)

    def progress(current: int, total: int, path: str) -> None:
        if current == 1 or current == total or current % 10 == 0:
            console.info(f"{progress_bar(current, total)} {path}")

    with console.step("Scanning project"):
        result = scan_project(Path(args.project_path), progress=progress)
    output_result(format_scan_result_markdown(result), args.format, fallback_text=format_scan_result_text(result))
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    context = retrieve_context(project_root, args.task, args.max_lines, args.max_chunks)
    print(format_context_markdown(context))
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    context = retrieve_context(project_root, args.task, args.max_lines, args.max_chunks)
    if args.format != "markdown":
        raise SystemExit("Only --format markdown is supported in this version.")
    print(format_context_markdown(context))
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    requested = Path(args.file_path)
    path = requested if requested.is_absolute() else project_root / requested
    if not path.exists():
        raise SystemExit(f"File not found: {args.file_path}")
    print(path.read_text(encoding="utf-8", errors="replace"))
    return 0


def cmd_update_summary(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    memory = ensure_memory(project_root)
    requested = Path(args.file_path)
    path = requested if requested.is_absolute() else project_root / requested
    if not path.exists():
        raise SystemExit(f"File not found: {args.file_path}")
    relative = str(path.resolve().relative_to(project_root)).replace("\\", "/")
    summary = summarize_file(relative, path.read_text(encoding="utf-8", errors="replace"))
    summary_name = relative.replace("\\", "__").replace("/", "__") + ".md"
    (memory / "summaries" / summary_name).write_text(summary, encoding="utf-8")
    print(f"Updated summary for {relative}")
    return 0


def cmd_remember(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    memory = ensure_memory(project_root)
    files = [item.strip() for item in args.files.split(",") if item.strip()]
    timestamp = datetime.now().isoformat(timespec="seconds")

    current_task = f"## {timestamp}\n\nTask: {args.task}\n\nFiles: {', '.join(files) or 'None'}\n\nNote: {args.note}\n"
    decision = f"## {timestamp}\n\n- Task: {args.task}\n- Files: {', '.join(files) or 'None'}\n- Note: {args.note}\n"
    append_markdown(memory / "current-task.md", current_task)
    append_markdown(memory / "decisions.md", decision)

    for file_name in files:
        path = Path(file_name)
        absolute = path if path.is_absolute() else project_root / path
        if absolute.exists():
            relative = str(absolute.resolve().relative_to(project_root)).replace("\\", "/")
            summary = summarize_file(relative, absolute.read_text(encoding="utf-8", errors="replace"))
            summary += f"\n## Last Remembered Change\n\n- Task: {args.task}\n- Note: {args.note}\n"
            summary_name = relative.replace("\\", "__").replace("/", "__") + ".md"
            (memory / "summaries" / summary_name).write_text(summary, encoding="utf-8")

    print(f"Remembered task and updated {len(files)} affected summaries when files existed.")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    memory = ensure_memory(project_root)
    files = read_json(memory / "file-index.json", [])
    symbols = read_json(memory / "symbol-index.json", [])
    chunks = read_json(memory / "chunk-index.json", [])
    data = {
        "project_root": project_root,
        "memory": memory,
        "files": len(files),
        "symbols": len(symbols),
        "chunks": len(chunks),
    }
    output_result(format_status_markdown(data), args.format, fallback_text=format_status_text(data))
    return 0


def cmd_agent(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    config = load_config(project_root)
    provider_name = args.provider or config["provider"]
    model = args.model or config["model"]
    base_url = args.base_url if args.base_url is not None else config["base_url"]
    api_key = args.api_key if args.api_key is not None else config["api_key"]
    output_format = args.format or config["format"]
    max_lines = args.max_lines if args.max_lines is not None else config["max_lines"]
    max_chunks = args.max_chunks if args.max_chunks is not None else config["max_chunks"]
    max_tool_rounds = args.max_tool_rounds if args.max_tool_rounds is not None else config["max_tool_rounds"]
    no_progress = args.no_progress or bool(config["no_progress"])
    allow_all = bool(config["allow_all"])
    allow_tool_write = args.allow_tool_write if args.allow_tool_write is not None else bool(config["allow_tool_write"] or allow_all)
    allow_bash = args.allow_bash if args.allow_bash is not None else bool(config["allow_bash"] or allow_all)
    active_session = get_or_create_active_session(project_root, args.session)
    active_session_name = active_session["name"] if active_session else None
    active_session_context = session_context(project_root, active_session_name) if active_session_name else ""

    provider = build_provider(provider_name, model, base_url, api_key)
    console = Console(enabled=not no_progress)
    completed_phases: set[str] = set()

    def progress(phase: str, message: str) -> None:
        completed_phases.add(phase)
        console.info(message)

    with console.step("Running local agent"):
        result = run_agent(
            project_root=project_root,
            task=args.task,
            provider=provider,
            max_lines=max_lines,
            max_chunks=max_chunks,
            apply=args.apply,
            test_command=args.test,
            scan=not args.no_scan,
            progress=progress,
            max_tool_rounds=max_tool_rounds,
            allow_tool_write=allow_tool_write,
            allow_bash=allow_bash,
            session_context=active_session_context,
        )
    if active_session_name:
        append_event(
            project_root,
            active_session_name,
            {
                "task": args.task,
                "response": result.response,
                "tool_count": len(result.tool_results),
                "applied": result.applied,
                "tests_ran": result.tests_ran,
            },
        )
    output_result(
        format_agent_result_markdown(result, completed_phases, allow_tool_write),
        output_format,
        fallback_text=format_agent_result_text(result, allow_tool_write),
    )
    return 0


def cmd_session_new(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    data = create_session(project_root, args.name, activate=not args.no_activate)
    print(f"Created session {data['name']}")
    return 0


def cmd_session_list(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    rows = list_sessions(project_root)
    markdown = format_sessions_markdown(rows)
    output_result(markdown, args.format, fallback_text=format_sessions_text(rows))
    return 0


def cmd_session_use(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    set_active_session(project_root, args.name)
    print(f"Active session: {args.name}")
    return 0


def cmd_session_show(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    name = args.name or get_active_session(project_root)
    if not name:
        raise CodeMemoryError("No active session.", "Run `code-memory session new <name>` first.")
    markdown = session_context(project_root, name, max_events=args.max_events)
    output_result(markdown, args.format, fallback_text=markdown)
    return 0


def cmd_session_summarize(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    name = args.name or get_active_session(project_root)
    if not name:
        raise CodeMemoryError("No active session.", "Run `code-memory session new <name>` first.")
    data = load_session(project_root, name)
    summarize_session_data(data)
    write_session(session_path(project_root, name), data)
    print(f"Summarized session {name}")
    return 0


def cmd_session_clear(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    clear_active_session(project_root)
    print("Cleared active session")
    return 0


def cmd_config_view(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    config = load_config(project_root)
    config["path"] = str(config_path(project_root))
    visible_config = redact_config(config)
    if args.format == "json":
        print(json.dumps(visible_config, indent=2, sort_keys=True))
    elif args.format == "markdown":
        print(format_config_markdown(visible_config))
    elif args.format == "render":
        render_markdown(format_config_markdown(visible_config))
    else:
        print(format_config_text(visible_config))
    return 0


def cmd_config_set(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    path = set_config_value(project_root, args.key, args.value)
    print(f"Set {args.key} in {path}")
    return 0


def cmd_config_unset(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    path = unset_config_value(project_root, args.key)
    print(f"Unset {args.key} in {path}")
    return 0


def cmd_config_path(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    print(config_path(project_root))
    return 0


def cmd_config_edit(args: argparse.Namespace) -> int:
    project_root = find_project_root(Path.cwd())
    path = edit_config(project_root)
    print(f"Config file: {path}")
    if not (Path(path).exists()):
        return 0
    return 0


def output_result(markdown: str, format: str, fallback_text: str | None = None) -> None:
    if format == "render":
        render_markdown(markdown)
    elif format == "markdown":
        print(markdown)
    else:
        print(fallback_text if fallback_text is not None else markdown)


def format_scan_result_text(result: dict[str, object]) -> str:
    return (
        f"Scanned {result['files']} files, {result['symbols']} symbols, "
        f"{result['chunks']} chunks into {result['memory']}"
    )


def format_scan_result_markdown(result: dict[str, object]) -> str:
    return "\n".join(
        [
            "# Scan Complete",
            "",
            markdown_table(
                ["Metric", "Value"],
                [
                    ["Files", result["files"]],
                    ["Symbols", result["symbols"]],
                    ["Chunks", result["chunks"]],
                    ["Memory", f"`{result['memory']}`"],
                ],
            ),
        ]
    )


def format_status_text(data: dict[str, object]) -> str:
    return "\n".join(
        [
            f"Project root: {data['project_root']}",
            f"Memory dir: {data['memory']}",
            f"Indexed files: {data['files']}",
            f"Indexed symbols: {data['symbols']}",
            f"Indexed chunks: {data['chunks']}",
        ]
    )


def format_status_markdown(data: dict[str, object]) -> str:
    return "\n".join(
        [
            "# code-memory status",
            "",
            markdown_table(
                ["Field", "Value"],
                [
                    ["Project root", f"`{data['project_root']}`"],
                    ["Memory dir", f"`{data['memory']}`"],
                    ["Indexed files", data["files"]],
                    ["Indexed symbols", data["symbols"]],
                    ["Indexed chunks", data["chunks"]],
                ],
            ),
        ]
    )


def format_agent_result_text(result: object, allow_tool_write: bool = False) -> str:
    lines = ["# code-memory agent", "", result.response.strip()]
    if not result.patch:
        if result.tool_results:
            lines.append("\nNo patch was returned because the agent used tools instead.")
        elif allow_tool_write:
            if result.unparsed_tool_request:
                lines.append("\nThe model returned something that looked like a tool request, but it could not be parsed. No files were changed.")
            else:
                lines.append("\nNo tool call or patch was returned, so no files were changed.")
        else:
            lines.append("\nNo patch was returned. For read-only tasks, this is expected.")
    elif not result.applied:
        lines.append("\nDry run: patch was proposed but not applied. Re-run with `--apply` to apply it.")
    else:
        lines.append("\nApplied patch.")
    if result.tests_ran:
        lines.append(f"\nRan tests: {result.test_command}")
        if result.test_output.strip():
            lines.append(result.test_output.strip())
    return "\n".join(lines)


def format_agent_result_markdown(result: object, completed_phases: set[str], allow_tool_write: bool = False) -> str:
    rows = [
        ["Task", result.task],
        ["Patch detected", "yes" if result.patch else "no"],
        ["Applied", "yes" if result.applied else "no"],
        ["Tests ran", result.test_command or "no"],
        ["Tool calls", len(result.tool_results)],
        ["Unparsed tool request", "yes" if result.unparsed_tool_request else "no"],
        ["Phases", ", ".join(sorted(completed_phases)) or "none"],
    ]
    lines = ["# code-memory agent", "", "## Run Summary", "", markdown_table(["Field", "Value"], rows), "", "## Model Response", "", result.response.strip()]
    if not result.patch:
        if result.tool_results:
            lines.extend(["", "> No patch was returned because the agent used tools instead."])
        elif allow_tool_write:
            if result.unparsed_tool_request:
                lines.extend(["", "> The model returned something that looked like a tool request, but it could not be parsed. No files were changed."])
            else:
                lines.extend(["", "> No tool call or patch was returned, so no files were changed."])
        else:
            lines.extend(["", "> No patch was returned. For read-only tasks, this is expected."])
    elif not result.applied:
        lines.extend(["", "> Dry run: patch was proposed but not applied. Re-run with `--apply` to apply it."])
    else:
        lines.extend(["", "> Applied patch."])
    if result.tests_ran and result.test_output.strip():
        lines.extend(["", "## Test Output", "", "```text", result.test_output.strip(), "```"])
    if result.tool_results:
        lines.extend(["", "## Tool Results"])
        for item in result.tool_results:
            lines.extend(["", f"### {item.get('tool', 'unknown')}", "", "```text", str(item.get("output") or item.get("error") or ""), "```"])
    return "\n".join(lines)


def format_config_text(config: dict[str, object]) -> str:
    return "\n".join(f"{key}: {value}" for key, value in config.items())


def format_config_markdown(config: dict[str, object]) -> str:
    rows = [[key, value] for key, value in config.items()]
    return "\n".join(["# code-memory config", "", markdown_table(["Key", "Value"], rows)])


def format_sessions_markdown(rows: list[dict[str, object]]) -> str:
    table_rows = [
        [("*" if row["active"] else ""), row["name"], row["events"], row["summary"], row["updated_at"]]
        for row in rows
    ]
    return "\n".join(["# code-memory sessions", "", markdown_table(["Active", "Name", "Events", "Summary", "Updated"], table_rows)])


def format_sessions_text(rows: list[dict[str, object]]) -> str:
    return "\n".join(
        f"{'* ' if row['active'] else '  '}{row['name']} events={row['events']} summary={row['summary']} updated={row['updated_at']}"
        for row in rows
    )


def redact_config(config: dict[str, object]) -> dict[str, object]:
    redacted = config.copy()
    if redacted.get("api_key"):
        redacted["api_key"] = "<hidden>"
    return redacted


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="code-memory", description="Local coding-memory for small LLM workflows.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create .code-memory storage.")
    init_parser.add_argument("project_path", nargs="?", default=".")
    init_parser.set_defaults(func=cmd_init)

    scan_parser = subparsers.add_parser("scan", help="Scan a project into local memory.")
    scan_parser.add_argument("project_path")
    scan_parser.add_argument("--format", choices=["text", "markdown", "render"], default="text")
    scan_parser.add_argument("--no-progress", action="store_true", help="Disable progress output.")
    scan_parser.set_defaults(func=cmd_scan)

    ask_parser = subparsers.add_parser("ask", help="Print a retrieval context pack for a task.")
    ask_parser.add_argument("task")
    ask_parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    ask_parser.add_argument("--max-chunks", type=int, default=DEFAULT_MAX_CHUNKS)
    ask_parser.set_defaults(func=cmd_ask)

    context_parser = subparsers.add_parser("context", help="Print a paste-ready context pack.")
    context_parser.add_argument("task")
    context_parser.add_argument("--format", choices=["markdown"], default="markdown")
    context_parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    context_parser.add_argument("--max-chunks", type=int, default=DEFAULT_MAX_CHUNKS)
    context_parser.set_defaults(func=cmd_context)

    read_parser = subparsers.add_parser("read", help="Print a file from the project.")
    read_parser.add_argument("file_path")
    read_parser.set_defaults(func=cmd_read)

    summary_parser = subparsers.add_parser("update-summary", help="Regenerate the summary for one file.")
    summary_parser.add_argument("file_path")
    summary_parser.set_defaults(func=cmd_update_summary)

    remember_parser = subparsers.add_parser("remember", help="Record what changed after a task.")
    remember_parser.add_argument("--task", required=True)
    remember_parser.add_argument("--files", required=True)
    remember_parser.add_argument("--note", required=True)
    remember_parser.set_defaults(func=cmd_remember)

    status_parser = subparsers.add_parser("status", help="Show memory index status.")
    status_parser.add_argument("--format", choices=["text", "markdown", "render"], default="text")
    status_parser.set_defaults(func=cmd_status)

    agent_parser = subparsers.add_parser("agent", help="Ask a local LLM to propose or apply a coding patch.")
    agent_parser.add_argument("task")
    agent_parser.add_argument("--provider", choices=["ollama", "lm-studio", "openai-compatible"], default=None)
    agent_parser.add_argument("--model", default=None)
    agent_parser.add_argument("--base-url", default=None)
    agent_parser.add_argument("--api-key", default=None, help="API key for auth-enabled local servers.")
    agent_parser.add_argument("--format", choices=["text", "markdown", "render"], default=None)
    agent_parser.add_argument("--max-lines", type=int, default=None)
    agent_parser.add_argument("--max-chunks", type=int, default=None)
    agent_parser.add_argument("--apply", action="store_true", help="Apply the returned unified diff patch.")
    agent_parser.add_argument("--test", default=None, help="Run this test command after applying the patch.")
    agent_parser.add_argument("--no-scan", action="store_true", help="Use existing memory without scanning first.")
    agent_parser.add_argument("--no-progress", action="store_true", help="Disable progress output.")
    agent_parser.add_argument("--max-tool-rounds", type=int, default=None, help="Maximum model/tool exchange rounds.")
    agent_parser.add_argument("--allow-tool-write", action=argparse.BooleanOptionalAction, default=None, help="Allow model-requested file write tools.")
    agent_parser.add_argument("--allow-bash", action=argparse.BooleanOptionalAction, default=None, help="Allow model-requested shell commands.")
    agent_parser.add_argument("--session", default=None, help="Use or create a named session for this run.")
    agent_parser.set_defaults(func=cmd_agent)

    session_parser = subparsers.add_parser("session", help="Manage local named agent sessions.")
    session_subparsers = session_parser.add_subparsers(dest="session_command", required=True)

    session_new = session_subparsers.add_parser("new", help="Create a named session.")
    session_new.add_argument("name")
    session_new.add_argument("--no-activate", action="store_true")
    session_new.set_defaults(func=cmd_session_new)

    session_list = session_subparsers.add_parser("list", help="List sessions.")
    session_list.add_argument("--format", choices=["text", "markdown", "render"], default="render")
    session_list.set_defaults(func=cmd_session_list)

    session_use = session_subparsers.add_parser("use", help="Set active session.")
    session_use.add_argument("name")
    session_use.set_defaults(func=cmd_session_use)

    session_show = session_subparsers.add_parser("show", help="Show session context.")
    session_show.add_argument("name", nargs="?")
    session_show.add_argument("--format", choices=["text", "markdown", "render"], default="render")
    session_show.add_argument("--max-events", type=int, default=8)
    session_show.set_defaults(func=cmd_session_show)

    session_summary = session_subparsers.add_parser("summarize", help="Roll older events into the session summary.")
    session_summary.add_argument("name", nargs="?")
    session_summary.set_defaults(func=cmd_session_summarize)

    session_clear = session_subparsers.add_parser("clear", help="Clear active session.")
    session_clear.set_defaults(func=cmd_session_clear)

    config_parser = subparsers.add_parser("config", help="View and edit project-local defaults.")
    config_subparsers = config_parser.add_subparsers(dest="config_command", required=True)

    config_view = config_subparsers.add_parser("view", help="Show effective config.")
    config_view.add_argument("--format", choices=["text", "json", "markdown", "render"], default="render")
    config_view.set_defaults(func=cmd_config_view)

    config_set = config_subparsers.add_parser("set", help="Set a config key.")
    config_set.add_argument("key")
    config_set.add_argument("value")
    config_set.set_defaults(func=cmd_config_set)

    config_unset = config_subparsers.add_parser("unset", help="Remove a config key.")
    config_unset.add_argument("key")
    config_unset.set_defaults(func=cmd_config_unset)

    config_path_parser = config_subparsers.add_parser("path", help="Print config file path.")
    config_path_parser.set_defaults(func=cmd_config_path)

    config_edit = config_subparsers.add_parser("edit", help="Open config in $VISUAL or $EDITOR, or print its path.")
    config_edit.set_defaults(func=cmd_config_edit)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nCancelled by user.", file=sys.stderr)
        return 130
    except CodeMemoryError as error:
        print(error.format(), file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
