from __future__ import annotations

import shutil
from pathlib import Path

from code_memory.agent import extract_unified_diff, run_agent
from code_memory.llm import ChatMessage, LocalProvider


class FakeProvider(LocalProvider):
    def __init__(self, response: str) -> None:
        self.response = response
        self.messages: list[ChatMessage] = []

    def complete(self, messages: list[ChatMessage]) -> str:
        self.messages = messages
        return self.response


def copy_fixture(tmp_path: Path) -> Path:
    fixture = Path(__file__).parent / "fixtures" / "sample-app"
    project = tmp_path / "sample-app"
    shutil.copytree(fixture, project)
    return project


def test_extract_unified_diff_from_fenced_block() -> None:
    response = """I will update the file.

```diff
diff --git a/src/tools.py b/src/tools.py
--- a/src/tools.py
+++ b/src/tools.py
@@ -1,2 +1,2 @@
-old
+new
```
"""
    patch = extract_unified_diff(response)

    assert patch.startswith("diff --git")
    assert "+new" in patch


def test_agent_dry_run_returns_patch_without_applying(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    patch_response = """Use a clearer token.

```diff
diff --git a/src/app.service.ts b/src/app.service.ts
--- a/src/app.service.ts
+++ b/src/app.service.ts
@@ -6,5 +6,5 @@ export class SessionService {
 export class SessionService {
   token() {
-    return "local-token";
+    return "agent-token";
   }
 }
```
"""
    provider = FakeProvider(patch_response)

    result = run_agent(project, "change SessionService token", provider, max_lines=80, max_chunks=2, apply=False)

    assert result.patch
    assert not result.applied
    assert "agent-token" not in (project / "src" / "app.service.ts").read_text(encoding="utf-8")
    assert "Code Memory Context Pack" in provider.messages[1].content


def test_agent_read_only_task_does_not_require_patch(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    provider = FakeProvider("agent.py orchestrates local model calls. scanner.py builds indexes.")

    result = run_agent(project, "read agent.py and scanner.py and tell me what they do", provider, max_lines=80, max_chunks=2)

    assert result.response.startswith("agent.py")
    assert result.patch == ""
    assert not result.applied


def test_agent_recreates_missing_task_memory_file(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    memory = project / ".code-memory"
    memory.mkdir()
    current_task = memory / "current-task.md"
    if current_task.exists():
        current_task.unlink()
    provider = FakeProvider("Read-only answer.")

    result = run_agent(project, "explain the service", provider, max_lines=80, max_chunks=2)

    assert result.response == "Read-only answer."
    assert current_task.exists()
    assert "explain the service" in current_task.read_text(encoding="utf-8")


def test_agent_apply_uses_returned_patch(tmp_path: Path) -> None:
    project = copy_fixture(tmp_path)
    patch_response = """Apply this patch.

```diff
diff --git a/src/app.service.ts b/src/app.service.ts
--- a/src/app.service.ts
+++ b/src/app.service.ts
@@ -6,5 +6,5 @@ export class SessionService {
 export class SessionService {
   token() {
-    return "local-token";
+    return "agent-token";
   }
 }
```
"""
    provider = FakeProvider(patch_response)

    result = run_agent(project, "change SessionService token", provider, max_lines=80, max_chunks=2, apply=True)

    assert result.applied
    assert "agent-token" in (project / "src" / "app.service.ts").read_text(encoding="utf-8")
